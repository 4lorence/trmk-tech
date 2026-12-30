"""Восемь камер, настройки и обработчик Web Push в локальном Chromium."""
import asyncio
import io
import json
import os
import subprocess
from unittest.mock import patch
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from check_print_receiving import API, login, prepare, subscription
from check_print_stock_browser import run_browser


IDLE_PUSH = """async ([payload,action])=>{
  let notice,link,task;
  self.registration.showNotification=async(title,opts)=>{notice={title,...opts}};
  self.clients.openWindow=async target=>{link=target};
  function fire(type,extra){
    const event=Object.assign(new Event(type),extra,{waitUntil:wait=>{task=wait}});
    self.dispatchEvent(event);
    return task;
  }
  await fire('push',{data:{json:()=>payload}});
  await fire('notificationclick',{notification:{...notice,close(){}},action});
  return {notice,link};
}"""


VIDEO = os.environ.get('TRMK_TEST_VIDEO') == '1'


def run(base, check=None):
    check = check or exercise
    if not VIDEO:
        return check(base)
    # Необязательный прогон с FFmpeg, реальными WebSocket/MSE и синтетическим источником.
    video = subprocess.check_output([
        'ffmpeg','-loglevel','error','-f','lavfi','-i','testsrc2=size=320x180:rate=6',
        '-t','60','-an','-vcodec','libx264','-threads','1','-preset','ultrafast','-g','6',
        '-movflags','+empty_moov+default_base_moof+frag_keyframe','-f','mp4','pipe:1'])
    codec = video.index(b'avcC') + 5
    mime = 'avc1.' + video[codec:codec+3].hex()
    parts, offset = [0], 0
    while offset < len(video):
        size = int.from_bytes(video[offset:offset+4], 'big')
        assert size >= 8
        if video[offset+4:offset+8] == b'moof':
            parts.append(offset)
        offset += size
    parts.append(len(video))

    class Stream:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def send(self, msg):
            assert json.loads(msg)['type'] == 'mse'

        async def __aiter__(self):
            yield json.dumps(dict(type='mse',value=mime))
            for n, (start, end) in enumerate(zip(parts, parts[1:])):
                yield video[start:end]
                if n >= 2:
                    await asyncio.sleep(1)

    config = json.dumps({'streams':{
        f'printer_{i}':f'rtsps://bblp:demo@device{i}.invalid:322/streaming/live/1' for i in range(1,9)}})
    with patch('routers.printers.open',side_effect=lambda path:io.StringIO(config)), \
         patch('printer_secrets.decrypt',return_value='demo'), \
         patch('websockets.asyncio.client.connect',side_effect=lambda *a,**kw:Stream()):
        check(base)


def exercise(base):
    db = prepare()
    with db:
        db.execute("UPDATE farm_printers SET access_cipher='stub',enabled=1")
    admin = login('admin',base)
    assert admin.post(API+'/push',json=subscription()).is_success
    alerts = API+'/push/alerts'
    states = {str(i):dict(status='connected',gcode_state='FINISH' if i%2 else 'IDLE',
                          mc_percent=100,subtask_name='Верхняя крышка.stl',idle_minutes=minutes,
                          last_seen=time.time(),nozzle_temper=40,bed_temper=30)
              for i, minutes in enumerate([2,5,14,15,29,30,84,1585],1)}
    errors = []
    shots = os.environ.get('TRMK_TEST_SCREENSHOTS')
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'))
        ctx = browser.new_context(viewport=dict(width=1366,height=768),permissions=['notifications'])
        ctx.add_cookies([dict(name='session',value=admin.cookies['session'],url=base)])
        page = ctx.new_page()
        page.set_default_timeout(12000)
        page.on('pageerror',lambda e: errors.append(str(e)))
        page.add_init_script("""window.sockets=new Set();
            window.WebSocket=class extends WebSocket {
              constructor(path){super(path);sockets.add(this);this.addEventListener('close',()=>sockets.delete(this))}
            };""" if VIDEO else """window.sockets=new Set();
            window.WebSocket=class {constructor(path){this.path=path;sockets.add(this)}
                close(){sockets.delete(this)}};""")
        page.add_init_script("""
            Object.defineProperty(Notification,'permission',{get:()=>'granted'});
            PushManager.prototype.getSubscription=async()=>({options:{}});
        """)
        page.route('**/api/printers/status',lambda r:r.fulfill(json=states))
        page.goto(base+'/printers')
        page.wait_for_function("sockets.size===8 && document.querySelectorAll('[data-idle]').length===8")
        expect(page.locator('#printPush')).to_have_accessible_name('Уведомления включены')
        if VIDEO:
            page.wait_for_function('''[...document.querySelectorAll('#gallery video')].filter(v=>
                !v.paused && v.videoWidth===320 && v.currentTime>0 && v.readyState>=2).length===8''')
            print('8 H.264 streams playing through the WebSocket relay')
        assert page.locator('.farm-status').evaluate_all("els=>els.map(e=>e.dataset.idle)") == [
            'free','short','short','medium','medium','long','long','long']
        assert 'Простой 1 ч 24 мин' in page.locator('.farm-status').all_text_contents()
        assert 'Завершено' in page.locator('.farm-status').first.get_attribute('title')

        def screenshot(name):
            if shots:
                page.screenshot(path=str(Path(shots)/(name+'.png')))

        for w,h in ((1920,1080),(1280,650),(1280,720),(1366,768)):
            page.set_viewport_size(dict(width=w,height=h))
            page.wait_for_function("document.querySelector('#gallery').dataset.fit==='true'")
            page.wait_for_timeout(220)
            layout = page.locator('.farm-card:visible').evaluate_all("""cards=>cards.map(c=>{
              const r=c.getBoundingClientRect(),v=c.querySelector('video').getBoundingClientRect();
              const b=c.querySelector('.farm-status');
              return [Math.round(r.x),Math.round(r.y),r.bottom,v.height,
                c.scrollHeight-c.clientHeight,b.scrollWidth-b.clientWidth]
            })""")
            assert len(layout)==8 and len({c[0] for c in layout})==4 and len({c[1] for c in layout})==2
            assert all(c[2]<=h and c[3]>=70 and c[4]<=1 and c[5]<=1 for c in layout), (w,h,layout)
            assert page.evaluate('sockets.size') == 8
            print('8 cameras with idle badges',w,h,max(c[2] for c in layout),min(c[3] for c in layout))
        page.evaluate("document.documentElement.dataset.theme='light'")
        page.wait_for_timeout(480)
        if VIDEO:
            assert page.evaluate('''[...document.querySelectorAll('#gallery video')].every(v=>
                v.currentTime>0.8 && v.title==='Прямой эфир')''')
        screenshot('idle-8')
        page.click('#printPush')
        page.click('#alertSettings')
        expect(page.locator('#alertFinished')).to_be_checked()
        expect(page.locator('#alertIdle')).not_to_be_checked()
        page.check('#alertIdle')
        page.select_option('#alertMinutes','15')
        page.check('#alertQuiet')
        page.fill('#quietEnd','22:00')
        page.click('#saveAlerts')
        expect(page.locator('#alertError')).to_be_visible()
        page.fill('#quietEnd','08:00')
        expect(page.locator('#alertError')).not_to_be_visible()
        assert page.evaluate('sockets.size') == 8
        screenshot('idle-options')
        page.click('#alertMutes summary')
        page.select_option('#muteList select[data-printer="8"]','240')
        page.click('#saveAlerts')
        expect(page.locator('#alertSnooze')).to_be_visible()
        data = admin.get(alerts).json()
        assert data['minutes']==15 and data['quiet_start']==1320 and data['quiet_end']==480
        assert data['printers'][7]['muted_until']-data['now'] in range(14395,14401)
        page.click('#alertSnooze')
        expect(page.locator('#alertSnooze')).to_have_text('Возобновить напоминания')
        page.click('#alertSnooze')
        expect(page.locator('#alertSnooze')).to_have_text('Отложить на 30 минут')
        page.reload()
        expect(page.locator('#printPush')).to_have_accessible_name('Уведомления включены')
        page.click('#printPush')
        page.click('#alertSettings')
        expect(page.locator('#alertMinutes')).to_have_value('15')
        page.click('#alertMutes summary')
        for w,h in ((390,844),(320,568),(740,360)):
            page.set_viewport_size(dict(width=w,height=h))
            page.wait_for_timeout(200)
            assert page.evaluate("""() => {
              const area=document.querySelector('.alert-body'),btn=document.querySelector('#saveAlerts');
              return document.documentElement.scrollWidth<=innerWidth &&
                  area.scrollWidth<=area.clientWidth+1 && btn.getBoundingClientRect().bottom<=innerHeight;
            }"""), (w,h)
            screenshot('idle-'+str(w))
        page.click('#cancelAlerts')
        assert admin.get(alerts).json()['snooze_until']==0
        worker = ctx.service_workers[0]
        msg = dict(device=data['device'],idle=[dict(id=1,name='H2S № 1',minutes=15)],
                   grouped=True,total=1,href='https://invalid.invalid/')
        res = worker.evaluate(IDLE_PUSH,[msg,'open'])
        assert res['link']==base+'/printers?show=idle'
        assert 'H2S № 1 простаивает уже 15 минут' in res['notice']['body']
        assert res['notice']['actions'][1]['action']=='snooze'
        msg['idle'].append(dict(id=2,name='H2S № 2',minutes=5))
        msg['total']=2
        res = worker.evaluate(IDLE_PUSH,[msg,'snooze'])
        assert 'Простаивают 2 принтера' in res['notice']['title'],res
        assert 'H2S № 2' in res['notice']['body']
        data = admin.get(alerts).json()
        assert data['snooze_until']>data['now']
        page.click('#printPush')
        expect(page.locator('#alertSnooze')).to_have_text('Возобновить напоминания')
        states['1'].update(gcode_state='PREPARE')
        page.goto(base+'/printers?show=idle')
        expect(page.locator('.farm-card:visible')).to_have_count(7)
        page.click('#farmReturn')
        expect(page.locator('.farm-card:visible')).to_have_count(8)
        expect(page.locator('.farm-status').first).to_have_text('Подготовка')
        assert not errors, errors
        browser.close()
    print('OK: eight cameras, idle status, settings, phone, Web Push actions, snooze, idle filter')


if __name__ == '__main__':
    run_browser(run)
