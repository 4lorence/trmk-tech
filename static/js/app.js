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
    document.body.classList.toggle('drawer-open');
}

// ГЛОБАЛЬНЫЙ ПОИСК
let searchTimeout = null;

function openSearch() {
  const modal = document.getElementById('searchModal');
  if (!modal) return;
  modal.classList.add('show');
  const input = document.getElementById('globalSearchInput');
  input.value = '';
  document.getElementById('searchResults').innerHTML = '';
  setTimeout(() => input.focus(), 50);
}

function closeSearch() {
  const modal = document.getElementById('searchModal');
  if (modal) modal.classList.remove('show');
}

async function performSearch(val) {
  const resultsDiv = document.getElementById('searchResults');
  if (val.length < 2) {
    resultsDiv.innerHTML = '';
    return;
  }

  try {
    const r = await fetch(`/api/global_search?q=${encodeURIComponent(val)}`);
    const data = await r.json();

    if (data.length === 0) {
      resultsDiv.innerHTML = `<div style="padding: 20px; text-align: center; color: var(--text-muted); font-size: 13px;">Ничего не найдено</div>`;
      return;
    }

    let html = '';
    data.forEach(item => {
      html += `
        <a href="${item.link}" class="search-result-item" onclick="closeSearch()">
          <div style="display:flex;align-items:center;gap:12px">
            <div style="font-size:18px">${item.icon}</div>
            <div>
              <div style="font-size:14px;font-weight:500;color:var(--text-primary)">${esc(item.title)}</div>
              <div style="font-size:11px;color:var(--text-muted)">${item.type}</div>
            </div>
          </div>
          <div style="color:var(--text-muted);font-size:12px">↵</div>
        </a>
      `;
    });
    resultsDiv.innerHTML = html;
  } catch(e) {}
}

// Глобальные обработчики
document.addEventListener('DOMContentLoaded', initThemeLabel);

document.addEventListener('keydown', e => {
  // Открытие поиска по Ctrl+K или Cmd+K
  if ((e.ctrlKey || e.metaKey) && e.key === 'k') {
    e.preventDefault();
    openSearch();
  }
  // Закрытие меню и поиска по Escape
  if (e.key === 'Escape') {
    if (document.body.classList.contains('drawer-open')) toggleDrawer();
    closeSearch();
  }
  // Переход по Enter в поиске
  if (e.key === 'Enter' && document.getElementById('searchModal')?.classList.contains('show')) {
    const firstResult = document.querySelector('.search-result-item');
    if (firstResult) {
      window.location.href = firstResult.getAttribute('href');
    }
  }
});

document.addEventListener('input', e => {
  if (e.target.id === 'globalSearchInput') {
    clearTimeout(searchTimeout);
    searchTimeout = setTimeout(() => performSearch(e.target.value.trim()), 300);
  }
});
