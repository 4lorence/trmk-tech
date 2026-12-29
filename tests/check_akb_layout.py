"""Проверка интерфейса АКБ в Chromium с изолированной базой данных."""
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
                      VALUES ('Reader',?,'user','["menu.akb"]')""", (hashed,))
        ref = db.execute("""INSERT INTO batteries(capacity, chemistry, category, quantity, note)
                          VALUES (98765,'LiPO','not_bg_dop',3,?)""", ('Тест "А"',)).lastrowid
    assert client.post("/login", data=dict(username="admin", password="test-only")).status_code == 303

    def serve(route):
        req = route.request
        url = urlsplit(req.url)
        if url.hostname != "akb.test":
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
        url = f"http://akb.test/uchet/akb#bat-{ref}"
        page.add_init_script("localStorage.setItem('app_view_mode', 'true')")
        page.goto(url)
        row = page.locator(f"#bat-{ref}")
        for width in [1859, 1366, 1100, 900, 820, 761, 760, 390, 320]:
            page.set_viewport_size(dict(width=width, height=768))
            assert row.is_visible(), width
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        assert page.is_visible("#akbSort")
        assert page.is_visible("#akbCategory") and not page.is_visible("#akbStats")
        options = page.locator("#akbCategory option").all_text_contents()
        assert len(options) == 6 and all("шт." in name for name in options), options
        assert "Гуманитарная помощь" in options[2]
        page.select_option("#akbCategory", "gum")
        assert page.locator('#akbTable tbody tr:not([data-group="gum"]):visible').count() == 0
        page.select_option("#akbCategory", "")
        order = ["regular", "gum", "dop", "exchange", "not_bg"]

        def groups():
            return page.locator("#akbTable tbody tr").evaluate_all("rows => rows.map(r => r.dataset.group)")

        initial = groups()
        page.select_option("#akbSort", "group")
        assert groups() == sorted(initial, key=order.index)
        page.reload()
        assert page.input_value("#akbSort") == "group"
        assert groups() == sorted(initial, key=order.index)
        page.select_option("#akbSort", "-group")
        assert groups() == sorted(initial, key=order.index, reverse=True)
        page.set_viewport_size(dict(width=1366, height=768))
        page.wait_for_selector("#akbStats")
        assert not any("шт." in name for name in page.locator("#akbCategory option").all_text_contents())
        page.click("[data-sort=group]")
        assert groups() == sorted(initial, key=order.index)
        page.set_viewport_size(dict(width=320, height=768))
        assert page.input_value("#akbSort") == "group"
        page.fill("#searchField", 'тест "а"')
        assert page.locator("#akbTable tbody tr:visible").count() == 1
        page.click(".mobile-filters")
        page.select_option("#akbCategory", "not_bg")
        page.select_option("#akbChem", "LiPO")
        field = row.locator("input[name=quantity]")
        field.fill("17")
        field.press("Enter")
        page.wait_for_selector(f'#bat-{ref}[data-quantity="17"]')
        assert "17 шт." in page.inner_text("#akbTotal")
        assert "admin" in row.locator(".updated").inner_text()
        page.set_viewport_size(dict(width=1366, height=768))
        assert field.input_value() == "17"
        assert not page.locator("#viewToggleBtn").count()
        assert field.is_enabled() and row.locator("select").is_enabled()
        # A second device changes stock while this screen still shows 17.
        api=f"/api/batteries/{ref}"
        assert client.patch(api,json={"quantity":19}).is_success
        field.fill("21")
        field.press("Enter")
        page.wait_for_selector(f'#bat-{ref}[data-quantity="19"]',timeout=2500)
        assert field.input_value()=="19"
        assert db.execute("SELECT quantity FROM batteries WHERE id=?", (ref,)).fetchone()==(19,)
        field.fill("17")
        field.press("Enter")
        page.wait_for_selector(f'#bat-{ref}[data-quantity="17"]')
        page.click("#akbFocus")
        assert not page.is_visible("#drawer")
        page.keyboard.press("Escape")
        page.get_by_role("radio", name="Нет в наличии", exact=True).check()
        assert page.input_value("#akbStock") == "no"
        assert page.is_visible("#noMatch")
        page.click("#akbReset")
        page.click("[data-sort=quantity]")
        row.locator(".row-del").click()
        page.keyboard.press("Escape")
        page.wait_for_selector("#workConfirm",state="detached")
        assert row.is_visible()
        row.locator(".row-del").click()
        page.click("#workAccept")
        page.click(".toast:not(.undo-filter) .toast-btn")
        page.wait_for_selector(f"#bat-{ref}")
        assert db.execute("SELECT quantity,is_deleted FROM batteries WHERE id=?", (ref,)).fetchone() == (17,0)
        page.click(".add-btn")
        page.fill("#newCapacity", "98766")
        page.fill("#newQty", "9")
        page.click("#addBatBtn")
        page.wait_for_selector('[data-capacity="98766"]')
        assert client.patch(api,json={"quantity":-1}).status_code==422
        assert client.patch(api,json={"capacity":0}).status_code==422
        example=dict(capacity=87654,chemistry="LiPO",category="not_bg",quantity=2)
        original=client.post("/api/batteries",json=example).json()["id"]
        old_url=f"/api/batteries/{original}"
        assert client.delete(old_url).is_success
        assert client.patch(old_url,json={"quantity":3}).status_code==404
        assert client.post("/api/batteries",json=example).is_success
        assert client.post(old_url+"/restore").status_code==409
        assert client.get("/api/export/akb").status_code == 200
        assert client.post("/login", data=dict(username="Reader", password="test-only")).status_code == 303
        page.goto(url)
        page.reload()
        assert row.is_visible()
        assert client.patch(f"/api/batteries/{ref}", json={"quantity": 0}).status_code == 403
        assert not page.locator("#akbTable input, #akbTable select, .row-del, .add-btn").count()
        assert not errors, errors
        browser.close()
    db.close()
    print("OK: AKB layout, filters, editing, delete, undo, create, export, permissions")

if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        run()
