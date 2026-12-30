"""Read-only printer reports, without database initialization or printer connections."""
from datetime import datetime
import sqlite3
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo

from printer_history import init_history, job_report, report_period, usage_report


class Reports(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.execute('CREATE TABLE farm_printers(id INTEGER PRIMARY KEY, name TEXT)')
        self.db.execute("INSERT INTO farm_printers VALUES(1,'P1')")
        self.db.execute("CREATE TABLE farm_printer_usage(printer_id, hour, state, seconds)")
        init_history(self.db)
        self.zone = ZoneInfo('Europe/Moscow')
        zone_patch = patch('config.REPORT_TZ', self.zone)
        zone_patch.start()
        self.addCleanup(zone_patch.stop)
        self.now = int(datetime(2026, 12, 26, 10, 30, tzinfo=self.zone).timestamp())

    def job(self, key, label, ago, done=False):
        seen = self.now - ago
        self.db.execute("""INSERT INTO farm_print_history
            (printer_id,job_key,task_name,first_seen,last_seen,status,ended_at)
            VALUES(1,?,?,?,?,?,?)""",
            (key, label, seen-10, seen, 'finished' if done else 'running', seen if done else None))

    def test_missed_finish_does_not_change_source(self):
        self.job('1:1', 'ЖЁЛТЫЙ КОРПУС', 50)
        self.job('2:1', 'Основание', 30, True)
        result = job_report(self.db, 1, 0, self.now)
        self.assertEqual(result['summary'], {'finished': 1, 'unknown': 1})
        self.assertEqual(result['metrics']['avg_seconds'], 10)
        filtered = job_report(self.db, 1, 0, self.now, q='желтый корпус', status='unknown')
        self.assertEqual(filtered['total'], 1)
        self.assertIsNone(filtered['items'][0]['ended_at'])
        self.assertEqual(self.db.execute("SELECT status FROM farm_print_history WHERE id=1").fetchone()[0], 'running')

    def test_recent_job_stale_or_replaced(self):
        self.job('4:1', 'Деталь', 15)
        self.assertEqual(job_report(self.db, 1, 1, self.now)['summary'], {'running': 1})
        self.assertEqual(job_report(self.db, 1, 1, self.now + 80)['summary'], {'unknown': 1})
        fresh = dict(status='connected', last_seen=self.now, gcode_state='RUNNING', task_id='5', subtask_id='1')
        with patch('printer_service.snapshot', return_value=fresh):
            self.assertEqual(job_report(self.db, 1, 1, self.now)['summary'], {'unknown': 1})

    def test_named_lan_print_without_cloud_ids(self):
        from printer_history import observe
        state = dict(status="connected", task_id="0", subtask_id="-1", gcode_file="case.gcode")

        def report(delta, phase, **fields):
            sample = dict(state, gcode_state=phase, last_seen=self.now+delta, **fields)
            observe(self.db, 1, sample)
            return sample

        report(-15, "FINISH")  # No previously observed print
        report(-10, "RUNNING", gcode_file="")
        report(-5, "PREPARE")
        fresh = report(0, "RUNNING")
        with patch("printer_service.snapshot", return_value=fresh):
            self.assertEqual(job_report(self.db, 1, 1, self.now)['summary'], {'running': 1})
        report(3, "FINISH")
        report(4, "FINISH")
        report(2, "RUNNING")  # stale
        report(10, "RUNNING")  # reprint with the same filename
        report(15, "FINISH")
        report(20, "RUNNING")
        report(25, "FINISH", gcode_file="other.gcode")
        report(200, "FINISH")  # long gap with no evidence of the job
        self.assertEqual(job_report(self.db, 1, 1, self.now+200)['summary'], {'finished': 2, 'unknown': 1})

    def test_hourly_summary_and_chart(self):
        first = self.now - 1800 - 23*3600
        self.db.executemany("INSERT INTO farm_printer_usage VALUES(?,?,?,?)", [
            (1,first-3600,'printing',10), (1,first,'printing',23), (1,first+3600,'idle',33),
            (1,first+23*3600,'printing',28), (2,first,'printing',7)])
        data = usage_report(self.db, 1, 1, self.now)
        self.assertEqual(data['start'], first)
        self.assertEqual(data['zone'], 'Europe/Moscow')
        self.assertEqual(len(data['activity']), 24)
        self.assertEqual([r['seconds'] for r in data['activity'][:3]], [23, 0, None])
        self.assertEqual(sum(r['seconds'] or 0 for r in data['activity']), 51)
        self.assertEqual(sum(r['seconds'] for r in data['items'] if r['state']=='printing'), 51)
        self.assertEqual(job_report(self.db, 1, 1, self.now, summary_only=True)['start'], first)

    def test_calendar_boundaries(self):
        for days in (7, 30, 365):
            start, _ = report_period(days, self.now)
            self.assertEqual(datetime.fromtimestamp(start, self.zone).hour, 0)
            rows = usage_report(self.db, days, 0, self.now)['activity']
            self.assertEqual(len(rows), days)
            self.assertEqual(rows[-1]['hours'], 11)


class WriterTests(unittest.TestCase):
    def setUp(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from printer_service import Recorder
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "printers.db"
        self.owner = Recorder(self.path)
        self.other = Recorder(self.path)
        self.addCleanup(self.owner.close)
        self.addCleanup(self.other.close)
        self.reader = sqlite3.connect(self.path)
        self.addCleanup(self.reader.close)
        self.states = {1: dict(status="connected", task_id=1, subtask_id=2,
                              gcode_state="RUNNING", last_seen=3595, mc_percent=10)}

    def test_writer_handoff_and_repeated_observations(self):
        from printer_history import observe
        with patch("printer_history.observe", wraps=observe) as watch:
            with patch("printer_service.time.time", return_value=3595):
                self.assertTrue(self.owner.record(self.states))
                self.assertFalse(self.other.record(self.states))
            with patch("printer_service.time.time", return_value=3605):
                self.assertTrue(self.owner.record(self.states))
                self.assertFalse(self.other.record(self.states))
            self.assertEqual(watch.call_count, 1)
        self.owner.close()
        with patch("printer_service.time.time", return_value=3606):
            self.assertTrue(self.other.record(self.states))
            self.assertFalse(self.owner.record(self.states))
        self.states[1].update(last_seen=3616, mc_percent=80)
        with patch("printer_service.time.time", return_value=3616):
            self.other.record(self.states)
        self.assertEqual(self.reader.execute("SELECT hour,seconds FROM farm_printer_usage ORDER BY hour").fetchall(),
                         [(0, 5), (3600, 15)])
        self.assertEqual(self.reader.execute("SELECT progress FROM farm_print_history").fetchall(), [(80,)])
        self.assertEqual(self.reader.execute("SELECT seq FROM sqlite_sequence WHERE name='farm_print_history'").fetchone(), (1,))

    def test_rollback_retries_and_preserves_terminal_state(self):
        with patch("printer_service.time.time", return_value=3595):
            self.owner.record(self.states)
        self.states[1].update(last_seen=3605, gcode_state="FINISH", mc_percent=100)
        with patch("printer_service.time.time", return_value=3605):
            with patch("printer_history.observe", side_effect=sqlite3.OperationalError):
                with self.assertRaises(sqlite3.OperationalError):
                    self.owner.record(self.states)
            self.assertIsNone(self.reader.execute("SELECT SUM(seconds) FROM farm_printer_usage").fetchone()[0])
            self.owner.record(self.states)
        self.states[1].update(last_seen=3615, gcode_state="RUNNING", mc_percent=0)
        with patch("printer_service.time.time", return_value=3615):
            self.owner.record(self.states)
        self.assertEqual(self.reader.execute("SELECT SUM(seconds) FROM farm_printer_usage").fetchone(), (20,))
        self.assertEqual(self.reader.execute("SELECT status,progress,last_seen FROM farm_print_history").fetchall(),
                         [("finished", 100, 3605)])

    def test_kernel_releases_lock_after_interruption(self):
        import subprocess
        import sys
        from pathlib import Path
        code = ("from printer_service import Recorder; import sys; "
                "r=Recorder(sys.argv[1]); print(r.record({}),flush=True); input()")
        with subprocess.Popen([sys.executable, "-c", code, str(self.path)],
                              cwd=Path(__file__).resolve().parents[1], text=True,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE) as child:
            try:
                self.assertEqual(child.stdout.readline().strip(), "True")
                self.assertFalse(self.owner.record({}))
            finally:
                child.kill()
                child.wait(timeout=5)
        self.assertTrue(self.owner.record({}))

    def test_finish_wakes_writer_once_before_next_poll(self):
        import asyncio
        import threading
        import time
        from types import SimpleNamespace
        from unittest.mock import Mock
        import printer_service as service

        conn = object.__new__(service.Connection)
        conn.id, conn.topic = 1, 'printer/report'
        conn.signature = ('test','id','stub')
        conn.check_health = Mock(return_value=True)
        conn.close = Mock()

        def connect(row, on_finish):
            conn.on_finish = Mock(wraps=on_finish)
            return conn

        recorded = threading.Event()
        record = service.Recorder.record

        def observe(writer, states):
            result = record(writer, states)
            recorded.set()
            return result

        async def run():
            row = dict(id=1, host='test', serial='id', access_cipher='stub')
            state = dict(status='connected',task_id='42',gcode_state='RUNNING',last_seen=time.time())
            with patch.object(service, 'DB_NAME', str(self.path)), patch.object(service, '_states', {1:state}), \
                    patch.object(service, '_rows', return_value=[row]), patch.object(service,'Connection',connect), \
                    patch.object(service.Recorder,'record',observe):
                task = asyncio.create_task(service.monitor())
                try:
                    self.assertTrue(await asyncio.to_thread(recorded.wait, 3))
                    recorded.clear()
                    report = SimpleNamespace(topic=conn.topic,payload=b'{"print":{"gcode_state":"FINISH"}}')
                    for _ in range(2):
                        await asyncio.to_thread(conn.on_message,None,None,report)
                    self.assertTrue(await asyncio.to_thread(recorded.wait, 3))
                    conn.on_finish.assert_called_once()
                    self.assertEqual(self.reader.execute("SELECT status FROM farm_print_history").fetchall(),
                                     [('finished',)])
                finally:
                    task.cancel()
                    with self.assertRaises(asyncio.CancelledError):
                        await asyncio.wait_for(task, 4)
        asyncio.run(run())

    def test_monitor_cancel_during_sql_write(self):
        import asyncio
        import threading
        import printer_service as service
        from printer_usage import observe_usage
        started, resume = threading.Event(), threading.Event()

        def slow_write(*args):
            started.set()
            resume.wait(5)
            return observe_usage(*args)

        async def run():
            row = dict(id=1, host='test', serial='id', access_cipher='stub')
            with patch.object(service, 'DB_NAME', str(self.path)), patch.object(service, '_rows', return_value=[row]), \
                    patch.object(service, 'Connection') as connection, patch("printer_usage.observe_usage", slow_write):
                task = asyncio.create_task(service.monitor())
                try:
                    self.assertTrue(await asyncio.to_thread(started.wait, 3))
                    task.cancel()
                    await asyncio.sleep(0)
                    self.assertFalse(self.owner.record({}))
                finally:
                    resume.set()
                    if not task.cancelling():
                        task.cancel()
                    with self.assertRaises(asyncio.CancelledError):
                        await asyncio.wait_for(task, 5)
                connection.return_value.close.assert_called_once()
                self.assertTrue(self.owner.record({}))
        asyncio.run(run())
