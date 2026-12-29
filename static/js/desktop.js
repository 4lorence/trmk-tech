// Progressive desktop controls. The original filters own values and persistence.
(() => {
  'use strict';
  const byId = id => document.getElementById(id);
  const drawer = byId('drawer');
  if (!drawer) return;
  const desktop = matchMedia('(min-width: 1100px)');
  const fold = text => text.trim().toLocaleLowerCase('ru').replaceAll('ё', 'е');
  const element = (tag, cls) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    return node;
  };
  const selectValue = (field, value) => {
    if (field.disabled || field.value === value) return;
    field.value = value;
    field.dispatchEvent(new Event('change', {bubbles: true}));
  };

  function sections(signal) {
    const nav = byId('quickSections');
    const field = byId('globalSearchInput');
    if (!nav || !field) return;
    function populate() {
      const term = fold(field.value);
      nav.replaceChildren();
      if (!byId('searchScopes').value) {
        for (const link of drawer.querySelectorAll('a.drawer-link[href]')) {
          const label = link.getAttribute('aria-label');
          if (!label || !fold(label).includes(term) || link.origin !== location.origin) continue;
          const item = element('a', 'quick-section');
          item.href = link.href;
          const icon = link.querySelector('svg')?.cloneNode(true);
          if (icon) item.append(icon);
          item.append(label);
          nav.append(item);
        }
      }
      nav.hidden = !nav.childElementCount;
      if (!nav.hidden) {
        const heading = element('div', 'quick-title');
        heading.innerHTML = 'Перейти в раздел<small>↑ ↓ Выбор · Enter Открыть</small>';
        nav.prepend(heading);
      }
    }
    const modal = byId('searchModal');
    modal.addEventListener('search-open', populate, {signal});
    field.addEventListener('input', populate, {signal});
    if (modal.classList.contains('show')) populate();
    signal.addEventListener('abort', () => {
      nav.hidden = true;
      nav.replaceChildren();
    });
  }

  // Native radio groups support Tab, arrows and disabled options without a keyboard shim.
  function segments(field, signal) {
    const group = element('div', 'desk-segments');
    group.setAttribute('role', 'radiogroup');
    group.setAttribute('aria-label', field.getAttribute('aria-label'));
    const inputs = Array.from(field.options, option => {
      const label = element('label');
      const radio = element('input');
      radio.type = 'radio';
      radio.name = 'desk-' + field.id;
      radio.value = option.value;
      radio.disabled = field.disabled || option.disabled;
      radio.onchange = () => selectValue(field, radio.value);
      label.append(radio, option.text);
      group.append(label);
      return radio;
    });
    function sync() {
      for (const radio of inputs) radio.checked = radio.value === field.value;
    }
    sync();
    field.after(group);
    document.addEventListener('filters-updated', sync, {signal});
    signal.addEventListener('abort', () => group.remove());
  }

  // Keep the select as the source, including the current counts from background updates.
  function people(field, signal) {
    if (!window.HTMLDialogElement?.prototype.showModal) return;
    const trigger = element('button', 'desk-person');
    trigger.type = 'button';
    trigger.setAttribute('aria-haspopup', 'dialog');
    trigger.setAttribute('aria-controls', 'deskPeople');
    const dialog = element('dialog');
    dialog.id = 'deskPeople';
    dialog.setAttribute('aria-labelledby', 'deskPeopleTitle');
    dialog.innerHTML = '<header><h2 id="deskPeopleTitle">Заказчик</h2>' +
      '<button type="button" class="btn" aria-label="Закрыть">×</button></header>' +
      '<input type="search" class="input" placeholder="Поиск по имени" aria-label="Поиск по имени" autocomplete="off" autofocus>' +
      '<div class="desk-names"></div><p role="status" hidden>Никого не нашли. Проверьте имя.</p>';
    const query = dialog.querySelector('input');
    const results = dialog.querySelector('.desk-names');
    function list() {
      const term = fold(query.value);
      const focused = results.contains(document.activeElement) ? document.activeElement.value : null;
      const fragment = document.createDocumentFragment();
      let restore;
      for (const option of field.options) {
        if (option.disabled || !fold(option.text).includes(term)) continue;
        const button = element('button');
        button.type = 'button';
        button.value = option.value;
        button.textContent = option.text;
        if (option.selected) button.setAttribute('aria-current', 'true');
        if (focused === option.value) restore = button;
        fragment.append(button);
      }
      results.replaceChildren(fragment);
      dialog.querySelector('p').hidden = !!results.childElementCount;
      if (focused !== null) (restore || query).focus();
    }
    function sync() {
      const enabled = field.options.length > 8;
      if (!enabled && dialog.open) dialog.close();
      trigger.hidden = !enabled;
      trigger.disabled = field.disabled;
      trigger.textContent = field.selectedOptions[0]?.text || 'Все заказчики';
      trigger.title = 'Заказчик · ' + trigger.textContent;
      trigger.setAttribute('aria-label', trigger.title);
      if (dialog.open) list();
    }
    field.after(trigger);
    document.body.append(dialog);
    trigger.onclick = () => {
      query.value = '';
      list();
      dialog.showModal();
      results.scrollTop = 0;
    };
    dialog.querySelector('header button').onclick = () => dialog.close();
    dialog.onclick = event => {
      if (event.target !== dialog) return;
      const r = dialog.getBoundingClientRect();
      if (event.clientX < r.left || event.clientX > r.right || event.clientY < r.top || event.clientY > r.bottom) dialog.close();
    };
    query.oninput = () => { list(); results.scrollTop = 0; };
    dialog.onkeydown = event => {
      if (event.isComposing) return;
      if (event.target === query && event.key === 'Enter') {
        event.preventDefault();
        results.firstElementChild?.click();
      }
      if (!['ArrowDown', 'ArrowUp'].includes(event.key)) return;
      event.preventDefault();
      const next = event.key === 'ArrowDown';
      if (event.target === query) (next ? results.firstElementChild : results.lastElementChild)?.focus();
      else if (results.contains(event.target)) {
        (next ? event.target.nextElementSibling : event.target.previousElementSibling || query)?.focus();
      }
    };
    results.onclick = event => {
      const button = event.target.closest('button');
      if (!button) return;
      dialog.close();
      selectValue(field, button.value);
    };
    sync();
    document.addEventListener('filters-updated', sync, {signal});
    signal.addEventListener('abort', () => {
      dialog.close();
      dialog.remove();
      trigger.remove();
    });
  }

  function registry(signal) {
    const summary = byId('summary');
    if (!summary) return;
    const counters = {all:'totalAll', active:'totalActive', purchased:'totalBought', archived:'totalArchive'};
    const tabs = document.querySelectorAll('.reg-tools [data-filter]');
    function totals() {
      for (const tab of tabs) tab.dataset.total = byId(counters[tab.dataset.filter]).textContent;
    }
    totals();
    document.addEventListener('filters-updated', totals, {signal});
    signal.addEventListener('abort', () => {
      for (const tab of tabs) delete tab.dataset.total;
    });
    if (byId('personFilter')) people(byId('personFilter'), signal);
  }

  let state;
  function refresh() {
    state?.abort();
    if (!desktop.matches) return;
    state = new AbortController();
    sections(state.signal);
    // Keep creation away from the delete action on the last visible task.
    const addTask = document.querySelector('.tasks-page .fab');
    if (addTask) {
      const slot = document.createComment('mobile task action');
      addTask.before(slot);
      document.querySelector('.tasks-page .header').append(addTask);
      state.signal.addEventListener('abort', () => slot.replaceWith(addTask));
    }
    for (const id of ['taskFilter', 'akbStock']) {
      if (byId(id)) segments(byId(id), state.signal);
    }
    if (document.body.classList.contains('registry')) registry(state.signal);
  }
  desktop.addEventListener('change', refresh);
  refresh();
})();
