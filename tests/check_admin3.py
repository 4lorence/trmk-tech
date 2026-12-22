"""Simulate upgrade, two independent drafts and recovery without a production DB."""
import io
import os
import sqlite3
import sys
import tempfile
import zipfile
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image


def run():
    from app import app
    import database
    import maintenance as m
    from security import pwd_context

    password = pwd_context.hash("test-only")
    with sqlite3.connect(m.DB) as db:
        db.execute("UPDATE users SET password_hash=?", (password,))
        uid = db.execute("""INSERT INTO users(username,password_hash,permissions)
                       VALUES('Тест',?,'["menu.tasks"]')""", (password,)).lastrowid
        db.execute("INSERT INTO tasks(title,assigned_to,created_by) VALUES ('Тест','Тест','Тест')")
        for table in ("unit_counts","tech_counts"):
            db.execute(f"INSERT INTO {table}(owner,version,state,payload) VALUES(?,17,'draft',?)",
                       (uid, table + "-сохранено"))
        for table in ("admin_profiles","admin_meta","admin_sessions"):
            db.execute("DROP TABLE " + table)
    files = [Path(p) for p in ("static/uploads/documents/sample.pdf", "model_files/mesh", "static/uploads/photo.jpg")]
    for path in files:
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(b"original")
    m.prepare()
    assert len(m.catalog(m.LOCAL)) == 1
    database.init_db()
    m.prepare()
    assert len(m.catalog(m.LOCAL)) == 1
    admin, other, reader = [TestClient(app, follow_redirects=False) for _ in range(3)]

    def login(client, name="admin"):
        r = client.post("/login", data=dict(username=name,password="test-only"))
        return r.headers["location"]

    assert login(admin) == login(other) == "/"
    assert login(reader,"Тест") == "/tasks"
    for _ in range(2):
        assert reader.get("/tasks", headers={"Accept":"text/html"}).is_success
    with sqlite3.connect(m.DB) as db:
        assert db.execute("SELECT user_id,user_name FROM visit_log WHERE path='/tasks'").fetchall()==[(uid,"Тест")]
    api = "/api/admin/"
    path = api + f"users/{uid}/"
    assert reader.get(api+"overview").status_code == reader.post(api+"backups").status_code == 403
    data = admin.get(api+"overview").json()
    assert len(data["sessions"]) == 3 and "password_hash" not in str(data)
    sid = next(r["id"] for r in data["sessions"] if not r["current"] and r["username"]=="admin")
    assert admin.delete(api+f"sessions/{sid}").is_success
    assert other.get(api+"overview").status_code == 401
    assert admin.post(path+"access?action=day").status_code == 409
    assert admin.delete(path.rstrip("/")).status_code == 409
    assert admin.patch(path+"permissions", json={"permissions":[]}).status_code == 409
    assert admin.post(api+f"users/{data['me']}/access?action=block").status_code == 409
    assert admin.patch(path+"profile", json=dict(username="Новое",role="user",tasks=True,kiosk=False,registry=True)).is_success
    assert reader.get("/api/tasks").status_code == 401
    assert login(reader,"Новое") == "/tasks" and len(reader.get("/api/tasks").json())==1
    buf=io.BytesIO()
    Image.new("RGB",(4,4)).save(buf,"PNG")
    assert admin.post(path+"avatar",files={"photo":("a.png",buf.getvalue())}).is_success
    assert admin.get(path+"avatar").content.startswith(b"\xff\xd8")
    cfg = dict(data["settings"],hour=0,retention=7)
    assert admin.put(api+"settings",json=cfg).is_success
    assert m.backup("daily") and not m.backup("daily")
    name = admin.post(api+"backups").json()["name"]
    job = dict(name=name,external=False)
    assert admin.post(api+"backups/verify",json=job).is_success
    assert admin.post(api+"backups/restore",json=job).status_code==422
    job["confirmation"]="ВОССТАНОВИТЬ"
    assert admin.post(api+"backups/restore",json=job).is_success
    assert admin.post(api+"backups/cancel",json=job).is_success and not m.PENDING.exists()
    with zipfile.ZipFile(io.BytesIO(admin.get(api+"backups/"+name).content)) as z:
        assert all(z.read(str(path))==b"original" for path in files)
    bad = m.LOCAL / name.replace("manual","daily")
    bad.write_bytes(b"not a zip")
    assert admin.post(api+"backups/restore",json=dict(job,name=bad.name)).status_code==409
    assert not m.PENDING.exists()
    assert admin.post(api+"backups/restore",json=job).is_success
    with db:
        for table in ("unit_counts","tech_counts"):
            db.execute(f"UPDATE {table} SET state='changed'")
    db.close()
    assert admin.post(path+"access?action=hour").is_success
    assert login(reader,"Новое").startswith("/login?")
    assert admin.post(path+"access?action=unblock").is_success
    files[0].write_bytes(b"after")
    with patch.object(Path, "replace", autospec=True, side_effect=OSError("test")):
        try:
            m.prepare()
        except OSError:
            assert files[0].read_bytes()==b"after" and m.PENDING.exists()
        else:
            raise AssertionError("restore without safety copy")
    m.prepare()
    database.init_db()
    assert not m.PENDING.exists() and list(m.LOCAL.glob("safety-*.zip"))
    assert files[0].read_bytes()==b"original"
    assert admin.get(api+"overview").status_code==401
    assert login(admin)=="/" and admin.get(api+"overview").json()["settings"]==cfg
    with sqlite3.connect(m.DB) as db:
        for table in ("unit_counts","tech_counts"):
            assert db.execute(f"SELECT owner,version,state,payload FROM {table}").fetchone()==(
                uid,17,"draft",table+"-сохранено")
        assert db.execute("PRAGMA integrity_check").fetchone()==("ok",)
        assert db.execute("SELECT COUNT(*) FROM audit_log WHERE details LIKE 'Восстановлено %'").fetchone()[0]==1
    assert "Восстановлено" in admin.get("/admin?tab=history&query=восстановлено").text
    print("OK: migration, passwords, sessions, blocked accounts, active drafts, profiles, scheduler, restore, integrity")


if __name__=="__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    os.environ.pop("TRMK_BACKUP_DIR",None)
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        run()
