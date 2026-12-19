"""Склад ТЭЧ. Черновики хранятся отдельно от проведённых движений."""

import json
import math
import re
from datetime import datetime
from uuid import uuid4

from fastapi import HTTPException
from stock_config import TECH, UNIT
from stock_details import details, save_details, remove_details


CATEGORIES = TECH.categories


def migrate_inventory(c):
    c.execute("""CREATE TABLE IF NOT EXISTS tech_item_notes(
        name TEXT NOT NULL, category TEXT NOT NULL, unit TEXT NOT NULL,
        note TEXT NOT NULL, PRIMARY KEY(name,category,unit))""")
    columns = {r[1] for r in c.execute("PRAGMA table_info(tech_warehouse_moves)")}
    if "user_name" not in columns:
        c.execute(
            "ALTER TABLE tech_warehouse_moves ADD COLUMN user_name TEXT DEFAULT ''"
        )
    for name in ("archived", "adjustment"):
        if name not in columns:
            c.execute(
                f"ALTER TABLE tech_warehouse_moves ADD COLUMN {name} INTEGER NOT NULL DEFAULT 0"
            )
    c.execute("""CREATE TABLE IF NOT EXISTS tech_counts(
        id INTEGER PRIMARY KEY AUTOINCREMENT, owner INTEGER NOT NULL,
        version INTEGER NOT NULL DEFAULT 1, state TEXT NOT NULL, finished TEXT,
        payload TEXT NOT NULL)""")
    c.execute("""CREATE UNIQUE INDEX IF NOT EXISTS one_active_count
                 ON tech_counts(state) WHERE state='draft'""")


def current_count(db, store=TECH):
    return db.execute(f"""
        SELECT c.id, c.owner, u.username FROM {store.counts} c
        LEFT JOIN users u ON u.id=c.owner WHERE c.state='draft'
    """).fetchone()


def last_count(db, store=TECH):
    row = db.execute(
        f"SELECT finished FROM {store.counts} WHERE state='done' ORDER BY id DESC LIMIT 1"
    ).fetchone()
    return row[0] if row else ""


def sort_key(name):
    value = name.strip().casefold().replace("ё", "е")
    return tuple(
        (0, int(s)) if s.isdecimal() and len(s) < 100 else (1, s)
        for s in re.split(r"(\d+)", value)
    )


def prepare_search(db):
    db.create_function("tech_fold", 1, lambda s: (s or "").casefold().replace("ё", "е"))


MATCH = " OR ".join(
    f"instr(tech_fold({field}),tech_fold(?))>0"
    for field in ("name", "invoice", "serial_number", "comment")
)


def stock_rows(db, category="all", q="", store=TECH):
    prepare_search(db)
    having = (
        f""" HAVING MAX({MATCH}) OR EXISTS (
        SELECT 1 FROM {store.notes} n
        WHERE n.name={store.moves}.name AND n.category={store.moves}.category
          AND n.unit={store.moves}.unit AND instr(tech_fold(n.note),tech_fold(?))>0
    ) OR EXISTS (
        SELECT 1 FROM {store.cards} c
        WHERE c.name={store.moves}.name AND c.category={store.moves}.category
          AND c.unit={store.moves}.unit AND instr(tech_fold(c.location),tech_fold(?))>0
    )"""
        if q.strip()
        else ""
    )
    rows = db.execute(
        f"""
        SELECT name, category, unit, MAX(id) AS ref, COUNT(*) AS moves,
            ROUND(SUM(CASE WHEN operation='in' THEN qty ELSE 0 END),2) AS total_in,
            ROUND(SUM(CASE WHEN operation='out' THEN qty ELSE 0 END),2) AS total_out,
            ROUND(SUM(CASE WHEN operation='in' THEN qty ELSE -qty END),2) AS balance
        FROM {store.moves} WHERE archived=0 AND (?='all' OR category=?)
        GROUP BY name, category, unit
        {having}
    """,
        (category, category, *([q.strip()] * 6 if having else [])),
    )
    return sorted(map(dict, rows), key=lambda r: sort_key(r["name"]))


def key(r):
    return r["name"], r["category"], r["unit"]


def describe(r):
    return f"«{r['name']}» [{r['category']}] {r['balance']} {r['unit']}"


def check(ok, message="Данные изменились. Обновите страницу.", code=409):
    if not ok:
        raise HTTPException(code, message)


def amount(v):
    check(
        type(v) in (float, int)
        and 0 <= v < 10**12
        and math.isfinite(v)
        and round(v, 2) == v,
        "Введите неотрицательное количество до двух знаков после запятой.",
        422,
    )
    return v


def notes_by_key(db, store=TECH):
    return {
        key(row): row["note"] for row in db.execute(f"SELECT * FROM {store.notes}")
    }


def set_note(db, identity, note, store=TECH):
    if note:
        db.execute(
            f"INSERT OR REPLACE INTO {store.notes}(name,category,unit,note) VALUES(?,?,?,?)",
            (*identity, note),
        )
    else:
        db.execute(
            f"DELETE FROM {store.notes} WHERE name=? AND category=? AND unit=?",
            identity,
        )


def archive(db, r, store=TECH):
    set_note(db, key(r), "", store=store)
    remove_details(db, store, key(r))
    db.execute(
        f"""UPDATE {store.moves} SET archived=1
                  WHERE archived=0 AND name=? AND category=? AND unit IS ?""",
        key(r),
    )


def adjustment(db, r, delta, user, note, store=TECH):
    db.execute(
        f"""INSERT INTO {store.moves}
        (name,category,unit,qty,operation,month_label,comment,user_name,adjustment)
        VALUES(?,?,?,?,?,'Инвентаризация',?,?,1)""",
        (*key(r), abs(delta), "in" if delta >= 0 else "out", note, user["username"]),
    )


def snapshot(db, store=TECH):
    return {str(r["ref"]): r for r in stock_rows(db, store=store)}


def editable(r):
    return {field: r[field] for field in ("name", "category", "unit", "balance")}


def process(db, user, data, can_delete, audit, store=TECH):
    """Вызывается внутри BEGIN IMMEDIATE. Черновик имеет одного редактора."""
    op = data.get("op")
    uid = user["id"]
    if op == "remove":
        check(
            can_delete and data.get("confirm") is True,
            "Требуется подтверждение удаления.",
            403,
        )
        row = snapshot(db, store=store).get(str(data.get("ref")))
        check(
            row
            and row["balance"] == data.get("balance")
            and row["moves"] == data.get("moves")
        )
        archive(db, row, store=store)
        audit(db, row["ref"], "delete", user, "Удалено наименование " + describe(row))
        return {"ok": True}

    draft = db.execute(f"SELECT * FROM {store.counts} WHERE state='draft'").fetchone()
    if not draft:
        check(op == "start", "Инвентаризация уже закрыта. Обновите страницу.")
        base = snapshot(db, store=store)
        payload = dict(
            base=base, items={k: editable(r) for k, r in base.items()}, review=[]
        )
        num = db.execute(
            f"INSERT INTO {store.counts}(owner,state,payload) VALUES(?,'draft',?)",
            (uid, json.dumps(payload, ensure_ascii=False)),
        ).lastrowid
        audit(db, num, "create", user, f"Начата инвентаризация №{num}")
        return dict(id=num, version=1, **payload)

    num, version = draft["id"], draft["version"]
    own = draft["owner"] == uid
    check(own or user["role"] == "admin", "Другой сотрудник проводит инвентаризацию.")
    payload = json.loads(draft["payload"])
    base, items, review = payload["base"], payload["items"], payload["review"]
    if op == "start":
        return dict(id=num, version=version, readonly=not own, **payload)
    check(
        num == data.get("id") and version == data.get("version"),
        "Черновик изменён в другой вкладке. Откройте его заново.",
    )
    prefix = f"Инвентаризация №{num} · "
    if op == "cancel":
        db.execute(f"UPDATE {store.counts} SET state='cancelled' WHERE id=?", (num,))
        audit(db, num, "update", user, prefix + "отменена")
        return {"ok": True}
    check(own, "Редактировать может только автор.", 403)
    k = str(data.get("key", ""))
    if op == "save":
        name, unit, cat = data.get("name"), data.get("unit"), data.get("category")
        check(
            all(isinstance(x, str) and x.strip() for x in (name, unit, cat))
            and cat in store.categories,
            "Проверьте название, раздел и единицу.",
            422,
        )
        new = dict(
            name=name.strip(),
            unit=unit.strip(),
            category=cat,
            balance=amount(data.get("balance")),
        )
        check(not k or k in items)
        check(
            all(i == k or key(r) != key(new) for i, r in items.items()),
            "Такая позиция уже есть.",
        )
        before = describe(items[k]) + " → " if k else "добавлено "
        items[k or uuid4().hex] = new
        if k in review:
            review.remove(k)
        note = before + describe(new)
    elif op == "delete":
        check(
            can_delete and data.get("confirm") is True,
            "Нет подтверждения или права удаления.",
            403,
        )
        check(k in items)
        note = "удалено " + describe(items.pop(k))
        if k in review:
            review.remove(k)
    elif op == "refresh":
        current = snapshot(db, store=store)
        # Сопоставление по тройке, поскольку при списании меняется MAX(id).
        old_keys = {key(r): i for i, r in base.items()}
        updated, pending = {}, []
        for i, r in current.items():
            old = old_keys.get(key(r))
            if old is None or base[old] != r:
                updated[i] = editable(r)
                pending.append(i)
            elif old in items:
                updated[i] = items[old]
                if old in review:
                    pending.append(i)
        updated.update((i, r) for i, r in items.items() if i not in base)
        payload.update(base=current, items=updated, review=pending)
        note = f"обновление остатков, перепроверить {len(pending)}"
    elif op == "finish":
        check(not review, "Перепроверьте отмеченные позиции.")
        check(
            snapshot(db, store=store) == base,
            "Склад изменился. Нажмите «Обновить остатки» и перепроверьте отмеченные позиции.",
        )
        check(
            len({key(r) for r in items.values()}) == len(items),
            "Устраните дубли позиций.",
        )
        check(
            not (base.keys() - items.keys()) or can_delete, "Нет права удаления.", 403
        )
        # Сначала сохраняем комментарии для всех переносов, включая обмен названиями.
        notes = notes_by_key(db, store=store)
        photos = photos_by_key(db, store)
        cards = details(db, store)
        for i, old in base.items():
            if i not in items or key(old) != key(items[i]):
                archive(db, old, store=store)
            if i not in items:
                audit(db, num, "delete", user, prefix + "удалено " + describe(old))
        for i, r in items.items():
            old = base.get(i)
            if old and editable(old) == r:
                continue
            before = describe(old) + " → " if old else "добавлено "
            delta = (
                round(r["balance"] - old["balance"], 2)
                if old and key(old) == key(r)
                else r["balance"]
            )
            adjustment(db, r, delta, user, before + describe(r), store=store)
            if old and key(old) != key(r) and key(old) in notes:
                set_note(db, key(r), notes[key(old)], store=store)
            if old and key(old) != key(r) and key(old) in photos:
                db.execute(f"INSERT OR REPLACE INTO {store.photos} VALUES(?,?,?,?)", (*key(r), photos[key(old)]))
            if old and key(old) != key(r) and key(old) in cards:
                save_details(db, store, key(r), *cards[key(old)])
            audit(
                db,
                num,
                "update" if old else "create",
                user,
                prefix + before + describe(r),
            )
        payload["author"] = user["username"]
        date = datetime.now().strftime("%d.%m.%Y %H:%M")
        db.execute(
            f"UPDATE {store.counts} SET state='done',finished=?,payload=? WHERE id=?",
            (date, json.dumps(payload, ensure_ascii=False), num),
        )
        audit(db, num, "update", user, prefix + f"завершена, позиций {len(items)}")
        return {"finished": date}
    else:
        raise HTTPException(400, "Неизвестная операция")
    db.execute(
        f"UPDATE {store.counts} SET payload=?,version=version+1 WHERE id=?",
        (json.dumps(payload, ensure_ascii=False), num),
    )
    audit(db, num, "update", user, prefix + "черновик · " + note)
    return dict(id=num, version=version + 1, **payload)


def require_balance(db, name, category, unit, qty, store=TECH):
    bal = db.execute(
        f"""SELECT ROUND(SUM(CASE WHEN operation='in' THEN qty ELSE -qty END),2)
                        FROM {store.moves} WHERE archived=0 AND name=? AND category=? AND unit=?""",
        (name, category, unit),
    ).fetchone()[0]
    check(
        bal is not None and bal >= qty,
        "Позиция удалена или недостаточно остатка. Проверьте склад.",
    )


def photos_by_key(db, store=UNIT):
    return {key(row): row["filename"] for row in db.execute(f"SELECT * FROM {store.photos}")}
