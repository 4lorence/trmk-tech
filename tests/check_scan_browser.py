"""Два браузера, настоящий сервер и виртуальная камера с этикетками ReportLab."""
import os
import shutil
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

import uvicorn
from playwright.sync_api import sync_playwright, expect

from check_scan import ROOT, seed, labels, login

CAMERA = """
Object.defineProperty(window,'BarcodeDetector',{value:undefined});
const frame = document.createElement('canvas');
frame.width = frame.height = 960;
const ctx = frame.getContext('2d');
window.draw = matrix => {
  ctx.fillStyle = '#d1d8dd';
  ctx.fillRect(0,0,960,960);
  if (!matrix) return;
  const pixels = Math.floor(400 / (matrix.length+8));
  const pad = (960-pixels*matrix.length)/2;
  ctx.fillStyle = 'white';
  ctx.fillRect(250,250,460,460);
  ctx.fillStyle = 'black';
  matrix.forEach((row,y)=>Array.from(row,(cell,x)=>{
    if (cell==='1') ctx.fillRect(pad+x*pixels,pad+y*pixels,pixels,pixels);
  }));
};
navigator.mediaDevices.getUserMedia = async () => {
  const stream=frame.captureStream(10);
  window.draw(null);
  return stream;
};
"""

READ_CODE = """async svg => {
  const image = new Image(), canvas = document.createElement('canvas');
  canvas.width=canvas.height=600;
  svg = svg.cloneNode(true);
  svg.setAttribute('width',600);
  svg.setAttribute('height',600);
  image.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(new XMLSerializer().serializeToString(svg));
  await image.decode();
  const ctx=canvas.getContext('2d');
  ctx.fillStyle='white';
  ctx.fillRect(0,0,600,600);
  ctx.drawImage(image,0,0);
  return jsQR(ctx.getImageData(0,0,600,600).data,600,600).data;
}"""


def run(base):
    seed()
    admin = login("admin", base)
    tech, unit, model = labels(admin)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        errors = []

        def page(w, h, client=None):
            p = browser.new_page(viewport={"width":w,"height":h}, has_touch=True)
            p.set_default_timeout(12000)
            p.on("pageerror", lambda exc: errors.append(str(exc)))
            if client:
                p.context.add_cookies([dict(name="session",value=client.cookies["session"],url=base)])
            return p

        desk = page(820,1024,login("Desk",base))
        mobile = page(390,844)
        mobile.add_init_script(CAMERA)

        def fits(p):
            assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")

        def connect():
            desk.click("#pairButton")
            desk.wait_for_selector("#pairCode svg")
            link = desk.eval_on_selector("#pairCode svg",READ_CODE)
            assert link.startswith(base + "/scan#")
            return link

        desk.goto(base+"/kiosk")
        desk.add_script_tag(path=str(ROOT/"static/vendor/jsQR/jsQR.js"))
        desk.locator(".item-row").filter(has_text="Кабель тестовый").click()
        link = connect()
        mobile.goto(link)
        mobile.wait_for_selector("#aim")
        desk.wait_for_selector("#phoneStrip button")
        assert not desk.is_visible("#scanDialog")
        assert mobile.url == base+"/scan"
        assert not mobile.context.cookies()
        mobile.evaluate("m=>draw(m)",unit["matrix"])
        expect(mobile.locator("#headline")).to_contain_text("Нужна этикетка",timeout=12000)
        assert not mobile.is_visible("#sheet")
        mobile.evaluate("m=>draw(m)",tech["matrix"])
        mobile.wait_for_selector("#latest input")
        mobile.wait_for_timeout(1600)
        assert mobile.input_value("#latest input") == "1"
        assert desk.input_value("#basket input") == "1"
        # Ответ потерян уже после записи. Сканер должен свериться, не повторяя прибавление.
        def drop_reply(route):
            assert route.fetch().ok
            route.abort()

        mobile.route("**/api/scan/cart",drop_reply,times=1)
        mobile.click("#latest button[aria-label^=Увеличить]")
        expect(mobile.locator("#latest input")).to_have_value("2",timeout=12000)
        mobile.wait_for_selector("#aim")
        desk.click("#phoneStrip button")
        desk.wait_for_selector("#scanLines strong")
        assert desk.is_disabled("#scanTake")
        desk.click("#scanClose")
        desk.click("#basket .remove-line")
        mobile.evaluate("draw(null)")
        mobile.wait_for_timeout(1500)
        mobile.evaluate("m=>draw(m)",tech["matrix"])
        expect(mobile.locator("#latest input")).to_have_value("3",timeout=12000)
        mobile.evaluate("m=>draw(m)",model["matrix"])
        expect(mobile.locator("#latest strong")).to_have_text("Крепление",timeout=12000)
        assert "по 4 шт." in mobile.inner_text("#latest")
        for w,h in ((320,620),(740,360),(390,844)):
            mobile.set_viewport_size(dict(width=w,height=h))
            fits(mobile)
        mobile.click("#listButton")
        assert mobile.locator("#lines .entry").count() == 2
        mobile.click("#close")
        mobile.click("#ready")
        desk.wait_for_selector("#phoneStrip [data-state=ready]")
        mobile.reload()
        expect(mobile.locator("#headline")).to_have_text("Вернитесь к киоску",timeout=12000)
        assert not mobile.is_visible("#aim")
        desk.reload()
        desk.wait_for_selector("#phoneStrip [data-state=ready]")
        desk.click("#phoneStrip button")
        desk.click("#scanTake")
        desk.wait_for_selector("#basket .kit-size")
        fits(desk)
        desk.click('.user-chip[data-user="Анна"]')
        desk.click("#submitBtn")
        desk.wait_for_function("document.querySelector('#banner').textContent.includes('Списано')")
        expect(mobile.locator("#headline")).to_have_text("Списано",timeout=12000)
        assert not desk.is_visible("#phoneStrip")
        assert not mobile.is_visible("#sheet")

        desk.add_script_tag(path=str(ROOT/"static/vendor/jsQR/jsQR.js"))
        denied = page(375,812)
        denied.add_init_script("navigator.mediaDevices.getUserMedia=()=>Promise.reject(new DOMException('','NotAllowedError'))")
        denied.goto(connect())
        denied.wait_for_selector("#restart")
        assert "настройках браузера" in denied.inner_text("#hint")
        desk.wait_for_selector("#phoneStrip button")
        desk.locator(".item-row").filter(has_text="Кабель тестовый").click()
        desk.click('.user-chip[data-user="Анна"]')
        with desk.expect_response("**/api/kiosk/basket") as result:
            desk.click("#submitBtn")
        assert result.value.ok
        assert desk.is_visible("#phoneStrip")
        admin_page = page(1024,768,admin)
        admin_page.goto(model["url"])
        admin_page.click("#modelLabel")
        admin_page.wait_for_selector("#stockLabel svg")
        assert admin_page.get_attribute("#stockLabel a","href") == model["url"]
        # Старт с напечатанной этикетки, без логина и связи с планшетом.
        import sqlite3
        from config import DB_NAME
        with sqlite3.connect(DB_NAME) as db:
            db.executemany("INSERT INTO users(username) VALUES(?)",
                           [(v,) for v in ("Сова","Вектор","Зима","Гром","Шум","Александр Петров","Север","Алексей")])
        direct = page(390,844)
        direct.add_init_script(CAMERA)
        direct.goto(tech["url"])
        direct.wait_for_selector("#aim")
        assert direct.url == base+"/scan" and not direct.context.cookies()
        # Долгая фокусировка на исходном коде не должна добавить ещё одну единицу.
        direct.wait_for_timeout(1450)
        direct.evaluate("m=>draw(m)",tech["matrix"])
        direct.wait_for_timeout(1450)
        assert direct.input_value("#latest input") == "1"
        assert not direct.is_visible("#ready") and not direct.is_visible("#openCard")
        assert not direct.locator("#people button").count()
        direct.reload()
        direct.wait_for_selector("#aim")
        direct.evaluate("m=>draw(m)",model["matrix"])
        expect(direct.locator("#latest strong")).to_have_text("Крепление",timeout=12000)
        direct.click("#listButton")
        direct.wait_for_selector("#people button")
        assert direct.locator("#lines .entry").count() == 2
        assert direct.is_disabled("#confirmIssue")
        assert not direct.is_visible("#aim")
        assert "Desk" not in direct.inner_text("#people") and "admin" not in direct.inner_text("#people")
        assert "Сова" in direct.inner_text("#people")
        direct.fill("#findPerson","сОВ")
        direct.click("#people button:visible")
        assert "Сова" in direct.inner_text("#chosen")
        direct.click("#chosen")
        assert direct.is_disabled("#confirmIssue")
        direct.fill("#findPerson","Анн")
        direct.click("#people button:visible")
        expect(direct.locator("#confirmIssue")).to_be_enabled()
        for w,h in ((320,620),(740,360),(390,844)):
            direct.set_viewport_size(dict(width=w,height=h))
            fits(direct)
            rect = direct.locator("#confirmIssue").bounding_box()
            assert rect and rect["y"] >= 0 and rect["height"]+rect["y"] <= h
            assert rect["x"] >= 0 and rect["x"]+rect["width"] <= w
            assert direct.locator("#confirmation").evaluate("(el) => el.scrollWidth <= el.clientWidth")
        # Даже после потери ответа сверка показывает единственную подтверждённую выдачу.
        direct.route("**/api/scan/checkout",drop_reply,times=1)
        direct.click("#confirmIssue")
        expect(direct.locator("#headline")).to_have_text("Списано",timeout=15000)
        assert "Выдача №" in direct.inner_text("#hint")
        assert not direct.locator("#people button").count()
        assert not direct.is_visible("#sheet")
        with sqlite3.connect(DB_NAME) as db:
            assert db.execute("""SELECT qty,user_name FROM tech_warehouse_moves
                       WHERE month_label='С телефона'""").fetchall() == [(1,"Анна")]
            assert db.execute("SELECT issued FROM print_models").fetchone() == (8,)

        # Первую позицию можно получить даже при запрете камеры в браузере.
        direct.close()
        direct = page(375,812)
        direct.add_init_script("navigator.mediaDevices.getUserMedia=()=>Promise.reject(new DOMException('','NotAllowedError'))")
        direct.goto(tech["url"])
        direct.wait_for_selector("#restart")
        direct.click("#listButton")
        direct.wait_for_selector("#people button")
        assert direct.is_disabled("#confirmIssue") and not direct.is_visible("#chosen")
        direct.get_by_role("button",name="Сова",exact=True).click()
        direct.click("#confirmIssue")
        expect(direct.locator("#headline")).to_have_text("Списано",timeout=12000)
        with sqlite3.connect(DB_NAME) as db:
            assert db.execute("""SELECT user_name FROM tech_warehouse_moves
                       WHERE month_label='С телефона' ORDER BY id""").fetchall() == [("Анна",),("Сова",)]
        assert not errors, errors
        browser.close()
        print("OK: QR reader, tablet/phone, stock and sets, no duplicates, reload, denied camera, manual issue, direct mobile checkout")


if __name__ == "__main__":
    sys.path.insert(0,str(ROOT))
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock:
        os.chdir(tmp)
        shutil.copytree(ROOT/"static","static",ignore=shutil.ignore_patterns("uploads"))
        from app import app
        sock.bind(("127.0.0.1",0))
        server = uvicorn.Server(uvicorn.Config(app, lifespan="off", log_level="warning"))
        thread = threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(.05)
            run(f"http://127.0.0.1:{sock.getsockname()[1]}")
        finally:
            server.should_exit = True
            thread.join(5)
