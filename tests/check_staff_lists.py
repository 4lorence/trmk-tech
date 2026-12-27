"""Независимые списки получателей и заказчиков в изолированной БД."""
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

    db = sqlite3.connect(database.DB_NAME)
    with db:
        hashed = pwd_context.hash("test-only")
        db.execute("UPDATE users SET password_hash=? WHERE role='admin'", (hashed,))
        db.execute("""INSERT INTO users(username,password_hash,role,permissions)
                      VALUES ('Desk',?,'user','["kiosk"]')""", (hashed,))
        db.execute("""INSERT INTO users(username,password_hash,role,permissions)
                      VALUES ('Reader',?,'user','["menu.registry"]')""", (hashed,))
        uid = db.execute("INSERT INTO users(username,role) VALUES('Сова','admin')").lastrowid
        db.execute("INSERT INTO tech_warehouse_moves(category,name,qty) VALUES('основной','Тест',10)")

    admin, terminal, reader = [TestClient(app, follow_redirects=False) for _ in range(3)]
    for client, name in [(admin, 'admin'),(terminal,'Desk'),(reader,'Reader')]:
        assert client.post('/login',data=dict(username=name,password='test-only')).status_code == 303
    path = f'/api/admin/users/{uid}/visibility'
    def recipients():
        return terminal.get('/api/kiosk/inventory?recipients=true').json()['recipients']

    def customers():
        return reader.get('/api/items/customers').json()

    from io import BytesIO
    from PIL import Image
    image = BytesIO()
    Image.new("RGB",(20,20),"blue").save(image,"PNG")
    assert admin.post(f"/api/admin/users/{uid}/avatar",files={"photo":("avatar.png",image.getvalue())}).is_success
    photo_url=f"/api/kiosk/recipient-photo/{uid}"
    assert terminal.get(photo_url).status_code==404
    assert reader.get(photo_url).status_code==403
    assert recipients() == customers() == ['Reader']
    change = dict(section='kiosk', visible=True)
    for client in (reader,terminal):
        assert client.patch(path,json=change).status_code == 403
    assert admin.patch(path,json=dict(section='role',visible=True)).status_code == 422
    assert admin.post('/api/admin/users',data=dict(username='Волна',role='admin',show_in_registry='on')).status_code == 303
    assert customers() == ['Reader','Волна'] and recipients() == ['Reader']

    def handler(client):
        def serve(route):
            req = route.request
            url = urlsplit(req.url)
            if url.hostname != 'staff.test':
                return route.abort()
            if url.path.startswith('/static/'):
                return route.fulfill(path=ROOT / url.path.lstrip('/'))
            result = client.request(req.method,url.path+'?'+url.query,content=req.post_data_buffer,
                                    headers={'content-type':req.headers.get('content-type','')})
            route.fulfill(status=result.status_code,content_type=result.headers.get('content-type'),body=result.content)
        return serve

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'))
        page = browser.new_page(viewport=dict(width=390,height=844))
        page.set_default_timeout(4000)
        page.route('**/*',handler(admin))
        page.goto('http://staff.test/admin')
        page.click('.add-user-summary')
        page.select_option('select[name=role]','admin')
        assert page.is_visible('#newAdminLists') and not page.is_visible('form.user-form .perm-checks')
        page.select_option('select[name=role]','user')
        assert not page.is_visible('#newAdminLists')
        toggle = page.locator(f'[data-uid="{uid}"] [data-list=kiosk]')
        assert not toggle.is_visible()
        page.click(f'[data-uid="{uid}"] .list-toggle')
        assert toggle.is_visible()
        with page.expect_response('**/visibility'):
            toggle.check()
        page.reload()
        assert toggle.is_checked()
        assert recipients() == ['Reader','Сова'] and customers() == ['Reader','Волна']
        assert admin.get('/kiosk').status_code == 403
        basket = dict(user_name='Сова',items=[dict(name='Тест',qty=1)])
        assert terminal.post('/api/kiosk/basket',json=basket).is_success
        order = dict(title='Тест',quantity='2',urgency='Средняя',created_by='Сова')
        assert reader.post('/api/items',json=order).status_code == 422
        assert admin.patch(path,json=dict(section='registry',visible=True)).is_success
        assert reader.post('/api/items',json=order).is_success
        assert 'value="Сова"' in reader.get('/registry').text
        database.init_db()
        assert 'Сова' in recipients() and 'Сова' in customers()
        desk = browser.new_page()
        desk.set_default_timeout(4000)
        desk.route('**/*',handler(terminal))
        desk.goto('http://staff.test/kiosk')
        desk.wait_for_selector('[data-user="Сова"] img')
        assert desk.locator('[data-user="Сова"] img').evaluate('async img=>{await img.decode();return img.naturalWidth}')==128
        desk.click('[data-user="Сова"]')
        assert 'Сова' in desk.inner_text('#selectedUser')
        desk.locator('.item-row').first.click()
        assert desk.is_enabled('#submitBtn')
        assert admin.patch(path,json=dict(section='kiosk',visible=False)).is_success
        assert terminal.get(photo_url).status_code==404
        desk.evaluate('refreshCount()')
        desk.wait_for_selector('[data-user="Сова"]', state='detached')
        assert desk.is_disabled('#submitBtn') and desk.locator('.cart-line').count() == 1
        assert terminal.post('/api/kiosk/basket',json=basket).status_code == 422
        assert 'Сова' in customers()
        assert admin.patch(path,json=dict(section='registry',visible=False)).is_success
        assert reader.post('/api/items',json=order).status_code == 422
        assert reader.get('/api/items').json()[0]['created_by'] == 'Сова'
        assert db.execute("SELECT COUNT(*) FROM tech_warehouse_moves WHERE user_name='Сова'").fetchone()[0] == 1
        entries = [r[0] for r in db.execute("SELECT details FROM audit_log WHERE entity_type='user' AND entity_id=?", (uid,))]
        assert len(entries)==5 and sum(entry.startswith("Фото профиля") for entry in entries)==1
        browser.close()
    db.close()
    print('OK: admin list visibility, permissions, refresh, history, restart')


if __name__ == '__main__':
    sys.path.insert(0,str(ROOT))
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        run()
