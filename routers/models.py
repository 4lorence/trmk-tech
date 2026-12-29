"""Каталог 3D-моделей. Файлы версий неизменяемы и недоступны через /static."""
from datetime import datetime
from pathlib import Path
from threading import Lock
from typing import Optional
from uuid import uuid4
from zipfile import BadZipFile

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from PIL import Image

from database import get_db
from print_receiving import add_batch, can_receive
from security import require_perm, user_can
from stock_labels import public_origin, qr_encoder, qr_matrix
from templates.models import models_page

router = APIRouter()
ROOT = Path("model_files")
# Ограничиваем пиковый расход памяти при параллельной обработке на Raspberry Pi.
RENDER_LOCK = Lock()
LIMIT = 50 * 1024 * 1024
FIELDS = "f.version,f.filename,f.size,f.format,f.author,f.created,f.dimensions,f.preview,f.changes"


def viewer(request: Request, db=Depends(get_db)):
    return require_perm(request, db, 'menu.models')


def check(user, action):
    if not user_can(user, 'models.' + action):
        raise HTTPException(403, 'Недостаточно прав')


def audit(db, user, mid, action, details):
    db.execute("""INSERT INTO audit_log(entity_type,entity_id,action,user_id,user_name,details,created_at)
                  VALUES('model',?,?,?,?,?,?)""",
               (mid, action, user['id'], user['username'], details, datetime.now().strftime('%d.%m.%Y %H:%M')))


@router.get('/models', response_class=HTMLResponse)
def library(request: Request, user=Depends(viewer), db=Depends(get_db)):
    # При возврате со сканера исходный фрагмент #model-N уже недоступен.
    if request.query_params.get("card") == "1":
        label = request.query_params.get("label")
        row = db.execute("SELECT model_id FROM model_labels WHERE token=?", (label,)).fetchone()
        if row:
            return RedirectResponse(f"/models#model-{row[0]}", status_code=303)
    return models_page(user)


@router.get('/api/models')
def catalog(archive: bool = False, user=Depends(viewer), db=Depends(get_db)):
    if archive:
        check(user, 'archive')
    return [dict(row) for row in db.execute(f"""SELECT m.*, {FIELDS} FROM print_models m
        LEFT JOIN print_files f ON m.id=f.model_id AND m.version=f.version
        WHERE m.archived=? ORDER BY m.updated DESC,m.id DESC""", (archive,))]


def get_model(db, mid, user):
    row = db.execute('SELECT * FROM print_models WHERE id=?', (mid,)).fetchone()
    if not row:
        raise HTTPException(404, 'Модель не найдена')
    if row['archived']:
        check(user, 'archive')
    return row


@router.get('/api/models/counts')
def counts(user=Depends(viewer), db=Depends(get_db)):
    return [dict(row) for row in db.execute(
        """SELECT id,made,issued,as_set,set_size,EXISTS(SELECT 1 FROM print_files f
           WHERE f.model_id=m.id AND f.version=m.version) AS has_file
           FROM print_models m WHERE archived=0 AND made>0""")]


def visible_sheets(db, token):
    from model_preview import plate_numbers
    numbers = plate_numbers(ROOT / token) or (0,)
    labels = {row['sheet']: row['label'] if not row['removed'] else None
              for row in db.execute('SELECT * FROM print_sheet_state WHERE token=?', (token,))}
    return {n: labels.get(n, '') for n in numbers if labels.get(n, '') is not None}


def project_file(db, mid, version, plate):
    if plate:
        return db.execute("SELECT *, '3MF' AS format FROM print_plates WHERE model_id=? AND version=? AND id=?",
                          (mid, version, plate)).fetchone()
    return db.execute('SELECT * FROM print_files WHERE model_id=? AND version=?', (mid, version)).fetchone()


@router.post('/api/models/{mid}/{version}/sheet')
def change_sheet(mid: int, version: int, plate: int = Form(..., ge=0), sheet: int = Form(..., ge=0),
                 revision: int = Form(...), action: str = Form(...), label: str = Form('', max_length=100),
                 confirmed: bool = Form(False), user=Depends(viewer), db=Depends(get_db)):
    check(user, 'edit')
    label = label.strip()
    if action not in ('rename', 'delete'):
        raise HTTPException(422, 'Неизвестное действие')
    if action == 'delete' and not confirmed:
        raise HTTPException(422, 'Подтвердите удаление стола')
    if action == 'rename' and (not label or not label.isprintable()):
        raise HTTPException(422, 'Введите название стола до 100 символов')
    with db:
        db.execute('BEGIN IMMEDIATE')
        model = get_model(db, mid, user)
        if model['archived'] or revision != model['revision']:
            raise HTTPException(409, 'Карточка изменилась. Откройте её заново.')
        row = project_file(db, mid, version, plate)
        if not row or row['format'] != '3MF':
            raise HTTPException(404, 'Проект не найден')
        sheets = visible_sheets(db, row['token'])
        if sheet not in sheets:
            raise HTTPException(404, 'Стол не найден')
        old = sheets[sheet]
        removed = action == 'delete'
        db.execute("""INSERT INTO print_sheet_state(token,sheet,label,removed) VALUES(?,?,?,?)
                      ON CONFLICT(token,sheet) DO UPDATE SET label=excluded.label,removed=excluded.removed""",
                   (row['token'], sheet, old if removed else label, removed))
        db.execute('UPDATE print_models SET revision=revision+1,updated=? WHERE id=?',
                   (datetime.now().isoformat(timespec='seconds'), mid))
        source = f"{model['title']} · v{version} · {row['filename']} · проект {plate} · стол {sheet or 1}"
        audit(db, user, mid, 'delete' if removed else 'update',
              source + (f' · Удалён {old}' if removed else f' · {old or row["filename"]} → {label}'))
    return {'revision': revision + 1}


@router.get('/api/models/{mid}')
def detail(mid: int, user=Depends(viewer), db=Depends(get_db)):
    model = get_model(db, mid, user)
    files = db.execute(f'SELECT {FIELDS} FROM print_files f WHERE model_id=? ORDER BY version DESC', (mid,))
    versions = {row['version']: dict(row, plates=[]) for row in files}
    for row in db.execute("SELECT version,token FROM print_files WHERE model_id=? AND format='3MF'", (mid,)):
        labels = visible_sheets(db, row['token'])
        versions[row['version']].update(sheets=list(labels), labels=labels)
    for row in db.execute("SELECT * FROM print_plates WHERE model_id=? ORDER BY version,id", (mid,)):
        if row['version'] not in versions:
            continue
        plate = dict(row)
        labels = visible_sheets(db, plate.pop('token'))
        if not labels:
            continue
        plate.update(sheets=list(labels), labels=labels)
        versions[row['version']]['plates'].append(plate)
    return dict(model, files=list(versions.values()))


@router.get('/api/models/{mid}/history')
def history(mid: int, page: int = Query(1, ge=1, le=1000000), user=Depends(viewer), db=Depends(get_db)):
    get_model(db, mid, user)
    # У выдач хранится местное время с точностью до минуты. Размер комплекта
    # берём из выдачи, независимо от действующего сегодня способа выдачи.
    rows = db.execute("""SELECT b.id, 'made' AS kind, b.qty, b.unit, 1 AS set_size,
                strftime('%Y-%m-%d %H:%M',b.created,'unixepoch','localtime') AS stamp,
                CASE WHEN ? THEN r.printer END AS printer, NULL AS recipient, b.job_id IS NOT NULL AS farm
            FROM print_batches b LEFT JOIN print_receipts r ON r.job_id=b.job_id WHERE b.model_id=?
            UNION ALL
            SELECT id, 'issued', qty, unit, set_size,
                substr(issued_at,7,4)||'-'||substr(issued_at,4,2)||'-'||substr(issued_at,1,2)||' '||
                substr(issued_at,12,5), NULL, CASE WHEN ? THEN recipient END, 0
            FROM print_issues WHERE model_id=?
            ORDER BY stamp DESC, kind, id DESC LIMIT 51 OFFSET ?""",
            (can_receive(user), mid, user.get('role') == 'admin', mid, (page-1)*50)).fetchall()
    return dict(items=[dict(r) for r in rows[:50]], more=len(rows)>50)


@router.get('/api/models/{mid}/{version}/{kind}')
def content(mid: int, version: int, kind: str, plate: int = 0, sheet: int = 0, user=Depends(viewer), db=Depends(get_db)):
    model = get_model(db, mid, user)
    row = project_file(db, mid, version, plate)
    if row and (plate or sheet):
        sheets = visible_sheets(db, row['token']) if row['format'] == '3MF' else {}
        if not sheets or (sheet and sheet not in sheets):
            raise HTTPException(404, 'Стол недоступен')
    if not row or kind not in ('preview', 'mesh', 'download'):
        raise HTTPException(404, 'Версия не найдена')
    path = ROOT / row['token']
    if kind == 'preview' and sheet:
        if row['format'] == '3MF':
            from model_preview import plate_png
            try:
                with RENDER_LOCK:
                    png = plate_png(path, sheet)
                if png:
                    return Response(png, media_type='image/png', headers={'Cache-Control':'private, no-store'})
            except (ValueError, BadZipFile, OSError, RuntimeError, Image.DecompressionBombError):
                pass
        raise HTTPException(404, 'Миниатюра стола недоступна')
    if kind == 'preview':
        path = path.with_suffix('.png')
    else:
        check(user, 'download')
    if not path.is_file():
        raise HTTPException(404, 'Файл недоступен')
    if kind == 'preview':
        return FileResponse(path, media_type='image/png')
    if kind == 'mesh':
        if row['format'] not in ('STL', 'OBJ'):
            raise HTTPException(404, 'Нет 3D-просмотра')
        with RENDER_LOCK:
            from model_preview import geometry
            triangles, _ = geometry(path, row['format'])
        response = Response(triangles.astype('<f4', copy=False).tobytes(), media_type='application/octet-stream')
    else:
        response = FileResponse(path, filename=row['filename'], media_type='application/octet-stream',
                                headers={'X-Content-Type-Options': 'nosniff'})
    with db:
        audit(db, user, mid, 'view' if kind == 'mesh' else 'download', f"{model['title']} · v{version}" + (f" · {row['filename']}" if plate else ""))
    return response


def store(upload, path):
    name = Path(upload.filename.replace('\\', '/')).name
    fmt = Path(name).suffix[1:].upper()
    if fmt not in ('STL', 'OBJ', '3MF', 'STEP', 'STP') or len(name.encode()) > 240 or not name.isprintable():
        raise HTTPException(422, 'Проверьте имя и формат файла')
    ROOT.mkdir(exist_ok=True, mode=0o700)
    size = 0
    with path.open('xb') as out:
        while chunk := upload.file.read(1024 * 1024):
            size += len(chunk)
            if size > LIMIT:
                raise HTTPException(413, 'Максимальный размер файла — 50 МБ')
            out.write(chunk)
    try:
        with RENDER_LOCK:
            from model_preview import prepare
            dimensions, png = prepare(path, fmt)
    except (ValueError, OverflowError, BadZipFile, OSError, RuntimeError, Image.DecompressionBombError):
        raise HTTPException(422, 'Неверный формат, повреждённый файл или более 1 млн треугольников')
    if png:
        path.with_suffix('.png').write_bytes(png)
    return name, size, fmt, dimensions, bool(png)


@router.post('/api/models')
def save(title: str = Form(..., max_length=140), category: str = Form('', max_length=60),
         material: str = Form('', max_length=60), tags: str = Form('', max_length=200),
         notes: str = Form('', max_length=4000), changes: str = Form('', max_length=400),
         set_size: Optional[int] = Form(None, ge=1, le=1000000),
         as_set: Optional[int] = Form(None, ge=0, le=1),
         mid: int = Form(0), revision: int = Form(0), upload: Optional[UploadFile] = File(None),
         plates: Optional[list[UploadFile]] = File(None),
         user=Depends(viewer), db=Depends(get_db)):
    check(user, 'edit' if mid else 'create')
    title = title.strip()
    if not title or (not mid and not upload):
        raise HTTPException(422, 'Укажите название и выберите файл')
    if mid:
        get_model(db, mid, user)
    plates = plates or []
    if len(plates) > 16 or any(Path(f.filename).suffix.lower() != '.3mf' for f in plates):
        raise HTTPException(422, 'Выберите до 16 файлов 3MF за одно сохранение')
    path = ROOT / uuid4().hex
    paths, attachments = [path], []
    try:
        if upload:
            name, size, fmt, dimensions, preview = store(upload, path)
        for item in plates:
            target = ROOT / uuid4().hex
            paths.append(target)
            filename, length, _, _, cover = store(item, target)
            attachments.append((filename, target.name, length, cover))
        now = datetime.now().isoformat(timespec='seconds')
        values = (title, category.strip() or 'Без категории', material.strip(), tags.strip(), notes.strip(), now)
        with db:
            if mid:
                changed = db.execute("""UPDATE print_models SET title=?,category=?,material=?,tags=?,notes=?,
                    updated=?,revision=revision+1,version=CASE WHEN ? THEN
                    COALESCE((SELECT MAX(version) FROM print_files WHERE model_id=print_models.id),0)+1
                    ELSE version END WHERE id=? AND revision=? AND archived=0""",
                    (*values, bool(upload), mid, revision))
                if not changed.rowcount:
                    raise HTTPException(409, 'Карточка изменилась. Откройте её заново перед сохранением')
                action = 'update'
            else:
                mid = db.execute("""INSERT INTO print_models(title,category,material,tags,notes,updated)
                                    VALUES(?,?,?,?,?,?)""", values).lastrowid
                action = 'create'
            model = get_model(db, mid, user)
            mode = model['as_set'] if as_set is None else as_set
            parts = (set_size or model['set_size']) if mode else 1
            if (mode, parts) != (model['as_set'], model['set_size']):
                if mode and parts < 2:
                    raise HTTPException(422, 'Укажите минимум две одинаковые детали в комплекте.')
                before = f"по {model['set_size']} шт." if model['as_set'] else "поштучно"
                after = f"по {parts} шт." if mode else "поштучно"
                db.execute("UPDATE print_models SET as_set=?,set_size=? WHERE id=?", (mode, parts, mid))
                audit(db, user, mid, action, f"{title} · Выдача в киоске: {before} → {after}")
            version = model['version']
            if attachments and not upload and not project_file(db, mid, version, 0):
                raise HTTPException(422, 'Сначала выберите основной файл модели.')
            if upload:
                db.execute("""INSERT INTO print_files(model_id,version,filename,token,size,format,author,
                    created,dimensions,preview,changes) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                    (mid, version, name, path.name, size, fmt, user['username'], now,
                     dimensions, preview, changes.strip()))
            for filename, token, length, cover in attachments:
                db.execute("""INSERT INTO print_plates(model_id,version,filename,token,size,author,created,preview)
                              VALUES(?,?,?,?,?,?,?,?)""",
                           (mid, version, filename, token, length, user['username'], now, cover))
                audit(db, user, mid, action, f'{title} · v{version} · Стол 3MF · {filename}')
            audit(db, user, mid, action, f'{title} · ' + (f'v{version} · ' if version else '') + (name if upload else 'Карточка'))
    except Exception:
        for target in paths:
            target.unlink(missing_ok=True)
            target.with_suffix('.png').unlink(missing_ok=True)
        raise
    return {'id': mid, 'version': version}


@router.post('/api/models/{mid}/archive')
def archive(mid: int, archived: bool = Form(...), revision: int = Form(...),
            user=Depends(viewer), db=Depends(get_db)):
    check(user, 'archive')
    with db:
        row = get_model(db, mid, user)
        result = db.execute('UPDATE print_models SET archived=?,revision=revision+1 WHERE id=? AND revision=?',
                            (archived, mid, revision))
        if not result.rowcount:
            raise HTTPException(409, 'Обновите карточку и повторите действие')
        audit(db, user, mid, 'delete' if archived else 'restore',
              ('В архив · ' if archived else 'Из архива · ') + row['title'])
    return {'archived': archived}


@router.post('/api/models/{mid}/label')
def model_label(mid: int, request: Request, revision: int, user=Depends(viewer), db=Depends(get_db)):
    check(user, 'edit')
    encoder = qr_encoder()
    origin = public_origin(request)
    with db:
        db.execute('BEGIN IMMEDIATE')
        model = get_model(db, mid, user)
        if model['archived'] or revision != model['revision']:
            raise HTTPException(409, 'Карточка изменилась. Откройте её заново.')
        db.execute('INSERT OR IGNORE INTO model_labels(model_id,token) VALUES(?,?)', (mid, uuid4().hex))
        token = db.execute('SELECT token FROM model_labels WHERE model_id=?', (mid,)).fetchone()[0]
        audit(db, user, mid, 'update', f"{model['title']} · QR-этикетка для киоска")
    url = f'{origin}/models?label={token}#model-{mid}'
    return dict(url=url, matrix=qr_matrix(url, encoder))


@router.post('/api/models/{mid}/produce')
def produce(mid: int, qty: int = Form(..., gt=0, le=1000000), revision: int = Form(...),
            user=Depends(viewer), db=Depends(get_db)):
    check(user, 'edit')
    with db:
        db.execute('BEGIN IMMEDIATE')
        model = get_model(db, mid, user)
        if model['archived'] or revision != model['revision']:
            raise HTTPException(409, 'Карточка изменилась. Откройте её заново и проверьте тираж.')
        add_batch(db, user, model, qty)
        return dict(db.execute('SELECT made,issued,revision FROM print_models WHERE id=?', (mid,)).fetchone())
