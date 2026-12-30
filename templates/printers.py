"""Начальная страница мониторинга принтеров."""
from print_receiving import can_receive
from security import user_can
from templates.print_stock import RECEIPT
from templates.shared import DRAWER_CSS, ICONS, THEME_INIT_SCRIPT, build_drawer, inject_pwa


PUSH = """<button type="button" class="btn" id="printPush" aria-label="Уведомления о печати"
      aria-controls="farmPushPanel" aria-expanded="false" disabled>""" + ICONS["bell"] + """<span>Уведомления о печати</span></button>
    <div id="farmPushPanel" role="group" aria-labelledby="pushTitle" hidden>
      <strong id="pushTitle"></strong>
      <button type="button" id="closePush" aria-label="Закрыть">×</button>
      <p id="deviceHint" role="status"></p>
      <button type="button" class="btn" id="alertSettings" aria-haspopup="dialog" hidden>Настроить уведомления</button>
      <button type="button" class="btn" id="alertSnooze" hidden>Отложить на 30 минут</button>
      <button type="button" class="btn" id="testPush" hidden>Проверить</button>
      <button type="button" class="btn" id="disablePush" hidden>Отключить</button>
    </div>"""


ALERTS = """<dialog id="farmAlerts" aria-labelledby="alertTitle">
  <form id="alertForm">
    <header>
      <div><strong id="alertTitle">Уведомления фермы</strong><small>На этом устройстве</small></div>
      <button type="button" id="closeAlerts" class="btn" aria-label="Закрыть настройки">×</button>
    </header>
    <div class="alert-body">
      <label class="alert-row">Печать завершена<input type="checkbox" role="switch" id="alertFinished"></label>
      <label class="alert-row">Простой принтеров<input type="checkbox" role="switch" id="alertIdle"></label>
      <small>Первое напоминание через 5 минут простоя. При запуске печати напоминания прекратятся.</small>
      <div id="idleOptions" hidden>
        <label class="alert-row">Повторять
          <select id="alertMinutes">
            <option value="5">Каждые 5 мин</option><option value="10">Каждые 10 мин</option>
            <option value="15">Каждые 15 мин</option><option value="30">Каждые 30 мин</option>
            <option value="60">Каждый час</option>
          </select>
        </label>
        <label class="alert-row">Объединять в одну сводку<input type="checkbox" role="switch" id="alertGrouped"></label>
        <label class="alert-row">Тихие часы<input type="checkbox" role="switch" id="alertQuiet"></label>
        <div id="quietRange" hidden>
          <div><label>С <input type="time" id="quietStart" required></label>
            <label>До <input type="time" id="quietEnd" required></label></div>
          <small id="quietZone"></small>
        </div>
        <details id="alertMutes">
          <summary>Принтеры на обслуживании <span id="muteCount"></span></summary>
          <small>Можно временно отключить напоминания о простое отдельных принтеров.</small>
          <div id="muteList"></div>
        </details>
      </div>
    </div>
    <footer>
      <p role="alert" id="alertError" hidden></p>
      <button type="button" class="btn" id="cancelAlerts">Отмена</button>
      <button type="submit" class="btn btn-primary" id="saveAlerts">Сохранить</button>
    </footer>
  </form>
</dialog>"""


RECEIPT_ASSETS = """<link rel="stylesheet" href="/static/print-receipt.css?v=63">
<script type="module" src="/static/js/farm-receipts.js?v=63"></script>"""

FARM_RECEIPT = RECEIPT + """
<dialog id="farmReceiptList" aria-labelledby="farmReceiptTitle">
  <header><strong id="farmReceiptTitle">К приёмке</strong>
    <button class="btn" type="button" id="closeReceiptList" aria-label="Закрыть список">×</button></header>
  <div id="farmReceiptJobs"></div>
</dialog>
<div id="farmReceiptStatus" role="status" hidden></div>"""


def render_printers(user, queue=None):
    manage = user_can(user, "printers.manage")
    camera = user_can(user, "printers.camera")
    push = can_receive(user)
    pending = (f'<button type="button" id="farmPending" data-queue="{queue or "0:0"}" '
               'aria-haspopup="dialog" hidden>К приёмке <b></b></button>')
    return inject_pwa(PAGE.replace("__THEME__", THEME_INIT_SCRIPT)
                      .replace("__CSS__", DRAWER_CSS)
                      .replace("__MENU__", build_drawer(user, "printers"))
                      .replace("__HISTORY__", ICONS["history"])
                      .replace("__PUSH__", PUSH if push else "")
                      .replace("__ALERTS__", ALERTS if push else "")
                      .replace("__RECEIPT_ASSETS__", RECEIPT_ASSETS if push else "")
                      .replace("__RECEIPT__", FARM_RECEIPT if push else "")
                      .replace("__PENDING__", pending if push else "")
                      .replace("__PUSH_SCRIPT__", '<script defer src="/static/js/farm-push.js?v=61"></script>' if push else "")
                      .replace("__CAMERA__", "1" if camera else "0")
                      .replace("__MANAGE__", "1" if manage else "0")
                      .replace("__ADD_HIDDEN__", "" if manage else "hidden")
                      .replace("__FEED_HIDDEN__", "" if camera else "hidden"))


PAGE = """<!doctype html>
<html lang="ru"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Ферма 3D-печати · TRMK TECH</title>
<script>__THEME__</script>
<script>
// Только при открытии самой фермы. Два обычных GET идут одновременно с загрузкой
// стилей и скриптов. Решение о запуске камер по-прежнему принимает printers.js.
if (matchMedia('(max-width:760px)').matches) {
  const first = async path => {
    const controller = new AbortController();
    const timeout = setTimeout(()=>controller.abort(),15000);
    try {
      const response = await fetch('/api/printers'+path,{signal:controller.signal,cache:'no-store'});
      return response.ok ? await response.json() : null;
    } catch { return null; }
    finally { clearTimeout(timeout); }
  };
  window.trmkFarmBoot = {list:first(''), status:first('/status')};
}
</script>
<style>__CSS__</style>
<link rel="stylesheet" href="/static/models.css">
<script defer src="/static/js/printers.js?v=62"></script>
__PUSH_SCRIPT__
__RECEIPT_ASSETS__
<link rel="stylesheet" href="/static/printers.css?v=62">
</head><body class="models farm" data-manage="__MANAGE__" data-camera="__CAMERA__">
__MENU__
__ALERTS__
__RECEIPT__
<main class="wrap">
<header class="header farm-heading">
  <button class="burger" aria-label="Меню" onclick="toggleDrawer()">☰</button><h1>Ферма <span>3D-печати</span></h1>
  <div class="farm-toolbar">
    __PUSH__
    <button class="btn" id="historyOpen" aria-label="История печати" title="История печати">__HISTORY__<span class="history-title">История<span> печати</span></span></button>
    <button class="btn btn-primary" id="addPrinter" __ADD_HIDDEN__ aria-label="Добавить принтер" title="Добавить принтер">＋<span> Добавить</span></button>
  </div>
</header>
<section class="farm-overview" aria-label="Статистика фермы">
  <div id="farmSummary" class="farm-summary"></div>
  <span id="farmConnection" role="status">Загрузка…</span>
</section>
<p id="printerError" role="alert"></p><section id="discoveryResults" aria-live="polite"></section>
<section class="farm-controls" aria-label="Настройки отображения">
  <div class="farm-tools">
    <select class="select" id="farmView" aria-label="Режим отображения">
      <option value="compact">Компактный</option><option value="detail">Подробный</option>
      <option value="cameras">Камеры</option><option value="tv">Телевизор</option><option value="problems">Проблемы</option>
    </select>
    <label class="farm-sort">
      <select class="select" id="farmSort" aria-label="Сортировка принтеров">
        <option value="name">По названию</option><option value="problem">Проблемы первыми</option>
        <option value="remaining">Скоро завершатся</option><option value="progress">По готовности</option>
        <option value="idle">Свободные первыми</option><option value="manual">Вручную</option>
      </select>
      <span id="sortLabel" aria-hidden="true">По названию</span>
    </label>
    <details id="farmOptions"><summary class="btn" aria-label="Настройки" title="Настройки">
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">
        <path d="M3 7h4m6 0h8M3 17h8m6 0h4"/><circle cx="10" cy="7" r="3"/><circle cx="14" cy="17" r="3"/>
      </svg><span>Настройки</span>
    </summary><div>
      <label id="densityOption">Плотность карточек <select class="select" id="farmDensity" aria-label="Плотность карточек"><option value="small">Мелкие</option><option value="standard">Стандартные</option><option value="large">Крупные</option></select></label>
      <label id="previewOption" hidden>Камеры <select class="select" id="farmPreviewLimit" aria-label="Количество видеопотоков"><option value="all">Все</option><option value="0">Выключены</option><option value="1">Одна (экономно)</option><option value="2">Две (экономно)</option><option value="4">Четыре (экономно)</option></select></label>
      <label><input id="farmAutoSort" type="checkbox"> Автоматическая сортировка</label>
      <button class="btn" id="toggleAms" aria-pressed="true">Скрыть AMS</button>
      <button class="btn" id="farmReorder">Обновить порядок</button>
      <button class="btn" id="farmReload">Обновить список</button>
      <button class="btn" id="discoverPrinters" hidden>Найти принтеры</button>
      <button class="btn" id="farmFull">На весь экран</button>
    </div></details>
  </div>
  <div class="farm-feed">__PENDING__<span id="farmShown" hidden></span><span id="farmPreviewInfo" __FEED_HIDDEN__>Камеры: …</span></div>
</section>
<button type="button" class="btn" id="farmReturn" hidden>Вернуться к списку проблем</button>
<section id="gallery" aria-label="Принтеры">
<div class="empty-models mobile-loading" role="status">Загружаем принтеры…</div>
</section>
<dialog id="printerEditor"><form id="printerForm"><h2>Настройки принтера</h2><label>Название <input name="name" required maxlength="100"></label><label>Модель <input name="model" required maxlength="60" value="H2S"></label><label>IPv4-адрес <input name="host" required placeholder="192.168.1.10"></label><label>Серийный номер <input name="serial" required maxlength="64"></label><label>Access Code <input name="access_code" type="password" maxlength="8" autocomplete="new-password" placeholder="8 символов"><small id="accessHint"></small></label><label class="farm-check"><input name="enabled" type="checkbox" checked> Мониторинг включён</label><label class="farm-check"><input name="camera_preview" type="checkbox" checked> Живое видео в карточке</label><p id="editorError" role="alert"></p><div class="actions"><button type="submit" class="btn btn-primary">Сохранить</button><button type="button" class="btn" id="cancelPrinter">Отмена</button></div></form></dialog>
<dialog id="cameraDialog"><div class="farm-camera-panel"><div class="farm-discovery-head"><h2 id="cameraTitle">Камера</h2><button class="btn" id="cameraClose">Закрыть</button></div><img id="cameraImage" alt="Кадр камеры" hidden><p id="cameraStatus" role="status"></p><button class="btn btn-primary" id="cameraLive">Прямой эфир</button><button class="btn" id="cameraFull">На весь экран</button><label><input type="checkbox" id="cameraAuto"> Автоматическое обновление кадров</label><button class="btn" id="cameraRefresh">Обновить кадр</button></div></dialog>
<dialog id="historyDialog" style="width:min(1100px,94vw);max-height:90dvh;overflow:auto"><div class="farm-camera-panel"><div class="farm-history-toolbar"><h2>История печати</h2><button class="btn" id="historyClose" aria-label="Закрыть" title="Закрыть">×</button><label>Период <select id="historyDays"><option value="1">24 часа</option><option value="7" selected>7 дней</option><option value="30">30 дней</option><option value="365">Год</option></select></label><button class="btn" id="historyRefresh">Обновить</button><div class="farm-view-switch"><button class="btn" id="historyStatsTab" aria-pressed="true">Статистика</button><button class="btn" id="historyJobsTab" aria-pressed="false">История заданий</button></div></div><small id="historyZone"></small><div id="historyStatsPane"><div id="historySummary" class="farm-summary"></div><p id="historyMetrics"></p><section id="historyUsage" style="margin:12px 0"></section></div><p id="historyError" role="status"></p><div id="historyJobsPane" hidden><div class="farm-history-toolbar"><input id="historySearch" placeholder="Поиск задания" aria-label="Поиск задания"><select id="historyStatus" aria-label="Статус"><option value="">Все статусы</option><option value="running">Печатает</option><option value="pause">Пауза</option><option value="finished">Завершено</option><option value="failed">Ошибка</option><option value="unknown">Итог неизвестен</option></select><select id="historySort" aria-label="Сортировка"><option value="newest">Сначала новые</option><option value="oldest">Сначала старые</option><option value="progress">По прогрессу</option><option value="duration">По длительности</option></select><button class="btn" id="historyReset" hidden>Сбросить</button></div><div style="overflow:auto"><table style="width:100%;text-align:left"><thead><tr><th>Принтер</th><th>Задание</th><th>Первое наблюдение</th><th>Завершение</th><th>Наблюдаемая длительность</th><th>Статус</th><th>Прогресс</th></tr></thead><tbody id="historyRows"></tbody></table></div><div class="farm-discovery-head"><button class="btn" id="historyPrev">Назад</button><span id="historyPage"></span><button class="btn" id="historyNext">Далее</button></div></div></div></dialog></main></body></html>"""
