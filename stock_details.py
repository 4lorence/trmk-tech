"""Данные карточек живут отдельно от снимков инвентаризации."""
from stock_config import UNIT, TECH
from stock_labels import forget_label


def migrate_cards(cursor):
    for store in (UNIT, TECH):
        cursor.execute(f"""CREATE TABLE IF NOT EXISTS {store.cards}(
            name TEXT NOT NULL, category TEXT NOT NULL, unit TEXT NOT NULL,
            minimum REAL NOT NULL DEFAULT 0, location TEXT NOT NULL DEFAULT '',
            PRIMARY KEY(name, category, unit))""")
        cursor.execute(f"""CREATE TABLE IF NOT EXISTS {store.photos}(
            name TEXT, category TEXT, unit TEXT, filename TEXT,
            PRIMARY KEY(name, category, unit))""")


def details(db, store):
    return {(r["name"], r["category"], r["unit"]): (r["minimum"], r["location"])
            for r in db.execute(f"SELECT * FROM {store.cards}")}


def save_details(db, store, identity, minimum, location):
    if minimum or location:
        db.execute(f"INSERT OR REPLACE INTO {store.cards} VALUES(?,?,?,?,?)",
                   (*identity, minimum, location))
    else:
        db.execute(f"DELETE FROM {store.cards} WHERE name=? AND category=? AND unit=?", identity)


def remove_details(db, store, identity):
    forget_label(db, store, identity)
    save_details(db, store, identity, 0, "")
    db.execute(f"DELETE FROM {store.photos} WHERE name=? AND category=? AND unit=?", identity)


def level(balance, minimum):
    if balance <= 0:
        return "empty"
    if minimum and balance <= minimum:
        return "critical" if balance <= minimum/2 else "low"
    return "available"


LEVELS = {"all": "Все остатки", "order": "К закупке", "empty": "Нет в наличии",
          "depleted": "Мало (включая критический)", "critical": "Критический", "low": "Заканчивается", "available": "В наличии"}
COLUMNS = {"name": "Наименование", "category": "Раздел", "total_in": "Приход",
           "total_out": "Расход", "balance": "Остаток", "unit": "Ед.",
           "minimum": "Минимум", "location": "Хранение"}


def stock_selection(rows, state):
    """Сводка относится ко всему результату поиска, до фильтра и пагинации."""
    counts = dict(all=len(rows), available=0, depleted=0, empty=0)
    selected = []
    for row in rows:
        status = row["level"] = level(row["balance"], row["minimum"])
        group = "depleted" if status in ("low", "critical") else status
        counts[group] += 1
        if state in ("all", group, status) or (
            state == "order" and row["minimum"] and row["balance"] <= row["minimum"]
        ):
            selected.append(row)
    return counts, selected


def load_attachments(db, store, rows):
    """Загружаем заметки и фото только для строк текущей страницы."""
    # И для режима «Все» остаёмся ниже лимита переменных SQLite.
    for offset in range(0, len(rows), 200):
        batch = rows[offset:offset+200]
        params = [(r["name"], r["category"], r["unit"]) for r in batch]
        values = ",".join(["(?,?,?)"] * len(batch))
        result = db.execute(f"""
            WITH page(name,category,unit) AS (VALUES {values})
            SELECT page.*, n.note, p.filename FROM page
            LEFT JOIN {store.notes} n USING(name,category,unit)
            LEFT JOIN {store.photos} p USING(name,category,unit)
        """, [part for identity in params for part in identity])
        data = {(r["name"], r["category"], r["unit"]): r for r in result}
        for row, identity in zip(batch, params):
            row["photo"] = data[identity]["filename"] or ""
            row["note"] = data[identity]["note"] or ""


def needs_order(db, store):
    return db.execute(f"""
        SELECT COUNT(*) FROM (
            SELECT m.name FROM {store.moves} m JOIN {store.cards} c USING(name,category,unit)
            WHERE m.archived=0 AND c.minimum>0
            GROUP BY m.name,m.category,m.unit
            HAVING ROUND(SUM(CASE WHEN m.operation='in' THEN m.qty ELSE -m.qty END),2)<=c.minimum
        )""").fetchone()[0]
