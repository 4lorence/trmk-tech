"""API реестра закупок."""
import io
import re
import sqlite3
from security import record_change
from datetime import datetime
from typing import Optional
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel

from database import get_db
from security import require_perm, staff_options

router = APIRouter()


def _normalize_url(raw: str) -> str:
    url = (raw or "").strip()[:500]
    if not url:
        return ""
    if "://" not in url:
        url = "https://" + url
    if not re.match(r"^https?://", url, re.IGNORECASE):
        return ""
    return url


class ItemCreate(BaseModel):
    title: str
    quantity: str
    urgency: str
    created_by: str
    customer_uid: Optional[int] = None
    comment: Optional[str] = ""
    url: Optional[str] = ""

class ItemUpdate(BaseModel):
    previous: Optional[dict[str, Optional[str]]] = None
    customer_uid: Optional[int] = None
    title: Optional[str] = None
    quantity: Optional[str] = None
    urgency: Optional[str] = None
    created_by: Optional[str] = None
    comment: Optional[str] = None
    url: Optional[str] = None

class StatusUpdate(BaseModel):
    status: str
    previous: Optional[str] = None


@router.get("/api/items")
def list_items(request: Request, db: sqlite3.Connection = Depends(get_db)):
    # Read the version and rows in one SQLite snapshot, even during concurrent writes.
    with db:
        db.execute("BEGIN")
        token = db.execute("SELECT token FROM registry_version WHERE id=1").fetchone()[0]
        tag = f'W/"registry-v1-{token}"'
        headers = {"ETag": tag, "Cache-Control": "private, no-store"}
        if request.headers.get("if-none-match") == tag:
            return Response(status_code=304, headers=headers)
        rows = db.execute("SELECT * FROM items WHERE is_deleted=0 OR is_deleted IS NULL ORDER BY id DESC").fetchall()
    return JSONResponse([dict(row) for row in rows], headers=headers)


@router.get("/api/items/customers")
def customers(with_ids: bool = False, db=Depends(get_db)):
    choices = staff_options(db, "registry")
    return list(choices.items()) if with_ids else list(choices)


def check_customer(db, name, expected_uid):
    uid = staff_options(db, "registry").get(name)
    if uid is None or (expected_uid is not None and uid != expected_uid):
        raise HTTPException(422, "Заказчик недоступен. Выберите другого сотрудника.")


@router.post("/api/items")
def add_item(item: ItemCreate, request: Request, db: sqlite3.Connection = Depends(get_db)):
    title = (item.title or "").strip()
    qty = (item.quantity or "").strip()
    author = (item.created_by or "").strip()
    comment = (item.comment or "").strip()
    url = _normalize_url(item.url or "")
    if not title or not qty or not author:
        raise HTTPException(status_code=400, detail="Заполните поля")
    db.execute("BEGIN IMMEDIATE")
    check_customer(db, author, item.customer_uid)
    now = datetime.now().strftime("%d.%m.%Y %H:%M")
    cur = db.cursor()
    cur.execute(
        "INSERT INTO items (title, quantity, urgency, status, created_by, created_at, comment, url) "
        "VALUES (?, ?, ?, 'active', ?, ?, ?, ?)",
        (title, qty, item.urgency, author, now, comment, url),
    )
    record_change(db, request, "item", "Создана заявка", "create")
    db.commit()
    return {"status": "ok", "id": cur.lastrowid}


@router.patch("/api/items/{item_id}")
def update_item(item_id: int, data: ItemUpdate, request: Request, db: sqlite3.Connection = Depends(get_db)):
    with db:
        db.execute("BEGIN IMMEDIATE")
        user = require_perm(request, db, "items.edit")
        old = active_item(db, item_id)
        proposed = {}
        for field in ("title", "quantity", "urgency", "created_by", "comment", "url"):
            value = getattr(data, field)
            if value is not None:
                proposed[field] = _normalize_url(value) if field == "url" else value.strip()
        if any(field in proposed and not proposed[field] for field in ("title", "quantity", "urgency", "created_by")):
            raise HTTPException(422, "Заполните наименование, количество, приоритет и заказчика.")

        # Старые страницы отправляли всю форму без исходных значений.
        # Одиночные целевые PATCH остаются совместимыми с прежним API.
        if (data.previous is None and len(proposed) > 1) or (
            data.previous is not None and not proposed.keys() <= data.previous.keys()
        ):
            raise HTTPException(409, "Обновите страницу и заново откройте заявку.")
        conflicts = {}
        changes = {}
        for field, value in proposed.items():
            current = old[field] or ""
            if value == current:
                continue
            if data.previous is not None:
                previous = data.previous[field] or ""
                if value == previous:
                    continue
                if current != previous:
                    conflicts[field] = current
                    continue
            changes[field] = value
        if conflicts:
            return JSONResponse({"detail": "Заявка изменилась. Выберите значение для каждого поля.",
                                 "conflicts": conflicts}, status_code=409)
        if not changes:
            return {"status": "no_change"}
        if "created_by" in changes:
            check_customer(db, changes["created_by"], data.customer_uid)
        assignments = ", ".join(f"{key}=?" for key in changes)
        db.execute(f"UPDATE items SET {assignments} WHERE id=?", (*changes.values(), item_id))
        db.execute(
            "INSERT INTO audit_log (entity_type, entity_id, action, user_id, user_name, details, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("item", item_id, "update", user["id"], user["username"],
             f"Редактирование заявки: {old['title']}", datetime.now().strftime("%d.%m.%Y %H:%M")),
        )
    return {"status": "ok"}


def active_item(db, item_id):
    row = db.execute("SELECT * FROM items WHERE id=? AND COALESCE(is_deleted,0)=0", (item_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Заявка удалена или больше недоступна.")
    return row


@router.patch("/api/items/{item_id}/status")
def change_status(item_id: int, data: StatusUpdate, request: Request, db: sqlite3.Connection = Depends(get_db)):
    with db:
        db.execute("BEGIN IMMEDIATE")
        require_perm(request, db, "items.edit")
        if data.status not in ("active", "purchased", "archived"):
            raise HTTPException(status_code=400, detail="Некорректный статус")
        current = active_item(db, item_id)["status"]
        if current == data.status:
            return {"status": "no_change"}
        if data.previous is not None and data.previous != current:
            raise HTTPException(409, "Статус уже изменился. Проверьте обновлённую заявку.")
        db.execute("UPDATE items SET status = ? WHERE id = ?", (data.status, item_id))
        record_change(db, request, "item", "Изменён статус")
    return {"status": "ok"}


@router.delete("/api/items/{item_id}")
def delete_item(item_id: int, request: Request, db: sqlite3.Connection = Depends(get_db)):
    require_perm(request, db, "items.delete")
    db.execute("UPDATE items SET is_deleted = 1 WHERE id = ?", (item_id,))
    record_change(db, request, "item", "Удаление заявки", "delete")
    db.commit()
    return {"status": "deleted"}


@router.post("/api/items/{item_id}/restore")
def restore_item(item_id: int, request: Request, db: sqlite3.Connection = Depends(get_db)):
    require_perm(request, db, "items.delete")
    db.execute("UPDATE items SET is_deleted = 0 WHERE id = ?", (item_id,))
    record_change(db, request, "item", "Восстановление заявки")
    db.commit()
    return {"status": "restored"}


# ------------------------------------------------------------
# ЭКСПОРТ В EXCEL
# ------------------------------------------------------------
@router.get("/api/export/items")
def export_items(status: str = "", q: str = "", person: str = "", urgency: str = "", db: sqlite3.Connection = Depends(get_db)):
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from openpyxl.utils import get_column_letter
    except ImportError:
        Workbook = None
    if Workbook is None:
        raise HTTPException(status_code=500, detail="Для экспорта требуется openpyxl")

    where = ["(is_deleted = 0 OR is_deleted IS NULL)"]
    params = []
    if status in ("active", "purchased", "archived"):
        where.append("status = ?")
        params.append(status)
    if person:
        where.append("created_by = ?")
        params.append(person)
    if urgency:
        where.append("urgency = ?")
        params.append(urgency)

    sql = (
        "SELECT * FROM items WHERE " + " AND ".join(where) +
        " ORDER BY CASE status WHEN 'active' THEN 0 WHEN 'purchased' THEN 1 ELSE 2 END, id DESC"
    )
    rows = db.execute(sql, params).fetchall()

    # Match the registry's literal substring search, including Cyrillic and %/_.
    if q:
        needle = q.strip().lower()
        rows = [row for row in rows if any(
            needle in (row[field] or "").lower() for field in ("title", "comment", "created_by")
        )]

    wb = Workbook()
    ws = wb.active
    ws.title = "Закупки"

    headers = ["№", "Наименование", "Количество", "Приоритет", "Статус", "Заказчик", "Комментарий", "Ссылка", "Дата"]
    widths  = [6,   42,            14,           16,          16,       22,         38,            28,       18]
    for i, (h, w) in enumerate(zip(headers, widths), 1):
        ws.column_dimensions[get_column_letter(i)].width = w
        ws.cell(row=1, column=i, value=h)

    header_fill = PatternFill("solid", fgColor="2F5597")
    header_font = Font(bold=True, color="FFFFFF", size=12)
    white = Side(style="thin", color="FFFFFF")
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = Border(top=white, bottom=white, left=white, right=white)
    ws.row_dimensions[1].height = 32

    thin = Border(
        top=Side(style="thin", color="D1D5DB"),
        bottom=Side(style="thin", color="D1D5DB"),
        left=Side(style="thin", color="D1D5DB"),
        right=Side(style="thin", color="D1D5DB"),
    )
    zebra = PatternFill("solid", fgColor="F2F6FB")

    status_map = {"active": "⏳ В ожидании", "purchased": "✅ Куплено", "archived": "📦 Архив"}
    status_fills = {
        "active":    PatternFill("solid", fgColor="FEF3C7"),
        "purchased": PatternFill("solid", fgColor="D1FAE5"),
        "archived":  PatternFill("solid", fgColor="E5E7EB"),
    }
    urgency_fills = {
        "Критично": PatternFill("solid", fgColor="FECACA"),
        "Срочно":   PatternFill("solid", fgColor="FED7AA"),
        "Средняя":  PatternFill("solid", fgColor="E0E7FF"),
    }

    for idx, r in enumerate(rows):
        row = idx + 2
        row_dict = dict(r)
        url_val = row_dict.get("url") or ""

        cells = [
            (1, idx + 1, "center", False),
            (2, row_dict.get("title", ""), "left", True),
            (3, row_dict.get("quantity", ""), "center", False),
            (4, row_dict.get("urgency", ""), "center", False),
            (5, status_map.get(row_dict.get("status"), row_dict.get("status") or ""), "center", False),
            (6, row_dict.get("created_by", ""), "left", False),
            (7, row_dict.get("comment") or "", "left", True),
            (8, "", "center", False),
            (9, row_dict.get("created_at") or "", "center", False),
        ]
        for col, val, align, wrap in cells:
            cell = ws.cell(row=row, column=col, value=val)
            cell.alignment = Alignment(horizontal=align, vertical="center", wrap_text=wrap)
            cell.border = thin
            if idx % 2 == 1:
                cell.fill = zebra

        if url_val:
            try: domain = urlparse(url_val).netloc.replace("www.", "") or url_val
            except Exception: domain = url_val
            url_cell = ws.cell(row=row, column=8, value=domain[:38])
            url_cell.hyperlink = url_val
            url_cell.font = Font(color="0563C1", underline="single", size=11)
            url_cell.alignment = Alignment(horizontal="center", vertical="center")

        sf = status_fills.get(row_dict.get("status"))
        if sf: ws.cell(row=row, column=5).fill = sf
        uf = urgency_fills.get(row_dict.get("urgency"))
        if uf: ws.cell(row=row, column=4).fill = uf

        if row_dict.get("status") in ("archived", "purchased"):
            color = "9CA3AF" if row_dict["status"] == "archived" else "6B7280"
            ws.cell(row=row, column=2).font = Font(strike=True, color=color)

        ws.row_dimensions[row].height = 22 if len(row_dict.get("comment") or "") <= 45 else 38

    ws.auto_filter.ref = f"A1:I{max(len(rows) + 1, 2)}"
    ws.freeze_panes = "A2"

    if rows:
        srow = len(rows) + 3
        ws.cell(row=srow, column=2, value="ИТОГО:").font = Font(bold=True, size=12)
        ws.cell(row=srow, column=3, value=f"{len(rows)} заявок").font = Font(bold=True)
        a = sum(1 for r in rows if r["status"] == "active")
        p = sum(1 for r in rows if r["status"] == "purchased")
        x = sum(1 for r in rows if r["status"] == "archived")
        s_cell = ws.cell(row=srow, column=5, value=f"⏳ {a}   ✅ {p}   📦 {x}")
        s_cell.font = Font(bold=True, size=11)
        s_cell.alignment = Alignment(horizontal="center")
        for col in range(1, 10):
            ws.cell(row=srow, column=col).fill = PatternFill("solid", fgColor="FFE699")
            ws.cell(row=srow, column=col).border = Border(
                top=Side(style="medium", color="2F5597"),
                bottom=Side(style="medium", color="2F5597"),
            )

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    fname = f"purchases_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={fname}"},
    )
