"""Цикл от задания до выдачи. Только временная БД, без сети и оборудования."""
import json
import os
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from check_print_receiving import API, ROOT, finish, login, prepare
from check_upgrade import MODEL

JOBS = API + '/jobs/'
DRAFTS = API + '/drafts'
ITEMS = '/api/kiosk/items'
MODELS = '/api/models'


def with_files(client, url, lines, files, **headers):
    return client.post(url+'/files', data={'payload': json.dumps({'lines': lines})},
                       files=[('uploads', item) for item in files],
                       headers={'X-TRMK-Receipt': '1', **headers})


def cycle():
    from database import init_db
    from printer_history import observe
    from print_products import identity
    from stock_config import UNIT, TECH

    db = prepare()
    admin, other, operator, viewer, desk = [login(n) for n in ('admin','admin','Оператор','Зритель','Desk')]
    assert all(c.get(DRAFTS).status_code == 403 for c in (viewer, desk))
    assert login().get(DRAFTS).status_code == 401
    assert all(not identity(k) for k in ('plate_1.gcode', 'PLATE 2', 'Стол № 3', '007.stl', '1',
                                         'mixed.3mf', 'Untitled', 'a.stl + b.stl', 'Metadata/plate_12.gcode.3mf'))
    original = db.execute("SELECT id,permissions FROM users").fetchall()

    def stock():
        return [db.execute(f'SELECT * FROM {store.moves} ORDER BY id').fetchall() for store in (UNIT, TECH)]

    before = stock()
    state = dict(status='connected', task_id='501', subtask_name='Tray_A_42.3mf',
                 gcode_file='Metadata/plate_1.gcode')
    now = time.time()
    with db:
        observe(db, 1, dict(state, gcode_state='RUNNING', last_seen=now-4))
    draft, = admin.get(DRAFTS).json()
    assert draft['state']=='new' and draft['title']=='Tray A 42' and not draft['ready']
    assert admin.get(JOBS+str(draft['job_id'])).status_code==404
    assert not any('Tray' in m['name'] for m in desk.get(ITEMS).json())
    init_db()
    assert admin.get(DRAFTS).json()==[draft]
    with db:
        observe(db, 1, dict(state, gcode_state='FAILED', last_seen=now-3))
    assert not admin.get(DRAFTS).json()
    assert len(admin.get(MODELS).json()) == 2

    # Три одинаковых задания и два одновременно открытых окна приёмки.
    urls = [JOBS+str(finish(db, 600+i, 'Tray_A_42.3mf', printer=i)) for i in (1,2,3)]
    product = dict(title='Лоток', qty=7, set_size=4)
    assert not operator.get(urls[0]).json()['can_create']
    assert operator.post(urls[0], json=dict(lines=[product])).status_code==403
    assert operator.post(urls[0], json=dict(lines=[dict(model_id=1,revision=1,title='X',qty=1)])).status_code==422
    assert viewer.post(urls[0], json=dict(lines=[product])).status_code==403
    for extra in [dict(qty=True), dict(set_size=0), dict(set_size=1.5), dict(title=' '), dict(attach=True)]:
        assert admin.post(urls[0], json=dict(lines=[dict(product, **extra)])).status_code==422
    assert admin.get(urls[0]).json()['suggested_title']=='Tray A 42'
    assert len(admin.get(DRAFTS).json()) == 3
    with ThreadPoolExecutor(2) as pool:
        a, b = [pool.submit(c.post, url, json=dict(lines=[product])) for c,url in zip((admin, other),urls)]
    assert sorted([a.result().status_code,b.result().status_code])==[200,409]
    init_db()
    assert db.execute('SELECT id,made,version FROM print_models WHERE title=?',('Лоток',)).fetchall()==[(3,7,0)]
    assert db.execute('SELECT label,model_id FROM print_job_aliases').fetchall()==[('tray a 42',3)]
    assert admin.get(DRAFTS+'?pending=false').json()==[]
    assert all(r['state']=='file' and r['ready'] for r in admin.get(DRAFTS).json())
    for url in urls:
        info=admin.get(url).json()
        if info['processed_at'] is not None:
            continue
        assert info['candidate']==3
        model=admin.get(MODELS+'/3').json()
        line=dict(model_id=3,revision=model['revision'],qty=1)
        assert operator.post(url,json=dict(lines=[line])).is_success
        assert operator.post(url,json=dict(lines=[line])).status_code==409
    assert admin.get(DRAFTS).json()==[]
    assert db.execute('SELECT COUNT(*) FROM print_batches WHERE model_id=3').fetchone()==(3,)
    assert 3 in [m['id'] for m in viewer.get(MODELS).json() if not m['filename']]
    assert len(admin.get(API).json()['models'])==3
    url=MODELS+'/3'
    detail=admin.get(url).json()
    assert detail['made']==9 and detail['files']==[]
    label=admin.post(url+'/label?revision='+str(detail['revision'])).json()['url']
    catalog=desk.get(ITEMS)
    def kiosk_row():
        return next(r for r in desk.get(ITEMS).json() if r.get('model_id')==3)
    assert kiosk_row()['balance']==2
    assert desk.post('/api/kiosk/basket',json=dict(user_name='Анна',items=[
        dict(name='Лоток',model_id=3,category='3D-печать',unit='компл.',qty=2,set_size=4)])).is_success
    assert desk.get(ITEMS,headers={'If-None-Match':catalog.headers['etag']}).status_code==200
    row=kiosk_row()
    assert row['issued']==8 and row['remaining']==1 and row['balance']==0 and 'recipient' not in row
    assert desk.get(url+'/history').status_code==403
    for client in (viewer,operator):
        assert all(not i['recipient'] for i in client.get(url+'/history').json()['items'])
    ledger=admin.get(url+'/history').json()['items']
    assert {i['printer'] for i in ledger if i['kind']=='made'}=={'H2S № 1','H2S № 2','H2S № 3'}
    issue,=[i for i in ledger if i['kind']=='issued']
    assert (issue['recipient'],issue['qty'],issue['set_size'])==('Анна',2,4)
    old=dict(title='Лоток',mid=3,revision=detail['revision'],as_set=0)
    assert admin.post(MODELS,data=old,files={'plates':('p.3mf',b'abc')}).status_code==422
    result=admin.post(MODELS,data=old,files={'upload':('tray.obj',MODEL)})
    assert result.json()==dict(id=3,version=1),result.text
    assert admin.get(url+'/1/download').content==MODEL
    assert admin.get(url+'/history').json()['items']==ledger
    new=admin.get(url).json()
    assert (new['made'],new['issued'],new['set_size'])==(9,8,1)
    assert admin.post(url+'/label?revision='+str(new['revision'])).json()['url']==label
    assert kiosk_row()['balance']==1
    assert desk.post('/api/kiosk/basket',json=dict(user_name='Анна',items=[
        dict(name='Лоток',model_id=3,category='3D-печать',unit='шт.',qty=1)])).is_success
    assert kiosk_row()['remaining']==0 and kiosk_row()['issued']==9

    # Один неверный файл или устаревшая строка не должны оставить частичный приход.
    mixed=JOBS+str(finish(db,701,'Набор корпусов'))
    cover=dict(title='Корпус новый',qty=2,attach=True)
    foot=dict(title='Опора',qty=3,attach=True)
    part=('cover.obj',MODEL)
    for client,headers in [(admin,{'Origin':'https://other.invalid'}),(admin,{'X-TRMK-Receipt':''}),
                           (operator,{}),(viewer,{})]:
        assert with_files(client,mixed,[cover],[part],**headers).status_code==403
    assert with_files(admin,mixed,[cover,foot],[part,('bad.exe',b'bad')]).status_code==422
    assert with_files(admin,mixed,[cover,dict(model_id=2,revision=9,qty=3)],[part]).status_code==409
    assert with_files(admin,mixed,[dict(model_id=2,revision=1,qty=2,attach=True)],[part]).status_code==409
    assert not admin.get(mixed).json()['processed_at']
    assert len(admin.get(MODELS).json())==3
    assert sorted(p.suffix for p in Path('model_files').iterdir())==['','.png']
    assert with_files(admin,mixed,[cover,foot],[part,('foot.obj',MODEL)]).is_success
    assert admin.get(MODELS+'/4').json()['files'][0]['filename']=='cover.obj'
    assert admin.get(MODELS+'/5').json()['files'][0]['filename']=='foot.obj'
    assert with_files(admin,mixed,[cover],[part]).status_code==409

    generic=JOBS+str(finish(db,702,'Plate 1'))
    assert admin.post(generic,json=dict(lines=[dict(model_id=1,revision=1,qty=2)])).is_success
    ambiguous=JOBS+str(finish(db,703,'Крепление','Cover.3mf'))
    # Cover.3mf и cover.obj совпадают по имени, третье совпадение даёт название задания.
    info=admin.get(ambiguous).json()
    assert info['matches']==[1,2,4] and info['candidate'] is None,info
    assert admin.post(ambiguous,json=dict(lines=[],reason='Брак')).is_success
    assert db.execute("SELECT label FROM print_job_aliases").fetchall()==[('tray a 42',)]
    remembered=JOBS+str(finish(db,704,'Tray_A_42.3mf'))
    assert admin.get(remembered).json()['candidate']==3
    assert admin.post(url+'/archive',data=dict(archived=1,revision=new['revision'])).is_success
    assert admin.get(remembered).json()['candidate'] is None
    assert viewer.get(url+'/history').status_code==403
    assert admin.post(url+'/archive',data=dict(archived=0,revision=new['revision']+1)).is_success
    assert admin.get(remembered).json()['candidate']==3
    assert db.execute("SELECT id,permissions FROM users").fetchall()==original
    # У старой карточки мог быть version=1 по умолчанию даже без файлов.
    with db:
        old_id=db.execute("""INSERT INTO print_models(title,category,material,tags,notes,updated,made)
                             VALUES('Старая карточка','X','','','','now',4)""").lastrowid
    response=admin.post(MODELS,data=dict(title='Старая карточка',mid=old_id,revision=1),
                        files={'upload':('legacy.obj',MODEL)})
    assert response.json()==dict(id=old_id,version=1), response.text
    assert admin.get(MODELS+'/'+str(old_id)).json()['made']==4
    # Право редактирования разрешает приложить первый файл к уже принятому
    # изделию. Право создания новой карточки при этом не требуется.
    missing=JOBS+str(finish(db,800,'Clamp_42'))
    assert admin.post(missing,json=dict(lines=[dict(title='Зажим',qty=1)],remember=False)).is_success
    mid=db.execute("SELECT id FROM print_models WHERE title='Зажим'").fetchone()[0]
    again=JOBS+str(finish(db,801,'Clamp_42'))
    assert operator.get(again).json()['candidate'] is None
    existing=dict(model_id=mid,revision=2,qty=3,attach=True)
    assert with_files(operator,again,[existing],[('clamp.obj',MODEL)]).is_success
    info=admin.get(f'{MODELS}/{mid}').json()
    assert info['made']==4 and info['version']==1 and len(info['files'])==1
    assert not operator.get(f'{MODELS}/{mid}/1/download').is_success
    assert db.execute('SELECT 1 FROM audit_log WHERE entity_id=? AND details LIKE ?',
                      (mid,'Привязка задания%')).fetchone()
    assert stock()==before
    assert db.execute('PRAGMA integrity_check').fetchone()==('ok',)
    db.close()
    print('OK: drafts, aliases, concurrent receipts, same ID and QR, historic kit sizes, files, permissions, two stores')


if __name__=='__main__':
    sys.path.insert(0,str(ROOT))
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        cycle()
