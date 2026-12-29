"""Web Push при завершении печати. Сеть и повторные попытки отделены от записи телеметрии."""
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


def deliver(row, *, test=False):
    from pywebpush import WebPushException, webpush
    if not valid_endpoint(row["endpoint"]):
        return 410
    payload = {"test": True} if test else {"job": row["job_id"], "printer": row["printer"]}
    ttl = 120 if test else max(1, min(3600, row["created"] + LIFETIME - int(time.time())))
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
                    r.processed_at,e.created FROM print_push_queue q
                JOIN print_push_devices d ON d.id=q.device_id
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
        if (row["processed_at"] is not None or now - row["created"] > LIFETIME or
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
