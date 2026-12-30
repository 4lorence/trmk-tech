"""Web Push при завершении печати и простое. Сеть и повторные попытки отделены от записи телеметрии."""
import asyncio
import base64
import json
import logging
import os
import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit

from config import DB_NAME
from notifications import preferences
from print_receiving import can_receive
from printer_idle import FIRST, FRESH, due_printers
from security import session_user_by_key

LOG = logging.getLogger(__name__)
KEY_FILE = Path(".print-push.pem")
LIFETIME = 6 * 3600


def signing_key():
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    if not KEY_FILE.exists():
        key = ec.generate_private_key(ec.SECP256R1())
        # Атомарная публикация готового ключа с правами 0600, включая запуск нескольких worker.
        with NamedTemporaryFile(dir=KEY_FILE.parent, prefix=".print-push.") as f:
            f.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                      serialization.NoEncryption()))
            f.flush()
            try:
                os.link(f.name, KEY_FILE)
            except FileExistsError:
                pass
    return serialization.load_pem_private_key(KEY_FILE.read_bytes(), password=None)


def public_key():
    try:
        from pywebpush import webpush  # предварительная проверка необязательного пакета
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
        raw = signing_key().public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
        return base64.urlsafe_b64encode(raw).decode().rstrip("=")
    except (ImportError, OSError, ValueError):
        return None


def valid_endpoint(endpoint):
    # URL приходит от клиента. Доставляем исключительно через службы браузеров.
    if not re.fullmatch(r"https://[a-z0-9.-]+/[!-~]+", endpoint) or "\\" in endpoint or "#" in endpoint:
        return False
    host = urlsplit(endpoint).netloc
    return (host in {"fcm.googleapis.com", "web.push.apple.com"} or
            bool(re.fullmatch(r"(?:[a-z0-9-]+\.)+(?:notify\.windows\.com|push\.services\.mozilla\.com)", host)))


def valid_keys(p256dh, auth):
    try:
        from cryptography.hazmat.primitives.asymmetric import ec
        if not re.fullmatch(r"[\w-]{87}", p256dh, re.ASCII) or not re.fullmatch(r"[\w-]{22}", auth, re.ASCII):
            return False
        public = base64.urlsafe_b64decode(p256dh + "=")
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), public)
        return True
    except (ValueError, ImportError):
        return False


class _Transport:
    @staticmethod
    def post(url, **kwargs):
        import requests
        if not valid_endpoint(url):
            raise ValueError("Недопустимый адрес Web Push")
        return requests.post(url, allow_redirects=False, **kwargs)


def deliver(row, *, test=False, reminder=None):
    from pywebpush import WebPushException, webpush
    if not valid_endpoint(row["endpoint"]):
        return 410
    if reminder:
        payload, ttl = reminder, 60
    elif test:
        payload, ttl = {"test": True}, 120
    else:
        payload = {"job": row["job_id"], "printer": row["printer"]}
        ttl = max(1, min(3600, row["created"] + LIFETIME - int(time.time())))
    try:
        response = webpush(
            subscription_info={"endpoint": row["endpoint"],
                               "keys": {"auth": row["auth"], "p256dh": row["p256dh"]}},
            data=json.dumps(payload, ensure_ascii=False),
            vapid_private_key=str(KEY_FILE),
            vapid_claims={"sub": os.environ.get("TRMK_PUSH_CONTACT") or "https://trmk.tech"},
            ttl=ttl,
            timeout=7, requests_session=_Transport())
        return response.status_code
    except WebPushException as error:
        return error.response.status_code if error.response is not None else 0


def _claim(db, now):
    if not db.execute("SELECT 1 FROM print_push_queue WHERE due<=? LIMIT 1", (now,)).fetchone():
        return None
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("""SELECT q.*,d.uid,d.session,d.endpoint,d.auth,d.p256dh,r.printer,
                    r.processed_at,e.created,COALESCE(a.finished,1) AS finished FROM print_push_queue q
                JOIN print_push_devices d ON d.id=q.device_id
                LEFT JOIN farm_alert_settings a ON a.device_id=d.id
                JOIN print_receipts r ON r.job_id=q.job_id
                JOIN notification_events e ON e.id=r.event_id
                WHERE q.due<=? ORDER BY q.due,q.job_id LIMIT 1""", (now,)).fetchone()
        if not row:
            return None
        user = session_user_by_key(db, row["session"])
        if not can_receive(user) or user["id"] != row["uid"]:
            db.execute("DELETE FROM print_push_devices WHERE id=?", (row["device_id"],))
            return {}
        key = (row["job_id"], row["device_id"])
        if (not row["finished"] or row["processed_at"] is not None or now - row["created"] > LIFETIME or
                "print_finished" in preferences(db, row["uid"])[0]):
            db.execute("DELETE FROM print_push_queue WHERE job_id=? AND device_id=?", key)
            return {}
        # При аварийном завершении процесса другой worker сможет продолжить.
        db.execute("""UPDATE print_push_queue SET due=?,attempts=attempts+1
                      WHERE job_id=? AND device_id=?""", (now + 90, *key))
        return dict(row)


def dispatch():
    with closing(sqlite3.connect(DB_NAME, timeout=5)) as db:
        db.row_factory = sqlite3.Row
        for _ in range(16):
            row = _claim(db, int(time.time()))
            if row is None:
                break
            if not row:
                continue
            try:
                status = deliver(row)
            except Exception:
                # Исключение HTTP может содержать секретный адрес подписки.
                status = 0
            key = (row["job_id"], row["device_id"])
            with db:
                if status in (404, 410):
                    db.execute("DELETE FROM print_push_devices WHERE id=?", (row["device_id"],))
                elif 200 <= status < 300:
                    db.execute("DELETE FROM print_push_queue WHERE job_id=? AND device_id=?", key)
                else:
                    LOG.warning("Web Push для задания %s не доставлен, код %s", row["job_id"], status)
                    delay = min(1800, 30 * (2 ** min(6, row["attempts"])))
                    db.execute("UPDATE print_push_queue SET due=? WHERE job_id=? AND device_id=?",
                               (int(time.time()) + delay, *key))


async def monitor_push():
    while True:
        try:
            await asyncio.to_thread(dispatch)
        except sqlite3.Error:
            LOG.warning("Не удалось проверить очередь печати")
        await asyncio.sleep(6)


def _claim_idle(db, device_id):
    from printer_service import snapshot
    with db:
        db.execute("BEGIN IMMEDIATE")
        now = time.time()
        row = db.execute("""SELECT a.*,d.uid,d.session,d.endpoint,d.auth,d.p256dh
            FROM farm_alert_settings a JOIN print_push_devices d ON d.id=a.device_id
            WHERE a.device_id=?""", (device_id,)).fetchone()
        if not row:
            return
        printers = due_printers(db, row, now, snapshot)
        if not printers:
            return
        user = session_user_by_key(db, row["session"])
        if not can_receive(user) or user["id"] != row["uid"]:
            db.execute("DELETE FROM print_push_devices WHERE id=?", (device_id,))
            return
        if "print_finished" in preferences(db, row["uid"])[0]:
            return
        # Один сеанс рассылки на интервал даже при нескольких процессах. Сеть — после COMMIT.
        db.executemany("""INSERT INTO farm_alert_printers(device_id,printer_id,sent) VALUES(?,?,?)
                ON CONFLICT(device_id,printer_id) DO UPDATE SET sent=excluded.sent""",
                       [(device_id, p["id"], int(now)) for p in printers])
        # Не превышаем размер Web Push даже при длинных названиях и большой ферме.
        items = [dict(p, name=p["name"][:48]) for p in printers[:8]]
        return row, dict(idle=items, total=len(printers), device=device_id, grouped=bool(row["grouped"]))


def dispatch_idle():
    now = time.time()
    with closing(sqlite3.connect(DB_NAME, timeout=5)) as db:
        db.row_factory = sqlite3.Row
        # Обычно нет подписок или ещё рано. В таком случае не берём блокировку записи.
        devices = db.execute("""SELECT a.device_id FROM farm_alert_settings a
            WHERE a.idle=1 AND a.snooze_until<=? AND EXISTS(
              SELECT 1 FROM farm_idle_state i LEFT JOIN farm_alert_printers p
                ON p.printer_id=i.printer_id AND p.device_id=a.device_id
              WHERE i.since<=? AND i.seen>=? AND COALESCE(p.muted_until,0)<=?
                AND (p.sent IS NULL OR p.sent<i.since OR p.sent+a.minutes*60<=?))""",
                             (now, now-FIRST, now-FRESH, now, now)).fetchall()
        for device_id, in devices:
            for _ in range(16):
                claim = _claim_idle(db, device_id)
                if not claim:
                    break
                row, reminder = claim
                try:
                    status = deliver(row, reminder=reminder)
                except Exception:
                    status = 0
                if status in (404, 410):
                    with db:
                        db.execute("DELETE FROM print_push_devices WHERE id=?", (device_id,))
                    break
                if not 200 <= status < 300:
                    # Старый простой не ставим в очередь. Через интервал заново проверим состояние.
                    LOG.warning("Напоминание о простое не доставлено, код %s", status)
                    break
                if row["grouped"]:
                    break


async def monitor_idle():
    while True:
        try:
            await asyncio.to_thread(dispatch_idle)
        except sqlite3.Error:
            LOG.warning("Не удалось проверить напоминания о простое")
        await asyncio.sleep(10)
