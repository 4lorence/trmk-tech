"""Совместимость старых черновиков, отмена и повторная сверка в обоих складах."""
import io
import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path


def run():
    from fastapi.testclient import TestClient
    from openpyxl import load_workbook
    import database
    from app import app
    from security import pwd_context
    from stock_config import TECH, UNIT
    from inventory import snapshot, editable

    db = sqlite3.connect(database.DB_NAME)
    db.row_factory = sqlite3.Row
    client = TestClient(app, follow_redirects=False)
    owner = db.execute("SELECT id FROM users WHERE username='admin'").fetchone()[0]
    originals = {}
    for store in (UNIT, TECH):
        with db:
            for name in ("Тетрадь", "Альбом", "Блокнот", "Лист"):
                db.execute(f"INSERT INTO {store.moves}(name,category,qty) VALUES(?,?,10)",
                           (name, store.categories[0]))
            base = snapshot(db, store)
            items = {k: editable(row) for k, row in base.items()}
            for k, row in list(items.items()):
                if row["name"] == "Тетрадь":
                    row["balance"] = 12.25
                if row["name"] == "Блокнот":
                    del items[k]
            items["extra"] = dict(name="Карандаш",category=store.categories[0],balance=14,unit="шт.")
            raw = json.dumps(dict(base=base,items=items,review=[]), ensure_ascii=False)
            db.execute(f"INSERT INTO {store.counts}(owner,version,state,payload) VALUES(?,17,'draft',?)",
                       (owner, raw))
            originals[store] = raw

    def restart():
        database.init_db()
        with db:
            db.execute("UPDATE users SET password_hash=? WHERE id=?", (pwd_context.hash("test-only"),owner))
        assert client.post("/login",data=dict(username="admin",password="test-only")).status_code == 303

    def post(op, draft=None, status=200, **fields):
        if draft:
            fields.update(id=draft["id"],version=draft["version"])
        response = client.post(store.path + "/inventory", json=dict(op=op,**fields))
        assert response.status_code == status, response.text
        return response.json()

    restart()
    for store in (UNIT, TECH):
        def raw():
            return db.execute(f"SELECT payload FROM {store.counts} WHERE state='draft'").fetchone()[0]
        d = post("start")
        assert raw() == originals[store] and d["version"] == 17
        names = {row["name"]:k for k,row in d["items"].items()}
        k = names["Тетрадь"]
        same = names["Альбом"]
        assert set(d["checked"]) == {k,"extra"}
        assert d["items"][k]["balance"] == 12.25
        assert d["items"] == json.loads(originals[store])["items"]
        preview = post("preview", d)
        assert any(row[0]=="Блокнот" and row[-1]=="Удалено" for row in preview["rows"])
        url = store.path + f"/inventory/draft.xlsx?number={d['id']}&version=17"
        sheet = load_workbook(io.BytesIO(client.get(url).content)).active
        assert sheet["H4"].value == "Проверка" and "Черновик" in sheet["A1"].value
        assert any(row[0]=="Тетрадь" and row[4]==12.25 and row[-1]=="Проверено"
                   for row in sheet.iter_rows(min_row=5, values_only=True))
        assert raw() == originals[store] and snapshot(db, store) == d["base"]
        marked = post("mark",d,key=same)
        assert same in marked["checked"] and marked["saved_at"] and marked["can_undo"]
        post("mark",d,key=same,status=409)
        assert client.get(url).status_code == 409
        restart()
        assert post("start")["checked"] == marked["checked"]
        undone = post("undo",marked)
        assert undone["items"] == d["items"] and undone["checked"] == d["checked"]
        post("undo",undone,status=409)
        removed = post("delete",undone,key="extra",confirm=True)
        assert "extra" not in removed["items"]
        d = post("undo",removed)
        assert d["items"]["extra"]["balance"] == 14
        with db:
            db.execute(f"INSERT INTO {store.moves}(name,category,qty) VALUES(?,?,3)",
                       ("Тетрадь",store.categories[0]))
        assert post("preview",d)["stale"]
        post("finish",d,status=409)
        refreshed = post("refresh",d)
        r = refreshed["review"][0]
        assert refreshed["items"][r]["balance"] == 12.25
        assert refreshed["base"][r]["balance"] == 13 and r not in refreshed["checked"]
        post("mark",refreshed,key=r,status=409)
        post("finish",refreshed,status=409)
        restored = post("undo",refreshed)
        assert restored["base"] == d["base"] and restored["items"] == d["items"]
        refreshed = post("refresh",restored)
        ready = post("save",refreshed,key=r,**refreshed["items"][r])
        assert r in ready["checked"] and not ready["review"]
        post("finish",ready)
        assert next(row for row in snapshot(db,store).values() if row["name"]=="Тетрадь")["balance"] == 12.25
    db.close()
    print("OK: old payload, checked flags, preview, export, stale tabs, restart, undo, refresh, finish")


if __name__ == "__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        run()
