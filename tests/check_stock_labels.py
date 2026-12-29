"""Stable QR destinations across scanner login, movements, renames, counts and deletion."""
import os
from io import BytesIO
import sqlite3
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

from fastapi.testclient import TestClient
from openpyxl import load_workbook


def run():
    from app import app
    import database
    from security import pwd_context
    from stock_config import UNIT, TECH

    origin = "https://warehouse.example"
    db = sqlite3.connect(database.DB_NAME)
    hashed = pwd_context.hash("test-only")
    with db:
        db.execute("UPDATE users SET password_hash=? WHERE role='admin'", (hashed,))
        db.executemany("INSERT INTO users(username,password_hash,permissions) VALUES(?,?,?)",
                       [("Reader", hashed, '["menu.dashboard","menu.warehouse"]'),
                        ("Kiosk", hashed, '["kiosk"]')])

    def login(c, user, path="/login", password="test-only"):
        res = c.post(path, data=dict(username=user, password=password))
        assert res.status_code == 303
        return res.headers["location"]

    admin = TestClient(app, follow_redirects=False)
    login(admin, "admin")
    labels, refs, drafts = {}, {}, {}
    name = "Кабель тестовый"

    def move(store, amount=5):
        res = admin.post(store.path + "/move", data=dict(name=name, category=store.categories[0], qty=amount))
        assert res.status_code == 303, res.text
        return db.execute(f"SELECT MAX(id) FROM {store.moves} WHERE name=? AND archived=0", (name,)).fetchone()[0]

    def card(store):
        return store.path + "/card/" + str(refs[store])

    def create(store, client=admin, title=name, source=origin):
        return client.post(card(store) + "/label", headers={"origin": source},
                           json={"item": [title, store.categories[0], "шт."]})

    def scan(store, expected):
        res = admin.get(labels[store] + "&q=missing&level=empty&tab=moves&size=20")
        assert res.is_success and f'data-label-ref="{expected}"' in res.text
        assert store.size_cookie not in res.cookies and store.code + "_filters_1" not in res.cookies

    def count(store, op, draft=None, **data):
        if draft:
            data.update(id=draft["id"], version=draft["version"])
        res = admin.post(store.path + "/inventory", json=dict(op=op, **data))
        assert res.is_success, res.text
        return res.json()

    for store in (UNIT, TECH):
        refs[store] = move(store)
        assert create(store, title="Другое").status_code == 409
        assert create(store, source="null").status_code == 422
        with patch.dict(sys.modules, {"reportlab.graphics.barcode": None}):
            assert create(store).status_code == 503
        assert not db.execute("SELECT 1 FROM stock_labels WHERE store=?", (store.code,)).fetchone()
        issued = create(store)
        assert issued.is_success, issued.text
        data = issued.json()
        matrix = data["matrix"]
        assert len(matrix) >= 21 and all(len(row) == len(matrix) and set(row) <= set("01") for row in matrix)
        assert data["url"].startswith(origin + store.path + "?label=")
        labels[store] = data["url"][len(origin):]
        assert len(urlsplit(labels[store]).query.split("=")[-1]) == 32
        assert create(store).json() == data
        before = refs[store]
        refs[store] = move(store, 2)
        assert refs[store] != before
        scan(store, refs[store])
        changed = admin.post(card(store), json=dict(minimum=3, location="Ящик", previous=[0, ""],
                                                    previousName=name, name="После смены названия"))
        assert changed.is_success, changed.text
        scan(store, refs[store])
        assert create(store, title="После смены названия").json() == data
        draft = count(store, "start")
        key = str(refs[store])
        drafts[store] = count(store, "save", draft, key=key, **{
            **draft["items"][key], "name": "После пересчёта", "balance": 12.5})
        scan(store, refs[store])

    assert urlsplit(labels[UNIT]).query != urlsplit(labels[TECH]).query
    wrong = admin.get(labels[UNIT].replace(UNIT.path, TECH.path))
    assert 'data-label-ref="0"' in wrong.text
    guest = TestClient(app, follow_redirects=False)
    assert create(UNIT, guest).status_code == 401
    target = guest.get(labels[UNIT]).headers["location"]
    assert target.startswith("/login?scan=warehouse.")
    assert name not in guest.get(target).text
    retry = login(guest, "Reader", target, "incorrect")
    assert "&scan=warehouse." in retry and f'action="{target}"' in guest.get(retry).text
    assert login(guest, "Reader", target) == labels[UNIT]
    assert guest.get(labels[UNIT]).is_success and guest.get(labels[TECH]).status_code == 403
    assert create(UNIT, guest).status_code == 403
    assert guest.get("/login?scan=https://example.com").headers["location"] == "/"
    guest.get("/logout")
    other = guest.get(labels[TECH]).headers["location"]
    assert login(guest, "Reader", other) == "/"
    guest.get("/logout")
    assert login(guest, "Kiosk", target) == "/kiosk"
    assert guest.get(labels[UNIT]).headers["location"] == "/kiosk"

    database.init_db()
    for store in (UNIT, TECH):
        resumed = count(store, "start")
        assert resumed["items"] == drafts[store]["items"]
        count(store, "finish", resumed)
        ref = db.execute(f"SELECT MAX(id) FROM {store.moves} WHERE name=? AND archived=0",
                         ("После пересчёта",)).fetchone()[0]
        scan(store, ref)
        props = dict(ref=ref, balance=12.5, moves=1, name="После пересчёта")
        rejected = admin.post(store.path + "/inventory", json=dict(op="remove", **props))
        assert rejected.status_code == 403
        scan(store, ref)
        count(store, "remove", confirm=True, **props)
        scan(store, 0)
        again = admin.post(store.path + "/move", data=dict(name=props["name"], category=store.categories[0], qty=2))
        assert again.status_code == 303
        scan(store, 0)
    assert db.execute("SELECT COUNT(*) FROM stock_labels").fetchone()[0] == 0
    for store in (UNIT, TECH):
        refs[store] = move(store)
        issued = create(store).json()
        assert issued["url"] != origin + labels[store]
        labels[store] = issued["url"][len(origin):]
        book = load_workbook(BytesIO(admin.get("/api/export/" + store.code.replace("_", "-")).content))
        sheet = book.active
        number = next(i for i, row in enumerate(sheet.values, 1) if row[0] == name)
        sheet[f"E{number}"] = 19
        for keep in (True, False):
            if not keep:
                sheet.delete_rows(number)
            buffer = BytesIO()
            book.save(buffer)
            imported = admin.post(store.path + "/import", data={"clear_existing": "1"},
                                  files={"file": ("test.xlsx", buffer.getvalue())})
            assert imported.status_code == 303, imported.text
            if keep:
                ref = db.execute(f"SELECT MAX(id) FROM {store.moves} WHERE name=? AND archived=0",
                                 (name,)).fetchone()[0]
                assert ref != refs[store]
                scan(store, ref)
            else:
                scan(store, 0)
    assert db.execute("SELECT COUNT(*) FROM audit_log WHERE details LIKE 'QR-этикетка%'").fetchone()[0] == 8
    assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    db.close()
    print("OK: 2 warehouses, stable labels, no leaked access, two drafts, safe retirement of deleted labels")


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    with tempfile.TemporaryDirectory() as work:
        os.chdir(work)
        run()
