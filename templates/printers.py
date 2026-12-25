"""Начальная страница мониторинга принтеров."""
from templates.shared import DRAWER_CSS, THEME_INIT_SCRIPT, build_drawer, inject_pwa


def render_printers(user):
    return inject_pwa(PAGE.replace("__THEME__", THEME_INIT_SCRIPT)
                      .replace("__CSS__", DRAWER_CSS)
                      .replace("__MENU__", build_drawer(user, "printers")))


PAGE = """<!doctype html>
<html lang="ru"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Ферма 3D-печати · TRMK TECH</title>
<script>__THEME__</script>
<style>__CSS__</style>
<link rel="stylesheet" href="/static/models.css?v=36">
</head><body class="models">
__MENU__
<main class="wrap">
<header class="header"><button class="burger" aria-label="Меню" onclick="toggleDrawer()">☰</button><h1>Ферма 3D-печати</h1></header>
<section id="gallery" aria-label="Принтеры">
<div class="empty-models"><h2>Принтеры пока не добавлены</h2><p>Подключение и мониторинг будут доступны после установки модуля связи с принтерами.</p></div>
</section>
</main></body></html>"""
