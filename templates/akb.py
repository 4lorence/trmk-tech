"""Адаптивный список АКБ. Каждой позиции соответствует одна строка."""
from config import CATEGORIES, CHEMISTRIES
from templates.shared import ICONS
from utils import _esc, _fmt_num


def render_rows(batteries, can_edit, can_delete):
    labels = dict(CATEGORIES)
    rows = []
    for b in batteries:
        ref, cap, qty = b["id"], b["capacity"], b["quantity"]
        chem, note = b["chemistry"], b.get("note") or ""
        category = b["category"]
        group = "not_bg" if category == "not_bg_dop" else category
        label = labels.get(group, group) + (" · Доп" if group != category else "")
        updated = f"{b['updated_at']} · {b['updated_by'] or '—'}" if b["updated_at"] else "—"
        cap_html, qty_html = _fmt_num(cap), _fmt_num(qty)
        chem_html, note_html = _esc(chem), _esc(note) or "—"
        if can_edit:
            choices = "".join(
                f'<option {"selected" if value == chem else ""}>{_esc(value)}</option>'
                for value in dict.fromkeys([*CHEMISTRIES, chem])
            )
            cap_html = f'<input aria-label="Ёмкость, мАч" type="number" min="1" name="capacity" value="{cap}">'
            qty_html = f'<input aria-label="Количество, шт." type="number" min="0" name="quantity" value="{qty}">'
            chem_html = f'<select aria-label="Химия" name="chemistry">{choices}</select>'
            note_html = f'<input aria-label="Примечание" name="note" maxlength="200" value="{_esc(note)}" placeholder="Примечание">'
        if can_edit:
            note_html = '<button type="button" class="add-note">+ Примечание</button>' + note_html
        delete = '<button class="row-del" title="Удалить АКБ" aria-label="Удалить АКБ">✕</button>' if can_delete else ""
        rows.append(f"""
        <tr id="bat-{ref}" data-id="{ref}" data-group="{_esc(group)}" data-chemistry="{_esc(chem)}"
            data-capacity="{cap}" data-quantity="{qty}" data-note="{_esc(note)}">
          <td class="capacity">{cap_html}<small> мАч</small></td>
          <td class="chemistry">{chem_html}</td>
          <td class="category">{_esc(label)}</td>
          <td class="note">{note_html}</td>
          <td class="updated" data-empty="{int(updated == '—')}">{_esc(updated)}</td>
          <td class="quantity"><div>{qty_html}<small>шт.</small>{delete}</div></td>
        </tr>""")
    return "".join(rows)


AKB_HTML = r"""<!DOCTYPE html>
<html lang="ru"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<meta name="theme-color" content="#09090b"><title>АКБ на складе</title>
<script>__THEME_INIT__</script>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:var(--font-sans);color:var(--text-primary);background:var(--bg-base);padding:20px 14px 80px;}
__DRAWER_CSS__
</style>
<link rel="stylesheet" href="/static/akb.css?v=22">
<script src="/static/js/akb.js?v=29" defer></script>
</head>
<body class="akb" data-account="__ACCOUNT__">
<div class="toasts" id="toasts"></div>
<div class="wrap">
  <div class="header">
    <button class="burger" onclick="toggleDrawer()">☰</button>
    <h1>АКБ на складе</h1>
    <div class="akb-actions">
      __ADD_BTN__
      <a href="/api/export/akb" title="Все позиции без фильтров" class="btn btn-ghost">""" + ICONS["download"] + r""" Excel</a>
    </div>
  </div>
  <nav id="akbStats" aria-label="Количество по категориям"></nav>
  <div class="akb-tools">
    <input id="searchField" type="search" class="search" aria-label="Поиск по АКБ" placeholder="Поиск по АКБ…" title="Ёмкость, химия, категория или примечание">
    <select class="select" id="akbCategory" aria-label="Категория"><option value="">Все категории</option>__CATEGORY_OPTIONS__</select>
    <select class="select" id="akbChem" aria-label="Химия"><option value="">Вся химия</option>__CHEM_OPTIONS__</select>
    <select class="select" id="akbStock" aria-label="Наличие"><option value="">Все остатки</option><option value="yes">В наличии</option><option value="no">Нет в наличии</option></select>
    <label class="akb-sort">Сортировка
      <select class="select" id="akbSort">
        <option value="" hidden>Выберите порядок</option>
        <option value="group">По категориям ↑</option>
        <option value="-group">По категориям ↓</option>
        <option value="-capacity" selected>Ёмкость ↓</option>
        <option value="capacity">Ёмкость ↑</option>
        <option value="-quantity">Количество ↓</option>
        <option value="quantity">Количество ↑</option>
      </select>
    </label>
    <button class="btn btn-ghost" id="akbReset" hidden>Сбросить</button>
    <button class="btn btn-ghost" id="akbFocus" aria-pressed="false" title="Развернуть таблицу" aria-label="Развернуть таблицу">
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6"/></svg>
    </button>
  </div>
  <div class="table-wrap">
    <table id="akbTable">
      <thead><tr>
        <th aria-sort="descending"><button data-sort="capacity">Ёмкость <span>↓</span></button></th>
        <th>Химия</th><th aria-sort="none"><button data-sort="group">Категория <span>↕</span></button></th><th>Примечание</th><th>Обновлено</th>
        <th><button data-sort="quantity">Количество <span>↕</span></button></th>
      </tr></thead>
      <tbody>__ROWS__</tbody>
    </table>
    <div id="noMatch" hidden>Ничего не найдено</div>
  </div>
  <footer id="akbTotal" aria-live="polite"></footer>
</div>
<div id="addBatModal" class="modal-overlay" onclick="if(event.target===this)closeAddBatModal()">
  <div class="modal">
    <h3>Добавить АКБ</h3>
    <form id="addBatForm">
      <div class="modal-field">
        <label>Ёмкость, мАч *</label>
        <input type="number" inputmode="numeric" id="newCapacity" class="input" required min="1">
      </div>
      <div class="modal-row-2">
        <div class="modal-field">
          <label>Химия</label>
          <select id="newChem" class="select">
            __CHEM_OPTIONS__
          </select>
        </div>
        <div class="modal-field">
          <label>Количество, шт *</label>
          <input type="number" inputmode="numeric" id="newQty" class="input" required min="0" value="0">
        </div>
      </div>
      <div class="modal-field">
        <label>Категория</label>
        <select id="newCat" class="select">
          <option value="regular">Обычный</option>
          <option value="gum">Гуманитарная помощь</option>
          <option value="dop">Дополнительный</option>
          <option value="exchange">На обмен</option>
          <option value="not_bg">Не боеготов</option>
          <option value="not_bg_dop">Не боеготов · Дополнительный</option>
        </select>
      </div>
      <div class="modal-field">
        <label>Примечание</label>
        <input type="text" id="newNote" class="input" maxlength="200" placeholder="Примечание">
      </div>
      <div class="modal-btns">
        <button type="button" class="btn btn-ghost" onclick="closeAddBatModal()">Отмена</button>
        <button type="submit" class="btn btn-primary" id="addBatBtn">Добавить</button>
      </div>
    </form>
  </div>
</div>

<div id="confirmModal" class="modal-overlay" onclick="if(event.target===this)closeConfirm()">
  <div class="modal">
    <h3 id="confirmTitle">Удалить?</h3>
    <p id="confirmText" style="font-size:13px;color:var(--text-secondary);margin-bottom:20px;line-height:1.5;"></p>
    <div class="modal-btns"><button class="btn btn-ghost" onclick="closeConfirm()">Отмена</button><button class="btn btn-primary" id="confirmBtn" onclick="doConfirm()" style="background:var(--danger);color:white;">Удалить</button></div>
  </div>
</div>

__DRAWER_HTML__

</body></html>"""
