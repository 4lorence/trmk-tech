(() => {
  const $ = id => document.getElementById(id);
  const manage = document.body.dataset.manage === '1';
  const form = $('printerForm'), editor = $('printerEditor');
  let current = null;
  const canCamera = document.body.dataset.camera === '1';
  const views = ['compact','detail','cameras','tv','problems'];
  const prefKey='farm-view-v2.'+document.getElementById('drawer')?.dataset.account;
  let prefs={};
  try {
    prefs=JSON.parse(localStorage.getItem(prefKey)||'{}')||{};
    if(typeof prefs!=='object'||Array.isArray(prefs))prefs={};
    prefs.view ??= localStorage.getItem('farm-view')||'compact';
    prefs.ams ??= localStorage.getItem('farm-ams')!=='hide';
  }catch(_){}
  if(!views.includes(prefs.view)||(prefs.view==='cameras'&&!canCamera))prefs.view='compact';
  const sorts=['name','problem','remaining','progress','idle','manual'];
  if(!sorts.includes(prefs.sort))prefs.sort='name';
  prefs.order=Array.isArray(prefs.order)?prefs.order.filter(id=>typeof id==='string'):[];
  prefs.auto=prefs.auto===true;
  // The old default of two streams unintentionally hid cameras. Migrate once.
  if(prefs.streamVersion!==1){
    if(prefs.limit===undefined||prefs.limit===2)prefs.limit='all';
    prefs.streamVersion=1;
  }
  prefs.limit=['all',0,1,2,4].includes(prefs.limit)?prefs.limit:'all';
  prefs.density=['small','standard','large'].includes(prefs.density)?prefs.density:'standard';
  document.body.dataset.density=prefs.density;
  function savePrefs(){try{localStorage.setItem(prefKey,JSON.stringify(prefs));}catch(_){}}
  function setView(view){
    if(!views.includes(view)||(view==='cameras'&&!canCamera))return;
    prefs.view=view;
    document.body.dataset.view=view;
    $('farmView').value=view;
    $('toggleAms').hidden=['tv','cameras'].includes(view);
    $('densityOption').hidden=view!=='compact';
    savePrefs();
    applyView();
    showDrafts();
  }
  function setAms(show){
    prefs.ams=show;
    document.body.dataset.ams=show?'show':'hide';
    $('toggleAms').setAttribute('aria-pressed',String(show));
    $('toggleAms').textContent=show?'Скрыть AMS':'Показать AMS';
    savePrefs();
  }
  if(!canCamera)$('farmView').querySelector('[value=cameras]').remove();
  $('previewOption').hidden=!canCamera;
  $('farmView').onchange=()=>{clearIdle();clearPrinterLink();setView($('farmView').value);};
  $('toggleAms').onclick=()=>setAms(!prefs.ams);
  $('farmSort').value=prefs.sort;
  const showSort = () => { $('sortLabel').textContent = $('farmSort').selectedOptions[0].textContent; };
  showSort();
  $('farmAutoSort').checked=prefs.auto;
  $('farmAutoSort').disabled=prefs.sort==='manual';
  $('farmPreviewLimit').value=String(prefs.limit);
  $('farmDensity').value=prefs.density;
  $('farmDensity').onchange=()=>{prefs.density=$('farmDensity').value;document.body.dataset.density=prefs.density;savePrefs();scheduleFit();};
  $('farmSort').onchange=()=>{
    if($('farmSort').value==='manual'&&prefs.sort!=='manual'&&!prefs.order.length)prefs.order=orderedIds();
    prefs.sort=$('farmSort').value;
    showSort();
    $('farmAutoSort').disabled=prefs.sort==='manual';
    savePrefs();arrange();applyView();
  };
  $('farmAutoSort').onchange=()=>{prefs.auto=$('farmAutoSort').checked;savePrefs();if(prefs.auto)arrange();};
  $('farmReorder').onclick=()=>{arrange();applyView();$('farmOptions').open=false;};
  $('farmReload').onclick=()=>{$('farmOptions').open=false;load();};
  $('farmPreviewLimit').onchange=()=>{prefs.limit=$('farmPreviewLimit').value==='all'?'all':Number($('farmPreviewLimit').value);savePrefs();syncPreviews();};
  document.addEventListener('click',e=>{if(!$('farmOptions').contains(e.target))$('farmOptions').open=false;});
  $('farmFull').onclick=async()=>{
    $('farmOptions').open=false;
    try{if(document.fullscreenElement)await document.exitFullscreen();else await document.documentElement.requestFullscreen();}
    catch(_){$('printerError').textContent='Полноэкранный режим недоступен';}
  };
  document.addEventListener('fullscreenchange',()=>{
    document.body.classList.toggle('farm-fullscreen',Boolean(document.fullscreenElement));
    $('farmFull').textContent=document.fullscreenElement?'Выйти из полного экрана':'На весь экран';
  });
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
      $('historyError').textContent=data.total?'':($('historySearch').value||$('historyStatus').value?'Нет совпадений. Измените поиск или сбросьте фильтры.':'Нет записей за период');
  }
  async function loadHistory(background=false){
    if(!$('historyDialog').open||document.hidden||(background&&historyController))return;
    historyController?.abort();
    const controller=historyController=new AbortController();
    const token=++historyRequest;
    const stats=!$('historyStatsPane').hidden;
    workUI.filters(['historySearch','historyStatus'],$('historyReset'),!!($('historySearch').value||$('historyStatus').value||$('historySort').value!=='newest'),$('historyPage'));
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
  const historyFields=['historySearch','historyStatus','historySort','historyDays'];
  let savedHistory=workUI.read().history||{},historyOpened=false;
  const snapshotHistory=()=>historyOpened?{printer:historyPrinter,...workUI.values(historyFields),stats:!$('historyStatsPane').hidden}:savedHistory;
  workUI.remember(()=>({history:snapshotHistory()}),null,d=>({history:{historyDays:d.history.historyDays,historySort:d.history.historySort,stats:d.history.stats}}));
  function openHistory(id=0,name=''){
    const saved=snapshotHistory();
    historyPrinter=id;historyOpened=true;historyOffset=0;$('historySearch').value='';$('historyStatus').value='';$('historySort').value='newest';
    workUI.apply(['historyDays','historySort'],saved);
    if(saved.printer===id)workUI.apply(historyFields,saved);
    if(typeof saved.stats==='boolean')historyTab(saved.stats);
    $('historyDialog').querySelector('h2').textContent='История печати'+(name?' · '+name:'');
    $('historyDialog').showModal();loadHistory();
  }
  $('historyOpen').onclick=()=>openHistory();
  $('historyClose').onclick=()=>$('historyDialog').close();
  $('historyDays').onchange=()=>{historyOffset=0;loadHistory();};
  $('historyRefresh').onclick=()=>loadHistory();
  for(const id of ['historyStatus','historySort'])$(id).onchange=()=>{historyOffset=0;loadHistory();};
  let historyTimer;
  $('historySearch').oninput=()=>{clearTimeout(historyTimer);historyTimer=setTimeout(()=>{historyOffset=0;loadHistory();},300);};
  $('historyReset').onclick=()=>{
    const old=workUI.values(historyFields);
    clearTimeout(historyTimer);$('historySearch').value='';$('historyStatus').value='';$('historySort').value='newest';
    historyOffset=0;loadHistory();toast('Фильтры сброшены','info',()=>{workUI.apply(historyFields,old);historyOffset=0;loadHistory();});
  };
  $('historyPrev').onclick=()=>{historyOffset=Math.max(0,historyOffset-historyLimit);loadHistory();};
  $('historyNext').onclick=()=>{historyOffset+=historyLimit;loadHistory();};
  let cards=new Map(), readings=new Map(), polling=false, loading=false, initialOrder=true, feedOK=false;
  let lastSuccess=0, dragged=null, pollGeneration=0;
  const collator=new Intl.Collator('ru',{numeric:true,sensitivity:'base'});
  const states = {disabled:'Мониторинг отключён',not_configured:'Нет Access Code',connecting:'Подключение',connected:'В сети',waiting:'Ожидание данных',offline:'Не в сети',connection_error:'Ошибка подключения',configuration_error:'Ошибка настройки',unknown:'Нет данных'};
  const jobs = {RUNNING:'Печатает',PAUSE:'Пауза',FINISH:'Завершено',FAILED:'Ошибка печати',IDLE:'Свободен',PREPARE:'Подготовка',SLICING:'Подготовка'};
  function stateOf(s){
    if(s.status!=='connected')return s.status||'unknown';
    if(s.gcode_state==='FAILED'||hasError(s))return 'failed';
    return {RUNNING:'printing',FINISH:'finished',PAUSE:'paused',IDLE:'idle',PREPARE:'preparing',SLICING:'preparing'}[s.gcode_state]||'connected';
  }
  function hasError(s){const v=s.print_error;return v!==undefined&&v!==null&&String(v).trim()!==''&&Number(v)!==0;}
  const problemStates=new Set(['failed','paused','offline','connection_error','configuration_error','waiting','not_configured','unknown']);
  function orderedIds(){return [...$('gallery').querySelectorAll('[data-printer-id]')].map(e=>e.dataset.printerId);}
  function arrange(){
    const ids=orderedIds(),index=new Map(prefs.order.map((id,i)=>[id,i]));
    const metric=(id,field)=>{const s=readings.get(id)||{};const v=number(s[field]);return ['printing','paused','preparing'].includes(stateOf(s))&&v!==null&&v>=0?v:null;};
    const sorted=ids.slice().sort((a,b)=>{
      const x=stateOf(readings.get(a)||{}),y=stateOf(readings.get(b)||{});
      let cmp=0;
      if(prefs.sort==='manual')cmp=(index.get(a)??Infinity)-(index.get(b)??Infinity);
      if(prefs.sort==='problem')cmp=Number(problemStates.has(y))-Number(problemStates.has(x));
      if(prefs.sort==='idle')cmp=Number(['idle','finished'].includes(y))-Number(['idle','finished'].includes(x));
      if(prefs.sort==='remaining')cmp=(metric(a,'mc_remaining_time')??Infinity)-(metric(b,'mc_remaining_time')??Infinity);
      if(prefs.sort==='progress')cmp=(metric(b,'mc_percent')??-1)-(metric(a,'mc_percent')??-1);
      return cmp||collator.compare(cards.get(a).parentElement.dataset.name,cards.get(b).parentElement.dataset.name)||Number(a)-Number(b);
    });
    if(sorted.some((id,i)=>id!==ids[i])){
      // Move only cards that changed position; never rebuild video nodes.
      const gallery=$('gallery');
      for(let i=0;i<sorted.length;i++){
        const card=cards.get(sorted[i]).parentElement;
        if(gallery.children[i]!==card)gallery.insertBefore(card,gallery.children[i]||null);
      }
    }
    if(prefs.sort==='manual'){prefs.order=sorted;savePrefs();}
    updateOrderButtons();
  }
  function moveCard(from,to){
    if(prefs.sort!=='manual'||!cards.has(from)||!cards.has(to)||from===to)return;
    const ids=orderedIds(),target=ids.indexOf(to);
    ids.splice(ids.indexOf(from),1);ids.splice(target,0,from);
    prefs.order=ids;savePrefs();arrange();applyView();
  }
  function updateOrderButtons(){
    const visible=orderedIds().filter(id=>!cards.get(id).parentElement.hidden);
    visible.forEach((id,i)=>{
      const card=cards.get(id).parentElement;
      card.querySelector('.farm-up').disabled=i===0;
      card.querySelector('.farm-down').disabled=i===visible.length-1;
    });
  }
  let noticeTarget=null;
  let idleOnly = new URLSearchParams(location.search).get('show') === 'idle';
  function clearIdle() {
    if (!idleOnly) return;
    idleOnly = false;
    const url = new URL(location.href);
    url.searchParams.delete('show');
    history.replaceState(null, '', url);
  }
  function clearPrinterLink(){
    noticeTarget=null;
    if(/^#printer-\d+$/.test(location.hash))history.replaceState(null,'',location.pathname+location.search);
    for(const card of document.querySelectorAll('.farm-card.result-focus'))card.classList.remove('result-focus');
  }
  $('farmReturn').onclick=()=>{clearIdle();clearPrinterLink();applyView();};
  function revealPrinter(){
    const match=location.hash.match(/^#printer-(\d+)$/);
    if(!match){
      if(noticeTarget){clearPrinterLink();applyView();}
      return;
    }
    const card=cards.get(match[1])?.parentElement;
    if(!card){
      if(!loading && $('farmEmpty'))window.toast?.('Принтер больше недоступен','info');
      return;
    }
    // Не меняем сохранённый режим «Проблемы» при переходе из уведомления.
    for(const other of document.querySelectorAll('.farm-card.result-focus'))other.classList.remove('result-focus');
    noticeTarget=match[1];
    applyView();
    requestAnimationFrame(()=>{
      card.focus({preventScroll:true});
      card.scrollIntoView({block:'center'});
      card.classList.remove('result-focus');
      requestAnimationFrame(()=>card.classList.add('result-focus'));
    });
  }
  window.addEventListener('hashchange',revealPrinter);
  function applyView(){
    let shown=0;
    $('farmReturn').hidden=!idleOnly;
    $('farmReturn').textContent=idleOnly ? 'Свободные принтеры · Снять фильтр' : 'Вернуться к списку проблем';
    for(const [id,el] of cards){
      const card=el.parentElement;
      const filtered=idleOnly ? !['idle','finished'].includes(stateOf(readings.get(id)||{})) :
        prefs.view==='problems' && (!readings.has(id) || !problemStates.has(stateOf(readings.get(id))));
      card.hidden=filtered && id!==noticeTarget;
      if(filtered && id===noticeTarget)$('farmReturn').hidden=false;
      card.querySelector('.farm-order').hidden=prefs.sort!=='manual';
      card.querySelector('.farm-grip').draggable=prefs.sort==='manual';
      if(!card.hidden)shown++;
    }
    const empty=$('farmEmpty');
    if(empty){
      empty.hidden=shown>0;
      if(cards.size&&!shown)empty.textContent=!readings.size?'Проверяем связь…':idleOnly?'Свободных принтеров нет':'Нет принтеров, требующих внимания';
    }
    $('farmShown').hidden=shown===cards.size;
    $('farmShown').textContent=shown+' из '+cards.size;
    updateOrderButtons();syncPreviews();scheduleFit();
  }
  // Fit two rows to the actual usable viewport, not a hard-coded screen resolution.
  // Never squeeze cards on a narrow phone or a deliberately enlarged density.
  let fitQueued=false;
  function scheduleFit(){
    if(fitQueued)return;
    fitQueued=true;
    requestAnimationFrame(()=>{
      fitQueued=false;
      const gallery=$('gallery'), count=[...cards.values()].filter(el=>!el.parentElement.hidden).length;
      const grid=prefs.view==='compact'&&count>=5&&count<=8&&gallery.clientWidth>=820;
      const row=Math.floor((innerHeight-gallery.getBoundingClientRect().top-window.scrollY-22)/2);
      const minimum=(prefs.density==='small'?220:238)+(prefs.sort==='manual'?28:0);
      const fit=grid&&prefs.density!=='large'&&row>=minimum;
      gallery.dataset.fourColumns=String(grid);
      gallery.dataset.fit=String(fit);
      if(fit)gallery.style.setProperty('--farm-fit-row',row+'px');
      else gallery.style.removeProperty('--farm-fit-row');
    });
  }
  const fitObserver=new ResizeObserver(scheduleFit);
  for(const el of document.querySelectorAll('.farm-heading,.farm-overview,.farm-controls,#gallery,#discoveryResults,#printerError'))fitObserver.observe(el);
  window.addEventListener('resize',scheduleFit);
  document.addEventListener('fullscreenchange',scheduleFit);
  async function api(path = '', options = {}, controller = new AbortController()) {
    const timer = setTimeout(()=>controller.abort(),path==='/discover'?25000:15000);
    try {
      const response=await fetch('/api/printers' + path, {...options,signal:controller.signal,cache:'no-store'});
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error(typeof data.detail === 'string' ? data.detail : 'Ошибка запроса');
      }
      const data=await response.json();
      if(path==='/status'&&$('farmPending')){
        const marker=response.headers.get('X-TRMK-Receipts');
        if(marker)document.dispatchEvent(new CustomEvent('trmk:receipts',{detail:marker}));
      }
      return data;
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
    v.onloadeddata=v.onplaying=()=>{
      if(!active())return;
      p.hasFrame=true;
      v.title='Прямой эфир';
      const preview=previews.get(v);
      if(preview)preview.label.textContent='● Эфир';
    };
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
  const noCamera = new Set(['disabled','not_configured','offline','connection_error','configuration_error']);
  function eligible(v,p){
    const state=stateOf(readings.get(p.id)||{});
    return feedOK&&!document.hidden&&(prefs.limit==='all'||p.visible)&&!v.closest('[hidden]')&&
      ['compact','detail','cameras','problems'].includes(prefs.view)&&
      !document.querySelector('dialog[open]:not(#farmAlerts,#receipt,#farmReceiptList)')&&
      state!=='unknown' && !noCamera.has(state);
  }
  function previewLabel(v,p,wanted,now){
    if(prefs.limit===0)return 'Камера выключена';
    if(!readings.has(p.id))return 'Проверяем связь…';
    if(!feedOK)return 'Нет связи с сервером';
    const state=stateOf(readings.get(p.id));
    if(noCamera.has(state))return 'Камера недоступна';
    if(state==='unknown')return 'Нет данных о принтере';
    if(wanted.has(v))return players.get(v)?.hasFrame?'● Эфир':'Подключаем камеру…';
    if(!eligible(v,p))return 'Пауза';
    if(p.retryAt>now)return p.retryAt===Infinity?'Видео не поддерживается':'Переподключение…';
    return 'Ожидание';
  }
  function syncPreviews(){
    const now=Date.now();
    const eligibleVideos=[...document.querySelectorAll('#gallery video')].filter(v=>{
      const p=previews.get(v);return p&&eligible(v,p)&&now>=(p.retryAt||0);
    });
    const wanted=new Set(prefs.limit==='all'?eligibleVideos:eligibleVideos.slice(0,prefs.limit));
    for(const [v,p] of previews){
      if(!wanted.has(v)&&v.hasAttribute('src'))stopVideo(v);
      const label=previewLabel(v,p,wanted,now);
      if(p.label.textContent!==label)p.label.textContent=label;
    }
    for(const v of wanted)if(!v.hasAttribute('src')){
      const p=previews.get(v);p.lastProgress=now;startVideo(v,p.url);
    }
    $('farmPreviewInfo').hidden=!canCamera||!['compact','detail','cameras','problems'].includes(prefs.view);
    $('farmPreviewInfo').textContent=prefs.limit==='all'?'Камеры: все':prefs.limit===0?'Камеры: выключены':'Камеры: до '+prefs.limit;
  }
  const observer=new IntersectionObserver(entries=>{
    for(const e of entries){const p=previews.get(e.target);if(p)p.visible=e.isIntersecting;}
    syncPreviews();
  });
  function retryPreview(v){
    const p=previews.get(v);
    if(!p||!v.hasAttribute('src'))return;
    p.retryAt=Date.now()+10000+Math.random()*3000;stopVideo(v);syncPreviews();
  }
  setInterval(()=>{
    for(const [v,p] of previews)if(v.hasAttribute('src')&&Date.now()-p.lastProgress>25000)retryPreview(v);
    syncPreviews();
  },5000);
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
    workUI.track(form);editor.showModal();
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
  document.addEventListener('visibilitychange', () => { if (document.hidden && cameraDialog.open) { clearCamera(); $('cameraRefresh').disabled = false; $('cameraStatus').textContent='Камера приостановлена'; } });
  $('cameraAuto').onchange = () => { stopCameraTimer(); if ($('cameraAuto').checked && cameraDialog.open && !document.hidden && !$('cameraRefresh').disabled) cameraFrame(); };
  document.addEventListener('visibilitychange', () => { stopCameraTimer(); if (!document.hidden && cameraDialog.open && $('cameraAuto').checked && !$('cameraRefresh').disabled) cameraFrame(); });
  async function load(boot) {
    if(loading)return;loading=true; ++pollGeneration;polling=false;
    try {
      // Независимые запросы. До получения списка и статусов камеры не запускаем.
      const list = boot?.list || api();
      const firstStatus = boot?.status || api('/status').catch(() => null);
      const items = await list;
      if (!Array.isArray(items)) throw Error('Не удалось получить список принтеров');
      $('printerError').textContent = '';
      const gallery = $('gallery');
      for (const v of previews.keys()) { observer.unobserve(v); stopVideo(v); }
      previews.clear();
      gallery.replaceChildren();
      cards=new Map();readings=new Map();initialOrder=true;
      feedOK=false;

      for (const p of items) {
        const card = node('article','','farm-card');
        card.dataset.printerId=String(p.id);
        card.dataset.name=p.name;
        card.tabIndex=0;
        card.setAttribute('aria-label','История печати · '+p.name);
        card.style.cursor='pointer';
        card.title='История печати · '+p.name;
        card.addEventListener('click',e=>{
          if(e.target.closest('button,video,a,input,select,textarea,.farm-grip,[role="button"],.farm-files'))return;
          if(window.getSelection()?.toString())return;
          openHistory(p.id,p.name);
        });
        card.addEventListener('keydown',e=>{
          if(e.target===card&&(e.key==='Enter'||e.key===' ')){e.preventDefault();openHistory(p.id,p.name);}
        });
        const body = card;
        const id=String(p.id);
        const order=node('div','','farm-order');order.hidden=true;
        const grip=node('span','⠿','farm-grip');grip.title='Перетащить карточку';
        grip.setAttribute('aria-hidden','true');
        grip.ondragstart=e=>{dragged=id;e.dataTransfer.setData('text/plain',id);e.dataTransfer.effectAllowed='move';};
        grip.ondragend=()=>{dragged=null;};
        card.ondragover=e=>{if(dragged&&prefs.sort==='manual')e.preventDefault();};
        card.ondrop=e=>{if(dragged){e.preventDefault();moveCard(dragged,id);dragged=null;}};
        for(const [direction,cls,label] of [[-1,'farm-up','Выше'],[1,'farm-down','Ниже']]){
          const button=node('button',label,'btn '+cls);
          button.setAttribute('aria-label',p.name+' · '+label);
          button.onclick=()=>{const ids=orderedIds().filter(x=>!cards.get(x).parentElement.hidden);moveCard(id,ids[ids.indexOf(id)+direction]);};
          order.append(button);
        }
        order.prepend(grip);body.append(order);
        const header = node('div','','farm-card-head');
        header.append(node('strong',p.name,'farm-card-title'),node('strong','Проверяем…','farm-status'));
        body.append(header,node('p',(p.model.toUpperCase()==='O1S'?'H2S':p.model)+' · '+p.host,'farm-card-meta farm-detail'),node('small',p.serial,'farm-detail'));
        const telemetry = node('div','','farm-telemetry');
        // До первого ответа статуса занимаем те же строки, что и при печати.
        telemetry.setAttribute('aria-busy','true');
        drawQuick(telemetry,{},'pending');
        telemetry.firstElementChild.setAttribute('aria-hidden','true');
        telemetry.append(node('div','','farm-expanded-telemetry'));
        body.append(telemetry);
        body.append(node('small','Ожидает данных','farm-last-seen'));
        cards.set(String(p.id), telemetry);
        if (document.body.dataset.camera === '1' && p.enabled && p.has_access_code) {
          if (p.camera_preview) {
            const v = document.createElement('video');
            v.className='farm-preview-video';
            v.muted=true; v.autoplay=true; v.playsInline=true;
            v.style.cssText='width:100%;aspect-ratio:16/9;object-fit:contain;background:#111827;border-radius:10px';
            const frame=node('div','','farm-camera-frame'), label=node('small','Проверяем связь…','farm-camera-label');
            frame.append(v,label);
            previews.set(v,{id,label,visible:false,lastProgress:Date.now(),url:'/api/printers/'+p.id+'/camera/ws?preview=true'});
            v.addEventListener('error',()=>retryPreview(v));
            v.addEventListener('ended',()=>retryPreview(v));
            v.addEventListener('timeupdate',()=>{const p=previews.get(v);if(p)p.lastProgress=Date.now();});
            v.tabIndex=0; v.setAttribute('role','button'); v.setAttribute('aria-label','Открыть камеру '+p.name);
            v.style.cursor='pointer';
            v.onclick=()=>camera.click();
            v.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();camera.click();}};
            body.insertBefore(frame,telemetry);
            observer.observe(v);
          }
          const camera = node('button','Открыть камеру','btn farm-camera-button');
          if(p.camera_preview)camera.classList.add('farm-camera-has-preview');
          camera.onclick = () => {
            cameraId = p.id;
            $('cameraTitle').textContent = 'Камера · '+p.name;
            cameraDialog.showModal();
            syncPreviews();
            $('cameraAuto').checked = false;
            $('cameraLive').click();
          };
          body.append(camera);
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
      const empty=node('div','','empty-models ui-empty');
      empty.id='farmEmpty';
      if(!items.length){
        empty.append(node('strong','Принтеры пока не добавлены'));
        if(manage){
          const add=node('button','Добавить принтер','btn btn-primary');
          add.onclick=()=>$('addPrinter').click();
          empty.append(add);
        }
      }
      gallery.append(empty);
      arrange();applyView();
      await refresh(firstStatus);
    } catch(e) {
      $('printerError').textContent=e.message;
      if(!cards.size){
        const error=node('div','','empty-models ui-empty');
        const retry=node('button','Повторить','btn btn-ghost');
        retry.onclick=()=>{retry.disabled=true;load().then(revealPrinter);};
        error.append(node('strong','Не удалось загрузить список'),retry);
        $('gallery').replaceChildren(error);
      }
    } finally {loading=false;}
  }
  const discover = $('discoverPrinters');
  discover.hidden = !manage;
  discover.onclick = async () => {
    $('farmOptions').open=false;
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
  $('cancelPrinter').onclick = workUI.protectDialog(editor,form);
  form.onsubmit = async e => {
    e.preventDefault();
    if (!manage) return;
    const submit = form.querySelector('[type=submit]');
    const release=workUI.start(form,submit);if(!release)return;
    const data = Object.fromEntries(new FormData(form));
    data.enabled=form.elements.enabled.checked;
    data.camera_preview=form.elements.camera_preview.checked;
    try {
      await api(current?'/'+current.id:'',{method:current?'PUT':'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
      workUI.clean(form);editor.close();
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
    finally { release(); }
  };
  function number(v) { return typeof v === 'number' && Number.isFinite(v) ? v : null; }
  function drawAms(el, data) {
    const panel=node('div','','farm-ams');
    panel.style.cssText='display:grid;gap:6px;margin-top:8px';
    if (!data || !Array.isArray(data.ams)) {panel.append(node('small','AMS: нет данных'));el.append(panel);return;}
    if (!data.ams.length) {panel.append(node('small','AMS не подключён'));el.append(panel);return;}
    for (const unit of data.ams) {
      const uid=Number(unit.id);
      const head=node('small','AMS '+(Number.isInteger(uid)?uid+1:''));
      head.append(node('span',' · '+(unit.temp && Number.isFinite(Number(unit.temp))?unit.temp+' °C':'—')+' · влажность: '+(unit.humidity_raw?unit.humidity_raw+' (датчик)':'—'),'farm-detail'));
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
  function ageText(stamp){
    if(number(stamp)===null)return 'Нет ответа принтера';
    const sec=Math.max(0,Math.floor(Date.now()/1000-stamp));
    return 'Ответ: '+(sec<60?sec+' с назад':sec<3600?Math.floor(sec/60)+' мин назад':sec<86400?Math.floor(sec/3600)+' ч назад':'более суток назад');
  }
  // Compact cards use a fixed, readable set of rows. The detailed telemetry below
  // remains intact and is available by changing the view.
  // Считаем только полные, однозначные повторы. Обрезанное слайсером имя не даёт количества.
  function groupTask(value) {
    if(typeof value!=='string'||!value.includes(' + '))return '';
    const parts=value.split(' + ').map(s=>s.trim());
    if(!/\.(stl|3mf|obj|step|stp|gcode)$/i.test(parts[0]))return '';
    const same=parts.every(name=>name.replace(/ \d+$/,'')===parts[0]);
    if(!same)return parts[0]+' · и другие';
    const count=parts.length, last=count%10;
    const label=count%100>=11&&count%100<=14?'деталей':last===1?'деталь':last>=2&&last<=4?'детали':'деталей';
    return parts[0].replace(/\.[^.]+$/,'')+' · '+count+' '+label;
  }
  function remainingTime(minutes,s) {
    if(minutes<1){
      if(s.gcode_state==='RUNNING'&&number(s.mc_percent)>=99)return 'Завершается…';
      return minutes>0?'Меньше минуты':'Уточняется';
    }
    const h=Math.floor(minutes/60),m=Math.floor(minutes%60);
    return [h&&h+' ч',m&&m+' мин'].filter(Boolean).join(' ');
  }
  function drawQuick(el,s,state,expandedTask){
    const live=s.status==='connected', active=live&&['RUNNING','PAUSE','PREPARE','SLICING'].includes(s.gcode_state);
    const showJob=live&&(active||['FINISH','FAILED'].includes(s.gcode_state));
    const file=typeof s.gcode_file==='string'?s.gcode_file.split(/[\\/]/).pop():'';
    const task=showJob?(s.subtask_name||file||'Без названия'):live?(state==='idle'?'Готов к работе':'Нет активного задания'):'Телеметрия недоступна';
    const quick=node('div','','farm-quick');
    const title=node('p',task,'farm-quick-task');
    title.title=[task,file&&file!==task?file:'',hasError(s)?'Код ошибки: '+s.print_error:''].filter(Boolean).join(' · ');
    quick.append(title);
    const grouped = groupTask(task);
    if (grouped) {
      const files = node('details','','farm-files');
      files.open = expandedTask === task;
      files.append(node('summary',grouped),node('p',task));
      quick.append(files);
    }
    const percent=showJob?number(s.mc_percent):null, remaining=active?number(s.mc_remaining_time):null;
    const value=percent===null?null:Math.round(Math.max(0,Math.min(100,percent)));
    const line=node('div','','farm-quick-line');
    const completion=node('strong',value===null?'—':value+'%','farm-quick-percent');
    completion.setAttribute('aria-label',value===null?'Прогресс неизвестен':'Готовность '+value+'%');
    const time=node('small',hasError(s)?'Ошибка: '+s.print_error:remaining!==null&&remaining>=0?remainingTime(remaining,s):state==='offline'?'Нет связи':'—','farm-quick-time');
    time.title=time.textContent;
    line.append(completion,time);
    const progress=document.createElement('progress');progress.max=100;progress.value=value??0;
    progress.setAttribute('aria-label','Прогресс печати');progress.style.visibility=value===null?'hidden':'';
    quick.append(line,progress);
    const temp=node('div','','farm-quick-temps');
    for(const [key,label] of [['nozzle_temper','Сопло'],['bed_temper','Стол']]){
      const v=live?number(s[key]):null, part=node('span','');
      part.append(node('small',label+' '),node('b',v===null?'—':Math.round(v)+' °C'));temp.append(part);
    }
    quick.append(temp);
    const ams=node('div','','farm-quick-ams');
    const units=live&&Array.isArray(s.ams?.ams)?s.ams.ams:[];
    const raw=s.ams?.tray_now, selected=raw===null||raw===undefined||raw===''?NaN:Number(raw);
    const unit=units.find(u=>Number(u.id)===Math.floor(selected/4))||units[0];
    if(!unit)ams.append(node('small',live&&Array.isArray(s.ams?.ams)?'AMS не подключён':'AMS: —','farm-quick-ams-empty'));
    else{
      const unitId=Number(unit.id);
      if(units.length>1){
        const label=node('small','AMS '+(unitId+1),'farm-quick-unit');
        label.title='Показан активный AMS; всего модулей: '+units.length+'. Все модули в подробном режиме.';ams.append(label);
      }
      const slots=node('div','','farm-quick-slots');
      for(let slot=0;slot<4;slot++){
        const tray=Array.isArray(unit.tray)?unit.tray.find(t=>Number(t.id)===slot):null, filled=Boolean(tray?.tray_type), active=filled&&selected===unitId*4+slot;
        const chip=node('span','','farm-quick-slot');
        chip.dataset.active=String(active);chip.dataset.filled=String(filled);
        const description='A'+(slot+1)+' · '+(filled?tray.tray_type:'Пусто')+(active?' · Используется':'');
        chip.title=description;chip.setAttribute('aria-label',description);
        const dot=node('i','','farm-quick-dot');
        if(filled&&/^[0-9a-f]{8}$/i.test(tray.tray_color||''))dot.style.background='#'+tray.tray_color.slice(0,6);
        chip.append(dot,node('small',filled?tray.tray_type:'—'));slots.append(chip);
      }
      ams.append(slots);
    }
    quick.append(ams);el.append(quick);
  }
  function idleTime(minutes){
    const hours=Math.floor(minutes/60), rest=minutes%60;
    if(hours>=24)return Math.floor(hours/24)+' д'+(hours%24?' '+hours%24+' ч':'');
    return (hours?hours+' ч':'')+(rest?(hours?' ':'')+rest+' мин':hours?'':'0 мин');
  }
  function drawStatus(el,s){
    const card=el.parentElement,state=stateOf(s),live=s.status==='connected';
    const badge=card.querySelector('.farm-status');
    let statusText=state==='failed'?'Ошибка печати':live?(jobs[s.gcode_state]||'В сети'):(states[state]||'Нет данных');
    const minutes=s.idle_minutes;
    if(['idle','finished'].includes(state)&&Number.isSafeInteger(minutes)&&minutes>=0){
      badge.dataset.idle=minutes<5?'free':minutes<15?'short':minutes<30?'medium':'long';
      badge.title=statusText+' · Свободен '+idleTime(minutes);
      badge.setAttribute('aria-label',badge.title);
      statusText=minutes<5?'Свободен':'Простой '+idleTime(minutes);
    }else if(badge.hasAttribute('data-idle')){
      delete badge.dataset.idle;
      badge.removeAttribute('title');
      badge.removeAttribute('aria-label');
    }
    if(badge.textContent!==statusText)badge.textContent=statusText;
    badge.dataset.status=state;card.dataset.status=state;
    const seen=card.querySelector('.farm-last-seen');
    const age=ageText(s.last_seen);if(seen.textContent!==age)seen.textContent=age;
    seen.title=number(s.last_seen)!==null?new Date(s.last_seen*1000).toLocaleString('ru-RU'):'';
    const {last_seen,connected_at,idle_minutes,...fields}=s;
    const fingerprint=JSON.stringify(fields);
    const endText=()=> 'Окончание ≈ '+new Date((Number(s.last_seen)+Number(s.mc_remaining_time)*60)*1000).toLocaleString('ru-RU',{day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'});
    if(el.dataset.fingerprint===fingerprint){
      const end=el.querySelector('.farm-end');
      if(end&&number(s.last_seen)!==null&&end.textContent!==endText())end.textContent=endText();
      return;
    }
    el.removeAttribute('aria-busy');
    const expandedTask = el.querySelector('.farm-files[open] p')?.textContent;
    el.dataset.fingerprint=fingerprint;el.replaceChildren();
    drawQuick(el,s,state,expandedTask);
    const expanded=node('div','','farm-expanded-telemetry');el.append(expanded);el=expanded;
    if(!live){
      el.append(node('p',state==='disabled'?'Мониторинг отключён в настройках':state==='not_configured'?'Требуется код доступа':'Телеметрия недоступна','farm-unavailable'));
      return;
    }
    const active=['RUNNING','PAUSE','PREPARE','SLICING'].includes(s.gcode_state), showJob=active||['FINISH','FAILED'].includes(s.gcode_state);
    const file=typeof s.gcode_file==='string'?s.gcode_file.split(/[\\/]/).pop():'';
    const task=s.subtask_name||file;
    if(showJob){
      const title=node('p',task||'Название задания не передано','farm-task-name');title.title=task;el.append(title);
      if(file&&file!==task)el.append(node('small',file,'farm-detail farm-task-name'));
      const percent=number(s.mc_percent);
      if(percent!==null){
        const progress=document.createElement('progress');progress.max=100;progress.value=Math.max(0,Math.min(100,percent));progress.setAttribute('aria-label','Прогресс печати');
        const head=node('div','','farm-progress-head');head.append(node('small','Готовность'),node('strong',Math.round(progress.value)+'%'));el.append(head,progress);
      }
    }else el.append(node('p',state==='idle'?'Готов к работе':'Нет активного задания','farm-task-name'));
    const remaining=number(s.mc_remaining_time);
    if(active&&remaining!==null&&remaining>=0){
      const timing=node('div','','farm-timing');
      timing.append(node('p',(remaining>=1?'Осталось ':'')+remainingTime(remaining,s),'farm-eta'));
      if(s.gcode_state==='RUNNING'&&number(s.last_seen)!==null&&remaining>=1&&remaining<525600){
        timing.append(node('small',endText(),'farm-detail farm-end'));
      }
      el.append(timing);
    }
    const temps=node('div','','farm-temps');
    for(const [key,label] of [['nozzle_temper','Сопло'],['bed_temper','Стол'],['chamber_temper','Камера']]){
      const v=number(s[key]),tile=node('span','',key==='chamber_temper'?'farm-detail':'');
      tile.append(node('small',label),node('b',v===null?'—':Math.round(v)+' °C'));temps.append(tile);
    }
    el.append(temps);
    if(active&&number(s.layer_num)!==null&&number(s.total_layer_num)!==null)el.append(node('small','Слой '+s.layer_num+' / '+s.total_layer_num,'farm-detail'));
    const ams=s.ams, selected=Number(ams?.tray_now);
    if(Number.isInteger(selected)&&selected>=0&&selected<254&&Array.isArray(ams?.ams)){
      const tray=ams.ams.flatMap(unit=>(unit.tray||[]).filter(t=>Number(unit.id)*4+Number(t.id)===selected))[0];
      if(tray?.tray_type){
        const material=node('div','','farm-material'),swatch=node('span','','farm-swatch');
        if(/^[0-9a-f]{8}$/i.test(tray.tray_color||''))swatch.style.background='#'+tray.tray_color.slice(0,6);
        material.append(swatch,node('small',tray.tray_type+' · AMS'));el.append(material);
      }
    }
    drawAms(el,s.ams);
    if(hasError(s))el.append(node('p','Код ошибки: '+s.print_error,'farm-error'));
  }
  function summary(){
    const states=[...readings.values()].map(stateOf);
    const counts=[['Всего',cards.size,'all'],['В сети',[...readings.values()].filter(s=>s.status==='connected').length,'connected'],['Печатают',states.filter(x=>x==='printing').length,'printing'],['Свободны',states.filter(x=>['idle','finished'].includes(x)).length,'idle'],['Проблемы',states.filter(x=>problemStates.has(x)).length,'problem']];
    const key=JSON.stringify(counts);
    if($('farmSummary').dataset.counts!==key){
      $('farmSummary').dataset.counts=key;
      $('farmSummary').replaceChildren(...counts.map(([label,n,kind])=>{
        const el=node('div','','farm-stat');el.dataset.kind=kind;el.append(node('small',label),node('strong',n));return el;
      }));
    }
    const feed=$('farmConnection');
    feed.dataset.ok=String(feedOK);
    feed.title=lastSuccess?'Последнее обновление: '+new Date(lastSuccess).toLocaleTimeString('ru-RU'):'';
    feed.textContent=feedOK?'Данные актуальны':'Нет связи с сервером'+(lastSuccess?' · последний ответ '+new Date(lastSuccess).toLocaleTimeString('ru-RU'):'');
  }
  // Отдельно от пятисекундного опроса телеметрии. Не пересоздаём видео и
  // не запрашиваем имена изделий, если у сотрудника нет доступа к приёмке.
  let draftKey='',draftTime=0,draftRequest=0,drafts=new Map();
  function showDrafts(){
    for(const [id,el] of cards){
      const card=el.parentElement, job=drafts.get(id);
      const old=card.querySelector('.farm-draft');
      if(!job){old?.remove();continue;}
      const frame=card.querySelector('.farm-camera-frame');
      const summary=matchMedia('(max-width:760px)').matches&&el.querySelector('.farm-files summary');
      const target=frame&&prefs.view!=='tv'?frame:prefs.view==='compact'?
        summary||el.querySelector('.farm-quick-task'):el.querySelector('p.farm-task-name');
      if(!target)continue;
      const link=old||node('a','','farm-draft');
      link.textContent={new:'Новое изделие',choose:'Уточнить изделие',file:'Без модели'}[job.state];
      link.href=job.model_id?'/models#model-'+job.model_id:'/models#draft-'+job.job_id;
      link.title=job.model_id?'Открыть карточку и добавить файл':'Посмотреть черновик в каталоге';
      if(link.parentElement!==target)target.prepend(link);
    }
  }
  async function syncDrafts(){
    if(!$('printPush'))return;
    const active=[...readings].filter(([,s])=>s.status==='connected'&&
      ['RUNNING','PAUSE','PREPARE','SLICING'].includes(s.gcode_state));
    const key=JSON.stringify(active.map(([id,s])=>[id,s.subtask_name,s.gcode_file,s.task_id,s.subtask_id]));
    if(key!==draftKey){draftKey=key;draftTime=0;drafts.clear();draftRequest++;}
    showDrafts();
    if(!active.length||Date.now()-draftTime<30000)return;
    const seq=++draftRequest;
    draftTime=Date.now();
    try{
      const response=await fetch('/api/print-stock/drafts?pending=false',{cache:'no-store'});
      const rows=response.ok?await response.json():[];
      if(seq!==draftRequest)return;
      drafts=new Map(rows.map(job=>[String(job.printer_id),job]));
      showDrafts();
    }catch{ /* Сбой подсказок не должен прерывать трансляцию. */ }
  }

  async function refresh(firstStatus){
    if(polling)return;
    const token=++pollGeneration;polling=true;
    try{
      const data=await (firstStatus || api('/status'));
      if(!data)throw Error('Нет данных о принтерах');
      if(token!==pollGeneration)return;
      feedOK=true;lastSuccess=Date.now();
      for(const [id,el] of cards){const s=data[id]||{status:'unknown'};readings.set(id,s);drawStatus(el,s);}
      if(initialOrder||prefs.auto&&prefs.sort!=='manual'&&!dragged&&!document.querySelector('dialog[open]')&&!$('gallery').contains(document.activeElement)){arrange();initialOrder=false;}
    }catch(e){
      if(token!==pollGeneration)return;
      feedOK=false;
      for(const [id,el] of cards){const s={status:'unknown',last_seen:readings.get(id)?.last_seen};readings.set(id,s);drawStatus(el,s);}
    }finally{
      if(token===pollGeneration){summary();applyView();polling=false;syncDrafts();}
    }
  }
  setAms(prefs.ams!==false);
  setView(prefs.view);
  const lastPosition = workUI.read().pos;
  load(window.trmkFarmBoot).then(() => {
    revealPrinter();
    if (!window.scrollY && !location.hash && matchMedia('(max-width:760px)').matches)
      workUI.restore(lastPosition);
  });
  delete window.trmkFarmBoot;
  setInterval(()=>{if(!document.hidden&&!loading)refresh();},5000);
  document.addEventListener('visibilitychange',()=>{if(!document.hidden&&!loading)refresh();});
  window.addEventListener('online',()=>{if(!loading)refresh();});
})();
