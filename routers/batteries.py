"""Учёт АКБ: страница + API."""
import sqlite3
import io
import csv
import json
from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, StreamingResponse, RedirectResponse
from pydantic import BaseModel

try:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
except ImportError:
    Workbook = None

from config import CATEGORIES, CHEMISTRIES, ALLOWED_CATEGORIES
from database import get_db
from security import get_session_user, require_perm, user_can
from templates.akb import AKB_HTML, _render_akb_card, _render_akb_row
from templates.shared import DRAWER_CSS, DRAWER_JS, THEME_INIT_SCRIPT, THEME_JS, build_drawer, inject_pwa
from utils import _esc, _fmt_num

router = APIRouter()

class BatteryUpdate(BaseModel):
    capacity: Optional[int] = None
    chemistry: Optional[str] = None
    quantity: Optional[int] = None
    note: Optional[str] = None

class BatteryCreate(BaseModel):
    capacity: int
    chemistry: str
    category: str
    quantity: int
    note: Optional[str] = ""

def _audit(db, entity_type: str, entity_id, action: str, user, details: str, old_data=None) -> None:
    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    db.execute(
        "INSERT INTO audit_log (entity_type, entity_id, action, user_id, user_name, details, created_at, old_data) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (entity_type, entity_id, action, (user or {}).get("id"), (user or {}).get("username") or "—", details, now, old_data),
    )

@router.get("/api/export/akb")
def export_akb(db: sqlite3.Connection = Depends(get_db)):
    headers = ["Категория", "Ёмкость (мАч)", "Химия", "Количество (шт)", "Примечание", "Обновлено", "Кем"]
    rows_data = []
    cat_map = dict(CATEGORIES)
    cat_map["not_bg_dop"] = "Не боеготовы (доп)"
    rows = db.execute("SELECT * FROM batteries WHERE is_deleted=0 OR is_deleted IS NULL ORDER BY category, capacity DESC, chemistry").fetchall()
    for r in rows:
        rows_data.append([cat_map.get(r["category"], r["category"]), r["capacity"], r["chemistry"], r["quantity"], r["note"] or "", r["updated_at"] or "", r["updated_by"] or ""])
    if Workbook:
        wb = Workbook(); ws = wb.active; ws.title = "АКБ"; ws.append(headers)
        for cell in ws[1]: cell.font = Font(bold=True); cell.fill = PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid")
        for row in rows_data: ws.append(row)
        for col in ws.columns: ws.column_dimensions[col[0].column_letter].width = max(len(str(cell.value or '')) for cell in col) + 4
        buf = io.BytesIO(); wb.save(buf); buf.seek(0)
        return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": "attachment; filename=akb_export.xlsx"})
    output = io.StringIO(); writer = csv.writer(output, delimiter=';', quoting=csv.QUOTE_MINIMAL)
    writer.writerow(headers); writer.writerows(rows_data)
    return StreamingResponse(io.BytesIO(output.getvalue().encode('utf-8-sig')), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": "attachment; filename=akb_export.csv"})

@router.get("/api/batteries")
def list_batteries(db: sqlite3.Connection = Depends(get_db)):
    rows = db.execute("SELECT * FROM batteries WHERE is_deleted=0 OR is_deleted IS NULL ORDER BY capacity DESC, chemistry ASC").fetchall()
    return [dict(r) for r in rows]

@router.patch("/api/batteries/{bat_id}")
def update_battery(bat_id: int, data: BatteryUpdate, request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = require_perm(request, db, "batteries.edit")
    old = db.execute("SELECT * FROM batteries WHERE id = ?", (bat_id,)).fetchone()
    if not old: raise HTTPException(status_code=404, detail="Позиция не найдена")
    
    old_dict = dict(old)
    updates, params, changes = [], [], []
    
    if data.capacity is not None and data.capacity != old["capacity"]:
        updates.append("capacity = ?"); params.append(data.capacity); changes.append(f"ёмкость {old['capacity']} → {data.capacity}")
    if data.chemistry is not None and data.chemistry != old["chemistry"]:
        updates.append("chemistry = ?"); params.append(data.chemistry); changes.append(f"химия {old['chemistry']} → {data.chemistry}")
    if data.quantity is not None and data.quantity != old["quantity"]:
        updates.append("quantity = ?"); params.append(data.quantity); changes.append(f"кол-во {old['quantity']} → {data.quantity} шт")
    if data.note is not None and data.note.strip() != (old["note"] or ""):
        updates.append("note = ?"); params.append(data.note.strip()[:200]); changes.append(f"примечание")
        
    if not updates: return {"status": "no_change"}
    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    updates.extend(["updated_at = ?", "updated_by = ?"]); params.extend([now, user["username"], bat_id])
    try:
        db.execute(f"UPDATE batteries SET {', '.join(updates)} WHERE id = ?", params)
        _audit(db, "battery", bat_id, "update", user, f"АКБ {old['capacity']} {old['chemistry']}: " + "; ".join(changes), json.dumps(old_dict))
        db.commit(); return {"status": "ok"}
    except Exception as e: db.rollback(); raise HTTPException(status_code=500, detail=str(e))

@router.post("/api/batteries")
def create_battery(data: BatteryCreate, request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = require_perm(request, db, "batteries.create")
    if data.capacity <= 0 or data.quantity < 0: raise HTTPException(status_code=400, detail="Некорректные значения")
    dup = db.execute("SELECT id FROM batteries WHERE capacity = ? AND chemistry = ? AND category = ? AND (is_deleted=0 OR is_deleted IS NULL)", (data.capacity, data.chemistry, data.category)).fetchone()
    if dup: raise HTTPException(status_code=400, detail="Такой тип уже есть")
    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    try:
        cur = db.cursor()
        cur.execute("INSERT INTO batteries (capacity, chemistry, category, quantity, updated_at, updated_by, note, is_deleted) VALUES (?, ?, ?, ?, ?, ?, ?, 0)", (data.capacity, data.chemistry, data.category, data.quantity, now, user["username"], (data.note or "").strip()[:200]))
        _audit(db, "battery", cur.lastrowid, "create", user, f"Добавлен АКБ {data.capacity} {data.chemistry}, {data.quantity} шт")
        db.commit(); return {"status": "ok", "id": cur.lastrowid}
    except Exception as e: db.rollback(); raise HTTPException(status_code=500, detail=str(e))

@router.delete("/api/batteries/{bat_id}")
def delete_battery(bat_id: int, request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = require_perm(request, db, "batteries.delete")
    old = db.execute("SELECT * FROM batteries WHERE id = ?", (bat_id,)).fetchone()
    if not old: raise HTTPException(status_code=404, detail="Не найдена")
    old_dict = dict(old)
    try:
        db.execute("UPDATE batteries SET is_deleted = 1 WHERE id = ?", (bat_id,))
        _audit(db, "battery", bat_id, "delete", user, f"Удалён АКБ {old['capacity']} {old['chemistry']}", json.dumps(old_dict))
        db.commit(); return {"status": "deleted"}
    except Exception as e: db.rollback(); raise HTTPException(status_code=500, detail=str(e))

@router.post("/api/batteries/{bat_id}/restore")
def restore_battery(bat_id: int, request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = require_perm(request, db, "batteries.delete")
    db.execute("UPDATE batteries SET is_deleted = 0 WHERE id = ?", (bat_id,))
    db.commit()
    return {"status": "restored"}

@router.get("/uchet/akb", response_class=HTMLResponse)
def akb_page(request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = get_session_user(request, db)
    
    if not user:
        return RedirectResponse(url="/registry", status_code=303)

    can_edit = user_can(user, "batteries.edit")
    can_create = user_can(user, "batteries.create")
    can_delete = user_can(user, "batteries.delete")

    rows = db.execute("SELECT * FROM batteries WHERE is_deleted=0 OR is_deleted IS NULL ORDER BY capacity DESC, chemistry ASC").fetchall()
    batteries = [dict(r) for r in rows]

    totals = {k: 0 for k, _ in CATEGORIES}
    for b in batteries:
        gk = "not_bg" if b["category"] == "not_bg_dop" else b["category"]
        if gk in totals: totals[gk] += b["quantity"]
    grand_total = sum(b["quantity"] for b in batteries)

    stat_colors = {
        "regular": "#6366f1",
        "gum": "#22c55e",
        "dop": "#3b82f6",
        "exchange": "#f59e0b",
        "not_bg": "#ef4444",
    }
    stat_cards = ""
    for key, name in CATEGORIES:
        color = stat_colors.get(key, "#6366f1")
        stat_cards += f"""
        <div class="bento-stat" style="--c:{color}">
          <div class="bento-stat-label"><span class="bento-stat-dot" style="background:{color};box-shadow:0 0 6px {color}"></span>{name}</div>
          <div class="bento-stat-value"><span id="stat-{key}" data-val="{totals[key]}">{_fmt_num(totals[key])}</span><small>шт</small></div>
        </div>"""

    panels_html = ""
    for cat_key, cat_name in CATEGORIES:
        cat_bats = [b for b in batteries if b["category"] == cat_key or (cat_key == "not_bg" and b["category"] == "not_bg_dop")]
        if not cat_bats: continue
        cat_total = sum(b["quantity"] for b in cat_bats)
        rows_html = "".join(_render_akb_row(b, can_edit, can_delete) for b in cat_bats)
        cards_html = "".join(_render_akb_card(b, can_edit, can_delete) for b in cat_bats)
        
        panels_html += f"""
        <div class="glass cat-panel" id="sec-{cat_key}">
          <div class="cat-head {cat_key}">
            <h3>{cat_name}</h3>
            <span class="cat-total" data-val="{cat_total}">{_fmt_num(cat_total)} шт</span>
          </div>
          <div class="table-wrap">
            <table class="akb-table">
              <thead><tr><th>Ёмкость</th><th>Химия</th><th>Примечание</th><th class="right">Количество</th></tr></thead>
              <tbody>{rows_html}</tbody>
            </table>
          </div>
          <div class="akb-cards">{cards_html}</div>
        </div>"""

    add_btn = ""
    if can_create:
        add_btn = '<button class="btn btn-primary add-btn" onclick="openAddBatModal()">➕ Добавить</button>'

    status_html = '<span class="dot admin"></span><span>Режим администратора</span>' if user["role"] == "admin" else f'<span class="dot user"></span><span>👤 {_esc(user["username"])}</span>'

    chem_opts = "".join([f'<option value="{c}">{c}</option>' for c in CHEMISTRIES])

    html = (
        AKB_HTML
        .replace("__THEME_INIT__", THEME_INIT_SCRIPT).replace("__THEME_JS__", THEME_JS)
        .replace("__DRAWER_CSS__", DRAWER_CSS).replace("__DRAWER_HTML__", build_drawer(user, "akb")).replace("__DRAWER_JS__", DRAWER_JS)
        .replace("__STATUS_HTML__", status_html)
        .replace("__TOTAL__", str(grand_total)).replace("__TOTAL_FMT__", _fmt_num(grand_total))
        .replace("__STAT_CARDS__", stat_cards).replace("__CATEGORY_PANELS__", panels_html).replace("__ADD_BTN__", add_btn)
        .replace("__CHEM_OPTIONS__", chem_opts)
    )
    return HTMLResponse(content=inject_pwa(html), headers={"Cache-Control": "no-store"})
