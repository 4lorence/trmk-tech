"""Farm dashboard using synthetic telemetry and browser-local mock WebSockets."""
import os
import copy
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
                       [(f'Принтер {i}',f'192.168.1.{i}',f'TEST{i}') for i in range(1,9)])
        originals=db.execute("SELECT * FROM farm_printers").fetchall()
    assert client.post('/login',data=dict(username='admin',password='test-only')).status_code==303
    states={str(i):dict(status='connected',gcode_state=phase,mc_percent=i*15,mc_remaining_time=100-i*15,
                    subtask_name='Корпус '+str(i)+' — длинное название задания для проверки сокращения файла.stl',nozzle_temper=245,bed_temper=85,layer_num=12,total_layer_num=50,
                    last_seen=time.time(),ams={'tray_now':'0','ams':[{'id':'0','tray':[{'id':'0','tray_type':'ABS','tray_color':'FFAA00FF'}]}]})
            for i,phase in enumerate(['RUNNING','RUNNING','PAUSE','IDLE','FAILED','IDLE','IDLE','IDLE'],1)}
    states['4']['ams']={'ams':[]}
    states['6']['ams']={'tray_now':'4','ams':[{'id':'0','tray':[]},{'id':'1','tray':[{'id':'0','tray_type':'PETG','tray_color':'000000FF'}]}]}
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
            document.addEventListener('readystatechange',()=>{
              if (document.readyState==='interactive') {
                window.initialFarmTop=document.querySelector('#gallery')?.getBoundingClientRect().top;
                window.initialAdd=!!document.querySelector('#addPrinter:not([hidden])');
              }
            });
        """)
        page.route('**/*',serve)
        errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto('http://farm.test/printers')
        page.wait_for_selector('.farm-card[data-status="printing"]')
        ids=lambda:page.locator('.farm-card:visible').evaluate_all('els=>els.map(e=>e.dataset.printerId)')
        assert ids()==['1','2','3','4','5','6','7','8']
        assert page.locator('#farmSummary [data-kind=problem] strong').inner_text()=='2'
        assert page.locator('.farm-card[data-printer-id="1"] .farm-quick-slot[data-active=true]').get_attribute('title')=='A1 · ABS · Используется'
        assert page.locator('.farm-card[data-printer-id="6"] .farm-quick-slot[data-active=true]').get_attribute('title')=='A1 · PETG · Используется'
        page.wait_for_function('sockets.size === 8')
        assert page.input_value('#farmView')=='compact'
        for width,height in [(1280,650),(1280,720),(1366,768),(1600,900),(1920,1080),(2048,1180)]:
            page.set_viewport_size(dict(width=width,height=height))
            page.wait_for_function("document.querySelector('#gallery').dataset.fit==='true'")
            page.wait_for_timeout(120)
            layout=page.locator('.farm-card:visible').evaluate_all("""cards=>cards.map(c=>{const r=c.getBoundingClientRect(),v=c.querySelector('video').getBoundingClientRect(),q=c.querySelector('.farm-quick').getBoundingClientRect();return {x:r.x,y:r.y,h:r.height,bottom:r.bottom,video:v.height,quickBottom:q.bottom,scroll:c.scrollHeight,client:c.clientHeight}})""")
            assert len(layout)==8 and len({round(c['x']) for c in layout})==4 and len({round(c['y']) for c in layout})==2,(width,height,layout)
            assert max(c['bottom'] for c in layout)<=height and max(c['h'] for c in layout)-min(c['h'] for c in layout)<1,(width,height,layout)
            assert all(c['video']>=70 and c['quickBottom']<=c['bottom'] and c['scroll']<=c['client']+1 for c in layout),(width,height,layout)
            assert page.evaluate('sockets.size')==8
            print('8-camera fit:',width,height,round(max(c['bottom'] for c in layout)),round(min(c['video'] for c in layout)))
        # Reproduce the user's eight active printers, full AMS and light theme.
        before=copy.deepcopy(states)
        for i,state in enumerate(states.values(),1):
            state.update(gcode_state='RUNNING',mc_percent=i*10,mc_remaining_time=240-i*15,
                         ams={'tray_now':'2','ams':[{'id':'0','tray':[{'id':str(j),'tray_type':'PETG','tray_color':'000000FF'} for j in range(4)]}]})
        page.set_viewport_size(dict(width=1366,height=768))
        page.evaluate("document.documentElement.dataset.theme='light';window.dispatchEvent(new Event('online'))")
        page.wait_for_function("document.querySelectorAll('.farm-card[data-status=printing]').length===8")
        page.wait_for_function("document.querySelector('#gallery').dataset.fit==='true'")
        assert page.evaluate("sockets.size===8 && [...document.querySelectorAll('.farm-card')].every(c=>c.getBoundingClientRect().bottom<=innerHeight && c.scrollHeight<=c.clientHeight+1)")
        assert page.locator('.farm-quick-slot[data-active=true]').count()==8
        if os.getenv('FARM_SCREENSHOT'):
            page.wait_for_timeout(350)
            page.screenshot(path=os.environ['FARM_SCREENSHOT'])
        states=before
        page.evaluate("document.documentElement.dataset.theme='dark';window.dispatchEvent(new Event('online'))")
        page.wait_for_function("document.querySelectorAll('.farm-card[data-status=printing]').length===2")
        page.click('#farmOptions summary')
        page.select_option('#farmDensity','small')
        page.click('#farmOptions summary')
        page.reload();page.wait_for_selector('.farm-card[data-status=printing]')
        assert page.input_value('#farmDensity')=='small'
        page.click('#farmOptions summary')
        page.select_option('#farmDensity','large')
        page.wait_for_function("document.querySelector('#gallery').dataset.fit==='false'")
        page.select_option('#farmDensity','standard')
        page.click('#farmOptions summary')
        assert page.locator('.farm-camera-frame:visible').count()==8
        page.select_option('#farmView','detail')
        page.wait_for_function('sockets.size === 8')
        page.select_option('#farmView','compact')
        page.wait_for_function('sockets.size === 8')
        assert page.locator('.farm-camera-frame:visible').count()==8
        # The previous default limit migrates once; no more hidden cameras after upgrade.
        page.evaluate("localStorage.setItem('farm-view-v2.'+document.querySelector('#drawer').dataset.account,JSON.stringify({view:'compact',limit:2,sort:'name'}))")
        page.reload();page.wait_for_selector('.farm-card[data-status=printing]')
        page.wait_for_function('sockets.size === 8')
        assert page.input_value('#farmPreviewLimit')=='all'
        page.set_viewport_size(dict(width=390,height=844))
        # Список пришёл, первый ответ со статусами задержан.
        page.add_init_script("""if (innerWidth===390 && !sessionStorage.testedDelay) {
          sessionStorage.testedDelay='1';
          const request=window.fetch;
          window.fetch=(url,...args)=>url==='/api/printers/status' && !window.resumeStatus
            ? new Promise(resolve=>{window.resumeStatus=()=>resolve(request(url,...args))})
            : request(url,...args);
        }""")
        page.reload()
        page.wait_for_selector('.farm-telemetry[aria-busy]')
        page.evaluate("document.fonts.ready")
        assert page.evaluate('sockets.size===0')
        labels=page.locator('.farm-camera-label')
        assert labels.all_text_contents()==['Проверяем связь…']*8
        tops="cards=>cards.map(c=>c.getBoundingClientRect().top)"
        pos=page.locator('.farm-card').evaluate_all(tops)
        page.evaluate('resumeStatus()')
        page.wait_for_selector('.farm-card[data-status="printing"]')
        page.wait_for_function('sockets.size===8')
        assert labels.all_text_contents()==['Подключаем камеру…']*8
        assert page.locator('.farm-card').evaluate_all(tops)==pos
        assert page.locator('.farm-camera-frame:visible').count()==8
        page.wait_for_selector('html[data-glass=liquid]')
        assert page.eval_on_selector('.bottom-nav', 'e=>getComputedStyle(e).backdropFilter') == 'none'
        assert page.locator('#gallery').bounding_box()['y'] < 200
        assert page.evaluate("initialAdd && Math.abs(initialFarmTop - document.getElementById('gallery').getBoundingClientRect().top)<1")
        assert page.locator('.farm-quick-task').first.evaluate('e=>e.clientHeight>20 && e.scrollHeight<=e.clientHeight+1')
        original_state=states['1'].copy()
        states['1'].update(mc_percent=99,mc_remaining_time=0)
        states['1']['subtask_name']='Корпус.stl + Корпус.stl 2 + Корпус.stl 3'
        page.evaluate("window.dispatchEvent(new Event('online'))")
        group=page.locator('.farm-files')
        group.locator('summary').click()
        assert group.locator('summary').inner_text()=='Корпус · 3 детали'
        assert group.locator('p').inner_text()==states['1']['subtask_name']
        assert not page.locator('dialog[open]').count() and page.evaluate('sockets.size===8')
        group.locator('summary').click()
        job=page.locator('.farm-card[data-printer-id="1"]')
        assert job.locator('.farm-quick-time').inner_text()=='Завершается…'
        assert job.get_attribute('data-status')=='printing'
        page.evaluate("location.hash='printer-1'")
        page.wait_for_selector('.farm-card.result-focus[data-printer-id="1"]')
        assert page.evaluate('sockets.size===8')
        page.evaluate("location.hash=''")
        page.evaluate("document.getElementById('toggleAms').click()")
        assert not page.locator('.farm-quick-ams:visible').count()
        page.evaluate("document.getElementById('toggleAms').click()")
        states['1']=original_state
        page.evaluate("window.dispatchEvent(new Event('online'))")
        job.locator('.farm-quick-time', has_text='1 ч 25 мин').wait_for()
        # Превью должно сообщать о первом кадре сразу, до очередного опроса.
        assert page.locator('.farm-preview-video').first.evaluate("""v=>{
          v.dispatchEvent(new Event('playing'));
          return v.nextElementSibling.textContent==='● Эфир';
        }""")
        for width in (320,390):
            page.set_viewport_size(dict(width=width,height=760))
            for sort in ('problem','remaining','progress','idle','manual','name'):
                page.select_option('#farmSort',sort)
                assert page.eval_on_selector('#sortLabel', """e=>e.textContent===document.querySelector('#farmSort').selectedOptions[0].textContent &&
                   e.scrollWidth<=e.clientWidth+1 && e.scrollHeight<=e.clientHeight+1 && e.clientHeight>=42""")
                assert page.evaluate('sockets.size===8')
        page.click('.bottom-nav button')
        page.click('.glass-picker')
        page.wait_for_function('sockets.size===0',timeout=2000)
        page.click('#glassSettings button')
        page.wait_for_function('sockets.size===8',timeout=2000)
        page.click('.drawer-close')
        page.locator('.farm-preview-video').first.click()
        page.wait_for_function('sockets.size===1 && [...sockets][0].path.endsWith("/camera/ws")')
        page.click('#cameraClose')
        page.wait_for_function('sockets.size===8')
        page.set_viewport_size(dict(width=1600,height=1000))
        page.select_option('#farmView','problems')
        assert ids()==['3','5']
        page.evaluate("location.hash='printer-2'")
        page.wait_for_selector('.farm-card.result-focus[data-printer-id="2"]')
        assert page.input_value('#farmView')=='problems'
        page.click('#farmReturn')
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
        page.wait_for_function('sockets.size===8')
        page.click('#farmOptions summary')
        page.select_option('#farmPreviewLimit','0')
        page.wait_for_function('sockets.size===0')
        assert labels.all_text_contents()==['Камера выключена']*8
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
        assert page.locator('.farm-card[data-printer-id="1"] .farm-camera-label').text_content()=='Камера недоступна'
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
        assert page.locator('.farm-card[data-status=unknown]').count()==8
        assert labels.all_text_contents()==['Нет связи с сервером']*8
        failing=False
        page.evaluate("window.dispatchEvent(new Event('online'))")
        page.wait_for_selector('#farmConnection[data-ok=true]',timeout=8000)
        for width in [1366,820,390,320]:
            page.set_viewport_size(dict(width=width,height=844))
            for view in ['compact','detail','cameras','tv','problems']:
                page.select_option('#farmView',view)
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'),(width,view)
        page.select_option('#farmView','compact')
        assert not errors,errors

        client.get('/logout')
        assert client.post('/login',data=dict(username='Reader',password='test-only')).status_code==303
        page.reload();page.wait_for_selector('.farm-card')
        assert page.locator('#farmView option[value=cameras]').count()==0 and not page.is_visible('#previewOption')
        assert page.locator('.farm-camera-frame').count()==0
        assert not page.evaluate('initialAdd') and page.is_hidden('#addPrinter') and page.is_hidden('#farmPreviewInfo')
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
