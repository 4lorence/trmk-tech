"""Проверка мобильной версии в Chromium с изолированной базой данных."""
import os
import sqlite3
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def check_glass(page, visit):
    visit('/uchet/tech-warehouse')
    assert page.get_attribute('html', 'data-glass') == 'liquid'
    assert page.locator('html[data-still]').count()  # system reduced motion
    assert page.is_disabled('#glassSettings [name=motion]')
    assert page.locator('.bottom-nav .active').get_attribute('href') == '/uchet/tech-warehouse'
    page.locator('.show-card').first.tap()
    page.fill('#cardName', 'Черновик названия')
    sheet = page.locator('#stockCard').bounding_box()
    assert abs(sheet['y'] + sheet['height'] - page.viewport_size['height']) < 1
    # A real touch drag must use the same discard confirmation as the close button.
    head = page.locator('#stockCard header').bounding_box()
    touch = page.context.new_cdp_session(page)
    for event, dy in [('touchStart', 0), ('touchMove', 32), ('touchMove', 86), ('touchEnd', 86)]:
        points = [] if event == 'touchEnd' else [dict(x=head['x'] + head['width']/2, y=head['y'] + 10 + dy)]
        touch.send('Input.dispatchTouchEvent', dict(type=event, touchPoints=points))
    touch.detach()
    page.tap('#workConfirm [value=cancel]')
    assert page.is_visible('#stockCard') and page.input_value('#cardName') == 'Черновик названия'
    page.tap('#closeCard')
    page.tap('#workAccept')
    page.wait_for_selector('#stockCard', state='hidden')
    assert page.locator('.show-card').first.inner_text() == 'Бумага'

    page.emulate_media(reduced_motion='no-preference')
    page.tap('.bottom-nav button')
    page.tap('.glass-picker')
    page.uncheck('#glassSettings [name=motion]')
    page.check('#glassSettings [value=matte]')
    page.tap('#glassSettings button')
    visit('/')
    assert page.locator('html[data-glass=matte][data-still]').count()
    page.emulate_media(forced_colors='active')
    page.wait_for_selector('html[data-solid]:not([data-glass])')
    assert page.eval_on_selector('.bottom-nav', 'e=>getComputedStyle(e).backdropFilter') == 'none'
    page.emulate_media(forced_colors='none')
    page.wait_for_selector('html[data-glass=matte]')
    page.tap('.bottom-nav button')
    page.tap('.glass-picker')
    page.check('#glassSettings [value=classic]')
    page.keyboard.press('Escape')
    assert not page.is_visible('#glassSettings') and page.is_visible('.glass-picker')
    visit('/registry')
    assert page.locator('html[data-solid]:not([data-glass])').count()
    page.set_viewport_size(dict(width=1280, height=800))
    page.wait_for_selector('html:not([data-glass],[data-still],[data-solid])')
    assert not page.is_visible('.glass-picker')


def run():
    from app import app
    import database
    from security import pwd_context

    client = TestClient(app, follow_redirects=False)
    db = sqlite3.connect(database.DB_NAME)
    with db:
        hashed = pwd_context.hash("test-only")
        db.execute("UPDATE users SET password_hash=? WHERE role='admin'", (hashed,))
        db.execute("INSERT INTO tech_warehouse_moves(category,name,qty) VALUES('основной','Бумага',5)")
        db.execute("INSERT INTO info_articles(category,title,content,author,created_at,updated_at) "
                   "VALUES('other','Проверка','Текст статьи','admin','2026-01-01','2026-01-01')")
    assert client.post("/login", data=dict(username="admin", password="test-only")).status_code == 303

    def serve(route):
        req = route.request
        url = urlsplit(req.url)
        if url.hostname != "mobile.test":
            return route.abort()
        if url.path.startswith("/static/"):
            return route.fulfill(path=ROOT / url.path.lstrip("/"))
        response = client.request(req.method, url.path + "?" + url.query, content=req.post_data_buffer,
                                  headers={"content-type": req.headers.get("content-type", "")})
        route.fulfill(status=response.status_code, content_type=response.headers.get("content-type"),
                      body=response.content)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        page = browser.new_page(is_mobile=True, has_touch=True)
        page.set_default_timeout(4000)
        page.route("**/*", serve)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        def visit(path):
            page.goto('http://mobile.test' + path)
            page.wait_for_selector('.burger')
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), (width, path)
            assert page.is_visible('.bottom-nav') == (width <= 760), (width, path)

        for width, height in [(820, 390), (390, 844), (320, 568)]:
            page.set_viewport_size(dict(width=width, height=height))
            visit('/printers')
            assert page.eval_on_selector_all('.wrap>.farm-view-switch button','els=>els.every(e=>e.scrollWidth<=e.clientWidth+1)')
            visit('/admin?tab=analytics')
            assert page.is_visible('.admin-jump')==(width<=760)
            for path in ['/', '/admin', '/documents', '/search', '/tasks', '/info', '/registry',
                         '/models', '/uchet/warehouse', '/uchet/tech-warehouse', '/uchet/akb']:
                visit(path)
            if width <= 760:
                assert page.is_visible('#akbSort') and not page.is_visible('#akbChem')
                assert page.locator('#akbTable').bounding_box()['y'] < 310
                page.tap('.mobile-filters')
                page.select_option('#akbChem', 'LiPO')
                page.tap('.mobile-filters')
                assert page.inner_text('.mobile-filters') == 'Фильтры · 1'
                page.tap('#akbReset')
                assert page.inner_text('.mobile-filters') == 'Фильтры'

        page.emulate_media(reduced_motion="reduce")
        page.set_viewport_size(dict(width=390,height=844))
        for path in ['/uchet/warehouse','/uchet/tech-warehouse']:
            visit(path)
            # The first inventory notice stays visible above the toolbar.
            notice=page.locator('.wrap>.panel')
            offset=sum(n.bounding_box()['height']+7 for n in notice.all() if n.is_visible())
            assert page.locator('#stock-q').bounding_box()['y']-offset < 200
            page.tap('#stockFilters summary')
            assert page.is_visible('#stockFilters [name=category]')
            assert page.evaluate("new FormData(document.getElementById('stockSearch')).get('category')")=="all"
            page.tap('.stock-more>summary')
            assert page.is_visible('#stockSummary summary')
            if page.is_visible('[aria-controls="unitTotals"]'):
                page.tap('[aria-controls="unitTotals"]')
                assert page.is_visible('#unitTotals')
                page.tap('#unitTotals button')
                page.tap('.stock-more>summary')
            was_open=page.is_visible('#stockSummary span')
            page.tap('#stockSummary summary',timeout=3000)
            assert page.is_visible('#stockSummary span') != was_open
            page.tap('.stock-more>summary')
            page.set_viewport_size(dict(width=1200,height=800))
            page.wait_for_selector('#stockSearch [name=category]')
            page.set_viewport_size(dict(width=390,height=844))
        visit('/uchet/akb')
        note=page.locator('#akbTable .add-note:visible').first
        note.tap()
        assert page.is_visible('#akbTable .writing [name=note]')
        page.keyboard.press('Escape')
        assert not page.is_visible('#akbTable .writing')
        visit('/uchet/tech-warehouse?tab=moves')
        assert page.is_visible('#moveHistory .tabular')
        assert page.eval_on_selector('#moveHistory', 't => t.scrollWidth <= t.clientWidth')
        visit('/registry')
        page.tap('.mobile-filters')
        page.select_option('#priority', 'Срочно')
        page.tap('.mobile-filters')
        assert page.inner_text('.mobile-filters') == 'Фильтры · 1'
        page.tap('.bottom-nav button')
        page.tap('.drawer-close')
        assert page.get_attribute('.burger', 'aria-expanded') == 'false'
        visit('/tasks')
        page.tap('.fab')
        page.tap('#taskModal .btn-ghost')
        visit('/info')
        page.tap('.sidebar-link')
        page.wait_for_selector('.article-title')
        assert not page.is_visible('#sidebar')
        page.tap('.mobile-back-btn')
        assert page.is_visible('#searchInput')
        page.tap('#tab-videos')
        assert not page.is_visible('#sidebar')
        page.tap('#tab-articles')
        assert page.is_visible('#sidebar')
        check_glass(page, visit)
        assert not errors, errors
        browser.close()
    db.close()
    print('OK: mobile workspace')

if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        run()
