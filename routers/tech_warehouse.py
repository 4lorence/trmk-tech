"""Общие маршруты двух независимых складов: учёт прихода/расхода, импорт/экспорт Excel и логирование в audit_log."""
import io
from heapq import nsmallest
from fastapi import HTTPException
from inventory import key, prepare_search, set_note
from routers.stock_cards import add_cards
from stock_details import LEVELS, COLUMNS, load_attachments, stock_selection, remove_details
from stock_config import TECH, UNIT
from inventory import current_count, MATCH, stock_rows, process, last_count, sort_key, amount, require_balance
import sqlite3
from datetime import datetime
from fastapi import APIRouter, Depends, Form, Request, UploadFile, File
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse

from database import get_db
from security import get_session_user, user_can
from templates.shared import (
    DRAWER_CSS, DRAWER_JS, THEME_INIT_SCRIPT, THEME_JS, build_drawer, inject_pwa
)
from templates.tech_warehouse import render_tech_warehouse_page
from utils import _esc


SKIP_SHEETS = {"Лист1"}


def _audit(store, db: sqlite3.Connection, entity_id, action: str, user, details: str) -> None:
    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    db.execute(
        "INSERT INTO audit_log (entity_type, entity_id, action, user_id, user_name, details, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (store.code, entity_id, action, (user or {}).get("id"), (user or {}).get("username") or "—", details, now),
    )


def build_router(store):
    router = APIRouter(tags=[store.code])
    menu = "menu." + store.code
    path = store.path
    slug = path.rsplit("/", 1)[1]

    def audit(*args):
        _audit(store, *args)

    add_cards(router, store, audit)

    @router.get("/api/export/" + slug)
    def export_tech_warehouse(db: sqlite3.Connection = Depends(get_db)):
        rows = stock_rows(db, store=store)

        import openpyxl
        from openpyxl.styles import Font, PatternFill
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = store.title
        headers = ["Наименование", "Раздел", "Приход", "Расход", "Остаток", "Ед. изм."]
        ws.append(headers)
        for cell in ws[1]:
            cell.font = Font(bold=True)
            cell.fill = PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid")
        for r in rows:
            ws.append([r["name"], r["category"], r["total_in"], r["total_out"], r["balance"], r["unit"]])
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = max(len(str(c.value or "")) for c in col) + 4

        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        return StreamingResponse(
            buf,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename={store.code}_export.xlsx"},
        )


    def _active_count(db, user):
        row = current_count(db, store=store)
        if not row:
            return None
        own = row["owner"] == user["id"]
        name = user["username"] if own else row["username"]
        return {
            "id": row["id"],
            "author": name or f"Пользователь №{row['owner']}",
            "own": own,
            "can_open": own or user["role"] == "admin",
        }


    @router.get(path + "/inventory/status")
    def inventory_status(request: Request, db: sqlite3.Connection = Depends(get_db)):
        from fastapi.responses import JSONResponse
        user = get_session_user(request, db)
        if not user_can(user, menu):
            raise HTTPException(403, "Нет доступа к складу")
        return JSONResponse(_active_count(db, user), headers={"Cache-Control": "no-store"})


    @router.get(path + "/suggestions")
    def suggestions(request: Request, q: str = "", category: str = "all", tab: str = "stock",
                    db: sqlite3.Connection = Depends(get_db)):
        from fastapi.responses import JSONResponse
        user = get_session_user(request, db)
        if not user_can(user, menu):
            raise HTTPException(403, "Нет доступа к складу")
        clauses, params = [], []
        if tab != "moves":
            clauses.append("archived=0")
        elif store == UNIT:
            clauses.append("legacy_id IS NULL")
        if category in store.categories:
            clauses.append("category=?")
            params.append(category)
        query = q.strip().casefold().replace("ё", "е")
        # Сначала уникальные названия. Не вызываем Python-функцию на каждом движении.
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        rows = db.execute(f"SELECT DISTINCT name FROM {store.moves}{where}", params)

        def matches():
            for (name,) in rows:
                if not name:
                    continue
                title = name.casefold().replace("ё", "е")
                if query in title:
                    yield (not title.startswith(query), sort_key(name), name)

        names = [entry[2] for entry in nsmallest(12, matches())]
        return JSONResponse(names, headers={"Cache-Control": "no-store"})


    @router.get(path, response_class=HTMLResponse)
    def tech_warehouse_page(
        request: Request,
        category: str = "all",
        q: str = "",
        tab: str = "stock",
        page: int = 1,
        focus_ref: int = 0,
        size: str = "",
        db: sqlite3.Connection = Depends(get_db),
    ):
        user = get_session_user(request, db)
        if not user or not user_can(user, menu):
            return RedirectResponse(url="/registry" if user else "/login", status_code=303)

        can_edit = bool(user["role"] == "admin" or user_can(user, store.code + ".edit"))
        can_delete = bool(user["role"] == "admin" or user_can(user, store.code + ".delete"))
        status_html = (
            '<span class="dot admin"></span><span>Режим администратора</span>'
            if user["role"] == "admin"
            else f'<span class="dot user"></span><span>👤 {_esc(user["username"])}</span>'
        )

        preference = f"{store.code}_filters_{user['id']}"
        saved = request.cookies.get(preference, "").split(":")
        if not request.query_params and len(saved) == 3:
            section, state, sort = saved
            if section in map(str, range(len(store.categories))):
                category = store.categories[int(section)]
        else:
            state = request.query_params.get("level", "all")
            sort = request.query_params.get("sort", "name")
        if state not in LEVELS:
            state = "all"
        if sort.removeprefix("-") not in COLUMNS:
            sort = "name"
        if store == UNIT and "sheet" in request.query_params and category == "all":
            from config import WAREHOUSE_SHEET_LABELS
            category = WAREHOUSE_SHEET_LABELS.get(request.query_params["sheet"], {}).get("short", "all")
        if category not in store.categories:
            category = "all"
        if tab != "moves":
            tab = "stock"
        size = size or request.cookies.get(store.size_cookie,"20")
        if size not in ("20","50","all"):
            size = "20"
        where_clauses, params = [], []
        if store == UNIT:
            where_clauses.append("legacy_id IS NULL")
        if category in store.categories:
            where_clauses.append("category = ?")
            params.append(category)
        if q.strip():
            like = q.strip()
            where_clauses.append(f"({MATCH} OR issue_id = ?)")
            params.extend([like, like, like, like, like.removeprefix("№").strip()])

        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

        db.execute("BEGIN")
        counts, unit_totals = {}, {}
        if tab == "stock":
            rows = stock_rows(db, category, q, store=store, with_cards=True)
            counts, stock = stock_selection(rows, state)
            # Итоги по всей выборке до разбивки на страницы. Единицы не смешиваем.
            for row in stock:
                group = unit_totals.setdefault(row["unit"], dict(total_in=0, total_out=0, balance=0))
                for field in group:
                    group[field] += row[field]
            stock.sort(key=lambda r: sort_key(r["name"]), reverse=sort == "-name")
            column = sort.removeprefix("-")
            if column != "name":
                stock.sort(key=lambda r: sort_key(r[column] or "") if column in ("category","unit","location")
                           else r[column], reverse=sort.startswith("-"))
            total = len(stock)
        else:
            state = "all"
            prepare_search(db)
            # У одиночных движений отрицательный ключ, у выдач — общий номер.
            total = db.execute(f"""
                SELECT COUNT(DISTINCT COALESCE(issue_id, -id))
                FROM {store.moves} {where_sql}
            """, params).fetchone()[0]
        limit = max(total, 1) if size == "all" else int(size)
        pages = max(1, (total + limit - 1) // limit)
        if focus_ref and tab == "stock":
            page = next((i // limit + 1 for i, row in enumerate(stock) if row["ref"] == focus_ref), page)
        page = max(1, min(page, pages))
        offset = (page - 1) * limit
        moves = []
        if tab == "moves":
            # Сначала отбираем операции, затем загружаем их целиком, даже при поиске по одной строке.
            rows = db.execute(f"""
                WITH selected AS (
                    SELECT COALESCE(issue_id, -id) AS group_id, MAX(id) AS latest
                    FROM {store.moves} {where_sql}
                    GROUP BY COALESCE(issue_id, -id)
                    ORDER BY latest DESC LIMIT ? OFFSET ?
                )
                SELECT m.*, s.group_id FROM selected s
                JOIN {store.moves} m ON COALESCE(m.issue_id, -m.id)=s.group_id
                ORDER BY s.latest DESC, m.id
            """, [*params, limit, offset])
            groups = {}
            for row in rows:
                groups.setdefault(row["group_id"], []).append(row)
            moves = list(groups.values())

        visible = stock[offset:offset+limit] if tab=="stock" else []
        load_attachments(db, store, visible)
        count_date = last_count(db, store=store)
        active_count = _active_count(db, user)
        db.commit()
        can_count = user_can(user, store.code + ".inventory")
        can_report = can_count or user_can(user, store.code + ".reports")
        html = render_tech_warehouse_page(
            store=store, can_create=user_can(user,"warehouse.create") if store == UNIT else can_edit,
            can_count=can_count, can_report=can_report,
            count_date=count_date,
            active_count=active_count,
            stock=visible,
            state=state, sort=sort, preferences=preference, can_order=user_can(user, "menu.registry"),
            page=page, pages=pages, size=size, total=total,
            moves=moves,
            category=category,
            q=q,
            tab=tab,
            counts=counts, unit_totals=unit_totals,
            can_edit=can_edit,
            can_delete=can_delete,
            status_html=status_html,
            drawer_html=build_drawer(user, store.code),
            theme_init=THEME_INIT_SCRIPT,
            theme_js=THEME_JS,
            drawer_css=DRAWER_CSS,
            drawer_js=DRAWER_JS,
        )
        response = HTMLResponse(content=inject_pwa(html), headers={"Cache-Control": "no-store"})
        if tab == "stock" and ("sort" in request.query_params or "level" in request.query_params):
            section = store.categories.index(category) if category in store.categories else "all"
            response.set_cookie(preference, f"{section}:{state}:{sort}", max_age=31536000, samesite="lax", httponly=True)
        if request.query_params.get("size"):
            response.set_cookie(store.size_cookie,size,max_age=31536000,samesite="lax",httponly=True)
        return response


    def _write_note(db,user,ref,identity,old,new):
        new = new.strip()
        if len(new)>1000:
            raise HTTPException(422,"Максимум 1000 символов")
        if old!=new:
            set_note(db,identity,new, store=store)
            name,category,unit=identity
            audit(db,ref,"update",user,f"Комментарий [{category}] {name} ({unit}): {old or '—'} → {new or '—'}")


    @router.post(path + "/note")
    def save_note(request: Request, ref: int = Form(...), note: str = Form(""),
                  previous: str = Form(""), db: sqlite3.Connection = Depends(get_db)):
        user = get_session_user(request, db)
        if not user_can(user,menu) or not user_can(user,store.code + ".edit"):
            raise HTTPException(403,"Нет права редактировать склад")
        with db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(f"SELECT name,category,unit FROM {store.moves} WHERE id=? AND archived=0",(ref,)).fetchone()
            if not row:
                raise HTTPException(409,"Позиция изменилась. Обновите страницу.")
            identity=key(row)
            note_row = db.execute(f"SELECT note FROM {store.notes} WHERE name=? AND category=? AND unit=?",
                                  identity).fetchone()
            old = note_row[0] if note_row else ""
            if old!=previous.replace("\r\n","\n"):
                raise HTTPException(409,"Комментарий уже изменён. Обновите страницу перед сохранением.")
            new=note.replace("\r\n","\n").strip()
            _write_note(db,user,ref,identity,old,new)
        return {"note": new}


    @router.post(path + "/move")
    def add_tech_move(
        request: Request,
        name: str = Form(...),
        category: str = Form(store.categories[0]),
        operation: str = Form("in"),
        qty: float = Form(...),
        unit: str = Form("шт."),
        invoice: str = Form(""),
        serial_number: str = Form(""),
        comment: str = Form(""),
        item_note: str = Form(""),
        source_ref: int = Form(0),
        db: sqlite3.Connection = Depends(get_db),
    ):
        user = get_session_user(request, db)
        if not user_can(user, menu):
            raise HTTPException(403,"Нет доступа к складу")

        op = operation if operation in ("in", "out") else "in"
        clean_name = name.strip()
        clean_unit = unit.strip() or "шт."
        clean_qty = amount(qty)
        if not clean_name or not clean_qty or category not in store.categories:
            raise HTTPException(422, "Проверьте название, раздел и количество")
        db.execute("BEGIN IMMEDIATE")
        if source_ref and not db.execute(
            f"SELECT 1 FROM {store.moves} WHERE id=? AND archived=0 AND name=? AND category=? AND unit=?",
            (source_ref, clean_name, category, clean_unit)
        ).fetchone():
            raise HTTPException(409, "Позиция изменилась. Обновите страницу перед проведением движения.")
        exists = db.execute(f"SELECT 1 FROM {store.moves} WHERE archived=0 AND name=? AND category=? AND unit=?",
                            (clean_name, category, clean_unit)).fetchone()
        needed = "warehouse.create" if store == UNIT and not exists else store.code + ".edit"
        if not user_can(user, needed):
            raise HTTPException(403,"Нет права на эту операцию")
        if op == "out":
            require_balance(db, clean_name, category, clean_unit, clean_qty, store=store)
        clean_comment = comment.strip()
        identity=(clean_name,category,clean_unit)
        if item_note.strip() and exists:
            raise HTTPException(409,"Позиция уже существует. Измените комментарий в её строке. Движение не проведено.")

        cur = db.cursor()
        cur.execute(f"""
            INSERT INTO {store.moves}
            (category, month_label, name, invoice, serial_number, unit, qty, operation, comment, user_name)
            VALUES (?, 'Ручной ввод', ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            category, clean_name, invoice.strip(), serial_number.strip(),
            clean_unit, clean_qty, op, clean_comment, user["username"],
        ))
        if item_note.strip():
            _write_note(db,user,cur.lastrowid,identity,"",item_note.replace("\r\n","\n"))
        op_label = "Приход" if op == "in" else "Расход"
        sign = "+" if op == "in" else "-"
        note_part = f" ({clean_comment})" if clean_comment else ""
        audit(db, cur.lastrowid, "update", user, f"{op_label} [{category}]: {clean_name} {sign}{clean_qty:g} {clean_unit}{note_part}")
        db.commit()
        return RedirectResponse(url=path + f"#changed-{cur.lastrowid}", status_code=303)


    @router.post(path + "/delete/{move_id}")
    def delete_tech_move(move_id: int, request: Request, db: sqlite3.Connection = Depends(get_db)):
        user = get_session_user(request, db)
        if user and (user["role"] == "admin" or user_can(user, store.code + ".delete")):
            db.execute("BEGIN IMMEDIATE")
            old = db.execute(f"SELECT * FROM {store.moves} WHERE id = ?", (move_id,)).fetchone()
            if old and not old['archived'] and not old['adjustment']:
                db.execute(f"DELETE FROM {store.moves} WHERE id = ?", (move_id,))
                if not db.execute(f"SELECT 1 FROM {store.moves} WHERE archived=0 AND name=? AND category=? AND unit=?",key(old)).fetchone():
                    set_note(db,key(old),"", store=store)
                    remove_details(db, store, key(old))
                op_label = "Приход" if old["operation"] == "in" else "Расход"
                audit(db, move_id, "delete", user, f"Удалена запись ({op_label}): {old['name']} {old['qty']:g} {old['unit']}")
                db.commit()
        return RedirectResponse(url=path + "?tab=moves", status_code=303)


    @router.post(path + "/import")
    def import_tech_excel(
        request: Request,
        file: UploadFile = File(...),
        clear_existing: str = Form(""),
        db: sqlite3.Connection = Depends(get_db),
    ):
        user = get_session_user(request, db)
        if not user or not (user["role"] == "admin" or user_can(user, store.code + ".edit")):
            return RedirectResponse(url=path, status_code=303)

        if store == UNIT and not user_can(user,"warehouse.create"):
            raise HTTPException(403,"Нет права добавлять позиции")
        import openpyxl
        wb = openpyxl.load_workbook(file.file, data_only=True, read_only=True)
        try:
            return import_workbook(wb, clear_existing, db, user, file.filename)
        finally:
            wb.close()

    def import_workbook(wb, clear_existing, db, user, filename):

        if clear_existing == "1" and not user_can(user, store.code + ".delete"):
            raise HTTPException(403,"Нет права на очистку склада")
        # При разборе XLSX пишем только во временную таблицу текущего подключения.
        # Основную базу блокируем на запись лишь на время переноса готовых строк.
        db.execute("""CREATE TEMP TABLE pending_import(
            category, month_label, name, invoice, serial_number, unit, qty)""")
        imported_count = 0
        for sheet_name in wb.sheetnames:
            if store == TECH and sheet_name in SKIP_SHEETS:
                continue
            ws = wb[sheet_name]
            ws.reset_dimensions()  # Некоторые генераторы XLSX неверно указывают границы листа.
            section = " ".join(sheet_name.casefold().split())
            category = next((cat for cat in store.categories if cat.casefold()==section), store.categories[-1] if store==UNIT else store.categories[0])

            exported = store == UNIT and list(next(ws.iter_rows(max_row=1, max_col=6, values_only=True), ())) == [
                "Наименование", "Раздел", "Приход", "Расход", "Остаток", "Ед. изм."
            ]
            rows = ws.iter_rows(min_row=2, max_col=6 if exported else 5, values_only=True)
            for number, row in enumerate(rows, 2):
                if exported:
                    name, category, _, _, qty, unit = row
                    invoice = serial = ""
                else:
                    name, invoice, serial, unit, qty = row
                if all(value is None for value in row):
                    continue
                try:
                    if not name or not str(name).strip() or category not in store.categories:
                        raise ValueError
                    qty_val = float(str(qty).replace(",", ".").strip())
                    if store == UNIT:
                        amount(qty_val)
                except (ValueError, HTTPException):
                    if store == UNIT:
                        db.rollback()
                        raise HTTPException(422, f"Проверьте лист «{sheet_name}», строку {number}. Склад не изменён.")
                    continue

                db.execute("INSERT INTO pending_import VALUES(?,?,?,?,?,?,?)", (
                    category, sheet_name, str(name).strip(),
                    str(invoice).strip() if invoice else "",
                    str(serial).strip() if serial else "",
                    str(unit).strip() if unit else "шт.",
                    qty_val,
                ))
                imported_count += 1

        if not imported_count:
            db.rollback()
            raise HTTPException(422, "Нет строк для импорта. Склад не изменён.")
        db.commit()
        db.execute("BEGIN IMMEDIATE")
        if clear_existing == "1":
            if current_count(db, store):
                raise HTTPException(409, "Нельзя заменить склад во время инвентаризации.")
            db.execute(f"UPDATE {store.moves} SET archived=1 WHERE archived=0")
            db.execute(f"DELETE FROM {store.notes}")
            db.execute(f"DELETE FROM {store.photos}")
            db.execute(f"DELETE FROM {store.cards}")

        db.execute(f"""
            INSERT INTO {store.moves}
            (category, month_label, name, invoice, serial_number, unit, qty, operation, user_name)
            SELECT category, month_label, name, invoice, serial_number, unit, qty, 'in', ?
            FROM pending_import ORDER BY rowid
        """, (user["username"],))
        clr_txt = " (с очисткой старых)" if clear_existing == "1" else ""
        audit(db, None, "create", user, f"Импорт Excel «{filename}»: {imported_count} строк{clr_txt}")
        db.commit()
        return RedirectResponse(url=path, status_code=303)


    @router.post(path + "/inventory")
    def inventory_action(request: Request, data: dict, db: sqlite3.Connection = Depends(get_db)):
        user = get_session_user(request, db)
        required = store.code + ".delete" if data.get("op") == "remove" else store.code + ".inventory"
        if not user_can(user, menu) or not user_can(user, required):
            raise HTTPException(403, "Недостаточно прав")
        with db:
            db.execute("BEGIN IMMEDIATE")
            if data.get("op") == "start" and data.get("resume") is not None:
                current = _active_count(db, user)
                if not current or current["id"] != data["resume"]:
                    raise HTTPException(409, "Эта инвентаризация уже закрыта.")
            result = process(db, user, data, user_can(user,store.code + ".delete"), audit, store)
            if data.get("op") == "start":
                result["active_count"] = _active_count(db, user)
            return result


    @router.get(path + "/inventory/draft.xlsx")
    def draft_excel(request: Request, number: int, version: int,
                    db: sqlite3.Connection = Depends(get_db)):
        from fastapi.responses import Response
        from inventory_report import statement, excel
        user = get_session_user(request, db)
        if not user_can(user, menu) or not user_can(user, store.code + ".inventory"):
            raise HTTPException(403, "Недостаточно прав")
        row = db.execute(f"""SELECT c.*,u.username FROM {store.counts} c LEFT JOIN users u ON u.id=c.owner
                             WHERE c.id=? AND c.state='draft' AND c.version=?""", (number, version)).fetchone()
        if not row:
            raise HTTPException(409, "Черновик изменился или закрыт. Откройте его заново.")
        if row["owner"] != user["id"] and user["role"] != "admin":
            raise HTTPException(403, "Это черновик другого сотрудника.")
        report = statement(row, draft=True)
        content = excel(report, store, draft=True)
        with db:
            audit(db, number, "view", user, f"Выгрузка черновика №{number}, версия {version}")
        return Response(content, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f'attachment; filename="{slug}-draft-{number}-v{version}.xlsx"'})

    @router.get(path + "/reports")
    def count_report(request: Request, number: int = 0, xlsx: bool = False,
                     db: sqlite3.Connection = Depends(get_db)):
        from fastapi.responses import Response
        from inventory_report import statement, page, excel
        user = get_session_user(request, db)
        if not user_can(user,menu) or not any(
            user_can(user,permission) for permission in (store.code + ".inventory",store.code + ".reports")
        ):
            raise HTTPException(403,"Нет доступа к ведомостям")
        records=db.execute(f"SELECT id,finished FROM {store.counts} WHERE state='done' ORDER BY id DESC").fetchall()
        if not records:
            raise HTTPException(404,"Нет завершённых инвентаризаций")
        number=number or records[0]["id"]
        row=db.execute(f"""SELECT t.*,u.username FROM {store.counts} t LEFT JOIN users u ON u.id=t.owner
                          WHERE t.id=? AND t.state='done'""",(number,)).fetchone()
        if not row:
            raise HTTPException(404,"Ведомость не найдена")
        report=statement(row)
        headers={"Cache-Control":"no-store"}
        if xlsx:
            content=excel(report,store)
            headers["Content-Disposition"]=f'attachment; filename="inventory-{number}.xlsx"'
            response=Response(content,media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",headers=headers)
        else:
            response=HTMLResponse(page(report,records,number,store),headers=headers)
        with db:
            action="Выгрузка Excel" if xlsx else "Просмотр"
            audit(db,number,"view",user,f"{action} ведомости инвентаризации №{number}")
        return response

    return router


router = build_router(TECH)
