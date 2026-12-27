"""Private snapshots. Run from the application's working directory."""
import asyncio
import fcntl
import hashlib
import json
import logging
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import time
import zipfile
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path

from config import DB_NAME

DB = Path(DB_NAME)
LOCAL = Path("backups")
PENDING = LOCAL / "restore.json"
ROOTS = (Path("static/uploads"), Path("model_files"))
DEFAULTS = dict(daily=True, hour=3, retention=30, idle=0, disk=10, temperature=75,
                keep_kiosk=False, keep_farm=False)
NAME = re.compile(r"(daily|manual|upgrade|safety)-\d{8}-\d{6}-[a-f0-9]{8}\.zip")
LOG = logging.getLogger(__name__)


def git(*args):
    try:
        return subprocess.check_output(["git", *args], stderr=subprocess.DEVNULL,
                                       timeout=3, text=True).strip()
    except (OSError, subprocess.SubprocessError):
        return ""


VERSION = git("rev-parse", "--short=12", "HEAD") or "admin-3.0"


def settings(db):
    row = db.execute("SELECT value FROM admin_meta WHERE key='settings'").fetchone()
    return {**DEFAULTS, **(json.loads(row[0]) if row else {})}


def meta(db, key, value):
    db.execute("INSERT OR REPLACE INTO admin_meta VALUES (?,?)", (key, value))


def audit(db, actor, details, uid=0, entity="administration", action="update"):
    db.execute("""INSERT INTO audit_log(entity_type,entity_id,action,user_id,user_name,details,created_at)
                  VALUES(?,?,?,?,?,?,?)""", (entity, uid, action, actor["id"], actor["username"],
                  details, datetime.now().strftime("%d.%m.%Y %H:%M")))


SYSTEM = {"id": 0, "username": "Система"}


@contextmanager
def lock():
    LOCAL.mkdir(mode=0o700, exist_ok=True)
    with (LOCAL / ".lock").open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def destination():
    external = os.getenv("TRMK_BACKUP_DIR")
    if not external:
        return LOCAL
    folder = Path(external).resolve(strict=True)
    if not folder.is_dir() or Path.cwd() in folder.parents or folder == Path.cwd():
        raise ValueError("Укажите отдельный каталог вне сайта")
    if folder.stat().st_dev == DB.stat().st_dev:
        raise ValueError("Внешний накопитель не подключён")
    return folder


def files():
    for root in ROOTS:
        if not root.exists():
            continue
        def fail(error):
            raise error
        for parent, dirs, names in os.walk(root, onerror=fail):
            for name in dirs + names:
                path = Path(parent, name)
                if path.is_symlink():
                    raise ValueError("Ссылка в каталоге вложений")
                if name in names:
                    yield path


def digest(stream, out=None):
    checksum = hashlib.sha256()
    while chunk := stream.read(1024 * 512):
        checksum.update(chunk)
        if out:
            out.write(chunk)
    return checksum.hexdigest()


def check_db(conn):
    if conn.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("Нарушена целостность SQLite")
    if not conn.execute("SELECT 1 FROM users WHERE role='admin'").fetchone():
        raise ValueError("В копии нет администратора")


def snapshot(path):
    with closing(sqlite3.connect(DB)) as src, closing(sqlite3.connect(path)) as dst:
        src.backup(dst)
        check_db(dst)


def verify(path, stage=None):
    with zipfile.ZipFile(path) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        if (DB.name not in manifest or set(archive.namelist()) != set(manifest) | {"manifest.json"}
                or len(archive.namelist()) != len(manifest) + 1):
            raise ValueError("Состав архива повреждён")
        for name, expected in manifest.items():
            p = Path(name)
            if (p.as_posix() != name or ".." in p.parts or p.is_absolute() or "\\" in name
                    or (name != DB.name and not any(root in p.parents for root in ROOTS))):
                raise ValueError("Недопустимый путь")
            with archive.open(name) as src:
                if stage:
                    target = stage / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with target.open("xb") as dst:
                        actual = digest(src, dst)
                else:
                    actual = digest(src)
                if actual != expected:
                    raise ValueError("Контрольная сумма не совпала")
    if stage:
        with closing(sqlite3.connect(stage / DB.name)) as conn:
            check_db(conn)


def file_index():
    index = {}
    for path in files():
        st = path.stat()
        index[path] = (st.st_ino, st.st_size, st.st_mtime_ns)
    return index


def create(kind, folder):
    name = datetime.now().strftime(kind + "-%Y%m%d-%H%M%S-") + os.urandom(4).hex() + ".zip"
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        tmp = Path(tmp)
        before = file_index()
        snapshot(tmp / DB.name)
        manifest = {}
        archive = tmp / name
        with zipfile.ZipFile(archive, "x", zipfile.ZIP_DEFLATED, compresslevel=2) as z:
            for path in [tmp / DB.name, *before]:
                key = DB.name if path.parent == tmp else path.as_posix()
                with path.open("rb") as src, z.open(key, "w", force_zip64=True) as dst:
                    manifest[key] = digest(src, dst)
            if before != file_index():
                raise ValueError("Вложения изменились во время копирования. Повторите попытку.")
            z.writestr("manifest.json", json.dumps(manifest))
        verify(archive)
        archive.chmod(0o600)
        with archive.open("rb") as f:
            os.fsync(f.fileno())
        archive.replace(folder / name)
    return name


def catalog(folder):
    return sorted((p for p in folder.iterdir() if NAME.fullmatch(p.name)
                   and not p.is_symlink() and p.is_file()), key=lambda p: p.stat().st_mtime, reverse=True)


def selected(name, external):
    folder = destination() if external else LOCAL
    path = folder / name
    if not NAME.fullmatch(name) or path.is_symlink() or not path.is_file():
        raise ValueError("Копия не найдена")
    return path


def backup(kind="manual", actor=SYSTEM):
    with lock(), closing(sqlite3.connect(DB)) as db:
        cfg = settings(db)
        today = datetime.now().strftime("%Y%m%d")
        if kind == "daily" and (not cfg["daily"] or datetime.now().hour < cfg["hour"]
                or db.execute("SELECT 1 FROM admin_meta WHERE key='daily' AND value=?", (today,)).fetchone()):
            return
        try:
            folder = destination()
            name = create(kind, folder)
            if kind == "daily":
                meta(db, "daily", today)
                if not PENDING.exists():
                    daily = [p for p in catalog(folder) if p.name.startswith("daily-")]
                    for path in daily[3:]:
                        if path.stat().st_mtime < time.time() - cfg["retention"] * 86400:
                            path.unlink()
            meta(db, "error", "")
            audit(db, actor, "Создана и проверена копия " + name)
            db.commit()
            return name
        except Exception as exc:
            with db:
                meta(db, "error", str(exc))
                audit(db, actor, "Ошибка копирования · " + str(exc))
            raise


def clean_row_trash():
    from document_tools import purge_expired_rows
    with closing(sqlite3.connect(DB)) as db, db:
        purge_expired_rows(db)


async def scheduler():
    while True:
        try:
            await asyncio.to_thread(backup, "daily")
        except Exception:
            LOG.exception("Ошибка резервного копирования")
        try:
            await asyncio.to_thread(clean_row_trash)
        except Exception:
            LOG.exception("Не удалось очистить корзину строк")
        await asyncio.sleep(900)


def schedule(name, external, actor):
    with lock():
        if PENDING.exists():
            raise ValueError("Восстановление уже запланировано")
        path = selected(name, external)
        verify(path)
        with path.open("rb") as f:
            job = dict(name=name, external=external, sha=digest(f), actor=actor["username"])
        temp = PENDING.with_suffix(".tmp")
        temp.write_text(json.dumps(job))
        temp.replace(PENDING)


def restore():
    job = json.loads(PENDING.read_text())
    path = selected(job["name"], job["external"])
    with path.open("rb") as f:
        if digest(f) != job["sha"]:
            raise ValueError("Архив изменился после подтверждения")
    with tempfile.TemporaryDirectory(dir=DB.parent) as tmp:
        stage = Path(tmp)
        verify(path, stage)
        safety = create("safety", LOCAL)
        with closing(sqlite3.connect(stage / DB.name)) as src, closing(sqlite3.connect(DB)) as dst:
            with src:
                if src.execute("SELECT 1 FROM sqlite_master WHERE name='admin_sessions'").fetchone():
                    src.execute("DELETE FROM admin_sessions")
                audit(src, SYSTEM, f"Восстановлено {path.name} · {job['actor']} · страховочная копия {safety}")
            changed = []
            try:
                for root in ROOTS:
                    for item in (stage / root).rglob("*"):
                        if not item.is_file():
                            continue
                        target = item.relative_to(stage)
                        if target.resolve() != Path.cwd() / target:
                            raise ValueError("Недопустимая ссылка")
                        target.parent.mkdir(parents=True, exist_ok=True)
                        old = stage / "old" / target
                        if target.exists():
                            old.parent.mkdir(parents=True, exist_ok=True)
                            os.link(target, old)
                        item.replace(target)
                        changed.append((target, old))
                src.backup(dst)
            except Exception:
                for target, old in reversed(changed):
                    if old.exists():
                        old.replace(target)
                    else:
                        target.unlink()
                raise
        PENDING.unlink()
    return safety


def prepare():
    """Called before schema initialization, with the service stopped."""
    with lock():
        if PENDING.exists():
            restore()
        if not DB.exists() or not DB.stat().st_size:
            return
        with closing(sqlite3.connect(DB)) as db:
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "users" not in tables:
                return
            if "admin_meta" in tables and db.execute(
                    "SELECT 1 FROM admin_meta WHERE key='version' AND value=?", (VERSION,)).fetchone():
                return
        create("upgrade", LOCAL)


if __name__ == "__main__":
    if not DB.is_file():
        raise SystemExit("Запустите из каталога с базой сайта")
    with lock():
        print(create("manual", destination()))
