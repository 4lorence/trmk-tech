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
  // Пока идёт запрос, показываем последний счётчик этой вкладки и учётной записи.
  // Ключ входит в область workUI, которая очищается при выходе.
  const account = Number(document.currentScript.dataset.account);
  function dockBadge(unread) {
    if (!account || kiosk) return;
    const key = 'trmk.view.' + account + '.unread';
    const badge = document.querySelector('.bottom-nav .notice-badge');
    if (!badge) return;
    if (unread === undefined) {
      try {
        const saved = JSON.parse(sessionStorage.getItem(key));
        if (!Number.isFinite(saved?.at) || Date.now() - saved.at >= 45000) return;
        unread = saved.count;
      } catch { return; }
    } else {
      try { sessionStorage.setItem(key, JSON.stringify({count:unread, at:Date.now()})); } catch {}
    }
    if (!Number.isSafeInteger(unread) || unread < 0) return;
    badge.hidden = !unread;
    badge.textContent = unread > 99 ? '99+' : String(unread);
    badge.parentElement.setAttribute('aria-label','Ещё'+(unread?', непрочитанных уведомлений: '+unread:''));
  }
  paint();
  window.trmkMobile = {mobile, phone, solid, reduced, key, settings, paint, dockBadge};
})();
