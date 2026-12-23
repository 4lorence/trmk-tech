"""Обновление открытого киоска с настоящим API и временной базой."""
import os
import sqlite3
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright


def run():
    from app import app
    from config import DB_NAME
    from security import pwd_context

    client = TestClient(app, follow_redirects=False)
    db = sqlite3.connect(DB_NAME)

    def receive(name, category="основной"):
        with db:
            db.execute("INSERT INTO tech_warehouse_moves(category,name,qty) VALUES(?,?,5)", (category,name))

    with db:
        db.execute("""INSERT INTO users(username,password_hash,permissions)
                      VALUES ('Desk',?,'["kiosk"]')""", (pwd_context.hash("test-only"),))
        db.execute("INSERT INTO users(username) VALUES('Анна')")
    receive("Кабель")
    assert client.post("/login",data=dict(username="Desk",password="test-only")).headers["location"]=="/kiosk"
    url = "/api/kiosk/items"
    first = client.get(url)
    version = first.headers["x-kiosk-version"]
    tag = first.headers["etag"]
    def poll():
        return client.get(url, headers={"If-None-Match":tag})

    with db:
        db.execute("INSERT INTO unit_moves(name,category,qty) VALUES('Другой склад','ОВ',7)")
    db.execute("UPDATE tech_warehouse_moves SET qty=42")
    db.rollback()
    assert poll().status_code==304
    for sql in [
        "UPDATE tech_warehouse_moves SET qty=6",
        "UPDATE tech_warehouse_moves SET name='Провод'",
        "UPDATE tech_warehouse_moves SET archived=1",
        "DELETE FROM tech_warehouse_moves",
    ]:
        with db:
            db.execute(sql)
        response=poll()
        assert response.status_code==200 and response.headers["etag"]!=tag
        tag=response.headers["etag"]
        assert poll().status_code==304
    receive("Кабель")
    assert poll().json()==first.json()
    fail = False
    unchanged = []

    drop = set()
    posts = []
    def serve(route):
        url = urlsplit(route.request.url)
        if url.hostname != "sync.test":
            return route.abort()
        if fail and url.path == "/api/kiosk/items":
            return route.abort()
        if route.request.method=="POST":
            posts.append(url.path)
            if ("before" in drop and url.path.endswith("/basket")) or ("resolve" in drop and "/resolve/" in url.path):
                return route.abort()
            result = client.post(url.path,json=route.request.post_data_json)
            if "after" in drop and url.path.endswith("/basket"):
                return route.abort()
        else:
            headers = {}
            if "if-none-match" in route.request.headers:
                headers["If-None-Match"]=route.request.headers["if-none-match"]
            result = client.get(url.path+"?"+url.query,headers=headers)
            if result.status_code==304:
                unchanged.append(url.path)
                assert not result.content
                assert result.headers["x-kiosk-version"] == version
                return route.fulfill(status=304,headers={"etag":result.headers["etag"],"X-Kiosk-Version":version})
        route.fulfill(status=result.status_code,content_type=result.headers.get("content-type"),body=result.content,
                      headers={"etag":result.headers["etag"]} if "etag" in result.headers else {})

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        page = browser.new_page(viewport=dict(width=820,height=1100),has_touch=True)
        page.set_default_timeout(3000)
        page.route("**/*",serve)
        # Simulate paused periodic checks. Search and recovery must be independent of polling.
        page.add_init_script("window.setInterval=()=>0")
        page.goto("http://sync.test/kiosk")
        page.click(".item-row")
        page.click(".user-chip")
        page.fill(".stepper input","2")
        assert page.get_attribute('body','data-version') == version
        page.evaluate("document.body.dataset.version='old'")
        page.click("#syncStock")
        page.wait_for_selector('#reloadKiosk')
        page.once('dialog', lambda dialog: dialog.dismiss())
        page.click('#reloadKiosk')
        page.wait_for_selector("#syncStock:enabled")
        assert unchanged and page.is_enabled("#submitBtn")
        assert page.input_value(".stepper input")=="2"
        receive("Новая позиция")
        page.fill("#searchInput","Новая позиция")
        page.wait_for_selector(".item-row")
        assert "Новая позиция" in page.inner_text(".item-row")
        page.select_option("#category","основной")
        page.fill("#searchInput","Новая")
        receive("Новая плата","31.40")
        page.click("#syncStock")
        page.click("#showAllSections")
        assert page.locator(".item-row").count()==2
        fail=True
        page.click("#syncStock")
        page.wait_for_selector("#offline")
        assert page.is_disabled("#submitBtn")
        fail=False
        receive("Новая деталь")
        page.evaluate("window.dispatchEvent(new Event('online'))")
        page.wait_for_selector("#offline",state="hidden")
        assert page.locator(".item-row").count()==3
        assert page.input_value("#searchInput")=="Новая"
        assert page.input_value(".stepper input")=="2" and page.is_enabled("#submitBtn")
        assert "Анна" in page.inner_text("#remaining")
        assert ":" in page.inner_text("#stockTime")
        def issued():
            return db.execute("SELECT qty FROM tech_warehouse_moves WHERE operation='out'").fetchall()
        drop.add("before")
        page.click("#submitBtn")
        page.get_by_text("Списания не было",exact=False).wait_for()
        assert issued()==[] and page.input_value(".stepper input")=="2"
        drop.clear()
        drop.update(["after","resolve"])
        page.click("#submitBtn")
        page.get_by_role("button",name="Проверить",exact=True).wait_for()
        assert issued()==[(2,)] and page.locator("#workspace").evaluate("el=>el.inert")
        page.reload()
        page.get_by_role("button",name="Проверить",exact=True).wait_for()
        drop.clear()
        page.evaluate("window.dispatchEvent(new Event('online'))")
        page.get_by_text("Списано №",exact=False).wait_for()
        assert issued()==[(2,)] and posts.count("/api/kiosk/basket")==2
        page.wait_for_selector(".item-row")
        assert page.is_disabled("#submitBtn") and not page.is_visible("#selectedUser")
        # Run the real timer as well, without touching or reloading the open page.
        live = browser.new_page()
        live.route("**/*",serve)
        live.goto("http://sync.test/kiosk")
        live.wait_for_selector(".item-row")
        receive("Изменение без касания")
        live.get_by_text("Изменение без касания",exact=False).wait_for(timeout=20000)
        browser.close()
    db.close()
    print("OK: live search, filters, manual refresh, reconnect, preserved recipient and basket")


if __name__=="__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        run()
