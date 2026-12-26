"""Исключаем порчу остатков при импорте и удалении прихода. Только временная БД."""
import os
import sqlite3
import sys
import tempfile
from io import BytesIO
from pathlib import Path

from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook


def excel(book):
    out = BytesIO()
    book.save(out)
    return out.getvalue()


def run():
    from app import app
    import database
    from inventory import stock_rows
    from security import pwd_context
    from stock_config import UNIT, TECH

    admin = TestClient(app, follow_redirects=False)
    db = sqlite3.connect(database.DB_NAME)
    db.row_factory = sqlite3.Row
    with db:
        db.execute("UPDATE users SET password_hash=? WHERE role='admin'", (pwd_context.hash("test-only"),))
    assert admin.post("/login", data=dict(username="admin", password="test-only")).status_code == 303

    def snapshot(store):
        return [list(db.execute(f"SELECT * FROM {table} ORDER BY rowid"))
                for table in (store.moves, store.notes, store.photos, store.cards, store.counts)]

    def receipt(store, blob, clear=True):
        return admin.post(store.path + "/import", files={"file": ("test.xlsx", blob)},
                          data={"clear_existing": "1" if clear else ""})

    for store, other in ((TECH, UNIT), (UNIT, TECH)):
        untouched = snapshot(other)
        cat = store.categories[1]
        item = ("Кабель", cat, "м")
        export = "/api/export/" + store.code.replace("_", "-")

        def move(qty, op="in", identity=item, archived=0):
            with db:
                return db.execute(f"""INSERT INTO {store.moves}(name,category,unit,qty,operation,archived)
                                      VALUES(?,?,?,?,?,?)""", (*identity, qty, op, archived)).lastrowid

        def delete(ref):
            return admin.post(store.path + f"/delete/{ref}", headers={"Accept": "application/json"})

        def balance():
            return next(row["balance"] for row in stock_rows(db, store=store)
                        if (row["name"], row["category"], row["unit"]) == item)

        move(305)
        move(20, "out")
        move(2, identity=("=Номер", store.categories[-1], "шт."))
        move(0, identity=("Пусто", cat, "кг"))
        with db:
            db.execute(f"INSERT INTO {store.notes} VALUES(?,?,?,?)", (*item, "Отложено"))
            db.execute(f"INSERT INTO {store.cards} VALUES(?,?,?,?,?)", (*item, 9.5, "Ряд 7"))
            db.execute(f"INSERT INTO {store.photos} VALUES(?,?,?,?)", (*item, "keep.jpg"))
        original = snapshot(store)
        blob = admin.get(export).content
        assert receipt(store, blob).status_code == 303
        assert snapshot(store) == original and balance() == 285
        book = load_workbook(BytesIO(blob))
        ws = book.active
        n = next(i for i, row in enumerate(ws.values, 1) if row[0] == item[0])
        assert list(ws.values)[n-1] == ("Кабель", cat, 305, 20, 285, "м")
        for bad in (-1, 0.001, "нет", "NaN", "inf", None):
            ws[f"E{n}"] = bad
            response = receipt(store, excel(book))
            assert response.status_code == 422 and f"строку {n}" in response.json()["detail"]
            assert snapshot(store) == original
        damaged = load_workbook(BytesIO(blob))
        damaged.active["E1"] = "?"
        assert receipt(store, excel(damaged)).status_code == 422
        duplicate = load_workbook(BytesIO(blob))
        duplicate.active.append(list(ws.values)[n-1][:4] + (30, "м"))
        assert receipt(store, excel(duplicate)).status_code == 422
        ws[f"E{n}"] = "102,75"
        ws[f"B{n}"] = "Другой склад"
        assert receipt(store, excel(book)).status_code == 422
        ws[f"B{n}"] = cat
        assert receipt(store, b"bad file").status_code == 422
        assert snapshot(store) == original
        # Заголовки задают назначение столбцов даже после их перестановки.
        for row in ws:
            row[3].value, row[5].value = row[5].value, row[3].value
        assert receipt(store, excel(book)).status_code == 303
        assert balance() == 102.75 and snapshot(store)[1:] == original[1:]
        assert all(r["archived"] for r in db.execute(f"SELECT * FROM {store.moves} WHERE name='Кабель' AND id<=?",
                                                     (original[0][-1]["id"],)))
        # Старые накладные с повторным названием остаются отдельными приходами.
        legacy = Workbook()
        legacy.active.title = cat
        legacy.active.append(["Название", "Накладная", "Номер", "Ед.", "Количество"])
        for qty in ("1,25", 4):
            legacy.active.append(["Кабель", "Т-1", "А12", "м", qty])
        assert receipt(store, excel(legacy), clear=False).status_code == 303 and balance() == 108

        pen = ("Маркер", cat, "шт.")
        incoming = move(5, identity=pen)
        outgoing = move(4, "out", pen)
        move(30, identity=("Маркер", store.categories[0], "шт."))
        move(30, identity=("Маркер", cat, "уп."))
        archived = move(30, identity=pen, archived=1)
        before = snapshot(store)
        refusal = delete(incoming)
        assert refusal.status_code == 409 and "4 шт." in refusal.json()["detail"]
        assert delete(archived).status_code == 409 and snapshot(store) == before
        # Удаление допустимо при достаточном остатке, в том числе ровно до нуля.
        move(4, identity=pen)
        assert delete(incoming).json()["redirect"] == store.path + "?tab=moves"
        assert delete(incoming).status_code == 409
        assert delete(outgoing).is_success
        assert db.execute("SELECT COUNT(*) FROM audit_log WHERE entity_type=? AND action='delete' AND entity_id=?",
                          (store.code, incoming)).fetchone()[0] == 1

        assert admin.post(store.path + "/inventory", json={"op": "start"}).is_success
        before = snapshot(store)
        assert receipt(store, blob).status_code == 409 and snapshot(store) == before
        assert snapshot(other) == untouched
    assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    db.close()
    print("OK: both stores, XLSX round trip, legacy receipts, invalid rows, cards, drafts, deletion guard")


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        run()
