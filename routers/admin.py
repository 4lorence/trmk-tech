"""Отдельная страница /admin — только для роли admin."""
import sqlite3
import json
import os
import io
import zipfile
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, PlainTextResponse, FileResponse, StreamingResponse

from database import get_db
from config import DB_NAME
from security import get_session_user
from templates.admin import render_admin_page
from templates.shared import DRAWER_CSS, DRAWER_JS, THEME_INIT_SCRIPT, THEME_JS, build_drawer, inject_pwa

router = APIRouter()
AUDIT_LIMIT = 200
VISIT_LIMIT = 200

def _require_admin(request: Request, db: sqlite3.Connection):
    user = get_session_user(request, db)
    if not user or user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Только для администратора")
    return user

@router.get("/admin", response_class=HTMLResponse)
def admin_page(request: Request, tab: str = "users", db: sqlite3.Connection = Depends(get_db)):
    try:
        user = _require_admin(request, db)
        if not user: return RedirectResponse(url="/login?error=Требуется+вход+администратора", status_code=303)

        users = db.execute("SELECT * FROM users ORDER BY CASE WHEN role='admin' THEN 0 ELSE 1 END, username COLLATE NOCASE ASC").fetchall()
        audit_rows = db.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (AUDIT_LIMIT,)).fetchall()
        visit_rows = db.execute("SELECT * FROM visit_log ORDER BY id DESC LIMIT ?", (VISIT_LIMIT,)).fetchall()

        html = render_admin_page([dict(u) for u in users], [dict(r) for r in audit_rows], [dict(v) for v in visit_rows], active_tab=tab)
        html = (
            html.replace("__THEME_INIT__", THEME_INIT_SCRIPT).replace("__THEME_JS__", THEME_JS)
            .replace("__DRAWER_CSS__", DRAWER_CSS).replace("__DRAWER_HTML__", build_drawer(user, "admin")).replace("__DRAWER_JS__", DRAWER_JS)
        )
        return HTMLResponse(content=inject_pwa(html), headers={"Cache-Control": "no-store"})
    except Exception as e:
        import traceback
        return PlainTextResponse(traceback.format_exc(), status_code=500)


@router.get("/api/admin/backup/db")
def backup_database(request: Request, db: sqlite3.Connection = Depends(get_db)):
    _require_admin(request, db)
    if not os.path.exists(DB_NAME):
        raise HTTPException(status_code=404, detail="Файл базы данных не найден")
    
    filename = f"db_backup_{datetime.now().strftime('%Y%m%d_%H%M')}.db"
    return FileResponse(DB_NAME, media_type="application/x-sqlite3", filename=filename)


@router.get("/api/admin/backup/code")
def backup_code(request: Request, db: sqlite3.Connection = Depends(get_db)):
    _require_admin(request, db)
    
    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
        for root, dirs, files in os.walk("."):
            # Исключаем системные папки и кэш
            if any(exclude in root for exclude in ["/venv", "__pycache__", ".git", "node_modules"]):
                continue
                
            for file in files:
                # Исключаем саму базу и временные файлы
                if file == DB_NAME or file.endswith(".pyc"):
                    continue
                
                file_path = os.path.join(root, file)
                # Записываем в архив
                zip_file.write(file_path, file_path)
    
    zip_buffer.seek(0)
    filename = f"site_backup_{datetime.now().strftime('%Y%m%d_%H%M')}.zip"
    
    return StreamingResponse(
        zip_buffer,
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


@router.post("/api/admin/audit/{log_id}/rollback")
def rollback_audit(log_id: int, request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = _require_admin(request, db)
        
    log = db.execute("SELECT * FROM audit_log WHERE id = ?", (log_id,)).fetchone()
    if not log or not log["old_data"]:
        raise HTTPException(status_code=400, detail="Нет данных для отката")

    old = json.loads(log["old_data"])
    entity_id = log["entity_id"]
    now = datetime.now().strftime("%d.%m.%Y %H:%M")

    try:
        if log["entity_type"] == "warehouse_item":
            db.execute("""
                UPDATE warehouse_items SET 
                name=?, extra=?, tech_qty=?, stock_qty=?, note=?, is_deleted=0, updated_at=?, updated_by=? 
                WHERE id=?
            """, (old.get("name",""), old.get("extra",""), old.get("tech_qty",0), old.get("stock_qty",0), old.get("note",""), now, user["username"], entity_id))
        elif log["entity_type"] == "battery":
            db.execute("""
                UPDATE batteries SET 
                capacity=?, chemistry=?, category=?, quantity=?, note=?, is_deleted=0, updated_at=?, updated_by=? 
                WHERE id=?
            """, (old.get("capacity",0), old.get("chemistry",""), old.get("category",""), old.get("quantity",0), old.get("note",""), now, user["username"], entity_id))
        
        db.execute(
            "INSERT INTO audit_log (entity_type, entity_id, action, user_id, user_name, details, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (log["entity_type"], entity_id, "update", user["id"], user["username"], f"Откат изменения от {log['created_at']}", now)
        )
        db.commit()
        return {"status": "ok"}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))
