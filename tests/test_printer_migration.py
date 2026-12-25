import json
import sqlite3
import unittest
from unittest.mock import patch
from printer_migration import migrate_printers
from fastapi import HTTPException
from security import require_perm, user_can


class MigrationTests(unittest.TestCase):
    def test_existing_data_and_repeat(self):
        with sqlite3.connect(":memory:") as db:
            db.execute("CREATE TABLE warehouse_items(id INTEGER, qty INTEGER)")
            db.execute("INSERT INTO warehouse_items VALUES(1, 42)")
            db.execute("CREATE TABLE farm_printers(id INTEGER PRIMARY KEY, name TEXT, model TEXT, host TEXT, serial TEXT, enabled INTEGER, created_at TEXT)")
            db.execute("INSERT INTO farm_printers VALUES(1,'Printer','H2S','10.0.0.1','ABC',1,'2026-01-01')")
            migrate_printers(db)
            self.assertEqual(db.execute("SELECT access_cipher FROM farm_printers").fetchone(), ("",))
            db.execute("UPDATE farm_printers SET access_cipher='test-cipher'")
            migrate_printers(db)
            self.assertEqual(db.execute("SELECT name,access_cipher FROM farm_printers").fetchone(), ("Printer","test-cipher"))
            self.assertEqual(db.execute("SELECT * FROM warehouse_items").fetchall(), [(1,42)])

    def test_new_database(self):
        with sqlite3.connect(":memory:") as db:
            migrate_printers(db)
            migrate_printers(db)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM farm_printers").fetchone(), (0,))


class PermissionTests(unittest.TestCase):
    def test_permissions(self):
        for role, perms, view, manage in [
            ("admin", [], True, True),
            ("user", [], False, False),
            ("user", ["menu.printers"], True, False),
            ("user", ["menu.printers", "printers.manage"], True, True),
            ("user", ["kiosk", "menu.printers", "printers.manage"], False, False),
        ]:
            user = {"role": role, "permissions": json.dumps(perms)}
            with self.subTest(role=role, perms=perms):
                self.assertEqual(user_can(user, "menu.printers"), view)
                self.assertEqual(user_can(user, "printers.manage"), manage)
                with patch("security.get_session_user", return_value=user):
                    if view:
                        self.assertEqual(require_perm(None, None, "menu.printers"), user)
                    else:
                        with self.assertRaises(HTTPException) as error:
                            require_perm(None, None, "menu.printers")
                        self.assertEqual(error.exception.status_code, 403)
