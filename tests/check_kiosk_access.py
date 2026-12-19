"""Integration checks with test accounts in a disposable SQLite database."""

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

    admin, terminal, employee, guest = [
        TestClient(app, follow_redirects=False) for _ in range(4)
    ]
    with sqlite3.connect(database.DB_NAME) as db:
        ph = pwd_context.hash("test-only")
        db.execute("UPDATE users SET password_hash=? WHERE role='admin'", (ph,))
        db.executemany(
            "INSERT INTO users(username,password_hash,role) VALUES(?,?,'user')",
            [("Desk", ph), ("Reader", ph)],
        )
        db.execute("""UPDATE users SET permissions='["menu.dashboard","menu.tech_warehouse"]'
                      WHERE username='Reader'""")
        uid = db.execute("SELECT id FROM users WHERE username='Desk'").fetchone()[0]

    def login(client, name):
        return client.post(
            "/login", data=dict(username=name, password="test-only")
        ).headers["location"]

    for path in ("/", "/registry", "/admin", "/uchet/tech-warehouse", "/search", "/tasks"):
        assert guest.get(path).headers["location"] == "/login"
    for path in ("/api/items", "/api/tasks", "/api/export/tech-warehouse", "/static/uploads/photo.jpg"):
        assert guest.get(path).status_code == 401
    page = guest.get("/login")
    assert "no-store" in page.headers["cache-control"]
    assert 'name="username"' in page.text and 'name="password"' in page.text
    assert not any(word in page.text for word in ("TRMK", "Склад", "registry", "searchModal"))
    assert login(admin, "admin") == "/"
    assert login(employee, "Reader") == "/"
    assert employee.get("/registry").status_code == 403
    assert employee.get("/api/items").status_code == 403
    assert employee.get("/api/documents/schema").status_code == 403
    assert employee.get("/admin").status_code == 403
    assert guest.get("/kiosk").headers["location"] == "/login"
    for client in (guest, employee, admin):
        for url in ("/api/kiosk/inventory", "/api/kiosk/items"):
            assert client.get(url).status_code in (401, 403)
        assert client.post("/api/kiosk/take", json={}).status_code in (401, 403)
    assert admin.get("/kiosk").status_code == employee.get("/kiosk").status_code == 403
    perm = f"/api/admin/users/{uid}/permissions"
    assert admin.patch(
        perm, json=dict(permissions=["kiosk", "tech_warehouse.edit"])
    ).is_success
    assert login(terminal, "Desk") == "/kiosk"
    assert terminal.get("/kiosk").status_code == 200
    assert terminal.get("/admin").headers["location"] == "/kiosk"
    path = "/uchet/tech-warehouse"
    assert terminal.get(path).headers["location"] == "/kiosk"
    assert (
        terminal.post(path + "/move", data=dict(name="Paper", qty=5)).status_code == 403
    )
    assert terminal.get("/api/export/tech-warehouse").status_code == 403
    assert (
        admin.post(
            path + "/move", data=dict(name="Paper", qty=5, item_note="Полка 1")
        ).status_code
        == 303
    )
    assert "Полка 1" in admin.get(path, params={"q": "полка"}).text
    note = dict(ref=1, previous="Полка 1", note="Верхняя полка")
    assert employee.post(path + "/note", data=note).status_code == 403
    assert admin.post(path + "/note", data=note).is_success
    assert admin.post(path + "/note", data=note).status_code == 409
    assert terminal.post(
        "/api/kiosk/take", json=dict(name="Paper", qty=1, user_name="Reader")
    ).is_success
    assert terminal.get("/api/kiosk/items").json()[0]["balance"] == 4
    assert "Верхняя полка" in admin.get(path).text

    def op(action, d={}, **data):
        r = admin.post(
            path + "/inventory",
            json=dict(op=action, id=d.get("id"), version=d.get("version"), **data),
        )
        assert r.is_success, r.text
        return r.json()

    d = op("start")
    d = op(
        "save",
        d,
        key=next(iter(d["items"])),
        name="A4",
        category="31.40",
        unit="шт.",
        balance=4,
    )
    op("finish", d)
    assert "Верхняя полка" in admin.get(path, params={"category": "31.40"}).text
    for name in ("Box", "Pen"):
        assert admin.post(path + "/move", data=dict(name=name, qty=4)).status_code == 303
    lines = [dict(name="Box", qty=2), dict(name="Pen", qty=5)]
    url = "/api/kiosk/basket"
    def basket(rows):
        return terminal.post(url, json=dict(user_name="Reader", items=rows))

    before = terminal.get("/api/kiosk/items").json()
    assert guest.post(url, json={}).status_code == 401
    assert employee.post(url, json={}).status_code == 403
    assert basket([]).status_code == 422
    assert basket([lines[0], lines[0]]).status_code == 422
    assert basket(lines).status_code == 409
    assert terminal.get("/api/kiosk/items").json() == before
    lines[1]["qty"] = 1.25
    issued = basket(lines)
    assert issued.is_success and issued.json()["count"] == 2
    balances = {r["name"]: r["balance"] for r in terminal.get("/api/kiosk/items").json()}
    assert balances["Box"] == 2 and balances["Pen"] == 2.75
    with sqlite3.connect(database.DB_NAME) as db:
        records = db.execute(
            "SELECT user_name, details FROM audit_log WHERE details LIKE ?",
            (f"Киоск · Выдача №{issued.json()['id']} · %",),
        ).fetchall()
        assert len(records) == 2 and all(r[0]=="Desk" and "Reader" in r[1] for r in records)
    assert admin.patch(perm, json=dict(permissions=["menu.tech_warehouse","tech_warehouse.edit"])).is_success
    assert terminal.get("/kiosk").status_code == 403
    assert terminal.get("/api/kiosk/items").status_code == 403
    assert terminal.get(path).status_code == 200
    assert terminal.get("/").headers["location"] == path
    assert login(terminal, "Desk") == path
    assert admin.patch(perm, json=dict(permissions=[])).is_success
    database.init_db()
    assert login(terminal, "Desk") == "/no-access"
    assert terminal.get(path).status_code == 403
    assert terminal.get("/no-access").status_code == 200
    assert terminal.get("/logout").status_code == 303
    print("OK: guest, menu rights, basket, kiosk role, recipient, reversal, comments, inventory rename")


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    cwd = os.getcwd()
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        try:
            run()
        finally:
            os.chdir(cwd)
