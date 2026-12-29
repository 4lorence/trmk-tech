"""Режим Киоск (/kiosk) для планшета с логированием в audit_log."""

import hashlib
import json
import sqlite3
from typing import Optional
from uuid import UUID
from fastapi import Response, Request
from security import is_kiosk, staff_names, session_key
from kiosk_scan import finish_scan, has_scans
from inventory import current_count, stock_rows, last_count, count_summary, require_balance, amount
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel

from database import get_db
from templates.shared import DRAWER_CSS, THEME_INIT_SCRIPT
from templates.kiosk import render_kiosk_page, KIOSK_VERSION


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
    model_id: Optional[int] = None
    set_size: Optional[int] = None


class KioskTake(TakeLine):
    request_id: Optional[UUID] = None
    user_name: str


class Basket(BaseModel):
    request_id: Optional[UUID] = None
    user_name: str
    items: list[TakeLine]
    scan_id: Optional[int] = None
    scan_revision: Optional[int] = None


@router.get("/kiosk", response_class=HTMLResponse)
def kiosk_page(terminal=Depends(require_terminal), db: sqlite3.Connection = Depends(get_db)):
    users_list = staff_names(db, "kiosk")
    html = render_kiosk_page(users_list, THEME_INIT_SCRIPT, DRAWER_CSS, terminal["id"])
    return HTMLResponse(content=html, headers={"Cache-Control": "no-store"})


@router.get("/api/kiosk/inventory")
def kiosk_inventory(request: Request, response: Response, recipients: bool = False, db: sqlite3.Connection = Depends(get_db)):
    """Статус пересчёта и, по запросу терминала, актуальные имена получателей."""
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
        summary = count_summary(db)
        status = {"active": active, "finished": summary["full"]}
        if summary["caption"]:
            status["caption"] = summary["caption"]
        if recipients:
            status["has_scans"] = has_scans(db, session_key(request))
            status["recipients"] = staff_names(db, "kiosk")
            visible = set(status["recipients"])
            photos = db.execute("""SELECT u.id, u.username FROM users u JOIN admin_profiles p
                                   ON u.id=p.uid WHERE p.avatar IS NOT NULL""")
            status["photos"] = {name: uid for uid, name in photos if name in visible}
        return status


@router.get("/api/kiosk/recipient-photo/{uid}")
def recipient_photo(uid: int, db: sqlite3.Connection = Depends(get_db)):
    with db:
        db.execute("BEGIN")
        photo = db.execute("""SELECT username,avatar FROM users u JOIN admin_profiles p
                              ON u.id=p.uid WHERE u.id=? AND avatar IS NOT NULL""", (uid,)).fetchone()
        if not photo or photo["username"] not in staff_names(db, "kiosk"):
            raise HTTPException(404, "Фото недоступно")
        return Response(photo["avatar"], media_type="image/jpeg", headers={"Cache-Control": "private, no-store"})


@router.get("/api/kiosk/items")
def kiosk_items(request: Request, db: sqlite3.Connection = Depends(get_db)):
    db.execute("BEGIN")
    token = db.execute("SELECT token FROM kiosk_catalog_version WHERE id=1").fetchone()[0]
    etag = f'W/"stock-v3-{token}"'
    headers = {"X-Kiosk-Version": KIOSK_VERSION, "ETag": etag, "Cache-Control": "no-store"}
    if request.headers.get("if-none-match") == etag:
        db.commit()
        return Response(status_code=304, headers=headers)
    headers["X-Inventory-Date"] = last_count(db)
    result = stock_rows(db, balances_only=True)
    for row in db.execute("""SELECT id,title,as_set,set_size,issued,made-issued AS remaining,(made-issued)/set_size AS balance FROM print_models
                             WHERE archived=0 ORDER BY title,id"""):
        result.append(dict(model_id=row['id'], set_size=row['set_size'], name=row['title'], category='3D-печать',
                           unit='компл.' if row['as_set'] else 'шт.', balance=row['balance'],
                           issued=row['issued'], remaining=row['remaining']))
    db.commit()
    return JSONResponse(result, headers=headers)


@router.post("/api/kiosk/take")
def kiosk_take(
    data: KioskTake,
    terminal=Depends(require_terminal),
    db: sqlite3.Connection = Depends(get_db),
):
    return issue(db, terminal, data.user_name, [data], data.request_id)


@router.post("/api/kiosk/basket")
def kiosk_basket(
    request: Request, data: Basket,
    terminal=Depends(require_terminal),
    db: sqlite3.Connection = Depends(get_db),
):
    scan = None
    if data.scan_id is not None:
        if data.request_id is None or data.scan_revision is None:
            raise HTTPException(422, "Обновите корзину телефона.")
        scan = (session_key(request), data.scan_id, data.scan_revision)
    return issue(db, terminal, data.user_name, data.items, data.request_id, scan)


@router.post("/api/kiosk/resolve/{request_id}")
def resolve_issue(request_id: UUID, terminal=Depends(require_terminal), db: sqlite3.Connection = Depends(get_db)):
    """Сверка после обрыва связи. Никогда не инициирует выдачу."""
    key = (terminal["id"], request_id.hex)
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("INSERT OR IGNORE INTO kiosk_requests(terminal_id,request_id) VALUES(?,?)", key)
        number = db.execute(
            "SELECT issue_id FROM kiosk_requests WHERE terminal_id=? AND request_id=?", key
        ).fetchone()[0]
    return {"status": "ok" if number is not None else "cancelled", "id": number}


def _group_lines(lines):
    if not lines:
        raise HTTPException(422, "Корзина пуста")
    positions, prints = {}, {}
    for line in lines:
        key = (line.name.strip(), line.category, line.unit.strip() or "шт.")
        qty = amount(line.qty)
        if line.model_id is not None or line.category == "3D-печать":
            if not line.model_id or line.category != "3D-печать":
                raise HTTPException(422, "Обновите страницу киоска и выберите 3D-изделие заново. Списания не было.")
            if line.model_id in prints:
                raise HTTPException(422, "Изделие повторяется в корзине. Укажите количество в одной строке.")
            if qty <= 0 or qty != int(qty):
                raise HTTPException(422, "Выберите целое количество изделий или комплектов")
            prints[line.model_id] = (key[0], key[2], int(qty), line.set_size)
            continue
        if not key[0] or qty <= 0 or key in positions:
            raise HTTPException(422, "Проверьте количество и повторы позиций")
        positions[key] = qty
    return positions, prints


def _record_issue(db, terminal, uname, positions, prints, *, phone=False):
    """Общая проводка в открытой транзакции. Получатель проверяется перед записью."""
    source = "С телефона" if phone else "Киоск (планшет)"
    actor = "С телефона" if phone else "Киоск"
    if uname not in staff_names(db, "kiosk"):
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
            VALUES (?, ?, ?, '', '', ?, ?, 'out', ?, ?, ?, ?)""",
            (category, source, name, unit, qty, f"Взял: {uname}", uname, first_id, now),
        )
        if first_id is None:
            first_id = cur.lastrowid
            db.execute("UPDATE tech_warehouse_moves SET issue_id=id WHERE id=?", (first_id,))
        db.execute(
            """INSERT INTO audit_log
            (entity_type, entity_id, action, user_id, user_name, details, created_at)
            VALUES ('tech_warehouse', ?, 'update', ?, ?, ?, ?)""",
            (cur.lastrowid, terminal["id"], terminal["username"],
             f"{actor} · Выдача №{first_id} · Получатель {uname} — Расход [{category}]: {name} -{qty:g} {unit}",
             now),
        )
    # У смешанной корзины общий номер. Отрицательные номера зарезервированы
    # для выдач без движений ТЭЧ и отображаются как 3D-номер.
    for mid, (name, unit, qty, expected_size) in prints.items():
        # Коэффициент берём из карточки внутри текущей транзакции.
        model = db.execute("SELECT set_size FROM print_models WHERE id=?", (mid,)).fetchone()
        if model is None:
            raise HTTPException(409, "Изделие недоступно.")
        parts = model["set_size"]
        if (expected_size if expected_size is not None else 1) != parts:
            raise HTTPException(409, f"«{name}» — проверьте размер комплекта. Обновите киоск и выберите изделие заново.")
        pieces = qty * parts
        changed = db.execute("""UPDATE print_models SET issued=issued+?
            WHERE id=? AND title=? AND archived=0 AND made-issued>=?
            AND CASE WHEN as_set THEN 'компл.' ELSE 'шт.' END=?""", (pieces, mid, name, pieces, unit))
        if not changed.rowcount:
            raise HTTPException(409, f"«{name}» — изделие изменено или недостаточно остатка.")
        ref = db.execute("""INSERT INTO print_issues(model_id,receipt,qty,unit,recipient,issued_at,set_size)
            VALUES(?,?,?,?,?,?,?)""", (mid, first_id, qty, unit, uname, now, parts)).lastrowid
        if first_id is None:
            first_id = -ref
            db.execute("UPDATE print_issues SET receipt=? WHERE id=?", (first_id, ref))
        breakdown = f" ({qty} × {parts} = {pieces} шт.)" if parts > 1 else ""
        number = first_id if first_id > 0 else f"3D{-first_id}"
        db.execute("""INSERT INTO audit_log
            (entity_type, entity_id, action, user_id, user_name, details, created_at)
            VALUES ('model', ?, 'update', ?, ?, ?, ?)""",
            (mid, terminal["id"], terminal["username"],
             f"{actor} · Выдача №{number} · Получатель {uname} — {name} −{qty} {unit}{breakdown}", now))
    return first_id


def issue_from_phone(db, recipient, items):
    # В этом режиме имя выбрано из списка, вход от имени получателя не производился.
    positions, prints = _group_lines([TakeLine(**item) for item in items])
    return _record_issue(db, {"id": None, "username": "TRMK Scan"}, recipient, positions, prints, phone=True)


def issue(db, terminal, username, lines, request_id=None, scan=None):
    uname = username.strip()
    positions, prints = _group_lines(lines)
    with db:
        db.execute("BEGIN IMMEDIATE")
        if request_id:
            token = (terminal["id"], request_id.hex)
            identity = [uname, sorted(positions.items())]
            if prints:
                identity.append(sorted(prints.items()))
            if scan:
                identity.append(scan)
            canonical = json.dumps(identity)
            fingerprint = hashlib.sha256(canonical.encode()).hexdigest()
            previous = db.execute(
                "SELECT issue_id,fingerprint FROM kiosk_requests WHERE terminal_id=? AND request_id=?", token
            ).fetchone()
            if previous:
                if previous[0] is None or previous[1] != fingerprint:
                    raise HTTPException(409, "Запрос отменён или состав выдачи изменился.")
                return {"status": "ok", "count": len(positions) + len(prints), "id": previous[0]}

        # Статус корзины и расход фиксируются одной транзакцией, включая смешанные выдачи.
        if scan:
            finish_scan(db, scan, positions, prints, terminal)
        first_id = _record_issue(db, terminal, uname, positions, prints)
        if request_id:
            db.execute(
                "INSERT INTO kiosk_requests(terminal_id,request_id,issue_id,fingerprint) VALUES(?,?,?,?)",
                (*token, first_id, fingerprint),
            )
    return {"status": "ok", "count": len(positions) + len(prints), "id": first_id}
