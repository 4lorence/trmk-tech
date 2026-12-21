"""Сессии, хеширование паролей, проверка прав."""
import hashlib
import hmac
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


def make_session(user_id: int) -> str:
    payload = str(user_id)
    sig = hmac.new(SESSION_SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()[:16]
    return f"{payload}.{sig}"


def verify_session(token: str) -> Optional[int]:
    if not token or "." not in token:
        return None
    payload, sig = token.rsplit(".", 1)
    expected = hmac.new(SESSION_SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()[:16]
    if not secrets.compare_digest(sig, expected):
        return None
    try:
        return int(payload)
    except ValueError:
        return None


def get_session_user(request: Request, db: sqlite3.Connection) -> Optional[dict]:
    uid = verify_session(request.cookies.get("session") or "")
    if uid is None:
        return None
    row = db.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
    return dict(row) if row else None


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


def staff_names(db, section):
    """Имена для новых операций. Учётные записи терминалов исключены."""
    flag = {"kiosk": "show_in_kiosk", "registry": "show_in_registry"}[section]
    rows = db.execute(f"""SELECT username, role, permissions FROM users
                          WHERE role='user' OR (role='admin' AND {flag}=1)""")
    return sorted((r["username"] for r in rows if not is_kiosk(dict(r))), key=str.casefold)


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
