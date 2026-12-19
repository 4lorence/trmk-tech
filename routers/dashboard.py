"""Главная страница с обзором доступных разделов."""
import sqlite3
from datetime import datetime

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from database import get_db
from stock_config import UNIT
from inventory import current_count, last_count
from security import get_session_user, user_can
from templates.dashboard import chart, dashboard, metric, shortcut
from templates.shared import inject_pwa

router = APIRouter()


@router.get("/", response_class=HTMLResponse)
def index_page(request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = get_session_user(request, db)
    if not user:
        return RedirectResponse(url="/registry", status_code=303)

    cards = charts = links = ""
    if user_can(user, "menu.registry"):
        items = dict(db.execute("""
            SELECT status, COUNT(*) FROM items
            WHERE is_deleted=0 OR is_deleted IS NULL GROUP BY status
        """))
        pending = items.get("active", 0)
        cards += metric("Закупки", pending, "В ожидании", "/registry", "registry", "blue")
        charts += chart("Заявки на закупку", "/registry", {
            "В ожидании": pending,
            "В архиве": items.get("archived", 0),
            "Куплено": items.get("purchased", 0),
        })

    if user_can(user, "menu.tech_warehouse"):
        count = db.execute("""
            SELECT COUNT(*) FROM (
                SELECT 1 FROM tech_warehouse_moves
                WHERE archived=0 GROUP BY name, category, unit
            )
        """).fetchone()[0]
        stamp = last_count(db)
        detail = "Сверка " + stamp[:10] if stamp else "Позиций на учёте"
        if current_count(db):
            detail = "Идёт инвентаризация"
        cards += metric("Склад ТЭЧ", count, detail, "/uchet/tech-warehouse", "warehouse", "mint")

        links += shortcut("История движений ТЭЧ", "/uchet/tech-warehouse?tab=moves", "warehouse")
        if stamp and (user_can(user, "tech_warehouse.inventory") or user_can(user, "tech_warehouse.reports")):
            links += shortcut("Ведомости ТЭЧ", "/uchet/tech-warehouse/reports", "registry")

    if user_can(user, "menu.warehouse"):
        count = db.execute("""
            SELECT COUNT(*) FROM (SELECT 1 FROM unit_moves WHERE archived=0 GROUP BY name, category, unit)
        """).fetchone()[0]
        stamp = last_count(db, UNIT)
        detail = "Сверка " + stamp[:10] if stamp else "Нужна первая инвентаризация"
        if current_count(db, UNIT):
            detail = "Идёт инвентаризация"
        cards += metric("Склад", count, detail, UNIT.path, "warehouse", "gold")
        links += shortcut("Движения склада", UNIT.path + "?tab=moves", "warehouse")
        if stamp and (user_can(user, "warehouse.inventory") or user_can(user, "warehouse.reports")):
            links += shortcut("Ведомости склада", UNIT.path + "/reports", "registry")

    if user_can(user, "menu.akb"):
        low = db.execute("""
            SELECT COUNT(*) FROM batteries
            WHERE quantity < 10 AND (is_deleted=0 OR is_deleted IS NULL)
        """).fetchone()[0]
        cards += metric("АКБ", low, "Типов менее 10 шт.", "/uchet/akb", "akb", "rose")

    if user_can(user, "menu.tasks"):
        tasks = dict(db.execute("""
            SELECT status, COUNT(*) FROM tasks WHERE assigned_to = ? GROUP BY status
        """, (user["username"],)))
        charts += chart("Мои задачи", "/tasks", {
            "К выполнению": tasks.get("todo", 0),
            "В работе": tasks.get("progress", 0),
            "Выполнено": tasks.get("done", 0),
        })

    if user_can(user, "menu.documents"):
        links += shortcut("Документы", "/documents", "documents")
    if user_can(user, "menu.info"):
        links += shortcut("База знаний", "/info", "info")
    day = datetime.now()
    months = "января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split()
    date = f"{day.day} {months[day.month - 1]} {day.year}"
    html = dashboard(user, cards, charts, links, date)
    return HTMLResponse(content=inject_pwa(html), headers={"Cache-Control": "no-store"})
