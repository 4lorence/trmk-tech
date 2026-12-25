"""Отдельная страница /admin — только для роли admin."""
import maintenance as m
from typing import Literal
from pathlib import Path
from pydantic import BaseModel, Field, StrictBool
from config import PERMISSIONS_DEF
from security import expire, session_key
import shutil
import time
import sqlite3
import json
import os
import tempfile
from starlette.background import BackgroundTask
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
def admin_page(request: Request, tab: str = "users", page: int=1, query: str="", day: str="", db: sqlite3.Connection = Depends(get_db)):
    try:
        user = _require_admin(request, db)
        if tab not in ("users","history","visits","roles","server","sessions","updates","backups","settings","analytics"):
            tab = "users"

        users = db.execute("SELECT * FROM users ORDER BY CASE WHEN role='admin' THEN 0 ELSE 1 END, username COLLATE NOCASE ASC").fetchall()
        db.create_function("fold", 1, lambda value: str(value or "").casefold())
        page = min(1000000,max(1,page))
        def logs(table, fields):
            parts = " || ' ' || ".join(f"fold({key})" for key in fields)
            return db.execute(f"""SELECT * FROM {table} WHERE instr({parts},?)
                AND (?='' OR substr(created_at,1,10)=?) ORDER BY id DESC LIMIT ? OFFSET ?""",
                (query.strip().casefold(),day,".".join(day.split("-")[::-1]),AUDIT_LIMIT+1,(page-1)*AUDIT_LIMIT)).fetchall()
        audit_rows = logs("audit_log", ["user_name","action","entity_type","details"]) if tab=="history" else []
        visit_rows = logs("visit_log", ["user_name","ip","path"]) if tab=="visits" else []
        more = len(audit_rows or visit_rows)>AUDIT_LIMIT
        audit_rows, visit_rows = audit_rows[:AUDIT_LIMIT], visit_rows[:VISIT_LIMIT]
        html = render_admin_page([dict(u) for u in users], [dict(r) for r in audit_rows], [dict(v) for v in visit_rows], active_tab=tab)
        html = html.replace("__MORE__", str(int(more)))
        html = (
            html.replace("__THEME_INIT__", THEME_INIT_SCRIPT).replace("__THEME_JS__", THEME_JS)
            .replace("__DRAWER_CSS__", DRAWER_CSS).replace("__DRAWER_HTML__", build_drawer(user, "admin")).replace("__DRAWER_JS__", DRAWER_JS)
        )
        return HTMLResponse(content=inject_pwa(html), headers={"Cache-Control": "no-store"})
    except HTTPException:
        raise
    except Exception:
        m.LOG.exception("Ошибка панели управления")
        return PlainTextResponse("Не удалось открыть панель", status_code=500)


@router.get("/api/admin/backup/db")
def backup_database(request: Request, db: sqlite3.Connection = Depends(get_db)):
    _require_admin(request, db)
    if not os.path.exists(DB_NAME):
        raise HTTPException(status_code=404, detail="Файл базы данных не найден")
    
    filename = f"db_backup_{datetime.now().strftime('%Y%m%d_%H%M')}.db"
    with tempfile.NamedTemporaryFile(delete=False) as temp:
        path = Path(temp.name)
    try:
        m.snapshot(path)
        with db:
            m.audit(db, _require_admin(request, db), "Скачивание базы", action="download")
        return FileResponse(path, media_type="application/x-sqlite3", filename=filename,
                            background=BackgroundTask(path.unlink))
    except Exception:
        path.unlink(missing_ok=True)
        raise


@router.get("/api/admin/backup/code")
def backup_code(request: Request, db: sqlite3.Connection = Depends(get_db)):
    _require_admin(request, db)
    
    zip_buffer = tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024)
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
        for root, dirs, files in os.walk("."):
            dirs[:] = [d for d in dirs if not d.startswith(".") and
                       d not in ("logs", "backups", "venv", "node_modules", "__pycache__")
                       and (root != "." or d in ("static","templates","routers","tests","model_files"))]
            # Исключаем системные папки и кэш
            if any(exclude in root for exclude in ["/venv", "__pycache__", ".git", "node_modules"]):
                continue
                
            for file in files:
                # Исключаем саму базу и временные файлы
                if (file.startswith((".", DB_NAME)) or file.endswith((".pyc",".db",".sqlite3"))
                        or (root == "." and not file.endswith((".py",".md",".txt",".sh")))
                        or os.path.islink(os.path.join(root, file))):
                    continue
                
                file_path = os.path.join(root, file)
                # Записываем в архив
                zip_file.write(file_path, file_path)
    
    with db:
        m.audit(db, _require_admin(request, db), "Скачивание кода", action="download")
    zip_buffer.seek(0)
    filename = f"site_backup_{datetime.now().strftime('%Y%m%d_%H%M')}.zip"
    
    return StreamingResponse(
        iter(lambda: zip_buffer.read(256 * 1024), b""),
        background=BackgroundTask(zip_buffer.close),
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


@router.post("/api/admin/audit/{log_id}/rollback")
def rollback_audit(log_id: int, request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = _require_admin(request, db)
        
    log = db.execute("SELECT * FROM audit_log WHERE id = ?", (log_id,)).fetchone()
    if not log or not log["old_data"]:
        raise HTTPException(status_code=400, detail="Нет данных для отката")

    if log["entity_type"] == "warehouse_item":
        raise HTTPException(409, "Старая версия склада доступна только для просмотра")
    old = json.loads(log["old_data"])
    entity_id = log["entity_id"]
    now = datetime.now().strftime("%d.%m.%Y %H:%M")

    try:
        if log["entity_type"] == "battery":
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


@router.get("/api/admin/warehouse-analytics")
def warehouse_analytics(request: Request, days: int = 30, recipient: str = "", start_date: str = "", end_date: str = "", db=Depends(get_db)):
    _require_admin(request, db)
    from datetime import date
    if start_date or end_date:
        try:
            if date.fromisoformat(start_date) > date.fromisoformat(end_date): raise ValueError()
        except ValueError:
            raise HTTPException(422, 'Некорректный диапазон дат')
        days = 0
    if days not in (0, 1, 7, 30, 90, 365):
        raise HTTPException(422, "Некорректный период")
    # created_at is SQLite UTC; issued_at may use a localized display format.
    where = """operation='out' AND month_label='Киоск (планшет)'
        AND (?=0 OR datetime(created_at)>=datetime('now', ?))
        AND (?='' OR user_name=?) AND (?='' OR date(created_at)>=?) AND (?='' OR date(created_at)<=?)"""
    params = (days, f"-{days} days", recipient, recipient, start_date, start_date, end_date, end_date)
    source = " FROM tech_warehouse_moves WHERE " + where
    # Keep historical movements, including inventory-archived rows.
    def rows(sql):
        return [dict(row) for row in db.execute(sql, params)]
    return {
        "days": days,
        "recipient": recipient,
        "unique_items": rows("SELECT COUNT(*) AS n FROM (SELECT name,category,unit"+source+" GROUP BY name,category,unit)")[0]["n"],
        "summary": rows("SELECT COUNT(DISTINCT user_name) AS recipients, COUNT(DISTINCT COALESCE(issue_id,-id)) AS issues, COUNT(*) AS lines, SUM(CASE WHEN issue_id IS NULL THEN 1 ELSE 0 END) AS ungrouped" + source)[0],
        "recipients": rows("SELECT user_name AS recipient, COUNT(DISTINCT COALESCE(issue_id,-id)) AS issues, COUNT(*) AS lines, MAX(created_at) AS last_issue" + source + " GROUP BY user_name ORDER BY issues DESC,user_name"),
        "units": rows("SELECT unit,SUM(qty) AS quantity" + source + " GROUP BY unit ORDER BY unit"),
        "recipient_units": rows("SELECT user_name AS recipient,unit,SUM(qty) AS quantity" + source + " GROUP BY user_name,unit ORDER BY user_name,unit"),
        "items": rows("SELECT name,category,unit,SUM(qty) AS quantity,COUNT(DISTINCT COALESCE(issue_id,-id)) AS issues" + source + " GROUP BY name,category,unit ORDER BY issues DESC,name LIMIT 100"),
        "daily": rows("SELECT substr(created_at,1,10) AS day,COUNT(DISTINCT COALESCE(issue_id,-id)) AS issues" + source + " GROUP BY day ORDER BY day"),
        "categories": rows("SELECT category,unit,SUM(qty) AS quantity" + source + " GROUP BY category,unit ORDER BY category,unit"),
    }


@router.get("/api/admin/warehouse-history")
def warehouse_history(request: Request, days: int = 30, recipient: str = "", page: int = 1, start_date: str = "", end_date: str = "", db=Depends(get_db)):
    _require_admin(request, db)
    from datetime import date
    if start_date or end_date:
        try:
            if date.fromisoformat(start_date) > date.fromisoformat(end_date): raise ValueError()
        except ValueError:
            raise HTTPException(422, 'Некорректный диапазон дат')
        days = 0
    if days not in (0,1,7,30,90,365) or page < 1 or page > 100000:
        raise HTTPException(422, "Некорректный период или страница")
    source = """ FROM tech_warehouse_moves WHERE operation='out' AND month_label='Киоск (планшет)'
        AND (?=0 OR datetime(created_at)>=datetime('now', ?)) AND (?='' OR user_name=?) AND (?='' OR date(created_at)>=?) AND (?='' OR date(created_at)<=?)"""
    params = (days, f"-{days} days", recipient, recipient, start_date, start_date, end_date, end_date)
    groups = db.execute("SELECT COALESCE(issue_id,-id) AS issue, user_name AS recipient, MAX(created_at) AS date, COUNT(*) AS lines"+source+" GROUP BY issue,user_name ORDER BY date DESC,issue DESC LIMIT 21 OFFSET ?",params+((page-1)*20,)).fetchall()
    result = []
    for group in groups[:20]:
        entry = dict(group)
        entry["items"] = [dict(r) for r in db.execute("SELECT name,category,unit,qty"+source+" AND COALESCE(issue_id,-id)=? AND user_name=? ORDER BY id",params+(entry["issue"],entry["recipient"]))]
        result.append(entry)
    return {"items":result,"more":len(groups)>20,"page":page}


@router.get("/api/admin/overview")
def overview(request: Request, db=Depends(get_db)):
    actor = _require_admin(request, db)
    with db:
        expire(db, int(time.time()))
    sessions = db.execute("""SELECT s.id, s.uid, u.username, s.ip, s.browser, s.started, s.seen,
        s.token=? AS current FROM admin_sessions s JOIN users u ON u.id=s.uid ORDER BY seen DESC""",
        (session_key(request),))
    profiles = db.execute("""SELECT u.id, username, role, permissions, show_in_kiosk, show_in_registry,
        p.blocked,p.last_seen,p.hide_kiosk,p.hide_registry,coalesce(p.show_tasks,1) AS show_tasks,
        p.avatar IS NOT NULL AS photo FROM users u LEFT JOIN admin_profiles p ON u.id=p.uid""")
    return dict(me=actor["id"], sessions=[dict(r) for r in sessions], users=[dict(r) for r in profiles],
                settings=m.settings(db), version=m.VERSION, labels=PERMISSIONS_DEF)


@router.delete("/api/admin/sessions/{sid}")
def revoke(sid: int, request: Request, db=Depends(get_db)):
    with db:
        db.execute("BEGIN IMMEDIATE")
        admin = _require_admin(request, db)
        row = db.execute("SELECT username, ip FROM admin_sessions JOIN users ON users.id=uid WHERE admin_sessions.id=?",
                         (sid,)).fetchone()
        if row:
            db.execute("DELETE FROM admin_sessions WHERE id=?", (sid,))
            m.audit(db, admin, f"Завершена сессия · {row[0]} · {row[1]}")
    return {"ok": True}


class Settings(BaseModel):
    daily: StrictBool
    hour: int = Field(ge=0, le=23)
    retention: int = Field(ge=1, le=365)
    disk: int = Field(ge=1, le=90)
    temperature: int = Field(ge=40, le=100)
    idle: int = Field(ge=0, le=43200)


@router.put("/api/admin/settings")
def update_settings(data: Settings, request: Request, db=Depends(get_db)):
    admin = _require_admin(request, db)
    with db:
        encoded = json.dumps(data.model_dump() if hasattr(data, "model_dump") else data.dict())
        expire(db, int(time.time()))
        m.meta(db, "settings", encoded)
        m.audit(db, admin, "Настройки сайта · " + encoded)
        expire(db, int(time.time()))
    return {"ok": True}


def cpu_sample():
    vals = list(map(int, Path("/proc/stat").read_text().splitlines()[0].split()[1:9]))
    return sum(vals), vals[3] + vals[4]


@router.get("/api/admin/status")
def status(request: Request, db=Depends(get_db)):
    _require_admin(request, db)
    cfg = m.settings(db)
    disk = shutil.disk_usage(".")
    stats = dict(free=disk.free, total=disk.total, database=m.DB.stat().st_size)
    warnings = []
    if disk.free * 100 < disk.total * cfg["disk"]:
        warnings.append("На диске заканчивается место")
    try:
        stats["files"] = sum(p.stat().st_size for p in m.files())
    except (OSError, ValueError):
        warnings.append("Не удалось проверить вложения")
    try:
        stats["uptime"] = int(float(Path("/proc/uptime").read_text().split()[0]))
        memory = {line.split(":")[0]:int(line.split()[1])*1024 for line in
                  Path("/proc/meminfo").read_text().splitlines() if line.startswith(("MemTotal:", "MemAvailable:"))}
        stats["memory"] = memory["MemTotal"]
        stats["used"] = memory["MemTotal"] - memory["MemAvailable"]
        total, idle = cpu_sample()
        time.sleep(0.2)
        end, rest = cpu_sample()
        if end > total:
            stats["cpu"] = round(100 * (1-(rest-idle)/(end-total)), 1)
    except (KeyError, OSError, ValueError, IndexError):
        pass
    try:
        stats["temp"] = round(int(Path("/sys/class/thermal/thermal_zone0/temp").read_text())/1000, 1)
        if stats["temp"] >= cfg["temperature"]:
            warnings.append("Высокая температура процессора")
    except (OSError, ValueError):
        pass
    archives = []
    folders = [m.LOCAL]
    external = bool(os.getenv("TRMK_BACKUP_DIR"))
    if external:
        try:
            folders.append(m.destination())
        except (OSError, ValueError):
            warnings.append("Внешний накопитель недоступен. Проверьте подключение.")
    for folder in folders:
        try:
            for path in m.catalog(folder):
                st = path.stat()
                archives.append(dict(name=path.name, size=st.st_size, time=int(st.st_mtime), external=folder!=m.LOCAL))
        except OSError:
            warnings.append("Каталог копий недоступен")
    archives.sort(key=lambda r:r["time"], reverse=True)
    if not archives or cfg["daily"] and archives[0]["time"] < time.time()-90000:
        warnings.append("Нет свежей резервной копии")
    error = db.execute("SELECT value FROM admin_meta WHERE key='error'").fetchone()
    if error and error[0]:
        warnings.append("Ошибка копирования · " + error[0])
    try:
        pending = json.loads(m.PENDING.read_text())["name"]
    except FileNotFoundError:
        pending = ""
    if pending:
        warnings.append("При перезапуске будет выполнено восстановление из " + pending)
    changes = m.git("log","-12","--date=short","--format=%ad  %h  %s").splitlines()
    return dict(stats=stats, backups=archives, warnings=warnings, external=external, pending=pending,
                changes=changes or ["3.0 · Пользователи, сессии, мониторинг, проверяемые копии"])


@router.post("/api/admin/backups")
def make_backup(request: Request, db=Depends(get_db)):
    actor = _require_admin(request, db)
    try:
        return {"name": m.backup(actor=actor)}
    except Exception as exc:
        raise HTTPException(409, f"Копия не создана. {exc}") from exc


@router.get("/api/admin/backups/{name}")
def download(name: str, request: Request, external: bool=False, db=Depends(get_db)):
    actor = _require_admin(request, db)
    try:
        path = m.selected(name, external)
    except (ValueError, OSError):
        raise HTTPException(404, "Архив не найден")
    with db:
        m.audit(db, actor, "Скачивание копии · " + name, action="download")
    return FileResponse(path, filename=name)


class ArchiveJob(BaseModel):
    name: str
    external: StrictBool
    confirmation: str = ""


@router.post("/api/admin/backups/{operation}")
def archive_job(operation: Literal["verify","restore","cancel"], data: ArchiveJob, request: Request, db=Depends(get_db)):
    actor = _require_admin(request, db)
    try:
        if operation=="restore":
            if data.confirmation != "ВОССТАНОВИТЬ":
                raise HTTPException(422, "Подтвердите восстановление")
            m.schedule(data.name, data.external, actor)
            label = "Назначено восстановление"
        elif operation=="cancel":
            with m.lock():
                if not m.PENDING.exists() or json.loads(m.PENDING.read_text())["name"] != data.name:
                    raise HTTPException(409, "Задание изменилось")
                m.PENDING.unlink()
            label = "Отменено восстановление"
        else:
            with m.lock(), tempfile.TemporaryDirectory() as tmp:
                m.verify(m.selected(data.name, data.external), Path(tmp))
            label = "Копия проверена"
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, sqlite3.Error) as exc:
        with db:
            m.audit(db, actor, "Ошибка проверки архива · " + data.name[:80])
        raise HTTPException(409, "Проверьте целостность архива, доступность диска и свободное место") from exc
    with db:
        m.audit(db, actor, label + " · " + data.name)
    return {"message":label}
