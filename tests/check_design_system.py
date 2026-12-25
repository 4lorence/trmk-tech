"""Shared visual contract across all workspaces, both themes, and isolated sign-in/kiosk."""
import os
import sqlite3
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
PAGES = ['/', '/registry', '/uchet/warehouse', '/uchet/tech-warehouse', '/uchet/akb',
         '/documents', '/tasks', '/info', '/models', '/printers', '/admin',
         '/admin?tab=analytics', '/search?q=Проверка', '/uchet/warehouse/legacy']


def run():
    from app import app
    from config import DB_NAME
    from security import pwd_context

    client = TestClient(app, follow_redirects=False)
    with sqlite3.connect(DB_NAME) as db:
        password = pwd_context.hash('test-only')
        db.execute("UPDATE users SET password_hash=? WHERE role='admin'", (password,))
        db.execute("INSERT INTO users(username,password_hash,permissions) VALUES('Terminal',?,'[\"kiosk\"]')",(password,))
        db.execute("INSERT INTO items(title,quantity,urgency,created_by,created_at) VALUES('Проверка','1 шт.','medium','admin','2026-01-01')")
        db.execute("INSERT INTO tasks(title,created_by,assigned_to,status) VALUES('Проверка','admin','admin','progress')")
        original = db.execute("SELECT id,title,status FROM items").fetchall()
        original_tasks = db.execute("SELECT id,title,status FROM tasks").fetchall()

    def serve(route):
        req = route.request
        url = urlsplit(req.url)
        if url.hostname != 'design.test':
            return route.abort()
        if url.path.startswith('/static/'):
            # Tests of authorization use the real middleware in check_kiosk_access.
            return route.fulfill(path=ROOT / url.path.lstrip('/'))
        response = client.request(req.method, url.path + '?' + url.query,
                                  content=req.post_data_buffer,
                                  headers={'content-type': req.headers.get('content-type','')})
        route.fulfill(status=response.status_code, content_type=response.headers.get('content-type'),
                      body=response.content, headers=dict(response.headers))

    palette = """() => {
      const root=getComputedStyle(document.documentElement);
      return ['--bg-base','--surface-0','--text-primary','--text-secondary','--accent','--primary',
              '--danger','--warning','--success','--radius-sm','--radius-md','--control','--touch']
             .map(key=>root.getPropertyValue(key).trim());
    }"""
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'))
        page = browser.new_page(viewport={'width':1366,'height':768}, reduced_motion='reduce')
        page.route('**/*', serve)
        page.add_init_script("localStorage.setItem('theme', localStorage.getItem('theme') || 'light')")
        page.goto('http://design.test/login')
        assert page.locator('#drawer').count()==0 and page.locator('form input').count()==2
        assert 'TRMK' not in page.content()
        page.emulate_media(color_scheme='light')
        page.reload()
        light=page.evaluate(palette)
        assert light[0]=='#f5f7fa'
        assert page.locator('button.submit').evaluate("e=>getComputedStyle(e).backgroundColor")=='rgb(49, 94, 219)'
        assert client.post('/login',data=dict(username='admin',password='test-only')).status_code==303
        for theme in ['light','dark']:
            expected = light if theme=='light' else None
            page.evaluate("theme=>localStorage.setItem('theme',theme)",theme)
            for width,height in [(1366,768),(390,844),(320,568)]:
                page.set_viewport_size(dict(width=width,height=height))
                for path in PAGES:
                    response=page.goto('http://design.test'+path)
                    assert response.status==200,(path,response.status)
                    page.wait_for_selector('#drawer',state='attached')
                    assert page.locator('link[href*="design-system.css"]').count()==1,path
                    tokens=page.evaluate(palette)
                    assert all(tokens),(path,tokens)
                    if expected is None: expected=tokens
                    assert tokens==expected,(path,tokens,expected)
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(theme,width,path)
                    assert page.locator('#drawer a.drawer-link:not([aria-label])').count()==0,path
                    assert page.locator('#drawer a.drawer-link.active:not([aria-current=page])').count()==0,path
                    if path.startswith('/search'):
                        assert page.get_by_role('button',name='Найти',exact=True).is_visible()
                        assert page.get_by_role('button',name='Найти',exact=True).evaluate('e=>getComputedStyle(e).backgroundColor')=='rgb(49, 94, 219)'
                        assert page.locator('#drawer button[aria-current=page]').count()==1
                        assert page.locator('.search-input').evaluate('e=>getComputedStyle(e).color') != 'rgba(0, 0, 0, 0)'
                    if path=='/printers':
                        assert page.locator('#farmView').evaluate('e=>getComputedStyle(e).appearance')=='auto'
                    if path=='/tasks' and width==1366:
                        page.wait_for_selector('.status-badge.status-progress')
                    if os.getenv('DESIGN_SCREENSHOTS') and width==1366:
                        name=path.strip('/').replace('/','-').split('?')[0] or 'home'
                        page.screenshot(path=str(Path(os.environ['DESIGN_SCREENSHOTS']) / f'{theme}-{name}.jpg'))
            print('OK:',theme,'all workspaces, 1366/390/320 px, shared tokens, accessible navigation')
        client.get('/logout')
        assert client.post('/login',data=dict(username='Terminal',password='test-only')).headers['location']=='/kiosk'
        page.evaluate("localStorage.setItem('theme','light')")
        for width,height in [(1366,768),(390,844),(320,568)]:
            page.set_viewport_size(dict(width=width,height=height))
            assert page.goto('http://design.test/kiosk').status==200
            assert page.evaluate(palette)==light
            assert page.is_visible('#submitBtn') and page.locator('#drawer').count()==0
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        browser.close()
    with sqlite3.connect(DB_NAME) as db:
        assert db.execute('SELECT id,title,status FROM items').fetchall()==original
        assert db.execute('SELECT id,title,status FROM tasks').fetchall()==original_tasks
        assert db.execute('PRAGMA integrity_check').fetchone()==('ok',)
    print('OK: design contract, themes, kiosk, neutral login and unchanged data')


if __name__=='__main__':
    sys.path.insert(0,str(ROOT))
    with tempfile.TemporaryDirectory() as work:
        os.chdir(work)
        run()
