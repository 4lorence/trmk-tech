"""Личный обзор без внешних библиотек и запросов за графиками."""
from templates.shared import ICONS, DRAWER_CSS, THEME_INIT_SCRIPT, build_drawer
from utils import _esc


def metric(label, number, detail, href, icon, tone, series=None, caption="", *, note=""):
    spark = ""
    if series:
        peak = max(1, max(value for _, value in series))
        text = f"{caption} за 7 дней · " + ", ".join(f"{d:%d.%m} — {n}" for d, n in series)
        bars = "".join(f'<i style="height:{max(2,round(value*32/peak))}px"></i>' for _, value in series)
        spark = f'<span class="spark" role="img" aria-label="{text}" title="{text}">{bars}</span>'
    formatted = f"{number:,}".replace(",", " ")
    extra = f'<small class="metric-note">{_esc(note)}</small>' if note else ""
    return f"""<a class="metric {tone}" href="{href}">
    <span class="metric-label"><i>{ICONS[icon]}</i>{label}{ICONS['arrow']}</span>
    <div class="reading"><strong>{formatted}</strong>{spark}</div><small>{detail}</small>{extra}</a>"""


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


def farm(rows, camera):
    cards = []
    for row in rows:
        printer = row["id"]
        name = _esc(row["name"])
        shot = (f'<button type="button" aria-label="Кадр с камеры {name}" title="Кадр с камеры">{ICONS["video"]}</button>'
                if camera and row["preview"] else "")
        cards.append(f'<div data-printer="{printer}"><a href="/printers#printer-{printer}">'
                     f'<strong>{name}</strong><small>Подключение…</small></a>{shot}</div>')
    return f"""<section class="hub" data-widget="farm">
        <h2>Ферма 3D-печати<a href="/printers">Открыть ферму {ICONS['arrow']}</a></h2>
        <div class="board-machines">{''.join(cards) or '<small>Принтеров пока нет</small>'}</div></section>"""


def production(rows):
    items = []
    for row in rows:
        unit = "компл." if row["as_set"] and row["set_size"] == 1 else "шт."
        label = f'шт. · по {row["set_size"]} в комплекте' if row["set_size"] > 1 else unit
        items.append(f'<a href="/models#model-{row["id"]}"><strong>{_esc(row["title"])} <small>· {label}</small></strong>'
                     f'<span>{row["made"]}</span><span>{row["issued"]}</span><span>{row["made"] - row["issued"]}</span></a>')
    headings = '<div><span>Изделие</span><span>Сделано</span><span>Выдано</span><span>Остаток</span></div>'
    return f"""<section class="hub" data-widget="products">
        <h2>Готовые изделия<a href="/models">Все модели {ICONS['arrow']}</a></h2>
        <div class="board-products">{headings + ''.join(items) if items else '<small>Изделий пока нет</small>'}</div>
        <small>До пяти моделей по дате изменения.</small></section>"""


def dashboard(user, cards, charts, links, actions, alerts, day, extras=()):
    name = _esc(user["username"])
    notice = group("Требует внимания", alerts, "attention")
    quick = group("Быстрые действия", actions, "quick")
    jumps = group("Быстрые переходы", links, "jumps")
    if not (cards or charts or links):
        jumps = "<p>Для доступа к разделам обратитесь к администратору.</p>"
    return f"""<!doctype html><html lang="ru"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Главная · TRMK TECH</title><script>{THEME_INIT_SCRIPT}</script>
<style>{DRAWER_CSS}</style><link rel="stylesheet" href="/static/overview.css">
<link rel="stylesheet" href="/static/board.css?v=55" media="screen and (min-width:1100px)">
<script src="/static/js/board.js?v=55" defer></script></head>
<body class="dashboard-page">
{build_drawer(user,"dashboard")}
<main class="wrap overview">
<header class="header"><button class="burger" onclick="toggleDrawer()">☰</button>
<h1>Главная</h1>
<button class="find-all" aria-label="Поиск по сайту" onclick="openSearch()">{ICONS['search']}<span>Поиск по сайту</span><kbd>Ctrl K</kbd></button>
<button type="button" class="find-all notice-trigger" data-notice-open aria-label="Уведомления" title="Уведомления">{ICONS['bell']}<b class="notice-badge" hidden></b></button>
<details class="drop profile"><summary aria-label="Профиль">{_esc(user["username"][:1].upper())}</summary>
<div class="popup"><strong>{name}</strong><a href="/logout">{ICONS['logout']} Выйти</a></div></details></header>
<div class="welcome"><div><small>{day}</small><h2>Здравствуйте, {name}</h2></div>
<span id="connection" role="status">Сервер доступен</span></div>
<section class="metrics" aria-label="Сводка">{''.join(cards)}</section>
<div class="work">{notice}{quick}</div>
<div class="charts">{''.join(charts)}</div>
{jumps}
<template id="boardExtras">{''.join(extras)}</template>
</main></body></html>"""
