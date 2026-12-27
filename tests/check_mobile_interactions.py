"""TRMK Mobile 2.4. Проверки на временной БД с реальными маршрутами приложения."""
import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = 'http://mobile.test'


def run():
    from app import app
    from config import DB_NAME
    from security import pwd_context
    from stock_config import UNIT, TECH

    permissions = ['menu.tasks', 'menu.tech_warehouse']
    with sqlite3.connect(DB_NAME) as db:
        password = pwd_context.hash('test-only')
        db.execute("UPDATE users SET password_hash=? WHERE role='admin'", (password,))
        uid = db.execute("INSERT INTO users(username,password_hash,permissions) VALUES('Reader',?,?)",
                         (password, json.dumps(permissions))).lastrowid
        for store, qty in [(UNIT, 11), (TECH, 21)]:
            db.execute(f"INSERT INTO {store.moves}(name,category,unit,qty,operation) VALUES(?,?,'шт.',?,'in')",
                       ('Крепёж <A> & B', store.categories[0], qty))
        for name, owner in [('Крепёж мой', 'Reader'), ('Крепёж другой', 'admin')]:
            db.execute("INSERT INTO tasks(title,created_by,assigned_to) VALUES(?,'admin',?)", (name, owner))

    def saved():
        with sqlite3.connect(DB_NAME) as db:
            return set(json.loads(db.execute('SELECT permissions FROM users WHERE id=?', (uid,)).fetchone()[0]))

    def login(name):
        client = TestClient(app, follow_redirects=False)
        assert client.post('/login', data=dict(username=name, password='test-only')).status_code == 303
        return client

    admin, reader = login('admin'), login('Reader')
    query = '/api/global_search?q=КРЕПЕЖ'
    data = admin.get(query).json()
    assert [row['section'] for row in data] == ['warehouse', 'tech_warehouse', 'tasks', 'tasks']
    assert '11 шт.' in data[0]['meta'] and '21 шт.' in data[1]['meta']
    assert [row['section'] for row in reader.get(query).json()] == ['tech_warehouse', 'tasks']
    assert reader.get(query + '&section=warehouse').json() == []
    page_html = reader.get('/search?q=КРЕПЕЖ').text
    assert 'Крепёж другой' not in page_html and '11 шт.' not in page_html
    assert 'Крепёж &lt;A&gt; &amp; B' in page_html and 'Крепёж мой' in page_html
    assert reader.get('/api/tasks/stats').status_code == 403

    client = reader

    def serve(route):
        req = route.request
        url = urlsplit(req.url)
        if url.hostname != 'mobile.test':
            return route.abort()
        if url.path.startswith('/static/'):
            return route.fulfill(path=ROOT / url.path.lstrip('/'))
        response = client.request(req.method, url.path + '?' + url.query, content=req.post_data_buffer,
                                  headers={'content-type': req.headers.get('content-type', '')})
        route.fulfill(status=response.status_code, body=response.content, headers=dict(response.headers))

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'))
        page = browser.new_page(viewport=dict(width=320, height=740), has_touch=True, is_mobile=True,
                                reduced_motion='reduce')
        page.route('**/*', serve)
        page.set_default_timeout(6000)
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.goto(BASE + '/tasks')
        assert not page.is_visible('#tabBtnStats')
        page.keyboard.press('Control+k')
        page.wait_for_selector('#globalSearchInput')
        assert page.locator('#searchScopes option').evaluate_all(
            'list=>list.map(x=>x.value)') == ['', 'tech_warehouse', 'tasks']
        page.route('**/api/global_search?*', lambda route: route.abort(), times=1)
        page.fill('#globalSearchInput', 'крепеж')
        page.click('#searchResults button:has-text("Повторить")')
        page.wait_for_selector('#searchResults a[href^="/tasks"]')
        page.select_option('#searchScopes', 'tech_warehouse')
        page.wait_for_selector('#searchResults a[href^="/uchet/tech-warehouse"]')
        assert page.locator('#searchResults a').count() == 1
        assert page.inner_text('#searchResults mark') == 'Крепёж'
        assert page.eval_on_selector('#searchModal .search-modal-content', 'n=>n.scrollWidth<=n.clientWidth')
        page.tap('#searchModal .search-all')
        page.wait_for_selector('.result-item')
        assert page.locator('.result-item').count() == 1
        assert page.inner_text('.result-item strong') == 'Крепёж <A> & B'
        page.tap('.result-item')
        page.wait_for_selector('#stockTable .changed')
        assert '/uchet/tech-warehouse' in page.url
        page.goto(BASE + '/tasks')
        page.evaluate('openSearch()')
        page.fill('#globalSearchInput', 'крепёж мой')
        page.wait_for_selector('#searchResults a')
        page.press('#globalSearchInput', 'Enter')
        page.wait_for_selector('.task-card.result-focus')

        client = admin
        page.goto(BASE + '/tasks')
        page.tap('.fab')
        page.fill('#taskTitle', 'Несохранённое')
        page.evaluate("""() => {
            Object.defineProperty(visualViewport,'height',{value:325});
            visualViewport.dispatchEvent(new Event('resize'));
        }""")
        page.wait_for_function("document.querySelector('#taskSubmit').getBoundingClientRect().bottom<=325")
        header = page.locator('#taskModal .sheet-heading').bounding_box()
        touch = page.context.new_cdp_session(page)
        for event, dy in [('touchStart', 0), ('touchMove', 32), ('touchMove', 88), ('touchEnd', 88)]:
            points = [] if event == 'touchEnd' else [dict(x=100, y=header['y'] + dy + 10)]
            touch.send('Input.dispatchTouchEvent', dict(type=event, touchPoints=points))
        touch.detach()
        page.tap('#workConfirm [value=cancel]')
        page.wait_for_selector('#workConfirm', state='detached')
        assert page.input_value('#taskTitle') == 'Несохранённое'
        page.tap('#taskModal .sheet-x')
        page.tap('#workAccept')
        page.wait_for_selector('#taskModal', state='hidden')
        page.goto(BASE + '/admin')
        row = page.locator(f'.account-row[data-uid="{uid}"]')
        dialog = row.locator('.rights-sheet')
        for discard in (True, False):
            row.locator('.open-rights').tap()
            dialog.locator('.permission-filter').fill('акб')
            check = dialog.locator('[data-perm="menu.akb"]')
            assert not check.is_checked()
            check.check()
            dialog.locator('.permission-filter').fill('задачи')
            assert not check.is_visible()
            assert dialog.locator('[data-perm="menu.tasks"]').is_checked()
            assert '1' in dialog.locator('[data-perm-status]').inner_text()
            if discard:
                dialog.locator('.sheet-x').tap()
                page.tap('#workAccept')
            else:
                dialog.locator('[data-save-perms]').tap()
            dialog.wait_for(state='hidden')
            assert saved() == set(permissions + ([] if discard else ['menu.akb']))
        assert not errors, errors
        browser.close()
    print('OK: search, isolated stores, task links, swipe, keyboard, permission edits')


if __name__ == '__main__':
    sys.path.insert(0, str(ROOT))
    with tempfile.TemporaryDirectory() as work:
        os.chdir(work)
        run()
