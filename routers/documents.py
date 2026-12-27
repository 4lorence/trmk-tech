"""Раздел Документы: таблицы и сканы."""
import os
import json
import uuid
import time
import shutil
import sqlite3
from security import record_change
from PIL import Image, ImageOps
from datetime import datetime
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File
from fastapi.responses import HTMLResponse, RedirectResponse, Response
import document_tools as docs
from pydantic import BaseModel

from database import get_db
from security import get_session_user, user_can, require_perm
from templates.shared import DRAWER_CSS, THEME_INIT_SCRIPT, build_drawer, inject_pwa
from templates.documents import DOCUMENTS_HTML, build_section_menu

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
    previous: Optional[dict] = None

class ColDef(BaseModel):
    originalName: Optional[str] = None
    name: str
    width: str

class SchemaUpdate(BaseModel):
    schema: List[ColDef]
    previous: Optional[list] = None

class FileRename(BaseModel):
    name: str

def order_points(pts):
    import numpy as np
    rect = np.zeros((4, 2), dtype="float32")
    s = pts.sum(axis=1)
    rect[0] = pts[np.argmin(s)]
    rect[2] = pts[np.argmax(s)]
    diff = np.diff(pts, axis=1)
    rect[1] = pts[np.argmin(diff)]
    rect[3] = pts[np.argmax(diff)]
    return rect

def auto_crop_image(input_path, output_path):
    import cv2
    import numpy as np
    try:
        pil_img = Image.open(input_path)
        pil_img = ImageOps.exif_transpose(pil_img)
        pil_img.save(input_path)
        
        img = cv2.imread(input_path)
        if img is None: return False
        
        orig = img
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

    html = (
        DOCUMENTS_HTML
        .replace("__THEME_INIT__", THEME_INIT_SCRIPT)
        .replace("__DRAWER_CSS__", DRAWER_CSS)
        .replace("__DRAWER_HTML__", build_drawer(user, "documents"))
        .replace("__ACCOUNT__", str(user["id"]))
        .replace("__SECTION_MENU__", build_section_menu(can_delete))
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
    
    db.execute("BEGIN IMMEDIATE")
    old_cols = get_schema(db).get(section, {}).get("cols")
    if old_cols is None or (payload.previous is not None and payload.previous != old_cols):
        raise HTTPException(409, "Столбцы уже изменены")
    names = [col.name.strip().casefold() for col in payload.schema]
    if not names or "" in names or len(set(names)) != len(names):
        raise HTTPException(400, "Названия должны быть уникальными")
    cols_data = [{"name": c.name, "width": c.width} for c in payload.schema]
    db.execute("""
        INSERT INTO document_schemas (section, schema_json) VALUES (?, ?)
        ON CONFLICT(section) DO UPDATE SET schema_json = excluded.schema_json
    """, (section, json.dumps(cols_data)))
    
    if [c["name"] for c in old_cols] == [c.name for c in payload.schema] and all(
            c.originalName == c.name for c in payload.schema):
        record_change(db, request, "document", "Схема раздела")
        db.commit()
        return {"status": "ok"}
    # Переименование сохраняет историю, в том числе при обмене названиями.
    changes = {c.originalName: c.name for c in payload.schema if c.originalName}
    for change in db.execute("""SELECT h.id,h.field FROM doc_changes h JOIN document_rows r
                               ON r.id=h.row_id WHERE r.section=?""", (section,)).fetchall():
        field = changes.get(change["field"], "Удалено · " + change["field"])
        db.execute("UPDATE doc_changes SET field=? WHERE id=?", (field, change["id"]))
    # Follow column renames in the trash as well. Never silently drop a saved field.
    for saved in db.execute("SELECT id,row_id,data FROM doc_row_trash WHERE section=?", (section,)).fetchall():
        old = json.loads(saved["data"])
        renamed = {changes.get(k, k): v for k, v in old.items()}
        if len(renamed) != len(old):
            raise HTTPException(409, "Конфликт имён столбцов в корзине строк")
        db.execute("UPDATE doc_row_trash SET data=? WHERE id=?",
                   (json.dumps(renamed, ensure_ascii=False), saved["id"]))
        for entry in db.execute("SELECT id,field FROM doc_changes WHERE row_id=?", (saved["row_id"],)).fetchall():
            db.execute("UPDATE doc_changes SET field=? WHERE id=?",
                       (changes.get(entry["field"], entry["field"]), entry["id"]))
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
        
    record_change(db, request, "document", "Схема раздела")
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
        d["deadlines"] = docs.deadlines(d["data"])
        res.append(d)
    return res


@router.post("/api/documents/{section}/rows")
def add_row(section: str, item: RowCreate, request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = require_perm(request, db, "docs.edit")
    db.execute("BEGIN IMMEDIATE")
    columns = get_schema(db).get(section, {}).get("cols", [])
    data = dict(item.data)
    for col in columns:
        if col["name"] in ("№ п/п", "№") and col["name"] not in data:
            data[col["name"]] = str(next_number(db, section, col["name"]))
    now = docs.stamp()
    data_str = json.dumps(data, ensure_ascii=False)
    cur = db.cursor()
    cur.execute("INSERT INTO document_rows (section, data, created_at, updated_at) VALUES (?, ?, ?, ?)", (section, data_str, now, now))
    docs.record_changes(db, cur.lastrowid, {}, data, user)
    record_change(db, request, "document", "Добавлена строка", "create")
    db.commit()
    return {"status": "ok", "id": cur.lastrowid, "data": data}


@router.patch("/api/documents/rows/{row_id}")
def update_row(row_id: int, item: RowUpdate, request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = require_perm(request, db, "docs.edit")
    db.execute("BEGIN IMMEDIATE")
    current = db.execute("SELECT * FROM document_rows WHERE id=?", (row_id,)).fetchone()
    if not current:
        raise HTTPException(404, "Строка удалена")
    write_row(db, current, item.data, item.previous, user)
    record_change(db, request, "document", "Изменена строка")
    db.commit()
    return {"status": "ok", "deadlines": docs.deadlines(item.data)}


def next_number(db, section, field):
    values = (str(json.loads(row[0]).get(field, "")) for row in
              db.execute("""SELECT data FROM document_rows WHERE section=? UNION ALL
                            SELECT data FROM doc_row_trash WHERE section=? AND deleted_at>?""",
                         (section, section, int(time.time()) - docs.TRASH_SECONDS)))
    return 1 + max((int(v) for v in values if v.isdecimal() and len(v) < 16), default=0)


def write_row(db, row, data, previous, user):
    old = json.loads(row["data"])
    if previous is not None and old != previous:
        raise HTTPException(409, "Строка уже изменена")
    docs.record_changes(db, row["id"], old, data, user)
    db.execute("UPDATE document_rows SET data=?, updated_at=? WHERE id=?",
               (json.dumps(data, ensure_ascii=False), docs.stamp(), row["id"]))


@router.get("/api/documents/rows/{row_id}/history")
def history(row_id: int, field: str, db: sqlite3.Connection = Depends(get_db)):
    if not db.execute("SELECT 1 FROM document_rows WHERE id=?", (row_id,)).fetchone():
        raise HTTPException(404, "Строка недоступна")
    return [dict(r) for r in db.execute(
        "SELECT * FROM doc_changes WHERE row_id=? AND field=? ORDER BY id DESC", (row_id, field))]


@router.get("/api/documents/deadlines/{flag}")
def due_rows(flag: str, db: sqlite3.Connection = Depends(get_db)):
    return [dict(id=r["id"], section=r["section"], data=data, deadlines=flags)
            for r in db.execute("SELECT * FROM document_rows")
            if (data := json.loads(r["data"])) and flag in (flags := docs.deadlines(data)).values()]


@router.post("/api/documents/{section}/range")
def paste_range(section: str, payload: dict, request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = require_perm(request, db, "docs.edit")
    db.execute("BEGIN IMMEDIATE")
    cols = [c["name"] for c in get_schema(db)[section]["cols"]]
    if not cols or payload.get("columns") != cols:
        raise HTTPException(409, "Структура изменилась")
    serial = next((name for name in cols if name in ("№ п/п", "№")), None)
    number = next_number(db, section, serial) if serial else 0
    result = []
    for change in payload["rows"]:
        data = change["data"]
        ref = change.get("id")
        if ref is None:
            if serial and serial not in data:
                data[serial] = str(number)
                number += 1
            now = docs.stamp()
            ref = db.execute("INSERT INTO document_rows(section,data,created_at,updated_at) VALUES (?,?,?,?)",
                             (section, json.dumps(data), now, now)).lastrowid
            docs.record_changes(db, ref, {}, data, user)
        else:
            row = db.execute("SELECT * FROM document_rows WHERE section=? AND id=?", (section, ref)).fetchone()
            if not row or change.get("previous") is None:
                raise HTTPException(409, "Нет исходной строки")
            if change.get("remove"):
                require_perm(request, db, "docs.delete")
                if json.loads(row["data"]) != change["previous"]:
                    raise HTTPException(409, "Строка уже изменена")
                docs.move_to_trash(db, row, user)
                continue
            write_row(db, row, data, change["previous"], user)
        result.append(dict(id=ref, data=data, deadlines=docs.deadlines(data)))
    record_change(db, request, "document", "Вставлен диапазон")
    db.commit()
    return result


@router.post("/api/documents/{section}/xlsx")
def export_sheet(section: str, ids: List[int], pdf: bool = False, db: sqlite3.Connection = Depends(get_db)):
    cols = [c["name"] for c in get_schema(db)[section]["cols"]]
    data = {r["id"]: r["data"] for r in get_rows(section, db)}
    values = [[data[ref].get(c, "") for c in cols] for ref in ids if ref in data]
    if pdf:
        return Response(docs.table_pdf(DOC_SCHEMAS[section]["title"], cols, values), media_type="application/pdf")
    return Response(docs.workbook(cols, values),
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@router.delete("/api/documents/rows/{row_id}")
def delete_row(row_id: int, request: Request, payload: Optional[dict] = None,
               db: sqlite3.Connection = Depends(get_db)):
    db.execute("BEGIN IMMEDIATE")
    user = require_perm(request, db, "docs.delete")
    row = db.execute("SELECT * FROM document_rows WHERE id=?", (row_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Строка уже удалена")
    if not payload or payload.get("previous") != json.loads(row["data"]):
        raise HTTPException(409, "Строка изменилась. Проверьте свежие данные перед удалением.")
    trash_id = docs.move_to_trash(db, row, user)
    record_change(db, request, "document", "Строка перенесена в корзину", "delete")
    db.commit()
    return {"status": "ok", "trash_id": trash_id}


@router.get("/api/documents/row-trash")
def row_trash(request: Request, db: sqlite3.Connection = Depends(get_db)):
    require_perm(request, db, "docs.delete")
    now = int(time.time())
    return [dict(id=r["id"], section=r["section"], data=json.loads(r["data"]), author=r["deleted_by"],
                 deleted=datetime.fromtimestamp(r["deleted_at"]).strftime("%d.%m.%Y %H:%M"),
                 expires=datetime.fromtimestamp(r["deleted_at"] + docs.TRASH_SECONDS).strftime("%d.%m.%Y %H:%M"))
            for r in db.execute("SELECT * FROM doc_row_trash WHERE deleted_at>? ORDER BY id DESC",
                                (now - docs.TRASH_SECONDS,))]


@router.post("/api/documents/row-trash/{trash_id}/restore")
def restore_row(trash_id: int, request: Request, db: sqlite3.Connection = Depends(get_db)):
    db.execute("BEGIN IMMEDIATE")
    require_perm(request, db, "docs.delete")
    row = db.execute("SELECT * FROM doc_row_trash WHERE id=? AND deleted_at>?",
                     (trash_id, int(time.time()) - docs.TRASH_SECONDS)).fetchone()
    if not row:
        raise HTTPException(404, "Строка уже восстановлена или срок хранения истёк")
    cols = {c["name"] for c in get_schema(db)[row["section"]].get("cols", [])}
    missing = [k for k, v in json.loads(row["data"]).items() if k not in cols and v not in (None, "")]
    if missing:
        raise HTTPException(409, "Сначала верните столбцы в таблицу — " + ", ".join(missing))
    if db.execute("SELECT 1 FROM document_rows WHERE id=?", (row["row_id"],)).fetchone():
        raise HTTPException(409, "Номер строки уже занят. Данные в корзине сохранены.")
    db.execute("""INSERT INTO document_rows(id,section,data,created_at,updated_at) VALUES(?,?,?,?,?)""",
               (row["row_id"], row["section"], row["data"], row["created_at"], row["updated_at"]))
    db.execute("DELETE FROM doc_row_trash WHERE id=?", (trash_id,))
    record_change(db, request, "document", f"Восстановлена строка №{row['row_id']} · {row['section']}")
    db.commit()
    return {"status": "ok", "id": row["row_id"], "section": row["section"]}


@router.get("/api/documents/{section}/files")
def get_files(section: str, request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = require_perm(request, db, "docs.view")
    filters = {"favorites": "u.favorite=1 AND s.trashed_at IS NULL",
               "recent": "u.opened IS NOT NULL AND s.trashed_at IS NULL",
               "trash": "s.trashed_at IS NOT NULL"}
    where = filters.get(section, "f.section=? AND s.trashed_at IS NULL")
    args = [user["id"]] + ([] if section in filters else [section])
    order = "u.opened DESC LIMIT 50" if section == "recent" else "f.id DESC"
    return [dict(r) for r in db.execute(f"""
        SELECT f.*, COALESCE(s.folder,'') folder,s.trashed_at,s.trashed_by,u.favorite,u.opened,
          (SELECT COUNT(*) FROM doc_versions v WHERE v.file_id=f.id) + 1 version
        FROM document_files f LEFT JOIN doc_file_state s ON s.file_id=f.id
        LEFT JOIN doc_user_files u ON u.file_id=f.id AND u.user_id=?
        WHERE {where} ORDER BY {order}""", args)]


@router.post("/api/documents/{section}/upload")
def upload_file(section: str, request: Request, file: UploadFile = File(...),
                version_of: Optional[int] = None, folder: str = "", db: sqlite3.Connection = Depends(get_db)):
    user = require_perm(request, db, "docs.upload")
    
    if DOC_SCHEMAS.get(section, {}).get("type") != "scans":
        raise HTTPException(400, "Выберите папку для загрузки")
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

    try:
        db.execute("BEGIN IMMEDIATE")
        meta = dict(filename=filename, original_name=file.filename, uploaded_by=user["username"], created_at=docs.stamp())
        if version_of is not None:
            if docs.file_record(db, version_of)["section"] != section:
                raise HTTPException(409, "Раздел изменился")
            docs.replace_version(db, version_of, meta)
        else:
            ref = db.execute("""INSERT INTO document_files(section,filename,original_name,uploaded_by,created_at)
                                VALUES(?,?,?,?,?)""", (section, *meta.values())).lastrowid
            db.execute("INSERT INTO doc_file_state(file_id,folder) VALUES(?,?)", (ref, folder.strip()))
        record_change(db, request, "document", "Загрузка файла", "create")
        db.commit()
    except Exception:
        (docs.ROOT / filename).unlink(missing_ok=True)
        raise
    return {"status": "ok"}


@router.patch("/api/documents/files/{file_id}/rename")
def rename_file(file_id: int, payload: FileRename, request: Request, db: sqlite3.Connection = Depends(get_db)):
    require_perm(request, db, "docs.upload")
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Имя не может быть пустым")
    db.execute("UPDATE document_files SET original_name = ? WHERE id = ?", (name, file_id))
    record_change(db, request, "document", "Переименование файла")
    db.commit()
    return {"status": "ok"}


@router.delete("/api/documents/files/{file_id}")
def delete_file(file_id: int, request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = require_perm(request, db, "docs.delete")
    docs.file_record(db, file_id)
    db.execute("""INSERT INTO doc_file_state(file_id,trashed_at,trashed_by) VALUES(?,?,?)
                ON CONFLICT(file_id) DO UPDATE SET trashed_at=excluded.trashed_at,trashed_by=excluded.trashed_by""",
               (file_id, docs.stamp(), user["username"]))
    record_change(db, request, "document", "Файл в корзине", "delete")
    db.commit()
    return {"status": "ok"}


@router.post("/api/documents/files/{file_id}/state")
def file_state(file_id: int, data: dict, request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = require_perm(request, db, "docs.view")
    op = data.get("op")
    db.execute("BEGIN IMMEDIATE")
    docs.file_record(db, file_id, op == "restore")
    if op in ("favorite", "open"):
        db.execute("INSERT OR IGNORE INTO doc_user_files(user_id,file_id) VALUES(?,?)", (user["id"], file_id))
        if op == "favorite":
            db.execute("UPDATE doc_user_files SET favorite=? WHERE user_id=? AND file_id=?",
                       (int(bool(data["value"])), user["id"], file_id))
        else:
            db.execute("UPDATE doc_user_files SET opened=? WHERE user_id=? AND file_id=?",
                       (time.time_ns(), user["id"], file_id))
    elif op == "restore":
        require_perm(request, db, "docs.delete")
        db.execute("UPDATE doc_file_state SET trashed_at=NULL,trashed_by=NULL WHERE file_id=?", (file_id,))
    elif op == "folder":
        require_perm(request, db, "docs.upload")
        folder = str(data["folder"]).strip()
        db.execute("""INSERT INTO doc_file_state(file_id,folder) VALUES(?,?)
                      ON CONFLICT(file_id) DO UPDATE SET folder=excluded.folder""", (file_id, folder))
    elif op == "revert":
        require_perm(request, db, "docs.upload")
        old = db.execute("SELECT * FROM doc_versions WHERE file_id=? AND id=?", (file_id, data["version"])).fetchone()
        if not old:
            raise HTTPException(404, "Версия не найдена")
        docs.replace_version(db, file_id, dict(old, uploaded_by=user["username"], created_at=docs.stamp()))
    else:
        raise HTTPException(400, "Неизвестное действие")
    record_change(db, request, "document", "Изменение свойств файла")
    db.commit()
    return {"ok": True}


@router.get("/api/documents/files/{file_id}/versions")
def file_versions(file_id: int, db: sqlite3.Connection = Depends(get_db)):
    return [dict(row) for row in db.execute(
        "SELECT * FROM doc_versions WHERE file_id=? ORDER BY id DESC", (file_id,))]


@router.get("/api/documents/files/{file_id}/preview")
def preview(file_id: int, page: int = 0, thumb: bool = False, db: sqlite3.Connection = Depends(get_db)):
    file = docs.file_record(db, file_id)
    path = docs.ROOT / file["filename"]
    if path.suffix.lower() != ".pdf":
        raise HTTPException(400, "Требуется PDF")
    image, pages = docs.pdf_preview(path, page, thumb)
    return Response(image, media_type="image/jpeg", headers={"X-Pages": str(pages)})


@router.post("/api/documents/{section}/combine")
def combine(section: str, ids: List[int], request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = require_perm(request, db, "docs.upload")
    if not 1 <= len(ids) <= 20:
        raise HTTPException(400, "Выберите до 20 фото")
    images = [docs.file_record(db, ref) for ref in ids]
    if any(f["section"] != section or os.path.splitext(f["filename"])[1].lower()
           not in (".jpg", ".jpeg", ".png", ".webp") for f in images):
        raise HTTPException(400, "Выберите фотографии из одного раздела")
    pdf = docs.photo_pdf([docs.ROOT / f["filename"] for f in images])
    path = docs.ROOT / (uuid.uuid4().hex + ".pdf")
    path.write_bytes(pdf)
    try:
        name = datetime.now().strftime("Сканы %d.%m.%Y %H-%M.pdf")
        ref = db.execute("""INSERT INTO document_files(section,filename,original_name,uploaded_by,created_at)
                            VALUES(?,?,?,?,?)""", (section, path.name, name, user["username"], docs.stamp())).lastrowid
        db.execute("INSERT INTO doc_file_state(file_id,folder) VALUES(?,?)", (ref, images[0]["folder"]))
        record_change(db, request, "document", "Объединение файлов", "create")
        db.commit()
        return {"id": ref}
    except Exception:
        path.unlink(missing_ok=True)
        raise


@router.get("/api/documents/files/{file_id}/text")
def file_text(file_id: int, db: sqlite3.Connection = Depends(get_db)):
    path = docs.ROOT / docs.file_record(db, file_id)["filename"]
    if path.suffix not in (".xlsx", ".docx"):
        raise HTTPException(400, "Требуется XLSX или DOCX")
    return {"text": docs.office_preview(path)}
