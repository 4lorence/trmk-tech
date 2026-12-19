"""Сводка с диаграммами на CSS, без внешних скриптов."""
from templates.shared import ICONS, DRAWER_CSS, THEME_INIT_SCRIPT, build_drawer


def metric(label, number, detail, href, icon, tone):
    return f"""<a class="metric {tone}" href="{href}">
    <span class="metric-label"><i>{ICONS[icon]}</i>{label}<span aria-hidden="true">↗</span></span>
    <strong>{number}</strong><small>{detail}</small></a>"""


def chart(title, href, data):
    total = sum(data.values())
    start = 0
    stops, legend = [], []
    for (label, count), color in zip(data.items(), ("#537cf5", "#f2ae4b", "#21b494")):
        end = start + count * 100 / max(total, 1)
        if count:
            stops.append(f"{color} {start:.3f}% {end:.3f}%")
        start = end
        legend.append(f'<li><i style="background:{color}"></i>{label}<b>{count}</b></li>')
    fill = f"conic-gradient({','.join(stops)})" if total else "var(--surface-2)"
    return f"""<a class="breakdown" href="{href}"><h2>{title}<span>↗</span></h2>
      <div class="distribution"><div class="ring" style="background:{fill}"><div>
      <strong>{total}</strong><small>Всего</small></div></div><ul>{''.join(legend)}</ul></div></a>"""


def shortcut(label, href, icon):
    return f'<a href="{href}">{ICONS[icon]}{label}<span aria-hidden="true">↗</span></a>'


def dashboard(user, metrics, charts, links, day):
    if not (metrics or charts or links):
        links = "<p>Для доступа к разделам обратитесь к администратору.</p>"
    return f"""<!doctype html><html lang="ru"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Обзор · TRMK TECH</title><script>{THEME_INIT_SCRIPT}</script>
<style>{DRAWER_CSS}</style></head>
<body><main class="wrap overview">
<header class="header"><button class="burger" onclick="toggleDrawer()">☰</button>
<div><small class="eyebrow">{day}</small><h1>Обзор</h1></div>
<button class="find-all" aria-label="Поиск по сайту" onclick="openSearch()">{ICONS['search']}<span>Поиск по сайту</span><kbd>Ctrl K</kbd></button></header>
<section class="metrics">{metrics}</section>
<nav class="shortcuts" aria-label="Быстрые переходы">{links}</nav>
<div class="charts">{charts}</div>
</main>{build_drawer(user,"dashboard")}</body></html>"""
