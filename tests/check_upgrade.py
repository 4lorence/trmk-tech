"""Upgrade an isolated installation. TRMK_PREVIOUS_ROOT may point at an older code checkout."""
from collections import Counter
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
MODEL = b"v 0 0 0\nv 30 0 0\nv 0 30 0\nf 1 2 3\n"


def exercise(seed):
    from app import app
    import database
    from fastapi.testclient import TestClient
    from stock_config import UNIT, TECH

    # No lifespan, background workers, hardware or network.
    client = TestClient(app, follow_redirects=False)
    assert client.post('/login', data=dict(username='admin', password='upgrade-test')).status_code == 303
    if seed:
        from printer_history import init_history
        with closing(sqlite3.connect(database.DB_NAME)) as db, db:
            db.execute("""INSERT INTO users(username,password_hash,permissions)
                SELECT 'Оператор',password_hash,'["menu.registry"]' FROM users WHERE username='admin'""")
            db.execute("""INSERT INTO items(title,quantity,urgency,status,created_by,created_at)
                VALUES('Реестр','2 шт.','Средняя','active','Оператор','01.12.2026 10:00')""")
            db.execute("""INSERT INTO farm_printers(name,host,serial,enabled,camera_preview,access_cipher)
                VALUES('Тест','printer.invalid','DEMO',0,0,'test-only')""")
            db.execute("""INSERT INTO info_articles(title,content,author,created_at,updated_at)
                VALUES('Старая инструкция','Текст до обновления','Оператор','2026-01-03','2026-01-03')""")
            db.execute("""INSERT INTO tasks(title,created_by,assigned_to,user_note)
                VALUES('Сверка','admin','Оператор','Сохранить примечание')""")
            db.execute("""INSERT INTO document_rows(section,data)
                VALUES('vto_8','{"Название":"Не менять"}')""")
            init_history(db)
            db.execute("""INSERT INTO farm_print_history(printer_id,job_key,first_seen,last_seen,status)
                VALUES(1,'sample',1,2,'finished')""")
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='print_push_devices'").fetchone():
                # Сохраняем подписку, очередь и её счётчик попыток при обоих запусках.
                db.execute("""INSERT INTO print_push_devices(uid,session,endpoint,p256dh,auth,tested)
                    SELECT uid,token,'https://push.invalid/test','test-key','test-auth',123
                    FROM admin_sessions LIMIT 1""")
                db.execute("""INSERT INTO print_push_queue(job_id,device_id,due,attempts)
                    SELECT 1,id,1700000000,2 FROM print_push_devices""")
                assert db.execute("SELECT COUNT(*) FROM print_push_queue").fetchone() == (1,)
            for n, store in enumerate((UNIT, TECH), 1):
                db.executemany(f"""INSERT INTO {store.moves}(name,category,qty,operation,month_label,user_name)
                    VALUES('Кабель',?,?,?,'Киоск (планшет)','Оператор')""",
                    [(store.categories[0], n*100, 'in'), (store.categories[0], n, 'out')])
        assert client.post('/api/documents/avans/upload', files={'file': ('test.pdf',b'%PDF-1.4')}).is_success
        assert client.post('/api/models',data={'title':'Корпус'},files={'upload':('part.obj',MODEL)}).is_success
        assert client.post('/api/models/1/produce',data={'qty':8,'revision':1}).is_success
    else:
        assert client.get('/api/models/1/1/download').content == MODEL
        assert client.get('/api/models/1').json()['made'] == 8
        assert client.get('/api/documents/avans/files').json()[0]['original_name'] == 'test.pdf'

    for n, store in enumerate((UNIT, TECH), 1):
        url = store.path + '/inventory'
        draft = client.post(url, json=dict(op='start')).json()
        key = next(k for k, item in draft['items'].items() if item['name'] == 'Кабель')
        if seed:
            draft = client.post(url, json=dict(op='save', id=draft['id'], version=draft['version'],
                key=key, **dict(draft['items'][key],balance=10*n+.25))).json()
        assert draft['items'][key]['balance'] == 10*n+.25 and key in draft['checked']
        if not seed:
            assert draft['can_undo'] and draft['version'] == 2
            marked = client.post(url, json=dict(op='mark', id=draft['id'],
                version=draft['version'], key=key)).json()
            assert key not in marked['checked']
            undone = client.post(url, json=dict(op='undo', id=draft['id'],
                version=marked['version'])).json()
            assert undone['items'] == draft['items'] and undone['checked'] == draft['checked']


def snapshot(root):
    with closing(sqlite3.connect(root / 'procurement.db')) as db:
        assert db.execute('PRAGMA integrity_check').fetchall() == [('ok',)]
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        data = {t: Counter(db.execute(f'SELECT * FROM "{t}"')) for t in tables}
    files = {f.relative_to(root): f.read_bytes() for f in root.rglob('*') if f.is_file()
             and f.relative_to(root).parts[0] not in ('logs','backups')
             and not f.name.startswith('procurement.db')}
    return data, files


def run():
    previous = Path(os.environ.get('TRMK_PREVIOUS_ROOT',ROOT)).resolve()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / 'static').mkdir()
        env = dict(os.environ, MTO_ADMIN_PASSWORD='upgrade-test')
        env.pop('TRMK_BACKUP_DIR',None)
        env.pop('PYTHONPATH',None)

        def launch(source, command):
            assert (source / 'database.py').is_file()
            subprocess.run([sys.executable,'-B','-c',
                'import sys,runpy;sys.path.insert(0,sys.argv[1]);'+command,
                str(source), str(Path(__file__).resolve())],cwd=root,env=env,check=True)

        # Simulate different Git revisions, even for an unpacked source tree.
        launch(previous, "import maintenance;maintenance.VERSION='before';runpy.run_path(sys.argv[2])['exercise'](True)")
        # Несколько разных историй имени в базе до появления стабильного адресата.
        with closing(sqlite3.connect(root / 'procurement.db')) as db, db:
            legacy = not db.execute("SELECT 1 FROM sqlite_master WHERE name='purchase_owners'").fetchone()
            if legacy:
                uid = db.execute("SELECT id FROM users WHERE username='Оператор'").fetchone()[0]
                db.execute("INSERT INTO users(username) VALUES('Повтор')")
                for name in ('Прежнее', 'Повтор'):
                    db.execute("""INSERT INTO audit_log(entity_type,entity_id,action,details,created_at)
                        VALUES('user',?,'update',?,'02.12.2026 10:00')""",
                        (uid, name+' → Оператор · user · киоск 0, закупки 1, задачи 0'))
                for name in ('Прежнее', 'Повтор', 'Неизвестный'):
                    db.execute("""INSERT INTO items(title,quantity,urgency,status,created_by,created_at)
                        VALUES('Проверка','1','Средняя','active',?,'01.12.2026 10:00')""", (name,))
        original, files = snapshot(root)
        old_tables = len(original)
        before = {name: rows.copy() for name, rows in original.items()}
        assert original['admin_meta'].pop(('version', 'before')) == 1
        original['admin_meta'][('version', 'after')] = 1
        # Importing database initializes it once. Run the new code twice in clean processes.
        for _ in range(2):
            launch(ROOT, "import maintenance;maintenance.VERSION='after';import database")
            upgraded, actual = snapshot(root)
            for table, rows in original.items():
                assert upgraded[table] == rows, table
            assert files == actual
            original = upgraded
        if legacy:
            with closing(sqlite3.connect(root / 'procurement.db')) as db, db:
                mapped = db.execute("""SELECT i.created_by,o.uid FROM items i
                    LEFT JOIN purchase_owners o ON o.item_id=i.id ORDER BY i.id""").fetchall()
                assert mapped == [('Оператор',uid), ('Прежнее',uid), ('Повтор',None), ('Неизвестный',None)]
                db.execute("UPDATE items SET status='purchased'")
                notices = db.execute("SELECT target_uid FROM notification_events WHERE kind='purchase_status'").fetchall()
                assert notices == [(uid,), (uid,)]
                db.rollback()
        archive, = (root / "backups").glob("upgrade-*.zip")
        with ZipFile(archive) as source, tempfile.TemporaryDirectory() as restored:
            # Only the snapshot generated from this test's own disposable installation.
            source.extract('procurement.db', restored)
            assert snapshot(Path(restored))[0] == before
            for path, data in files.items():
                if path.parts[0] in ('static', 'model_files'):
                    assert source.read(path.as_posix()) == data
        launch(ROOT, "import maintenance;maintenance.VERSION='after';runpy.run_path(sys.argv[2])['exercise'](False)")
        print(f'OK: upgrade and restart, {old_tables} → {len(original)} tables, {len(files)} files, both drafts resumed')


if __name__ == '__main__':
    run()
