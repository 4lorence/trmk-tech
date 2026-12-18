"""Главный экран: Дашборд."""
import sqlite3
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from database import get_db
from security import get_session_user, user_can
from templates.shared import DRAWER_CSS, DRAWER_JS, THEME_INIT_SCRIPT, THEME_JS, build_drawer, inject_pwa
from templates.dashboard import DASHBOARD_HTML
from utils import _esc

router = APIRouter()

@router.get("/", response_class=HTMLResponse)
def index_page(request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = get_session_user(request, db)
    
    if not user:
        return RedirectResponse(url="/registry", status_code=303)

    pending_items = db.execute("SELECT COUNT(*) FROM items WHERE status = 'active' AND (is_deleted=0 OR is_deleted IS NULL)").fetchone()[0]
    low_warehouse = db.execute("SELECT COUNT(*) FROM warehouse_items WHERE stock_qty < 10 AND (is_deleted=0 OR is_deleted IS NULL)").fetchone()[0]
    low_batteries = db.execute("SELECT COUNT(*) FROM batteries WHERE quantity < 10 AND (is_deleted=0 OR is_deleted IS NULL)").fetchone()[0]
    
    recent_audit = db.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT 10").fetchall()

    # Данные для графиков
    items_stats = db.execute("SELECT status, COUNT(*) as c FROM items WHERE is_deleted=0 OR is_deleted IS NULL GROUP BY status").fetchall()
    item_counts = {'active': 0, 'purchased': 0, 'archived': 0}
    for row in items_stats: 
        if row['status'] in item_counts:
            item_counts[row['status']] = row['c']

    tasks_stats = db.execute("SELECT status, COUNT(*) as c FROM tasks WHERE assigned_to = ? GROUP BY status", (user['username'],)).fetchall()
    task_counts = {'todo': 0, 'progress': 0, 'done': 0}
    for row in tasks_stats: 
        if row['status'] in task_counts:
            task_counts[row['status']] = row['c']

    if user["role"] == "admin":
        status_html = '<span class="dot admin"></span><span>Режим администратора</span>'
    else:
        status_html = f'<span class="dot user"></span><span>👤 {_esc(user["username"])}</span>'

    html = (
        DASHBOARD_HTML
        .replace("__THEME_INIT__", THEME_INIT_SCRIPT)
        .replace("__THEME_JS__", THEME_JS)
        .replace("__DRAWER_CSS__", DRAWER_CSS)
        .replace("__DRAWER_HTML__", build_drawer(user, "dashboard"))
        .replace("__DRAWER_JS__", DRAWER_JS)
        .replace("__STATUS_HTML__", status_html)
        .replace("__PENDING_ITEMS__", str(pending_items))
        .replace("__LOW_WAREHOUSE__", str(low_warehouse))
        .replace("__LOW_BATTERIES__", str(low_batteries))
        .replace("__RECENT_AUDIT__", render_audit(recent_audit))
        # Передаем данные для графиков
        .replace("__CHART_ITEMS__", f"[{item_counts['active']}, {item_counts['purchased']}, {item_counts['archived']}]")
        .replace("__CHART_TASKS__", f"[{task_counts['todo']}, {task_counts['progress']}, {task_counts['done']}]")
    )
    return HTMLResponse(content=inject_pwa(html), headers={"Cache-Control": "no-store"})

def render_audit(rows):
    if not rows: return '<div style="color:var(--text-muted);padding:10px">Нет недавних действий</div>'
    html = ""
    for r in rows:
        uname = _esc(r["user_name"] or "—")
        details = _esc(r["details"] or "")
        dt = _esc(r["created_at"] or "")
        html += f"""
        <div style="padding:10px;border-bottom:1px solid var(--border-color);display:flex;flex-direction:column;gap:4px;">
            <div style="display:flex;justify-content:space-between;font-size:11px;color:var(--text-muted)">
                <span>👤 {uname}</span>
                <span>{dt}</span>
            </div>
            <div style="font-size:13px;color:var(--text-primary)">{details}</div>
        </div>"""
    return html
