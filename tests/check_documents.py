"""Проверка документов в Chromium с изолированной базой данных."""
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

    client = TestClient(app, follow_redirects=False)
    db = sqlite3.connect(database.DB_NAME)
    with db:
        hashed = pwd_context.hash("test-only")
        db.execute("UPDATE users SET password_hash=? WHERE role='admin'", (hashed,))
        db.execute("""INSERT INTO users(username,password_hash,role,permissions)
                      VALUES ('Reader',?,'user','["menu.documents","docs.view"]')""", (hashed,))
    assert client.post("/login", data=dict(username="admin", password="test-only")).status_code == 303

    def serve(route):
        req = route.request
        url = urlsplit(req.url)
        if url.hostname != "doc.test":
            return route.abort()
        if url.path.startswith("/static/") and not url.path.startswith("/static/uploads/"):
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
        url = "http://doc.test/documents"
        page.goto(url)
        page.click("#addRow")
        cell = page.locator(".cell-input").nth(2)
        page.route("**/api/documents/rows/*", lambda route: route.abort(), times=1)
        cell.fill("Тестовая запись")
        cell.press("Enter")
        page.wait_for_selector("#retrySave")
        page.select_option("#docSection", "avans")
        assert page.input_value("#docSection") == "vto_8"
        page.click("#retrySave")
        page.wait_for_function("document.querySelector('#saveState').textContent === 'Сохранено'")
        page.reload()
        assert cell.input_value() == "Тестовая запись"
        for width in [1859, 1366, 1100, 900, 820, 761, 760, 390, 320]:
            page.set_viewport_size(dict(width=width, height=768))
            assert cell.is_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        page.set_viewport_size(dict(width=1366, height=768))
        page.fill("#docSearch", "не найдено")
        assert page.is_visible("#emptyDoc")
        page.fill("#docSearch", "тест")
        assert cell.is_visible()
        page.click("#docFocus")
        assert not page.is_visible("#drawer")
        page.keyboard.press("Escape")
        assert page.is_visible("#drawer")
        handle = page.locator(".resizer").first.bounding_box()
        page.mouse.move(handle["x"]+2, handle["y"]+5)
        page.mouse.down()
        page.mouse.move(handle["x"]+55, handle["y"]+5)
        page.mouse.up()
        page.wait_for_selector("#resetWidths")
        assert not db.execute("SELECT * FROM document_schemas").fetchall()
        page.click("#editSchema")
        page.locator("#schemaCols .doc-delete").last.click()
        page.click("#saveSchema")
        page.click("#workConfirm [value=cancel]")
        assert page.is_visible("#schemaModal")
        assert not db.execute("SELECT * FROM document_schemas").fetchall()
        page.click("#cancelSchema")
        page.click("#workAccept")
        page.click("#editSchema")
        page.locator(".col-name").nth(2).fill("Название")
        page.click("#saveSchema")
        page.wait_for_selector('input[aria-label="Название"]')
        assert cell.input_value() == "Тестовая запись"
        page.select_option("#docSection", "vto_25_2")
        page.wait_for_selector("#mainTable th:nth-child(12)")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.select_option("#docSection", "avans")
        page.wait_for_selector("#filesGrid")
        page.set_input_files("#fileInput", [
            dict(name="Образец.pdf", mimeType="application/pdf", buffer=b"%PDF-1.4"),
            dict(name="Ошибка.txt", mimeType="text/plain", buffer=b"test")])
        page.wait_for_selector(".file-card")
        assert page.locator(".file-card").count() == 1
        assert "Ошибка.txt" in page.inner_text("#toasts")
        page.click("#docView")
        page.select_option("#fileType", "image")
        assert page.is_visible("#emptyDoc")
        page.select_option("#fileType", "pdf")
        page.once("dialog", lambda dialog: dialog.accept("Копия.pdf"))
        page.click(".rename")
        page.wait_for_selector(".file-name:has-text('Копия.pdf')")
        for width in [390, 320]:
            page.set_viewport_size(dict(width=width, height=720))
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.click("#docView")
        assert page.locator(".file-name").inner_text() == "Копия.pdf"
        assert client.post("/login", data=dict(username="Reader", password="test-only")).status_code == 303
        page.reload()
        page.wait_for_selector(".file-card")
        assert not page.is_visible("#upload")
        assert not page.locator(".rename,.file-card .doc-delete").count()
        page.click("#treeToggle")
        page.fill("#sectionFilter", "форма № 8")
        page.evaluate("""() => {
            Object.defineProperty(visualViewport,'height',{value:325});
            visualViewport.dispatchEvent(new Event('resize'));
        }""")
        page.wait_for_function("document.getElementById('sectionPicker').getBoundingClientRect().bottom<=325")
        page.click('#sectionPicker a[href="#vto_8"]')
        page.wait_for_selector("#mainTable")
        assert "Тестовая запись" in page.inner_text("#mainTable")
        assert not page.locator(".cell-input,#mainTable .doc-delete").count()
        assert not page.is_visible("#addRow")
        assert not errors, errors
        browser.close()
    db.close()
    print("OK: documents, retry, layout, local widths, schema, uploads, rename, permissions")

if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        run()
