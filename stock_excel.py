"""Два формата складского Excel. Читаем книгу целиком до изменения рабочих данных."""
from zipfile import BadZipFile

from fastapi import HTTPException

from inventory import amount
from stock_config import TECH, UNIT


EXPORT_COLUMNS = ("Наименование", "Раздел", "Приход", "Расход", "Остаток", "Ед. изм.")


def _label(value):
    return " ".join(str(value or "").casefold().split())


def _stage_sheet(db, store, sheet):
    sheet.reset_dimensions()  # Границы листа в некоторых XLSX указаны неверно.
    rows = sheet.iter_rows(max_col=6, values_only=True)
    header = tuple(map(_label, next(rows, ())))
    if not header:
        return 0
    expected = tuple(map(_label, EXPORT_COLUMNS))
    snapshot = sorted(header) == sorted(expected)
    if snapshot:
        order = [header.index(field) for field in expected]
    elif store == TECH and sheet.title == "Лист1" and "раздел" not in header:
        # Исторически этот лист служит для справочных сведений. Выгрузку
        # с полной шапкой распознаём даже после переименования листа.
        return 0
    elif ("раздел" in header or "расход" in header or "приход" in header[:4] or
          (header[5] and header[3] not in ("ед", "ед.", "ед. изм.", "единица измерения"))):
        raise HTTPException(422, f"Проверьте заголовки на листе «{sheet.title}». "
                                  "Используйте выгрузку склада или пять столбцов прихода. Склад не изменён.")
    sections = {_label(name): name for name in store.categories}
    default = store.categories[-1] if store == UNIT else store.categories[0]
    section = sections.get(_label(sheet.title), default)

    count = 0
    for number, row in enumerate(rows, 2):
        if all(value is None for value in row):
            continue
        if snapshot:
            name, category, _, _, qty, unit = (row[i] for i in order)
            category = sections.get(_label(category))
            invoice = serial = ""
        else:
            name, invoice, serial, unit, qty = row[:5]
            category = section
        try:
            if not name or not str(name).strip() or not category or (snapshot and not _label(unit)):
                raise ValueError
            quantity = amount(float(str(qty).strip().replace(",", ".")))
        except (ValueError, HTTPException) as exc:
            raise HTTPException(422, f"Проверьте лист «{sheet.title}», строку {number}. "
                                     "Укажите наименование, раздел, единицу и неотрицательное количество "
                                     "до двух знаков после запятой. Склад не изменён.") from exc

        identity = (str(name).strip(), category, str(unit or "").strip() or "шт.")
        # Повторные накладные допустимы. Остаток позиции в выгрузке один.
        if db.execute("""SELECT 1 FROM pending_import WHERE name=? AND category=? AND unit=?
                         AND (snapshot=1 OR ?=1)""", (*identity, snapshot)).fetchone():
            raise HTTPException(422, f"Лист «{sheet.title}», строка {number}. "
                                     "Остаток этой позиции встречается дважды. Склад не изменён.")
        db.execute("INSERT INTO pending_import VALUES(?,?,?,?,?,?,?,?)", (
            *identity, sheet.title, str(invoice or "").strip(), str(serial or "").strip(), quantity, snapshot,
        ))
        count += 1
    return count


def stage_import(db, store, stream):
    import openpyxl
    from openpyxl.utils.exceptions import InvalidFileException

    db.execute("""CREATE TEMP TABLE pending_import(
        name TEXT, category TEXT, unit TEXT, month_label, invoice, serial_number, qty REAL, snapshot INTEGER)""")
    db.execute("CREATE INDEX temp.pending_key ON pending_import(name,category,unit)")
    try:
        wb = openpyxl.load_workbook(stream, data_only=True, read_only=True)
        try:
            count = sum(_stage_sheet(db, store, sheet) for sheet in wb.worksheets)
        finally:
            wb.close()
    except (BadZipFile, InvalidFileException, SyntaxError, KeyError, ValueError, OSError, EOFError) as exc:
        raise HTTPException(422, "Не удалось прочитать файл. Выберите исправный файл .xlsx. Склад не изменён.") from exc
    if not count:
        raise HTTPException(422, "Нет строк для импорта. Склад не изменён.")
    return count


def replace_stock(db, store):
    """Не пересоздаём совпавшие остатки, чтобы сохранить номера движений и обороты."""
    db.execute("""CREATE TEMP TABLE unchanged(
        name TEXT, category TEXT, unit TEXT, PRIMARY KEY(name,category,unit)) WITHOUT ROWID""")
    db.execute(f"""
        INSERT INTO unchanged
        SELECT m.name, m.category, m.unit
        FROM {store.moves} AS m JOIN pending_import AS p USING(name,category,unit)
        WHERE m.archived=0 AND p.snapshot=1
        GROUP BY m.name, m.category, m.unit, p.qty
        HAVING ROUND(SUM(CASE WHEN m.operation='in' THEN m.qty ELSE -m.qty END),2)=p.qty
    """)
    db.execute(f"""UPDATE {store.moves} SET archived=1
                   WHERE archived=0 AND (name,category,unit) NOT IN (SELECT * FROM unchanged)""")
    # Выведенные из обращения этикетки не должны открывать будущие одноимённые товары.
    db.execute("""DELETE FROM stock_labels WHERE store=? AND (name,category,unit) NOT IN
                  (SELECT name,category,unit FROM pending_import)""", (store.code,))
    db.execute("DELETE FROM pending_import WHERE (name,category,unit) IN (SELECT * FROM unchanged)")
    # Метаданных в Excel нет. Сохраняем их по точному ключу внутри этого склада,
    # в том числе для временно отсутствующих позиций.
