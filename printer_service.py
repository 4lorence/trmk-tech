"""Фоновый мониторинг Bambu Lab. Не отправляет команды управления печатью."""
import asyncio
import json
import logging
import sqlite3
import ssl
import threading
import time
from contextlib import closing

from config import DB_NAME

log = logging.getLogger(__name__)
_lock = threading.Lock()
_states = {}


def snapshot(printer_id):
    with _lock:
        return dict(_states.get(printer_id, {}))


def _state(printer_id, **fields):
    with _lock:
        _states.setdefault(printer_id, {}).update(fields)


class Connection:
    def __init__(self, row):
        import paho.mqtt.client as mqtt
        from printer_secrets import decrypt
        self.id = row["id"]
        self.signature = (row["host"], row["serial"], row["access_cipher"])
        self.topic = "device/" + row["serial"] + "/report"
        self.request_topic = "device/" + row["serial"] + "/request"
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        self.client.username_pw_set("bblp", decrypt(row["access_cipher"]))
        # У локальных принтеров самоподписанные сертификаты.
        # TLS шифрует трафик, но подлинность устройства пока не проверяется.
        self.client.tls_set(cert_reqs=ssl.CERT_NONE)
        self.client.tls_insecure_set(True)
        self.client.reconnect_delay_set(min_delay=2, max_delay=60)
        self.client.on_connect = self.on_connect
        self.client.on_disconnect = self.on_disconnect
        self.client.on_message = self.on_message
        self.client.on_connect_fail = self.on_fail
        _state(self.id, status="connecting")
        self.client.connect_async(row["host"], 8883, keepalive=30)
        self.client.loop_start()

    def on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            _state(self.id, status="connection_error")
            return
        _state(self.id, status="connected")
        client.subscribe(self.topic)
        # Запрос полного отчёта, без изменения параметров печати.
        client.publish(self.request_topic, json.dumps({"pushing": {"sequence_id": "0", "command": "pushall"}}))

    def on_disconnect(self, client, userdata, flags, reason_code, properties):
        _state(self.id, status="offline")

    def on_fail(self, client, userdata):
        _state(self.id, status="offline")

    def on_message(self, client, userdata, message):
        if message.topic != self.topic or len(message.payload) > 1048576:
            return
        try:
            report = json.loads(message.payload)
            fields = report.get("print")
            if not isinstance(fields, dict):
                return
        except (ValueError, AttributeError):
            return
        allowed = ("gcode_state", "mc_percent", "mc_remaining_time",
                   "nozzle_temper", "bed_temper", "chamber_temper",
                   "nozzle_target_temper", "bed_target_temper",
                   "subtask_name", "print_error", "layer_num", "total_layer_num")
        clean = {k: fields[k] for k in allowed if k in fields and isinstance(fields[k], (str, int, float, bool))}
        _state(self.id, status="connected", last_seen=time.time(), **clean)

    def close(self):
        try:
            self.client.disconnect()
        finally:
            self.client.loop_stop()


def _rows():
    with closing(sqlite3.connect(DB_NAME, timeout=5)) as db:
        db.row_factory = sqlite3.Row
        return [dict(r) for r in db.execute("SELECT id,host,serial,access_cipher FROM farm_printers WHERE enabled=1 AND access_cipher<>''")]


async def monitor():
    connections = {}
    try:
        while True:
            try:
                rows = await asyncio.to_thread(_rows)
                wanted = {r["id"]: r for r in rows}
                for key, conn in list(connections.items()):
                    row = wanted.get(key)
                    if row is None or conn.signature != (row["host"], row["serial"], row["access_cipher"]):
                        await asyncio.to_thread(conn.close)
                        del connections[key]
                        with _lock:
                            _states.pop(key, None)
                for key, row in wanted.items():
                    if key not in connections:
                        try:
                            connections[key] = await asyncio.to_thread(Connection, row)
                        except Exception:
                            _state(key, status="configuration_error")
                with _lock:
                    for key in list(_states):
                        if key not in wanted:
                            _states.pop(key, None)
            except Exception:
                log.warning("Printer monitor reconciliation failed")
            await asyncio.sleep(10)
    finally:
        for conn in connections.values():
            try:
                await asyncio.to_thread(conn.close)
            except Exception:
                pass
