"""API управления пользователями (только для админа)."""
import json
import time
from maintenance import audit
from fastapi import File, UploadFile, Response
import sqlite3
import traceback
from datetime import datetime
from typing import List, Literal, Optional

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
        if not username or not username.isprintable() or len(username)>80 or any(
                r[0].casefold()==username.casefold() for r in db.execute("SELECT username FROM users")):
            raise HTTPException(409, "Проверьте имя. Возможно оно занято.")
            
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
        audit(db, admin, f"Создание · {username} · {role} · {perm_json}", action="create")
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


def _permission_delta(raw, new):
    try:
        old = set(json.loads(raw or "[]"))
    except (ValueError, TypeError):
        return "Предыдущие права не удалось прочитать · Текущие: " + ", ".join(sorted(set(new)))
    new = set(new)
    added, removed = sorted(new - old), sorted(old - new)
    return " · ".join((["Добавлены: " + ", ".join(added)] if added else []) +
                      (["Отозваны: " + ", ".join(removed)] if removed else [])) or "Без изменений"


@router.patch("/api/admin/users/{user_id}/permissions")
def update_user_permissions(user_id: int, data: PermissionsUpdate, request: Request,
                            db: sqlite3.Connection = Depends(get_db)):
    db.execute("BEGIN IMMEDIATE")
    admin = _require_admin(request, db)
    row = db.execute("SELECT role FROM users WHERE id = ?", (user_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404)
    if row["role"] == "admin":
        raise HTTPException(status_code=400, detail="Нельзя менять права администратора")
    clean = list(dict.fromkeys(p for p in data.permissions if p in PERMISSIONS_DEF))
    target = db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if _permission_delta(target["permissions"], clean) == "Без изменений":
        db.rollback()
        return {"status": "ok", "changed": False}
    protect_draft(db, user_id, permissions=clean)
    if "kiosk" in clean and not target["password_hash"]:
        raise HTTPException(422,"Сначала задайте пароль пользователю через кнопку с ключом")
    from security import is_kiosk
    if is_kiosk(dict(target)) != ("kiosk" in clean):
        admin = _require_admin(request,db)
        action = "включён" if "kiosk" in clean else "выключен"
        db.execute("""INSERT INTO audit_log(entity_type,entity_id,action,user_id,user_name,details,created_at)
                      VALUES('user',?,'update',?,?,?,?)""",
                   (user_id,admin["id"],admin["username"],f"Киоск {action} · {target['username']}",datetime.now().strftime("%d.%m.%Y %H:%M")))
    try:
        audit(db, admin, f"Права · {target['username']} · {_permission_delta(target['permissions'], clean)}", user_id, "user")
        db.execute("UPDATE users SET permissions = ? WHERE id = ?", (json.dumps(clean), user_id))
        db.commit()
        return {"status": "ok"}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


@router.patch("/api/admin/users/{user_id}/password")
def update_user_password(user_id: int, data: PasswordUpdate, request: Request,
                        db: sqlite3.Connection = Depends(get_db)):
    admin = _require_admin(request, db)
    target = account(db, user_id)
    if target["role"]=="admin" and not data.password.strip():
        raise HTTPException(422, "Администратору нужен пароль")
    pwd = (data.password or "").strip()
    if not pwd:
        protect_draft(db, user_id)
        from security import is_kiosk
        target = db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        if target and is_kiosk(dict(target)):
            raise HTTPException(422, "Перед удалением пароля отключите режим киоска")
    if pwd and len(pwd) < 4:
        raise HTTPException(status_code=400, detail="Минимум 4 символа")
        
    pwd_bytes = pwd.encode('utf-8')[:72]
    pwd_hash = pwd_context.hash(pwd_bytes.decode('utf-8', errors='ignore')) if pwd else ""
    
    try:
        audit(db, admin, "Изменение пароля · " + target["username"], user_id, "user")
        db.execute("DELETE FROM admin_sessions WHERE uid=?", (user_id,))
        db.execute("UPDATE users SET password_hash = ? WHERE id = ?", (pwd_hash, user_id))
        db.commit()
        return {"status": "ok"}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/api/admin/users/{user_id}")
def delete_user_api(user_id: int, request: Request, db: sqlite3.Connection = Depends(get_db)):
    db.execute("BEGIN IMMEDIATE")
    admin = _require_admin(request, db)
    row = db.execute("SELECT role FROM users WHERE id = ?", (user_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404)
    if row["role"] == "admin":
        raise HTTPException(status_code=400, detail="Нельзя удалить администратора")
    protect_draft(db, user_id)
    target = account(db, user_id)
    try:
        audit(db, admin, "Удаление · " + target["username"], user_id, "user", "delete")
        db.execute("DELETE FROM admin_sessions WHERE uid=?", (user_id,))
        db.execute("DELETE FROM admin_profiles WHERE uid=?", (user_id,))
        db.execute("DELETE FROM users WHERE id = ?", (user_id,))
        db.commit()
        return {"status": "deleted"}
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


def protect_draft(db, uid, role="user", permissions=()):
    if role == "admin":
        return
    for table, key in (("tech_counts", "tech_warehouse"), ("unit_counts", "warehouse")):
        if db.execute(f"SELECT 1 FROM {table} WHERE state='draft' AND owner=?", (uid,)).fetchone():
            if "kiosk" in permissions or not {"menu."+key, key+".inventory"} <= set(permissions):
                raise HTTPException(409, "У пользователя открыта инвентаризация. Сохраните доступ к ней.")


class Profile(BaseModel):
    username: str
    role: Literal["admin", "user"]
    kiosk: StrictBool
    registry: StrictBool
    tasks: StrictBool
    permissions: Optional[List[str]] = None


@router.patch("/api/admin/users/{uid}/profile")
def edit_profile(uid: int, data: Profile, request: Request, db=Depends(get_db)):
    with db:
        db.execute("BEGIN IMMEDIATE")
        admin = _require_admin(request, db)
        old = account(db, uid)
        name = data.username.strip()
        if not name or len(name) > 80 or not name.isprintable():
            raise HTTPException(422, "Проверьте имя пользователя")
        if any(r[0].casefold() == name.casefold() for r in db.execute(
                "SELECT username FROM users WHERE id<>?", (uid,))):
            raise HTTPException(409, "Имя занято")
        changed = old["role"] != data.role
        if (old["username"] == "admin" and name != "admin") or changed and (
                uid == admin["id"] or old["username"] == "admin"):
            raise HTTPException(409, "Защищённая учётная запись")
        raw = old["permissions"]
        if data.permissions is not None:
            raw = json.dumps([k for k in data.permissions if k in PERMISSIONS_DEF])
        perms = json.loads(raw or "[]")
        if changed and data.role == "admin" and not old["password_hash"]:
            raise HTTPException(422, "Сначала установите пароль")
        if data.role == "user" and "kiosk" in perms and not old["password_hash"]:
            raise HTTPException(422, "Для киоска нужен пароль")
        if changed or data.permissions is not None:
            protect_draft(db, uid, data.role, perms)
        if name != old["username"]:
            for table, field in (("tasks","assigned_to"), ("tasks","created_by"), ("info_comments","user_name")):
                db.execute(f"UPDATE {table} SET {field}=? WHERE {field}=?", (name, old["username"]))
        db.execute("UPDATE users SET username=?,role=?,permissions=?,show_in_kiosk=?,show_in_registry=? WHERE id=?",
                   (name, data.role, raw, data.kiosk, data.registry, uid))
        db.execute("UPDATE admin_profiles SET hide_kiosk=?,hide_registry=?,show_tasks=? WHERE uid=?",
                   (not data.kiosk, not data.registry, data.tasks, uid))
        if changed or name != old["username"] or data.permissions is not None:
            db.execute("DELETE FROM admin_sessions WHERE uid=?", (uid,))
        audit(db, admin, f"{old['username']} → {name} · {data.role} · киоск {int(data.kiosk)}, "
              f"закупки {int(data.registry)}, задачи {int(data.tasks)}" +
              (" · права " + _permission_delta(old["permissions"], perms) if data.permissions is not None else ""), uid, "user")
    return {"ok": True}


def account(db, uid):
    row = db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    if not row:
        raise HTTPException(404, "Пользователь не найден")
    db.execute("INSERT OR IGNORE INTO admin_profiles(uid) VALUES(?)", (uid,))
    return row


@router.post("/api/admin/users/{uid}/access")
def change_access(uid: int, action: Literal["logout","unblock","hour","day","week","block"],
                  request: Request, db=Depends(get_db)):
    with db:
        db.execute("BEGIN IMMEDIATE")
        admin = _require_admin(request, db)
        target = account(db, uid)
        if action != "logout":
            if uid == admin["id"] or target["username"] == "admin":
                raise HTTPException(409, "Нельзя заблокировать эту запись")
            if action != "unblock":
                protect_draft(db, uid)
            until = {"hour":3600,"day":86400,"week":604800,"block":4102444800,"unblock":0}[action]
            db.execute("UPDATE admin_profiles SET blocked=? WHERE uid=?",
                       (int(time.time()) + until if until else 0, uid))
        db.execute("DELETE FROM admin_sessions WHERE uid=?", (uid,))
        label = dict(logout="Выход на всех устройствах", unblock="Разблокировка", hour="Блокировка на час",
                     day="Блокировка на сутки", week="Блокировка на неделю", block="Блокировка")[action]
        audit(db, admin, label + " · " + target["username"], uid, "user")
    return {"ok": True}


@router.post("/api/admin/users/{uid}/avatar")
def avatar(uid: int, request: Request, photo: UploadFile = File(...), db=Depends(get_db)):
    admin = _require_admin(request, db)
    from PIL import Image, ImageOps
    from io import BytesIO
    raw = photo.file.read(4_000_001)
    if len(raw) > 4_000_000:
        raise HTTPException(422, "Фото больше 4 МБ")
    try:
        with Image.open(BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as img:
            if img.width * img.height > 20000000:
                raise ValueError()
            buf = BytesIO()
            ImageOps.fit(ImageOps.exif_transpose(img).convert("RGB"), (128, 128)).save(buf, "JPEG")
    except (ValueError, OSError, Image.DecompressionBombError):
        raise HTTPException(422, "Нужно фото JPG, PNG или WebP до 20 Мп")
    with db:
        target = account(db, uid)
        db.execute("UPDATE admin_profiles SET avatar=? WHERE uid=?", (buf.getvalue(), uid))
        audit(db, admin, "Фото профиля · " + target["username"], uid, "user")
    return {"ok": True}


@router.get("/api/admin/users/{uid}/avatar")
def read_avatar(uid: int, request: Request, db=Depends(get_db)):
    db.execute("BEGIN IMMEDIATE")
    admin = _require_admin(request, db)
    return profile_photo(db, uid)


@router.get("/api/profile/photo")
def my_photo(request: Request, db=Depends(get_db)):
    user = get_session_user(request, db)
    if not user:
        raise HTTPException(401)
    return profile_photo(db, user["id"])


def profile_photo(db, uid):
    row = db.execute("SELECT avatar FROM admin_profiles WHERE uid=?", (uid,)).fetchone()
    if not row or not row[0]:
        raise HTTPException(404)
    return Response(row[0], media_type="image/jpeg")
