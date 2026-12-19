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
        orig = stock()
        d = post("start")
        d = post("save", d, **item("Бумага", 3))
        post("save", d, status=409, **item("Бумага", 4))
        post("save", d, status=422, **item("Папка", -1))
        assert stock() == orig and post("start")["items"] == d["items"]
        post("cancel", d)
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
        actor.update(role="user", permissions='["tech_warehouse.edit"]')
        post("remove", status=403, confirm=True, **args)
        d = post("start")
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
