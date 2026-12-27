"""Раздел База знаний (Wiki)."""
import os
import uuid
import shutil
import sqlite3
from security import record_change
import subprocess
import logging
from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel

from database import get_db
from security import get_session_user, user_can, require_perm
from templates.shared import DRAWER_CSS, DRAWER_JS, THEME_INIT_SCRIPT, THEME_JS, build_drawer, inject_pwa
from templates.info import INFO_HTML
from utils import _esc

router = APIRouter()
logger = logging.getLogger("app.info")

INFO_UPLOAD_DIR = "static/uploads/info"
os.makedirs(INFO_UPLOAD_DIR, exist_ok=True)

class ArticleCreate(BaseModel):
    category: str
    title: str
    content: str

class ArticleUpdate(BaseModel):
    previous: Optional[ArticleCreate] = None
    category: Optional[str] = None
    title: Optional[str] = None
    content: Optional[str] = None

class CommentCreate(BaseModel):
    text: str


def compress_video(input_path: str, output_path: str) -> bool:
    try:
        cmd = [
            "ffmpeg", "-y", "-i", input_path,
            "-vcodec", "libx264", "-crf", "28", "-preset", "fast",
            "-vf", "scale='min(1280,iw)':-2",
            output_path
        ]
        subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
        return True
    except Exception as e:
        logger.error(f"Ошибка ffmpeg при сжатии: {e}")
        return False

def generate_thumbnail(video_path: str, thumb_path: str) -> bool:
    try:
        cmd = ["ffmpeg", "-y", "-i", video_path, "-ss", "00:00:01.000", "-vframes", "1", thumb_path]
        subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
        return True
    except Exception as e:
        logger.error(f"Ошибка ffmpeg при создании превью: {e}")
        return False


@router.get("/info", response_class=HTMLResponse)
def info_page(request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = get_session_user(request, db)
    if not user or not user_can(user, "menu.info"):
        return RedirectResponse(url="/registry", status_code=303)

    can_view = user_can(user, "info.view")
    can_create = user_can(user, "info.create")
    can_edit = user_can(user, "info.edit")
    can_delete = user_can(user, "info.delete")
    can_comment = user_can(user, "info.comment")

    if not can_view:
        return HTMLResponse("<h3 style='text-align:center;margin-top:50px'>Нет прав на просмотр Базы знаний</h3>", status_code=403)

    status_html = '<span class="dot admin"></span><span>Режим администратора</span>' if user["role"] == "admin" else f'<span class="dot user"></span><span>👤 {_esc(user["username"])}</span>'

    html = (
        INFO_HTML
        .replace("__THEME_INIT__", THEME_INIT_SCRIPT)
        .replace("__THEME_JS__", THEME_JS)
        .replace("__DRAWER_CSS__", DRAWER_CSS)
        .replace("__DRAWER_HTML__", build_drawer(user, "info"))
        .replace("__DRAWER_JS__", DRAWER_JS)
        .replace("__STATUS_HTML__", status_html)
        .replace("__CURRENT_USER__", _esc(user["username"]))
        .replace("__CAN_CREATE__", "true" if can_create else "false")
        .replace("__CAN_EDIT__", "true" if can_edit else "false")
        .replace("__CAN_DELETE__", "true" if can_delete else "false")
        .replace("__CAN_COMMENT__", "true" if can_comment else "false")
    )
    return HTMLResponse(content=inject_pwa(html), headers={"Cache-Control": "no-store"})


# --- API СТАТЕЙ ---
@router.get("/api/info/articles")
def get_articles(q: str = "", db: sqlite3.Connection = Depends(get_db)):
    if q:
        qlike = f"%{q.lower()}%"
        rows = db.execute(
            "SELECT id, category, title, author, created_at, updated_at FROM info_articles "
            "WHERE category != 'video' AND (LOWER(title) LIKE ? OR LOWER(content) LIKE ?) ORDER BY id DESC", 
            (qlike, qlike)
        ).fetchall()
    else:
        rows = db.execute("SELECT id, category, title, author, created_at, updated_at FROM info_articles WHERE category != 'video' ORDER BY id DESC").fetchall()
    return [dict(r) for r in rows]


@router.get("/api/info/articles/{article_id}")
def get_article(article_id: int, db: sqlite3.Connection = Depends(get_db)):
    return article_view(db, article_id)


def article_view(db, article_id):
    # The version must describe the very same content as the one displayed.
    article = db.execute("""SELECT a.*,
        (SELECT COALESCE(MAX(id),0) FROM info_versions WHERE article_id=a.id) AS last_edit
        FROM info_articles a WHERE a.id=?""", (article_id,)).fetchone()
    if not article:
        raise HTTPException(status_code=404, detail="Статья не найдена")
    
    files = db.execute("SELECT * FROM info_files WHERE article_id = ? ORDER BY id ASC", (article_id,)).fetchall()
    comments = db.execute("SELECT * FROM info_comments WHERE article_id = ? ORDER BY id ASC", (article_id,)).fetchall()
    
    res = dict(article)
    res["files"] = [dict(f) for f in files]
    res["comments"] = [dict(c) for c in comments]
    res["delete_version"] = dict(edit=res.pop("last_edit"), files=[f["id"] for f in files],
                                 comments=[c["id"] for c in comments])
    return res


@router.get("/api/info/videos")
def get_videos(db: sqlite3.Connection = Depends(get_db)):
    # Получаем все видеофайлы и присоединяем название статьи (которое является названием видео)
    rows = db.execute("""
        SELECT f.*, a.title as article_title 
        FROM info_files f
        JOIN info_articles a ON f.article_id = a.id
        WHERE f.file_type = 'video'
        ORDER BY f.id DESC
    """).fetchall()
    return [dict(r) for r in rows]


@router.post("/api/info/videos/upload")
async def upload_video(
    request: Request,
    title: str = Form(...),
    description: str = Form(""),
    file: UploadFile = File(...),
    db: sqlite3.Connection = Depends(get_db)
):
    user = require_perm(request, db, "info.create")
    
    # 1. Создаем скрытую статью для видео
    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    cur = db.cursor()
    cur.execute(
        "INSERT INTO info_articles (category, title, content, author, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
        ("video", title.strip(), description.strip(), user["username"], now, now)
    )
    article_id = cur.lastrowid
    record_change(db, request, "info", "Создана страница видео", "create")
    db.commit()

    # 2. Обрабатываем файл
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in [".mp4", ".mov", ".avi", ".mkv"]:
        raise HTTPException(status_code=400, detail="Только видеофайлы")

    filename = f"{uuid.uuid4().hex}{ext}"
    filepath = os.path.join(INFO_UPLOAD_DIR, filename)
    
    with open(filepath, "wb") as buffer: 
        shutil.copyfileobj(file.file, buffer)

    compressed_filename = f"{uuid.uuid4().hex}.mp4"
    compressed_path = os.path.join(INFO_UPLOAD_DIR, compressed_filename)
    
    # 3. Сжатие
    success = compress_video(filepath, compressed_path)
    if success:
        os.remove(filepath)
        filename = compressed_filename
        filepath = compressed_path
        
        # 4. Превью
        thumb_filename = filename.replace('.mp4', '.jpg')
        thumb_path = os.path.join(INFO_UPLOAD_DIR, thumb_filename)
        generate_thumbnail(filepath, thumb_path)
    else:
        logger.warning(f"Не удалось сжать видео {file.filename}")

    # 5. Сохраняем в БД
    db.execute(
        "INSERT INTO info_files (article_id, filename, original_name, file_type, uploaded_by, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (article_id, filename, file.filename, "video", user["username"], now)
    )
    record_change(db, request, "info", "Загружено видео")
    db.commit()
    return {"status": "ok", "id": article_id}


@router.post("/api/info/articles")
def create_article(data: ArticleCreate, request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = require_perm(request, db, "info.create")
    title = data.title.strip()
    if not title: raise HTTPException(status_code=400, detail="Заголовок не может быть пустым")
    
    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    cur = db.cursor()
    cur.execute(
        "INSERT INTO info_articles (category, title, content, author, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
        (data.category, title, data.content, user["username"], now, now)
    )
    record_change(db, request, "info", "Создана статья", "create")
    db.commit()
    return {"status": "ok", "id": cur.lastrowid}


@router.get("/api/info/articles/{article_id}/versions")
def article_versions(article_id: int, request: Request, version: int = 0,
                     db: sqlite3.Connection = Depends(get_db)):
    require_perm(request, db, "info.edit")
    if not db.execute("SELECT 1 FROM info_articles WHERE id=?", (article_id,)).fetchone():
        raise HTTPException(404, "Статья удалена")
    if version:
        row = db.execute("SELECT title, category, content FROM info_versions WHERE article_id=? AND id=?",
                         (article_id, version)).fetchone()
        if not row:
            raise HTTPException(404, "Версия не найдена")
        return dict(row)
    return [dict(row) for row in db.execute(
        "SELECT id, title, replaced_at, replaced_by FROM info_versions WHERE article_id=? ORDER BY id DESC",
        (article_id,))]


@router.patch("/api/info/articles/{article_id}")
def update_article(article_id: int, data: ArticleUpdate, request: Request, db: sqlite3.Connection = Depends(get_db)):
    db.execute("BEGIN IMMEDIATE")
    user = require_perm(request, db, "info.edit")
    row = db.execute("SELECT title, category, content FROM info_articles WHERE id=?", (article_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Статья удалена. Текст остался в редакторе.")
    if data.previous is None:
        raise HTTPException(409, "Скопируйте изменения и заново откройте статью.")
    current = dict(row)
    merged = current.copy()
    conflicts = []
    for field in current:
        value = getattr(data, field)
        before = getattr(data.previous, field)
        if value is None or value == before:
            continue
        if field == "title":
            value = value.strip()
            if not value:
                raise HTTPException(422, "Введите заголовок")
        if current[field] not in (before, value):
            conflicts.append(field)
        merged[field] = value
    if conflicts:
        raise HTTPException(409, dict(fields=conflicts, current=current))
    if merged == current:
        return {"status": "no_change"}

    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    db.execute("""INSERT INTO info_versions(article_id,title,category,content,replaced_by,replaced_at)
                  VALUES(?,?,?,?,?,?)""",
               (article_id, row["title"], row["category"], row["content"], user["username"], now))
    db.execute("UPDATE info_articles SET title=?,category=?,content=?,updated_at=? WHERE id=?",
               (merged["title"], merged["category"], merged["content"], now, article_id))
    record_change(db, request, "info", "Изменена статья")
    db.commit()
    return {"status": "ok"}


@router.delete("/api/info/articles/{article_id}")
def delete_article(article_id: int, request: Request, payload: Optional[dict] = None,
                   db: sqlite3.Connection = Depends(get_db)):
    db.execute("BEGIN IMMEDIATE")
    require_perm(request, db, "info.delete")
    article = article_view(db, article_id)
    if not payload or payload.get("previous") != article["delete_version"]:
        raise HTTPException(409, "Статья изменилась. Проверьте её перед удалением.")
    for f in article["files"]:
        path = os.path.join(INFO_UPLOAD_DIR, f["filename"])
        if os.path.exists(path): os.remove(path)
        thumb = os.path.join(INFO_UPLOAD_DIR, f["filename"].replace('.mp4', '.jpg'))
        if os.path.exists(thumb): os.remove(thumb)
        
    db.execute("DELETE FROM info_files WHERE article_id = ?", (article_id,))
    db.execute("DELETE FROM info_comments WHERE article_id = ?", (article_id,))
    db.execute("DELETE FROM info_versions WHERE article_id=?", (article_id,))
    db.execute("DELETE FROM info_articles WHERE id = ?", (article_id,))
    record_change(db, request, "info", "Удалена статья", "delete")
    db.commit()
    return {"status": "ok"}


@router.post("/api/info/articles/{article_id}/upload")
async def upload_info_file(article_id: int, request: Request, file: UploadFile = File(...), db: sqlite3.Connection = Depends(get_db)):
    user = require_perm(request, db, "info.edit")
    
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in [".jpg", ".jpeg", ".png", ".webp", ".gif", ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".zip", ".txt", ".mp4", ".mov", ".avi", ".mkv"]:
        raise HTTPException(status_code=400, detail="Недопустимый формат файла")

    filename = f"{uuid.uuid4().hex}{ext}"
    filepath = os.path.join(INFO_UPLOAD_DIR, filename)
    
    with open(filepath, "wb") as buffer: 
        shutil.copyfileobj(file.file, buffer)

    file_type = "other"
    thumb_path = None
    if ext in [".jpg", ".jpeg", ".png", ".webp", ".gif"]:
        file_type = "image"
    elif ext in [".mp4", ".mov", ".avi", ".mkv"]:
        file_type = "video"
        
        compressed_filename = f"{uuid.uuid4().hex}.mp4"
        compressed_path = os.path.join(INFO_UPLOAD_DIR, compressed_filename)
        
        success = compress_video(filepath, compressed_path)
        if success:
            os.remove(filepath)
            filename = compressed_filename
            filepath = compressed_path
            thumb_filename = filename.replace('.mp4', '.jpg')
            thumb_path = os.path.join(INFO_UPLOAD_DIR, thumb_filename)
            generate_thumbnail(filepath, thumb_path)
            orig_base = os.path.splitext(file.filename)[0]
            file.filename = f"{orig_base}_compressed.mp4"

    # Do not lock SQLite during video conversion. Recheck the parent before attaching.
    db.execute("BEGIN IMMEDIATE")
    if not db.execute("SELECT 1 FROM info_articles WHERE id=?", (article_id,)).fetchone():
        os.remove(filepath)
        if thumb_path and os.path.exists(thumb_path):
            os.remove(thumb_path)
        raise HTTPException(404, "Статья удалена. Файл не прикреплён.")
    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    db.execute(
        "INSERT INTO info_files (article_id, filename, original_name, file_type, uploaded_by, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (article_id, filename, file.filename, file_type, user["username"], now)
    )
    record_change(db, request, "info", "Загружен файл", "create")
    db.commit()
    return {"status": "ok"}


@router.delete("/api/info/files/{file_id}")
def delete_info_file(file_id: int, request: Request, db: sqlite3.Connection = Depends(get_db)):
    require_perm(request, db, "info.delete")
    row = db.execute("SELECT filename FROM info_files WHERE id = ?", (file_id,)).fetchone()
    if row:
        path = os.path.join(INFO_UPLOAD_DIR, row["filename"])
        if os.path.exists(path): os.remove(path)
        thumb = os.path.join(INFO_UPLOAD_DIR, row["filename"].replace('.mp4', '.jpg'))
        if os.path.exists(thumb): os.remove(thumb)
        
        db.execute("DELETE FROM info_files WHERE id = ?", (file_id,))
        record_change(db, request, "info", "Удалён файл", "delete")
        db.commit()
    return {"status": "ok"}


# --- КОММЕНТАРИИ ---
@router.post("/api/info/articles/{article_id}/comments")
def add_comment(article_id: int, data: CommentCreate, request: Request, db: sqlite3.Connection = Depends(get_db)):
    db.execute("BEGIN IMMEDIATE")
    user = require_perm(request, db, "info.comment")
    if not db.execute("SELECT 1 FROM info_articles WHERE id=?", (article_id,)).fetchone():
        raise HTTPException(404, "Статья удалена. Комментарий не отправлен.")
    text = data.text.strip()
    if not text: raise HTTPException(status_code=400, detail="Комментарий не может быть пустым")
    
    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    cur = db.cursor()
    cur.execute(
        "INSERT INTO info_comments (article_id, user_name, text, created_at) VALUES (?, ?, ?, ?)",
        (article_id, user["username"], text, now)
    )
    record_change(db, request, "info", "Добавлен комментарий", "create")
    db.commit()
    return {"status": "ok", "id": cur.lastrowid}


@router.delete("/api/info/comments/{comment_id}")
def delete_comment(comment_id: int, request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = get_session_user(request, db)
    if not user: raise HTTPException(status_code=403)
    
    comment = db.execute("SELECT * FROM info_comments WHERE id = ?", (comment_id,)).fetchone()
    if not comment: raise HTTPException(status_code=404)
    
    if comment["user_name"] != user["username"] and user["role"] != "admin" and not user_can(user, "info.delete"):
        raise HTTPException(status_code=403, detail="Нет прав на удаление этого комментария")
        
    db.execute("DELETE FROM info_comments WHERE id = ?", (comment_id,))
    record_change(db, request, "info", "Удалён комментарий", "delete")
    db.commit()
    return {"status": "ok"}
