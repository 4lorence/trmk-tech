"""Страница глобального поиска."""
SEARCH_HTML = r"""<!DOCTYPE html>
<html lang="ru"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<meta name="theme-color" content="#060913"><title>Поиск · Реестр закупок</title>
<script>__THEME_INIT__</script>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800;900&family=JetBrains+Mono:wght@600;700&display=swap" rel="stylesheet">
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:'Inter',system-ui,sans-serif;color:var(--text-primary);background:var(--bg-base);
  background-image:radial-gradient(1200px 600px at 10% -10%, var(--bg-g1), transparent 60%),
    radial-gradient(1000px 500px at 90% 0%, var(--bg-g2), transparent 60%);
  background-attachment:fixed;padding:20px 14px 80px}
.wrap{max-width:800px;margin:0 auto;display:flex;flex-direction:column;gap:16px}
.glass{background:var(--glass-bg);border:1px solid var(--glass-border);backdrop-filter:blur(14px) saturate(150%);border-radius:16px}
.header{display:flex;align-items:center;gap:12px;padding:12px 16px}
.logo{width:40px;height:40px;border-radius:11px;flex-shrink:0;background:linear-gradient(135deg,#6366f1,#8b5cf6);display:flex;align-items:center;justify-content:center;font-size:20px;color:#fff}
h1{font-size:15px;font-weight:700;color:var(--text-bright)}

.search-bar{padding:12px;display:flex;gap:10px}
.search-input{flex:1;background:var(--input-bg);border:1px solid var(--input-border);color:var(--text-primary);border-radius:12px;padding:14px 18px 14px 46px;font-size:16px;outline:none;transition:all .15s;background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='20' height='20' viewBox='0 0 24 24' fill='none' stroke='%2364748b' stroke-width='2.5' stroke-linecap='round' stroke-linejoin='round'%3E%3Ccircle cx='11' cy='11' r='8'/%3E%3Cpath d='m21 21-4.35-4.35'/%3E%3C/svg%3E");background-repeat:no-repeat;background-position:16px center}
.search-input:focus{border-color:var(--input-border-focus);box-shadow:0 0 0 4px rgba(99,102,241,.15)}

.section-title{font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:.08em;color:var(--text-muted);padding:16px 20px 8px}
.result-group{background:var(--glass-bg);border:1px solid var(--glass-border);border-radius:16px;overflow:hidden;margin-bottom:16px}
.result-group.empty{display:none}
.result-item{display:flex;justify-content:space-between;align-items:center;padding:14px 20px;border-bottom:1px solid var(--row-border);text-decoration:none;color:var(--text-primary);transition:background .15s}
.result-item:last-child{border-bottom:none}
.result-item:hover{background:var(--hover-bg)}
.result-title{font-weight:600;font-size:14px;color:var(--text-bright)}
.result-meta{font-size:12px;color:var(--text-secondary);margin-top:4px}

.no-results{padding:40px 20px;text-align:center;color:var(--text-muted)}
.no-results span{font-size:40px;display:block;margin-bottom:10px;opacity:.4}

@media(max-width:760px){body{padding:10px 10px calc(80px + env(safe-area-inset-bottom, 0px))}}

__DRAWER_CSS__
</style>
</head><body>
<div class="wrap">
  <div class="glass header">
    <button class="burger" onclick="toggleDrawer()">☰</button>
    <div class="logo">🔍</div>
    <div><h1>Глобальный поиск</h1></div>
  </div>

  <form action="/search" method="GET" class="glass search-bar">
    <input type="text" name="q" class="search-input" placeholder="Введите название, имя или емкость АКБ…" value="__QUERY__" autofocus>
  </form>

  <div id="results">
    <div class="result-group">
      <div class="section-title">Реестр закупок</div>
      __RESULTS_ITEMS__
    </div>
    
    <div class="result-group">
      <div class="section-title">Склад подразделения</div>
      __RESULTS_WAREHOUSE__
    </div>

    <div class="result-group">
      <div class="section-title">АКБ</div>
      __RESULTS_BATTERIES__
    </div>
  </div>
  
  <div id="empty" class="no-results" style="display:none">
    <span>🔍</span>
    <div>Ничего не найдено по запросу «__QUERY__»</div>
  </div>
</div>

__DRAWER_HTML__
<script>
__DRAWER_JS__
__THEME_JS__
document.querySelectorAll('.result-group').forEach(g => {
  const items = g.querySelectorAll('.result-item');
  if (items.length === 0) g.style.display = 'none';
});
if (document.querySelectorAll('.result-item').length === 0 && "__QUERY__" !== "") {
  document.getElementById('empty').style.display = 'block';
}
</script>
</body></html>"""
