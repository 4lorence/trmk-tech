"""Инициализация БД и фабрика подключений."""
import maintenance
import re
import sqlite3
import os

from config import DB_NAME, ADMIN_PASSWORD, SEED_BATTERIES, SEED_WAREHOUSE
from security import pwd_context

os.makedirs("static/uploads", exist_ok=True)


def migrate_kiosk_issues(c):
    """Ранее номер общей выдачи сохранялся только в журнале."""
    columns = {r[1] for r in c.execute("PRAGMA table_info(tech_warehouse_moves)")}
    if "issue_id" in columns:
        return
    c.execute("SAVEPOINT kiosk_issues")
    c.execute("ALTER TABLE tech_warehouse_moves ADD COLUMN issue_id INTEGER")
    c.execute("ALTER TABLE tech_warehouse_moves ADD COLUMN issued_at TEXT")
    logs = c.execute("""
        SELECT entity_id, details, created_at FROM audit_log
        WHERE entity_type='tech_warehouse' AND action='update'
          AND details LIKE 'Киоск · Выдача №%'
    """).fetchall()
    for move_id, details, stamp in logs:
        match = re.match(r"Киоск · Выдача №([1-9][0-9]*) · Получатель ", details)
        if match and move_id and int(match[1]) <= move_id:
            c.execute("""
                UPDATE tech_warehouse_moves SET issue_id=?, issued_at=?
                WHERE id=? AND operation='out' AND month_label='Киоск (планшет)'
            """, (int(match[1]), stamp, move_id))
    c.execute("CREATE INDEX idx_tech_issue ON tech_warehouse_moves(COALESCE(issue_id, -id))")
    c.execute("RELEASE kiosk_issues")


def migrate_unit_stock(c):
    """Один раз копируем каталог с нулевым остатком. Старые таблицы остаются архивом."""
    from config import WAREHOUSE_SHEET_LABELS

    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='unit_moves'").fetchone():
        return
    c.execute("SAVEPOINT unit_stock")
    c.execute("""CREATE TABLE unit_moves (
        id INTEGER PRIMARY KEY AUTOINCREMENT, category TEXT NOT NULL, month_label TEXT NOT NULL DEFAULT 'Ручной ввод',
        name TEXT NOT NULL, invoice TEXT DEFAULT '', serial_number TEXT DEFAULT '', unit TEXT NOT NULL DEFAULT 'шт.',
        qty REAL NOT NULL, operation TEXT NOT NULL DEFAULT 'in', comment TEXT DEFAULT '', user_name TEXT DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, archived INTEGER NOT NULL DEFAULT 0,
        adjustment INTEGER NOT NULL DEFAULT 0, issue_id INTEGER, issued_at TEXT, legacy_id INTEGER UNIQUE
    )""")
    c.execute("CREATE INDEX unit_balance ON unit_moves(archived, name, category, unit)")
    c.execute("""CREATE TABLE unit_notes(name TEXT, category TEXT, unit TEXT, note TEXT,
                 PRIMARY KEY(name,category,unit))""")
    c.execute("""CREATE TABLE unit_photos(name TEXT, category TEXT, unit TEXT, filename TEXT,
                 PRIMARY KEY(name,category,unit))""")
    c.execute("""CREATE TABLE unit_counts(id INTEGER PRIMARY KEY AUTOINCREMENT, owner INTEGER NOT NULL,
                 version INTEGER NOT NULL DEFAULT 1, state TEXT NOT NULL, finished TEXT, payload TEXT NOT NULL)""")
    c.execute("CREATE UNIQUE INDEX one_unit_count ON unit_counts(state) WHERE state='draft'")
    used = set()
    rows = c.execute("""SELECT id,sheet,name,extra,note,image_path FROM warehouse_items
                        WHERE COALESCE(is_deleted,0)=0 ORDER BY id""").fetchall()
    for old_id, sheet, name, extra, note, photo in rows:
        category = WAREHOUSE_SHEET_LABELS.get(sheet, {}).get("short", "Прочее")
        name = name.strip() or f"Позиция №{old_id}"
        extra = (extra or "").strip()
        if extra and extra.casefold() not in name.casefold():
            name += f" ({extra})"
        while (category, name) in used:
            name += f" №{old_id}"
        used.add((category, name))
        c.execute("""INSERT INTO unit_moves(category,name,qty,month_label,adjustment,legacy_id)
                     VALUES(?,?,0,'Начальный каталог',1,?)""", (category, name, old_id))
        if note:
            c.execute("INSERT INTO unit_notes VALUES(?,?,'шт.',?)", (name, category, note))
        if photo:
            c.execute("INSERT INTO unit_photos VALUES(?,?,'шт.',?)", (name, category, photo))
    c.execute("""INSERT INTO audit_log(entity_type,action,user_name,details,created_at)
                 VALUES('warehouse','create','Система',?,strftime('%d.%m.%Y %H:%M','now','localtime'))""",
              (f"Создан каталог склада с нулевыми остатками. Позиций: {len(rows)}",))
    c.execute("RELEASE unit_stock")


def init_db() -> None:
    from document_tools import init_documents
    with sqlite3.connect(DB_NAME, check_same_thread=False) as conn:
        init_documents(conn)
        c = conn.cursor()

        c.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT,
                role TEXT NOT NULL DEFAULT 'user',
                permissions TEXT NOT NULL DEFAULT '[]',
                created_at TEXT
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL, quantity TEXT NOT NULL, urgency TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active', created_by TEXT NOT NULL,
                created_at TEXT NOT NULL, comment TEXT, url TEXT DEFAULT '',
                reject_reason TEXT DEFAULT ''
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS item_files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id INTEGER NOT NULL,
                filename TEXT NOT NULL,
                original_name TEXT,
                uploaded_by TEXT,
                created_at TEXT
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS batteries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                capacity INTEGER NOT NULL,
                chemistry TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'regular',
                quantity INTEGER NOT NULL DEFAULT 0
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS warehouse_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sheet TEXT NOT NULL DEFAULT 'other',
                name TEXT NOT NULL,
                extra TEXT DEFAULT '',
                tech_qty INTEGER NOT NULL DEFAULT 0,
                stock_qty INTEGER NOT NULL DEFAULT 0,
                note TEXT DEFAULT '',
                display_order INTEGER DEFAULT 0,
                updated_at TEXT,
                updated_by TEXT
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS tech_warehouse_moves (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL,
                month_label TEXT NOT NULL DEFAULT 'Ручной ввод',
                name TEXT NOT NULL,
                invoice TEXT DEFAULT '',
                serial_number TEXT DEFAULT '',
                unit TEXT DEFAULT 'шт.',
                qty REAL NOT NULL,
                operation TEXT NOT NULL DEFAULT 'in',
                comment TEXT DEFAULT '',
                user_name TEXT DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        from inventory import migrate_inventory
        migrate_inventory(c)
        c.execute("""
            CREATE TABLE IF NOT EXISTS warehouse_movements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id INTEGER NOT NULL,
                tech_diff INTEGER DEFAULT 0,
                stock_diff INTEGER DEFAULT 0,
                user_name TEXT,
                created_at TEXT NOT NULL
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS visit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                user_name TEXT,
                path TEXT,
                ip TEXT,
                created_at TEXT NOT NULL
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS document_rows (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                section TEXT NOT NULL,
                data TEXT NOT NULL,
                created_at TEXT,
                updated_at TEXT
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS document_files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                section TEXT NOT NULL,
                filename TEXT NOT NULL,
                original_name TEXT,
                uploaded_by TEXT,
                created_at TEXT
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS document_schemas (
                section TEXT PRIMARY KEY,
                schema_json TEXT NOT NULL
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT DEFAULT '',
                created_by TEXT NOT NULL,
                assigned_to TEXT NOT NULL,
                due_date TEXT,
                status TEXT DEFAULT 'todo',
                user_note TEXT DEFAULT '',
                created_at TEXT,
                updated_at TEXT
            )
        """)
        
        # --- ТАБЛИЦЫ ДЛЯ БАЗЫ ЗНАНИЙ ---
        c.execute("""
            CREATE TABLE IF NOT EXISTS info_articles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL DEFAULT 'instructions',
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                author TEXT NOT NULL,
                created_at TEXT,
                updated_at TEXT
            )
        """)
        c.execute("""CREATE TABLE IF NOT EXISTS info_versions(
            id INTEGER PRIMARY KEY AUTOINCREMENT, article_id INTEGER NOT NULL,
            title TEXT NOT NULL, category TEXT NOT NULL, content TEXT NOT NULL,
            replaced_by TEXT NOT NULL, replaced_at TEXT NOT NULL)""")
        c.execute("CREATE INDEX IF NOT EXISTS info_version_index ON info_versions(article_id,id)")
        c.execute("""
            CREATE TABLE IF NOT EXISTS info_files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                article_id INTEGER NOT NULL,
                filename TEXT NOT NULL,
                original_name TEXT,
                file_type TEXT,
                uploaded_by TEXT,
                created_at TEXT
            )
        """)
        c.execute("""
            CREATE TABLE IF NOT EXISTS info_comments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                article_id INTEGER NOT NULL,
                user_name TEXT NOT NULL,
                text TEXT NOT NULL,
                created_at TEXT
            )
        """)

        # --- ИНДЕКСЫ ---
        c.execute("CREATE INDEX IF NOT EXISTS idx_items_status ON items(status)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_items_created ON items(created_by)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_tasks_assigned ON tasks(assigned_to)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_wh_movements_item ON warehouse_movements(item_id)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_info_comments_article ON info_comments(article_id)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_info_files_article ON info_files(article_id)")

        # --- МИГРАЦИИ ---
        for col, definition in [("permissions", "TEXT NOT NULL DEFAULT '[]'"), ("created_at", "TEXT")]:
            try: c.execute(f"ALTER TABLE users ADD COLUMN {col} {definition}")
            except sqlite3.OperationalError: pass

        # Видимость администраторов отделена от их полного доступа к разделам.
        user_columns = {r[1] for r in c.execute("PRAGMA table_info(users)")}
        for column in ("show_in_kiosk", "show_in_registry"):
            if column not in user_columns:
                c.execute(f"ALTER TABLE users ADD COLUMN {column} INTEGER NOT NULL DEFAULT 0")

        for col, definition in [("is_deleted", "INTEGER DEFAULT 0"), ("url", "TEXT DEFAULT ''"), ("reject_reason", "TEXT DEFAULT ''")]:
            try: c.execute(f"ALTER TABLE items ADD COLUMN {col} {definition}")
            except sqlite3.OperationalError: pass

        for col, definition in [
            ("updated_at", "TEXT"), ("updated_by", "TEXT"), ("note", "TEXT DEFAULT ''"),
            ("is_deleted", "INTEGER DEFAULT 0"), ("image_path", "TEXT DEFAULT ''"),
        ]:
            try: c.execute(f"ALTER TABLE batteries ADD COLUMN {col} {definition}")
            except sqlite3.OperationalError: pass

        for col, definition in [
            ("extra", "TEXT DEFAULT ''"), ("note", "TEXT DEFAULT ''"), ("display_order", "INTEGER DEFAULT 0"),
            ("updated_at", "TEXT"), ("updated_by", "TEXT"), ("is_deleted", "INTEGER DEFAULT 0"), ("image_path", "TEXT DEFAULT ''"),
        ]:
            try: c.execute(f"ALTER TABLE warehouse_items ADD COLUMN {col} {definition}")
            except sqlite3.OperationalError: pass

        c.execute("""
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entity_type TEXT NOT NULL, entity_id INTEGER, action TEXT NOT NULL,
                user_id INTEGER, user_name TEXT, details TEXT, created_at TEXT NOT NULL,
                old_data TEXT
            )
        """)
        try: c.execute("ALTER TABLE audit_log ADD COLUMN old_data TEXT")
        except sqlite3.OperationalError: pass
        c.execute("CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_log(created_at DESC)")

        migrate_kiosk_issues(c)
        # NULL issue_id фиксирует отмену запроса, который ещё мог быть в пути.
        c.execute("""CREATE TABLE IF NOT EXISTS kiosk_requests(
            terminal_id INTEGER NOT NULL, request_id TEXT NOT NULL,
            issue_id INTEGER, fingerprint TEXT,
            PRIMARY KEY(terminal_id, request_id))""")

        c.execute("""CREATE TABLE IF NOT EXISTS admin_meta(key TEXT PRIMARY KEY, value TEXT NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS admin_sessions(
            id INTEGER PRIMARY KEY AUTOINCREMENT, token TEXT UNIQUE, uid INTEGER NOT NULL,
            started INTEGER, seen INTEGER, ip TEXT, browser TEXT)""")
        c.execute("""CREATE TABLE IF NOT EXISTS admin_profiles(
            uid INTEGER PRIMARY KEY, blocked INTEGER DEFAULT 0, last_seen INTEGER DEFAULT 0,
            hide_kiosk INTEGER DEFAULT 0, hide_registry INTEGER DEFAULT 0,
            show_tasks INTEGER DEFAULT 1, avatar BLOB)""")
        maintenance.meta(conn, "version", maintenance.VERSION)
        row = c.execute("SELECT id FROM users WHERE username = 'admin'").fetchone()
        if not row:
            admin_hash = pwd_context.hash(ADMIN_PASSWORD)
            c.execute("INSERT INTO users (username, password_hash, role) VALUES ('admin', ?, 'admin')", (admin_hash,))

        if c.execute("SELECT COUNT(*) FROM batteries").fetchone()[0] == 0:
            c.executemany("INSERT INTO batteries (capacity, chemistry, category, quantity) VALUES (?, ?, ?, ?)", SEED_BATTERIES)

        if c.execute("SELECT COUNT(*) FROM warehouse_items").fetchone()[0] == 0:
            order = 0
            for sheet, name, extra, tech, stock in SEED_WAREHOUSE:
                order += 10
                c.execute("INSERT INTO warehouse_items (sheet, name, extra, tech_qty, stock_qty, display_order) VALUES (?, ?, ?, ?, ?, ?)", (sheet, name, extra, tech, stock, order))

        c.execute("""CREATE TABLE IF NOT EXISTS print_models (
            id INTEGER PRIMARY KEY, title TEXT NOT NULL, category TEXT NOT NULL,
            material TEXT NOT NULL, tags TEXT NOT NULL, notes TEXT NOT NULL,
            archived INTEGER NOT NULL DEFAULT 0, version INTEGER NOT NULL DEFAULT 1,
            revision INTEGER NOT NULL DEFAULT 1, updated TEXT NOT NULL
        )""")
        model_columns = {r[1] for r in c.execute("PRAGMA table_info(print_models)")}
        for field in ("made", "issued", "as_set"):
            if field not in model_columns:
                c.execute(f"ALTER TABLE print_models ADD COLUMN {field} INTEGER NOT NULL DEFAULT 0")
        c.execute("""CREATE TABLE IF NOT EXISTS print_issues(
            id INTEGER PRIMARY KEY AUTOINCREMENT, model_id INTEGER NOT NULL,
            receipt INTEGER, qty INTEGER NOT NULL, unit TEXT NOT NULL,
            recipient TEXT NOT NULL, issued_at TEXT NOT NULL)""")
        for table in ("print_models", "print_issues"):
            if not any(r[1] == "set_size" for r in c.execute(f"PRAGMA table_info({table})")):
                c.execute(f"ALTER TABLE {table} ADD COLUMN set_size INTEGER NOT NULL DEFAULT 1 CHECK(set_size>=1)")
        c.execute("""CREATE TABLE IF NOT EXISTS print_files (
            model_id INTEGER NOT NULL REFERENCES print_models(id), version INTEGER NOT NULL,
            filename TEXT NOT NULL, token TEXT NOT NULL UNIQUE, size INTEGER NOT NULL,
            format TEXT NOT NULL, author TEXT NOT NULL, created TEXT NOT NULL,
            dimensions TEXT NOT NULL, preview INTEGER NOT NULL, changes TEXT NOT NULL,
            PRIMARY KEY(model_id, version)
        )""")
        c.execute("""CREATE TABLE IF NOT EXISTS print_plates (
            id INTEGER PRIMARY KEY, model_id INTEGER NOT NULL, version INTEGER NOT NULL,
            filename TEXT NOT NULL, token TEXT NOT NULL UNIQUE, size INTEGER NOT NULL,
            author TEXT NOT NULL, created TEXT NOT NULL, preview INTEGER NOT NULL,
            FOREIGN KEY(model_id,version) REFERENCES print_files(model_id,version)
        )""")
        c.execute("CREATE INDEX IF NOT EXISTS print_plates_version ON print_plates(model_id,version)")
        # Один проект 3MF может содержать несколько независимых столов.
        c.execute("""CREATE TABLE IF NOT EXISTS print_sheet_state (
            token TEXT NOT NULL, sheet INTEGER NOT NULL, label TEXT NOT NULL DEFAULT '',
            removed INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(token,sheet)
        )""")
        migrate_unit_stock(c)
        from inventory import migrate_coverage
        migrate_coverage(c)
        from stock_details import migrate_cards
        migrate_cards(c)
        from stock_labels import migrate_labels
        migrate_labels(c)
        # Отдельные краткоживущие корзины. Существующие выдачи и справочники не меняются.
        c.execute("""CREATE TABLE IF NOT EXISTS kiosk_scans (
            id INTEGER PRIMARY KEY AUTOINCREMENT, owner TEXT NOT NULL, invite TEXT UNIQUE,
            phone TEXT UNIQUE, state TEXT NOT NULL, expires INTEGER NOT NULL,
            revision INTEGER NOT NULL DEFAULT 0, items TEXT NOT NULL DEFAULT '[]', receipt INTEGER)""")
        if not any(r[1] == "receipt" for r in c.execute("PRAGMA table_info(kiosk_scans)")):
            c.execute("ALTER TABLE kiosk_scans ADD COLUMN receipt INTEGER")
        c.execute("CREATE INDEX IF NOT EXISTS scan_owner ON kiosk_scans(owner, expires)")
        c.execute("""CREATE TABLE IF NOT EXISTS model_labels (
            model_id INTEGER PRIMARY KEY REFERENCES print_models(id), token TEXT NOT NULL UNIQUE)""")
        c.execute("CREATE INDEX IF NOT EXISTS idx_tech_balance ON tech_warehouse_moves(archived,name,category,unit,id,operation,qty)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_unit_issue ON unit_moves(COALESCE(issue_id,-id))")
        c.execute("CREATE INDEX IF NOT EXISTS idx_visit_lookup ON visit_log(user_name,path,created_at)")
        c.execute("""CREATE INDEX IF NOT EXISTS idx_tech_kiosk_date ON tech_warehouse_moves(created_at,user_name)
                     WHERE operation='out' AND month_label='Киоск (планшет)'""")
        c.execute("""CREATE INDEX IF NOT EXISTS idx_tech_phone_date ON tech_warehouse_moves(created_at,user_name)
                     WHERE operation='out' AND month_label='С телефона'""")
        c.execute("""CREATE TABLE IF NOT EXISTS registry_version(
            id INTEGER PRIMARY KEY CHECK(id=1), token TEXT NOT NULL)""")
        c.execute("INSERT OR IGNORE INTO registry_version VALUES(1,hex(randomblob(16)))")
        for action in ("INSERT", "DELETE", "UPDATE"):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS registry_version_{action}
                AFTER {action} ON items BEGIN
                    UPDATE registry_version SET token=hex(randomblob(16)) WHERE id=1;
                END""")
        # Маркер меняется в той же транзакции, что и остатки, включая импорт,
        # архивирование и правки из других процессов. Откат отменяет оба изменения.
        c.execute("""CREATE TABLE IF NOT EXISTS kiosk_catalog_version(
            id INTEGER PRIMARY KEY CHECK(id=1), token TEXT NOT NULL)""")
        c.execute("INSERT OR IGNORE INTO kiosk_catalog_version VALUES(1,hex(randomblob(16)))")
        for action in ("INSERT", "DELETE", "UPDATE OF name,category,unit,operation,qty,archived"):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS kiosk_catalog_{action.split()[0]}
                AFTER {action} ON tech_warehouse_moves BEGIN
                    UPDATE kiosk_catalog_version SET token=hex(randomblob(16)) WHERE id=1;
                END""")
        # Поиск включает модели до первой печати и неполные комплекты.
        for event, suffix in (("INSERT", "insert"), ("DELETE", "delete"), ("UPDATE OF set_size", "size")):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS kiosk_print_{suffix}
                AFTER {event} ON print_models BEGIN
                    UPDATE kiosk_catalog_version SET token=hex(randomblob(16)) WHERE id=1;
                END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS kiosk_print_update
            AFTER UPDATE OF title,archived,made,issued,as_set ON print_models BEGIN
                UPDATE kiosk_catalog_version SET token=hex(randomblob(16)) WHERE id=1;
            END""")
        from printer_migration import migrate_printers
        migrate_printers(c)
        from printer_history import init_history
        from notifications import migrate_notifications
        from print_receiving import init_receiving
        init_history(c)
        init_receiving(c)
        from printer_idle import init_idle
        init_idle(c)
        migrate_notifications(c)
        conn.commit()


def get_db():
    conn = sqlite3.connect(DB_NAME, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()

maintenance.prepare()
init_db()
