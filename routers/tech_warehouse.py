"""Склад ТЭЧ: учёт прихода/расхода, импорт/экспорт Excel и логирование в audit_log."""
import io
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


def _ensure_table(db: sqlite3.Connection) -> None:
    db.execute("""
        CREATE TABLE IF NOT EXISTS tech_warehouse_moves (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category TEXT NOT NULL,
            month_label TEXT NOT NULL DEFAULT 'Ручной ввод',
            name TEXT NOT NULL,
            invoice TEXT DEFAULT '',
            serial_number TEXT DEFAULT '',
            unit TEXT DEFAULT 'шт.',
            qty REAL NOT NULL,
            operation TEXT NOT NULL DEFAULT 'in',
            comment TEXT DEFAULT '',
            user_name TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    try:
        db.execute("ALTER TABLE tech_warehouse_moves ADD COLUMN user_name TEXT DEFAULT ''")
    except sqlite3.OperationalError:
        pass
    db.commit()


def _audit(db: sqlite3.Connection, entity_id, action: str, user, details: str) -> None:
    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    db.execute(
        "INSERT INTO audit_log (entity_type, entity_id, action, user_id, user_name, details, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("tech_warehouse", entity_id, action, (user or {}).get("id"), (user or {}).get("username") or "—", details, now),
    )


@router.get("/api/export/tech-warehouse")
def export_tech_warehouse(db: sqlite3.Connection = Depends(get_db)):
    _ensure_table(db)
    rows = db.execute("""
        SELECT name, category, unit,
            ROUND(SUM(CASE WHEN operation = 'in' THEN qty ELSE 0 END), 2) AS total_in,
            ROUND(SUM(CASE WHEN operation = 'out' THEN qty ELSE 0 END), 2) AS total_out,
            ROUND(SUM(CASE WHEN operation = 'in' THEN qty ELSE -qty END), 2) AS balance
        FROM tech_warehouse_moves
        GROUP BY name, category, unit
        ORDER BY category, name COLLATE NOCASE ASC
    """).fetchall()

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


@router.get("/uchet/tech-warehouse", response_class=HTMLResponse)
def tech_warehouse_page(
    request: Request,
    category: str = "all",
    q: str = "",
    tab: str = "stock",
    db: sqlite3.Connection = Depends(get_db),
):
    user = get_session_user(request, db)
    if not user or not user_can(user, "menu.tech_warehouse"):
        return RedirectResponse(url="/registry" if user else "/login", status_code=303)

    _ensure_table(db)
    can_edit = bool(user["role"] == "admin" or user_can(user, "tech_warehouse.edit"))
    can_delete = bool(user["role"] == "admin" or user_can(user, "tech_warehouse.delete"))
    status_html = (
        '<span class="dot admin"></span><span>Режим администратора</span>'
        if user["role"] == "admin"
        else f'<span class="dot user"></span><span>👤 {_esc(user["username"])}</span>'
    )

    where_clauses, params = [], []
    if category in ("основной", "31.40"):
        where_clauses.append("category = ?")
        params.append(category)
    if q.strip():
        like = f"%{q.strip()}%"
        where_clauses.append("(name LIKE ? OR invoice LIKE ? OR serial_number LIKE ? OR comment LIKE ?)")
        params.extend([like, like, like, like])

    where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

    stock = db.execute(f"""
        SELECT name, category, unit,
            ROUND(SUM(CASE WHEN operation = 'in' THEN qty ELSE 0 END), 2) AS total_in,
            ROUND(SUM(CASE WHEN operation = 'out' THEN qty ELSE 0 END), 2) AS total_out,
            ROUND(SUM(CASE WHEN operation = 'in' THEN qty ELSE -qty END), 2) AS balance
        FROM tech_warehouse_moves {where_sql}
        GROUP BY name, category, unit
        ORDER BY name COLLATE NOCASE ASC
    """, params).fetchall()

    moves = db.execute(f"""
        SELECT * FROM tech_warehouse_moves {where_sql}
        ORDER BY id DESC LIMIT 250
    """, params).fetchall()

    item_names = [
        r["name"]
        for r in db.execute("SELECT DISTINCT name FROM tech_warehouse_moves ORDER BY name COLLATE NOCASE ASC").fetchall()
    ]

    html = render_tech_warehouse_page(
        stock=stock,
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
    return HTMLResponse(content=inject_pwa(html), headers={"Cache-Control": "no-store"})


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
    db: sqlite3.Connection = Depends(get_db),
):
    user = get_session_user(request, db)
    if not user or not (user["role"] == "admin" or user_can(user, "tech_warehouse.edit")):
        return RedirectResponse(url="/uchet/tech-warehouse", status_code=303)

    _ensure_table(db)
    op = operation if operation in ("in", "out") else "in"
    clean_name = name.strip()
    clean_unit = unit.strip() or "шт."
    clean_qty = abs(qty)
    clean_comment = comment.strip()

    cur = db.cursor()
    cur.execute("""
        INSERT INTO tech_warehouse_moves
        (category, month_label, name, invoice, serial_number, unit, qty, operation, comment, user_name)
        VALUES (?, 'Ручной ввод', ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        category, clean_name, invoice.strip(), serial_number.strip(),
        clean_unit, clean_qty, op, clean_comment, user["username"],
    ))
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
        old = db.execute("SELECT * FROM tech_warehouse_moves WHERE id = ?", (move_id,)).fetchone()
        if old:
            db.execute("DELETE FROM tech_warehouse_moves WHERE id = ?", (move_id,))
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

    _ensure_table(db)
    content = await file.read()
    wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True)

    if clear_existing == "1":
        db.execute("DELETE FROM tech_warehouse_moves")

    imported_count = 0
    for sheet_name in wb.sheetnames:
        if sheet_name in SKIP_SHEETS:
            continue
        ws = wb[sheet_name]
        category = "31.40" if sheet_name == "31.40" else "основной"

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

    clr_txt = " (с очисткой старых)" if clear_existing == "1" else ""
    _audit(db, None, "create", user, f"Импорт Excel «{file.filename}»: {imported_count} строк{clr_txt}")
    db.commit()
    return RedirectResponse(url="/uchet/tech-warehouse", status_code=303)
