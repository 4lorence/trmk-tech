// Общий слой оформления. Киоск получает ту же версию внутри своей страницы.
(() => {
  'use strict';
  const root = document.documentElement;
  const kiosk = document.body.classList.contains('kiosk');
  const drawer = document.getElementById('drawer');
  const theme = kiosk ? document.getElementById('theme') : drawer?.querySelector('#themeLabel')?.parentElement;
  const panel = document.getElementById('glassSettings');
  if (!theme || !panel?.showModal) return;

  const mobile = matchMedia(kiosk ? '(max-width:760px), (pointer:coarse)' :
    '(max-width:760px), (max-width:1099px) and (pointer:coarse)');
  const phone = matchMedia('(max-width:760px)');
  const solid = matchMedia('(prefers-reduced-transparency:reduce), (prefers-contrast:more), (forced-colors:active)');
  const reduced = matchMedia('(prefers-reduced-motion:reduce)');
  const nav = document.querySelector('.bottom-nav');
  const scope = kiosk ? 'kiosk.' + document.body.dataset.terminal : 'app.' + drawer.dataset.account;
  const key = 'trmk.glass.' + scope;
  const modes = ['liquid', 'matte', 'classic'];
  let choice = kiosk ? 'matte' : 'liquid';
  let motion = true;
  try {
    const saved = JSON.parse(localStorage.getItem(key));
    if (modes.includes(saved?.mode)) choice = saved.mode;
    motion = saved?.motion !== false;
  } catch { /* Оформление доступно и без постоянного хранилища. */ }

  let button, active;
  function settings() {
    button = document.createElement('button');
    button.type = 'button';
    button.className = kiosk ? 'glass-picker' : 'glass-picker drawer-theme-btn';
    button.setAttribute('aria-label', 'Оформление');
    button.setAttribute('aria-haspopup', 'dialog');
    button.title = 'Оформление';
    button.innerHTML = `<span class="drawer-icon"><svg viewBox="0 0 24 24" width="19" height="19"
      fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"
      aria-hidden="true"><path d="M2 8l10-5 10 5-10 5zM2 12l10 5 10-5M2 16l10 5 10-5"/></svg></span>`;
    if (!kiosk) button.insertAdjacentHTML('beforeend', '<span>Оформление</span>');
    theme.after(button);
    button.onclick = () => panel.showModal();
    panel.querySelector('button').onclick = () => panel.close();
    panel.addEventListener('keydown', event => {
      // Escape закрывает только настройки, оставляя открытым боковое меню.
      if (event.key === 'Escape' || event.ctrlKey || event.metaKey) event.stopPropagation();
    });
    panel.addEventListener('change', () => {
      choice = panel.querySelector('input[type=radio]:checked').value;
      if (!reduced.matches) motion = panel.querySelector('[name=motion]').checked;
      apply();
      try { localStorage.setItem(key, JSON.stringify({mode: choice, motion})); }
      catch { panel.querySelector('p').textContent = 'Настройка действует до перезагрузки страницы.'; }
    });
  }

  // Короткое движение между вкладками при обычном переходе. Не задерживаем переход.
  function moveHighlight() {
    const buttons = [...nav.children];
    const current = buttons.findIndex(el => el.classList.contains('active'));
    const last = key + '.from';
    try {
      const prev = Number(sessionStorage.getItem(last) ?? -1);
      sessionStorage.removeItem(last);
      if (Number.isInteger(prev) && buttons[prev] && current >= 0 && current !== prev) {
        const to = buttons[current];
        to.style.setProperty('--from-slot', (buttons[prev].offsetLeft - to.offsetLeft) + 'px');
        to.classList.add('glass-arrival');
        to.addEventListener('animationend', () => to.classList.remove('glass-arrival'), {once:true});
      }
    } catch {}
    nav.addEventListener('click', event => {
      if (!root.hasAttribute('data-glass') || !mobile.matches || root.hasAttribute('data-still') ||
          event.defaultPrevented || event.ctrlKey || event.metaKey || event.shiftKey ||
          !event.target.closest('a[href]')) return;
      try { sessionStorage.setItem(last, String(current)); } catch {}
    });
  }

  let anchor = 0;
  function onScroll() {
    const y = Math.max(0, window.scrollY);
    if (y > 24 && Math.abs(y - anchor) < 14) return;
    nav.classList.toggle('glass-compact', y > 70 && y > anchor);
    anchor = y;
  }
  function apply() {
    if (mobile.matches && !button) settings();
    if (button) {
      button.hidden = !mobile.matches;
      if (!mobile.matches && panel.open) panel.close();
      panel.querySelector('[value="' + choice + '"]').checked = true;
      const check = panel.querySelector('[name=motion]');
      check.checked = motion && !reduced.matches;
      check.disabled = reduced.matches;
      panel.querySelector('p').textContent = [
        solid.matches ? 'Система ограничивает прозрачность.' : '',
        reduced.matches ? 'В системе включено уменьшение движения.' : ''
      ].join(' ').trim();
    }
    const enabled = mobile.matches && choice !== 'classic' && !solid.matches;
    if (enabled) root.dataset.glass = choice;
    else delete root.dataset.glass;
    root.toggleAttribute('data-still', mobile.matches && (!motion || reduced.matches));
    root.toggleAttribute('data-solid', mobile.matches && !enabled);

    active?.abort();
    active = null;
    if (!nav) return;
    nav.classList.remove('glass-compact');
    if (!enabled) return;
    active = new AbortController();
    const signal = active.signal;
    if (!root.hasAttribute('data-still')) {
      anchor = window.scrollY;
      window.addEventListener('scroll', onScroll, {passive:true, signal});
    }
    // Закрытие карточки проходит через существующую проверку несохранённых правок.
    const head = document.querySelector('#stockCard header');
    if (!head) return;
    let start;
    head.addEventListener('pointerdown', event => {
      if (!phone.matches || event.pointerType !== 'touch' || !event.isPrimary || event.target.closest('button')) return;
      start = event;
      head.setPointerCapture(event.pointerId);
    }, {signal});
    head.addEventListener('pointerup', event => {
      if (event.pointerId !== start?.pointerId || !head.hasPointerCapture(event.pointerId)) return;
      const dy = event.clientY - start.clientY;
      if (dy >= 64 && dy > Math.abs(event.clientX - start.clientX)) head.querySelector('#closeCard').click();
    }, {signal});
    head.addEventListener('lostpointercapture', () => {start = null;}, {signal});
  }

  for (const media of [mobile, solid, reduced]) media.addEventListener('change', apply);
  apply();
  if (nav && root.hasAttribute('data-glass') && !root.hasAttribute('data-still')) moveHighlight();
})();
