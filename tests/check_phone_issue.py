"""Самостоятельная выдача с телефона. Отдельная временная база без реальных остатков."""
import os
import secrets
import sqlite3
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit, parse_qs

from check_scan import ROOT, seed, labels, login


def run():
    from config import DB_NAME
    from database import init_db

    seed()
    db = sqlite3.connect(DB_NAME)
    admin = login("admin")
    desk = login("Desk")
    tech_qr, unit_qr, model_qr = labels(admin)
    tech, unit, model = [parse_qs(urlsplit(v["url"]).query)["label"][0]
                         for v in (tech_qr, unit_qr, model_qr)]
    api = "/api/scan/"
    with db:
        db.execute("INSERT INTO users(username) VALUES('Только имя')")
        db.execute("INSERT INTO users(username) VALUES('Скрытый')")
        db.execute("INSERT INTO admin_profiles(uid,hide_kiosk) SELECT id,1 FROM users WHERE username='Скрытый'")

    def device():
        mobile = login()
        mobile.headers.update({"Authorization":"Bearer "+secrets.token_hex(32),
                               "user-agent":"Mobile", "accept":"text/html"})
        return mobile

    def begin(client, token=tech, kind="tech"):
        return client.post(api+"start",json={"kind":kind,"label":token})

    def add(client, revision, label, action="scan", **values):
        return client.post(api+"cart",json=dict(revision=revision,label=label,action=action,**values))

    def submit(client, rev, name="Только имя", **extra):
        return client.post(api+"checkout",json=dict(revision=rev,recipient=name,**extra))

    def out():
        return db.execute("""SELECT qty,issue_id,user_name,month_label FROM tech_warehouse_moves
                              WHERE operation='out'""").fetchall()

    a, b = device(), device()
    for qr, kind, token in [(tech_qr,"tech",tech),(model_qr,"model",model)]:
        res = a.get(qr["url"])
        assert res.status_code == 303 and res.headers["location"] == f"/scan#item={kind}.{token}"
        assert res.headers["cache-control"] == "no-store"
        staff = admin.get(qr["url"], headers={"user-agent":"Mobile"})
        assert staff.headers["location"] == f"/scan#item={kind}.{token}&card=1"
        card = admin.get(qr["url"].split("#")[0]+"&card=1", headers={"user-agent":"Mobile"})
        if kind == "tech":
            assert card.status_code == 200 and 'data-label-ref="' in card.text
        else:
            assert card.headers["location"] == "/models#"+qr["url"].split("#")[1]
    assert a.get(unit_qr["url"]).headers["location"].startswith("/login?scan=warehouse.")
    assert a.get(tech_qr["url"]+"&card=1").headers["location"].startswith("/login?scan=tech_warehouse.")
    assert not db.execute("SELECT COUNT(*) FROM kiosk_scans").fetchone()[0]
    assert begin(a,unit).status_code == 404
    assert begin(a,model).status_code == 404
    assert begin(a,"e"*32).status_code == 404
    assert a.get(api+"recipients").status_code == 410
    assert submit(a,1).status_code == 410
    start = begin(a).json()
    assert start["direct"] and start["items"][0]["qty"] == 1
    assert "balance" not in start["items"][0] and "recipients" not in start
    assert start["seconds"] > 1700 and begin(a).json()["revision"] == 1
    assert desk.post("/api/kiosk/scan/invite").is_success
    assert desk.get("/api/kiosk/scan").json() == []
    assert desk.post(f'/api/kiosk/scan/{start["id"]}',json=dict(action="take",revision=1)).status_code == 409
    assert a.get("/api/kiosk/items").status_code == 401
    assert a.get("/api/kiosk/inventory?recipients=true").status_code == 401
    assert a.get("/api/models").status_code == 401
    assert a.post("/api/kiosk/basket",json={}).status_code == 401
    assert add(a,1,unit).status_code == 404
    assert add(a,1,tech,"ready").status_code == 409
    assert add(a,1,tech,"set",qty=1.5).is_success
    assert add(a,2,model).is_success
    assert not out()
    assert not db.execute("SELECT COUNT(*) FROM print_issues").fetchone()[0]
    assert a.get(api+"recipients").json() == {"revision":3,"recipients":["Анна","Только имя"]}
    assert submit(a,3,items=[]).status_code == 422
    for name in ("Desk","Скрытый","admin","Чужой"):
        assert submit(a,3,name).status_code == 422
    assert submit(a,2).status_code == 409

    # После проверки корзины скрыли получателя или изменили размер комплекта.
    with db:
        db.execute("INSERT INTO admin_profiles(uid,hide_kiosk) SELECT id,1 FROM users WHERE username='Только имя'")
        db.execute("UPDATE users SET show_in_kiosk=1 WHERE role='admin'")
    assert submit(a,3).status_code == 422
    assert "admin" in a.get(api+"recipients").json()["recipients"]
    with db:
        db.execute("UPDATE admin_profiles SET hide_kiosk=0 WHERE uid=(SELECT id FROM users WHERE username='Только имя')")
        db.execute("UPDATE print_models SET set_size=2")
    assert submit(a,3).status_code == 409
    assert not out()
    with db:
        db.execute("UPDATE print_models SET set_size=4")
    init_db()
    with ThreadPoolExecutor(2) as pool:
        responses = list(pool.map(lambda _: submit(a,3),range(2)))
    assert all(v.is_success for v in responses),[r.text for r in responses]
    done = responses[0].json()
    assert done["state"] == "done" and done["receipt"] and not done["items"]
    for retry in (responses[1].json(), a.get(api+"state").json()):
        assert retry["receipt"] == done["receipt"] and retry["state"] == "done" and not retry["items"]
    assert out() == [(1.5,done["receipt"],"Только имя","С телефона")]
    assert db.execute("SELECT issued FROM print_models").fetchone() == (4,)
    assert db.execute("SELECT receipt,recipient FROM print_issues").fetchone() == (done["receipt"],"Только имя")
    assert a.get(api+"recipients").status_code == 409
    assert add(a,4,tech).status_code == 409
    assert not db.execute("SELECT COUNT(*) FROM unit_moves WHERE operation='out'").fetchone()[0]
    details = db.execute("SELECT user_id,user_name,details FROM audit_log WHERE details LIKE 'С телефона · Выдача%'").fetchall()
    assert len(details) == 2 and all(r[0] is None and r[1]=="TRMK Scan" and "Только имя" in r[2] for r in details)
    assert 'С телефона</span>' in admin.get("/uchet/tech-warehouse?tab=moves").text
    report = admin.get("/api/admin/warehouse-analytics?days=0").json()
    assert report["summary"]["issues"] == 1

    # Две независимые корзины претендуют на последний полный комплект.
    c = device()
    assert begin(b,model,"model").is_success and begin(c,model,"model").is_success
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda client: submit(client,1,"Анна"),[b,c]))
    assert sorted(r.status_code for r in results) == [200,409]
    assert db.execute("SELECT issued FROM print_models").fetchone() == (8,)
    assert db.execute("SELECT COUNT(*) FROM print_issues").fetchone() == (2,)
    d = device()
    assert begin(d).is_success
    assert add(d,1,tech,"remove").is_success
    assert d.get(api+"recipients").status_code == submit(d,2).status_code == 409
    assert add(d,2,tech).is_success
    with db:
        db.execute("UPDATE kiosk_scans SET expires=0 WHERE owner='phone'")
    assert submit(d,3).status_code == 410
    assert len(out()) == 1
    db.close()
    print("OK: direct label, phone checkout, recipient eligibility, concurrent issues, retry, history, expiry")


if __name__ == "__main__":
    sys.path.insert(0,str(ROOT))
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        run()
