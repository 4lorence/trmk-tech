"""Два независимых склада на временной базе, без доступа к рабочему каталогу."""
import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path


def run():
    from fastapi.testclient import TestClient
    from app import app
    import database
    from inventory import stock_rows
    from security import pwd_context
    from stock_config import UNIT

    # База до перехода с двумя одноимёнными позициями и архивной записью.
    with sqlite3.connect(database.DB_NAME) as db:
        for table in ("unit_moves", "unit_counts", "unit_notes", "unit_photos"):
            db.execute(f"DROP TABLE {table}")
        db.execute("DELETE FROM warehouse_items")
        db.executemany("""INSERT INTO warehouse_items
            (name, sheet, extra, tech_qty, stock_qty, note, image_path, is_deleted)
            VALUES ('Папка','ov','А4',7,9,'Полка 1','photo.png',?)""", [(0,), (0,), (1,)])
        db.execute("""INSERT INTO tech_warehouse_moves(category,name,qty)
                      VALUES ('основной','Папка (А4)',77)""")
    database.init_db()
    with sqlite3.connect(database.DB_NAME) as db:
        db.row_factory = sqlite3.Row
        original = stock_rows(db)
        rows = stock_rows(db, store=UNIT)
        assert len(rows) == 2 and len({r["name"] for r in rows}) == 2
        assert all(r["balance"] == 0 for r in rows)
        ph = pwd_context.hash("test-only")
        db.execute("UPDATE users SET password_hash=? WHERE role='admin'", (ph,))
        db.execute("INSERT INTO users(username,password_hash,role,permissions) VALUES('Reader',?,'user',?)",
                   (ph, json.dumps(["menu.warehouse", "tech_warehouse.inventory"])))
    unit, tech = "/uchet/warehouse", "/uchet/tech-warehouse"
    admin, reader = [TestClient(app, follow_redirects=False) for _ in range(2)]
    for client, login in ((admin, "admin"), (reader, "Reader")):
        assert client.post("/login", data={"username": login, "password": "test-only"}).status_code == 303
    assert reader.get(tech).status_code == 403
    assert reader.post(unit + "/inventory", json={"op": "start"}).status_code == 403
    assert reader.get(unit + "/reports").status_code == 403
    assert "photo.png" in reader.get(unit).text
    assert "Полка 1" in reader.get(unit).text
    assert "Склад 9" in admin.get(unit + "/legacy").text

    def count(url, op, draft=None, **fields):
        data = {"op": op, **fields}
        if draft:
            data.update(id=draft["id"], version=draft["version"])
        response = admin.post(url + "/inventory", json=data)
        assert response.is_success, response.text
        return response.json()

    first = count(tech, "start")
    draft = count(unit, "start")
    assert len(first["items"]) == 1 and len(draft["items"]) == 2
    k = next(iter(draft["items"]))
    draft = count(unit, "save", draft, key=k, name="Бумага", category="ОВ", unit="шт.", balance=8)
    assert "Бумага" not in admin.get(unit).text
    database.init_db()
    assert count(unit, "start")["items"] == draft["items"]
    count(unit, "finish", draft)
    assert admin.get(unit + "/inventory/status").json() is None
    assert count(tech, "start")["items"] == first["items"]
    assert admin.get(tech + "/reports").status_code == 404
    assert "Бумага" in admin.get(unit + "/reports").text
    assert admin.get(unit + "/reports?xlsx=true").content.startswith(b"PK")
    assert admin.get("/api/export/warehouse").content.startswith(b"PK")
    assert admin.post(unit + "/move", data=dict(name="Бумага", qty=9, operation="out")).status_code == 409
    assert admin.post(unit + "/move", data=dict(name="Бумага", qty=3, operation="out")).status_code == 303
    assert "Бумага" in admin.get(unit + "?tab=moves").text
    assert "Бумага" not in admin.get(tech + "?tab=moves").text
    assert admin.get("/api/global_search?q=бумага").json()[0]["link"].startswith(unit + "?")
    with sqlite3.connect(database.DB_NAME) as db:
        db.row_factory = sqlite3.Row
        assert stock_rows(db) == original
        assert stock_rows(db, q="Бумага", store=UNIT)[0]["balance"] == 5
        assert db.execute("SELECT COUNT(*) FROM unit_photos WHERE name='Бумага'").fetchone()[0] == 1
        assert db.execute("SELECT SUM(stock_qty) FROM warehouse_items").fetchone()[0] == 27
        assert db.execute("SELECT COUNT(*) FROM audit_log WHERE entity_type='warehouse'").fetchone()[0] > 3
    exported = admin.get("/api/export/warehouse").content
    assert admin.post(unit + "/import", files={"file": ("stock.xlsx", exported)}).status_code == 303
    with sqlite3.connect(database.DB_NAME) as db:
        db.row_factory = sqlite3.Row
        rows = stock_rows(db, q="Бумага", store=UNIT)
        assert len(rows) == 1 and rows[0]["balance"] == 10 and rows[0]["category"] == "ОВ"
        assert stock_rows(db) == original
    print("OK: independent stock, legacy, inventory, permissions, restart, reports, search")


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        run()
