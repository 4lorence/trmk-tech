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
      // Подтверждённый переход, его отмену и повторные касания ведёт workspace.js.
      setTimeout(() => { if (!document.body.classList.contains('opening-page')) reset(); }, 0);
    }, {signal});
    signal.addEventListener('abort', reset, {once:true});
  }

  // Высоты могут меняться при повороте, увеличении шрифта и появлении фильтров.
  // Меняем только положение закреплённых строк. Список и scrollY остаются на месте.
  function toolbar() {
    const body = document.body;
    if (!body.matches('.registry,.stock-page,.models,.akb,.admin3') || !window.ResizeObserver) return;
    const title = body.querySelector('.wrap > .header');
    const tools = body.querySelector('.stock-bar,.reg-tools,.library-tools,.akb-tools,#tab-users .ux-tools');
    if (!tools || !title) return;
    const input = tools.querySelector('#stock-q,#searchField,#modelSearch,#findUser');
    let anchor = window.scrollY, threshold = 0;
    function measure() {
      if (!phone.matches || !tools.offsetHeight || innerHeight < 500) {
        body.classList.remove('phone-bars','bars-down','scrolled','short-title');
        return;
      }
      const height = title.offsetHeight;
      const trim = input && tools.matches('.stock-bar,.reg-tools,.akb-tools') ?
        Math.max(0, input.getBoundingClientRect().top - tools.getBoundingClientRect().top - 6) : 0;
      body.style.setProperty('--title-height', height + 'px');
      body.style.setProperty('--tools-trim', trim + 'px');
      body.style.setProperty('--tools-height', tools.offsetHeight + 'px');
      threshold = height + trim + 12;
      const tall = tools.offsetHeight + height + 12 > innerHeight * .48;
      body.classList.toggle('short-title', tall);
      body.classList.toggle('phone-bars', tools.offsetHeight < innerHeight * .55);
      body.classList.toggle('scrolled', scrollY > 12);
      if (scrollY <= threshold) body.classList.remove('bars-down');
    }
    const observer = new ResizeObserver(measure);
    observer.observe(title);
    observer.observe(tools);
    window.addEventListener('resize',measure);
    tools.querySelector('.mobile-filters')?.addEventListener('click', () => {
      if (!phone.matches) return;
      requestAnimationFrame(() => {
        if (!tools.classList.contains('expanded')) return;
        measure();
        if (!body.classList.contains('phone-bars') && tools.getBoundingClientRect().top < 0)
          tools.scrollIntoView({block:'start'});
      });
    });
    window.addEventListener('scroll', () => {
      if (!phone.matches || !body.classList.contains('phone-bars')) return;
      const y = Math.max(0, scrollY);
      body.classList.toggle('scrolled', y > 12);
      if (y > threshold && Math.abs(y - anchor) < 18) return;
      body.classList.toggle('bars-down', y > threshold && y > anchor);
      anchor = y;
    }, {passive:true});
    for (const bar of [title,tools]) bar.addEventListener('focusin', e => {
      // Текстовое поле получает :focus-visible и от касания. Не сдвигаем
      // поиск под пальцем, когда открылась клавиатура.
      if (e.target !== input && e.target.matches(':focus-visible')) body.classList.remove('bars-down');
    });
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
    if (!root.hasAttribute('data-glass')) return;
    active = new AbortController();
    const signal = active.signal;
    dockFeedback(signal);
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
  if (nav) toolbar();
  apply();
})();
