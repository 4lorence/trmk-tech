"""Шаблон страницы Документы."""
from config import WAREHOUSE_SHEETS
from utils import _esc

def build_docs_sidebar(active_section: str) -> str:
    def link(key, label, indent=0):
        cls = "sidebar-link active" if key == active_section else "sidebar-link"
        style = f"padding-left: {16 + indent * 16}px"
        return f'<a href="#{key}" class="{cls}" style="{style}" onclick="loadSection(\'{key}\'); return false;" data-key="{key}">{label}</a>'
    
    html = '<div class="sidebar-group">'
    html += '<div class="sidebar-title">Документы ВТО</div>'
    html += link("vto_8", "Книга форма № 8", 1)
    html += link("vto_10", "Книга форма № 10", 1)
    html += link("vto_18", "Книга форма № 18", 1)
    html += '<div class="sidebar-subtitle">Книга форма № 25</div>'
    html += link("vto_25_1", "Таблица № 1", 2)
    html += link("vto_25_2", "Таблица № 2", 2)
    html += '</div>'

    html += '<div class="sidebar-group">'
    html += '<div class="sidebar-title">Документы по гуманитарке</div>'
    html += link("hum_req_bps", "Требование-накладная по БпС", 1)
    html += link("hum_act_izg", "Акты изготовления", 1)
    html += link("hum_act_ust", "Акты установки", 1)
    html += '<div class="sidebar-subtitle">Акты списания по гуманитарке</div>'
    html += link("hum_act_spis_izg", "Акты списания изготовления", 2)
    html += link("hum_act_spis_ust", "Акты списания установки", 2)
    html += link("hum_act_spis_mat", "Акты списания матер", 2)
    html += '</div>'

    html += '<div class="sidebar-group">'
    html += '<div class="sidebar-title">Документы по 31.40</div>'
    html += link("3140_cheki", "Чеки", 1)
    html += link("3140_req_bps", "Требование-накладная по БпС", 1)
    html += link("3140_act_izg", "Акты изготовления", 1)
    html += link("3140_act_ust", "Акты установки", 1)
    html += '<div class="sidebar-subtitle">Акты списания по 31.40</div>'
    html += link("3140_act_spis_izg", "Акты изготовления", 2)
    html += link("3140_act_spis_ust", "Акты установки", 2)
    html += link("3140_act_spis_3140", "Акты списания по 31.40", 2)
    html += '</div>'

    html += '<div class="sidebar-group">'
    html += '<div class="sidebar-title">Требование-накладная</div>'
    html += link("req_bps", "Требование-накладная по БпС (Сканы)", 1)
    html += link("req_fpv", "Рота FPV (Таблица)", 1)
    html += link("req_ru", "Рота Р.У. (Таблица)", 1)
    html += link("req_log", "Рота логистики (Таблица)", 1)
    html += link("req_ext", "По внешней передаче (Таблица)", 1)
    html += '</div>'

    html += '<div class="sidebar-group">'
    html += link("avans", "Авансовый отчет", 0)
    html += link("prikazy", "Выписки из приказов", 0)
    html += '</div>'

    return html

def build_mobile_menu(active_section: str) -> str:
    def opt(key, label):
        sel = "selected" if key == active_section else ""
        return f'<option value="{key}" {sel}>{label}</option>'
    
    html = '<select class="select" id="mobileSectionSelect" onchange="loadSection(this.value)">'
    
    html += '<optgroup label="Документы ВТО">'
    html += opt("vto_8", "Книга форма № 8")
    html += opt("vto_10", "Книга форма № 10")
    html += opt("vto_18", "Книга форма № 18")
    html += opt("vto_25_1", "Книга № 25 (Таблица №1)")
    html += opt("vto_25_2", "Книга № 25 (Таблица №2)")
    html += '</optgroup>'

    html += '<optgroup label="Документы по гуманитарке">'
    html += opt("hum_req_bps", "Требование-накладная по БпС")
    html += opt("hum_act_izg", "Акты изготовления")
    html += opt("hum_act_ust", "Акты установки")
    html += opt("hum_act_spis_izg", "Акты списания изготовления")
    html += opt("hum_act_spis_ust", "Акты списания установки")
    html += opt("hum_act_spis_mat", "Акты списания матер")
    html += '</optgroup>'

    html += '<optgroup label="Документы по 31.40">'
    html += opt("3140_cheki", "Чеки")
    html += opt("3140_req_bps", "Требование-накладная по БпС")
    html += opt("3140_act_izg", "Акты изготовления")
    html += opt("3140_act_ust", "Акты установки")
    html += opt("3140_act_spis_izg", "Акты списания изготовления")
    html += opt("3140_act_spis_ust", "Акты списания установки")
    html += opt("3140_act_spis_3140", "Акты списания по 31.40")
    html += '</optgroup>'

    html += '<optgroup label="Требование-накладная">'
    html += opt("req_bps", "Требование-накладная (Сканы)")
    html += opt("req_fpv", "Рота FPV")
    html += opt("req_ru", "Рота Р.У.")
    html += opt("req_log", "Рота логистики")
    html += opt("req_ext", "По внешней передаче")
    html += '</optgroup>'

    html += '<optgroup label="Прочее">'
    html += opt("avans", "Авансовый отчет")
    html += opt("prikazy", "Выписки из приказов")
    html += '</optgroup>'
    
    html += '</select>'
    return html

DOCUMENTS_HTML = r"""<!DOCTYPE html>
<html lang="ru"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<meta name="theme-color" content="#09090b"><title>Документы</title>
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

.doc-layout { display: flex; gap: 16px; align-items: flex-start; }
.sidebar { width: 280px; flex-shrink: 0; background: var(--surface-0); border: 1px solid var(--border-color); border-radius: var(--radius-md); overflow-y: auto; max-height: calc(100vh - 140px); }
.content { flex: 1; min-width: 0; background: var(--surface-0); border: 1px solid var(--border-color); border-radius: var(--radius-md); padding: 20px; min-height: 400px; }

.sidebar-group { border-bottom: 1px solid var(--border-color); padding-bottom: 8px; margin-bottom: 8px; }
.sidebar-group:last-child { border-bottom: none; margin-bottom: 0; }
.sidebar-title { padding: 12px 16px 8px; font-size: 12px; font-weight: 700; color: var(--text-primary); text-transform: uppercase; letter-spacing: 0.04em; }
.sidebar-subtitle { padding: 8px 16px 4px 32px; font-size: 11px; font-weight: 600; color: var(--text-muted); }
.sidebar-link { display: block; padding: 8px 16px; font-size: 13px; color: var(--text-secondary); text-decoration: none; transition: 0.15s; }
.sidebar-link:hover { background: var(--surface-1); color: var(--text-primary); }
.sidebar-link.active { background: var(--surface-2); color: var(--text-primary); font-weight: 600; border-right: 3px solid var(--accent); }

.mobile-menu-wrapper { display: none; margin-bottom: 16px; }

.table-responsive { overflow-x: auto; }
.doc-table { width: 100%; border-collapse: collapse; font-size: 13px; margin-top: 12px; table-layout: fixed; }
.doc-table th, .doc-table td { border: 1px solid var(--border-focus); padding: 8px 12px; text-align: left; vertical-align: top; overflow: hidden; }
.doc-table th { background: var(--surface-1); font-weight: 600; font-size: 11px; text-transform: uppercase; color: var(--text-secondary); white-space: nowrap; position: relative; }
.doc-table tr:hover td { background: var(--surface-1); }
.cell-input { width: 100%; background: transparent; border: 1px solid transparent; color: var(--text-primary); padding: 4px; font-family: inherit; font-size: 13px; outline: none; }
.cell-input:focus { border-color: var(--text-secondary); background: var(--bg-base); border-radius: 4px; }

.resizer {
  position: absolute; right: 0; top: 0; bottom: 0; width: 5px;
  cursor: col-resize; user-select: none; z-index: 10;
}
.resizer:hover, .resizer.resizing { background: var(--accent); }

.files-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 16px; margin-top: 16px; }
.file-card { background: var(--surface-1); border: 1px solid var(--border-color); border-radius: var(--radius-sm); overflow: hidden; position: relative; display: flex; flex-direction: column; }
.file-preview { height: 120px; display: flex; align-items: center; justify-content: center; background: var(--surface-2); color: var(--text-muted); font-size: 32px; cursor: pointer;}
.file-preview img { width: 100%; height: 100%; object-fit: cover; }
.file-info { padding: 8px 12px; font-size: 11px; color: var(--text-secondary); }
.file-name { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; font-weight: 500; color: var(--text-primary); margin-bottom: 4px; }
.file-actions { display: flex; justify-content: space-between; border-top: 1px solid var(--border-color); padding: 6px 12px; background: var(--surface-0); }

.upload-zone { border: 2px dashed var(--border-color); border-radius: var(--radius-md); padding: 30px; text-align: center; color: var(--text-secondary); transition: 0.15s; margin-top: 16px; display: flex; flex-direction: column; align-items: center; gap: 12px; }
.upload-zone:hover { border-color: var(--accent); background: rgba(99,102,241,0.05); color: var(--accent); }
.upload-btns { display: flex; gap: 10px; flex-wrap: wrap; justify-content: center; }

.empty-state { text-align: center; color: var(--text-muted); padding: 40px; font-size: 13px; }

.schema-row { display: flex; gap: 8px; margin-bottom: 8px; align-items: center; }
.schema-row .col-name { flex: 2; }
.schema-row .col-width { flex: 1; max-width: 120px; }

@media(max-width: 900px) {
  .doc-layout { flex-direction: column; }
  .sidebar { display: none; }
  .mobile-menu-wrapper { display: block; }
  .content { width: 100%; padding: 16px; }
}
@media(max-width: 760px) {
  body{padding:10px 10px calc(80px + env(safe-area-inset-bottom, 0px));}
  .wrap{gap:12px;}
  .header{padding:10px 12px;gap:8px;}
  h1{font-size:14px;}
}
__DRAWER_CSS__
</style>
</head>
<body>
<div class="toasts" id="toasts"></div>
<div class="wrap">
  <div class="glass header">
    <button class="burger" onclick="toggleDrawer()">☰</button>
    <div class="logo">📁</div>
    <div>
      <h1>Документы</h1>
      <div class="status">__STATUS_HTML__</div>
    </div>
  </div>

  <div class="doc-layout">
    <div class="sidebar">
      __SIDEBAR__
    </div>
    <div class="content" style="display:flex; flex-direction:column;">
      <div class="mobile-menu-wrapper">
        __MOBILE_MENU__
      </div>
      
      <div id="mainContent" style="flex:1;">
        <div class="empty-state">Выберите раздел в меню...</div>
      </div>
    </div>
  </div>
</div>

<div id="schemaModal" class="modal-overlay" onclick="if(event.target===this)closeSchemaModal()">
  <div class="modal" style="max-width:600px">
    <h3>Настройка столбцов</h3>
    <div style="max-height: 60vh; overflow-y: auto; padding-right: 8px; margin-bottom: 16px;" id="schemaCols"></div>
    <button class="btn btn-ghost" style="width: 100%; margin-bottom: 20px;" onclick="addSchemaRow()">➕ Добавить столбец</button>
    <div class="modal-btns">
      <button class="btn btn-ghost" onclick="closeSchemaModal()">Отмена</button>
      <button class="btn btn-primary" onclick="saveSchema()">Сохранить</button>
    </div>
  </div>
</div>

__DRAWER_HTML__

<script>
const CAN_EDIT = __CAN_EDIT__;
const CAN_UPLOAD = __CAN_UPLOAD__;
const CAN_DELETE = __CAN_DELETE__;
let currentSection = '';
let schemas = {};

async function fetchSchemas() {
  try {
    const r = await fetch('/api/documents/schema');
    schemas = await r.json();
  } catch(e) {}
}

async function loadSection(key) {
  currentSection = key;
  
  history.replaceState(null, '', '#' + key);
  
  document.querySelectorAll('.sidebar-link').forEach(el => el.classList.toggle('active', el.dataset.key === key));
  const selectEl = document.getElementById('mobileSectionSelect');
  if (selectEl && selectEl.value !== key) selectEl.value = key;

  const content = document.getElementById('mainContent');
  
  // Показываем скелетон, пока грузится схема
  content.innerHTML = `
    <div class="skeleton skeleton-title" style="width: 300px; height: 24px; margin-bottom: 20px"></div>
    <div class="skeleton skeleton-row" style="height: 40px; margin-bottom: 8px"></div>
    <div class="skeleton skeleton-row" style="height: 40px; margin-bottom: 8px"></div>
    <div class="skeleton skeleton-row" style="height: 40px; margin-bottom: 8px"></div>
  `;
  
  if (!schemas[key]) await fetchSchemas();
  const schema = schemas[key];
  if (!schema) { content.innerHTML = 'Раздел не найден'; return; }

  if (schema.type === 'table') {
    renderTable(schema, content);
  } else {
    renderScans(schema, content);
  }
}

async function renderTable(schema, container) {
  const r = await fetch(`/api/documents/${currentSection}/rows`);
  const rows = await r.json();
  
  let html = `<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;flex-wrap:wrap;gap:8px">
    <h2 style="font-size:16px;font-weight:600">${esc(schema.title)}</h2>
    <div style="display:flex;gap:8px;flex-wrap:wrap">
      ${CAN_EDIT ? `<button class="btn btn-ghost" onclick="openSchemaModal()">⚙️ Настроить столбцы</button>` : ''}
      ${CAN_EDIT ? `<button class="btn btn-primary" onclick="addRow()">➕ Добавить строку</button>` : ''}
    </div>
  </div>`;
  
  html += `<div class="table-responsive"><table class="doc-table" id="mainTable"><thead><tr>`;
  schema.cols.forEach((col, idx) => { 
    html += `<th style="width:${col.width};min-width:${col.width}">
        ${esc(col.name)}
        <div class="resizer" onmousedown="initResize(event, ${idx})" ontouchstart="initResize(event, ${idx})"></div>
    </th>`; 
  });
  if (CAN_DELETE) html += `<th style="width:50px;min-width:50px"></th>`;
  html += `</tr></thead><tbody>`;
  
  if (rows.length === 0) {
    html += `<tr><td colspan="${schema.cols.length + (CAN_DELETE?1:0)}" class="empty-state">Нет записей</td></tr>`;
  } else {
    rows.forEach(row => {
      html += `<tr data-id="${row.id}">`;
      schema.cols.forEach(col => {
        const val = row.data[col.name] || '';
        if (CAN_EDIT) {
          html += `<td><input type="text" class="cell-input" value="${esc(val)}" onblur="saveCell(this, ${row.id}, '${esc(col.name)}')"></td>`;
        } else {
          html += `<td>${esc(val)}</td>`;
        }
      });
      if (CAN_DELETE) {
        html += `<td style="text-align:center"><button class="btn btn-ghost btn-sm" style="color:var(--danger)" onclick="deleteRow(${row.id})">✕</button></td>`;
      }
      html += `</tr>`;
    });
  }
  html += `</tbody></table></div>`;
  container.innerHTML = html;
}

// --- Логика изменения ширины столбцов ---
let resizingCol = null;
let startX = 0;
let startWidth = 0;

function initResize(e, idx) {
    e.preventDefault();
    const th = e.target.parentElement;
    resizingCol = { idx, th };
    startX = e.type.includes('mouse') ? e.clientX : e.touches[0].clientX;
    startWidth = parseInt(document.defaultView.getComputedStyle(th).width, 10);
    e.target.classList.add('resizing');
    
    document.addEventListener('mousemove', doResize);
    document.addEventListener('mouseup', stopResize);
    document.addEventListener('touchmove', doResize, {passive: false});
    document.addEventListener('touchend', stopResize);
}

function doResize(e) {
    if (!resizingCol) return;
    if (e.type.includes('touch')) e.preventDefault();
    const currentX = e.type.includes('mouse') ? e.clientX : e.touches[0].clientX;
    const newWidth = startWidth + (currentX - startX);
    if (newWidth > 50) {
        resizingCol.th.style.width = newWidth + 'px';
        resizingCol.th.style.minWidth = newWidth + 'px';
    }
}

async function stopResize(e) {
    if (!resizingCol) return;
    const finalWidth = resizingCol.th.style.width;
    const idx = resizingCol.idx;
    
    const resizer = resizingCol.th.querySelector('.resizer');
    if (resizer) resizer.classList.remove('resizing');
    
    resizingCol = null;
    document.removeEventListener('mousemove', doResize);
    document.removeEventListener('mouseup', stopResize);
    document.removeEventListener('touchmove', doResize);
    document.removeEventListener('touchend', stopResize);

    const schema = schemas[currentSection];
    schema.cols[idx].width = finalWidth;
    
    const payload = schema.cols.map(c => ({ originalName: c.name, name: c.name, width: c.width }));
    await fetch(`/api/documents/${currentSection}/schema`, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({schema: payload})
    });
}

// --- Работа со сканами ---
async function renderScans(schema, container) {
  const r = await fetch(`/api/documents/${currentSection}/files`);
  const files = await r.json();
  
  let html = `<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px">
    <h2 style="font-size:16px;font-weight:600">${esc(schema.title)}</h2>
  </div>`;

  if (CAN_UPLOAD) {
    html += `
    <div class="upload-zone">
      <div style="font-size:32px;">📄</div>
      <div>Загрузите сканы или сделайте фото</div>
      <div style="font-size:11px;opacity:0.7">(Фото документов будут автоматически выровнены)</div>
      <div class="upload-btns">
        <button class="btn btn-primary" onclick="document.getElementById('fileInput').click()">Выбрать файл</button>
        <button class="btn btn-ghost" onclick="document.getElementById('cameraInput').click()">📷 Сделать фото</button>
      </div>
    </div>
    <input type="file" id="fileInput" style="display:none" multiple onchange="uploadFiles(this)">
    <input type="file" id="cameraInput" style="display:none" accept="image/*" capture="environment" onchange="uploadFiles(this)">
    `;
  }

  if (files.length === 0) {
    html += `<div class="empty-state">Файлы еще не загружены</div>`;
  } else {
    html += `<div class="files-grid">`;
    files.forEach(f => {
      const isImg = f.filename.match(/\.(jpg|jpeg|png|webp|gif)$/i);
      const src = `/static/uploads/documents/${f.filename}`;
      html += `
      <div class="file-card">
        <div class="file-preview" onclick="window.open('${src}', '_blank')">
          ${isImg ? `<img src="${src}">` : `📄`}
        </div>
        <div class="file-info">
          <div class="file-name" title="${esc(f.original_name)}">${esc(f.original_name)}</div>
          <div>${esc(f.created_at)} · ${esc(f.uploaded_by)}</div>
        </div>
        <div class="file-actions">
          <a href="${src}" download="${esc(f.original_name)}" class="btn btn-ghost btn-sm">Скачать</a>
          <div style="display:flex;gap:4px;">
            ${CAN_UPLOAD ? `<button class="btn btn-ghost btn-sm" onclick="renameFile(${f.id}, '${esc(f.original_name).replace(/'/g, "\\'")}')" title="Переименовать">✏️</button>` : ''}
            ${CAN_DELETE ? `<button class="btn btn-ghost btn-sm" style="color:var(--danger)" onclick="deleteFile(${f.id})">✕</button>` : ''}
          </div>
        </div>
      </div>`;
    });
    html += `</div>`;
  }
  container.innerHTML = html;
}

// --- Настройка столбцов (модалка) ---
function openSchemaModal() {
  const schema = schemas[currentSection];
  const container = document.getElementById('schemaCols');
  container.innerHTML = '';
  
  schema.cols.forEach(c => {
    addSchemaRow(c.name, c.name, c.width);
  });
  
  document.getElementById('schemaModal').classList.add('show');
}

function closeSchemaModal() {
  document.getElementById('schemaModal').classList.remove('show');
}

function addSchemaRow(origName = '', name = '', width = '150px') {
  const container = document.getElementById('schemaCols');
  const div = document.createElement('div');
  div.className = 'schema-row';
  div.innerHTML = `
    <input type="hidden" class="orig-name" value="${esc(origName)}">
    <input type="text" class="input col-name" value="${esc(name)}" placeholder="Название столбца">
    <input type="text" class="input col-width" value="${esc(width)}" placeholder="Ширина (напр. 100px)">
    <button class="btn btn-ghost btn-sm" style="color:var(--danger);flex-shrink:0" onclick="this.parentElement.remove()">✕</button>
  `;
  container.appendChild(div);
}

async function saveSchema() {
  const rows = document.querySelectorAll('#schemaCols .schema-row');
  const newSchema = [];
  let isValid = true;
  
  rows.forEach(r => {
    const orig = r.querySelector('.orig-name').value;
    const name = r.querySelector('.col-name').value.trim();
    let width = r.querySelector('.col-width').value.trim();
    if (!name) { isValid = false; return; }
    if (!width.match(/^\d+(px|%)$/)) width = width + 'px';
    newSchema.push({ originalName: orig, name: name, width: width });
  });
  
  if (!isValid || newSchema.length === 0) { toast('Заполните названия столбцов', 'error'); return; }
  
  try {
    const r = await fetch(`/api/documents/${currentSection}/schema`, {
      method: 'POST', 
      headers: {'Content-Type': 'application/json'}, 
      body: JSON.stringify({schema: newSchema})
    });
    if (!r.ok) throw new Error();
    toast('Структура сохранена', 'success');
    closeSchemaModal();
    await fetchSchemas();
    loadSection(currentSection);
  } catch(e) { toast('Ошибка сохранения', 'error'); }
}

async function addRow() {
  try {
    const r = await fetch(`/api/documents/${currentSection}/rows`, {
      method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({data: {}})
    });
    if (!r.ok) throw new Error();
    loadSection(currentSection);
  } catch(e) { toast('Ошибка', 'error'); }
}

async function saveCell(input, rowId, colName) {
  const val = input.value.trim();
  const rowEl = input.closest('tr');
  const inputs = rowEl.querySelectorAll('input');
  const schema = schemas[currentSection];
  
  let data = {};
  inputs.forEach((inp, idx) => {
    data[schema.cols[idx].name] = inp.value.trim();
  });
  
  try {
    const r = await fetch(`/api/documents/rows/${rowId}`, {
      method: 'PATCH', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({data})
    });
    if (!r.ok) throw new Error();
    input.style.borderColor = 'var(--success)';
    setTimeout(() => input.style.borderColor = 'transparent', 800);
  } catch(e) { toast('Ошибка сохранения', 'error'); }
}

async function deleteRow(id) {
  if (!confirm('Удалить эту строку?')) return;
  try {
    const r = await fetch(`/api/documents/rows/${id}`, {method: 'DELETE'});
    if (!r.ok) throw new Error();
    loadSection(currentSection);
  } catch(e) { toast('Ошибка', 'error'); }
}

async function uploadFiles(input) {
  const files = input.files;
  if (!files.length) return;
  
  const zone = document.querySelector('.upload-zone');
  let originalText = '';
  if (zone) {
    originalText = zone.innerHTML;
    zone.innerHTML = '⏳ Обработка файлов... Пожалуйста, подождите.';
  }
  
  for (let i = 0; i < files.length; i++) {
    const formData = new FormData();
    formData.append('file', files[i]);
    try {
      const r = await fetch(`/api/documents/${currentSection}/upload`, {method: 'POST', body: formData});
      if (!r.ok) throw new Error();
    } catch(e) { toast(`Ошибка загрузки ${files[i].name}`, 'error'); }
  }
  toast('Файлы загружены', 'success');
  input.value = '';
  loadSection(currentSection);
}

async function renameFile(id, currentName) {
  const newName = prompt('Введите новое имя файла:', currentName);
  if (!newName || newName.trim() === currentName) return;
  
  try {
    const r = await fetch(`/api/documents/files/${id}/rename`, {
      method: 'PATCH',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({name: newName.trim()})
    });
    if (!r.ok) throw new Error();
    toast('Имя изменено', 'success');
    loadSection(currentSection);
  } catch(e) { toast('Ошибка переименования', 'error'); }
}

async function deleteFile(id) {
  if (!confirm('Удалить этот файл?')) return;
  try {
    const r = await fetch(`/api/documents/files/${id}`, {method: 'DELETE'});
    if (!r.ok) throw new Error();
    loadSection(currentSection);
  } catch(e) { toast('Ошибка', 'error'); }
}

document.addEventListener('dragover', e => e.preventDefault());
document.addEventListener('drop', e => {
  e.preventDefault();
  const zone = e.target.closest('.upload-zone');
  if (zone && e.dataTransfer.files.length) {
    const input = document.getElementById('fileInput');
    input.files = e.dataTransfer.files;
    uploadFiles(input);
  }
});

document.addEventListener('DOMContentLoaded', async () => {
  await fetchSchemas();
  const initialKey = window.location.hash ? window.location.hash.replace('#', '') : 'vto_8';
  loadSection(initialKey);
});
</script>
</body></html>"""
