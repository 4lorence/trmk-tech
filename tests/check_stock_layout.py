"""Два склада в Chromium с независимыми черновиками в тестовой базе."""
import os
import sqlite3
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def run():
    from app import app
    import database
    from security import pwd_context
    from stock_config import UNIT, TECH

    client = TestClient(app, follow_redirects=False)
    db = sqlite3.connect(database.DB_NAME)
    with db:
        hashed = pwd_context.hash("test-only")
        db.execute("UPDATE users SET password_hash=? WHERE role='admin'", (hashed,))
        for store in (UNIT, TECH):
            db.executemany(f"INSERT INTO {store.moves}(name,category,qty) VALUES(?,?,?)",
                           [(f"Бумага для принтера А4 {i}", store.categories[i % 2], i + 1)
                            for i in range(84)])
    assert client.post("/login", data=dict(username="admin", password="test-only")).status_code == 303
    for store, qty in [(UNIT, 71), (TECH, 19)]:
        endpoint = store.path + "/inventory"
        draft = client.post(endpoint, json={"op": "start"}).json()
        response = client.post(endpoint, json=dict(op="save", id=draft["id"], version=draft["version"],
                               name="Черновик", unit="шт.", category=store.categories[0], balance=qty))
        assert response.is_success, response.text

    def snapshot():
        return [db.execute(f"SELECT * FROM {store.counts} WHERE state='draft'").fetchall()
                for store in (UNIT, TECH)]

    before = snapshot()
    assert all(len(rows) == 1 for rows in before)
    database.init_db()

    def serve(route):
        req = route.request
        url = urlsplit(req.url)
        if url.hostname != "stock.test":
            return route.abort()
        if url.path.startswith("/static/"):
            return route.fulfill(path=ROOT / url.path.lstrip("/"))
        response = client.request(req.method, url.path + "?" + url.query, content=req.post_data_buffer,
                                  headers={"content-type": req.headers.get("content-type", "")})
        route.fulfill(status=response.status_code, content_type=response.headers.get("content-type"),
                      body=response.content)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        page = browser.new_page()
        page.set_default_timeout(4000)
        page.route("**/*", serve)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        for store in (UNIT, TECH):
            page.goto("http://stock.test" + store.path)
            page.evaluate("document.documentElement.dataset.theme='light'")
            assert "admin" in page.inner_text("#activeCountBanner")
            assert page.locator(".stock-line").count() == 20
            assert page.is_checked("#dense")
            page.click('[aria-controls="unitTotals"]')
            assert page.is_visible("#unitTotals")
            page.keyboard.press("Escape")
            for width in [1859, 1366, 1100, 1024, 820, 761, 390, 320]:
                page.set_viewport_size(dict(width=width, height=989 if width == 1859 else 768))
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
                if width == 1859:
                    assert page.evaluate("""() => {
                        const table = document.querySelector('.wrap > .table-wrap');
                        return table.clientWidth > 1500 && table.scrollHeight <= table.clientHeight;
                    }""")
                if width > 760:
                    assert page.evaluate("document.querySelector('.stock-footer').getBoundingClientRect().bottom <= innerHeight")
            page.click("#stockFilters summary")
            assert page.is_visible("#stockFilters [name=level]")
            page.click("#viewOptions summary")
            assert not page.is_visible("#stockFilters [name=level]")
            page.keyboard.press("Escape")
            page.set_viewport_size(dict(width=1366, height=768))
            page.fill("#stock-q", "Бумага")
            page.wait_for_selector("#stock-options [role=option]")
            page.fill("#stock-q", "")
            page.locator(".show-card").first.click()
            page.wait_for_selector("#cardBody")
            assert page.is_disabled("#cardName") and page.is_visible("#renameHint")
            page.click("#cardNote")
            page.wait_for_selector(".note-editor textarea")
            page.click(".note-editor[open] [type=button]")
            page.locator(".row-arrow-btn").first.click()
            page.wait_for_selector("#row-menu-0")
            page.locator(".row-arrow-btn").first.click()
            page.click("#openInventory")
            page.wait_for_selector("#countContent")
            page.fill("#countQuery", "Черновик")
            page.wait_for_selector("#countRows .count-row:has-text('Черновик')")
            assert page.inner_text("#countRows .count-row strong") == ("71 шт." if store == UNIT else "19 шт.")
            page.click("#countClose")
            page.reload()
            page.click("#openInventory")
            page.wait_for_selector("#countContent")
            assert page.input_value("#countQuery")=="Черновик"
            page.click("#countResetView")
            assert page.input_value("#countQuery")==""
            page.click("#countNext")
            page.click("#countClose")
            page.click("#openInventory")
            page.wait_for_selector("#countContent")
            assert page.inner_text("#countRange").startswith("2 /")
            page.click("#countClose")
            page.click("#stockSummary summary")
            assert not page.is_visible("#stockSummary b") and page.is_visible("#activeCountBanner")
            page.click("#stockSummary summary")
            page.click("#stockFocus")
            assert page.is_visible("#activeCountBanner") and not page.is_visible("#drawer")
            page.click(".page-next")
            page.wait_for_selector(".stock-footer [aria-current]")
            assert page.inner_text(".stock-footer [aria-current]") == "2"
            page.keyboard.press("Escape")
            assert page.is_visible("#drawer")
            page.click("#viewOptions summary")
            page.uncheck("#dense")
            page.click("#viewOptions summary")
            page.click("#stockFilters summary")
            page.select_option("#stockFilters [name=sort]", "-name")
            page.wait_for_url("**/*sort=-name*")
            assert not page.is_checked("#dense")
            page.click("#pickAll")
            assert "20" in page.inner_text("#copyRows")
            page.click(".stock-tabs a:last-child")
            page.wait_for_selector(".wrap > .table-wrap")
            assert "tab=moves" in page.url
            page.select_option("[name=size]", "50")
            page.wait_for_url("**/*size=50*")
            assert page.input_value("[name=size]") == "50"
            assert page.is_visible("#activeCountBanner")
            assert before == snapshot()
        for store, width in [(UNIT, 390), (TECH, 1366)]:
            # Завершаем проверку сохранности черновиков до отмены тестовых сессий.
            endpoint = store.path + "/inventory"
            draft = client.post(endpoint, json={"op": "start"}).json()
            assert client.post(endpoint, json=dict(op="cancel", id=draft["id"], version=draft["version"])).is_success
            page.set_viewport_size(dict(width=width, height=800))
            page.goto("http://stock.test" + store.path + "?size=20&sort=name")
            first = page.locator(".show-card").first
            old = first.inner_text()
            first.click()
            page.wait_for_selector("#cardName")
            assert page.input_value("#cardName") == old
            page.fill("#cardName", "Ящик № 999")
            page.click("#cardForm button")
            page.click("#workAccept")
            page.wait_for_selector(".stock-line.changed")
            assert page.inner_text(".stock-line.changed .show-card") == "Ящик № 999"
            assert int(page.inner_text(".stock-footer [aria-current]")) > 1
            assert not page.evaluate("document.documentElement.scrollWidth > innerWidth")
        assert not errors, errors
        browser.close()
    db.close()
    print("OK: stock layout, navigation, independent preferences and preserved drafts")


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        run()
