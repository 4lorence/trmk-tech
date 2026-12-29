// Настройка уведомлений отделена от загрузки фермы и видеопотоков.
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const push = $('printPush'), panel = $('farmPushPanel');
  const test = $('testPush'), disable = $('disablePush');
  const hint = $('deviceHint'), label = push.querySelector('span');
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
    test.hidden = next !== 'on';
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
  function confirmed() {
    display('on', 'Уведомления включены', enabled, true);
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
    if (subscription && keyMatches(subscription)) confirmed();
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
    busy = push.disabled = test.disabled = disable.disabled = true;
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
      busy = push.disabled = test.disabled = disable.disabled = false;
    }
  }
  push.onclick = () => {
    if (state === 'off' || state === 'repair') return run(enable);
    if (state === 'retry') {
      show(false);
      return run(load);
    }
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
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden && panel.hidden) run(load);
  });
  run(load);
})();
