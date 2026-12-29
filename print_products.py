"""Черновики живут вместе с заданиями фермы. До приёмки они не участвуют в учёте."""
import re
import time
from collections import defaultdict

from fastapi import HTTPException

from maintenance import audit
from printer_history import active_jobs


def init_products(db):
    db.execute("""CREATE TABLE IF NOT EXISTS print_job_aliases(
        label TEXT PRIMARY KEY, model_id INTEGER NOT NULL REFERENCES print_models(id),
        job_id INTEGER NOT NULL, confirmed_by INTEGER NOT NULL)""")
    db.execute("CREATE INDEX IF NOT EXISTS print_batches_product ON print_batches(model_id,created)")
    db.execute("CREATE INDEX IF NOT EXISTS print_issues_product ON print_issues(model_id,id)")


def _stem(value):
    name = value.replace("\\", "/").rsplit("/", 1)[-1].strip()
    name = re.sub(r"(?:\.(?:3mf|gcode|stl|obj|step|stp|bgcode))+$", "", name, flags=re.I)
    return " ".join(name.replace("_", " ").split())


def identity(value):
    name = re.sub(r"[\s-]+", " ", _stem(value).casefold()).strip()
    # Номера столов, стандартные имена и составные задания не идентифицируют изделие.
    if (not name.isprintable() or not any(c.isalpha() for c in name) or len(name) > 250
            or "+" in name or re.search(r"\b(?:mixed|ассорти|разное|смешанн\w*)\b", name)
            or re.fullmatch(r"(?:plate|стол|sheet|build plate|задание печати|untitled|без названия|"
                            r"print|model|project|default|модель|тест|test|задача|заказ|object|bambu studio)"
                            r"(?:[ .№#()\d]*)", name)):
        return ""
    return name


def keys(job):
    return {identity(job[k]) for k in ("task_name", "filename")} - {""}


class Products:
    """Один проход по именам на всю ферму, без чтения содержимого STL и 3MF."""

    def __init__(self, db):
        self.by_name = defaultdict(set)
        self.titles = set()
        self.reserved = set()
        self.without_file = {}
        for mid, title, present in db.execute("""SELECT m.id,m.title,f.model_id
                FROM print_models m LEFT JOIN print_files f ON m.id=f.model_id AND m.version=f.version
                WHERE m.archived=0"""):
            self.titles.add(title.casefold())
            self.by_name[identity(title)].add(mid)
            if not present:
                self.without_file[mid] = title
        for mid, label in db.execute("""WITH active AS (SELECT id,version FROM print_models WHERE archived=0),
                files AS (SELECT m.id,f.filename,f.token FROM active m JOIN print_files f
                          ON m.id=f.model_id AND m.version=f.version
                          UNION ALL SELECT m.id,p.filename,p.token FROM active m JOIN print_plates p
                          ON m.id=p.model_id AND m.version=p.version)
                SELECT id,filename FROM files
                UNION ALL SELECT f.id,s.label FROM files f JOIN print_sheet_state s ON f.token=s.token
                WHERE s.removed=0 AND s.label<>''
                UNION ALL SELECT a.id,j.label FROM active a JOIN print_job_aliases j ON a.id=j.model_id"""):
            self.by_name[identity(label)].add(mid)

    def match(self, job):
        labels = keys(job)
        ids = sorted(set().union(*(self.by_name[k] for k in labels)))
        title = next((_stem(job[k])[:140] for k in ("task_name", "filename") if identity(job[k])), "")
        return dict(candidate=ids[0] if len(ids) == 1 else None, matches=ids, suggested_title=title)

    def check_new(self, title):
        key = identity(title)
        if title.casefold() in self.titles or (key and (self.by_name[key] or key in self.reserved)):
            raise HTTPException(409, "Похожее изделие уже есть. Выберите его из списка или уточните название.")
        self.titles.add(title.casefold())
        if key:
            self.reserved.add(key)  # Не создавать дубликаты внутри одного стола.


def remember(db, job, mid, user, match):
    if match["matches"] and match["matches"] != [mid]:
        return
    added = []
    for label in sorted(keys(job)):
        result = db.execute("""INSERT INTO print_job_aliases(label,model_id,job_id,confirmed_by)
                            VALUES(?,?,?,?) ON CONFLICT(label) DO NOTHING""",
                            (label, mid, job["job_id"], user["id"]))
        if result.rowcount:
            added.append(label)
    if added:
        audit(db, user, f"Привязка задания №{job['job_id']} · " + ", ".join(added), mid, "model")


def drafts(db, pending):
    # Та же проверка свежести и состояния принтера, что и в истории печати.
    rows = []
    ids = active_jobs(db, time.time())
    if ids:
        markers = ','.join('?' for _ in ids)
        rows = db.execute(f"""SELECT h.id AS job_id,h.printer_id,p.name AS printer,h.task_name,h.filename
                FROM farm_print_history h JOIN farm_printers p ON p.id=h.printer_id
                WHERE h.id IN ({markers}) ORDER BY h.id DESC""", tuple(ids)).fetchall()
    if pending:
        rows.extend(db.execute("""SELECT r.job_id,h.printer_id,r.printer,h.task_name,h.filename
                      FROM print_receipts r JOIN farm_print_history h ON r.job_id=h.id
                      WHERE r.processed_at IS NULL AND h.status='finished' ORDER BY r.job_id DESC"""))
    if not rows:
        return []
    products = Products(db)
    result = []
    for job in rows:
        match = products.match(job)
        mid = match['candidate']
        if mid and mid not in products.without_file:
            continue
        state = "file" if mid else "choose" if match["matches"] else "new"
        result.append(dict(job, state=state, model_id=mid,
                           title=products.without_file.get(mid, match['suggested_title']),
                           ready=job['job_id'] not in ids))
    return result
