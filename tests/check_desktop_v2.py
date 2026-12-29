"""Personal layout, search commands, menus and scanning. Chromium against an isolated TestClient."""
import os
import sqlite3
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = 'https://desktop.test'


def run():
    from app import app
    from config import DB_NAME
    from security import pwd_context
    from stock_config import UNIT, TECH

    db = sqlite3.connect(DB_NAME)
    name = 'АА Кабель'
    with db:
        password = pwd_context.hash('test-only')
        db.execute("UPDATE users SET password_hash=? WHERE role='admin'", (password,))
        db.execute("""INSERT INTO users(username,password_hash,permissions)
                      VALUES('reader',?,'["menu.dashboard","menu.tech_warehouse"]')""", (password,))
        db.execute("INSERT INTO items(title,quantity,urgency,created_by,created_at,comment) "
                   "VALUES(?,'5','medium','admin','22.12.2026 10:00','Для мастерской')", (name,))
        for store in (UNIT, TECH):
            db.execute(f"INSERT INTO {store.moves}(name,category,qty) VALUES(?,?,12)",
                       (name, store.categories[0]))
            db.execute(f"INSERT INTO {store.notes} VALUES(?,?,?,?)", (name, store.categories[0], 'шт.', 'Полка 17'))
        db.executemany("""INSERT INTO farm_printers(name,host,serial,enabled,camera_preview,access_cipher)
                          VALUES(?,?,?,1,1,'test-only')""", [(f'H2S {i}', f'{i}.invalid', f'DEMO{i}') for i in (1, 2)])
        db.execute("""INSERT INTO print_models(title,category,material,tags,notes,updated,made,issued,set_size)
                      VALUES('Корпус','Детали','PLA','','','2026-12-20',16,4,3)""")

    def snapshot():
        return [db.execute(f'SELECT * FROM {table} ORDER BY id').fetchall() for table in
                ('users', 'items', 'tasks', 'print_models', TECH.moves, UNIT.moves, TECH.counts, UNIT.counts)]

    client = TestClient(app, follow_redirects=False)
    images, errors = [], []

    def serve(route):
        req = route.request
        address = urlsplit(req.url)
        path = address.path
        if address.hostname != 'desktop.test':
            return route.abort()
        if path.startswith('/static/'):
            return route.fulfill(path=ROOT / path.lstrip('/'))
        if path == '/api/printers/status':
            return route.fulfill(json={'1': dict(status='connected', gcode_state='IDLE'),
                                       '2': dict(status='connected', gcode_state='RUNNING')})
        if path.endswith('/camera'):
            images.append(path)
            return route.fulfill(content_type='image/svg+xml',
                                 body='<svg xmlns="http://www.w3.org/2000/svg" width="64" height="36"></svg>')
        response = client.request(req.method, path + '?' + address.query, content=req.post_data_buffer,
                                  headers={'content-type': req.headers.get('content-type', ''), 'origin': BASE})
        route.fulfill(status=response.status_code, content_type=response.headers.get('content-type'),
                      body=response.content, headers=dict(response.headers))

    def login(username):
        assert client.post('/login', data=dict(username=username, password='test-only')).status_code == 303

    login('admin')
    original = snapshot()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'))
        page = browser.new_page(viewport=dict(width=1366, height=800), reduced_motion='reduce')
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.set_default_timeout(16000)
        page.add_init_script('window.WebSocket = class {close(){}}')
        page.route('**/*', serve)
        page.goto(BASE + '/')
        page.click('.board-settings')
        page.drag_and_drop('[data-id=total-warehouse]', '[data-id=total-registry]')
        assert page.get_attribute('#boardList .board-row:first-child', 'data-id') == 'total-warehouse'
        page.click('[data-id=total-warehouse] [data-width="2"]')
        page.uncheck('[data-id=total-akb] input')
        for widget in ('shortages', 'farm', 'products'):
            page.check(f'[data-id={widget}] input')
        page.check('#boardChoices input[value="new-registry"]')
        page.click('#boardEditor footer button:last-child')
        page.reload()
        page.wait_for_selector('.personal-grid')
        assert page.get_attribute('.personal-grid > :first-child', 'href') == UNIT.path
        assert page.locator('.personal-grid > :first-child').evaluate("e => e.offsetWidth/e.parentElement.offsetWidth") > .44
        assert not page.locator('.overview .metric.rose').count()
        assert page.get_attribute('.board-pins a', 'href') == BASE + '/registry#new'
        assert page.locator('.board-products a span').all_text_contents() == ['16', '4', '12']
        assert page.locator('[data-widget=shortages] a').count() == 4
        page.locator('[data-printer="1"] button').scroll_into_view_if_needed()
        page.wait_for_selector('[data-printer="1"] small:text("Свободен")')
        assert not images
        page.click('[data-printer="1"] button')
        page.wait_for_selector('#boardCamera img:visible')
        assert images == ['/api/printers/1/camera']
        page.keyboard.press('Escape')
        page.click('.board-settings')
        page.click('#boardEditor footer button:first-child')
        page.keyboard.press('Escape')
        assert page.locator('.personal-grid').count()
        page.set_viewport_size(dict(width=390, height=844))
        page.wait_for_selector('.metrics .metric.rose')
        assert not page.locator('.board-settings').count()
        page.set_viewport_size(dict(width=1366, height=800))
        page.wait_for_selector('.board-pins')

        def command(phrase):
            page.keyboard.press('Control+k')
            page.fill('#globalSearchInput', phrase)
            page.keyboard.press('Enter')

        page.evaluate('''() => {
            const key = 'trmk.view.' + document.getElementById('drawer').dataset.account + './uchet/tech-warehouse';
            sessionStorage.setItem(key,
              JSON.stringify({query:'q=previous&page=3'}));
        }''')
        command('Показать закончившиеся товары')
        assert page.locator('#quickSections a').count() == 2
        page.keyboard.press('ArrowDown')
        page.keyboard.press('ArrowDown')
        page.keyboard.press('Enter')
        page.wait_for_url('**/tech-warehouse?level=empty**')
        assert not page.locator('.show-card').count()
        command('Создать задачу')
        page.wait_for_selector('#taskModal.show')
        assert page.evaluate('''workUI.read("/uchet/tech-warehouse").query''') == 'q=previous&page=3'
        page.goto(BASE + '/')
        command('Создать заявку')
        page.wait_for_selector('#addModal.show')
        page.goto(BASE + '/registry')
        page.locator('tr .request-name').first.hover()
        page.wait_for_selector('.desk-preview:has-text("Для мастерской")')
        command('Найти кабель')
        page.wait_for_url('**/search?*')
        assert page.locator('.result-item').count()
        command('Показать свободные принтеры')
        page.wait_for_selector('#gallery .farm-card:visible')
        assert page.locator('#gallery .farm-card:visible').count() == 1
        page.click('#farmReturn')
        assert page.locator('#gallery .farm-card:visible').count() == 2
        command('Открыть склад ТЭЧ')
        page.wait_for_selector('.show-card')

        def select(text):
            row.click(button='right')
            page.get_by_role('menuitem', name=text, exact=True).click()

        for store in (TECH, UNIT):
            page.goto(BASE + store.path + '?q=Кабель')
            row = page.get_by_role('button', name=name, exact=True)
            row.hover()
            page.wait_for_selector('.desk-preview:has-text("Полка 17")')
            row.press('Shift+F10')
            page.wait_for_selector('#stockContext:not([hidden])')
            page.keyboard.press('Escape')
            select('Расход')
            assert page.input_value('.row-menu:visible select[name=operation]') == 'out'
            select('Приход')
            assert page.input_value('.row-menu:visible select[name=operation]') == 'in'
            select('Удалить наименование')
            page.click('#workConfirm [value=cancel]')
            page.wait_for_selector('#workConfirm', state='detached')
            select('Редактировать')
            page.wait_for_selector('#cardName:focus')
            page.click('#closeCard')
            select('QR-этикетка')
            page.wait_for_selector('#stockLabel svg')
            url = page.get_attribute('#stockLabel a', 'href')
            assert url.startswith(BASE + store.path + '?label=')
            page.set_viewport_size(dict(width=375, height=812))
            page.goto(url)
            page.wait_for_selector('#stockCard[open] #cardBody:visible')
            assert page.inner_text('#stockTitle') == name
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            page.set_viewport_size(dict(width=1366, height=800))
            page.click('#closeCard')
            select('Создать заявку')
            page.wait_for_selector('#addModal.show')
            assert page.input_value('#itemTitle') == name

        client.get('/logout')
        login('reader')
        page.goto(BASE + '/')
        page.wait_for_selector('.board-settings')
        assert not page.locator('.board-pins').count()
        page.click('.board-settings')
        assert not page.locator('[data-id=farm],[data-id=products],[data-id=total-warehouse]').count()
        page.keyboard.press('Escape')
        command('Показать закончившиеся товары')
        page.wait_for_url('**/tech-warehouse?level=empty**')
        page.goto(BASE + TECH.path)
        page.locator('.show-card').first.click(button='right')
        assert page.locator('#stockContext button').all_text_contents() == [
            'Открыть карточку', 'История движений', 'Копировать название']
        assert not errors, errors
        browser.close()
    assert snapshot() == original
    db.close()
    print('OK: desktop settings, commands, preview, permission-aware menus, mobile QR and unchanged records')


if __name__ == '__main__':
    sys.path.insert(0, str(ROOT))
    with tempfile.TemporaryDirectory() as work:
        os.chdir(work)
        run()
