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
        uid = db.execute("SELECT id FROM users WHERE username='Desk'").fetchone()[0]

    def login(client, name):
        return client.post(
            "/login", data=dict(username=name, password="test-only")
        ).headers["location"]

    assert login(admin, "admin") == "/"
    assert login(employee, "Reader") == "/"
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
    assert admin.patch(perm, json=dict(permissions=["tech_warehouse.edit"])).is_success
    assert terminal.get("/kiosk").status_code == 403
    assert terminal.get("/api/kiosk/items").status_code == 403
    assert terminal.get(path).status_code == 200
    assert terminal.get("/logout").status_code == 303
    print("OK: kiosk role, recipient, reversal, comments, inventory rename")


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    cwd = os.getcwd()
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        try:
            run()
        finally:
            os.chdir(cwd)
