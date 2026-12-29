"""Desktop controls, role-aware shortcuts and resizing. Synthetic data only."""
import os
import sqlite3
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = 'http://desktop.test'


def snapshot(db):
    return [db.execute(sql).fetchall() for sql in (
        'SELECT id, username, role, permissions FROM users ORDER BY id',
        'SELECT * FROM items ORDER BY id',
        'SELECT * FROM tasks ORDER BY id',
    )]


def run():
    from app import app
    from config import DB_NAME
    from security import pwd_context

    client = TestClient(app, follow_redirects=False)
    with sqlite3.connect(DB_NAME) as db:
        password = pwd_context.hash('test-only')
        db.execute("UPDATE users SET password_hash=? WHERE role='admin'", (password,))
        db.execute("INSERT INTO users(username,password_hash,permissions) VALUES('viewer',?,?)",
                   (password, '["menu.dashboard","menu.tech_warehouse"]'))
        db.executemany("INSERT INTO items(title,quantity,urgency,created_by,created_at) "
                       "VALUES(?,'1','medium',?,'20.12.2026 10:00')",
                       [(f'Заявка {i}', f'Сотрудник {i}') for i in range(12)])
        db.execute("INSERT INTO tasks(title,created_by,assigned_to,status) "
                   "VALUES('Первая','admin','admin','progress')")
        before = snapshot(db)

    def serve(route):
        req = route.request
        address = urlsplit(req.url)
        if address.hostname != 'desktop.test':
            return route.abort()
        if address.path.startswith('/static/'):
            return route.fulfill(path=ROOT / address.path.lstrip('/'))
        response = client.request(req.method, address.path + '?' + address.query,
                                  content=req.post_data_buffer,
                                  headers={'content-type': req.headers.get('content-type', '')})
        route.fulfill(status=response.status_code, content_type=response.headers.get('content-type'),
                      body=response.content, headers=dict(response.headers))

    def login(username):
        result = client.post('/login', data=dict(username=username, password='test-only'))
        assert result.status_code == 303

    login('admin')
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'))
        page = browser.new_page(viewport=dict(width=1280, height=720), reduced_motion='reduce')
        page.set_default_timeout(10000)
        page.route('**/*', serve)
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto(BASE + '/registry')
        page.wait_for_selector('.desk-person')
        assert page.get_attribute('.filter-btn[data-filter=all]', 'data-total') == '12'
        for width in (1100, 1280, 1366, 1920):
            page.set_viewport_size(dict(width=width, height=720))
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            assert page.locator('.table-wrap').bounding_box()['height'] >= 460
        page.click('#summaryToggle')
        assert page.evaluate("document.getElementById('summary').hidden")
        page.click('#summaryToggle')
        page.click('.desk-person')
        page.fill('#deskPeople input', 'нет совпадений')
        assert page.is_visible('#deskPeople p')
        page.fill('#deskPeople input', 'сОТРУдник 9')
        page.keyboard.press('ArrowDown')
        page.keyboard.press('Enter')
        assert not page.is_visible('#deskPeople')
        assert page.input_value('#personFilter') == 'Сотрудник 9'
        assert page.locator('.filter-btn.active').get_attribute('data-total') == '12'
        assert page.locator('tbody tr:visible').count() == 1
        page.click('#clearFilters')
        assert page.inner_text('.desk-person') == 'Все заказчики'
        page.click('.desk-person')
        page.set_viewport_size(dict(width=390, height=844))
        page.wait_for_selector('#deskPeople', state='detached')
        assert not page.locator('.desk-person').count()
        page.set_viewport_size(dict(width=1280, height=720))
        page.wait_for_selector('.desk-person')
        assert page.locator('.desk-person').count() == 1

        page.goto(BASE + '/tasks')
        page.wait_for_selector('.task-card')
        assert page.is_visible('.header .fab')
        page.get_by_role('radio', name='В работе', exact=True).check()
        assert page.input_value('#taskFilter') == 'progress'
        page.click('#taskReset')
        assert page.get_by_role('radio', name='Все статусы').is_checked()
        page.locator('.header .fab').click(trial=True, timeout=1800)
        page.click('.undo-filter .toast-btn')
        assert page.get_by_role('radio', name='В работе', exact=True).is_checked()
        page.set_viewport_size(dict(width=900, height=720))
        page.wait_for_selector('#taskFilter')
        assert not page.locator('.desk-segments').count()
        assert page.input_value('#taskFilter') == 'progress'
        page.set_viewport_size(dict(width=1280, height=720))
        page.wait_for_selector('.desk-segments')
        assert page.get_by_role('radio', name='В работе', exact=True).is_checked()

        page.keyboard.press('Control+k')
        page.fill('#globalSearchInput', 'склад')
        assert page.locator('#quickSections a').count() == 2
        page.select_option('#searchScopes', 'tech_warehouse')
        assert not page.is_visible('#quickSections')
        page.keyboard.press('Escape')
        page.goto(BASE + '/')
        client.get('/logout')
        login('viewer')
        page.goto(BASE + '/')
        page.keyboard.press('Control+k')
        page.wait_for_selector('#quickSections')
        assert page.locator('#quickSections a').evaluate_all(
            'links => links.map(link => link.pathname)') == ['/', '/uchet/tech-warehouse']
        page.fill('#globalSearchInput', 'склад')
        page.keyboard.press('ArrowDown')
        page.keyboard.press('Enter')
        page.wait_for_url(BASE + '/uchet/tech-warehouse')
        assert not page.locator('#drawer a[href="/uchet/warehouse"],#drawer a[href="/admin"]').count()
        assert not errors, errors
        browser.close()
    with sqlite3.connect(DB_NAME) as db:
        assert snapshot(db) == before
        assert db.execute('PRAGMA integrity_check').fetchone() == ('ok',)
    print('OK: desktop controls, keyboard, permissions, resize, reset/undo and unchanged data')


if __name__ == '__main__':
    sys.path.insert(0, str(ROOT))
    with tempfile.TemporaryDirectory() as work:
        os.chdir(work)
        run()
