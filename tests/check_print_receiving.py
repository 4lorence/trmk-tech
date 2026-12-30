"""Изолированная БД. Настоящие Web Push ключи теста, сетевой транспорт заменён."""
import base64
import json
import os
import sqlite3
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from check_scan import ROOT, seed, login

API = "/api/print-stock"
SECTION = "/uchet/tech-warehouse?category=3d"


def prepare():
    from database import DB_NAME
    seed()
    db = sqlite3.connect(DB_NAME)
    with db:
        db.execute("""INSERT INTO print_models(title,category,material,tags,notes,updated)
                      VALUES('Крышка','Корпус','ASA','','','29.12.2026')""")
        db.execute("INSERT INTO print_files VALUES(2,1,'Cover.3mf','lid',100,'3MF','Анна','now','20 мм',0,'')")
        db.execute("INSERT INTO print_sheet_state VALUES('lid',1,'Верх белый',0)")
        db.execute("""INSERT INTO print_plates(model_id,version,filename,token,size,author,created,preview)
                      VALUES(2,1,'Cover-v2.3mf','other',120,'Анна','today',0)""")
        db.executemany("INSERT INTO farm_printers(name,host,serial,enabled) VALUES(?,?,?,0)",
                       [('H2S № '+str(i),'device'+str(i)+'.invalid','SN'+str(i)) for i in range(1,9)])
        for name, rights in [('Зритель',['menu.models','menu.tech_warehouse','menu.printers']),
                             ('Склад',['menu.tech_warehouse']),
                             ('Оператор',['menu.models','models.edit','menu.tech_warehouse','menu.printers'])]:
            db.execute("""INSERT INTO users(username,password_hash,permissions)
                       SELECT ?,password_hash,? FROM users WHERE username='admin'""", (name,json.dumps(rights)))
    return db


def finish(db, task, title='Крепление', file='plate_1.gcode', phase='FINISH', printer=1):
    from printer_history import observe
    now=time.time()
    state=dict(status="connected",task_id=str(task),subtask_name=title,gcode_file=file)
    with db:
        for i,stage in enumerate(('RUNNING',phase,phase)):
            observe(db,printer,dict(state,gcode_state=stage,last_seen=now-2+i,mc_percent=100 if i else 15))
    return db.execute("SELECT MAX(id) FROM farm_print_history").fetchone()[0]


def subscription(suffix='sample'):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    def encode(raw):
        return base64.urlsafe_b64encode(raw).decode().rstrip('=')
    public = ec.generate_private_key(ec.SECP256R1()).public_key()
    return dict(endpoint='https://fcm.googleapis.com/fcm/send/'+suffix,
                p256dh=encode(public.public_bytes(serialization.Encoding.X962,serialization.PublicFormat.UncompressedPoint)),
                auth=encode(os.urandom(16)))


def check_proxy(job, db):
    # Прокси завершает HTTPS и передаёт серверу внутренний адрес.
    client = login('admin', base='http://backend.test:8000')
    headers = {'Origin': 'https://trmk.tech', 'Sec-Fetch-Site': 'same-origin'}
    device = subscription('proxy')
    url = API+'/push'
    for origin in ('null', '', 'https://other.test', 'https://trmk.tech.other.test',
                   'http://trmk.tech', 'https://trmk.tech:8443', 'https://trmk.tech/path',
                   'https://user@trmk.tech', 'https://trmk.tech:invalid', 'https://['):
        wrong = {**headers, 'Origin': origin, 'X-Forwarded-Host': 'other.test'}
        assert client.post(url, json=device, headers=wrong).status_code == 403, origin
    for site in ('cross-site', 'same-site'):
        assert client.post(url, json=device, headers={**headers, 'Sec-Fetch-Site': site}).status_code == 403
    assert client.post(url, content='{}', headers={**headers, 'Content-Type': 'text/plain'}).status_code == 403
    assert not client.get(url).json()['active']
    assert client.post(url, json=device, headers=headers).json()['activated']
    normalized = {**headers, 'Origin': 'https://TRMK.TECH:443'}
    assert not client.post(url, json=device, headers=normalized).json()['activated']
    with patch('routers.print_stock.deliver', return_value=201) as send:
        assert client.post(url+'/test', json={}, headers=headers).is_success
        assert send.call_count == 1
    other = {**headers, 'Origin': 'https://other.test'}
    assert client.request('DELETE', url, json={}, headers=other).status_code == 403
    assert client.get(url).json()['active']
    assert client.request('DELETE', url, json={}, headers=headers).is_success
    assert not client.get(url).json()['active']
    assert client.post(job, json={'lines': [], 'reason': 'Брак'}, headers=other).status_code == 403
    assert not db.execute("SELECT 1 FROM print_receipts WHERE processed_at IS NOT NULL").fetchone()


def run():
    from database import init_db
    from print_push import dispatch, valid_endpoint
    import requests

    db=prepare()
    admin=login('admin')
    operator=login('Оператор')
    reader=login('Зритель')
    desk=login('Desk')
    stock=login('Склад')
    guest=login()
    one=finish(db,1)
    failure=finish(db,2,phase='FAILED')
    job=API+'/jobs/'+str(one)
    check_proxy(job, db)
    href=SECTION+'&job='+str(one)
    assert 'value="3d"' in admin.get('/uchet/tech-warehouse').text
    assert 'id="printPush"' not in admin.get(SECTION).text
    assert 'id="printPush"' in operator.get('/printers').text
    assert 'id="printPush"' not in reader.get('/printers').text
    assert 'value="3d"' not in admin.get('/uchet/warehouse').text
    assert 'value="3d"' not in stock.get('/uchet/tech-warehouse').text
    assert stock.get(SECTION).status_code==403
    assert reader.get(API).json()['pending']==[]
    assert reader.get(SECTION).is_success
    assert reader.get(job).status_code==403 and reader.get(API+'/history').status_code==403
    assert reader.post(job,json={'lines':[]}).status_code==403
    assert desk.get(API).status_code==403 and guest.get(API).status_code==401
    assert admin.get(API+'/jobs/'+str(failure)).status_code==404
    assert len(admin.get(API).json()['pending'])==1
    assert admin.get(job).json()['candidate']==1
    assert reader.get('/api/notifications').json()['items'][1]['href']=='/printers#printer-1'
    assert operator.get('/api/notifications').json()['items'][1]['href']==href
    target=guest.get(href).headers['location']
    assert target=='/login?print_job='+str(one) and target in guest.get(target).text
    retry=guest.post(target,data=dict(username='admin',password='wrong')).headers['location']
    assert 'print_job=' in retry
    assert guest.post(retry,data=dict(username='admin',password='test-only')).headers['location']==href
    assert not guest.get('/login?print_job=//invalid').headers['location'].startswith('//')
    assert db.execute('SELECT made FROM print_models ORDER BY id').fetchall()==[(10,),(0,)]
    saved=db.execute("SELECT token FROM kiosk_catalog_version").fetchone()
    key=admin.get(API+'/push').json()['key']
    assert key and len(key)==87
    assert reader.get(API+'/push').status_code==403
    device=subscription()
    assert not valid_endpoint('https://localhost/notify') and not valid_endpoint('https://fcm.googleapis.com.invalid/foo')
    assert valid_endpoint('https://wns2-test.notify.windows.com/w/?token=ABC')
    assert admin.post(API+'/push',json=dict(device,endpoint='https://example.org/a')).status_code==422
    assert admin.post(API+'/push',json=dict(device,auth='nope')).status_code==422
    assert admin.post(API+'/push',json=device,headers={'Sec-Fetch-Site':'cross-site'}).status_code==403
    with ThreadPoolExecutor(2) as pool:
        saves=list(pool.map(lambda _: admin.post(API+'/push',json=device).json(), range(2)))
    assert all(r['active'] for r in saves) and sum(r['activated'] for r in saves)==1
    assert admin.get(API+'/push').json()['active']
    assert not operator.get(API+'/push').json()['active']
    with patch('requests.post') as send:
        send.return_value.status_code=201
        send.return_value.text=''
        assert reader.post(API+'/push/test',json={}).status_code==403
        assert operator.post(API+'/push/test',json={}).status_code==409
        assert admin.post(API+'/push/test',json={}).is_success
        assert admin.post(API+'/push/test',json={}).status_code==429
        assert send.call_count==1 and send.call_args.args[0]==device['endpoint']
    assert len(admin.get(API).json()['pending'])==1
    second=finish(db,3,'Plate 1','cover-v2.gcode',printer=2)
    finish(db,4,phase='FAILED')
    assert admin.get(API+'/jobs/'+str(second)).json()['candidate']==2
    assert not admin.post(API+'/push',json=device).json()['activated']
    assert admin.post(API+'/push/test',json={}).status_code==429
    assert db.execute("SELECT job_id FROM print_push_queue").fetchall()==[(second,)]
    init_db()
    assert admin.get(API+'/push').json()['active']
    assert admin.get(API+'/push').json()['key']==key
    with patch('requests.post') as send:
        send.return_value.status_code=201
        send.return_value.text=''
        dispatch();dispatch()
        assert send.call_count==1, send.call_count
        call=send.call_args
        assert call.args[0]==device['endpoint'] and not call.kwargs['allow_redirects']
        h={k.lower():v for k,v in call.kwargs['headers'].items()}
        assert h['content-encoding']=='aes128gcm' and 'authorization' in h
        assert b'"printer"' not in call.kwargs['data']
    assert db.execute('SELECT count(*) FROM print_push_queue').fetchone()==(0,)
    assert db.execute("SELECT token FROM kiosk_catalog_version").fetchone()==saved
    generic=finish(db,5,'Plate 1',printer=3)
    assert admin.get(API+'/jobs/'+str(generic)).json()['candidate'] is None
    sheet=finish(db,6,'Верх белый',printer=4)
    assert admin.get(API+'/jobs/'+str(sheet)).json()['candidate']==2
    ambiguous=finish(db,7,'Крепление','Cover.3mf',printer=5)
    assert admin.get(API+'/jobs/'+str(ambiguous)).json()['candidate'] is None
    def line(mid,qty,rev=1):
        return dict(model_id=mid,qty=qty,revision=rev)
    for qty in (0,-1,1.1,True,'3',1000001):
        assert admin.post(job,json=dict(lines=[line(1,qty)])).status_code==422
    assert admin.post(job,json=dict(lines=[line(1,2),line(1,3)])).status_code==422
    assert admin.post(job,json=dict(lines=[],reason='')).status_code==422
    assert admin.post(job,json=dict(lines=[line(1,1)],reason='Брак')).status_code==422
    assert admin.post(job,json=dict(lines=[line(1,3),line(2,5,2)])).status_code==409
    assert db.execute('SELECT count(*) FROM print_batches').fetchone()==(0,)
    assert db.execute("SELECT token FROM kiosk_catalog_version").fetchone()==saved
    with ThreadPoolExecutor(2) as pool:
        proxy={'Origin':'https://trmk.tech','Host':'backend.test:8000','Sec-Fetch-Site':'same-origin'}
        result=list(pool.map(lambda client: client.post(job,json=dict(lines=[line(1,3),line(2,5)]),
                                                       headers=proxy),[admin,operator]))
    assert sorted(r.status_code for r in result)==[200,409], [r.text for r in result]
    assert db.execute('SELECT made FROM print_models ORDER BY id').fetchall()==[(13,),(5,)]
    assert db.execute("SELECT token FROM kiosk_catalog_version").fetchone()!=saved
    assert db.execute('SELECT count(*) FROM print_batches').fetchone()==(2,)
    assert admin.get(job).json()['lines']==[dict(title='Крепление',qty=3),dict(title='Крышка',qty=5)]
    assert db.execute("SELECT count(*) FROM audit_log WHERE entity_type='model' AND details LIKE 'Печать №%'").fetchone()==(2,)
    assert not db.execute("SELECT 1 FROM tech_warehouse_moves WHERE name='Крепление'").fetchone()
    assert not db.execute("SELECT 1 FROM unit_moves WHERE name='Крепление'").fetchone()
    assert admin.post(API+'/jobs/'+str(second),json=dict(lines=[],reason='Брак')).is_success
    assert admin.post(API+'/jobs/'+str(second),json=dict(lines=[line(1,1,2)])).status_code==409
    assert admin.post('/api/models/2/produce',data=dict(qty=2,revision=2)).is_success
    assert len(admin.get(API+'/history').json()['items'])==4
    catalog=desk.get('/api/kiosk/items').json()
    assert next(m for m in catalog if m.get('model_id')==1)['balance']==3
    assert desk.post('/api/kiosk/basket',json=dict(user_name='Анна',items=[
        dict(name='Крепление',model_id=1,category='3D-печать',unit='компл.',qty=2,set_size=4)])).is_success
    model=next(m for m in admin.get(API).json()['models'] if m['id']==1)
    assert (model['made'],model['issued'])==(13,8)
    with patch('print_push.deliver',return_value=503) as send:
        dispatch()
        assert send.call_count==3
        assert db.execute("SELECT min(attempts),max(attempts) FROM print_push_queue").fetchone()==(1,1)
    with db:
        db.execute("UPDATE print_push_queue SET due=0")
    with patch('print_push.deliver',return_value=410) as send:
        dispatch()
        assert send.call_count==1 and not admin.get(API+'/push').json()['active']
    assert admin.post(API+'/push',json=device).is_success
    finish(db,8,printer=6)
    assert admin.put('/api/notifications/preferences',json=dict(disabled=['print_finished'])).is_success
    with patch('print_push.deliver') as send:
        dispatch()
        send.assert_not_called()
    assert operator.post(API+'/push',json=subscription('other')).is_success
    finish(db,9,printer=7)
    with db:
        db.execute("UPDATE users SET permissions='[]' WHERE username='Оператор'")
    with patch('print_push.deliver') as send:
        dispatch()
        send.assert_not_called()
    finish(db,10,printer=8)
    admin.get('/logout')
    assert db.execute("SELECT COUNT(*) FROM print_push_devices").fetchone()==(0,)
    assert db.execute("SELECT COUNT(*) FROM print_push_queue").fetchone()==(0,)
    admin=login('admin')
    local=finish(db,0,'Крышка',printer=8)
    assert db.execute("SELECT count(*) FROM print_receipts WHERE job_id=?",(local,)).fetchone()==(1,)
    with db:
        db.execute("UPDATE print_models SET as_set=1,set_size=1 WHERE id=2")
    assert admin.post(API+'/jobs/'+str(local),json=dict(lines=[line(2,7,3)])).status_code==422
    assert admin.post('/api/models/2/produce',data=dict(qty=2,revision=3)).is_success
    assert any(row['unit']=='компл.' for row in admin.get(API+'/history').json()['items'])

    # Промежуточная печать закрывается один раз, без тиража и изменений каталога.
    part=API+'/jobs/'+str(local)
    reason='Часть изделия'
    before=db.execute("SELECT id,made,issued,revision FROM print_models ORDER BY id").fetchall()
    assert reader.post(part,json=dict(lines=[],reason=reason)).status_code==403
    assert admin.post(part,json=dict(lines=[],reason='Неизвестная причина')).status_code==422
    assert admin.post(part,json=dict(lines=[line(1,1)],reason=reason)).status_code==422
    assert admin.post(part,json=dict(lines=[],reason=reason)).is_success
    assert admin.post(part,json=dict(lines=[],reason=reason)).status_code==409
    assert all(r['job_id']!=local for r in admin.get(API).json()['pending'])
    assert not db.execute("SELECT 1 FROM print_batches WHERE job_id=?",(local,)).fetchone()
    assert db.execute("SELECT id,made,issued,revision FROM print_models ORDER BY id").fetchall()==before
    assert db.execute("""SELECT user_name FROM audit_log WHERE entity_type='printer' AND entity_id=?
                         AND details LIKE '%Без прихода · Часть изделия'""",(local,)).fetchall()==[('admin',)]
    db.close()
    print('OK: job, permissions, login return, VAPID, retries, sets, rejection, concurrent receipt, catalogue & kiosk')


if __name__=='__main__':
    sys.path.insert(0,str(ROOT))
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        run()
