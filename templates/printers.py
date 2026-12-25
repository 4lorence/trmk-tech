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
<script defer src="/static/js/printers.js?v=39"></script>
<link rel="stylesheet" href="/static/printers.css?v=39">
</head><body class="models farm" data-manage="__MANAGE__" data-camera="__CAMERA__">
__MENU__
<main class="wrap">
<header class="header"><button class="burger" aria-label="Меню" onclick="toggleDrawer()">☰</button><h1>Ферма 3D-печати</h1><div class="farm-toolbar"><button class="btn btn-primary" id="addPrinter" hidden>＋ Добавить</button><button class="btn" id="discoverPrinters" hidden>Найти принтеры</button></div></header>
<section id="farmSummary" class="farm-summary" aria-label="Статистика фермы"></section>
<p id="printerError" role="alert"></p><section id="discoveryResults" aria-live="polite"></section>
<section class="farm-controls" aria-label="Настройки отображения">
  <div class="farm-view-switch" role="group" aria-label="Вид карточек">
    <button class="btn" id="compactView" aria-pressed="false">Компактный</button>
    <button class="btn" id="detailView" aria-pressed="true">Подробный</button>
    <button class="btn" id="camerasView" aria-pressed="false" hidden>Камеры</button>
    <button class="btn" id="tvView" aria-pressed="false">Телевизор</button>
    <button class="btn" id="problemsView" aria-pressed="false">Проблемы</button>
  </div>
  <div class="farm-tools">
    <label class="farm-sort-label"><select class="select" id="farmSort" aria-label="Сортировка принтеров">
      <option value="name">По названию</option><option value="problem">Проблемы первыми</option>
      <option value="remaining">Скоро завершатся</option><option value="progress">По готовности</option>
      <option value="idle">Свободные первыми</option><option value="manual">Вручную</option>
    </select></label>
    <details id="farmOptions"><summary class="btn">Вид и порядок ▾</summary><div>
      <label><input id="farmAutoSort" type="checkbox"> Автоматическая сортировка</label>
      <button class="btn" id="farmReorder">Обновить порядок</button>
      <button class="btn" id="farmReload">Обновить список</button>
      <button class="btn" id="toggleAms" aria-pressed="true">Скрыть AMS</button>
      <label id="previewOption" hidden>Видеопотоки <select class="select" id="farmPreviewLimit" aria-label="Лимит видеопотоков"><option value="0">Выключены</option><option value="1">Один</option><option value="2">Два</option><option value="4">Четыре</option></select></label>
    </div></details>
    <button class="btn" id="farmFull">На весь экран</button>
    <button class="btn" id="historyOpen">История печати</button>
  </div>
</section>
<div class="farm-feed"><span id="farmConnection" role="status">Загрузка телеметрии…</span><span id="farmShown"></span><span id="farmPreviewInfo" hidden></span></div>
<section id="gallery" aria-label="Принтеры">
<div class="empty-models">Загрузка…</div>
</section>
<dialog id="printerEditor"><form id="printerForm"><h2>Настройки принтера</h2><label>Название <input name="name" required maxlength="100"></label><label>Модель <input name="model" required maxlength="60" value="H2S"></label><label>IPv4-адрес <input name="host" required placeholder="192.168.1.10"></label><label>Серийный номер <input name="serial" required maxlength="64"></label><label>Access Code <input name="access_code" type="password" maxlength="8" autocomplete="new-password" placeholder="8 символов"><small id="accessHint"></small></label><label class="farm-check"><input name="enabled" type="checkbox" checked> Мониторинг включён</label><label class="farm-check"><input name="camera_preview" type="checkbox" checked> Живое видео в карточке</label><p id="editorError" role="alert"></p><div class="actions"><button type="submit" class="btn btn-primary">Сохранить</button><button type="button" class="btn" id="cancelPrinter">Отмена</button></div></form></dialog>
<dialog id="cameraDialog"><div class="farm-camera-panel"><div class="farm-discovery-head"><h2 id="cameraTitle">Камера</h2><button class="btn" id="cameraClose">Закрыть</button></div><img id="cameraImage" alt="Кадр камеры" hidden><p id="cameraStatus" role="status"></p><button class="btn btn-primary" id="cameraLive">Прямой эфир</button><button class="btn" id="cameraFull">На весь экран</button><label><input type="checkbox" id="cameraAuto"> Автоматическое обновление кадров</label><button class="btn" id="cameraRefresh">Обновить кадр</button></div></dialog>
<dialog id="historyDialog" style="width:min(1100px,94vw);max-height:90dvh;overflow:auto"><div class="farm-camera-panel"><div class="farm-history-toolbar"><h2>История печати</h2><button class="btn" id="historyClose" aria-label="Закрыть" title="Закрыть">×</button><label>Период <select id="historyDays"><option value="1">24 часа</option><option value="7" selected>7 дней</option><option value="30">30 дней</option><option value="365">Год</option></select></label><button class="btn" id="historyRefresh">Обновить</button><div class="farm-view-switch"><button class="btn" id="historyStatsTab" aria-pressed="true">Статистика</button><button class="btn" id="historyJobsTab" aria-pressed="false">История заданий</button></div></div><small id="historyZone"></small><div id="historyStatsPane"><div id="historySummary" class="farm-summary"></div><p id="historyMetrics"></p><section id="historyUsage" style="margin:12px 0"></section></div><p id="historyError" role="status"></p><div id="historyJobsPane" hidden><div class="farm-history-toolbar"><input id="historySearch" placeholder="Поиск задания" aria-label="Поиск задания"><select id="historyStatus" aria-label="Статус"><option value="">Все статусы</option><option value="running">Печатает</option><option value="pause">Пауза</option><option value="finished">Завершено</option><option value="failed">Ошибка</option><option value="unknown">Итог неизвестен</option></select><select id="historySort" aria-label="Сортировка"><option value="newest">Сначала новые</option><option value="oldest">Сначала старые</option><option value="progress">По прогрессу</option><option value="duration">По длительности</option></select></div><div style="overflow:auto"><table style="width:100%;text-align:left"><thead><tr><th>Принтер</th><th>Задание</th><th>Первое наблюдение</th><th>Завершение</th><th>Наблюдаемая длительность</th><th>Статус</th><th>Прогресс</th></tr></thead><tbody id="historyRows"></tbody></table></div><div class="farm-discovery-head"><button class="btn" id="historyPrev">Назад</button><span id="historyPage"></span><button class="btn" id="historyNext">Далее</button></div></div></div></dialog></main></body></html>"""
