// Безопасное экранирование HTML
function esc(s) { 
    return String(s ?? '').replace(/[&<>"']/g, m => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m])); 
}

// Красивое форматирование чисел (1000 -> 1 000)
function fmtNum(n){ 
    return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ' '); 
}

// Всплывающие уведомления (Toast)
function toast(msg, type='info', undo=null) {
  let c=document.getElementById('toasts');
  if(!c){
    c=document.createElement('div');
    c.className=c.id='toasts';
    document.body.append(c);
  }
  const t=document.createElement('div'), label=document.createElement('span');
  type=['info','success','warning','error'].includes(type)?type:'info';
  t.className='toast '+type;
  t.setAttribute('role',type==='error'?'alert':'status');
  label.textContent=typeof msg==='string'&&msg.trim()?msg:'Не удалось выполнить действие. Проверьте соединение и повторите попытку.';
  const names={info:'Информация',success:'Успешно',warning:'Внимание',error:'Ошибка'};
  t.setAttribute('aria-label',names[type]);
  t.append(label);
  const temporary=typeof undo==='function';
  const button=(name,cls,click)=>{
    const b=document.createElement('button');
    b.type='button'; b.className=cls; b.textContent=name; b.onclick=click;
    t.append(b);
    return b;
  };
  if(undo)c.querySelector('.undo-filter')?.remove();
  if(temporary){
    t.classList.add('undo-filter');
    button('Вернуть','toast-btn',()=>{t.remove();undo();});
  }else if(undo)button('Вернуть','toast-btn',e=>undoDelete(undo,e.currentTarget));
  button('×','toast-close',()=>t.remove()).setAttribute('aria-label','Закрыть уведомление');
  c.append(t);
  requestAnimationFrame(()=>t.classList.add('show'));
  if(!undo||temporary){
    let timer;
    function schedule(){
      clearTimeout(timer);
      timer=setTimeout(()=>{if(!t.matches(':hover,:focus-within'))t.remove();},temporary||type==='error'||type==='warning'?8000:3800);
    }
    t.onmouseleave=t.onfocusout=schedule;
    schedule();
  }
}

// Переключение темы
const systemLight = matchMedia('(prefers-color-scheme: light)');
const themes = {dark:'Тёмная тема', light:'Светлая тема', auto:'Как в системе'};
let themeMode = document.documentElement.dataset.theme || 'dark';
try {
  const saved = localStorage.getItem('theme');
  if (Object.hasOwn(themes, saved)) themeMode = saved;
} catch {}
function initThemeLabel(){
  document.documentElement.dataset.theme = themeMode === 'auto' ?
    (systemLight.matches ? 'light' : 'dark') : themeMode;
  const label = document.getElementById('themeLabel');
  if (label) {
    label.textContent = themes[themeMode];
    label.parentElement.title = themes[themeMode] + ' · Сменить тему';
  }
}
function toggleTheme(){
  themeMode = {dark:'light', light:'auto', auto:'dark'}[themeMode];
  try { localStorage.setItem('theme', themeMode); } catch {}
  initThemeLabel();
}
systemLight.addEventListener('change', initThemeLabel);

// Боковое меню
function toggleDrawer(){
  const visible = document.body.classList.toggle('drawer-open');
  document.querySelectorAll('[aria-controls="drawer"]').forEach(button => {
    button.setAttribute('aria-expanded', String(visible));
  });
  if (visible) document.querySelector('.drawer-close')?.focus();
}

// ГЛОБАЛЬНЫЙ ПОИСК
let globalSearchTimer, searchTrigger, searchRequest, searchViewport;
let searchVersion = 0;
let searchScope = '';
const searchSections = {
  registry:'/registry', warehouse:'/uchet/warehouse', tech_warehouse:'/uchet/tech-warehouse',
  akb:'/uchet/akb', tasks:'/tasks', models:'/models'
};

function searchScopes() {
  const box = document.getElementById('searchScopes');
  box.replaceChildren();
  searchScope = '';
  box.add(new Option('Все разделы',''));
  const sections=[...document.querySelectorAll('#drawer a.drawer-link')];
  for(const [key,path] of Object.entries(searchSections)){
    const link=sections.find(a=>a.pathname===path);
    if(link)box.add(new Option(key==='tasks'?'Мои задачи':link.getAttribute('aria-label'),key));
  }
  box.hidden=box.options.length<=1;
  box.onchange=()=>{
    searchScope=box.value;
    const field=document.getElementById('globalSearchInput');
    field.focus({preventScroll:true});
    field.dispatchEvent(new Event('input',{bubbles:true}));
  };
  document.querySelector('#searchModal .search-all').hidden=true;
}

function searchHint(value) {
  return '<div class="ui-empty">'+(value?'Введите ещё один символ':'Введите хотя бы 2 символа')+'</div>';
}

function markMatch(node, value) {
  const fold=s=>s.toLowerCase().replaceAll('ё','е');
  const title=node.textContent, at=fold(title).indexOf(fold(value));
  if(at<0||!value)return;
  const mark=document.createElement('mark');
  mark.textContent=title.slice(at,at+value.length);
  node.replaceChildren(title.slice(0,at),mark,title.slice(at+value.length));
}

function openSearch() {
  const modal = document.getElementById('searchModal');
  if (!modal || modal.classList.contains('show')) return;
  searchTrigger = document.activeElement;
  if (document.body.classList.contains('drawer-open')) {
    toggleDrawer();
    searchTrigger = [...document.querySelectorAll('.bottom-nav button, .header .burger, .rail-edge')]
      .find(button => button.getClientRects().length);
  }
  modal.classList.add('show');
  const viewport = window.visualViewport;
  if (viewport) {
    // Клавиатура и масштаб могут менять высоту и начало видимой области независимо от 100dvh.
    searchViewport = new AbortController();
    const fit = () => {
      modal.style.setProperty('--search-height', viewport.height + 'px');
      modal.style.setProperty('--search-top', viewport.offsetTop + 'px');
    };
    for (const type of ['resize','scroll'])
      viewport.addEventListener(type, fit, {passive:true, signal:searchViewport.signal});
    fit();
  }
  const input = document.getElementById('globalSearchInput');
  input.value = '';
  searchScopes();
  document.getElementById('searchResults').innerHTML = searchHint('');
  modal.dispatchEvent(new Event('search-open'));
  input.focus({preventScroll:true});
}

function closeSearch() {
  const modal = document.getElementById('searchModal');
  if (!modal?.classList.contains('show')) return;
  clearTimeout(globalSearchTimer);
  searchVersion++;
  searchRequest?.abort();
  searchViewport?.abort();
  modal.classList.remove('show');
  searchTrigger?.focus({preventScroll:true});
}

async function performSearch(val, version) {
  const resultsDiv = document.getElementById('searchResults');
  if (val.length < 2) {
    resultsDiv.innerHTML = searchHint(val);
    return;
  }

  resultsDiv.innerHTML='<div class="search-hint" role="status">Ищем…</div>';
  try {
    searchRequest = new AbortController();
    const r = await fetch('/api/global_search?'+new URLSearchParams({q:val,section:searchScope}), {signal:searchRequest.signal});
    if (!r.ok) throw new Error();
    const data = await r.json();
    if (version !== searchVersion) return;

    resultsDiv.replaceChildren();
    resultsDiv.scrollTop=0;
    if (!data.length) {
      const title = document.querySelector('#quickSections:not([hidden]) a')
        ? 'В записях совпадений нет' : 'Ничего не найдено';
      resultsDiv.innerHTML = '<div class="ui-empty"><strong>' + title + '</strong><button class="btn btn-ghost">Сбросить поиск</button></div>';
      resultsDiv.querySelector('button').onclick=()=>{
        const input=document.getElementById('globalSearchInput');
        input.value='';searchScopes();input.focus();
        input.dispatchEvent(new Event('input',{bubbles:true}));
      };
      return;
    }
    let previous;
    for(const item of data) {
      if(previous!==item.section) {
        const heading=document.createElement('h3');
        heading.className='result-heading';
        const icon=document.querySelector('#drawer a[href^="'+searchSections[item.section]+'"] svg');
        if(icon)heading.append(icon.cloneNode(true));
        heading.append(item.label);
        resultsDiv.append(heading);
        previous=item.section;
      }
      const a=document.createElement('a');
      a.className='search-result-item';
      a.href=item.link;
      a.innerHTML='<div><strong></strong><small></small></div><span aria-hidden="true">›</span>';
      a.querySelector('strong').textContent=item.title;
      a.querySelector('small').textContent=item.meta;
      markMatch(a.querySelector('strong'),val);
      resultsDiv.append(a);
    }
    const full=document.querySelector('#searchModal .search-all');
    full.href='/search?'+new URLSearchParams({q:val,section:searchScope});
    full.hidden=false;
  } catch(e) {
    if (version !== searchVersion) return;
    resultsDiv.innerHTML='<div class="ui-empty">Поиск временно недоступен<button class="btn btn-ghost">Повторить</button></div>';
    resultsDiv.querySelector('button').onclick=()=>performSearch(val,version);
  }
}

document.getElementById('searchModal')?.addEventListener('click',e=>{
  const link=e.target.closest('a');
  if(!link)return;
  closeSearch();
  if(link.href===location.href&&link.hash&&!e.ctrlKey&&!e.metaKey&&!e.shiftKey&&!e.altKey){
    e.preventDefault();
    window.dispatchEvent(new Event('hashchange'));
  }
});
if(document.body.classList.contains('search-page')){
  const q=document.querySelector('.search-input').value;
  document.querySelectorAll('.result-item strong').forEach(n=>markMatch(n,q));
}

// Глобальные обработчики
document.addEventListener('DOMContentLoaded', initThemeLabel);

document.addEventListener('keydown', e => {
  // Открытие поиска по Ctrl+K или Cmd+K
  if ((e.ctrlKey || e.metaKey) && e.code === 'KeyK' && document.querySelector('#drawer button[onclick="openSearch()"], .find-all') && !document.querySelector('.modal-overlay.show,dialog[open]')) {
    e.preventDefault();
    openSearch();
  }
  // Закрытие меню и поиска по Escape
  if (e.key === 'Escape') {
    if (document.body.classList.contains('drawer-open')) toggleDrawer();
    closeSearch();
  }
  if (e.key === 'Tab' && e.target.closest('#searchModal.show')) {
    const targets = [...document.querySelectorAll('#searchModal input, #searchModal button, #searchModal select, #searchModal a')].filter(n=>n.getClientRects().length);
    if (e.target === (e.shiftKey ? targets[0] : targets.at(-1))) {
      e.preventDefault();
      (e.shiftKey ? targets.at(-1) : targets[0]).focus();
    }
  }
  if (e.target.id !== 'globalSearchInput' || e.isComposing) return;
  const items = Array.from(document.querySelectorAll('#quickSections:not([hidden]) a, #searchResults a'));
  const index = items.findIndex(el => el.classList.contains('chosen'));
  if (e.key === 'Enter' && index < 0 && e.target.dataset.lookup?.length >= 2) {
    e.preventDefault();
    location.assign('/search?' + new URLSearchParams({q:e.target.dataset.lookup}));
    return;
  }
  if (!items.length) return;
  if (e.key === 'Enter') {
    e.preventDefault();
    const single = e.target.dataset.command && items.length === 1;
    const first = single ? items[0] : document.querySelector('#searchResults a');
    (items[index] || first)?.click();
  } else if (['ArrowDown', 'ArrowUp'].includes(e.key)) {
    e.preventDefault();
    const next = e.key === 'ArrowDown' ? (index + 1) % items.length :
        (index <= 0 ? items.length - 1 : index - 1);
    items[index]?.classList.remove('chosen');
    items[next].classList.add('chosen');
    items[next].scrollIntoView({block: 'nearest'});
  }
});

document.addEventListener('input', e => {
  if (e.target.id !== 'globalSearchInput') return;
  clearTimeout(globalSearchTimer);
  searchRequest?.abort();
  const version = ++searchVersion;
  document.querySelector('#searchModal .search-all').hidden=true;
  const value = e.target.dataset.lookup || e.target.value.trim();
  if (e.target.dataset.command) {
    const message = document.createElement('div');
    message.className = 'ui-empty';
    message.textContent = document.querySelectorAll('#quickSections a').length > 1 ?
      'Выберите склад' : 'Нажмите Enter или выберите команду';
    document.getElementById('searchResults').replaceChildren(message);
    return;
  }
  document.getElementById('searchResults').innerHTML = value.length < 2 ?
      searchHint(value) : '<div class="search-hint">Идёт поиск…</div>';
  if (value.length >= 2) globalSearchTimer = setTimeout(() => performSearch(value, version), 250);
});

// Автоскрытие действует только на широких экранах.
function setupRail() {
  const panel = document.getElementById('drawer');
  const edge = document.querySelector('.rail-edge');
  const pin = panel?.querySelector('.rail-pin');
  if (!pin || !edge) return;
  const root = document.documentElement;
  const desktop = matchMedia('(min-width:1100px)');
  const automatic = () => root.classList.contains('auto-rail');
  let timer;

  function reveal(open) {
    clearTimeout(timer);
    document.body.classList.toggle('rail-open', open);
    edge.setAttribute('aria-expanded', String(open));
  }
  const compact = panel.querySelector('.rail-compact');
  panel.querySelectorAll('.drawer-link, .logout').forEach(el => {
    el.title = el.getAttribute('aria-label') || el.textContent.trim();
    el.setAttribute('aria-label', el.title);
  });
  compact.onclick = () => {
    root.classList.remove('auto-rail');
    root.classList.toggle('compact-rail');
    sync();
  };
  function sync() {
    const mini = root.classList.contains('compact-rail');
    compact.title = mini ? 'Развернуть меню' : 'Компактное меню';
    compact.setAttribute('aria-label', compact.title);
    try {
      localStorage.setItem('compactRail', mini ? '1' : '0');
      localStorage.setItem('autoRail', automatic() ? '1' : '0');
    } catch {}
    reveal(false);
    const title = automatic() ? 'Закрепить меню' : 'Скрыть меню';
    pin.title = title;
    pin.setAttribute('aria-label', title);
    if (desktop.matches && document.body.classList.contains('drawer-open')) toggleDrawer();
  }
  function leave(e) {
    if (e.pointerType !== 'mouse') return;
    clearTimeout(timer);
    timer = setTimeout(() => {
      if (!panel.matches(':focus-within,:hover') && !edge.matches(':hover')) reveal(false);
    }, 250);
  }
  pin.onclick = () => {
    root.classList.toggle('auto-rail');
    root.classList.remove('compact-rail');
    sync();
    if (automatic()) edge.focus({preventScroll:true});
  };
  edge.onpointerenter = e => {
    clearTimeout(timer);
    if (e.pointerType === 'mouse') timer = setTimeout(() => reveal(true), 100);
  };
  edge.onclick = () => { reveal(true); pin.focus({preventScroll:true}); };
  panel.addEventListener('pointerenter', () => clearTimeout(timer));
  panel.addEventListener('pointerleave', leave);
  edge.addEventListener('pointerleave', leave);
  document.addEventListener('pointerdown', e => {
    if (!panel.contains(e.target) && !edge.contains(e.target)) reveal(false);
  });
  document.addEventListener('focusin', e => {
    if (!panel.contains(e.target) && e.target !== edge) reveal(false);
  });
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && document.body.classList.contains('rail-open')) {
      reveal(false);
      edge.focus({preventScroll:true});
    }
  });
  desktop.addEventListener('change', sync);
  sync();
}
document.addEventListener('DOMContentLoaded', setupRail);

// Ссылки открывают форму, но не отправляют её. Возврат не повторяет действие.
document.addEventListener('DOMContentLoaded', () => {
  const area = document.getElementById('drawer')?.dataset.area;
  const stock = ['warehouse', 'tech_warehouse'].includes(area);
  const hash = location.hash;
  if (area === 'registry' && hash.startsWith('#order?')) {
    const order = new URLSearchParams(hash.slice(7));
    history.replaceState(null, '', location.pathname + location.search);
    document.querySelector('button.fab')?.click();
    for (const id of ['itemTitle','itemQuantity','itemComment']) {
      const field = document.getElementById(id);
      field.value = (order.get(id) || '').slice(0,field.maxLength);
    }
  }
  if (hash === '#new' && (stock || ['tasks','registry'].includes(area))) {
    history.replaceState(null, '', location.pathname + location.search);
    document.querySelector('button.fab')?.click();
  }
  if (stock && /^#count-\d+$/.test(hash)) {
    history.replaceState(null, '', location.pathname + location.search);
    const resume = () => {
      if (hash === '#count-' + window.activeCountId) document.getElementById('openInventory')?.click();
    };
    if (window.openCount) resume();
    else document.getElementById('inventoryScript')?.addEventListener('load',resume,{once:true});
  }
  const status = document.getElementById('connection');
  if (!status || area !== 'dashboard') return;
  const drops = document.querySelectorAll('.overview .drop');
  document.addEventListener('click', event => {
    for (const drop of drops) if (!drop.contains(event.target)) drop.open = false;
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape') for (const drop of drops) if (drop.open) {
      drop.open = false;
      drop.querySelector('summary').focus();
    }
  });

  let checkId = 0;
  async function checkServer() {
    if (document.hidden) return;
    const id = ++checkId;
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 6000);
    let label = 'Нет связи с сервером';
    try {
      const result = await fetch('/api/dashboard/status', {cache:'no-store', signal:controller.signal});
      if (result.status === 401) label = 'Войдите снова';
      if (result.ok && (await result.json()).ok) label = 'Сервер доступен';
    } catch {} finally { clearTimeout(timeout); }
    if (id !== checkId) return;
    status.textContent = label;
    status.classList.toggle('offline', label !== 'Сервер доступен');
  }
  window.addEventListener('offline', checkServer);
  window.addEventListener('online', checkServer);
  document.addEventListener('visibilitychange', checkServer);
  setInterval(checkServer, 60000);
});

// DOM фильтров остаётся общим для телефона и компьютера.
document.addEventListener('DOMContentLoaded', () => {
  const menu = document.querySelector('.wrap > .header .burger');
  if (menu) {
    menu.setAttribute('aria-label', 'Открыть меню');
    menu.setAttribute('aria-controls', 'drawer');
    menu.setAttribute('aria-expanded', 'false');
  }
  const tools = document.querySelector('.akb-tools, .reg-tools');
  if (!tools) return;
  const filters = [...tools.querySelectorAll(':scope > select:not(#akbCategory)')];
  const button = tools.querySelector('.mobile-filters');
  button.setAttribute('aria-controls', filters.map(el => el.id).join(' '));
  const refresh = () => {
    const active = filters.filter(el => el.value);
    button.textContent = 'Фильтры' + (active.length ? ' · ' + active.length : '');
    button.setAttribute('aria-expanded', String(tools.classList.contains('expanded')));
  };
  button.onclick = () => {
    tools.classList.toggle('expanded');
    refresh();
  };
  tools.addEventListener('change', refresh);
  document.addEventListener('filters-restored',refresh);
  // Сброс и категории АКБ меняют значения программно.
  tools.closest('.wrap').addEventListener('click', refresh);
  window.addEventListener('pageshow', refresh);
  refresh();
});

// «Ещё» использует те же кнопки и обработчики. При повороте экрана возвращаем
// элементы на прежние места вместе с выбором столбца, правами и состоянием отмены.
document.addEventListener('DOMContentLoaded', () => {
  const host = document.querySelector('[data-actions]');
  if (!host) return;
  const panel = document.createElement('dialog');
  if (!panel.showModal) return;
  const phone = matchMedia('(max-width:760px)');
  const controls = [...host.closest('.wrap').querySelectorAll('[data-secondary], [data-action-context]')].map(control => {
    const place = document.createComment('action');
    control.before(place);
    return {control, place};
  });
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'btn btn-ghost mobile-more';
  button.setAttribute('aria-haspopup','dialog');
  button.setAttribute('aria-controls','sectionActions');
  button.setAttribute('aria-label','Ещё действия · ' + host.dataset.actions);
  button.textContent = 'Ещё ⋯';
  button.onclick = () => panel.showModal();
  panel.id = 'sectionActions';
  panel.setAttribute('aria-labelledby','actionsTitle');
  panel.innerHTML = '<header><h2 id="actionsTitle"></h2><button type="button" class="btn btn-ghost" aria-label="Закрыть" autofocus>✕</button></header>';
  panel.querySelector('h2').textContent = host.dataset.actions;
  panel.addEventListener('keydown', e => {
    if (e.key === 'Escape') e.stopPropagation();
  });
  panel.addEventListener('click', e => {
    if (e.target.closest('button')) panel.close();
    if (e.target === panel) {
      const box = panel.getBoundingClientRect();
      if (e.clientY < box.top || e.clientX < box.left || e.clientX > box.right) panel.close();
    }
  }, true);
  function arrange() {
    if (phone.matches) {
      host.append(button, panel);
      panel.append(...controls.map(item => item.control));
    } else {
      if (panel.open) panel.close();
      for (const {control, place} of controls) place.after(control);
      button.remove();
      panel.remove();
    }
  }
  phone.addEventListener('change', arrange);
  arrange();
});
