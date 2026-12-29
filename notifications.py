"""Transactional notifications, isolated from business data and user preferences."""
import asyncio
import json
import logging
import sqlite3
from contextlib import closing
from datetime import datetime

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


def _bind_existing_purchases(db):
    """Однократная привязка. Не угадываем, кому принадлежало повторно выданное имя."""
    users = {}
    owners = {}
    for uid, name, created in db.execute("SELECT id,username,created_at FROM users"):
        users[uid] = created
        owners.setdefault(name, set()).add(uid)
    for uid, action, details in db.execute(
        "SELECT entity_id,action,details FROM audit_log WHERE entity_type='user' AND entity_id>0"
    ):
        details = details or ""
        if action == "delete" and details.startswith("Удаление · "):
            owners.setdefault(details.removeprefix("Удаление · "), set()).add(uid)
        elif action == "update" and " → " in details and " · киоск " in details:
            previous, _, new = details.partition(" → ")
            owners.setdefault(previous, set()).add(uid)
            owners.setdefault(new.split(" · ", 1)[0], set()).add(uid)

    def bindings():
        for item, name, created in db.execute("SELECT id,created_by,created_at FROM items"):
            candidates = owners.get(name, set())
            uid = next(iter(candidates)) if len(candidates) == 1 else None
            if uid not in users:
                continue
            if users[uid]:
                try:
                    fmt = "%d.%m.%Y %H:%M"
                    if datetime.strptime(created, fmt) < datetime.strptime(users[uid], fmt):
                        continue
                except (TypeError, ValueError):
                    continue
            yield item, uid

    db.executemany("INSERT INTO purchase_owners(item_id,uid) VALUES(?,?)", bindings())


def migrate_notifications(db):
    # Имя остаётся снимком для истории и Excel. Нельзя повторно сопоставлять
    # старые записи при перезапуске после удаления/переименования сотрудника.
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='purchase_owners'").fetchone():
        db.execute("CREATE TABLE purchase_owners(item_id INTEGER PRIMARY KEY, uid INTEGER NOT NULL)")
        _bind_existing_purchases(db.connection)
        db.execute("DROP TRIGGER IF EXISTS notice_purchase")
    for event, suffix in (("INSERT", "insert"), ("UPDATE OF created_by", "change")):
        condition = "" if suffix == "insert" else "WHEN OLD.created_by IS NOT NEW.created_by"
        db.execute(f"""CREATE TRIGGER IF NOT EXISTS purchase_owner_{suffix} AFTER {event} ON items
            {condition} BEGIN
                DELETE FROM purchase_owners WHERE item_id=NEW.id;
                INSERT INTO purchase_owners(item_id,uid)
                SELECT NEW.id,id FROM users WHERE username=NEW.created_by;
            END""")
    if not db.connection.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    # Заменяем только прежние определения ссылок в триггерах в транзакции init_db.
    # Уже записанные события, настройки и отметки о прочтении не меняем.
    for name, old_link in (("notice_task_insert", "/tasks"), ("notice_task_reassign", "/tasks"),
                           ("notice_purchase", "/registry"), ("notice_print", "/printers")):
        old = db.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND name=?", (name,)).fetchone()
        if old and (f"'{old_link}'" in old[0] or
                    (name == "notice_print" and "INSERT INTO print_receipts" not in old[0])):
            db.execute(f"DROP TRIGGER {name}")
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
            SELECT 'task_assigned','tasks',id,'Вам назначена задача',NEW.title,'/tasks#task-' || NEW.id
            FROM users WHERE username=NEW.assigned_to; END""",
        """CREATE TRIGGER IF NOT EXISTS notice_task_reassign AFTER UPDATE OF assigned_to ON tasks
          WHEN OLD.assigned_to IS NOT NEW.assigned_to
          BEGIN INSERT INTO notification_events(kind,section,target_uid,title,body,href)
            SELECT 'task_assigned','tasks',id,'Вам назначена задача',NEW.title,'/tasks#task-' || NEW.id
            FROM users WHERE username=NEW.assigned_to; END""",
        """CREATE TRIGGER IF NOT EXISTS notice_purchase AFTER UPDATE OF status ON items
          WHEN OLD.status IS NOT NEW.status AND COALESCE(NEW.is_deleted,0)=0
          BEGIN INSERT INTO notification_events(kind,section,target_uid,title,body,href)
            SELECT 'purchase_status','registry',u.id,'Статус закупки изменён',
              NEW.title || ' · ' || CASE NEW.status WHEN 'active' THEN 'В ожидании'
              WHEN 'purchased' THEN 'Куплено' WHEN 'archived' THEN 'Архив' ELSE NEW.status END,
              '/registry#item-' || NEW.id FROM purchase_owners o JOIN users u ON u.id=o.uid
              WHERE o.item_id=NEW.id; END""",
        """CREATE TRIGGER IF NOT EXISTS notice_print AFTER UPDATE OF status ON farm_print_history
          WHEN OLD.status IS NOT NEW.status AND NEW.status IN ('finished','failed')
          BEGIN INSERT INTO notification_events(kind,section,title,body,href)
            SELECT CASE NEW.status WHEN 'finished' THEN 'print_finished' ELSE 'print_error' END,
            'printers', CASE NEW.status WHEN 'finished' THEN 'Печать завершена' ELSE 'Ошибка печати' END,
            name || ' · ' || COALESCE(NULLIF(NEW.task_name,''),NULLIF(NEW.filename,''),'Задание печати'),
            '/printers#printer-' || NEW.printer_id FROM farm_printers WHERE id=NEW.printer_id;
            INSERT INTO print_receipts(job_id,event_id,printer)
            SELECT NEW.id,last_insert_rowid(),name FROM farm_printers
            WHERE id=NEW.printer_id AND NEW.status='finished'
            AND NOT EXISTS(SELECT 1 FROM print_receipts WHERE job_id=NEW.id);
          END""",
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
                SELECT 'print_error','printers','Ошибка принтера',name || ' · Код: ' || ?, '/printers#printer-' || id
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
