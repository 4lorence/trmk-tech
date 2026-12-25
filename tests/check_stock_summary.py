"""Разные единицы, фильтры, история и ограниченные подсказки двух складов."""
import os
import re
import sqlite3
import sys
import tempfile
from html import unescape
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient


def run():
    from app import app
    import database
    from security import pwd_context
    from stock_config import UNIT, TECH

    admin = TestClient(app, follow_redirects=False)
    reader = TestClient(app, follow_redirects=False)
    db = sqlite3.connect(database.DB_NAME)
    hashed = pwd_context.hash("test-only")
    with db:
        db.execute("UPDATE users SET password_hash=? WHERE role='admin'", (hashed,))
        db.execute("""INSERT INTO users(username,password_hash,role,permissions)
                      VALUES ('Reader',?,'user','["menu.warehouse"]')""", (hashed,))
        for store in (TECH, UNIT):
            main, extra = store.categories[:2]
            db.executemany(f"INSERT INTO {store.moves}(name,category,qty,unit,invoice) VALUES(?,?,?,?,'проверка')", [
                ("Кабель", main, 305, "м"), ("Кабель", main, 7, "шт."),
                ("Кабель", main, 5, "шт."), ("Винт", main, 2, "шт."),
                ("Провод", main, 0, "м"), ("Другое", extra, 9, "кг")])
            db.executemany(f"INSERT INTO {store.cards} VALUES(?,?,?,?,?)", [
                ("Кабель", main, "шт.", 12, "Зелёный ящик"),
                ("Винт", main, "шт.", 4, ""), ("Провод", main, "м", 1, "")])
            db.execute(f"INSERT INTO {store.notes} VALUES(?,?,?,?)", ("Кабель", main, "м", "Заметка"))
            db.execute(f"INSERT INTO {store.photos} VALUES(?,?,?,?)", ("Кабель", main, "м", "cable.jpg"))
            db.execute(f"INSERT INTO {store.moves}(name,category,qty,archived) VALUES(?,?,1,1)",
                       ("Ёлка-777", main))
        db.executemany(f"INSERT INTO {UNIT.moves}(name,category,qty) VALUES(?,?,1)",
                       [(f"Товар {i}", UNIT.categories[1]) for i in range(250)])
    for client, login in ((admin, "admin"), (reader, "Reader")):
        assert client.post("/login", data=dict(username=login, password="test-only")).status_code == 303
    assert reader.get(TECH.path + "/suggestions").status_code == 403
    assert reader.get(UNIT.path + "/suggestions", params=dict(q="товар")).json() == [
        f"Товар {i}" for i in range(12)]
    assert admin.get(TECH.path + "/suggestions", params=dict(q="Товар")).json() == []
    assert admin.get(UNIT.path + "/suggestions", params=dict(q="Товар", category=UNIT.categories[0])).json() == []
    for store in (TECH, UNIT):
        params = dict(q="проверка", category=store.categories[0], size="20", sort="-name")
        html = admin.get(store.path, params=params).text
        dialog = html.split('<dialog id="unitTotals"', 1)[1].split('</dialog>', 1)[0]
        assert '<h3>м</h3>' in dialog and '<h3>шт.</h3>' in dialog
        assert 'Остаток</dt><dd>305</dd>' in dialog and 'Остаток</dt><dd>14</dd>' in dialog
        metrics = re.findall(r'class="stock-metric (\w+)".*?href="([^"]+)".*?<b>(\d+)</b>', html)
        assert [(code, int(n)) for code, _, n in metrics] == [
            ("all", 4), ("available", 1), ("depleted", 2), ("empty", 1)]
        for code, url, n in metrics:
            response = admin.get(unescape(url))
            assert response.url.params["category"] == params["category"]
            assert response.url.params["sort"] == "-name"
            assert response.text.count('class="stock-line"') == int(n)
            assert f'class="stock-metric {code}" aria-current="true"' in response.text
        for term in ("зеленый", "заметка"):
            result = admin.get(store.path, params=dict(q=term)).text
            assert result.count('class="stock-line"') == 1
            assert ("cable.jpg" in result) == (term == "заметка")
        assert admin.get(store.path + "/suggestions", params=dict(q="елка-777")).json() == []
        assert admin.get(store.path + "/suggestions", params=dict(q="елка-777", tab="moves")).json() == ["Ёлка-777"]
        with patch("routers.tech_warehouse.stock_rows", side_effect=AssertionError):
            history = admin.get(store.path, params=dict(tab="moves", q="елка-777")).text
            assert "Операций <b>1</b>" in history and "Ёлка-777" in history
    page = admin.get(UNIT.path, params=dict(size="20", q="Товар")).text
    assert "Товар 249" not in page and page.count('class="stock-line"') == 20
    assert admin.get(UNIT.path, params=dict(size="all", q="Товар")).text.count('class="stock-line"') == 250
    db.close()
    print("OK: independent position counts, search suggestions, attachments and history")


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        run()
