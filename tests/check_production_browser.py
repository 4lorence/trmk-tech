"""Настоящий локальный сайт, браузер и приёмка. Принтеры и камеры имитируются."""
import os
import time
from pathlib import Path

from playwright.sync_api import sync_playwright, expect
from check_print_receiving import SECTION, finish, login, prepare
from check_print_stock_browser import run_browser
from check_upgrade import MODEL


def exercise(base):
    from printer_history import observe

    db=prepare()
    errors=[]
    shots=os.environ.get('TRMK_TEST_SCREENSHOTS')
    product='Органайзер для крепежа'
    states={str(i):dict(status='connected',task_id=str(i+100),subtask_name='Tray_A_42.3mf',
                        gcode_file='plate_1.gcode',gcode_state='RUNNING',last_seen=time.time()-5,
                        mc_percent=15,mc_remaining_time=75) for i in range(1,9)}
    with db:
        db.execute("UPDATE farm_printers SET enabled=1,access_cipher='test',camera_preview=1")
        for i,state in states.items():
            observe(db,int(i),state)

    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'))

        def tab(name):
            client=login(name,base)
            ctx=browser.new_context(viewport=dict(width=1366,height=768))
            ctx.add_cookies([dict(name='session',value=client.cookies['session'],url=base)])
            p=ctx.new_page()
            p.set_default_timeout(12000)
            p.on('pageerror',lambda e: errors.append(str(e)))
            return p

        def fits(p, name, sizes=(1366,390,320)):
            for width in sizes:
                p.set_viewport_size(dict(width=width,height=768 if width>800 else 690))
                assert p.evaluate("document.documentElement.scrollWidth <= innerWidth"),(name,width)
                assert p.evaluate("""() => [...document.querySelectorAll('dialog[open]')].every(d =>
                    d.scrollWidth<=d.clientWidth+1 && d.getBoundingClientRect().right<=innerWidth+1)"""),(name,width)
                if p.is_visible('#accept'):
                    btn=p.locator('#accept').bounding_box()
                    assert btn['y']+btn['height']<=p.viewport_size['height'],btn
                if shots:
                    p.screenshot(path=str(Path(shots)/(name+'-'+str(width)+'.png')))

        p=tab('admin')
        p.add_init_script('window.WebSocket=class{close(){}}')
        p.route('**/api/printers/status',lambda r:r.fulfill(json=states))
        p.goto(base+'/printers')
        expect(p.locator('.farm-camera-frame .farm-draft')).to_have_count(8,timeout=14000)
        assert p.evaluate("""[...document.querySelectorAll('.farm-card')].every(n=>
            n.getBoundingClientRect().bottom<=innerHeight+1 && n.querySelector('video').clientHeight>=70)""")
        fits(p,'badges',(1366,))
        p.locator('[data-printer-id="1"] .farm-draft').click()
        p.wait_for_selector('#draft-1')
        expect(p.locator('#draft-1')).to_contain_text('Новое изделие')
        expect(p.locator('.model-card')).to_have_count(2)
        fits(p,'drafts')
        with db:
            observe(db,1,dict(states['1'],gcode_state='FINISH',last_seen=time.time()))
        p.reload()
        p.locator('#draft-1 a').click()
        p.wait_for_selector('#receipt[open]')
        assert p.input_value('.new-title')=='Tray A 42'
        p.fill('.new-title',product)
        p.fill('.qty','9')
        p.select_option('.new-mode select','kit')
        p.fill('.parts','4')
        fits(p,'receive',(1366,390,320))
        p.click('#accept')
        p.wait_for_selector('#receipt',state='hidden')
        p.click('[data-view=stock]')
        p.locator('.print-name').filter(has_text=product).wait_for()
        p.goto(base+'/models')
        p.click('[data-file=missing]')
        expect(p.locator('.model-card')).to_have_count(1)
        fits(p,'missing')
        p.click('.model-card')
        p.wait_for_selector('#attachModel')
        assert 'Файл модели отсутствует' in p.inner_text('#modelStage')
        assert not p.locator('#versions').count()
        fits(p,'card')
        k=tab('Desk')
        k.goto(base+'/kiosk')
        k.click('#stockSources [data-source="3D-печать"]')
        option=k.locator('.item-row').filter(has_text=product)
        expect(option).to_contain_text('Осталось 9 шт.')
        option.click()
        k.click('[data-user=Анна]')
        k.fill('.stepper input','2')
        k.click('#submitBtn')
        k.get_by_text('Списано №3D',exact=False).wait_for()
        k.click('#stockSources [data-source="3D-печать"]')
        expect(option).to_contain_text('Выдано 8 шт. · Осталось 1 шт.')
        assert option.is_disabled()
        expect(k.locator('#banner')).to_be_hidden(timeout=12000)
        fits(k,'kiosk',(1366,820,390,320))
        k.check('#available')
        assert not option.count()
        k.uncheck('#available')
        k.click('#stockSources [data-source=tech]')
        assert not option.count()
        k.click('#stockSources [data-source=""]')
        expect(option).to_have_count(1)

        p.click('#modelHistory')
        p.wait_for_selector('#productLedger article')
        expect(p.locator('#productLedger')).to_contain_text('Анна · 2 компл. × 4 шт.')
        expect(p.locator('#productLedger')).to_contain_text('−8 шт.')
        fits(p,'history')
        p.click('#modelOverview')
        p.click('#attachModel')
        p.set_input_files('input[name=upload]',dict(name='part.obj',mimeType='text/plain',buffer=MODEL))
        p.click('#modelForm [type=submit]')
        p.wait_for_selector('#versions')
        assert p.input_value('#versions')=='1'
        expect(p.locator('#details .print-counts')).to_contain_text('8 шт.')
        p.click('#details .close')
        assert not p.is_visible('#productTools')

        # Уже известное задание, совпадение только по подтверждённому имени.
        with db:
            observe(db,2,dict(states['2'],gcode_state='FINISH',last_seen=time.time()))
        p.goto(base+SECTION+'&job=2')
        p.wait_for_selector('.model-input')
        assert p.input_value('.model-input')==product and p.is_hidden('.attach-file')
        p.click('#closeReceipt')
        job=finish(db,303,'Box_New.stl',printer=3)
        p.goto(base+SECTION+'&job='+str(job))
        p.click('.switch-product')
        assert p.is_visible('.model-input')
        p.click('.switch-product')
        assert p.input_value('.new-title')=='Box New'
        p.fill('.qty','3')
        p.set_input_files('.attach-file input',dict(name='box.obj',mimeType='text/plain',buffer=MODEL))
        p.click('#accept')
        p.wait_for_selector('#receipt',state='hidden')
        assert db.execute('SELECT made,version FROM print_models WHERE title=?',('Box New',)).fetchone()==(3,1)
        job=finish(db,304,'Крепление','Cover.3mf',printer=4)
        p.goto(base+SECTION+'&job='+str(job))
        p.wait_for_selector('.matches .btn')
        assert p.input_value('.model-input')==''
        p.locator('.matches .btn').filter(has_text='Крышка').click()
        assert p.input_value('.model-input')=='Крышка'
        assert not errors,errors
        browser.close()
    db.close()
    print('OK: farm, 8 cameras, draft, mixed suggestions, receipt, no file, kiosk, kit totals, history, first file')


if __name__=='__main__':
    run_browser(exercise)
