// Безопасное экранирование HTML
function esc(s) { 
    return String(s ?? '').replace(/[&<>"']/g, m => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m])); 
}

// Красивое форматирование чисел (1000 -> 1 000)
function fmtNum(n){ 
    return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ' '); 
}

// Всплывающие уведомления (Toast)
function toast(msg, type='info', undoId=null) {
  const c = document.getElementById('toasts'); 
  if (!c) return;
  const t = document.createElement('div');
  t.className = 'toast ' + type;
  let undoBtn = ''; 
  if (undoId) undoBtn = `<button class="toast-btn" onclick="undoDelete(${undoId}, this)">Вернуть</button>`;
  t.innerHTML = `<span>${msg}</span>${undoBtn}<button class="toast-close" onclick="this.parentElement.remove()">✕</button><div class="toast-progress"></div>`;
  c.appendChild(t); 
  requestAnimationFrame(() => t.classList.add('show'));
  if (!undoId) setTimeout(() => { t.classList.remove('show'); setTimeout(() => t.remove(), 300); }, 3200);
}

// Переключение темы
function toggleTheme(){
  var html = document.documentElement;
  var cur = html.getAttribute('data-theme') || 'dark';
  var next = cur === 'dark' ? 'light' : 'dark';
  html.setAttribute('data-theme', next);
  try { localStorage.setItem('theme', next); } catch(e){}
  var lbl = document.getElementById('themeLabel');
  if (lbl) lbl.textContent = next === 'dark' ? 'Тёмная тема' : 'Светлая тема';
}

function initThemeLabel(){
  var t = document.documentElement.getAttribute('data-theme') || 'dark';
  var lbl = document.getElementById('themeLabel');
  if (lbl) lbl.textContent = t === 'dark' ? 'Тёмная тема' : 'Светлая тема';
}

// Боковое меню
function toggleDrawer(){
  const visible = document.body.classList.toggle('drawer-open');
  document.querySelectorAll('[aria-controls="drawer"]').forEach(button => {
    button.setAttribute('aria-expanded', String(visible));
  });
  if (visible) document.querySelector('.drawer-close')?.focus();
}

// ГЛОБАЛЬНЫЙ ПОИСК
let globalSearchTimer, searchTrigger;
let searchVersion = 0;
const searchHint = '<div class="search-hint">Введите хотя бы 2 символа для поиска</div>';

function openSearch() {
  const modal = document.getElementById('searchModal');
  if (!modal || modal.classList.contains('show')) return;
  searchTrigger = document.activeElement;
  if (document.body.classList.contains('drawer-open')) {
    toggleDrawer();
    searchTrigger = document.querySelector('.header .burger');
  }
  modal.classList.add('show');
  const input = document.getElementById('globalSearchInput');
  input.value = '';
  document.getElementById('searchResults').innerHTML = searchHint;
  input.focus();
}

function closeSearch() {
  const modal = document.getElementById('searchModal');
  if (!modal?.classList.contains('show')) return;
  clearTimeout(globalSearchTimer);
  searchVersion++;
  modal.classList.remove('show');
  searchTrigger?.focus();
}

async function performSearch(val, version) {
  const resultsDiv = document.getElementById('searchResults');
  if (val.length < 2) {
    resultsDiv.innerHTML = searchHint;
    return;
  }

  try {
    const r = await fetch(`/api/global_search?q=${encodeURIComponent(val)}`);
    if (!r.ok) throw new Error();
    const data = await r.json();
    if (version !== searchVersion) return;

    if (data.length === 0) {
      resultsDiv.innerHTML = `<div style="padding: 20px; text-align: center; color: var(--text-muted); font-size: 13px;">Ничего не найдено</div>`;
      return;
    }

    let html = '';
    data.forEach(item => {
      html += `
        <a href="${esc(item.link)}" class="search-result-item" onclick="closeSearch()">
          <div style="display:flex;align-items:center;gap:12px">
            <div style="font-size:18px">${item.icon}</div>
            <div>
              <div style="font-size:14px;font-weight:500;color:var(--text-primary)">${esc(item.title)}</div>
              <div style="font-size:11px;color:var(--text-muted)">${esc(item.type)}</div>
            </div>
          </div>
          <div style="color:var(--text-muted);font-size:12px">↵</div>
        </a>
      `;
    });
    resultsDiv.innerHTML = html;
  } catch(e) {
    if (version === searchVersion) {
      resultsDiv.innerHTML = '<div class="search-hint">Поиск временно недоступен. Попробуйте ещё раз.</div>';
    }
  }
}

// Глобальные обработчики
document.addEventListener('DOMContentLoaded', initThemeLabel);

document.addEventListener('keydown', e => {
  // Открытие поиска по Ctrl+K или Cmd+K
  if ((e.ctrlKey || e.metaKey) && e.code === 'KeyK' && document.querySelector('#drawer button[onclick="openSearch()"], .find-all') && !document.querySelector('.modal-overlay.show')) {
    e.preventDefault();
    openSearch();
  }
  // Закрытие меню и поиска по Escape
  if (e.key === 'Escape') {
    if (document.body.classList.contains('drawer-open')) toggleDrawer();
    closeSearch();
  }
  if (e.target.id !== 'globalSearchInput') return;
  const items = Array.from(document.querySelectorAll('#searchResults a'));
  if (!items.length) return;
  const index = items.findIndex(el => el.classList.contains('chosen'));
  if (e.key === 'Enter') {
    e.preventDefault();
    items[Math.max(index, 0)].click();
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
  const version = ++searchVersion;
  const value = e.target.value.trim();
  document.getElementById('searchResults').innerHTML = value.length < 2 ?
      searchHint : '<div class="search-hint">Идёт поиск…</div>';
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
  function sync() {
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
    try { localStorage.setItem('autoRail', automatic() ? '1' : '0'); } catch {}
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
