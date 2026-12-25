"""Kiosk warehouse reporting. All tests run on disposable data."""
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
    from warehouse_analytics import WarehouseReport

    client = TestClient(app, follow_redirects=False)
    db = sqlite3.connect(database.DB_NAME)
    db.row_factory = sqlite3.Row
    with db:
        hashed = pwd_context.hash("test-only")
        db.execute("UPDATE users SET password_hash=? WHERE role='admin'", (hashed,))
        db.execute("INSERT INTO users(username,password_hash,permissions) VALUES('Reader',?,'[\"menu.tasks\"]')",(hashed,))
        insert = """INSERT INTO tech_warehouse_moves(category,name,qty,unit,issue_id,user_name,created_at,
                    operation,month_label,archived) VALUES('основной',?,1,?,?,?,?,'out','Киоск (планшет)',?)"""
        db.executemany(insert,[(f'Кабель {i:03d}','м',i,'Анна','2024-12-01 21:30:00',i==1) for i in range(1,102)])
        db.execute(insert,('Крепёж','шт.',101,'Анна','2024-12-01 21:30:00',0))
        db.execute(insert,('Крепёж','шт.',None,'Борис','2024-12-01 20:59:59',0))
        db.execute(insert,('Шайба','шт.',None,'Борис','2024-12-02 21:00:00',0))
        db.execute("INSERT INTO tech_warehouse_moves(category,name,qty) VALUES('основной','Не выдавалось',2)")

    src='/api/admin/warehouse-'
    for name in ['Reader','admin']:
        assert client.post('/login',data=dict(username=name,password='test-only')).status_code==303
        if name=='Reader':
            for endpoint in ['items','analytics','history']:
                assert client.get(src+endpoint).status_code==403
            client.get('/logout')
    params=dict(start_date='2024-12-02',end_date='2024-12-02')
    report=client.get(src+'analytics',params=params).json()
    assert report['daily']==[dict(day='2024-12-02',issues=101)]
    assert report['unique_items']==102 and report['summary']['lines']==102
    assert {u['unit']:u['quantity'] for u in report['units']}=={'м':101,'шт.':1}
    matches=client.get(src+'items',params=dict(params,q='кабель 101')).json()
    assert matches['total']==1 and matches['items'][0]['name']=='Кабель 101'
    last=client.get(src+'items',params=dict(params,page=6,size=20)).json()
    assert len(last['items'])==2 and not last['more'] and last['total']==102
    assert client.get(src+'items',params=dict(params,q='крепеж')).json()['total']==1
    assert client.get(src+'items?start_date=2024-01-01').status_code==422
    assert client.get(src+'history?page=0').status_code==422
    assert client.get(src+'history?days=0&recipient=Борис').json()['items'][0]['items'][0]['name']=='Шайба'
    statements=[]
    db.set_trace_callback(statements.append)
    history=WarehouseReport(db,0,'Анна',**params).history(1)
    assert len(statements)==1 and history['more'] and len(history['items'])==20
    assert len(history['items'][0]['items'])==2
    db.close()

    errors=[]
    def serve(route):
        url=urlsplit(route.request.url)
        if url.hostname!='analytics.test':
            return route.abort()
        if url.path.startswith('/static/'):
            return route.fulfill(path=ROOT / url.path.lstrip('/'))
        response=client.get(url.path+'?'+url.query)
        route.fulfill(status=response.status_code,content_type=response.headers.get('content-type'),body=response.content)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'))
        page=browser.new_page(viewport=dict(width=1366,height=800),timezone_id='UTC')
        page.on('pageerror',lambda e: errors.append(str(e)))
        page.set_default_timeout(4000)
        page.route('**/*',serve)
        page.goto('http://analytics.test/admin?tab=analytics')
        page.get_by_text("За выбранный период выдач нет.").wait_for()
        assert page.locator(".analytics-plot").count() == 0
        page.select_option('select[aria-label="Период"]','0')
        page.wait_for_selector('.analytics-bar')
        page.wait_for_selector('.analytics-plot')
        page.locator('.analytics-nav').get_by_text('Получатели',exact=True).click()
        page.wait_for_selector('.analytics-table')
        assert page.locator('.analytics-table tbody tr').count()==2
        page.locator('.analytics-switches').get_by_text('Количество · м',exact=True).click()
        page.locator('.analytics-table th').filter(has_text='Количество · м').click()
        assert 'Анна' in page.locator('.analytics-table tbody tr').first.inner_text()
        page.select_option('[aria-label="Получатель"]','Анна')
        page.wait_for_selector('.analytics-compact h2:has-text("Анна")')
        assert page.locator('.analytics-table tbody tr').count()==1
        page.locator('.analytics-nav').get_by_text('Имущество',exact=True).click()
        page.fill('input[aria-label="Поиск имущества"]','кабель 101')
        page.wait_for_selector('.analytics-table td:has-text("Кабель 101")')
        assert not errors,errors
        browser.close()
    print('OK: warehouse analytics, local dates, search, permissions, history, pagination and units')


if __name__=='__main__':
    sys.path.insert(0,str(ROOT))
    os.environ['TRMK_REPORT_TZ']='Europe/Moscow'
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        run()
