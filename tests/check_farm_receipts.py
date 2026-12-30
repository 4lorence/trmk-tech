"""Автоприёмка на открытой ферме. Временная база, реальные HTTP и обработчики UI."""
import os
import time
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright
from check_print_receiving import API, finish, login, prepare
from check_print_stock_browser import run_browser
from check_smart_alerts_browser import VIDEO, run


# В тесте нет активации Windows. Подменяем только системный показ и фокус вкладки.
# Само сообщение передаётся настоящему клиенту service worker.
PUSH = """async ([job,action])=>{
  const clients=self.clients.matchAll.bind(self.clients);
  const target=(await clients({type:'window',includeUncontrolled:true})).find(c=>new URL(c.url).pathname==='/printers');
  const notify=self.registration.showNotification.bind(self.registration);
  let task,focused=false;
  try {
    self.registration.showNotification=async()=>{};
    self.clients.matchAll=async()=>[{url:target.url,focus:async()=>{focused=true},
      postMessage:m=>target.postMessage(m)}];
    const event=Object.assign(new Event(action),{waitUntil:wait=>{task=wait},
      data:{json:()=>({job,printer:'H2S'})},notification:{data:{job},close(){}}});
    self.dispatchEvent(event);
    await task;
    return focused;
  } finally {
    self.clients.matchAll=clients;
    self.registration.showNotification=notify;
  }
}"""


def exercise(base):
    from printer_history import observe
    db = prepare()
    with db:
        db.execute("UPDATE farm_printers SET access_cipher='stub',enabled=1")
    admin, other = login('admin',base), login('Оператор',base)
    viewer = login('Зритель',base)
    assert 'id="farmPending"' not in viewer.get('/printers').text
    assert 'x-trmk-receipts' not in viewer.get('/api/printers/status').headers
    assert viewer.get(API+'/jobs/1').status_code==403
    assert 'id="farmPending"' in other.get('/printers').text
    previous = finish(db,20,'Старая партия',printer=8)
    states = {i:dict(status='connected',gcode_state='RUNNING',task_id=str(i+100),
        subtask_name='Крепление',last_seen=time.time()-20,mc_percent=51) for i in range(1,9)}
    with db:
        for i,s in states.items():
            observe(db,i,s)

    def complete(pid, phase='FINISH'):
        states[pid].update(gcode_state=phase,last_seen=time.time(),mc_percent=100)
        with db:
            observe(db,pid,states[pid])
        return db.execute('SELECT max(id) FROM farm_print_history WHERE printer_id=?',(pid,)).fetchone()[0]

    errors, requests = [], []
    shots = os.environ.get('TRMK_TEST_SCREENSHOTS')
    with sync_playwright() as pw, patch('printer_service.snapshot',side_effect=lambda pid:dict(states[pid])):
        browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'))
        ctx = browser.new_context(viewport=dict(width=1366,height=768))
        ctx.add_cookies([dict(name='session',value=admin.cookies['session'],url=base)])
        page = ctx.new_page()
        page.set_default_timeout(16000)
        page.on('pageerror',lambda e: errors.append(str(e)))
        page.on('request',lambda r: requests.append(r.url))
        if not VIDEO:
            page.add_init_script('window.WebSocket=class{close(){}}')
        page.goto(base+'/printers')
        dialog = page.locator('#receipt')
        counter = page.locator('#farmPending b')
        expect(counter).to_have_text('1')
        expect(page.locator('.farm-card:visible')).to_have_count(8)
        if VIDEO:
            page.wait_for_function("[...document.querySelectorAll('#gallery video')].filter(v=>v.currentTime>0).length===8")
        page.wait_for_function("document.querySelector('#gallery').dataset.fit==='true'")
        assert page.evaluate("""() => [...document.querySelectorAll('.farm-card')].every(c=>
            c.getBoundingClientRect().bottom<=innerHeight+1 && c.querySelector('video').clientHeight>=70)""")

        def refresh():
            with page.expect_response('**/api/printers/status') as response:
                page.evaluate("window.dispatchEvent(new Event('online'))")
            assert 'x-trmk-receipts' in response.value.headers
            page.wait_for_timeout(180)

        def screenshot(name):
            if shots:
                page.screenshot(path=str(Path(shots)/(name+'.png')))

        def fits(name):
            for w,h in [(1366,768),(390,844),(320,590),(740,360)]:
                page.set_viewport_size(dict(width=w,height=h))
                page.wait_for_timeout(180)
                assert page.evaluate("""() => {
                  const d=document.querySelector('dialog[open]'), area=d.querySelector('.receipt-scroll');
                  return document.documentElement.scrollWidth<=innerWidth+1 &&
                     d.scrollWidth<=d.clientWidth+1 && d.getBoundingClientRect().bottom<=innerHeight &&
                     (!area || area.scrollWidth<=area.clientWidth+1);
                }"""), (name,w)
                if page.is_visible('#accept'):
                    btn=page.locator('#accept').bounding_box()
                    assert btn['y']+btn['height']<=h and btn['x']+btn['width']<=w,(btn,w,h)
                screenshot(name+'-'+str(w))
            page.set_viewport_size(dict(width=1366,height=768))

        complete(3,'FAILED')
        refresh()
        expect(dialog).not_to_be_visible()
        assert base+API not in requests
        # Задание №1 стартовало раньше, но закончилось позже. Первое окно без push и кликов.
        first = complete(2)
        expect(dialog).to_be_visible(timeout=12000)
        expect(page.locator('#sourcePrinter')).to_contain_text('H2S № 2')
        expect(page.locator('.model-input')).to_have_value('Крепление')
        expect(page.locator('.qty')).to_be_focused()
        page.fill('.qty','7')
        second = complete(1)
        assert second < first
        refresh()
        expect(page.locator('.qty')).to_have_value('7')
        expect(counter).to_have_text('3')
        if VIDEO:
            assert page.evaluate("""[...document.querySelectorAll('#gallery video')].filter(v=>
                !v.paused && v.currentTime>0 && v.readyState>=2).length===8""")
        fits('farm-receive')
        page.click('#accept')
        expect(page.locator('#sourcePrinter')).to_contain_text('H2S № 1',timeout=12000)
        expect(page.locator('.qty')).to_have_value('')
        assert db.execute('SELECT made FROM print_models WHERE id=1').fetchone()==(17,)
        assert db.execute('SELECT qty FROM print_batches WHERE job_id=?',(first,)).fetchone()==(7,)
        assert page.url==base+'/printers'
        page.click('#closeReceipt')
        refresh()
        expect(dialog).not_to_be_visible()
        expect(counter).to_have_text('2')
        page.reload()
        expect(page.locator('.farm-card:visible')).to_have_count(8)
        refresh()
        expect(dialog).not_to_be_visible()
        page.click('#farmPending')
        expect(page.locator('#farmReceiptJobs button')).to_have_count(2)
        fits('farm-pending')
        page.locator('#farmReceiptJobs button').filter(has_text='H2S № 1').click()
        expect(dialog).to_be_visible()
        page.fill('.qty','21')
        # Второй сотрудник успел обработать партию до сохранения.
        assert other.post(API+'/jobs/'+str(second),json=dict(lines=[],reason='Брак')).is_success
        page.click('#accept')
        expect(dialog).not_to_be_visible()
        assert db.execute('SELECT made FROM print_models WHERE id=1').fetchone()==(17,)
        refresh()
        expect(counter).to_have_text('1')
        page.click('#historyOpen')
        part = complete(4)
        refresh()
        expect(page.locator('#historyDialog')).to_be_visible()
        expect(dialog).not_to_be_visible()
        page.keyboard.press('Escape')
        expect(dialog).to_be_visible(timeout=12000)
        expect(page.locator('#sourcePrinter')).to_contain_text('H2S № 4')
        page.click('#skip')
        expect(page.locator('#reason option')).to_have_text([
            'Выберите причину', 'Брак', 'Тестовая печать', 'Уже учтено', 'Часть изделия'])
        page.select_option('#reason','Часть изделия')
        page.click('#accept')
        expect(dialog).not_to_be_visible()
        assert admin.get(API+'/jobs/'+str(part)).json()['reason']=='Часть изделия'
        assert db.execute('SELECT made FROM print_models WHERE id=1').fetchone()==(17,)
        assert db.execute('SELECT processed_at FROM print_receipts WHERE job_id=?',(previous,)).fetchone()==(None,)
        # Доставка раньше следующего опроса. Щелчок по Windows-уведомлению
        # переводит фокус на ферму, не сбрасывая уже введённое количество.
        worker = ctx.service_workers[0]
        page.route('**/api/printers/status',lambda r:r.fulfill(json=states))
        pushed = complete(5)
        worker.evaluate(PUSH,[pushed,'push'])
        expect(page.locator('#sourcePrinter')).to_contain_text('H2S № 5')
        page.fill('.qty','4')
        assert worker.evaluate(PUSH,[pushed,'notificationclick'])
        expect(page.locator('.qty')).to_have_value('4')
        # Пока заполняем первую форму, явный выбор последней не теряет среднюю.
        complete(6)
        picked = complete(7)
        assert worker.evaluate(PUSH,[picked,'notificationclick'])
        page.click('#accept')
        expect(page.locator('#sourcePrinter')).to_contain_text('H2S № 7',timeout=12000)
        page.click('#closeReceipt')
        expect(page.locator('#sourcePrinter')).to_contain_text('H2S № 6',timeout=12000)
        page.click('#closeReceipt')
        assert db.execute('SELECT made FROM print_models WHERE id=1').fetchone()==(21,)
        assert page.url==base+'/printers'
        assert not errors, errors
        browser.close()
    print('OK: auto receipt, roles, 8 cameras, ordering, drafts, postpone, simultaneous accept, queue, responsive')


if __name__ == '__main__':
    run_browser(lambda base: run(base,exercise))
