// Встраивается перед содержимым страницы. Размер панели и тема известны до первого кадра.
(() => {
  const root = document.documentElement;
  const kiosk = document.body.classList.contains('kiosk');
  const key = 'trmk.glass.' + (kiosk ? 'kiosk.' + document.body.dataset.terminal :
    'app.' + document.currentScript.dataset.account);
  const mobile = matchMedia(kiosk ? '(max-width:760px), (pointer:coarse)' :
    '(max-width:760px), (max-width:1099px) and (pointer:coarse)');
  const solid = matchMedia('(prefers-reduced-transparency:reduce), (prefers-contrast:more), (forced-colors:active)');
  const reduced = matchMedia('(prefers-reduced-motion:reduce)');
  const phone = matchMedia('(max-width:760px)');
  const settings = {mode:kiosk ? 'matte' : 'liquid', motion:true};
  try {
    const saved = JSON.parse(localStorage.getItem(key));
    if (['liquid','matte','classic'].includes(saved?.mode)) settings.mode = saved.mode;
    settings.motion = saved?.motion !== false;
  } catch {}
  const lowPower = navigator.connection?.saveData || navigator.deviceMemory <= 2;
  // Если диалоги не поддерживаются, сохраняем штатные панели действий.
  if (!kiosk && typeof HTMLDialogElement !== 'undefined' && HTMLDialogElement.prototype.showModal)
    root.setAttribute('data-sheets','');
  function paint() {
    const glass = mobile.matches && settings.mode !== 'classic' && !solid.matches;
    const still = !settings.motion || reduced.matches;
    if (glass) root.dataset.glass = settings.mode;
    else delete root.dataset.glass;
    root.toggleAttribute('data-still', mobile.matches && still);
    root.toggleAttribute('data-solid', mobile.matches && !glass);
    root.toggleAttribute('data-lite', mobile.matches && !!lowPower);
  }
  // Передаём навигацию браузеру. Снимки не нужны при ограничении эффектов и на ферме.
  function checkTransition(event) {
    const transition = event.viewTransition;
    if (transition && (lowPower || !phone.matches || !root.dataset.glass || root.hasAttribute('data-still') ||
                       document.body.classList.contains('farm'))) {
      transition.ready.catch(() => {}); // skipTransition прерывает ожидание первого кадра.
      transition.skipTransition();
    }
  }
  if (!kiosk) {
    window.addEventListener('pageswap', checkTransition);
    window.addEventListener('pagereveal', checkTransition);
  }
  paint();
  window.trmkMobile = {mobile, phone, solid, reduced, key, settings, paint};
})();
