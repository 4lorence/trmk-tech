"""Склад подразделения и неизменяемый архив учёта до перехода."""
import sqlite3

from fastapi import Depends, Request
from fastapi.responses import HTMLResponse

from database import get_db
from routers.tech_warehouse import build_router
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
