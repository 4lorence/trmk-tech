"""Панель настройки остатков и одна боковая карточка на всю страницу."""
from stock_details import LEVELS, COLUMNS


def tools(state, sort, preferences, store, can_order, can_edit):
    levels = "".join(f'<option value="{k}" {"selected" if k==state else ""}>{v}</option>'
                     for k, v in LEVELS.items())
    columns = "".join(f'<label><input type="checkbox" data-field="{k}"> {v}</label>'
                      for k,v in COLUMNS.items() if k not in ("name", "balance"))
    sorts = "".join(f'<option value="{sign}{k}" {"selected" if sign+k==sort else ""}>{v} {arrow}</option>'
                    for k,v in COLUMNS.items() for sign,arrow in (("", "↑"),("-", "↓")))
    edit = "" if can_edit else "disabled"
    rename = """
          <label>Наименование<input class="input" type="text" id="cardName" maxlength="500" required></label>
          <small id="renameHint" hidden>Идёт инвентаризация. Название можно изменить в её черновике.</small>
    """ if can_edit else ""
    order = '<a id="makeOrder" class="btn btn-ghost" hidden>Создать заявку на закупку</a>' if can_order else ""
    label = '<button type="button" class="btn btn-ghost" id="cardLabel">QR-этикетка</button>' if can_edit else ""
    return f"""
    <div id="stockTools" data-key="{preferences}" data-path="{store.path}" data-title="{store.title}">
      <details id="stockFilters">
        <summary class="btn btn-ghost">Фильтры{" •" if state != "all" or sort != "name" else ""}</summary>
        <div>
        <label>Остатки<select class="select" aria-label="Фильтр остатков" name="level" form="stockSearch" onchange="this.form.requestSubmit()">{levels}</select></label>
        <label>Сортировка<select class="select" aria-label="Сортировка" name="sort" form="stockSearch" onchange="this.form.requestSubmit()">{sorts}</select></label>
        </div>
      </details>
      <details id="viewOptions"><summary class="btn btn-ghost">Вид таблицы</summary>
        <div><label><input id="dense" type="checkbox"> Компактный</label>{columns}</div>
      </details>
      <button class="btn btn-ghost" type="button" id="copyRows" disabled>Копировать выбранные</button>
    </div>
    <dialog id="stockCard" aria-labelledby="stockTitle">
      <header><span>{store.title}</span><button type="button" class="btn btn-ghost" id="closeCard" aria-label="Закрыть карточку">✕</button></header>
      <h2 id="stockTitle"></h2><p id="cardMsg" role="status"></p>
      <section id="cardBody" hidden>
        <div id="cardPhoto"></div>
        <div id="cardMeta"></div>
        <div id="cardBalance"></div>
        <div id="cardComment"></div>
        <div class="card-actions">
          <button type="button" id="copyName" class="btn btn-ghost">Копировать название</button>
          {label}
          <button type="button" id="cardIn" class="btn btn-primary" {edit}>Приход</button>
          <button type="button" id="cardOut" class="btn btn-ghost" {edit}>Расход</button>
        </div>
        <div class="card-actions">
          <button type="button" class="btn btn-ghost" id="cardNote" {edit}>Комментарий</button>
          <button type="button" class="btn btn-ghost" id="cardUpload" {edit}>Загрузить фото</button>
        </div>
        <form id="cardForm">{rename}
          <label>Минимальный остаток<input class="input" type="number" step="0.01" min="0" max="999999999999.99" id="cardMin" required {edit}></label>
          <label>Место хранения<input class="input" maxlength="120" placeholder="Например, стеллаж 3" id="cardPlace" {edit}></label>
          <small>При остатке на уровне минимума или ниже появится напоминание. Ноль отключает напоминания.</small>
          <small id="cardError" role="alert" hidden></small>
          <button class="btn btn-primary" type="submit" {edit}>Сохранить</button>
        </form>
        {order}
        <h3>Динамика остатка</h3>
        <div id="cardPlot"></div>
        <h3>Последние движения</h3>
        <ol id="cardMoves"></ol>
      </section>
    </dialog>"""
