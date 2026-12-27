"""Полная выдача с адресуемыми фильтрами и обычной GET-формой."""
from itertools import groupby
from urllib.parse import urlencode

from templates.shared import DRAWER_CSS, DRAWER_JS, THEME_INIT_SCRIPT, THEME_JS, build_drawer, ICONS
from utils import _esc


def search_html(user, query, section, choices, rows):
    chips = []
    for key, label in {"": "Все", **choices}.items():
        target = _esc(urlencode({"q": query, "section": key}))
        current = ' aria-current="true"' if key == section else ''
        chips.append(f'<a href="/search?{target}"{current}>{label}</a>')
    groups = []
    for title, matches in groupby(rows, key=lambda r: r["label"]):
        links = [
            f'<a class="result-item" href="{_esc(r["link"])}"><div><strong>{_esc(r["title"])}</strong>'
            f'<div class="result-meta">{_esc(r["meta"])}</div></div><span aria-hidden="true">›</span></a>'
            for r in matches
        ]
        groups.append(f'<section class="result-group"><h2>{title} · {len(links)}</h2>{"".join(links)}</section>')
    if not groups:
        hint = "Введите хотя бы два символа" if len(query) < 2 else "Ничего не найдено"
        reset = '<a class="btn btn-ghost" href="/search">Сбросить поиск</a>' if query else ""
        groups.append(f'<div class="ui-empty"><strong>{hint}</strong>{reset}</div>')
    focus = '' if query else ' autofocus'
    return f"""<!DOCTYPE html>
<html lang="ru"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<meta name="theme-color" content="#060913"><title>Поиск · TRMK TECH</title>
<script>{THEME_INIT_SCRIPT}</script>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:Inter,system-ui,sans-serif;color:var(--text-primary);background:var(--bg-base);padding:20px 14px 80px}}
.wrap{{margin:auto;display:grid;grid-template-columns:minmax(0,1fr);gap:12px}}
.header,.search-bar,.result-item{{display:flex;align-items:center;gap:10px}}
.search-bar,.result-group{{background:var(--surface-0);border:1px solid var(--border-color);border-radius:16px;padding:10px}}
.search-input{{font:inherit;padding:12px}}
.result-group{{margin-bottom:14px;overflow:hidden;padding:0}}
.result-group h2{{font-size:14px;padding:12px 16px;color:var(--text-secondary);background:var(--surface-1)}}
.result-item{{justify-content:space-between;padding:14px 16px;color:var(--text-primary);text-decoration:none;font-size:15px;border-top:1px solid var(--border-color)}}
.result-meta{{font-size:13px;color:var(--text-secondary);margin-top:4px}}
{DRAWER_CSS}
</style></head>
<body class="search-page">{build_drawer(user, "search")}
<main class="wrap">
  <div class="header"><button class="burger" onclick="toggleDrawer()">☰</button><h1>Поиск по сайту</h1></div>
  <form action="/search" method="GET" class="search-bar">
    <label class="find-field">{ICONS["search"]}
      <input type="search" aria-label="Глобальный поиск" name="q" class="search-input" placeholder="Поиск по сайту" value="{_esc(query)}"{focus}>
    </label>
    <input type="hidden" name="section" value="{section}">
    <button class="btn btn-primary" type="submit">Найти</button>
  </form>
  <nav class="search-scopes" aria-label="Где искать">{"".join(chips)}</nav>
  <div id="results">{"".join(groups)}</div>
</main>
<script>{DRAWER_JS}
{THEME_JS}</script>
</body></html>"""
