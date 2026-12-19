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


class TakeLine(BaseModel):
    name: str
    category: str = "основной"
    unit: str = "шт."
    qty: float


class KioskTake(TakeLine):
    user_name: str


class Basket(BaseModel):
    user_name: str
    items: list[TakeLine]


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
    return issue(db, terminal, data.user_name, [data])


@router.post("/api/kiosk/basket")
def kiosk_basket(
    data: Basket,
    terminal=Depends(require_terminal),
    db: sqlite3.Connection = Depends(get_db),
):
    return issue(db, terminal, data.user_name, data.items)


def issue(db, terminal, username, lines):
    uname = username.strip()
    if not lines:
        raise HTTPException(422, "Корзина пуста")
    positions = {}
    for line in lines:
        key = (line.name.strip(), line.category, line.unit.strip() or "шт.")
        qty = amount(line.qty)
        if not key[0] or qty <= 0 or key in positions:
            raise HTTPException(422, "Проверьте количество и повторы позиций")
        positions[key] = qty

    with db:
        db.execute("BEGIN IMMEDIATE")
        recipient = db.execute(
            "SELECT username,role,permissions FROM users WHERE username=? AND role='user'",
            (uname,),
        ).fetchone()
        if not recipient or is_kiosk(dict(recipient)):
            raise HTTPException(422, "Выберите сотрудника из списка")

        for (name, category, unit), qty in positions.items():
            try:
                require_balance(db, name, category, unit, qty)
            except HTTPException as error:
                raise HTTPException(error.status_code, f"{name} ({category}): {error.detail}") from error

        now = datetime.now().strftime("%d.%m.%Y %H:%M")
        first_id = None
        for (name, category, unit), qty in positions.items():
            cur = db.execute(
                """INSERT INTO tech_warehouse_moves
                (category, month_label, name, invoice, serial_number, unit, qty, operation, comment, user_name, issue_id, issued_at)
                VALUES (?, 'Киоск (планшет)', ?, '', '', ?, ?, 'out', ?, ?, ?, ?)""",
                (category, name, unit, qty, f"Взял: {uname}", uname, first_id, now),
            )
            if first_id is None:
                first_id = cur.lastrowid
                db.execute("UPDATE tech_warehouse_moves SET issue_id=id WHERE id=?", (first_id,))
            db.execute(
                """INSERT INTO audit_log
                (entity_type, entity_id, action, user_id, user_name, details, created_at)
                VALUES ('tech_warehouse', ?, 'update', ?, ?, ?, ?)""",
                (cur.lastrowid, terminal["id"], terminal["username"],
                 f"Киоск · Выдача №{first_id} · Получатель {uname} — Расход [{category}]: {name} -{qty:g} {unit}",
                 now),
            )
    return {"status": "ok", "count": len(positions), "id": first_id}
