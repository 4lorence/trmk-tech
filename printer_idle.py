"""Непрерывный подтверждённый простой. Данные не участвуют в учёте партий или в отчётах."""
from datetime import datetime
from math import ceil
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from printer_history import job_key

FIRST = 300
FRESH = 90
INTERVALS = (5, 10, 15, 30, 60)
MUTES = (0, 60, 240, 480, 1440)


def init_idle(db):
    # Отсутствие настроек у старой подписки означает прежний режим «только завершение».
    db.execute("""CREATE TABLE IF NOT EXISTS farm_idle_state (
        printer_id INTEGER PRIMARY KEY, since INTEGER NOT NULL, seen REAL NOT NULL, job TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS farm_alert_settings (
        device_id INTEGER PRIMARY KEY, finished INTEGER NOT NULL DEFAULT 1,
        idle INTEGER NOT NULL DEFAULT 0, minutes INTEGER NOT NULL DEFAULT 5,
        grouped INTEGER NOT NULL DEFAULT 1, quiet_start INTEGER, quiet_end INTEGER,
        zone TEXT NOT NULL DEFAULT 'UTC', snooze_until INTEGER NOT NULL DEFAULT 0,
        revision INTEGER NOT NULL DEFAULT 0)""")
    db.execute("""CREATE TABLE IF NOT EXISTS farm_alert_printers (
        device_id INTEGER NOT NULL, printer_id INTEGER NOT NULL,
        muted_until INTEGER NOT NULL DEFAULT 0, sent INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY(device_id,printer_id))""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS farm_alert_unsubscribe AFTER DELETE ON print_push_devices
        BEGIN DELETE FROM farm_alert_settings WHERE device_id=OLD.id;
              DELETE FROM farm_alert_printers WHERE device_id=OLD.id; END""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS farm_alert_remove AFTER DELETE ON farm_printers
        BEGIN DELETE FROM farm_idle_state WHERE printer_id=OLD.id;
              DELETE FROM farm_alert_printers WHERE printer_id=OLD.id; END""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS farm_idle_reset
        AFTER UPDATE OF host,serial,enabled,access_cipher ON farm_printers
        WHEN NEW.enabled=0 OR NEW.serial<>OLD.serial OR NEW.host<>OLD.host OR NEW.access_cipher<>OLD.access_cipher
        BEGIN DELETE FROM farm_idle_state WHERE printer_id=NEW.id; END""")


def free(state, now):
    stamp = state.get('last_seen') or 0
    return (state.get('status') == 'connected' and state.get('gcode_state') in ('IDLE', 'FINISH')
            and stamp >= state.get('connected_at', 0) and 0 <= now - stamp <= FRESH
            and str(state.get('print_error') or '').strip() in ('', '0', '0.0'))


def new_job(state, previous):
    # FINISH → IDLE остаётся одним простоем. При смене задания его отсчёт начинается заново.
    key = job_key(state)
    return state.get('gcode_state') == 'FINISH' and key and previous and key != previous


def observe_idle(db, states, now):
    """Вызов только из выбранного писателя, внутри транзакции телеметрии."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='farm_idle_state'").fetchone():
        return  # Автономный сбор статистики без базы приложения.
    old = {pid: (start, seen, key) for pid, start, seen, key in
           db.execute('SELECT printer_id,since,seen,job FROM farm_idle_state')}
    for pid, state in states.items():
        start, seen, key = old.get(pid, (0, 0, ''))
        if not free(state, now):
            # В течение короткого перезапуска ждём первого актуального отчёта.
            # Без него ни время, ни уведомления клиентам не показываем.
            pending = state.get('status') in (None, 'connecting', 'waiting') or (
                state.get('status') == 'connected' and not state.get('gcode_state'))
            if pid in old and (not pending or now - seen > FRESH):
                db.execute('DELETE FROM farm_idle_state WHERE printer_id=?', (pid,))
            continue
        stamp = state['last_seen']
        if (pid not in old or not 0 <= stamp - seen <= FRESH or new_job(state, key)
                or state.get('_busy_at', 0) > seen):
            start, key = ceil(stamp), ''
        elif stamp == seen:
            continue
        db.execute("""INSERT INTO farm_idle_state(printer_id,since,seen,job) VALUES(?,?,?,?)
                      ON CONFLICT(printer_id) DO UPDATE SET
                      since=excluded.since,seen=excluded.seen,job=excluded.job""",
                   (pid, start, stamp, job_key(state) or key))


def minutes_idle(state, row, now):
    """Повторная сверка с живым соединением обязательна и для API, и перед отправкой."""
    if (row['since'] is None or not free(state, now) or new_job(state, row['job'])
            or state.get('_busy_at', 0) > row['seen']
            or not 0 <= now - row['seen'] <= FRESH or now < row['since']):
        return None
    return int(now - row['since']) // 60


def quiet(settings, now):
    start, end = settings['quiet_start'], settings['quiet_end']
    if start is None:
        return False
    try:
        local = datetime.fromtimestamp(now, ZoneInfo(settings['zone']))
    except (ZoneInfoNotFoundError, ValueError):
        return True
    minute = local.hour * 60 + local.minute
    return start <= minute < end if start < end else minute >= start or minute < end


def due_printers(db, device, now, snapshot):
    """Сводка отправляется не чаще выбранного интервала, даже при разных временах остановки."""
    did = device['device_id']
    if not device['idle'] or device['snooze_until'] > now or quiet(device, now):
        return []
    printers = []
    for row in db.execute("""SELECT p.id,p.name,i.since,i.seen,i.job,COALESCE(a.sent,0) AS sent
            FROM farm_idle_state i JOIN farm_printers p ON p.id=i.printer_id
            LEFT JOIN farm_alert_printers a ON a.printer_id=p.id AND a.device_id=?
            WHERE p.enabled=1 AND p.access_cipher<>'' AND i.since<=? AND i.seen>=?
            AND COALESCE(a.muted_until,0)<=? ORDER BY i.since,p.id""", (did, now-FIRST, now-FRESH, now)):
        age = minutes_idle(snapshot(row['id']), row, now)
        if age is None:
            continue
        if row['sent'] >= row['since'] and row['sent'] + device['minutes']*60 > now:
            if device['grouped']:
                return []
            continue
        printers.append(dict(id=row['id'], name=row['name'], minutes=age))
        if not device['grouped']:
            break
    return printers
