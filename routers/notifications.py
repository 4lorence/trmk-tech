"""Private, permission-filtered notification inbox."""
from fastapi import APIRouter, Depends, HTTPException, Request, Query
from pydantic import BaseModel
from database import get_db
from security import is_kiosk
from print_receiving import can_receive, job_url
from notifications import allowed, preferences, visible_filter
import json

router = APIRouter(prefix="/api/notifications")


def account(request):
    user = getattr(request.state, "visit_user", None)
    if not user or is_kiosk(user):
        raise HTTPException(403, "Нет доступа")
    return user


@router.get("")
def inbox(request: Request, unread: bool = False, before: int = Query(0, ge=0), summary: bool = False, db=Depends(get_db)):
    user = account(request)
    uid = user["id"]
    disabled, toast = preferences(db, uid)
    where, args = visible_filter(user, disabled)
    join = " FROM notification_events e LEFT JOIN notification_reads r ON r.event_id=e.id AND r.uid=? WHERE "
    count = db.execute("SELECT COUNT(*)" + join + where + " AND r.event_id IS NULL", [uid, *args]).fetchone()[0]
    latest = db.execute("SELECT COALESCE(MAX(e.id),0) FROM notification_events e WHERE " + where, args).fetchone()[0]
    params = [uid, *args]
    if unread:
        where += " AND r.event_id IS NULL"
    if before:
        where += " AND e.id<?"
        params.append(before)
    rows = [] if summary else [dict(r) for r in db.execute("SELECT e.id,e.kind,e.title,e.body,e.href,e.created,"
            "r.event_id IS NOT NULL AS read" + join + where + " ORDER BY e.id DESC LIMIT 51", params)]
    # У старых событий нет ID. При неоднозначном или изменившемся имени оставляем переход на ферму.
    legacy = [r for r in rows[:50] if r["href"] == "/printers" and r["kind"] in ("print_finished", "print_error")]
    if legacy:
        printers = list(db.execute("SELECT id,name FROM farm_printers"))
        for r in legacy:
            matches = [pid for pid, name in printers if r["body"].startswith(name + " · ")]
            if len(matches) == 1:
                r["href"] += f"#printer-{matches[0]}"
    if can_receive(user) and any(r["kind"] == "print_finished" for r in rows):
        ids = [r["id"] for r in rows if r["kind"] == "print_finished"]
        jobs = dict(db.execute("SELECT event_id,job_id FROM print_receipts WHERE event_id IN ("
                               + ",".join("?" for _ in ids) + ")", ids))
        for row in rows:
            if row["id"] in jobs:
                row["href"] = job_url(jobs[row["id"]])
    return {"items": rows[:50], "unread": count, "latest": latest, "more": len(rows)>50,
            "settings": {"toast": toast, "kinds": [{"kind": k, "label": v[0], "enabled": k not in disabled}
                                                 for k,v in allowed(user).items()]}}


class Read(BaseModel):
    id: int = 0
    through: int = 0


@router.post("/read")
def read(data: Read, request: Request, db=Depends(get_db)):
    user = account(request)
    uid = user["id"]
    if (data.id>0) == (data.through>0):
        raise HTTPException(400, "Укажите уведомление или границу просмотра")
    disabled, _ = preferences(db, uid)
    where, args = visible_filter(user, disabled)
    if data.id>0:
        where += " AND e.id=?"
        args.append(data.id)
        if not db.execute("SELECT 1 FROM notification_events e WHERE "+where, args).fetchone():
            raise HTTPException(404, "Уведомление не найдено")
    else:
        where += " AND e.id<=?"
        args.append(data.through)
    db.execute("INSERT OR IGNORE INTO notification_reads(uid,event_id) SELECT ?,e.id "
               "FROM notification_events e WHERE "+where, [uid,*args])
    db.commit()
    return {"ok": True}


class Preferences(BaseModel):
    disabled: list[str]
    toast: bool = False


@router.put("/preferences")
def save(data: Preferences, request: Request, db=Depends(get_db)):
    user = account(request)
    uid = user["id"]
    kinds = set(allowed(user))
    disabled = set(data.disabled)
    if not disabled <= kinds:
        raise HTTPException(400, "Недоступная категория")
    previous, _ = preferences(db, uid)
    disabled |= previous-kinds
    db.execute("INSERT OR REPLACE INTO notification_preferences VALUES(?,?,?)",
               (uid,json.dumps(sorted(disabled)),int(data.toast)))
    db.commit()
    return {"ok": True}
