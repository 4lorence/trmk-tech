"""Observed printer utilization, aggregated by UTC hour."""


def _kind(state, now):
    if (state.get("status") != "connected" or now - state.get("last_seen", 0) > 90
            or state.get("last_seen", 0) < state.get("connected_at", 0)):
        return "unknown"
    return {"RUNNING": "printing", "PAUSE": "paused", "IDLE": "idle",
            "FINISH": "idle", "FAILED": "idle"}.get(state.get("gcode_state"), "unknown")


def observe_usage(db, states, previous, now):
    """Return the next baseline. The caller adopts it only on a successful commit."""
    db.execute("""CREATE TABLE IF NOT EXISTS farm_printer_usage (
        printer_id INTEGER NOT NULL, hour INTEGER NOT NULL,
        state TEXT NOT NULL, seconds REAL NOT NULL,
        PRIMARY KEY(printer_id,hour,state))""")
    for pid in states:
        if pid not in previous:
            continue
        start, prior = previous[pid]
        if not 0 < now - start <= 30:
            continue
        while start < now:
            hour = int(start // 3600) * 3600
            end = min(now, hour + 3600)
            db.execute("""INSERT INTO farm_printer_usage VALUES(?,?,?,?)
                ON CONFLICT(printer_id,hour,state) DO UPDATE SET
                seconds=seconds+excluded.seconds""", (pid, hour, prior, end-start))
            start = end
    return {pid: (now, _kind(state, now)) for pid, state in states.items()}
