"""Склад ТЭЧ: учёт прихода/расхода, импорт/экспорт Excel и логирование в audit_log."""
import io
from fastapi import HTTPException
from inventory import key, notes_by_key, set_note
from inventory import current_count, CATEGORIES, MATCH, stock_rows, process, last_count, sort_key, amount, require_balance
import sqlite3
from datetime import datetime
from fastapi import APIRouter, Depends, Form, Request, UploadFile, File
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
import openpyxl
from openpyxl.styles import Font, PatternFill

from database import get_db
from security import get_session_user, user_can
from templates.shared import (
    DRAWER_CSS, DRAWER_JS, THEME_INIT_SCRIPT, THEME_JS, build_drawer, inject_pwa
)
from templates.tech_warehouse import render_tech_warehouse_page
from utils import _esc

router = APIRouter(tags=["tech_warehouse"])
SKIP_SHEETS = {"Лист1"}


def _audit(db: sqlite3.Connection, entity_id, action: str, user, details: str) -> None:
    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    db.execute(
        "INSERT INTO audit_log (entity_type, entity_id, action, user_id, user_name, details, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("tech_warehouse", entity_id, action, (user or {}).get("id"), (user or {}).get("username") or "—", details, now),
    )


@router.get("/api/export/tech-warehouse")
def export_tech_warehouse(db: sqlite3.Connection = Depends(get_db)):
    rows = stock_rows(db)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Склад ТЭЧ"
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
        headers={"Content-Disposition": "attachment; filename=tech_warehouse_export.xlsx"},
    )


def _active_count(db, user):
    row = current_count(db)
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


@router.get("/uchet/tech-warehouse/inventory/status")
def inventory_status(request: Request, db: sqlite3.Connection = Depends(get_db)):
    from fastapi.responses import JSONResponse
    user = get_session_user(request, db)
    if not user_can(user, "menu.tech_warehouse"):
        raise HTTPException(403, "Нет доступа к складу")
    return JSONResponse(_active_count(db, user), headers={"Cache-Control": "no-store"})


@router.get("/uchet/tech-warehouse", response_class=HTMLResponse)
def tech_warehouse_page(
    request: Request,
    category: str = "all",
    q: str = "",
    tab: str = "stock",
    page: int = 1,
    size: str = "",
    db: sqlite3.Connection = Depends(get_db),
):
    user = get_session_user(request, db)
    if not user or not user_can(user, "menu.tech_warehouse"):
        return RedirectResponse(url="/registry" if user else "/login", status_code=303)

    can_edit = bool(user["role"] == "admin" or user_can(user, "tech_warehouse.edit"))
    can_delete = bool(user["role"] == "admin" or user_can(user, "tech_warehouse.delete"))
    status_html = (
        '<span class="dot admin"></span><span>Режим администратора</span>'
        if user["role"] == "admin"
        else f'<span class="dot user"></span><span>👤 {_esc(user["username"])}</span>'
    )

    if category not in CATEGORIES:
        category = "all"
    if tab != "moves":
        tab = "stock"
    size = size or request.cookies.get("tech_size","20")
    if size not in ("20","50","all"):
        size = "20"
    where_clauses, params = [], []
    if category in CATEGORIES:
        where_clauses.append("category = ?")
        params.append(category)
    if q.strip():
        like = q.strip()
        where_clauses.append(f"({MATCH} OR issue_id = ?)")
        params.extend([like, like, like, like, like.removeprefix("№").strip()])

    where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

    db.execute("BEGIN")
    stock = stock_rows(db, category, q)

    notes = notes_by_key(db)
    for position in stock:
        position["note"] = notes.get(key(position),"")
    total = len(stock)
    if tab == "moves":
        # У одиночных движений отрицательный ключ, у выдач — общий номер.
        total = db.execute(f"""
            SELECT COUNT(DISTINCT COALESCE(issue_id, -id))
            FROM tech_warehouse_moves {where_sql}
        """, params).fetchone()[0]
    limit = max(total, 1) if size == "all" else int(size)
    pages = max(1, (total + limit - 1) // limit)
    page = max(1, min(page, pages))
    offset = (page - 1) * limit
    moves = []
    if tab == "moves":
        # Сначала отбираем операции, затем загружаем их целиком, даже при поиске по одной строке.
        rows = db.execute(f"""
            WITH selected AS (
                SELECT COALESCE(issue_id, -id) AS group_id, MAX(id) AS latest
                FROM tech_warehouse_moves {where_sql}
                GROUP BY COALESCE(issue_id, -id)
                ORDER BY latest DESC LIMIT ? OFFSET ?
            )
            SELECT m.*, s.group_id FROM selected s
            JOIN tech_warehouse_moves m ON COALESCE(m.issue_id, -m.id)=s.group_id
            ORDER BY s.latest DESC, m.id
        """, [*params, limit, offset])
        groups = {}
        for row in rows:
            groups.setdefault(row["group_id"], []).append(row)
        moves = list(groups.values())

    item_names = sorted({r[0] for r in db.execute(
        "SELECT DISTINCT name FROM tech_warehouse_moves WHERE archived=0")}, key=sort_key)

    can_count = user_can(user, "tech_warehouse.inventory")
    can_report = can_count or user_can(user, "tech_warehouse.reports")
    suggestions = [r[0] for r in db.execute(
        "SELECT DISTINCT name FROM tech_warehouse_moves WHERE (? OR archived=0) AND (?='all' OR category=?)",
        (tab=="moves",category,category))]
    html = render_tech_warehouse_page(
        can_count=can_count, can_report=can_report, suggestions=sorted(suggestions,key=sort_key),
        count_date=last_count(db),
        active_count=_active_count(db, user),
        stock=stock[offset:offset+limit] if tab=="stock" else [],
        page=page, pages=pages, size=size, total=total,
        moves=moves,
        item_names=item_names,
        category=category,
        q=q,
        tab=tab,
        total_positions=len(stock),
        total_in_sum=sum(r["total_in"] for r in stock),
        total_out_sum=sum(r["total_out"] for r in stock),
        total_balance_sum=sum(r["balance"] for r in stock),
        can_edit=can_edit,
        can_delete=can_delete,
        status_html=status_html,
        drawer_html=build_drawer(user, "tech_warehouse"),
        theme_init=THEME_INIT_SCRIPT,
        theme_js=THEME_JS,
        drawer_css=DRAWER_CSS,
        drawer_js=DRAWER_JS,
    )
    db.commit()  # Освобождаем чтение до записи visit_log в middleware.
    response = HTMLResponse(content=inject_pwa(html), headers={"Cache-Control": "no-store"})
    if request.query_params.get("size"):
        response.set_cookie("tech_size",size,max_age=31536000,samesite="lax",httponly=True)
    return response


def _write_note(db,user,ref,identity,old,new):
    new = new.strip()
    if len(new)>1000:
        raise HTTPException(422,"Максимум 1000 символов")
    if old!=new:
        set_note(db,identity,new)
        name,category,unit=identity
        _audit(db,ref,"update",user,f"Комментарий [{category}] {name} ({unit}): {old or '—'} → {new or '—'}")


@router.post("/uchet/tech-warehouse/note")
def save_note(request: Request, ref: int = Form(...), note: str = Form(""),
              previous: str = Form(""), db: sqlite3.Connection = Depends(get_db)):
    user = get_session_user(request, db)
    if not user_can(user,"menu.tech_warehouse") or not user_can(user,"tech_warehouse.edit"):
        raise HTTPException(403,"Нет права редактировать склад")
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT name,category,unit FROM tech_warehouse_moves WHERE id=? AND archived=0",(ref,)).fetchone()
        if not row:
            raise HTTPException(409,"Позиция изменилась. Обновите страницу.")
        identity=key(row)
        old=notes_by_key(db).get(identity,"")
        if old!=previous.replace("\r\n","\n"):
            raise HTTPException(409,"Комментарий уже изменён. Обновите страницу перед сохранением.")
        new=note.replace("\r\n","\n").strip()
        _write_note(db,user,ref,identity,old,new)
    return {"note": new}


@router.post("/uchet/tech-warehouse/move")
def add_tech_move(
    request: Request,
    name: str = Form(...),
    category: str = Form("основной"),
    operation: str = Form("in"),
    qty: float = Form(...),
    unit: str = Form("шт."),
    invoice: str = Form(""),
    serial_number: str = Form(""),
    comment: str = Form(""),
    item_note: str = Form(""),
    db: sqlite3.Connection = Depends(get_db),
):
    user = get_session_user(request, db)
    if not user or not (user["role"] == "admin" or user_can(user, "tech_warehouse.edit")):
        return RedirectResponse(url="/uchet/tech-warehouse", status_code=303)

    op = operation if operation in ("in", "out") else "in"
    clean_name = name.strip()
    clean_unit = unit.strip() or "шт."
    clean_qty = amount(qty)
    if not clean_name or not clean_qty or category not in CATEGORIES:
        raise HTTPException(422, "Проверьте название, раздел и количество")
    db.execute("BEGIN IMMEDIATE")
    if op == "out":
        require_balance(db, clean_name, category, clean_unit, clean_qty)
    clean_comment = comment.strip()
    identity=(clean_name,category,clean_unit)
    if item_note.strip() and db.execute("SELECT 1 FROM tech_warehouse_moves WHERE archived=0 AND name=? AND category=? AND unit=?",identity).fetchone():
        raise HTTPException(409,"Позиция уже существует. Измените комментарий в её строке. Движение не проведено.")

    cur = db.cursor()
    cur.execute("""
        INSERT INTO tech_warehouse_moves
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
    _audit(db, cur.lastrowid, "update", user, f"{op_label} [{category}]: {clean_name} {sign}{clean_qty:g} {clean_unit}{note_part}")
    db.commit()
    return RedirectResponse(url="/uchet/tech-warehouse", status_code=303)


@router.post("/uchet/tech-warehouse/delete/{move_id}")
def delete_tech_move(move_id: int, request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = get_session_user(request, db)
    if user and (user["role"] == "admin" or user_can(user, "tech_warehouse.delete")):
        db.execute("BEGIN IMMEDIATE")
        old = db.execute("SELECT * FROM tech_warehouse_moves WHERE id = ?", (move_id,)).fetchone()
        if old and not old['archived'] and not old['adjustment']:
            db.execute("DELETE FROM tech_warehouse_moves WHERE id = ?", (move_id,))
            if not db.execute("SELECT 1 FROM tech_warehouse_moves WHERE archived=0 AND name=? AND category=? AND unit=?",key(old)).fetchone():
                set_note(db,key(old),"")
            op_label = "Приход" if old["operation"] == "in" else "Расход"
            _audit(db, move_id, "delete", user, f"Удалена запись ({op_label}): {old['name']} {old['qty']:g} {old['unit']}")
            db.commit()
    return RedirectResponse(url="/uchet/tech-warehouse?tab=moves", status_code=303)


@router.post("/uchet/tech-warehouse/import")
async def import_tech_excel(
    request: Request,
    file: UploadFile = File(...),
    clear_existing: str = Form(""),
    db: sqlite3.Connection = Depends(get_db),
):
    user = get_session_user(request, db)
    if not user or not (user["role"] == "admin" or user_can(user, "tech_warehouse.edit")):
        return RedirectResponse(url="/uchet/tech-warehouse", status_code=303)

    content = await file.read()
    wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True)

    if clear_existing == "1":
        if not user_can(user, "tech_warehouse.delete"):
            raise HTTPException(403,"Нет права на очистку склада")
        db.execute("UPDATE tech_warehouse_moves SET archived=1 WHERE archived=0")
        db.execute("DELETE FROM tech_item_notes")

    imported_count = 0
    for sheet_name in wb.sheetnames:
        if sheet_name in SKIP_SHEETS:
            continue
        ws = wb[sheet_name]
        section = " ".join(sheet_name.casefold().split())
        category = section if section in CATEGORIES else "основной"

        for row in ws.iter_rows(min_row=2, max_col=5, values_only=True):
            name, invoice, serial, unit, qty = row
            if not name or qty is None:
                continue
            try:
                qty_val = float(str(qty).replace(",", ".").strip())
            except ValueError:
                continue

            db.execute("""
                INSERT INTO tech_warehouse_moves
                (category, month_label, name, invoice, serial_number, unit, qty, operation, user_name)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'in', ?)
            """, (
                category, sheet_name, str(name).strip(),
                str(invoice).strip() if invoice else "",
                str(serial).strip() if serial else "",
                str(unit).strip() if unit else "шт.",
                qty_val, user["username"],
            ))
            imported_count += 1

    if not imported_count:
        db.rollback()
        raise HTTPException(422, "Нет строк для импорта. Склад не изменён.")
    clr_txt = " (с очисткой старых)" if clear_existing == "1" else ""
    _audit(db, None, "create", user, f"Импорт Excel «{file.filename}»: {imported_count} строк{clr_txt}")
    db.commit()
    return RedirectResponse(url="/uchet/tech-warehouse", status_code=303)


@router.post("/uchet/tech-warehouse/inventory")
def inventory_action(request: Request, data: dict, db: sqlite3.Connection = Depends(get_db)):
    user = get_session_user(request, db)
    required = "tech_warehouse.delete" if data.get("op") == "remove" else "tech_warehouse.inventory"
    if not user_can(user, "menu.tech_warehouse") or not user_can(user, required):
        raise HTTPException(403, "Недостаточно прав")
    with db:
        db.execute("BEGIN IMMEDIATE")
        if data.get("op") == "start" and data.get("resume") is not None:
            current = _active_count(db, user)
            if not current or current["id"] != data["resume"]:
                raise HTTPException(409, "Эта инвентаризация уже закрыта.")
        result = process(db, user, data, user_can(user,"tech_warehouse.delete"), _audit)
        if data.get("op") == "start":
            result["active_count"] = _active_count(db, user)
        return result


@router.get("/uchet/tech-warehouse/reports")
def count_report(request: Request, number: int = 0, xlsx: bool = False,
                 db: sqlite3.Connection = Depends(get_db)):
    from fastapi.responses import Response
    from inventory_report import statement, page, excel
    user = get_session_user(request, db)
    if not user_can(user,"menu.tech_warehouse") or not any(
        user_can(user,permission) for permission in ("tech_warehouse.inventory","tech_warehouse.reports")
    ):
        raise HTTPException(403,"Нет доступа к ведомостям")
    records=db.execute("SELECT id,finished FROM tech_counts WHERE state='done' ORDER BY id DESC").fetchall()
    if not records:
        raise HTTPException(404,"Нет завершённых инвентаризаций")
    number=number or records[0]["id"]
    row=db.execute("""SELECT t.*,u.username FROM tech_counts t LEFT JOIN users u ON u.id=t.owner
                      WHERE t.id=? AND t.state='done'""",(number,)).fetchone()
    if not row:
        raise HTTPException(404,"Ведомость не найдена")
    report=statement(row)
    headers={"Cache-Control":"no-store"}
    if xlsx:
        content=excel(report)
        headers["Content-Disposition"]=f'attachment; filename="inventory-{number}.xlsx"'
        response=Response(content,media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",headers=headers)
    else:
        response=HTMLResponse(page(report,records,number),headers=headers)
    with db:
        action="Выгрузка Excel" if xlsx else "Просмотр"
        _audit(db,number,"view",user,f"{action} ведомости инвентаризации №{number}")
    return response
