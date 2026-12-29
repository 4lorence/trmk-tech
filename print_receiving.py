"""Приёмка напечатанных деталей. Единственный источник остатков — print_models."""
import re
import time

from fastapi import HTTPException

from maintenance import audit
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


JOB = """SELECT r.job_id, r.printer, r.processed_at, r.operator, r.reason,
    h.task_name,h.filename,h.ended_at FROM print_receipts r JOIN farm_print_history h ON h.id=r.job_id
    WHERE h.status='finished'"""


def get_job(db, job_id):
    job = db.execute(JOB + " AND r.job_id=?", (job_id,)).fetchone()
    if not job:
        raise HTTPException(404, "Партия не найдена. Проверьте очередь приёмки.")
    return dict(job)


def _identity(value):
    name = value.replace("\\", "/").rsplit("/", 1)[-1].strip().casefold()
    name = re.sub(r"(?:\.(?:3mf|gcode|stl|obj|step))+$", "", name)
    name = re.sub(r"[\s_-]+", " ", name).strip()
    # Номера столов не уникальны даже в пределах одного принтера.
    if not name or re.fullmatch(r"(?:(?:plate|стол|sheet|build plate|задание печати) *)?(?:№? *\d+)?", name):
        return ""
    return name


def candidate(db, job):
    keys = {_identity(job[k]) for k in ("task_name", "filename")} - {""}
    if not keys:
        return None
    # Только текущие версии, без разбора геометрии и чтения файлов на диске.
    matches = set()
    for mid, label in db.execute("""WITH active AS (SELECT id,title,version FROM print_models WHERE archived=0),
            files AS (SELECT m.id,f.filename,f.token FROM active m JOIN print_files f
                      ON m.id=f.model_id AND m.version=f.version
                      UNION ALL SELECT m.id,p.filename,p.token FROM active m JOIN print_plates p
                      ON m.id=p.model_id AND m.version=p.version)
            SELECT id,title FROM active UNION ALL SELECT id,filename FROM files
            UNION ALL SELECT f.id,s.label FROM files f JOIN print_sheet_state s ON f.token=s.token
            WHERE s.removed=0 AND s.label<>''"""):
        if _identity(label) in keys:
            matches.add(mid)
            if len(matches) > 1:
                return None
    return next(iter(matches), None)


def accept(db, user, job_id, data):
    with db:
        db.execute("BEGIN IMMEDIATE")
        job = get_job(db, job_id)
        if job["processed_at"] is not None:
            raise HTTPException(409, "Эта партия уже обработана. Повторного прихода не будет.")
        if bool(data.lines) == bool(data.reason):
            raise HTTPException(422, "Добавьте изделия или укажите причину закрытия без прихода.")
        if len({line.model_id for line in data.lines}) != len(data.lines):
            raise HTTPException(422, "Укажите общее количество одного изделия в одной строке.")
        source = f"Печать №{job_id} · {job['printer']} · "
        for line in data.lines:
            model = db.execute("SELECT * FROM print_models WHERE id=? AND archived=0",
                               (line.model_id,)).fetchone()
            if not model or model["revision"] != line.revision:
                raise HTTPException(409, "Модель изменилась. Проверьте выбранные изделия ещё раз.")
            if model["as_set"] and model["set_size"] == 1:
                raise HTTPException(422, "Для приёмки в штуках укажите размер комплекта в карточке модели.")
            add_batch(db, user, model, line.qty, job_id=job_id, source=source)
        if data.reason:
            audit(db, user, source + "Без прихода · " + data.reason, job_id, "printer")
        db.execute("UPDATE print_receipts SET processed_at=?,operator=?,reason=? WHERE job_id=?",
                   (int(time.time()), user["username"], data.reason, job_id))
        db.execute("DELETE FROM print_push_queue WHERE job_id=?", (job_id,))
        db.execute("""INSERT OR IGNORE INTO notification_reads(uid,event_id)
                      SELECT ?,event_id FROM print_receipts WHERE job_id=?""", (user["id"], job_id))
        return get_job(db, job_id)
