"""Проверка панели выдачи в Playwright Chromium без запуска сервера и рабочей БД."""

import os
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright


def run():
    from templates.kiosk import render_kiosk_page
    from templates.shared import DRAWER_CSS, THEME_INIT_SCRIPT

    html = render_kiosk_page(
        [f"Сотрудник {i}" for i in range(25)], THEME_INIT_SCRIPT, DRAWER_CSS
    )
    items = [
        dict(name=f"Позиция {i}", category="основной", unit="шт.", balance=5)
        for i in range(25)
    ]
    items.append(dict(name="Кабель", category="основной", unit="м", balance=0))
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        page = browser.new_page()
        page.route("**/kiosk", lambda route: route.fulfill(content_type="text/html; charset=utf-8", body=html))
        page.route("**/api/kiosk/items", lambda route: route.fulfill(json=items))
        page.route("**/api/kiosk/inventory*", lambda route: route.fulfill(
            json={"active": {"id": 1, "author": "Сотрудник"}, "finished": ""}
        ))
        for width, height in [(1366, 768), (820, 1024), (390, 844), (320, 620), (740, 360)]:
            page.set_viewport_size({"width": width, "height": height})
            page.goto("http://kiosk.test/kiosk")
            page.wait_for_selector(".item-row")
            page.evaluate("window.dispatchEvent(new Event('beforeinstallprompt'))")
            assert page.is_visible("#installApp")
            assert page.is_visible(".glass-picker") == (width <= 760)
            if width <= 760:
                assert page.get_attribute("html", "data-glass") == "matte"
                assert page.eval_on_selector_all("header button, header a", """els => {
                    const boxes = els.map(el => el.getBoundingClientRect());
                    return boxes.every(b => Math.abs(b.top - boxes[0].top) < 2 && b.right <= innerWidth);
                }""")
            submit = page.locator("#submitBtn")
            initial = submit.bounding_box()
            assert submit.is_disabled()
            page.fill("#searchInput", "кабель")
            assert page.is_disabled(".item-row") and "Нет в наличии" in page.inner_text(".item-row")
            page.press("#searchInput", "Enter")
            assert not page.locator(".cart-line").count()
            page.fill("#searchInput", "")
            page.locator(".user-chip").first.click()
            page.locator(".item-row").evaluate_all("rows => rows.slice(0,18).forEach(row => row.click())")
            assert page.locator(".cart-line").count() == 18
            assert submit.is_enabled()
            if width == 320:
                for mode in ("classic", "liquid", "matte"):
                    page.click(".glass-picker")
                    page.check(f"#glassSettings [value={mode}]")
                    page.click("#glassSettings button")
                    assert page.get_attribute("html", "data-glass") == (None if mode == "classic" else mode)
                    assert page.locator(".cart-line").count() == 18 and submit.is_enabled()
                    assert submit.bounding_box()["y"] + submit.bounding_box()["height"] <= height
            page.locator(".stepper input").last.fill("6")
            assert submit.is_disabled()
            page.click("#jump")
            assert page.locator(".cart-line.invalid").evaluate(
                "el => el.getBoundingClientRect().bottom <= document.querySelector('footer').getBoundingClientRect().top + 1"
            )
            page.locator(".remove-line").last.click()
            assert submit.is_enabled()
            box = submit.bounding_box()
            assert abs(box["y"] - initial["y"]) < 1 and box["y"] + box["height"] <= height
            assert page.evaluate("""['main','.layout','#basket','footer'].every(selector=>{
                const el=document.querySelector(selector);
                return el.scrollWidth <= el.clientWidth+1;
            })""")
        browser.close()
    print("OK: kiosk layout, long cart, quantity validation")


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        run()
