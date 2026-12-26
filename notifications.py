"""Transactional notifications, isolated from business data and user preferences."""
import asyncio
import json
import logging
import sqlite3
from contextlib import closing

from config import DB_NAME
from security import user_can
from stock_config import UNIT, TECH

KINDS = {
    "print_finished": ("Печать завершена", ("printers",)),
    "print_error": ("Проблемы с принтерами", ("printers",)),
    "task_assigned": ("Назначенные мне задачи", ("tasks",)),
    "purchase_status": ("Статусы моих закупок", ("registry",)),
    "inventory": ("Инвентаризация", ("warehouse", "tech_warehouse")),
    "stock_critical": ("Критические остатки", ("warehouse", "tech_warehouse")),
}


def migrate_notifications(db):
    # No backfill and no changes to business rows. Triggers share the source transaction.
    for sql in (
        """CREATE TABLE IF NOT EXISTS notification_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, section TEXT NOT NULL,
            target_uid INTEGER, title TEXT NOT NULL, body TEXT NOT NULL DEFAULT '',
            href TEXT NOT NULL, created INTEGER NOT NULL DEFAULT (CAST(strftime('%s','now') AS INTEGER)))""",
        """CREATE TABLE IF NOT EXISTS notification_reads (
            uid INTEGER NOT NULL, event_id INTEGER NOT NULL, PRIMARY KEY(uid,event_id))""",
        """CREATE TABLE IF NOT EXISTS notification_preferences (
            uid INTEGER PRIMARY KEY, disabled TEXT NOT NULL DEFAULT '[]', toast INTEGER NOT NULL DEFAULT 0)""",
        """CREATE TABLE IF NOT EXISTS notification_stock_state (
            section TEXT PRIMARY KEY, identities TEXT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS notification_printer_state (printer_id INTEGER PRIMARY KEY, code TEXT NOT NULL)""",
        """CREATE INDEX IF NOT EXISTS notification_target ON notification_events(target_uid,id)""",
        """CREATE INDEX IF NOT EXISTS notification_scope ON notification_events(section,kind,id)""",
        """CREATE TRIGGER IF NOT EXISTS notice_task_insert AFTER INSERT ON tasks
          BEGIN INSERT INTO notification_events(kind,section,target_uid,title,body,href)
            SELECT 'task_assigned','tasks',id,'Вам назначена задача',NEW.title,'/tasks'
            FROM users WHERE username=NEW.assigned_to; END""",
        """CREATE TRIGGER IF NOT EXISTS notice_task_reassign AFTER UPDATE OF assigned_to ON tasks
          WHEN OLD.assigned_to IS NOT NEW.assigned_to
          BEGIN INSERT INTO notification_events(kind,section,target_uid,title,body,href)
            SELECT 'task_assigned','tasks',id,'Вам назначена задача',NEW.title,'/tasks'
            FROM users WHERE username=NEW.assigned_to; END""",
        """CREATE TRIGGER IF NOT EXISTS notice_purchase AFTER UPDATE OF status ON items
          WHEN OLD.status IS NOT NEW.status AND COALESCE(NEW.is_deleted,0)=0
          BEGIN INSERT INTO notification_events(kind,section,target_uid,title,body,href)
            SELECT 'purchase_status','registry',id,'Статус закупки изменён',
              NEW.title || ' · ' || CASE NEW.status WHEN 'active' THEN 'В ожидании'
              WHEN 'purchased' THEN 'Куплено' WHEN 'archived' THEN 'Архив' ELSE NEW.status END,
              '/registry' FROM users WHERE username=NEW.created_by; END""",
        """CREATE TRIGGER IF NOT EXISTS notice_print AFTER UPDATE OF status ON farm_print_history
          WHEN OLD.status IS NOT NEW.status AND NEW.status IN ('finished','failed')
          BEGIN INSERT INTO notification_events(kind,section,title,body,href)
            SELECT CASE NEW.status WHEN 'finished' THEN 'print_finished' ELSE 'print_error' END,
            'printers', CASE NEW.status WHEN 'finished' THEN 'Печать завершена' ELSE 'Ошибка печати' END,
            name || ' · ' || COALESCE(NULLIF(NEW.task_name,''),NULLIF(NEW.filename,''),'Задание печати'),
            '/printers' FROM farm_printers WHERE id=NEW.printer_id; END""",
    ):
        db.execute(sql)
    for store in (UNIT, TECH):
        for suffix, action, when, title, href in (
            ("start", "INSERT", "NEW.state='draft'", "Начата инвентаризация", store.path),
            ("finish", "UPDATE OF state", "OLD.state IS NOT NEW.state AND NEW.state='done'",
             "Инвентаризация завершена", store.path + "?tab=moves"),
            ("cancel", "UPDATE OF state", "OLD.state IS NOT NEW.state AND NEW.state='cancelled'",
             "Инвентаризация отменена", store.path),
        ):
            db.execute(f"""CREATE TRIGGER IF NOT EXISTS notice_{store.code}_{suffix}
                AFTER {action} ON {store.counts} WHEN {when}
                BEGIN INSERT INTO notification_events(kind,section,title,body,href)
                VALUES('inventory','{store.code}','{title}',
                '{store.title} · №' || NEW.id || ' · ' ||
                COALESCE((SELECT username FROM users WHERE id=NEW.owner),'Пользователь'),
                '{href}'); END""")


def allowed(user):
    return {kind: (label, tuple(s for s in sections if user_can(user, "menu." + s)))
            for kind, (label, sections) in KINDS.items()
            if any(user_can(user, "menu." + s) for s in sections)}


def preferences(db, uid):
    row = db.execute("SELECT disabled,toast FROM notification_preferences WHERE uid=?", (uid,)).fetchone()
    return (set(json.loads(row[0])) & KINDS.keys(), bool(row[1])) if row else (set(), False)


def visible_filter(user, disabled):
    filters, args = [], []
    for kind, (_, sections) in allowed(user).items():
        if kind in disabled:
            continue
        filters.append("(e.kind=? AND e.section IN (" + ",".join("?" for _ in sections) + "))")
        args.extend((kind, *sections))
    return "(e.target_uid IS NULL OR e.target_uid=?) AND (" + (" OR ".join(filters) or "0") + ")", [user["id"], *args]


def observe_printer_errors(db, states, seen):
    """Only real reported error codes; a reconnection is not a printing failure."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='notification_printer_state'").fetchone():
        return
    for pid in seen:
        value = states[pid].get("print_error")
        if value is None:
            continue
        code = str(value).strip()[:80]
        if code in ("", "0", "0.0"):
            code = ""
        row = db.execute("SELECT code FROM notification_printer_state WHERE printer_id=?", (pid,)).fetchone()
        old = row[0] if row else ""
        if code == old:
            continue
        if code and states[pid].get("gcode_state") != "FAILED":
            db.execute("""INSERT INTO notification_events(kind,section,title,body,href)
                SELECT 'print_error','printers','Ошибка принтера',name || ' · Код: ' || ?, '/printers'
                FROM farm_printers WHERE id=?""", (code,pid))
        db.execute("INSERT OR REPLACE INTO notification_printer_state VALUES(?,?)", (pid,code))


def scan_stock(db):
    for store in (UNIT, TECH):
        current = sorted(tuple(r) for r in db.execute(f"""
            SELECT m.name,m.category,m.unit
            FROM {store.moves} m JOIN {store.cards} c USING(name,category,unit)
            WHERE m.archived=0 AND c.minimum>0
            GROUP BY m.name,m.category,m.unit
            HAVING ROUND(SUM(CASE WHEN m.operation='in' THEN m.qty ELSE -m.qty END),2)<=c.minimum/2
        """))
        row = db.execute("SELECT identities FROM notification_stock_state WHERE section=?", (store.code,)).fetchone()
        previous = {tuple(x) for x in json.loads(row[0])} if row else set()
        added = sorted(set(current)-previous)
        if added:
            names = ", ".join(x[0][:120] for x in added[:3])
            if len(added)>3:
                names += f" и ещё {len(added)-3}"
            db.execute("""INSERT INTO notification_events(kind,section,title,body,href)
                VALUES('stock_critical',?,?,?,?)""",
                (store.code, f"{store.title}: критические остатки ({len(added)})", names, store.path+"?level=order"))
        if set(current) != previous:
            db.execute("INSERT OR REPLACE INTO notification_stock_state VALUES(?,?)",
                       (store.code, json.dumps(current, ensure_ascii=False)))


def scan():
    with closing(sqlite3.connect(DB_NAME, timeout=5)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        scan_stock(db)


async def monitor_notifications():
    while True:
        try:
            await asyncio.to_thread(scan)
        except Exception:
            logging.getLogger(__name__).exception("Проверка критических остатков")
        await asyncio.sleep(60)
