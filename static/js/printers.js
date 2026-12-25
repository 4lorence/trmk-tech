(() => {
  const $ = id => document.getElementById(id);
  const manage = document.body.dataset.manage === '1';
  const form = $('printerForm'), editor = $('printerEditor');
  let current = null;
  function setView(view) {
    document.body.dataset.view = view;
    $('compactView').setAttribute('aria-pressed',String(view==='compact'));
    $('detailView').setAttribute('aria-pressed',String(view==='detail'));
    try { localStorage.setItem('farm-view',view); } catch (_) {}
  }
  let savedView='detail';
  try { if(localStorage.getItem('farm-view')==='compact') savedView='compact'; } catch (_) {}
  $('compactView').onclick=()=>setView('compact');
  $('detailView').onclick=()=>setView('detail');
  setView(savedView);
  let cards = new Map(), polling = false;
  async function api(path = '', options = {}) {
    const controller = new AbortController();
    const timer = setTimeout(()=>controller.abort(),path==='/discover'?25000:15000);
    let response;
    try { response = await fetch('/api/printers' + path, {...options,signal:controller.signal,cache:'no-store'}); }
    finally { clearTimeout(timer); }
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(typeof data.detail === 'string' ? data.detail : 'Ошибка запроса');
    }
    return response.json();
  }
  function open(p) {
    current = p;
    form.reset();
    $('editorError').textContent = '';
    if (p) for (const k of ['name','model','host','serial']) form.elements[k].value = p[k];
    form.elements.camera_preview.checked = p ? !!p.camera_preview : true;
    form.elements.enabled.checked = p ? !!p.enabled : true;
    $('accessHint').textContent = p && p.has_access_code ? 'Код сохранён. Оставьте поле пустым, чтобы не менять его.' : 'Код можно указать позже.';
    editor.showModal();
  }
  function node(tag, value, cls) {
    const el = document.createElement(tag);
    el.textContent = value;
    if (cls) el.className = cls;
    return el;
  }
  const cameraDialog = $('cameraDialog');
  let cameraId = null, cameraAbort = null, cameraUrl = null, cameraTimer = null;
  function stopCameraTimer() { clearTimeout(cameraTimer); cameraTimer = null; }
  let liveMode = false;
  function clearCamera() {
    liveMode = false;
    $('cameraLive').textContent = 'Прямой эфир';
    stopCameraTimer();
    if (cameraAbort) cameraAbort.abort();
    cameraAbort = null;
    if (cameraUrl) URL.revokeObjectURL(cameraUrl);
    cameraUrl = null;
    $('cameraImage').removeAttribute('src');
    $('cameraImage').hidden = true;
  }
  async function cameraFrame() {
    if (liveMode) return;
    stopCameraTimer();
    if (cameraAbort) cameraAbort.abort();
    const controller = new AbortController();
    cameraAbort = controller;
    $('cameraStatus').textContent = 'Получение кадра…';
    $('cameraRefresh').disabled = true;
    try {
      const r = await fetch('/api/printers/'+cameraId+'/camera',{signal:controller.signal,cache:'no-store'});
      if (!r.ok) throw new Error((await r.json().catch(()=>({}))).detail || 'Камера недоступна');
      const blob = await r.blob();
      if (cameraAbort !== controller || !cameraDialog.open) return;
      if (cameraUrl) URL.revokeObjectURL(cameraUrl);
      cameraUrl = URL.createObjectURL(blob);
      $('cameraImage').src = cameraUrl;
      $('cameraImage').hidden = false;
      $('cameraStatus').textContent = 'Кадр получен: '+new Date().toLocaleTimeString('ru-RU');
    } catch(e) {
      if (cameraAbort === controller) $('cameraStatus').textContent = e.message;
    } finally {
      if (cameraAbort === controller) {
        $('cameraRefresh').disabled = false;
        if (cameraDialog.open && !document.hidden && $('cameraAuto').checked) cameraTimer = setTimeout(cameraFrame, 3000);
      }
    }
  }
  $('cameraClose').onclick = () => cameraDialog.close();
  cameraDialog.addEventListener('close',clearCamera);
  $('cameraRefresh').onclick = cameraFrame;
  $('cameraLive').onclick = () => {
    if (liveMode) { clearCamera(); cameraFrame(); return; }
    clearCamera();
    liveMode = true;
    $('cameraLive').textContent = 'Остановить эфир';
    $('cameraRefresh').disabled = true;
    $('cameraStatus').textContent = 'Прямой эфир · до 5 кадров/с';
    $('cameraImage').hidden = false;
    $('cameraImage').src = '/api/printers/'+cameraId+'/camera/live?t='+Date.now();
  };
  $('cameraImage').addEventListener('error', () => {
    if (liveMode) { clearCamera(); $('cameraRefresh').disabled = false; $('cameraStatus').textContent = 'Эфир недоступен. Попробуйте снова или обновите кадр.'; }
  });
  $('cameraFull').onclick = async () => {
    try { if (document.fullscreenElement) await document.exitFullscreen(); else await $('cameraImage').requestFullscreen(); }
    catch (_) { $('cameraStatus').textContent = 'Полноэкранный режим недоступен в этом браузере'; }
  };
  document.addEventListener('visibilitychange', () => { if (document.hidden && liveMode) { clearCamera(); $('cameraRefresh').disabled = false; } });
  $('cameraAuto').onchange = () => { stopCameraTimer(); if ($('cameraAuto').checked && cameraDialog.open && !document.hidden && !$('cameraRefresh').disabled) cameraFrame(); };
  document.addEventListener('visibilitychange', () => { stopCameraTimer(); if (!document.hidden && cameraDialog.open && $('cameraAuto').checked && !$('cameraRefresh').disabled) cameraFrame(); });
  const previews = new Map();
  function stopPreview(img) {
    clearTimeout(img.retry);
    img.removeAttribute('src');
    if(img.parentElement) img.parentElement.dataset.live='off';
  }
  function startPreview(img) {
    if (!img.isConnected || document.hidden || cameraDialog.open || img.hasAttribute('src')) return;
    img.parentElement.dataset.live='loading';
    img.src = '/api/printers/'+img.dataset.id+'/camera/live?preview=true&t='+Date.now();
    img.retry = setTimeout(()=>{stopPreview(img);startPreview(img);}, 305000);
  }
  function syncPreviews() {
    for (const img of previews.values()) {
      if (document.hidden || cameraDialog.open) stopPreview(img);
      else startPreview(img);
    }
  }
  document.addEventListener('visibilitychange',syncPreviews);
  cameraDialog.addEventListener('close',syncPreviews);
  async function load() {
    try {
      const items = await api();
      $('printerError').textContent = '';
      const gallery = $('gallery');
      for (const img of previews.values()) stopPreview(img);
      previews.clear();
      gallery.replaceChildren();
      cards = new Map();
      if (!items.length) gallery.append(node('div','Принтеры пока не добавлены','empty-models'));
      for (const p of items) {
        const card = node('article','','farm-card');
        const body = card;
        const header = node('div','','farm-card-head');
        header.append(node('strong',p.name,'farm-card-title'),node('strong','Ожидание','farm-status'));
        body.append(header,node('p',(p.model.toUpperCase()==='O1S'?'H2S':p.model)+' · '+p.host,'farm-card-meta farm-detail'),node('small',p.serial,'farm-detail'),node('p',p.enabled?'Ожидает подключения':'Мониторинг отключён'));
        const telemetry = node('div','','farm-telemetry');
        body.lastChild.remove();
        body.append(telemetry);
        cards.set(String(p.id), telemetry);
        if (document.body.dataset.camera === '1' && p.enabled && p.has_access_code) {
          const camera = node('button','Открыть камеру','btn farm-camera-button');
          if (p.camera_preview) {
            const img = document.createElement('img');
            img.className = 'farm-preview';
            img.alt = 'Камера · '+p.name;
            img.dataset.id = p.id;
            img.addEventListener('load',()=>{ if(img.hasAttribute('src')) img.parentElement.dataset.live='on'; });
            img.addEventListener('error',()=>{
              stopPreview(img);
              if (img.isConnected && !document.hidden && !cameraDialog.open) img.retry=setTimeout(()=>startPreview(img),15000);
            });
            img.onclick = () => camera.click();
            previews.set(p.id,img);
            const preview = node('button','','farm-preview-wrap');
            preview.type='button'; preview.setAttribute('aria-label','Открыть камеру '+p.name);
            preview.append(img,node('span','Камера','farm-preview-label'));
            preview.onclick=()=>camera.click();
            img.onclick=null;
            body.insertBefore(preview,telemetry);
          }
          camera.onclick = () => {
            cameraId = p.id;
            $('cameraTitle').textContent = 'Камера · '+p.name;
            cameraDialog.showModal();
            syncPreviews();
            $('cameraLive').click();
          };
          if (!p.camera_preview) body.append(camera);
        }
        if (manage) {
          const actions = node('div','','actions farm-detail');
          const edit = node('button','Изменить','btn');
          edit.onclick = () => open(p);
          const del = node('button','Удалить','btn farm-delete');
          del.onclick = async () => {
            if (!confirm('Удалить принтер «'+p.name+'»?')) return;
            del.disabled = true;
            try { await api('/'+p.id,{method:'DELETE'}); await load(); }
            catch(e) { $('printerError').textContent=e.message; }
            finally { del.disabled=false; }
          };
          actions.append(edit,del); body.append(actions);
        }
        gallery.append(card);
      }
      syncPreviews();
      await refresh();
    } catch(e) { $('printerError').textContent=e.message; }
  }
  const discover = $('discoverPrinters');
  discover.hidden = !manage;
  discover.onclick = async () => {
    const results = $('discoveryResults');
    discover.disabled = true;
    results.textContent = 'Поиск принтеров в локальной сети…';
    try {
      const found = await api('/discover', {method:'POST'});
      const heading = node('div','','farm-discovery-head');
      const close = node('button','Закрыть','btn');
      close.onclick = () => results.replaceChildren();
      heading.append(node('h2','Найдено принтеров: '+found.length),close);
      results.replaceChildren(heading);
      const list = node('div','','farm-discovery-list');
      results.append(list);
      if (!found.length) results.append(node('p','Новые принтеры не обнаружены. Можно добавить вручную.'));
      for (const p of found) {
        const row = node('div','','farm-found');
        const info = node('div','','farm-found-info');
        info.append(node('strong',p.name),node('small','IP: '+p.host),node('small','SN: '+(p.serial||'Не получен')));
        row.append(info);
        row.dataset.host = p.host;
        row.dataset.serial = p.serial || '';
        const add = node('button','Добавить','btn');
        add.onclick = () => {
          open(null);
          for (const k of ['name','model','host','serial']) form.elements[k].value = p[k] || '';
        };
        row.append(add); list.append(row);
      }
    } catch(e) { results.textContent=e.message; }
    finally { discover.disabled=false; }
  };
  $('addPrinter').hidden = !manage;
  $('addPrinter').onclick = () => open(null);
  $('cancelPrinter').onclick = () => editor.close();
  form.onsubmit = async e => {
    e.preventDefault();
    if (!manage) return;
    const submit = form.querySelector('[type=submit]');
    submit.disabled=true;
    const data = Object.fromEntries(new FormData(form));
    data.enabled=form.elements.enabled.checked;
    data.camera_preview=form.elements.camera_preview.checked;
    try {
      await api(current?'/'+current.id:'',{method:current?'PUT':'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
      editor.close();
      for (const row of document.querySelectorAll('.farm-found')) {
        if (row.dataset.host === data.host.trim() || (row.dataset.serial && row.dataset.serial.toUpperCase() === data.serial.trim().toUpperCase())) row.remove();
      }
      const list = document.querySelector('.farm-discovery-list');
      if (list) {
        const count = list.children.length;
        if (!count) $('discoveryResults').replaceChildren();
        else $('discoveryResults').querySelector('h2').textContent = 'Найдено принтеров: '+count;
      }
      await load();
    } catch(e) { $('editorError').textContent=e.message; }
    finally { submit.disabled=false; }
  };
  const states = {disabled:'Мониторинг отключён',not_configured:'Нет Access Code',connecting:'Подключение',connected:'В сети',waiting:'Ожидание телеметрии',offline:'Не в сети',connection_error:'Ошибка подключения',configuration_error:'Ошибка настройки'};
  const jobs = {RUNNING:'Печатает',PAUSE:'Пауза',FINISH:'Завершено',FAILED:'Ошибка печати',IDLE:'Ожидание',PREPARE:'Подготовка',SLICING:'Подготовка'};
  function number(v) { return typeof v === 'number' && Number.isFinite(v) ? v : null; }
  function drawStatus(el,s) {
    el.replaceChildren();
    const live = s.status === 'connected';
    const label = live ? (jobs[s.gcode_state] || 'В сети') : (states[s.status] || 'Нет данных');
    const badge = node('strong',label,'farm-status');
    badge.dataset.status = live && s.gcode_state === 'RUNNING' ? 'printing' : s.status;
    const header = el.parentElement.querySelector('.farm-card-head');
    header.lastElementChild.replaceWith(badge);
    if (live) {
      const active = ['RUNNING','PAUSE','PREPARE','SLICING'].includes(s.gcode_state);
      if (active) {
        const file = typeof s.gcode_file === 'string' ? s.gcode_file.split(/[\\/]/).pop() : '';
        const task = s.subtask_name || '';
        el.append(node('p','Файл: '+(file || 'Не передан принтером'),'farm-detail'));
        if (task && task !== file) el.append(node('small','Задание: '+task,'farm-detail'));
      }
      const percent = number(s.mc_percent);
      if (percent !== null) {
        const progress = document.createElement('progress');
        progress.max=100; progress.value=Math.max(0,Math.min(100,percent));
        progress.setAttribute('aria-label','Прогресс печати');
        const head=node('div','','farm-progress-head');
        head.append(node('small','Прогресс печати'),node('strong',progress.value+'%'));
        el.append(head,progress);
      }
      const remaining=number(s.mc_remaining_time);
      if (active && remaining !== null && remaining >= 0) {
        const timing=node('div','','farm-timing');
        timing.append(node('p','Осталось: '+Math.floor(remaining/60)+' ч '+Math.floor(remaining%60)+' мин'));
        el.append(timing);
        if (s.gcode_state === 'RUNNING' && number(s.last_seen)!==null && remaining < 525600) {
          const end = new Date((s.last_seen + remaining*60)*1000);
          timing.append(node('small','Окончание ≈ '+end.toLocaleString('ru-RU',{day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'})));
        }
      }
      const temps=node('div','','farm-temps');
      for (const [key,label] of [['nozzle_temper','Сопло'],['bed_temper','Стол'],['chamber_temper','Камера']]) {
        const v=number(s[key]);
        const tile=node('span','',key==='chamber_temper'?'farm-detail':'');
        tile.append(node('small',label),node('b',v===null?'—':Math.round(v)+' °C'));
        temps.append(tile);
      }
      el.append(temps);
      if (number(s.layer_num)!==null && number(s.total_layer_num)!==null) el.append(node('small','Слой '+s.layer_num+' / '+s.total_layer_num,'farm-detail'));
      if (s.print_error && s.print_error !== '0' && s.print_error !== 0) el.append(node('p','Код ошибки: '+s.print_error,'farm-error'));
    }
    if (number(s.last_seen)!==null) el.append(node('small','Последний ответ: '+new Date(s.last_seen*1000).toLocaleString('ru-RU'),'farm-last-seen farm-detail'));
  }
  async function refresh() {
    if (polling) return;
    polling=true;
    try {
      const data=await api('/status');
      let online=0,printing=0,offline=0;
      for (const [id,el] of cards) {
        const s=data[id]||{};
        drawStatus(el,s);
        if (s.status==='connected') {online++;if(s.gcode_state==='RUNNING')printing++;}
        if (['offline','connection_error','configuration_error','waiting'].includes(s.status)) offline++;
      }
      $('farmSummary').replaceChildren(...[['Всего',cards.size],['В сети',online],['Печатают',printing],['Нет связи / данных',offline]].map(([label,n])=> {
        const el=node('div','','farm-stat');el.append(node('small',label),node('strong',n));return el;
      }));
    } catch(e) {
      $('farmSummary').textContent='Не удалось обновить телеметрию';
      for(const el of cards.values()) drawStatus(el,{status:'unknown'});
    } finally {polling=false;}
  }
  load();
  setInterval(()=>{if(!document.hidden) refresh();},5000);
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh();});
})();
