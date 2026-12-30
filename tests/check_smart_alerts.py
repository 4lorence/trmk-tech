"""Подписки и настоящие обработчики API с временной БД. Никаких внешних отправок."""
import os
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from check_print_receiving import API, ROOT, finish, login, prepare, subscription

PUSH = API + '/push'
ALERTS = PUSH + '/alerts'


def run():
    from database import init_db
    from print_push import deliver as push_payload, dispatch, dispatch_idle
    from printer_idle import observe_idle

    db = prepare()
    with db:
        db.execute("UPDATE farm_printers SET access_cipher='stub',enabled=1")
    admin, other, operator = login('admin'), login('admin'), login('Оператор')
    assert admin.get(ALERTS).status_code == 409
    for client in (login('Зритель'), login('Desk'), login('Склад'), login()):
        assert client.get(ALERTS).status_code in (401, 403)
        assert client.post(ALERTS+'/snooze', json={'device':1,'pause':True}).status_code in (401, 403)
    for client, suffix in ((admin, 'a'), (other, 'b')):
        assert client.post(PUSH, json=subscription(suffix)).is_success
    assert not db.execute("SELECT * FROM farm_alert_settings").fetchall()
    initial = admin.get(ALERTS).json()
    assert initial['finished'] and not initial['idle'] and initial['grouped'] and initial['minutes'] == 5
    assert len(initial['printers']) == 8 and 'stub' not in str(initial)
    did = initial['device']
    opts = dict(device=did, revision=0, idle=True, minutes=5, grouped=True, finished=False)
    assert other.put(ALERTS, json=opts).status_code == 409
    assert admin.put(ALERTS, json=opts, headers={'Origin':'https://example.invalid'}).status_code == 403
    for change in (dict(minutes=1), dict(minutes=True), dict(zone='../bad'),
                   dict(zone='Bad/Zone'), dict(quiet_start=1), dict(quiet_start=5,quiet_end=5),
                   dict(mutes=[dict(printer_id=2,minutes=1)]), dict(idle=False), dict(finished=1),
                   dict(mutes=[dict(printer_id=99,minutes=60)])):
        assert admin.put(ALERTS, json=dict(opts, **change)).status_code == 422, change
    assert admin.get(ALERTS).json()['revision'] == 0

    def save(**fields):
        opts.update(fields)
        res = admin.put(ALERTS, json=opts)
        assert res.is_success, res.text
        opts['revision'] = res.json()['revision']
        opts.pop('mutes', None)

    start = int(time.time()) - 600
    states = {}
    def sample(t):
        now = start+t
        for pid in range(1,9):
            states[pid] = dict(status='connected', gcode_state='IDLE' if t else 'FINISH',
                               last_seen=now, task_id='21')
        with db:
            observe_idle(db, states, now)

    def send(t):
        with patch('print_push.time') as clock:
            clock.time.return_value = start+t
            with ThreadPoolExecutor(max_workers=2) as pool:
                list(pool.map(lambda _: dispatch_idle(), range(2)))

    with patch('printer_service.snapshot', side_effect=lambda pid: dict(states[pid])), \
            patch('print_push.deliver', return_value=201) as deliver:
        for t in range(0,301,60):
            sample(t)
        send(300)
        deliver.assert_not_called()
        save(mutes=[dict(printer_id=8,minutes=60)])
        assert admin.put(ALERTS, json=dict(opts, revision=0)).status_code == 409
        init_db()
        assert admin.get(ALERTS).json()['idle'] and not other.get(ALERTS).json()['idle']
        # Только второе устройство по-прежнему получает завершения.
        finish(db, 3)
        dispatch()
        assert deliver.call_count == 1 and deliver.call_args.args[0]['endpoint'].endswith('/b')
        deliver.reset_mock()
        send(299)
        deliver.assert_not_called()
        send(300)
        assert deliver.call_count == 1
        notice = deliver.call_args.kwargs['reminder']
        assert notice['device'] == did and notice['total'] == 7
        with patch('requests.post') as post:
            post.return_value.status_code = 201
            assert push_payload(deliver.call_args.args[0], reminder=notice) == 201
            assert int(post.call_args.kwargs['headers']['ttl']) == 60
        assert all(p['minutes']==5 and p['id']!=8 for p in notice['idle'])
        init_db()
        for t in range(360,601,60):
            sample(t)
        send(599)
        assert deliver.call_count == 1
        states[2]['gcode_state'] = 'RUNNING'
        states[3]['status'] = 'offline'
        states[4]['last_seen'] -= 100
        assert admin.get('/api/printers/status').json()['1']['idle_minutes'] == 10
        assert 'idle_minutes' not in admin.get('/api/printers/status').json()['2']
        send(600)
        assert deliver.call_count == 2 and deliver.call_args.kwargs['reminder']['total'] == 4
        pause = dict(device=did, pause=True)
        assert other.post(ALERTS+'/snooze', json=pause).status_code == 409
        paused = admin.post(ALERTS+'/snooze', json=pause).json()
        assert 1799 <= paused['snooze_until']-paused['now'] <= 1800
        for t in range(660,901,60):
            sample(t)
        send(900)
        assert deliver.call_count == 2
        opts['revision'] = admin.post(ALERTS+'/snooze', json=dict(pause,pause=False)).json()['revision']
        save(grouped=False, minutes=10, mutes=[dict(printer_id=8, minutes=0)])
        deliver.reset_mock()
        send(900)
        assert sorted(c.kwargs['reminder']['idle'][0]['id'] for c in deliver.call_args_list) == [2,3,4,8]
        for t in range(960,1201,60):
            sample(t)
        send(1200)
        assert deliver.call_count == 8
        save(grouped=True)
        assert admin.put('/api/notifications/preferences', json=dict(disabled=['print_finished'])).is_success
        for t in range(1260,1801,60):
            sample(t)
        send(1800)
        assert deliver.call_count == 8
        assert admin.put('/api/notifications/preferences', json=dict(disabled=[])).is_success
        assert operator.post(PUSH, json=subscription('op')).is_success
        oid = operator.get(ALERTS).json()['device']
        assert operator.put(ALERTS, json=dict(opts,device=oid,revision=0)).is_success
        with db:
            db.execute("UPDATE users SET permissions='[]' WHERE username='Оператор'")
        deliver.return_value = 410
        send(1800)
        assert deliver.call_count == 9
        for table in ('farm_alert_settings','farm_alert_printers'):
            assert db.execute('SELECT count(*) FROM '+table).fetchone() == (0,)
        assert other.get(PUSH).json()['active']
        assert db.execute("SELECT made,issued FROM print_models WHERE id=1").fetchone() == (10,0)
    print('OK: devices, old settings, concurrent reminders, permissions, snooze, grouping, restart, cleanup')


if __name__ == '__main__':
    sys.path.insert(0,str(ROOT))
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        run()
