"""Observed printer utilization, aggregated by UTC hour."""
import sqlite3
import time
from contextlib import closing
from config import DB_NAME

_previous = {}

def observe_usage(states):
    now = time.time()
    with closing(sqlite3.connect(DB_NAME, timeout=5)) as db:
        with db:
            db.execute("""CREATE TABLE IF NOT EXISTS farm_printer_usage (
                printer_id INTEGER NOT NULL, hour INTEGER NOT NULL,
                state TEXT NOT NULL, seconds REAL NOT NULL,
                PRIMARY KEY(printer_id,hour,state))""")
            for pid, state in states.items():
                phase = state.get("gcode_state")
                fresh = (state.get("status") == "connected"
                         and now-state.get("last_seen",0) <= 90
                         and state.get("last_seen",0) >= state.get("connected_at",0))
                kind = ("printing" if phase=="RUNNING" else "paused" if phase=="PAUSE"
                        else "idle" if phase in ("IDLE","FINISH","FAILED") else "unknown") if fresh else "unknown"
                old = _previous.get(pid)
                if old:
                    start, prior = old
                    if 0 < now-start <= 30:
                        while start < now:
                            hour = int(start//3600)*3600
                            end = min(now,hour+3600)
                            db.execute("""INSERT INTO farm_printer_usage VALUES(?,?,?,?)
                                ON CONFLICT(printer_id,hour,state) DO UPDATE SET
                                seconds=seconds+excluded.seconds""",(pid,hour,prior,end-start))
                            start=end
            next_previous = {pid:(now, ("printing" if s.get("gcode_state")=="RUNNING" else "paused" if s.get("gcode_state")=="PAUSE" else "idle" if s.get("gcode_state") in ("IDLE","FINISH","FAILED") else "unknown") if s.get("status")=="connected" and now-s.get("last_seen",0)<=90 and s.get("last_seen",0)>=s.get("connected_at",0) else "unknown") for pid,s in states.items()}
        _previous.clear()
        _previous.update(next_previous)
