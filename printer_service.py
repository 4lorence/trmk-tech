"""Фоновый мониторинг Bambu Lab. Не отправляет команды управления печатью."""
import asyncio
import fcntl
from pathlib import Path
import json
import logging
import math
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


def clean_report(fields, allowed):
    clean = {}
    for key in allowed:
        value = fields.get(key)
        if key in ("gcode_state", "subtask_name", "gcode_file", "task_id", "subtask_id", "project_id"):
            if isinstance(value, str):
                clean[key] = value[:200]
        elif type(value) is int and abs(value) <= 2**53:
            clean[key] = value
        elif type(value) is float and math.isfinite(value) and abs(value) <= 2**53:
            clean[key] = value
    return clean


class Connection:
    def __init__(self, row, on_finish=None):
        self.on_finish = on_finish
        import paho.mqtt.client as mqtt
        from printer_secrets import decrypt
        self.id = row["id"]
        self.last_request = 0.0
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
        with _lock:
            last_seen = _states.get(self.id, {}).get("last_seen")
            _states[self.id] = {"status": "waiting", "connected_at": time.time()}
            if last_seen is not None:
                _states[self.id]["last_seen"] = last_seen
                # Даже если обрыв и переподключение прошли между записями recorder.
                _states[self.id]["_busy_at"] = _states[self.id]["connected_at"]
        client.subscribe(self.topic)
        # Запрос полного отчёта, без изменения параметров печати.
        self.request_report()

    def request_report(self):
        self.last_request = time.monotonic()
        self.client.publish(self.request_topic, json.dumps({"pushing": {"sequence_id": "0", "command": "pushall"}}))

    def check_health(self):
        if not self.client.is_connected():
            return
        state = snapshot(self.id)
        last = max(state.get("last_seen", 0), state.get("connected_at", 0))
        age = time.time() - last
        if age > 180:
            _state(self.id, status="offline")
            return False
        if age > 45 and time.monotonic() - self.last_request > 45:
            self.request_report()
        return True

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
                   "subtask_name", "gcode_file", "task_id", "subtask_id", "project_id", "print_error", "layer_num", "total_layer_num")
        clean = clean_report(fields, allowed)
        # Retain only selected AMS telemetry, never the complete MQTT report.
        ams = fields.get("ams")
        if isinstance(ams, dict):
            previous = snapshot(self.id).get("ams", {})
            merged = dict(previous)
            for key in ("tray_now", "tray_tar", "ams_exist_bits", "tray_exist_bits"):
                value = ams.get(key)
                if isinstance(value, (str, int)) and not isinstance(value, bool):
                    merged[key] = str(value)[:32]
            units = ams.get("ams")
            if isinstance(units, list):
                safe_units = []
                for unit in units[:32]:
                    if not isinstance(unit, dict):
                        continue
                    safe = {k: str(unit[k])[:32] for k in ("id", "humidity", "humidity_raw", "temp")
                            if isinstance(unit.get(k), (str, int, float))}
                    trays = unit.get("tray")
                    if isinstance(trays, list):
                        safe["tray"] = [
                            {k: str(tray[k])[:80] for k in ("id", "tray_type", "tray_color", "remain", "tray_info_idx")
                             if isinstance(tray.get(k), (str, int, float))}
                            for tray in trays[:16] if isinstance(tray, dict)]
                    safe_units.append(safe)
                merged["ams"] = safe_units
            clean["ams"] = merged
        if clean:
            with _lock:
                state = _states.setdefault(self.id, {})
                finished = clean.get("gcode_state") == "FINISH" and state.get("gcode_state") != "FINISH"
                if any(k in clean and clean[k] != state.get(k) for k in ("task_id", "subtask_id", "project_id")):
                    for k in ("gcode_file", "subtask_name"):
                        state.pop(k, None)
                state.update(status="connected", last_seen=time.time(), **clean)
                # Короткая пауза или новое задание могут попасть между проходами recorder.
                if (state.get("gcode_state") and state["gcode_state"] not in ("IDLE", "FINISH")
                        or state.get("print_error")):
                    state["_busy_at"] = state["last_seen"]
            if finished and self.on_finish:
                self.on_finish()

    def close(self):
        try:
            self.client.disconnect()
        finally:
            self.client.loop_stop()


def _rows():
    with closing(sqlite3.connect(DB_NAME, timeout=5)) as db:
        db.row_factory = sqlite3.Row
        return [dict(r) for r in db.execute("SELECT id,host,serial,access_cipher FROM farm_printers WHERE enabled=1 AND access_cipher<>''")]


class Recorder:
    """One local writer per database, independent from MQTT clients in all workers."""

    def __init__(self, path):
        self.path = Path(path).resolve()
        self._file = None
        self._closed = False
        self._guard = threading.Lock()
        self._previous = {}
        self._seen = {}

    def _claim(self):
        if self._file is not None:
            return True
        folder = self.path.parent / "logs"
        folder.mkdir(exist_ok=True, mode=0o700)
        # Keep the same inode across restarts. Closing the descriptor releases flock.
        f = (folder / f".{self.path.name}.printer-writer.lock").open("a")
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            f.close()
            return False
        except OSError:
            f.close()
            raise
        self._file = f
        return True

    def record(self, states):
        from printer_history import init_history, observe
        from printer_usage import observe_usage
        from printer_idle import observe_idle
        with self._guard:
            if self._closed or not self._claim():
                return False
            if not states:
                self._previous.clear()
                self._seen.clear()
                return True
            now = time.time()
            seen = {pid: s["last_seen"] for pid, s in states.items()
                    if s.get("status") == "connected" and s.get("last_seen")
                    and now - s["last_seen"] <= 90}
            with closing(sqlite3.connect(self.path, timeout=5)) as db:
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    previous = observe_usage(db, states, self._previous, now)
                    init_history(db)
                    for pid, stamp in seen.items():
                        if self._seen.get(pid) != stamp:
                            observe(db, pid, states[pid])
                    from notifications import observe_printer_errors
                    observe_printer_errors(db, states, seen)
                    observe_idle(db, states, now)
            self._previous, self._seen = previous, seen
            return True

    def close(self):
        # Cancelling asyncio.to_thread does not stop the SQLite transaction in its thread.
        with self._guard:
            self._closed = True
            if self._file is not None:
                self._file.close()
                self._file = None


async def monitor():
    # MQTT работает в другом потоке. На переходе в FINISH будим штатного
    # писателя сразу, не ждём очередных десяти секунд и не пишем в БД из callback.
    loop = asyncio.get_running_loop()
    finished = asyncio.Event()

    def on_finish():
        loop.call_soon_threadsafe(finished.set)

    recorder = Recorder(DB_NAME)
    connections = {}
    retry_at = {}
    failures = {}
    signatures = {}
    try:
        while True:
            finished.clear()
            try:
                rows = await asyncio.to_thread(_rows)
                wanted = {r["id"]: r for r in rows}
                for key, conn in list(connections.items()):
                    row = wanted.get(key)
                    changed = row is None or conn.signature != (row["host"], row["serial"], row["access_cipher"])
                    unhealthy = not changed and conn.check_health() is False
                    if changed or unhealthy:
                        await asyncio.to_thread(conn.close)
                        del connections[key]
                        if changed:
                            retry_at.pop(key, None)
                            failures.pop(key, None)
                            with _lock:
                                _states.pop(key, None)
                        else:
                            retry_at[key] = time.monotonic() + 15
                for key, row in wanted.items():
                    signature = (row["host"], row["serial"], row["access_cipher"])
                    if signatures.get(key) != signature:
                        retry_at.pop(key, None)
                        failures.pop(key, None)
                        signatures[key] = signature
                    if key not in connections and time.monotonic() >= retry_at.get(key, 0):
                        try:
                            connections[key] = await asyncio.to_thread(Connection, row, on_finish)
                            failures.pop(key, None)
                            retry_at.pop(key, None)
                        except Exception:
                            failures[key] = failures.get(key, 0) + 1
                            retry_at[key] = time.monotonic() + min(300, 10 * 2 ** min(failures[key], 5))
                            _state(key, status="configuration_error")
                for key in list(signatures):
                    if key not in wanted:
                        signatures.pop(key, None)
                for key in list(retry_at):
                    if key not in wanted:
                        retry_at.pop(key, None)
                        failures.pop(key, None)
                # Combine all observations in one transaction on the elected writer.
                try:
                    await asyncio.to_thread(recorder.record, {key: snapshot(key) for key in wanted})
                except Exception:
                    log.exception("Printer telemetry recording failed")
                with _lock:
                    for key in list(_states):
                        if key not in wanted:
                            _states.pop(key, None)
            except Exception:
                log.warning("Printer monitor reconciliation failed")
            try:
                await asyncio.wait_for(finished.wait(), 10)
            except asyncio.TimeoutError:
                pass
    finally:
        await asyncio.to_thread(recorder.close)
        for conn in connections.values():
            try:
                await asyncio.to_thread(conn.close)
            except Exception:
                pass
