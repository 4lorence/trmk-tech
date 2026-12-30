// Одна форма для фермы и склада ТЭЧ. Изменения проходят через те же защищённые API приёмки.
export { $, el, button, fmt, date, fold, api, pack };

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
const endpoint = '/api/print-stock';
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
function pack(m) {
  if (!m.as_set) return 'Поштучно';
  if (m.set_size===1) return 'Комплект';
  const balance=m.made-m.issued, rest=balance%m.set_size;
  return Math.floor(balance/m.set_size)+' компл. по '+m.set_size+' шт.'+(rest?' + '+rest+' шт.':'');
}

export function sortModels(models) {
  return models.sort((a,b)=>a.title.localeCompare(b.title,'ru',{numeric:true})||a.id-b.id);
}

// Один список на всю партию. Поле сохраняет точную подпись модели для проверки перед отправкой.
function modelPicker(dialog, choices) {
  const list=$('receiptOptions'), area=dialog.querySelector('.receipt-scroll');
  let field=null, active=-1, options=[], results=[];

  function close(){
    if(!field)return;
    field.setAttribute('aria-expanded','false');
    field.removeAttribute('aria-activedescendant');
    field=null;
    list.hidden=true;
    list.replaceChildren();
    options=[];
    results=[];
    active=-1;
  }

  // Сам список вне прокрутки, чтобы его края не обрезались. Шапка и кнопки остаются доступны.
  function position(){
    if(!field)return;
    const rect=field.getBoundingClientRect(), box=dialog.getBoundingClientRect();
    const bounds=area.getBoundingClientRect(), view=window.visualViewport;
    const top=Math.max(bounds.top,view?.offsetTop||0);
    const bottom=Math.min(bounds.bottom,view?view.offsetTop+view.height:innerHeight);
    if(rect.top>=bottom||rect.bottom<=top){close();return;}
    const above=rect.top-top, below=bottom-rect.bottom;
    const up=below<230 && above>below;
    const available=(up?above:below)-10;
    if(available<40){close();return;}
    Object.assign(list.style,{
      left:rect.left-box.left-dialog.clientLeft+'px', width:rect.width+'px',
      top:(up?rect.top-6:rect.bottom+6)-box.top-dialog.clientTop+'px',
      transform:up?'translateY(-100%)':'none',
      maxHeight:Math.min(270,available)+'px'
    });
  }
  area.addEventListener('scroll',position);
  window.addEventListener('resize',position);
  window.visualViewport?.addEventListener('resize',position);
  window.visualViewport?.addEventListener('scroll',position);
  list.onmousedown=e=>e.preventDefault();

  function highlight(index){
    list.children[active]?.setAttribute('aria-selected','false');
    active=index;
    const option=list.children[index];
    if(!option)return;
    option.setAttribute('aria-selected','true');
    field.setAttribute('aria-activedescendant',option.id);
    option.scrollIntoView({block:'nearest',behavior:'instant'});
  }

  function bind(input,choose){
    function pick(name){
      close();
      choose(name);
    }
    function open(){
      close();
      field=input;
      input.setAttribute('aria-expanded','true');
      for(const [name,m] of choices){
        const meta=[m.material,'№'+m.id].filter(Boolean).join(' · ');
        const option=el('div');
        option.id='receipt-model-'+m.id;
        option.setAttribute('role','option');
        option.setAttribute('aria-selected','false');
        option.append(el('span',m.title),el('small',meta));
        option.onclick=()=>pick(name);
        options.push({name,option,text:fold(m.title+' '+meta),number:'№'+m.id});
      }
    }
    function show(all=false){
      if(field!==input)open();
      highlight(-1);
      input.removeAttribute('aria-activedescendant');
      const words=all?[]:fold(input.value).replace(/№\s+(?=\d)/g,'№').split(/\s+/);
      results=options.filter(item=>words.every(word=>
        /^№\d+$/.test(word)?word===item.number:item.text.includes(word)));
      list.replaceChildren(...results.map(item=>item.option));
      if(!results.length){
        const empty=el('div','Ничего не найдено','empty-result');
        empty.setAttribute('role','status');
        list.append(empty);
      }
      list.hidden=false;
      list.scrollTop=0;
      position();
      if(field)highlight(results.findIndex(item=>item.name===input.value));
    }
    input.onfocus=()=>input.select();
    input.onblur=close;
    input.onclick=()=>field===input?close():show(choices.has(input.value));
    input.addEventListener('input',()=>show());
    input.onkeydown=e=>{
      if(e.isComposing)return;
      if(e.key==='ArrowDown'||e.key==='ArrowUp'){
        e.preventDefault();
        if(!field)show(choices.has(input.value));
        const count=results.length;
        if(count)highlight(e.key==='ArrowDown'?(active+1)%count:active<=0?count-1:active-1);
      }else if(field&&e.key==='Escape'){
        e.preventDefault();
        e.stopPropagation();
        close();
      }else if(field&&e.key==='Enter'){
        e.preventDefault();
        if(active>=0||results.length===1)pick(results[Math.max(0,active)].name);
      }
    };
  }
  return {bind,close};
}

export function bindReceipt({status,opened,closed,reload}) {
  const dialog=$('receipt'), lines=$('receiptLines');
  const choices=new Map(), picker=modelPicker(dialog,choices);
  let job=null, posting=false, models=[], opening=0;
  function buildChoices(){
    choices.clear();
    const seen=new Set(), duplicates=new Set();
    for(const m of models){
      if(seen.has(fold(m.title)))duplicates.add(fold(m.title));
      seen.add(fold(m.title));
    }
    for(const m of models){
      const label=duplicates.has(fold(m.title))?m.title+' · №'+m.id:m.title;
      choices.set(label,m);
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
    function choose(name){
      if(input.value!==name)clearFile();
      input.value=name;
      row.refresh();
      qty.focus();
    }
    if(options.length>1){
      matches.append(el('small','Несколько совпадений. Выберите подходящее изделие.'));
      for(const mid of options){
        const name=label(mid);
        if(name)matches.append(button(name,()=>choose(name)));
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
    picker.bind(input,choose);
    lines.append(row);
    updateLines();
    return create?(title.value?qty:title):(input.value?qty:input);
  }
  $('addLine').onclick=()=>addLine().focus();

  function mode(skip=false,done=false){
    picker.close();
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
  async function open(id, catalog, canOpen=()=>true){
    if(posting||dialog.open)return false;
    const requestId=++opening;
    try {
      const data=await api('/jobs/'+id);
      if(requestId!==opening||dialog.open||!canOpen(data))return false;
      models=catalog;
      job=data;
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
      opened(data);
      dialog.querySelector('.receipt-scroll').scrollTop=0;
      focus.focus({preventScroll:true});
      return true;
    }catch(e){
      if(requestId===opening)status(e.message,true);
      return false;
    }
  }

  $('skip').onclick=()=>mode($('skipFields').hidden);
  $('closeReceipt').onclick=()=>{if(!posting)dialog.close();};
  dialog.oncancel=e=>{
    if(posting||!$('receiptOptions').hidden)e.preventDefault();
    picker.close();
  };
  dialog.onclose=()=>{
    picker.close();
    const previous=job;
    job=null;
    lines.replaceChildren();
    closed(previous);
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
    picker.close();
    posting=true;
    const id=job.job_id;
    $('receiptForm').inert=true;
    $('accept').textContent='Сохраняем…';
    try{
      let result;
      if(uploads.length){
        const body=new FormData();
        body.set('payload',JSON.stringify(payload));
        for(const file of uploads)body.append('uploads',file);
        result=await api('/jobs/'+id+'/files',{method:'POST',headers:{'X-TRMK-Receipt':'1'},body});
      }else result=await api('/jobs/'+id,send('POST',payload));
      status(reason?'Партия №'+id+' закрыта без прихода.':
        'Принято на склад · '+fmt(items.reduce((sum,r)=>sum+r.qty,0))+' шт. · '+job.printer);
      job.processed_at=result.processed_at;
      dialog.close();
    }catch(err){
      $('receiptError').textContent=err.message;
      if(!err.status||err.status===409){
        try {
          const check=await api('/jobs/'+id);
          if(check.processed_at!=null){
            status('Партия №'+id+' уже обработана · '+check.operator+' · '+date(check.processed_at));
            job.processed_at=check.processed_at;
            dialog.close();
          }else if(err.status===409){
            $('receiptError').append(' ',button('Обновить партию',()=>reload(id)));
          }
        }catch{/* Повтор запроса безопасен благодаря проверке номера задания. */}
      }
    }finally{
      posting=false;
      $('receiptForm').inert=false;
      $('accept').textContent=reason?'Закрыть без прихода':'Принять на склад';
    }
  };

  return {open};
}
