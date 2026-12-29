'use strict';
(() => {
  const $ = id => document.getElementById(id);
  const el = (tag, text, cls='') => {
    const node = document.createElement(tag);
    if (text != null) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  };
  const button = (text, fn) => {
    const b = el('button', text, 'btn');
    b.type = 'button';
    b.onclick = fn;
    return b;
  };
  const fmt = n => n.toLocaleString('ru-RU');
  const date = t => new Date(t*1000).toLocaleString('ru-RU',{dateStyle:'short',timeStyle:'short'});
  const fold = s => s.trim().toLowerCase().replaceAll('ё','е');
  const tabs = [...document.querySelectorAll('.stock-tabs [data-view]')];
  const writable = !$('deviceTools').hidden;
  const list = $('printList'), dialog = $('receipt'), lines = $('receiptLines');
  const endpoint = '/api/print-stock';
  const base = location.pathname+'?category=3d';
  let models=[], pending=[], journal=[], more=false, view='stock', page=1, seq=0, opening=0;
  let job=null, posting=false, choices=new Map(), ready=false;

  async function api(path='', options={}) {
    const controller = new AbortController();
    const timer = setTimeout(()=>controller.abort(),15000);
    try {
      const response = await fetch(endpoint+path, {cache:'no-store',signal:controller.signal,...options});
      const result = await response.json();
      if (!response.ok) {
        const msg = response.status===401 ? 'Войдите на сайт ещё раз.' :
          typeof result.detail==='string' ? result.detail : 'Проверьте введённые данные.';
        throw Object.assign(Error(msg),{status:response.status});
      }
      return result;
    } catch (e) {
      if (e.status) throw e;
      throw Error('Нет ответа сервера. Проверьте соединение и обновите данные.');
    } finally {clearTimeout(timer);}
  }
  const send = (method, body) => ({method,headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  function status(text='',error=false) {
    $('printStatus').textContent = text;
    $('printStatus').dataset.error = String(error);
    if(error) $('printStatus').append(' ',button('Обновить',()=>load()));
  }
  $('printSection').onchange = () => $('printSection').requestSubmit();

  function pack(m) {
    if (!m.as_set) return 'Поштучно';
    if (m.set_size===1) return 'Комплект';
    const balance=m.made-m.issued, rest=balance%m.set_size;
    return Math.floor(balance/m.set_size)+' компл. по '+m.set_size+' шт.'+(rest?' + '+rest+' шт.':'');
  }
  function stockRow(m) {
    const captions=['Изготовлено','Выдано','Остаток'];
    const row=el('div',null,'print-row'+(m?'':' head'));
    const name=el(m?'a':'span',m?m.title:'Наименование','print-name');
    if(m){
      name.href='/models#model-'+m.id;
      const desc=[m.category,m.material].filter(Boolean).join(' · ');
      if(desc)name.append(el('small',desc));
    }
    row.append(name);
    const unit=m?.as_set && m.set_size===1 ? ' компл.' : ' шт.';
    const numbers=m?[m.made,m.issued,m.made-m.issued]:[];
    for (const [i,caption] of captions.entries()) {
      const value=el('div',m?fmt(numbers[i])+unit:caption,'amount');
      if (m && i===2)value.classList.add(numbers[i]>0?'balance':'zero');
      value.dataset.caption=caption;
      row.append(value);
    }
    row.append(el('div',m?pack(m):'Выдача','pack'));
    return row;
  }

  function activity(r) {
    const queued=view==='queue';
    const row=el('article',null,queued?'print-job':'print-history');
    const printer=el('strong',r.printer||'Из каталога');
    printer.append(el('time',date(queued?r.ended_at:r.created)));
    const detail=el('div');
    detail.append(el('strong',queued?r.task_name||r.filename||'Задание печати':
      r.reason?'Без прихода · '+r.reason:r.title+' · +'+fmt(r.qty)+' '+r.unit));
    const sub=[r.job_id?'№'+r.job_id:'',queued&&r.filename!==r.task_name?r.filename:r.operator];
    detail.append(el('small',sub.filter(Boolean).join(' · ')));
    row.append(printer,detail);
    if(r.job_id)row.append(button(queued?'Принять':'Подробности',()=>openJob(r.job_id)));
    return row;
  }
  function draw(){
    for(const tab of tabs) {
      const on=tab.dataset.view===view;
      tab.classList.toggle('active',on);
      tab.setAttribute('aria-pressed',String(on));
    }
    $('waiting').textContent=String(pending.length);
    $('waiting').dataset.active=String(pending.length>0);
    $('printQuery').hidden=view!=='stock';
    const query=fold($('printQuery').value);
    const stock=view==='stock', historyView=view==='history';
    const rows=stock?models.filter(m=>fold([m.title,m.category,m.material].join(' ')).includes(query)):
      historyView?journal:pending;
    const size=50;
    if(!historyView)page=Math.max(1,Math.min(page,Math.ceil(rows.length/size)));
    const slice=historyView?rows:rows.slice((page-1)*size,page*size);
    const fragment=document.createDocumentFragment();
    if(stock && rows.length)fragment.append(stockRow());
    for(const item of slice) fragment.append(stock?stockRow(item):activity(item));
    if(!slice.length)fragment.append(el('div',stock?query?'По вашему запросу нет изделий.':'В каталоге пока нет активных моделей.':
      historyView?'Здесь появятся новые партии из каталога и с фермы.':'Все партии обработаны. Новые появятся после завершения печати.','empty'));
    list.replaceChildren(fragment);
    list.setAttribute('aria-busy','false');
    $('previous').hidden=page===1;
    $('next').hidden=historyView?!more:page*size>=rows.length;
    $('printTotal').textContent=historyView?'Журнал новых партий · стр. '+page:
      (stock?'Изделий':'Ожидают приёмки')+' · '+fmt(rows.length)+(rows.length>size?' · стр. '+page:'');
  }
  async function load(silent=false) {
    const id=++seq;
    try{
      const [data,log] = await Promise.all([api(),view==='history'?api('/history?page='+page):null]);
      if(id!==seq)return false;
      models=data.models.sort((a,b)=>a.title.localeCompare(b.title,'ru',{numeric:true})||a.id-b.id);
      pending=data.pending;
      if(log){journal=log.items;more=log.more;}
      if(!silent || $('printStatus').dataset.error==='true') status();
      ready=true;
      draw();
      if(target){
        const id=target;
        target=null;
        openJob(id);
      }
      return true;
    }catch(e){
      if(id!==seq)return false;
      list.setAttribute('aria-busy','false');
      if(e.status===401||e.status===403) {
        list.replaceChildren();
        models=[];pending=[];journal=[];ready=false;
        if(dialog.open)dialog.close();
      }
      status(e.message,true);
      return false;
    }
  }
  function switchView(name,n=1) {
    view=name;page=n;load();
  }
  tabs.forEach(b=>b.onclick=()=>switchView(b.dataset.view));
  $('previous').onclick=()=>switchView(view,page-1);
  $('next').onclick=()=>switchView(view,page+1);
  $('printQuery').oninput=()=>{page=1;if(ready)draw();};

  function buildChoices(){
    choices=new Map();
    const seen=new Set(), duplicates=new Set();
    for(const m of models){
      if(seen.has(fold(m.title)))duplicates.add(fold(m.title));
      seen.add(fold(m.title));
    }
    $('products').replaceChildren();
    for(const m of models){
      const label=duplicates.has(fold(m.title))?m.title+' · №'+m.id:m.title;
      choices.set(label,m);
      const option=el('option');
      option.value=label;
      option.label=[m.material,'№'+m.id].filter(Boolean).join(' · ');
      $('products').append(option);
    }
  }

  function addLine(id=null){
    const row=$('productLine').content.firstElementChild.cloneNode(true);
    const input=row.querySelector('.model-input'), qty=row.querySelector('.qty'), hint=row.querySelector('small');
    if(id)input.value=[...choices].find(([,model])=>model.id===id)?.[0]||'';
    const update=()=>{
      const m=choices.get(input.value);
      input.setCustomValidity(m?'':'Выберите изделие из каталога.');
      if(m?.as_set && m.set_size===1){
        hint.textContent='Укажите размер комплекта в карточке модели для приёмки в штуках.';
        input.setCustomValidity(hint.textContent);
        return;
      }
      hint.textContent=m?'На складе '+fmt(m.made-m.issued)+' шт. · '+pack(m):'Выберите изделие из каталога 3D-моделей.';
      if(m?.set_size>1 && qty.valueAsNumber>0 && qty.validity.valid)
        hint.textContent+=' → станет '+pack({...m,made:m.made+qty.valueAsNumber});
    };
    row.querySelector('button').onclick=()=>{
      if(lines.children.length>1)row.remove();
      $('addLine').disabled=false;
    };
    input.oninput=qty.oninput=update;
    input.onfocus=()=>input.select();
    lines.append(row);
    $('addLine').disabled=lines.children.length>=50;
    update();
    return input.value?qty:input;
  }
  $('addLine').onclick=()=>addLine().focus();

  function mode(skip=false,done=false){
    $('receiptResult').hidden=!done;
    $('receiveFields').hidden=skip||done;
    $('skipFields').hidden=!skip||done;
    $('reason').disabled=!skip||done;
    $('reason').required=skip&&!done;
    for(const input of lines.querySelectorAll('input'))input.disabled=skip||done;
    $('skip').hidden=done;
    $('skip').textContent=skip?'Вернуться':'Без прихода';
    $('accept').textContent=done?'Готово':skip?'Закрыть без прихода':'Принять на склад';
    $('receiptError').textContent='';
  }
  async function openJob(id){
    if(!writable||posting||dialog.open)return;
    const requestId=++opening;
    try {
      const data=await api('/jobs/'+id);
      if(requestId!==opening||dialog.open)return;
      job=data;
      history.replaceState(null,'',base+'&job='+data.job_id);
      $('sourcePrinter').textContent=data.printer+' · №'+data.job_id;
      $('sourceTitle').textContent=data.task_name||data.filename||'Задание печати';
      $('sourceDate').textContent=[data.filename!==data.task_name?data.filename:'','Завершено '+date(data.ended_at)].filter(Boolean).join(' · ');
      $('receiptResult').replaceChildren();
      lines.replaceChildren();
      $('reason').value='';
      let focus;
      if(data.processed_at!=null){
        $('receiveTitle').textContent=data.reason?'Закрыто без прихода':'Уже принято на склад';
        mode(false,true);
        const info=$('receiptResult');
        info.append(el('small',data.operator+' · '+date(data.processed_at)));
        if(data.reason)info.append(el('p',data.reason));
        for(const row of data.lines)info.append(el('p',row.title+' · +'+fmt(row.qty)+' шт.'));
        focus=$('accept');
      }else{
        $('receiveTitle').textContent='Приёмка с печати';
        buildChoices();
        mode();
        focus=addLine(data.candidate);
        if(!models.length)$('receiptError').textContent='Сначала добавьте изделие в каталог 3D-моделей.';
      }
      dialog.showModal();
      dialog.querySelector('.receipt-scroll').scrollTop=0;
      focus.focus({preventScroll:true});
    }catch(e){status(e.message,true);}
  }

  $('skip').onclick=()=>mode($('skipFields').hidden);
  $('closeReceipt').onclick=()=>{if(!posting)dialog.close();};
  dialog.oncancel=e=>{if(posting)e.preventDefault();};
  dialog.onclose=()=>{
    history.replaceState(null,'',base);
    job=null;
    lines.replaceChildren();
    load(true);
  };
  $('receiptForm').onsubmit=async e=>{
    e.preventDefault();
    if(posting||!job)return;
    if(job.processed_at!=null){dialog.close();return;}
    const reason=$('reason').disabled?'':$('reason').value;
    const items=[];
    if(!reason){
      for(const row of lines.children){
        const m=choices.get(row.querySelector('.model-input').value);
        if(!m){$('receiptError').textContent='Выберите изделие из списка.';return;}
        if(items.some(r=>r.model_id===m.id)){
          $('receiptError').textContent='Сложите количество одинаковых изделий в одной строке.';return;
        }
        items.push({model_id:m.id,revision:m.revision,qty:row.querySelector('.qty').valueAsNumber});
      }
    }
    posting=true;
    const id=job.job_id;
    $('receiptForm').inert=true;
    $('accept').textContent='Сохраняем…';
    try{
      await api('/jobs/'+id,send('POST',{lines:items,reason}));
      status(reason?'Партия №'+id+' закрыта без прихода.':
        'Принято на склад · '+fmt(items.reduce((sum,r)=>sum+r.qty,0))+' шт. · '+job.printer);
      dialog.close();
    }catch(err){
      $('receiptError').textContent=err.message;
      if(!err.status||err.status===409){
        try {
          const check=await api('/jobs/'+id);
          if(check.processed_at!=null){
            status('Партия №'+id+' уже обработана · '+check.operator+' · '+date(check.processed_at));
            dialog.close();
          }else if(err.status===409){
            $('receiptError').append(' ',button('Обновить партию',()=>location.reload()));
          }
        }catch{/* Повтор запроса безопасен благодаря проверке номера задания. */}
      }
    }finally{
      posting=false;
      $('receiptForm').inert=false;
      $('accept').textContent=reason?'Закрыть без прихода':'Принять на склад';
    }
  };

  function refresh(){
    if(!document.hidden&&!dialog.open&&!posting)load(true);
  }
  window.addEventListener('focus',refresh);
  window.addEventListener('pageshow',e=>{if(e.persisted)refresh();});
  document.addEventListener('visibilitychange',refresh);
  setInterval(refresh,20000);
  let target=new URL(location.href).searchParams.get('job');
  if(writable && /^[1-9]\d{0,17}$/.test(target||''))view='queue';
  else target=null;
  load();

  const push=$('printPush'), hint=$('deviceHint');
  const deviceStatus=text=>{hint.textContent=text;hint.hidden=!text;};
  $('testPush').onclick=async()=>{
    $('testPush').disabled=push.disabled=true;
    deviceStatus('Отправляем пробное уведомление…');
    try{
      await api('/push/test',send('POST',{}));
      deviceStatus('Пробное уведомление отправлено. Если оно не появилось, проверьте настройки уведомлений браузера и Windows.');
    }catch(e){deviceStatus(e.message);}
    finally{
      $('testPush').disabled=false;
      await pushSettings();
    }
  };
  async function pushSettings(){
    if(!writable)return;
    const label=push.querySelector('span');
    if(!window.isSecureContext || !('Notification' in window) || !('serviceWorker' in navigator) || !('PushManager' in window)){
      label.textContent='Уведомления недоступны';
      deviceStatus('Для уведомлений откройте сайт по HTTPS в Chrome или Edge. Очередь приёмки доступна всегда.');
      return;
    }
    try{
      const data=await api('/push');
      if(!data.key){
        label.textContent='Web Push не настроен';
        deviceStatus('Администратору нужно установить зависимости из requirements-printers.txt и проверить доступ к ключу Web Push.');
        return;
      }
      const reg=await navigator.serviceWorker.ready;
      const manager=reg.pushManager;
      const sub=await manager.getSubscription();
      const active=!!sub && data.active && Notification.permission==='granted';
      label.textContent=active?'Уведомления включены':'Включить уведомления';
      push.title=active?'Отключить на этом устройстве':'Сообщать о завершении печати даже при закрытой вкладке';
      push.setAttribute('aria-pressed',String(active));
      $('testPush').hidden=!active||!data.enabled;
      if(!data.enabled){
        deviceStatus('Печать отключена в настройках уведомлений. Включите «Печать завершена» и обновите страницу.');
      }
      push.disabled=!active&&!data.enabled;
      push.onclick=async()=>{
        push.disabled=true;
        $('testPush').hidden=true;
        try{
          if(active){
            await api('/push',send('DELETE',{}));
            await sub.unsubscribe();
            deviceStatus('Уведомления о печати на этом устройстве отключены.');
          }else{
            if(await Notification.requestPermission()!=='granted'){
              deviceStatus('Разрешите уведомления в настройках сайта в браузере и повторите попытку.');
              return;
            }
            const bytes=Uint8Array.from(atob(data.key.replaceAll('-','+').replaceAll('_','/')+'='),c=>c.charCodeAt(0));
            if(sub&&String(new Uint8Array(sub.options.applicationServerKey))!==String(bytes))await sub.unsubscribe();
            const current=await manager.subscribe({userVisibleOnly:true,applicationServerKey:bytes});
            const info=current.toJSON();
            await api('/push',send('POST',{endpoint:info.endpoint,p256dh:info.keys.p256dh,auth:info.keys.auth}));
            deviceStatus('После завершения печати нажмите уведомление, чтобы принять партию. Выход из учётной записи отключает доставку на это устройство.');
          }
        }catch(e){deviceStatus(e.status?e.message:'Не удалось настроить уведомления. Проверьте разрешения браузера и доступ в интернет.');}
        finally{await pushSettings();}
      };
    }catch{deviceStatus('Не удалось проверить подписку. Обновите страницу для повторной попытки.');}
  }
  pushSettings();
})();
