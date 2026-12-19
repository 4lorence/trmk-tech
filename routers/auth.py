"""Вход / выход."""
import sqlite3
from datetime import datetime
from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from database import get_db
from security import is_kiosk, get_session_user, make_session, pwd_context
from templates.login import LOGIN_HTML
from templates.shared import DRAWER_CSS, THEME_INIT_SCRIPT, THEME_JS, inject_pwa
from utils import _esc

router = APIRouter()


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, error: str = "", db: sqlite3.Connection = Depends(get_db)):
    if get_session_user(request, db):
        return RedirectResponse(url="/", status_code=303)
    err_block = f'<div class="err">{_esc(error)}</div>' if error else ""
    html = (
        LOGIN_HTML
        .replace("__THEME_INIT__", THEME_INIT_SCRIPT)
        .replace("__THEME_JS__", THEME_JS)
        .replace("__DRAWER_CSS__", DRAWER_CSS)
        .replace("__ERROR__", err_block)
    )
    return HTMLResponse(content=inject_pwa(html))


@router.post("/login")
def login_post(username: str = Form(...), password: str = Form(...), request: Request = None, db: sqlite3.Connection = Depends(get_db)):
    user = db.execute(
        "SELECT * FROM users WHERE LOWER(username) = LOWER(?)", (username.strip(),)
    ).fetchone()
    
    pwd_bytes = password.encode('utf-8')[:72]
    safe_password = pwd_bytes.decode('utf-8', errors='ignore')
    
    if not user or not user["password_hash"] or not pwd_context.verify(safe_password, user["password_hash"]):
        return RedirectResponse(url="/login?error=Неверный+логин+или+пароль", status_code=303)
        
    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    ip = request.client.host if request and request.client else "неизвестен"
    db.execute(
        "INSERT INTO audit_log (entity_type, entity_id, action, user_id, user_name, details, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("user_session", user["id"], "login", user["id"], user["username"], f"Вход в систему (IP: {ip})", now)
    )
    db.commit()

    resp = RedirectResponse(url="/kiosk" if is_kiosk(dict(user)) else "/", status_code=303)
    resp.set_cookie("session", make_session(user["id"]), max_age=86400 * 30, httponly=True, samesite="lax")
    return resp


@router.get("/logout")
def logout():
    resp = RedirectResponse(url="/login", status_code=303)
    resp.delete_cookie("session")
    return resp
