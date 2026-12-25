"""Локальный замер на искусственных данных. Запуск из корня: python tests/bench_pi.py"""
import logging
import os
from pathlib import Path
import sqlite3
import statistics
import sys
import tempfile
import time


def measure():
    from config import DB_NAME
    if Path(DB_NAME).resolve().parent != Path.cwd() or Path(DB_NAME).exists():
        raise RuntimeError("Замер требует новой временной базы")
    from app import app
    from fastapi.testclient import TestClient
    from security import pwd_context
    from stock_config import UNIT, TECH

    logging.disable(logging.INFO)
    if Path('/proc/self/status').exists():
        print('RSS после запуска, КиБ:', Path('/proc/self/status').read_text().split('VmRSS:')[1].split()[0])
    password = pwd_context.hash('test-only')
    db = sqlite3.connect(DB_NAME)
    with db:
        db.execute("UPDATE users SET password_hash=? WHERE role='admin'", (password,))
        db.execute("""INSERT INTO users(username,password_hash,permissions)
                      VALUES ('Desk',?,'["kiosk"]')""", (password,))
        db.executemany("INSERT INTO items(title,quantity,urgency,status,created_by,created_at) VALUES(?, '2', 'Средняя', 'active', 'Анна', '20.12.2026 10:00')",
                       ((f'Заявка {i}',) for i in range(1000)))
        for store in (TECH, UNIT):
            db.executemany(f"INSERT INTO {store.moves}(name,category,qty,invoice) VALUES(?,?,?,?)",
                           ((f'Кабель № {i%1000}',store.categories[i%2],1,f'Накладная № {i}') for i in range(20000)))
    db.close()
    admin, kiosk = TestClient(app), TestClient(app)
    for client, name in [(admin,'admin'),(kiosk,'Desk')]:
        assert client.post('/login',data=dict(username=name,password='test-only'),follow_redirects=False).status_code==303

    def bench(label,client,url,headers=None):
        times = []
        for _ in range(8):
            start = time.perf_counter()
            response = client.get(url,headers=headers)
            times.append((time.perf_counter()-start)*1000)
            assert response.status_code in (200,304), response.status_code
        print(f'{label}: {statistics.median(times[1:]):.1f} мс, {len(response.content)} байт')
        return response

    print('1000 наименований, 20 000 движений в каждом складе. Медиана 7 запросов после прогрева.')
    url='/api/items'
    response=bench('Закупки, 1000 заявок',admin,url)
    bench('Закупки, без изменений',admin,url,{'If-None-Match':response.headers.get('etag','"initial"')})
    url='/api/kiosk/items'
    response=bench('Киоск, полный список',kiosk,url)
    bench('Киоск, без изменений',kiosk,url,{'If-None-Match':response.headers.get('etag','"initial"')})
    for store in (TECH, UNIT):
        bench(store.title,admin,store.path+'?size=20')
        bench('Поиск по накладной',admin,store.path+'?q=19999')
        bench('История',admin,store.path+'?tab=moves')


if __name__=='__main__':
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        measure()
