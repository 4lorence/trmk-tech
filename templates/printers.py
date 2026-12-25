"""Начальная страница мониторинга принтеров."""
from security import user_can
from templates.shared import DRAWER_CSS, THEME_INIT_SCRIPT, build_drawer, inject_pwa


def render_printers(user):
    return inject_pwa(PAGE.replace("__THEME__", THEME_INIT_SCRIPT)
                      .replace("__CSS__", DRAWER_CSS)
                      .replace("__MENU__", build_drawer(user, "printers"))
                      .replace("__CAMERA__", "1" if user_can(user, "printers.camera") else "0")
                      .replace("__MANAGE__", "1" if user_can(user, "printers.manage") else "0"))


PAGE = """<!doctype html>
<html lang="ru"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Ферма 3D-печати · TRMK TECH</title>
<script>__THEME__</script>
<style>__CSS__</style>
<link rel="stylesheet" href="/static/models.css?v=36">
<script defer src="/static/js/printers.js?v=22"></script>
<link rel="stylesheet" href="/static/printers.css?v=10">
</head><body class="models farm" data-manage="__MANAGE__" data-camera="__CAMERA__">
__MENU__
<main class="wrap">
<header class="header"><button class="burger" aria-label="Меню" onclick="toggleDrawer()">☰</button><h1>Ферма 3D-печати</h1><div class="farm-toolbar"><button class="btn btn-primary" id="addPrinter" hidden>＋ Добавить</button><button class="btn" id="discoverPrinters" hidden>Найти принтеры</button></div></header>
<section id="farmSummary" class="farm-summary" aria-label="Статистика фермы"></section><p id="printerError" role="alert"></p><section id="discoveryResults" aria-live="polite"></section><div class="farm-view-switch" role="group" aria-label="Вид карточек"><button class="btn" id="compactView" aria-pressed="false">Компактный</button><button class="btn" id="detailView" aria-pressed="true">Подробный</button><button class="btn" id="toggleAms" aria-pressed="true">Скрыть AMS</button><button class="btn" id="farmFull">На весь экран</button></div><section id="gallery" aria-label="Принтеры">
<div class="empty-models">Загрузка…</div>
</section>
<dialog id="printerEditor"><form id="printerForm"><h2>Настройки принтера</h2><label>Название <input name="name" required maxlength="100"></label><label>Модель <input name="model" required maxlength="60" value="H2S"></label><label>IPv4-адрес <input name="host" required placeholder="192.168.1.10"></label><label>Серийный номер <input name="serial" required maxlength="64"></label><label>Access Code <input name="access_code" type="password" maxlength="8" autocomplete="new-password" placeholder="8 символов"><small id="accessHint"></small></label><label class="farm-check"><input name="enabled" type="checkbox" checked> Мониторинг включён</label><label class="farm-check"><input name="camera_preview" type="checkbox" checked> Живое видео в карточке</label><p id="editorError" role="alert"></p><div class="actions"><button type="submit" class="btn btn-primary">Сохранить</button><button type="button" class="btn" id="cancelPrinter">Отмена</button></div></form></dialog>
<dialog id="cameraDialog"><div class="farm-camera-panel"><div class="farm-discovery-head"><h2 id="cameraTitle">Камера</h2><button class="btn" id="cameraClose">Закрыть</button></div><img id="cameraImage" alt="Кадр камеры" hidden><p id="cameraStatus" role="status"></p><button class="btn btn-primary" id="cameraLive">Прямой эфир</button><button class="btn" id="cameraFull">На весь экран</button><label><input type="checkbox" id="cameraAuto"> Автоматическое обновление кадров</label><button class="btn" id="cameraRefresh">Обновить кадр</button></div></dialog>
</main></body></html>"""
