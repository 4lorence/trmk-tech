"""Приёмка напечатанных деталей. Единственный источник остатков — print_models."""
import re
import time
from datetime import datetime
from typing import Literal, Optional, Union

from fastapi import HTTPException
from pydantic import BaseModel, Field

from maintenance import audit
from print_products import Products, init_products, remember
from security import user_can
from stock_config import TECH

SECTION = TECH.path + "?category=3d"


def can_view(user):
    return user_can(user, "menu.tech_warehouse") and user_can(user, "menu.models")


def can_receive(user):
    return can_view(user) and user_can(user, "menu.printers") and user_can(user, "models.edit")


def return_job(value):
    return int(value) if re.fullmatch(r"[1-9][0-9]{0,17}", value or "") else None


def job_url(job):
    return f"{SECTION}&job={job}"


def init_receiving(db):
    # Намеренно не ставим в очередь печати до обновления. Их уже могли учесть вручную.
    db.execute("""CREATE TABLE IF NOT EXISTS print_receipts(
        job_id INTEGER PRIMARY KEY, event_id INTEGER UNIQUE NOT NULL, printer TEXT NOT NULL,
        processed_at INTEGER, operator TEXT, reason TEXT NOT NULL DEFAULT '')""")
    db.execute("""CREATE INDEX IF NOT EXISTS print_waiting ON print_receipts(job_id)
                  WHERE processed_at IS NULL""")
    db.execute("""CREATE TABLE IF NOT EXISTS print_batches(
        id INTEGER PRIMARY KEY, job_id INTEGER, model_id INTEGER NOT NULL, title TEXT NOT NULL,
        qty INTEGER NOT NULL CHECK(qty>0), unit TEXT NOT NULL, operator TEXT NOT NULL, created INTEGER NOT NULL,
        UNIQUE(job_id,model_id))""")
    init_products(db)
    db.execute("""CREATE TABLE IF NOT EXISTS print_push_devices(
        id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER NOT NULL, session TEXT NOT NULL UNIQUE,
        endpoint TEXT NOT NULL UNIQUE, p256dh TEXT NOT NULL, auth TEXT NOT NULL, tested INTEGER NOT NULL DEFAULT 0)""")
    db.execute("""CREATE TABLE IF NOT EXISTS print_push_queue(
        job_id INTEGER NOT NULL, device_id INTEGER NOT NULL, due INTEGER NOT NULL,
        attempts INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(job_id,device_id))""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS print_device_logout AFTER DELETE ON admin_sessions
                  BEGIN DELETE FROM print_push_devices WHERE session=OLD.token; END""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS print_device_removed AFTER DELETE ON print_push_devices
                  BEGIN DELETE FROM print_push_queue WHERE device_id=OLD.id; END""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS print_enqueue AFTER INSERT ON print_receipts
                  BEGIN INSERT INTO print_push_queue(job_id,device_id,due)
                  SELECT NEW.job_id,id,CAST(strftime('%s','now') AS INTEGER) FROM print_push_devices; END""")


def add_batch(db, user, model, qty, *, job_id=None, source=""):
    """Ручной тираж из каталога и приёмка с фермы используют одну операцию."""
    mid = model["id"]
    db.execute("UPDATE print_models SET made=made+?, revision=revision+1 WHERE id=?", (qty, mid))
    unit = "компл." if model["as_set"] and model["set_size"] == 1 else "шт."
    db.execute("""INSERT INTO print_batches(job_id,model_id,title,qty,unit,operator,created)
                  VALUES(?,?,?,?,?,?,?)""", (job_id, mid, model["title"], qty, unit, user["username"], int(time.time())))
    audit(db, user, f"{source}{model['title']} · Изготовлено +{qty} {unit}", mid, "model")


def receipt_marker(db):
    # Задания могут завершаться в другом порядке, чем запускались. Событие создаётся
    # при завершении, в одной транзакции с записью о приёмке.
    count, latest = db.execute("""SELECT COUNT(*),COALESCE(MAX(event_id),0)
        FROM print_receipts WHERE processed_at IS NULL""").fetchone()
    return f"{count}:{latest}"


JOB = """SELECT r.job_id, r.event_id, r.printer, r.processed_at, r.operator, r.reason,
    h.task_name,h.filename,h.ended_at FROM print_receipts r JOIN farm_print_history h ON h.id=r.job_id
    WHERE h.status='finished'"""


def get_job(db, job_id):
    job = db.execute(JOB + " AND r.job_id=?", (job_id,)).fetchone()
    if not job:
        raise HTTPException(404, "Партия не найдена. Проверьте очередь приёмки.")
    return dict(job)


class ProductLine(BaseModel, extra="forbid"):
    qty: int = Field(strict=True, ge=1, le=1000000)
    attach: bool = Field(False, strict=True)


class Line(ProductLine):
    model_id: int = Field(strict=True, gt=0, lt=2**63)
    revision: int = Field(strict=True, gt=0, lt=2**63)


class NewLine(ProductLine):
    title: str = Field(strict=True, max_length=140)
    set_size: int = Field(1, strict=True, ge=1, le=1000000)
    known_match: Optional[int] = Field(None, strict=True, gt=0, lt=2**63)


ReceiptReason = Literal["", "Брак", "Тестовая печать", "Уже учтено", "Часть изделия"]


class Receipt(BaseModel, extra="forbid"):
    lines: list[Union[Line, NewLine]] = Field(max_length=50)
    remember: bool = Field(True, strict=True)
    reason: ReceiptReason = ""


def _new_product(db, user, line, products):
    if not user_can(user, "models.create"):
        raise HTTPException(403, "Для нового изделия нужно право добавления 3D-моделей.")
    title = line.title.strip()
    if not title or not title.isprintable():
        raise HTTPException(422, "Укажите название изделия.")
    products.check_new(title)
    mid = db.execute("""INSERT INTO print_models(
            title,category,material,tags,notes,updated,version,as_set,set_size)
            VALUES(?,'Без категории','','','',?,0,?,?)""",
            (title, datetime.now().isoformat(timespec="seconds"), line.set_size > 1, line.set_size)).lastrowid
    mode = f"комплекты по {line.set_size} шт." if line.set_size > 1 else "поштучно"
    audit(db, user, f"{title} · Новое изделие · {mode}", mid, "model", "create")
    return mid


def _attach(db, user, model, attachment):
    mid = model["id"]
    if db.execute("SELECT 1 FROM print_files WHERE model_id=?", (mid,)).fetchone():
        raise HTTPException(409, "Файл уже есть. Новые версии загружайте из карточки изделия.")
    token, (name, size, fmt, dimensions, preview) = attachment
    now = datetime.now().isoformat(timespec="seconds")
    db.execute("""INSERT INTO print_files(model_id,version,filename,token,size,format,author,
                  created,dimensions,preview,changes) VALUES(?,1,?,?,?,?,?,?,?,?,'')""",
               (mid, name, token, size, fmt, user["username"], now, dimensions, preview))
    # Номер редакции изменится при добавлении партии в той же транзакции.
    db.execute("UPDATE print_models SET version=1,updated=? WHERE id=?", (now, mid))
    audit(db, user, f"{model['title']} · v1 · {name}", mid, "model")


def accept(db, user, job_id, data, attachments=()):
    if sum(line.attach for line in data.lines) != len(attachments):
        raise HTTPException(422, "Проверьте выбранные файлы.")
    files = iter(attachments)
    with db:
        db.execute("BEGIN IMMEDIATE")
        job = get_job(db, job_id)
        if job["processed_at"] is not None:
            raise HTTPException(409, "Эта партия уже обработана. Повторного прихода не будет.")
        if bool(data.lines) == bool(data.reason):
            raise HTTPException(422, "Добавьте изделия или укажите причину закрытия без прихода.")
        source = f"Печать №{job_id} · {job['printer']} · "
        products = Products(db) if data.lines else None
        match = products.match(job) if products else None
        seen = set()
        for line in data.lines:
            if isinstance(line, NewLine):
                # За время заполнения формы другой принтер мог привязать то же задание.
                if len(data.lines) == 1 and match["candidate"] and match["candidate"] != line.known_match:
                    raise HTTPException(409, "Для этой печати уже нашли изделие. Обновите партию и проверьте его.")
                mid = _new_product(db, user, line, products)
            else:
                mid = line.model_id
            if mid in seen:
                raise HTTPException(422, "Укажите общее количество одного изделия в одной строке.")
            seen.add(mid)
            model = db.execute("SELECT * FROM print_models WHERE id=? AND archived=0", (mid,)).fetchone()
            if not model or (isinstance(line, Line) and model["revision"] != line.revision):
                raise HTTPException(409, "Модель изменилась. Проверьте выбранные изделия ещё раз.")
            if model["as_set"] and model["set_size"] == 1:
                raise HTTPException(422, "Для приёмки в штуках укажите размер комплекта в карточке модели.")
            if line.attach:
                _attach(db, user, model, next(files))
            add_batch(db, user, model, line.qty, job_id=job_id, source=source)
            if len(data.lines) == 1 and data.remember:
                remember(db, job, mid, user, match)
        if data.reason:
            audit(db, user, source + "Без прихода · " + data.reason, job_id, "printer")
        db.execute("UPDATE print_receipts SET processed_at=?,operator=?,reason=? WHERE job_id=?",
                   (int(time.time()), user["username"], data.reason, job_id))
        db.execute("DELETE FROM print_push_queue WHERE job_id=?", (job_id,))
        db.execute("""INSERT OR IGNORE INTO notification_reads(uid,event_id)
                      SELECT ?,event_id FROM print_receipts WHERE job_id=?""", (user["id"], job_id))
        return get_job(db, job_id)
