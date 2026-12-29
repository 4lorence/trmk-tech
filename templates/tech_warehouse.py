"""Общий интерфейс двух независимых складов."""
from pathlib import Path
from urllib.parse import urlencode
from templates.shared import ICONS
from templates.stock_cards import tools
from stock_details import COLUMNS, LEVELS
from stock_config import TECH, UNIT
from utils import _esc, _fmt_num


STOCK_LAYOUT = (Path(__file__).resolve().parents[1] / "static" / "js" / "stock-layout.js").read_text(encoding="utf-8")


def _fmt(v) -> str:
    try:
        f = float(v or 0)
        return _fmt_num(int(f)) if f.is_integer() else str(round(f, 2)).replace(".", ",")
    except Exception:
        return str(v)


def _totals_dialog(groups):
    if not groups:
        return ""
    rows = []
    for unit, values in sorted(groups.items(), key=lambda pair: str(pair[0]).casefold()):
        rows.append(f"""<section>
          <h3>{_esc(unit or "Без единицы")}</h3>
          <dl><div><dt>Приход</dt><dd>{_fmt(values["total_in"])}</dd></div>
          <div><dt>Расход</dt><dd>{_fmt(values["total_out"])}</dd></div>
          <div><dt>Остаток</dt><dd>{_fmt(values["balance"])}</dd></div></dl>
        </section>""")
    return f"""<dialog id="unitTotals" aria-labelledby="unitTotalsTitle">
      <form method="dialog"><h2 id="unitTotalsTitle">Итоги по единицам</h2>
      <button class="btn btn-ghost" autofocus>Закрыть</button></form>
      <p>По всем страницам с учётом поиска и фильтров</p>
      {"".join(rows)}
    </dialog>"""


def _move_detail(label, value, style="color:var(--text-secondary)"):
    css = "" if value else "no-value"
    return (f'<td data-label="{label}" class="{css}" style="font-size:12px;{style}">'
            f'{_esc(value or "—")}</td>')


def _delete_move(m, can_delete, path):
    if not can_delete or m["archived"] or m["adjustment"]:
        return ""
    op = "приход" if m["operation"] == "in" else "расход"
    description = f'{op} «{m["name"]}» ({m["category"]}), {_fmt(m["qty"])} {m["unit"]}'
    return (
        f'<form action="{path}/delete/{m["id"]}" method="post" data-remove="{_esc(description)}">'
        f'<button type="submit" class="row-del" disabled title="Удалить {_esc(description)}">✕</button></form>'
    )


def _issue_row(group, can_delete, path):
    first = group[0]
    totals = {}
    lines = []
    for m in group:
        unit = m["unit"] or "шт."
        totals[unit] = totals.get(unit, 0) + m["qty"]
        archived = " · Архив" if m["archived"] else ""
        lines.append(f"""
            <li><div><strong>{_esc(m["name"])}</strong>
            <small>{_esc(m["category"])}{archived}</small></div>
            <b>{_fmt(m["qty"])} {_esc(unit)}</b>{_delete_move(m, can_delete, path)}</li>""")
    amounts = " · ".join(f"{_fmt(n)} {_esc(unit)}" for unit, n in totals.items())
    return f"""<tr class="issue-row"><td colspan="9">
        <details class="issue">
          <summary><span class="chip badge-out">{"С телефона" if first["month_label"] == "С телефона" else "Киоск"}</span>
            <strong>Выдача №{first["issue_id"]}</strong><time>{_esc(first["issued_at"])}</time>
            <span class="recipient">Получатель · <b>{_esc(first["user_name"])}</b></span>
            <span>Позиций: {len(group)}</span><b>{amounts}</b>
          </summary>
          <ul>{''.join(lines)}</ul>
        </details></td></tr>"""


def render_tech_warehouse_page(
    stock,
    moves,
    category: str,
    q: str,
    tab: str,
    counts: dict,
    unit_totals: dict,
    can_edit: bool,
    can_delete: bool,
    status_html: str,
    drawer_html: str,
    theme_init: str,
    theme_js: str,
    drawer_css: str,
    drawer_js: str,
    store=TECH, can_create=True, state="all", sort="name", preferences="", can_order=False,
    count_date: str = "",
    count_caption: str = "",
    active_count=None,
    can_count: bool = False,
    can_report: bool = False,
    page=1, pages=1, size="20", total=0, label_ref="", temporary=False, show_prints=False,
) -> str:
    from templates.warehouse import photo_html
    from templates.inventory import PANEL, status_banner
    from templates.stock_search import search_box
    path = store.path
    def category_label(cat):
        return cat.capitalize() if store == TECH else cat

    def options(current):
        return "".join(f'<option value="{cat}" {"selected" if cat==current else ""}>{category_label(cat)}</option>' for cat in store.categories)

    inventory_ui = PANEL.replace("STORE_TITLE", store.title).replace("STORE_PATH", path).replace("STORE_SIZE-count", "techCountSize" if store == TECH else "warehouseCountSize").replace("COUNT_OPTIONS",options(category)).replace("ALLOW_DELETE", "true" if can_delete else "false") if can_count or can_delete else ""
    inventory_btn = '<button class="btn btn-primary" id="openInventory" disabled onclick="openCount()">Инвентаризация</button>' if can_count else ""
    reports_btn = f'<a class="btn btn-ghost" href="{path}/reports">Ведомости</a>' if can_report and count_date else ""
    stamp = ""
    if count_date and tab == "moves":
        caption = count_caption or "Данные склада актуальны на " + count_date
        # Сохраняем вид сверки и дату даже в свёрнутой строке.
        label = count_caption.partition(" · ")[0] if count_caption else "Полная сверка"
        tone = "warning" if count_caption else "success"
        report = f'<a class="btn btn-ghost" href="{path}/reports" aria-label="Открыть ведомость">Ведомость</a>' if reports_btn else ""
        stamp = f"""<div class="panel count-stamp {tone}">
          <details>
            <summary>{_esc(label)} · {_esc(count_date[:10])}</summary>
            <p>{_esc(caption)}</p>
          </details>
          {report}
        </div>"""
    archive_link = '<a class="btn btn-ghost" href="/uchet/warehouse/legacy">Архив до перехода</a>' if store == UNIT else ""
    first_count = ""
    if store == UNIT and not count_date and not active_count:
        first_count = '<div class="panel">Начальные остатки равны нулю. Проведите первую инвентаризацию, чтобы внести фактическое количество.</div>'

    # Таблица остатков с выпадающей строкой прихода/расхода по стрелочке справа
    stock_rows = ""
    for idx, row in enumerate(stock):
        bal = row["balance"]
        r_name = _esc(row["name"])
        r_cat = _esc(row["category"])
        r_unit = _esc(row["unit"])

        photo = photo_html(row, can_edit, store)
        minimum = row["minimum"]
        level = row["level"]
        level_label = "Отрицательный" if bal < 0 else LEVELS[level]
        place = _esc(row["location"])
        note = _esc(row.get("note",""))
        note_html = f'<div class="position-note">{note}</div>'
        if can_edit:
            label="Изменить комментарий" if note else "+ Комментарий"
            note_html += f"""
            <details class="note-editor"><summary>{label}</summary>
              <form data-ux-editor onsubmit="saveStockNote(event,this)">
                <input type="hidden" name="ref" value="{row['ref']}">
                <textarea class="input" aria-label="Комментарий к позиции" name="note" maxlength="1000" rows="3">{note}</textarea>
                <button class="btn btn-primary btn-sm">Сохранить</button>
                <button type="button" class="btn btn-ghost btn-sm" onclick="workUI.discard(this.form).then(ok=>{{if(ok){{this.form.reset();this.closest('details').open=false}}}})">Отмена</button>
                <div role="alert"></div>
              </form>
            </details>"""
        note_html = f'<div class="stock-extras">{note_html}{photo}</div>'
        photo_mark = ('<span class="stock-mark" title="Есть фото" aria-label="Есть фото">'
                      '<svg viewBox="0 0 24 24"><path d="M3 7h5l2-3h4l2 3h5v13H3Z"/>'
                      '<circle cx="12" cy="13" r="4"/></svg></span>') if row["photo"] else ""
        arrow = f'<button type="button" class="row-arrow-btn" onclick="toggleRowMenu(this, {idx})" title="Приход / Расход">▼</button>' if can_edit else ""
        cross = (f'<button class="row-del" title="Удалить наименование" data-name="{r_name}" data-cat="{r_cat}" '
                 f'data-unit="{r_unit}" onclick="removeStock(this,{row["ref"]},{bal},{row["moves"]})">✕</button>') if can_delete else ""
        arrow_td = f'<td style="text-align:right;white-space:nowrap">{arrow} {cross}</td>' if can_edit or can_delete else ""

        stock_rows += f"""
        <tr class="stock-line" data-ref="{row["ref"]}" data-index="{idx}" data-category="{r_cat}" data-unit="{r_unit}" data-balance="{bal}">
          <td class="stock-key"><div class="stock-name">
            <input type="checkbox" class="pick" aria-label="Выбрать {r_name}">
            <button type="button" class="show-card" title="Открыть карточку">{r_name}</button>
            {photo_mark}<span class="stock-mark note-mark" title="Есть комментарий" aria-label="Есть комментарий">
              <svg viewBox="0 0 24 24"><path d="M3 4h18v13H10l-5 4v-4H3Z"/></svg></span></div>{note_html}</td>
          <td data-col="category"><span class="chip chip-low">{r_cat}</span></td>
          <td data-col="total_in" class="tabular {'neutral' if not row['total_in'] else ''}" style="color:var(--success);">{"+" if row["total_in"] else ""}{_fmt(row["total_in"])}</td>
          <td data-col="total_out" class="tabular {'neutral' if not row['total_out'] else ''}" style="color:var(--danger);">{"−" if row["total_out"] else ""}{_fmt(row["total_out"])}</td>
          <td class="balance-cell"><strong class="tabular">{_fmt(bal)}</strong>
            <span class="level {level}" title="{level_label}">{level_label}</span></td>
          <td data-col="unit">{r_unit}</td>
          <td data-col="minimum">{_fmt(minimum) if minimum else "—"}</td>
          <td data-col="location">{place or "—"}</td>
          {arrow_td}
        </tr>"""

        if can_edit:
            stock_rows += f"""
        <tr id="row-menu-{idx}" class="row-menu" style="display:none;background:var(--surface-1);">
          <td colspan="9" style="padding:12px 14px;border-left:2px solid var(--accent);">
            <form action="{path}/move" method="post" class="inline-edit-form" data-ux-editor>
              <input type="hidden" name="source_ref" value="{row['ref']}">
              <input type="hidden" name="name" value="{r_name}">
              <input type="hidden" name="category" value="{r_cat}">
              <input type="hidden" name="unit" value="{r_unit}">
              <select name="operation" class="select" style="width:140px;">
                <option value="in">+ Приход</option>
                <option value="out">− Расход</option>
              </select>
              <input type="number" step="0.01" min="0.01" name="qty" placeholder="Кол-во *" required class="input" style="width:110px;">
              <input type="text" name="invoice" placeholder="Накладная / дата" class="input" style="flex:1;min-width:130px;">
              <input type="text" name="serial_number" placeholder="Серийный №" class="input" style="flex:1;min-width:120px;">
              <input type="text" name="comment" placeholder="Кому / примечание" class="input" style="flex:1;min-width:140px;">
              <button type="submit" class="btn btn-primary btn-sm">Сохранить</button>
            </form>
          </td>
        </tr>"""

    if not stock_rows:
        colspan = 9 if can_edit or can_delete else 8
        stock_rows = f'<tr><td colspan="{colspan}" class="empty">Нет подходящих позиций. Измените поиск или сбросьте фильтры.</td></tr>'

    # Таблица истории движений
    move_rows = ""
    for group in moves:
        m = group[0]
        if m["issue_id"] is not None:
            move_rows += _issue_row(group, can_delete, path)
            continue
        badge = '<span class="chip badge-in">Приход</span>' if m["operation"] == "in" else '<span class="chip badge-out">Расход</span>'
        if m["archived"]:
            badge += ' <small>Архив</small>'
        del_btn = _delete_move(m, can_delete, path)
        move_rows += f"""
        <tr>
          <td style="color:var(--text-muted);white-space:nowrap;font-size:12px;">{_esc(m["category"])}<br>{_esc(m["month_label"])}</td>
          <td>{badge}</td>
          <td style="font-weight:500;color:var(--text-primary);">{_esc(m["name"])}</td>
          <td class="tabular" style="white-space:nowrap;">{_fmt(m["qty"])} {_esc(m["unit"])}</td>
          {_move_detail("Накладная", m["invoice"])}
          {_move_detail("Серийный №", m["serial_number"], "color:var(--text-muted);font-family:var(--font-mono)")}
          {_move_detail("Примечание", m["comment"])}
          {_move_detail("Кто", m["user_name"] if "user_name" in m.keys() else "", "color:var(--text-muted)")}
          <td style="text-align:right;">{del_btn}</td>
        </tr>"""
    if not move_rows:
        move_rows = '<tr><td colspan="9" class="empty">История операций пуста.</td></tr>'

    allow_import = can_edit and can_create
    import_btn = f'<button class="btn btn-ghost" onclick="toggleBox(\'import-box\')">{ICONS["upload"]} Импорт Excel</button>' if allow_import else ""
    replace_option = """
        <label class="check-label">
          <input type="checkbox" name="clear_existing" value="1">
          Заменить остатки всего склада
        </label>""" if can_delete else ""
    import_box = f"""
    <div id="import-box" class="panel" hidden>
      <div class="panel-title">Импорт из Excel (.xlsx)</div>
      <form action="{path}/import" method="post" enctype="multipart/form-data" class="inline-form" data-ux-editor>
        <input type="file" name="file" accept=".xlsx" required class="input" aria-label="Файл Excel">
        {replace_option}
        <button type="submit" class="btn btn-primary" disabled>Добавить приход</button>
        <small id="importHint">Количество из файла прибавится к текущим остаткам.</small>
        <div role="alert"></div>
      </form>
    </div>""" if allow_import else ""

    fab_and_modal = f"""
    <button class="fab" onclick="openAddModal()" title="Добавить позицию" aria-label="Добавить позицию">+</button>

    <div id="addModal" class="modal-overlay editor-sheet" onclick="if(event.target===this)closeAddModal()">
      <div class="modal" role="dialog" aria-modal="true" aria-labelledby="addModalTitle">
        <div class="sheet-heading"><h3 id="addModalTitle">Новая операция ({store.title})</h3><button type="button" class="sheet-x" aria-label="Закрыть">×</button></div>
        <form action="{path}/move" method="post" data-ux-editor>
          <div class="sheet-scroll">
            <div class="modal-field">
              <label>Наименование *</label>
              <input list="tech-items" id="modalName" name="name" class="input" placeholder="Начните вводить или выберите..." required>
              <datalist id="tech-items"></datalist>
            </div>
            <div class="modal-row-2">
              <div class="modal-field">
                <label>Раздел</label>
                <select name="category" class="select">
                  {options(category)}
                </select>
              </div>
              <div class="modal-field">
                <label>Операция</label>
                <select name="operation" class="select">
                  <option value="in">Приход (+)</option>
                  <option value="out">Расход (-)</option>
                </select>
              </div>
            </div>
            <div class="modal-row-2">
              <div class="modal-field">
                <label>Количество *</label>
                <input type="number" step="0.01" min="0.01" name="qty" class="input" placeholder="1" required>
              </div>
              <div class="modal-field">
                <label>Ед. изм.</label>
                <input type="text" name="unit" value="шт." class="input">
              </div>
            </div>
            <details class="sheet-extra" open>
              <summary>Подробнее · накладная и комментарии</summary>
              <div class="modal-row-2">
              <div class="modal-field">
                <label>Накладная / дата</label>
                <input type="text" name="invoice" class="input" placeholder="—">
              </div>
              <div class="modal-field">
                <label>Серийный номер</label>
                <input type="text" name="serial_number" class="input" placeholder="—">
              </div>
            </div>
            <div class="modal-field">
              <label>Комментарий к новой позиции</label>
              <textarea name="item_note" class="input" maxlength="1000" rows="2" placeholder="Например, стеллаж 3, полка 2"></textarea>
            </div>
            <div class="modal-field">
              <label>Кому выдано / примечание к движению</label>
              <input type="text" name="comment" class="input" placeholder="—">
            </div>
            </details>
          </div>
          <div class="modal-btns">
            <button type="button" class="btn btn-ghost" onclick="closeAddModal()">Отмена</button>
            <button type="submit" class="btn btn-primary">Сохранить</button>
          </div>
        </form>
      </div>
    </div>""" if can_create else ""

    def link(label, css="btn btn-ghost", *, current=False, **changes):
        args = dict(category=category, tab=tab, q=q, size=size, level=state, sort=sort)
        if temporary and "page" in changes:
            args["once"] = 1
        args.update(changes)
        selected = ' aria-current="true"' if current else ''
        return f'<a class="{css}"{selected} href="{path}?{_esc(urlencode(args))}">{label}</a>'

    if tab == "stock":
        th_action = '<th style="width:90px;"></th>' if can_edit or can_delete else ""
        headers = ""
        for col, title in COLUMNS.items():
            active = sort.removeprefix("-") == col
            arrow = (" ↓" if sort.startswith("-") else " ↑") if active else ""
            heading = link(title + arrow, "sort-link", sort="-"+col if sort==col else col)
            selector = '<input id="pickAll" type="checkbox" aria-label="Выбрать страницу">' if col=="name" else ""
            headers += f'<th data-col="{col}">{selector}{heading}</th>'
        table_html = f"""
        <table id="stockTable" data-label-ref="{label_ref}">
          <script>{STOCK_LAYOUT}</script>
          <thead>
            <tr>
              {headers}
              {th_action}
            </tr>
          </thead>
          <tbody>{stock_rows}</tbody>
        </table>"""
    else:
        table_html = f"""
        <table id="moveHistory">
          <thead>
            <tr>
              <th>Раздел / Лист</th>
              <th>Тип</th>
              <th>Наименование</th>
              <th>Кол-во</th>
              <th>Накладная</th>
              <th>Серийный №</th>
              <th>Примечание</th>
              <th>Кто</th>
              <th></th>
            </tr>
          </thead>
          <tbody>{move_rows}</tbody>
        </table>"""

    reset_btn = link("Сбросить", "btn btn-ghost ux-stock-reset",q="",category="all",sort="name",level="all") if q or category!="all" or sort!="name" or state!="all" else ""
    if tab == "stock":
        metrics = (("all", "Позиций"), ("available", "В норме"),
                   ("depleted", "Мало"), ("empty", "Нет в наличии"))
        summary = "".join(
            link(f"<span>{label} <b>{counts[code]}</b></span>", "stock-metric " + code,
                 current=state == code, level=code)
            for code, label in metrics
        )
        if unit_totals:
            summary += """<button type="button" class="btn btn-sm btn-ghost" aria-haspopup="dialog"
                          aria-controls="unitTotals" onclick="document.getElementById('unitTotals').showModal()">Итоги по единицам</button>"""
    else:
        summary = f"<span>Операций <b>{total}</b></span>"
    stock_tab = link(f"Остатки ({total})" if tab == "stock" else "Остатки",
                     "tab active" if tab=="stock" else "tab",tab="stock")
    history_tab = link("История движений","tab active" if tab=="moves" else "tab",tab="moves")
    sizes = "".join(f'<option value="{v}" {"selected" if size==v else ""}>{label}</option>'
                    for v,label in [("20","20"),("50","50"),("all","Все")])
    first = (page - 1) * int(size) + 1 if size != "all" else 1
    last = min(total, page * int(size)) if size != "all" else total
    shown = f"Показано {first}–{last} из {total}" if total else "Нет записей"
    numbers = sorted({1, pages, *range(max(1, page - 2), min(pages, page + 2) + 1)})
    nav = link("‹", "page-prev", page=page-1) if page > 1 else ""
    for i, n in enumerate(numbers):
        if i and n > numbers[i-1] + 1:
            nav += "<span>…</span>"
        nav += f'<b aria-current="page">{n}</b>' if n == page else link(str(n), "page-number", page=n)
    if page < pages:
        nav += link("›", "page-next", page=page+1)
    filters = tools(state,sort,preferences,store,can_order,can_edit) if tab=="stock" else (
        '<div id="stockTools" class="history-tools"><details id="stockFilters">'
        '<summary class="btn btn-ghost">Раздел</summary><div></div></details></div>'
        f'<input form="stockSearch" type="hidden" name="level" value="{state}">'
        f'<input form="stockSearch" type="hidden" name="sort" value="{sort}">'
    )

    return f"""<!DOCTYPE html>
<html lang="ru"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<meta name="theme-color" content="#09090b"><title>{store.title}</title>
<script>{theme_init}</script>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:var(--font-sans);color:var(--text-primary);background:var(--bg-base);padding:20px 14px 80px;}}
.wrap{{max-width:1280px;margin:0 auto;display:flex;flex-direction:column;gap:16px}}
.header{{display:flex;align-items:center;gap:12px;padding:12px 16px;flex-wrap:wrap;}}
.logo{{width:36px;height:36px;border-radius:var(--radius-sm);background:var(--surface-1);display:flex;align-items:center;justify-content:center;font-size:18px;}}
h1{{font-size:15px;font-weight:600;letter-spacing:-.02em;}}
.status{{font-size:12px;color:var(--text-secondary);margin-top:2px;display:flex;align-items:center;gap:6px}}
.dot{{width:6px;height:6px;border-radius:50%;}}
.dot.admin{{background:var(--warning)}}
.dot.user{{background:var(--success)}}
.header-actions{{margin-left:auto;display:flex;gap:8px;flex-wrap:wrap;}}
.panel{{background:var(--surface-0);border:1px solid var(--border-color);border-radius:var(--radius-md);padding:16px;}}
.panel-title{{font-size:13px;font-weight:600;color:var(--text-primary);margin-bottom:12px;}}
.tabs{{display:flex;gap:4px;flex-wrap:wrap;align-items:center;margin-bottom:12px;}}
.tab{{padding:7px 12px;border-radius:var(--radius-sm);font-size:13px;font-weight:500;border:1px solid transparent;color:var(--text-secondary);text-decoration:none;transition:.15s;}}
.tab:hover{{background:var(--surface-1);color:var(--text-primary);}}
.tab.active{{background:var(--surface-2);color:var(--text-primary);font-weight:600;}}
.inline-form{{display:flex;flex-wrap:wrap;gap:12px;align-items:center;}}
#import-box input[type=file]{{width:min(320px,100%);min-width:0}}
#import-box small,#import-box [role=alert]{{flex-basis:100%;overflow-wrap:anywhere;color:var(--text-secondary)}}
#import-box [role=alert]{{color:var(--danger)}}
#import-box [role=alert]:empty{{display:none}}
#workQuestion{{overflow-wrap:anywhere}}
.inline-edit-form{{display:flex;flex-wrap:wrap;gap:8px;align-items:center;}}
.check-label{{display:flex;align-items:center;gap:8px;font-size:13px;color:var(--text-secondary);cursor:pointer;}}
.table-wrap:has(.issue){{container-type:inline-size}}
.filter-hint{{display:block;color:var(--text-secondary);margin:0 0 10px}}
.issue-row>td{{padding:0}}
.issue{{position:sticky;left:0;width:100%;max-width:100cqi;white-space:normal;overflow-wrap:anywhere}}
.issue summary,.issue li{{display:flex;align-items:center;gap:8px 14px;padding:13px 15px;flex-wrap:wrap}}
.issue summary{{cursor:pointer;list-style:none}}
.issue summary::-webkit-details-marker{{display:none}}
.issue summary::after{{content:"";width:7px;height:7px;transform:rotate(45deg);border:solid var(--accent);border-width:0 2px 2px 0;margin:0 5px 3px}}
.issue[open] summary::after{{transform:rotate(225deg);margin-bottom:-3px}}
.issue[open] summary,.issue summary:hover{{background:var(--accent-glow)}}
.issue summary:focus-visible{{outline:2px solid var(--accent);outline-offset:-3px}}
.issue time,.issue small{{display:block;font-size:13px;color:var(--text-muted)}}
.issue .recipient,.issue li div{{flex:1;min-width:120px}}
.issue ul{{margin:0;padding:0 12px;border-left:3px solid var(--accent);background:var(--surface-0)}}
.issue li+li{{border-top:1px solid var(--border-color)}}
.issue li strong{{font-weight:550}}
.issue li b,.issue summary>b{{font-variant-numeric:tabular-nums;color:var(--danger)}}
@container(max-width:720px){{
  .issue .recipient{{flex-basis:100%}}
  .issue summary::after{{margin-left:auto}}
  .issue li{{padding:10px 0;gap:6px}}
}}
.table-wrap{{overflow-x:auto;border:1px solid var(--border-color);border-radius:var(--radius-sm);}}
table{{width:100%;min-width:680px;border-collapse:collapse;font-size:13px;}}
thead{{background:var(--surface-1);}}
th{{text-align:left;padding:12px 14px;font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:.04em;color:var(--text-secondary);border-bottom:1px solid var(--border-color);}}
td{{padding:12px 14px;border-bottom:1px solid var(--border-color);vertical-align:middle;}}
tbody tr:not(.row-menu):hover td{{background:var(--surface-1);}}
tbody tr:last-child td{{border-bottom:none;}}
.badge-in{{background:rgba(16,185,129,0.12);color:var(--success);border-color:rgba(16,185,129,0.25);}}
.badge-out{{background:rgba(239,68,68,0.12);color:var(--danger);border-color:rgba(239,68,68,0.25);}}
.row-arrow-btn{{background:transparent;color:var(--text-muted);border:1px solid transparent;width:28px;height:28px;border-radius:6px;cursor:pointer;font-size:11px;transition:.15s;display:inline-flex;align-items:center;justify-content:center;}}
.row-arrow-btn:hover{{color:var(--accent);background:rgba(99,102,241,0.12);border-color:rgba(99,102,241,0.25);}}
.row-del{{background:transparent;color:var(--text-muted);border:none;width:24px;height:24px;border-radius:4px;cursor:pointer;font-size:12px;}}
.row-del:hover{{color:var(--danger);background:rgba(239,68,68,0.1);}}
td.empty{{padding:32px;text-align:center;color:var(--text-secondary);font-size:13px;}}
@media(max-width:760px){{
  body{{padding:10px 10px calc(90px + env(safe-area-inset-bottom,0px));}}
  .header-actions{{margin-left:0;width:100%;}}
  .header-actions .btn{{flex:1;}}
}}
{drawer_css}
.position-note,.note-editor{{font-size:13px;font-weight:400;line-height:1.45;color:var(--text-secondary);white-space:normal}}
.position-note:not(:empty){{white-space:pre-wrap;overflow-wrap:anywhere;max-width:380px;margin:4px 0}}
.note-editor summary{{cursor:pointer;padding:4px 0}}
.note-editor form{{width:min(310px,70vw)}}
.note-editor textarea{{display:block;width:100%;margin-bottom:6px;resize:vertical;height:auto}}
.note-editor [role=alert]{{color:var(--danger)}}
</style>
<link rel="stylesheet" href="/static/stock.css">
<link rel="stylesheet" href="/static/stock-summary.css?v=1">
<link rel="stylesheet" href="/static/stock-actions.css?v=56">
<script src="/static/js/labels.js?v=56" defer></script>
<script src="/static/js/stock-actions.js?v=56" defer></script>
<script src="/static/js/stock.js?v=55" defer></script>
</head>
<body class="stock-page" data-pref="{preferences}" {'data-list' if tab == 'stock' else ''}>
{drawer_html}
{inventory_ui}
{_totals_dialog(unit_totals)}
{fab_and_modal}

<script>
async function saveStockNote(event,form) {{
  event.preventDefault();
  const field=form.elements.note, data=new FormData(form);
  const editor=form.closest('details'), output=editor.previousElementSibling;
  data.set('previous',output.textContent);
  const msg=form.querySelector('[role=alert]');
  msg.textContent='';
  const release=workUI.start(form,form.querySelector('button.btn-primary'));if(!release)return;
  form.inert=true;
  try {{
    const response=await fetch('{path}/note',{{method:'POST',body:data}});
    const result=await response.json();
    if(!response.ok)throw Error(result.detail||'Не удалось сохранить комментарий');
    field.defaultValue=field.value=output.textContent=result.note;
    editor.querySelector('summary').textContent=result.note?'Изменить комментарий':'+ Комментарий';
    workUI.clean(form);editor.open=false;window.toast?.('Комментарий сохранён','success');
    editor.closest('tr').classList.add('changed');
  }} catch(e) {{ msg.textContent=e.message; }}
  finally {{ form.inert=false;release(); }}
}}
function toggleBox(id) {{
  document.querySelector(".stock-more")?.removeAttribute("open");
  const el = document.getElementById(id);
  if (el) el.hidden = !el.hidden;
}}
function toggleRowMenu(btn, idx) {{
  const row = document.getElementById('row-menu-' + idx);
  if (!row) return;
  const open = row.style.display === 'table-row';
  row.style.display = open ? 'none' : 'table-row';
  if (!open) row.scrollIntoView({{block:'nearest'}});
  btn.textContent = open ? '▼' : '▲';
}}
function openAddModal() {{
  const m = document.getElementById('addModal');
  if (m && !m.classList.contains('show')) {{
    workUI.track(m.querySelector('form'));m.classList.add('show');
    document.getElementById('modalName')?.focus({{preventScroll:true}});
  }}
}}
async function closeAddModal() {{
  const m=document.getElementById('addModal');if(!m?.classList.contains('show'))return;
  const f=m.querySelector('form');if(!await workUI.discard(f))return;
  f.reset();m.classList.remove('show');
}}
document.addEventListener('keydown', e => {{
  if (e.key === 'Escape') closeAddModal();
}});
</script>
<div class="toasts" id="toasts"></div>
<div class="wrap">
  <div class="header">
    <button class="burger" aria-label="Меню" onclick="toggleDrawer()">☰</button>
    <h1>{store.title}</h1>
    {'<a class="btn btn-ghost print-stock-link" href="/uchet/tech-warehouse?category=3d">3D-модели</a>' if show_prints else ""}
    <div class="header-actions stock-actions">{inventory_btn}
      {'<button type="button" class="btn btn-ghost mobile-add" onclick="openAddModal()">+ Позиция</button>' if can_create else ""}
      <details class="stock-more"><summary class="btn btn-ghost">Действия</summary>
      <div><a href="/api/export/{store.code.replace("_","-")}" class="btn btn-ghost">{ICONS["download"]} Excel</a>{import_btn}{reports_btn}{archive_link}</div></details></div>
    {status_banner(active_count, path)}
  </div>
  {first_count}
  <details id="stockSummary" open>
    <summary aria-label="Сводка по складу" title="Показать или скрыть сводку"></summary>
    <div class="stock-metrics">{summary}</div>
  </details>
  {import_box}
  <div class="stock-bar">
    <nav class="stock-tabs" aria-label="Режим склада">{stock_tab}{history_tab}</nav>
    <form method="get" action="{path}" id="stockSearch">
      <select class="select" aria-label="Раздел склада" name="category" onchange="this.form.requestSubmit()">
        <option value="all">Все разделы</option>{options(category)}
        {'<option value="3d">3D-модели</option>' if show_prints else ""}
      </select>
      <input type="hidden" name="tab" value="{_esc(tab)}">
      {search_box(q)}
      <button type="submit" class="btn btn-ghost" title="Найти" aria-label="Найти"><span>Найти</span><span class="stock-submit-icon" aria-hidden="true" hidden>{ICONS["search"]}</span></button>
      {reset_btn}
    </form>
    {filters}
    <button class="btn btn-ghost" id="stockFocus" aria-pressed="false" aria-label="Развернуть таблицу" title="Развернуть таблицу">
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6"/></svg>
    </button>
  </div>
  {stamp}
    {'<small class="filter-hint">Для найденных выдач показан весь состав корзины.</small>' if tab=="moves" and (q or category!="all") and any(g[0]["issue_id"] for g in moves) else ""}
  <div class="table-wrap">{table_html}</div>
  <footer class="stock-footer">
    <span role="status">{shown}</span>
    <label>На странице <select class="select" form="stockSearch" name="size" onchange="this.form.requestSubmit()">{sizes}</select></label>
    <nav aria-label="Страницы">{nav}</nav>
  </footer>
</div>

<script>
{theme_js}
{drawer_js}
</script>
</body></html>"""
