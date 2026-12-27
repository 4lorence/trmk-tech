"""Фотографии и архив склада подразделения."""
from urllib.parse import quote

from stock_config import UNIT, TECH
from config import WAREHOUSE_SHEET_LABELS
from templates.shared import DRAWER_CSS, THEME_INIT_SCRIPT, build_drawer, inject_pwa
from utils import _esc


def photo_link(filename, store=UNIT):
    if not filename:
        return ""
    url = "/static/uploads/" + ("tech-stock/" if store == TECH else "") + quote(filename, safe="")
    return (f'<a href="{url}" target="_blank" rel="noopener">'
            f'<img src="{url}" alt="Фото" loading="lazy" width="44" height="44" '
            'style="object-fit:cover;border-radius:8px;float:left;margin-right:10px"></a>')


def photo_html(row, can_edit, store=UNIT):
    html = photo_link(row["photo"], store)
    if can_edit:
        label = "Заменить фото" if html else "+ Фото"
        html += f"""<form action="{store.path}/photo/{row['ref']}" method="post"
            style="display:inline" enctype="multipart/form-data">
            <button type="button" class="row-history-btn" style="border:0;background:none;color:var(--accent);cursor:pointer"
             onclick="this.nextElementSibling.click()">{label}</button>
            <input hidden name="file" type="file" accept=".jpg,.jpeg,.png,.gif,.webp"
             onchange="if(this.files.length)this.form.requestSubmit()"></form>"""
    return html


def legacy_page(user, rows, history):
    entries = []
    for r in rows:
        section = WAREHOUSE_SHEET_LABELS.get(r["sheet"], {}).get("short", r["sheet"])
        lines = "".join(
            f'<li>{_esc(m["created_at"])} · {_esc(m["user_name"])} · '
            f'ТЭЧ {m["tech_diff"]:+} · Склад {m["stock_diff"]:+}</li>'
            for m in history.get(r["id"], [])
        )
        entries.append(f"""<details>
          <summary>{_esc(section)} · <b>{_esc(r['name'])}</b> {_esc(r['extra'])}
          {' · Архив' if r['is_deleted'] else ''} · ТЭЧ {r['tech_qty']} · Склад {r['stock_qty']}</summary>
          {photo_link(r['image_path'])}<p>{_esc(r['note'])}</p>
          <ul>{lines or '<li>Нет записей о движениях</li>'}</ul></details>""")
    return inject_pwa(f"""<!doctype html><html lang="ru"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1"><title>Архив склада</title>
    <script>{THEME_INIT_SCRIPT}</script><style>{DRAWER_CSS}
    details{{padding:14px;border-bottom:1px solid var(--border-color);overflow-wrap:anywhere}}
    summary{{cursor:pointer}}details ul{{margin:10px 20px}}details p{{margin-top:8px}}
    </style></head><body>
    {build_drawer(user, "warehouse")}
    <main class="wrap"><header class="header">
    <button class="burger" onclick="toggleDrawer()">☰</button><h1>Архив до перехода</h1>
    <a class="btn btn-ghost" href="/uchet/warehouse">К остаткам</a></header>
    <p>Прежние количества и движения доступны только для просмотра. В текущий остаток они не входят.</p>
    {''.join(entries)}</main></body></html>""")
