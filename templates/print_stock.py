"""Остатки каталога в ТЭЧ и приёмка конкретного задания с фермы."""
from html import escape
from typing import get_args

from print_receiving import ReceiptReason
from stock_config import TECH
from templates.shared import DRAWER_CSS, THEME_INIT_SCRIPT, build_drawer, inject_pwa


REASON_OPTIONS = "".join(f"<option>{escape(reason)}</option>" for reason in get_args(ReceiptReason) if reason)

RECEIPT = f"""<dialog id="receipt" aria-labelledby="receiveTitle">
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
        <label id="rememberMatch" hidden><input type="checkbox" checked> Запомнить изделие для следующих печатей</label>
        <button class="btn" type="button" id="addLine">＋ Ещё изделие</button>
      </div>
      <label id="skipFields" hidden>Почему закрываем без прихода?
        <select class="select" id="reason">
          <option value="">Выберите причину</option>
          {REASON_OPTIONS}
        </select>
      </label>
    </div>
    <div id="receiptError" role="alert"></div>
    <footer>
      <button class="btn" id="skip" type="button">Без прихода</button>
      <button class="btn btn-primary" type="submit" id="accept">Принять на склад</button>
    </footer>
    <div id="receiptOptions" role="listbox" aria-label="Изделия из каталога" hidden></div>
  </form>
</dialog>
<template id="productLine">
  <div class="product-line">
    <div class="line-tools">
      <strong class="line-state"></strong>
      <button class="btn switch-product" type="button" hidden>＋ Новое изделие</button>
    </div>
    <div class="matches" hidden></div>
    <label hidden>Название изделия<input class="input new-title" maxlength="140" placeholder="Например, держатель кабеля"></label>
    <label class="model-field">Изделие
      <input class="input model-input" role="combobox" aria-controls="receiptOptions" aria-expanded="false"
             aria-autocomplete="list" autocomplete="off" placeholder="Название, материал или №" required>
    </label>
    <label>Годных, шт.<input class="input qty" type="number" step="1" min="1" max="1000000" inputmode="numeric" placeholder="0" required></label>
    <button type="button" class="btn remove-line" aria-label="Убрать изделие">×</button>
    <div class="new-mode" hidden>
      <label>Выдача в киоске<select class="select"><option value="one">Поштучно</option><option value="kit">Комплектами</option></select></label>
      <label hidden>Шт. в комплекте<input class="input parts" type="number" step="1" min="2" max="1000000" inputmode="numeric" placeholder="2" required></label>
    </div>
    <small class="line-hint"></small>
    <div class="attach-file" hidden>
      <label><strong>＋ Загрузить 3D-модель</strong>
        <span>Необязательно · до 50 МБ</span>
        <input type="file" accept=".stl,.obj,.3mf,.step,.stp" aria-label="Загрузить 3D-модель">
      </label>
      <button type="button" class="btn remove-file" hidden>Убрать файл</button>
    </div>
  </div>
</template>
"""


def print_page(user, receive):
    sections = ''.join(f'<option value="{section}">{section.capitalize()}</option>' for section in TECH.categories)
    return inject_pwa(PAGE.replace('__THEME__', THEME_INIT_SCRIPT).replace('__CSS__', DRAWER_CSS)
                      .replace('__DRAWER__', build_drawer(user, TECH.code)).replace('__SECTIONS__', sections)
                      .replace('__RECEIPT__', RECEIPT)
                      .replace('__RECEIVE__', '' if receive else 'hidden'))


PAGE = """<!doctype html>
<html lang="ru"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>3D-модели · Склад ТЭЧ</title>
<script>__THEME__</script>
<style>__CSS__</style>
<link rel="stylesheet" href="/static/print-stock.css?v=62">
<link rel="stylesheet" href="/static/print-receipt.css?v=63">
<script type="module" src="/static/js/print-stock.js?v=63"></script>
</head><body class="print-stock">
__DRAWER__
<main class="wrap">
  <header class="header">
    <button class="burger" aria-label="Меню" onclick="toggleDrawer()">☰</button>
    <h1><a href="/uchet/tech-warehouse">Склад ТЭЧ</a> <span> / </span>3D-модели</h1>
  </header>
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
__RECEIPT__
<div class="toasts" id="toasts"></div>
</body></html>"""
