"""Mobile 2.2: прерванная посередине загрузка HTML, затем запоздалые ответы API."""
import os
import sqlite3
import sys
import tempfile
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event, Thread
from urllib.parse import urlsplit

from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def stream(page, client, path, marker):
    """Отдаём реальную страницу из тестовой БД до marker. Статика доступна сразу."""
    html = client.get(path).content
    cut = html.index(marker.encode())
    resume = Event()

    class Stream(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != path:
                return self.send_error(404)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html[:cut])
            self.wfile.flush()
            resume.wait(15)
            self.wfile.write(html[cut:])

        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Stream) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            page.goto(f"http://127.0.0.1:{server.server_port}" + path, wait_until="commit")
            page.wait_for_selector(".bottom-nav")
            assert page.evaluate("document.readyState") == "loading"
            yield
        finally:
            resume.set()
            page.wait_for_load_state("domcontentloaded")
            server.shutdown()


def run():
    from app import app
    from config import DB_NAME
    from security import pwd_context
    from stock_config import UNIT, TECH

    db = sqlite3.connect(DB_NAME)
    client = TestClient(app, follow_redirects=False)
    reader = TestClient(app, follow_redirects=False)
    password = pwd_context.hash("test-only")
    with db:
        db.execute("UPDATE users SET password_hash=? WHERE role='admin'", (password,))
        db.execute("""INSERT INTO users(username,password_hash,role,permissions)
                      VALUES ('Гость',?,'user','["menu.warehouse","menu.tech_warehouse","warehouse.reports"]')""",
                   (password,))
        for store in (TECH, UNIT):
            db.executemany(f"INSERT INTO {store.moves}(name,category,qty) VALUES(?,?,?)",
                           [(f"Тест {i}", store.categories[0], i + 1) for i in range(24)])
    assert client.post("/login", data=dict(username="admin", password="test-only")).status_code == 303
    assert reader.post("/login", data=dict(username="Гость", password="test-only")).status_code == 303
    sizes = {}
    for store in (TECH, UNIT):
        url = store.path + "/inventory"
        draft = client.post(url, json=dict(op="start")).json()
        sizes[store.code] = len(draft["items"])
        mark = client.post(url, json=dict(op="mark", key=next(iter(draft["items"])),
                                        id=draft["id"], version=draft["version"])).json()
        done = client.post(url, json=dict(op="finish", id=mark["id"], version=mark["version"]))
        assert done.json()["kind"] == "partial"
        # У одного пользователя право на ведомость есть только на обычном складе.
        history = reader.get(store.path + "?tab=moves")
        assert history.status_code == 200 and "Частичная инвентаризация" in history.text
        assert 'id="openInventory"' not in history.text and 'id="addModal"' not in history.text
        assert ('aria-label="Открыть ведомость"' in history.text) == (store == UNIT)
        assert reader.get(store.path + "/reports").status_code == (200 if store == UNIT else 403)
        assert reader.post(url, json=dict(op="start")).status_code == 403

    errors, changes = [], []

    def serve(route):
        req = route.request
        address = urlsplit(req.url)
        if address.hostname not in ("127.0.0.1", "mobile.test"):
            return route.abort()
        if req.is_navigation_request() and address.hostname == "127.0.0.1":
            return route.continue_()
        if req.method != "GET" and address.path != "/api/session/activity":
            changes.append((req.method, address.path))
            return route.abort()
        if address.path.startswith("/static/"):
            return route.fulfill(path=ROOT / address.path.lstrip("/"))
        r = client.get(address.path + "?" + address.query)
        route.fulfill(status=r.status_code, content_type=r.headers.get("content-type"), body=r.content)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        page = browser.new_page(is_mobile=True, has_touch=True, viewport=dict(width=390, height=844),
                                reduced_motion="reduce", service_workers="block")
        page.set_default_timeout(6000)
        page.route("**/*", serve)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto("http://mobile.test/")
        for store in (TECH, UNIT):
            metric = page.locator(f'.metric[href="{store.path}"]')
            assert "Позиций на учёте" in metric.inner_text()
            note = metric.locator(".metric-note").inner_text()
            assert "Частичная сверка" in note and f"Проверено 1 из {sizes[store.code]}" in note, note
        for store in (TECH, UNIT):
            # На записи между нижним меню и заголовком склада оставался пустой экран.
            with stream(page, client, store.path, '<div class="wrap">'):
                start = page.locator(".section-start")
                assert start.is_visible() and start.inner_text().strip()
                assert not page.locator(".page-arrival").count()
            assert not page.is_visible(".section-start") and page.is_visible(".wrap h1")
        for store in (TECH, UNIT):
            for tab in ("", "?tab=moves"):
                with stream(page, client, store.path + tab, '<footer class="stock-footer">'):
                    page.wait_for_selector("tbody tr")
                    page.tap(".mobile-add")
                    page.wait_for_selector("#addModal.show")
                    assert page.evaluate("document.activeElement.id") == "modalName"
                    assert page.get_attribute("#addModal form", "action") == store.path + "/move"
                    page.fill("#modalName", "Несохранённое название")
                assert page.input_value("#modalName") == "Несохранённое название"
                page.tap("#addModal .btn-ghost")
                page.wait_for_selector("#workAccept")
                page.tap("#workAccept")
                page.wait_for_selector("#addModal", state="hidden")
                if not tab:
                    position = page.locator(".stock-tabs").bounding_box()
                else:
                    assert page.locator(".stock-tabs").bounding_box() == position
                    assert "Частичная инвентаризация" in page.inner_text(".count-stamp summary")
                    assert not page.is_visible(".count-stamp p")
                    page.tap(".count-stamp summary")
                    assert "Проверено 1 из" in page.inner_text(".count-stamp p")
                    assert page.get_attribute(".count-stamp a", "href") == store.path + "/reports"
                    page.tap("#stockFilters summary")
                    assert page.is_visible("#stockFilters [name=category]")
                    assert page.evaluate("new FormData(document.getElementById('stockSearch')).get('category')") == "all"

        for path, button, modal in [
            ("/registry", ".reg-actions .btn-primary", "#addModal"),
            ("/uchet/akb", ".add-btn", "#addBatModal"),
            ("/tasks", ".fab", "#taskModal"),
            ("/models", "#newModel", "#editor"),
        ]:
            with stream(page, client, path, "</body>"):
                page.tap(button)
                page.wait_for_selector(button + "[data-waiting]")
            page.wait_for_selector(modal)
            assert not page.locator("[data-waiting]").count()
        with stream(page, client, "/registry", "</body>"):
            page.tap(".reg-actions .btn-primary")
            page.keyboard.press("Escape")
        assert not page.is_visible("#addModal")
        base = "http://mobile.test"
        page.add_init_script("""{
          const request=window.fetch;
          window.fetch=(url,...args)=>url==='/api/admin/overview'
            ? new Promise(resolve=>{window.profiles=()=>resolve(request(url,...args))})
            : request(url,...args);
        }""")
        page.goto(base + "/admin")
        page.wait_for_selector(".admin-jump")
        page.evaluate("document.fonts.ready")
        rows = page.locator(".user-item")
        before = rows.evaluate_all("rows=>rows.map(r=>r.getBoundingClientRect().top)")
        page.evaluate("profiles()")
        page.wait_for_selector(".user-item .aBtn:enabled:not(.list-toggle)")
        page.wait_for_selector("#alerts.checking", state="detached")
        assert rows.evaluate_all("rows=>rows.map(r=>r.getBoundingClientRect().top)") == before
        page.tap(".bottom-nav button")
        assert not page.is_visible("#drawer kbd")
        page.tap('#drawer [onclick="openSearch()"]')
        page.fill("#globalSearchInput", "Тест")
        page.wait_for_selector("#searchResults a")
        # Моделируем клавиатуру, уменьшающую visualViewport без изменения layoutViewport.
        page.evaluate("""() => {
          Object.defineProperty(visualViewport,'height',{value:305});
          visualViewport.dispatchEvent(new Event('resize'));
        }""")
        assert page.locator(".search-header").bounding_box()["y"] < 24
        assert page.locator("#searchResults").evaluate("""n=>n.getBoundingClientRect().bottom<=305 &&
          n.clientHeight>120 && n.scrollHeight>n.clientHeight""")
        page.tap(".search-cancel")
        assert not page.is_visible("#searchModal")
        assert not errors, errors
        assert not changes, changes
        browser.close()
    db.close()
    print("OK: early touches, both stores and history, admin layout, mobile search, no writes")


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        run()
