// Настройка уведомлений отделена от загрузки фермы и видеопотоков.
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const push = $('printPush'), panel = $('farmPushPanel');
  const test = $('testPush'), disable = $('disablePush');
  const hint = $('deviceHint'), label = push.querySelector('span');
  const dialog = $('farmAlerts'), settings = $('alertSettings'), snooze = $('alertSnooze');
  let saved, alerts;
  const endpoint = '/api/print-stock/push';
  const blocked = 'Разрешите уведомления в настройках сайта в браузере и откройте ферму заново.';
  const enabled = 'Сообщим о завершении печати, даже если вкладка сайта закрыта.';
  const failed = 'Не удалось проверить подписку. Нажмите, чтобы повторить.';
  let registration, serverKey, subscription, state, message, busy = false;

  async function api(method = 'GET', path = '', body = {}) {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 15000);
    try {
      const options = {method, signal:controller.signal, cache:'no-store'};
      if (method !== 'GET') {
        options.headers = {'Content-Type':'application/json'};
        options.body = JSON.stringify(body);
      }
      const res = await fetch(endpoint + path, options);
      const data = await res.json();
      if (!res.ok) {
        const error = typeof data.detail === 'string' ? data.detail : 'Не удалось сохранить подписку.';
        throw Object.assign(new Error(error), {status:res.status});
      }
      return data;
    } catch (e) {
      if (e.status) throw e;
      throw Object.assign(new Error('Сервер не ответил. Проверьте соединение и повторите попытку.'), {network:true});
    } finally {clearTimeout(timeout);}
  }

  function display(next, title, text, stored = false) {
    state = next;
    message = text;
    label.textContent = $('pushTitle').textContent = title;
    push.dataset.state = next;
    push.title = title;
    push.setAttribute('aria-label', title);
    push.setAttribute('aria-pressed', String(next === 'on'));
    test.hidden = settings.hidden = next !== 'on';
    snooze.hidden = next !== 'on' || !alerts?.idle;
    disable.hidden = !stored;
    hint.textContent = text;
  }
  function show(open, text = message) {
    panel.hidden = !open;
    push.setAttribute('aria-expanded', String(open));
    if (open) hint.textContent = text;
  }
  function close() {
    show(false);
    push.focus({preventScroll:true});
  }
  $('closePush').onclick = close;
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && !panel.hidden) close();
  });
  document.addEventListener('click', e => {
    if (!push.contains(e.target) && !panel.contains(e.target)) show(false);
  });

  function keyMatches(sub) {
    const key = sub?.options?.applicationServerKey;
    if (!key) return true;
    const bytes = new Uint8Array(key);
    return bytes.length === serverKey.length && bytes.every((v,i) => v === serverKey[i]);
  }
  function until(stamp) {
    return new Date(stamp*1000).toLocaleString('ru-RU',{day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'});
  }
  function confirmed(options) {
    alerts = options;
    const paused = options?.snooze_until*1000 > Date.now();
    const text = options?.idle ? (options.finished ? 'Завершение печати и простой.' : 'Только простой принтеров.') +
      (paused ? ' Напоминания о простое отложены до '+until(options.snooze_until)+'.' : '') : enabled;
    snooze.textContent = paused ? 'Возобновить напоминания' : 'Отложить на 30 минут';
    display('on', 'Уведомления включены', text, true);
  }
  function off() {
    display('off', 'Включить уведомления', '');
  }
  async function load() {
    if (!window.isSecureContext || !('Notification' in window) ||
        !('serviceWorker' in navigator) || !('PushManager' in window)) {
      display('info', 'Уведомления недоступны', 'Откройте ферму по HTTPS в Chrome или Edge.');
      return;
    }
    const data = await api();
    if (!data.key) {
      display('info', 'Web Push не настроен', 'Попросите администратора проверить настройки Web Push на сервере.', data.active);
      return;
    }
    if (!data.enabled) {
      display('info', 'Уведомления на паузе', 'Включите «Печать завершена» в настройках уведомлений TRMK и обновите страницу.', data.active);
      return;
    }
    if (Notification.permission === 'denied') {
      display('info', 'Уведомления запрещены', blocked, data.active);
      return;
    }
    serverKey = Uint8Array.from(atob(data.key.replaceAll('-','+').replaceAll('_','/')+'='), c => c.charCodeAt(0));
    let timer;
    try {
      registration = await Promise.race([navigator.serviceWorker.ready,
        new Promise((_, reject) => {timer = setTimeout(reject, 10000);})]);
    } finally {clearTimeout(timer);}
    const manager = registration.pushManager;
    subscription = await manager.getSubscription();
    if (!data.active) return off();
    // После запуска браузер иногда возвращает подписку с задержкой.
    if (!subscription) {
      await new Promise(resolve => setTimeout(resolve, 600));
      subscription = await manager.getSubscription();
    }
    if (subscription && keyMatches(subscription)) confirmed(data.alerts);
    else display('repair', 'Восстановить уведомления', 'Подключите этот браузер заново.', true);
  }

  async function enable() {
    const permission = Notification.permission === 'granted' ? 'granted' : await Notification.requestPermission();
    if (permission !== 'granted') {
      if (permission === 'denied') display('info', 'Уведомления запрещены', blocked, !disable.hidden);
      show(true, permission === 'denied' ? blocked : 'Разрешите уведомления в запросе браузера.');
      return;
    }
    if (subscription && !keyMatches(subscription)) {
      await subscription.unsubscribe();
      subscription = null;
    }
    subscription = await registration.pushManager.subscribe({userVisibleOnly:true, applicationServerKey:serverKey});
    const info = subscription.toJSON();
    const result = await api('POST', '', {
      endpoint: info.endpoint,
      p256dh: info.keys.p256dh.replace(/=+$/, ''),
      auth: info.keys.auth.replace(/=+$/, '')
    });
    // subscribe уже вернул рабочую подписку. Не заменяем результат повторным чтением.
    if (!result.active) throw new Error(failed);
    confirmed();
    show(false);
    if (!result.activated) return;
    // Только одно локальное уведомление при переходе из выключенного состояния.
    // Проверка удалённой доставки через /test запускается отдельно, по запросу.
    try {
      await registration.showNotification('TRMK · Уведомления включены', {
        body:'На этом устройстве вы получите уведомление о завершении печати.',
        icon:'/pwa/tech-192.png', tag:'trmk-print-enabled', data:{enabled:true}, lang:'ru'
      });
    } catch {
      show(true, 'Подписка сохранена. Браузер не смог показать подтверждение. Проверьте разрешения браузера и Windows.');
    }
  }

  async function run(action) {
    if (busy) return;
    busy = push.disabled = test.disabled = disable.disabled = settings.disabled = snooze.disabled = true;
    push.setAttribute('aria-busy','true');
    if (action === enable) label.textContent = 'Включаем…';
    try {
      await action();
    } catch (e) {
      const error = e?.status || e?.network ? e.message : e?.name === 'NotAllowedError' ? blocked :
        'Не удалось подключиться к службе уведомлений. Проверьте разрешения браузера и соединение.';
      if (action === load || action === enable || e?.status === 409) {
        display('retry', 'Проверить подписку', failed);
      }
      show(true, error);
    } finally {
      label.textContent = push.getAttribute('aria-label');
      push.removeAttribute('aria-busy');
      busy = push.disabled = test.disabled = disable.disabled = settings.disabled = snooze.disabled = false;
    }
  }
  push.onclick = () => {
    if (state === 'off' || state === 'repair') return run(enable);
    if (state === 'retry') {
      show(false);
      return run(load);
    }
    if (state === 'on' && panel.hidden) confirmed(alerts);
    show(panel.hidden);
  };
  test.onclick = () => run(async () => {
    hint.textContent = 'Отправляем пробное уведомление…';
    await api('POST','/test');
    hint.textContent = 'Пробное уведомление отправлено. Если оно не появилось, проверьте настройки браузера и Windows.';
  });
  disable.onclick = () => run(async () => {
    await api('DELETE');
    const old = subscription;
    subscription = null;
    const paused = state === 'info';
    close();
    if (old) await old.unsubscribe().catch(() => {});
    if (paused) await load();
    else off();
  });
  function syncFields() {
    $('idleOptions').hidden = !$('alertIdle').checked;
    const hide = $('idleOptions').hidden || !$('alertQuiet').checked;
    $('quietStart').disabled = $('quietEnd').disabled = $('quietRange').hidden = hide;
  }
  $('alertIdle').onchange = $('alertQuiet').onchange = syncFields;
  function clock(minutes) {
    return [Math.floor(minutes/60),minutes%60].map(n=>String(n).padStart(2,'0')).join(':');
  }
  function timeValue(input) {
    const [hour,minute] = input.value.split(':').map(Number);
    return hour*60+minute;
  }
  function muteRows(data) {
    const list = $('muteList');
    list.replaceChildren();
    let count = 0;
    for (const p of data.printers) {
      const row = document.createElement('label'), name = document.createElement('span');
      const select = document.createElement('select');
      row.className = 'alert-row';
      name.textContent = p.name;
      select.dataset.printer = p.id;
      const muted = p.muted_until > data.now;
      if (muted) {
        select.add(new Option('До '+until(p.muted_until),''));
        count++;
      }
      select.add(new Option('Не отключать',muted?'0':''));
      for (const hours of [1,4,8,24]) select.add(new Option('На '+hours+' ч',String(hours*60)));
      row.append(name,select);
      list.append(row);
    }
    $('muteCount').textContent = count ? '('+count+')' : '';
    $('alertMutes').hidden = !data.printers.length;
    $('alertMutes').open = false;
  }
  const zone = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';
  settings.onclick = () => run(async () => {
    saved = await api('GET','/alerts');
    confirmed(saved);
    close();
    $('alertFinished').checked = saved.finished;
    $('alertIdle').checked = saved.idle;
    $('alertGrouped').checked = saved.grouped;
    $('alertMinutes').value = saved.minutes;
    $('alertQuiet').checked = saved.quiet_start !== null;
    $('quietStart').value = clock(saved.quiet_start ?? 22*60);
    $('quietEnd').value = clock(saved.quiet_end ?? 8*60);
    $('quietZone').textContent = 'Местное время ('+zone+'). Только для напоминаний о простое.';
    $('alertError').hidden = true;
    muteRows(saved);
    syncFields();
    dialog.showModal();
    dialog.querySelector('.alert-body').scrollTop = 0;
  });
  const cancel = $('cancelAlerts'), save = $('saveAlerts');
  $('alertForm').oninput = () => { $('alertError').hidden = true; };
  cancel.onclick = $('closeAlerts').onclick = () => dialog.close();
  dialog.oncancel = e => { if (save.disabled) e.preventDefault(); };
  dialog.onclose = () => push.focus({preventScroll:true});
  $('alertForm').onsubmit = async e => {
    e.preventDefault();
    if (save.disabled) return;
    const idle = $('alertIdle').checked, quiet = $('alertQuiet').checked;
    const data = {
      device:saved.device, revision:saved.revision, finished:$('alertFinished').checked, idle,
      minutes:Number($('alertMinutes').value), grouped:$('alertGrouped').checked,
      quiet_start:!idle ? saved.quiet_start : quiet ? timeValue($('quietStart')) : null,
      quiet_end:!idle ? saved.quiet_end : quiet ? timeValue($('quietEnd')) : null,
      zone:idle ? zone : saved.zone,
      mutes:idle ? [...$('muteList').querySelectorAll('select')].filter(s=>s.value!=='').map(s=>({
        printer_id:Number(s.dataset.printer),minutes:Number(s.value)
      })) : []
    };
    $('alertError').hidden = true;
    save.disabled = cancel.disabled = $('closeAlerts').disabled = true;
    try {
      confirmed(await api('PUT','/alerts',data));
      dialog.close();
      show(true,'Настройки сохранены. '+message);
    } catch (error) {
      $('alertError').textContent = error.message;
      $('alertError').hidden = false;
    } finally {save.disabled = cancel.disabled = $('closeAlerts').disabled = false;}
  };
  snooze.onclick = () => run(async () => {
    confirmed(await api('POST','/alerts/snooze',{device:alerts.device,pause:!(alerts.snooze_until*1000>Date.now())}));
  });
  navigator.serviceWorker?.addEventListener('message', e => {
    if (e.data?.type !== 'trmk-alert-pause' || state !== 'on' || e.data.device !== alerts?.device) return;
    confirmed({...alerts,snooze_until:e.data.until});
  });
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden && panel.hidden && !dialog.open) run(load);
  });
  run(load);
})();
