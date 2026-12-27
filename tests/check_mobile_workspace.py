"""Проверка мобильной версии в Chromium с изолированной базой данных."""
import os
import sqlite3
import sys
import tempfile
import time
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


def check_navigation(page, client, db):
    """Проверяем переходы в одной вкладке с двумя разными незавершёнными пересчётами."""
    from stock_config import UNIT, TECH

    base = 'http://mobile.test'
    drafts = [(UNIT, 71), (TECH, 19)]
    for store, qty in drafts:
        with db:
            db.executemany(f"INSERT INTO {store.moves}(name,category,qty) VALUES(?,?,?)",
                           [(f"Тест {i}", store.categories[0], i + 1) for i in range(25)])
        url = store.path + '/inventory'
        draft = client.post(url, json={'op': 'start'}).json()
        saved = client.post(url, json=dict(op='save', id=draft['id'], version=draft['version'],
                            name='Черновик', unit='шт.', category=store.categories[0], balance=qty))
        assert saved.is_success

    def snapshot():
        return [db.execute(f"SELECT * FROM {store.counts} WHERE state='draft'").fetchall()
                for store, _ in drafts]

    before = snapshot()
    assert all(len(rows) == 1 for rows in before)
    page.goto(base + '/')
    assert 'radial-gradient' in page.evaluate("getComputedStyle(document.body).backgroundImage")
    for store, _ in drafts:
        note = page.locator(f'.metric[href="{store.path}"] .metric-note').inner_text()
        assert 'Идёт инвентаризация' in note and 'Проверено' in note, note
        assert page.locator(f'a[href^="{store.path}#count-"]').count()
    assert snapshot() == before
    # interactive наступает до выполнения defer-скриптов, которые раньше перестраивали весь экран.
    page.add_init_script("""document.addEventListener('readystatechange', () => {
      if (document.readyState !== 'interactive') return;
      const nav = document.querySelector('.bottom-nav');
      const line = document.querySelector('.stock-line');
      if (line) window.firstLayout = {
        menu: nav.compareDocumentPosition(line) & Node.DOCUMENT_POSITION_FOLLOWING,
        top: nav.getBoundingClientRect().top, glass: document.documentElement.dataset.glass,
        summary: document.querySelector('#stockSummary').offsetHeight,
        search: document.querySelector('#stock-q').getBoundingClientRect().top,
        dense: document.querySelector('#stockTable').classList.contains('dense')
      };
    });""")
    page.goto(base + '/documents')
    page.wait_for_selector('#addRow')
    assert page.locator('#mainContent').bounding_box()['y'] < 185
    page.tap('.mobile-more')
    assert page.is_visible('#sectionActions #cellHistory') and page.is_visible('#sectionActions #excel')
    page.tap('#editSchema')
    page.wait_for_selector('#schemaModal.show')
    page.tap('#cancelSchema')
    page.set_viewport_size(dict(width=1200, height=800))
    page.wait_for_selector('#docCenter #sheetBar')
    assert page.locator('#editSchema').count() == 1 and page.is_visible('#editSchema')
    page.set_viewport_size(dict(width=390, height=844))
    page.wait_for_selector('.mobile-more')

    def switch(path):
        page.tap(f'.bottom-nav a[href="{path}"]')
        page.wait_for_url(base + path)
        assert page.get_attribute('.bottom-nav .active','href') == path

    switch('/tasks')
    assert not page.is_visible('#taskReset')
    page.fill('#taskSearch', 'Задача')
    page.tap('#taskReset')
    link = page.locator('.bottom-nav a[href="/uchet/tech-warehouse"]')
    link.dispatch_event('pointerdown', dict(button=0, pointerType='touch', isPrimary=True))
    assert page.evaluate("document.querySelector('.bottom-nav').style.getPropertyValue('--target')") == '2'
    link.dispatch_event('pointercancel')
    assert not page.evaluate("document.querySelector('.bottom-nav').style.getPropertyValue('--target')")

    # Отмена перехода должна снять предварительное выделение и оставить текущий экран.
    page.evaluate("""window.addEventListener('beforeunload',event=>{
      event.preventDefault();event.returnValue='';
    }, {once:true})""")
    page.once('dialog', lambda dialog: dialog.dismiss())
    page.tap('.bottom-nav a[href="/"]', no_wait_after=True)
    page.wait_for_function("""!document.body.classList.contains('opening-page') &&
        !document.querySelector('.bottom-nav').style.getPropertyValue('--target')""")
    assert page.url == base + '/tasks'
    assert not page.locator('.page-arrival').count()

    # Реальное касание Chromium создаёт click с isPrimary=false. При медленном
    # ответе проверяем промежуточный кадр, а не только конечную страницу.
    def delayed(route):
        time.sleep(.50)
        route.fallback()

    page.route(base + TECH.path, delayed, times=1)
    page.evaluate("""() => {
      const nav = document.querySelector('.bottom-nav');
      nav.addEventListener('click', () => setTimeout(() => {
        sessionStorage.setItem('test.slot', nav.style.getPropertyValue('--target'));
        const overlay = document.querySelector('.page-arrival');
        sessionStorage.setItem('test.transition', overlay?.innerText || '');
        sessionStorage.setItem('test.noCover', String(overlay?.offsetHeight <= 1));
        // Даже при повторном касании допускается только один переход.
        window.addEventListener('click',event=>{
          sessionStorage.setItem('test.repeated',String(event.defaultPrevented));
          event.preventDefault();
        },{once:true});
        nav.querySelector('a[href="/uchet/tech-warehouse"]').click();
      }, 210), {once:true});
      window.trmkMobile.dockBadge(7);
    }""")
    page.add_init_script("""document.addEventListener('readystatechange', () => {
      if (document.readyState === 'interactive') {
        const badge = document.querySelector('.bottom-nav .notice-badge');
        window.firstBadge = badge && !badge.hidden ? badge.textContent : '';
      }
    });""")
    switch(TECH.path)
    assert page.evaluate("sessionStorage.getItem('test.slot')") == '2'
    assert 'Загрузка' in page.evaluate("sessionStorage.getItem('test.transition')")
    assert page.evaluate("sessionStorage.getItem('test.noCover')") == 'true'
    assert page.evaluate("sessionStorage.getItem('test.repeated')") == 'true'
    assert page.evaluate('firstBadge') == '7'
    assert page.locator('.bottom-nav').evaluate("e => getComputedStyle(e).viewTransitionName") == 'none'
    page.wait_for_function("document.querySelector('.bottom-nav .notice-badge').textContent !== '7'")
    for store, qty in reversed(drafts):
        if store == UNIT:
            page.tap('.bottom-nav button')
            page.tap(f'#drawer a[href="{store.path}"]')
            page.wait_for_url(base + store.path)
        early = page.evaluate('firstLayout')
        assert early['menu'] and early['glass'] == 'liquid' and early['dense'] and not early['summary'], early
        assert abs(page.locator('.bottom-nav').bounding_box()['y'] - early['top']) < 1
        assert abs(page.locator('#stock-q').bounding_box()['y'] - early['search']) < 2
        page.tap('#openInventory')
        page.fill('#countQuery', 'Черновик')
        page.wait_for_selector('#countRows .count-row:has-text("Черновик")')
        assert page.inner_text('#countRows .count-row strong') == f'{qty} шт.'
        page.tap('#countClose')
        # Нажатие на остаток открывает карточку. Вложенные кнопки не должны его повторять.
        pick = page.locator('.stock-line .pick').first
        pick.tap()
        assert pick.is_checked() and not page.is_visible('#stockCard')
        pick.tap()
        page.locator('.stock-line .balance-cell').first.tap()
        page.wait_for_selector('#stockCard[open]')
        page.tap('#closeCard')
        bar = page.locator('.bottom-nav')
        top = bar.bounding_box()['y']
        page.evaluate('window.scrollTo(0, 460)')
        page.wait_for_function("""document.querySelector('.wrap>.header').getBoundingClientRect().bottom <= 0
            && document.getElementById('stock-q').getBoundingClientRect().top < 25""")
        assert page.locator('#stock-q').bounding_box()['y'] >= 0
        assert bar.bounding_box()['y'] == top
        page.evaluate('window.scrollTo(0, 360)')
        page.wait_for_function("document.querySelector('.wrap>.header').getBoundingClientRect().top >= 0")
        if store == TECH:
            switch('/tasks')
            switch(TECH.path)
            page.wait_for_function('Math.abs(window.scrollY-360) <= 1')

    switch('/registry')
    page.tap('.mobile-more')
    page.tap('#summaryToggle')
    page.wait_for_selector('#summary')
    assert snapshot() == before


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
        page.close()
        page = browser.new_page(is_mobile=True, has_touch=True, viewport=dict(width=390, height=844))
        page.set_default_timeout(6500)
        page.route("**/*", serve)
        page.on("pageerror", lambda e: errors.append(str(e)))
        check_navigation(page, client, db)
        assert not errors, errors
        browser.close()
    db.close()
    print('OK: mobile workspace')

if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        run()
