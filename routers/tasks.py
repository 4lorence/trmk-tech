"""Раздел Задачи."""
import json
import sqlite3
from security import record_change
from datetime import datetime
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel

from database import get_db
from security import get_session_user, user_can, staff_options
from templates.shared import DRAWER_CSS, DRAWER_JS, THEME_INIT_SCRIPT, THEME_JS, build_drawer, inject_pwa
from templates.tasks import TASKS_HTML
from utils import _esc

router = APIRouter()

class TaskCreate(BaseModel):
    title: str
    description: Optional[str] = ""
    assigned_to: Optional[str] = None
    assigned_uid: Optional[int] = None
    due_date: Optional[str] = None

class TaskUpdate(BaseModel):
    status: Optional[str] = None
    user_note: Optional[str] = None
    previous_note: Optional[str] = None

@router.get("/tasks", response_class=HTMLResponse)
def tasks_page(request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = get_session_user(request, db)
    if not user or not user_can(user, "menu.tasks"):
        return RedirectResponse(url="/registry", status_code=303)

    can_assign = user_can(user, "tasks.assign")
    
    users_list = staff_options(db, "tasks") if can_assign else {}

    def js(value):
        return json.dumps(value, ensure_ascii=False).replace("<", "\\u003c")

    status_html = '<span class="dot admin"></span><span>Режим администратора</span>' if user["role"] == "admin" else f'<span class="dot user"></span><span>👤 {_esc(user["username"])}</span>'

    html = (
        TASKS_HTML
        .replace("__THEME_INIT__", THEME_INIT_SCRIPT)
        .replace("__THEME_JS__", THEME_JS)
        .replace("__DRAWER_CSS__", DRAWER_CSS)
        .replace("__DRAWER_HTML__", build_drawer(user, "tasks"))
        .replace("__DRAWER_JS__", DRAWER_JS)
        .replace("__STATUS_HTML__", status_html)
        .replace("__CURRENT_USER__", js(user["username"]))
        .replace("__CAN_ASSIGN__", "true" if can_assign else "false")
        .replace("__USERS_LIST__", js(list(users_list.items())))
    )
    return HTMLResponse(content=inject_pwa(html), headers={"Cache-Control": "no-store"})


@router.get("/api/tasks")
def get_tasks(request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = get_session_user(request, db)
    if not user or not user_can(user, "menu.tasks"):
        raise HTTPException(status_code=403, detail="Нет доступа")

    username = user["username"]
    can_assign = user_can(user, "tasks.assign")

    if can_assign:
        rows = db.execute("SELECT * FROM tasks WHERE assigned_to = ? OR created_by = ? ORDER BY id DESC", (username, username)).fetchall()
    else:
        rows = db.execute("SELECT * FROM tasks WHERE assigned_to = ? ORDER BY id DESC", (username,)).fetchall()

    return [dict(r) for r in rows]


@router.get("/api/tasks/stats")
def get_tasks_stats(request: Request, db: sqlite3.Connection = Depends(get_db)):
    """Сводка по исполнителям для руководителей."""
    user = get_session_user(request, db)
    if not user or not user_can(user, "tasks.assign"):
        raise HTTPException(status_code=403, detail="Только для руководителей")

    # Получаем всех пользователей и их задачи
    users = db.execute("SELECT username FROM users ORDER BY username").fetchall()
    today = datetime.now().strftime("%Y-%m-%d")
    
    stats = []
    for u in users:
        uname = u["username"]
        tasks = db.execute("SELECT status, due_date FROM tasks WHERE assigned_to = ?", (uname,)).fetchall()
        
        total = len(tasks)
        done = sum(1 for t in tasks if t["status"] == "done")
        progress = sum(1 for t in tasks if t["status"] == "progress")
        todo = sum(1 for t in tasks if t["status"] == "todo")
        
        # Просроченные (не выполнены и дата меньше сегодня)
        overdue = sum(1 for t in tasks if t["status"] != "done" and t["due_date"] and t["due_date"] < today)
        
        if total > 0:
            stats.append({
                "username": uname,
                "total": total,
                "done": done,
                "progress": progress,
                "todo": todo,
                "overdue": overdue
            })
            
    return stats


@router.post("/api/tasks")
def create_task(item: TaskCreate, request: Request, db: sqlite3.Connection = Depends(get_db)):
    db.execute("BEGIN IMMEDIATE")
    user = get_session_user(request, db)
    if not user or not user_can(user, "menu.tasks"):
        raise HTTPException(status_code=403, detail="Нет доступа")

    assigned_to = item.assigned_to if item.assigned_to is not None else user["username"]
    if assigned_to != user["username"]:
        if not user_can(user, "tasks.assign"):
            raise HTTPException(403, "Нет прав на постановку задач")
        options = staff_options(db, "tasks")
        uid = options.get(assigned_to)
        if uid is None or (item.assigned_uid is not None and item.assigned_uid != uid):
            return JSONResponse({
                "detail": "Исполнитель недоступен. Выберите другого сотрудника.",
                "choices": list(options.items()),
            }, status_code=422)
    if not item.title.strip():
        raise HTTPException(422, "Введите заголовок задачи.")

    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    cur = db.cursor()
    cur.execute("""
        INSERT INTO tasks (title, description, created_by, assigned_to, due_date, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (item.title.strip(), (item.description or "").strip(), user["username"], assigned_to, item.due_date, now, now))
    record_change(db, request, "task", "Создана задача", "create")
    db.commit()
    return {"status": "ok", "id": cur.lastrowid}


@router.patch("/api/tasks/{task_id}")
def update_task(task_id: int, item: TaskUpdate, request: Request, db: sqlite3.Connection = Depends(get_db)):
    db.execute("BEGIN IMMEDIATE")
    user = get_session_user(request, db)
    if not user or not user_can(user, "menu.tasks"):
        raise HTTPException(status_code=403, detail="Нет доступа")

    task = db.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if not task:
        raise HTTPException(status_code=404, detail="Задача не найдена")

    if task["assigned_to"] != user["username"]:
        raise HTTPException(status_code=403, detail="Вы не можете редактировать чужую задачу")

    updates, params = [], []
    if item.status is not None:
        updates.append("status = ?"); params.append(item.status)
    if item.user_note is not None:
        current = task["user_note"] or ""
        note = item.user_note.strip()
        if note != current and item.previous_note != current:
            raise HTTPException(409, dict(current=current))
        if note != current:
            updates.append("user_note = ?")
            params.append(note)

    if not updates:
        return {"status": "no_change"}

    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    updates.append("updated_at = ?"); params.append(now)
    params.append(task_id)

    db.execute(f"UPDATE tasks SET {', '.join(updates)} WHERE id = ?", params)
    record_change(db, request, "task", "Изменение задачи")
    db.commit()
    return {"status": "ok"}


@router.delete("/api/tasks/{task_id}")
def delete_task(task_id: int, request: Request, payload: Optional[dict] = None,
                db: sqlite3.Connection = Depends(get_db)):
    db.execute("BEGIN IMMEDIATE")
    user = get_session_user(request, db)
    if not user: raise HTTPException(status_code=403)

    task = db.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if not task: raise HTTPException(status_code=404)

    if task["created_by"] != user["username"] and task["assigned_to"] != user["username"]:
        raise HTTPException(status_code=403, detail="Нет прав на удаление")

    current = dict(status=task["status"], user_note=task["user_note"] or "")
    if not payload or payload.get("previous") != current:
        raise HTTPException(409, "Задача изменилась. Проверьте её перед удалением.")
    db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    record_change(db, request, "task", "Удаление задачи", "delete")
    db.commit()
    return {"status": "ok"}
