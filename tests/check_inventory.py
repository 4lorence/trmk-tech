"""Run as a standalone script. All writes go into a temporary directory."""

import os
import sqlite3
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch


def run():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from routers import tech_warehouse as wh, kiosk
    import database

    app = FastAPI()
    app.include_router(wh.router)
    app.include_router(kiosk.router)
    app.dependency_overrides[kiosk.require_terminal] = lambda: dict(id=3,username="Терминал")
    with sqlite3.connect(database.DB_NAME) as db:
        db.execute("INSERT INTO users(username,role,password_hash) VALUES('Тест','user','')")
    client = TestClient(app)
    path = "/uchet/tech-warehouse"
    actor = dict(id=1, username="Тест", role="admin")

    def post(op, d=None, status=200, **args):
        d = d or {}
        res = client.post(
            path + "/inventory",
            json=dict(op=op, id=d.get("id"), version=d.get("version"), **args),
        )
        assert res.status_code == status, res.text
        return res.json()

    def stock():
        return client.get("/api/kiosk/items").json()

    def item(name, balance):
        return dict(name=name, category="основной", unit="шт.", balance=balance)

    with patch.object(wh, "get_session_user", return_value=actor):
        for name in ["Ящик", "болт 10", "Болт 2", "Альбом"]:
            assert (
                client.post(path + "/move", data=dict(name=name, qty=5)).status_code
                == 200
            )
        assert [x["name"] for x in stock()] == ["Альбом", "Болт 2", "болт 10", "Ящик"]
        kiosk_url = "/api/kiosk/inventory"
        assert client.get(kiosk_url).json() == {"active": None, "finished": ""}
        status_url = path + "/inventory/status"
        assert client.get(status_url).json() is None
        orig = stock()
        d = post("start")
        kiosk_state = client.get(kiosk_url)
        assert kiosk_state.headers["cache-control"] == "no-store"
        assert kiosk_state.json()["active"] == {"id": d["id"], "author": "admin"}
        assert (
            client.get(status_url).json()
            == d["active_count"]
            == dict(id=d["id"], author="Тест", own=True, can_open=True)
        )
        other = dict(
            id=999,
            username="Другой",
            role="user",
            permissions='["menu.tech_warehouse","tech_warehouse.inventory"]',
        )
        with patch.object(wh, "get_session_user", return_value=other):
            state = client.get(status_url).json()
            assert state["id"] == d["id"] and not state["own"] and not state["can_open"]
            post("start", status=409)
            other["permissions"] = '["menu.warehouse"]'
            assert client.get(status_url).status_code == 403
        d = post("save", d, **item("Бумага", 3))
        post("save", d, status=409, **item("Бумага", 4))
        post("save", d, status=422, **item("Папка", -1))
        assert stock() == orig and post("start")["items"] == d["items"]
        post("cancel", d)
        assert client.get(kiosk_url).json()["active"] is None
        post("start", resume=d["id"], status=409)
        assert client.get(status_url).json() is None
        assert not client.get("/api/kiosk/items").headers["x-inventory-date"]
        d = post("start")
        d = post("save", d, key="1", **item("Ящик", 12))
        post("delete", d, key="2", status=403)
        d = post("delete", d, key="2", confirm=True)
        d = post("save", d, key="3", **item("Винт", 2))
        d = post("save", d, **item("Бумага", 3))
        assert stock() == orig
        take = dict(name="Альбом", qty=1, user_name="Тест")
        assert client.post("/api/kiosk/take", json=take).is_success
        post("finish", d, status=409)
        d = post("refresh", d)
        post("finish", d, status=409)
        d = post("save", d, key=d["review"][0], **item("Альбом", 4))
        real_audit = wh._audit

        def fail_on_finish(*args):
            if "завершена" in args[-1]:
                raise RuntimeError("test rollback")
            real_audit(*args)

        before_finish = stock()
        with patch.object(wh, "_audit", fail_on_finish):
            try:
                post("finish", d)
            except RuntimeError as err:
                assert str(err) == "test rollback"
            else:
                raise AssertionError("Expected rollback")
        assert (
            stock() == before_finish
            and not client.get("/api/kiosk/items").headers["x-inventory-date"]
        )
        date = post("finish", d)["finished"]
        assert client.get(kiosk_url).json() == {"active": None, "finished": date}
        assert client.get(status_url).json() is None
        post("finish", d, status=409)
        assert stock() == [
            item("Альбом", 4),
            item("Бумага", 3),
            item("Винт", 2),
            item("Ящик", 12),
        ]
        assert date in client.get(path + "?tab=moves").text
        assert date == client.get("/api/kiosk/items").headers["x-inventory-date"]
        d = post("start")
        ref = next(k for k, r in d["base"].items() if r["name"] == "Альбом")
        post("cancel", d)
        args = dict(ref=ref, moves=2, balance=4)
        post("remove", status=403, **args)
        post("remove", confirm=True, **args)
        assert len(stock()) == 3
        assert client.post("/api/kiosk/take", json=take).status_code == 409
        assert "Альбом" in client.get(path + "?tab=moves").text
        from io import BytesIO
        from openpyxl import load_workbook
        from templates.admin import _render_user_row

        reports = path + "/reports"
        page = client.get(reports)
        assert page.status_code == 200 and "Сводная ведомость" in page.text
        assert "Альбом" in page.text and "болт 10" in page.text and "Винт" in page.text
        xlsx = client.get(reports + "?xlsx=true")
        sheet = load_workbook(BytesIO(xlsx.content)).active
        assert sheet["A2"].value == date + " · Тест"
        assert "Излишек 1" in sheet["A3"].value and "Недостача 1" in sheet["A3"].value
        lines = {r[0]: r for r in sheet.iter_rows(min_row=5, values_only=True)}
        assert lines["Ящик"][3:] == (5, 12, 7, "Изменено")
        assert lines["Бумага"][3:] == (0, 3, 3, "Добавлено")
        assert lines["болт 10"][3:] == (5, 0, -5, "Удалено")
        assert client.get(reports + "?number=1").status_code == 404
        assert "Бумага" in client.get(path, params={"q": "бУм"}).text
        assert (
            client.get(path, params={"q": "бУм"}).text.count('class="row-arrow-btn"')
            == 1
        )
        actor.update(role="user", permissions='["menu.tech_warehouse","tech_warehouse.edit"]')
        post("remove", status=403, confirm=True, **args)
        post("start", status=403)
        assert client.get(reports).status_code == 403
        assert 'data-perm="tech_warehouse.inventory"' in _render_user_row(actor)
        actor["permissions"] = '["menu.tech_warehouse","tech_warehouse.reports"]'
        assert client.get(reports).status_code == 200
        post("start", status=403)
        actor["permissions"] = '["menu.tech_warehouse","tech_warehouse.inventory"]'
        d = post("start")
        actor["permissions"] = '["menu.tech_warehouse","tech_warehouse.edit"]'
        post("finish", d, status=403)
        actor["permissions"] = '["menu.tech_warehouse","tech_warehouse.inventory"]'
        post("delete", d, status=403, confirm=True, key=next(iter(d["items"])))
        post("cancel", d)
        database.init_db()
        assert len(stock()) == 3
        with sqlite3.connect(database.DB_NAME) as db:
            details = " ".join(
                r[0] for r in db.execute("SELECT details FROM audit_log")
            )
            for phrase in [
                "черновик",
                "отменена",
                "завершена",
                "Киоск",
                "Удалено наименование",
                "Винт",
            ]:
                assert phrase in details, phrase
        # Пагинация, отдельные остатки и импорт по названию листа
        actor.update(role="admin")
        aid = "гуманитарная помощь"
        from openpyxl import Workbook

        wb = Workbook()
        ws = wb.active
        ws.title = "Гуманитарная помощь"
        ws.append(["Название", "Накладная", "Номер", "Ед.", "Количество"])
        for i in range(261):
            ws.append([f"Набор {i}", None, None, "шт.", 10])
        buf = BytesIO()
        wb.save(buf)
        assert client.post(
            path + "/import", files={"file": ("stock.xlsx", buf.getvalue())}
        ).is_success

        def page_rows(count, **params):
            html = client.get(path, params={"category": aid, **params}).text
            marker = 'class="row-arrow-btn"' if params.get("tab") != "moves" else "<tr>"
            assert html.split("<tbody>")[1].split("</tbody>")[0].count(marker) == count
            return html

        page_rows(20)
        page_rows(50, size="50")
        page_rows(11, page=6)
        page_rows(261, size="all")
        page_rows(1, size="20", q="НАБОР 260")
        page_rows(1, page=99)
        page_rows(1, tab="moves", page=14)
        page_rows(261, tab="moves", size="all")
        client.post(
            path + "/move", data=dict(name="Набор 0", category="основной", qty=9)
        )
        client.post(path + "/move", data=dict(name="Набор 0", category=aid, qty=3))
        d = post("start")
        k = next(
            k
            for k, r in d["items"].items()
            if r["name"] == "Набор 0" and r["category"] == aid
        )
        assert d["items"][k]["balance"] == 13
        before_import = stock()
        assert client.post(
            path + "/import", files={"file": ("stock.xlsx", buf.getvalue())},
            data={"clear_existing":"1"},
        ).status_code == 409
        assert stock() == before_import
        d = post("save", d, key=k, **{**item("Набор 0", 7), "category": aid})
        post("finish", d)
        assert client.post(
            "/api/kiosk/take",
            json=dict(name="Набор 0", category=aid, qty=1, user_name="Тест"),
        ).is_success
        assert {
            r["category"]: r["balance"] for r in stock() if r["name"] == "Набор 0"
        } == {aid: 6, "основной": 9}
        assert aid in client.get(reports).text
        print(
            "OK: inventory, conflict, history, sort, kiosk, permissions, audit, restart"
        )


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    cwd = os.getcwd()
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        try:
            run()
        finally:
            os.chdir(cwd)
