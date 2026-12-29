"""Библиотека файлов для печати."""
from print_receiving import can_receive
from security import user_can
from templates.shared import DRAWER_CSS, THEME_INIT_SCRIPT, build_drawer, inject_pwa


def models_page(user):
    rights = ' '.join(k for k in ('download', 'create', 'edit', 'archive') if user_can(user, 'models.' + k))
    if can_receive(user):
        rights += ' receive'
    return inject_pwa(PAGE.replace('__THEME__', THEME_INIT_SCRIPT).replace('__CSS__', DRAWER_CSS)
                      .replace('__RIGHTS__', rights).replace('__MENU__', build_drawer(user, 'models'))
                      .replace('__CREATE__', '' if user_can(user, 'models.create') else 'hidden')
                      .replace('__ARCHIVE__', '' if user_can(user, 'models.archive') else 'hidden'))


PAGE = """<!doctype html>
<html lang="ru"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>3D-модели · TRMK TECH</title>
<script>__THEME__</script>
<style>__CSS__</style>
<link rel="stylesheet" href="/static/models.css?v=60">
<link rel="stylesheet" href="/static/stock-actions.css?v=56">
<script src="/static/js/labels.js?v=56" defer></script>
<script type="module" src="/static/js/models.js?v=60"></script>
</head><body class="models" data-rights="__RIGHTS__">
__MENU__
<main class="wrap">
  <header class="header">
    <button class="burger" onclick="toggleDrawer()">☰</button>
    <h1>3D-модели</h1>
    <button class="btn btn-primary" id="newModel" __CREATE__>＋ Добавить</button>
  </header>
  <section class="library-tools" aria-label="Поиск и фильтры">
    <input class="search" type="search" id="modelSearch" aria-label="Поиск моделей" placeholder="Поиск моделей…" title="Название, тег, файл или автор">
    <button type="button" class="btn" id="showModelFilters" aria-haspopup="dialog" aria-controls="modelFilters" disabled>
      <svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M3 7h4m6 0h8M3 17h8m6 0h4"/><circle cx="10" cy="7" r="3"/><circle cx="14" cy="17" r="3"/></svg>
      Фильтры <span id="modelFilterCount" hidden></span>
    </button>
    <select class="select" id="category" aria-label="Категория"><option value="">Все категории</option></select>
    <select class="select" id="material" aria-label="Материал"><option value="">Все материалы</option></select>
    <select class="select" id="format" aria-label="Формат"><option value="">Все форматы</option></select>
    <select class="select" id="order" aria-label="Сортировка"><option>Сначала новые</option><option>По названию</option><option>По размеру</option></select>
    <div class="catalog-line">
      <button class="btn btn-ghost" id="live" aria-pressed="true">Каталог</button>
      <button class="btn btn-ghost" id="archived" __ARCHIVE__ aria-pressed="false">Архив</button>
      <button class="btn btn-ghost" id="clear" hidden>Сбросить</button>
      <small id="found" aria-live="polite"></small>
    </div>
  </section>
  <div id="productTools" hidden>
    <div id="fileFilters" role="group" aria-label="Наличие файла модели">
      <button class="btn" type="button" data-file="all" aria-pressed="true">Все изделия <b></b></button>
      <button class="btn" type="button" data-file="with" aria-pressed="false">С моделью <b></b></button>
      <button class="btn" type="button" data-file="missing" aria-pressed="false">Без модели <b></b></button>
    </div>
    <button type="button" id="missingNote" class="btn btn-ghost"><span></span> Посмотреть</button>
  </div>
  <details id="productionDrafts" hidden>
    <summary></summary>
    <div id="draftCards"></div>
  </details>
  <div id="gallery"><div class="mobile-loading" role="status">Загружаем модели…</div></div>
  <button class="btn btn-ghost" id="more" hidden>Показать ещё</button>
</main>
<dialog id="modelFilters" aria-labelledby="modelFiltersTitle">
  <header><h2 id="modelFiltersTitle">Фильтры моделей</h2>
    <button type="button" id="cancelModelFilters" class="btn btn-ghost" aria-label="Закрыть без изменений">✕</button>
  </header>
  <div id="modelChoices"></div>
  <footer>
    <button type="button" class="btn btn-ghost" id="resetModelFilters">Сбросить</button>
    <button type="button" class="btn btn-primary" id="applyModelFilters" aria-live="polite">Показать</button>
  </footer>
</dialog>
<dialog id="details" aria-labelledby="modelTitle">
  <header><h2 id="modelTitle"></h2><button class="btn btn-ghost close" aria-label="Закрыть">✕</button></header>
  <div id="modelTabs" role="group" aria-label="Информация об изделии" hidden>
    <button type="button" class="btn" aria-pressed="true" id="modelOverview" aria-controls="detailsBody">Изделие</button>
    <button type="button" class="btn" aria-pressed="false" id="modelHistory" aria-controls="productLedger">История</button>
  </div>
  <div id="detailsBody"></div>
  <section id="productLedger" aria-live="polite" hidden></section>
  <p role="alert"></p>
</dialog>
<dialog id="sheetDialog" aria-labelledby="sheetHeading">
  <form id="sheetForm">
    <h2 id="sheetHeading"></h2>
    <p id="sheetSummary"></p>
    <label id="sheetLabel">Название стола
      <input class="input" id="sheetName" required maxlength="100">
    </label>
    <p role="alert"></p>
    <div class="actions">
      <button type="button" class="btn btn-ghost" id="sheetCancel">Отмена</button>
      <button type="submit" class="btn btn-primary" id="sheetSave"></button>
    </div>
  </form>
</dialog>
<dialog id="editor" aria-labelledby="formTitle">
  <header><h2 id="formTitle"></h2><button class="btn btn-ghost close" aria-label="Отменить">✕</button></header>
  <form id="modelForm">
    <label class="file-area">Файл модели
      <input type="file" name="upload" accept=".stl,.obj,.3mf,.step,.stp">
      <small>STL и OBJ с 3D-просмотром · 3MF с обложкой, если она есть · STEP для скачивания. До 50 МБ и 1 млн треугольников.</small>
      <small id="versionHelp" hidden>Без файла обновится только карточка. При загрузке новая версия станет основной, старые останутся доступны.</small>
    </label>
    <label class="file-area">Столы 3MF
      <input type="file" name="plates" accept=".3mf" multiple>
      <small>До 16 проектов за раз, до 50 МБ каждый. <span id="plateHelp"></span></small>
      <small id="plateNames"></small>
    </label>
    <label>Название<input class="input" name="title" maxlength="140" required placeholder="Например, держатель планшета"></label>
    <div class="pair">
      <label>Категория<input class="input" name="category" list="categories" maxlength="60" placeholder="Крепления"></label>
      <label>Материал<input class="input" name="material" list="materials" maxlength="60" placeholder="PETG"></label>
    </div>
    <datalist id="categories"></datalist>
    <datalist id="materials"><option>PLA</option><option>PETG</option><option>ABS</option><option>TPU</option><option>ASA</option></datalist>
    <fieldset id="issueMode" aria-describedby="modeHint">
      <legend>Выдача в киоске</legend>
      <div>
        <label><input type="radio" name="as_set" value="0" checked>Поштучно</label>
        <label><input type="radio" name="as_set" value="1">Комплектно</label>
      </div>
      <small id="modeHint"></small>
    </fieldset>
    <label id="setField" hidden>Деталей в комплекте<input class="input" name="set_size" type="number" min="2" max="1000000" step="1" inputmode="numeric" required disabled>
      <small>Вводите изготовленные детали поштучно. Киоск выдаёт только полные комплекты.</small></label>
    <label>Теги<input name="tags" class="input" maxlength="200" placeholder="планшет, настенный, склад"></label>
    <label>Описание и параметры печати<textarea name="notes" class="input" maxlength="4000" rows="3" placeholder="Слой, заполнение, поддержки, ориентация и сборка"></textarea></label>
    <label id="changeBox" hidden>Комментарий к версии<input name="changes" class="input" maxlength="400"></label>
    <p role="alert"></p>
    <button class="btn btn-primary" type="submit">Сохранить</button>
  </form>
</dialog>
</body></html>"""
