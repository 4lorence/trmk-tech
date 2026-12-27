"""Реестр закупок в Chromium с изолированной базой данных."""
import io
import os
import sqlite3
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def run():
    from app import app
    import database
    from security import pwd_context

    client = TestClient(app, follow_redirects=False)
    with sqlite3.connect(database.DB_NAME) as db:
        hashed = pwd_context.hash("test-only")
        db.execute("UPDATE users SET password_hash=? WHERE role='admin'", (hashed,))
        db.execute("""INSERT INTO users(username,password_hash,role,permissions)
                      VALUES ('Reader',?,'user','["menu.registry"]')""", (hashed,))
        db.executemany("""INSERT INTO items(title,quantity,urgency,status,created_by,created_at,comment)
                          VALUES(?,?,?,'active','Анна','20.12.2026 10:00','Тест')""",
                       [(f"Бумага А4 {i}", "2 шт.", "Средняя" if i % 2 else "Срочно")
                        for i in range(84)])
    assert client.post("/login", data=dict(username="admin", password="test-only")).status_code == 303
    export = client.get("/api/export/items", params=dict(q="бумага", urgency="Срочно"))
    sheet = load_workbook(io.BytesIO(export.content)).active
    assert [row[1] for row in sheet.values if isinstance(row[0], int)] == [
        f"Бумага А4 {i}" for i in range(82, -1, -2)
    ]

    tag = client.get("/api/items").headers["etag"]
    poll = {"if-none-match": tag}
    assert client.get("/api/items", headers=poll).status_code == 304
    with sqlite3.connect(database.DB_NAME) as db:
        db.execute("UPDATE items SET is_deleted=1 WHERE id=1")
        db.rollback()
        assert client.get("/api/items", headers=poll).status_code == 304
        for deleted, count in [(1, 83), (0, 84)]:
            db.execute("UPDATE items SET is_deleted=? WHERE id=1", (deleted,))
            db.commit()
            fresh = client.get("/api/items", headers=poll)
            assert fresh.status_code == 200 and len(fresh.json()) == count
            assert fresh.headers["etag"] != poll["if-none-match"]
            poll["if-none-match"] = fresh.headers["etag"]

    def serve(route):
        url = urlsplit(route.request.url)
        if url.hostname != "registry.test":
            return route.abort()
        if url.path.startswith("/static/"):
            return route.fulfill(path=ROOT / url.path.lstrip("/"))
        response = client.get(url.path, headers={"if-none-match":route.request.headers.get("if-none-match", "")})
        if url.path == "/api/items":
            return route.fulfill(status=response.status_code, headers={"etag":response.headers["etag"]},
                                 content_type="application/json", body=response.content)
        route.fulfill(status=response.status_code, content_type=response.headers.get("content-type"),
                      body=response.content)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        page = browser.new_page()
        page.set_default_timeout(4000)
        page.route("**/*", serve)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto("http://registry.test/registry")
        page.wait_for_selector("#pcTableBody tr")
        page.evaluate("window.originalRow = document.querySelector('#pcTableBody tr')")
        with page.expect_response("**/api/items") as poll_result:
            page.evaluate("loadItems(true)")
        assert poll_result.value.status == 304
        assert page.evaluate("originalRow.isConnected")
        page.route("**/api/items", lambda route: route.abort(), times=1)
        page.evaluate("loadItems(true)")
        assert page.is_visible("#registrySync button") and page.evaluate("originalRow.isConnected")
        page.click("#registrySync button")
        page.wait_for_selector("#registrySync", state="hidden")
        with sqlite3.connect(database.DB_NAME) as db:
            db.execute("UPDATE items SET comment='Изменено' WHERE id=84")
        page.evaluate("loadItems(true)")
        assert page.evaluate("itemsData[0].comment === 'Изменено'")
        for width in [1859, 1366, 1100, 1024, 820, 761, 390, 320]:
            page.set_viewport_size(dict(width=width, height=768))
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
            if width > 760:
                assert page.evaluate("""() => {
                    const table = document.querySelector('.table-wrap');
                    return table.scrollWidth <= table.clientWidth &&
                        document.querySelector('.reg-footer').getBoundingClientRect().bottom <= innerHeight;
                }"""), width
            else:
                assert page.locator("#mobileCards .card").first.is_visible()
                assert page.locator("#mobileCards .req-more").first.bounding_box()["height"] <= 48
        before_cancel = client.get("/api/items").headers["etag"]
        deletions = []
        page.on("request", lambda r: deletions.append(r.url) if r.method == "DELETE" else None)
        page.locator("#mobileCards .req-more").first.click()
        page.click("#requestBody .btn-danger")
        page.wait_for_selector("#workConfirm[open]")
        page.click('#workConfirm [value="cancel"]')
        page.wait_for_selector("#workConfirm", state="detached")
        assert not deletions and client.get("/api/items").headers["etag"] == before_cancel
        page.locator("#mobileCards .req-meta").first.click()
        page.click("#requestInfo form button")
        page.set_viewport_size(dict(width=1366, height=768))
        page.fill("#searchField", "несуществующая позиция")
        assert "сбросьте фильтры" in page.inner_text("#noDataDesktop")
        page.fill("#searchField", "")
        page.check("#choosePage")
        page.click('#pages [aria-label="Далее"]')
        assert page.inner_text("#tgCount") == "20"
        page.select_option("#priority", "Срочно")
        assert page.inner_text("#rangeInfo") == "Показано 1–20 из 42"
        page.fill("#searchField", "бумага а4 82")
        assert page.locator("#pcTableBody tr").count() == 1
        page.reload()
        page.wait_for_selector("#pcTableBody tr")
        assert page.input_value("#priority")=="Срочно" and page.locator("#pcTableBody tr").count()==1
        page.click("#clearFilters")
        page.click(".undo-filter .toast-btn")
        assert page.input_value("#searchField")=="бумага а4 82"
        page.click("#clearFilters")
        page.click("#sortName")
        assert page.locator("#pcTableBody .request-name").first.inner_text() == "Бумага А4 0"
        page.click("#focusTable")
        assert not page.is_visible("#drawer")
        page.keyboard.press("Escape")
        assert page.is_visible("#drawer")
        page.select_option("#pageSize", "50")
        page.reload()
        page.wait_for_selector("#pcTableBody tr")
        assert page.locator("#pcTableBody tr").count() == 50
        page.eval_on_selector(".table-wrap","el=>el.scrollTop=432")
        page.reload()
        page.wait_for_function("document.querySelector('.table-wrap').scrollTop > 400")
        page.goto("http://registry.test/registry#item-1")
        page.wait_for_selector("#item-1")
        assert client.post("/login", data=dict(username="Reader", password="test-only")).status_code == 303
        page.goto("http://registry.test/registry")
        page.wait_for_selector("#pcTableBody tr")
        assert page.locator("#pcTableBody tr").count() == 20
        assert not page.locator("#pcTableBody :is(select,.btn)").count()
        page.set_viewport_size(dict(width=390, height=800))
        page.locator("#mobileCards .req-more").first.click()
        assert page.is_visible("#requestInfo") and not page.locator("#requestBody button").count()
        assert not page.locator("#mobileCards select").count()
        assert not errors, errors
        browser.close()
    print("OK: registry layout, export, filters, pagination, links, permissions")


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        run()
