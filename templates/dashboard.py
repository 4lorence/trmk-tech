"""Сводка с диаграммами на CSS, без внешних скриптов."""
from templates.shared import ICONS, DRAWER_CSS, THEME_INIT_SCRIPT, build_drawer
from utils import _esc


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


def dashboard(user, metrics, charts, activity, day):
    return f"""<!doctype html><html lang="ru"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Обзор · TRMK TECH</title><script>{THEME_INIT_SCRIPT}</script>
<style>{DRAWER_CSS}</style></head>
<body><main class="wrap overview">
<header class="header"><button class="burger" onclick="toggleDrawer()">☰</button>
<div><small class="eyebrow">{day}</small><h1>Обзор</h1></div>
<button class="find-all" aria-label="Поиск по сайту" onclick="openSearch()">{ICONS['search']}<span>Поиск по сайту</span><kbd>Ctrl K</kbd></button></header>
<section class="metrics">{metrics}</section>
<div class="dash-lower"><div class="charts">{charts}</div>
<section class="feed"><h2>Последние действия</h2>{activity}</section></div>
</main>{build_drawer(user,"dashboard")}</body></html>"""


def render_audit(rows):
    if not rows:
        return '<p class="empty-feed">Здесь появятся записи о действиях пользователей.</p>'
    result = ""
    for r in rows:
        name = _esc(r["user_name"] or "—")
        result += f"""<article><b class="avatar">{_esc((r['user_name'] or '—')[0].upper())}</b>
        <div><strong>{name}</strong><time>{_esc(r['created_at'] or '')}</time>
        <p>{_esc(r['details'] or '—')}</p></div></article>"""
    return result
