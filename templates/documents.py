"""Шаблон страницы Документы."""


def build_section_menu(can_delete=False) -> str:
    def opt(key, label):
        return f'<option value="{key}">{label}</option>'

    html = '<select class="select" id="docSection" aria-label="Раздел документов">'

    html += '<optgroup label="Документы ВТО">'
    html += opt("vto_8", "Книга форма № 8")
    html += opt("vto_10", "Книга форма № 10")
    html += opt("vto_18", "Книга форма № 18")
    html += opt("vto_25_1", "Книга № 25 (Таблица №1)")
    html += opt("vto_25_2", "Книга № 25 (Таблица №2)")
    html += '</optgroup>'

    html += '<optgroup label="Документы по гуманитарке">'
    html += opt("hum_req_bps", "Требование-накладная по БпС")
    html += opt("hum_act_izg", "Акты изготовления")
    html += opt("hum_act_ust", "Акты установки")
    html += opt("hum_act_spis_izg", "Акты списания изготовления")
    html += opt("hum_act_spis_ust", "Акты списания установки")
    html += opt("hum_act_spis_mat", "Акты списания материалов")
    html += '</optgroup>'

    html += '<optgroup label="Документы по 31.40">'
    html += opt("3140_cheki", "Чеки")
    html += opt("3140_req_bps", "Требование-накладная по БпС")
    html += opt("3140_act_izg", "Акты изготовления")
    html += opt("3140_act_ust", "Акты установки")
    html += opt("3140_act_spis_izg", "Акты списания изготовления")
    html += opt("3140_act_spis_ust", "Акты списания установки")
    html += opt("3140_act_spis_3140", "Акты списания по 31.40")
    html += '</optgroup>'

    html += '<optgroup label="Требование-накладная">'
    html += opt("req_bps", "Требование-накладная (Сканы)")
    html += opt("req_fpv", "Рота FPV")
    html += opt("req_ru", "Рота Р.У.")
    html += opt("req_log", "Рота логистики")
    html += opt("req_ext", "По внешней передаче")
    html += '</optgroup>'

    html += '<optgroup label="Прочее">'
    html += opt("avans", "Авансовый отчет")
    html += opt("prikazy", "Выписки из приказов")
    html += '</optgroup>'

    html += '<optgroup label="Быстрый доступ">'
    for key, label in (("favorites", "Избранное"), ("recent", "Недавние"), ("trash", "Корзина файлов"),
                       ("due-late", "Просрочено"), ("due-soon", "Ближайшие 3 дня")):
        html += opt(key, label)
        if key == "trash" and can_delete:
            html += opt("row-trash", "Удалённые строки · 30 дней")
    html += '</optgroup></select>'
    return html

DOCUMENTS_HTML = r"""<!DOCTYPE html>
<html lang="ru"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<meta name="theme-color" content="#09090b"><title>Документы</title>
<script>__THEME_INIT__</script>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:var(--font-sans);color:var(--text-primary);background:var(--bg-base);padding:20px 14px 80px;}
__DRAWER_CSS__
</style>
<link rel="stylesheet" href="/static/documents.css">
<script src="/static/js/documents.js?v=53" defer></script>
</head>
<body class="documents" data-account="__ACCOUNT__" data-edit="__CAN_EDIT__" data-upload="__CAN_UPLOAD__" data-delete="__CAN_DELETE__">
__DRAWER_HTML__
<div class="toasts" id="toasts"></div>
<div class="wrap">
  <div class="header">
    <button class="burger" onclick="toggleDrawer()">☰</button>
    <h1>Документы</h1>
    <span id="docGroup" data-action-context></span>
    <div class="doc-buttons" id="docActions" data-actions="Документы">
      <button class="btn btn-primary" id="addRow" hidden><span class="wide-label">＋ Добавить строку</span><span class="phone-label">＋ Строка</span></button>
      <button class="btn btn-ghost" id="editSchema" data-secondary hidden>Столбцы</button>
      <button class="btn btn-primary" id="upload" hidden><span class="wide-label">↑ Загрузить файлы</span><span class="phone-label">Загрузить файл</span></button>
      <button class="btn btn-ghost" id="camera" hidden>Сделать фото</button>
      <input id="fileInput" type="file" multiple accept=".jpg,.jpeg,.png,.webp,.pdf,.doc,.docx,.xls,.xlsx" hidden>
      <input id="cameraInput" type="file" accept="image/*" capture="environment" hidden>
    </div>
  </div>
  <div class="doc-tools">
    <button class="btn btn-ghost" id="treeToggle" aria-controls="docTree">☰ Разделы</button>
    __SECTION_MENU__
    <input type="search" class="search" id="docSearch" aria-label="Поиск в текущем разделе" placeholder="Поиск по таблице…">
    <select class="select" id="fileType" aria-label="Тип файла" hidden>
      <option value="">Все форматы</option><option value="image">Изображения</option>
      <option value="pdf">PDF</option><option value="word">Word</option><option value="excel">Excel</option>
    </select>
    <button class="btn btn-ghost" id="docReset" hidden>Сбросить</button>
    <button class="btn btn-ghost" id="docView" hidden>Список</button>
    <button class="btn btn-ghost" id="docFocus" aria-pressed="false" aria-label="Развернуть" title="Развернуть">
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6"/></svg>
    </button>
  </div>
  <div id="phoneUploads"></div>
  <dialog class="editor-sheet" id="sectionPicker" aria-labelledby="sectionPickerTitle">
    <div class="sheet-heading"><h3 id="sectionPickerTitle">Разделы документов</h3>
      <button class="sheet-x" aria-label="Закрыть" autofocus>×</button></div>
    <input type="search" class="input" id="sectionFilter" aria-label="Поиск раздела" placeholder="Найти раздел или папку">
    <p id="noSection" role="status" hidden>Ничего не найдено</p>
  </dialog>
  <div id="docWorkspace">
    <nav id="docTree" aria-label="Разделы документов" hidden></nav>
    <div id="docCenter">
      <div id="sheetBar" data-secondary hidden>
        <button id="undoCell" class="btn btn-ghost" disabled>↶ Отменить</button>
        <button id="cellHistory" class="btn btn-ghost">История ячейки</button>
        <button id="pinCell" class="btn btn-ghost">Закрепить</button>
        <select id="searchColumn" class="select" aria-label="Искать в столбце"></select>
        <button class="btn btn-ghost" id="excel">Excel</button>
        <button class="btn btn-ghost" id="exportPdf">PDF</button>
        <button class="btn btn-ghost" id="printDocs">Печать</button>
      </div>
      <div id="folderBar" hidden></div>
      <main class="table-wrap" id="mainContent" aria-label="Содержимое раздела"><div class="mobile-loading" role="status">Загружаем документы…</div></main>
    </div>
    <aside id="docInfo" hidden><button class="btn btn-ghost" id="closeInfo" aria-label="Закрыть свойства">✕</button><div id="infoBody"></div></aside>
  </div>
  <dialog id="docPreview">
    <div class="preview-tools">
      <b id="previewName"></b>
      <button class="btn btn-ghost" id="prevPdf" aria-label="Предыдущая страница">‹</button>
      <span id="pdfCount"></span>
      <button class="btn btn-ghost" id="nextPdf" aria-label="Следующая страница">›</button>
      <button class="btn btn-ghost" id="zoomOut" aria-label="Уменьшить">−</button>
      <button class="btn btn-ghost" id="zoomIn" aria-label="Увеличить">＋</button>
      <button class="btn btn-ghost" id="rotate" aria-label="Повернуть">↻</button>
      <button class="btn btn-ghost" id="closePreview" aria-label="Закрыть просмотр">✕</button>
    </div>
    <div id="previewArea"></div>
  </dialog>
  <footer class="doc-footer">
    <span id="docCount" role="status"></span>
    <span id="saveState" role="status"></span>
    <button class="btn btn-ghost" id="retrySave" hidden>Повторить сохранение</button>
    <button class="btn btn-ghost" id="resetWidths" data-secondary hidden>Сбросить ширину</button>
  </footer>
</div>

<div id="schemaModal" class="modal-overlay editor-sheet">
  <div class="modal" role="dialog" aria-modal="true" aria-labelledby="schemaTitle">
    <div class="sheet-heading"><h3 id="schemaTitle">Настройка столбцов</h3>
      <button type="button" class="sheet-x" aria-label="Закрыть">×</button></div>
    <div class="sheet-scroll">
    <p>Изменения применятся для всех пользователей. Ширину можно указать в пикселях или процентах.</p>
    <div id="schemaCols"></div>
    <button class="btn btn-ghost" id="newColumn">＋ Добавить столбец</button>
    </div>
    <div class="modal-btns">
      <button class="btn btn-ghost" id="cancelSchema">Отмена</button>
      <button class="btn btn-primary" id="saveSchema">Сохранить</button>
    </div>
  </div>
</div>

</body></html>"""
