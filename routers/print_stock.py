"""Раздел ТЭЧ «3D-модели». Использует те же изделия, что и каталог и киоск."""
import os
import time
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Path, Query, Request, UploadFile
from pydantic import BaseModel, Field, ValidationError

from database import get_db
from notifications import preferences
from print_products import Products, drafts
from print_receiving import JOB, NewLine, Receipt, accept, can_receive, can_view, get_job
from print_push import deliver, public_key, valid_endpoint, valid_keys
from security import get_session_user, session_key, user_can

router = APIRouter(prefix="/api/print-stock")


def viewer(request: Request, db=Depends(get_db)):
    user = get_session_user(request, db)
    if not can_view(user):
        raise HTTPException(403, "Требуется доступ к складу ТЭЧ и 3D-моделям.")
    return user


def receiver(user=Depends(viewer)):
    if not can_receive(user):
        raise HTTPException(403, "Для приёмки нужен доступ к ферме и учёту изготовления.")
    return user


def _origin(value):
    """Только схема, имя узла и порт. Origin не должен содержать путь или логин."""
    try:
        url = urlsplit(value)
        host, port = url.hostname, url.port
    except ValueError:
        return None
    if not host or url.scheme not in ("https", "http"):
        return None
    authority = f"[{host}]" if ":" in host else host
    if port is not None:
        authority += f":{port}"
    if value.lower() != f"{url.scheme}://{authority}":
        return None
    return url.scheme, host, port if port is not None else (443 if url.scheme == "https" else 80)


# Прокси может заменить Host и завершить TLS. Внешний адрес задаёт сервер,
# произвольные Forwarded и X-Forwarded-Host не добавляют доверенных адресов.
PUBLIC_ORIGIN = _origin(os.getenv("TRMK_PUBLIC_ORIGIN", "https://trmk.tech").rstrip("/"))


def same_site(request: Request):
    if (request.headers.get("sec-fetch-site", "same-origin") != "same-origin" or
            request.headers.get("content-type", "").split(";")[0] != "application/json"):
        raise HTTPException(403, "Выполните действие на сайте TRMK.")
    check_origin(request)


def upload_origin(request: Request):
    if (request.headers.get("sec-fetch-site", "same-origin") != "same-origin" or
            request.headers.get("x-trmk-receipt") != "1" or
            request.headers.get("content-type", "").split(";")[0] != "multipart/form-data"):
        raise HTTPException(403, "Загрузите файл на сайте TRMK.")
    check_origin(request)


def check_origin(request: Request):
    origins = request.headers.getlist("origin")
    if not origins:
        return  # Совместимость с прямыми JSON-клиентами без Origin.
    source = _origin(origins[0]) if len(origins) == 1 else None
    direct = _origin(f"{request.scope['scheme']}://{request.headers.get('host', '')}")
    if not source or source not in (PUBLIC_ORIGIN, direct):
        raise HTTPException(403, "Адрес сайта не совпадает.")


@router.get("")
def overview(user=Depends(viewer), db=Depends(get_db)):
    with db:
        db.execute("BEGIN")
        models = [dict(row) for row in db.execute("""SELECT id,title,material,category,made,issued,
                      as_set,set_size,revision,EXISTS(SELECT 1 FROM print_files f
                          WHERE f.model_id=m.id AND f.version=m.version) AS has_file
                      FROM print_models m WHERE archived=0""")]
        pending = []
        if can_receive(user):
            pending = [dict(row) for row in db.execute(JOB + " AND r.processed_at IS NULL ORDER BY r.job_id DESC")]
        return dict(models=models, pending=pending)


@router.get("/drafts")
def product_drafts(pending: bool = True, user=Depends(receiver), db=Depends(get_db)):
    with db:
        db.execute("BEGIN")
        return drafts(db, pending)


@router.get("/history")
def history(page: int = Query(1, ge=1, le=1000000), user=Depends(receiver), db=Depends(get_db)):
    # Только фактически зарегистрированные партии. Не восстанавливаем штучный
    # приход из старых текстовых логов, где могли записываться комплекты.
    rows = db.execute("""SELECT b.job_id,b.title,b.qty,b.unit,b.operator,b.created,r.printer,'' AS reason
            FROM print_batches b LEFT JOIN print_receipts r ON r.job_id=b.job_id
            UNION ALL SELECT job_id,'',0,'',operator,processed_at,printer,reason FROM print_receipts WHERE reason<>''
            ORDER BY created DESC,job_id DESC,title LIMIT 51 OFFSET ?""", ((page-1)*50,)).fetchall()
    return dict(items=[dict(r) for r in rows[:50]], more=len(rows)>50)


job_number = Path(ge=1, le=999999999999999999)


@router.get("/jobs/{job_id}")
def detail(job_id: int = job_number, user=Depends(receiver), db=Depends(get_db)):
    with db:
        db.execute("BEGIN")
        job = get_job(db, job_id)
        if job["processed_at"] is None:
            job.update(Products(db).match(job), can_create=user_can(user, "models.create"))
        else:
            job["lines"] = [dict(r) for r in db.execute(
                "SELECT title,qty FROM print_batches WHERE job_id=? ORDER BY id", (job_id,))]
        return job


@router.post("/jobs/{job_id}", dependencies=[Depends(same_site)])
def receive(data: Receipt, job_id: int = job_number, user=Depends(receiver), db=Depends(get_db)):
    return accept(db, user, job_id, data)


@router.post("/jobs/{job_id}/files", dependencies=[Depends(upload_origin)])
def receive_files(payload: str = Form(..., max_length=50000), uploads: list[UploadFile] = File(...),
                  job_id: int = job_number, user=Depends(receiver), db=Depends(get_db)):
    from routers.models import ROOT, store
    try:
        data = Receipt.model_validate_json(payload)
    except ValidationError:
        raise HTTPException(422, "Проверьте данные изделий.")
    if len(uploads) != sum(line.attach for line in data.lines):
        raise HTTPException(422, "Проверьте выбранные файлы.")
    if any(isinstance(line, NewLine) for line in data.lines) and not user_can(user, "models.create"):
        raise HTTPException(403, "Для нового изделия нужно право добавления 3D-моделей.")
    if get_job(db, job_id)["processed_at"] is not None:
        raise HTTPException(409, "Эта партия уже обработана.")
    paths, attachments = [], []
    try:
        # Геометрию проверяем до захвата блокировки SQLite. Порядок файлов —
        # порядок строк с attach=true. Ошибка любой строки отменяет всю партию.
        for upload in uploads:
            path = ROOT / uuid4().hex
            paths.append(path)
            attachments.append((path.name, store(upload, path)))
        return accept(db, user, job_id, data, attachments)
    except Exception:
        for path in paths:
            path.unlink(missing_ok=True)
            path.with_suffix(".png").unlink(missing_ok=True)
        raise


class Subscription(BaseModel, extra="forbid"):
    endpoint: str = Field(max_length=2048)
    p256dh: str = Field(max_length=90)
    auth: str = Field(max_length=24)


@router.get("/push")
def device(request: Request, user=Depends(receiver), db=Depends(get_db)):
    active = db.execute("SELECT 1 FROM print_push_devices WHERE session=? AND uid=?",
                        (session_key(request), user["id"])).fetchone()
    return dict(active=bool(active), key=public_key(),
                enabled="print_finished" not in preferences(db, user["id"])[0])


@router.post("/push", dependencies=[Depends(same_site)])
def subscribe(data: Subscription, request: Request, user=Depends(receiver), db=Depends(get_db)):
    if not valid_endpoint(data.endpoint):
        raise HTTPException(422, "Служба уведомлений браузера не поддерживается. Используйте Chrome или Edge.")
    if not public_key():
        raise HTTPException(503, "Модуль Web Push не настроен на сервере.")
    if not valid_keys(data.p256dh, data.auth):
        raise HTTPException(422, "Подписка повреждена. Включите уведомления заново.")
    with db:
        db.execute("BEGIN IMMEDIATE")
        if "print_finished" in preferences(db, user["id"])[0]:
            raise HTTPException(409, "Включите «Печать завершена» в настройках уведомлений.")
        key = session_key(request)
        # Повторный запрос с той же подпиской не удаляет очередь и не вызывает
        # второе подтверждение, даже если на двух вкладках нажали одновременно.
        existing = db.execute("""SELECT 1 FROM print_push_devices
            WHERE session=? AND uid=? AND endpoint=? AND p256dh=? AND auth=?""",
            (key, user["id"], data.endpoint, data.p256dh, data.auth)).fetchone()
        if existing:
            return {"ok": True, "active": True, "activated": False}
        db.execute("DELETE FROM print_push_devices WHERE session=? OR endpoint=?", (key, data.endpoint))
        db.execute("""INSERT INTO print_push_devices(uid,session,endpoint,p256dh,auth) VALUES(?,?,?,?,?)""",
                   (user["id"], key, data.endpoint, data.p256dh, data.auth))
    return {"ok": True, "active": True, "activated": True}


@router.delete("/push", dependencies=[Depends(same_site)])
def unsubscribe(request: Request, db=Depends(get_db), user=Depends(viewer)):
    with db:
        db.execute("DELETE FROM print_push_devices WHERE session=? AND uid=?", (session_key(request), user["id"]))
    return {"ok": True}


@router.post("/push/test", dependencies=[Depends(same_site)])
def test_device(request: Request, db=Depends(get_db), user=Depends(receiver)):
    now = int(time.time())
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM print_push_devices WHERE session=? AND uid=?",
                         (session_key(request), user["id"])).fetchone()
        if not row or "print_finished" in preferences(db, user["id"])[0]:
            raise HTTPException(409, "Сначала включите уведомления о печати на этом устройстве.")
        if row["tested"] > now - 60:
            raise HTTPException(429, "Повторить проверку можно через минуту.")
        db.execute("UPDATE print_push_devices SET tested=? WHERE id=?", (now, row["id"]))
    # У теста нет номера партии. Внешний запрос выполняется без блокировки склада.
    try:
        result = deliver(row, test=True)
    except Exception:
        result = 0
    if result in (404, 410):
        with db:
            db.execute("DELETE FROM print_push_devices WHERE id=?", (row["id"],))
        raise HTTPException(409, "Подписка устарела. Включите уведомления заново.")
    if not 200 <= result < 300:
        raise HTTPException(502, "Не удалось отправить уведомление. Проверьте доступ сервера к службе Web Push.")
    return {"ok": True}
