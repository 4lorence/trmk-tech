"""Временные корзины киоска и самостоятельная выдача с телефона по этикеткам."""
import json
import time
from datetime import datetime

from fastapi import HTTPException

from inventory import amount
from security import is_kiosk, session_user_by_key
from stock_config import TECH
from stock_labels import resolve_label, valid

# Обычные владельцы — 64-значные ключи сеансов киоска.
DIRECT = "phone"
PHONE_IDLE = 30 * 60
PAIR_SECONDS = 90
IDLE_SECONDS = 15 * 60
MAX_PHONES = 8
MAX_LINES = 100
STALE = "Корзина изменилась. Проверьте её ещё раз."
EXPIRED = "Подключение завершено. Откройте новый QR-код на киоске."


def audit(db, user, sid, detail):
    db.execute("""INSERT INTO audit_log
        (entity_type,entity_id,action,user_id,user_name,details,created_at)
        VALUES ('kiosk',?,'update',?,?,?,?)""",
        (sid, user["id"], user["username"], f"TRMK Scan · Корзина №{sid} · {detail}",
         datetime.now().strftime("%d.%m.%Y %H:%M")))


def has_scans(db, owner):
    return db.execute("""SELECT 1 FROM kiosk_scans WHERE owner=? AND expires>?
                      AND state IN ('live','ready','taken') LIMIT 1""", (owner, int(time.time()))).fetchone() is not None


def scan_list(db, owner):
    return [dict(id=r["id"], state=r["state"], revision=r["revision"], items=json.loads(r["items"]))
            for r in db.execute("""SELECT id,state,revision,items FROM kiosk_scans
                WHERE owner=? AND expires>? AND state IN ('live','ready','taken') ORDER BY id""",
                (owner, int(time.time())))]


def verified(db, row):
    if not row or row["expires"] <= time.time():
        raise HTTPException(410, EXPIRED)
    if row["owner"] == DIRECT:
        return None
    terminal = session_user_by_key(db, row["owner"])
    if not is_kiosk(terminal):
        raise HTTPException(410, EXPIRED)
    return terminal


def snapshot(row):
    items = json.loads(row["items"])
    direct = row["owner"] == DIRECT
    if direct:
        # В самостоятельной выдаче не раскрываем точный складской остаток.
        for item in items:
            item.pop("balance", None)
    return dict(id=row["id"], state=row["state"], revision=row["revision"],
                direct=direct, receipt=row["receipt"], items=items,
                seconds=max(0, row["expires"] - int(time.time())))


def transition(db, row, state, items):
    idle = PHONE_IDLE if row["owner"] == DIRECT else IDLE_SECONDS
    db.execute("""UPDATE kiosk_scans SET state=?,revision=revision+1,items=?,expires=? WHERE id=?""",
               (state, json.dumps(items, ensure_ascii=False), int(time.time()) + idle, row["id"]))
    return db.execute("SELECT * FROM kiosk_scans WHERE id=?", (row["id"],)).fetchone()


def labelled_item(db, token):
    if valid(token):
        stock = resolve_label(db, TECH, token)
        if stock:
            balance = db.execute("""SELECT ROUND(SUM(CASE WHEN operation='in' THEN qty ELSE -qty END),2)
                FROM tech_warehouse_moves WHERE archived=0 AND name=? AND category=? AND unit=?""", stock).fetchone()[0]
            if balance is not None:
                name, category, unit = stock
                return dict(label=token, name=name, category=category, unit=unit, balance=balance)
        else:
            model = db.execute("""SELECT m.id,m.title,m.as_set,m.set_size,(m.made-m.issued)/m.set_size AS balance
                FROM print_models m JOIN model_labels l ON l.model_id=m.id
                WHERE l.token=? AND m.archived=0""", (token,)).fetchone()
            if model:
                return dict(label=token, model_id=model["id"], name=model["title"], category="3D-печать",
                            unit="компл." if model["as_set"] else "шт.", set_size=model["set_size"],
                            balance=model["balance"])
    raise HTTPException(404, "Позиция недоступна. Нужна этикетка склада ТЭЧ или 3D-изделия.")


def identity(item):
    return tuple(item.get(k) for k in ("name", "category", "unit", "model_id", "set_size"))


def edit_cart(db, row, op):
    if row["revision"] != op.revision or row["state"] not in ("live", "ready"):
        raise HTTPException(409, STALE)
    items = json.loads(row["items"])
    if row["owner"] == DIRECT and op.action in ("ready", "resume"):
        raise HTTPException(409, "Эта корзина оформляется на телефоне.")
    if op.action == "cancel":
        return transition(db, row, "cancelled", [])
    if op.action == "resume":
        return transition(db, row, "live", items)
    if row["state"] != "live":
        raise HTTPException(409, STALE)
    if op.action == "ready":
        if not items:
            raise HTTPException(422, "Сначала отсканируйте этикетку.")
        return transition(db, row, "ready", items)
    old = next((i for i in items if i["label"] == op.label), None)
    if old:
        items.remove(old)
    elif op.action != "scan":
        raise HTTPException(409, STALE)
    if op.action != "remove":
        if len(items) >= MAX_LINES:
            raise HTTPException(422, "В корзине уже 100 позиций. Завершите выдачу.")
        item = labelled_item(db, op.label)
        if old and identity(item) != identity(old):
            raise HTTPException(409, "Позиция изменилась. Удалите строку и отсканируйте заново.")
        available = item["balance"]
        if available <= 0:
            raise HTTPException(422, f"«{item['name']}» сейчас нет в наличии.")
        if op.action == "scan":
            prior = old["qty"] if old else 0
            if prior >= available:
                raise HTTPException(422, "В корзине уже весь доступный остаток.")
            qty = min(available, round(prior + 1, 2))
        else:
            qty = amount(op.qty)
        if qty <= 0 or qty > available or ("model_id" in item and not float(qty).is_integer()):
            if row["owner"] == DIRECT:
                raise HTTPException(422, "Проверьте количество и наличие товара.")
            raise HTTPException(422, f"Проверьте количество. В наличии {available:g} {item['unit']}")
        items.insert(0, dict(item, qty=qty))
    return transition(db, row, "live", items)


def owned(db, owner, sid, revision):
    row = db.execute("SELECT * FROM kiosk_scans WHERE owner=? AND id=?", (owner, sid)).fetchone()
    if not row or row["expires"] <= time.time() or row["revision"] != revision:
        raise HTTPException(409, STALE)
    return row


def finish_scan(db, scan, positions, prints, terminal):
    row = owned(db, *scan)
    if row["state"] != "taken":
        raise HTTPException(409, STALE)
    # На планшете можно убрать строку или добавить вручную. У оставшихся строк
    # проверяем привязку этикетки, даже если на складе снова появилось то же имя.
    for item in json.loads(row["items"]):
        name, category, unit, mid, _ = identity(item)
        if mid in prints or (name, category, unit) in positions:
            try:
                current = labelled_item(db, item["label"])
            except HTTPException as error:
                raise HTTPException(409, "Этикетка устарела. Проверьте позицию на киоске.") from error
            if identity(item) != identity(current):
                raise HTTPException(409, "Позиция изменилась. Проверьте содержимое корзины.")
    transition(db, row, "done", [])
    audit(db, terminal, row["id"], "Выдача подтверждена на киоске")
