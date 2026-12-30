"""Страница реестра закупок."""
import sqlite3
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse

from database import get_db
from security import get_session_user, user_can, staff_options
from templates.shared import DRAWER_CSS, DRAWER_JS, THEME_INIT_SCRIPT, THEME_JS, build_drawer, inject_pwa
from templates.index import MAIN_HTML
from utils import _esc

router = APIRouter()

@router.get("/registry", response_class=HTMLResponse)
def index_page(request: Request, db: sqlite3.Connection = Depends(get_db)):
    user = get_session_user(request, db)
    can_delete_items = user_can(user, "items.delete")
    can_edit_items = user_can(user, "items.edit")

    names = staff_options(db, "registry")
    if names:
        options = '<option value="" disabled selected>— Кто заказывает? —</option>'
        for name, uid in names.items():
            options += f'<option value="{_esc(name)}" data-uid="{uid}">{_esc(name)}</option>'
    else:
        options = '<option value="" disabled selected>— Нет пользователей. Добавьте в админке —</option>'

    admin_th = '<th style="text-align:right;width:100px">Действия</th>' if (can_delete_items or can_edit_items) else ""

    html = (
        MAIN_HTML
        .replace("__THEME_INIT__", THEME_INIT_SCRIPT)
        .replace("__THEME_JS__", THEME_JS)
        .replace("__DRAWER_CSS__", DRAWER_CSS)
        .replace("__DRAWER_HTML__", build_drawer(user, "registry"))
        .replace("__DRAWER_JS__", DRAWER_JS)
        .replace("__REGISTRY_USER__", str(user["id"]) if user else "guest")
        .replace("__USER_OPTIONS__", options)
        .replace("__ADMIN_TH__", admin_th)
        .replace("__CAN_DELETE_ITEMS__", "true" if can_delete_items else "false")
        .replace("__CAN_EDIT_ITEMS__", "true" if can_edit_items else "false")
    )
    return HTMLResponse(content=inject_pwa(html), headers={"Cache-Control": "no-store"})


@router.get("/printers", response_class=HTMLResponse)
def printers_page(request: Request, db: sqlite3.Connection = Depends(get_db)):
    from security import require_perm
    from templates.printers import render_printers
    from print_receiving import can_receive, receipt_marker
    user = require_perm(request, db, "menu.printers")
    queue = receipt_marker(db) if can_receive(user) else None
    return HTMLResponse(render_printers(user, queue), headers={"Cache-Control": "no-store"})
