'use strict';

const reg = id => document.getElementById(id);
const priorityFilter = reg('priority');
const viewOptions = reg('viewOptions');
const prefKey = 'registry.view.' + document.body.dataset.account;
const viewFields = ['density', 'comments', 'authors', 'pageSize'];
let currentPage = 1;
let pageRows = [];
let sortDirection = 0;
let pendingItem = location.hash.match(/^#item-(\d+)$/)?.[1];

function updateView() {
  document.body.dataset.density = reg('density').value;
  document.body.classList.toggle('no-comments', !reg('comments').checked);
  document.body.classList.toggle('no-authors', !reg('authors').checked);
  reg('summaryToggle').textContent = reg('summary').hidden ? 'Показать сводку' : 'Скрыть сводку';
  reg('summaryToggle').setAttribute('aria-expanded', String(!reg('summary').hidden));
}

function saveView() {
  updateView();
  const prefs = { collapsed: reg('summary').hidden };
  for (const id of viewFields) {
    const field = reg(id);
    prefs[id] = field.type === 'checkbox' ? field.checked : field.value;
  }
  try { localStorage.setItem(prefKey, JSON.stringify(prefs)); } catch {}
}

function restoreView() {
  try {
    const prefs = JSON.parse(localStorage.getItem(prefKey) || '{}');
    reg('summary').hidden = prefs.collapsed ?? matchMedia('(max-width:760px)').matches;
    for (const id of viewFields) {
      const field = reg(id);
      if (field.type === 'checkbox') field.checked = prefs[id] !== false;
      else if ([...field.options].some(o => o.value === prefs[id])) field.value = prefs[id];
    }
  } catch {}
  updateView();
}

function goToPage(page = 1) {
  currentPage = page;
  renderAll();
  document.querySelector('.table-wrap').scrollTop = 0;
}

function paginate(rows) {
  reg('totalAll').textContent = itemsData.length;
  reg('totalActive').textContent = itemsData.filter(i => i.status === 'active').length;
  reg('totalBought').textContent = itemsData.filter(i => i.status === 'purchased').length;
  reg('totalArchive').textContent = itemsData.filter(i => i.status === 'archived').length;
  reg('clearFilters').hidden = !(reg('searchField').value || reg('personFilter').value ||
    priorityFilter.value || activeFilter !== 'all');

  if (sortDirection) rows.sort((a,b) => sortDirection * a.title.localeCompare(b.title, 'ru', {numeric:true}));
  const size = Number(reg('pageSize').value) || rows.length || 1;
  const count = Math.max(1, Math.ceil(rows.length / size));
  if (pendingItem) {
    const index = rows.findIndex(i => String(i.id) === pendingItem);
    if (index >= 0) {
      currentPage = Math.floor(index / size) + 1;
      const target = (matchMedia('(max-width:760px)').matches ? 'm-' : '') + 'item-' + pendingItem;
      requestAnimationFrame(() => {
        reg(target)?.scrollIntoView({block:'center'});
        reg(target)?.classList.add('highlight-target');
      });
    }
    pendingItem = null;
  }
  currentPage = Math.min(currentPage, count);
  const start = (currentPage - 1) * size;
  pageRows = rows.slice(start, start + size);
  const selected = pageRows.filter(row => chosenIds.has(row.id)).length;
  reg('choosePage').checked = selected > 0 && selected === pageRows.length;
  reg('choosePage').indeterminate = selected > 0 && selected < pageRows.length;
  reg('choosePage').disabled = !pageRows.length;
  reg('rangeInfo').textContent = rows.length ?
    `Показано ${start + 1}–${start + pageRows.length} из ${rows.length}` : 'Ничего не найдено';
  const pages = reg('pages');
  pages.replaceChildren();
  function addButton(n, label, name) {
    const button = document.createElement('button');
    button.textContent = label;
    button.setAttribute('aria-label', name);
    if (n === currentPage) button.setAttribute('aria-current', 'page');
    button.disabled = n < 1 || n > count;
    button.onclick = () => {
      goToPage(n);
      if (matchMedia('(max-width:760px), (max-height:520px)').matches) {
        window.scrollTo(0, 0);
      } else pages.querySelector('[aria-current]')?.focus({preventScroll:true});
    };
    pages.append(button);
  }
  const first = Math.max(1, Math.min(count - 4, currentPage - 2));
  addButton(currentPage - 1, '‹', 'Назад');
  for (let n = first; n <= Math.min(count, first + 4); n++) addButton(n, n, 'Страница ' + n);
  addButton(currentPage + 1, '›', 'Далее');
  return pageRows;
}

function showRequest(id) {
  const item = itemsData.find(row => row.id === id);
  if (!item) return;
  const dialog = reg('requestInfo');
  reg('requestTitle').textContent = item.title;
  const status = {active:'В ожидании', purchased:'Куплено', archived:'Архив'};
  reg('requestBody').innerHTML = `
    <p>${esc(item.quantity)} · ${status[item.status]} · ${badgeFor(item.urgency)}</p>
    <p>Заказчик · ${esc(item.created_by)}<br>${esc(item.created_at)}</p>
    <p>${esc(item.comment || 'Без комментария')}</p>
    ${/^https?:\/\//i.test(item.url) ? `<a href="${esc(item.url)}" target="_blank" rel="noopener noreferrer">Открыть товар ↗</a>` : ''}
    ${CAN_EDIT_ITEMS ? '<button class="btn btn-primary">Редактировать</button>' : ''}`;
  if (CAN_EDIT_ITEMS) reg('requestBody').querySelector('button').onclick = () => {
    dialog.close();
    openEditModal(id);
  };
  dialog.showModal();
}

reg('choosePage').onchange = e => {
  for (const item of pageRows) {
    if (e.target.checked) chosenIds.add(item.id);
    else chosenIds.delete(item.id);
  }
  syncTgBar();
  renderAll();
};
reg('sortName').onclick = e => {
  sortDirection = sortDirection === 1 ? -1 : sortDirection + 1;
  e.currentTarget.parentElement.setAttribute('aria-sort', ['descending','none','ascending'][sortDirection + 1]);
  e.currentTarget.querySelector('span').textContent = ['↓','↕','↑'][sortDirection + 1];
  goToPage();
};
const tabs = document.querySelectorAll('.reg-tools .filter-btn');
tabs.forEach(tab => tab.onclick = () => {
  activeFilter = tab.dataset.filter;
  tabs.forEach(t => {
    t.classList.toggle('active', t === tab);
    t.setAttribute('aria-pressed', String(t === tab));
  });
  goToPage();
});
reg('clearFilters').onclick = () => {
  reg('searchField').value = reg('personFilter').value = priorityFilter.value = '';
  tabs[0].click();
};
reg('searchField').oninput = reg('personFilter').onchange = priorityFilter.onchange = () => goToPage();
reg('pageSize').onchange = () => { saveView(); goToPage(); };
reg('summaryToggle').onclick = () => {
  reg('summary').hidden = !reg('summary').hidden;
  saveView();
};
viewOptions.onchange = saveView;
document.addEventListener('click', e => {
  if (!viewOptions.contains(e.target)) viewOptions.open = false;
});
reg('focusTable').onclick = e => {
  const focused = document.body.classList.toggle('focus-mode');
  const button = e.currentTarget;
  button.setAttribute('aria-pressed', String(focused));
  button.title = focused ? 'Свернуть таблицу (Esc)' : 'Развернуть таблицу';
  button.setAttribute('aria-label', button.title);
};
document.addEventListener('keydown', e => {
  if (e.key !== 'Escape' || document.querySelector('dialog[open], .modal-overlay.show')) return;
  if (viewOptions.open) viewOptions.open = false;
  else if (document.body.classList.contains('focus-mode')) reg('focusTable').click();
});
window.addEventListener('hashchange', () => {
  pendingItem = location.hash.match(/^#item-(\d+)$/)?.[1];
  if (pendingItem) reg('clearFilters').click();
});
restoreView();
loadItems();
setInterval(loadItems, 30000);
