"""Проверка двух устанавливаемых приложений на локальном сервере с временной БД."""
from io import BytesIO
import json
import os
from pathlib import Path
import socket
import sqlite3
import sys
import tempfile
import threading
import time

from PIL import Image
from playwright.sync_api import sync_playwright
import uvicorn

ROOT = Path(__file__).resolve().parents[1]


def run():
    from app import app
    from templates.shared import CACHED_ASSETS, UI_ASSETS
    import database
    from security import pwd_context

    with sqlite3.connect(database.DB_NAME) as db:
        hashed = pwd_context.hash('test-only')
        db.execute("UPDATE users SET password_hash=? WHERE role='admin'", (hashed,))
        db.execute("""INSERT INTO users(username,password_hash,role,permissions)
                      VALUES ('Terminal',?,'user','["kiosk"]')""", (hashed,))

    with socket.socket() as sock, sync_playwright() as pw:
        sock.bind(('127.0.0.1', 0))
        url = f'http://127.0.0.1:{sock.getsockname()[1]}'
        server = uvicorn.Server(uvicorn.Config(app, log_level='error'))
        thread = threading.Thread(target=server.run, kwargs={'sockets': [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(.05)
            assert server.started
            browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'))
            guest = pw.request.new_context(base_url=url)
            assert guest.get('/static/manifest.json').status == 200
            assert guest.get('/static/uploads/private.jpg').status == 401
            assert guest.get('/static/js/app.js').status == 401
            assert guest.get('/api/kiosk/items').status == 401
            assert guest.get('/sw.js').status == 200
            for name, path in [('admin', '/'), ('Terminal', '/kiosk')]:
                context = browser.new_context(viewport={'width': 390, 'height': 820})
                page = context.new_page()
                page.set_default_timeout(5000)
                cdp = context.new_cdp_session(page)
                cdp.send('Page.enable')
                page.goto(url + '/login')
                page.fill('[name=username]', name)
                page.fill('[name=password]', 'test-only')
                page.click('button.submit')
                page.wait_for_url(url + path)
                page.wait_for_function('navigator.serviceWorker.controller !== null')
                assert page.evaluate('navigator.serviceWorker.ready.then(r=>r.scope)') == url + '/'
                report = cdp.send('Page.getAppManifest')
                assert not report['errors'], report
                manifest = json.loads(report['data'])
                assert manifest['id'] == manifest['start_url'] == manifest['scope'] == path
                assert manifest['display'] == 'standalone'
                assert guest.get(report['url']).json() == manifest
                assert {i['sizes'] for i in manifest['icons']} == {'192x192', '512x512'}
                for icon in manifest['icons']:
                    response = guest.get(icon['src'])
                    assert guest.head(icon["src"]).status == 200
                    assert response.headers['content-type'] == 'image/png'
                    with Image.open(BytesIO(response.body())) as image:
                        assert image.format == 'PNG' and image.size == tuple(map(int, icon['sizes'].split('x')))
                        image.verify()
                assert not cdp.send('Page.getInstallabilityErrors')['installabilityErrors']
                # В headless Chromium нет системного диалога. Проверяем обработчик отдельно.
                page.evaluate("""() => {
                    const ev = new Event('beforeinstallprompt', {cancelable:true});
                    ev.prompt = () => window.prompted = true;
                    window.dispatchEvent(ev);
                }""")
                if path == '/':
                    page.click('.burger')
                page.click('#installApp')
                assert page.evaluate('window.prompted') and page.is_hidden('#installApp')
                if path == '/kiosk':
                    assert context.request.get(url + '/api/items').status == 403
                    assert context.request.get(url + '/static/js/app.js').status == 403
                else:
                    assert context.request.get(url + '/kiosk').status == 403
                    for asset, version in CACHED_ASSETS.items():
                        target = url + asset + '?' + version
                        assert guest.get(target).status == 401
                        result = context.request.get(target)
                        assert result.status == 200 and 'immutable' in result.headers['cache-control']
                    assert 'immutable' not in context.request.get(url+'/static/js/app.js?v=old').headers.get('cache-control','')
                    assert 'immutable' not in context.request.get(url+'/static/stock.css?v=old').headers.get('cache-control','')
                    for private in ('/', '/api/notifications?summary=true', '/uchet/tech-warehouse'):
                        assert 'no-store' in context.request.get(url+private).headers['cache-control']
                    page.goto(url + '/tasks')
                    reused = page.evaluate("""() => performance.getEntriesByType('resource')
                      .filter(r => r.name.includes('/static/') && r.transferSize === 0 && r.decodedBodySize > 0)
                      .map(r => new URL(r.name).pathname)""")
                    assert set(UI_ASSETS) <= set(reused), reused
                    # Касание разрешённой ссылки прогревает только CSS и учитывает экономию трафика.
                    styles = page.evaluate("""() => {
                      const link = document.querySelector('.bottom-nav a[href="/uchet/tech-warehouse"]');
                      const connection = {saveData:true, effectiveType:'4g'};
                      Object.defineProperty(navigator,'connection',{value:connection});
                      Object.defineProperty(navigator,'deviceMemory',{value:4});
                      const hints = () => [...document.querySelectorAll('link[rel=prefetch]')].map(e=>e.getAttribute('href'));
                      const touch = () => link.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,button:0}));
                      touch();
                      const limited = hints();
                      connection.saveData = false;
                      touch();
                      touch();
                      return [limited,hints()];
                    }""")
                    assert styles == [[], ['/static/stock.css?' + CACHED_ASSETS['/static/stock.css']]]
                    page.goto(url + '/')
                page.reload()
                assert page.url == url + path
                context.set_offline(True)
                page.reload()
                page.get_by_text('Нет связи с сервером').wait_for()
                context.set_offline(False)
                page.click('a')
                page.wait_for_url(url + path)
                context.clear_cookies()
                page.goto(url + path)
                page.wait_for_url(url + '/login')
                context.close()
            guest.dispose()
            browser.close()
        finally:
            server.should_exit = True
            thread.join(5)
    print('OK: site and kiosk manifests, icons, worker, offline, roles, login')


if __name__ == '__main__':
    sys.path.insert(0, str(ROOT))
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        os.symlink(ROOT / 'static', 'static', target_is_directory=True)
        run()
