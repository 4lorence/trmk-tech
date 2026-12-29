'use strict';
// Используем те же карточку, формы движений, проверки и подтверждение удаления.
window.trmkStockActions = ({table, tools, name, open, current, movement, copyText, request, fmt}) => {
  const byId = id => document.getElementById(id);
  const desktop = matchMedia('(min-width:1100px)');
  const menu = document.createElement('div');
  menu.id = 'stockContext';
  menu.hidden = true;
  menu.setAttribute('role','menu');
  document.body.append(menu);
  let owner;
  function hide(focus = false) {
    if (menu.hidden) return;
    menu.hidden = true;
    menu.replaceChildren();
    if (focus) owner.focus({preventScroll:true});
  }
  function show(row, x, y) {
    if (!desktop.matches || document.querySelector('dialog[open],.modal-overlay.show')) return;
    hide();
    owner = row.querySelector('.show-card');
    const remove = row.querySelector('.row-del');
    const title = document.createElement('strong');
    title.textContent = name(row);
    menu.setAttribute('aria-label', name(row));
    menu.append(title);
    function choice(text, action, kind = '') {
      const button = document.createElement('button');
      button.type = 'button';
      button.tabIndex = -1;
      button.setAttribute('role','menuitem');
      button.className = kind;
      button.textContent = text;
      button.onclick = () => {
        hide(true);
        if (row.isConnected) action();
      };
      menu.append(button);
    }
    choice('Открыть карточку', () => open(row));
    if (row.querySelector('.row-arrow-btn')) {
      choice('Редактировать', () => open(row, 'edit'));
      choice('Приход', () => movement('in', row));
      if (Number(row.dataset.balance) > 0) choice('Расход', () => movement('out', row));
    }
    choice('История движений', () => open(row, 'history'));
    choice('Копировать название', () => copyText(name(row)));
    if (byId('makeOrder')) choice('Создать заявку', () => open(row,'order'));
    if (byId('cardLabel')) choice('QR-этикетка', () => open(row,'label'));
    if (remove) choice('Удалить наименование', () => remove.click(), 'destructive');

    menu.hidden = false;
    menu.style.left = Math.max(8, Math.min(x, innerWidth - menu.offsetWidth - 14)) + 'px';
    menu.style.top = Math.max(8, Math.min(y, innerHeight - menu.offsetHeight - 14)) + 'px';
    menu.querySelector('button').focus({preventScroll:true});
  }
  table.addEventListener('contextmenu', event => {
    const row = event.target.closest('.stock-line');
    if (!row || !desktop.matches || event.shiftKey || event.pointerType === 'touch' ||
        event.target.closest('input,select,textarea,a,form,details,button:not(.show-card)')) return;
    event.preventDefault();
    show(row, event.clientX, event.clientY);
  });
  table.addEventListener('keydown', event => {
    if (!desktop.matches || !event.target.matches('.show-card')) return;
    if (event.key === 'ContextMenu' || (event.shiftKey && event.key === 'F10')) {
      event.preventDefault();
      const bounds = event.target.getBoundingClientRect();
      show(event.target.closest('tr'), bounds.left, bounds.bottom);
    }
  });
  menu.onkeydown = event => {
    const buttons = Array.from(menu.querySelectorAll('button'));
    const index = buttons.indexOf(document.activeElement);
    const targets = {ArrowUp:(index+buttons.length-1)%buttons.length, ArrowDown:(index+1)%buttons.length,
                     Home:0, End:buttons.length-1};
    if (event.key === 'Escape' || event.key === 'Tab') {
      event.stopPropagation();
      if (event.key === 'Escape') event.preventDefault();
      hide(true);
    } else if (Object.hasOwn(targets,event.key)) {
      event.preventDefault();
      buttons[targets[event.key]].focus();
    }
  };
  for (const type of ['pointerdown','focusin','scroll']) {
    document.addEventListener(type, event => {
      if (!menu.hidden && !menu.contains(event.target)) hide();
    }, true);
  }
  window.addEventListener('resize', () => hide());
  window.addEventListener('blur', () => hide());

  table.addEventListener('stock-preview', async event => {
    const {row, signal, show} = event.detail;
    try {
      const data = await request(row, {signal});
      if (data.name !== name(row)) return;
      const last = data.moves[0];
      const delta = last && (last.operation === 'in' ? '+' : '−') + fmt(last.qty);
      show(name(row), [
        [row.dataset.category, data.location].filter(Boolean).join(' · '),
        'Остаток ' + fmt(data.balance) + ' ' + row.dataset.unit,
        row.querySelector('.position-note').textContent,
        last && 'Последнее движение · ' + [last.stamp, delta + ' ' + row.dataset.unit, last.user_name].filter(Boolean).join(' · ')
      ], row.querySelector('.stock-extras img'));
    } catch { /* Карточка остаётся доступной обычным кликом. */ }
  });

  const printLabel = byId('cardLabel');
  if (!printLabel) return;
  const dialog = document.createElement('dialog');
  dialog.id = 'stockLabel';
  dialog.setAttribute('aria-labelledby','labelTitle');
  dialog.innerHTML = '<header><h2 id="labelTitle">QR-этикетка</h2><button class="btn" aria-label="Закрыть" type="button">×</button></header>' +
    '<p role="status"></p><section hidden><article><small></small><strong></strong><div></div><span></span></article>' +
    '<p>По коду откроется карточка. Для просмотра нужен доступ к этому складу.</p>' +
    '<footer><a class="btn" target="_blank" rel="noopener">Открыть ссылку</a>' +
    '<button class="btn btn-primary" type="button">Печать</button></footer></section>';
  document.body.append(dialog);
  dialog.querySelector('header button').onclick = () => dialog.close();
  dialog.querySelector('footer button').onclick = () => window.print();
  const status = dialog.querySelector('[role=status]');
  const section = dialog.querySelector('section');
  let generation = 0;
  dialog.onclose = () => { generation++; };
  printLabel.onclick = async () => {
    if (dialog.open) return;
    const row = current();
    const id = ++generation;
    section.hidden = true;
    status.textContent = 'Готовим этикетку…';
    dialog.showModal();
    try {
      const response = await fetch(tools.dataset.path + '/card/' + row.dataset.ref + '/label', {
        method:'POST', headers:{'Content-Type':'application/json'},
        body:JSON.stringify({item:[name(row), row.dataset.category, row.dataset.unit]})
      });
      const result = await response.json();
      if (generation !== id || !dialog.open) return;
      if (!response.ok) throw Error(result.detail || 'Не удалось создать этикетку.');
      const link = new URL(result.url);
      if (link.origin !== location.origin) throw Error('Адрес этикетки не совпадает с адресом сайта.');
      const size = result.matrix.length + 8;
      const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
      svg.setAttribute('viewBox','0 0 '+size+' '+size);
      svg.setAttribute('shape-rendering','crispEdges');
      svg.setAttribute('aria-label','QR-код позиции');
      svg.setAttribute('role','img');
      const path = document.createElementNS(svg.namespaceURI,'path');
      let d = '';
      result.matrix.forEach((line,y) => {
        for (const run of line.matchAll(/1+/g)) {
          d += 'M'+(run.index+4)+' '+(y+4)+'h'+run[0].length+'v1h-'+run[0].length+'z';
        }
      });
      path.setAttribute('d',d);
      path.setAttribute('fill','#000');
      svg.append(path);
      section.querySelector('div').replaceChildren(svg);
      section.querySelector('small').textContent = tools.dataset.title;
      section.querySelector('strong').textContent = name(row);
      section.querySelector('span').textContent = row.dataset.category+' · '+row.dataset.unit;
      section.querySelector('a').href = link.href;
      section.hidden = false;
      status.textContent = '';
    } catch (error) {
      if (generation === id) status.textContent = error.message || 'Проверьте соединение и повторите попытку.';
    }
  };
};
