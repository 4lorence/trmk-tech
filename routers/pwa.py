"""Публичные ресурсы установки. Все данные приложения остаются за авторизацией."""
from functools import lru_cache
from io import BytesIO
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, Response
from PIL import Image, ImageDraw

router = APIRouter(include_in_schema=False)
STATIC = Path(__file__).resolve().parents[1] / 'static'
ICONS = {f'/pwa/{app}-{size}.png' for app in ('tech', 'kiosk') for size in (192, 512)}
PUBLIC = ICONS | {'/sw.js', '/static/manifest.json', '/static/kiosk.webmanifest', '/static/sw.js'}


@router.api_route('/sw.js', methods=['GET', 'HEAD'])
def worker():
    return FileResponse(STATIC / 'sw.js', media_type='application/javascript',
                        headers={'Cache-Control': 'no-cache'})


@lru_cache(maxsize=4)
def icon(app, size):
    # Рисуем с запасом по краям для круглых и квадратных значков Android.
    image = Image.new('RGB', (1024, 1024), '#102238' if app == 'tech' else '#405fde')
    pen = ImageDraw.Draw(image)
    if app == 'tech':
        for points in ([(7,9),(31,9),(28,14),(17,14),(10,27),(5,27),(12,14),(5,14)],
                       [(21,17),(27,17),(21,27),(15,27)]):
            pen.polygon([(512+(x-18)*24, 512+(y-18)*24) for x,y in points], '#42e5c4')
    else:
        pen.polygon([(512,154),(820,324),(512,494),(204,324)], '#72f5da')
        pen.polygon([(202,370),(490,530),(490,870),(202,710)], '#ffffff')
        pen.polygon([(534,530),(822,370),(822,710),(534,870)], '#c1d9ff')
    buf = BytesIO()
    image.resize((size, size), getattr(Image, 'Resampling', Image).LANCZOS).save(buf, 'PNG')
    return buf.getvalue()


@router.api_route('/pwa/{app}-{size}.png', methods=['GET', 'HEAD'])
def png(app: str, size: int):
    if f'/pwa/{app}-{size}.png' not in ICONS:
        raise HTTPException(404)
    return Response(icon(app, size), media_type='image/png', headers={'Cache-Control': 'public, max-age=86400'})
