"""Farm dashboard using synthetic telemetry and browser-local mock WebSockets."""
import os
import sqlite3
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]


def run():
    from app import app
    from security import pwd_context
    from config import DB_NAME
    client=TestClient(app,follow_redirects=False)
    with sqlite3.connect(DB_NAME) as db:
        hashed=pwd_context.hash('test-only')
        db.execute("UPDATE users SET password_hash=? WHERE role='admin'",(hashed,))
        db.execute("INSERT INTO users(username,password_hash,permissions) VALUES('Reader',?,'[\"menu.printers\"]')",(hashed,))
        db.executemany("""INSERT INTO farm_printers(name,model,host,serial,enabled,camera_preview,access_cipher)
                          VALUES(?, 'P1S',?, ?,1,1,'test-only')""",
                       [(f'Принтер {i}',f'192.168.1.{i}',f'TEST{i}') for i in range(1,6)])
        originals=db.execute("SELECT * FROM farm_printers").fetchall()
    assert client.post('/login',data=dict(username='admin',password='test-only')).status_code==303
    states={str(i):dict(status='connected',gcode_state=phase,mc_percent=i*15,mc_remaining_time=100-i*15,
                    subtask_name='Корпус '+str(i),nozzle_temper=245,bed_temper=85,layer_num=12,total_layer_num=50,
                    last_seen=time.time(),ams={'tray_now':'0','ams':[{'id':'0','tray':[{'id':'0','tray_type':'ABS','tray_color':'FFAA00FF'}]}]})
            for i,phase in enumerate(['RUNNING','RUNNING','PAUSE','IDLE','FAILED'],1)}
    calls=[]
    failing=False
    def serve(route):
        url=urlsplit(route.request.url)
        if url.hostname!='farm.test':return route.abort()
        if url.path.startswith('/static/'):return route.fulfill(path=ROOT/url.path.lstrip('/'))
        if url.path=='/api/printers/status':
            calls.append(1)
            if failing:return route.fulfill(status=503,json={"detail":"Unavailable"})
            return route.fulfill(json=states)
        r=client.get(url.path+'?'+url.query)
        route.fulfill(status=r.status_code,content_type=r.headers.get('content-type'),body=r.content)

    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'))
        page=browser.new_page(viewport=dict(width=1600,height=1000))
        page.add_init_script("""window.sockets=new Set();window.maxSockets=0;
            window.WebSocket=class {constructor(path){this.path=path;sockets.add(this);window.maxSockets=Math.max(maxSockets,sockets.size)}close(){sockets.delete(this)}};
        """)
        page.route('**/*',serve)
        errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto('http://farm.test/printers')
        page.wait_for_selector('.farm-card[data-status="printing"]')
        ids=lambda:page.locator('.farm-card:visible').evaluate_all('els=>els.map(e=>e.dataset.printerId)')
        assert ids()==['1','2','3','4','5']
        assert page.locator('#farmSummary [data-kind=problem] strong').inner_text()=='2'
        assert page.locator('.farm-card[data-printer-id="1"] .farm-material').inner_text()=='ABS · AMS'
        page.wait_for_function('sockets.size === 5')
        assert page.input_value('#farmView')=='compact'
        assert page.locator('.farm-camera-frame:visible').count()==5
        page.select_option('#farmView','detail')
        page.wait_for_function('sockets.size === 5')
        page.select_option('#farmView','compact')
        page.wait_for_function('sockets.size === 5')
        assert page.locator('.farm-camera-frame:visible').count()==5
        # The previous default limit migrates once; no more hidden cameras after upgrade.
        page.evaluate("localStorage.setItem('farm-view-v2.'+document.querySelector('#drawer').dataset.account,JSON.stringify({view:'compact',limit:2,sort:'name'}))")
        page.reload();page.wait_for_selector('.farm-card[data-status=printing]')
        page.wait_for_function('sockets.size === 5')
        assert page.input_value('#farmPreviewLimit')=='all'
        page.set_viewport_size(dict(width=390,height=844))
        page.wait_for_function('sockets.size===5')
        assert page.locator('.farm-camera-frame:visible').count()==5
        page.locator('.farm-preview-video').first.click()
        page.wait_for_function('sockets.size===1 && [...sockets][0].path.endsWith("/camera/ws")')
        page.click('#cameraClose')
        page.wait_for_function('sockets.size===5')
        page.set_viewport_size(dict(width=1600,height=1000))
        page.select_option('#farmView','problems')
        assert ids()==['3','5']
        page.select_option('#farmView','detail')
        page.select_option('#farmSort','problem')
        assert ids()[:2]==['3','5']
        page.select_option('#farmSort','remaining')
        assert ids()[:3]==['3','2','1']
        page.select_option('#farmSort','progress')
        assert ids()[:3]==['3','2','1']
        page.select_option('#farmSort','idle')
        assert ids()[0]=='4'
        page.select_option('#farmSort','manual')
        first=ids()[0]
        page.locator('.farm-card:visible .farm-down').first.click()
        assert ids()[1]==first
        assert page.locator('.farm-card:visible .farm-grip').first.get_attribute('draggable')=='true'
        order=ids()
        page.reload();page.wait_for_selector('.farm-card[data-status="printing"]')
        assert page.input_value('#farmSort')=='manual' and ids()==order
        page.select_option('#farmView','tv')
        assert page.locator('body').get_attribute('data-view')=='tv'
        page.wait_for_function('sockets.size===0')
        page.select_option('#farmView','cameras')
        page.wait_for_function('sockets.size===5')
        page.click('#farmOptions summary')
        page.select_option('#farmPreviewLimit','1')
        page.wait_for_function('sockets.size<=1')
        page.select_option('#farmPreviewLimit','2')
        page.reload();page.wait_for_selector('.farm-card[data-status=printing]')
        assert page.input_value('#farmPreviewLimit')=='2'
        page.click('#farmOptions summary')
        page.select_option('#farmPreviewLimit','1')
        page.wait_for_function('sockets.size<=1')
        page.click('#farmOptions summary')
        page.click('#historyOpen')
        page.wait_for_function('sockets.size===0')
        page.click('#historyClose')
        page.wait_for_function('sockets.size<=1')
        page.select_option('#farmView','detail')
        page.evaluate("window.original = document.querySelector('.farm-card[data-printer-id=\"1\"] .farm-temps')")
        since=len(calls)
        page.wait_for_timeout(5200)
        assert len(calls)>since and page.evaluate('original.isConnected')
        states['1']['status']='offline'
        states['1'].pop('gcode_state')
        page.wait_for_selector('.farm-card[data-printer-id="1"][data-status="offline"]',timeout=8000)
        assert ids()==order
        page.select_option('#farmSort','problem')
        page.click('#farmOptions summary')
        page.check('#farmAutoSort')
        page.click('#farmOptions summary')
        states['5']['gcode_state']='IDLE'
        states['1']['status']='connected'
        states['1']['gcode_state']='RUNNING'
        page.evaluate("window.dispatchEvent(new Event('online'))")
        page.wait_for_function("document.querySelector('.farm-card:not([hidden])').dataset.printerId==='3'",timeout=8000)
        failing=True
        page.evaluate("window.dispatchEvent(new Event('online'))")
        page.wait_for_selector('#farmConnection[data-ok=false]',timeout=8000)
        page.wait_for_function('sockets.size===0')
        assert page.locator('.farm-card[data-status=unknown]').count()==5
        failing=False
        page.evaluate("window.dispatchEvent(new Event('online'))")
        page.wait_for_selector('#farmConnection[data-ok=true]',timeout=8000)
        for width in [1366,820,390,320]:
            page.set_viewport_size(dict(width=width,height=844))
            for view in ['compact','detail','cameras','tv','problems']:
                page.select_option('#farmView',view)
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'),(width,view)
        page.select_option('#farmView','compact')
        if os.getenv('FARM_SCREENSHOT'):
            page.set_viewport_size(dict(width=1366,height=950))
            page.screenshot(path=os.environ['FARM_SCREENSHOT'])
        assert not errors,errors

        client.get('/logout')
        assert client.post('/login',data=dict(username='Reader',password='test-only')).status_code==303
        page.reload();page.wait_for_selector('.farm-card')
        assert page.locator('#farmView option[value=cameras]').count()==0 and not page.is_visible('#previewOption')
        assert page.locator('.farm-camera-frame').count()==0
        assert page.locator('.farm-delete').count()==0
        browser.close()
    with sqlite3.connect(DB_NAME) as db:
        assert db.execute('SELECT * FROM farm_printers').fetchall()==originals
        assert db.execute('PRAGMA integrity_check').fetchone()==('ok',)
    print('OK: five farm views, sorting, manual order, saved settings, camera limit, permissions, responsive layout and unchanged printers')


if __name__=='__main__':
    sys.path.insert(0,str(ROOT))
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp);run()
