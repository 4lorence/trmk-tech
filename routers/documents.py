"""Раздел Документы: таблицы и сканы."""
import os
import json
import uuid
import shutil
import sqlite3
import cv2
import numpy as np
from PIL import Image, ImageOps
from datetime import datetime
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel

from database import get_db
from security import get_session_user, user_can, require_perm
from templates.shared import DRAWER_CSS, DRAWER_JS, THEME_INIT_SCRIPT, THEME_JS, build_drawer, inject_pwa
from templates.documents import DOCUMENTS_HTML, build_docs_sidebar, build_mobile_menu
from utils import _esc

router = APIRouter()

# Схемы по умолчанию
DOC_SCHEMAS = {
    "vto_8": {"title": "Книга форма № 8", "type": "table", "cols": [
        {"name": "№ п/п", "width": "60px"}, {"name": "Дата", "width": "100px"}, {"name": "Наименование", "width": "300px"}, {"name": "Примечание", "width": "200px"}
    ]},
    "vto_10": {"title": "Книга форма № 10", "type": "table", "cols": [
        {"name": "№ п/п", "width": "60px"}, {"name": "Дата", "width": "100px"}, {"name": "Наименование", "width": "300px"}, {"name": "Примечание", "width": "200px"}
    ]},
    "vto_18": {"title": "Книга форма № 18", "type": "table", "cols": [
        {"name": "№ п/п", "width": "60px"}, {"name": "Дата", "width": "100px"}, {"name": "Наименование", "width": "300px"}, {"name": "Примечание", "width": "200px"}
    ]},
    "vto_25_1": {"title": "Книга форма № 25 (Таблица №1)", "type": "table", "cols": [
        {"name": "№ п/п", "width": "60px"}, {"name": "Дата начала записи", "width": "150px"}, {"name": "Дата окончания записи", "width": "150px"}, {"name": "№ книги", "width": "100px"}
    ]},
    "vto_25_2": {"title": "Книга форма № 25 (Таблица №2)", "type": "table", "cols": [
        {"name": "Регистрационный номер", "width": "150px"}, {"name": "Дата регистрации", "width": "120px"}, {"name": "Наименование документа", "width": "250px"}, {"name": "Номер документа", "width": "120px"}, {"name": "Дата документа", "width": "120px"}, {"name": "Общее количество листов", "width": "100px"}, {"name": "На кого поступили или кому переданы", "width": "200px"}, {"name": "От кого поступили или кому переданы", "width": "200px"}, {"name": "Срок исполнения (дата)", "width": "120px"}, {"name": "Расписка в получении (и дата)", "width": "180px"}, {"name": "Расписка в исполнении (и дата)", "width": "180px"}, {"name": "Местонахождение книги", "width": "200px"}
    ]},
    "hum_req_bps": {"title": "Требование-накладная по БпС", "type": "scans"},
    "hum_act_izg": {"title": "Акты изготовления", "type": "scans"},
    "hum_act_ust": {"title": "Акты установки", "type": "scans"},
    "hum_act_spis_izg": {"title": "Акты списания изготовления", "type": "scans"},
    "hum_act_spis_ust": {"title": "Акты списания установки", "type": "scans"},
    "hum_act_spis_mat": {"title": "Акты списания матер", "type": "scans"},
    "3140_cheki": {"title": "Чеки", "type": "scans"},
    "3140_req_bps": {"title": "Требование-накладная по БпС", "type": "scans"},
    "3140_act_izg": {"title": "Акты изготовления", "type": "scans"},
    "3140_act_ust": {"title": "Акты установки", "type": "scans"},
    "3140_act_spis_izg": {"title": "Акты изготовления", "type": "scans"},
    "3140_act_spis_ust": {"title": "Акты установки", "type": "scans"},
    "3140_act_spis_3140": {"title": "Акты списания по 31.40", "type": "scans"},
    "req_bps": {"title": "Требование-накладная по БпС", "type": "scans"},
    "req_fpv": {"title": "Рота FPV", "type": "table", "cols": [
        {"name": "№ п/п", "width": "60px"}, {"name": "Дата", "width": "100px"}, {"name": "От кого", "width": "150px"}, {"name": "Кому", "width": "150px"}, {"name": "Наименование", "width": "250px"}, {"name": "Кол-во", "width": "80px"}, {"name": "Подпись", "width": "100px"}
    ]},
    "req_ru": {"title": "Рота Р.У.", "type": "table", "cols": [
        {"name": "№ п/п", "width": "60px"}, {"name": "Дата", "width": "100px"}, {"name": "От кого", "width": "150px"}, {"name": "Кому", "width": "150px"}, {"name": "Наименование", "width": "250px"}, {"name": "Кол-во", "width": "80px"}, {"name": "Подпись", "width": "100px"}
    ]},
    "req_log": {"title": "Рота логистики", "type": "table", "cols": [
        {"name": "№ п/п", "width": "60px"}, {"name": "Дата", "width": "100px"}, {"name": "От кого", "width": "150px"}, {"name": "Кому", "width": "150px"}, {"name": "Наименование", "width": "250px"}, {"name": "Кол-во", "width": "80px"}, {"name": "Подпись", "width": "100px"}
    ]},
    "req_ext": {"title": "По внешней передаче", "type": "table", "cols": [
        {"name": "№ п/п", "width": "60px"}, {"name": "Дата", "width": "100px"}, {"name": "От кого", "width": "150px"}, {"name": "Кому", "width": "150px"}, {"name": "Наименование", "width": "250px"}, {"name": "Кол-во", "width": "80px"}, {"name": "Подпись", "width": "100px"}
    ]},
    "avans": {"title": "Документы по авансовому отчету", "type": "scans"},
    "prikazy": {"title": "Выписки из приказов", "type": "scans"},
}

class RowCreate(BaseModel):
    data: dict

class RowUpdate(BaseModel):
    data: dict

class ColDef(BaseModel):
    originalName: Optional[str] = None
    name: str
    width: str

class SchemaUpdate(BaseModel):
    schema: List[ColDef]

class FileRename(BaseModel):
    name: str

def order_points(pts):
    rect = np.zeros((4, 2), dtype="float32")
    s = pts.sum(axis=1)
    rect[0] = pts[np.argmin(s)]
    rect[2] = pts[np.argmax(s)]
    diff = np.diff(pts, axis=1)
    rect[1] = pts[np.argmin(diff)]
    rect[3] = pts[np.argmax(diff)]
    return rect

def auto_crop_image(input_path, output_path):
    try:
        pil_img = Image.open(input_path)
        pil_img = ImageOps.exif_transpose(pil_img)
        pil_img.save(input_path)
        
        img = cv2.imread(input_path)
        if img is None: return False
        
        orig = img.copy()
        h, w = img.shape[:2]
        
        scale = 1.0
        if max(h, w) > 1000:
            scale = 1000.0 / max(h, w)
            img_small = cv2.resize(img, (int(w*scale), int(h*scale)))
        else:
            img_small = img.copy()
            
        gray = cv2.cvtColor(img_small, cv2.COLOR_BGR2GRAY)
        blurred = cv2.GaussianBlur(gray, (5, 5), 0)
        _, thresh = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (9, 9))
        closed = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, kernel)
        
        cnts, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not cnts: return False
        
        c = max(cnts, key=cv2.contourArea)
        area = cv2.contourArea(c)
        img_area = img_small.shape[0] * img_small.shape[1]
        
        if area < img_area * 0.3: 
            return False
            
        peri = cv2.arcLength(c, True)
        approx = cv2.approxPolyDP(c, 0.02 * peri, True)
        
        if len(approx) == 4:
            pts = approx.reshape(4, 2) / scale
        else:
            rect = cv2.minAreaRect(c)
            box = cv2.boxPoints(rect)
            pts = box / scale

        rect = order_points(pts)
        (tl, tr, br, bl) = rect
        
        widthA = np.sqrt(((br[0] - bl[0]) ** 2) + ((br[1] - bl[1]) ** 2))
        widthB = np.sqrt(((tr[0] - tl[0]) ** 2) + ((tr[1] - tl[1]) ** 2))
        maxWidth = max(int(widthA), int(widthB))
        heightA = np.sqrt(((tr[0] - br[0]) ** 2) + ((tr[1] - br[1]) ** 2))
        heightB = np.sqrt(((tl[0] - bl[0]) ** 2) + ((tl[1] - bl[1]) ** 2))
        maxHeight = max(int(heightA), int(heightB))

        dst = np.array([
            [0, 0],
            [maxWidth - 1, 0],
            [maxWidth - 1, maxHeight - 1],
            [0, maxHeight - 1]], dtype="float32")

        M = cv2.getPerspectiveTransform(rect, dst)
        warped = cv2.warpPerspective(orig, M, (maxWidth, maxHeight))
        
        cv2.imwrite(output_path, warped)
        return True
    except Exception as e:
        print("AutoCrop Error:", e)
        return False

@router.get("/documents", response_class=HTMLResponse)
def documents_page(request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = get_session_user(request, db)
    if not user or not user_can(user, "menu.documents"):
        return RedirectResponse(url="/registry", status_code=303)

    can_view = user_can(user, "docs.view")
    can_edit = user_can(user, "docs.edit")
    can_upload = user_can(user, "docs.upload")
    can_delete = user_can(user, "docs.delete")

    if not can_view:
        return HTMLResponse("<h3 style='text-align:center;margin-top:50px'>Нет прав на просмотр документов</h3>", status_code=403)

    status_html = '<span class="dot admin"></span><span>Режим администратора</span>' if user["role"] == "admin" else f'<span class="dot user"></span><span>👤 {_esc(user["username"])}</span>'
    sidebar_html = build_docs_sidebar(active_section="vto_8")
    mobile_menu_html = build_mobile_menu(active_section="vto_8")

    html = (
        DOCUMENTS_HTML
        .replace("__THEME_INIT__", THEME_INIT_SCRIPT)
        .replace("__THEME_JS__", THEME_JS)
        .replace("__DRAWER_CSS__", DRAWER_CSS)
        .replace("__DRAWER_HTML__", build_drawer(user, "documents"))
        .replace("__DRAWER_JS__", DRAWER_JS)
        .replace("__STATUS_HTML__", status_html)
        .replace("__SIDEBAR__", sidebar_html)
        .replace("__MOBILE_MENU__", mobile_menu_html)
        .replace("__CAN_EDIT__", "true" if can_edit else "false")
        .replace("__CAN_UPLOAD__", "true" if can_upload else "false")
        .replace("__CAN_DELETE__", "true" if can_delete else "false")
    )
    return HTMLResponse(content=inject_pwa(html), headers={"Cache-Control": "no-store"})


@router.get("/api/documents/schema")
def get_schema(db: sqlite3.Connection = Depends(get_db)):
    db_schemas = {}
    try:
        rows = db.execute("SELECT section, schema_json FROM document_schemas").fetchall()
        for r in rows:
            db_schemas[r["section"]] = json.loads(r["schema_json"])
    except Exception:
        pass

    res = {}
    for key, default_schema in DOC_SCHEMAS.items():
        schema = dict(default_schema)
        if key in db_schemas:
            schema["cols"] = db_schemas[key]
        res[key] = schema
    return res

@router.post("/api/documents/{section}/schema")
def update_schema(section: str, payload: SchemaUpdate, request: Request, db: sqlite3.Connection = Depends(get_db)):
    require_perm(request, db, "docs.edit")
    
    cols_data = [{"name": c.name, "width": c.width} for c in payload.schema]
    db.execute("""
        INSERT INTO document_schemas (section, schema_json) VALUES (?, ?)
        ON CONFLICT(section) DO UPDATE SET schema_json = excluded.schema_json
    """, (section, json.dumps(cols_data)))
    
    rows = db.execute("SELECT id, data FROM document_rows WHERE section = ?", (section,)).fetchall()
    for r in rows:
        old_data = json.loads(r["data"])
        new_data = {}
        for col in payload.schema:
            val = ""
            if col.originalName and col.originalName in old_data:
                val = old_data[col.originalName]
            new_data[col.name] = val
        db.execute("UPDATE document_rows SET data = ? WHERE id = ?", (json.dumps(new_data), r["id"]))
        
    db.commit()
    return {"status": "ok"}


@router.get("/api/documents/{section}/rows")
def get_rows(section: str, db: sqlite3.Connection = Depends(get_db)):
    # ИЗМЕНЕНО: Теперь сортируем по возрастанию ID (ASC), чтобы новые строки добавлялись вниз
    rows = db.execute("SELECT * FROM document_rows WHERE section = ? ORDER BY id ASC", (section,)).fetchall()
    res = []
    for r in rows:
        d = dict(r)
        try: d["data"] = json.loads(d["data"])
        except: d["data"] = {}
        res.append(d)
    return res


@router.post("/api/documents/{section}/rows")
def add_row(section: str, item: RowCreate, request: Request, db: sqlite3.Connection = Depends(get_db)):
    require_perm(request, db, "docs.edit")
    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    data_str = json.dumps(item.data, ensure_ascii=False)
    cur = db.cursor()
    cur.execute("INSERT INTO document_rows (section, data, created_at, updated_at) VALUES (?, ?, ?, ?)", (section, data_str, now, now))
    db.commit()
    return {"status": "ok", "id": cur.lastrowid}


@router.patch("/api/documents/rows/{row_id}")
def update_row(row_id: int, item: RowUpdate, request: Request, db: sqlite3.Connection = Depends(get_db)):
    require_perm(request, db, "docs.edit")
    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    data_str = json.dumps(item.data, ensure_ascii=False)
    db.execute("UPDATE document_rows SET data = ?, updated_at = ? WHERE id = ?", (data_str, now, row_id))
    db.commit()
    return {"status": "ok"}


@router.delete("/api/documents/rows/{row_id}")
def delete_row(row_id: int, request: Request, db: sqlite3.Connection = Depends(get_db)):
    require_perm(request, db, "docs.delete")
    db.execute("DELETE FROM document_rows WHERE id = ?", (row_id,))
    db.commit()
    return {"status": "ok"}


@router.get("/api/documents/{section}/files")
def get_files(section: str, db: sqlite3.Connection = Depends(get_db)):
    rows = db.execute("SELECT * FROM document_files WHERE section = ? ORDER BY id DESC", (section,)).fetchall()
    return [dict(r) for r in rows]


@router.post("/api/documents/{section}/upload")
async def upload_file(section: str, request: Request, file: UploadFile = File(...), db: sqlite3.Connection = Depends(get_db)):
    user = require_perm(request, db, "docs.upload")
    
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in [".jpg", ".jpeg", ".png", ".webp", ".pdf", ".doc", ".docx", ".xls", ".xlsx"]:
        raise HTTPException(status_code=400, detail="Недопустимый формат файла")

    filename = f"{uuid.uuid4().hex}{ext}"
    filepath = os.path.join("static/uploads/documents", filename)
    os.makedirs("static/uploads/documents", exist_ok=True)
    
    with open(filepath, "wb") as buffer: 
        shutil.copyfileobj(file.file, buffer)

    if ext in [".jpg", ".jpeg", ".png", ".webp"]:
        auto_crop_image(filepath, filepath)

    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    db.execute(
        "INSERT INTO document_files (section, filename, original_name, uploaded_by, created_at) VALUES (?, ?, ?, ?, ?)",
        (section, filename, file.filename, user["username"], now)
    )
    db.commit()
    return {"status": "ok"}


@router.patch("/api/documents/files/{file_id}/rename")
def rename_file(file_id: int, payload: FileRename, request: Request, db: sqlite3.Connection = Depends(get_db)):
    require_perm(request, db, "docs.upload")
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Имя не может быть пустым")
    db.execute("UPDATE document_files SET original_name = ? WHERE id = ?", (name, file_id))
    db.commit()
    return {"status": "ok"}


@router.delete("/api/documents/files/{file_id}")
def delete_file(file_id: int, request: Request, db: sqlite3.Connection = Depends(get_db)):
    require_perm(request, db, "docs.delete")
    row = db.execute("SELECT filename FROM document_files WHERE id = ?", (file_id,)).fetchone()
    if row:
        path = os.path.join("static/uploads/documents", row["filename"])
        if os.path.exists(path): os.remove(path)
        db.execute("DELETE FROM document_files WHERE id = ?", (file_id,))
        db.commit()
    return {"status": "ok"}
