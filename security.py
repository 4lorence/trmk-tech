"""Сессии, хеширование паролей, проверка прав."""
import hmac
import time
from maintenance import settings
import json
import secrets
import sqlite3
from typing import Optional

from fastapi import HTTPException, Request
from passlib.context import CryptContext

from config import SECRET_FILE, PERMISSIONS_DEF


def _load_or_create_secret() -> str:
    import os
    if os.path.exists(SECRET_FILE):
        with open(SECRET_FILE, "r", encoding="utf-8") as f:
            return f.read().strip()
    token = secrets.token_urlsafe(32)
    with open(SECRET_FILE, "w", encoding="utf-8") as f:
        f.write(token)
    return token


SESSION_SECRET = _load_or_create_secret()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def token_key(token):
    return hmac.digest(SESSION_SECRET.encode(), token.encode(), "sha256").hex()


def session_key(request):
    return token_key(request.cookies.get("session", ""))


def make_session(user_id, request, db):
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    db.execute("DELETE FROM admin_sessions WHERE token=? OR started<=?",
               (session_key(request), now - 30 * 86400))
    db.execute("INSERT INTO admin_sessions(token,uid,started,seen,ip,browser) VALUES(?,?,?,?,?,?)",
               (token_key(token), user_id, now, now,
                request.client.host if request.client else "", request.headers.get("user-agent", "")[:240]))
    db.execute("INSERT OR IGNORE INTO admin_profiles(uid) VALUES(?)", (user_id,))
    db.execute("UPDATE admin_profiles SET last_seen=? WHERE uid=?", (now, user_id))
    return token


def idle_seconds(user, cfg):
    """Unattended displays must have a dedicated, limited account."""
    if cfg["keep_kiosk"] and is_kiosk(user):
        return 0
    if cfg["keep_farm"] and user.get("role") == "user":
        perms = user_perms_set(user)
        if "menu.printers" in perms and perms <= {"menu.printers", "printers.camera"}:
            return 0
    return cfg["idle"] * 60


def expire(db, now):
    cfg = settings(db)
    db.execute("DELETE FROM admin_sessions WHERE started<=?", (now - 30 * 86400,))
    if cfg["idle"]:
        sessions = db.execute("""SELECT s.id,u.role,u.permissions FROM admin_sessions s
            JOIN users u ON u.id=s.uid WHERE s.seen<=?""", (now - cfg["idle"] * 60,)).fetchall()
        db.executemany("DELETE FROM admin_sessions WHERE id=?",
                       ((sid,) for sid, role, perms in sessions
                        if idle_seconds(dict(role=role, permissions=perms), cfg)))


def get_session_user(request: Request, db: sqlite3.Connection, touch=False) -> Optional[dict]:
    if not request.cookies.get("session"):
        return None
    return session_user_by_key(db, session_key(request), request, touch)


def session_user_by_key(db, key, request=None, touch=False):
    """Проверка владельца связанного устройства не продлевает его сеанс."""
    now = int(time.time())
    row = db.execute("""SELECT u.*, s.seen, s.started, p.avatar IS NOT NULL AS has_avatar FROM admin_sessions s
        JOIN users u ON u.id=s.uid LEFT JOIN admin_profiles p ON p.uid=u.id
        WHERE s.token=? AND COALESCE(p.blocked,0)<=?""", (key, now)).fetchone()
    if not row:
        return None
    user = dict(row)
    idle = idle_seconds(user, settings(db))
    if now - row["started"] >= 30 * 86400 or (idle and now - row["seen"] >= idle):
        if touch:
            db.execute("DELETE FROM admin_sessions WHERE token=?", (key,))
            db.commit()
        return None
    if touch and now - row["seen"] >= (1 if idle else 60):
        # Only explicit activity can extend idle time. Never move a timestamp backwards.
        db.execute("UPDATE admin_sessions SET seen=? WHERE token=? AND seen<?", (now, key, now))
        db.execute("UPDATE admin_profiles SET last_seen=? WHERE uid=? AND COALESCE(last_seen,0)<?",
                   (now, row["id"], now))
        db.commit()
        user["seen"] = now
    if request is not None and request.url.path == "/api/session/activity":
        remaining = row["started"] + 30 * 86400 - now
        if idle:
            remaining = min(remaining, user["seen"] + idle - now)
        request.state.activity = dict(remaining=remaining, idle=idle, uid=user["id"])
    return user


def user_perms_set(user: Optional[dict]) -> set:
    if not user:
        return set()
    if user.get("role") == "admin":
        return set(PERMISSIONS_DEF.keys())
    try:
        return set(json.loads(user.get("permissions") or "[]"))
    except Exception:
        return set()


def is_kiosk(user):
    return bool(user and user.get("role") == "user" and "kiosk" in user_perms_set(user))


def staff_options(db, section):
    """Доступные получатели новых операций. Правила киоска и заказчиков независимы."""
    if section == "tasks":
        rows = db.execute("""SELECT u.id,username,role,permissions FROM users u
            LEFT JOIN admin_profiles p ON p.uid=u.id
            WHERE COALESCE(p.show_tasks,1)=1 AND COALESCE(p.blocked,0)<=?
              AND COALESCE(u.password_hash,'')<>''""", (time.time(),))
        allowed = (r for r in rows if user_can(dict(r), "menu.tasks"))
    else:
        flag = {"kiosk": "show_in_kiosk", "registry": "show_in_registry"}[section]
        rows = db.execute(f"""SELECT u.id,username,role,permissions FROM users u
            LEFT JOIN admin_profiles p ON p.uid=u.id WHERE (role='user' AND COALESCE(p.hide_{section},0)=0)
            OR (role='admin' AND {flag}=1)""")
        allowed = (r for r in rows if not is_kiosk(dict(r)))
    return {r["username"]: r["id"] for r in sorted(allowed, key=lambda row: row["username"].casefold())}


def staff_names(db, section):
    return list(staff_options(db, section))


def user_can(user: Optional[dict], perm: str) -> bool:
    if not user:
        return False
    if perm == "kiosk" or is_kiosk(user):
        return perm == "kiosk" and is_kiosk(user)
    if user.get("role") == "admin":
        return True
        
    perms = user_perms_set(user)
    
    if perm == "menu.documents" and "docs.view" not in perms:
        return False
    if perm == "menu.info" and "info.view" not in perms:
        return False
    return perm in perms


SECTIONS = {
    "/": "menu.dashboard",
    "/registry": "menu.registry",
    "/uchet/tech-warehouse": "menu.tech_warehouse",
    "/uchet/warehouse": "menu.warehouse",
    "/uchet/akb": "menu.akb",
    "/documents": "menu.documents",
    "/models": "menu.models",
    "/printers": "menu.printers",
    "/tasks": "menu.tasks",
    "/info": "menu.info",
}


def landing_page(user):
    if is_kiosk(user):
        return "/kiosk"
    return next((url for url, perm in SECTIONS.items() if user_can(user, perm)), "/no-access")


def require_perm(request: Request, db: sqlite3.Connection, perm: str) -> dict:
    user = get_session_user(request, db)
    if not user_can(user, perm):
        raise HTTPException(status_code=403, detail="Недостаточно прав")
    return user


def record_change(db, request, section, label, action="update"):
    """Keep the event in the same transaction as the change."""
    from maintenance import audit
    user = get_session_user(request, db)
    if not user:
        raise HTTPException(401, "Сеанс завершён")
    ref = next((v for v in request.path_params.values() if isinstance(v, int)), 0)
    context = " · ".join(str(v) for v in request.path_params.values())
    audit(db, user, label + (" · " + context if context else ""), ref, section, action)
