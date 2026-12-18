"""Страница учёта АКБ."""
from utils import _esc, _fmt_num

def _chem_class(chem: str) -> str: return "chem-" + chem.lower()
def _updated_html(b: dict) -> str:
    if not b.get("updated_at"): return ""
    who = b.get("updated_by") or "—"
    return f'<div style="font-size:10px;color:var(--text-muted);margin-top:4px;">{_esc(b["updated_at"])} · {_esc(who)}</div>'

def _note_cell(b: dict, can_edit: bool) -> str:
    note = (b.get("note") or "").strip()
    is_dop = b["category"] == "not_bg_dop"
    chip = '<span class="chip chip-med" style="margin-right:6px">Доп</span>' if is_dop else ""
    if can_edit:
        inp = f'<input type="text" class="cell-input note-input" value="{_esc(note)}" placeholder="—" maxlength="200" data-id="{b["id"]}" data-orig="{_esc(note)}" onblur="saveNote(this)" onkeydown="if(event.key===\'Enter\')this.blur()">'
        return f'<div style="display:flex;align-items:center">{chip}{inp}</div>'
    if note: return f'<div style="display:flex;align-items:center">{chip}<span style="font-size:12px;color:var(--text-secondary)">{_esc(note)}</span></div>'
    if is_dop: return f'<div>{chip}</div>'
    return '<span style="color:var(--text-muted)">—</span>'

def _render_akb_row(b: dict, can_edit: bool, can_delete: bool) -> str:
    cap = _fmt_num(b["capacity"]); qty = b["quantity"]
    
    # Если можно редактировать, делаем ёмкость инпутом
    if can_edit:
        cap_html = f'<input type="number" class="cell-input tabular cap-input" style="font-weight:700; font-size:14.5px; max-width:80px;" value="{b["capacity"]}" data-id="{b["id"]}" data-orig="{b["capacity"]}" onblur="saveCap(this)" onkeydown="if(event.key===\'Enter\')this.blur()">'
    else:
        cap_html = f'<span class="tabular" style="font-size:14.5px;font-weight:700;color:var(--text-primary)">{cap}</span>'
        
    # Химия
    if can_edit:
        opts = "".join([f'<option value="{c}" {"selected" if c == b["chemistry"] else ""}>{c}</option>' for c in ["LiPO", "LiHV", "LiON", "Si-C"]])
        chem_html = f'<select class="select chem-select" style="padding: 2px 24px 2px 8px; font-size: 12px; max-width: 80px;" data-id="{b["id"]}" data-orig="{b["chemistry"]}" onchange="saveChem(this)">{opts}</select>'
    else:
        chem_html = f'<span class="chip {_chem_class(b["chemistry"])}" style="background:transparent;border:1px solid var(--border-color);color:var(--text-primary)">{_esc(b["chemistry"])}</span>'

    if can_edit:
        qty_html = f'<input type="number" inputmode="numeric" class="qty-input tabular" value="{qty}" min="0" data-id="{b["id"]}" data-cat="{b["category"]}" data-orig="{qty}" onblur="saveQty(this)" onkeydown="if(event.key===\'Enter\')this.blur()">'
    else:
        qty_color = 'color: var(--text-muted);' if qty == 0 else 'color: var(--text-primary);'
        qty_html = f'<span class="tabular" style="font-size:14px;font-weight:600;{qty_color}">{_fmt_num(qty)}</span>'
        
    del_btn = f'<button class="row-del" onclick="deleteBat({b["id"]})">✕</button>' if can_delete else ""
    row_search = f'{b["capacity"]} {b["chemistry"]} {b["category"]} {b.get("note") or ""}'
    return f"""
    <tr id="bat-{b['id']}" data-row="{row_search}">
      <td><div style="display:flex; align-items:center; gap:4px;">{cap_html} <span style="font-size:11px;color:var(--text-muted)">мАч</span></div>{_updated_html(b)}</td>
      <td>{chem_html}</td>
      <td>{_note_cell(b, can_edit)}</td>
      <td style="text-align:right"><div style="display:flex;align-items:center;justify-content:flex-end;gap:8px">{qty_html}<span style="font-size:11px;color:var(--text-muted)">шт</span>{del_btn}</div></td>
    </tr>"""

def _render_akb_card(b: dict, can_edit: bool, can_delete: bool) -> str:
    cap = _fmt_num(b["capacity"]); qty = b["quantity"]
    
    if can_edit:
        cap_html = f'<input type="number" class="cell-input tabular cap-input" style="font-weight:700; font-size:15px; max-width:80px;" value="{b["capacity"]}" data-id="{b["id"]}" data-orig="{b["capacity"]}" onblur="saveCap(this)" onkeydown="if(event.key===\'Enter\')this.blur()">'
    else:
        cap_html = f'<span class="tabular" style="font-size:15px;font-weight:700;color:var(--text-primary)">{cap}</span>'
        
    if can_edit:
        opts = "".join([f'<option value="{c}" {"selected" if c == b["chemistry"] else ""}>{c}</option>' for c in ["LiPO", "LiHV", "LiON", "Si-C"]])
        chem_html = f'<select class="select chem-select" style="padding: 2px 24px 2px 8px; font-size: 12px; max-width: 90px;" data-id="{b["id"]}" data-orig="{b["chemistry"]}" onchange="saveChem(this)">{opts}</select>'
    else:
        chem_html = f'<span class="chip {_chem_class(b["chemistry"])}" style="background:transparent;border:1px solid var(--border-color);color:var(--text-primary)">{_esc(b["chemistry"])}</span>'

    if can_edit:
        qty_html = f'<input type="number" inputmode="numeric" class="qty-input tabular" value="{qty}" min="0" data-id="{b["id"]}" data-cat="{b["category"]}" data-orig="{qty}" onblur="saveQty(this)" onkeydown="if(event.key===\'Enter\')this.blur()">'
    else:
        qty_color = 'color: var(--text-muted);' if qty == 0 else 'color: var(--text-primary);'
        qty_html = f'<span class="tabular" style="font-size:16px;font-weight:600;{qty_color}">{_fmt_num(qty)}</span>'

    del_btn = f'<button class="row-del" onclick="deleteBat({b["id"]})">✕</button>' if can_delete else ""
    row_search = f'{b["capacity"]} {b["chemistry"]} {b["category"]} {b.get("note") or ""}'
    
    note_block = ""
    if can_edit or (b.get("note") or "").strip():
        note_block = f'<div style="margin-top:8px; padding-top:8px; border-top:1px dashed var(--border-color);">{_note_cell(b, can_edit)}</div>'
        
    return f"""
    <div id="m-bat-{b['id']}" class="akb-card" data-row="{row_search}">
      <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:12px">
        <div style="flex:1;min-width:0">
          <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
            {cap_html} <span style="font-size:11px;color:var(--text-muted)">мАч</span>
            {chem_html}
          </div>
          {_updated_html(b)}
        </div>
        <div style="display:flex;align-items:center;gap:8px">{qty_html}<span style="font-size:11px;color:var(--text-muted)">шт</span>{del_btn}</div>
      </div>
      {note_block}
    </div>"""

AKB_HTML = r"""<!DOCTYPE html>
<html lang="ru"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<meta name="theme-color" content="#09090b"><title>АКБ на складе</title>
<script>__THEME_INIT__</script>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@500;600&display=swap" rel="stylesheet">
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:var(--font-sans);color:var(--text-primary);background:var(--bg-base);padding:20px 14px 80px;}
.wrap{max-width:1180px;margin:0 auto;display:flex;flex-direction:column;gap:16px}
.header{display:flex;align-items:center;gap:12px;padding:12px 16px}
.logo{width:36px;height:36px;border-radius:var(--radius-sm);background:var(--surface-1);display:flex;align-items:center;justify-content:center;font-size:18px;}
h1{font-size:15px;font-weight:600;letter-spacing:-.02em;}
.status{font-size:12px;color:var(--text-secondary);margin-top:2px;display:flex;align-items:center;gap:6px}
.dot{width:6px;height:6px;border-radius:50%;}

.mobile-stats summary { display: none; }
.stats-summary { display: none; padding: 12px 16px; background: var(--surface-0); border: 1px solid var(--border-color); border-radius: var(--radius-md); font-size: 13px; font-weight: 500; cursor: pointer; list-style: none; align-items: center; gap: 8px;}
.stats-summary::-webkit-details-marker { display: none; }
@media(max-width: 760px) { .mobile-stats summary { display: flex; justify-content: space-between; } .mobile-stats:not([open]) .bento-grid { display: none; } .mobile-stats { margin-bottom: 12px; } }

.bento-grid{display:grid;grid-template-columns:repeat(3, 1fr);gap:12px;}
@media(max-width:900px){.bento-grid{grid-template-columns:repeat(2, 1fr);}}
@media(max-width:600px){.bento-grid{grid-template-columns:1fr;}}

.bento-hero{padding:16px 20px;border-radius:var(--radius-md);background:linear-gradient(135deg, rgba(99,102,241,0.12), var(--surface-0) 70%);border:1px solid rgba(99,102,241,0.3);display:flex;flex-direction:column;justify-content:center;gap:8px;}
.bento-hero-label{font-size:10.5px;color:var(--text-secondary);text-transform:uppercase;letter-spacing:.04em;font-weight:600;}
.bento-hero-value{font-size:28px;font-weight:700;line-height:1;font-family:var(--font-mono);color:var(--text-primary);}
.bento-stat{padding:16px 20px;border-radius:var(--radius-md);background:var(--surface-0);border:1px solid var(--border-color);display:flex;flex-direction:column;justify-content:center;gap:8px;}
.bento-stat-label{font-size:10.5px;font-weight:600;color:var(--text-secondary);text-transform:uppercase;letter-spacing:.04em;display:flex;align-items:center;gap:6px;}
.bento-stat-dot{width:6px;height:6px;border-radius:50%;flex-shrink:0;}
.bento-stat-value{font-size:24px;font-weight:600;font-family:var(--font-mono);line-height:1;display:flex;align-items:baseline;gap:6px;}
.bento-stat-value small{font-size:12px;font-weight:500;color:var(--text-muted);}

.filters{padding:12px 16px;display:flex;gap:10px;align-items:center;flex-wrap:wrap;background:var(--surface-0);border:1px solid var(--border-color);border-radius:var(--radius-md);}
.search{flex:1;min-width:200px;padding-left:32px;background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='14' height='14' viewBox='0 0 24 24' fill='none' stroke='%2352525b' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Ccircle cx='11' cy='11' r='8'/%3E%3Cpath d='m21 21-4.35-4.35'/%3E%3C/svg%3E");background-repeat:no-repeat;background-position:10px center;}

.cat-panel{padding:0;overflow:hidden;background:var(--surface-0);border:1px solid var(--border-color);border-radius:var(--radius-md); margin-bottom: 16px;}
.cat-head{padding:12px 16px;display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid var(--border-color);}
.cat-head h3{font-size:13px;font-weight:600;color:var(--text-primary);text-transform:uppercase;letter-spacing:.04em;}
.cat-total{font-size:12px;font-weight:600;color:var(--text-secondary);font-family:var(--font-mono);}

/* ПО УМОЛЧАНИЮ СКРЫВАЕМ ТАБЛИЦУ И ПОКАЗЫВАЕМ КАРТОЧКИ (МОБИЛЬНЫЕ) */
.table-wrap{display:none;padding:0;overflow:auto;}
.akb-cards{display:flex;flex-direction:column;padding:0;gap:0;background:var(--surface-0);overflow:hidden;}

/* ДЛЯ ПК ПОКАЗЫВАЕМ ТАБЛИЦУ И СКРЫВАЕМ КАРТОЧКИ */
@media(min-width:901px){
  .table-wrap{display:block;}
  .akb-cards{display:none;}
}

.akb-table{width:100%;min-width:600px;border-collapse:collapse;font-size:13px;table-layout:fixed;}
.akb-table thead{background:var(--surface-1);}
.akb-table th{text-align:left;padding:14px 16px;font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:.04em;color:var(--text-secondary);background:var(--surface-1);}
.akb-table th.right{text-align:right;}
.akb-table td{padding:16px;border-bottom:1px solid var(--border-color);vertical-align:middle; overflow-wrap: anywhere;}

[data-theme="dark"] .akb-table tbody tr:nth-child(even) td { background-color: rgba(255,255,255,0.03); }
[data-theme="light"] .akb-table tbody tr:nth-child(even) td { background-color: rgba(0,0,0,0.025); }

.akb-table tbody tr:hover td{background-color: var(--surface-2) !important;}
.akb-table tbody tr:last-child td{border-bottom:none;}

@keyframes highlightTarget { 0% { background-color: rgba(99,102,241,0.15); } 100% { background-color: transparent; } }
.highlight-target { animation: highlightTarget 2s ease-out; }

.cell-input{width:100%;background:transparent;border:1px solid transparent;color:var(--text-primary);border-radius:4px;padding:4px 6px;font-size:13px;font-family:inherit;outline:none;transition:.15s;}
.cell-input:hover{background:var(--surface-0);border-color:var(--border-color);}
.cell-input:focus{background:var(--bg-base);border-color:var(--text-secondary);box-shadow:0 0 0 1px var(--text-secondary);}
.cell-input.saved{background:rgba(16,185,129,0.1);border-color:var(--success);}

.qty-input{width:100%;max-width:70px;padding:4px 6px;border-radius:4px;background:transparent;border:1px solid transparent;color:var(--text-primary);font-size:13px;font-family:var(--font-mono);font-weight:500;text-align:right;outline:none;transition:.15s;}
.qty-input:hover{background:var(--surface-0);border-color:var(--border-color);}
.qty-input:focus{background:var(--bg-base);border-color:var(--text-secondary);}
.qty-input.saved{background:rgba(16,185,129,0.1);border-color:var(--success);}

.row-del{background:transparent;color:var(--text-muted);border:none;width:24px;height:24px;border-radius:4px;cursor:pointer;font-size:12px;transition:.15s;}
.row-del:hover{color:var(--danger);background:rgba(239,68,68,0.1);}

.akb-card{padding:16px;border-bottom:1px solid var(--border-color);display:flex;flex-direction:column;gap:8px; overflow-wrap: anywhere;}
[data-theme="dark"] .akb-card:nth-child(even) { background-color: rgba(255,255,255,0.03); }
[data-theme="light"] .akb-card:nth-child(even) { background-color: rgba(0,0,0,0.025); }
.akb-card:last-child{border-bottom:none;}

body.view-mode .cell-input, body.view-mode .qty-input { border: none !important; background: transparent !important; pointer-events: none !important; padding: 0 !important; height: auto !important; font-size: 13px !important; width: 100% !important; box-shadow: none !important; color: var(--text-primary) !important; }
body.view-mode .row-del, body.view-mode .add-btn { display: none !important; }

@media(max-width: 760px) {
  body.view-mode .akb-cards { padding: 0; gap: 0; border: none; background: transparent; }
  body.view-mode .akb-card { padding: 12px 16px; border-radius: 0; border: none; border-bottom: 1px solid var(--border-color); background: transparent; gap: 4px; }
  body.view-mode .akb-card:last-child { border-bottom: none; }
  body.view-mode .note-input { padding: 0 !important; }
}

.no-match{padding:40px;text-align:center;color:var(--text-secondary);font-size:13px;display:none;}

@media(max-width:760px){
  body{padding:10px 10px calc(80px + env(safe-area-inset-bottom, 0px));}
  .wrap{gap:12px;}
  .header{padding:10px 12px;gap:8px;}
  h1{font-size:14px;}
  .bento-grid{gap:10px;}
  .bento-hero{padding:16px;border-radius:var(--radius-md);}
  .bento-hero-value{font-size:28px;}
  .bento-stat{padding:12px;}
  .bento-stat-value{font-size:20px;}
  .filters{padding:10px 12px;flex-direction:column;align-items:stretch;}
  .filters .btn, .filters a.btn {width:100%;justify-content:center;min-height:40px;}
  .qty-input{width:60px;}
}
__DRAWER_CSS__
</style>
</head>
<body>
<div class="toasts" id="toasts"></div>
<div class="wrap">
  <div class="glass header">
    <button class="burger" onclick="toggleDrawer()">☰</button>
    <div class="logo">🔋</div>
    <div><h1>АКБ на складе</h1><div class="status">__STATUS_HTML__</div></div>
  </div>

  <details class="mobile-stats" open id="statsDetails">
    <summary class="stats-summary"><span>📊 Статистика</span> <span>▼</span></summary>
    <div class="bento-grid">
      <div class="bento-hero">
        <div class="bento-hero-label">Всего на складе</div>
        <div class="bento-hero-value"><span id="stat-total" data-val="__TOTAL__">__TOTAL_FMT__</span></div>
      </div>
      __STAT_CARDS__
    </div>
  </details>

  <div class="filters">
    <input type="text" id="searchField" class="search" placeholder="Поиск…">
    <button type="button" class="btn btn-ghost" onclick="toggleViewMode()" id="viewToggleBtn">👁 Просмотр</button>
    <a href="/api/export/akb" class="btn btn-ghost">📥 Excel</a>
  </div>

  __CATEGORY_PANELS__

  <div id="noMatch" class="no-match">Ничего не найдено</div>
</div>

<button class="fab add-btn" onclick="openAddBatModal()" title="Добавить АКБ">+</button>

<div id="addBatModal" class="modal-overlay" onclick="if(event.target===this)closeAddBatModal()">
  <div class="modal">
    <h3>Добавить АКБ</h3>
    <form id="addBatForm" novalidate>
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
        <input type="text" id="newNote" class="input" maxlength="200" placeholder="—">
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

<script>
if (window.innerWidth <= 760) { const d = document.getElementById('statsDetails'); if (d) d.removeAttribute('open'); }
window.addEventListener('load', () => { 
  const hash = window.location.hash; 
  if (hash) { 
    let targetEl = document.querySelector(hash); 
    if (window.innerWidth <= 760) { 
      const mEl = document.querySelector('#m-' + hash.substring(1)); 
      if (mEl) targetEl = mEl; 
    } 
    if (targetEl) { 
      setTimeout(() => { targetEl.scrollIntoView({ behavior: 'smooth', block: 'center' }); targetEl.classList.add('highlight-target'); setTimeout(() => targetEl.classList.remove('highlight-target'), 2500); }, 300); 
    } 
  } 
});

// ПРИНУДИТЕЛЬНОЕ СКРЫТИЕ ВСЕХ ТАБЛИЦ НА МОБИЛЬНЫХ
setTimeout(() => {
    if (window.innerWidth <= 900) {
        document.querySelectorAll('table').forEach(t => t.style.display = 'none');
        document.querySelectorAll('.table-wrap').forEach(t => t.style.display = 'none');
    }
}, 100);

let isViewMode = localStorage.getItem('app_view_mode') === 'true';
function applyViewMode() { document.body.classList.toggle('view-mode', isViewMode); const btn = document.getElementById('viewToggleBtn'); if (btn) btn.innerHTML = isViewMode ? '✏️ Редакт.' : '👁 Просмотр'; }
function toggleViewMode() { isViewMode = !isViewMode; localStorage.setItem('app_view_mode', isViewMode); applyViewMode(); }
document.addEventListener('DOMContentLoaded', applyViewMode);

async function undoDelete(id, btn) { btn.disabled = true; try { const r = await fetch(`/api/batteries/${id}/restore`, {method: 'POST'}); if (r.ok) { btn.parentElement.remove(); location.reload(); } } catch(e) {} }

let pendingConfirmAction = null;
function askConfirm(title, text, onYes, confirmLabel = 'Удалить') { pendingConfirmAction = onYes; document.getElementById('confirmTitle').textContent = title; document.getElementById('confirmText').textContent = text; document.getElementById('confirmBtn').textContent = confirmLabel; document.getElementById('confirmModal').classList.add('show'); }
function closeConfirm() { document.getElementById('confirmModal').classList.remove('show'); pendingConfirmAction = null; }
async function doConfirm() { const action = pendingConfirmAction; closeConfirm(); if (action) await action(); }
document.addEventListener('keydown', e => { if (e.key === 'Escape') { if (document.getElementById('confirmModal').classList.contains('show')) closeConfirm(); if (document.getElementById('addBatModal').classList.contains('show')) closeAddBatModal(); } });

function refreshUpdatedLine(el, who) {
  const row = el.closest('[data-row]'); if (!row) return;
  const now = new Date(); const pad = n => String(n).padStart(2, '0');
  const dt = `${pad(now.getDate())}.${pad(now.getMonth()+1)}.${now.getFullYear()} ${pad(now.getHours())}:${pad(now.getMinutes())}`;
  let updEl = row.querySelector('.cap-upd');
  if (!updEl) { const capEl = row.querySelector('.cap')?.parentElement; if (!capEl) return; updEl = document.createElement('div'); updEl.className = 'cap-upd'; updEl.style.cssText = 'font-size:10px;color:var(--text-muted);margin-top:4px'; capEl.appendChild(updEl); }
  updEl.textContent = `${dt} · ${who || 'вы'}`;
}

async function saveCap(el) {
  const id = el.dataset.id, orig = parseInt(el.dataset.orig), val = parseInt(el.value);
  if (isNaN(val) || val <= 0) { el.value = orig; return; }
  if (val === orig) return;
  el.disabled = true;
  try {
    const r = await fetch(`/api/batteries/${id}`, { method: 'PATCH', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({capacity: val}) });
    if (!r.ok) throw new Error();
    el.dataset.orig = val;
    el.classList.add('saved'); setTimeout(() => el.classList.remove('saved'), 800);
    toast('Ёмкость обновлена', 'success');
  } catch(e) { el.value = orig; toast('Ошибка', 'error'); } finally { el.disabled = false; }
}

async function saveChem(el) {
  const id = el.dataset.id, orig = el.dataset.orig, val = el.value;
  if (val === orig) return;
  el.disabled = true;
  try {
    const r = await fetch(`/api/batteries/${id}`, { method: 'PATCH', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({chemistry: val}) });
    if (!r.ok) throw new Error();
    el.dataset.orig = val;
    el.classList.add('saved'); setTimeout(() => el.classList.remove('saved'), 800);
    toast('Химия обновлена', 'success');
  } catch(e) { el.value = orig; toast('Ошибка', 'error'); } finally { el.disabled = false; }
}

async function saveQty(el) {
  const id = el.dataset.id, cat = el.dataset.cat, orig = parseInt(el.dataset.orig) || 0, val = parseInt(el.value);
  if (isNaN(val) || val < 0) { el.value = orig; return; }
  if (val === orig) return;
  el.disabled = true;
  try {
    const r = await fetch(`/api/batteries/${id}`, { method: 'PATCH', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({quantity: val}) });
    if (!r.ok) throw new Error();
    el.dataset.orig = val; el.classList.add('saved'); setTimeout(() => el.classList.remove('saved'), 800);
    const diff = val - orig; const groupKey = cat === 'not_bg_dop' ? 'not_bg' : cat;
    const gt = document.getElementById('stat-total'); if (gt) { gt.dataset.val = (parseInt(gt.dataset.val) + diff).toString(); gt.textContent = fmtNum(parseInt(gt.dataset.val)); }
    const ct = document.getElementById('stat-' + groupKey); if (ct) { ct.dataset.val = (parseInt(ct.dataset.val) + diff).toString(); ct.textContent = fmtNum(parseInt(ct.dataset.val)); }
    const sec = document.getElementById('sec-' + groupKey); if (sec) { const q = sec.querySelector('.cat-total'); if (q) { q.dataset.val = (parseInt(q.dataset.val) + diff).toString(); q.textContent = fmtNum(parseInt(q.dataset.val)) + ' шт'; } }
    refreshUpdatedLine(el, 'вы');
  } catch(e) { el.value = orig; toast('Ошибка', 'error'); } finally { el.disabled = false; }
}

async function saveNote(el) {
  const id = el.dataset.id, orig = el.dataset.orig || '', val = (el.value || '').trim();
  if (val === orig) return;
  el.disabled = true;
  try {
    const r = await fetch(`/api/batteries/${id}`, { method: 'PATCH', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({note: val}) });
    if (!r.ok) { const err = await r.json().catch(() => ({})); throw new Error(err.detail || 'error'); }
    el.dataset.orig = val; el.classList.add('saved'); setTimeout(() => el.classList.remove('saved'), 800);
    refreshUpdatedLine(el, 'вы'); toast('Сохранено', 'success');
  } catch(e) { el.value = orig; toast('Ошибка', 'error'); } finally { el.disabled = false; }
}

function deleteBat(id) {
  askConfirm('Удалить АКБ?', 'Вы сможете вернуть его в течение нескольких секунд.', async () => {
    document.querySelectorAll(`[data-row][data-id="${id}"]`).forEach(el => el.style.opacity = '0.3');
    try { const r = await fetch(`/api/batteries/${id}`, {method: 'DELETE'}); if (!r.ok) { toast('Ошибка', 'error'); return; } toast('Удалено', 'success', id); setTimeout(() => location.reload(), 3500); } catch(e) { toast('Ошибка', 'error'); }
  });
}

const searchEl = document.getElementById('searchField');
if (searchEl) {
  searchEl.addEventListener('input', () => {
    const q = searchEl.value.toLowerCase().trim(); let anyVisible = false;
    document.querySelectorAll('.cat-panel').forEach(panel => {
      let hasVisible = false;
      panel.querySelectorAll('[data-row]').forEach(row => { const hay = (row.dataset.row || '').toLowerCase(); const show = !q || hay.includes(q); row.style.display = show ? '' : 'none'; if (show) hasVisible = true; });
      panel.style.display = hasVisible ? '' : 'none'; if (hasVisible) anyVisible = true;
    });
    document.getElementById('noMatch').style.display = anyVisible ? 'none' : 'block';
  });
}

function openAddBatModal() { document.getElementById('addBatModal').classList.add('show'); setTimeout(() => document.getElementById('newCapacity').focus(), 60); }
function closeAddBatModal() { document.getElementById('addBatModal').classList.remove('show'); }

const addForm = document.getElementById('addBatForm');
if (addForm) {
  addForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const capInput = document.getElementById('newCapacity'), qtyInput = document.getElementById('newQty');
    const capacity = parseInt(capInput.value, 10), quantity = parseInt(qtyInput.value, 10);
    if (!capacity || capacity <= 0) { toast('Укажите ёмкость', 'error'); return; }
    if (isNaN(quantity) || quantity < 0) { toast('Укажите количество', 'error'); return; }
    const payload = { capacity, chemistry: document.getElementById('newChem').value, category: document.getElementById('newCat').value, quantity, note: document.getElementById('newNote').value.trim() };
    const addBtn = document.getElementById('addBatBtn'); addBtn.disabled = true; addBtn.textContent = '...';
    try {
      const r = await fetch('/api/batteries', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload) });
      if (!r.ok) { const err = await r.json().catch(() => ({})); toast(err.detail || 'Ошибка', 'error'); return; }
      toast('Добавлено', 'success'); setTimeout(() => location.reload(), 900);
    } catch(err) { toast('Ошибка сети', 'error'); } finally { addBtn.disabled = false; addBtn.textContent = 'Добавить'; }
  });
}
</script>
</body></html>"""
