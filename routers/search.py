"""Глобальный поиск по сайту."""
import sqlite3
from urllib.parse import quote
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from stock_config import UNIT
from inventory import stock_rows
from database import get_db
from security import get_session_user, user_can
from templates.shared import DRAWER_CSS, DRAWER_JS, THEME_INIT_SCRIPT, THEME_JS, build_drawer, inject_pwa
from templates.search import SEARCH_HTML
from utils import _esc

router = APIRouter()

def find_models(db, user, query, limit):
    if not user_can(user, "menu.models") or len(query) < 2:
        return []
    db.create_function("search_lower", 1, lambda value: str(value or "").lower())
    return db.execute("""SELECT id,title,category FROM print_models WHERE archived=0
        AND instr(search_lower(title||' '||category||' '||tags||' '||material),?)
        ORDER BY updated DESC LIMIT ?""", (query, limit)).fetchall()


@router.get("/search", response_class=HTMLResponse)
def search_page(request: Request, q: str = "", db: sqlite3.Connection = Depends(get_db)):
    # Оставляем старую страницу для совместимости, но основной поиск теперь через модалку
    user = get_session_user(request, db)
    if not user:
        return RedirectResponse(url="/registry", status_code=303)

    q = q.strip().lower()
    items, warehouse, batteries = [], [], []
    
    if len(q) >= 2:
        all_items = db.execute("SELECT id, title, created_by, status, comment FROM items WHERE is_deleted=0 OR is_deleted IS NULL").fetchall()
        for r in (all_items if user_can(user, "menu.registry") else []):
            if q in (r["title"] or "").lower() or q in (r["comment"] or "").lower():
                items.append(r)
        
        if user_can(user, "menu.warehouse"):
            warehouse = stock_rows(db, q=q, store=UNIT)

        all_batteries = db.execute("SELECT id, capacity, chemistry, quantity, note FROM batteries WHERE is_deleted=0 OR is_deleted IS NULL").fetchall()
        for r in (all_batteries if user_can(user, "menu.akb") else []):
            cap_str = str(r["capacity"]).lower()
            if q in cap_str or q in (r["chemistry"] or "").lower() or q in (r["note"] or "").lower():
                batteries.append(r)

    def render_results(rows, type_):
        if not rows: return ""
        html = ""
        for r in rows:
            if type_ == "item":
                link = f"/registry#item-{r['id']}"
                title = _esc(r["title"])
                meta = f"Заказчик: {_esc(r['created_by'])} · Статус: {_esc(r['status'])}"
            elif type_ == "model":
                link = f"/models#model-{r['id']}"
                title = _esc(r["title"])
                meta = _esc(r["category"])
            elif type_ == "warehouse":
                link = f"/uchet/warehouse?category={quote(r['category'])}&amp;q={quote(r['name'],safe='')}"
                title = _esc(r["name"])
                meta = f"{_esc(r['category'])} · Остаток: {r['balance']:g} {_esc(r['unit'])}"
            else:
                link = f"/uchet/akb#bat-{r['id']}"
                title = f"АКБ {r['capacity']} {r['chemistry']}"
                meta = f"Остаток: {r['quantity']} шт"
            
            html += f"""
            <a href="{link}" class="result-item">
                <div>
                    <div class="result-title">{title}</div>
                    <div class="result-meta">{meta}</div>
                </div>
                <div style="font-size:16px;color:var(--text-muted)">→</div>
            </a>"""
        return html

    res_items = render_results(items, "item")
    res_warehouse = render_results(warehouse, "warehouse")
    res_bat = render_results(batteries, "battery")

    html = (
        SEARCH_HTML
        .replace("__THEME_INIT__", THEME_INIT_SCRIPT)
        .replace("__THEME_JS__", THEME_JS)
        .replace("__DRAWER_CSS__", DRAWER_CSS)
        .replace("__DRAWER_HTML__", build_drawer(user, "search"))
        .replace("__DRAWER_JS__", DRAWER_JS)
        .replace("__QUERY__", _esc(q))
        .replace("__RESULTS_ITEMS__", res_items)
        .replace("__RESULTS_WAREHOUSE__", res_warehouse)
        .replace("__RESULTS_BATTERIES__", res_bat)
        .replace("__RESULTS_MODELS__", render_results(find_models(db, user, q, 30), "model"))
    )
    return HTMLResponse(content=inject_pwa(html), headers={"Cache-Control": "no-store"})

@router.get("/api/global_search")
def global_search(q: str = "", request: Request = None, db: sqlite3.Connection = Depends(get_db)):
    """Быстрый поиск для модального окна Ctrl+K."""
    user = get_session_user(request, db)
    if not user:
        return []
        
    q = q.strip().lower()
    if len(q) < 2:
        return []

    results = []
    
    # SQLite LOWER по умолчанию не меняет регистр русских букв.
    db.create_function("search_lower", 1, lambda value: str(value or "").lower())
    # 1. Закупки
    if user_can(user, "menu.registry"):
        rows = db.execute("SELECT id, title, status FROM items WHERE (is_deleted=0 OR is_deleted IS NULL) AND (search_lower(title) LIKE ? OR search_lower(COALESCE(comment,'')) LIKE ?) LIMIT 3", (f"%{q}%", f"%{q}%")).fetchall()
        for r in rows:
            results.append({"type": "Реестр закупок", "icon": "📋", "title": r["title"], "link": f"/registry#item-{r['id']}"})

    # 2. Склад
    if user_can(user, "menu.warehouse"):
        for r in stock_rows(db, q=q, store=UNIT)[:3]:
            results.append({"type": f"Склад ({r['category']})", "icon": "📦", "title": r["name"],
                            "link": f"/uchet/warehouse?category={quote(r['category'])}&q={quote(r['name'],safe='')}"})

    # 2.5 Склад ТЭЧ
    if user_can(user, "menu.tech_warehouse"):
        rows = db.execute(
            "SELECT DISTINCT name, category FROM tech_warehouse_moves WHERE archived=0 AND search_lower(name) LIKE ? LIMIT 3",
            (f"%{q}%",),
        ).fetchall()
        for r in rows:
            results.append({
                "type": f"Склад ТЭЧ ({r['category']})",
                "icon": "🛠️",
                "title": r["name"],
                "link": f"/uchet/tech-warehouse?q={quote(r['name'], safe='')}",
            })

    # 3. АКБ
    if user_can(user, "menu.akb"):
        rows = db.execute("SELECT id, capacity, chemistry FROM batteries WHERE (is_deleted=0 OR is_deleted IS NULL) AND (CAST(capacity AS TEXT) LIKE ? OR search_lower(chemistry) LIKE ?) LIMIT 3", (f"%{q}%", f"%{q}%")).fetchall()
        for r in rows:
            results.append({"type": "АКБ", "icon": "🔋", "title": f"АКБ {r['capacity']} {r['chemistry']}", "link": f"/uchet/akb#bat-{r['id']}"})

    # 4. Задачи
    if user_can(user, "menu.tasks"):
        rows = db.execute("SELECT id, title FROM tasks WHERE assigned_to = ? AND search_lower(title) LIKE ? LIMIT 3", (user["username"], f"%{q}%")).fetchall()
        for r in rows:
            results.append({"type": "Мои задачи", "icon": "✅", "title": r["title"], "link": "/tasks"})

    for r in find_models(db, user, q, 3):
        results.append({"type": "3D-модели", "icon": "◇", "title": r["title"], "link": f"/models#model-{r['id']}"})

    return results
