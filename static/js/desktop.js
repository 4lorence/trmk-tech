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

  // Match a small, explicit vocabulary. No arbitrary URLs, writes or remote language model.
  function commands(text) {
    const term = fold(text).replace(/\s+/g,' ').replace(/[.!?]+$/, '');
    const entries = [];
    function add(path, title, suffix = '') {
      // A section link can already include the user's last query and page.
      const link = Array.from(drawer.querySelectorAll('a.drawer-link')).find(a =>
        a.origin === location.origin && a.pathname === path);
      if (link) entries.push({link, title, href:path+suffix});
    }
    const createItem = /^(созда|добав|нов|оформ)/.test(term);
    const navigate = /^(откро[йи]|открыть|перейти|показать|покажи) /.test(term);
    if (createItem && /заяв|закуп/.test(term)) add('/registry','Создать заявку','#new');
    else if (createItem && /задач/.test(term)) add('/tasks','Создать задачу','#new');
    else if (/свободн|простаива/.test(term) && /принтер|печат/.test(term))
      add('/printers','Показать свободные принтеры','?show=idle');
    else if (navigate && /ферм/.test(term)) add('/printers','Открыть ферму 3D-печати');
    else if (navigate && /задач/.test(term)) add('/tasks','Открыть задачи');
    else if (navigate && /закупк|реестр/.test(term)) add('/registry','Открыть закупки');
    if (entries.length) return entries;
    const tech = /тэч|теч/.test(term);
    const unit = /подраздел|обычн|основн.*склад/.test(term);
    for (const [path, title, create] of [
      ['/uchet/warehouse','Склад', drawer.hasAttribute('data-create-unit')],
      ['/uchet/tech-warehouse','Склад ТЭЧ', drawer.hasAttribute('data-create-tech')]
    ]) {
      const isTech = path.includes('tech-');
      if ((tech && !isTech) || (unit && isTech)) continue;
      if (/законч|нет в наличии|нулев|пусты[хе]|отсутствующ/.test(term))
        add(path, title+' · Нет в наличии','?level=empty&category=all&once=1');
      else if (/достиг.*минимум|мало остал|заканчива|мало товар|к закупке|дефицит/.test(term))
        add(path, title+' · К закупке','?level=order&category=all&once=1');
      else if (/истори.*движ/.test(term)) add(path, title+' · История движений','?tab=moves&once=1');
      else if (/приход|добав.*позици|новая позици/.test(term) && create) add(path, title+' · Приход','#new');
      else if (navigate && /склад|тэч/.test(term) &&
               (tech || !isTech)) add(path,isTech ? 'Открыть склад ТЭЧ' : 'Открыть склад');
    }
    return entries;
  }

  function sections(signal) {
    const nav = byId('quickSections');
    const field = byId('globalSearchInput');
    if (!nav || !field) return;
    const previous = field.placeholder;
    field.placeholder = 'Поиск или команда, например «Найти кабель»';
    function populate() {
      const term = fold(field.value);
      nav.replaceChildren();
      delete field.dataset.lookup;
      delete field.dataset.command;
      if (!byId('searchScopes').value) {
        const lookup = field.value.trim().match(/^(?:найти|найди|поиск)\s+(.+)$/iu);
        const actions = lookup ? [] : commands(term);
        if (lookup) field.dataset.lookup = lookup[1].trim();
        if (actions.length) field.dataset.command = 'true';
        const choices = actions.length ? actions : Array.from(drawer.querySelectorAll('a.drawer-link[href]'),
          link => ({link, title:link.getAttribute('aria-label'), href:link.href}));
        for (const {link,title,href} of choices) {
          if (!title || (!actions.length && !fold(title).includes(term)) || link.origin !== location.origin) continue;
          const item = element('a','quick-section');
          item.href = href;
          const icon = link.querySelector('svg')?.cloneNode(true);
          if (icon) item.append(icon);
          item.append(title);
          nav.append(item);
        }
        if (nav.childElementCount) {
          const heading = element('div','quick-title');
          heading.textContent = actions.length ? 'Команды' : 'Перейти в раздел';
          const hint = element('small');
          hint.textContent = '↑ ↓ Выбор · Enter Открыть';
          heading.append(hint);
          nav.prepend(heading);
          if (!term) {
            const examples = element('div','command-examples');
            for (const sample of ['Создать заявку','Создать задачу','Показать закончившиеся товары','Свободные принтеры']) {
              if (!commands(sample).length) continue;
              const button = element('button');
              button.type = 'button';
              button.textContent = sample;
              button.onclick = () => {
                field.value = sample;
                field.focus();
                field.dispatchEvent(new Event('input',{bubbles:true}));
              };
              examples.append(button);
            }
            if (examples.childElementCount) nav.append(examples);
          }
        }
      }
      nav.hidden = !nav.childElementCount;
    }
    const modal = byId('searchModal');
    modal.addEventListener('search-open', populate, {signal});
    field.addEventListener('input', populate, {signal});
    nav.addEventListener('click', event => {
      const link = event.target.closest('a');
      if (!link || link.hash !== '#new' || link.pathname !== location.pathname ||
          event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      const button = document.querySelector('button.fab');
      if (button) {
        event.preventDefault();
        closeSearch();
        button.click();
      }
    }, {signal});
    if (modal.classList.contains('show')) field.dispatchEvent(new Event('input',{bubbles:true}));
    signal.addEventListener('abort', () => {
      field.placeholder = previous;
      delete field.dataset.lookup;
      delete field.dataset.command;
      nav.hidden = true;
      nav.replaceChildren();
      if (modal.classList.contains('show')) field.dispatchEvent(new Event('input',{bubbles:true}));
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

  function previews(signal) {
    const selector = '.stock-line .show-card, .registry tr .request-name, .models:not(.farm) .model-card';
    if (!document.querySelector('.stock-page, .registry, .models:not(.farm)')) return;
    let active, timer, request;
    const panel = element('aside','desk-preview');
    panel.hidden = true;
    panel.setAttribute('aria-hidden','true');
    document.body.append(panel);
    function cancel() {
      clearTimeout(timer);
      request?.abort();
      panel.hidden = true;
      panel.replaceChildren();
      active = null;
    }
    function preview(node) {
      if (!node.isConnected || document.querySelector('dialog[open],.modal-overlay.show,#stockContext:not([hidden])')) return;
      const anchor = node.getBoundingClientRect();
      request = new AbortController();
      const pending = request.signal;
      function show(title, lines, photo) {
        if (pending.aborted || !node.isConnected || node !== active || !node.getClientRects().length) return;
        panel.replaceChildren();
        const head = element('strong');
        head.textContent = title;
        if (photo) {
          const image = element('img');
          image.alt = '';
          image.src = photo.currentSrc || photo.src;
          panel.append(image);
        }
        panel.append(head);
        for (const text of lines.filter(Boolean)) {
          const line = element('div');
          line.textContent = text;
          panel.append(line);
        }
        if (node.matches('.show-card')) {
          const hint = element('small');
          hint.textContent = 'Действия · Правая кнопка мыши или Shift+F10';
          panel.append(hint);
        }
        panel.hidden = false;
        const x = anchor.right + panel.offsetWidth + 26 < innerWidth ?
          anchor.right + 12 : anchor.left - panel.offsetWidth - 12;
        panel.style.left = Math.max(12, Math.min(x,innerWidth-panel.offsetWidth-12))+'px';
        panel.style.top = Math.max(10, Math.min(anchor.top - 14,innerHeight-panel.offsetHeight-12))+'px';
      }
      if (node.matches('.show-card')) {
        const row = node.closest('tr');
        row.dispatchEvent(new CustomEvent('stock-preview',{bubbles:true,detail:{row,signal:pending,show}}));
      } else if (node.matches('.request-name')) {
        const cells = node.closest('tr').cells;
        const status = cells[4].querySelector('select')?.selectedOptions[0]?.text || cells[4].textContent;
        show(node.textContent,[cells[2].textContent+' · '+status, cells[5].firstElementChild.textContent,
                              cells[6].textContent.trim()==='—' ? '' : cells[6].textContent]);
      } else {
        const parts = Array.from(node.querySelectorAll('.print-counts > span'), span =>
          Array.from(span.childNodes, part => part.textContent.trim()).join(' '));
        show(node.querySelector('.caption strong').textContent,
             [node.querySelector('.caption small').textContent,parts.join(' · '),
              node.querySelector('.caption > small:last-of-type')?.textContent],node.querySelector('.model-art img'));
      }
    }
    function start(event) {
      if (event.type === 'pointerover' && event.pointerType !== 'mouse') return;
      const node = event.target.closest(selector);
      if (!node || active === node || (event.type === 'focusin' && !node.matches(':focus-visible'))) return;
      cancel();
      active = node;
      timer = setTimeout(() => preview(node), 460);
    }
    for (const type of ['pointerover','focusin']) document.addEventListener(type, start, {signal});
    for (const type of ['pointerout','focusout']) document.addEventListener(type, event => {
      if (active?.contains(event.target) && !active.contains(event.relatedTarget)) cancel();
    }, {signal});
    for (const type of ['scroll','resize','blur','pointerdown','keydown','contextmenu']) {
      window.addEventListener(type, () => { if (active) cancel(); }, {capture:true,signal});
    }
    signal.addEventListener('abort', () => { cancel(); panel.remove(); });
  }

  let state;
  function refresh() {
    state?.abort();
    if (!desktop.matches) return;
    state = new AbortController();
    sections(state.signal);
    previews(state.signal);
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
