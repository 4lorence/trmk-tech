"""Дашборд: главная страница."""
DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="ru"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<meta name="theme-color" content="#09090b"><title>Главная · Реестр закупок</title>
<script>__THEME_INIT__</script>
<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@500;600&display=swap" rel="stylesheet">
<style>
*{box-sizing:border-box;margin:0;padding:0}
.wrap{max-width:1000px;margin:0 auto;display:flex;flex-direction:column;gap:16px;padding:20px 14px}
.header{display:flex;align-items:center;gap:12px;padding:12px 16px}
.logo{width:36px;height:36px;border-radius:var(--radius-sm);background:var(--text-primary);color:var(--bg-base);display:flex;align-items:center;justify-content:center;font-size:18px;flex-shrink:0}
h1{font-size:15px;font-weight:600;letter-spacing:-.02em;color:var(--text-primary)}
.status{font-size:12px;color:var(--text-secondary);margin-top:2px;display:flex;align-items:center;gap:6px}
.dot{width:6px;height:6px;border-radius:50%;flex-shrink:0}
.dot.admin{background:var(--warning)}
.dot.user{background:var(--success)}

.search-box{position:relative;display:flex;align-items:center;text-decoration:none;padding:12px 16px;border-radius:var(--radius-md);background:var(--surface-0);border:1px solid var(--border-color);transition:all .15s}
.search-box:hover{border-color:var(--text-secondary);background:var(--surface-1)}
.search-box span.ico{font-size:16px;margin-right:10px;color:var(--text-secondary)}
.search-box span.txt{color:var(--text-secondary);font-size:13px;flex:1}
.search-box span.shortcut{background:var(--surface-2);padding:2px 6px;border-radius:4px;font-size:11px;font-family:var(--font-mono);color:var(--text-secondary);border:1px solid var(--border-color)}

.main-grid{display:grid;grid-template-columns:1fr 380px;gap:16px;align-items:start;}
.col-left{display:flex;flex-direction:column;gap:16px;}

.bento-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
.stat-card{padding:16px;border-radius:var(--radius-md);background:var(--surface-0);border:1px solid var(--border-color);text-decoration:none;color:var(--text-primary);transition:all .15s;display:flex;flex-direction:column;gap:8px;}
.stat-card:hover{border-color:var(--text-secondary);}
.stat-label{font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:.04em;color:var(--text-secondary);display:flex;align-items:center;gap:6px}
.stat-value{font-size:28px;font-weight:600;font-family:var(--font-mono);font-variant-numeric:tabular-nums;line-height:1}
.stat-desc{font-size:12px;color:var(--text-muted);}

.charts-grid{display:grid;grid-template-columns:1fr 1fr;gap:12px;}
.chart-card{padding:16px;background:var(--surface-0);border:1px solid var(--border-color);border-radius:var(--radius-md);}
.chart-title{font-size:12px;font-weight:600;text-transform:uppercase;letter-spacing:.04em;color:var(--text-secondary);margin-bottom:16px;}
.chart-container{position:relative;height:200px;width:100%;}

.panel{padding:16px}
.panel h2{font-size:13px;font-weight:600;color:var(--text-primary);margin-bottom:16px;display:flex;align-items:center;gap:6px}
.audit-list{display:flex;flex-direction:column;gap:12px}

@media(max-width:960px){
  .main-grid{grid-template-columns:1fr;}
  .bento-grid{grid-template-columns:1fr}
  .charts-grid{grid-template-columns:1fr;}
  .stat-value{font-size:24px}
  .search-box{padding:12px 14px}
  .search-box span.shortcut{display:none}
}
__DRAWER_CSS__
</style>
</head><body>
<div class="wrap">
  <div class="glass header">
    <button class="burger" onclick="toggleDrawer()">☰</button>
    <div class="logo">📦</div>
    <div>
      <h1>Реестр закупок</h1>
      <div class="status">__STATUS_HTML__</div>
    </div>
  </div>

  <div class="search-box" onclick="openSearch()">
    <span class="ico">🔍</span>
    <span class="txt">Найти заявку, склад или АКБ…</span>
    <span class="shortcut">Ctrl K</span>
  </div>

  <div class="main-grid">
    <div class="col-left">
      <div class="bento-grid">
        <a href="/registry" class="stat-card">
          <div class="stat-label"><span style="background:var(--accent);width:6px;height:6px;border-radius:50%"></span>В ожидании</div>
          <div class="stat-value">__PENDING_ITEMS__</div>
          <div class="stat-desc">Активных заявок</div>
        </a>
        <a href="/uchet/warehouse" class="stat-card">
          <div class="stat-label"><span style="background:var(--warning);width:6px;height:6px;border-radius:50%"></span>Мало на складе</div>
          <div class="stat-value">__LOW_WAREHOUSE__</div>
          <div class="stat-desc">Позиций < 10 шт</div>
        </a>
        <a href="/uchet/akb" class="stat-card">
          <div class="stat-label"><span style="background:var(--danger);width:6px;height:6px;border-radius:50%"></span>Мало АКБ</div>
          <div class="stat-value">__LOW_BATTERIES__</div>
          <div class="stat-desc">Типов < 10 шт</div>
        </a>
      </div>

      <div class="charts-grid">
        <div class="chart-card">
          <div class="chart-title">Закупки по статусам</div>
          <div class="chart-container">
            <canvas id="chartItems"></canvas>
          </div>
        </div>
        <div class="chart-card">
          <div class="chart-title">Мои задачи</div>
          <div class="chart-container">
            <canvas id="chartTasks"></canvas>
          </div>
        </div>
      </div>
    </div>
    
    <div class="glass panel">
      <h2>Последние действия</h2>
      <div class="audit-list">__RECENT_AUDIT__</div>
    </div>
  </div>
</div>
__DRAWER_HTML__
<script>
__DRAWER_JS__
__THEME_JS__

// Инициализация графиков
document.addEventListener('DOMContentLoaded', () => {
  // Настройки для адаптации под тему
  const isDark = document.documentElement.getAttribute('data-theme') !== 'light';
  const textColor = isDark ? '#a1a1aa' : '#52525b';
  
  // График закупок
  const ctxItems = document.getElementById('chartItems').getContext('2d');
  new Chart(ctxItems, {
    type: 'doughnut',
    data: {
      labels: ['В работе', 'Куплено', 'Архив'],
      datasets: [{
        data: __CHART_ITEMS__,
        backgroundColor: ['#fbbf24', '#34d399', '#9ca3af'],
        borderWidth: 0,
        cutout: '70%'
      }]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      plugins: { legend: { position: 'bottom', labels: { color: textColor, font: {size: 11} } } }
    }
  });

  // График задач
  const ctxTasks = document.getElementById('chartTasks').getContext('2d');
  new Chart(ctxTasks, {
    type: 'doughnut',
    data: {
      labels: ['К выполнению', 'В работе', 'Выполнено'],
      datasets: [{
        data: __CHART_TASKS__,
        backgroundColor: ['#f87171', '#fbbf24', '#34d399'],
        borderWidth: 0,
        cutout: '70%'
      }]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      plugins: { legend: { position: 'bottom', labels: { color: textColor, font: {size: 11} } } }
    }
  });
});
</script>
</body></html>"""
