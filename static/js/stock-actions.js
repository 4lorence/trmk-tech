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
  printLabel.onclick = () => {
    const row = current();
    window.trmkLabel({
      title:tools.dataset.title, name:name(row), meta:row.dataset.category+' · '+row.dataset.unit,
      url:tools.dataset.path + '/card/' + row.dataset.ref + '/label',
      payload:{item:[name(row), row.dataset.category, row.dataset.unit]}
    });
  };
};
