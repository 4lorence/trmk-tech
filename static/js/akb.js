function openAddBatModal() { workUI.track(document.getElementById('addBatForm')); document.getElementById('addBatModal').classList.add('show'); setTimeout(() => document.getElementById('newCapacity').focus(), 60); }
async function closeAddBatModal() { if(!addForm||!await workUI.discard(addForm))return;addForm.reset();document.getElementById('addBatModal').classList.remove('show'); }

const addForm = document.getElementById('addBatForm');
if (addForm) {
  addForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const capInput = document.getElementById('newCapacity'), qtyInput = document.getElementById('newQty');
    const capacity = capInput.valueAsNumber, quantity = qtyInput.valueAsNumber;
    if (!capacity || capacity <= 0) { toast('Укажите ёмкость', 'error'); return; }
    if (isNaN(quantity) || quantity < 0) { toast('Укажите количество', 'error'); return; }
    const payload = { capacity, chemistry: document.getElementById('newChem').value, category: document.getElementById('newCat').value, quantity, note: document.getElementById('newNote').value.trim() };
    const release=workUI.start(addForm,document.getElementById('addBatBtn'));if(!release)return;
    try {
      const r = await fetch('/api/batteries', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload) });
      if (!r.ok) { const err = await r.json().catch(() => ({})); toast(err.detail || 'Ошибка', 'error'); return; }
      const item = await r.json(); workUI.clean(addForm);release();location.hash = 'bat-' + item.id; location.reload();
    } catch(err) { toast('Ошибка сети', 'error'); } finally { release(); }
  });
}

const akb = id => document.getElementById(id);
const table = akb('akbTable');
const rows = [...table.tBodies[0].rows];
const category = akb('akbCategory');
const chem = akb('akbChem');
const stock = akb('akbStock');
const search = akb('searchField');
const number = n => Number(n).toLocaleString('ru-RU');
const fold = value => value.toLowerCase().replaceAll('ё', 'е');
let sortKey = 'capacity';
let direction = -1;


// В системном списке на телефоне показываем те же итоги, что на кнопках ПК.
const categoryLabels = [...category.options].map(option => option.textContent);
const phoneCategories = matchMedia('(max-width:760px)');
phoneCategories.addEventListener('change', totals);
function totals() {
  const sums = new Map([['', 0]]);
  for (const {dataset: d} of rows) {
    if (d.deleted) continue;
    sums.set('', sums.get('') + Number(d.quantity));
    sums.set(d.group, (sums.get(d.group) || 0) + Number(d.quantity));
  }
  for (const button of akb('akbStats').children) {
    button.querySelector('b').textContent = number(sums.get(button.value) || 0);
  }
  for (const [index, label] of categoryLabels.entries()) {
    const option = category.options[index];
    option.textContent = phoneCategories.matches
      ? label + ' · ' + number(sums.get(option.value) || 0) + ' шт.' : label;
  }
}

function filter(resetScroll = true) {
  const query = fold(search.value.trim());
  let count = 0, quantity = 0;
  for (const row of rows) {
    const d = row.dataset;
    const haystack = [d.capacity, d.chemistry, row.querySelector('.category').textContent, d.note].join(' ');
    row.hidden = !!d.deleted || (category.value && category.value !== d.group) ||
      (chem.value && chem.value !== d.chemistry) ||
      (stock.value && (stock.value === 'yes') !== (Number(d.quantity) > 0)) ||
      !fold(haystack).includes(query);
    if (!row.hidden) {
      count++;
      quantity += Number(d.quantity);
    }
  }
  for (const button of akb('akbStats').children) {
    button.setAttribute('aria-pressed', String(button.value === category.value));
  }
  workUI.filters(akbFields,akb('akbReset'),!!(query || category.value || chem.value || stock.value),akb('akbTotal'));
  akb('noMatch').hidden = count > 0;
  akb('akbTotal').textContent = 'Показано позиций: ' + number(count) + ' · Количество: ' + number(quantity) + ' шт.';
  if (resetScroll) table.parentElement.scrollTop = 0;
}

for (const option of category.options) {
  const button = document.createElement('button');
  button.value = option.value;
  button.textContent = (option.value ? option.textContent : 'Всего') + ' ';
  button.append(document.createElement('b'));
  button.onclick = () => {
    category.value = category.value === option.value ? '' : option.value;
    filter();
  };
  akb('akbStats').append(button);
}
search.oninput = category.onchange = chem.onchange = stock.onchange = () => filter();
function clearFilters() {
  search.value = category.value = chem.value = stock.value = '';
  filter();
}
const akbFields=['searchField','akbCategory','akbChem','akbStock'];
const akbBox=table.parentElement;
akb('akbReset').onclick=()=>{
  const saved=workUI.values(akbFields),pos=workUI.position(akbBox);
  clearFilters();
  toast('Фильтры сброшены','info',()=>{
    workUI.apply(akbFields,saved);
    document.dispatchEvent(new Event("filters-restored"));
    filter();
    workUI.restore(pos,akbBox);
  });
};

const sortSelect = akb('akbSort');
const sortPreference = 'akb.sort.' + document.body.dataset.account;
const categoryOrder = new Map([...category.options].map((option, i) => [option.value, i]));

function sortRows(value) {
  direction = value.startsWith('-') ? -1 : 1;
  sortKey = value.replace(/^-/, '');
  sortSelect.value = value;
  for (const button of table.querySelectorAll('[data-sort]')) {
    const active = button.dataset.sort === sortKey;
    button.querySelector('span').textContent = !active ? '↕' : direction > 0 ? '↑' : '↓';
    button.parentElement.setAttribute('aria-sort', !active ? 'none' : direction > 0 ? 'ascending' : 'descending');
  }
  rows.sort((a,b) => {
    if (sortKey === 'group') {
      const first = categoryOrder.get(a.dataset.group) ?? categoryOrder.size;
      const second = categoryOrder.get(b.dataset.group) ?? categoryOrder.size;
      return direction * (first - second) || Number(b.dataset.capacity) - Number(a.dataset.capacity);
    }
    return direction * (Number(a.dataset[sortKey]) - Number(b.dataset[sortKey]));
  });
  table.tBodies[0].append(...rows);
  try { localStorage.setItem(sortPreference, value); } catch {}
  filter();
}

sortSelect.onchange = () => sortRows(sortSelect.value);
for (const button of table.querySelectorAll('[data-sort]')) {
  button.onclick = () => {
    const key = button.dataset.sort;
    const desc = key === sortKey ? direction > 0 : key !== 'group';
    sortRows((desc ? '-' : '') + key);
  };
}
let preferredSort;
try { preferredSort = localStorage.getItem(sortPreference); } catch {}
if (preferredSort && [...sortSelect.options].some(o => o.value === preferredSort)) sortRows(preferredSort);

async function saveField(input) {
  const row = input.closest('tr');
  const field = input.name;
  const old = row.dataset[field];
  const value = input.type === 'number' ? input.valueAsNumber : input.value.trim();
  if (!input.validity.valid || (input.type === 'number' && !Number.isSafeInteger(value))) {
    input.value = old;
    toast('Проверьте значение', 'error');
    return;
  }
  input.value = value;
  if (String(value) === old) return;
  input.dataset.saving = 'true';
  input.disabled = true;
  try {
    const result = await fetch('/api/batteries/' + row.dataset.id, {
      method:'PATCH', headers:{'Content-Type':'application/json'}, body:JSON.stringify({[field]:value,expected:old})
    });
    const data = await result.json();
    const conflict = result.status === 409 && Object.hasOwn(data,'current');
    if (!result.ok && !conflict) {
      input.value = old;
      toast(result.status===404 ? 'АКБ удалён. Обновите страницу.' :
        typeof data.detail==='string' ? esc(data.detail) : 'Не удалось сохранить изменение', 'error');
      return;
    }
    if (conflict) input.value = data.current;
    row.dataset[field] = input.value;
    if (sortKey === field) {
      // Не перемещаем строку под курсором во время редактирования.
      const button = table.querySelector("button[data-sort=" + field + "]");
      button.parentElement.setAttribute("aria-sort", "none");
      button.querySelector("span").textContent = "↕";
      sortKey = null;
      sortSelect.value = '';
    }
    if (data.updated_at) {
      const updated=row.querySelector('.updated');
      updated.textContent=data.updated_at+' · '+data.updated_by;
      updated.dataset.empty='0';
    }
    if (!matchMedia('(prefers-reduced-motion: reduce)').matches)
      row.animate([{backgroundColor:'var(--accent-glow)'},{backgroundColor:'transparent'}],450);
    totals();
    filter(false);
    if(conflict) toast(data.detail,'error');
    else toast('Сохранено', 'success');
  } catch {
    input.value = old;
    toast('Не удалось сохранить изменение', 'error');
  } finally {
    delete input.dataset.saving;
    input.disabled = false;
  }
}
table.onchange = e => saveField(e.target);
table.onkeydown = e => {
  if (e.target.tagName !== 'INPUT') return;
  if (e.key === 'Escape') e.target.value = e.target.closest('tr').dataset[e.target.name];
  if (e.key === 'Enter' || e.key === 'Escape') e.target.blur();
};
table.addEventListener('click', async e => {
  if(e.target.matches('.add-note')){
    e.target.closest('td').classList.add('writing');
    e.target.nextElementSibling.focus();
    return;
  }
  if (!e.target.closest('.row-del')) return;
  const row=e.target.closest('tr'),d=row.dataset;
  const name=[d.capacity+' мАч',d.chemistry,row.querySelector('.category').textContent,d.quantity+' шт.'].join(' · ');
  if(!await workUI.ask('Удалить АКБ? '+name,'Удалить',true))return;
  try {
    const res = await fetch('/api/batteries/' + row.dataset.id, {method:'DELETE'});
    if (!res.ok) throw Error();
    row.dataset.deleted = 'true';
    totals();
    filter(false);
    toast('АКБ удалён', 'success', row.dataset.id);
  } catch { toast('Ошибка удаления', 'error'); }
});
async function undoDelete(id, btn) {
  btn.disabled = true;
  try {
    const res = await fetch('/api/batteries/' + id + '/restore', {method:'POST'});
    if (res.status===409) {
      btn.closest('.toast').remove();
      toast('Такой АКБ уже создан. Обновите страницу.', 'error');
      return;
    }
    if (!res.ok) throw Error();
    delete akb('bat-' + id).dataset.deleted;
    totals();
    filter(false);
    btn.closest('.toast').remove();
  } catch { btn.disabled = false; toast('Ошибка восстановления', 'error'); }
}
const focusButton = akb('akbFocus');
focusButton.onclick = () => {
  const active = document.body.classList.toggle('akb-focus');
  focusButton.setAttribute('aria-pressed', String(active));
  focusButton.title = active ? 'Свернуть таблицу (Esc)' : 'Развернуть таблицу';
  focusButton.setAttribute('aria-label', focusButton.title);
};
document.addEventListener('keydown', e => {
  if (e.key !== 'Escape') return;
  if (akb('addBatModal').classList.contains('show')) closeAddBatModal();
  else if (document.body.classList.contains('akb-focus') && !e.target.matches('input,select')) focusButton.click();
});
function revealBattery() {
  if (!/^#bat-\d+$/.test(location.hash)) return;
  const target = akb(location.hash.slice(1));
  if (!target) return;
  clearFilters();
  target.scrollIntoView({block:'center'});
}
totals();
if(!location.hash){
  const saved=workUI.read();
  workUI.apply(akbFields,saved);
  workUI.restore(saved.pos,akbBox);
}
workUI.remember(()=>workUI.values(akbFields),akbBox,d=>({akbCategory:d.akbCategory,akbChem:d.akbChem,akbStock:d.akbStock}));
filter();
window.addEventListener('load', revealBattery);
window.addEventListener('hashchange', revealBattery);

table.addEventListener('focusout', e=>{
  if(e.target.name==='note')e.target.closest('td').classList.remove('writing');
});
