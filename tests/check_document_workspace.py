"""Рабочая область документов, таблицы и восстановление версий на временной БД."""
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
                      headers={"X-Pages":response.headers.get("X-Pages","1")}, body=response.content)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        page = browser.new_page()
        page.set_default_timeout(4000)
        page.route("**/*", serve)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        url = "http://doc.test/documents"
        import io
        from datetime import date, timedelta
        from PIL import Image
        from openpyxl import load_workbook

        page.goto(url)
        page.click("#addRow")
        fields = page.locator(".cell-input")
        assert fields.first.input_value() == "1"
        fields.first.focus()
        page.keyboard.press("ArrowRight")
        assert fields.nth(1).evaluate("e => e === document.activeElement")
        page.keyboard.press("Tab")
        assert fields.nth(2).evaluate("e => e === document.activeElement")
        fields.nth(2).fill("Первый")
        page.keyboard.press("Enter")
        page.wait_for_function("document.getElementById('saveState').textContent === 'Сохранено'")
        page.click("#cellHistory")
        page.wait_for_selector("#infoBody:has-text('Первый')")
        page.click("#closeInfo")
        fields.nth(2).evaluate("""e => {
          const data = new DataTransfer();
          data.setData("text/plain", "Один\\tСтрока 1\\nДва\\tСтрока 2");
          e.dispatchEvent(new ClipboardEvent("paste",{clipboardData:data,bubbles:true}));
        }""")
        page.click("#workAccept")
        page.wait_for_selector("#mainTable tbody tr:nth-child(2)")
        assert fields.nth(6).input_value() == "Два"
        assert fields.nth(4).input_value() == "2"
        page.click("#undoCell")
        page.wait_for_selector("#mainTable tbody tr:nth-child(2)", state="detached")
        assert fields.nth(2).input_value() == "Первый"
        page.click("#pinCell")
        assert page.locator("#mainTable th.pinned").count()
        page.click("#mainTable th:nth-child(3) button")
        row = client.get("/api/documents/vto_8/rows").json()[0]
        api = "/api/documents/"
        assert client.patch(api+"rows/"+str(row["id"]),json=dict(data={},previous={})).status_code == 409
        xlsx = client.post(api+"vto_8/xlsx", json=[row["id"]])
        assert load_workbook(io.BytesIO(xlsx.content)).active["C2"].value == "Первый"
        pdf = client.post(api+"vto_8/xlsx?pdf=true", json=[row["id"]])
        assert pdf.content.startswith(b"%PDF")
        for i in [-1, 2, 5]:
            due = (date.today()+timedelta(days=i)).strftime("%d.%m.%Y")
            client.post(api+"vto_25_2/rows",json={"data":{"Срок исполнения (дата)":due}})
        assert len(client.get(api+"deadlines/late").json()) == 1
        assert len(client.get(api+"deadlines/soon").json()) == 1
        assert "/documents#due-late" in client.get("/").text
        page.select_option("#docSection","due-late")
        page.click(".due-link")
        page.wait_for_selector("td[data-due=late]")
        page.select_option("#docSection","avans")
        page.wait_for_selector("#filesGrid")
        files = []
        for color in ("blue","red"):
            buf = io.BytesIO()
            Image.new("RGB",(170,200),color).save(buf,"PNG")
            files.append(dict(name=color+".png",mimeType="image/png",buffer=buf.getvalue()))
        page.set_input_files("#fileInput",files)
        page.wait_for_selector(".merge-pick")
        desktop = page.viewport_size
        page.set_viewport_size(dict(width=320, height=740))
        card = page.locator(".file-card").first
        assert card.evaluate("""el => {
            const box = el.getBoundingClientRect();
            const check = el.querySelector('.merge-pick').getBoundingClientRect();
            const star = el.querySelector('.favorite').getBoundingClientRect();
            return check.left >= box.left && check.top >= box.top && check.right < star.left;
        }""")
        assert not card.locator('.doc-delete').is_visible()
        card.locator('.file-more').click()
        assert card.locator('.doc-delete').bounding_box()['width'] > 140
        card.locator('.file-more').click()
        page.locator(".merge-pick").first.check()
        page.locator(".merge-pick").last.check()
        assert page.is_visible('#folderBar .btn-primary')
        page.set_viewport_size(desktop)
        page.click("#folderBar .btn-primary")
        page.wait_for_selector(".file-card:nth-child(3)")
        pdf = client.get(api+"avans/files").json()[0]
        assert pdf["filename"].endswith(".pdf")
        page.locator(".favorite").first.click()
        page.wait_for_selector(".favorite[aria-pressed=true]")
        page.locator(".file-preview").first.click()
        page.wait_for_selector("#previewArea canvas")
        assert page.inner_text("#pdfCount") == "1 / 2"
        page.click("#nextPdf")
        page.wait_for_selector("#pdfCount:has-text('2 / 2')")
        page.click("#rotate")
        page.click("#zoomIn")
        page.click("#closePreview")
        page.select_option("#docSection","favorites")
        page.wait_for_selector(".file-card")
        assert page.locator(".file-card").count() == 1
        page.click(".properties")
        page.set_input_files("#infoBody input", files[0])
        page.wait_for_selector(".file-name:has-text('blue.png')")
        page.click(".properties")
        page.click("#infoBody button:has-text('Сделать текущей')")
        page.click("#workAccept")
        page.wait_for_selector(".file-name:has-text('.pdf')")
        page.click(".file-actions .doc-delete")
        page.click("#workAccept")
        page.wait_for_selector(".file-card",state="detached")
        page.click('.undo-filter .toast-btn')
        page.wait_for_selector('.file-card')
        page.click(".file-actions .doc-delete")
        page.click("#workAccept")
        page.wait_for_selector(".file-card",state="detached")
        database.init_db()
        page.select_option("#docSection","trash")
        page.click(".restore")
        page.wait_for_selector(".restore",state="detached")
        assert client.get(api+"favorites/files").json()[0]["version"] == 3
        assert client.get(api+"recent/files").json()[0]["id"] == pdf["id"]
        from docx import Document
        word = Document()
        word.add_paragraph("Проверка просмотра")
        word_data = io.BytesIO()
        word.save(word_data)
        for name, content, expected in (("Форма.xlsx", xlsx.content, "Первый"),
                                        ("Текст.docx", word_data.getvalue(), "Проверка просмотра")):
            assert client.post(api+"prikazy/upload",files={"file":(name,content)}).is_success
            file = client.get(api+"prikazy/files").json()[0]
            text = client.get(api+"files/"+str(file["id"])+"/text").json()["text"]
            assert expected in text
        page.select_option("#docSection","prikazy")
        page.locator(".file-preview").first.click()
        page.wait_for_selector("#previewArea pre:has-text('Проверка просмотра')")
        page.click("#closePreview")
        page.locator(".properties").first.click()
        page.once("dialog", lambda d: d.accept("Тест/Апрель"))
        page.click("#infoBody button:has-text('Переместить')")
        page.wait_for_selector(".tree-folders button:has-text('Апрель')")
        assert client.post("/login", data=dict(username="Reader", password="test-only")).status_code == 303
        assert not client.get(api+"favorites/files").json()
        assert client.delete(api+"files/"+str(pdf["id"])).status_code == 403
        with db:
            db.execute("""UPDATE users SET permissions='["menu.documents","menu.dashboard"]'
                          WHERE username='Reader'""")
        assert client.get(api+"avans/files").status_code == 403
        assert client.get("/static/uploads/documents/"+pdf["filename"]).status_code == 403
        assert "/documents#due-late" not in client.get("/").text
        assert not errors, errors
        browser.close()
    db.close()
    print("OK: navigation, history, range, undo, Excel, deadlines, PDF, favorites, versions, trash")

if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        run()
