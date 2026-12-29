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
  const writable = !document.querySelector('.stock-tabs [data-view="queue"]').hidden;
  const list = $('printList'), dialog = $('receipt'), lines = $('receiptLines');
  const endpoint = '/api/print-stock';
  const base = location.pathname+'?category=3d';
  let models=[], pending=[], journal=[], more=false, view='stock', page=1, seq=0, opening=0;
  let job=null, posting=false, choices=new Map(), ready=false;

  async function api(path='', options={}) {
    const controller = new AbortController();
    const timer = setTimeout(()=>controller.abort(),options.body instanceof FormData?180000:15000);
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
      const desc=[m.category,m.material,!m.has_file?'Без модели':''].filter(Boolean).join(' · ');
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

  function updateLines(){
    $('addLine').disabled=lines.children.length>=50;
    $('rememberMatch').hidden=true;
    for(const row of lines.children)row.refresh();
  }
  function addLine(id=null,first=false){
    const row=$('productLine').content.firstElementChild.cloneNode(true);
    const get=selector=>row.querySelector(selector);
    const input=get('.model-input'), qty=get('.qty'), hint=get('.line-hint'), title=get('.new-title');
    const toggle=get('.switch-product'), parts=get('.parts'), select=get('select'), file=get('[type=file]');
    const matches=get('.matches'), state=get('.line-state');
    const label=mid=>[...choices].find(([,model])=>model.id===mid)?.[0]||'';
    const options=first?job.matches:[];
    let create=job.can_create&&(!models.length||(first&&!options.length&&!!job.suggested_title));
    if(id)input.value=label(id);
    if(first)title.value=job.suggested_title;
    if(options.length>1){
      matches.append(el('small','Несколько совпадений. Выберите подходящее изделие.'));
      for(const mid of options){
        const name=label(mid);
        if(name)matches.append(button(name,()=>{
          input.value=name;
          clearFile();
          row.refresh();
          qty.focus();
        }));
      }
    }
    const fileLabel=get('.attach-file span'), fileHint=fileLabel.textContent;
    function clearFile(){
      fileLabel.textContent=fileHint;
      file.value='';
      file.setCustomValidity('');
      get('.remove-file').hidden=true;
    }
    row.refresh=()=>{
      const m=create?null:choices.get(input.value), kit=create&&select.value==='kit';
      const disabled=$('receiveFields').hidden;
      state.textContent=create?'Новое изделие':m?'Из каталога':options.length>1?'Уточните изделие':'Выбор изделия';
      if(lines.children.length===1){
        const matches=job.matches;
        $('rememberMatch').hidden=!job.suggested_title||matches.length>1||
          (matches.length===1&&m?.id!==matches[0]);
      }
      toggle.hidden=!job.can_create||!models.length;
      toggle.textContent=create?'Найти в каталоге':'＋ Новое изделие';
      toggle.setAttribute('aria-label',create?'Найти существующую модель':'Новое изделие');
      matches.hidden=create||options.length<2;
      title.parentElement.hidden=!create;
      input.parentElement.hidden=create;
      get('.new-mode').hidden=!create;
      parts.parentElement.hidden=!kit;
      get('.attach-file').hidden=!create&&(!m||m.has_file);
      for(const field of row.querySelectorAll('input,select'))field.disabled=disabled||!!field.closest('[hidden]');
      input.setCustomValidity(create||m?'':'Выберите изделие из каталога.');
      if(create){
        const qtyValue=qty.valueAsNumber, n=parts.valueAsNumber;
        hint.textContent=kit&&parts.validity.valid&&qtyValue>0?
          'К выдаче '+Math.floor(qtyValue/n)+' компл. · вне комплектов '+(qtyValue%n)+' шт.':
          'На склад попадёт только указанное количество годных деталей.';
      }else if(m?.as_set && m.set_size===1){
        hint.textContent='Укажите размер комплекта в карточке модели для приёмки в штуках.';
        input.setCustomValidity(hint.textContent);
      }else{
        hint.textContent=m?'На складе '+fmt(m.made-m.issued)+' шт. · '+pack(m):'Выберите изделие из каталога 3D-моделей.';
        if(m?.set_size>1 && qty.valueAsNumber>0 && qty.validity.valid)
          hint.textContent+=' → станет '+pack({...m,made:m.made+qty.valueAsNumber});
        if(m&&!m.has_file)hint.textContent+=' · Файл модели отсутствует';
      }
    };
    toggle.onclick=()=>{
      create=!create;
      clearFile();
      row.refresh();
      (create?title:input).focus();
    };
    file.onchange=()=>{
      file.setCustomValidity(file.files[0]?.size>50*1024*1024?'Размер файла не должен превышать 50 МБ.':'');
      fileLabel.textContent=file.files[0]?.name||fileHint;
      get('.remove-file').hidden=!file.files.length;
    };
    get('.remove-file').onclick=clearFile;
    get('.remove-line').onclick=()=>{
      if(lines.children.length>1)row.remove();
      updateLines();
    };
    input.oninput=()=>{clearFile();row.refresh();};
    qty.oninput=parts.oninput=select.onchange=row.refresh;
    input.onfocus=()=>input.select();
    lines.append(row);
    updateLines();
    return create?(title.value?qty:title):(input.value?qty:input);
  }
  $('addLine').onclick=()=>addLine().focus();

  function mode(skip=false,done=false){
    $('receiptResult').hidden=!done;
    $('receiveFields').hidden=skip||done;
    $('skipFields').hidden=!skip||done;
    $('reason').disabled=!skip||done;
    $('reason').required=skip&&!done;
    for(const row of lines.children)row.refresh();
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
      $('sourcePrinter').textContent=data.printer+' · Задание №'+data.job_id;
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
        $('rememberMatch').querySelector('input').checked=true;
        focus=addLine(data.candidate,true);
        if(!models.length&&!job.can_create)$('receiptError').textContent='Сначала добавьте изделие в каталог 3D-моделей.';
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
    const items=[], uploads=[];
    if(!reason){
      for(const row of lines.children){
        const item={qty:row.querySelector('.qty').valueAsNumber};
        const title=row.querySelector('.new-title'), parts=row.querySelector('.parts');
        if(!title.disabled){
          item.title=title.value.trim();
          item.set_size=parts.disabled?1:parts.valueAsNumber;
          item.known_match=job.candidate;
        }else{
          const m=choices.get(row.querySelector('.model-input').value);
          if(!m){$('receiptError').textContent='Выберите изделие из списка.';return;}
          if(items.some(r=>r.model_id===m.id)){
            $('receiptError').textContent='Сложите количество одинаковых изделий в одной строке.';return;
          }
          item.model_id=m.id;
          item.revision=m.revision;
        }
        const file=row.querySelector('[type=file]');
        if(!file.disabled&&file.files.length){item.attach=true;uploads.push(file.files[0]);}
        items.push(item);
      }
    }
    const payload={lines:items,reason,remember:!$('rememberMatch').hidden&&$('rememberMatch').querySelector('input').checked};
    posting=true;
    const id=job.job_id;
    $('receiptForm').inert=true;
    $('accept').textContent='Сохраняем…';
    try{
      if(uploads.length){
        const body=new FormData();
        body.set('payload',JSON.stringify(payload));
        for(const file of uploads)body.append('uploads',file);
        await api('/jobs/'+id+'/files',{method:'POST',headers:{'X-TRMK-Receipt':'1'},body});
      }else await api('/jobs/'+id,send('POST',payload));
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
})();
