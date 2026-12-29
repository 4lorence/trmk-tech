'use strict';
(() => {
  const $ = id => document.getElementById(id);
  const video = $('camera'), sheet = $('sheet'), modal = $('all'), view = $('view');
  const storage = 'trmk.scan.v1';
  const fmt = n => n.toLocaleString('ru-RU',{maximumFractionDigits:2});
  const create = (tag,text,cls='') => {
    const node = document.createElement(tag);
    node.textContent = text;
    node.className = cls;
    return node;
  };
  let reading = false, changeNumber = 0, first = null, direct = false, card = null;
  const wishes = ['Хорошего дня!', 'Лёгкой смены!', 'Пусть всё получится с первого раза!', 'Удачи в делах!'];
  let key = '', invite = location.hash.slice(1), basket, busy = false, ended = false, offline = false;
  let stream, generation = 0, decoding, lastCode = '', absentSince = 0, frameTimer, audio;
  let waitingForFirstRead = false;
  const canvas = document.createElement('canvas'), ctx = canvas.getContext('2d',{willReadFrequently:true});

  function save() {
    try {
      if (ended) sessionStorage.removeItem(storage);
      else sessionStorage.setItem(storage, JSON.stringify({key,invite,first,direct,card}));
    } catch { /* В приватном режиме работаем до закрытия страницы. */ }
  }

  function guide(title, hint='') {
    $('headline').textContent = title;
    $('hint').textContent = hint;
  }

  function message(text, error=false) {
    $('message').textContent = text;
    $('message').classList.toggle('error',error);
    $('cartError').textContent = error ? text : '';
  }

  function stop() {
    generation++;
    clearTimeout(frameTimer);
    stream?.getTracks().forEach(t => t.stop());
    stream = video.srcObject = null;
    $('aim').hidden = $('light').hidden = $('restart').hidden = true;
    $('light').setAttribute('aria-pressed','false');
    view.classList.remove('reading');
  }

  function end(title, hint) {
    ended = true;
    stop();
    modal.close();
    save();
    key = invite = '';
    basket = null;
    resetReview();
    $('lines').replaceChildren();
    $('latest').replaceChildren();
    sheet.hidden = $('end').hidden = $('retry').hidden = true;
    guide(title,hint);
  }

  async function api(path, body) {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(),9500);
    try {
      const response = await fetch('/api/scan/'+path,{
        cache:'no-store', credentials:'omit', signal:controller.signal,
        headers:{'Authorization':'Bearer '+key,'Content-Type':'application/json'},
        ...(body ? {method:'POST',body:JSON.stringify(body)} : {})
      });
      const result = await response.json();
      if (!response.ok) {
        const error = Error(typeof result.detail === 'string' ? result.detail : 'Проверьте количество.');
        error.status = response.status;
        throw error;
      }
      return result;
    } finally { clearTimeout(timeout); }
  }

  function entry(r, editable) {
    const row = create('div','','entry');
    const kit = r.set_size>1 ? ' · по '+r.set_size+' шт.' : '';
    row.append(create('strong',r.name),create('small',
      (direct ? '' : editable ? 'В наличии '+fmt(r.balance)+' ' : 'В корзине '+fmt(r.qty)+' ')+r.unit+kit+' · '+r.category));
    if (!editable) return row;
    const step = create('div','','step'), input = document.createElement('input');
    const minus = create('button','−'), plus = create('button','+'), remove = create('button','×','remove');
    function set(qty) {
      if (!Number.isFinite(qty) || qty <= 0 || (!direct && qty > r.balance) || (r.model_id && !Number.isInteger(qty)) ||
          Math.round(qty*100)/100 !== qty) {
        input.value = fmtInput(r.qty);
        message('Укажите '+(r.model_id?'целое количество':'количество')+
          (direct?' больше нуля':' до '+fmt(r.balance)+' '+r.unit),true);
        return;
      }
      if (qty !== r.qty) change('set',r.label,qty);
    }
    const fmtInput = n => String(n).replace('.',',');
    input.type = 'text';
    input.inputMode = r.model_id ? 'numeric':'decimal';
    input.value = fmtInput(r.qty);
    input.maxLength = 16;
    input.onfocus = () => input.select();
    input.onkeydown = e => { if (e.key === 'Enter') input.blur(); };
    input.onchange = () => set(Number(input.value.replace(',','.')));
    minus.disabled = r.qty <= 1;
    plus.disabled = !direct && r.qty >= r.balance;
    minus.onclick = () => set(Math.round((r.qty-1)*100)/100);
    plus.onclick = () => set(Math.min(r.balance ?? Infinity, Math.round((r.qty+1)*100)/100));
    remove.onclick = () => change('remove',r.label);
    for (const [el, action] of [[minus,'Уменьшить'],[input,'Количество'],[plus,'Увеличить'],[remove,'Убрать']]) {
      el.setAttribute('aria-label',action+' · '+r.name);
      step.append(el);
    }
    row.append(step);
    return row;
  }

  let recipient = '', reviewVersion = 0, reviewed = -1;
  const confirmButton = $('confirmIssue'), selected = $('chosen'), search = $('findPerson');

  function refreshConfirmation() {
    selected.hidden = !recipient;
    selected.textContent = recipient ? 'Получатель · '+recipient+'  ×' : '';
    selected.setAttribute('aria-label','Снять выбор · '+recipient);
    confirmButton.textContent = offline ? 'Проверить связь' : 'Подтвердить получение';
    confirmButton.disabled = !offline && (!recipient || reviewed !== basket?.revision);
  }

  function filterPeople() {
    const fold = value => value.trim().toLowerCase().replaceAll('ё','е');
    const query = fold(search.value);
    const buttons = Array.from($('people').children);
    for (const button of buttons) {
      button.hidden = !fold(button.textContent).includes(query);
      button.setAttribute('aria-pressed',String(recipient === button.textContent));
    }
    $('peopleHint').textContent = !buttons.length ? 'Нет доступных получателей. Обратитесь к администратору.' :
      buttons.every(b=>b.hidden) ? 'Никого не нашли. Проверьте имя.' : recipient ? '' : 'Выберите себя из списка';
    refreshConfirmation();
  }

  function resetReview() {
    reviewVersion++;
    reviewed = -1;
    recipient = search.value = '';
    $('people').replaceChildren();
    $('peopleHint').textContent = $('cartError').textContent = '';
    refreshConfirmation();
  }

  async function loadPeople() {
    const version = ++reviewVersion;
    reviewed = -1;
    refreshConfirmation();
    $('peopleHint').textContent = 'Проверяем корзину…';
    try {
      const data = await api('recipients');
      if (version !== reviewVersion || !modal.open) return;
      if (data.revision !== basket.revision) {
        $('cartError').textContent = 'Корзина изменилась. Проверьте её ещё раз.';
        return sync();
      }
      reviewed = data.revision;
      if (!data.recipients.includes(recipient)) recipient = '';
      $('people').replaceChildren(...data.recipients.map(name => {
        const button = create('button',name);
        button.onclick = () => {
          recipient = recipient === name ? '' : name;
          search.value = '';
          search.blur();
          filterPeople();
        };
        return button;
      }));
      filterPeople();
    } catch (e) {
      if (version !== reviewVersion || !modal.open) return;
      resetReview();
      failure(e);
    }
  }

  search.oninput = () => { recipient = ''; filterPeople(); };
  selected.onclick = () => {
    recipient = search.value = '';
    filterPeople();
    $('choose').scrollIntoView({block:'start'});
  };
  confirmButton.onclick = async () => {
    if (busy || ended || !basket?.direct) return;
    if (offline) return sync();
    if (!recipient || reviewed !== basket.revision) return;
    busy = true;
    changeNumber++;
    modal.inert = true;
    confirmButton.textContent = 'Проверяем выдачу…';
    try {
      // Состав и количество сервер берёт из проверенной версии этой корзины.
      const done = await api('checkout',{recipient,revision:reviewed});
      display(done);
      signal();
    } catch (e) {
      if (e.status && e.status < 500 && ![401,410].includes(e.status)) {
        resetReview();
        message(e.message,true);
        await loadPeople();
      } else {
        failure(e);
      }
    } finally {
      modal.inert = false;
      busy = false;
      refreshConfirmation();
    }
  };
  modal.oncancel = e => { if (busy) e.preventDefault(); };

  function showLines() {
    $('lines').replaceChildren(...basket.items.map(r => entry(r,basket.state === 'live')));
    $('choose').hidden = $('confirmation').hidden = !direct;
    if (direct) loadPeople();
    $('backToScan').textContent = basket.state === 'live' ? 'Продолжить сканирование' : 'Закрыть';
  }

  function display(data) {
    const prior = basket;
    basket = data;
    $('phoneTitle').textContent = 'Корзина №'+data.id;
    if (data.state === 'done') {
      const number = data.receipt < 0 ? '3D'+(-data.receipt) : data.receipt;
      return end('Списано', (number ? 'Выдача №'+number+' завершена. ' : 'Выдача завершена. ')+
        wishes[Math.floor(Math.random()*wishes.length)]);
    }
    if (data.state === 'cancelled') return end('Телефон отключён','Корзина закрыта без списания.');
    $('footnote').textContent = data.seconds < 120 ? 'До отключения '+data.seconds+' с' :
      direct ? 'Выберите себя при проверке корзины' : 'Списание подтвердите на киоске';
    if (prior?.revision === data.revision) return;
    const live = data.state === 'live', taken = data.state === 'taken', n = data.items.length;
    direct = !!data.direct;
    sheet.classList.toggle('direct',direct);
    modal.classList.toggle('direct',direct);
    $('end').hidden = taken;
    $('openCard').hidden = !card || data.items[0]?.label !== card.label;
    $('listButton').textContent = (direct ? 'Перейти в корзину · ' : 'Корзина · ')+n;
    $('listButton').disabled = $('ready').disabled = !n;
    $('ready').textContent = live ? 'Готово' : 'Продолжить';
    $('ready').hidden = direct || taken;
    $('latest').replaceChildren(...(live && n ? [entry(data.items[0],true)] : []));
    sheet.hidden = !n;
    if (modal.open) {
      if (!n || !live) modal.close();
      else showLines();
    }
    message(live ? 'В корзине' : taken ? 'Исходный список с телефона' : 'Готово к выдаче');
    if (!live) {
      stop();
      guide(taken ? 'Корзина на киоске' : 'Вернитесь к киоску',
        (taken ? 'Проверьте позиции' : 'Нажмите «К выдаче · №'+data.id+'»')+
        ', выберите получателя и нажмите «Списать».');
    } else if (prior?.state !== 'live') start();
  }

  function failure(error) {
    if ([401,410].includes(error.status)) {
      end('Подключение завершено',direct ? 'Отсканируйте этикетку, чтобы начать новую выдачу.' :
        'На киоске нажмите «QR-код» и отсканируйте новый код.');
    } else if (error.status && error.status < 500 && first) {
      end(error.message, 'Отсканируйте другую этикетку.');
      if (card) {
        $('guide').append($('openCard'));
        $('openCard').hidden = false;
      }
    } else if (error.status && error.status < 500 && basket) {
      if (basket.items.length) message(error.message,true);
      else guide(error.message);
    } else {
      stop();
      offline = true;
      if (modal.open && direct) {
        $('cartError').textContent = 'Нет ответа. Проверим состояние корзины при восстановлении связи.';
        refreshConfirmation();
      }
      $('retry').hidden = false;
      guide('Проверяем связь…','Сверим корзину перед следующим сканированием.');
    }
  }

  async function sync() {
    if (busy || reading || ended || document.hidden) return;
    reading = true;
    const request = changeNumber;
    try {
      const initial = first;
      const data = first ? await api('start',first) : invite ? await api('connect',{invite}) : await api('state');
      if (request !== changeNumber || ended) return;
      if (invite || first) {
        invite = '';
        first = null;
        save();
      }
      if (!basket && data.direct && data.items.length) {
        // Камера может наводить резкость дольше секунды. Не считаем пустые
        // кадры до первого распознавания уходом стартовой этикетки из кадра.
        lastCode = data.items[0].label;
        waitingForFirstRead = true;
      }
      const reconnect = offline && !!basket && data.state === basket.state;
      offline = false;
      $('retry').hidden = true;
      display(data);
      if (initial && !ended) { message('Добавлено в корзину'); signal(); }
      if (reconnect && !ended && basket.state === 'live') {
        if (modal.open && direct) {
          $('cartError').textContent = 'Связь восстановлена. Проверьте состав и подтвердите получение.';
          loadPeople();
        } else if (!modal.open && !stream) start();
      }
    } catch (e) { if (request === changeNumber) failure(e); }
    finally { reading = false; }
  }

  async function change(action,label,qty) {
    if (!basket || busy || ended || offline) return;
    busy = true;
    sheet.inert = modal.inert = true;
    changeNumber++;
    try {
      const data = await api('cart',{revision:basket.revision,action,label,qty});
      display(data);
      if (action === 'remove' && label === lastCode && waitingForFirstRead) {
        lastCode = '';
        waitingForFirstRead = false;
      }
      if (action === 'scan') {
        message('Добавлено · '+fmt(data.items[0].qty)+' '+data.items[0].unit+' в корзине');
        signal();
      }
    } catch (e) {
      if (e.status && e.status < 500 && ![401,410].includes(e.status)) {
        // При изменении остатка или одновременном открытии на планшете показываем серверную версию.
        try {
          const data = await api('state');
          basket = {...basket, revision:-1};
          display(data);
          if (!ended && data.state === 'live') failure(e);
        } catch (err) { failure(err); }
      } else failure(e);
    } finally {
      sheet.inert = modal.inert = false;
      busy = false;
    }
  }

  function signal() {
    try {
      navigator.vibrate?.(45);
      if (audio?.state !== 'running') return;
      const tone = audio.createOscillator(), gain = audio.createGain();
      tone.connect(gain); gain.connect(audio.destination);
      tone.frequency.value = 860;
      gain.gain.setValueAtTime(.035,audio.currentTime);
      gain.gain.exponentialRampToValueAtTime(.001,audio.currentTime+.09);
      tone.start(); tone.stop(audio.currentTime+.1);
    } catch { /* Звуковой сигнал необязателен. */ }
  }

  document.addEventListener('pointerdown',() => {
    try {
      const Audio = window.AudioContext || window.webkitAudioContext;
      audio ||= new Audio();
      audio.resume().catch(()=>{});
    } catch {}
  },{once:true});
  $('end').onclick = () => {
    if (!busy && confirm('Закрыть корзину без списания?')) change('cancel');
  };
  $('ready').onclick = () => change(basket.state==='live' ? 'ready':'resume');
  $('listButton').onclick = () => {
    if (busy || !basket || ended) return;
    stop();
    resetReview();
    $('cartTitle').textContent = $('phoneTitle').textContent;
    modal.showModal();
    showLines();
    $('reviewScroll').scrollTop = 0;
  };
  $('close').onclick = $('backToScan').onclick = () => modal.close();
  modal.onclose = () => {
    resetReview();
    if (basket?.state === 'live' && !ended) start();
  };
  $('retry').onclick = sync;

  function loadFallback() {
    if (window.jsQR) return Promise.resolve();
    return new Promise((resolve,reject) => {
      const script = document.createElement('script');
      script.src = '/scan/jsQR.js';
      script.onload = () => window.jsQR ? resolve() : reject(Error());
      script.onerror = reject;
      document.head.append(script);
    });
  }

  async function makeReader() {
    if (window.BarcodeDetector) {
      try {
        const supported = await BarcodeDetector.getSupportedFormats();
        if (supported.includes('qr_code')) {
          const detector = new BarcodeDetector({formats:['qr_code']});
          return async () => (await detector.detect(canvas))[0]?.rawValue || '';
        }
      } catch { /* Используем встроенную в сайт библиотеку. */ }
    }
    return fallback();
  }

  async function fallback() {
    await loadFallback();
    return () => {
      const {data,width,height} = ctx.getImageData(0,0,canvas.width,canvas.height);
      return window.jsQR(data,width,height,{inversionAttempts:'dontInvert'})?.data || '';
    };
  }

  function recognize(value) {
    // Повтор возможен только после устойчивого исчезновения кода из кадра.
    if (!value) {
      if (waitingForFirstRead) return;
      absentSince ||= performance.now();
      if (performance.now()-absentSince > 850) {
        lastCode = '';
        guide('Наведите на QR-этикетку');
      }
      return;
    }
    absentSince = 0;
    if (busy || document.activeElement?.tagName === 'INPUT') return;
    let url;
    try { url = new URL(value); } catch {}
    const token = url?.searchParams.get('label');
    if (!url || url.origin !== location.origin ||
        !['/uchet/tech-warehouse','/models'].includes(url.pathname) || !/^[0-9a-f]{32}$/.test(token || '')) {
      guide('Нужна этикетка ТЭЧ или 3D');
      return;
    }
    waitingForFirstRead = false;
    if (lastCode === token) return;
    lastCode = token;
    guide('Наведите на следующую этикетку');
    change('scan',token);
  }

  async function frame(id) {
    if (generation !== id || !stream || document.hidden) return;
    try {
      if (video.readyState >= 2 && video.videoWidth && !offline && !busy) {
        // Обрабатываем только видимую центральную область. Кадры не уходят на сервер.
        const w = video.videoWidth, h = video.videoHeight;
        const scale = Math.max(video.clientWidth/w,video.clientHeight/h);
        const size = Math.min(w,h,Math.round($('aim').clientWidth*1.25/scale));
        if (size > 0) {
          const edge = Math.min(640,size);
          if (canvas.width !== edge) canvas.width = canvas.height = edge;
          ctx.drawImage(video,(w-size)/2,(h-size)/2,size,size,0,0,edge,edge);
          let value;
          try { value = await decoding(); }
          catch { decoding = await fallback(); value = await decoding(); }
          if (id === generation) recognize(value);
        }
      }
    } catch {
      if (id !== generation) return;
      stop();
      guide('Не удалось прочитать изображение','Повторите запуск или используйте поиск на киоске.');
      $('restart').hidden = false;
      return;
    }
    if (id === generation) frameTimer = setTimeout(()=>frame(id),170);
  }

  async function start() {
    if (document.hidden || modal.open || offline || ended || basket?.state !== 'live') return;
    stop();
    const id = generation;
    guide('Разрешите доступ к камере','Распознавание происходит на телефоне.');
    try {
      const media = await navigator.mediaDevices.getUserMedia({
        video:{facingMode:{ideal:'environment'},width:{ideal:1280},height:{ideal:720}},audio:false
      });
      if (generation !== id) { media.getTracks().forEach(t=>t.stop()); return; }
      stream = video.srcObject = media;
      await video.play();
      decoding ||= await makeReader();
      if (generation !== id) return;
      const track = media.getVideoTracks()[0];
      track.onended = () => {
        if (generation !== id) return;
        stop();
        guide('Камера остановлена');
        $('restart').hidden = false;
      };
      $('light').hidden = !track.getCapabilities?.().torch;
      $('aim').hidden = false;
      view.classList.add('reading');
      guide(direct && basket.items.length ? 'Наведите на следующую этикетку' : 'Наведите на QR-этикетку');
      frame(id);
    } catch (e) {
      if (generation !== id) return;
      stop();
      guide('Камера недоступна',direct && basket.items.length ?
        'Можно оформить корзину. Для новых позиций разрешите доступ к камере в настройках браузера.' :
        e.name === 'NotAllowedError' ?
        'Разрешите доступ к камере в настройках браузера или выберите товар на киоске вручную.' :
        'Откройте ссылку в браузере или воспользуйтесь поиском на киоске.');
      $('restart').hidden = false;
    }
  }

  $('restart').onclick = start;
  $('light').onclick = async () => {
    const on = $('light').getAttribute('aria-pressed') !== 'true';
    try {
      await stream.getVideoTracks()[0].applyConstraints({advanced:[{torch:on}]});
      $('light').setAttribute('aria-pressed',String(on));
    } catch { $('light').hidden = true; }
  };

  if (invite) {
    history.replaceState(null,'','/scan');
    const match = /^item=(tech|model)[.]([a-f0-9]{32})(&card=1)?$/.exec(invite);
    if (match) {
      first = {kind:match[1],label:match[2]};
      if (match[3]) card = first;
      invite = '';
      direct = true;
      guide('Добавляем позицию…');
    } else if (!/^[\w-]{32}$/.test(invite)) {
      return end('Неверный код','Проверьте этикетку или откройте новый код на киоске.');
    }
    key = Array.from(crypto.getRandomValues(new Uint8Array(32)),v=>v.toString(16).padStart(2,'0')).join('');
    save();
  } else {
    try { ({key,invite,first,direct,card} = JSON.parse(sessionStorage.getItem(storage))); } catch {}
    if (!key) return location.replace('/login');
  }
  if (card) {
    $('openCard').href = (card.kind === 'model' ? '/models' : '/uchet/tech-warehouse')+'?label='+card.label+'&card=1';
  }
  window.addEventListener('online',sync);
  window.addEventListener('pagehide',stop);
  window.addEventListener('pageshow',async e => {
    if (!e.persisted) return;
    await sync();
    if (!stream && basket?.state === 'live') start();
  });
  document.addEventListener('visibilitychange',async () => {
    if (document.hidden) return stop();
    await sync();
    if (!stream && basket?.state === 'live') start();
  });
  setInterval(sync,5000);
  sync();
})();
