"""Склад ТЭЧ. Черновики хранятся отдельно от проведённых движений."""

import json
import math
import re
from datetime import datetime
from uuid import uuid4

from fastapi import HTTPException
from stock_config import TECH, UNIT
from stock_details import details, save_details, remove_details
from stock_labels import bind_label, label_map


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


def coverage(payload):
    items = payload.get("items")
    if "checked" not in payload or not isinstance(items, dict):
        return "legacy", None, None
    checked = len(items.keys() & set(payload["checked"]))
    total = len(items)
    if not total:
        return "empty", 0, 0
    return ("full" if checked == total else "partial"), checked, total


def migrate_coverage(c):
    # Small index for the kiosk. Do not rewrite any existing count or read active drafts.
    c.execute("""CREATE TABLE IF NOT EXISTS count_coverage(
        store TEXT NOT NULL, count_id INTEGER NOT NULL, kind TEXT NOT NULL,
        checked INTEGER, total INTEGER, PRIMARY KEY(store,count_id))""")
    for store in (UNIT, TECH):
        rows = c.connection.execute(f"""SELECT id,payload FROM {store.counts} s WHERE state='done'
            AND NOT EXISTS (SELECT 1 FROM count_coverage i WHERE i.store=? AND i.count_id=s.id)""",
            (store.code,))
        for num, raw in rows:
            try:
                info = coverage(json.loads(raw))
            except (TypeError, ValueError, AttributeError):
                info = ("legacy", None, None)
            c.execute("INSERT OR IGNORE INTO count_coverage VALUES(?,?,?,?,?)", (store.code, num, *info))


def last_count(db, store=TECH):
    """Only a complete verification may advance this date."""
    row = db.execute(f"""SELECT c.finished FROM {store.counts} c JOIN count_coverage i
        ON i.store=? AND i.count_id=c.id AND i.kind='full'
        WHERE c.state='done' ORDER BY c.id DESC LIMIT 1""", (store.code,)).fetchone()
    return row[0] if row else ""


def count_summary(db, store=TECH):
    row = db.execute(f"""SELECT c.finished,i.kind,i.checked,i.total FROM {store.counts} c
        LEFT JOIN count_coverage i ON i.store=? AND i.count_id=c.id
        WHERE c.state='done' ORDER BY c.id DESC LIMIT 1""", (store.code,)).fetchone()
    if not row:
        return dict(latest="", full="", caption="", short="", kind=None)
    date, kind, checked, total = row
    if kind == "full":
        return dict(latest=date, full=date, caption="", short="Сверка " + date[:10], kind=kind)
    full = last_count(db, store)
    short, label = {
        "partial": (f"Проверено {checked} из {total}", "Частичная инвентаризация"),
        "empty": ("Нет позиций", "Пустая ведомость"),
    }.get(kind, ("Без отметок проверки", "Архивная инвентаризация"))
    caption = f"{label} · {date} · {short} · " + (
        "Последняя полная сверка " + full if full else "Полная сверка не подтверждена")
    return dict(latest=date, full=full, caption=caption, short=short, kind=kind)


def sort_key(name):
    value = name.strip().casefold().replace("ё", "е")
    return tuple(
        (0, int(s)) if s.isdecimal() and len(s) < 100 else (1, s)
        for s in re.split(r"(\d+)", value)
    )


def prepare_search(db):
    db.create_function("tech_fold", 1, lambda s: (s or "").casefold().replace("ё", "е"), deterministic=True)


MATCH = " OR ".join(
    f"instr(tech_fold({field}),tech_fold(?))>0"
    for field in ("name", "invoice", "serial_number", "comment")
)


def stock_rows(db, category="all", q="", store=TECH, *, balances_only=False, with_cards=False):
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
    totals = "" if balances_only else """
            MAX(id) AS ref, COUNT(*) AS moves,
            ROUND(SUM(CASE WHEN operation='in' THEN qty ELSE 0 END),2) AS total_in,
            ROUND(SUM(CASE WHEN operation='out' THEN qty ELSE 0 END),2) AS total_out,"""
    sql = f"""
        SELECT name, unit, category, {totals}
            ROUND(SUM(CASE WHEN operation='in' THEN qty ELSE -qty END),2) AS balance
        FROM {store.moves} WHERE archived=0 AND (?='all' OR category=?)
        GROUP BY name, category, unit
        {having}
    """
    if with_cards:
        # Только для таблицы склада. Сортируем один раз после фильтра по уровню.
        sql = f"""
            SELECT s.*, COALESCE(c.minimum, 0) AS minimum, COALESCE(c.location, '') AS location
            FROM ({sql}) s LEFT JOIN {store.cards} c USING(name, category, unit)
        """
    rows = db.execute(sql, (category, category, *([q.strip()] * 6 if having else [])))
    if with_cards:
        return list(map(dict, rows))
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


def draft_view(num, version, payload, readonly=False):
    # Не передаём второй снимок в браузер при каждом нажатии.
    return dict(id=num, version=version, readonly=readonly,
                can_undo=bool(payload.get("undo")) and not readonly,
                **{k: v for k, v in payload.items() if k != "undo"})


def read_draft(raw):
    payload = json.loads(raw)
    if "checked" not in payload:
        # Старые черновики читаются без миграции и без записи при открытии.
        base = payload["base"]
        pending = set(payload["review"])
        payload["checked"] = [
            i for i, row in payload["items"].items()
            if i not in pending and (i not in base or editable(base[i]) != row)
        ]
        payload["legacy"] = True
    return payload


def refresh_draft(payload, current):
    """Сохранённый факт остаётся в черновике, даже если изменился учёт."""
    base, items = payload["base"], payload["items"]
    checked, pending = set(payload["checked"]), set(payload["review"])
    old_keys = {key(r): i for i, r in base.items()}
    updated, review, verified, matched = {}, [], [], set()
    for i, row in current.items():
        old = old_keys.get(key(row))
        if old is None:
            updated[i] = editable(row)
            review.append(i)
            continue
        matched.add(old)
        if base[old] != row:
            # При повторном обновлении не затираем уже отмеченные расхождения.
            keep = old in items and (old in checked or old in pending or items[old] != editable(base[old]))
            updated[i] = items[old] if keep else editable(row)
            review.append(i)
        elif old in items:
            updated[i] = items[old]
            if old in pending:
                review.append(i)
            elif old in checked:
                verified.append(i)
    for i, row in items.items():
        if i not in base:
            updated[i] = row
            if i in pending:
                review.append(i)
            elif i in checked:
                verified.append(i)
        elif i not in matched and (i in checked or i in pending or row != editable(base[i])):
            # На складе позицию удалили. Не теряем внесённые данные и не
            # восстанавливаем её автоматически без проверки сотрудником.
            new_id = uuid4().hex
            updated[new_id] = row
            review.append(new_id)
    payload.update(base=current, items=updated, review=review, checked=verified)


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
            and row["name"] == data.get("name", row["name"])
        )
        archive(db, row, store=store)
        audit(db, row["ref"], "delete", user, "Удалено наименование " + describe(row))
        return {"ok": True}

    draft = db.execute(f"SELECT * FROM {store.counts} WHERE state='draft'").fetchone()
    if not draft:
        check(op == "start", "Инвентаризация уже закрыта. Обновите страницу.")
        base = snapshot(db, store=store)
        payload = dict(
            base=base, items={k: editable(r) for k, r in base.items()}, review=[],
            checked=[], saved_at=datetime.now().strftime("%d.%m.%Y %H:%M:%S")
        )
        num = db.execute(
            f"INSERT INTO {store.counts}(owner,state,payload) VALUES(?,'draft',?)",
            (uid, json.dumps(payload, ensure_ascii=False)),
        ).lastrowid
        audit(db, num, "create", user, f"Начата инвентаризация №{num}")
        return draft_view(num, 1, payload)

    num, version = draft["id"], draft["version"]
    own = draft["owner"] == uid
    check(own or user["role"] == "admin", "Другой сотрудник проводит инвентаризацию.")
    payload = read_draft(draft["payload"])
    base, items, review = payload["base"], payload["items"], payload["review"]
    if op == "start":
        return draft_view(num, version, payload, not own)
    check(
        num == data.get("id") and version == data.get("version"),
        "Черновик изменён в другой вкладке. Откройте его заново.",
    )
    prefix = f"Инвентаризация №{num} · "
    if op == "preview":
        from inventory_report import HEADERS, statement
        _, _, stats, rows = statement(dict(draft, username=user["username"]), draft=True)
        return dict(headers=(*HEADERS, "Проверка"), stats=stats, rows=rows,
                    stale=snapshot(db, store=store) != base)
    if op == "cancel":
        db.execute(f"UPDATE {store.counts} SET state='cancelled' WHERE id=?", (num,))
        audit(db, num, "update", user, prefix + "отменена")
        return {"ok": True}
    check(own, "Редактировать может только автор.", 403)
    k = str(data.get("key", ""))
    checked = payload["checked"]
    if op in ("save", "mark", "refresh", "delete"):
        # Один уровень отмены. Предыдущий снимок не содержит цепочки undo.
        payload.pop("undo", None)
        # Строки заменяются целиком. Для обычной правки достаточно копии
        # словаря и списков, а при сверке заменяется весь снимок.
        payload["undo"] = dict(payload, items=items.copy(), checked=checked.copy(), review=review.copy())
    if op == "undo":
        check(payload.get("undo"), "Нет действия для отмены.")
        payload = payload["undo"]
        check(can_delete or not (payload["base"].keys() - payload["items"].keys()),
              "Для восстановления удалений требуется право удаления.", 403)
        note = "отменено последнее изменение"
    elif op == "mark":
        check(k in items and k not in review, "Сначала перепроверьте и сохраните количество.")
        if k in checked:
            checked.remove(k)
            note = "снята отметка "
        else:
            checked.append(k)
            note = "проверено "
        note += describe(items[k])
    elif op == "save":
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
        k = k or uuid4().hex
        items[k] = new
        if k not in checked:
            checked.append(k)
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
        if k in checked:
            checked.remove(k)
        if k in review:
            review.remove(k)
    elif op == "refresh":
        refresh_draft(payload, snapshot(db, store=store))
        note = f"обновление остатков, перепроверить {len(payload['review'])}"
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
        kind, verified, total = coverage(payload)
        check(verified or not items,
              "Нет проверенных позиций. Черновик сохранён. Проверьте хотя бы одну позицию.")
        if base and not items:
            check(data.get("confirm_empty") is True,
                  "Для удаления всех позиций требуется отдельное подтверждение.")
        for i in items.keys() - set(checked):
            check(i in base and editable(base[i]) == items[i],
                  f"Подтвердите изменения для позиции «{items[i]['name']}». Черновик сохранён.")
        # Сначала сохраняем комментарии для всех переносов, включая обмен названиями.
        notes = notes_by_key(db, store=store)
        photos = photos_by_key(db, store)
        cards = details(db, store)
        labels = label_map(db, store)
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
            if old and key(old) != key(r) and key(old) in labels:
                bind_label(db, store, key(r), labels[key(old)])
            if old and key(old) != key(r) and key(old) in cards:
                save_details(db, store, key(r), *cards[key(old)])
            audit(
                db,
                num,
                "update" if old else "create",
                user,
                prefix + before + describe(r),
            )
        payload.pop("undo", None)
        payload["author"] = user["username"]
        date = datetime.now().strftime("%d.%m.%Y %H:%M")
        db.execute(
            f"UPDATE {store.counts} SET state='done',finished=?,payload=? WHERE id=?",
            (date, json.dumps(payload, ensure_ascii=False), num),
        )
        db.execute("INSERT INTO count_coverage VALUES(?,?,?,?,?)",
                   (store.code, num, kind, verified, total))
        label = {"full": "полная", "partial": "частичная", "empty": "нет позиций"}[kind]
        audit(db, num, "update", user, prefix + f"завершена ({label}), проверено {verified} из {total}")
        return dict(finished=date, kind=kind, verified=verified, total=total)
    else:
        raise HTTPException(400, "Неизвестная операция")
    payload["saved_at"] = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
    db.execute(
        f"UPDATE {store.counts} SET payload=?,version=version+1 WHERE id=?",
        (json.dumps(payload, ensure_ascii=False), num),
    )
    audit(db, num, "update", user, prefix + "черновик · " + note)
    return draft_view(num, version + 1, payload)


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
