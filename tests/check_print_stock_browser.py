"""Локальный сервер, реальный service worker и Chromium. Windows и служба доставки имитируются."""
import json
import os
from pathlib import Path
import shutil
import socket
import sys
import tempfile
import threading
import time
from unittest.mock import patch

import uvicorn
from playwright.sync_api import sync_playwright, expect
from check_print_receiving import ROOT, SECTION, prepare, finish, subscription, login

# Никаких внешних сообщений. Обработчики, payload и адрес перехода берём из реального sw.js.
PUSH = """async job=>{
  let notice,link,task;
  self.registration.showNotification=async(title,opts)=>{notice={title,...opts}};
  self.clients.openWindow=async target=>{link=target};
  function fire(type,extra){
    const event=Object.assign(new Event(type),extra,{waitUntil:wait=>{task=wait}});
    self.dispatchEvent(event);
    return task;
  }
  if (typeof job === 'object' && job) notice=job;
  else await fire('push',{data:{json:()=>job?({job,printer:'H2S № 1',href:'https://invalid.invalid'}):({test:true})}});
  await fire('notificationclick',{notification:{...notice,close(){}}});
  return {notice,link};
}"""


def exercise(base):
    db=prepare()
    errors=[]
    admin=login('admin',base)
    shots=os.environ.get('TRMK_TEST_SCREENSHOTS')
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'))
        ctx=browser.new_context(viewport=dict(width=1366,height=768),permissions=['notifications'])
        ctx.add_cookies([dict(name='session',value=admin.cookies['session'],url=base)])
        p=ctx.new_page()
        p.set_default_timeout(16000)
        p.on("pageerror",lambda e: errors.append(str(e)))
        device=subscription()
        p.add_init_script("""(() => {
            const device="""+json.dumps(device)+""";
            const store=sessionStorage;
            Object.defineProperty(Notification,'permission',{get:()=>store.permission||'default'});
            Notification.requestPermission=async()=>store.permission='granted';
            const local=()=>({
                options:{applicationServerKey:Uint8Array.from(JSON.parse(store.subscriptionKey))},
                toJSON:()=>({endpoint:device.endpoint,keys:{auth:device.auth,p256dh:device.p256dh}}),
                unsubscribe:async()=>{delete store.subscriptionKey;return true;}});
            PushManager.prototype.getSubscription=async()=>{
                // Эмулируем задержку чтения после первой успешной подписки.
                if (store.wait){delete store.wait;return null;}
                return store.subscriptionKey ? local() : null;
            };
            PushManager.prototype.subscribe=async options=>{
                store.subscriptionKey=JSON.stringify([...options.applicationServerKey]);
                store.wait='1';
                return local();
            };
            ServiceWorkerRegistration.prototype.showNotification=async(title,opts)=>{
                store.confirmations=String(Number(store.confirmations||0)+1);
                store.confirmation=JSON.stringify({title,...opts});
            };
        })()""")

        def fits(name):
            assert p.evaluate("document.documentElement.scrollWidth <= innerWidth"),name
            if p.is_visible('#receipt'):
                assert p.eval_on_selector('#receipt','d=>d.scrollWidth<=d.clientWidth+1')
                box=p.locator('#accept').bounding_box()
                assert box['x']>=0 and box['x']+box['width']<=p.viewport_size['width']+1
                assert box['y']>=0 and box['y']+box['height']<=p.viewport_size['height']
            if shots:
                p.screenshot(path=str(Path(shots)/(name+'.png')))

        p.goto(base+'/uchet/tech-warehouse')
        p.wait_for_selector('.print-stock-link')
        fits('warehouse')
        p.set_viewport_size(dict(width=360,height=740))
        fits('mobile-warehouse')
        p.set_viewport_size(dict(width=1366,height=768))
        p.select_option('#stockSearch [name=category]','3d')
        p.wait_for_selector('.print-name[href]')
        assert not p.locator('#printPush').count()
        fits('stock')
        p.goto(base+'/printers')
        toggle=p.locator('#printPush')
        expect(toggle).to_have_accessible_name('Включить уведомления',timeout=16000)
        fits('off')
        toggle.click()
        expect(toggle).to_have_accessible_name('Уведомления включены')
        expect(toggle).to_have_attribute('aria-pressed','true')
        p.wait_for_function("sessionStorage.confirmations==='1'")
        assert p.evaluate("sessionStorage.wait==='1'")
        confirmation=p.evaluate("JSON.parse(sessionStorage.confirmation)")
        assert 'Уведомления включены' in confirmation['title']
        assert db.execute('SELECT COUNT(*) FROM print_push_devices').fetchone()==(1,)
        p.reload()
        expect(toggle).to_have_accessible_name('Уведомления включены',timeout=16000)
        assert p.evaluate("sessionStorage.confirmations==='1'")
        fits('on')
        toggle.click()
        expect(p.locator('#testPush')).to_be_visible()
        for w in (320,360,390,540,768,1024,1366):
            p.set_viewport_size(dict(width=w,height=740))
            fits('controls-'+str(w))
            box=p.locator('#farmPushPanel').bounding_box()
            assert box['x']>=0 and box['x']+box['width']<=w+1,(w,box)
            assert p.evaluate('''() => document.querySelector('.farm-heading h1 span').getBoundingClientRect().right
                < document.getElementById('printPush').getBoundingClientRect().left'''),w
        p.keyboard.press('Escape')
        expect(p.locator('#farmPushPanel')).to_be_hidden()
        toggle.click()
        p.click('#disablePush')
        expect(toggle).to_have_accessible_name('Включить уведомления')
        assert db.execute('SELECT COUNT(*) FROM print_push_devices').fetchone()==(0,)
        assert p.evaluate("sessionStorage.confirmations==='1'")
        toggle.click()
        p.wait_for_function("sessionStorage.confirmations==='2'")
        toggle.click()
        with patch("routers.print_stock.deliver",return_value=201) as send:
            p.click('#testPush')
            expect(p.locator('#deviceHint')).to_contain_text('Пробное уведомление отправлено')
            assert send.call_count==1 and send.call_args.kwargs['test']
        assert db.execute('SELECT COUNT(*) FROM print_receipts').fetchone()==(0,)
        p.set_viewport_size(dict(width=360,height=740))
        fits('mobile-active')
        p.set_viewport_size(dict(width=1366,height=768))
        fits('farm')
        # Без открытой фермы уведомление ведёт в привычное окно на складе.
        p.goto(base+SECTION)
        first=finish(db,11)
        mixed=finish(db,12,'Plate 1',printer=2)
        finish(db,13,phase='FAILED',printer=3)
        finish(db,14,'Крышка',printer=4)
        worker=ctx.service_workers[0]
        msg=worker.evaluate(PUSH,first)
        assert 'H2S № 1' in msg['notice']['title']
        assert msg['link']==base+SECTION+'&job='+str(first)
        p.goto(msg['link'])
        trial=worker.evaluate(PUSH,None)
        assert 'Проверка уведомлений' in trial['notice']['title']
        assert trial['link']==base+'/printers'
        assert worker.evaluate(PUSH,confirmation)['link']==base+'/printers'
        assert p.evaluate("sessionStorage.confirmations==='2'")
        p.wait_for_selector('#receipt[open]')
        assert p.input_value('#receipt .model-input')=='Крепление'
        assert p.eval_on_selector('#receipt .qty','el=>document.activeElement===el')
        p.fill('#receipt .qty','7')
        fits('receipt')
        p.evaluate("document.documentElement.dataset.theme='light'")
        fits('receipt-light')
        for w,h in [(320,600),(390,844),(740,360),(1024,768)]:
            p.set_viewport_size(dict(width=w,height=h))
            fits('one-'+str(w))
        p.click('#accept')
        p.wait_for_selector('#receipt',state='hidden')
        expect(p.locator('#waiting')).to_have_text("2",timeout=9000)
        assert db.execute('SELECT made FROM print_models WHERE id=1').fetchone()==(17,)
        p.goto(msg['link'])
        expect(p.locator('#receiveTitle')).to_have_text('Уже принято на склад',timeout=12000)
        p.click('#accept')
        p.wait_for_selector('#receipt',state='hidden')
        fits('queue')
        p.locator('.print-job').filter(has_text='Plate 1').get_by_role('button').click()
        p.wait_for_selector('#receipt[open]')
        assert p.input_value('.model-input')==''
        p.fill('.model-input','Крышка')
        p.fill('.qty','3')
        p.click('#addLine')
        p.locator('.model-input').last.fill('Крепление')
        p.locator('.qty').last.fill('2')
        p.set_viewport_size(dict(width=390,height=844))
        fits('two')
        p.click('#accept')
        p.wait_for_selector('#receipt',state='hidden')
        expect(p.locator('#waiting')).to_have_text('1',timeout=9000)
        p.click('.print-job .btn')
        p.wait_for_selector('#receipt[open]')
        p.click('#skip')
        p.select_option('#reason','Часть изделия')
        p.click('#accept')
        p.wait_for_selector('#receipt',state='hidden')
        expect(p.locator('#waiting')).to_have_text('0',timeout=9000)
        p.click('[data-view=history]')
        part=p.locator('.print-history').filter(has_text='Без прихода · Часть изделия')
        expect(part).to_be_visible()
        fits('journal')
        part.get_by_role('button',name='Подробности').click()
        expect(p.locator('#receiveTitle')).to_have_text('Закрыто без прихода')
        expect(p.locator('#receiptResult')).to_contain_text('Часть изделия')
        p.click('#accept')
        expect(p.locator('#receipt')).to_be_hidden()
        p.click('.stock-tabs [data-view=stock]')
        p.wait_for_selector('.print-name[href]')
        fits('mobile-stock')
        p.fill('#printQuery','кры')
        assert p.locator('.print-row:not(.head)').count()==1
        assert '3 шт.' in p.inner_text('.print-row:not(.head)')
        assert db.execute('SELECT made FROM print_models ORDER BY id').fetchall()==[(19,),(3,)]
        assert db.execute("SELECT COUNT(*) FROM print_batches WHERE job_id=?",(mixed,)).fetchone()==(2,)
        # Нет повторного подтверждения при возвращении с приёмки. Неудачная
        # пробная отправка не отменяет подписку, запрет Windows не имитирует успех.
        p.goto(base+'/printers')
        expect(toggle).to_have_accessible_name('Уведомления включены',timeout=16000)
        toggle.click()
        with patch("routers.print_stock.deliver",return_value=503):
            with db:
                db.execute("UPDATE print_push_devices SET tested=0")
            p.click('#testPush')
            expect(p.locator('#deviceHint')).to_contain_text('Не удалось отправить')
            expect(toggle).to_have_attribute('aria-pressed','true')
        p.click('#disablePush')
        expect(toggle).to_have_accessible_name('Включить уведомления')
        p.evaluate("Notification.requestPermission=async()=>'denied'; sessionStorage.permission='default'")
        toggle.click()
        expect(toggle).to_have_accessible_name('Уведомления запрещены')
        assert p.evaluate("sessionStorage.confirmations==='2'")
        assert db.execute('SELECT COUNT(*) FROM print_push_devices').fetchone()==(0,)
        assert not errors, errors
        browser.close()
    db.close()
    print('OK: push opt-in/out, SW click, queue, auto-match, phone, multi-model, already accepted, skip, balances')


def run_browser(check):
    sys.path.insert(0,str(ROOT))
    with tempfile.TemporaryDirectory() as tmp,socket.socket() as sock:
        os.chdir(tmp)
        shutil.copytree(ROOT/'static','static',ignore=shutil.ignore_patterns('uploads'))
        from app import app
        sock.bind(('127.0.0.1',0))
        server=uvicorn.Server(uvicorn.Config(app, lifespan='off',log_level='error'))
        thread=threading.Thread(target=server.run,kwargs={'sockets':[sock]},daemon=True)
        thread.start()
        try:
            for _ in range(120):
                if server.started:
                    break
                time.sleep(.05)
            assert server.started
            check('http://127.0.0.1:'+str(sock.getsockname()[1]))
        finally:
            server.should_exit=True
            thread.join(5)


if __name__=='__main__':
    run_browser(exercise)
