"""Одни и те же источники и ограничения в быстром и полном поиске."""
import sqlite3
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from database import get_db
from inventory import stock_rows
from security import get_session_user, user_can
from stock_config import UNIT, TECH
from templates.search import search_html
from templates.shared import inject_pwa

router = APIRouter()

# Не принимаем от клиента имена таблиц, ссылки или названия прав.
SECTIONS = {
    "registry": ("Закупки", "📋"),
    "warehouse": ("Склад", "📦"),
    "tech_warehouse": ("Склад ТЭЧ", "🛠️"),
    "akb": ("АКБ", "🔋"),
    "tasks": ("Мои задачи", "✅"),
    "models": ("3D-модели", "◇"),
}


def fold(value):
    return str(value if value is not None else "").casefold().replace("ё", "е")


def available(user):
    return {key: title for key, (title, _) in SECTIONS.items() if user_can(user, "menu." + key)}


def results(db, user, query, section="", limit=-1):
    q = fold(query.strip())
    if not user or len(q) < 2:
        return []
    db.create_function("search_fold", 1, fold, deterministic=True)
    found = []

    for key, label in available(user).items():
        if section and key != section:
            continue

        def add(title, link, meta, category=""):
            found.append(dict(section=key, label=label, title=title, link=link, meta=meta,
                              type=f"{label} ({category})" if category else
                              "Реестр закупок" if key == "registry" else label,
                              icon=SECTIONS[key][1]))

        if key == "registry":
            rows = db.execute("""SELECT id,title,status,created_by FROM items
                WHERE COALESCE(is_deleted,0)=0 AND (instr(search_fold(title),?)
                OR instr(search_fold(comment),?) OR instr(search_fold(created_by),?))
                ORDER BY id DESC LIMIT ?""", (q, q, q, limit))
            for r in rows:
                status = {"purchased": "Куплено", "archived": "Архив"}.get(r["status"], "В ожидании")
                add(r["title"], f"/registry#item-{r['id']}", f"{status} · {r['created_by']}")
        elif key in ("warehouse", "tech_warehouse"):
            store = UNIT if key == "warehouse" else TECH
            rows = stock_rows(db, q=q, store=store)
            for r in rows[:limit if limit >= 0 else None]:
                params = urlencode(dict(category=r["category"], q=r["name"], focus_ref=r["ref"]))
                add(r["name"], f"{store.path}?{params}#changed-{r['ref']}",
                    f"{r['category']} · Остаток {r['balance']:g} {r['unit']}", r["category"])
        elif key == "akb":
            rows = db.execute("""SELECT id,capacity,chemistry,quantity FROM batteries
                WHERE COALESCE(is_deleted,0)=0 AND (instr(search_fold(capacity),?)
                OR instr(search_fold(chemistry),?) OR instr(search_fold(note),?))
                ORDER BY capacity,id LIMIT ?""", (q, q, q, limit))
            for r in rows:
                add(f"АКБ {r['capacity']} {r['chemistry']}", f"/uchet/akb#bat-{r['id']}",
                    f"В наличии {r['quantity']} шт.")
        elif key == "tasks":
            # Область видимости /api/tasks, без доступа к сводке или чужим поручениям.
            rows = db.execute("""SELECT id,title,status FROM tasks
                WHERE (assigned_to=? OR (? AND created_by=?)) AND instr(search_fold(title),?)
                ORDER BY id DESC LIMIT ?""",
                (user["username"], bool(user_can(user, "tasks.assign")), user["username"], q, limit))
            for r in rows:
                add(r["title"], f"/tasks#task-{r['id']}",
                    {"done": "Выполнено", "progress": "В работе"}.get(r["status"], "К выполнению"))
        elif key == "models":
            rows = db.execute("""SELECT id,title,category,material FROM print_models WHERE archived=0
                AND instr(search_fold(title||' '||COALESCE(category,'')||' '||COALESCE(tags,'')||' '||
                COALESCE(material,'')),?) ORDER BY updated DESC LIMIT ?""", (q, limit))
            for r in rows:
                add(r["title"], f"/models#model-{r['id']}", " · ".join(filter(None, (r["category"], r["material"]))))
    return found


@router.get("/search", response_class=HTMLResponse)
def search_page(request: Request, q: str = "", section: str = "", db: sqlite3.Connection = Depends(get_db)):
    user = get_session_user(request, db)
    if not user:
        return RedirectResponse(url="/registry", status_code=303)
    choices = available(user)
    if section not in choices:
        section = ""
    html = search_html(user, q.strip(), section, choices, results(db, user, q, section))
    return HTMLResponse(content=inject_pwa(html), headers={"Cache-Control": "no-store"})


@router.get("/api/global_search")
def global_search(request: Request, q: str = "", section: str = "", db: sqlite3.Connection = Depends(get_db)):
    return results(db, get_session_user(request, db), q, section, limit=3)
