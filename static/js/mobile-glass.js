// Общий слой оформления. Киоск получает ту же версию внутри своей страницы.
(() => {
  'use strict';
  const root = document.documentElement;
  const kiosk = document.body.classList.contains('kiosk');
  const drawer = document.getElementById('drawer');
  const theme = kiosk ? document.getElementById('theme') : drawer?.querySelector('#themeLabel')?.parentElement;
  const panel = document.getElementById('glassSettings');
  if (!theme || !panel?.showModal) return;

  const {mobile, phone, solid, reduced, key, settings: prefs, paint} = window.trmkMobile;
  const nav = document.querySelector('.bottom-nav');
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
      prefs.mode = panel.querySelector('input[type=radio]:checked').value;
      if (!reduced.matches) prefs.motion = panel.querySelector('[name=motion]').checked;
      apply();
      try { localStorage.setItem(key, JSON.stringify(prefs)); }
      catch { panel.querySelector('p').textContent = 'Настройка действует до перезагрузки страницы.'; }
    });
  }

  // Только визуальный отклик. Ссылка, история и проверка несохранённых форм остаются у браузера.
  function dockFeedback(signal) {
    const links = [...nav.children];
    let resetTimer;
    function reset() {
      clearTimeout(resetTimer);
      nav.style.removeProperty('--target');
    }
    function preview(event) {
      const link = event.target.closest('a[href]');
      // У click после касания Chromium выставляет isPrimary=false даже для одного пальца.
      if ((event.type === 'pointerdown' && event.isPrimary === false) ||
          !link || link.target || link.hasAttribute('download') || event.button !== 0 ||
          event.ctrlKey || event.metaKey || event.shiftKey || event.altKey || event.defaultPrevented) return;
      nav.style.setProperty('--target', links.indexOf(link));
      clearTimeout(resetTimer);
      // После click сохраняем подсветку до перехода. Короткий таймер нужен
      // только если палец отпущен вне ссылки и click не последовал.
      if (event.type === 'pointerdown') resetTimer = setTimeout(reset, 4500);
    }
    nav.addEventListener('pointerdown', preview, {signal});
    nav.addEventListener('pointercancel', reset, {signal});
    window.addEventListener('pointerup', event => {
      if (event.isPrimary !== false && nav.style.getPropertyValue('--target')) {
        clearTimeout(resetTimer);
        resetTimer = setTimeout(reset, 120);
      }
    }, {signal});
    nav.addEventListener('click', event => {
      preview(event);
      setTimeout(() => { if (event.defaultPrevented || !document.body.classList.contains('opening-page')) reset(); }, 0);
    }, {signal});
    window.addEventListener('beforeunload', event => {
      // Обработчик формы может зарегистрироваться после подключения меню.
      setTimeout(() => {
        if (event.defaultPrevented) {
          reset();
          document.body.classList.remove('opening-page');
        }
      }, 0);
    }, {signal});
    window.addEventListener('pageshow', reset, {signal});
    window.navigation?.addEventListener('navigateerror', reset, {signal});
    signal.addEventListener('abort', reset, {once:true});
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
      panel.querySelector('[value="' + prefs.mode + '"]').checked = true;
      const check = panel.querySelector('[name=motion]');
      check.checked = prefs.motion && !reduced.matches;
      check.disabled = reduced.matches;
      panel.querySelector('p').textContent = [
        solid.matches ? 'Система ограничивает прозрачность.' : '',
        reduced.matches ? 'В системе включено уменьшение движения.' : ''
      ].join(' ').trim();
    }
    paint();
    active?.abort();
    active = null;
    if (!nav) return;
    nav.classList.remove('glass-compact');
    if (!root.hasAttribute('data-glass')) return;
    active = new AbortController();
    const signal = active.signal;
    dockFeedback(signal);
    if (!root.hasAttribute('data-still') && !root.hasAttribute('data-lite')) {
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
    // Отделяем вертикальный жест от следующего касания в окне подтверждения.
    // Кнопки, масштабирование двумя пальцами и прокрутку содержимого не перехватываем.
    head.addEventListener('touchmove', event => {
      if (!start || !event.cancelable || event.touches.length !== 1) return;
      const touch = event.touches[0];
      if (touch.clientY - start.clientY > Math.abs(touch.clientX - start.clientX)) event.preventDefault();
    }, {passive:false, signal});
    head.addEventListener('pointerup', event => {
      if (event.pointerId !== start?.pointerId || !head.hasPointerCapture(event.pointerId)) return;
      const dy = event.clientY - start.clientY;
      if (dy >= 64 && dy > Math.abs(event.clientX - start.clientX)) head.querySelector('#closeCard').click();
    }, {signal});
    head.addEventListener('lostpointercapture', () => {start = null;}, {signal});
  }

  for (const media of [mobile, phone, solid, reduced]) media.addEventListener('change', apply);
  apply();
})();
