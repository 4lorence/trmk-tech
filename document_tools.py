"""Дополнительные данные документов. Существующие файлы остаются на своих местах."""
import io
import json
import re
import threading
import time
from datetime import date, datetime
from pathlib import Path

from fastapi import HTTPException
from PIL import Image, ImageOps

ROOT = Path("static/uploads/documents")
PDF_LOCK = threading.Lock()
WARNING_DAYS = 3


def init_documents(db):
    for definition in (
        """doc_row_trash(id INTEGER PRIMARY KEY AUTOINCREMENT, row_id INTEGER NOT NULL UNIQUE,
                          section TEXT NOT NULL, data TEXT NOT NULL, created_at TEXT, updated_at TEXT,
                          deleted_at INTEGER NOT NULL, deleted_by TEXT NOT NULL)""",
        """doc_file_state(file_id INTEGER PRIMARY KEY, folder TEXT DEFAULT '',
                           trashed_at TEXT, trashed_by TEXT)""",
        """doc_versions(id INTEGER PRIMARY KEY, file_id INTEGER, filename TEXT,
                         original_name TEXT, uploaded_by TEXT, created_at TEXT)""",
        """doc_user_files(user_id INTEGER, file_id INTEGER, favorite INTEGER DEFAULT 0,
                            opened INTEGER, PRIMARY KEY(user_id,file_id))""",
        """doc_changes(id INTEGER PRIMARY KEY, row_id INTEGER, field TEXT, old TEXT,
                        new TEXT, author TEXT, changed_at TEXT)""",
    ):
        db.execute("CREATE TABLE IF NOT EXISTS " + definition)
    db.execute("CREATE INDEX IF NOT EXISTS doc_trash_expiry ON doc_row_trash(deleted_at)")
    db.execute("CREATE INDEX IF NOT EXISTS doc_history_idx ON doc_changes(row_id, field)")
    db.execute("CREATE INDEX IF NOT EXISTS doc_versions_idx ON doc_versions(file_id)")


TRASH_SECONDS = 30 * 86400


def move_to_trash(db, row, user):
    # The caller holds BEGIN IMMEDIATE and has compared the displayed values.
    trash_id = db.execute("""INSERT INTO doc_row_trash
        (row_id,section,data,created_at,updated_at,deleted_at,deleted_by)
        VALUES(?,?,?,?,?,?,?)""",
        (row["id"], row["section"], row["data"], row["created_at"], row["updated_at"],
         int(time.time()), user["username"])).lastrowid
    db.execute("DELETE FROM document_rows WHERE id=?", (row["id"],))
    return trash_id


def purge_expired_rows(db):
    cutoff = int(time.time()) - TRASH_SECONDS
    if db.execute("SELECT 1 FROM doc_row_trash WHERE deleted_at<=? LIMIT 1", (cutoff,)).fetchone():
        db.execute("DELETE FROM doc_row_trash WHERE deleted_at<=?", (cutoff,))


def stamp():
    return datetime.now().strftime("%d.%m.%Y %H:%M")


def record_changes(db, row_id, before, after, user):
    for name in before.keys() | after.keys():
        old, new = before.get(name, ""), after.get(name, "")
        if old != new:
            db.execute("""INSERT INTO doc_changes(row_id,field,old,new,author,changed_at)
                          VALUES (?,?,?,?,?,?)""",
                       (row_id, name, str(old), str(new), user["username"], stamp()))


def deadlines(data, today=None):
    today = today or date.today()
    result = {}
    for field, raw in data.items():
        if not re.search(r"\b(срок|дедлайн)\b", field, re.I):
            continue
        value = str(raw).strip()
        for fmt in ("%d.%m.%Y", "%Y-%m-%d", "%d/%m/%Y"):
            try:
                days = (datetime.strptime(value, fmt).date() - today).days
            except ValueError:
                continue
            if days <= WARNING_DAYS:
                result[field] = "late" if days < 0 else "soon"
            break
    return result


def due_counts(db, today):
    counts = {"late": 0, "soon": 0}
    for row in db.execute("SELECT data FROM document_rows"):
        try:
            flags = deadlines(json.loads(row["data"]), today).values()
        except (ValueError, AttributeError):
            continue
        for flag in counts:
            counts[flag] += int(flag in flags)
    return counts


def file_record(db, ref, trashed=False):
    row = db.execute("""SELECT f.*, s.trashed_at, COALESCE(s.folder,'') AS folder
                       FROM document_files f LEFT JOIN doc_file_state s ON f.id=s.file_id
                       WHERE f.id=?""", (ref,)).fetchone()
    if not row or bool(row["trashed_at"]) != trashed:
        raise HTTPException(404, "Файл недоступен")
    return row


def replace_version(db, ref, source):
    old = file_record(db, ref)
    fields = ("filename", "original_name", "uploaded_by", "created_at")
    db.execute("""INSERT INTO doc_versions(file_id,filename,original_name,uploaded_by,created_at)
                  VALUES(?,?,?,?,?)""", (ref, *(old[k] for k in fields)))
    db.execute("""UPDATE document_files SET filename=?,original_name=?,uploaded_by=?,created_at=?
                  WHERE id=?""", (*(source[k] for k in fields), ref))


def photo_pdf(paths):
    images = []
    try:
        for path in paths:
            with Image.open(path) as src:
                src.thumbnail((1600, 2200))
                images.append(ImageOps.exif_transpose(src).convert("RGB"))
        output = io.BytesIO()
        images[0].save(output, "PDF", save_all=True, append_images=images[1:], resolution=150)
        return output.getvalue()
    except (OSError, ValueError):
        raise HTTPException(400, "Не удалось прочитать изображение")
    finally:
        for image in images:
            image.close()


def pdf_preview(path, index, thumb):
    try:
        import pypdfium2 as pdf
    except ImportError:
        raise HTTPException(503, "Используйте встроенный просмотр PDF")
    with PDF_LOCK:
        try:
            with pdf.PdfDocument(str(path)) as doc:
                if index < 0 or index >= len(doc):
                    raise HTTPException(404, "Нет страницы")
                page = doc[index]
                scale = (360 if thumb else 1800) / max(page.get_size())
                bitmap = page.render(scale=scale)
                output = io.BytesIO()
                bitmap.to_pil().convert("RGB").save(output, "JPEG", quality=86)
                return output.getvalue(), len(doc)
        except (pdf.PdfiumError, ValueError, ZeroDivisionError, OSError):
            raise HTTPException(400, "Не удалось открыть PDF")


def workbook(columns, rows):
    from openpyxl import Workbook
    from openpyxl.utils import get_column_letter
    from openpyxl.styles import Font, PatternFill, Alignment
    book = Workbook()
    sheet = book.active
    sheet.title = "Документы"
    for idx, col in enumerate(columns, 1):
        sheet.column_dimensions[get_column_letter(idx)].width = min(55, max(16, len(col) + 4))
    for n, values in enumerate([columns] + rows, 1):
        for i, value in enumerate(values, 1):
            cell = sheet.cell(n, i, str(value))
            cell.data_type = "s"
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            if n == 1:
                cell.fill = PatternFill("solid", fgColor="334D88")
                cell.font = Font(bold=True, color="FFFFFF")
    sheet.freeze_panes = "B2"
    sheet.auto_filter.ref = sheet.dimensions
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def table_pdf(title, columns, rows):
    """Экспорт с переносом длинного текста и шапкой на каждой странице."""
    from html import escape
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, A3, landscape
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, TableStyle
        if "DocsSans" not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont("DocsSans", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"))
    except (ImportError, OSError):
        raise HTTPException(503, "Используйте печать в PDF")
    out = io.BytesIO()
    size = landscape(A3 if len(columns) > 8 else A4)
    doc = SimpleDocTemplate(out, pagesize=size, title=title, leftMargin=24, rightMargin=24,
                            topMargin=24, bottomMargin=24)
    text = ParagraphStyle("cell", fontName="DocsSans", fontSize=9, leading=12)
    header = ParagraphStyle("head", parent=text, textColor=colors.white)
    table = LongTable([[Paragraph(escape(str(v)).replace("\n", "<br/>"), text if i else header)
                        for v in values] for i, values in enumerate([columns] + rows)],
                      colWidths=[(doc.width - 12) / len(columns)] * len(columns),
                      repeatRows=1, splitInRow=1)
    table.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334D88")),
                               ("GRID", (0, 0), (-1, -1), .4, colors.lightgrey),
                               ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    doc.build([Paragraph(escape(title), ParagraphStyle("title", parent=text, fontSize=15,
                                                       leading=20, spaceAfter=12)), table])
    return out.getvalue()


def office_preview(path):
    """Только текст и значения ячеек, без запуска внешнего приложения."""
    from zipfile import ZipFile
    try:
        with ZipFile(path) as archive:
            if sum(item.file_size for item in archive.infolist()) > 32 * 1024**2:
                raise HTTPException(413, "Слишком большой документ для предпросмотра")
        if path.suffix == ".docx":
            from docx import Document
            document = Document(path)
            lines = [p.text for p in document.paragraphs[:1000]]
            for table in document.tables[:10]:
                lines.extend("\t".join(c.text for c in r.cells[:25]) for r in table.rows[:100])
        else:
            from openpyxl import load_workbook
            book = load_workbook(path, read_only=True, data_only=True, keep_links=False)
            try:
                lines = []
                for sheet in book.worksheets[:5]:
                    lines.append(sheet.title)
                    for row in sheet.iter_rows(max_row=100, max_col=25, values_only=True):
                        if any(v is not None for v in row):
                            lines.append("\t".join(str(v) if v is not None else "" for v in row).rstrip())
            finally:
                book.close()
        return "\n".join(lines)[:100000]
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(422, "Предпросмотр недоступен") from exc
