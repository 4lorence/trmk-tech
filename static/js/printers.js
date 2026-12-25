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
  function setAms(show) {
    document.body.dataset.ams = show?'show':'hide';
    $('toggleAms').setAttribute('aria-pressed',String(show));
    $('toggleAms').textContent=show?'Скрыть AMS':'Показать AMS';
    try{localStorage.setItem('farm-ams',show?'show':'hide');}catch(_){}
  }
  let showAms=true;
  try{showAms=localStorage.getItem('farm-ams')!=='hide';}catch(_){}
  setAms(showAms);
  $('toggleAms').onclick=()=>setAms(document.body.dataset.ams!=='show');
  $('farmFull').onclick=async()=>{
    try{if(document.fullscreenElement)await document.exitFullscreen();else await document.querySelector('main.wrap').requestFullscreen();}
    catch(_){$('printerError').textContent='Полноэкранный режим недоступен';}
  };
  document.addEventListener('fullscreenchange',()=>{$('farmFull').textContent=document.fullscreenElement?'Выйти из полного экрана':'На весь экран';});
  let historyOffset=0, historyRequest=0, historyPrinter=0;
  const historyLimit=20;
  let historyController;
  const reportZone=data=>data.zone==='МСК'?'Europe/Moscow':data.zone;
  function showUsage(data){
      const panel=$('historyUsage');
      panel.replaceChildren();
      const groups=new Map();
      const states=['printing','paused','idle','unknown'];
      const labels=['Печать','Пауза','Ожидание','Нет данных'];
      const colors=['#269b70','#d99b35','#7195dd','#888888'];
      for(const item of data.items){
        if(!groups.has(item.printer_id))groups.set(item.printer_id,{name:item.printer_name,values:[0,0,0,0]});
        const i=states.indexOf(item.state);
        if(i>=0)groups.get(item.printer_id).values[i]+=Math.max(0,Number(item.seconds)||0);
      }
      const make=(tag,text)=>{const e=document.createElement(tag);e.textContent=text;return e;};
      panel.append(make('h3','Загрузка за зарегистрированное время'));
      if(!groups.size){panel.append(make('p','Пока нет данных'));return;}
      const fmt=s=>[Math.floor(s/3600)?Math.floor(s/3600)+' ч':'',Math.floor(s%3600/60)?Math.floor(s%3600/60)+' мин':'',Math.floor(s%60)+' с'].filter(Boolean).join(' ');
      for(const g of groups.values()){
        const total=g.values.reduce((a,b)=>a+b,0);
        const row=make('div','');row.className='farm-usage-row';
        row.append(make('strong',g.name+' · '+(total?Math.round(g.values[0]*100/total)+'%':'—')));
        const bar=make('div','');bar.style.cssText='display:flex;height:12px;border-radius:5px;overflow:hidden;margin:5px 0';
        g.values.forEach((v,i)=>{if(!v||!total)return;const part=make('span','');part.style.cssText='background:'+colors[i]+';width:'+v*100/total+'%';part.title=labels[i]+': '+fmt(v);bar.append(part);});
        const detail=make('div','');detail.className='farm-usage-detail';g.values.forEach((v,i)=>{const entry=make('span','');const dot=make('i','');dot.style.background=colors[i];entry.append(dot,make('span',labels[i]+': '+fmt(v)));detail.append(entry);});row.append(bar,detail);panel.append(row);
        if(historyPrinter&&total){
          const ring=make('div','');ring.className='farm-usage-ring';
          let start=0;const stops=g.values.map((v,i)=>{const end=start+100*v/total;const stop=colors[i]+' '+start+'% '+end+'%';start=end;return stop;});
          ring.style.background='conic-gradient('+stops.join(',')+')';
          const center=make('strong',Math.round(g.values[0]*100/total)+'%');ring.append(center);row.prepend(ring);bar.remove();row.classList.add('individual');
        }
      }
      const totals=[0,0,0,0];for(const g of groups.values())g.values.forEach((v,i)=>totals[i]+=v);
      const all=totals.reduce((a,b)=>a+b,0);
      panel.append(make('p','Наработка: '+fmt(totals[0])+' · Доступность телеметрии: '+(all?Math.round((all-totals[3])*100/all)+'%':'—')));
      const days=Number($('historyDays').value),hourly=days===1,yearly=days===365;
      const zone=reportZone(data);
      panel.append(make('h3',hourly?'Активность по часам':yearly?'Активность по месяцам':'Активность по дням'));
      let activity=data.activity||[];
      if(yearly){
        const months=new Map();
        const formatter=new Intl.DateTimeFormat('ru-RU',{timeZone:zone,month:'long',year:'numeric'});
        for(const a of activity){
          const key=formatter.format(a.day*1000);
          if(!months.has(key))months.set(key,{day:a.day,seconds:null,hours:0});
          const m=months.get(key);
          m.hours+=a.hours;
          if(a.seconds!=null)m.seconds=(m.seconds||0)+a.seconds;
        }
        activity=[...months.values()];
      }
      const capacity=historyPrinter?1:groups.size;
      const labelsAt=new Intl.DateTimeFormat('ru-RU',{timeZone:zone,...(
        hourly?{day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'}:
        yearly?{month:'short',year:'numeric'}:{day:'2-digit',month:'2-digit',year:'numeric'})});
      panel.append(make('small','Шкала по числу принтеров и часов в интервале'));
      for(const a of activity){
        const row=make('div','');row.className='farm-activity-row';
        row.append(make('small',labelsAt.format(a.day*1000)));
        const bar=make('div','');bar.className='farm-activity-track';
        const fill=make('div','');fill.style.width=Math.min(100,100*a.seconds/(capacity*3600*a.hours))+'%';bar.append(fill);
        row.append(bar,make('small',a.seconds==null?'Нет данных':fmt(a.seconds)));panel.append(row);
      }
      if(!activity.length)panel.append(make('small','Нет зарегистрированной печати'));
      panel.append(make('small','Проценты рассчитаны по записанным интервалам, включая отсутствие телеметрии. Остановки сервера не учтены.'));
  }
  const duration=seconds=>{const m=Math.floor(Math.max(0,seconds)/60);return Math.floor(m/60)+' ч '+m%60+' мин';};
  function showSummary(data){
      const summary=data.summary||{};
      $('historySummary').replaceChildren();
      for(const [label,value] of [['Всего',data.total],['Активные',(summary.running||0)+(summary.pause||0)+(summary.prepare||0)+(summary.slicing||0)],['Завершено',summary.finished||0],['Ошибки',summary.failed||0]]){
        const card=document.createElement('div');card.className='farm-stat';
        const title=document.createElement('small');title.textContent=label;
        const count=document.createElement('strong');count.textContent=value;card.append(title,count);$('historySummary').append(card);
      }
      const completed=(summary.finished||0)+(summary.failed||0);
      $('historyMetrics').textContent=(summary.unknown?'Итог неизвестен: '+summary.unknown+' · ':'')+'Успешность завершённых заданий: '+(completed?Math.round((summary.finished||0)*100/completed)+'%':'—')+' · Наблюдаемая длительность заданий: '+duration(data.metrics?.observed_seconds||0)+' · Средняя длительность завершённых: '+(data.metrics?.avg_seconds==null?'—':duration(data.metrics.avg_seconds))+' · Максимальная: '+(data.metrics?.max_seconds==null?'—':duration(data.metrics.max_seconds));
  }
  function showJobs(data){
      const labels={running:'Печатает',pause:'Пауза',prepare:'Подготовка',slicing:'Подготовка',finished:'Завершено',failed:'Ошибка',unknown:'Итог неизвестен'};
      $('historyRows').replaceChildren();
      const date=v=>v?new Date(v*1000).toLocaleString('ru-RU',{timeZone:reportZone(data)}):'—';
      for(const item of data.items){
        const tr=document.createElement('tr');
        for(const value of [item.printer_name,item.task_name||item.filename||'—',date(item.first_seen),date(item.ended_at),duration((item.ended_at||item.last_seen)-item.first_seen),labels[item.status]||item.status,item.progress==null?'—':item.progress+'%']){
          const td=document.createElement('td');td.textContent=value;td.style.cssText='padding:8px;max-width:260px;overflow-wrap:anywhere;border-bottom:1px solid var(--border-color)';if(tr.children.length===5){td.classList.add('farm-job-status');td.dataset.state=item.status;}
          if(tr.children.length===6&&item.progress!=null){const bar=document.createElement('progress');bar.max=100;bar.value=Math.max(0,Math.min(100,Number(item.progress)||0));td.append(bar);}
          if(tr.children.length===1){td.title=String(value);td.classList.add('farm-history-task');}tr.append(td);
        }
        $('historyRows').append(tr);
      }
      $('historyPage').textContent=data.total? (historyOffset+1)+'–'+Math.min(historyOffset+historyLimit,data.total)+' из '+data.total:'0';
      $('historyPrev').disabled=historyOffset===0;
      $('historyNext').disabled=historyOffset+historyLimit>=data.total;
      $('historyError').textContent=data.total?'':'Нет записей за период';
  }
  async function loadHistory(background=false){
    if(!$('historyDialog').open||document.hidden||(background&&historyController))return;
    historyController?.abort();
    const controller=historyController=new AbortController();
    const token=++historyRequest;
    const stats=!$('historyStatsPane').hidden;
    const days=Number($('historyDays').value);
    const params=new URLSearchParams({days,printer_id:historyPrinter});
    if(!background){
      $('historyError').textContent='Загрузка…';
      $('historyZone').textContent='';
      for(const key of ['historySummary','historyUsage','historyMetrics','historyRows','historyPage'])$(key).replaceChildren();
      $('historyNext').disabled=$('historyPrev').disabled=true;
    }
    if(stats)params.set('include_jobs','true');
    else for(const [key,value] of Object.entries({limit:historyLimit,offset:historyOffset,q:$('historySearch').value,
      status:$('historyStatus').value,sort:$('historySort').value}))params.set(key,value);
    try{
      const data=await api((stats?'/usage?':'/history?')+params,{},controller);
      if(token!==historyRequest)return;
      $('historyError').textContent='';
      $('historyZone').textContent=data.zone+' · '+(days===1?'23 предыдущих часа и текущий неполный час':'Включая текущий неполный день');
      if(stats){showSummary(data.jobs);showUsage(data);}
      else showJobs(data);
    }catch(e){
      if(token===historyRequest)$('historyError').textContent='Не удалось обновить данные. '+e.message;
    }finally{
      if(token===historyRequest)historyController=null;
    }
  }
  function cancelHistory(){
    ++historyRequest;
    historyController?.abort();
    historyController=null;
  }
  function historyTab(stats){
    if($('historyJobsPane').hidden===stats)return;
    $('historyStatsPane').hidden=!stats;$('historyJobsPane').hidden=stats;
    $('historyStatsTab').setAttribute('aria-pressed',String(stats));
    $('historyJobsTab').setAttribute('aria-pressed',String(!stats));
    loadHistory();
  }
  $('historyStatsTab').onclick=()=>historyTab(true);
  $('historyJobsTab').onclick=()=>historyTab(false);
  setInterval(()=>loadHistory(true),10000);
  $('historyDialog').addEventListener('close',cancelHistory);
  document.addEventListener('visibilitychange',()=>{
    if(document.hidden)cancelHistory();
    else loadHistory(true);
  });
  function openHistory(id=0,name=''){
    historyPrinter=id;historyOffset=0;$('historySearch').value='';$('historyStatus').value='';$('historySort').value='newest';
    $('historyDialog').querySelector('h2').textContent='История печати'+(name?' · '+name:'');
    $('historyDialog').showModal();loadHistory();
  }
  $('historyOpen').onclick=()=>openHistory();
  $('historyClose').onclick=()=>$('historyDialog').close();
  $('historyDays').onchange=()=>{historyOffset=0;loadHistory();};
  $('historyRefresh').onclick=()=>loadHistory();
  for(const id of ['historySearch','historyStatus','historySort'])$(id).onchange=()=>{historyOffset=0;loadHistory();};
  $('historyPrev').onclick=()=>{historyOffset=Math.max(0,historyOffset-historyLimit);loadHistory();};
  $('historyNext').onclick=()=>{historyOffset+=historyLimit;loadHistory();};
  let cards = new Map(), polling = false;
  async function api(path = '', options = {}, controller = new AbortController()) {
    const timer = setTimeout(()=>controller.abort(),path==='/discover'?25000:15000);
    try {
      const response=await fetch('/api/printers' + path, {...options,signal:controller.signal,cache:'no-store'});
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error(typeof data.detail === 'string' ? data.detail : 'Ошибка запроса');
      }
      return await response.json();
    } finally { clearTimeout(timer); }
  }
  const previews = new Map();
  const players = new Map();
  function stopVideo(v) {
    const p=players.get(v);
    players.delete(v);
    if(p){p.ws.onmessage=null;p.ws.onerror=null;p.ws.onclose=null;p.ws.close();URL.revokeObjectURL(p.url);}
    v.pause();v.removeAttribute('src');v.load();
    const state=previews.get(v);if(state)state.lastProgress=Date.now();
  }
  function startVideo(v,path) {
    stopVideo(v);
    if(!window.MediaSource){v.title='Браузер не поддерживает MSE';const state=previews.get(v);if(state)state.retryAt=Infinity;else {$('cameraStatus').textContent=v.title;clearCamera();$('cameraRefresh').disabled=false;}return;}
    const ms=new MediaSource(), url=URL.createObjectURL(ms);
    const ws=new WebSocket((location.protocol==='https:'?'wss://':'ws://')+location.host+path);
    ws.binaryType='arraybuffer';
    const p={ws,url,queue:[],bytes:0,sb:null};
    players.set(v,p);v.src=url;v.title='Подключение камеры…';
    const active=()=>players.get(v)===p;
    const fail=()=>{if(active()){v.title='Нет связи · повторное подключение';v.dispatchEvent(new Event('error'));}};
    v.onplaying=()=>{v.title='Прямой эфир';};
    function pump(){
      if(!active()||!p.sb||p.sb.updating)return;
      try{
        const b=p.sb.buffered;
        if(b.length){
          const end=b.end(b.length-1);
          if(end-v.currentTime>4)v.currentTime=Math.max(b.start(b.length-1),end-0.8);
          if(v.currentTime-b.start(0)>12){p.sb.remove(b.start(0),v.currentTime-5);return;}
        }
        if(p.queue.length){const data=p.queue.shift();p.bytes-=data.byteLength;p.sb.appendBuffer(data);}
      }catch(_){fail();}
    }
    function setup(){
      if(!active()||ms.readyState!=='open'||!p.mime||p.sb)return;
      try{p.sb=ms.addSourceBuffer(p.mime);p.sb.addEventListener('updateend',pump);p.sb.addEventListener('error',fail);pump();v.play().catch(()=>{});}catch(_){fail();}
    }
    ms.addEventListener('sourceopen',setup);
    ws.onmessage=e=>{
      if(!active())return;
      if(typeof e.data==='string'){
        try{const m=JSON.parse(e.data);if(m.type==='mse'){p.mime=m.value.startsWith('video/')?m.value:'video/mp4; codecs="'+m.value+'"';setup();}else if(m.type==='error')fail();}catch(_){fail();}
      }else{
        p.bytes+=e.data.byteLength;
        if(p.bytes>8*1024*1024){fail();return;}
        p.queue.push(e.data);pump();
      }
    };
    ws.onerror=fail;ws.onclose=fail;
  }
  function syncVideo(v) {
    const p = previews.get(v);
    if (!p) return;
    if (!document.hidden && p.visible && !document.querySelector('dialog[open]')) {
      if (!v.hasAttribute('src') && Date.now() >= (p.retryAt || 0)) { p.lastProgress=Date.now(); startVideo(v,p.url); }
    } else if (v.hasAttribute('src')) stopVideo(v);
  }
  const observer = new IntersectionObserver(entries => {
    for (const e of entries) {
      const p = previews.get(e.target);
      if (p) { p.visible = e.isIntersecting; syncVideo(e.target); }
    }
  });
  function retryPreview(v) {
    const p=previews.get(v);
    if (!p || !v.hasAttribute('src')) return;
    p.retryAt=Date.now()+10000+Math.random()*3000;
    stopVideo(v);
  }
  setInterval(()=>{
    for(const [v,p] of previews) {
      if(v.hasAttribute('src') && Date.now()-p.lastProgress>25000) retryPreview(v);
      syncVideo(v);
    }
  },5000);
  function syncPreviews() { for (const v of previews.keys()) syncVideo(v); }
  for(const dialog of document.querySelectorAll('dialog')){
    new MutationObserver(syncPreviews).observe(dialog,{attributes:true,attributeFilter:['open']});
  }
  document.addEventListener('visibilitychange',syncPreviews);
  window.addEventListener('pagehide',()=>{for(const v of players.keys())stopVideo(v);});
  window.addEventListener('pageshow',syncPreviews);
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
  const liveVideo = document.createElement('video');
  liveVideo.controls = true; liveVideo.autoplay = true; liveVideo.muted = true; liveVideo.playsInline = true; liveVideo.hidden = true;
  liveVideo.style.cssText='width:100%;max-height:70vh;background:#111827';
  $('cameraImage').after(liveVideo);
  function clearCamera() {
    liveMode = false;
    stopVideo(liveVideo); liveVideo.hidden = true;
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
  cameraDialog.addEventListener('close',()=>{clearCamera();syncPreviews();});
  $('cameraRefresh').onclick = cameraFrame;
  $('cameraLive').onclick = () => {
    if (liveMode) { clearCamera(); cameraFrame(); return; }
    clearCamera();
    liveMode = true;
    $('cameraLive').textContent = 'Остановить эфир';
    $('cameraRefresh').disabled = true;
    $('cameraStatus').textContent = 'Прямой эфир · H.264';
    liveVideo.hidden = false;
    startVideo(liveVideo,'/api/printers/'+cameraId+'/camera/ws');
  };
  liveVideo.addEventListener('ended',()=>{if(liveMode){clearCamera();$('cameraRefresh').disabled=false;$('cameraStatus').textContent='Эфир завершён. Запустите снова.';}});
  liveVideo.addEventListener('error',()=>{if(liveMode){clearCamera();$('cameraRefresh').disabled=false;$('cameraStatus').textContent='Видео недоступно. Попробуйте снова.';}});
  $('cameraImage').addEventListener('error', () => {
    if (liveMode) { clearCamera(); $('cameraRefresh').disabled = false; $('cameraStatus').textContent = 'Эфир недоступен. Попробуйте снова или обновите кадр.'; }
  });
  $('cameraFull').onclick = async () => {
    try { if (document.fullscreenElement) await document.exitFullscreen(); else await (liveMode ? liveVideo : $('cameraImage')).requestFullscreen(); }
    catch (_) { $('cameraStatus').textContent = 'Полноэкранный режим недоступен в этом браузере'; }
  };
  document.addEventListener('visibilitychange', () => { if (document.hidden && liveMode) { clearCamera(); $('cameraRefresh').disabled = false; } });
  $('cameraAuto').onchange = () => { stopCameraTimer(); if ($('cameraAuto').checked && cameraDialog.open && !document.hidden && !$('cameraRefresh').disabled) cameraFrame(); };
  document.addEventListener('visibilitychange', () => { stopCameraTimer(); if (!document.hidden && cameraDialog.open && $('cameraAuto').checked && !$('cameraRefresh').disabled) cameraFrame(); });
  async function load() {
    try {
      const items = await api();
      $('printerError').textContent = '';
      const gallery = $('gallery');
      for (const v of previews.keys()) { observer.unobserve(v); stopVideo(v); }
      previews.clear();
      gallery.replaceChildren();
      cards = new Map();
      if (!items.length) gallery.append(node('div','Принтеры пока не добавлены','empty-models'));
      for (const p of items) {
        const card = node('article','','farm-card');
        card.tabIndex=0;
        card.style.cursor='pointer';
        card.title='История печати · '+p.name;
        card.addEventListener('click',e=>{
          if(e.target.closest('button,video,a,input,select,textarea,[role="button"]'))return;
          if(window.getSelection()?.toString())return;
          openHistory(p.id,p.name);
        });
        card.addEventListener('keydown',e=>{
          if(e.target===card&&(e.key==='Enter'||e.key===' ')){e.preventDefault();openHistory(p.id,p.name);}
        });
        const body = card;
        const header = node('div','','farm-card-head');
        header.append(node('strong',p.name,'farm-card-title'),node('strong','Ожидание','farm-status'));
        body.append(header,node('p',(p.model.toUpperCase()==='O1S'?'H2S':p.model)+' · '+p.host,'farm-card-meta farm-detail'),node('small',p.serial,'farm-detail'),node('p',p.enabled?'Ожидает подключения':'Мониторинг отключён'));
        const telemetry = node('div','','farm-telemetry');
        body.lastChild.remove();
        body.append(telemetry);
        cards.set(String(p.id), telemetry);
        if (document.body.dataset.camera === '1' && p.enabled && p.has_access_code) {
          if (p.camera_preview) {
            const v = document.createElement('video');
            v.className='farm-preview-video';
            v.muted=true; v.autoplay=true; v.playsInline=true;
            v.style.cssText='width:100%;aspect-ratio:16/9;object-fit:contain;background:#111827;border-radius:10px';
            previews.set(v,{visible:false,lastProgress:Date.now(),url:'/api/printers/'+p.id+'/camera/ws?preview=true'});
            v.addEventListener('error',()=>retryPreview(v));
            v.addEventListener('ended',()=>retryPreview(v));
            v.addEventListener('timeupdate',()=>{const p=previews.get(v);if(p)p.lastProgress=Date.now();});
            v.tabIndex=0; v.setAttribute('role','button'); v.setAttribute('aria-label','Открыть камеру '+p.name);
            v.style.cursor='pointer';
            v.onclick=()=>camera.click();
            v.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();camera.click();}};
            body.insertBefore(v,telemetry);
            observer.observe(v);
          }
          const camera = node('button','Открыть камеру','btn farm-camera-button');
          camera.onclick = () => {
            cameraId = p.id;
            $('cameraTitle').textContent = 'Камера · '+p.name;
            cameraDialog.showModal();
            syncPreviews();
            $('cameraAuto').checked = false;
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
            if (!await workUI.ask('Удалить принтер «'+p.name+'»?', 'Удалить',true)) return;
            del.disabled = true;
            try { await api('/'+p.id,{method:'DELETE'}); await load(); }
            catch(e) { $('printerError').textContent=e.message; }
            finally { del.disabled=false; }
          };
          actions.append(edit,del); body.append(actions);
        }
        gallery.append(card);
      }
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
  function drawAms(el, data) {
    const panel=node('div','','farm-ams');
    panel.style.cssText='display:grid;gap:6px;margin-top:8px';
    if (!data || !Array.isArray(data.ams)) {panel.append(node('small','AMS: нет данных'));el.append(panel);return;}
    if (!data.ams.length) {panel.append(node('small','AMS не подключён'));el.append(panel);return;}
    for (const unit of data.ams) {
      const uid=Number(unit.id);
      const head=node('small','AMS '+(Number.isInteger(uid)?uid+1:'')+' · '+(unit.temp && Number.isFinite(Number(unit.temp))?unit.temp+' °C':'—')+' · влажность: '+(unit.humidity_raw?unit.humidity_raw+' (датчик)':'—'));
      panel.append(head);
      if(Array.isArray(unit.tray))panel.append(node('small','Занято: '+unit.tray.filter(t=>t.tray_type).length+' из '+unit.tray.length,'farm-detail'));
      const slots=node('div','','farm-ams-slots');
      slots.style.cssText='display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:4px';
      for(const tray of (Array.isArray(unit.tray)?unit.tray:[])) {
        const tid=Number(tray.id), active=Number(data.tray_now)===uid*4+tid && Number(data.tray_now)<254;
        const filled=Boolean(tray.tray_type);
        const tile=node('div','','farm-ams-slot');
        tile.style.cssText='min-width:0;text-align:center;padding:4px;border:1px solid #8886;border-radius:7px;display:grid;justify-items:center;gap:3px';
        if(active&&filled){tile.style.borderColor='#22a06b';tile.style.boxShadow='inset 0 0 0 1px #22a06b';}
        const spool=node('span','');
        const color=/^[0-9a-f]{8}$/i.test(tray.tray_color||'')?'#'+tray.tray_color.slice(0,6):'transparent';
        spool.style.cssText='width:24px;height:24px;border-radius:50%;border:1px solid #888;display:grid;place-items:center;background:'+(filled?color:'transparent');
        const hub=node('span','');hub.style.cssText='width:7px;height:7px;border-radius:50%;background:#888';if(filled)spool.append(hub);
        const remain=Number(tray.remain);
        tile.append(node('small','A'+(tid+1)),spool,node('small',filled?tray.tray_type:'Пусто'),node('small',filled&&remain>0&&remain<=100?remain+'%':'Остаток: —',filled&&remain>0&&remain<=100?'':'farm-detail'));
        if(active&&filled)tile.title='Выбранная катушка';
        slots.append(tile);
      }
      panel.append(slots);
    }
    el.append(panel);
  }
  function drawStatus(el,s) {
    el.replaceChildren();
    const live = s.status === 'connected';
    const label = live ? (jobs[s.gcode_state] || 'В сети') : (states[s.status] || 'Нет данных');
    const badge = node('strong',label,'farm-status');
    badge.dataset.status = live ? ({RUNNING:'printing',FINISH:'finished',FAILED:'failed',PAUSE:'paused',IDLE:'idle'}[s.gcode_state] || s.status) : s.status;
    const header = el.parentElement.querySelector('.farm-card-head');
    header.lastElementChild.replaceWith(badge);
    if (live) {
      const active = ['RUNNING','PAUSE','PREPARE','SLICING'].includes(s.gcode_state);
      if (active) {
        const file = typeof s.gcode_file === 'string' ? s.gcode_file.split(/[\\/]/).pop() : '';
        const task = s.subtask_name || '';
        el.append(node('p','Файл: '+(file || 'Не передан принтером'),'farm-detail'));
        if (task && task !== file) el.append(node('small','Задание: '+task,'farm-detail farm-task-name'));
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
      drawAms(el,s.ams);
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
