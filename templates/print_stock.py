"""Остатки каталога в ТЭЧ и приёмка конкретного задания с фермы."""
from stock_config import TECH
from templates.shared import DRAWER_CSS, ICONS, THEME_INIT_SCRIPT, build_drawer, inject_pwa


def print_page(user, receive):
    sections = ''.join(f'<option value="{section}">{section.capitalize()}</option>' for section in TECH.categories)
    return inject_pwa(PAGE.replace('__THEME__', THEME_INIT_SCRIPT).replace('__CSS__', DRAWER_CSS)
                      .replace('__DRAWER__', build_drawer(user, TECH.code)).replace('__SECTIONS__', sections)
                      .replace('__BELL__', ICONS["bell"]).replace('__RECEIVE__', '' if receive else 'hidden'))


PAGE = """<!doctype html>
<html lang="ru"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>3D-модели · Склад ТЭЧ</title>
<script>__THEME__</script>
<style>__CSS__</style>
<link rel="stylesheet" href="/static/print-stock.css?v=1">
<script src="/static/js/print-stock.js?v=1" defer></script>
</head><body class="print-stock">
__DRAWER__
<main class="wrap">
  <header class="header">
    <button class="burger" aria-label="Меню" onclick="toggleDrawer()">☰</button>
    <h1><a href="/uchet/tech-warehouse">Склад ТЭЧ</a> <span> / </span>3D-модели</h1>
    <div id="deviceTools" __RECEIVE__>
      <button type="button" class="btn" id="printPush" disabled>__BELL__<span>Уведомления о печати</span></button>
      <button type="button" class="btn" id="testPush" hidden aria-label="Проверить доставку уведомлений">Проверить</button>
    </div>
  </header>
  <div id="deviceHint" role="status" hidden></div>
  <div class="print-line">
    <nav class="stock-tabs" aria-label="Учёт изделий">
      <button class="tab active" data-view="stock" aria-pressed="true">Остатки</button>
      <button class="tab" data-view="queue" aria-pressed="false" __RECEIVE__>К приёмке <b id="waiting">0</b></button>
      <button class="tab" data-view="history" aria-pressed="false" __RECEIVE__>Журнал</button>
    </nav>
    <form action="/uchet/tech-warehouse" method="get" id="printSection">
      <select class="select" name="category" aria-label="Раздел склада">
        <option value="all">Все разделы</option>__SECTIONS__<option value="3d" selected>3D-модели</option>
      </select>
    </form>
    <input id="printQuery" type="search" class="search" placeholder="Найти изделие…" aria-label="Поиск по названию и материалу">
    <a class="btn" href="/models">Каталог моделей</a>
  </div>
  <div id="printStatus" role="status">Загружаем остатки…</div>
  <div class="glass" id="printList" aria-busy="true"></div>
  <footer class="print-footer">
    <span id="printTotal"></span>
    <button type="button" class="btn" id="previous" hidden>Назад</button>
    <button type="button" class="btn" id="next" hidden>Далее</button>
  </footer>
</main>
<dialog id="receipt" aria-labelledby="receiveTitle">
  <form id="receiptForm">
    <header>
      <div><small id="sourcePrinter"></small><h2 id="receiveTitle">Приёмка с печати</h2></div>
      <button class="btn" type="button" id="closeReceipt" aria-label="Закрыть">×</button>
    </header>
    <div class="receipt-scroll">
      <div class="source-job"><strong id="sourceTitle"></strong><small id="sourceDate"></small></div>
      <div id="receiptResult" hidden></div>
      <div id="receiveFields">
        <div id="receiptLines"></div>
        <datalist id="products"></datalist>
        <button class="btn" type="button" id="addLine">＋ Ещё изделие</button>
      </div>
      <label id="skipFields" hidden>Почему закрываем без прихода?
        <select class="select" id="reason">
          <option value="">Выберите причину</option><option>Брак</option>
          <option>Тестовая печать</option><option>Уже учтено</option>
        </select>
      </label>
    </div>
    <div id="receiptError" role="alert"></div>
    <footer>
      <button class="btn" id="skip" type="button">Без прихода</button>
      <button class="btn btn-primary" type="submit" id="accept">Принять на склад</button>
    </footer>
  </form>
</dialog>
<template id="productLine">
  <div class="product-line">
    <label>Изделие<input class="input model-input" list="products" autocomplete="off" placeholder="Выберите или введите название" required></label>
    <label>Годных, шт.<input class="input qty" type="number" step="1" min="1" max="1000000" inputmode="numeric" placeholder="0" required></label>
    <button type="button" class="btn remove-line" aria-label="Убрать изделие">×</button>
    <small></small>
  </div>
</template>
<div class="toasts" id="toasts"></div>
</body></html>"""
