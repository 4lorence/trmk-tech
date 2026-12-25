"""Управление настройками принтеров."""
import ipaddress
import re
import sqlite3
from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket
from pydantic import BaseModel
from database import get_db
from security import require_perm, record_change

router = APIRouter(prefix="/api/printers")


class PrinterInput(BaseModel):
    name: str
    model: str = "H2S"
    host: str
    serial: str
    enabled: bool = True
    access_code: str = ""
    camera_preview: bool = False


def values(data):
    name, model, serial = data.name.strip(), data.model.strip(), data.serial.strip().upper()
    try:
        addr = ipaddress.IPv4Address(data.host.strip())
        if not any(addr in ipaddress.IPv4Network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
            raise ValueError()
    except ValueError:
        raise HTTPException(422, "Укажите локальный IPv4-адрес")
    if not 1 <= len(name) <= 100 or not 1 <= len(model) <= 60 or not re.fullmatch(r"[A-Z0-9-]{1,64}", serial):
        raise HTTPException(422, "Проверьте название, модель и серийный номер")
    return name, model, str(addr), serial, int(data.enabled)


def encrypted_code(data):
    code = data.access_code.strip()
    if not code:
        return ""
    if not re.fullmatch(r"[A-Za-z0-9]{8}", code):
        raise HTTPException(422, "Access Code должен содержать 8 букв или цифр")
    from printer_secrets import encrypt
    try:
        return encrypt(code)
    except (ImportError, OSError, ValueError):
        raise HTTPException(503, "Хранилище кодов доступа недоступно")


def manage(request, db):
    require_perm(request, db, "menu.printers")
    require_perm(request, db, "printers.manage")


@router.get("")
def list_printers(request: Request, db: sqlite3.Connection = Depends(get_db)):
    require_perm(request, db, "menu.printers")
    return [dict(row) for row in db.execute("SELECT id,name,model,host,serial,enabled,camera_preview,created_at,access_cipher != '' AS has_access_code FROM farm_printers ORDER BY name COLLATE NOCASE,id")]


@router.get("/status")
def printer_status(request: Request, db: sqlite3.Connection = Depends(get_db)):
    require_perm(request, db, "menu.printers")
    from printer_service import snapshot
    import time
    result = {}
    for row in db.execute("SELECT id,enabled,access_cipher != '' AS configured FROM farm_printers"):
        state = snapshot(row["id"])
        status = state.get("status", "connecting")
        if not row["enabled"]:
            status = "disabled"
        elif not row["configured"]:
            status = "not_configured"
        elif status == "connected" and (not state.get("last_seen") or state["last_seen"] < state.get("connected_at", 0) or time.time() - state["last_seen"] > 90):
            status = "waiting"
        if status != "connected":
            state = {k: v for k, v in state.items() if k == "last_seen"}
        result[row["id"]] = {**state, "status": status}
    return result


@router.get("/usage")
def printer_usage(request: Request, days: int = 7, printer_id: int = 0,
                  db: sqlite3.Connection = Depends(get_db)):
    require_perm(request, db, "menu.printers")
    import time
    if not 1 <= days <= 365 or printer_id < 0:
        raise HTTPException(422, "Некорректный период")
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='farm_printer_usage'").fetchone():
        return {"items": []}
    cutoff = int((time.time()-days*86400)//3600)*3600
    return {"items": [dict(row) for row in db.execute("""
        SELECT u.printer_id, COALESCE(p.name,'Принтер #' || u.printer_id) AS printer_name,
               u.state, SUM(u.seconds) AS seconds
        FROM farm_printer_usage u LEFT JOIN farm_printers p ON p.id=u.printer_id
        WHERE u.hour>=? AND (?=0 OR u.printer_id=?)
        GROUP BY u.printer_id,p.name,u.state ORDER BY p.name,u.state
    """,(cutoff,printer_id,printer_id))], "activity": [dict(row) for row in db.execute("""
        SELECT (hour / 86400) * 86400 AS day, SUM(seconds) AS seconds
        FROM farm_printer_usage WHERE hour>=? AND (?=0 OR printer_id=?) AND state='printing'
        GROUP BY day ORDER BY day
    """,(cutoff,printer_id,printer_id))]}


@router.get("/history")
def print_history(request: Request, days: int = 7, limit: int = 100, offset: int = 0, printer_id: int = 0, q: str = "", status: str = "", sort: str = "newest",
                  db: sqlite3.Connection = Depends(get_db)):
    require_perm(request, db, "menu.printers")
    import time
    if not 1 <= days <= 365 or not 1 <= limit <= 500 or offset < 0 or printer_id < 0:
        raise HTTPException(422, "Некорректный период или размер страницы")
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='farm_print_history'").fetchone():
        return {"items": [], "total": 0, "summary": {}}
    cutoff = time.time() - days * 86400
    filters = " AND (?=\'\' OR status=?) AND (?=\'\' OR instr(lower(COALESCE(task_name,\'\') || \' \' || COALESCE(filename,\'\')),lower(?))>0)"
    params = (cutoff,printer_id,printer_id,status,status,q,q)
    order = {"newest":"h.first_seen DESC,h.id DESC","oldest":"h.first_seen ASC,h.id ASC","progress":"h.progress DESC,h.id DESC","duration":"(COALESCE(h.ended_at,h.last_seen)-h.first_seen) DESC,h.id DESC"}.get(sort,"h.first_seen DESC,h.id DESC")
    summary = {row["status"]: row["n"] for row in db.execute(
        "SELECT status,COUNT(*) AS n FROM farm_print_history WHERE last_seen>=? AND (?=0 OR printer_id=?)" + filters + " GROUP BY status", params)}
    items = [dict(row) for row in db.execute("""
        SELECT h.id,h.printer_id,COALESCE(p.name,'Принтер #' || h.printer_id) AS printer_name,
               h.filename,h.task_name,h.first_seen,h.last_seen,h.ended_at,h.status,h.progress
        FROM farm_print_history h LEFT JOIN farm_printers p ON p.id=h.printer_id
        WHERE h.last_seen>=? AND (?=0 OR h.printer_id=?) """ + filters + " ORDER BY " + order + " LIMIT ? OFFSET ?", (*params,limit,offset))]
    metrics = dict(db.execute("""
        SELECT COALESCE(SUM(MAX(0, last_seen-MAX(first_seen,?))),0) AS observed_seconds,
               COUNT(CASE WHEN ended_at IS NOT NULL THEN 1 END) AS ended_count,
               AVG(CASE WHEN ended_at IS NOT NULL THEN MAX(0,ended_at-first_seen) END) AS avg_seconds,
               MAX(CASE WHEN ended_at IS NOT NULL THEN MAX(0,ended_at-first_seen) END) AS max_seconds
        FROM farm_print_history WHERE last_seen>=? AND (?=0 OR printer_id=?)
    """ + filters, (cutoff,*params)).fetchone())
    return {"items": items, "total": sum(summary.values()), "summary": summary, "metrics": metrics}


@router.post("/discover")
def discover(request: Request, db: sqlite3.Connection = Depends(get_db)):
    manage(request, db)
    from printer_discovery import discover_printers
    rows = db.execute("SELECT host,serial FROM farm_printers").fetchall()
    hosts = {r["host"] for r in rows}
    serials = {r["serial"] for r in rows}
    try:
        return [p for p in discover_printers() if p["host"] not in hosts and p["serial"] not in serials]
    except OSError:
        raise HTTPException(503, "Не удалось выполнить поиск в локальной сети")


@router.post("")
def add_printer(data: PrinterInput, request: Request, db: sqlite3.Connection = Depends(get_db)):
    manage(request, db)
    try:
        cur = db.execute("INSERT INTO farm_printers(name,model,host,serial,enabled,access_cipher,camera_preview) VALUES(?,?,?,?,?,?,?)", (*values(data), encrypted_code(data), int(data.camera_preview)))
        record_change(db, request, "printers", "Добавление принтера", "create")
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        raise HTTPException(409, "IP-адрес или серийный номер уже зарегистрирован")
    return {"id": cur.lastrowid}


@router.put("/{printer_id}")
def edit_printer(printer_id: int, data: PrinterInput, request: Request, db: sqlite3.Connection = Depends(get_db)):
    manage(request, db)
    try:
        cur = db.execute("UPDATE farm_printers SET name=?,model=?,host=?,serial=?,enabled=?,camera_preview=? WHERE id=?", (*values(data), int(data.camera_preview), printer_id))
        if not cur.rowcount:
            raise HTTPException(404, "Принтер не найден")
        if data.access_code.strip():
            db.execute("UPDATE farm_printers SET access_cipher=? WHERE id=?", (encrypted_code(data), printer_id))
        record_change(db, request, "printers", "Изменение принтера")
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        raise HTTPException(409, "IP-адрес или серийный номер уже зарегистрирован")
    return {"id": printer_id}


@router.delete("/{printer_id}")
def delete_printer(printer_id: int, request: Request, db: sqlite3.Connection = Depends(get_db)):
    manage(request, db)
    cur = db.execute("DELETE FROM farm_printers WHERE id=?", (printer_id,))
    if not cur.rowcount:
        raise HTTPException(404, "Принтер не найден")
    record_change(db, request, "printers", "Удаление принтера", "delete")
    db.commit()
    return {"ok": True}


@router.get("/{printer_id}/camera")
def camera(printer_id: int, request: Request, db: sqlite3.Connection = Depends(get_db)):
    require_perm(request, db, "menu.printers")
    require_perm(request, db, "printers.camera")
    from fastapi.responses import Response
    from printer_camera import capture, CameraError
    row = db.execute("SELECT host,access_cipher,enabled,camera_preview FROM farm_printers WHERE id=?", (printer_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Принтер не найден")
    if not row["enabled"] or not row["access_cipher"]:
        raise HTTPException(409, "Камера не настроена")
    try:
        image = capture(row["host"], row["access_cipher"])
    except CameraError as e:
        raise HTTPException(503, str(e))
    return Response(image, media_type="image/jpeg", headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


@router.get("/{printer_id}/camera/live")
def camera_live(printer_id: int, request: Request, preview: bool = False, db: sqlite3.Connection = Depends(get_db)):
    require_perm(request, db, "menu.printers")
    require_perm(request, db, "printers.camera")
    from fastapi.responses import StreamingResponse
    from printer_camera import stream
    row = db.execute("SELECT host,access_cipher,enabled,camera_preview FROM farm_printers WHERE id=?", (printer_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Принтер не найден")
    if not row["enabled"] or not row["access_cipher"]:
        raise HTTPException(409, "Камера не настроена")
    if preview:
        raise HTTPException(409, "Миниатюра отключена")
    return StreamingResponse(stream(row["host"], row["access_cipher"], preview=preview), media_type="multipart/x-mixed-replace; boundary=frame", headers={"Cache-Control":"no-store","X-Accel-Buffering":"no","X-Content-Type-Options":"nosniff"})


@router.get("/{printer_id}/camera/video")
def camera_video(printer_id: int, request: Request, preview: bool = False, db: sqlite3.Connection = Depends(get_db)):
    """Relay fragmented MP4 from local go2rtc without transcoding."""
    import json
    from urllib.parse import quote
    from urllib.request import build_opener, ProxyHandler, HTTPRedirectHandler
    from fastapi.responses import StreamingResponse
    from starlette.background import BackgroundTask
    from printer_secrets import decrypt

    require_perm(request, db, "menu.printers")
    require_perm(request, db, "printers.camera")
    row = db.execute("SELECT host,access_cipher,enabled,camera_preview FROM farm_printers WHERE id=?", (printer_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Принтер не найден")
    if not row["enabled"] or not row["access_cipher"] or (preview and not row["camera_preview"]):
        raise HTTPException(409, "Видео отключено или не настроено")
    name = f"printer_{printer_id}"
    try:
        expected = f"rtsps://bblp:{quote(decrypt(row['access_cipher']), safe='')}@{row['host']}:322/streaming/live/1"
        with open("/run/printer-video/go2rtc.json") as f:
            config = json.load(f)
        if config.get("streams", {}).get(name) != expected:
            raise HTTPException(503, "Требуется обновить конфигурацию видеосервера")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(503, "Конфигурация видеосервера недоступна")

    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    try:
        upstream = build_opener(ProxyHandler({}), NoRedirect()).open(
            f"http://127.0.0.1:1984/api/stream.mp4?src={name}", timeout=15
        )
        if upstream.headers.get_content_type() != "video/mp4":
            upstream.close()
            raise ValueError("Unexpected content type")
    except Exception:
        raise HTTPException(503, "Видеопоток недоступен")

    def chunks():
        try:
            while True:
                data = upstream.read1(65536)
                if not data:
                    break
                yield data
        finally:
            upstream.close()

    return StreamingResponse(chunks(), media_type="video/mp4",
        background=BackgroundTask(upstream.close),
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no", "X-Content-Type-Options": "nosniff"})


@router.websocket("/{printer_id}/camera/ws")
async def camera_ws(printer_id: int, websocket: WebSocket):
    """Authenticated, fixed-source MSE relay; no client-controlled upstream commands."""
    import asyncio
    import json
    import logging
    from contextlib import closing
    log = logging.getLogger("uvicorn.error")
    from urllib.parse import quote, urlsplit
    from config import DB_NAME
    from printer_secrets import decrypt

    def authorize():
        with closing(sqlite3.connect(DB_NAME)) as db:
            db.row_factory = sqlite3.Row
            require_perm(websocket, db, "menu.printers")
            require_perm(websocket, db, "printers.camera")
            row = db.execute("SELECT host,access_cipher,enabled,camera_preview FROM farm_printers WHERE id=?", (printer_id,)).fetchone()
            if not row or not row["enabled"] or not row["access_cipher"]:
                return False
            if websocket.query_params.get("preview") == "true" and not row["camera_preview"]:
                return False
            expected = f"rtsps://bblp:{quote(decrypt(row['access_cipher']), safe='')}@{row['host']}:322/streaming/live/1"
            with open("/run/printer-video/go2rtc.json") as f:
                return json.load(f).get("streams", {}).get(f"printer_{printer_id}") == expected

    origin = websocket.headers.get("origin", "")
    allowed_origin = origin == "https://trmk.tech" or (urlsplit(origin).scheme in ("http", "https") and urlsplit(origin).netloc.lower() == websocket.headers.get("host", "").lower())
    if not origin or not allowed_origin:
        log.warning("Camera WS %s: origin rejected", printer_id)
        await websocket.close(code=1008)
        return
    try:
        if not await asyncio.to_thread(authorize):
            log.warning("Camera WS %s: configuration or preview rejected", printer_id)
            await websocket.close(code=1008)
            return
        from websockets.asyncio.client import connect
    except Exception as exc:
        log.warning("Camera WS %s: authorization failed (%s)", printer_id, type(exc).__name__)
        await websocket.close(code=1008)
        return
    await websocket.accept()
    try:
        async with connect(f"ws://127.0.0.1:1984/api/ws?src=printer_{printer_id}",
                           open_timeout=10, max_size=8*1024*1024, max_queue=4) as upstream:
            await upstream.send(json.dumps({"type":"mse","value":"avc1.640033,avc1.640029,avc1.640028,avc1.42E01E"}))
            async def forward():
                async for message in upstream:
                    if isinstance(message, bytes):
                        await asyncio.wait_for(websocket.send_bytes(message), timeout=10)
                    else:
                        await websocket.send_text(message)
            async def watch():
                while True:
                    event = await websocket.receive()
                    if event["type"] == "websocket.disconnect":
                        return
            tasks = [asyncio.create_task(forward()), asyncio.create_task(watch())]
            try:
                await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            finally:
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
    except Exception as exc:
        log.warning("Camera WS %s: relay failed (%s)", printer_id, type(exc).__name__)
    finally:
        try:
            await websocket.close()
        except Exception:
            pass
