// Настройки хранят только ключи разрешённых блоков и размеры. Данные и права приходят с сервера.
(() => {
  'use strict';
  const page = document.querySelector('.overview');
  const account = document.getElementById('drawer')?.dataset.account;
  if (!page || !account) return;
  const screen = matchMedia('(min-width:1100px)');
  const key = 'trmk.board.2.' + account;
  const node = (tag, text, cls) => {
    const el = document.createElement(tag);
    if (text) el.textContent = text;
    if (cls) el.className = cls;
    return el;
  };
  const button = (text, cls) => {
    const el = node('button', text, cls);
    el.type = 'button';
    return el;
  };
  const widgets = new Map(), actions = new Map();
  const welcome = page.querySelector('.welcome');
  const settings = button('Настроить', 'board-settings');
  settings.setAttribute('aria-haspopup','dialog');
  const grid = node('div', '', 'personal-grid');
  const pins = node('nav', '', 'board-pins');
  pins.setAttribute('aria-label', 'Закреплённые действия');
  const dialog = node('dialog');
  dialog.id = 'boardEditor';
  dialog.setAttribute('aria-labelledby','boardTitle');
  dialog.innerHTML = '<header><h2 id="boardTitle">Настроить главную</h2>' +
    '<p>Перетаскивайте блоки или используйте стрелки. Снимите отметку, чтобы скрыть блок.</p></header>' +
    '<div class="board-fields"><section><h3>Блоки и ширина</h3><div id="boardList"></div></section>' +
    '<section><h3>Закрепить сверху</h3><div id="boardChoices"></div></section></div>' +
    '<p role="alert"></p><footer><button type="button" class="btn btn-ghost">По умолчанию</button>' +
    '<small>Для вашей учётной записи в этом браузере</small>' +
    '<button type="button" class="btn">Отмена</button><button type="button" class="btn btn-primary">Сохранить</button></footer>';
  const list = dialog.querySelector('#boardList');
  const choices = dialog.querySelector('#boardChoices');
  const error = dialog.querySelector('[role=alert]');
  const [reset, cancel, save] = dialog.querySelectorAll('footer button');

  // Use the original nodes so charts, links and accessibility labels stay intact on narrow screens.
  function register(el, id, label, width, optional = false) {
    const slot = document.createComment(id);
    if (!optional) el.before(slot);
    widgets.set(id, {el, label, width, optional, slot});
  }
  const slug = el => el.pathname.split('/').pop();
  for (const el of page.querySelectorAll('.metric')) {
    register(el, 'total-' + slug(el), el.querySelector('.metric-label').textContent.trim(), 1);
  }
  for (const el of page.querySelectorAll('.hub,.breakdown')) {
    const type = ['attention','quick','jumps'].find(id => el.classList.contains(id));
    register(el, type || 'chart-' + slug(el), el.querySelector('h2').firstChild.textContent.trim(), type === 'jumps' ? 4 : 2);
  }
  for (const el of page.querySelector('#boardExtras').content.querySelectorAll('[data-widget]')) {
    register(el, el.dataset.widget, el.querySelector('h2').firstChild.textContent.trim(), 2, true);
  }
  for (const el of document.querySelectorAll('.overview .quick a, #drawer a.drawer-link')) {
    if (el.pathname === '/' || el.origin !== location.origin) continue;
    const prefix = el.hash === '#new' ? 'new-' : el.hash.startsWith('#count-') ? 'resume-' : 'go-';
    actions.set(prefix + slug(el), {link:el, label:el.getAttribute('aria-label') || el.textContent.trim()});
  }

  function load() {
    try { return JSON.parse(localStorage.getItem(key)) || {}; } catch { return {}; }
  }
  function layout(data) {
    const remaining = new Map(widgets), result = [];
    function add(id, width, visible) {
      const item = remaining.get(id);
      if (!item) return;
      remaining.delete(id);
      const sizes = item.width === 1 ? [1,2,4] : [2,4];
      result.push({...item, id, sizes, width:sizes.includes(width) ? width : item.width,
        visible:typeof visible === 'boolean' ? visible : !item.optional});
    }
    if (Array.isArray(data.blocks)) {
      for (const entry of data.blocks) if (entry) add(entry.id, entry.width, entry.visible);
    }
    for (const id of remaining.keys()) add(id);
    return result;
  }

  let observer, dispose;
  function restore() {
    observer?.disconnect();
    dispose?.();
    grid.remove();
    pins.remove();
    page.classList.remove('personal');
    for (const {el,slot,optional} of widgets.values()) {
      if (!optional) slot.after(el);
    }
    grid.replaceChildren();
    pins.replaceChildren();
  }
  function render() {
    restore();
    if (!screen.matches) {
      if (dialog.open) dialog.close();
      settings.remove();
      dialog.remove();
      return;
    }
    welcome.append(settings);
    document.body.append(dialog);
    const data = load();
    if (Array.isArray(data.pins)) {
      for (const [id, {link, label}] of actions) {
        if (!data.pins.includes(id)) continue;
        const pin = node('a');
        pin.href = link.href;
        const icon = link.querySelector('svg');
        if (icon) pin.append(icon.cloneNode(true));
        pin.append(label);
        pins.append(pin);
      }
    }
    const items = layout(data);
    if (Array.isArray(data.blocks) && items.some(item => item.visible)) {
      for (const {el,visible,width} of items) {
        if (!visible) { el.remove(); continue; }
        el.style.setProperty('--board-span', width);
        grid.append(el);
      }
      page.classList.add('personal');
      welcome.after(grid);
    }
    if (pins.childElementCount) welcome.after(pins);
    const farm = grid.querySelector('[data-widget=farm]');
    if (farm && farm.querySelector('[data-printer]')) watch(farm);
  }

  function check(text, active) {
    const label = node('label');
    const input = node('input');
    input.type = 'checkbox';
    input.checked = active;
    label.append(input, text);
    return label;
  }
  function edit(data) {
    list.replaceChildren();
    choices.replaceChildren();
    error.textContent = '';
    for (const item of layout(data)) {
      const row = node('div', '', 'board-row');
      row.draggable = true;
      row.dataset.id = item.id;
      const grip = node('span','⠿');
      grip.setAttribute('aria-hidden','true');
      row.append(grip, check(item.label, item.visible));
      const size = node('div','','board-width');
      size.setAttribute('role','group');
      size.setAttribute('aria-label','Ширина · ' + item.label);
      for (const width of item.sizes) {
        const part = button(({1:'¼',2:'½',4:'Вся'})[width]);
        part.dataset.width = width;
        part.setAttribute('aria-pressed',String(item.width === width));
        part.onclick = () => {
          for (const el of size.children) el.setAttribute('aria-pressed',String(el === part));
          row.querySelector('input').checked = true;
        };
        size.append(part);
      }
      row.append(size);
      for (const up of [true,false]) {
        const shift = button(up ? '↑' : '↓');
        const text = (up ? 'Выше' : 'Ниже') + ' · ' + item.label;
        shift.setAttribute('aria-label', text);
        shift.title = text;
        shift.onclick = () => {
          if (up) row.previousElementSibling?.before(row);
          else row.nextElementSibling?.after(row);
          shift.focus();
        };
        row.append(shift);
      }
      list.append(row);
    }
    for (const [id, {label}] of actions) {
      const line = check(label, Array.isArray(data.pins) && data.pins.includes(id));
      line.querySelector('input').value = id;
      choices.append(line);
    }
  }
  let drag;
  list.ondragstart = event => {
    drag = event.target.closest('.board-row');
    if (!drag) return;
    event.dataTransfer.effectAllowed = 'move';
    event.dataTransfer.setData('text/plain',drag.dataset.id);
    drag.classList.add('dragging');
  };
  list.ondragover = event => {
    if (!drag) return;
    event.preventDefault();
    const row = event.target.closest('.board-row');
    if (!row || row === drag) return;
    if (drag.compareDocumentPosition(row) & Node.DOCUMENT_POSITION_FOLLOWING) row.after(drag);
    else row.before(drag);
  };
  list.ondrop = event => { if (drag) event.preventDefault(); };
  list.ondragend = () => { drag?.classList.remove('dragging'); drag = null; };

  settings.onclick = () => {
    edit(load());
    dialog.showModal();
    dialog.querySelector('.board-fields').scrollTop = 0;
  };
  cancel.onclick = () => dialog.close();
  reset.onclick = () => edit({});
  save.onclick = () => {
    const blocks = Array.from(list.children, row => ({
      id:row.dataset.id, visible:row.querySelector('input').checked,
      width:Number(row.querySelector('[aria-pressed=true]').dataset.width)
    }));
    if (blocks.length && !blocks.some(b => b.visible)) {
      error.textContent = 'Оставьте хотя бы один блок на главной.';
      return;
    }
    const selected = Array.from(choices.querySelectorAll('input:checked'), el => el.value);
    const defaults = layout({}).every((item,i) => item.id === blocks[i].id &&
      item.visible === blocks[i].visible && item.width === blocks[i].width);
    try {
      if (defaults && !selected.length) localStorage.removeItem(key);
      else localStorage.setItem(key,JSON.stringify({pins:selected,blocks:defaults ? null : blocks}));
    } catch {
      error.textContent = 'Браузер не разрешил сохранить настройки.';
      return;
    }
    dialog.close();
    render();
    settings.focus({preventScroll:true});
  };

  function watch(farm) {
    const rows = [...farm.querySelectorAll('[data-printer]')];
    const jobs = {RUNNING:'Печатает',PAUSE:'Пауза',FINISH:'Завершено',FAILED:'Ошибка печати',
      IDLE:'Свободен',PREPARE:'Подготовка',SLICING:'Подготовка'};
    const states = {disabled:'Отключён',not_configured:'Не настроен',connecting:'Подключение',
      waiting:'Ожидание данных',offline:'Не в сети',connection_error:'Нет связи',configuration_error:'Ошибка настройки'};
    let active = false, timer, controller;
    async function update() {
      const request = controller = new AbortController();
      const timeout = setTimeout(() => request.abort(), 9500);
      let data;
      try {
        const res = await fetch('/api/printers/status', {cache:'no-store',signal:request.signal});
        if (res.ok) data = await res.json();
      } catch { /* Show an unavailable status, never an old successful reading. */ }
      finally { clearTimeout(timeout); }
      if (request !== controller) return;
      for (const row of rows) {
        const s = data?.[row.dataset.printer];
        const connected = s?.status === 'connected';
        const issue = connected && (s.gcode_state === 'FAILED' || Number(s.print_error || 0) !== 0);
        const info = row.querySelector('small');
        info.textContent = issue ? 'Ошибка печати' : connected ? jobs[s.gcode_state] || 'В сети'
          : states[s?.status] || 'Нет данных';
        info.dataset.live = String(connected && !issue);
      }
      timer = setTimeout(update,20000);
    }
    function stop() {
      clearTimeout(timer);
      controller?.abort();
      controller = null;
    }
    function sync() {
      stop();
      if (active && !document.hidden) update();
    }
    dispose = () => {
      stop();
      document.removeEventListener('visibilitychange',sync);
      for (const el of rows) if (el.querySelector('button')) el.querySelector('button').onclick = null;
      if (camera.open) camera.close();
      camera.remove();
    };
    observer = new IntersectionObserver(([entry]) => { active = entry.isIntersecting; sync(); });
    observer.observe(farm);
    document.addEventListener('visibilitychange',sync);
    const camera = node('dialog');
    camera.id = 'boardCamera';
    camera.setAttribute('aria-labelledby','shotName');
    camera.innerHTML = '<h2 id="shotName"></h2><p role="status"></p><img hidden alt="Кадр с камеры принтера">' +
      '<footer><a class="btn" href="/printers">Открыть ферму</a><button type="button" class="btn">Обновить кадр</button>' +
      '<button type="button" class="btn btn-primary">Закрыть</button></footer>';
    const [refresh, close] = camera.querySelectorAll('button');
    const frame = camera.querySelector('img');
    const status = camera.querySelector('p');
    close.onclick = () => camera.close();
    camera.onclose = () => frame.removeAttribute('src');
    frame.onload = () => {
      frame.hidden = false;
      refresh.disabled = false;
      status.textContent = 'Кадр получен в ' + new Date().toLocaleTimeString('ru-RU');
    };
    frame.onerror = () => {
      refresh.disabled = false;
      status.textContent = 'Камера сейчас недоступна.';
    };
    function snapshot(row) {
      refresh.disabled = true;
      frame.hidden = true;
      status.textContent = 'Запрашиваем кадр…';
      frame.src = '/api/printers/' + row.dataset.printer + '/camera';
    }
    for (const row of rows) {
      const shot = row.querySelector('button');
      if (!shot) continue;
      shot.onclick = () => {
        camera.querySelector('h2').textContent = row.querySelector('strong').textContent;
        refresh.onclick = () => snapshot(row);
        document.body.append(camera);
        camera.showModal();
        snapshot(row);
      };
    }
  }
  screen.addEventListener('change', render);
  render();
})();
