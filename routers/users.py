"""API управления пользователями (только для админа)."""
import json
import sqlite3
import traceback
from datetime import datetime
from typing import List, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse, PlainTextResponse
from pydantic import BaseModel, StrictBool

from config import PERMISSIONS_DEF
from database import get_db
from security import get_session_user, pwd_context

router = APIRouter()


class PermissionsUpdate(BaseModel):
    permissions: List[str]


class PasswordUpdate(BaseModel):
    password: str


def _require_admin(request: Request, db: sqlite3.Connection) -> dict:
    user = get_session_user(request, db)
    if not user or user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Только для администратора")
    return user


class ListVisibility(BaseModel):
    section: Literal["kiosk", "registry"]
    visible: StrictBool


def _set_visibility(db, admin, target, section, visible):
    column, label = {"kiosk": ("show_in_kiosk", "Киоск · получатели"),
                     "registry": ("show_in_registry", "Закупки · заказчики")}[section]
    if bool(target[column]) == visible:
        return
    db.execute(f"UPDATE users SET {column}=? WHERE id=?", (visible, target["id"]))
    action = "показан" if visible else "скрыт"
    db.execute("""INSERT INTO audit_log(entity_type,entity_id,action,user_id,user_name,details,created_at)
                  VALUES('user',?,'update',?,?,?,?)""",
               (target["id"], admin["id"], admin["username"],
                f"{label} · {target['username']} · {action}", datetime.now().strftime("%d.%m.%Y %H:%M")))


@router.patch("/api/admin/users/{user_id}/visibility")
def set_visibility(user_id: int, data: ListVisibility, request: Request, db=Depends(get_db)):
    admin = _require_admin(request, db)
    with db:
        db.execute("BEGIN IMMEDIATE")
        target = db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        if not target or target["role"] != "admin":
            raise HTTPException(404, "Администратор не найден")
        _set_visibility(db, admin, target, data.section, data.visible)
    return {"visible": data.visible}


@router.post("/api/admin/users")
async def create_user(request: Request, db: sqlite3.Connection = Depends(get_db)):
    try:
        admin = _require_admin(request, db)
        form = await request.form()
        username = str(form.get("username") or "").strip()
        password = str(form.get("password") or "").strip()
        role = str(form.get("role") or "user")
        perms = form.getlist("perm")
        
        if role not in ("user", "admin"):
            role = "user"
        if not username:
            return RedirectResponse(url="/admin", status_code=303)
            
        if "kiosk" in perms and (role != "user" or not password):
            raise HTTPException(422,"Для киоска выберите роль «Пользователь» и укажите пароль")
        perm_json = json.dumps([p for p in perms if p in PERMISSIONS_DEF])
        
        # Bcrypt имеет жесткий лимит в 72 БАЙТА.
        pwd_bytes = password.encode('utf-8')[:72]
        pwd_hash = pwd_context.hash(pwd_bytes.decode('utf-8', errors='ignore')) if password else ""
        
        cols = [r["name"] for r in db.execute("PRAGMA table_info(users)").fetchall()]
        
        if "permissions" in cols and "created_at" in cols:
            db.execute(
                "INSERT INTO users (username, password_hash, role, permissions, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (username, pwd_hash, role, perm_json, datetime.now().strftime("%d.%m.%Y %H:%M")),
            )
        elif "permissions" in cols:
            db.execute(
                "INSERT INTO users (username, password_hash, role, permissions) VALUES (?, ?, ?, ?)",
                (username, pwd_hash, role, perm_json),
            )
        else:
            db.execute(
                "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                (username, pwd_hash, role),
            )
        if role == "admin":
            target = db.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
            for section in ("kiosk", "registry"):
                if form.get("show_in_" + section) == "on":
                    _set_visibility(db, admin, target, section, True)
        db.commit()
    except HTTPException:
        raise
    except sqlite3.IntegrityError:
        db.rollback()
        return RedirectResponse(url="/admin", status_code=303)
    except Exception:
        db.rollback()
        return PlainTextResponse(traceback.format_exc(), status_code=500)
        
    return RedirectResponse(url="/admin", status_code=303)


@router.patch("/api/admin/users/{user_id}/permissions")
def update_user_permissions(user_id: int, data: PermissionsUpdate, request: Request,
                            db: sqlite3.Connection = Depends(get_db)):
    _require_admin(request, db)
    row = db.execute("SELECT role FROM users WHERE id = ?", (user_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404)
    if row["role"] == "admin":
        raise HTTPException(status_code=400, detail="Нельзя менять права администратора")
    clean = [p for p in data.permissions if p in PERMISSIONS_DEF]
    target = db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if "kiosk" in clean and not target["password_hash"]:
        raise HTTPException(422,"Сначала задайте пароль пользователю через кнопку с ключом")
    if "kiosk" in clean and db.execute("SELECT 1 FROM tech_counts WHERE state='draft' AND owner=?1 UNION ALL SELECT 1 FROM unit_counts WHERE state='draft' AND owner=?1",(user_id,)).fetchone():
        raise HTTPException(409,"Сначала завершите или отмените инвентаризацию этого пользователя")
    from security import is_kiosk
    if is_kiosk(dict(target)) != ("kiosk" in clean):
        admin = _require_admin(request,db)
        action = "включён" if "kiosk" in clean else "выключен"
        db.execute("""INSERT INTO audit_log(entity_type,entity_id,action,user_id,user_name,details,created_at)
                      VALUES('user',?,'update',?,?,?,?)""",
                   (user_id,admin["id"],admin["username"],f"Киоск {action} · {target['username']}",datetime.now().strftime("%d.%m.%Y %H:%M")))
    try:
        db.execute("UPDATE users SET permissions = ? WHERE id = ?", (json.dumps(clean), user_id))
        db.commit()
        return {"status": "ok"}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


@router.patch("/api/admin/users/{user_id}/password")
def update_user_password(user_id: int, data: PasswordUpdate, request: Request,
                        db: sqlite3.Connection = Depends(get_db)):
    _require_admin(request, db)
    pwd = (data.password or "").strip()
    if not pwd:
        from security import is_kiosk
        target = db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        if target and is_kiosk(dict(target)):
            raise HTTPException(422, "Перед удалением пароля отключите режим киоска")
    if pwd and len(pwd) < 4:
        raise HTTPException(status_code=400, detail="Минимум 4 символа")
        
    pwd_bytes = pwd.encode('utf-8')[:72]
    pwd_hash = pwd_context.hash(pwd_bytes.decode('utf-8', errors='ignore')) if pwd else ""
    
    try:
        db.execute("UPDATE users SET password_hash = ? WHERE id = ?", (pwd_hash, user_id))
        db.commit()
        return {"status": "ok"}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/api/admin/users/{user_id}")
def delete_user_api(user_id: int, request: Request, db: sqlite3.Connection = Depends(get_db)):
    _require_admin(request, db)
    row = db.execute("SELECT role FROM users WHERE id = ?", (user_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404)
    if row["role"] == "admin":
        raise HTTPException(status_code=400, detail="Нельзя удалить администратора")
    try:
        db.execute("DELETE FROM users WHERE id = ?", (user_id,))
        db.commit()
        return {"status": "deleted"}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))
