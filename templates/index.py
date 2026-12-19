MAIN_HTML = r"""<!DOCTYPE html>
<html lang="ru"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<meta name="theme-color" content="#09090b"><title>Реестр закупок</title>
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

.filters{padding:12px 16px;background:var(--surface-0);border:1px solid var(--border-color);border-radius:var(--radius-md);}
.filter-top{display:flex;gap:10px;margin-bottom:12px;}
.filter-tabs{display:flex;gap:4px;background:var(--surface-1);padding:4px;border-radius:var(--radius-sm);overflow-x:auto;}
.filter-btn{padding:6px 12px;border-radius:4px;font-size:12px;font-weight:500;border:none;background:transparent;color:var(--text-secondary);cursor:pointer;white-space:nowrap;transition:.15s;}
.filter-btn:hover{color:var(--text-primary);}
.filter-btn.active{background:var(--surface-2);color:var(--text-primary);}

.table-wrap{padding:0;overflow:hidden;background:var(--surface-0);border:1px solid var(--border-color);border-radius:var(--radius-md);}
table{width:100%;border-collapse:collapse;font-size:13px;}
thead{background:var(--surface-1);}
th{text-align:left;padding:10px 16px;font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:.04em;color:var(--text-secondary);border-bottom:1px solid var(--border-color);}
td{padding:12px 16px;border-bottom:1px solid var(--border-color);vertical-align:middle;}
tbody tr:hover td{background:var(--surface-1);}
tbody tr:last-child td{border-bottom:none;}

.cards{display:none;flex-direction:column;padding:0;background:var(--surface-0);border:1px solid var(--border-color);border-radius:var(--radius-md);overflow:hidden;}
.card{padding:14px 16px;border-bottom:1px solid var(--border-color);}
.card:last-child{border-bottom:none;}

.link-icon{color:var(--accent);text-decoration:none;font-size:12px;margin-left:4px;display:inline-block;}

@keyframes highlightTarget { 0% { background-color: rgba(99,102,241,0.15); } 100% { background-color: transparent; } }
.highlight-target { animation: highlightTarget 2s ease-out; }

.empty{padding:40px;text-align:center;color:var(--text-secondary);font-size:13px;}

@media(max-width:760px){
  body{padding:10px 10px calc(80px + env(safe-area-inset-bottom, 0px));}
  .wrap{gap:12px;}
  .header{padding:10px 12px;gap:8px;}
  h1{font-size:14px;}
  .filters{padding:10px 12px;}
  .filter-top{flex-direction:column;}
  .table-wrap{display:none;}
  .cards{display:flex;}
}
__DRAWER_CSS__
</style>
</head>
<body>
<div class="toasts" id="toasts"></div>
<div class="wrap">
  <div class="glass header">
    <button class="burger" onclick="toggleDrawer()">☰</button>
    <div class="logo">📋</div>
    <div>
      <h1>Реестр закупок</h1>
      <div class="status">__STATUS_HTML__</div>
    </div>
  </div>

  <div class="filters">
    <div class="filter-top">
      <input type="text" id="searchField" class="search" placeholder="Поиск…">
      <select id="personFilter" class="select" style="max-width:200px"><option value="">Все заказчики</option></select>
      <button type="button" class="btn btn-ghost" onclick="exportExcel()" style="white-space:nowrap">📥 Excel</button>
    </div>
    <div class="filter-tabs">
      <button class="filter-btn active" data-filter="all">Все</button>
      <button class="filter-btn" data-filter="active">В ожидании</button>
      <button class="filter-btn" data-filter="purchased">Куплено</button>
      <button class="filter-btn" data-filter="archived">Архив</button>
    </div>
  </div>

  <div class="table-wrap">
    <table>
      <thead><tr>
        <th style="width:36px;text-align:center">✓</th>
        <th>Наименование</th><th>Кол-во</th><th>Приоритет</th>
        <th>Статус</th><th>Заказчик</th><th>Комментарий</th>
        __ADMIN_TH__
      </tr></thead>
      <tbody id="pcTableBody"></tbody>
    </table>
    <div id="noDataDesktop" class="empty" style="display:none">Заявок пока нет</div>
  </div>

  <div id="mobileCards" class="cards"></div>
</div>

<button class="fab" onclick="openAddModal()" title="Новая заявка">+</button>

<div id="addModal" class="modal-overlay" onclick="if(event.target===this)closeAddModal()">
  <div class="modal">
    <h3>Новая заявка</h3>
    <form id="addForm">
      <div class="modal-field">
        <label>Кто заказывает? *</label>
        <select id="userSelect" class="select" required>__USER_OPTIONS__</select>
      </div>
      <div class="modal-field">
        <label>Наименование *</label>
        <input type="text" id="itemTitle" class="input" placeholder="Например, Кабель КВК" required maxlength="200">
      </div>
      <div class="modal-row-2">
        <div class="modal-field">
          <label>Количество *</label>
          <input type="text" id="itemQuantity" class="input" placeholder="50м" required maxlength="50">
        </div>
        <div class="modal-field">
          <label>Приоритет</label>
          <select id="itemUrgency" class="select">
            <option value="Низкая">Низкий</option><option value="Средняя" selected>Средний</option>
            <option value="Срочно">Срочно ⚡</option><option value="Критично">Критично 🔥</option>
          </select>
        </div>
      </div>
      <div class="modal-field">
        <label>Комментарий</label>
        <input type="text" id="itemComment" class="input" placeholder="Примечание" maxlength="300">
      </div>
      <div class="modal-field">
        <label>Ссылка на товар <span style="color:var(--text-muted);font-weight:400">(необязательно)</span></label>
        <input type="url" id="itemUrl" class="input" placeholder="https://..." maxlength="500">
      </div>
      <div class="modal-btns">
        <button type="button" class="btn btn-ghost" onclick="closeAddModal()">Отмена</button>
        <button type="submit" class="btn btn-primary" id="submitBtn">Отправить</button>
      </div>
    </form>
  </div>
</div>

<!-- Модалка редактирования -->
<div id="editModal" class="modal-overlay" onclick="if(event.target===this)closeEditModal()">
  <div class="modal">
    <h3>Редактировать заявку</h3>
    <form id="editForm">
      <input type="hidden" id="editId">
      <div class="modal-field">
        <label>Наименование *</label>
        <input type="text" id="editTitle" class="input" required maxlength="200">
      </div>
      <div class="modal-row-2">
        <div class="modal-field">
          <label>Количество *</label>
          <input type="text" id="editQuantity" class="input" required maxlength="50">
        </div>
        <div class="modal-field">
          <label>Приоритет</label>
          <select id="editUrgency" class="select">
            <option value="Низкая">Низкий</option><option value="Средняя">Средний</option>
            <option value="Срочно">Срочно ⚡</option><option value="Критично">Критично 🔥</option>
          </select>
        </div>
      </div>
      <div class="modal-field">
        <label>Комментарий</label>
        <input type="text" id="editComment" class="input" maxlength="300">
      </div>
      <div class="modal-field">
        <label>Ссылка на товар</label>
        <input type="url" id="editUrl" class="input" maxlength="500">
      </div>
      <div class="modal-btns">
        <button type="button" class="btn btn-ghost" onclick="closeEditModal()">Отмена</button>
        <button type="submit" class="btn btn-primary" id="editSubmitBtn">Сохранить</button>
      </div>
    </form>
  </div>
</div>

<div id="tgBar" class="toast" style="position:fixed;bottom:80px;left:50%;transform:translateX(-50%);display:none;z-index:100;border-color:var(--accent);">
  <div style="display:flex;flex-direction:column;gap:2px">
    <span style="font-size:12px;font-weight:600">Выбрано: <b id="tgCount">0</b></span>
  </div>
  <div style="display:flex;gap:8px">
    <button class="btn btn-ghost" onclick="resetSelections()" style="font-size:11px;padding:4px 8px">Сброс</button>
    <button class="btn btn-primary" onclick="copyList()" style="font-size:11px;padding:4px 8px">Копировать</button>
  </div>
</div>

__DRAWER_HTML__

<script>
const CAN_DELETE_ITEMS = __CAN_DELETE_ITEMS__;
const CAN_EDIT_ITEMS = __CAN_EDIT_ITEMS__;
let itemsData = []; let chosenIds = new Set(); let activeFilter = 'all'; let isSubmitting = false;

__DRAWER_JS__
__THEME_JS__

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

function toast(msg, type='info', undoId=null) {
  const c = document.getElementById('toasts'); const t = document.createElement('div');
  t.className = 'toast ' + type;
  let undoBtn = ''; if (undoId) undoBtn = `<button class="toast-btn" onclick="undoDelete(${undoId}, this)">Вернуть</button>`;
  t.innerHTML = `<span>${msg}</span>${undoBtn}<button class="toast-close" onclick="this.parentElement.remove()">✕</button><div class="toast-progress"></div>`;
  c.appendChild(t); requestAnimationFrame(() => t.classList.add('show'));
  if (!undoId) setTimeout(() => { t.classList.remove('show'); setTimeout(() => t.remove(), 300); }, 3200);
}
async function undoDelete(id, btn) { btn.disabled = true; try { const r = await fetch(`/api/items/${id}/restore`, {method: 'POST'}); if (r.ok) { btn.parentElement.remove(); loadItems(); } } catch(e) {} }

function esc(s) { return String(s ?? '').replace(/[&<>"']/g, m => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m])); }
function badgeFor(u) {
  if (u === 'Критично') return '<span class="chip chip-crit">🔥 Критично</span>';
  if (u === 'Срочно')   return '<span class="chip chip-high">⚡ Срочно</span>';
  if (u === 'Средняя')  return '<span class="chip chip-med">Средний</span>';
  return '<span class="chip chip-low">Низкий</span>';
}
function statusClass(s) { return s === 'purchased' ? 'opacity:.5' : s === 'archived' ? 'opacity:.3' : ''; }
function statusOptions(id, current) {
  if (!CAN_EDIT_ITEMS) return current === 'purchased' ? 'Куплено' : current === 'archived' ? 'Архив' : 'В ожидании';
  return `<select class="select" style="padding:4px 24px 4px 8px;font-size:12px;max-width:110px" onchange="setStatus(${id}, this.value)">
    <option value="active" ${current==='active'?'selected':''}>В ожидании</option>
    <option value="purchased" ${current==='purchased'?'selected':''}>Куплено</option>
    <option value="archived" ${current==='archived'?'selected':''}>Архив</option>
  </select>`;
}
function renderPersonFilter() {
  const sel = document.getElementById('personFilter'); const current = sel.value; const counts = {};
  itemsData.forEach(it => { counts[it.created_by || '—'] = (counts[it.created_by || '—'] || 0) + 1; });
  const names = Object.keys(counts).sort((a, b) => a.localeCompare(b, 'ru'));
  let html = `<option value="">Все заказчики (${itemsData.length})</option>`;
  names.forEach(n => { html += `<option value="${esc(n)}">${esc(n)} (${counts[n]})</option>`; });
  sel.innerHTML = html; if (current && names.includes(current)) sel.value = current;
}
async function loadItems() {
  try {
    const r = await fetch('/api/items', {cache: 'no-store'}); if (!r.ok) throw new Error(); itemsData = await r.json();
    const ids = new Set(itemsData.map(i => i.id)); for (const id of [...chosenIds]) if (!ids.has(id)) chosenIds.delete(id);
    renderPersonFilter(); renderAll(); syncTgBar();
  } catch(e) { toast('Ошибка загрузки', 'error'); }
}

function openAddModal() { document.getElementById('addModal').classList.add('show'); setTimeout(()=>document.getElementById('userSelect').focus(),60); }
function closeAddModal() { document.getElementById('addModal').classList.remove('show'); }

function openEditModal(id) {
  const it = itemsData.find(i => i.id === id); if (!it) return;
  document.getElementById('editId').value = it.id;
  document.getElementById('editTitle').value = it.title;
  document.getElementById('editQuantity').value = it.quantity;
  document.getElementById('editUrgency').value = it.urgency || 'Средняя';
  document.getElementById('editComment').value = it.comment || '';
  document.getElementById('editUrl').value = it.url || '';
  document.getElementById('editModal').classList.add('show');
}
function closeEditModal() { document.getElementById('editModal').classList.remove('show'); }

document.getElementById('addForm').addEventListener('submit', async (e) => {
  e.preventDefault(); if (isSubmitting) return;
  const author = document.getElementById('userSelect').value; const title = document.getElementById('itemTitle').value.trim(); const qty = document.getElementById('itemQuantity').value.trim();
  if (!author || !title || !qty) { toast('Заполните поля', 'error'); return; }
  isSubmitting = true; const btn = document.getElementById('submitBtn'); btn.disabled = true; btn.textContent = '...';
  try {
    const r = await fetch('/api/items', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({
        title, quantity: qty, urgency: document.getElementById('itemUrgency').value,
        created_by: author, comment: document.getElementById('itemComment').value.trim(), url: document.getElementById('itemUrl').value.trim()
      })
    });
    if (!r.ok) throw new Error();
    document.getElementById('itemTitle').value = ''; document.getElementById('itemQuantity').value = ''; document.getElementById('itemComment').value = ''; document.getElementById('itemUrl').value = '';
    toast('Заявка добавлена', 'success'); closeAddModal(); await loadItems();
  } catch(err) { toast('Ошибка', 'error'); } finally { isSubmitting = false; btn.disabled = false; btn.textContent = 'Отправить'; }
});

document.getElementById('editForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  const id = document.getElementById('editId').value;
  const payload = {
    title: document.getElementById('editTitle').value.trim(),
    quantity: document.getElementById('editQuantity').value.trim(),
    urgency: document.getElementById('editUrgency').value,
    comment: document.getElementById('editComment').value.trim(),
    url: document.getElementById('editUrl').value.trim()
  };
  const btn = document.getElementById('editSubmitBtn'); btn.disabled = true; btn.textContent = '...';
  try {
    const r = await fetch(`/api/items/${id}`, { method: 'PATCH', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload) });
    if (!r.ok) throw new Error();
    toast('Сохранено', 'success'); closeEditModal(); await loadItems();
  } catch(err) { toast('Ошибка', 'error'); } finally { btn.disabled = false; btn.textContent = 'Сохранить'; }
});

async function setStatus(id, newStatus) {
  try { const r = await fetch(`/api/items/${id}/status`, {method: 'PATCH', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({status: newStatus})}); if (!r.ok) throw new Error(); const item = itemsData.find(i => i.id === id); if (item) item.status = newStatus; renderAll(); } catch(e) { toast('Ошибка', 'error'); loadItems(); }
}
async function deleteItem(id) {
  document.querySelectorAll(`[data-id="${id}"]`).forEach(el => el.style.opacity = '0.3');
  try { const r = await fetch(`/api/items/${id}`, {method: 'DELETE'}); if (!r.ok) { toast('Ошибка', 'error'); loadItems(); return; } toast('Удалено', 'success', id); loadItems(); } catch(e) { toast('Ошибка', 'error'); loadItems(); }
}

document.querySelectorAll('.filter-btn').forEach(b => { b.addEventListener('click', () => { activeFilter = b.dataset.filter; document.querySelectorAll('.filter-btn').forEach(x => x.classList.toggle('active', x === b)); renderAll(); }); });
document.getElementById('searchField').addEventListener('input', renderAll);
document.getElementById('personFilter').addEventListener('change', renderAll);

function toggleChoose(id) { if (chosenIds.has(id)) chosenIds.delete(id); else chosenIds.add(id); syncTgBar(); renderAll(); }
function resetSelections() { chosenIds.clear(); syncTgBar(); renderAll(); }
function syncTgBar() { document.getElementById('tgCount').innerText = chosenIds.size; document.getElementById('tgBar').style.display = chosenIds.size > 0 ? 'flex' : 'none'; }
async function copyList() {
  const sel = itemsData.filter(i => chosenIds.has(i.id)); if (!sel.length) return;
  let text = '📋 *СПИСОК НА ЗАКУПКУ:*\n\n';
  sel.forEach((it, i) => {
    const em = it.urgency === 'Критично' ? '🔥 ' : it.urgency === 'Срочно' ? '⚡ ' : '';
    text += `${i+1}. ${em}*${it.title}* — \`${it.quantity}\`\n   👤 ${it.created_by}\n`;
    if (it.comment) text += `   📝 ${it.comment}\n`;
    if (it.url) text += `   🔗 ${it.url}\n`;
    text += '\n';
  });
  text += '✅ _Сформировано из реестра_';
  try { await navigator.clipboard.writeText(text); toast('Скопировано', 'success'); } catch { toast('Ошибка', 'error'); }
}

function exportExcel() {
  const params = new URLSearchParams();
  if (activeFilter !== 'all') params.set('status', activeFilter);
  const q = document.getElementById('searchField').value.trim();
  if (q) params.set('q', q);
  const person = document.getElementById('personFilter').value;
  if (person) params.set('person', person);
  const qs = params.toString();
  window.location.href = '/api/export/items' + (qs ? '?' + qs : '');
}

function renderAll() {
  const q = (document.getElementById('searchField').value || '').toLowerCase().trim(); const person = document.getElementById('personFilter').value;
  const filtered = itemsData.filter(it => {
    if (activeFilter !== 'all' && it.status !== activeFilter) return false;
    if (person && it.created_by !== person) return false;
    if (!q) return true;
    return (it.title || '').toLowerCase().includes(q) || (it.comment || '').toLowerCase().includes(q) || (it.created_by || '').toLowerCase().includes(q);
  });
  const tbody = document.getElementById('pcTableBody'); const mobile = document.getElementById('mobileCards');
  tbody.innerHTML = ''; mobile.innerHTML = '';
  document.getElementById('noDataDesktop').style.display = filtered.length === 0 ? 'block' : 'none';
  if (filtered.length === 0) { mobile.innerHTML = `<div class="empty">Заявок нет</div>`; return; }
  
  filtered.forEach(it => {
    const isSel = chosenIds.has(it.id);
    const urlIcon = it.url ? ` <a href="${esc(it.url)}" target="_blank" rel="noopener noreferrer" onclick="event.stopPropagation()" class="link-icon" title="${esc(it.url)}">🔗</a>` : '';
    
    const tr = document.createElement('tr'); tr.dataset.id = it.id; tr.id = `item-${it.id}`; tr.style = statusClass(it.status);
    tr.innerHTML = `
      <td style="text-align:center"><input type="checkbox" ${isSel ? 'checked' : ''} onchange="toggleChoose(${it.id})"></td>
      <td><div style="font-weight:500;color:var(--text-primary)">${esc(it.title)}${urlIcon}</div></td>
      <td><span class="tabular" style="color:var(--text-primary)">${esc(it.quantity)}</span></td>
      <td>${badgeFor(it.urgency)}</td>
      <td>${statusOptions(it.id, it.status)}</td>
      <td><div style="font-size:12px;color:var(--text-secondary)">${esc(it.created_by)}</div><div style="font-size:10px;color:var(--text-muted)">${esc(it.created_at)}</div></td>
      <td><div style="font-size:12px;color:var(--text-secondary);max-width:200px;overflow-wrap:anywhere">${it.comment ? esc(it.comment) : '—'}</div></td>
      ${(CAN_EDIT_ITEMS || CAN_DELETE_ITEMS) ? `<td style="text-align:right;white-space:nowrap">
        ${CAN_EDIT_ITEMS ? `<button class="btn btn-ghost" onclick="openEditModal(${it.id})" style="padding:4px 8px;color:var(--text-secondary);border-color:transparent" title="Редактировать">✏️</button>` : ''}
        ${CAN_DELETE_ITEMS ? `<button class="btn btn-ghost" onclick="deleteItem(${it.id})" style="padding:4px 8px;color:var(--danger);border-color:transparent">✕</button>` : ''}
      </td>` : ''}
    `; tbody.appendChild(tr);
    
    const card = document.createElement('div'); card.dataset.id = it.id; card.id = `m-item-${it.id}`; card.className = 'card'; card.style = statusClass(it.status);
    card.innerHTML = `
      <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:10px">
        <div style="display:flex;gap:10px;align-items:flex-start">
          <input type="checkbox" ${isSel ? 'checked' : ''} onchange="toggleChoose(${it.id})" style="margin-top:2px">
          <div>
            <div style="font-size:14px;font-weight:600;color:var(--text-primary)">${esc(it.title)}${urlIcon}</div>
            <div style="display:flex;gap:6px;margin-top:6px;align-items:center"><span class="tabular" style="color:var(--text-primary)">${esc(it.quantity)}</span>${badgeFor(it.urgency)}</div>
          </div>
        </div>
      </div>
      ${it.comment ? `<div style="font-size:12px;color:var(--text-secondary);margin-top:8px;padding:8px;background:var(--surface-1);border-radius:4px">${esc(it.comment)}</div>` : ''}
      <div style="display:flex;justify-content:space-between;align-items:center;margin-top:12px;padding-top:12px;border-top:1px solid var(--border-color)">
        <div style="font-size:12px;color:var(--text-secondary)">${esc(it.created_by)} <span style="font-size:10px;color:var(--text-muted)">${esc(it.created_at)}</span></div>
        <div style="display:flex;gap:6px;align-items:center">
          ${statusOptions(it.id, it.status)}
          ${CAN_EDIT_ITEMS ? `<button class="btn btn-ghost" onclick="openEditModal(${it.id})" style="padding:4px;color:var(--text-secondary);border-color:transparent" title="Редактировать">✏️</button>` : ''}
          ${CAN_DELETE_ITEMS ? `<button class="btn btn-ghost" onclick="deleteItem(${it.id})" style="padding:4px;color:var(--danger);border-color:transparent">✕</button>` : ''}
        </div>
      </div>
    `; mobile.appendChild(card);
  });
}
loadItems();
setInterval(loadItems, 30000);
</script>
</body></html>"""
