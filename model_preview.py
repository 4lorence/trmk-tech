"""Локальная подготовка миниатюр. Никаких внешних конвертеров и ссылок из моделей."""
from array import array
from io import BytesIO
from pathlib import Path
import re
from functools import lru_cache
import struct
import zipfile

import cv2
import numpy as np
from PIL import Image

MAX_FACES = 1_000_000


def _stl(path):
    size = path.stat().st_size
    with path.open('rb') as f:
        header = f.read(84)
        if len(header) == 84:
            count = struct.unpack_from('<I', header, 80)[0]
            if size == 84 + 50 * count and 0 < count <= MAX_FACES:
                record = np.dtype([('normal', '<3f'), ('points', '<9f'), ('color', '<u2')])
                return np.fromfile(f, record, count)['points'].reshape(-1, 3, 3)
        f.seek(0)
        data = array('f')
        for line in f:
            if len(line) > 4096:
                raise ValueError
            parts = line.split()
            if parts and parts[0].lower() == b'vertex':
                if len(parts) != 4 or len(data) >= 9 * MAX_FACES:
                    raise ValueError
                data.extend(map(float, parts[1:]))
        return np.frombuffer(data, np.float32).reshape(-1, 3, 3)


def _obj(path):
    vertices, faces = array('f'), array('i')
    with path.open('rb') as f:
        for line in f:
            if len(line) > 65536:
                raise ValueError
            fields = line.partition(b'#')[0].split()
            if not fields:
                continue
            if fields[0] == b'v':
                if len(fields) < 4:
                    raise ValueError
                vertices.extend(map(float, fields[1:4]))
            elif fields[0] == b'f':
                n = len(vertices) // 3
                indices = []
                for item in fields[1:]:
                    i = int(item.split(b'/', 1)[0])
                    if not i or abs(i) > n:
                        raise ValueError
                    indices.append(i - 1 if i > 0 else n + i)
                if len(indices) < 3 or len(faces) // 3 + len(indices) - 2 > MAX_FACES:
                    raise ValueError
                for j in range(2, len(indices)):
                    faces.extend((indices[0], indices[j-1], indices[j]))
    return np.frombuffer(vertices, np.float32).reshape(-1, 3)[np.asarray(faces).reshape(-1, 3)]


def geometry(path, fmt):
    triangles = _stl(path) if fmt == 'STL' else _obj(path)
    if not triangles.size or not np.isfinite(triangles).all() or np.abs(triangles).max() > 1e9:
        raise ValueError
    points = triangles.reshape(-1, 3)
    low, high = points.min(0), points.max(0)
    span = high - low
    if np.count_nonzero(span > 1e-8) < 2:
        raise ValueError
    normalized = (triangles - (high + low) / 2) / span.max()
    return normalized, ' × '.join(f'{v:.2f}'.rstrip('0').rstrip('.') for v in span)


def _render(triangles):
    # Изометрия с вертикальной осью Z. Рисуем от дальних граней к ближним.
    basis = np.array([[.8, .6, 0], [.3, -.4, -.866], [.52, -.693, .5]], np.float32)
    points = triangles @ basis.T
    normal = np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0])
    length = np.linalg.norm(normal, axis=1)
    if not length.max():
        raise ValueError
    normal /= np.maximum(length[:, None], 1e-12)
    light = np.abs(normal @ np.array([-.35, -.55, .75], np.float32))
    colors = np.array([105, 61, 31, 255]) + (light[:, None] * [140, 158, 109, 0]).astype(int)
    xy = points[:, :, :2]
    low, high = xy.min((0, 1)), xy.max((0, 1))
    scale = min(780 / max(high[0]-low[0], .001), 416 / max(high[1]-low[1], .001))
    pixels = ((xy - (low+high)/2) * scale + (448, 240)).astype(np.int32)
    image = np.zeros((480, 896, 4), np.uint8)
    for i in np.argsort(points[:, :, 2].mean(1)):
        cv2.fillConvexPoly(image, pixels[i], colors[i].tolist())
    small = cv2.resize(image, (448, 240), interpolation=cv2.INTER_AREA)
    return cv2.imencode('.png', small)[1].tobytes()


def _plates(z):
    # Bambu Studio / OrcaSlicer. Игнорируем служебные изображения и дубли.
    result = {}
    for entry in z.infolist():
        match = re.fullmatch(r'metadata/plate_([0-9]{1,6})(_small)?[.]png', entry.filename.lower())
        if match and 0 < entry.file_size <= 4_000_000:
            number = int(match[1])
            if number and (not match[2] or number not in result):
                result[number] = entry
    return result


@lru_cache(maxsize=256)
def plate_numbers(path):
    # Файлы неизменяемы. Храним только номера, без распакованных картинок.
    try:
        with zipfile.ZipFile(path) as z:
            return tuple(sorted(_plates(z)))
    except (OSError, zipfile.BadZipFile):
        return ()


def _png(z, entry, bounds):
    if not entry or entry.file_size > 4_000_000:
        return None
    with Image.open(BytesIO(z.read(entry)), formats=['PNG']) as img:
        if img.width * img.height > 4_000_000:
            return None
        img.thumbnail(bounds)
        out = BytesIO()
        img.convert('RGBA').save(out, 'PNG')
        return out.getvalue()


def plate_png(path, number):
    with zipfile.ZipFile(path) as z:
        return _png(z, _plates(z).get(number), (1024, 1024))


def _project(path):
    # Не извлекаем архив на диск и не читаем содержимое XML.
    with zipfile.ZipFile(path) as z:
        names = {entry.filename.lower(): entry for entry in z.infolist()}
        if '[content_types].xml' not in names or not any(k.endswith('.model') for k in names):
            raise ValueError
        plates = _plates(z)
        for entry in (names.get('metadata/thumbnail.png'), plates[min(plates)] if plates else None,
                      names.get('thumbnails/thumbnail.png')):
            png = _png(z, entry, (448, 240))
            if png:
                return png


def prepare(path: Path, fmt: str):
    if fmt in ('STL', 'OBJ'):
        triangles, dimensions = geometry(path, fmt)
        return dimensions, _render(triangles)
    if fmt == '3MF':
        return '', _project(path)
    with path.open('rb') as f:
        if b'ISO-10303-21;' not in f.read(1024).upper():
            raise ValueError
    return '', None
