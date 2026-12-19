"""Режим Киоск (/kiosk) для планшета с логированием в audit_log."""

import sqlite3
from fastapi import Response, Request
from security import is_kiosk
from inventory import current_count, stock_rows, last_count, require_balance, amount
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from database import get_db
from templates.shared import DRAWER_CSS, THEME_INIT_SCRIPT
from templates.kiosk import render_kiosk_page


def require_terminal(request: Request):
    user = getattr(request.state, "kiosk_user", None)
    if not is_kiosk(user):
        raise HTTPException(403, "Требуется учётная запись киоска")
    return user


router = APIRouter(tags=["kiosk"], dependencies=[Depends(require_terminal)])


class KioskTake(BaseModel):
    name: str
    category: str = "основной"
    unit: str = "шт."
    qty: float
    user_name: str


@router.get("/kiosk", response_class=HTMLResponse)
def kiosk_page(db: sqlite3.Connection = Depends(get_db)):
    rows = db.execute(
        "SELECT username,role,permissions FROM users WHERE role != 'admin' ORDER BY username COLLATE NOCASE ASC"
    ).fetchall()
    users_list = [r["username"] for r in rows if not is_kiosk(dict(r))]
    html = render_kiosk_page(users_list, THEME_INIT_SCRIPT, DRAWER_CSS)
    return HTMLResponse(content=html, headers={"Cache-Control": "no-store"})


@router.get("/api/kiosk/inventory")
def kiosk_inventory(response: Response, db: sqlite3.Connection = Depends(get_db)):
    """Киоску нужны только номер пересчёта, имя и дата последней сверки."""
    response.headers["Cache-Control"] = "no-store"
    with db:
        db.execute("BEGIN")
        row = current_count(db)
        active = None
        if row:
            active = {
                "id": row["id"],
                "author": row["username"] or "Пользователь удалён",
            }
        return {"active": active, "finished": last_count(db)}


@router.get("/api/kiosk/items")
def kiosk_items(response: Response, db: sqlite3.Connection = Depends(get_db)):
    db.execute("BEGIN")
    response.headers["X-Inventory-Date"] = last_count(db)
    response.headers["Cache-Control"] = "no-store"
    result = [
        {k: r[k] for k in ("name", "unit", "category", "balance")}
        for r in stock_rows(db)
    ]
    db.commit()
    return result


@router.post("/api/kiosk/take")
def kiosk_take(
    data: KioskTake,
    terminal=Depends(require_terminal),
    db: sqlite3.Connection = Depends(get_db),
):
    name = data.name.strip()
    uname = data.user_name.strip()
    unit = data.unit.strip() or "шт."
    qty = amount(data.qty)
    if not name or not uname or qty <= 0:
        raise HTTPException(status_code=400, detail="Некорректные данные")

    db.execute("BEGIN IMMEDIATE")
    recipient = db.execute(
        "SELECT username,role,permissions FROM users WHERE username=? AND role='user'",
        (uname,),
    ).fetchone()
    if not recipient or is_kiosk(dict(recipient)):
        raise HTTPException(422, "Выберите сотрудника из списка")
    require_balance(db, name, data.category, unit, qty)
    cur = db.cursor()
    cur.execute(
        """
        INSERT INTO tech_warehouse_moves
        (category, month_label, name, invoice, serial_number, unit, qty, operation, comment, user_name)
        VALUES (?, 'Киоск (планшет)', ?, '', '', ?, ?, 'out', ?, ?)
    """,
        (data.category, name, unit, qty, f"Взял: {uname}", uname),
    )

    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    cur.execute(
        "INSERT INTO audit_log (entity_type, entity_id, action, user_id, user_name, details, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            "tech_warehouse",
            cur.lastrowid,
            "update",
            terminal["id"],
            terminal["username"],
            f"Киоск · Получатель {uname} — Расход [{data.category}]: {name} -{qty:g} {unit}",
            now,
        ),
    )
    db.commit()
    return {"status": "ok"}
