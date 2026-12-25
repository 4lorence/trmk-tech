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

    def serve(route):
        url = urlsplit(route.request.url)
        if url.hostname != "registry.test":
            return route.abort()
        if url.path.startswith("/static/"):
            return route.fulfill(path=ROOT / url.path.lstrip("/"))
        response = client.get(url.path)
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
        page.set_viewport_size(dict(width=1366, height=768))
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
        assert not errors, errors
        browser.close()
    print("OK: registry layout, export, filters, pagination, links, permissions")


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        run()
