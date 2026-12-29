from templates.shared import ICONS

MAIN_HTML = r"""<!DOCTYPE html>
<html lang="ru"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<meta name="theme-color" content="#09090b"><title>Реестр закупок</title>
<script>__THEME_INIT__</script>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:var(--font-sans);color:var(--text-primary);background:var(--bg-base);padding:20px 14px 80px;}
.wrap{max-width:1180px;margin:0 auto;display:flex;flex-direction:column;gap:16px}
.header{display:flex;align-items:center;gap:12px;padding:12px 16px}
.logo{width:36px;height:36px;border-radius:var(--radius-sm);background:var(--surface-1);display:flex;align-items:center;justify-content:center;font-size:18px;}
h1{font-size:15px;font-weight:600;letter-spacing:-.02em;}
.status{font-size:13px;color:var(--text-secondary);margin-top:2px;display:flex;align-items:center;gap:6px}
.dot{width:6px;height:6px;border-radius:50%;}

.filters{padding:12px 16px;background:var(--surface-0);border:1px solid var(--border-color);border-radius:var(--radius-md);}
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
  .table-wrap{display:none;}
  .cards{display:flex;}
}
__DRAWER_CSS__
#editError:not(:empty){display:block;color:var(--danger);font-size:14px;line-height:1.45;margin:10px 0}
#editConflicts fieldset{margin:10px 0;min-width:0;padding:10px;border:1px solid var(--border-color);border-radius:var(--radius-sm)}
#editConflicts legend{font-size:13px;font-weight:600}
#editConflicts button{width:100%;height:auto;min-height:44px;white-space:normal;overflow-wrap:anywhere;justify-content:flex-start;text-align:left}
#editConflicts button+button{margin-top:6px}
</style>
<link rel="stylesheet" href="/static/registry.css">
</head>
<body class="registry" data-account="__REGISTRY_USER__">
__DRAWER_HTML__
<div class="toasts" id="toasts"></div>
<div class="wrap">
  <div class="header">
    <button class="burger" aria-label="Меню" onclick="toggleDrawer()">☰</button>
    <h1>Реестр закупок</h1>
    <div class="reg-actions" data-actions="Закупки">
      <button class="btn btn-primary" onclick="openAddModal()"><span class="wide-label">＋ Новая заявка</span><span class="phone-label">＋ Заявка</span></button>
      <button class="btn btn-ghost" data-secondary onclick="exportExcel()">""" + ICONS["download"] + r""" Excel</button>
      <button class="btn btn-ghost" id="summaryToggle" data-secondary aria-controls="summary" aria-expanded="true">Скрыть сводку</button>
    </div>
  </div>
  <div id="summary">
    <script>
      if (matchMedia('(max-width:760px)').matches) {
        let collapsed = true;
        try { collapsed = JSON.parse(localStorage.getItem('registry.view.' + document.body.dataset.account))?.collapsed ?? true; }
        catch {}
        document.getElementById('summary').hidden = collapsed;
      }
    </script>
    <span>Всего <b id="totalAll"></b></span>
    <span>В ожидании <b id="totalActive"></b></span>
    <span>Куплено <b id="totalBought"></b></span>
    <span>Архив <b id="totalArchive"></b></span>
  </div>
  <div class="reg-tools foldable">
    <div class="filter-tabs">
      <button class="filter-btn active" data-filter="all">Все</button>
      <button class="filter-btn" data-filter="active">В ожидании</button>
      <button class="filter-btn" data-filter="purchased">Куплено</button>
      <button class="filter-btn" data-filter="archived">Архив</button>
    </div>
    <input type="search" id="searchField" class="search" aria-label="Поиск по заявкам" placeholder="Поиск по заявкам…">
    <button type="button" class="btn btn-ghost mobile-filters" aria-expanded="false">Фильтры</button>
    <select id="personFilter" class="select" aria-label="Заказчик"><option value="">Все заказчики</option></select>
    <select id="priority" class="select" aria-label="Приоритет">
      <option value="">Все приоритеты</option><option>Критично</option><option>Срочно</option>
      <option value="Средняя">Средний</option><option value="Низкая">Низкий</option>
    </select>
    <button id="clearFilters" class="btn btn-ghost" hidden>Сбросить</button>
    <details id="viewOptions">
      <summary class="btn btn-ghost" aria-label="Вид таблицы" title="Вид таблицы"><span>Вид<span class="desk-wide-word"> таблицы</span> ▾</span></summary>
      <div>
        <label>Плотность
          <select id="density" class="select">
            <option value="small">Компактная</option><option value="regular">Обычная</option><option value="large">Свободная</option>
          </select>
        </label>
        <label><input type="checkbox" id="comments" checked> Комментарии</label>
        <label><input type="checkbox" id="authors" checked> Заказчики</label>
      </div>
    </details>
    <button id="focusTable" class="btn btn-ghost" aria-pressed="false" title="Развернуть таблицу" aria-label="Развернуть таблицу">
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6"/></svg>
    </button>
  </div>
  <div class="sync-message" role="status" id="registrySync">
    <span>Загружаем заявки…</span>
    <button class="btn btn-ghost btn-sm" hidden onclick="loadItems()">Повторить</button>
  </div>
  <div class="table-wrap">
    <table>
      <thead><tr>
        <th style="width:36px;text-align:center"><input id="choosePage" type="checkbox" aria-label="Выбрать страницу"></th>
        <th aria-sort="none"><button id="sortName">Наименование <span>↕</span></button></th><th>Кол-во</th><th>Приоритет</th>
        <th>Статус</th><th>Заказчик</th><th>Комментарий</th>
        __ADMIN_TH__
      </tr></thead>
      <tbody id="pcTableBody"></tbody>
    </table>
    <div id="noDataDesktop" class="empty" style="display:none">Заявок пока нет</div>
  </div>

  <div id="mobileCards" class="cards"></div>
  <div id="tgBar" style="display:none">
    <span>Выбрано: <b id="tgCount">0</b></span>
    <button class="btn btn-ghost" onclick="resetSelections()">Сброс</button>
    <button class="btn btn-primary" onclick="copyList()">Копировать</button>
  </div>
  <footer class="reg-footer">
    <span id="rangeInfo" aria-live="polite"></span>
    <label>На странице <select class="select" id="pageSize">
      <option>20</option><option>50</option><option>100</option><option value="0">Все</option>
    </select></label>
    <nav id="pages" aria-label="Страницы заявок"></nav>
  </footer>
</div>
<dialog id="requestInfo" aria-labelledby="requestTitle">
  <form method="dialog"><button class="btn btn-ghost" aria-label="Закрыть">✕</button></form>
  <h2 id="requestTitle"></h2>
  <div id="requestBody"></div>
</dialog>

<button class="fab" onclick="openAddModal()" title="Новая заявка" aria-label="Новая заявка">+</button>

<div id="addModal" class="modal-overlay editor-sheet" onclick="if(event.target===this)closeAddModal()">
  <div class="modal" role="dialog" aria-modal="true" aria-labelledby="addModalTitle">
    <div class="sheet-heading"><h3 id="addModalTitle">Новая заявка</h3><button type="button" class="sheet-x" aria-label="Закрыть">×</button></div>
    <form id="addForm">
      <div class="sheet-scroll">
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
      </div>
      <div class="modal-btns">
        <button type="button" class="btn btn-ghost" onclick="closeAddModal()">Отмена</button>
        <button type="submit" class="btn btn-primary" id="submitBtn">Отправить</button>
      </div>
    </form>
  </div>
</div>

<!-- Модалка редактирования -->
<div id="editModal" class="modal-overlay editor-sheet" onclick="if(event.target===this)closeEditModal()">
  <div class="modal" role="dialog" aria-modal="true" aria-labelledby="editModalTitle">
    <div class="sheet-heading"><h3 id="editModalTitle">Редактировать заявку</h3><button type="button" class="sheet-x" aria-label="Закрыть">×</button></div>
    <form id="editForm">
      <div class="sheet-scroll">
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
        <div id="editError" role="alert"></div>
        <div id="editConflicts"></div>
      </div>
      <div class="modal-btns">
        <button type="button" class="btn btn-ghost" onclick="closeEditModal()">Отмена</button>
        <button type="submit" class="btn btn-primary" id="editSubmitBtn">Сохранить</button>
      </div>
    </form>
  </div>
</div>



<script>
const CAN_DELETE_ITEMS = __CAN_DELETE_ITEMS__;
const CAN_EDIT_ITEMS = __CAN_EDIT_ITEMS__;
let itemsData = []; let chosenIds = new Set(); let activeFilter = 'all'; let isSubmitting = false;

__DRAWER_JS__
__THEME_JS__

async function undoDelete(id, btn) { btn.disabled = true; try { const r = await fetch(`/api/items/${id}/restore`, {method: 'POST'}); if (r.ok) { btn.parentElement.remove(); loadItems(); } else throw Error(); } catch(e) {btn.disabled=false;toast('Не удалось вернуть заявку','error');} }

function esc(s) { return String(s ?? '').replace(/[&<>"']/g, m => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m])); }
function badgeFor(u) {
  if (u === 'Критично') return '<span class="chip chip-crit"><span class="priority-icon" aria-hidden="true">🔥 </span>Критично</span>';
  if (u === 'Срочно')   return '<span class="chip chip-high"><span class="priority-icon" aria-hidden="true">⚡ </span>Срочно</span>';
  if (u === 'Средняя')  return '<span class="chip chip-med">Средний</span>';
  return '<span class="chip chip-low">Низкий</span>';
}
function statusOptions(id, current) {
  if (!CAN_EDIT_ITEMS) {
    const label = current === 'purchased' ? 'Куплено' : current === 'archived' ? 'Архив' : 'В ожидании';
    return '<span class="reg-readonly ' + esc(current) + '">' + label + '</span>';
  }
  return `<select class="select reg-status ${esc(current)}" ${statusPending.has(id)?'disabled':''} aria-label="Статус заявки №${id}" onchange="setStatus(${id}, this.value)">
    <option value="active" ${current==='active'?'selected':''}>В ожидании</option>
    <option value="purchased" ${current==='purchased'?'selected':''}>Куплено</option>
    <option value="archived" ${current==='archived'?'selected':''}>Архив</option>
  </select>`;
}
function renderPersonFilter() {
  const sel = document.getElementById('personFilter'); const current = sel.value; const counts = Object.create(null);
  itemsData.forEach(it => { counts[it.created_by || '—'] = (counts[it.created_by || '—'] || 0) + 1; });
  const names = Object.keys(counts).sort((a, b) => a.localeCompare(b, 'ru'));
  let html = `<option value="">Все заказчики</option>`;
  names.forEach(n => { html += `<option value="${esc(n)}">${esc(n)} (${counts[n]})</option>`; });
  sel.innerHTML = html; if (current && names.includes(current)) sel.value = current;
}
let registryTag = '', registryRequest = null, registryLoaded = false;
function registryNotice(error) {
  const box = document.getElementById('registrySync');
  box.hidden = !error;
  box.dataset.state = error ? 'error' : '';
  box.querySelector('button').hidden = !error;
  box.querySelector('span').textContent = error
    ? (registryLoaded ? 'Показаны последние загруженные заявки. Не удалось обновить список.' : 'Не удалось загрузить заявки.')
    : '';
}
async function loadItems(background = false) {
  if (background && (document.hidden || registryRequest)) return;
  registryRequest?.abort();
  const controller = new AbortController();
  registryRequest = controller;
  const timeout = setTimeout(() => controller.abort(), 15000);
  try {
    const headers = background && registryTag ? {'If-None-Match':registryTag} : {};
    const r = await fetch('/api/items', {cache:'no-store', headers, signal:controller.signal});
    if (controller !== registryRequest) return;
    if (r.status === 304) return registryNotice(false);
    if (!r.ok) throw new Error();
    const rows = await r.json();
    if (controller !== registryRequest) return;
    itemsData = rows;
    registryLoaded = true;
    registryTag = r.headers.get('ETag') || '';
    const ids = new Set(itemsData.map(i => i.id)); for (const id of [...chosenIds]) if (!ids.has(id)) chosenIds.delete(id);
    renderPersonFilter();
    if(previousRegistry){restoreRegistry(previousRegistry);previousRegistry=null;}
    renderAll(); syncTgBar();
    registryNotice(false);
  } catch(e) {
    if (controller === registryRequest) registryNotice(true);
  } finally {
    clearTimeout(timeout);
    if (controller === registryRequest) registryRequest = null;
  }
}

let customerRequest=0;
async function refreshCustomers(){
  const id=++customerRequest;
  const select=document.getElementById('userSelect');
  try{
    const response=await fetch('/api/items/customers?with_ids=true',{cache:'no-store'});
    if(!response.ok)throw Error();
    const choices=await response.json();
    if(id!==customerRequest)return;
    const selected=select.value;
    const selectedUid=select.selectedOptions[0]?.dataset.uid;
    const prompt=new Option(choices.length?'— Кто заказывает? —':'— Добавьте сотрудников в админке —','',true,true);
    prompt.disabled=true;
    select.replaceChildren(prompt,...choices.map(([name,uid])=>{
      const option=new Option(name,name);
      option.dataset.uid=uid;
      return option;
    }));
    if(choices.some(([name,uid])=>name===selected&&String(uid)===selectedUid))select.value=selected;
  }catch{toast('Не удалось обновить список заказчиков','error');}
}
function openAddModal() {
  document.getElementById('addModal').classList.add('show');
  refreshCustomers();
  workUI.track(document.getElementById('addForm'));
  setTimeout(()=>document.getElementById('userSelect').focus(),60);
}
async function closeAddModal(saved=false) {
  const form=document.getElementById('addForm');
  if(!saved&&!await workUI.discard(form))return;
  workUI.clean(form); if(!saved)form.reset();
  document.getElementById('addModal').classList.remove('show');
}

function openEditModal(id) {
  const it = itemsData.find(i => i.id === id); if (!it) return;
  document.getElementById('editId').value = it.id;
  populateEdit(it);
  workUI.track(document.getElementById('editForm'));
  document.getElementById('editModal').classList.add('show');
}
async function closeEditModal(saved=false) {
  const form=document.getElementById('editForm');
  if(!saved&&!await workUI.discard(form))return;
  workUI.clean(form);document.getElementById('editModal').classList.remove('show');
}

document.getElementById('addForm').addEventListener('submit', async (e) => {
  e.preventDefault(); if (isSubmitting) return;
  const author = document.getElementById('userSelect').value; const title = document.getElementById('itemTitle').value.trim(); const qty = document.getElementById('itemQuantity').value.trim();
  if (!author || !title || !qty) { toast('Заполните поля', 'error'); return; }
  const release=workUI.start(e.currentTarget,document.getElementById('submitBtn'),'Отправка…'); if(!release)return; isSubmitting=true;
  try {
    const r = await fetch('/api/items', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({
        title, quantity: qty, urgency: document.getElementById('itemUrgency').value,
        created_by: author, customer_uid:Number(document.getElementById('userSelect').selectedOptions[0].dataset.uid), comment: document.getElementById('itemComment').value.trim(), url: document.getElementById('itemUrl').value.trim()
      })
    });
    if (r.status===422) {
      toast('Проверьте заказчика и данные заявки','error');
      await refreshCustomers();
      return;
    }
    if (!r.ok) throw new Error();
    document.getElementById('itemTitle').value = ''; document.getElementById('itemQuantity').value = ''; document.getElementById('itemComment').value = ''; document.getElementById('itemUrl').value = '';
    toast('Заявка добавлена', 'success'); closeAddModal(true); await loadItems();
  } catch(err) { toast('Ошибка', 'error'); } finally { isSubmitting=false;release(); }
});

const editFields={
  title:['editTitle','Наименование'], quantity:['editQuantity','Количество'],
  urgency:['editUrgency','Приоритет'], comment:['editComment','Комментарий'], url:['editUrl','Ссылка']
};
let editOriginal={};
const editError=document.getElementById('editError');
const editConflicts=document.getElementById('editConflicts');
const saveEdit=document.getElementById('editSubmitBtn');

function populateEdit(it){
  editError.textContent='';
  editConflicts.replaceChildren();
  saveEdit.disabled=false;
  editOriginal={};
  for(const [name,[id]] of Object.entries(editFields)){
    const input=document.getElementById(id);
    input.disabled=false;
    const value=it[name]??'';
    if(name==='urgency'&&value&&![...input.options].some(o=>o.value===value)){
      input.add(new Option(value,value));
    }
    input.value=editOriginal[name]=value;
  }
}

function showConflicts(conflicts){
  editError.textContent='Другой сотрудник изменил заявку. Выберите, что сохранить.';
  saveEdit.disabled=true;
  for(const [name,current] of Object.entries(conflicts)){
    const [id,label]=editFields[name];
    const input=document.getElementById(id);
    const mine=input.value;
    input.disabled=true;
    const box=document.createElement('fieldset');
    const title=document.createElement('legend');
    title.textContent=label;
    box.append(title);
    for(const [text,value] of [['В заявке',current],['У меня',mine]]){
      const choice=document.createElement('button');
      choice.type='button';
      choice.className='btn btn-ghost';
      choice.textContent=text+' · '+(value||'Пусто');
      choice.onclick=()=>{
        // При повторной правке между выбором и сохранением сервер снова сравнит значения.
        editOriginal[name]=current;
        input.value=value;
        input.disabled=false;
        box.remove();
        if(!editConflicts.childElementCount){
          editError.textContent='';
          saveEdit.disabled=false;
          saveEdit.focus();
        }else editConflicts.querySelector('button').focus();
      };
      box.append(choice);
    }
    editConflicts.append(box);
  }
  editConflicts.querySelector('button').focus();
  editConflicts.firstElementChild.scrollIntoView({block:'center'});
}

document.getElementById('editForm').addEventListener('submit',async e=>{
  e.preventDefault();
  if(editConflicts.childElementCount)return;
  const form=e.currentTarget;
  const id=document.getElementById('editId').value;
  const payload={previous:{}};
  for(const [name,[field]] of Object.entries(editFields)){
    const raw=document.getElementById(field).value;
    if(raw===editOriginal[name])continue;
    payload[name]=raw.trim();
    payload.previous[name]=editOriginal[name];
  }
  editError.textContent='';
  if(!Object.keys(payload.previous).length){
    closeEditModal(true);
    await loadItems();
    return;
  }
  const release=workUI.start(form,saveEdit);
  if(!release)return;
  let response,result;
  try{
    response=await fetch('/api/items/'+id,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
    result=await response.json();
  }catch{
    editError.textContent='Не удалось подтвердить сохранение. Проверьте соединение и повторите.';
    return;
  }finally{release();}
  if(response.status===409&&result.conflicts){
    showConflicts(result.conflicts);
    return;
  }
  if(!response.ok){
    editError.textContent=typeof result.detail==='string'?result.detail:'Проверьте значения полей.';
    if(response.status===404){saveEdit.disabled=true;loadItems();}
    return;
  }
  toast('Сохранено','success');
  closeEditModal(true);
  await loadItems();
});

const statusPending=new Set();
function lockStatus(id,locked){document.querySelectorAll('[data-id="'+id+'"] .reg-status').forEach(s=>s.disabled=locked);}
async function setStatus(id, newStatus) {
  if(statusPending.has(id))return;
  const previous=itemsData.find(row=>row.id===id)?.status;
  if(!previous)return;
  statusPending.add(id);lockStatus(id,true);
  try {
    const r = await fetch(`/api/items/${id}/status`, {
      method:'PATCH', headers:{'Content-Type':'application/json'}, body:JSON.stringify({status:newStatus,previous})
    });
    if(r.status===409||r.status===404){
      const result=await r.json();
      renderAll();
      toast(result.detail,'warning');
      await loadItems();
      return;
    }
    if (!r.ok) throw new Error();
    // A GET started before the PATCH can contain the previous status.
    registryRequest?.abort();
    registryRequest = null;
    registryTag = '';
    const item = itemsData.find(i => i.id === id);
    if (item) item.status = newStatus;
    renderAll();
  } catch(e) {
    renderAll();
    toast('Не удалось сохранить статус', 'error');
    loadItems();
  } finally {statusPending.delete(id);lockStatus(id,false);}
}
async function deleteItem(id) {
  const item = itemsData.find(row => row.id === id);
  if (!item || !await workUI.ask('Удалить заявку «' + item.title + '»?','Удалить',true)) return;
  document.querySelectorAll(`[data-id="${id}"]`).forEach(el => el.style.opacity = '0.3');
  try { const r = await fetch(`/api/items/${id}`, {method: 'DELETE'}); if (!r.ok) { toast('Ошибка', 'error'); loadItems(); return; } toast('Удалено', 'success', id); loadItems(); } catch(e) { toast('Ошибка', 'error'); loadItems(); }
}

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
  if (priorityFilter.value) params.set("urgency", priorityFilter.value);
  const qs = params.toString();
  window.location.href = '/api/export/items' + (qs ? '?' + qs : '');
}

function renderAll() {
  if (!registryLoaded) return;
  const q = (document.getElementById('searchField').value || '').toLowerCase().trim(); const person = document.getElementById('personFilter').value;
  const filtered = itemsData.filter(it => {
    if (activeFilter !== 'all' && it.status !== activeFilter) return false;
    if (priorityFilter.value && it.urgency !== priorityFilter.value) return false;
    if (person && it.created_by !== person) return false;
    if (!q) return true;
    return (it.title || '').toLowerCase().includes(q) || (it.comment || '').toLowerCase().includes(q) || (it.created_by || '').toLowerCase().includes(q);
  });
  const tbody = document.getElementById('pcTableBody'); const mobile = document.getElementById('mobileCards');
  tbody.innerHTML = ''; mobile.innerHTML = '';
  document.getElementById('noDataDesktop').style.display = filtered.length === 0 ? 'block' : 'none';
  const visible = paginate(filtered);
  if (!filtered.length) {
    const message = itemsData.length ? 'По этим условиям заявок нет. Измените поиск или сбросьте фильтры.' : 'Заявок пока нет';
    document.getElementById('noDataDesktop').textContent = message;
    const empty = document.createElement('div');
    empty.className = 'empty';
    empty.textContent = message;
    mobile.appendChild(empty);
    return;
  }

  visible.forEach(it => {
    const isSel = chosenIds.has(it.id);
    const urlIcon = it.url ? ` <a href="${esc(it.url)}" target="_blank" rel="noopener noreferrer" onclick="event.stopPropagation()" class="link-icon" title="${esc(it.url)}" aria-label="Открыть ссылку">""" + ICONS["link"] + r"""</a>` : '';

    const tr = document.createElement('tr'); tr.dataset.id = it.id; tr.id = `item-${it.id}`;
    tr.innerHTML = `
      <td style="text-align:center"><input type="checkbox" aria-label="Выбрать заявку №${it.id}" ${isSel ? 'checked' : ''} onchange="toggleChoose(${it.id})"></td>
      <td><div style="font-weight:500;color:var(--text-primary)"><button class="request-name" onclick="showRequest(${it.id})">${esc(it.title)}</button>${urlIcon}</div></td>
      <td><span class="tabular" style="color:var(--text-primary)">${esc(it.quantity)}</span></td>
      <td>${badgeFor(it.urgency)}</td>
      <td>${statusOptions(it.id, it.status)}</td>
      <td><div style="font-size:13px;color:var(--text-secondary)">${esc(it.created_by)}</div><div style="font-size:12px;color:var(--text-muted)">${esc(it.created_at)}</div></td>
      <td><div style="font-size:13px;color:var(--text-secondary);overflow-wrap:anywhere">${it.comment ? esc(it.comment) : '—'}</div></td>
      ${(CAN_EDIT_ITEMS || CAN_DELETE_ITEMS) ? `<td style="text-align:right;white-space:nowrap">
        ${CAN_EDIT_ITEMS ? `<button class="btn btn-ghost" onclick="openEditModal(${it.id})" style="padding:4px 8px;color:var(--text-secondary);border-color:transparent" title="Редактировать">""" + ICONS["edit"] + r"""</button>` : ''}
        ${CAN_DELETE_ITEMS ? `<button class="btn btn-ghost" title="Удалить" onclick="deleteItem(${it.id})" style="padding:4px 8px;color:var(--danger);border-color:transparent">""" + ICONS["trash"] + r"""</button>` : ''}
      </td>` : ''}
    `; tbody.appendChild(tr);

    const card = document.createElement('div'); card.dataset.id = it.id; card.id = `m-item-${it.id}`; card.className = 'card';
    card.innerHTML = `
      <div class="req-head">
        <input type="checkbox" aria-label="Выбрать заявку №${it.id}" ${isSel ? 'checked' : ''} onchange="toggleChoose(${it.id})">
        <div><button class="request-name" onclick="showRequest(${it.id})">${esc(it.title)}</button>${urlIcon}</div>
        <strong class="req-qty">${esc(it.quantity)}</strong>
      </div>
      ${it.comment ? `<div class="req-comment">${esc(it.comment)}</div>` : ''}
      <div class="req-meta"><span>${esc(it.created_by)} · ${esc(it.created_at)}</span>${badgeFor(it.urgency)}</div>
      <div class="req-buttons">
          ${statusOptions(it.id, it.status)}
          <button type="button" class="btn btn-ghost req-more" aria-haspopup="dialog"
            aria-label="Подробности и действия по заявке №${it.id}" onclick="showRequest(${it.id})">•••</button>
      </div>
    `;
    card.addEventListener('click', event => {
      if (!event.target.closest('button,a,input,select,label,option') && !window.getSelection()?.toString())
        showRequest(it.id);
    });
    mobile.appendChild(card);
  });
}
</script>
<script src="/static/js/registry.js?v=52"></script>
</body></html>"""
