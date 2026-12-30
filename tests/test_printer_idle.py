"""Таймер проверяется без сервера, принтеров и службы доставки."""
import json
import sqlite3
import unittest
from datetime import datetime, timezone
from unittest.mock import Mock, patch

from printer_idle import due_printers, init_idle, minutes_idle, observe_idle, quiet
from printer_migration import migrate_printers


class IdleTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        migrate_printers(self.db)
        self.db.execute("CREATE TABLE print_push_devices(id INTEGER PRIMARY KEY)")
        init_idle(self.db)
        self.db.execute("""INSERT INTO farm_printers(name,host,serial,access_cipher)
                           VALUES('H2S','example.invalid','1','stub')""")
        self.device = dict(device_id=7, idle=True, minutes=5, grouped=True, snooze_until=0, quiet_start=None, quiet_end=None)

    def report(self, now, phase='IDLE', **fields):
        self.state = dict(status='connected', last_seen=now, task_id='1', gcode_state=phase)
        self.state.update(fields)
        observe_idle(self.db, {1: self.state}, now)
        return self.db.execute("SELECT * FROM farm_idle_state").fetchone()

    def due(self, now):
        return due_printers(self.db, self.device, now, lambda pid: self.state)

    def test_finish_idle_reset_and_restart(self):
        self.report(600, 'FINISH')
        for t in (660, 720, 780):
            self.report(t)
        init_idle(self.db)
        row = self.report(810, status='waiting')
        self.assertIsNone(minutes_idle(self.state, row, 810))
        self.report(820, None)
        self.report(840, task_id='0')
        self.assertFalse(self.due(899))
        self.assertEqual(self.due(900), [dict(id=1, name='H2S', minutes=5)])
        self.assertFalse(self.due(931))
        self.assertEqual(self.report(932)['since'], 932)
        self.assertEqual(self.report(940, 'FINISH', task_id='2')['since'], 940)
        self.assertEqual(self.report(950, 'FINISH', task_id='2', _busy_at=945)['since'], 950)

    def test_mqtt_changes_between_two_polls(self):
        import printer_service as service
        conn = object.__new__(service.Connection)
        conn.id, conn.topic, conn.client = 1, 'printer/report', Mock()
        conn.request_topic = 'printer/request'

        def report(t, phase):
            payload = json.dumps({'print':{'gcode_state':phase}}).encode()
            with patch('printer_service.time.time', return_value=t):
                conn.on_message(None, None, Mock(topic=conn.topic, payload=payload))
            return service.snapshot(1)

        with patch.object(service, '_states', {}):
            observe_idle(self.db, {1: report(600, 'IDLE')}, 600)
            report(603, 'PREPARE')
            observe_idle(self.db, {1: report(607, 'IDLE')}, 610)
            self.assertEqual(self.db.execute("SELECT since FROM farm_idle_state").fetchone()[0], 607)
            conn.on_disconnect(None, None, None, None, None)
            with patch('printer_service.time.time', return_value=612):
                conn.on_connect(conn.client, None, None, Mock(is_failure=False), None)
            observe_idle(self.db, {1: report(614, 'IDLE')}, 620)
            self.assertEqual(self.db.execute("SELECT since FROM farm_idle_state").fetchone()[0], 614)

    def test_not_free(self):
        for change in ([dict(gcode_state=s) for s in ('RUNNING','PREPARE','SLICING','FAILED','PAUSE','UNKNOWN')]
                       + [dict(status='offline'), dict(print_error=42), dict(connected_at=1005),
                          dict(last_seen=701)]):
            with self.subTest(change=change):
                self.report(990)
                self.assertIsNone(self.report(1000, **change))
                self.assertEqual(self.report(1010)['since'], 1010)
                self.db.execute('DELETE FROM farm_idle_state')

    def test_mutes_and_removal(self):
        for t in range(600, 901, 60):
            self.report(t)
        self.assertTrue(self.due(900))
        self.db.execute("INSERT INTO farm_alert_printers VALUES(7,1,920,0)")
        self.assertFalse(self.due(919))
        self.assertTrue(self.due(920))
        self.db.execute("UPDATE farm_printers SET enabled=0")
        self.assertFalse(self.due(920))
        self.assertIsNone(self.db.execute("SELECT * FROM farm_idle_state").fetchone())
        self.db.execute("DELETE FROM farm_printers")
        self.assertIsNone(self.db.execute("SELECT * FROM farm_alert_printers").fetchone())

    def test_local_quiet_period(self):
        settings = dict(quiet_start=22*60, quiet_end=8*60, zone='Europe/Moscow')
        def check(hour, minute=0):
            return quiet(settings, datetime(2026, 12, 30, hour, minute, tzinfo=timezone.utc).timestamp())
        self.assertFalse(check(18, 59))
        self.assertTrue(check(19))
        self.assertTrue(check(4, 59))
        self.assertFalse(check(5))
        settings.update(quiet_start=8*60, quiet_end=22*60)
        self.assertTrue(check(5))
        self.assertFalse(check(19))
