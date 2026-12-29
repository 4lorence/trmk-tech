"""Persistent history of observed print jobs. No printer control commands."""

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
    db.execute("CREATE INDEX IF NOT EXISTS farm_history_last_seen ON farm_print_history(last_seen)")
    db.execute("CREATE INDEX IF NOT EXISTS farm_history_device ON farm_print_history(printer_id,id)")


def job_key(state):
    ids = [str(state.get(k) or "") for k in ("task_id", "subtask_id")]
    if any(v not in ("", "0", "-1") for v in ids):
        return ":".join(ids)


def _local_key(db, printer_id, state, now):
    """For LAN jobs with zero IDs, require a named, observed active print before FINISH."""
    filename, title = state.get("gcode_file") or "", state.get("subtask_name") or ""
    active = state["gcode_state"] in ACTIVE
    previous = db.execute("""SELECT job_key,last_seen,ended_at,filename,task_name
        FROM farm_print_history WHERE printer_id=? ORDER BY id DESC LIMIT 1""", (printer_id,)).fetchone()
    if previous:
        key, seen, ended, old_file, old_title = previous
        if now <= seen:
            return None
        if ended is None and key.startswith("local:"):
            changed = (filename and old_file and old_file != filename) or (title and old_title and old_title != title)
            if not changed and now - seen <= 120:
                return key
    if active and (filename or title):
        return "local:" + str(now)


def observe(db, printer_id, state):
    phase = state.get("gcode_state")
    if state.get("status") != "connected" or (phase not in ACTIVE and phase not in TERMINAL):
        return
    now = float(state["last_seen"])
    key = job_key(state) or _local_key(db, printer_id, state, now)
    if not key:
        return
    progress = state.get("mc_percent")
    progress = int(progress) if isinstance(progress, (int, float)) and 0 <= progress <= 100 else None
    if phase in TERMINAL:
        db.execute("""UPDATE farm_print_history SET status=?,ended_at=?,last_seen=?,
            progress=COALESCE(?,progress)
            WHERE printer_id=? AND job_key=? AND ended_at IS NULL AND last_seen<=?""",
            (TERMINAL[phase],now,now,progress,printer_id,key,now))
        return
    # Avoid an UPSERT here: even a conflict can advance sqlite_sequence.
    previous = db.execute("""SELECT id,last_seen,ended_at FROM farm_print_history
        WHERE printer_id=? AND job_key=?""", (printer_id, key)).fetchone()
    filename = state.get("gcode_file") or ""
    title = state.get("subtask_name") or ""
    if not previous:
        db.execute("""INSERT INTO farm_print_history
            (printer_id,job_key,filename,task_name,first_seen,last_seen,status,progress)
            VALUES (?,?,?,?,?,?,?,?)""",
            (printer_id,key,filename,title,now,now,phase.lower(),progress))
    elif previous[2] is None and previous[1] < now:
        db.execute("""UPDATE farm_print_history SET filename=COALESCE(NULLIF(?,''),filename),
            task_name=COALESCE(NULLIF(?,''),task_name),last_seen=?,status=?,progress=COALESCE(?,progress)
            WHERE id=? AND ended_at IS NULL""", (filename,title,now,phase.lower(),progress,previous[0]))


def report_period(days, now):
    """Report boundaries follow the hourly granularity of the usage log."""
    from datetime import datetime, timedelta
    from config import REPORT_TZ

    if days == 1:
        start = int(now // 3600) * 3600 - 23 * 3600
    else:
        today = datetime.fromtimestamp(now, REPORT_TZ).replace(hour=0, minute=0, second=0, microsecond=0)
        start = int((today - timedelta(days=days - 1)).timestamp())
    return start, getattr(REPORT_TZ, 'key', str(REPORT_TZ))


def usage_report(db, days, printer_id, now):
    from datetime import datetime
    from config import REPORT_TZ

    start, zone = report_period(days, now)
    data = {"items": [], "activity": [], "zone": zone, "start": start}
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='farm_printer_usage'").fetchone():
        return data
    params = (start, now, printer_id, printer_id)
    data["items"] = [dict(row) for row in db.execute("""
        SELECT u.printer_id, COALESCE(p.name,'Принтер #' || u.printer_id) AS printer_name,
               u.state, SUM(u.seconds) AS seconds
        FROM farm_printer_usage u LEFT JOIN farm_printers p ON p.id=u.printer_id
        WHERE u.hour BETWEEN ? AND ? AND (?=0 OR u.printer_id=?)
        GROUP BY u.printer_id,p.name,u.state ORDER BY p.name,u.state
    """, params)]
    # One row per hour, including idle hours. A missing observation is distinct from zero printing.
    observed = dict(db.execute("""
        SELECT hour, SUM(CASE WHEN state='printing' THEN seconds ELSE 0 END)
        FROM farm_printer_usage WHERE hour BETWEEN ? AND ? AND (?=0 OR printer_id=?)
        GROUP BY hour
    """, params))
    buckets = {}
    for hour in range(start, int(now)+1, 3600):
        dt = datetime.fromtimestamp(hour, REPORT_TZ)
        key = hour if days == 1 else dt.date()
        item = buckets.setdefault(key, {"day": hour, "seconds": None, "hours": 0})
        item["hours"] += 1
        if hour in observed:
            item["seconds"] = (item["seconds"] or 0) + observed[hour]
    data["activity"] = list(buckets.values())
    return data


def active_jobs(db, now, printer_id=0):
    from printer_service import snapshot

    # Decide before filtering. Searching for an old job must not make it active again.
    active = set()
    seen = set()
    for row in db.execute("""
        SELECT id,printer_id,job_key,ended_at,last_seen FROM farm_print_history
        WHERE last_seen BETWEEN ? AND ? AND (?=0 OR printer_id=?) ORDER BY last_seen DESC,id DESC
    """, (now-90, now, printer_id, printer_id)):
        pid = row['printer_id']
        if pid in seen:
            continue
        seen.add(pid)
        if row['ended_at'] is not None:
            continue
        live = snapshot(pid)
        if live and live.get('last_seen', 0) >= row['last_seen']:
            if live.get('status') != 'connected' or live.get('gcode_state') not in ACTIVE:
                continue
            key = job_key(live)
            if key != row['job_key'] and not (key is None and row['job_key'].startswith('local:')):
                continue
        active.add(row['id'])
    return active


def job_report(db, days, printer_id, now, limit=100, offset=0, q='', status='', sort='newest', summary_only=False):
    from inventory import prepare_search

    start, zone = report_period(days, now)
    result = {"items": [], "total": 0, "summary": {}, "metrics": {}, "start": start, "zone": zone}
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='farm_print_history'").fetchone():
        return result
    prepare_search(db)
    active = active_jobs(db, now, printer_id)
    markers = ','.join('?' for _ in active) or 'NULL'
    # Do not invent a completion time or rewrite source records after a missed FINISH.
    query = f"""WITH jobs AS (
        SELECT id,printer_id,filename,task_name,first_seen,last_seen,ended_at,progress,
               CASE WHEN ended_at IS NOT NULL OR status IN ('failed','finished') OR id IN ({markers})
                    THEN status ELSE 'unknown' END AS status
        FROM farm_print_history
        WHERE last_seen BETWEEN ? AND ? AND (?=0 OR printer_id=?)
        AND (?='' OR instr(tech_fold(task_name || ' ' || filename),tech_fold(?))>0)
    ) """
    params = (*active, start, now, printer_id, printer_id, q, q, status, status)
    where = " WHERE (?='' OR h.status=?) "
    groups = db.execute(query + """
        SELECT h.status,COUNT(*) AS n,
               SUM(MAX(0,last_seen-MAX(first_seen,?))) AS observed,
               COUNT(ended_at) AS ended, SUM(MAX(0,ended_at-first_seen)) AS duration,
               MAX(MAX(0,ended_at-first_seen)) AS longest
        FROM jobs h""" + where + " GROUP BY h.status", (*params[:-2], start, *params[-2:])).fetchall()
    result["summary"] = {r["status"]: r["n"] for r in groups}
    result["total"] = sum(result["summary"].values())
    ended = sum(r['ended'] for r in groups)
    result["metrics"] = {
        "observed_seconds": sum(r["observed"] for r in groups),
        "ended_count": ended,
        "avg_seconds": sum(r["duration"] or 0 for r in groups) / ended if ended else None,
        "max_seconds": max((r["longest"] for r in groups if r['ended']), default=None)
    }
    if summary_only:
        return result
    order = {"newest":"h.first_seen DESC,h.id DESC","oldest":"h.first_seen ASC,h.id ASC",
             "progress":"h.progress DESC,h.id DESC","duration":"(COALESCE(h.ended_at,h.last_seen)-h.first_seen) DESC,h.id DESC"}
    result["items"] = [dict(row) for row in db.execute(query + """
        SELECT h.*,COALESCE(p.name,'Принтер #' || h.printer_id) AS printer_name
        FROM jobs h LEFT JOIN farm_printers p ON p.id=h.printer_id
    """ + where + " ORDER BY " + order.get(sort, order["newest"]) + " LIMIT ? OFFSET ?", (*params,limit,offset))]
    return result
