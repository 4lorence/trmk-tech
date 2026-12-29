"""Два режима сканирования. С телефона по этикетке или с передачей на киоск."""
import asyncio
import json
import re
import secrets
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from threading import Lock
from typing import Literal, Optional
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field

from config import DB_NAME
from database import get_db
from kiosk_scan import (DIRECT, EXPIRED, MAX_PHONES, PAIR_SECONDS, PHONE_IDLE, STALE,
                        audit, edit_cart, identity, labelled_item, owned, scan_list,
                        snapshot, transition, verified)
from routers.kiosk import issue_from_phone, require_terminal
from security import get_session_user, is_kiosk, session_key, staff_names, token_key
from stock_labels import public_origin, qr_encoder, qr_matrix

router = APIRouter(tags=["scan"])
PHONE_PATHS = frozenset({
    ("GET", "/scan"), ("GET", "/scan/jsQR.js"),
    ("POST", "/api/scan/start"), ("GET", "/api/scan/recipients"), ("POST", "/api/scan/checkout"),
    ("POST", "/api/scan/connect"), ("GET", "/api/scan/state"), ("POST", "/api/scan/cart"),
})
ROOT = Path(__file__).resolve().parents[1]
SHELL = (ROOT / "templates/scan.html").read_text(encoding="utf-8").replace(
    "__STYLE__", (ROOT / "static/scan.css").read_text(encoding="utf-8")).replace(
    "__SCRIPT__", (ROOT / "static/js/scan.js").read_text(encoding="utf-8"))


class Pair(BaseModel):
    invite: str = Field(max_length=64)


class FirstLabel(BaseModel):
    kind: Literal["tech", "model"]
    label: str = Field(min_length=32, max_length=32)


class Checkout(BaseModel, extra="forbid"):
    revision: int = Field(ge=1)
    recipient: str = Field(min_length=1, max_length=256)


class Edit(BaseModel):
    revision: int = Field(ge=0)
    action: Literal["scan", "set", "remove", "cancel", "ready", "resume"]
    label: str = Field(default="", max_length=32)
    qty: Optional[float] = None


class TerminalAction(BaseModel):
    revision: int = Field(ge=0)
    action: Literal["take", "cancel", "dismiss", "release"]


def phone_key(request: Request):
    value = request.headers.get("authorization", "")
    if not re.fullmatch("Bearer [0-9a-f]{64}", value):
        raise HTTPException(401, EXPIRED)
    return token_key(value[7:])


def by_phone(db, key):
    row = db.execute("SELECT * FROM kiosk_scans WHERE phone=?", (key,)).fetchone()
    return row, verified(db, row)


@router.get("/scan", response_class=HTMLResponse)
def scanner():
    return HTMLResponse(SHELL, headers={"Content-Security-Policy":
        "default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'unsafe-inline'; "
        "connect-src 'self'; media-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"})


@router.get("/scan/jsQR.js")
def reader():
    return FileResponse(ROOT / "static/vendor/jsQR/jsQR.js", media_type="text/javascript")


@router.post("/api/kiosk/scan/invite")
def invite(request: Request, terminal=Depends(require_terminal), db=Depends(get_db)):
    origin = public_origin(request)
    if request.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
        raise HTTPException(403, "Откройте QR-код на киоске.")
    address = urlsplit(origin)
    if address.scheme != "https" and address.hostname not in ("localhost", "127.0.0.1", "::1"):
        raise HTTPException(422, "Для камеры телефона откройте киоск по HTTPS.")
    owner = session_key(request)
    secret = secrets.token_urlsafe(24)
    # Фрагмент ссылки не отправляется в запросе на страницу и не попадает в журнал.
    matrix = qr_matrix(origin + "/scan#" + secret, qr_encoder())
    now = int(time.time())
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""DELETE FROM kiosk_scans WHERE expires<=? OR (owner=? AND state='invite')
                      OR (owner<>? AND NOT EXISTS (SELECT 1 FROM admin_sessions WHERE token=kiosk_scans.owner))""",
                   (now, owner, DIRECT))
        if len(scan_list(db, owner)) >= MAX_PHONES:
            raise HTTPException(409, "Подключено 8 телефонов. Сначала завершите одну из выдач.")
        sid = db.execute("""INSERT INTO kiosk_scans(owner,invite,state,expires)
                         VALUES(?,?,'invite',?)""", (owner, token_key(secret), now + PAIR_SECONDS)).lastrowid
    return dict(id=sid, matrix=matrix, seconds=PAIR_SECONDS)


@router.get("/api/kiosk/scan")
def baskets(request: Request, terminal=Depends(require_terminal), db=Depends(get_db)):
    return scan_list(db, session_key(request))


@router.post("/api/kiosk/scan/{sid}")
def control(sid: int, data: TerminalAction, request: Request,
            terminal=Depends(require_terminal), db=Depends(get_db)):
    owner = session_key(request)
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = owned(db, owner, sid, data.revision)
        items = snapshot(row)["items"]
        state = row["state"]
        if data.action == "dismiss" and state == "invite":
            db.execute("DELETE FROM kiosk_scans WHERE id=?", (sid,))
            return {"status": "ok"}
        if data.action == "take" and state in ("live", "ready", "taken") and items:
            row = transition(db, row, "taken", items)
            audit(db, terminal, sid, "Корзина открыта на киоске")
        elif data.action == "release" and state == "taken":
            row = transition(db, row, "live", items)
            audit(db, terminal, sid, "Возвращена на телефон")
        elif data.action == "cancel" and state in ("live", "ready", "taken"):
            row = transition(db, row, "cancelled", [])
            audit(db, terminal, sid, "Отключена на киоске")
        else:
            raise HTTPException(409, STALE)
    changed(owner)
    return snapshot(row)


@router.post("/api/scan/start")
def start_from_label(data: FirstLabel, request: Request, db=Depends(get_db)):
    """Никакой выдачи при переходе по ссылке. В корзину попадают только действующие этикетки."""
    key = phone_key(request)
    item = labelled_item(db, data.label)
    if bool(item.get("model_id")) != (data.kind == "model"):
        raise HTTPException(404, "Проверьте этикетку.")
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM kiosk_scans WHERE phone=?", (key,)).fetchone()
        if row:
            # При потере первого ответа не добавляем ту же позицию дважды.
            if row["owner"] != DIRECT or row["expires"] <= time.time():
                raise HTTPException(410, EXPIRED)
            return snapshot(row)
        now = int(time.time())
        db.execute("DELETE FROM kiosk_scans WHERE expires<=?", (now,))
        db.execute("""INSERT INTO kiosk_scans(owner,phone,state,expires)
                      VALUES(?,?,'live',?)""", (DIRECT, key, now + PHONE_IDLE))
        row = db.execute("SELECT * FROM kiosk_scans WHERE phone=?", (key,)).fetchone()
        return snapshot(edit_cart(db, row, Edit(action="scan", label=data.label, revision=0)))


def direct_cart(db, key):
    row, _ = by_phone(db, key)
    if row["owner"] != DIRECT:
        raise HTTPException(403, "Завершите эту выдачу на киоске.")
    return row


def checked_items(db, row):
    items = json.loads(row["items"])
    if row["state"] != "live" or not items:
        raise HTTPException(409, "Нет активной корзины с позициями.")
    for item in items:
        try:
            current = labelled_item(db, item["label"])
        except HTTPException as error:
            raise HTTPException(409, f"«{item['name']}» больше недоступно. Уберите позицию.") from error
        if identity(item) != identity(current):
            raise HTTPException(409, f"«{item['name']}» изменилось. Уберите позицию и отсканируйте заново.")
        if current["balance"] < item["qty"]:
            raise HTTPException(409, f"«{item['name']}» — недостаточно остатка. Измените количество.")
    return items


@router.get("/api/scan/recipients")
def recipients(request: Request, db=Depends(get_db)):
    # Только имена, доступные в киоске. Данные профилей и каталог не передаются.
    with db:
        db.execute("BEGIN")
        row = direct_cart(db, phone_key(request))
        checked_items(db, row)
        return {"recipients": staff_names(db, "kiosk"), "revision": row["revision"]}


@router.post("/api/scan/checkout")
def checkout(data: Checkout, request: Request, db=Depends(get_db)):
    key = phone_key(request)
    direct_cart(db, key)
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = direct_cart(db, key)
        # Одна корзина — одна выдача. Повтор после обрыва возвращает уже созданный номер.
        if row["state"] == "done":
            return snapshot(row)
        if row["revision"] != data.revision:
            raise HTTPException(409, STALE)
        items = checked_items(db, row)
        receipt = issue_from_phone(db, data.recipient, items)
        db.execute("UPDATE kiosk_scans SET receipt=? WHERE id=?", (receipt, row["id"]))
        return snapshot(transition(db, row, "done", []))


@router.post("/api/scan/connect")
def connect(pair: Pair, request: Request, db=Depends(get_db)):
    key = phone_key(request)
    invite_key = token_key(pair.invite)
    if not db.execute("SELECT 1 FROM kiosk_scans WHERE invite=? AND expires>?", (invite_key, int(time.time()))).fetchone():
        raise HTTPException(410, EXPIRED)
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM kiosk_scans WHERE invite=?", (invite_key,)).fetchone()
        terminal = verified(db, row)
        # Повтор того же запроса после обрыва допустим только с ключом первого телефона.
        if row["phone"] == key:
            return snapshot(row)
        if row["state"] != "invite" or db.execute("SELECT 1 FROM kiosk_scans WHERE phone=?", (key,)).fetchone():
            raise HTTPException(410, EXPIRED)
        db.execute("UPDATE kiosk_scans SET phone=? WHERE id=?", (key, row["id"]))
        row = transition(db, row, "live", [])
        audit(db, terminal, row["id"], "Телефон подключён")
    changed(row["owner"])
    return snapshot(row)


@router.get("/api/scan/state")
def state(request: Request, db=Depends(get_db)):
    row, _ = by_phone(db, phone_key(request))
    return snapshot(row)


@router.post("/api/scan/cart")
def change(op: Edit, request: Request, db=Depends(get_db)):
    key = phone_key(request)
    # Не берём блокировку записи для неизвестных ключей.
    if not db.execute("SELECT 1 FROM kiosk_scans WHERE phone=? AND expires>?", (key, int(time.time()))).fetchone():
        raise HTTPException(410, EXPIRED)
    with db:
        db.execute("BEGIN IMMEDIATE")
        row, terminal = by_phone(db, key)
        row = edit_cart(db, row, op)
        if terminal and op.action == "cancel":
            audit(db, terminal, row["id"], "Отключена на телефоне")
    if terminal:
        changed(row["owner"])
    return snapshot(row)


# Сокет передаёт лишь сигнал обновления. Права и состав корзин всегда проверяет
# HTTP API. Обычная синхронизация киоска работает и с несколькими процессами.
_listeners = {}
_lock = Lock()


def changed(owner):
    with _lock:
        for event, loop in _listeners.get(owner, {}).items():
            if not loop.is_closed():
                loop.call_soon_threadsafe(event.set)


def authorized(ws):
    with closing(sqlite3.connect(DB_NAME)) as db:
        db.row_factory = sqlite3.Row
        return is_kiosk(get_session_user(ws, db))


@router.websocket("/api/kiosk/scan/live")
async def live(ws: WebSocket):
    origin = ws.headers.get("origin")
    if (origin and urlsplit(origin).netloc != ws.headers.get("host")) or not await asyncio.to_thread(authorized, ws):
        await ws.close(code=1008)
        return
    owner = session_key(ws)
    await ws.accept()
    event = asyncio.Event()
    with _lock:
        _listeners.setdefault(owner, {})[event] = asyncio.get_running_loop()
    try:
        # Реагируем и на закрытие вкладки, даже если на телефоне ничего не нажимали.
        disconnected = asyncio.create_task(ws.receive())
        await ws.send_text("refresh")
        while True:
            update = asyncio.create_task(event.wait())
            await asyncio.wait((update, disconnected), timeout=25, return_when=asyncio.FIRST_COMPLETED)
            update.cancel()
            if disconnected.done():
                break
            event.clear()
            if not await asyncio.to_thread(authorized, ws):
                await ws.close(code=1008)
                break
            await ws.send_text("refresh")
    except (WebSocketDisconnect, OSError):
        pass
    finally:
        disconnected.cancel()
        with _lock:
            del _listeners[owner][event]
            if not _listeners[owner]:
                del _listeners[owner]
