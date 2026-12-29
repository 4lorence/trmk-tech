"""Карточка выбранной позиции. Идентификаторы таблиц задаёт конфигурация склада."""
import sqlite3
import unicodedata
from pathlib import Path
from uuid import uuid4

from fastapi import Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import RedirectResponse

from database import get_db
from inventory import amount, check, current_count, key
from security import require_perm
from stock_config import TECH
from stock_details import save_details
from stock_labels import issue_label, qr_encoder, qr_matrix


def _normalized(name):
    return " ".join(unicodedata.normalize("NFC", name).casefold().split())


def rename_position(db, store, identity, ref, name):
    """Переносим действующий ключ целиком в транзакции сохранения карточки."""
    old, category, unit = identity
    check(not current_count(db, store), "Идёт инвентаризация. Измените название в её черновике.")
    rows = db.execute(f"""SELECT name, MAX(id) AS ref FROM {store.moves}
                          WHERE archived=0 AND category=? AND unit=? GROUP BY name""", (category, unit)).fetchall()
    wanted = _normalized(name)
    for row in rows:
        if row["name"] == old:
            check(row["ref"] == ref, "Позиция изменилась. Откройте карточку заново.")
        else:
            check(_normalized(row["name"]) != wanted,
                  "В этом разделе уже есть позиция с таким названием и единицей измерения.")
    condition = "name=? AND category=? AND unit=?"
    db.execute(f"UPDATE {store.moves} SET name=? WHERE archived=0 AND {condition}", (name, *identity))
    for table in (store.notes, store.photos, store.cards):
        check(not db.execute(f"SELECT 1 FROM {table} WHERE {condition}", (name, category, unit)).fetchone(),
              "У этого названия уже есть данные. Выберите другое.")
        db.execute(f"UPDATE {table} SET name=? WHERE {condition}", (name, *identity))
    db.execute(f"UPDATE stock_labels SET name=? WHERE store=? AND {condition}",
               (name, store.code, *identity))
    return name, category, unit


def add_cards(router, store, audit):
    path = store.path

    def position(db, ref):
        row = db.execute(f"SELECT * FROM {store.moves} WHERE id=? AND archived=0", (ref,)).fetchone()
        check(row, "Позиция изменилась. Обновите страницу.")
        return key(row)

    @router.get(path + "/card/{ref}")
    def card(ref: int, request: Request, db: sqlite3.Connection = Depends(get_db)):
        require_perm(request, db, "menu." + store.code)
        db.execute("BEGIN")
        identity = position(db, ref)
        condition = "archived=0 AND name=? AND category=? AND unit=?"
        current = db.execute(f"""SELECT MAX(id), ROUND(SUM(CASE WHEN operation='in' THEN qty ELSE -qty END),2)
                                 FROM {store.moves} WHERE {condition}""", identity).fetchone()
        check(current[0] == ref, "Остаток изменился. Обновите страницу.")
        moves = db.execute(f"""SELECT operation,qty,comment,user_name,invoice,serial_number,
            strftime('%d.%m.%Y %H:%M',created_at,'localtime') stamp,adjustment
            FROM {store.moves} WHERE {condition} AND qty<>0 ORDER BY id DESC LIMIT 12""", identity)
        attrs = db.execute(f"SELECT minimum,location FROM {store.cards} WHERE name=? AND category=? AND unit=?",
                           identity).fetchone()
        return dict(name=identity[0], counting=bool(current_count(db, store)),
                    balance=current[1], moves=[dict(row) for row in moves],
                    minimum=attrs[0] if attrs else 0, location=attrs[1] if attrs else "")

    @router.post(path + "/card/{ref}/label")
    def label(ref: int, data: dict, request: Request, db: sqlite3.Connection = Depends(get_db)):
        require_perm(request, db, "menu." + store.code)
        user = require_perm(request, db, store.code + ".edit")
        encoder = qr_encoder()
        with db:
            db.execute("BEGIN IMMEDIATE")
            identity = position(db, ref)
            check(list(identity) == data.get("item"), "Позиция изменилась. Откройте карточку заново.")
            url = issue_label(db, store, identity, request)
            audit(db, ref, "update", user, f"QR-этикетка [{identity[1]}] {identity[0]} ({identity[2]})")
        # Генерация изображения не удерживает блокировку SQLite.
        return {"url": url, "matrix": qr_matrix(url, encoder)}

    @router.post(path + "/card/{ref}")
    def update_card(ref: int, data: dict, request: Request, db: sqlite3.Connection = Depends(get_db)):
        require_perm(request, db, "menu." + store.code)
        user = require_perm(request, db, store.code + ".edit")
        minimum = amount(data.get("minimum"))
        location = data.get("location")
        check(isinstance(location,str) and len(location)<=120, "Место хранения до 120 символов", 422)
        location = location.strip()
        with db:
            db.execute("BEGIN IMMEDIATE")
            identity = position(db, ref)
            old = db.execute(f"SELECT minimum, location FROM {store.cards} WHERE name=? AND category=? AND unit=?",
                             identity).fetchone()
            previous = list(old) if old else [0, ""]
            check(previous == data.get("previous"), "Карточка уже изменена. Откройте её заново.")
            check(data.get("previousName", identity[0]) == identity[0],
                  "Позиция уже переименована. Обновите страницу.")
            if "name" in data:
                name = data["name"]
                check(isinstance(name, str) and 0 < len(name.strip()) <= 500
                      and name.strip().isprintable(), "Введите название от 1 до 500 символов.", 422)
                name = name.strip()
                check(data.get("previousName") == identity[0], "Обновите карточку позиции.")
                if name != identity[0]:
                    old_name = identity[0]
                    identity = rename_position(db, store, identity, ref, name)
                    audit(db, ref, "update", user,
                          f"Переименование [{identity[1]}] ({identity[2]}): «{old_name}» → «{name}»")
            if previous != [minimum, location]:
                save_details(db, store, identity, minimum, location)
                audit(db, ref, "update", user,
                      f"Карточка [{identity[1]}] {identity[0]} ({identity[2]}). Минимум {previous[0]} → {minimum}, хранение {previous[1]} → {location}")
        return dict(name=identity[0], minimum=minimum, location=location)

    @router.post(path + "/photo/{ref}")
    def upload_photo(ref: int, request: Request, file: UploadFile = File(...),
                     db: sqlite3.Connection = Depends(get_db)):
        require_perm(request, db, "menu." + store.code)
        user = require_perm(request, db, store.code + ".edit")
        ext = Path(file.filename or "").suffix.lower()
        if ext not in (".png", ".jpg", ".jpeg", ".gif", ".webp"):
            raise HTTPException(422, "Выберите изображение")
        content = file.file.read(8 * 1024 * 1024 + 1)
        check(0 < len(content) <= 8 * 1024 * 1024, "Выберите фото до 8 МБ", 422)
        folder = Path("static/uploads")
        if store == TECH:
            folder /= "tech-stock"
        folder.mkdir(parents=True, exist_ok=True)
        filename = uuid4().hex + ext
        with db:
            db.execute("BEGIN IMMEDIATE")
            identity = position(db, ref)
            (folder / filename).write_bytes(content)
            db.execute(f"INSERT OR REPLACE INTO {store.photos} VALUES(?,?,?,?)", (*identity, filename))
            audit(db, ref, "update", user, "Обновлено фото: " + identity[0])
        return RedirectResponse(path, status_code=303)
