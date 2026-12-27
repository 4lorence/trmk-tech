"""PR 47. Temporary SQLite only. No live data, devices or background jobs."""
import io
import json
import logging
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlsplit

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SESSION = "/api/session/activity"
DOCS = "/api/documents/"
ARTICLE = "/api/info/articles/1"
TASK = "/api/tasks/1"


def prepare(db, app):
    from security import pwd_context
    password = pwd_context.hash("test-only")
    with db:
        db.execute("UPDATE users SET password_hash=? WHERE username='admin'", (password,))
        for name, rights in {
            "Editor": ["menu.info", "info.view", "info.edit", "menu.documents", "docs.view", "docs.edit"],
            "Viewer": ["menu.info", "info.view", "menu.documents", "docs.view"],
            "Terminal": ["kiosk"],
            "Screen": ["menu.printers", "printers.camera"],
            "Operator": ["menu.printers", "printers.manage"],
        }.items():
            db.execute("INSERT INTO users(username,password_hash,permissions) VALUES(?,?,?)",
                       (name, password, json.dumps(rights)))
        db.execute("""INSERT INTO info_articles(title,content,author,created_at,updated_at)
                      VALUES('Правила','Исходный текст','admin','2026','2026')""")
        db.execute("""INSERT INTO tasks(title,created_by,assigned_to,user_note)
                      VALUES('Сверка','admin','admin','Старое')""")

    def login(username="admin"):
        client = TestClient(app, follow_redirects=False)
        assert client.post("/login", data=dict(username=username, password="test-only")).status_code == 303
        return client
    return login


def editing(admin, editor, viewer):
    previous = {k: v for k, v in admin.get(ARTICLE).json().items() if k in ("category","content","title")}
    assert admin.patch(ARTICLE, json=dict(content="Новая инструкция", previous=previous)).is_success
    assert editor.patch(ARTICLE, json={**previous, "previous": previous, "title": "Склад"}).is_success
    data = admin.get(ARTICLE).json()
    assert data["content"] == "Новая инструкция" and data["title"] == "Склад"
    assert editor.patch(ARTICLE, json=dict(content="Параллельная",previous=previous)).status_code == 409
    assert editor.patch(ARTICLE, json=dict(content="Старая вкладка")).status_code == 409
    assert viewer.get(ARTICLE+"/versions").status_code == 403
    versions = editor.get(ARTICLE+"/versions").json()
    assert len(versions) == 2
    assert editor.get(ARTICLE+"/versions", params={"version": versions[-1]["id"]}).json() == previous
    second = admin.post("/api/info/articles", json=previous).json()["id"]
    path = "/api/info/articles/"+str(second)
    assert editor.get(path+"/versions", params={"version": versions[0]["id"]}).status_code == 404
    def latest():
        return admin.get(path).json()["delete_version"]

    def remove(before):
        return admin.request("DELETE", path, json=dict(previous=before)).status_code

    assert admin.delete(path).status_code == 409
    ver = latest()
    assert admin.post(path+"/comments", json={"text":"Сверено"}).is_success
    assert remove(ver) == 409
    ver = latest()
    assert editor.post(path+"/upload", files={"file":("test.txt",b"OK")}).is_success
    assert remove(ver) == 409
    attached = Path("static/uploads/info")/admin.get(path).json()["files"][0]["filename"]
    assert attached.read_bytes() == b"OK"
    assert remove(latest()) == 200 and not attached.exists()
    assert admin.post(path+"/comments", json={"text":"Опоздал"}).status_code == 404
    assert editor.post(path+"/upload", files={"file":("late.txt",b"late")}).status_code == 404
    assert not list(attached.parent.iterdir())
    assert editor.patch(path, json=dict(title="Удалена",previous=previous)).status_code == 404
    assert admin.patch(TASK, json=dict(user_note="Новая", previous_note="Старое")).is_success
    assert admin.patch(TASK, json=dict(user_note="Замена", previous_note="Старое")).status_code == 409
    assert admin.patch(TASK, json=dict(user_note="Замена")).status_code == 409
    assert admin.patch(TASK, json=dict(status="progress")).is_success
    assert admin.get("/api/tasks").json()[0]["user_note"] == "Новая"
    assert admin.delete(TASK).status_code == 409
    assert admin.request("DELETE", TASK, json={"previous":{"user_note":"Новая","status":"todo"}}).status_code == 409


def documents(db, admin, editor, viewer):
    import database
    from document_tools import purge_expired_rows, TRASH_SECONDS
    table = DOCS+"vto_8/rows"
    trash = DOCS+"row-trash"
    row = editor.post(table, json={"data":{"Наименование":"Первая запись"}}).json()
    path = DOCS+"rows/"+str(row["id"])
    new = {**row["data"], "Наименование":"Накладная № 18"}
    assert editor.patch(path, json=dict(data=new,previous=row["data"])).is_success
    def remove(data):
        return admin.request("DELETE", path, json=dict(previous=data))
    assert admin.delete(path).status_code == 409
    assert remove(row["data"]).status_code == 409
    assert admin.get(table).json()[0]["data"] == new
    assert admin.get(trash).json() == []
    removed = remove(new).json()["trash_id"]
    assert admin.get(table).json() == []
    assert remove(new).status_code == 404
    restore = trash+f"/{removed}/restore"
    database.init_db()
    assert admin.get(trash).json()[0]["data"] == new
    for other in (editor,viewer):
        assert other.get(trash).status_code == other.post(restore).status_code == 403
    assert admin.post(restore).is_success and admin.post(restore).status_code == 404
    assert admin.get(table).json()[0]["id"] == row["id"]
    assert admin.get(table).json()[0]["data"] == new
    assert len(admin.get(path+"/history", params={"field":"Наименование"}).json()) == 2
    # Undoing a pasted range uses a different deletion route.
    cols = [c["name"] for c in admin.get(DOCS+"schema").json()["vto_8"]["cols"]]
    result = admin.post(DOCS+"vto_8/range", json=dict(columns=cols, rows=[
        dict(id=row["id"],previous=new,remove=True,data={})]))
    assert result.is_success and admin.post(restore).status_code == 404
    latest, = admin.get(trash).json()
    assert latest["id"] != removed
    with db:
        db.execute("UPDATE doc_row_trash SET deleted_at=?", (int(time.time())-TRASH_SECONDS-1,))
    assert not admin.get(trash).json()
    assert admin.post(trash+f"/{latest['id']}/restore").status_code == 404
    with db:
        purge_expired_rows(db)
    assert not db.execute("SELECT 1 FROM doc_row_trash").fetchone()

    # A renamed column must remain visible after restoring the old row.
    row = editor.post(table, json={"data":{"Наименование":"Перенос"}}).json()
    path = DOCS+"rows/"+str(row["id"])
    tid = remove(row["data"]).json()["trash_id"]
    schema = admin.get(DOCS+"schema").json()["vto_8"]["cols"]
    def rename(previous, new):
        fields = [dict(col, originalName=col["name"],
                       name=new if index==2 else col["name"]) for index,col in enumerate(previous)]
        assert admin.post(DOCS+"vto_8/schema",json=dict(previous=previous,schema=fields)).is_success
    rename(schema, "Описание")
    assert admin.post(trash+f"/{tid}/restore").is_success
    changed = admin.get(table).json()[0]
    assert changed["data"]["Описание"] == "Перенос"
    rename(admin.get(DOCS+"schema").json()["vto_8"]["cols"], "Наименование")
    assert remove(admin.get(table).json()[0]["data"]).is_success


def counts(db, admin, terminal):
    import database
    from inventory import snapshot, count_summary
    from stock_config import UNIT, TECH
    for store in (UNIT, TECH):
        other = TECH if store == UNIT else UNIT
        with db:
            db.executemany(f"INSERT INTO {store.moves}(name,category,qty) VALUES(?,?,?)",
                           [("Кабель",store.categories[0],10),("Лента",store.categories[0],20)])
            # Immutable earlier records, one complete and one without a checklist.
            for payload, stamp in [
                    (dict(items={"a":{}},checked=["a"]), "01.01.2026 10:00"),
                    (dict(items={"a":{}}), "02.01.2026 10:00")]:
                db.execute(f"INSERT INTO {store.counts}(owner,state,finished,payload) VALUES(1,'done',?,?)",
                           (stamp, json.dumps(payload)))
        database.init_db()
        prior = count_summary(db, other)
        assert count_summary(db, store)["full"] == "01.01.2026 10:00"

        def post(op, draft=None, status=200, **args):
            data = dict(op=op, **args)
            if draft:
                data.update(id=draft["id"],version=draft["version"])
            reply = admin.post(store.path+"/inventory",json=data)
            assert reply.status_code == status, reply.text
            return reply.json()

        d = post("start")
        before = snapshot(db,store)
        post("finish",d,409)
        assert post("start") == d and snapshot(db,store) == before
        k = next(i for i,row in d["items"].items() if row["name"] == "Кабель")
        d = post("save",d,key=k,**dict(d["items"][k],balance=9))
        d = post("mark",d,key=k)
        other_key = next(i for i in d["items"] if i != k)
        d = post("mark",d,key=other_key)
        post("finish",d,409)
        d = post("undo",d)
        d = post("mark",d,key=k)
        res = post("finish",d)
        assert res["kind"] == "partial" and res["verified"] == 1
        status = count_summary(db,store)
        assert status["full"] == "01.01.2026 10:00" and "Проверено 1 из" in status["caption"]
        assert status["caption"] in admin.get(store.path+"?tab=moves").text
        assert "частичная сверка" in admin.get(store.path+"/reports").text
        sheet = load_workbook(io.BytesIO(admin.get(store.path+"/reports?xlsx=true").content)).active
        assert sheet["H4"].value == "Проверка" and "Проверено 1 из" in sheet["A3"].value
        if store == TECH:
            info = terminal.get("/api/kiosk/inventory").json()
            assert info["finished"] == status["full"] and info["caption"] == status["caption"]
            assert terminal.get("/api/kiosk/items").headers["x-inventory-date"] == status["full"]
        assert count_summary(db, other) == prior
        assert next(row for row in snapshot(db,store).values() if row["name"]=="Кабель")["balance"] == 9
        if store == TECH:
            d = post("start")
            for key in d["items"]:
                d = post("mark",d,key=key)
            res = post("finish",d)
            assert res["kind"] == "full" and count_summary(db,store)["full"] == res["finished"]
            assert "Данные склада актуальны" in admin.get(store.path+"?tab=moves").text


def stream_session(db, admin):
    """Streaming frames must not renew an unattended session."""
    import asyncio
    from unittest.mock import mock_open
    import websockets.asyncio.client

    with db:
        db.execute("""INSERT INTO farm_printers(name,host,serial,enabled,camera_preview,access_cipher)
                      VALUES('Макет','printer.invalid','Demo',1,1,'test')""")
    # Local stand-in only. No camera, secrets or network required.
    class Source:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def send(self, message):
            pass

        async def __aiter__(self):
            yield b"preview"
            await asyncio.Event().wait()

    config = json.dumps({"streams":{"printer_1":"rtsps://bblp:demo@printer.invalid:322/streaming/live/1"}})
    with patch("routers.printers.open", mock_open(read_data=config)), \
         patch("printer_secrets.decrypt",return_value="demo"), \
         patch.object(websockets.asyncio.client,"connect",return_value=Source()), \
         patch("routers.printers.SESSION_CHECK_INTERVAL",0.15):
        with admin.websocket_connect("/api/printers/1/camera/ws",
                                     headers={"origin":"http://testserver"}) as ws:
            assert ws.receive_bytes() == b"preview"
            with db:
                db.execute("UPDATE admin_sessions SET seen=seen-1000 WHERE uid=1")
            assert ws.receive()["type"] == "websocket.close"


def sessions(db, admin, login):
    import security
    cfg = dict(admin.get("/api/admin/overview").json()["settings"], idle=15, keep_farm=True, keep_kiosk=True)
    assert admin.put("/api/admin/settings",json=cfg).is_success
    normal, active, terminal, wall, operator = (login(n) for n in ("admin","admin","Terminal","Screen","Operator"))
    t = int(time.time())
    with patch.object(security,"time",SimpleNamespace(time=lambda:t+800)):
        for path in ("/api/items","/api/models/counts","/api/printers/status","/api/notifications?summary=true",SESSION):
            assert normal.get(path).is_success
        assert active.post(SESSION,json={}).json()["remaining"] == 900
        assert normal.get(SESSION).json()["remaining"] <= 100
    with patch.object(security,"time",SimpleNamespace(time=lambda:t+960)):
        assert normal.get("/api/items").status_code == 401
        assert normal.post(SESSION,json={}).status_code == 401
        assert active.get(SESSION).is_success
        assert terminal.get("/api/kiosk/inventory").is_success
        assert wall.get("/api/printers/status").is_success
        assert operator.get("/api/printers/status").status_code == 401
        with db:
            security.expire(db,t+960)
        assert wall.get(SESSION).is_success and terminal.get(SESSION).is_success
        assert active.get(SESSION).is_success
    assert admin.get(SESSION).status_code==401
    fresh=login()
    assert fresh.put("/api/admin/settings", json=dict(cfg, keep_kiosk=False, keep_farm=False)).is_success
    with patch.object(security,"time",SimpleNamespace(time=lambda:t+960)):
        assert terminal.get(SESSION).status_code==401 and wall.get(SESSION).status_code==401


def browser_checks(admin, editor, db):
    errors = []

    def tab(browser, client, width):
        def serve(route):
            req = route.request
            url = urlsplit(req.url)
            if url.hostname != "test.local":
                return route.abort()
            if url.path.startswith("/static/"):
                return route.fulfill(path=ROOT/url.path.lstrip("/"))
            result = client.request(req.method, url.path+"?"+url.query, content=req.post_data_buffer,
                                    headers={"content-type":req.headers.get("content-type","")})
            route.fulfill(status=result.status_code, content_type=result.headers.get("content-type"),
                          headers=dict(result.headers), body=result.content)

        page = browser.new_page(viewport=dict(width=width,height=844),reduced_motion="reduce")
        page.set_default_timeout(5000)
        page.route("**/*", serve)
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        return page

    base = "http://test.local"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        left, right = tab(browser, admin, 390), tab(browser, editor, 1366)
        save = '[onclick="saveArticle(1)"]'
        edit = '[onclick="openEditor(1)"]'
        for page in [left,right]:
            page.goto(base+"/info")
            page.click('[onclick="loadArticle(1)"]')
            page.click(edit)
            page.wait_for_selector("#editContent")
        right.fill("#editContent","Вариант редактора")
        right.click(save)
        right.wait_for_selector(edit)
        left.fill("#editContent","Мой текст")
        left.click(save)
        left.wait_for_selector('#workConfirm:has-text("Вариант редактора")')
        left.click('#workConfirm [value=cancel]')
        assert left.input_value("#editContent") == "Мой текст"
        left.click(save)
        left.click('#workConfirm [value=mine]')
        left.click(save)
        left.wait_for_selector(edit)
        assert admin.get(ARTICLE).json()["content"] == "Мой текст"
        left.click(edit)
        left.click("#articleHistory summary")
        left.locator("#articleHistory button").first.click()
        left.click("#workAccept")
        left.wait_for_function("document.getElementById('editContent').value === 'Вариант редактора'")
        assert admin.get(ARTICLE).json()["content"] == "Мой текст"
        left.click(save)
        left.wait_for_selector(edit)
        assert admin.get(ARTICLE).json()["content"] == "Вариант редактора"

        left.click('[onclick="deleteArticle(1)"]')
        current = admin.get(ARTICLE).json()
        assert editor.patch(ARTICLE, json=dict(title="Новый заголовок", previous=current)).is_success
        with left.expect_response(lambda r:r.request.method=="DELETE") as reply:
            left.click("#workAccept")
        assert reply.value.status==409
        left.wait_for_selector('.article-title:has-text("Новый заголовок")')
        assert admin.get(ARTICLE+"/versions").json()

        left.goto(base+"/tasks")
        note = 'textarea[data-task-note="1"]'
        left.wait_for_selector(note)
        assert admin.patch(TASK,json=dict(user_note="От другого устройства",previous_note="Новая")).is_success
        left.fill(note,"Локальная правка")
        left.press(note,"Tab")
        left.click('#workConfirm [value=current]')
        left.wait_for_function("document.querySelector('[data-task-note]').value === 'От другого устройства'")
        left.click('[onclick="deleteTask(1)"]')
        assert admin.patch(TASK,json=dict(user_note="По накладной",previous_note="От другого устройства")).is_success
        with left.expect_response(lambda r:r.request.method=="DELETE") as reply:
            left.click("#workAccept")
        assert reply.value.status==409
        left.wait_for_function("document.querySelector('[data-task-note]').value === 'По накладной'")
        left.click('[onclick="deleteTask(1)"]')
        with left.expect_response(lambda r:r.request.method=="DELETE") as reply:
            left.click("#workAccept")
        assert reply.value.status==200
        left.goto(base+"/documents#vto_8")
        left.click("#addRow")
        left.wait_for_selector("#mainTable tbody .cell-input")
        right.goto(base+"/documents#vto_8")
        name = '#mainTable input[aria-label="Наименование"]'
        right.fill(name, "Заполнено")
        with right.expect_response(lambda r:r.request.method=="PATCH"):
            right.press(name, "Tab")
        left.click(".doc-delete")
        left.click("#workAccept")
        left.wait_for_selector("#mainTable .selected-row")
        assert left.input_value(name) == "Заполнено"
        left.click(".doc-delete")
        assert "Заполнено" in left.inner_text("#workQuestion")
        left.click("#workAccept")
        left.click(".undo-filter .toast-btn")
        left.wait_for_selector(name)
        assert left.input_value(name) == "Заполнено"
        left.click(".doc-delete")
        left.click("#workAccept")
        left.wait_for_selector("#emptyDoc")
        left.click("#treeToggle")
        left.click('#sectionPicker a[href="#row-trash"]')
        item = left.locator("article.due-link").filter(has_text="Заполнено")
        with left.expect_response("**/api/documents/row-trash/*/restore"):
            item.get_by_text("Вернуть строку").click()
        item.wait_for(state="detached")
        left.wait_for_selector("article.due-link:has-text('Перенос')")
        assert admin.get(DOCS+"vto_8/rows").json()[0]["data"]["Наименование"] == "Заполнено"

        left.goto(base+"/uchet/tech-warehouse")
        left.click("#openInventory")
        left.click("#countFinish")
        assert "Нет проверенных" in left.inner_text("#workQuestion")
        left.click("#workAccept")
        left.wait_for_selector("#countBox",state="hidden")
        left.click("#openInventory")
        left.locator('button[title="Подтвердить текущее количество"]').first.click()
        left.wait_for_selector("#countFinish:has-text('частичную')")
        left.click("#countFinish")
        assert "Проверено 1 из" in left.inner_text("#workQuestion")
        left.click("#workAccept")
        left.wait_for_selector(".panel:has-text('Частичная инвентаризация')")
        left.goto(base+"/admin?tab=settings")
        left.fill("input[name=idle]","1")
        with left.expect_response("**/api/admin/settings"):
            left.click("button:has-text('Сохранить настройки')")
        left.wait_for_function("!document.querySelector('input[name=idle]').disabled")
        with db:
            db.execute("UPDATE admin_sessions SET seen=seen-61 WHERE uid=1")
        left.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        left.wait_for_selector("#sessionLock[open]")
        left.keyboard.press("Escape")
        assert left.is_visible("#sessionLock")
        browser.close()
    assert not errors, errors


def run():
    from app import app
    import database
    logging.disable(logging.INFO)
    db = sqlite3.connect(database.DB_NAME)
    db.row_factory = sqlite3.Row
    login = prepare(db, app)
    admin, editor, viewer, terminal = (login(n) for n in ("admin","Editor","Viewer","Terminal"))
    editing(admin,editor,viewer)
    documents(db,admin,editor,viewer)
    counts(db,admin,terminal)
    browser_checks(admin,editor,db)
    sessions(db,login(),login)
    stream_session(db,login())
    assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    db.close()
    print("OK: conflict handling, version history, row trash, full/partial counts and real activity")


if __name__ == "__main__":
    sys.path.insert(0,str(ROOT))
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        run()
