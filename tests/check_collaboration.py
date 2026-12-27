"""Совместное редактирование и адресаты. Только изолированная база и локальные HTTP-запросы."""
import os
import sqlite3
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def run():
    from app import app
    import database
    from security import pwd_context, staff_names

    db = sqlite3.connect(database.DB_NAME)
    db.row_factory = sqlite3.Row
    hashed = pwd_context.hash("test-only")

    def add_user(name, permissions='["menu.registry","menu.tasks"]', password=hashed):
        return db.execute("INSERT INTO users(username,password_hash,permissions) VALUES(?,?,?)",
                          (name, password, permissions)).lastrowid

    def sign(name):
        client = TestClient(app, follow_redirects=False)
        assert client.post("/login", data={"username": name, "password": "test-only"}).status_code == 303
        return client

    def one(sql, args=()):
        return db.execute(sql, args).fetchone()[0]

    with db:
        db.execute("UPDATE users SET password_hash=? WHERE role='admin'", (hashed,))
        uid = add_user("Ирина")
        editor = add_user("Олег", '["menu.registry","items.edit","menu.tasks"]')
        add_user("Без задач", '["menu.registry"]')
        add_user("Планшет", '["menu.tasks","kiosk"]')
        add_user("Без пароля", password="")
        hidden, blocked = add_user("Скрыт"), add_user("Заблокирован")
        db.execute("INSERT INTO admin_profiles(uid,show_tasks) VALUES(?,0)", (hidden,))
        db.execute("INSERT INTO admin_profiles(uid,blocked) VALUES(?,?)", (blocked, int(time.time())+600))
    assert set(staff_names(db, "tasks")) == {"admin", "Ирина", "Олег"}
    admin, other = sign("admin"), sign("Олег")
    for name in ("Без задач", "Планшет", "Скрыт", "Заблокирован", "Без пароля", "Нет"):
        assert admin.post("/api/tasks", json=dict(title="Тест", assigned_to=name)).status_code == 422
    assert other.post("/api/tasks", json=dict(title="Тест", assigned_to="Ирина")).status_code == 403
    assert one("SELECT COUNT(*) FROM tasks") == 0
    assert other.post("/api/tasks", json=dict(title="Себе")).is_success

    purchase = dict(title="Кабель", quantity="10 шт.", urgency="Средняя", created_by="Ирина", customer_uid=uid)
    item = admin.post("/api/items", json=purchase).json()["id"]
    path = "/api/items/" + str(item)
    assert one("SELECT uid FROM purchase_owners WHERE item_id=?", (item,)) == uid

    def changed():
        return tuple(db.execute("SELECT quantity,comment FROM items WHERE id=?", (item,)).fetchone())

    def page(browser, client, width):
        def serve(route):
            req = route.request
            address = urlsplit(req.url)
            if address.hostname != "work.test":
                return route.abort()
            if address.path.startswith("/static/"):
                return route.fulfill(path=ROOT / address.path.lstrip("/"))
            r = client.request(req.method, address.path+"?"+address.query, content=req.post_data_buffer,
                               headers={"content-type": req.headers.get("content-type", "")})
            route.fulfill(status=r.status_code, body=r.content, headers=dict(r.headers))

        p = browser.new_page(viewport={"width": width, "height": 800}, reduced_motion="reduce")
        p.set_default_timeout(5000)
        p.route("**/*", serve)
        p.goto("http://work.test/registry")
        return p

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        left, right = page(browser, admin, 1366), page(browser, other, 390)

        def edit():
            for p in (left, right):
                p.reload()
                if p is right:
                    p.locator("#mobileCards .req-more").first.click()
                    p.locator("#requestBody").get_by_role("button", name="Редактировать").click()
                else:
                    p.locator('button[title="Редактировать"]:visible').first.click()
                p.wait_for_selector("#editQuantity")

        def save(p, status=200):
            with p.expect_response("**" + path) as result:
                p.click("#editSubmitBtn")
            assert result.value.status == status
            if status == 200:
                p.wait_for_selector("#editModal", state="hidden")

        edit()
        left.fill("#editQuantity", "50 шт.")
        right.fill("#editComment", "Синий")
        save(left)
        save(right)
        assert changed() == ("50 шт.", "Синий")
        edit()
        left.fill("#editQuantity", "60 шт.")
        right.fill("#editQuantity", "70 шт.")
        right.fill("#editComment", "Белый")
        save(left)
        save(right, 409)
        assert changed() == ("60 шт.", "Синий")
        assert "60 шт." in right.inner_text("#editConflicts") and "70 шт." in right.inner_text("#editConflicts")
        assert right.is_disabled("#editSubmitBtn")
        right.click('#editConflicts button:has-text("У меня")')
        # Пока выбирали, количество снова изменилось.
        assert admin.patch(path, json={"quantity": "80 шт.", "previous": {"quantity": "60 шт."}}).is_success
        save(right, 409)
        right.click('#editConflicts button:has-text("В заявке")')
        save(right)
        assert changed() == ("80 шт.", "Белый")

        with left.expect_response("**/api/items/customers*"):
            left.evaluate("openAddModal()")
        left.select_option("#userSelect", "Ирина")
        left.fill("#itemTitle", "Новая заявка")
        left.fill("#itemQuantity", "3 шт.")
        left.click("#submitBtn")
        left.wait_for_selector("#addModal", state="hidden")
        assert one("SELECT uid FROM purchase_owners JOIN items ON items.id=item_id WHERE title='Новая заявка'") == uid

        left.goto("http://work.test/tasks")
        left.click(".fab")
        left.fill("#taskTitle", "Проверка партии")
        left.select_option("#taskAssign", "Олег")
        with db:
            db.execute("UPDATE users SET permissions='[]' WHERE id=?", (editor,))
        left.click("#taskSubmit")
        left.wait_for_selector("#assignError:not(:empty)")
        assert left.input_value("#taskTitle") == "Проверка партии"
        assert not left.input_value("#taskAssign")
        assert "Олег" not in left.inner_text("#taskAssign")
        left.select_option("#taskAssign", "Ирина")
        left.click("#taskSubmit")
        left.wait_for_selector("#taskModal", state="hidden")
        assert one("SELECT assigned_to FROM tasks WHERE title='Проверка партии'") == "Ирина"
        browser.close()

    assert admin.patch(path, json={"quantity": "  "}).status_code == 422
    assert admin.patch(path, json={"title": "Старая форма", "quantity": "3"}).status_code == 409
    assert admin.patch(path + "/status", json={"status": "archived", "previous": "purchased"}).status_code == 409
    profile = dict(username="Марина", role="user", tasks=True, kiosk=True, registry=True)
    assert admin.patch(f"/api/admin/users/{uid}/profile", json=profile).is_success
    with db:
        new = add_user("Ирина")
    database.init_db()
    assert admin.post("/api/items", json=purchase).status_code == 422
    assert admin.post("/api/tasks", json=dict(title="Устарело", assigned_to="Ирина", assigned_uid=uid)).status_code == 422
    assert admin.patch(path + "/status", json={"status": "purchased", "previous": "active"}).is_success
    assert one("SELECT created_by FROM items WHERE id=?", (item,)) == "Ирина"
    assert one("SELECT target_uid FROM notification_events WHERE kind='purchase_status'") == uid
    for name, count in (("Ирина", 0), ("Марина", 1)):
        events = sign(name).get("/api/notifications").json()["items"]
        assert sum(event["kind"] == "purchase_status" for event in events) == count
    assert admin.delete(path).is_success
    assert admin.patch(path, json={"title": "После удаления"}).status_code == 404
    assert admin.patch(path+"/status", json={"status": "active"}).status_code == 404
    assert admin.post(path+"/restore").is_success
    assert admin.patch(path, json={"created_by": "Марина", "customer_uid": uid}).is_success
    assert admin.patch(path, json={"created_by": "Ирина", "customer_uid": new}).is_success
    assert admin.patch(path+"/status", json={"status": "active"}).is_success
    assert one("SELECT target_uid FROM notification_events WHERE kind='purchase_status' ORDER BY id DESC") == new
    assert one("PRAGMA integrity_check") == "ok"
    db.close()
    print("OK: two editors, field conflicts, stale pages, task permissions, rename and reused username")


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        run()
