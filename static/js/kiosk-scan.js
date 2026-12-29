'use strict';
// Подключённые телефоны видны отдельно. Только явное действие на киоске
// переносит одну из корзин в пустую форму обычной выдачи.
window.trmkScan = (() => {
  const dialog = $('scanDialog'), strip = $('phoneStrip'), release = $('leaveScan');
  const root = '/api/kiosk/scan';
  let phones = [], invite = null, preview = null, socket, reconnectAt = 0;
  let generation = 0, version = 0, timer, tick, changing = false;
  const occupied = () => busy || pending || scanBasket || cart.size || user;
  const needed = () => !document.hidden && (invite || phones.length || scanBasket);
  const plural = new Intl.PluralRules('ru');
  const positions = n => n+' '+({one:'позиция',few:'позиции',many:'позиций'}[plural.select(n)] || 'позиций');
  const label = id => 'Корзина №' + id;

  async function api(path, body) {
    const abort = new AbortController();
    const timeout = setTimeout(() => abort.abort(), 9000);
    try {
      const response = await fetch(root + path, {cache:'no-store', signal:abort.signal, ...(body ? {
        method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)
      } : {})});
      const data = await response.json();
      if (!response.ok) throw Error(typeof data.detail === 'string' ? data.detail : 'Обновите киоск.');
      return data;
    } catch (e) {
      if (e instanceof TypeError || e.name === 'AbortError') throw Error('Нет связи. Проверьте подключение.');
      throw e;
    } finally { clearTimeout(timeout); }
  }

  function drawPreview() {
    const p = phones.find(x => x.id === preview);
    if (!p) {
      dialog.close();
      notify('Телефон отключён или время истекло.', true);
      return;
    }
    $('scanHeading').textContent = label(p.id);
    $('scanHint').textContent = occupied() ? 'Завершите или сбросьте текущую выдачу. Корзины останутся раздельными.' :
      !p.items.length ? 'Ожидаем первую этикетку…' :
      p.state === 'ready' ? 'Проверьте позиции и выберите получателя на киоске.' :
      p.state === 'taken' ? 'Откроется исходный список с телефона без последующих правок на планшете.' :
      'Сканирование ещё идёт. При открытии для выдачи оно остановится.';
    $('scanTake').disabled = !!occupied() || !p.items.length || !online || changing;
    $('scanCancel').disabled = changing;
    $('scanLines').replaceChildren(...p.items.map(r => {
      const line = make('div','');
      line.append(make('strong',r.name), make('small',fmt(r.qty)+' '+r.unit+' · '+sectionOf(r)));
      return line;
    }));
  }

  function showPreview(id) {
    if (busy || pending || changing) return;
    if (scanBasket?.id === id) return $('cartPanel').scrollIntoView({block:'center'});
    preview = id;
    $('scanError').textContent = '';
    $('scanConnect').hidden = true;
    $('scanPreview').hidden = false;
    dialog.showModal();
    drawPreview();
    sync();
  }

  function draw(data) {
    phones = data;
    const count = $('phoneCount');
    count.hidden = strip.hidden = !phones.length;
    count.textContent = String(phones.length);
    strip.replaceChildren(...phones.map(p => {
      const item = p.items[0], b = make('button','');
      b.dataset.state = p.state;
      const title = p.state === 'ready' ? 'К выдаче' : p.state === 'taken' ? 'На киоске' : 'Телефон';
      b.append(make('strong',title+' · №'+p.id+' · '+positions(p.items.length)),
        make('small',item ? item.name+' · '+fmt(item.qty)+' '+item.unit : 'Ожидаем сканирование'));
      b.onclick = () => showPreview(p.id);
      return b;
    }));
    if (invite && phones.some(p => p.id === invite.id)) {
      const id = invite.id;
      invite = null;
      dialog.close();
      notify('Телефон подключён · '+label(id));
    }
    if (preview && !changing && dialog.open) drawPreview();
    if (scanBasket && !busy && !pending && !changing &&
        !phones.some(p => p.id === scanBasket.id && p.revision === scanBasket.revision)) {
      release.textContent = 'Корзина закрыта или изменена · Сбросить';
      scanBasket.stale = true;
      update();
    }
    watch();
  }

  async function sync() {
    const v = ++version;
    try {
      const data = await api('');
      if (v === version) {
        if ($('scanError').dataset.connection) {
          $('scanError').textContent = '';
          delete $('scanError').dataset.connection;
        }
        draw(data);
      }
    } catch {
      if (dialog.open) {
        $('scanError').textContent = 'Восстанавливаем связь с киоском…';
        $('scanError').dataset.connection = '1';
      }
    } finally {
      if (v === version) watch();
    }
  }

  function watch() {
    clearTimeout(timer);
    if (!needed()) {
      if (socket) socket.close();
      socket = null;
      return;
    }
    if (!socket && Date.now() >= reconnectAt && window.WebSocket) {
      reconnectAt = Date.now()+10000;
      try {
        const ws = new WebSocket((location.protocol === 'https:'?'wss://':'ws://')+location.host+root+'/live');
        socket = ws;
        ws.onmessage = () => { if (ws === socket) sync(); };
        ws.onclose = () => { if (ws === socket) { socket = null; watch(); } };
      } catch { /* Прокси без WebSocket — оставляем опрос. */ }
    }
    timer = setTimeout(sync, !invite && socket?.readyState === 1 ? 12000 : 2000);
  }

  const dismiss = id => api('/'+id,{action:'dismiss',revision:0}).catch(() => {});
  async function pair() {
    const v = ++generation;
    $('scanError').textContent = '';
    $('pairAgain').hidden = true;
    $('pairCode').replaceChildren();
    $('pairTime').textContent = 'Готовим одноразовый код…';
    try {
      const data = await api('/invite',{});
      if (v !== generation || !dialog.open) return dismiss(data.id);
      invite = data;
      const svg = window.trmkQR(data.matrix);
      svg.setAttribute('aria-label','Одноразовый код подключения телефона');
      $('pairCode').replaceChildren(svg);
      const end = Date.now() + data.seconds * 1000;
      function countdown() {
        const left = Math.ceil((end-Date.now())/1000);
        if (left > 0) {
          $('pairTime').textContent = 'Код действует ещё '+left+' с';
          return;
        }
        clearInterval(tick);
        $('pairTime').textContent = 'Срок действия кода истёк';
        $('pairAgain').hidden = false;
        $('pairCode').replaceChildren();
        invite = null;
        sync();
      }
      countdown();
      tick = setInterval(countdown,1000);
      sync();
    } catch (e) {
      if (v !== generation) return;
      $('pairTime').textContent = '';
      $('scanError').textContent = e.message;
      $('pairAgain').hidden = false;
    }
  }

  $('pairButton').onclick = () => {
    if (busy || pending || changing) return;
    $('scanHeading').textContent = 'Подключить телефон';
    $('scanConnect').hidden = false;
    $('scanPreview').hidden = true;
    dialog.showModal();
    pair();
  };
  $('pairAgain').onclick = pair;
  $('scanClose').onclick = () => dialog.close();
  dialog.oncancel = e => { if (changing) e.preventDefault(); };
  dialog.onclose = () => {
    generation++;
    clearInterval(tick);
    $('pairCode').replaceChildren();
    if (invite) dismiss(invite.id);
    preview = invite = null;
    watch();
  };

  function finish() {
    phones = phones.filter(p => p.id !== scanBasket.id);
    scanBasket = null;
    release.hidden = true;
    version++;
    draw(phones);
  }

  async function control(p, action) {
    if (!p || busy || pending || changing) return;
    if (action === 'take' && (occupied() || !online)) return;
    changing = true;
    $('scanClose').disabled = $('scanCancel').disabled = $('scanTake').disabled = true;
    $('scanError').textContent = '';
    try {
      const result = await api('/'+p.id, {action,revision:p.revision});
      dialog.close();
      if (action === 'take') {
        if (occupied() || !online) return notify('Завершите текущую выдачу и снова откройте корзину.',true);
        scanBasket = {id:p.id,revision:result.revision};
        release.textContent = label(p.id)+' · Вернуть на телефон';
        release.hidden = false;
        const index = new Map(items.map(item => [keyOf(item),item]));
        for (const r of result.items.reverse()) {
          add(r,false);
          const line = cart.get(keyOf(r));
          line.input.value = r.qty;
          line.record = index.get(keyOf(r));
        }
        update();
        loadItems(true);
        $('recipient').scrollIntoView({block:'start'});
      } else if (action === 'release') {
        finish();
        resetIssue();
      }
    } catch (e) {
      if (dialog.open) $('scanError').textContent = e.message;
      else notify(e.message,true);
    } finally {
      changing = false;
      $('scanClose').disabled = false;
      sync();
    }
  }

  $('scanTake').onclick = () => control(phones.find(p => p.id === preview),'take');
  $('scanCancel').onclick = () => {
    if (confirm('Отключить телефон и удалить эту корзину без списания?'))
      control(phones.find(p => p.id === preview),'cancel');
  };
  release.onclick = () => {
    if (busy || pending || !scanBasket) return;
    if (scanBasket.stale) {
      if (confirm('Закрыть устаревшую копию на планшете без списания?')) { finish(); resetIssue(); }
    } else if (confirm('Вернуть исходную корзину на телефон? Правки на планшете будут сброшены без списания.')) {
      control(scanBasket,'release');
    }
  };
  document.addEventListener('visibilitychange',() => needed() ? sync() : watch());
  window.addEventListener('online',() => { if (needed()) sync(); });
  return {finish, restore() { if (!needed() && !document.hidden) sync(); }};
})();
