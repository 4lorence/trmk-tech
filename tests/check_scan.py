"""Подключение и выдача через настоящий API с временной БД, без сети и оборудования."""
import os
import secrets
import sqlite3
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit, parse_qs
from uuid import uuid4

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://scan.test"


def seed():
    from config import DB_NAME
    from security import pwd_context
    with sqlite3.connect(DB_NAME) as db:
        password = pwd_context.hash("test-only")
        db.execute("UPDATE users SET password_hash=? WHERE role='admin'", (password,))
        db.executemany("INSERT INTO users(username,password_hash,permissions) VALUES(?,?,?)",
                       [("Desk", password, '["kiosk"]'), ("Анна", password, '["menu.models"]')])
        db.execute("""INSERT INTO print_models(title,category,material,tags,notes,updated,as_set,set_size,made)
            VALUES('Крепление','Корпус','PETG','','','29.12.2026',1,4,10)""")
        db.execute("""INSERT INTO print_files VALUES(1,1,'example.stl','test',100,'STL','Анна',
                      '29.12.2026','20 мм',0,'')""")


def login(name=None, base=BASE):
    from app import app
    client = TestClient(app, base_url=base, follow_redirects=False)
    if name:
        assert client.post("/login", data=dict(username=name, password="test-only")).status_code == 303
    return client


def labels(admin):
    from config import DB_NAME
    from stock_config import UNIT, TECH
    result = []
    with sqlite3.connect(DB_NAME) as db:
        for store in (TECH, UNIT):
            name = "Кабель тестовый"
            cat = store.categories[0]
            assert admin.post(store.path + "/move", data=dict(name=name, category=cat, qty=6)).status_code == 303
            ref = db.execute(f"SELECT MAX(id) FROM {store.moves} WHERE name=?", (name,)).fetchone()[0]
            res = admin.post(f"{store.path}/card/{ref}/label", json={"item":[name, cat, "шт."]})
            assert res.is_success, res.text
            result.append(res.json())
    url = "/api/models/1/label?revision=1"
    result.append(admin.post(url).json())
    assert result[-1] == admin.post(url).json()
    return result


def run():
    from config import DB_NAME
    from database import init_db
    from stock_labels import qr_matrix
    seed()
    db = sqlite3.connect(DB_NAME)
    desk, other, admin, employee, guest = (login(x) for x in ("Desk","Desk","admin","Анна",None))
    tech, unit, model = [parse_qs(urlsplit(v["url"]).query)["label"][0] for v in labels(admin)]
    kiosk = "/api/kiosk/scan"
    phone = "/api/scan"
    for client in (guest, admin, employee):
        assert client.post(kiosk+"/invite").status_code in (401,403)
        assert client.get(kiosk).status_code in (401,403)
    assert employee.post("/api/models/1/label?revision=1").status_code == 403
    assert guest.get(phone+"/state").status_code == 401
    assert desk.post(kiosk+"/invite", headers={"origin":"http://scan.test"}).status_code == 422

    def invite():
        with patch("routers.scan.qr_matrix", wraps=qr_matrix) as encoder:
            response = desk.post(kiosk+"/invite")
            assert response.is_success, response.text
            url = urlsplit(encoder.call_args.args[0])
            assert url.path == "/scan" and not url.query and url.fragment not in response.text
            return response.json()["id"], dict(invite=url.fragment)

    def device():
        mobile = login()
        mobile.headers["Authorization"] = "Bearer " + secrets.token_hex(32)
        return mobile

    a, b = device(), device()
    sid, expired = invite()
    assert desk.post(f"{kiosk}/{sid}",json=dict(action="dismiss",revision=0)).is_success
    assert a.post(phone+"/connect",json=expired).status_code == 410
    sid, pair = invite()
    with desk.websocket_connect("wss://scan.test/api/kiosk/scan/live", headers={"origin": BASE}) as ws:
        assert ws.receive_text() == "refresh"
        assert a.post(phone+"/connect", json=pair).is_success
        assert ws.receive_text() == "refresh"
    assert b.post(phone+"/connect", json=pair).status_code == 410
    assert a.post(phone+"/connect", json=pair).json()["id"] == sid
    assert a.get("/kiosk").headers["location"] == "/login"
    for denied in ("/api/kiosk/items", "/api/kiosk/inventory?recipients=true", "/api/models", "/api/admin/users"):
        assert a.get(denied).status_code == 401
    assert a.post("/api/kiosk/basket",json={}).status_code == 401
    assert other.get(kiosk).json() == []
    assert other.post(f"{kiosk}/{sid}",json=dict(action="cancel",revision=1)).status_code == 409
    _, second = invite()
    assert b.post(phone+"/connect",json=second).is_success
    assert len(desk.get(kiosk).json()) == 2

    def edit(rev, action="scan", label=tech, **other):
        return a.post(phone+"/cart",json=dict(revision=rev,action=action,label=label,**other))

    def state(client=a):
        return client.get(phone+"/state").json()

    def control(action, rev):
        return desk.post(f"{kiosk}/{sid}",json=dict(revision=rev,action=action))

    assert edit(1,label=unit).status_code == 404
    assert edit(1,label=uuid4().hex).status_code == 404
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(lambda _: edit(1).status_code, range(2))) == [200,409]
    assert state()["items"][0]["qty"] == 1
    assert desk.get("/api/kiosk/inventory?recipients=true").json()["has_scans"] is True
    assert other.get("/api/kiosk/inventory?recipients=true").json()["has_scans"] is False
    assert state(b)["items"] == []
    assert edit(2,"set",qty=6.01).status_code == 422
    assert edit(2,"set",qty=1.25).is_success
    assert edit(3,label=model).is_success
    assert edit(4,"set",model,qty=1.5).status_code == 422
    assert edit(4,label=model).json()["items"][0]["qty"] == 2
    assert edit(5,label=model).status_code == 422
    assert edit(5,"remove",model).is_success
    assert edit(6,label=model).is_success
    assert edit(7,"ready").is_success
    assert edit(8).status_code == 409
    init_db()
    assert len(state()["items"]) == 2
    assert control("take",7).status_code == 409
    assert control("take",8).is_success
    assert edit(9,"cancel").status_code == 409
    assert control("release",9).is_success
    claimed = control("take",10).json()
    assert claimed["state"] == "taken"
    assert not db.execute("SELECT COUNT(*) FROM tech_warehouse_moves WHERE operation='out'").fetchone()[0]
    assert not db.execute("SELECT COUNT(*) FROM print_issues").fetchone()[0]

    checkout = "/api/kiosk/basket"
    payload = dict(request_id=uuid4().hex, items=claimed["items"], user_name="Анна",
                   scan_id=sid, scan_revision=claimed["revision"])
    assert other.post(checkout, json=payload).status_code == 409
    assert desk.post(checkout, json=dict(payload,user_name="Нет")).status_code == 422
    with db:
        db.execute("UPDATE print_models SET set_size=2 WHERE id=1")
    assert desk.post(checkout, json=payload).status_code == 409
    assert state()["state"] == "taken"
    assert not db.execute("SELECT COUNT(*) FROM tech_warehouse_moves WHERE operation='out'").fetchone()[0]
    with db:
        db.execute("UPDATE print_models SET set_size=4 WHERE id=1")
    first = desk.post(checkout, json=payload)
    assert first.is_success, first.text
    assert desk.post(checkout, json=payload).json() == first.json()
    assert desk.post(checkout, json=dict(payload, request_id=uuid4().hex)).status_code == 409
    assert db.execute("SELECT issued FROM print_models").fetchone() == (4,)
    assert state()["state"] == "done" and state()["items"] == []
    assert db.execute("SELECT qty,issue_id FROM tech_warehouse_moves WHERE operation='out'").fetchall() == [
        (1.25,first.json()["id"])]
    assert db.execute("SELECT receipt FROM print_issues").fetchone()[0] == first.json()["id"]
    assert db.execute("SELECT COUNT(*) FROM unit_moves WHERE operation='out'").fetchone()[0] == 0
    assert desk.post(checkout, json=dict(items=[claimed["items"][1]],user_name="Анна")).is_success
    assert len(desk.get(kiosk).json()) == 1
    with db:
        db.execute("UPDATE kiosk_scans SET expires=0 WHERE state='live'")
    assert b.get(phone+"/state").status_code == 410
    assert desk.get("/api/kiosk/inventory?recipients=true").json()["has_scans"] is False
    sid, pair = invite()
    c = device()
    assert c.post(phone+"/connect",json=pair).is_success
    with db:
        db.execute("UPDATE users SET permissions='[]' WHERE username='Desk'")
    assert c.get(phone+"/state").status_code == 410
    with db:
        db.execute("""UPDATE users SET permissions='["kiosk"]' WHERE username='Desk'""")
    desk.get("/logout")
    assert c.get(phone+"/state").status_code == 410
    db.close()
    print("OK: pairing, sockets, expiry, role/session isolation, revisions, sets, receipts, manual kiosk")


if __name__ == "__main__":
    sys.path.insert(0,str(ROOT))
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        run()
