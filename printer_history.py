"""Persistent history of observed print jobs. No printer control commands."""
import sqlite3
import time
from contextlib import closing
from config import DB_NAME

ACTIVE = {"RUNNING", "PAUSE", "PREPARE", "SLICING"}
TERMINAL = {"FINISH": "finished", "FAILED": "failed"}

def init_history(db):
    db.execute("""CREATE TABLE IF NOT EXISTS farm_print_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        printer_id INTEGER NOT NULL,
        job_key TEXT NOT NULL,
        filename TEXT NOT NULL DEFAULT '',
        task_name TEXT NOT NULL DEFAULT '',
        first_seen REAL NOT NULL,
        last_seen REAL NOT NULL,
        ended_at REAL,
        status TEXT NOT NULL,
        progress INTEGER,
        UNIQUE(printer_id, job_key)
    )""")

def observe(printer_id, state):
    if state.get("status") != "connected":
        return
    phase = state.get("gcode_state")
    # Require a non-placeholder job identity to avoid inventing duplicate jobs.
    ids = [str(state.get(k) or "") for k in ("task_id", "subtask_id")]
    if not any(v not in ("", "0", "-1") for v in ids):
        return
    key = ":".join(ids)
    if phase not in ACTIVE and phase not in TERMINAL:
        return
    now = float(state.get("last_seen") or time.time())
    progress = state.get("mc_percent")
    progress = int(progress) if isinstance(progress, (int, float)) and 0 <= progress <= 100 else None
    with closing(sqlite3.connect(DB_NAME, timeout=5)) as db:
        with db:
            init_history(db)
            if phase in ACTIVE:
                db.execute("""INSERT INTO farm_print_history
                    (printer_id,job_key,filename,task_name,first_seen,last_seen,status,progress)
                    VALUES (?,?,?,?,?,?,?,?)
                    ON CONFLICT(printer_id,job_key) DO UPDATE SET
                    filename=CASE WHEN excluded.filename<>'' THEN excluded.filename ELSE filename END,
                    task_name=CASE WHEN excluded.task_name<>'' THEN excluded.task_name ELSE task_name END,
                    last_seen=excluded.last_seen,status=excluded.status,
                    progress=COALESCE(excluded.progress,progress)
                    WHERE ended_at IS NULL""",
                    (printer_id,key,state.get("gcode_file") or "",state.get("subtask_name") or "",
                     now,now,phase.lower(),progress))
            else:
                db.execute("""UPDATE farm_print_history SET status=?,ended_at=?,last_seen=?,
                    progress=COALESCE(?,progress)
                    WHERE printer_id=? AND job_key=? AND ended_at IS NULL""",
                    (TERMINAL[phase],now,now,progress,printer_id,key))
