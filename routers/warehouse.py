"""Склад подразделения: страница + API + Экспорт (XLSX / CSV) + Загрузка фото."""
import sqlite3
import io
import csv
import os
import uuid
import shutil
import json
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File
from fastapi.responses import HTMLResponse, StreamingResponse, RedirectResponse
from pydantic import BaseModel

try:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
except ImportError:
    Workbook = None

from config import (WAREHOUSE_SHEETS, WAREHOUSE_SHEET_KEYS, WAREHOUSE_SHEET_LABELS)
from database import get_db
from security import get_session_user, require_perm, user_can
from templates.shared import (DRAWER_CSS, DRAWER_JS, THEME_INIT_SCRIPT, THEME_JS, build_drawer, inject_pwa)
from templates.warehouse import render_warehouse_page
from utils import _esc, _fmt_num

router = APIRouter()

class WarehouseCreate(BaseModel):
    sheet: str
    name: str
    extra: Optional[str] = ""
    note: Optional[str] = ""
    tech_qty: int = 0
    stock_qty: int = 0

class WarehouseUpdate(BaseModel):
    name: Optional[str] = None
    extra: Optional[str] = None
    note: Optional[str] = None
    tech_qty: Optional[int] = None
    stock_qty: Optional[int] = None

def _audit(db, entity_id, action, user, details, old_data=None):
    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    db.execute(
        "INSERT INTO audit_log (entity_type, entity_id, action, user_id, user_name, details, created_at, old_data) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        ("warehouse_item", entity_id, action, (user or {}).get("id"), (user or {}).get("username") or "—", details, now, old_data),
    )

def _full_name(item) -> str:
    base = item["name"]
    extra = item["extra"] if "extra" in item.keys() else ""
    if extra: return f"{base} ({extra})"
    return base

@router.get("/api/export/warehouse")
def export_warehouse(db: sqlite3.Connection = Depends(get_db)):
    headers = ["Лист", "Наименование", "Дополнительно", "Примечание", "ТЭЧ", "Склад", "Всего", "Обновлено", "Кем"]
    rows_data = []
    rows = db.execute("SELECT * FROM warehouse_items WHERE is_deleted = 0 OR is_deleted IS NULL ORDER BY sheet, display_order, id").fetchall()
    for r in rows:
        sheet_label = WAREHOUSE_SHEET_LABELS.get(r["sheet"], {}).get("short", r["sheet"])
        total = r["tech_qty"] + r["stock_qty"]
        rows_data.append([sheet_label, r["name"], r["extra"] or "", r["note"] or "", r["tech_qty"], r["stock_qty"], total, r["updated_at"] or "", r["updated_by"] or ""])

    if Workbook:
        wb = Workbook(); ws = wb.active; ws.title = "Склад"; ws.append(headers)
        for cell in ws[1]: cell.font = Font(bold=True); cell.fill = PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid")
        for row in rows_data: ws.append(row)
        for col in ws.columns: ws.column_dimensions[col[0].column_letter].width = max(len(str(cell.value or '')) for cell in col) + 4
        buf = io.BytesIO(); wb.save(buf); buf.seek(0)
        return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": "attachment; filename=warehouse_export.xlsx"})

    output = io.StringIO(); writer = csv.writer(output, delimiter=';', quoting=csv.QUOTE_MINIMAL)
    writer.writerow(headers); writer.writerows(rows_data)
    content = output.getvalue().encode('utf-8-sig')
    return StreamingResponse(io.BytesIO(content), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": "attachment; filename=warehouse_export.csv"})

@router.post("/api/warehouse")
def create_item(data: WarehouseCreate, request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = require_perm(request, db, "warehouse.create")
    if data.sheet not in WAREHOUSE_SHEET_KEYS: raise HTTPException(status_code=400, detail="Неизвестный лист")
    name = (data.name or "").strip()
    if not name: raise HTTPException(status_code=400, detail="Введите наименование")
    extra = (data.extra or "").strip()[:80]
    note = (data.note or "").strip()[:200]
    now = datetime.now().strftime("%d.%m.%Y %H:%M")

    try:
        row = db.execute("SELECT COALESCE(MAX(display_order), 0) FROM warehouse_items WHERE sheet = ?", (data.sheet,)).fetchone()
        next_order = (row[0] if row else 0) + 10
        cur = db.cursor()
        cur.execute("INSERT INTO warehouse_items (sheet, name, extra, tech_qty, stock_qty, note, display_order, updated_at, updated_by, is_deleted) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0)", (data.sheet, name, extra, data.tech_qty, data.stock_qty, note, next_order, now, user["username"]))
        new_id = cur.lastrowid
        _audit(db, new_id, "create", user, f"Добавлено на лист «{WAREHOUSE_SHEET_LABELS[data.sheet]['short']}»: {name}")
        db.commit()
        return {"status": "ok", "id": new_id}
    except Exception as e:
        db.rollback(); raise HTTPException(status_code=500, detail=str(e))

@router.patch("/api/warehouse/{item_id}")
def update_item(item_id: int, data: WarehouseUpdate, request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = require_perm(request, db, "warehouse.edit")
    old = db.execute("SELECT * FROM warehouse_items WHERE id = ?", (item_id,)).fetchone()
    if not old: raise HTTPException(status_code=404, detail="Позиция не найдена")
    
    old_dict = dict(old)
    updates, params, changes = [], [], []
    
    tech_diff, stock_diff = 0, 0

    if data.name is not None and data.name.strip() != old["name"]:
        updates.append("name = ?"); params.append(data.name.strip()[:200]); changes.append(f"название «{old['name']}» → «{data.name.strip()}»")
    if data.extra is not None and data.extra.strip() != (old["extra"] or ""):
        updates.append("extra = ?"); params.append(data.extra.strip()[:80]); changes.append(f"доп. «{old['extra']}» → «{data.extra.strip()}»")
    if data.note is not None and data.note.strip() != (old["note"] or ""):
        updates.append("note = ?"); params.append(data.note.strip()[:200]); changes.append(f"примечание «{old['note']}» → «{data.note.strip()}»")
    if data.tech_qty is not None and data.tech_qty != old["tech_qty"]:
        tech_diff = data.tech_qty - old["tech_qty"]
        updates.append("tech_qty = ?"); params.append(data.tech_qty); changes.append(f"ТЭЧ {old['tech_qty']} → {data.tech_qty}")
    if data.stock_qty is not None and data.stock_qty != old["stock_qty"]:
        stock_diff = data.stock_qty - old["stock_qty"]
        updates.append("stock_qty = ?"); params.append(data.stock_qty); changes.append(f"Склад {old['stock_qty']} → {data.stock_qty}")

    if not updates: return {"status": "no_change"}

    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    updates.extend(["updated_at = ?", "updated_by = ?"])
    params.extend([now, user["username"], item_id])

    try:
        db.execute(f"UPDATE warehouse_items SET {', '.join(updates)} WHERE id = ?", params)
        _audit(db, item_id, "update", user, f"{_full_name(old)}: " + "; ".join(changes), json.dumps(old_dict))
        
        # Запись истории прихода/расхода
        if tech_diff != 0 or stock_diff != 0:
            db.execute(
                "INSERT INTO warehouse_movements (item_id, tech_diff, stock_diff, user_name, created_at) VALUES (?, ?, ?, ?, ?)",
                (item_id, tech_diff, stock_diff, user["username"], now)
            )
            
        db.commit()
        return {"status": "ok"}
    except Exception as e:
        db.rollback(); raise HTTPException(status_code=500, detail=str(e))

# НОВЫЙ ЭНДПОИНТ ДЛЯ ИСТОРИИ
@router.get("/api/warehouse/{item_id}/history")
def get_item_history(item_id: int, db: sqlite3.Connection = Depends(get_db)):
    rows = db.execute("SELECT * FROM warehouse_movements WHERE item_id = ? ORDER BY id DESC LIMIT 50", (item_id,)).fetchall()
    return [dict(r) for r in rows]

@router.delete("/api/warehouse/{item_id}")
def delete_item(item_id: int, request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = require_perm(request, db, "warehouse.delete")
    old = db.execute("SELECT * FROM warehouse_items WHERE id = ?", (item_id,)).fetchone()
    if not old: raise HTTPException(status_code=404, detail="Позиция не найдена")
    
    old_dict = dict(old)
    try:
        db.execute("UPDATE warehouse_items SET is_deleted = 1 WHERE id = ?", (item_id,))
        _audit(db, item_id, "delete", user, f"В архив: {_full_name(old)}", json.dumps(old_dict))
        db.commit()
        return {"status": "archived"}
    except Exception as e:
        db.rollback(); raise HTTPException(status_code=500, detail=str(e))

@router.post("/api/warehouse/{item_id}/restore")
def restore_item(item_id: int, request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = require_perm(request, db, "warehouse.delete")
    try:
        db.execute("UPDATE warehouse_items SET is_deleted = 0 WHERE id = ?", (item_id,))
        _audit(db, item_id, "restore", user, f"Восстановлено из архива (ID {item_id})")
        db.commit()
        return {"status": "restored"}
    except Exception as e:
        db.rollback(); raise HTTPException(status_code=500, detail=str(e))

@router.post("/api/warehouse/{item_id}/image")
async def upload_image(item_id: int, request: Request, file: UploadFile = File(...), db: sqlite3.Connection = Depends(get_db)):
    require_perm(request, db, "warehouse.edit")
    old = db.execute("SELECT image_path FROM warehouse_items WHERE id = ?", (item_id,)).fetchone()
    if not old: raise HTTPException(status_code=404, detail="Позиция не найдена")

    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in [".jpg", ".jpeg", ".png", ".webp", ".gif"]: raise HTTPException(status_code=400, detail="Только картинки")

    filename = f"{uuid.uuid4().hex}{ext}"
    filepath = os.path.join("static/uploads", filename)
    with open(filepath, "wb") as buffer: shutil.copyfileobj(file.file, buffer)

    db.execute("UPDATE warehouse_items SET image_path = ? WHERE id = ?", (filename, item_id))
    db.commit()
    return {"status": "ok", "image_path": filename}

@router.get("/uchet/warehouse", response_class=HTMLResponse)
def warehouse_page(request: Request, sheet: str = "ov", archived: int = 0, db: sqlite3.Connection = Depends(get_db)):
    user = get_session_user(request, db)
    
    if not user:
        return RedirectResponse(url="/registry", status_code=303)
        
    if sheet not in WAREHOUSE_SHEET_KEYS: sheet = "ov"
    can_edit = user_can(user, "warehouse.edit")
    can_create = user_can(user, "warehouse.create")
    can_delete = user_can(user, "warehouse.delete")

    if archived:
        where_clause = "WHERE sheet = ? AND is_deleted = 1"
    else:
        where_clause = "WHERE sheet = ? AND (is_deleted = 0 OR is_deleted IS NULL)"

    items = db.execute(f"SELECT * FROM warehouse_items {where_clause} ORDER BY display_order, id", (sheet,)).fetchall()
    totals = db.execute("SELECT COUNT(*) AS cnt, COALESCE(SUM(tech_qty),0) AS t, COALESCE(SUM(stock_qty),0) AS s FROM warehouse_items WHERE is_deleted = 0 OR is_deleted IS NULL").fetchone()
    total_all = totals["t"] + totals["s"]
    counts_rows = db.execute("SELECT sheet, COUNT(*) AS c FROM warehouse_items WHERE is_deleted = 0 OR is_deleted IS NULL GROUP BY sheet").fetchall()
    sheet_counts = {r["sheet"]: r["c"] for r in counts_rows}

    status_html = '<span class="dot admin"></span><span>Режим администратора</span>' if user["role"] == "admin" else f'<span class="dot user"></span><span>👤 {_esc(user["username"])}</span>'

    html = render_warehouse_page(
        items=[dict(r) for r in items], active_sheet=sheet, is_archived=bool(archived),
        total_items=totals["cnt"] or 0, total_tech=totals["t"] or 0, total_stock=totals["s"] or 0, total_all=total_all,
        sheet_counts=sheet_counts, can_edit=can_edit, can_create=can_create, can_delete=can_delete,
        status_html=status_html, drawer_html=build_drawer(user, "warehouse"),
        theme_init=THEME_INIT_SCRIPT, theme_js=THEME_JS, drawer_css=DRAWER_CSS, drawer_js=DRAWER_JS,
        sheet_labels=WAREHOUSE_SHEET_LABELS,
    )

    return HTMLResponse(content=inject_pwa(html), headers={"Cache-Control": "no-store"})
