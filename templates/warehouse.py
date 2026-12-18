"""Страница Склада: bento + табы + inline + режим просмотра + FAB."""
from config import WAREHOUSE_SHEETS
from utils import _esc, _fmt_num

def _updated_html(item: dict) -> str:
    if not item.get("updated_at"): return ""
    who = item.get("updated_by") or "—"
    return f'<div style="font-size:10px;color:var(--text-muted);margin-top:4px;">{_esc(item["updated_at"])} · {_esc(who)}</div>'

def _render_row(item: dict, can_edit: bool, can_delete: bool, is_archived: bool) -> str:
    name = _esc(item["name"]); extra = _esc(item.get("extra") or ""); note = _esc(item.get("note") or "")
    tech = item["tech_qty"]; stock = item["stock_qty"]; total = tech + stock
    iid = item["id"]; img = item.get("image_path") or ""

    if img:
        img_html = f'<img src="/static/uploads/{img}" class="thumb" onclick="showImg(this.src)">'
    elif can_edit and not is_archived:
        img_html = f'<div class="upload-btn" onclick="triggerUpload({iid})">📷</div>'
    else:
        img_html = '<div style="width:24px"></div>'

    if can_edit and not is_archived:
        name_html = f'<input type="text" class="cell-input name-input" value="{name}" data-id="{iid}" data-field="name" data-orig="{name}" onblur="saveField(this)" onkeydown="if(event.key===\'Enter\')this.blur()">'
        extra_html = f'<input type="text" class="cell-input extra-input" value="{extra}" data-id="{iid}" data-field="extra" data-orig="{extra}" placeholder="—" onblur="saveField(this)" onkeydown="if(event.key===\'Enter\')this.blur()">'
        tech_html = f'<input type="number" inputmode="numeric" class="qty-input tabular" value="{tech}" min="0" data-id="{iid}" data-field="tech_qty" data-orig="{tech}" oninput="debouncedSave(this)" onblur="saveField(this)" onkeydown="if(event.key===\'Enter\')this.blur()">'
        stock_html = f'<input type="number" inputmode="numeric" class="qty-input tabular" value="{stock}" min="0" data-id="{iid}" data-field="stock_qty" data-orig="{stock}" oninput="debouncedSave(this)" onblur="saveField(this)" onkeydown="if(event.key===\'Enter\')this.blur()">'
        note_html = f'<input type="text" class="cell-input note-input" value="{note}" data-id="{iid}" data-field="note" data-orig="{note}" placeholder="—" maxlength="200" onblur="saveField(this)" onkeydown="if(event.key===\'Enter\')this.blur()">'
    else:
        name_html = f'<div style="font-weight:600;color:var(--text-primary);font-size:13.5px;">{name}</div>'
        extra_html = f'<span style="font-size:12px;color:var(--text-secondary);font-family:var(--font-mono)">{extra or "—"}</span>'
        
        tech_color = 'color: var(--text-muted);' if tech == 0 else 'color: var(--text-primary);'
        stock_color = 'color: var(--text-muted);' if stock == 0 else ('color: var(--warning);' if stock < 10 else 'color: var(--text-primary);')
        
        tech_html = f'<span class="tabular" style="font-size:13px; font-weight:500; {tech_color}">{_fmt_num(tech)}</span>'
        stock_html = f'<span class="tabular" style="font-size:13px; font-weight:500; {stock_color}">{_fmt_num(stock)}</span>'
        note_html = f'<span style="font-size:12px;color:var(--text-secondary);">{note or "—"}</span>'

    if is_archived: btn = f'<button class="row-restore" onclick="restoreItem({iid})">↺</button>'
    elif can_delete: btn = f'<button class="row-del" onclick="deleteItem({iid})">✕</button>'
    else: btn = ""

    row_search = f'{item["name"]} {item.get("extra") or ""} {item.get("note") or ""}'

    return f"""
    <tr id="wh-{iid}" data-row="{_esc(row_search)}" data-id="{iid}">
      <td style="width:40px;text-align:center">{img_html}</td>
      <td>{name_html}{_updated_html(item)}</td>
      <td>{extra_html}</td>
      <td>{note_html}</td>
      <td style="text-align:right">{tech_html}</td>
      <td style="text-align:right">{stock_html}</td>
      <td style="text-align:right" class="total-cell tabular" data-total="{total}" style="font-weight:600;color:var(--accent)">{_fmt_num(total)}</td>
      <td style="text-align:right;white-space:nowrap">
        <button class="row-history-btn" onclick="toggleHistory(this, {iid}, false)" title="История изменений">▼</button>
        {btn}
      </td>
    </tr>
    <tr class="history-row" id="history-{iid}" style="display:none;background:var(--surface-1);">
      <td colspan="8" style="padding:0; border-bottom:none;">
        <div class="history-content" style="padding:10px 20px; font-size:12px; color:var(--text-secondary); border-left:2px solid var(--accent); margin-left:40px;"></div>
      </td>
    </tr>"""

def _render_card(item: dict, can_edit: bool, can_delete: bool, is_archived: bool) -> str:
    name = _esc(item["name"]); extra = _esc(item.get("extra") or ""); note = _esc(item.get("note") or "")
    tech = item["tech_qty"]; stock = item["stock_qty"]; total = tech + stock
    iid = item["id"]; img = item.get("image_path") or ""

    if img: img_html = f'<img src="/static/uploads/{img}" style="width:32px;height:32px;border-radius:4px;object-fit:cover" onclick="showImg(this.src)">'
    elif can_edit and not is_archived: img_html = f'<div class="upload-btn-mobile" onclick="triggerUpload({iid})">📷</div>'
    else: img_html = ""

    if can_edit and not is_archived:
        name_html = f'<input type="text" class="cell-input name-input" value="{name}" data-id="{iid}" data-field="name" data-orig="{name}" onblur="saveField(this)">'
        extra_html = f'<input type="text" class="cell-input extra-input" value="{extra}" data-id="{iid}" data-field="extra" data-orig="{extra}" placeholder="—" onblur="saveField(this)">'
        tech_html = f'<input type="number" inputmode="numeric" class="qty-input tabular" value="{tech}" min="0" data-id="{iid}" data-field="tech_qty" data-orig="{tech}" oninput="debouncedSave(this)" onblur="saveField(this)">'
        stock_html = f'<input type="number" inputmode="numeric" class="qty-input tabular" value="{stock}" min="0" data-id="{iid}" data-field="stock_qty" data-orig="{stock}" oninput="debouncedSave(this)" onblur="saveField(this)">'
        note_html = f'<input type="text" class="cell-input note-input" value="{note}" data-id="{iid}" data-field="note" data-orig="{note}" placeholder="Примечание" onblur="saveField(this)">'
    else:
        name_html = f'<div style="font-weight:600;font-size:14px;color:var(--text-primary)">{name}</div>'
        extra_html = f'<span style="font-size:12px;color:var(--text-secondary);font-family:var(--font-mono)">{extra or "—"}</span>'
        
        tech_color = 'color: var(--text-muted);' if tech == 0 else 'color: var(--text-primary);'
        stock_color = 'color: var(--text-muted);' if stock == 0 else ('color: var(--warning);' if stock < 10 else 'color: var(--text-primary);')
        
        tech_html = f'<span class="tabular" style="font-size:13px; font-weight:500; {tech_color}">{_fmt_num(tech)}</span>'
        stock_html = f'<span class="tabular" style="font-size:13px; font-weight:500; {stock_color}">{_fmt_num(stock)}</span>'
        note_html = f'<span style="font-size:12px;color:var(--text-secondary);">{note or "—"}</span>'

    if is_archived: btn = f'<button class="row-restore" onclick="restoreItem({iid})">↺</button>'
    elif can_delete: btn = f'<button class="row-del" onclick="deleteItem({iid})">✕</button>'
    else: btn = ""

    row_search = f'{item["name"]} {item.get("extra") or ""} {item.get("note") or ""}'

    return f"""
    <div id="m-wh-{iid}" class="wh-card" data-row="{_esc(row_search)}" data-id="{iid}">
      <div class="wh-card-head">
        {img_html}
        <div style="flex:1;min-width:0">
          {name_html}
          <div style="margin-top:4px">{extra_html}</div>
          {_updated_html(item)}
        </div>
        <div style="display:flex;gap:4px;align-items:flex-start">
          <button class="row-history-btn" onclick="toggleHistory(this, {iid}, true)" title="История">▼</button>
          {btn}
        </div>
      </div>
      <div style="margin:8px 0">{note_html}</div>
      <div class="wh-card-qty">
        <div class="wh-qty-block"><span style="font-size:11px;color:var(--text-secondary)">ТЭЧ</span>{tech_html}</div>
        <div class="wh-qty-block"><span style="font-size:11px;color:var(--text-secondary)">Склад</span>{stock_html}</div>
        <div class="wh-qty-block" style="grid-column:span 2;justify-content:center;background:var(--surface-2);border:none">
          <span style="font-size:11px;color:var(--text-secondary)">Всего</span><span class="tabular total-cell" data-total="{total}" style="color:var(--accent);font-weight:600">{_fmt_num(total)}</span>
        </div>
      </div>
      <div class="history-content-mobile" id="history-m-{iid}" style="display:none;font-size:12px;color:var(--text-secondary);margin-top:8px;padding-top:8px;border-top:1px dashed var(--border-color)"></div>
    </div>"""

WAREHOUSE_HTML = r"""<!DOCTYPE html>
<html lang="ru"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<meta name="theme-color" content="#09090b"><title>Склад подразделения</title>
<script>__THEME_INIT__</script>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@500;600&display=swap" rel="stylesheet">
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:var(--font-sans);color:var(--text-primary);background:var(--bg-base);padding:20px 14px 80px;}
.wrap{max-width:1280px;margin:0 auto;display:flex;flex-direction:column;gap:16px}
.header{display:flex;align-items:center;gap:12px;padding:12px 16px}
.logo{width:36px;height:36px;border-radius:var(--radius-sm);background:var(--surface-1);display:flex;align-items:center;justify-content:center;font-size:18px;}
h1{font-size:15px;font-weight:600;letter-spacing:-.02em;}
.status{font-size:12px;color:var(--text-secondary);margin-top:2px;display:flex;align-items:center;gap:6px}
.dot{width:6px;height:6px;border-radius:50%;}

.mobile-stats summary { display: none; }
.stats-summary { display: none; padding: 12px 16px; background: var(--surface-0); border: 1px solid var(--border-color); border-radius: var(--radius-md); font-size: 13px; font-weight: 500; cursor: pointer; list-style: none; align-items: center; gap: 8px;}
.stats-summary::-webkit-details-marker { display: none; }
@media(max-width: 760px) {
  .mobile-stats summary { display: flex; justify-content: space-between; }
  .mobile-stats:not([open]) .bento-grid { display: none; }
  .mobile-stats { margin-bottom: 12px; }
}

.bento-grid{display:grid;grid-template-columns:2fr 1fr 1fr 1fr;grid-template-rows:1fr;gap:12px;}
@media(max-width:1024px){.bento-grid{grid-template-columns:repeat(2,1fr);grid-template-rows:auto auto}}
@media(max-width:600px){.bento-grid{grid-template-columns:1fr;grid-template-rows:auto auto auto auto} .bento-hero{grid-column:span 1; grid-row:span 1;}}

.bento-hero{grid-column:1;grid-row:1 / span 2;position:relative;padding:20px;border-radius:var(--radius-md);background:var(--surface-0);border:1px solid var(--border-color);display:flex;flex-direction:column;justify-content:center;}
.bento-hero-label{font-size:11px;color:var(--text-secondary);text-transform:uppercase;letter-spacing:.04em;font-weight:600;}
.bento-hero-value{font-size:36px;font-weight:600;line-height:1;margin-top:8px;font-family:var(--font-mono);}
.bento-stat{padding:16px;border-radius:var(--radius-md);background:var(--surface-0);border:1px solid var(--border-color);display:flex;flex-direction:column;gap:8px;}
.bento-stat-label{font-size:10.5px;font-weight:600;color:var(--text-secondary);text-transform:uppercase;letter-spacing:.04em;display:flex;align-items:center;gap:6px;}
.bento-stat-dot{width:6px;height:6px;border-radius:50%;}
.bento-stat-value{font-size:24px;font-weight:600;font-family:var(--font-mono);line-height:1;}

.tabs{display:flex;gap:4px;overflow-x:auto;padding:0 4px;}
.tab{padding:8px 12px;border-radius:var(--radius-sm);font-size:13px;font-weight:500;border:1px solid transparent;background:transparent;color:var(--text-secondary);cursor:pointer;white-space:nowrap;text-decoration:none;transition:.15s;}
.tab:hover{background:var(--surface-1);color:var(--text-primary);}
.tab.active{background:var(--surface-2);color:var(--text-primary);}
.tab-akb{background:transparent;color:var(--text-secondary);border-color:var(--border-color);}
.tab-akb:hover{background:var(--surface-1);color:var(--text-primary);}
.tab .tab-count{font-size:11px;font-weight:600;background:var(--surface-2);padding:2px 6px;border-radius:4px;margin-left:6px;font-family:var(--font-mono);color:var(--text-secondary);}

.filters{padding:12px 16px;display:flex;gap:10px;align-items:center;flex-wrap:wrap;background:var(--surface-0);border:1px solid var(--border-color);border-radius:var(--radius-md);}
.search{flex:1;min-width:200px;padding-left:32px;background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='14' height='14' viewBox='0 0 24 24' fill='none' stroke='%2352525b' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Ccircle cx='11' cy='11' r='8'/%3E%3Cpath d='m21 21-4.35-4.35'/%3E%3C/svg%3E");background-repeat:no-repeat;background-position:10px center;}

.thumb{width:24px;height:24px;border-radius:4px;object-fit:cover;cursor:pointer;}
.thumb-mobile{width:32px;height:32px;border-radius:4px;object-fit:cover;}
.upload-btn{width:24px;height:24px;border-radius:4px;background:var(--surface-1);border:1px dashed var(--border-color);display:flex;align-items:center;justify-content:center;cursor:pointer;font-size:12px;color:var(--text-secondary);}
.upload-btn:hover{background:var(--surface-2);color:var(--text-primary);}
.upload-btn-mobile{width:32px;height:32px;border-radius:4px;background:var(--surface-1);border:1px dashed var(--border-color);display:flex;align-items:center;justify-content:center;cursor:pointer;font-size:14px;color:var(--text-secondary);}

body.view-mode .cell-input, body.view-mode .qty-input { border: none !important; background: transparent !important; pointer-events: none !important; padding: 0 !important; height: auto !important; font-size: 13px !important; width: 100% !important; box-shadow: none !important; color: var(--text-primary) !important; }
body.view-mode .row-del, body.view-mode .add-btn, body.view-mode .upd-line { display: none !important; }
body.view-mode .extra-input:placeholder-shown, body.view-mode .note-input:placeholder-shown { display: none !important; }
@media(max-width: 760px) {
  body.view-mode .wh-cards { padding: 0; gap: 0; border: none; background: transparent; }
  body.view-mode .wh-card { display: flex; flex-direction: column; padding: 12px 16px; border-radius: 0; border: none; border-bottom: 1px solid var(--border-color); background: transparent; gap: 4px; }
  body.view-mode .wh-card:last-child { border-bottom: none; }
  body.view-mode .wh-card-head { display: flex; justify-content: space-between; }
  body.view-mode .wh-card-qty { display: flex; gap: 12px; margin-top: 4px; align-items: center; }
  body.view-mode .wh-qty-block { background: transparent; border: none; padding: 0; display: flex; align-items: baseline; gap: 4px; }
  body.view-mode .wh-qty-block span:first-child { color: var(--text-muted); font-size: 11px; }
  body.view-mode .wh-qty-block .tabular { color: var(--text-primary); font-weight: 600; font-size: 14px; }
}

/* ПО УМОЛЧАНИЮ СКРЫВАЕМ ТАБЛИЦУ И ПОКАЗЫВАЕМ КАРТОЧКИ (МОБИЛЬНЫЕ) */
.table-wrap{display:none;padding:0;overflow:auto;background:var(--surface-0);border:1px solid var(--border-color);border-radius:var(--radius-md);}
.wh-cards{display:flex;flex-direction:column;padding:0;gap:0;background:var(--surface-0);border:1px solid var(--border-color);border-radius:var(--radius-md);overflow:hidden;}

/* ДЛЯ ПК ПОКАЗЫВАЕМ ТАБЛИЦУ И СКРЫВАЕМ КАРТОЧКИ */
@media(min-width:901px){
  .table-wrap{display:block;}
  .wh-cards{display:none;}
}

table{width:100%;min-width:800px;border-collapse:collapse;font-size:13px;table-layout:fixed;}
thead{background:var(--surface-1);}
th{text-align:left;padding:14px 16px;font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:.04em;color:var(--text-secondary);background:var(--surface-1);}
td{padding:16px;border-bottom:1px solid var(--border-color);vertical-align:middle; overflow-wrap: anywhere;}

[data-theme="dark"] tbody tr:nth-child(even) td { background-color: rgba(255,255,255,0.03); }
[data-theme="light"] tbody tr:nth-child(even) td { background-color: rgba(0,0,0,0.025); }
tbody tr:hover td{background-color: var(--surface-2) !important;}
tbody tr:last-child td{border-bottom:none;}

@keyframes highlightTarget { 0% { background-color: rgba(99,102,241,0.15); } 100% { background-color: transparent; } }
.highlight-target { animation: highlightTarget 2s ease-out; }

.cell-input{width:100%;background:transparent;border:1px solid transparent;color:var(--text-primary);border-radius:4px;padding:4px 6px;font-size:13px;font-family:inherit;outline:none;transition:.15s;}
.cell-input:hover{background:var(--surface-0);border-color:var(--border-color);}
.cell-input:focus{background:var(--bg-base);border-color:var(--text-secondary);box-shadow:0 0 0 1px var(--text-secondary);}
.cell-input.saved{background:rgba(16,185,129,0.1);border-color:var(--success);}

.name-input { font-weight: 600; font-size: 13.5px; }

.qty-input{width:100%;max-width:70px;padding:4px 6px;border-radius:4px;background:transparent;border:1px solid transparent;color:var(--text-primary);font-size:13px;font-family:var(--font-mono);font-weight:500;text-align:right;outline:none;transition:.15s;}
.qty-input:hover{background:var(--surface-0);border-color:var(--border-color);}
.qty-input:focus{background:var(--bg-base);border-color:var(--text-secondary);}
.qty-input.saved{background:rgba(16,185,129,0.1);border-color:var(--success);}

.row-del{background:transparent;color:var(--text-muted);border:none;width:24px;height:24px;border-radius:4px;cursor:pointer;font-size:12px;transition:.15s;}
.row-del:hover{color:var(--danger);background:rgba(239,68,68,0.1);}
.row-restore{background:transparent;color:var(--text-muted);border:none;width:24px;height:24px;border-radius:4px;cursor:pointer;font-size:14px;transition:.15s;}
.row-restore:hover{color:var(--success);background:rgba(16,185,129,0.1);}
.row-history-btn { background:transparent; color:var(--text-muted); border:none; width:24px; height:24px; border-radius:4px; cursor:pointer; font-size:10px; transition:.15s; display:inline-flex; align-items:center; justify-content:center; vertical-align:middle; }
.row-history-btn:hover { color:var(--accent); background:rgba(99,102,241,0.1); }

.wh-card{padding:16px;border-bottom:1px solid var(--border-color);display:flex;flex-direction:column;gap:8px; overflow-wrap: anywhere;}
[data-theme="dark"] .wh-card:nth-child(even) { background-color: rgba(255,255,255,0.03); }
[data-theme="light"] .wh-card:nth-child(even) { background-color: rgba(0,0,0,0.025); }
.wh-card:last-child{border-bottom:none;}
.wh-card-head{display:flex;align-items:flex-start;justify-content:space-between;gap:10px;}
.wh-card-qty{display:grid;grid-template-columns:1fr 1fr;gap:8px;}
.wh-qty-block{background:var(--surface-2);padding:6px 10px;border-radius:var(--radius-sm);display:flex;align-items:center;justify-content:space-between;}

.empty{padding:40px;text-align:center;color:var(--text-secondary);font-size:13px;}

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
}
__DRAWER_CSS__
</style>
</head>
<body>
<div class="toasts" id="toasts"></div>
<input type="file" id="globalFileUpload" accept="image/*" style="display:none">
<div class="wrap">
  <div class="glass header">
    <button class="burger" onclick="toggleDrawer()">☰</button>
    <div class="logo">📦</div>
    <div style="min-width:0">
      <h1>Склад подразделения</h1>
      <div class="status">__STATUS_HTML__</div>
    </div>
  </div>

  <details class="mobile-stats" open id="statsDetails">
    <summary class="stats-summary"><span>📊 Статистика</span> <span>▼</span></summary>
    <div class="bento-grid">
      <div class="bento-hero">
        <div class="bento-hero-label">Всего позиций</div>
        <div class="bento-hero-value"><span id="stat-total-items">__TOTAL_ITEMS__</span></div>
      </div>
      <div class="bento-stat">
        <div class="bento-stat-label"><span class="bento-stat-dot" style="background:var(--accent)"></span>ТЭЧ</div>
        <div class="bento-stat-value"><span id="stat-tech">__TOTAL_TECH__</span></div>
      </div>
      <div class="bento-stat">
        <div class="bento-stat-label"><span class="bento-stat-dot" style="background:var(--success)"></span>Склад</div>
        <div class="bento-stat-value"><span id="stat-stock">__TOTAL_STOCK__</span></div>
      </div>
      <div class="bento-stat">
        <div class="bento-stat-label"><span class="bento-stat-dot" style="background:var(--text-primary)"></span>Всего единиц</div>
        <div class="bento-stat-value"><span id="stat-all">__TOTAL_ALL__</span></div>
      </div>
    </div>
  </details>

  <div class="tabs">
    __TABS_HTML__
    <a href="/uchet/akb" class="tab tab-akb">🔋 АКБ →</a>
  </div>

  <div class="filters">
    <input type="text" id="searchField" class="search" placeholder="Поиск…">
    <button type="button" class="btn btn-ghost" onclick="toggleViewMode()" id="viewToggleBtn">👁 Просмотр</button>
    <button type="button" class="btn btn-ghost" onclick="toggleArchived()" id="archToggleBtn">📦 Архив</button>
    <a href="/api/export/warehouse" class="btn btn-ghost">📥 Excel</a>
  </div>

  <div class="table-wrap">
    <table>
      <thead><tr>
        <th style="width:40px"></th>
        <th style="width:30%">Наименование</th>
        <th style="width:15%">Доп.</th>
        <th style="width:20%">Примечание</th>
        <th style="text-align:right">ТЭЧ</th>
        <th style="text-align:right">Склад</th>
        <th style="text-align:right">Всего</th>
        <th style="width:70px"></th>
      </tr></thead>
      <tbody id="whBody">
        <tr class="skeleton-row"><td colspan="8" style="padding:12px"><div style="background:var(--surface-1);height:16px;border-radius:4px;width:100%"></div></td></tr>
        <tr class="skeleton-row"><td colspan="8" style="padding:12px"><div style="background:var(--surface-1);height:16px;border-radius:4px;width:100%"></div></td></tr>
        <tr class="skeleton-row"><td colspan="8" style="padding:12px"><div style="background:var(--surface-1);height:16px;border-radius:4px;width:100%"></div></td></tr>
        __ROWS_HTML__
      </tbody>
    </table>
    <div id="noDataDesktop" class="empty" style="display:none">Позиций нет</div>
  </div>

  <div class="wh-cards" id="whCards">
    <div class="wh-card skeleton-row" style="padding:14px"><div style="background:var(--surface-1);height:60px;border-radius:4px;width:100%"></div></div>
    <div class="wh-card skeleton-row" style="padding:14px"><div style="background:var(--surface-1);height:60px;border-radius:4px;width:100%"></div></div>
    __CARDS_HTML__
  </div>
</div>

<button class="fab add-btn" onclick="openAddModal()" title="Добавить позицию">+</button>

<div id="addModal" class="modal-overlay" onclick="if(event.target===this)closeAddModal()">
  <div class="modal">
    <h3>Новая позиция на лист «__ACTIVE_LABEL__»</h3>
    <div class="modal-field"><label>Наименование *</label><input type="text" id="newName" class="input" required maxlength="200"></div>
    <div class="modal-row-2">
      <div class="modal-field"><label>Доп. инфо</label><input type="text" id="newExtra" class="input" maxlength="80"></div>
      <div class="modal-field"><label>Примечание</label><input type="text" id="newNote" class="input" maxlength="200"></div>
    </div>
    <div class="modal-row-2">
      <div class="modal-field"><label>ТЭЧ</label><input type="number" inputmode="numeric" id="newTech" class="input" value="0" min="0"></div>
      <div class="modal-field"><label>Склад</label><input type="number" inputmode="numeric" id="newStock" class="input" value="0" min="0"></div>
    </div>
    <div class="modal-btns"><button class="btn btn-ghost" onclick="closeAddModal()">Отмена</button><button class="btn btn-primary" id="addSubmitBtn" onclick="submitAdd()">Добавить</button></div>
  </div>
</div>

<div id="confirmModal" class="modal-overlay" onclick="if(event.target===this)closeConfirm()">
  <div class="modal">
    <h3 id="confirmTitle">Удалить?</h3>
    <p id="confirmText" style="font-size:13px;color:var(--text-secondary);margin-bottom:20px;line-height:1.5;"></p>
    <div class="modal-btns"><button class="btn btn-ghost" onclick="closeConfirm()">Отмена</button><button class="btn btn-primary" id="confirmBtn" onclick="doConfirm()" style="background:var(--danger);color:white;">Удалить</button></div>
  </div>
</div>

<div id="imgModal" class="modal-overlay" onclick="if(event.target===this)this.classList.remove('show')">
  <img id="imgModalSrc" src="" alt="Фото" style="max-width:92vw;max-height:92vh;border-radius:12px;object-fit:contain;">
</div>

__DRAWER_HTML__

<script>
const ACTIVE_SHEET = "__ACTIVE_SHEET__";
const IS_ARCHIVED = __IS_ARCHIVED__;
const CAN_EDIT = __CAN_EDIT__;
const CAN_CREATE = __CAN_CREATE__;
const CAN_DELETE = __CAN_DELETE__;

async function toggleHistory(btn, id, isMobile = false) {
  const elId = isMobile ? 'history-m-' + id : 'history-' + id;
  const el = document.getElementById(elId);
  if (!el) return;
  const isShowing = el.style.display === 'block' || el.style.display === 'table-row';
  if (isShowing) { el.style.display = 'none'; btn.textContent = '▼'; return; }
  btn.textContent = '▲';
  el.style.display = isMobile ? 'block' : 'table-row';
  const content = isMobile ? el : el.querySelector('.history-content');
  if (content.dataset.loaded) return;
  content.innerHTML = 'Загрузка...';
  try {
    const r = await fetch(`/api/warehouse/${id}/history`);
    const data = await r.json();
    if (!data.length) { content.innerHTML = 'История изменений пуста'; return; }
    let html = '<div style="display:flex;flex-direction:column;gap:6px;padding:4px 0">';
    data.forEach(m => {
      let parts = [];
      if (m.tech_diff) parts.push(`ТЭЧ: <span style="font-family:var(--font-mono);color:${m.tech_diff > 0 ? 'var(--success)' : 'var(--danger)'}">${m.tech_diff > 0 ? '+' : ''}${m.tech_diff}</span>`);
      if (m.stock_diff) parts.push(`Склад: <span style="font-family:var(--font-mono);color:${m.stock_diff > 0 ? 'var(--success)' : 'var(--danger)'}">${m.stock_diff > 0 ? '+' : ''}${m.stock_diff}</span>`);
      let diffText = parts.join(' | ');
      html += `<div style="display:flex;justify-content:space-between;border-bottom:1px solid var(--border-color);padding-bottom:4px;margin-bottom:4px">
          <span>${m.created_at} · <b style="color:var(--text-primary)">${esc(m.user_name)}</b></span>
          <span>${diffText}</span>
      </div>`;
    });
    html += '</div>';
    content.innerHTML = html;
    content.dataset.loaded = '1';
  } catch(e) { content.innerHTML = 'Ошибка загрузки'; }
}

if (window.innerWidth <= 760) { const d = document.getElementById('statsDetails'); if (d) d.removeAttribute('open'); }
window.addEventListener('load', () => {
  setTimeout(() => { 
    document.querySelectorAll('.skeleton-row').forEach(el => el.remove()); 
    const hash = window.location.hash;
    if (hash) { 
      let targetEl = document.querySelector(hash); 
      if (window.innerWidth <= 760) { 
        const mEl = document.querySelector('#m-' + hash.substring(1)); 
        if (mEl) targetEl = mEl; 
      } 
      if (targetEl) { 
        targetEl.scrollIntoView({ behavior: 'smooth', block: 'center' }); 
        targetEl.classList.add('highlight-target'); 
        setTimeout(() => targetEl.classList.remove('highlight-target'), 2500); 
      } 
    }
  }, 300);
});

let saveTimeouts = {};
function debouncedSave(el) { const id = el.dataset.id; if (saveTimeouts[id]) clearTimeout(saveTimeouts[id]); saveTimeouts[id] = setTimeout(() => { saveField(el); }, 800); }

let isViewMode = localStorage.getItem('app_view_mode') === 'true';
function applyViewMode() {
  document.body.classList.toggle('view-mode', isViewMode);
  const btn = document.getElementById('viewToggleBtn');
  if (btn) btn.innerHTML = isViewMode ? '✏️ Редакт.' : '👁 Просмотр';
}
function toggleViewMode() { isViewMode = !isViewMode; localStorage.setItem('app_view_mode', isViewMode); applyViewMode(); }
function toggleArchived() { const url = new URL(window.location.href); if (IS_ARCHIVED) url.searchParams.delete('archived'); else url.searchParams.set('archived', '1'); window.location.href = url.toString(); }

async function undoDelete(id, btn) { btn.disabled = true; try { const r = await fetch(`/api/warehouse/${id}/restore`, {method: 'POST'}); if (r.ok) { btn.parentElement.remove(); location.reload(); } } catch(e) {} }

document.addEventListener('DOMContentLoaded', () => {
  applyViewMode();
  const archBtn = document.getElementById('archToggleBtn');
  if (IS_ARCHIVED && archBtn) { archBtn.innerHTML = '🔙 Назад'; archBtn.style.borderColor = 'var(--text-primary)'; }
});

let uploadItemId = null;
function triggerUpload(id) { uploadItemId = id; document.getElementById('globalFileUpload').click(); }
document.getElementById('globalFileUpload').addEventListener('change', async (e) => {
  const file = e.target.files[0]; if (!file || !uploadItemId) return;
  const formData = new FormData(); formData.append('file', file);
  try { const r = await fetch(`/api/warehouse/${uploadItemId}/image`, { method: 'POST', body: formData }); if (!r.ok) throw new Error(); toast('Фото загружено', 'success'); setTimeout(() => location.reload(), 500); } catch(err) { toast('Ошибка загрузки', 'error'); } finally { e.target.value = ''; }
});
function showImg(src) { document.getElementById('imgModalSrc').src = src; document.getElementById('imgModal').classList.add('show'); }

async function saveField(el) {
  if (el.dataset.saved === "true") return;
  const id = el.dataset.id, field = el.dataset.field, orig = el.dataset.orig;
  let val = el.value, isNumField = (field === 'tech_qty' || field === 'stock_qty');
  let origNum = 0, valNum = 0;
  
  if (isNumField) {
    valNum = parseInt(val, 10); origNum = parseInt(orig, 10) || 0;
    if (isNaN(valNum) || valNum < 0) { el.value = orig; return; }
    val = valNum; if (valNum === origNum) return;
  } else {
    val = (val || '').trim(); if (val === orig) return;
  }
  
  const payload = {}; payload[field] = val;
  el.disabled = true;
  try {
    const r = await fetch(`/api/warehouse/${id}`, { method: 'PATCH', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload) });
    if (!r.ok) throw new Error();
    el.dataset.orig = String(val); el.classList.add('saved'); setTimeout(() => el.classList.remove('saved'), 800);
    refreshUpdatedLine(el);
    
    if (isNumField) {
      const diff = valNum - origNum;
      if (diff !== 0) {
        const statId = field === 'tech_qty' ? 'stat-tech' : 'stat-stock';
        const statEl = document.getElementById(statId);
        if (statEl) { statEl.textContent = fmtNum((parseInt(statEl.textContent.replace(/\s/g, '')) || 0) + diff); }
        const statAllEl = document.getElementById('stat-all');
        if (statAllEl) { statAllEl.textContent = fmtNum((parseInt(statAllEl.textContent.replace(/\s/g, '')) || 0) + diff); }
        
        const row = el.closest('tr, .wh-card');
        if (row) {
            const totalCell = row.querySelector('.total-cell');
            if (totalCell) { const newTotal = (parseInt(totalCell.dataset.total) || 0) + diff; totalCell.dataset.total = newTotal; if(totalCell.tagName === 'TD') totalCell.textContent = fmtNum(newTotal); else totalCell.textContent = fmtNum(newTotal); }
        }
      }
    }
  } catch(e) {
    el.value = orig; toast('Ошибка сохранения', 'error');
  } finally { el.disabled = false; }
}
function refreshUpdatedLine(el) {
  const row = el.closest('tr, .wh-card'); if (!row) return;
  const now = new Date(); const pad = n => String(n).padStart(2, '0');
  const dt = `${pad(now.getDate())}.${pad(now.getMonth()+1)}.${now.getFullYear()} ${pad(now.getHours())}:${pad(now.getMinutes())}`;
  let updEl = row.querySelector('.upd-line');
  if (!updEl) { const anchor = row.querySelector('.name-input') || row.querySelector('div'); if (!anchor) return; updEl = document.createElement('div'); updEl.className = 'upd-line'; updEl.style.cssText = 'font-size:10px;color:var(--text-muted);margin-top:4px'; anchor.parentElement.appendChild(updEl); }
  updEl.textContent = `${dt} · вы`;
}

function openAddModal() { document.getElementById('addModal').classList.add('show'); setTimeout(() => document.getElementById('newName').focus(), 60); }
function closeAddModal() { document.getElementById('addModal').classList.remove('show'); }
async function submitAdd() {
  const name = (document.getElementById('newName').value || '').trim(), extra = (document.getElementById('newExtra').value || '').trim(), note = (document.getElementById('newNote').value || '').trim();
  const tech = parseInt(document.getElementById('newTech').value, 10), stock = parseInt(document.getElementById('newStock').value, 10);
  if (!name) { toast('Введите наименование', 'error'); return; }
  const btn = document.getElementById('addSubmitBtn'); btn.disabled = true; btn.textContent = '...';
  try {
    const r = await fetch('/api/warehouse', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({sheet: ACTIVE_SHEET, name, extra, note, tech_qty: tech, stock_qty: stock}) });
    if (!r.ok) { const err = await r.json().catch(() => ({})); toast(err.detail || 'Ошибка', 'error'); return; }
    toast('Добавлено', 'success'); setTimeout(() => location.reload(), 700);
  } catch(e) { toast('Ошибка сети', 'error'); } finally { btn.disabled = false; btn.textContent = 'Добавить'; }
}

let pendingConfirmAction = null;
function askConfirm(title, text, onYes) { pendingConfirmAction = onYes; document.getElementById('confirmTitle').textContent = title; document.getElementById('confirmText').textContent = text; document.getElementById('confirmModal').classList.add('show'); }
function closeConfirm() { document.getElementById('confirmModal').classList.remove('show'); pendingConfirmAction = null; }
async function doConfirm() { const a = pendingConfirmAction; closeConfirm(); if (a) await a(); }

function deleteItem(id) {
  document.querySelectorAll(`[data-id="${id}"]`).forEach(el => el.style.opacity = '0.3');
  fetch(`/api/warehouse/${id}`, {method: 'DELETE'}).then(r => { if(r.ok) { toast('В архиве', 'success', id); setTimeout(() => location.reload(), 3500); } }).catch(() => toast('Ошибка', 'error'));
}
function restoreItem(id) { fetch(`/api/warehouse/${id}/restore`, {method: 'POST'}).then(r => { if(r.ok) { toast('Восстановлено', 'success'); setTimeout(() => location.reload(), 500); } }).catch(() => toast('Ошибка', 'error')); }
document.addEventListener('keydown', e => { if (e.key === 'Escape') { if (document.getElementById('confirmModal').classList.contains('show')) closeConfirm(); if (document.getElementById('addModal').classList.contains('show')) closeAddModal(); if (document.getElementById('imgModal').classList.contains('show')) document.getElementById('imgModal').classList.remove('show'); } });

const searchEl = document.getElementById('searchField');
if (searchEl) {
  searchEl.addEventListener('input', () => {
    const q = searchEl.value.toLowerCase().trim(); let visible = 0;
    document.querySelectorAll('#whBody tr:not(.skeleton-row):not(.history-row), #whCards .wh-card:not(.skeleton-row)').forEach(row => {
      const hay = (row.dataset.row || '').toLowerCase(); const show = !q || hay.includes(q); row.style.display = show ? '' : 'none'; if (show) visible++;
    });
    document.getElementById('noDataDesktop').style.display = visible === 0 ? 'block' : 'none';
  });
}
</script>
</body></html>"""

def render_warehouse_page(items, active_sheet, is_archived, total_items, total_tech, total_stock, total_all, sheet_counts, can_edit, can_create, can_delete, status_html, drawer_html, theme_init, theme_js, drawer_css, drawer_js, sheet_labels) -> str:
    tabs_html = ""
    for key, short, full in WAREHOUSE_SHEETS:
        is_active = key == active_sheet
        count = sheet_counts.get(key, 0)
        active_cls = " active" if is_active else ""
        tabs_html += f'<a href="/uchet/warehouse?sheet={key}" class="tab{active_cls}">{short} <span class="tab-count">{count}</span></a>'

    rows_html = "".join(_render_row(it, can_edit, can_delete, is_archived) for it in items)
    cards_html = "".join(_render_card(it, can_edit, can_delete, is_archived) for it in items)
    active_label = sheet_labels.get(active_sheet, {}).get("short", active_sheet)

    return (
        WAREHOUSE_HTML
        .replace("__THEME_INIT__", theme_init).replace("__THEME_JS__", theme_js)
        .replace("__DRAWER_CSS__", drawer_css).replace("__DRAWER_HTML__", drawer_html).replace("__DRAWER_JS__", drawer_js)
        .replace("__STATUS_HTML__", status_html)
        .replace("__TOTAL_ITEMS__", str(total_items)).replace("__TOTAL_TECH__", _fmt_num(total_tech))
        .replace("__TOTAL_STOCK__", _fmt_num(total_stock)).replace("__TOTAL_ALL__", _fmt_num(total_all))
        .replace("__TABS_HTML__", tabs_html)
        .replace("__ROWS_HTML__", rows_html).replace("__CARDS_HTML__", cards_html)
        .replace("__ACTIVE_SHEET__", active_sheet).replace("__IS_ARCHIVED__", "true" if is_archived else "false")
        .replace("__ACTIVE_LABEL__", active_label).replace("__CAN_EDIT__", "true" if can_edit else "false")
        .replace("__CAN_CREATE__", "true" if can_create else "false").replace("__CAN_DELETE__", "true" if can_delete else "false")
    )
