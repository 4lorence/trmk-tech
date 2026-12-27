"""API, изоляция прав, версии и просмотр моделей в Chromium."""
from io import BytesIO
import os
from pathlib import Path
import sqlite3
import struct
import sys
import tempfile
from urllib.parse import urlsplit
from zipfile import ZipFile

from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OBJ = b'v 0 0 0\nv 30 0 0\nv 30 30 0\nv 0 30 0\nf -4 -3 -2 -1\n'
STL = bytes(80) + struct.pack('<I12fH', 1, 0,0,1, 0,0,0, 5,0,0, 0,10,0, 0)
ASCII = b'solid test\nfacet normal 0 0 1\nouter loop\nvertex 0 0 0\nvertex 5 0 0\nvertex 0 10 0\nendloop\nendfacet\nendsolid test'


def run():
    from app import app
    import database
    from security import pwd_context
    client = TestClient(app, follow_redirects=False)
    db = sqlite3.connect(database.DB_NAME)
    with db:
        hashed = pwd_context.hash("test-only")
        db.execute("UPDATE users SET password_hash=? WHERE role='admin'", (hashed,))
        db.executemany("INSERT INTO users(username,password_hash,role,permissions) VALUES (?,?,'user',?)",
                       [('Reader',hashed,'["menu.models"]'), ('Desk',hashed,'["menu.akb"]'),
                        ('Kiosk',hashed,'["kiosk"]')])

    def login(name):
        client.cookies.clear()
        return client.post('/login', data=dict(username=name,password='test-only')).headers['location']

    def save(name, raw, **fields):
        return client.post('/api/models', data=dict(title='Тест кольца', **fields), files={'upload': (name,raw)})

    assert client.get('/api/models').status_code == 401
    login('admin')
    for name in ['broken.stl', 'empty.obj', 'x.3mf', 'x.step', 'x.html']:
        assert save(name, b'not a file').status_code == 422
    assert not list(Path('model_files').glob('*'))
    assert save('тест.stl', STL).json() == {'id':1,'version':1}
    url = '/api/models/1'
    preview = client.get(url+'/1/preview').content
    assert preview.startswith(b'\x89PNG')
    assert len(client.get(url+'/1/mesh').content) == 36
    assert save('plate.obj', OBJ, mid=1, revision=1, changes='Новая версия').json()['version'] == 2
    assert save('old.stl', ASCII, mid=1, revision=1).status_code == 409
    assert len(list(Path('model_files').glob('*'))) == 4
    database.ADMIN_PASSWORD = 'test-only'
    database.init_db()
    files = client.get(url).json()['files']
    assert [f['version'] for f in files] == [2,1]
    assert files[0]['dimensions'] == '30 × 30 × 0'
    assert client.get(url+'/1/download').content == STL
    assert client.get(url+'/2/download').content == OBJ
    assert client.post(url+'/archive',data=dict(archived=True,revision=2)).is_success
    assert not client.get('/api/models').json()
    assert client.get('/api/models?archive=true').json()[0]['title'] == 'Тест кольца'
    assert login('Reader') == '/models'
    assert client.get(url+'/1/preview').status_code == 403
    login('admin')
    assert client.post(url+'/archive',data=dict(archived=False,revision=3)).is_success
    assert save('a.stl',ASCII,as_set=1,set_size=1).status_code==422
    assert save('a.stl',ASCII,as_set=1,set_size=4).is_success
    assert save('a.step',b'ISO-10303-21;\nEND-ISO-10303-21;').is_success
    project = BytesIO()
    with ZipFile(project,'w') as archive:
        archive.writestr('3D/3dmodel.model', '<model/>')
        archive.writestr('[Content_Types].xml','<Types/>')
        archive.writestr('Metadata/thumbnail.png',preview)
    assert save('a.3mf',project.getvalue()).is_success
    assert client.get('/api/models/4/1/preview').content.startswith(b'\x89PNG')
    backup = client.get('/api/admin/backup/code')
    assert any(n.startswith('model_files/') for n in ZipFile(BytesIO(backup.content)).namelist())
    login('Reader')
    assert client.get(url+'/1/preview').content == preview
    assert client.get(url+'/2/download').status_code == 403
    assert client.get(url+'/1/mesh').status_code == 403
    assert client.post(url+'/produce', data=dict(qty=1,revision=4)).status_code==403
    assert save('x.stl',STL).status_code == 403
    assert save('x.stl',STL,mid=1,revision=4).status_code == 403
    assert client.post(url+'/archive',data=dict(archived=True,revision=4)).status_code == 403
    assert client.get('/api/global_search?q=Кольца').json()[0]['link'].startswith('/models#')
    assert '/models#model-' in client.get('/search?q=Кольца').text
    for account in ['Desk','Kiosk']:
        login(account)
        assert '/models#model-' not in client.get('/search?q=Кольца').text
        assert client.get('/api/models').status_code == 403
        assert client.get(url+'/1/preview').status_code == 403
    assert {'create','update','delete','restore','download','view'} <= {
        row[0] for row in db.execute("SELECT action FROM audit_log WHERE entity_type='model'")}
    login('admin')
    terminal=TestClient(app,follow_redirects=False)
    assert terminal.post('/login',data=dict(username='Kiosk',password='test-only')).headers['location']=='/kiosk'
    catalog='/api/kiosk/items'
    tag=terminal.get(catalog).headers['etag']
    batch='/api/models/2/produce'
    assert client.post(batch,data=dict(qty=1.5,revision=1)).status_code==422
    assert client.post(batch,data=dict(qty=19,revision=1)).is_success
    assert client.post(batch,data=dict(qty=19,revision=1)).status_code==409
    assert client.post('/api/models',data=dict(title='Тест кольца',mid=2,revision=1,as_set=0)).status_code==409
    sets=terminal.get(catalog,headers={'If-None-Match':tag}).json()
    kit=next(x for x in sets if x.get('model_id')==2)
    assert kit['unit']=='компл.' and kit['balance']==4 and kit['set_size']==4
    with db:
        db.execute("INSERT INTO tech_warehouse_moves(category,name,qty) VALUES('основной','Кабель',5)")
    legacy = dict(kit, qty=1)
    del legacy['model_id'], legacy['set_size']
    rejected = terminal.post('/api/kiosk/basket',json=dict(user_name='Reader',items=[legacy]))
    assert rejected.status_code == 422 and 'Обновите' in rejected.json()['detail'], rejected.text
    def take(qty):
        return terminal.post('/api/kiosk/basket',json=dict(request_id='d'*32,user_name='Reader',
            items=[dict(name='Кабель',qty=3),dict(kit,qty=qty)]))
    assert take(0.5).status_code==422
    assert take(5).status_code==409
    assert not db.execute("SELECT id FROM tech_warehouse_moves WHERE operation='out'").fetchall()
    receipt=take(2)
    assert receipt.is_success and take(2).json()==receipt.json()
    assert client.get('/api/models/2').json()['issued']==8
    assert client.get(url).json()['issued']==0
    assert save('a.stl',ASCII,mid=2,revision=2).is_success
    database.init_db()
    assert client.get('/api/models/2').json()['made']==19
    assert client.get('/api/models/2').json()['issued']==8
    assert db.execute('SELECT qty,recipient FROM print_issues').fetchall()==[(2,'Reader')]
    assert client.post('/api/models/2/archive', data=dict(archived=True,revision=3)).is_success
    assert all(r.get('model_id')!=2 for r in terminal.get(catalog).json())
    assert terminal.post('/api/kiosk/take',json=dict(kit,qty=1,user_name='Reader')).status_code==409
    assert client.post('/api/models/2/archive', data=dict(archived=False,revision=4)).is_success
    assert next(r for r in terminal.get(catalog).json() if r.get('model_id')==2)['balance']==2

    assert client.post('/api/models',data=dict(title='Тест кольца',mid=2,revision=5,as_set=1,set_size=2)).is_success
    assert terminal.post('/api/kiosk/take',json=dict(kit,qty=1,user_name='Reader')).status_code==409
    assert client.get('/api/models/2').json()['issued']==8
    assert next(r for r in terminal.get(catalog).json() if r.get('model_id')==2)['balance']==5
    assert terminal.post('/api/kiosk/take',json=dict(kit,qty=4,user_name='Reader',set_size=2)).is_success
    assert client.post('/api/models',data=dict(title='Тест кольца',mid=2,revision=6,as_set=1,set_size=4)).is_success
    assert client.get('/api/models/2').json()['issued']==16
    incomplete=next(r for r in terminal.get(catalog).json() if r.get('model_id')==2)
    assert incomplete['balance']==0 and incomplete['set_size']==4
    assert terminal.post('/api/kiosk/take',json=dict(incomplete,qty=1,user_name='Reader')).status_code==409
    assert client.post(batch,data=dict(qty=1,revision=7)).is_success
    assert next(r for r in terminal.get(catalog).json() if r.get('model_id')==2)['balance']==1
    assert db.execute('SELECT qty,set_size FROM print_issues').fetchall()==[(2,4),(4,2)]

    def serve(route):
        req = route.request
        url = urlsplit(req.url)
        if url.hostname != "mobile.test":
            return route.abort()
        if url.path.startswith("/static/"):
            return route.fulfill(path=ROOT / url.path.lstrip("/"))
        api=terminal if url.path=="/kiosk" or url.path.startswith("/api/kiosk/") else client
        response = api.request(req.method, url.path + "?" + url.query, content=req.post_data_buffer,
                                  headers={"content-type": req.headers.get("content-type", "")})
        route.fulfill(status=response.status_code, content_type=response.headers.get("content-type"),
                      body=response.content)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        desktop=browser.new_page(viewport=dict(width=1366,height=768))
        desktop.set_default_timeout(4000)
        desktop.route("**/*", serve)
        desktop.goto('http://mobile.test/models#model-1')
        desktop.click('#editModel')
        desktop.get_by_text('Комплектно',exact=True).click()
        assert desktop.is_visible('#setField') and desktop.is_checked('[name=as_set][value="1"]')
        desktop.get_by_text('Поштучно',exact=True).click()
        assert desktop.is_hidden('#setField')
        desktop.get_by_text('Комплектно',exact=True).click()
        desktop.fill('[name=set_size]','6')
        desktop.click('#modelForm [type=submit]')
        desktop.wait_for_selector("#editor",state="hidden")
        desktop.wait_for_selector('#editModel')
        assert client.get(url).json()['set_size']==6
        desktop.goto('about:blank')
        desktop.goto('http://mobile.test/models#model-2')
        desktop.click('#editModel')
        desktop.get_by_text('Поштучно',exact=True).click()
        assert '4 шт.' in desktop.inner_text('#modeHint')
        desktop.click('#modelForm [type=submit]')
        desktop.wait_for_selector("#editor",state="hidden")
        desktop.wait_for_selector('#editModel')
        assert next(r for r in terminal.get(catalog).json() if r.get('model_id')==2)['balance']==4
        desktop.click('#editModel')
        desktop.get_by_text('Комплектно',exact=True).click()
        desktop.fill('[name=set_size]','3')
        assert 'Вне комплектов: 1 шт.' in desktop.inner_text('#modeHint')
        desktop.click('#modelForm [type=submit]')
        desktop.wait_for_selector("#editor",state="hidden")
        desktop.wait_for_selector('#editModel')
        saved=client.get('/api/models/2').json()
        assert (saved['made'],saved['issued'],saved['set_size'])==(20,16,3)
        assert db.execute('SELECT qty,set_size FROM print_issues').fetchall()==[(2,4),(4,2)]
        # Добавление двух проектов к существующему STL без смены версии.
        multi=BytesIO()
        with ZipFile(multi,'w') as archive:
            archive.writestr('3D/3dmodel.model', '<model/>')
            archive.writestr('[Content_Types].xml','<Types/>')
            archive.writestr('Metadata/plate_10.png',preview)
            archive.writestr('Metadata/plate_2.png',preview)
            archive.writestr('Metadata/plate_2_small.png',preview)
        desktop.click('#editModel')
        desktop.set_input_files('[name=plates]',[
            dict(name='проект.3mf',mimeType='application/octet-stream',buffer=multi.getvalue()),
            dict(name='ещё.3mf',mimeType='application/octet-stream',buffer=project.getvalue())])
        desktop.click('#modelForm [type=submit]')
        desktop.wait_for_selector('#plateSelect')
        assert desktop.is_visible('#rotate')
        desktop.fill('#produce [name=qty]','7')
        desktop.click('.plate-arrow.next')
        desktop.wait_for_function("document.querySelector('#plateStage img')?.naturalWidth>0")
        assert desktop.inner_text('#plateCount')=='Стол 1 из 3'
        assert 'sheet=2' in desktop.get_attribute('#plateStage img','src')
        desktop.click('.plate-arrow.next')
        assert 'sheet=10' in desktop.get_attribute('#plateStage img','src')
        desktop.click('.plate-arrow.next')
        assert desktop.inner_text('#plateCount')=='Стол 3 из 3'
        assert client.get(desktop.get_attribute('#plateDownload a','href')).content==project.getvalue()
        desktop.click('.plate-arrow.prev')
        assert desktop.inner_text('#plateCount')=='Стол 2 из 3'
        assert desktop.input_value('#produce [name=qty]')=='7'
        desktop.select_option('#plateSelect','-1')
        desktop.click('#rotate')
        desktop.wait_for_selector('#modelStage canvas')
        desktop.click('.plate-arrow.prev')
        assert desktop.inner_text('#plateCount')=='Стол 3 из 3'
        for width in (320,390,820,1366):
            desktop.set_viewport_size(dict(width=width,height=700))
            assert desktop.eval_on_selector('#details','e=>e.scrollWidth<=e.clientWidth')
            assert desktop.is_visible('.plate-arrow.prev') and desktop.is_visible('.plate-arrow.next')
        database.init_db()
        updated=client.get('/api/models/2').json()
        assert updated['version']==saved['version'] and updated['issued']==16 and updated['made']==20
        assert client.get('/api/models/2/2/download').content==ASCII
        assert updated['files'][1]['plates']==[]
        plates=updated['files'][0]['plates']
        assert len(plates)==2 and plates[0]['sheets']==[2,10] and 'token' not in plates[0]
        pid=plates[0]['id']
        assert client.get(f'/api/models/2/1/download?plate={pid}').status_code==404
        assert client.get(f'/api/models/2/2/download?plate={pid}').content==multi.getvalue()
        snapshot=set(Path('model_files').iterdir())
        data=dict(title=updated['title'],mid=2,revision=updated['revision'])
        assert client.post('/api/models',data=data,files=[
            ('plates',('ok.3mf',project.getvalue())),('plates',('bad.3mf',b'bad'))]).status_code==422
        assert snapshot==set(Path('model_files').iterdir())
        assert client.get('/api/models/2').json()==updated
        login('Reader')
        assert client.get(f'/api/models/2/2/download?plate={pid}').status_code==403
        assert client.get(f'/api/models/2/2/preview?plate={pid}&sheet=2').is_success
        assert client.post('/api/models',data=data,files={'plates':('a.3mf',project.getvalue())}).status_code==403
        change='/api/models/2/2/sheet'
        payload=dict(plate=pid,sheet=2,revision=updated['revision'],action='delete')
        assert client.post(change,data=dict(payload,confirmed=True)).status_code==403
        login('admin')
        assert client.post(change,data=payload).status_code==422
        assert client.post(change,data=dict(payload,confirmed=True,sheet=5)).status_code==404
        assert client.post(change,data=dict(payload,action='rename',label='  ')).status_code==422
        desktop.select_option('#plateSelect','0')
        desktop.click('#renameSheet')
        desktop.fill('#sheetName','Основание <A>')
        desktop.click('#sheetSave')
        desktop.wait_for_selector('#sheetDialog',state='hidden')
        assert 'Основание <A>' in desktop.inner_text('#plateSelect option:checked')
        assert client.post(change,data=dict(payload,confirmed=True)).status_code==409
        desktop.click('#deleteSheet')
        assert 'Основание <A>' in desktop.inner_text('#sheetSummary')
        desktop.click('#sheetCancel')
        assert desktop.inner_text('#plateCount')=='Стол 1 из 3'
        assert client.get('/api/models/2').json()['files'][0]['plates'][0]['labels']['2']=='Основание <A>'
        desktop.click('#deleteSheet')
        desktop.click('#sheetSave')
        desktop.wait_for_selector('#sheetDialog',state='hidden')
        assert desktop.inner_text('#plateCount')=='Стол 1 из 2'
        assert 'sheet=10' in desktop.get_attribute('#plateStage img','src')
        assert client.get(f'/api/models/2/2/preview?plate={pid}&sheet=2').status_code==404
        assert client.get(f'/api/models/2/2/preview?plate={pid}&sheet=10').is_success
        assert client.get(f'/api/models/2/2/download?plate={pid}').content==multi.getvalue()
        for remaining in (1,0):
            desktop.click('#deleteSheet')
            desktop.click('#sheetSave')
            desktop.wait_for_selector('#sheetDialog',state='hidden')
            assert desktop.locator('#plateSelect option').count()==(remaining+1 if remaining else 0)
        assert desktop.is_hidden('#platePanel') and desktop.is_visible('#modelStage canvas')
        assert desktop.input_value('#produce [name=qty]')=='7'
        database.init_db()
        restored=client.get('/api/models/2').json()
        assert restored['files'][0]['plates']==[] and restored['made']==20 and restored['issued']==16
        assert client.get(f'/api/models/2/2/download?plate={pid}').status_code==404
        assert client.get('/api/models/2/2/download').content==ASCII
        desktop.close()
        page = browser.new_page(is_mobile=True, has_touch=True)
        page.set_default_timeout(4000)
        page.route("**/*", serve)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.set_viewport_size(dict(width=320,height=660))
        page.goto('http://mobile.test/models')
        page.wait_for_selector('.model-card')
        assert not page.evaluate("performance.getEntriesByType('resource').some(r => r.name.includes('model-viewer.js'))")
        assert page.is_hidden('#format') and page.is_visible('#order')
        assert page.locator('#gallery').bounding_box()['y'] < 185
        page.tap('#showModelFilters')
        choice = '#modelChoices select[name=format]'
        value = page.select_option(choice, index=1)[0]
        page.tap('#cancelModelFilters')
        assert not page.input_value('#format')
        page.tap('#showModelFilters')
        page.select_option(choice, value)
        expected = int(page.inner_text('#applyModelFilters').split('·')[-1])
        page.tap('#applyModelFilters')
        assert page.inner_text('#modelFilterCount') == '1'
        assert page.input_value('#format') == value
        assert page.locator('.model-card').count() == min(24, expected)
        page.select_option('#order',index=1)
        page.tap('#showModelFilters')
        page.tap('#resetModelFilters')
        page.set_viewport_size(dict(width=1100,height=800))
        page.wait_for_selector('#format')
        page.wait_for_selector('#modelFilters',state='hidden')
        assert page.input_value('#format') == value
        page.set_viewport_size(dict(width=320,height=660))
        page.tap('#showModelFilters')
        page.tap('#resetModelFilters')
        page.tap('#applyModelFilters')
        assert page.is_hidden('#modelFilterCount') and page.input_value('#order') == 'По названию'
        page.tap('#clear')
        toast = page.locator('.undo-filter.show')
        toast.wait_for()
        assert toast.bounding_box()['y'] > page.locator('#newModel').bounding_box()['y'] + 44
        assert toast.bounding_box()['y'] + toast.bounding_box()['height'] <= page.locator('.bottom-nav').bounding_box()['y']
        page.goto('http://mobile.test/models#model-1')
        page.tap('#rotate')
        canvas = page.locator('.stage canvas')
        before = canvas.screenshot()
        page.tap('[data-cmd="+"]')
        page.wait_for_timeout(200)
        assert canvas.screenshot() != before
        page.select_option('#versions','1')
        assert page.locator('#details a').get_attribute('href').endswith('/1/download')
        page.tap('#editModel')
        assert page.is_checked('[name=as_set][value="1"]') and page.input_value('[name=set_size]')=='6'
        page.get_by_text('Поштучно',exact=True).tap()
        assert page.is_hidden('#setField')
        page.fill('[name=notes]','Новая заметка')
        page.tap('#modelForm [type=submit]')
        page.get_by_text('Новая заметка').wait_for()
        assert len(client.get(url).json()['files']) == 2
        page.tap('#details .close')
        page.tap('#newModel')
        assert page.is_hidden('#setField')
        assert page.eval_on_selector('#editor','e=>e.scrollWidth<=e.clientWidth')
        page.get_by_text('Комплектно',exact=True).tap()
        page.fill('[name=set_size]','4')
        tag=terminal.get(catalog).headers['etag']
        page.set_input_files('[name=upload]',dict(name='test.obj',mimeType='text/plain',buffer=OBJ))
        page.tap('#modelForm [type=submit]')
        page.wait_for_selector('#rotate')
        assert client.get('/api/models/5/1/download').content == OBJ
        new_catalog=terminal.get(catalog,headers={'If-None-Match':tag})
        assert new_catalog.status_code==200
        assert next(r for r in new_catalog.json() if r.get('model_id')==5)['balance']==0
        for width in [320,390,820,1366]:
            page.set_viewport_size(dict(width=width,height=740))
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            assert page.eval_on_selector('#details','e => e.scrollWidth <= e.clientWidth')
        page.fill('#produce [name=qty]','11')
        page.tap('#produce button')
        page.tap('#workAccept')
        page.get_by_text('Изготовлено · 11 шт.').wait_for()
        kiosk=browser.new_page(viewport=dict(width=820,height=1100))
        kiosk.route("**/*",serve)
        kiosk.goto('http://mobile.test/kiosk')
        kiosk.select_option('#category','3D-печать')
        kiosk.locator('.item-row').filter(has_text='test').click()
        kiosk.locator('[data-user=Reader]').click()
        for width in (390,820,1366):
            kiosk.set_viewport_size(dict(width=width,height=1000))
            assert kiosk.inner_text('#basket .kit-size')=='В комплекте 4 шт.'
            assert kiosk.eval_on_selector('#basket .cart-line','e => e.scrollWidth <= e.clientWidth')
        kiosk.set_viewport_size(dict(width=820,height=1100))
        kiosk.click('.stepper [aria-label^="Увеличить"]')
        assert kiosk.inner_text('#basket .kit-size')=='В комплекте 4 шт.'
        assert 'К выдаче 8 шт.' in kiosk.inner_text('.line-note')
        kiosk.fill('.stepper input','0.5')
        assert kiosk.is_disabled('#submitBtn')
        kiosk.fill('.stepper input','1')
        assert 'К выдаче 4 шт.' in kiosk.inner_text('.line-note')
        kiosk.click('#submitBtn')
        kiosk.get_by_text('Списано №3D',exact=False).wait_for()
        assert client.get('/api/models/5').json()['issued']==4
        kiosk.goto('http://mobile.test/kiosk')
        kiosk.select_option('#category','3D-печать')
        kiosk.locator('.item-row').filter(has_text='test').click()
        kiosk.locator('[data-user=Reader]').click()
        assert kiosk.input_value('.stepper input')=='1'
        kiosk.click('#submitBtn')
        kiosk.get_by_text('Списано №3D',exact=False).wait_for()
        page.evaluate("window.dispatchEvent(new Event('focus'))")
        page.locator('#details [data-counts] b').filter(has_text='8 шт.').wait_for()
        assert client.get('/api/models/5').json()['made']==11
        assert client.get('/api/models/5').json()['issued']==8
        assert '0 компл. + 3 шт.' in page.inner_text('#details .pack-info')
        kiosk.reload()
        kiosk.fill('#searchInput','test')
        missing=kiosk.locator('.item-row').filter(has_text='test')
        missing.wait_for()
        assert missing.is_disabled() and 'Нет в наличии' in missing.inner_text()
        kiosk.press('#searchInput','Enter')
        assert not kiosk.locator('.cart-line').count()
        kiosk.check('#available')
        assert not missing.count()
        kiosk.click('#showAllSections')
        assert missing.is_disabled()
        page.tap('#editModel')
        page.get_by_text('Поштучно',exact=True).tap()
        page.tap('#modelForm [type=submit]')
        page.wait_for_selector('#editModel')
        assert next(r for r in terminal.get(catalog).json() if r.get('model_id')==5)['balance']==3
        kiosk.click('#syncStock')
        kiosk.locator('.item-row:enabled').filter(has_text='test').click(timeout=4000)
        kiosk.locator('[data-user=Reader]').click()
        assert kiosk.input_value('.stepper input')=='1'
        assert not kiosk.locator('#basket .kit-size').count()
        kiosk.click('#submitBtn')
        kiosk.get_by_text('Списано №3D',exact=False).wait_for()
        assert client.get('/api/models/5').json()['issued']==9
        assert db.execute('SELECT qty,set_size FROM print_issues WHERE model_id=5 ORDER BY rowid').fetchall()==[(1,4),(1,4),(1,1)]
        page.tap('#details .close')
        page.tap('#newModel')
        page.set_input_files('[name=plates]',[
            dict(name='primary.3mf',mimeType='application/octet-stream',buffer=multi.getvalue()),
            dict(name='extra.3mf',mimeType='application/octet-stream',buffer=project.getvalue())])
        assert page.input_value('[name=title]')=='primary'
        page.tap('#modelForm [type=submit]')
        page.wait_for_selector('#plateStage img')
        assert page.inner_text('#plateCount')=='Стол 1 из 3'
        page.tap('.plate-arrow.next')
        assert 'sheet=10' in page.get_attribute('#plateStage img','src')
        page.tap('.plate-arrow.prev')
        assert page.inner_text('#plateCount')=='Стол 1 из 3'
        page.tap('#renameSheet')
        page.fill('#sheetName','Первый')
        page.tap('#sheetSave')
        page.wait_for_selector('#sheetDialog',state='hidden')
        assert 'Первый' in page.inner_text('#plateSelect option:checked')
        page.tap('#deleteSheet')
        page.tap('#sheetSave')
        page.wait_for_selector('#sheetDialog',state='hidden')
        assert page.inner_text('#plateCount')=='Стол 1 из 2'
        assert client.get('/api/models/6/1/download').content==multi.getvalue()
        login('Reader')
        page.goto('about:blank')
        page.goto('http://mobile.test/models#model-6')
        page.wait_for_selector('#plateSelect')
        assert not page.locator('#deleteSheet,#renameSheet').count()
        page.goto('about:blank')
        page.goto('http://mobile.test/models#model-1')
        page.wait_for_selector('#versions')
        assert not page.locator('#editModel,#rotate,#moveModel,#details a').count()
        assert page.is_hidden('#newModel')
        assert not errors,errors
        browser.close()
    db.close()
    print('OK: models, file versions, restart, backup, previews, access, archive, mobile viewer')


if __name__ == '__main__':
    sys.path.insert(0,str(ROOT))
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        run()
