"""Изолированная миграция настроек фермы."""


def migrate_printers(c):
    # Настройки фермы печати. Не изменяет складские остатки.
    c.execute("""CREATE TABLE IF NOT EXISTS farm_printers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL CHECK(length(trim(name)) BETWEEN 1 AND 100),
        model TEXT NOT NULL DEFAULT 'H2S',
        host TEXT NOT NULL UNIQUE,
        serial TEXT NOT NULL UNIQUE,
        enabled INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0,1)),
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""")
    if not any(r[1] == "access_cipher" for r in c.execute("PRAGMA table_info(farm_printers)")):
        c.execute("ALTER TABLE farm_printers ADD COLUMN access_cipher TEXT NOT NULL DEFAULT ''")

    if not any(r[1] == "camera_preview" for r in c.execute("PRAGMA table_info(farm_printers)")):
        c.execute("ALTER TABLE farm_printers ADD COLUMN camera_preview INTEGER NOT NULL DEFAULT 1 CHECK(camera_preview IN (0,1))")
