"""Карточка выбранной позиции. Идентификаторы таблиц задаёт конфигурация склада."""
import sqlite3
from pathlib import Path
from uuid import uuid4

from fastapi import Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import RedirectResponse

from database import get_db
from inventory import amount, check, key
from security import require_perm
from stock_config import TECH
from stock_details import save_details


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
        return dict(balance=current[1], moves=[dict(row) for row in moves],
                    minimum=attrs[0] if attrs else 0, location=attrs[1] if attrs else "")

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
            if previous != [minimum, location]:
                save_details(db, store, identity, minimum, location)
                audit(db, ref, "update", user,
                      f"Карточка [{identity[1]}] {identity[0]} ({identity[2]}). Минимум {previous[0]} → {minimum}, хранение {previous[1]} → {location}")
        return dict(minimum=minimum, location=location)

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
