"""Два открытых черновика и обновление схемы карточек в изолированной базе."""
import os
import sqlite3
import sys
import tempfile
from pathlib import Path


def run():
    from fastapi.testclient import TestClient
    from app import app
    import database
    from security import pwd_context
    from stock_config import UNIT, TECH

    admin = TestClient(app, follow_redirects=False)
    reader = TestClient(app, follow_redirects=False)
    db = sqlite3.connect(database.DB_NAME)
    hashed = pwd_context.hash("test-only")
    with db:
        db.execute("UPDATE users SET password_hash=? WHERE role='admin'", (hashed,))
        db.execute("""INSERT INTO users(username,password_hash,role,permissions)
                      VALUES ('Reader',?,'user','["menu.warehouse"]')""", (hashed,))
        for store in (TECH, UNIT):
            db.execute(f"INSERT INTO {store.moves}(name,category,qty) VALUES(?,?,?)",
                       ("Тест",store.categories[0],4))
    for client, login in ((admin,"admin"),(reader,"Reader")):
        assert client.post("/login",data=dict(username=login,password="test-only")).status_code == 303

    def inventory(store,op,draft=None,**data):
        if draft:
            data.update(id=draft["id"],version=draft["version"])
        response = admin.post(store.path + "/inventory", json=dict(op=op,**data))
        assert response.is_success, response.text
        return response.json()

    def drafts():
        return [db.execute(f"SELECT * FROM {s.counts} WHERE state='draft'").fetchall() for s in (UNIT,TECH)]

    refs = {}
    saved = {}
    for store in (UNIT,TECH):
        draft = inventory(store,"start")
        k = next(k for k,r in draft["items"].items() if r["name"]=="Тест")
        refs[store] = k
        draft = inventory(store,"save",draft,key=k,**{**draft["items"][k],"balance":101.25,"name":"После сверки"})
        saved[store] = inventory(store,"save",draft,name="Добавлено",unit="шт.",category=store.categories[0],balance=23)
    before = drafts()
    # Моделируем схему до появления карточек, оставляем исходные черновики.
    with db:
        for table in (UNIT.cards, TECH.cards, TECH.photos):
            db.execute(f"DROP TABLE {table}")
    database.init_db()
    database.init_db()
    assert before == drafts()
    paths = {s:s.path+"/card/"+refs[s] for s in (TECH,UNIT)}
    change = dict(minimum=8,location="Полка 17",previous=[0,""])
    assert reader.get(paths[TECH]).status_code == 403
    assert reader.get(paths[UNIT]).is_success
    assert reader.post(paths[UNIT],json=change).status_code == 403
    assert admin.post(paths[UNIT],json=change).is_success
    assert admin.post(paths[UNIT],json=change).status_code == 409
    assert admin.post(paths[TECH],json={**change,"minimum":-1}).status_code == 422
    assert admin.get(paths[TECH]).json()["minimum"] == 0
    assert 'class="level critical"' in admin.get(UNIT.path+"?level=order").text
    assert 'class="level critical"' not in admin.get(TECH.path+"?level=order").text
    assert "Полка 17" in admin.get(UNIT.path,params={"q":"полка"}).text
    assert "Склад · Достигнут минимум" in admin.get("/").text
    assert "Склад ТЭЧ · Достигнут минимум" not in admin.get("/").text
    assert admin.post(UNIT.path+"/import",data={"clear_existing":"1"},
                      files={"file":("rows.xlsx",admin.get("/api/export/warehouse").content)}).status_code == 409
    assert before == drafts()
    for store in (UNIT,TECH):
        resumed = inventory(store,"start")
        for field in ("version","id","base","items","review"):
            assert resumed[field] == saved[store][field]
        inventory(store,"finish",resumed)
        ref = db.execute(f"SELECT MAX(id) FROM {store.moves} WHERE name='После сверки'").fetchone()[0]
        card = admin.get(store.path + "/card/" + str(ref)).json()
        assert card["balance"] == 101.25 and card["minimum"] == (8 if store==UNIT else 0)
    db.close()
    print("OK: draft preservation, independent cards, access, filters, alerts and rename")


if __name__ == "__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        run()
