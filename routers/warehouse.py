"""Склад подразделения и неизменяемый архив учёта до перехода."""
import sqlite3
from pathlib import Path
from uuid import uuid4

from fastapi import Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse

from database import get_db
from inventory import key
from routers.tech_warehouse import build_router, _audit
from security import require_perm
from stock_config import UNIT
from templates.warehouse import legacy_page

router = build_router(UNIT)


@router.get("/uchet/warehouse/legacy", response_class=HTMLResponse)
def legacy(request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = require_perm(request, db, "menu.warehouse")
    rows = db.execute("SELECT * FROM warehouse_items ORDER BY sheet, display_order, id")
    history = {}
    for move in db.execute("SELECT * FROM warehouse_movements ORDER BY id DESC"):
        history.setdefault(move["item_id"], []).append(move)
    return legacy_page(user, rows, history)


@router.post("/uchet/warehouse/photo/{ref}")
def upload_photo(ref: int, request: Request, file: UploadFile = File(...),
                 db: sqlite3.Connection = Depends(get_db)):
    user = require_perm(request, db, "warehouse.edit")
    ext = Path(file.filename or "").suffix.lower()
    if ext not in (".png", ".jpg", ".jpeg", ".gif", ".webp"):
        raise HTTPException(422, "Выберите изображение")
    filename = uuid4().hex + ext
    path = Path("static/uploads") / filename
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM unit_moves WHERE id=? AND archived=0", (ref,)).fetchone()
        if not row:
            raise HTTPException(409, "Позиция уже изменена")
        path.write_bytes(file.file.read())
        db.execute("INSERT OR REPLACE INTO unit_photos VALUES(?,?,?,?)", (*key(row), filename))
        _audit(UNIT, db, ref, "update", user, "Обновлено фото: " + row["name"])
    return RedirectResponse(UNIT.path, status_code=303)
