"""Личный обзор. Все показатели вычисляются только для доступных разделов."""
import sqlite3
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from database import get_db
from inventory import coverage, current_count, count_summary, read_draft
from security import get_session_user, user_can
from stock_details import needs_order
from stock_config import TECH, UNIT
from templates.dashboard import dashboard, distribution, metric, shortcut, production, farm
from templates.shared import inject_pwa

router = APIRouter()


def _draft_progress(db, store, count_id):
    """Читаем только действующий черновик этого склада. В карточку идут две цифры."""
    row = db.execute(f"SELECT payload FROM {store.counts} WHERE id=? AND state='draft'",
                     (count_id,)).fetchone()
    if not row:
        return ""
    try:
        _, checked, total = coverage(read_draft(row["payload"]))
    except (ValueError, KeyError, TypeError, AttributeError):
        return ""
    return f"Проверено {checked} из {total}" if total else ""


@router.get("/api/dashboard/status")
def status():
    # Только доступность приложения. Доступ проверяет middleware.
    return {"ok": True}


@router.get("/", response_class=HTMLResponse)
def index_page(request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = get_session_user(request, db)
    if not user:
        return RedirectResponse(url="/registry", status_code=303)

    today = datetime.now().date()
    days = [today - timedelta(days=i) for i in reversed(range(7))]
    cards, charts, links, actions, alerts = [], [], [], [], []

    if user_can(user, "menu.registry"):
        items = dict(db.execute("""
            SELECT status, COUNT(*) FROM items
            WHERE is_deleted=0 OR is_deleted IS NULL GROUP BY status
        """))
        pending = items.get("active", 0)
        created = dict(db.execute("""
            SELECT substr(created_at,1,10), COUNT(*) FROM items
            WHERE COALESCE(is_deleted,0)=0 GROUP BY 1
        """))
        series = [(d, created.get(d.strftime("%d.%m.%Y"), 0)) for d in days]
        cards.append(metric("Закупки", pending, "В ожидании", "/registry", "registry", "blue", series, "Новые заявки"))
        charts.append(distribution("Заявки на закупку", "/registry", {
            "В ожидании": pending, "Куплено": items.get("purchased", 0), "В архиве": items.get("archived", 0)
        }, "Заявок пока нет"))
        actions.append(shortcut("Создать заявку", "/registry#new", "registry"))
        if pending:
            alerts.append(shortcut("Заявки в ожидании", "/registry", "registry", str(pending)))

    if user_can(user, "menu.tasks"):
        tasks = dict(db.execute("""
            SELECT status, COUNT(*) FROM tasks WHERE assigned_to = ? GROUP BY status
        """, (user["username"],)))
        overdue = db.execute("""
            SELECT COUNT(*) FROM tasks WHERE assigned_to=? AND status!='done' AND date(due_date)<?
        """, (user["username"], today.isoformat())).fetchone()[0]
        if overdue:
            alerts.insert(0, shortcut("Мои просроченные задачи", "/tasks", "tasks", str(overdue)))
        charts.append(distribution("Мои задачи", "/tasks", {
            "К выполнению": tasks.get("todo", 0), "Выполнено": tasks.get("done", 0),
            "В работе": tasks.get("progress", 0)
        }, "Нет назначенных задач"))
        actions.append(shortcut("Создать задачу", "/tasks#new", "tasks"))

    stock_alerts = []
    for store in (UNIT, TECH):
        if not user_can(user, "menu." + store.code):
            continue
        label = "Склад" if store == UNIT else store.title
        count, empty = db.execute(f"""
            SELECT COUNT(*), COUNT(*) FILTER (WHERE balance<=0) FROM (
                SELECT ROUND(SUM(CASE WHEN operation='in' THEN qty ELSE -qty END),2) AS balance
                FROM {store.moves} WHERE archived=0 GROUP BY name, category, unit
            )""").fetchone()
        low_stock = needs_order(db, store)
        for kind, title, amount in (("empty", "Нет в наличии", empty), ("order", "К закупке", low_stock)):
            stock_alerts.append(shortcut(label + " · " + title, store.path + "?category=all&once=1&level=" + kind,
                                         "warehouse", str(amount)))
        if low_stock:
            alerts.append(shortcut(label + " · Достигнут минимум", store.path + "?level=order&category=all",
                                   "warehouse", str(low_stock)))
        movements = dict(db.execute(f"""
            SELECT date(created_at,'localtime'), COUNT(*) FROM {store.moves}
            WHERE archived=0 AND adjustment=0 AND created_at>=datetime(?, 'utc') GROUP BY 1
        """, (days[0].isoformat(),)))
        series = [(d, movements.get(d.isoformat(), 0)) for d in days]
        summary = count_summary(db, store)
        stamp = summary["latest"]
        active = current_count(db, store)
        allowed = user_can(user, store.code + ".inventory")
        detail = "Позиций на учёте"
        note = summary["short"]
        if active:
            note = "Идёт инвентаризация"
            resume = allowed and (active["owner"] == user["id"] or user["role"] == "admin")
            target = store.path + (f"#count-{active['id']}" if resume else "")
            alerts.append(shortcut(f"{label} · Инвентаризация №{active['id']}", target,
                                   "warehouse", active["username"] or "Идёт"))
            if resume:
                progress = _draft_progress(db, store, active["id"])
                if progress:
                    note += "\n" + progress
                actions.insert(0, shortcut("Продолжить · " + label, target, "warehouse"))
        elif summary["kind"] == "partial":
            note = f"Частичная сверка · {stamp[:10]}\n{note}"
        elif summary["kind"] == "full":
            note = f"Полная сверка · {stamp[:10]}"
        elif not stamp and store == UNIT and allowed:
            alerts.append(shortcut("Склад · Первая инвентаризация", store.path, "warehouse", "Открыть"))
        cards.append(metric(label, count, detail, store.path, "unit" if store == UNIT else "warehouse",
                            "mint" if store == TECH else "gold", series, "Движения", note=note))
        if user_can(user, "warehouse.create" if store == UNIT else "tech_warehouse.edit"):
            actions.append(shortcut("Приход · " + label, store.path + "#new", "plus"))
        links.append(shortcut("История движений ТЭЧ" if store == TECH else "Движения склада",
                              store.path + "?tab=moves", "history"))
        if stamp and (allowed or user_can(user, store.code + ".reports")):
            links.append(shortcut("Ведомости ТЭЧ" if store == TECH else "Ведомости склада",
                                  store.path + "/reports", "registry"))

    if user_can(user, "menu.akb"):
        low = db.execute("""
            SELECT COUNT(*) FROM batteries WHERE quantity < 10 AND COALESCE(is_deleted,0)=0
        """).fetchone()[0]
        cards.append(metric("АКБ", low, "Типов менее 10 шт.", "/uchet/akb", "akb", "rose"))
        if low:
            alerts.append(shortcut("АКБ · Менее 10 шт.", "/uchet/akb", "akb", str(low)))
    if user_can(user, "menu.documents") and user_can(user, "docs.view"):
        from document_tools import due_counts
        counts = due_counts(db, today)
        for flag, text in (("late", "Документы · Просрочено"), ("soon", "Документы · Срок в ближайшие 3 дня")):
            if counts[flag]:
                alerts.append(shortcut(text, "/documents#due-" + flag, "documents", str(counts[flag])))
    for area, label in (("documents", "Документы"), ("info", "База знаний")):
        if user_can(user, "menu." + area):
            links.append(shortcut(label, "/" + area, area))

    months = "января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split()
    weekday = "Понедельник Вторник Среда Четверг Пятница Суббота Воскресенье".split()[today.weekday()]
    date = f"{weekday}, {today.day} {months[today.month - 1]} {today.year}"
    extras = []
    if stock_alerts:
        extras.append('<section class="hub" data-widget="shortages"><h2>Дефицит на складах</h2>' +
                      "".join(stock_alerts) + "</section>")
    if user_can(user, "menu.printers"):
        rows = db.execute("""SELECT id,name,enabled AND camera_preview AND access_cipher!='' AS preview
                             FROM farm_printers ORDER BY name COLLATE NOCASE,id""")
        extras.append(farm(rows, user_can(user, "printers.camera")))
    if user_can(user, "menu.models"):
        rows = db.execute("""SELECT id,title,made,issued,as_set,set_size FROM print_models
                             WHERE archived=0 AND made>0 ORDER BY updated DESC,id DESC LIMIT 5""")
        extras.append(production(rows))
    if extras and not (cards or charts or links):
        if user_can(user, "menu.printers"):
            links.append(shortcut("Ферма 3D-печати", "/printers", "printer"))
        if user_can(user, "menu.models"):
            links.append(shortcut("3D-модели", "/models", "models"))
    html = dashboard(user, cards, charts, links, actions, alerts, date, extras)
    return HTMLResponse(content=inject_pwa(html), headers={"Cache-Control": "no-store"})
