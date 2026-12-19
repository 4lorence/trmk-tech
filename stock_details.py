"""Данные карточек живут отдельно от снимков инвентаризации."""
from stock_config import UNIT, TECH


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
    save_details(db, store, identity, 0, "")
    db.execute(f"DELETE FROM {store.photos} WHERE name=? AND category=? AND unit=?", identity)


def level(balance, minimum):
    if balance <= 0:
        return "empty"
    if minimum and balance <= minimum:
        return "critical" if balance <= minimum/2 else "low"
    return "available"


LEVELS = {"all": "Все остатки", "order": "К закупке", "empty": "Нет в наличии",
          "critical": "Критический", "low": "Заканчивается", "available": "В наличии"}
COLUMNS = {"name": "Наименование", "category": "Раздел", "total_in": "Приход",
           "total_out": "Расход", "balance": "Остаток", "unit": "Ед.",
           "minimum": "Минимум", "location": "Хранение"}


def needs_order(db, store):
    return db.execute(f"""
        SELECT COUNT(*) FROM (
            SELECT m.name FROM {store.moves} m JOIN {store.cards} c USING(name,category,unit)
            WHERE m.archived=0 AND c.minimum>0
            GROUP BY m.name,m.category,m.unit
            HAVING ROUND(SUM(CASE WHEN m.operation='in' THEN m.qty ELSE -m.qty END),2)<=c.minimum
        )""").fetchone()[0]
