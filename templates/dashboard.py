"""Личный обзор без внешних библиотек и запросов за графиками."""
from templates.shared import ICONS, DRAWER_CSS, THEME_INIT_SCRIPT, build_drawer
from utils import _esc


def metric(label, number, detail, href, icon, tone, series=None, caption=""):
    spark = ""
    if series:
        peak = max(1, max(value for _, value in series))
        text = f"{caption} за 7 дней · " + ", ".join(f"{d:%d.%m} — {n}" for d, n in series)
        bars = "".join(f'<i style="height:{max(2,round(value*32/peak))}px"></i>' for _, value in series)
        spark = f'<span class="spark" role="img" aria-label="{text}" title="{text}">{bars}</span>'
    formatted = f"{number:,}".replace(",", " ")
    return f"""<a class="metric {tone}" href="{href}">
    <span class="metric-label"><i>{ICONS[icon]}</i>{label}{ICONS['arrow']}</span>
    <div class="reading"><strong>{formatted}</strong>{spark}</div><small>{detail}</small></a>"""


def distribution(title, href, data, empty):
    total = sum(data.values())
    if not total:
        return f'<a class="breakdown empty-chart" href="{href}"><h2>{title}</h2><small>{empty}</small></a>'
    bars, legend = [], []
    for (label, count), color in zip(data.items(), ("#6286ff", "#16b899", "#eba640")):
        bars.append(f'<i style="background:{color};flex:{count}"></i>')
        legend.append(f'<li><i style="background:{color}"></i>{label}<b>{count}</b></li>')
    return f"""<a class="breakdown" href="{href}"><h2>{title}<span>{total}</span></h2>
      <div class="distribution">{''.join(bars)}</div><ul>{''.join(legend)}</ul></a>"""


def shortcut(label, href, icon, value=""):
    end = f'<b>{_esc(value)}</b>' if value else ICONS['arrow']
    return f'<a href="{href}">{ICONS[icon]}<span>{label}</span>{end}</a>'


def group(title, rows, css):
    if not rows:
        return ""
    return f'<section class="hub {css}"><h2>{title}</h2><div>{"".join(rows)}</div></section>'


def dashboard(user, cards, charts, links, actions, alerts, day):
    name = _esc(user["username"])
    notice = group("Требует внимания", alerts, "attention")
    quick = group("Быстрые действия", actions, "quick")
    jumps = group("Быстрые переходы", links, "jumps")
    badge = f'<b>{len(alerts)}</b>' if alerts else ""
    notifications = notice or '<p>Нет текущих предупреждений</p>'
    if not (cards or charts or links):
        jumps = "<p>Для доступа к разделам обратитесь к администратору.</p>"
    return f"""<!doctype html><html lang="ru"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Главная · TRMK TECH</title><script>{THEME_INIT_SCRIPT}</script>
<style>{DRAWER_CSS}</style><link rel="stylesheet" href="/static/overview.css?v=12"></head>
<body class="dashboard-page"><main class="wrap overview">
<header class="header"><button class="burger" onclick="toggleDrawer()">☰</button>
<h1>Главная</h1>
<button class="find-all" aria-label="Поиск по сайту" onclick="openSearch()">{ICONS['search']}<span>Поиск по сайту</span><kbd>Ctrl K</kbd></button>
<details class="drop"><summary aria-label="Уведомления, групп {len(alerts)}">{ICONS['bell']}{badge}</summary>
<div class="popup">{notifications}</div></details>
<details class="drop profile"><summary aria-label="Профиль">{_esc(user["username"][:1].upper())}</summary>
<div class="popup"><strong>{name}</strong><a href="/logout">{ICONS['logout']} Выйти</a></div></details></header>
<div class="welcome"><div><small>{day}</small><h2>Здравствуйте, {name}</h2></div>
<span id="connection" role="status">Сервер доступен</span></div>
<section class="metrics" aria-label="Сводка">{''.join(cards)}</section>
<div class="work">{notice}{quick}</div>
<div class="charts">{''.join(charts)}</div>
{jumps}
</main>{build_drawer(user,"dashboard")}</body></html>"""
