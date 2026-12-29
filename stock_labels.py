"""Постоянные адреса этикеток. Карточки доступны по правам, самостоятельная выдача — по коду ТЭЧ или 3D."""
import re
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import HTTPException

from stock_config import TECH, UNIT


def migrate_labels(cursor):
    cursor.execute("""CREATE TABLE IF NOT EXISTS stock_labels (
        store TEXT NOT NULL, name TEXT NOT NULL, category TEXT NOT NULL, unit TEXT NOT NULL,
        token TEXT NOT NULL UNIQUE, PRIMARY KEY(store,name,category,unit))""")


def label_map(db, store):
    return {(r[0], r[1], r[2]): r[3] for r in db.execute(
        'SELECT name,category,unit,token FROM stock_labels WHERE store=?', (store.code,))}


def forget_label(db, store, identity):
    db.execute('DELETE FROM stock_labels WHERE store=? AND name=? AND category=? AND unit=?',
               (store.code, *identity))


def bind_label(db, store, identity, token):
    db.execute('INSERT INTO stock_labels(store,name,category,unit,token) VALUES(?,?,?,?,?)',
               (store.code, *identity, token))


def resolve_label(db, store, token):
    if not valid(token):
        return None
    row = db.execute('SELECT name,category,unit FROM stock_labels WHERE store=? AND token=?',
                     (store.code, token)).fetchone()
    return tuple(row) if row else None


def valid(token):
    return re.fullmatch('[a-f0-9]{32}', token or '') is not None


def login_for_label(path, token):
    if valid(token):
        for store in (UNIT, TECH):
            if path == store.path:
                return f'/login?scan={store.code}.{token}'
    return '/login'


def scan_destination(value):
    # Не принимаем от клиента произвольный URL для возврата после входа.
    code, _, token = value.partition('.')
    if valid(token):
        for store in (UNIT, TECH):
            if code == store.code:
                return store, store.path + '?label=' + token
    return None, None


def public_origin(request):
    # В браузере Origin содержит внешний адрес HTTPS даже за обратным прокси.
    origin = request.headers.get('origin') or str(request.base_url).rstrip('/')
    try:
        address = urlsplit(origin)
        if (address.scheme not in ('http', 'https') or not address.hostname or address.username is not None
                or address.path or address.query or address.fragment or len(origin) > 280
                or not origin.isascii() or not origin.isprintable() or ' ' in origin or '\\' in origin):
            raise ValueError
        _ = address.port
    except ValueError as exc:
        raise HTTPException(422, 'Откройте сайт напрямую и попробуйте ещё раз.') from exc
    return origin


def issue_label(db, store, identity, request):
    row = db.execute('SELECT token FROM stock_labels WHERE store=? AND name=? AND category=? AND unit=?',
                     (store.code, *identity)).fetchone()
    token = row[0] if row else uuid4().hex
    url = public_origin(request) + store.path + '?label=' + token
    if not row:
        bind_label(db, store, identity, token)
    return url


def qr_encoder():
    # Та же библиотека, что в экспорте PDF. Без сетевых запросов и временных файлов.
    try:
        from reportlab.graphics.barcode import qrencoder
    except ImportError as exc:
        raise HTTPException(503, 'Для печати QR-кода установите ReportLab из requirements-documents.txt.') from exc
    return qrencoder


def qr_matrix(url, qrencoder):
    qr = qrencoder.QRCode(None, qrencoder.QRErrorCorrectLevel.M)
    qr.addData(url)
    qr.make()
    size = qr.getModuleCount()
    return [''.join('1' if qr.isDark(y, x) else '0' for x in range(size)) for y in range(size)]
