"""
Точка входа. Запуск: python app.py
"""
import asyncio
from contextlib import asynccontextmanager, closing
from maintenance import scheduler
import traceback
import os
import sqlite3
import logging
import logging.handlers
import time
from datetime import datetime, timedelta

from fastapi import FastAPI, Request
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

import database
from stock_labels import login_for_label, valid as valid_label
from stock_config import TECH
from security import SECTIONS, get_session_user, is_kiosk, landing_page, user_can
from fastapi.responses import RedirectResponse, JSONResponse
from config import DB_NAME
from templates.shared import CACHED_ASSETS
from routers.pwa import PUBLIC as PWA_ASSETS, router as pwa_router
from routers.auth import router as auth_router
from routers.dashboard import router as dashboard_router
from routers.search import router as search_router
from routers.pages import router as pages_router
from routers.items import router as items_router
from routers.batteries import router as batteries_router
from routers.users import router as users_router
from routers.admin import router as admin_router
from routers.warehouse import router as warehouse_router
from routers.tech_warehouse import router as tech_warehouse_router
from routers.kiosk import router as kiosk_router
from routers.scan import router as scan_router, PHONE_PATHS
from routers.documents import router as documents_router
from routers.models import router as models_router
from routers.printers import router as printers_router
from routers.tasks import router as tasks_router
from routers.info import router as info_router # <-- НОВЫЙ РОУТЕР

# ============================================================
# НАСТРОЙКА ЛОГИРОВАНИЯ
# ============================================================
os.makedirs("logs", exist_ok=True)

log_formatter = logging.Formatter('[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s', datefmt='%d.%m.%Y %H:%M:%S')

file_handler = logging.handlers.RotatingFileHandler(
    "logs/app.log", maxBytes=5*1024*1024, backupCount=3, encoding="utf-8"
)
file_handler.setFormatter(log_formatter)

console_handler = logging.StreamHandler()
console_handler.setFormatter(log_formatter)

root_logger = logging.getLogger()
root_logger.setLevel(logging.INFO)
root_logger.addHandler(file_handler)
root_logger.addHandler(console_handler)

logging.getLogger("passlib").setLevel(logging.WARNING)
logging.getLogger("multipart").setLevel(logging.WARNING)

for logger_name in ["uvicorn", "uvicorn.error", "uvicorn.access"]:
    logger = logging.getLogger(logger_name)
    logger.handlers = [file_handler, console_handler]
    logger.propagate = False

network_logger = logging.getLogger("app.network")
error_logger = logging.getLogger("app.error")

# ============================================================

@asynccontextmanager
async def lifespan(app):
    from printer_service import monitor
    from notifications import monitor_notifications
    from print_push import monitor_push, monitor_idle
    worker = asyncio.create_task(scheduler())
    printers = asyncio.create_task(monitor())
    notices = asyncio.create_task(monitor_notifications())
    push = asyncio.create_task(monitor_push())
    idle = asyncio.create_task(monitor_idle())
    try:
        yield
    finally:
        worker.cancel()
        printers.cancel()
        notices.cancel()
        push.cancel()
        idle.cancel()
        await asyncio.gather(worker, printers, notices, push, idle, return_exceptions=True)


app = FastAPI(lifespan=lifespan, title="Реестр закупок")

class NetworkLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        start_time = time.time()
        ip = request.client.host if request.client else "unknown"
        
        try:
            response = await call_next(request)
            process_time = (time.time() - start_time) * 1000
            status_code = response.status_code
            
            # Частый опрос терминалов не должен постоянно писать на SD-карту.
            poll = request.url.path == "/api/session/activity" or request.method == "GET" and (
                request.url.path in ("/api/kiosk/items", "/api/kiosk/inventory", "/api/kiosk/scan",
                                     "/api/scan/state", "/api/models/counts",
                                     "/api/printers/status", "/api/notifications")
                or (request.url.path == "/api/items" and status_code == 304)
                or request.url.path.endswith("/inventory/status"))
            if not request.url.path.startswith("/static") and not (
                poll and status_code in (200, 304) and process_time < 1000
            ):
                network_logger.info(
                    f'{ip} - "{request.method} {request.url.path}" {status_code} ({process_time:.1f}ms)'
                )
            return response
        except Exception as e:
            process_time = (time.time() - start_time) * 1000
            error_logger.error(f"Обрыв соединения или ошибка на {request.url.path} от {ip} (время {process_time:.1f}ms): {str(e)}")
            raise e

app.add_middleware(NetworkLoggingMiddleware)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    error_logger.error(f"Необработанная ошибка на {request.url.path}:\n{traceback.format_exc()}")
    return PlainTextResponse(traceback.format_exc(), status_code=500)

os.makedirs("static/uploads", exist_ok=True)
os.makedirs("static/uploads/documents", exist_ok=True)
os.makedirs("static/uploads/info", exist_ok=True)
app.include_router(pwa_router)
app.mount("/static", StaticFiles(directory="static"), name="static")

# ============================================================
# MIDDLEWARE ДЛЯ ОТСЛЕЖИВАНИЯ ПОСЕЩЕНИЙ
# ============================================================
def record_visit(user, path, ip):
    uname = user["username"] if user else "Гость"
    uid = user["id"] if user else None
    now = datetime.now()
    threshold = (now - timedelta(minutes=10)).strftime("%Y%m%d%H%M")
    with closing(sqlite3.connect(DB_NAME)) as db, db:
        exists = db.execute(
            "SELECT 1 FROM visit_log WHERE user_name=? AND path=? AND "
            "substr(created_at,7,4)||substr(created_at,4,2)||substr(created_at,1,2)||"
            "substr(created_at,12,2)||substr(created_at,15,2) >= ? LIMIT 1",
            (uname, path, threshold)
        ).fetchone()
        if not exists:
            db.execute(
                "INSERT INTO visit_log (user_id, user_name, path, ip, created_at) VALUES (?, ?, ?, ?, ?)",
                (uid, uname, path, ip, now.strftime("%d.%m.%Y %H:%M"))
            )


@app.middleware("http")
async def track_visits(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path
    if (request.method == "GET" and "text/html" in request.headers.get("accept", "")
            and not path.startswith(("/static/", "/api/", "/favicon.ico"))):
        try:
            ip = request.client.host if request.client else "unknown"
            await asyncio.to_thread(record_visit, getattr(request.state, "visit_user", None), path, ip)
        except Exception as e:
            error_logger.error(f"Ошибка при логировании посещения: {e}")

    return response

# ============================================================

# Страницы и их данные подчиняются одним и тем же разрешениям.
SECTION_PATHS = {
    "/api/dashboard/status": "menu.dashboard",
    **SECTIONS,
    "/api/items": "menu.registry",
    "/api/export/items": "menu.registry",
    "/api/warehouse": "menu.warehouse",
    "/api/export/warehouse": "menu.warehouse",
    "/api/export/tech-warehouse": "menu.tech_warehouse",
    "/api/batteries": "menu.akb",
    "/api/export/akb": "menu.akb",
    "/api/documents": "menu.documents",
    "/api/models": "menu.models",
    "/api/printers": "menu.printers",
    "/api/info": "menu.info",
    "/api/tasks": "menu.tasks",
    "/static/uploads/documents": "menu.documents",
    "/static/uploads/info": "menu.info",
    "/static/uploads/tech-stock": "menu.tech_warehouse",
    "/static/uploads": "menu.warehouse",
}


def session_user(request):
    with closing(sqlite3.connect(DB_NAME)) as db:
        db.row_factory = sqlite3.Row
        activity = (request.method == "POST" and request.url.path == "/api/session/activity"
                    and request.headers.get("content-type", "").split(";")[0] == "application/json")
        navigation = (request.method == "GET" and request.headers.get("sec-fetch-user") == "?1"
                      and request.headers.get("sec-fetch-mode") == "navigate"
                      and not request.url.path.startswith(("/api/", "/static/")))
        return get_session_user(request, db, touch=activity or navigation)


@app.middleware("http")
async def access_control(request: Request, call_next):
    path = request.url.path.rstrip("/") or "/"
    if request.method in ("GET", "HEAD") and request.url.path in PWA_ASSETS:
        return await call_next(request)
    # Только оболочка сканера и API корзины с отдельным ключом телефона.
    # Ни один обычный маршрут киоска или склада сюда не входит.
    if (request.method, request.url.path) in PHONE_PATHS:
        response = await call_next(request)
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Permissions-Policy"] = "camera=(self), microphone=()"
        return response
    resource = path.startswith(("/api/", "/static/"))
    page = request.method == "GET" and not resource
    user = None
    if request.cookies.get("session"):
        user = await asyncio.to_thread(session_user, request)
    request.state.visit_user = user

    # Напечатанные этикетки остаются рабочими. Открытие URL не меняет остатки.
    label = request.query_params.get("label")
    if (page and path in (TECH.path, "/models") and valid_label(label)
            and not is_kiosk(user) and set(request.query_params) == {"label"}):
        agent = request.headers.get("user-agent", "").lower()
        mobile = request.headers.get("sec-ch-ua-mobile") == "?1" or "mobile" in agent or "android" in agent
        if mobile or (not user and "text/html" in request.headers.get("accept", "")):
            kind = "tech" if path == TECH.path else "model"
            card = "&card=1" if user_can(user, SECTION_PATHS[path]) else ""
            return RedirectResponse(f"/scan#item={kind}.{label}{card}", status_code=303,
                                    headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})

    if path == "/logout":
        return await call_next(request)
    if not user:
        if path != "/login":
            if page:
                if path == TECH.path and request.query_params.get("category") == "3d":
                    from print_receiving import return_job
                    job = return_job(request.query_params.get("job"))
                    if job:
                        return RedirectResponse(f"/login?print_job={job}", status_code=303)
                return RedirectResponse(login_for_label(path, request.query_params.get("label")), status_code=303)
            return JSONResponse({"detail": "Требуется вход"}, status_code=401)
    else:
        kiosk_path = path == "/kiosk" or path.startswith("/api/kiosk/")
        if is_kiosk(user):
            if not kiosk_path and path != "/api/session/activity":
                if page:
                    return RedirectResponse("/kiosk", status_code=303)
                return JSONResponse({"detail": "Доступен только киоск"}, status_code=403)
            request.state.kiosk_user = user
        elif kiosk_path:
            return JSONResponse({"detail": "Требуется учётная запись киоска"}, status_code=403)
        elif path == "/" and not user_can(user, "menu.dashboard"):
            return RedirectResponse(landing_page(user), status_code=303)
        else:
            if path.startswith(("/api/documents/", "/static/uploads/documents/")) and not user_can(user, "docs.view"):
                return JSONResponse({"detail": "Нет права просмотра документов"}, status_code=403)
            required = next((perm for prefix, perm in SECTION_PATHS.items()
                             if path == prefix or path.startswith(prefix + "/")), None)
            admin_only = path in ("/admin", "/docs", "/redoc", "/openapi.json") or path.startswith("/api/admin/")
            if (admin_only and user["role"] != "admin") or (required and not user_can(user, required)):
                return JSONResponse({"detail": "Нет доступа к разделу"}, status_code=403)

    response = await call_next(request)
    if not path.startswith("/static/") or path.startswith("/static/uploads/"):
        response.headers["Cache-Control"] = "private, no-store"
    elif (request.method in ("GET", "HEAD") and response.status_code == 200
          and request.url.query == CACHED_ASSETS.get(request.url.path)):
        # После проверки доступа. Только неизменяемые версии стилей и общих скриптов.
        response.headers["Cache-Control"] = "private, max-age=86400, immutable"
    return response


@app.api_route("/api/session/activity", methods=["GET", "POST"], include_in_schema=False)
async def session_activity(request: Request):
    return request.state.activity


from routers.print_stock import router as print_stock_router
app.include_router(print_stock_router)
from routers.notifications import router as notifications_router
app.include_router(notifications_router)
app.include_router(auth_router)
app.include_router(dashboard_router)
app.include_router(search_router)
app.include_router(pages_router)
app.include_router(items_router)
app.include_router(batteries_router)
app.include_router(users_router)
app.include_router(admin_router)
app.include_router(warehouse_router)
app.include_router(tech_warehouse_router)
app.include_router(kiosk_router)
app.include_router(scan_router)
app.include_router(documents_router)
app.include_router(models_router)
app.include_router(printers_router)
app.include_router(tasks_router)
app.include_router(info_router) # <-- НОВЫЙ РОУТЕР

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        app,
        host="0.0.0.0", 
        port=8000, 
        reload=False,
        log_config=None,
        timeout_keep_alive=30
    )
