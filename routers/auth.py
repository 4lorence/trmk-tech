"""Вход / выход."""
import sqlite3
import time
from maintenance import audit
from security import session_key
from datetime import datetime
from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from database import get_db
from security import landing_page, get_session_user, make_session, pwd_context
from templates.login import LOGIN_HTML

router = APIRouter()


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, error: str = "", db: sqlite3.Connection = Depends(get_db)):
    user = get_session_user(request, db)
    if user:
        return RedirectResponse(landing_page(user), status_code=303)
    error_html = '<p role="alert">Неверный логин или пароль</p>' if error else ""
    return HTMLResponse(LOGIN_HTML.replace("__ERROR__", error_html))


@router.get("/no-access", response_class=HTMLResponse)
def no_access(request: Request, db: sqlite3.Connection = Depends(get_db)):
    destination = landing_page(get_session_user(request, db))
    if destination != "/no-access":
        return RedirectResponse(destination, status_code=303)
    return ('<html lang="ru"><meta name="viewport" content="width=device-width">'
            '<p>Нет доступных разделов. Обратитесь к администратору.</p>'
            '<a href="/logout">Выйти</a></html>')


@router.post("/login")
def login_post(username: str = Form(...), password: str = Form(...), request: Request = None, db: sqlite3.Connection = Depends(get_db)):
    user = db.execute(
        "SELECT * FROM users WHERE LOWER(username) = LOWER(?)", (username.strip(),)
    ).fetchone()
    
    pwd_bytes = password.encode('utf-8')[:72]
    safe_password = pwd_bytes.decode('utf-8', errors='ignore')
    
    if not user or not user["password_hash"] or not pwd_context.verify(safe_password, user["password_hash"]):
        return RedirectResponse(url="/login?error=Неверный+логин+или+пароль", status_code=303)
        
    db.execute("BEGIN IMMEDIATE")
    if not db.execute("""SELECT 1 FROM users u LEFT JOIN admin_profiles p ON p.uid=u.id
            WHERE u.id=? AND username=? AND password_hash=? AND COALESCE(p.blocked,0)<=?""",
            (user["id"], user["username"], user["password_hash"], time.time())).fetchone():
        return RedirectResponse("/login?error=1", status_code=303)
    token = make_session(user["id"], request, db)
    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    ip = request.client.host if request and request.client else "неизвестен"
    db.execute(
        "INSERT INTO audit_log (entity_type, entity_id, action, user_id, user_name, details, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("user_session", user["id"], "login", user["id"], user["username"], f"Вход в систему (IP: {ip})", now)
    )
    db.commit()

    resp = RedirectResponse(url=landing_page(dict(user)), status_code=303)
    resp.set_cookie("session", token, max_age=86400 * 30, httponly=True, samesite="lax")
    return resp


@router.get("/logout")
def logout(request: Request, db=Depends(get_db)):
    user = get_session_user(request, db)
    if user:
        with db:
            db.execute("DELETE FROM admin_sessions WHERE token=?", (session_key(request),))
            audit(db, user, "Выход из системы", user["id"], "user_session", "logout")
    resp = RedirectResponse(url="/login", status_code=303)
    resp.delete_cookie("session")
    return resp
