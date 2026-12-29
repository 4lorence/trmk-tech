(() => {
  const byId = id => document.getElementById(id);
  // Ключ уже содержит код склада и идентификатор пользователя.
  const key = document.body.dataset.pref;
  const summary = byId('stockSummary');
  const focus = byId('stockFocus');
  const panels = [...document.querySelectorAll('.stock-more, #viewOptions, #stockFilters')];
  const small = matchMedia('(max-width:760px)');
  // Reuse the same form and preferences on small screens.
  const filters=byId('stockFilters');
  const search=byId('stockSearch');
  const category=search.querySelector('[name=category]');
  const extra=document.querySelector('.stock-more>div');
  const stamp=document.querySelector('.count-stamp details');
  const home=document.createComment('summary');
  summary.before(home);
  const section=document.createElement('label');
  section.textContent='Раздел';
  category.setAttribute('form','stockSearch');
  function adaptStock(){
    if(stamp)stamp.open=!small.matches;
    if(small.matches){
      extra.prepend(summary);
      if(filters){
        filters.querySelector('div').prepend(section);
        section.append(category);
        filters.classList.toggle('has-category',category.value!=='all');
      }
    }else{
      home.after(summary);
      search.prepend(category);
      section.remove();
    }
  }
  small.addEventListener('change',adaptStock);
  adaptStock();
  for(const field of document.querySelectorAll('#stock-q,select[name=category],select[name=level],select[name=sort]')){
    const def=field.name==='sort'?'name':['category','level'].includes(field.name)?'all':'';
    field.toggleAttribute('data-filter-active',!!field.value&&field.value!==def);
  }
  const summaryKey = key + '_collapsed';
  const focusKey = key + '_focus';
  try { summary.open = localStorage.getItem(summaryKey) !== 'true'; } catch {}
  summary.ontoggle = () => {
    try { localStorage.setItem(summaryKey, String(!summary.open)); } catch {}
  };
  function setFocus(on) {
    document.body.classList.toggle('stock-focus', on);
    focus.setAttribute('aria-pressed', String(on));
    focus.title = on ? 'Свернуть таблицу (Esc)' : 'Развернуть таблицу';
    focus.setAttribute('aria-label', focus.title);
    try { sessionStorage.setItem(focusKey, String(on)); } catch {}
  }
  try { setFocus(sessionStorage.getItem(focusKey) === 'true'); } catch {}
  focus.onclick = () => setFocus(!document.body.classList.contains('stock-focus'));
  document.addEventListener('click', e => {
    for (const panel of panels) if (!panel.contains(e.target)) panel.open = false;
  });
  document.addEventListener('keydown', e => {
    if (e.key !== 'Escape' || document.querySelector('dialog[open],.modal-overlay.show')) return;
    const active = panels.find(panel => panel.open);
    if (active) {
      active.open = false;
      active.querySelector('summary').focus();
    } else if (!small.matches && e.target !== byId('stock-q')) setFocus(false);
  });
  for (const [selector, name] of [['.page-prev','Назад'],['.page-next','Далее']]) {
    document.querySelector(selector)?.setAttribute('aria-label', name);
  }
  const upload = document.querySelector('#import-box form');
  const replace = upload?.elements.clear_existing;
  function showImportMode() {
    const replacing = !!replace?.checked;
    upload.querySelector('button').textContent = replacing ? 'Заменить остатки' : 'Добавить приход';
    byId('importHint').textContent = replacing
      ? 'Позиции, которых нет в файле, уйдут в архив. Комментарии, фото и места хранения сохранятся.'
      : 'Количество из файла прибавится к текущим остаткам.';
    upload.querySelector('[role=alert]').textContent = '';
  }
  if (upload) {
    upload.addEventListener('change', showImportMode);
    window.addEventListener('pageshow', showImportMode);
    showImportMode();
  }
  async function submitStockChange(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const importing = form === upload;
    const replacing = importing && !!replace?.checked;
    const error = form.querySelector('[role=alert]');
    if (error) error.textContent = '';
    if (workUI.locked(form)) return;
    if (document.querySelector('form[aria-busy="true"]')) {
      toast('Дождитесь завершения текущего сохранения.', 'warning');
      return;
    }
    const button = form.querySelector('button');
    const question = importing
      ? '«' + document.querySelector('.stock-page h1').textContent + '». ' +
        (replacing ? 'Заменить остатки по файлу? Позиции, которых нет в файле, уйдут в архив.'
                   : 'Добавить количества к остаткам? Повторная загрузка той же выгрузки увеличит остатки ещё раз.')
      : 'Удалить ' + form.dataset.remove + '?';
    if (!await workUI.ask(question, importing ? button.textContent : 'Удалить', !importing || replacing)) return;
    const data = new FormData(form);
    const release = workUI.start(form, button, importing ? 'Загрузка…' : '…');
    if (!release) return;
    let destination;
    try {
      const response = await fetch(form.action, {method:'POST', body:data, headers:{Accept:'application/json'}});
      const result = await response.json();
      if (!response.ok || !result.redirect) {
        const message = typeof result.detail === 'string' ? result.detail : 'Проверьте данные и повторите попытку.';
        if (error) error.textContent = message;
        else toast(message, 'error');
        return;
      }
      destination = result.redirect;
    } catch {
      const message = 'Не удалось подтвердить операцию. Перед повтором обновите страницу и проверьте историю движений.';
      if (error) error.textContent = message;
      else toast(message, 'error');
    } finally { release(); }
    if (destination) {
      workUI.clean(form);
      if (importing) {
        form.reset();
        showImportMode();
      }
      location.assign(destination);
    }
  }
  // Не отправляем форму до подключения подтверждения.
  for (const form of document.querySelectorAll('#import-box form, form[data-remove]')) {
    form.addEventListener('submit', submitStockChange);
    form.querySelector('button').disabled = false;
  }

  const tools = byId('stockTools');
  const table = byId('stockTable');
  if (!tools || !table) return;
  const lastMove = location.hash.match(/^#changed-(\d+)$/);
  if (lastMove) {
    const changed = table.querySelector('[data-ref="'+lastMove[1]+'"]');
    changed?.classList.add('changed');
    const url = new URL(location.href);
    url.hash = '';
    if (url.searchParams.has('focus_ref')) {
      url.searchParams.delete('focus_ref');
      url.searchParams.set('page',document.querySelector('.stock-footer [aria-current=page]')?.textContent || '1');
      changed?.scrollIntoView({block:'center'});
    }
    history.replaceState(null, '', url);
  }
  const picks = [...table.querySelectorAll('.pick')];
  const all = byId('pickAll');
  const copy = byId('copyRows');
  const selected = () => picks.filter(p=>p.checked).map(p=>p.closest('tr'));
  function updateSelection() {
    const n = selected().length;
    all.checked = n>0 && n===picks.length;
    all.indeterminate = n>0 && n<picks.length;
    copy.disabled = !n;
    copy.textContent = n ? 'Копировать (' + n + ')' : 'Копировать выбранные';
  }
  all.onchange = () => { for(const p of picks) p.checked=all.checked; updateSelection(); };
  for (const p of picks) p.onchange = updateSelection;
  updateSelection();
  async function copyText(value) {
    try { await navigator.clipboard.writeText(value); }
    catch {
      const field = document.createElement('textarea');
      field.value=value;
      (document.querySelector('dialog[open]') || document.body).append(field);
      field.select();
      let done=false;
      try { done=document.execCommand('copy'); } finally {field.remove();}
      if(!done) {window.prompt('Скопируйте текст',value);return;}
    }
    if (box.open) byId('cardMsg').textContent='Название скопировано';
    else toast('Скопировано','success');
  }
  const name = row=>row.querySelector('.show-card').textContent;
  copy.onclick = () => copyText(selected().map(row =>
    [name(row),row.dataset.category,row.dataset.balance,row.dataset.unit].join(' · ')
  ).join('\n'));

  const box=byId('stockCard'), form=byId('cardForm'), body=byId('cardBody');
  const message=byId('cardMsg'), minimum=byId('cardMin'), place=byId('cardPlace');
  const fmt = n=>Number(n).toLocaleString('ru-RU',{maximumFractionDigits:2});
  const order=byId('makeOrder'), title=byId('cardName'), error=byId('cardError');
  let current, previous, saving=false, revision=0;
  async function close() {if(saving||!await workUI.discard(form))return false; box.close();return true;}
  byId('closeCard').onclick=close;
  box.oncancel=e=>{e.preventDefault();close();};
  box.onclick=e=>{if(e.target===box && e.clientX<box.getBoundingClientRect().left)close();};
  byId('copyName').onclick=()=>copyText(name(current));
  async function movement(op, row=current) {
    const menu=byId('row-menu-'+row.dataset.index);
    if(!menu || saving)return;
    if(box.open && !await close())return;
    if(menu.style.display!=='table-row') row.querySelector('.row-arrow-btn').click();
    menu.querySelector('[name=operation]').value=op;
    menu.scrollIntoView({block:'center'});
    menu.querySelector('[name=qty]').focus();
  }
  byId('cardNote').onclick=async()=>{
    const editor=current.querySelector('.note-editor');
    if(!await close())return;
    editor.open=true;
    editor.querySelector('textarea').focus();
  };
  byId('cardUpload').onclick=async()=>{
    const input=current.querySelector('input[type=file]');
    if(!await close())return;
    input.click();
  };
  byId('cardIn').onclick=()=>movement('in');
  byId('cardOut').onclick=()=>movement('out');
  function renderHistory(data) {
    const list=byId('cardMoves'),plot=byId('cardPlot');
    list.replaceChildren(); plot.replaceChildren();
    let balance=data.balance;
    const points=[balance];
    for(const move of data.moves) {
      const delta=move.operation==='in'?move.qty:-move.qty;
      const li=document.createElement('li'), qty=document.createElement('strong');
      qty.textContent=(delta>0?'+':'')+fmt(delta)+' → '+fmt(balance);
      qty.style.color=delta>0?'var(--success)':'var(--danger)';
      const text=document.createElement('small');
      text.textContent=[move.stamp,move.user_name,move.adjustment?'Инвентаризация':'',
                        move.invoice,move.serial_number,move.comment].filter(Boolean).join(' · ');
      li.append(qty,text);list.append(li);
      balance=Math.round((balance-delta)*100)/100;
      points.unshift(balance);
    }
    if(!list.children.length) {list.textContent='Движений пока нет';plot.textContent='Нет данных';return;}
    const min=Math.min(...points),range=Math.max(...points)-min;
    const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
    svg.setAttribute('viewBox','0 0 320 80');
    svg.setAttribute('role','img');
    svg.setAttribute('aria-label','Остатки от старых к новым: '+points.map(fmt).join(' → '));
    const line=document.createElementNS(svg.namespaceURI,'polyline');
    line.setAttribute('points',points.map((n,i)=>[5+i*310/(points.length-1),range?72-(n-min)*64/range:40].join(',')).join(' '));
    svg.append(line);
    plot.append(svg,fmt(points[0])+' → '+fmt(data.balance)+' '+current.dataset.unit);
  }
  async function request(row, options) {
    const res=await fetch(tools.dataset.path+'/card/'+row.dataset.ref,options);
    const value=await res.json();
    if(!res.ok) throw Error(value.detail||'Не удалось открыть карточку');
    return value;
  }
  function purchaseLink(row, data) {
    const difference=Math.round((data.minimum-data.balance)*100)/100;
    return '/registry#order?'+new URLSearchParams({
      itemTitle:name(row),itemQuantity:difference>0?fmt(difference)+' '+row.dataset.unit:'',
      itemComment:tools.dataset.title+' · '+row.dataset.category+' · Остаток '+fmt(data.balance)+' · Минимум '+fmt(data.minimum)
    });
  }
  function purchase(data) {
    if (!order) return;
    order.hidden=!(data.minimum && data.balance<=data.minimum);
    order.href=purchaseLink(current,data);
  }
  async function open(row, target='') {
    current=row;
    const token=++revision;
    byId('stockTitle').textContent=name(row);
    message.textContent='Загрузка…';
    body.hidden=true;
    box.showModal();
    box.scrollTop=0;
    try {
      const data=await request(row);
      if(token!==revision || !box.open)return;
      if (data.name !== name(row)) throw Error('Название изменилось. Обновите страницу.');
      error.hidden=true;
      if (title) {
        title.value=data.name;
        title.disabled=data.counting;
        byId('renameHint').hidden=!data.counting;
      }
      const photo=row.querySelector('a:has(img)');
      byId('cardPhoto').replaceChildren(...(photo?[photo.cloneNode(true)]:[]));
      byId('cardMeta').textContent=row.dataset.category+' · '+row.dataset.unit;
      byId('cardBalance').textContent=fmt(data.balance)+' '+row.dataset.unit;
      byId('cardComment').textContent=row.querySelector('.position-note').textContent;
      byId('cardOut').disabled=minimum.disabled || data.balance<=0;
      previous=[data.minimum,data.location];
      minimum.value=data.minimum;place.value=data.location;
      renderHistory(data);purchase(data);
      body.hidden=false;workUI.track(form);
      message.textContent='';
      if(target==='edit') (title && !title.disabled ? title : minimum).focus();
      if(target==='history') byId('cardPlot').scrollIntoView({block:'center'});
      if(target==='order' && order) location.assign(purchaseLink(row,data));
      if(target==='label') byId('cardLabel')?.click();
    } catch(e) {if(token===revision)message.textContent=e.message;}
  }
  table.addEventListener('click',e=>{
    const row=e.target.closest('.stock-line');
    if(!row)return;
    if(e.target.closest('.show-card'))return open(row);
    if(!small.matches || e.target.closest('button,a,input,select,textarea,details,form,label,.stock-extras') ||
       window.getSelection()?.toString())return;
    open(row);
  });
  form.onsubmit=async e=>{
    e.preventDefault();
    if(saving || minimum.disabled)return;
    error.hidden=true;
    const previousName=name(current);
    const payload={minimum:minimum.valueAsNumber,location:place.value,previous,previousName};
    if (title && !title.disabled && title.value.trim() !== previousName) {
      payload.name=title.value.trim();
      if (!payload.name) {
        error.textContent='Укажите наименование.';
        error.hidden=false;
        title.focus();
        return;
      }
      if (!await workUI.ask('Переименовать «'+previousName+'» в «'+payload.name+'»? В действующих движениях будет показано новое название.','Переименовать')) return;
    }
    saving=true;body.inert=true;message.textContent='Сохранение…';
    try {
      const result=await request(current,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
      if (result.name !== previousName) {
        workUI.clean(form);
        const params=new URLSearchParams(new FormData(byId('stockSearch')));
        if (params.get('q')) params.set('q',result.name);
        params.set('focus_ref',current.dataset.ref);
        location.replace(tools.dataset.path+'?'+params+'#changed-'+current.dataset.ref);
        return;
      }
      previous=[result.minimum,result.location];
      minimum.value=result.minimum;place.value=result.location;
      current.querySelector('[data-col=minimum]').textContent=result.minimum?fmt(result.minimum):'—';
      current.querySelector('[data-col=location]').textContent=result.location||'—';
      const n=Number(current.dataset.balance),m=result.minimum;
      const status=current.querySelector('.level');
      const code=n<=0?'empty':n<=m/2?'critical':n<=m?'low':'available';
      status.className='level '+code;
      status.textContent=n<0?'Отрицательный':{available:'В наличии',low:'Заканчивается',critical:'Критический',empty:'Нет в наличии'}[code];
      status.title=status.textContent;
      purchase({...result,balance:n});
      current.classList.add('changed');
      const sort=tools.querySelector('[name=sort]').value.replace(/^-/,'');
      const refreshNeeded=tools.querySelector('[name=level]').value!=='all' ||
        ['minimum','location'].includes(sort) || !!byId('stock-q').value;
      workUI.track(form);message.textContent='Изменения сохранены';
      if(refreshNeeded) {
        const refresh=document.createElement('a');
        refresh.href=location.href;
        refresh.textContent='Обновить список с учётом фильтров';
        refresh.style.color='var(--accent)';
        message.append(' · ', refresh);
      }
    } catch(e) {
      message.textContent='';
      error.textContent=e.message;
      error.hidden=false;
      error.scrollIntoView({block:'nearest'});
    }
    finally {saving=false;body.inert=false;}
  };
  window.trmkStockActions?.({table, tools, name, open, current:()=>current, movement, copyText, request, fmt});
  if (table.dataset.labelRef) {
    const row=table.querySelector('.stock-line[data-ref="'+table.dataset.labelRef+'"]');
    if(row) {
      row.scrollIntoView({block:'center'});
      open(row);
    } else {
      const warning=document.createElement('p');
      warning.setAttribute('role','alert');
      warning.className='label-expired';
      warning.textContent='Этикетка больше не действует. Проверьте склад и запросите новую этикетку.';
      document.querySelector('.stock-bar').after(warning);
    }
  }
})();
