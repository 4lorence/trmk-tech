"""Integration checks with test accounts in a disposable SQLite database."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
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
    assert guest.get("/api/dashboard/status").status_code == 401
    assert employee.get("/api/dashboard/status").json() == {"ok": True}
    limited = employee.get("/").text
    assert "Движения за 7 дней" in limited and "Склад ТЭЧ" in limited
    assert all(hidden not in limited for hidden in (
        "/uchet/warehouse", "/registry#new", "/tasks#new", "Приход ·", "Ведомости", "Первая инвентаризация"
    ))
    full = admin.get("/").text
    assert all(link in full for link in ("/registry#new", "/tasks#new", "/uchet/warehouse#new",
                                         "/uchet/tech-warehouse#new", "Первая инвентаризация"))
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
    payload = dict(user_name="Reader", items=lines, request_id="a"*32)
    issued = terminal.post(url, json=payload)
    retry = terminal.post(url, json=payload)
    assert retry.json() == issued.json(), (issued.json(), retry.json())
    resolve = "/api/kiosk/resolve/"
    assert terminal.post(resolve + "a"*32).json()["id"] == issued.json()["id"]
    assert terminal.post(url, json=dict(payload, items=lines[:1])).status_code == 409
    assert employee.post(resolve + "b"*32).status_code == 403
    assert terminal.post(resolve + "b"*32).json()["status"] == "cancelled"
    assert terminal.post(url, json=dict(payload, request_id="b"*32)).status_code == 409
    assert issued.is_success and issued.json()["count"] == 2
    balances = {r["name"]: r["balance"] for r in terminal.get("/api/kiosk/items").json()}
    assert balances["Box"] == 2 and balances["Pen"] == 2.75
    with sqlite3.connect(database.DB_NAME) as db:
        records = db.execute(
            "SELECT user_name, details FROM audit_log WHERE details LIKE ?",
            (f"Киоск · Выдача №{issued.json()['id']} · %",),
        ).fetchall()
        assert len(records) == 2 and all(r[0]=="Desk" and "Reader" in r[1] for r in records)
    # Поиск находит всю выдачу. Две корзины одному человеку не объединяются.
    def history(client, **filters):
        result = client.get(path, params={"tab": "moves", **filters})
        assert result.is_success
        return result.text.split("<tbody>")[1].split("</tbody>")[0]

    number = issued.json()["id"]
    result = history(employee, q="Box")
    receipt = result.split('<details class="issue">')[1].split("</details>")[0]
    assert f"Выдача №{number}" in receipt and "Reader" in receipt
    assert "Pen" in receipt and "Box" in receipt and "1,25 шт." in receipt
    assert "3,25 шт." in receipt and "/delete/" not in receipt
    assert history(admin, q=f"№{number}").count("/delete/") == 2
    next_issue = basket(lines)
    assert next_issue.is_success
    next_number = next_issue.json()["id"]
    assert next_number != number
    assert history(employee, q="Pen").count('class="issue-row"') == 2
    for client in (admin, employee):
        home = client.get("/").text
        assert "Последние действия" not in home and 'class="feed"' not in home
        assert "История движений" in home
    assert "Ведомости" in admin.get("/").text and "Ведомости" not in employee.get("/").text
    with sqlite3.connect(database.DB_NAME) as db:
        db.executemany("INSERT INTO tech_warehouse_moves(category,name,qty) VALUES('основной',?,1)",
                       [(f"Тест {i}",) for i in range(19)])
    first = history(employee, page=1, size="20")
    second = history(employee, page=2, size="20")
    for page, other_page, expected in ((first, second, next_number), (second, first, number)):
        title = f"Выдача №{expected}</strong>"
        assert title in page and title not in other_page
        content = page.split(title)[1].split("</details>")[0]
        assert "Pen" in content and "Box" in content
    # Архивная выдача одной позиции также остаётся в истории.
    assert "Архив" in second and "Paper" in second

    # Две кассы одновременно пытаются забрать последнюю единицу.
    database.init_db()
    assert terminal.post(url, json=payload).json() == issued.json()
    def compete(name, token):
        client = TestClient(app, cookies=terminal.cookies, follow_redirects=False)
        gate.wait(timeout=5)
        return client.post(url, json=dict(user_name="Reader", items=[dict(name=name, qty=1)], request_id=token))
    with ThreadPoolExecutor(max_workers=2) as pool:
        for i, tokens in enumerate([("c"*32, "d"*32), ("e"*32, "e"*32)]):
            gate = Barrier(2)
            jobs = [pool.submit(compete, f"Тест {i}", token) for token in tokens]
            a, b = [job.result() for job in jobs]
            if i == 0:
                assert sorted([a.status_code,b.status_code]) == [200,409]
            else:
                assert a.is_success and a.json() == b.json()
    balances = {r["name"]: r["balance"] for r in terminal.get("/api/kiosk/items").json()}
    assert balances["Тест 0"] == balances["Тест 1"] == 0

    # Имитация базы прежней версии. Строки без известного номера оставляем отдельно.
    with sqlite3.connect(":memory:") as old:
        old.executescript("""
            CREATE TABLE tech_warehouse_moves(id INTEGER PRIMARY KEY, operation TEXT, month_label TEXT);
            INSERT INTO tech_warehouse_moves VALUES
              (1,'out','Киоск (планшет)'), (2,'out','Киоск (планшет)'), (3,'out','Киоск (планшет)');
            CREATE TABLE audit_log(entity_type TEXT, action TEXT, entity_id INTEGER, details TEXT, created_at TEXT);
        """)
        old.executemany("""INSERT INTO audit_log VALUES
            ('tech_warehouse','update',?,'Киоск · Выдача №1 · Получатель Иван — Расход','10.11.2026 15:05')""",
            [(1,), (2,)])
        database.migrate_kiosk_issues(old.cursor())
        database.migrate_kiosk_issues(old.cursor())
        assert old.execute("SELECT issue_id FROM tech_warehouse_moves ORDER BY id").fetchall() == [(1,), (1,), (None,)]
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
