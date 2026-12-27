"""Notifications: isolated migration, access boundaries, durable read state and browser UI."""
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
    from database import DB_NAME, init_db
    from security import pwd_context
    from stock_config import UNIT, TECH
    from notifications import scan_stock, observe_printer_errors
    from printer_history import observe
    password = pwd_context.hash("test-only")
    with sqlite3.connect(DB_NAME) as db:
        db.execute("UPDATE users SET password_hash=? WHERE role='admin'", (password,))
        for name, perms in (("Alice",'["menu.tasks","menu.registry","menu.tech_warehouse"]'),
                            ("Bob",'["menu.tasks","menu.warehouse"]'),("Terminal",'["kiosk"]')):
            db.execute("INSERT INTO users(username,password_hash,permissions) VALUES(?,?,?)",(name,password,perms))
        db.execute("INSERT INTO tasks(title,created_by,assigned_to) VALUES('Личная задача','admin','Alice')")
        db.execute("INSERT INTO tasks(title,created_by,assigned_to) VALUES('Чужая задача','admin','Bob')")
        db.execute("INSERT INTO items(title,quantity,urgency,created_by,created_at) VALUES('Покупка','1','normal','Alice','today')")
        db.execute("UPDATE items SET status='purchased'")
        db.execute("INSERT INTO farm_printers(name,host,serial,enabled) VALUES('Тест','printer.invalid','ABC',0)")
        observe(db,1,dict(status='connected',gcode_state='RUNNING',task_id='1',last_seen=1))
        observe(db,1,dict(status='connected',gcode_state='FINISH',task_id='1',last_seen=2))
        observe_printer_errors(db,{1:dict(print_error=42,gcode_state='PAUSE')},{1:2})
        observe_printer_errors(db,{1:dict(print_error=42,gcode_state='PAUSE')},{1:3})
        assert db.execute("SELECT COUNT(*) FROM notification_events WHERE kind='print_error'").fetchone()[0]==1
        for store in (UNIT,TECH):
            db.execute(f"INSERT INTO {store.counts}(owner,state,payload) VALUES(1,'draft','{{}}')")
            db.execute(f"UPDATE {store.counts} SET state='done'")
            db.execute(f"INSERT INTO {store.moves}(name,category,qty,operation) VALUES('Кабель',?,1,'in')",(store.categories[0],))
            db.execute(f"INSERT INTO {store.cards}(name,category,unit,minimum) VALUES('Кабель',?,'шт.',10)",(store.categories[0],))
        scan_stock(db);scan_stock(db)
        assert db.execute("SELECT COUNT(*) FROM notification_events WHERE kind='stock_critical'").fetchone()[0]==2
        db.execute(f"UPDATE {TECH.moves} SET qty=20 WHERE name='Кабель'")
        scan_stock(db)
        db.execute(f"UPDATE {TECH.moves} SET qty=1 WHERE name='Кабель'")
        scan_stock(db);scan_stock(db)
        assert db.execute("SELECT COUNT(*) FROM notification_events WHERE kind='stock_critical'").fetchone()[0]==3
        db.commit()
        db.execute("INSERT INTO tasks(title,created_by,assigned_to) VALUES('Откат','admin','Alice')")
        db.rollback()
        assert not db.execute("SELECT 1 FROM notification_events WHERE body='Откат'").fetchone()
        links = dict(db.execute('SELECT kind,href FROM notification_events'))
        assert links['print_error'] == links['print_finished'] == '/printers#printer-1'
        assert links['task_assigned'].startswith('/tasks#task-')
        assert links['purchase_status'].startswith('/registry#item-')
    def client(name):
        c=TestClient(app,follow_redirects=False)
        assert c.post('/login',data=dict(username=name,password='test-only')).status_code==303
        return c
    a,b,k=client('Alice'),client('Bob'),client('Terminal')
    path='/api/notifications'
    assert TestClient(app).get(path).status_code==401 and k.get(path).status_code==403
    ai=a.get(path).json();bi=b.get(path).json()
    assert ai['unread']==6 and bi['unread']==4,(ai,bi)
    assert 'Чужая задача' not in str(ai) and 'Склад ТЭЧ' not in str(bi)
    assert a.post(path+'/read',json={'id':bi['items'][0]['id']}).status_code==404
    assert a.post(path+'/read',json={'through':ai['latest']}).is_success
    assert a.get(path).json()['unread']==0 and b.get(path).json()['unread']==4
    assert a.put(path+'/preferences',json={'disabled':['task_assigned'],'toast':True}).is_success
    with sqlite3.connect(DB_NAME) as db:
        db.execute("INSERT INTO tasks(title,created_by,assigned_to) VALUES('Новая задача','admin','Alice')")
    init_db()
    assert a.get(path).json()['unread']==0
    assert a.put(path+'/preferences',json={'disabled':[],'toast':False}).is_success
    assert a.get(path).json()['unread']==1
    summary=a.get(path+'?summary=true').json()
    assert summary['unread']==1 and summary['items']==[]
    assert a.put(path+'/preferences',json={'disabled':['print_error']}).status_code==400
    with sqlite3.connect(DB_NAME) as db:
        db.execute("UPDATE users SET permissions='[\"menu.registry\"]' WHERE username='Alice'")
    assert a.get(path).json()['unread']==0
    with sqlite3.connect(DB_NAME) as db:
        db.execute("UPDATE users SET permissions='[\"menu.tasks\",\"menu.registry\",\"menu.tech_warehouse\"]' WHERE username='Alice'")
    with sqlite3.connect(DB_NAME) as db:
        legacy_id=db.execute("""INSERT INTO notification_events(kind,section,title,body,href)
            VALUES('print_error','printers','Ошибка принтера','Тест · Код: 42','/printers')""").lastrowid
    assert client('admin').get(path).json()['items'][0]['href']=='/printers#printer-1'
    with sqlite3.connect(DB_NAME) as db:
        assert db.execute('SELECT href FROM notification_events WHERE id=?',(legacy_id,)).fetchone()[0]=='/printers'
    def serve(route):
        req=route.request;url=urlsplit(req.url)
        if url.hostname!='notice.test':return route.abort()
        if url.path.startswith('/static/'):return route.fulfill(path=ROOT/url.path.lstrip('/'))
        response=a.request(req.method,url.path+'?'+url.query,content=req.post_data_buffer,headers={'content-type':req.headers.get('content-type','')})
        route.fulfill(status=response.status_code,content_type=response.headers.get('content-type'),body=response.content,headers=dict(response.headers))
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'))
        page=browser.new_page(viewport=dict(width=390,height=844))
        page.route('**/*',serve)
        page.goto('http://notice.test/tasks')
        page.locator('.bottom-nav button').click()
        page.locator('#drawer [data-notice-open]').click()
        page.wait_for_selector('#notificationCenter .notice-entry')
        assert page.locator('#notificationCenter').is_visible()
        assert 'Новая задача' in page.inner_text('#notificationCenter')
        assert page.locator('.notice-entry a[href^="/tasks#task-"]').count()==2
        assert not page.locator('.notice-entry a[href^="/printers"]').count()
        page.click('.notice-group details summary')
        assert page.locator('.notice-group details .notice-entry:visible').count()==1
        assert page.locator('#notificationCenter').evaluate('(e)=>e.scrollWidth<=e.clientWidth')
        page.set_viewport_size(dict(width=320,height=700))
        assert page.locator('#notificationCenter').evaluate('(e)=>e.getBoundingClientRect().right<=innerWidth')
        page.click('[data-view="settings"]')
        page.wait_for_selector('#noticeToast')
        page.check('#noticeToast')
        page.click('.notice-primary')
        page.wait_for_function("document.querySelector('#noticeToast')?.checked")
        assert a.get(path).json()['settings']['toast']
        page.click('[data-view="unread"]')
        page.wait_for_selector('.notice-entry')
        page.click('[data-read-all]')
        page.wait_for_selector('.notice-state')
        assert a.get(path).json()['unread']==0
        browser.close()
    print("OK: notification transactions, deduplication, user permissions, preferences, restart and mobile inbox")


if __name__=='__main__':
    sys.path.insert(0,str(ROOT))
    with tempfile.TemporaryDirectory() as work:
        os.chdir(work)
        run()
