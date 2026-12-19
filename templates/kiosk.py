"""Страница Киоск (/kiosk) для планшета на входе в склад ТЭЧ."""
from utils import _esc


def render_kiosk_page(users_list: list, theme_init: str, drawer_css: str) -> str:
    user_btns = "".join(
        f'<button type="button" class="user-chip" data-user="{_esc(u)}" onclick="selectUser(this)">👤 {_esc(u)}</button>'
        for u in users_list
    )
    if not user_btns:
        user_btns = '<div style="color:var(--text-muted);font-size:14px;">Нет пользователей. Добавьте бойцов в админ-панели.</div>'

    return f"""<!DOCTYPE html>
<html lang="ru"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no, viewport-fit=cover">
<meta name="theme-color" content="#09090b"><title>Киоск · Склад ТЭЧ</title>
<script>{theme_init}</script>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@500;600&display=swap" rel="stylesheet">
<style>
*{{box-sizing:border-box;margin:0;padding:0;-webkit-tap-highlight-color:transparent;}}
body{{font-family:var(--font-sans);color:var(--text-primary);background:var(--bg-base);padding:20px 18px 40px;}}
.wrap{{max-width:920px;margin:0 auto;display:flex;flex-direction:column;gap:18px;}}
.kiosk-head{{display:flex;align-items:center;justify-content:space-between;padding:16px 20px;border-radius:var(--radius-lg);background:var(--surface-0);border:1px solid var(--border-color);}}
.kiosk-title{{display:flex;align-items:center;gap:12px;}}
.kiosk-logo{{width:44px;height:44px;border-radius:12px;background:var(--accent);color:#fff;display:flex;align-items:center;justify-content:center;font-size:22px;}}
h1{{font-size:20px;font-weight:700;letter-spacing:-.02em;}}
.sub{{font-size:13px;color:var(--text-secondary);margin-top:2px;}}
.card{{background:var(--surface-0);border:1px solid var(--border-color);border-radius:var(--radius-lg);padding:20px;display:flex;flex-direction:column;gap:14px;}}
.step-label{{font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:.06em;color:var(--text-muted);}}
.search-big{{width:100%;padding:16px 18px;font-size:18px;border-radius:12px;border:1.5px solid var(--border-color);background:var(--bg-base);color:var(--text-primary);outline:none;font-family:inherit;}}
.search-big:focus{{border-color:var(--accent);box-shadow:0 0 0 4px var(--accent-glow);}}
.results-list{{display:flex;flex-direction:column;gap:8px;max-height:260px;overflow-y:auto;}}
.item-row{{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:14px 16px;border-radius:12px;background:var(--surface-1);border:1.5px solid transparent;cursor:pointer;text-align:left;width:100%;color:var(--text-primary);transition:.15s;}}
.item-row:hover{{background:var(--surface-2);}}
.item-row.selected{{border-color:var(--accent);background:rgba(99,102,241,0.12);}}
.item-name{{font-size:16px;font-weight:600;}}
.item-meta{{font-size:12px;color:var(--text-secondary);margin-top:2px;}}
.item-bal{{font-family:var(--font-mono);font-size:16px;font-weight:700;white-space:nowrap;padding:6px 10px;border-radius:8px;background:var(--surface-0);border:1px solid var(--border-color);}}
.selected-box{{display:none;align-items:center;justify-content:space-between;gap:12px;padding:14px 16px;border-radius:12px;background:rgba(99,102,241,0.12);border:1.5px solid var(--accent);}}
.selected-box.show{{display:flex;}}
.users-grid{{display:flex;flex-wrap:wrap;gap:10px;}}
.user-chip{{padding:13px 18px;border-radius:12px;border:1.5px solid var(--border-color);background:var(--surface-1);color:var(--text-primary);font-size:15px;font-weight:600;cursor:pointer;transition:.15s;font-family:inherit;}}
.user-chip:hover{{background:var(--surface-2);}}
.user-chip.active{{background:var(--accent);border-color:var(--accent);color:#fff;box-shadow:0 4px 14px -2px var(--accent-glow);}}
.qty-bar{{display:flex;align-items:center;gap:12px;flex-wrap:wrap;}}
.qty-btn{{width:56px;height:56px;border-radius:14px;border:1.5px solid var(--border-color);background:var(--surface-1);color:var(--text-primary);font-size:26px;font-weight:600;cursor:pointer;display:flex;align-items:center;justify-content:center;}}
.qty-btn:active{{transform:scale(0.95);background:var(--surface-2);}}
.qty-val{{width:100px;height:56px;text-align:center;font-size:24px;font-weight:700;font-family:var(--font-mono);border-radius:14px;border:1.5px solid var(--border-color);background:var(--bg-base);color:var(--text-primary);outline:none;}}
.quick-qty{{display:flex;gap:8px;margin-left:auto;flex-wrap:wrap;}}
.q-chip{{padding:10px 16px;border-radius:10px;border:1px solid var(--border-color);background:var(--surface-1);color:var(--text-secondary);font-size:15px;font-weight:600;font-family:var(--font-mono);cursor:pointer;}}
.q-chip:active{{background:var(--surface-2);color:var(--text-primary);}}
.submit-big{{width:100%;padding:20px;border-radius:14px;border:none;background:linear-gradient(135deg,var(--accent),#8b5cf6);color:#fff;font-size:19px;font-weight:700;cursor:pointer;font-family:inherit;box-shadow:0 8px 24px -4px var(--accent-glow);transition:.15s;}}
.submit-big:disabled{{opacity:0.45;cursor:not-allowed;box-shadow:none;}}
.submit-big:not(:disabled):active{{transform:scale(0.98);}}
.banner{{position:fixed;top:20px;left:50%;transform:translateX(-50%) translateY(-100px);padding:16px 26px;border-radius:14px;font-size:16px;font-weight:600;z-index:300;transition:transform .3s ease;box-shadow:0 12px 32px rgba(0,0,0,0.5);}}
.banner.show{{transform:translateX(-50%) translateY(0);}}
.banner.ok{{background:#10b981;color:#fff;}}
.banner.err{{background:#ef4444;color:#fff;}}
{drawer_css}
</style>
</head>
<body>
<div id="banner" class="banner"></div>
<div class="wrap">
  <div class="kiosk-head">
    <div class="kiosk-title">
      <div class="kiosk-logo">📦</div>
      <div>
        <h1>Выдача со склада ТЭЧ</h1>
        <div class="sub">Выберите позицию, кто берёт и количество</div><div class="sub" id="count-date"></div>
      </div>
    </div>
    <button type="button" class="btn btn-ghost" onclick="toggleTheme()" style="padding:10px 14px;font-size:14px;">🌓 Тема</button>
  </div>

  <div class="card">
    <div class="step-label">1. Что берёте? (поиск или сканер)</div>
    <input type="text" id="searchInput" class="search-big" placeholder="Начните вводить название или отсканируйте код..." autocomplete="off" autofocus>
    <div id="selectedBox" class="selected-box">
      <div>
        <div id="selName" class="item-name"></div>
        <div id="selMeta" class="item-meta"></div>
      </div>
      <button type="button" class="btn btn-ghost" onclick="clearItem()">✕ Изменить</button>
    </div>
    <div id="resultsList" class="results-list"></div>
  </div>

  <div class="card">
    <div class="step-label">2. Кто берёт?</div>
    <div class="users-grid">{user_btns}</div>
  </div>

  <div class="card">
    <div class="step-label">3. Сколько?</div>
    <div class="qty-bar">
      <button type="button" class="qty-btn" onclick="stepQty(-1)">−</button>
      <input type="number" id="qtyInput" class="qty-val" value="1" min="0.01" step="1" inputmode="decimal">
      <button type="button" class="qty-btn" onclick="stepQty(1)">+</button>
      <div class="quick-qty">
        <button type="button" class="q-chip" onclick="setQty(1)">1</button>
        <button type="button" class="q-chip" onclick="setQty(2)">2</button>
        <button type="button" class="q-chip" onclick="setQty(5)">5</button>
        <button type="button" class="q-chip" onclick="setQty(10)">10</button>
      </div>
    </div>
  </div>

  <button type="button" id="submitBtn" class="submit-big" onclick="submitTake()" disabled>Забрал / Списать</button>
</div>

<script>
let allItems = [];
let selectedItem = null;
let selectedUser = "";

function esc(s) {{ return String(s ?? '').replace(/[&<>"']/g, m => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[m])); }}

function showBanner(msg, ok=true) {{
  const b = document.getElementById('banner');
  b.textContent = msg;
  b.className = 'banner show ' + (ok ? 'ok' : 'err');
  clearTimeout(b.timer);
  b.timer = setTimeout(() => b.classList.remove('show'), 2800);
}}

function toggleTheme() {{
  const html = document.documentElement;
  const next = (html.getAttribute('data-theme') || 'dark') === 'dark' ? 'light' : 'dark';
  html.setAttribute('data-theme', next);
  try {{ localStorage.setItem('theme', next); }} catch(e) {{}}
}}

async function loadItems() {{
  try {{
    const r = await fetch('/api/kiosk/items', {{ cache: 'no-store' }});
    if (!r.ok) throw new Error();
    const stamp = r.headers.get('X-Inventory-Date');
    document.getElementById('count-date').textContent = stamp ? 'Последняя инвентаризация · ' + stamp : 'Инвентаризация ещё не проводилась';
    allItems = await r.json();
    renderList();
  }} catch(e) {{
    showBanner('Ошибка загрузки списка склада', false);
  }}
}}

function renderList() {{
  const list = document.getElementById('resultsList');
  if (selectedItem) {{ list.innerHTML = ''; return; }}
  const q = (document.getElementById('searchInput').value || '').trim().toLowerCase();
  const filtered = allItems.filter(it => !q || it.name.toLowerCase().includes(q) || it.category.toLowerCase().includes(q)).slice(0, 30);

  if (!filtered.length) {{
    list.innerHTML = '<div style="padding:16px;text-align:center;color:var(--text-muted);font-size:14px;">Ничего не найдено</div>';
    return;
  }}
  list.innerHTML = filtered.map((it, i) => `
    <button type="button" class="item-row" onclick="pickItem(${{allItems.indexOf(it)}})">
      <div>
        <div class="item-name">${{esc(it.name)}}</div>
        <div class="item-meta">Раздел: ${{esc(it.category)}}</div>
      </div>
      <div class="item-bal">${{it.balance}} ${{esc(it.unit)}}</div>
    </button>
  `).join('');
}}

function pickItem(idx) {{
  selectedItem = allItems[idx];
  document.getElementById('selName').textContent = selectedItem.name;
  document.getElementById('selMeta').textContent = `Раздел: ${{selectedItem.category}} · Остаток: ${{selectedItem.balance}} ${{selectedItem.unit}}`;
  document.getElementById('selectedBox').classList.add('show');
  document.getElementById('searchInput').value = '';
  document.getElementById('resultsList').innerHTML = '';
  updateSubmitState();
}}

function clearItem() {{
  selectedItem = null;
  document.getElementById('selectedBox').classList.remove('show');
  renderList();
  document.getElementById('searchInput').focus();
  updateSubmitState();
}}

function selectUser(btn) {{
  document.querySelectorAll('.user-chip').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  selectedUser = btn.dataset.user;
  updateSubmitState();
}}

function stepQty(delta) {{
  const el = document.getElementById('qtyInput');
  let v = (parseFloat(el.value) || 0) + delta;
  if (v < 1) v = 1;
  el.value = v;
}}

function setQty(v) {{
  document.getElementById('qtyInput').value = v;
}}

function updateSubmitState() {{
  const btn = document.getElementById('submitBtn');
  btn.disabled = !(selectedItem && selectedUser);
}}

document.getElementById('searchInput').addEventListener('input', () => {{
  if (selectedItem) {{ selectedItem = null; document.getElementById('selectedBox').classList.remove('show'); updateSubmitState(); }}
  renderList();
}});

// Поддержка сканера штрих-кодов / QR (сканер вводит текст и жмёт Enter)
document.getElementById('searchInput').addEventListener('keydown', e => {{
  if (e.key === 'Enter') {{
    e.preventDefault();
    const q = (e.target.value || '').trim().toLowerCase();
    if (!q) return;
    const exact = allItems.find(it => it.name.toLowerCase() === q);
    if (exact) {{ pickItem(allItems.indexOf(exact)); return; }}
    const matches = allItems.filter(it => it.name.toLowerCase().includes(q));
    if (matches.length === 1) pickItem(allItems.indexOf(matches[0]));
  }}
}});

const wishes = ['Хорошего дня!', 'Пусть всё получится с первого раза!', 'Лёгкой смены!', 'Удачи в делах!', 'Пусть сегодня всё идёт по плану!', 'Приятных новостей!', 'Пусть хватит времени и на кофе!'];
let wishIndex = Math.floor(Math.random()*wishes.length);
function wish() {{
  try {{ wishIndex = Number(localStorage.getItem('techWish') ?? wishIndex); }} catch {{}}
  wishIndex = (wishIndex + 1) % wishes.length;
  try {{ localStorage.setItem('techWish',wishIndex); }} catch {{}}
  return wishes[wishIndex];
}}
async function submitTake() {{
  const qty = parseFloat(document.getElementById('qtyInput').value);
  if (!selectedItem || !selectedUser || !qty || qty <= 0) return;

  const btn = document.getElementById('submitBtn');
  btn.disabled = true;
  btn.textContent = 'Сохранение...';
  try {{
    const r = await fetch('/api/kiosk/take', {{
      method: 'POST',
      headers: {{ 'Content-Type': 'application/json' }},
      body: JSON.stringify({{
        name: selectedItem.name,
        category: selectedItem.category,
        unit: selectedItem.unit,
        qty: qty,
        user_name: selectedUser
      }})
    }});
    if (!r.ok) {{
      const err = await r.json();
      clearItem();
      await loadItems();
      showBanner(typeof err.detail === 'string' ? err.detail : 'Ошибка списания', false);
      return;
    }}
    showBanner(`✅ Списано: ${{selectedItem.name}} — ${{qty}} ${{selectedItem.unit}} (${{selectedUser}})` + " · " + wish(), true);
    selectedItem = null;
    document.getElementById('selectedBox').classList.remove('show');
    document.getElementById('qtyInput').value = 1;
    await loadItems();
    document.getElementById('searchInput').focus();
  }} catch(e) {{
    showBanner('Ошибка при списании', false);
  }} finally {{
    btn.textContent = 'Забрал / Списать';
    updateSubmitState();
  }}
}}

loadItems();
setInterval(() => {{ if (!document.hidden) loadItems(); }}, 30000);
window.addEventListener('focus',loadItems);
</script>
</body></html>"""
