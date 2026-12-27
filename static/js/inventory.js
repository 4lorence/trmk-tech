(() => {
  const el = id => document.getElementById('count'+id);
  const box=el('Box'), form=el('Form'), rows=el('Rows'), query=el('Query');
  const section=el('Section'), size=el('Size'), stats=el('Stats'), preview=el('Preview');
  const path=box.dataset.path, canDelete=box.dataset.delete==='true';
  const order=new Intl.Collator('ru',{numeric:true,sensitivity:'base'});
  const fold=s=>s.toLowerCase().replaceAll('ё','е');
  const field=k=>form.elements.namedItem(k);
  let draft={}, busy=false, page=1, mode='all', sorted=[], filtered=[], checked, pending, diff;
  let nextKey=null;
  // Only view preferences, never draft quantities or unsaved form values.
  const viewKey='trmk.view.'+document.getElementById('drawer')?.dataset.account+'.count:'+path;
  function rememberView(){
    if(!box.open||busy||draft.readonly||!draft.id)return;
    const view={id:draft.id,version:draft.version,mode,page,query:query.value,
      section:section.value,top:rows.scrollTop};
    try{sessionStorage.setItem(viewKey,JSON.stringify(view));}catch{}
  }
  function resumeView(){
    let view;
    try{view=JSON.parse(sessionStorage.getItem(viewKey));}catch{}
    if(!view||draft.readonly||view.id!==draft.id||view.version!==draft.version)return;
    if(!['all','checked','unchecked','review','diff'].includes(view.mode))return;
    if(!Number.isSafeInteger(view.page)||view.page<1)return;
    mode=view.mode;page=view.page;query.value=view.query;
    section.value=view.section;
    if(!section.value)section.value='all';
    draw();rows.scrollTop=view.top;
  }
  window.addEventListener('pagehide',rememberView);
  try {size.value=localStorage.getItem(box.dataset.size)||'20';} catch {}
  if(!size.value) size.value='20';
  const node=(tag,text,cls='')=>{
    const n=document.createElement(tag);
    n.textContent=text;
    n.className=cls;
    return n;
  };
  function row(k){return draft.items[k]||draft.base[k];}
  function indexDraft(){
    const {items,base,review}=draft;
    sorted=Object.keys(items).sort((a,b)=>order.compare(items[a].name,items[b].name));
    checked=new Set(draft.checked);
    pending=new Set(review);
    const removed=Object.keys(base).filter(k=>!items[k]);
    const changed=sorted.filter(k=>base[k]&&Object.keys(items[k]).some(f=>items[k][f]!==base[k][f]));
    const added=sorted.filter(k=>!base[k]);
    diff=new Set([...changed,...added,...removed]);
    const total=sorted.length;
    const percent=total?Math.floor(checked.size*100/total):0;
    el('Percent').textContent=percent+'%';
    el('Bar').value=percent;
    const counts={all:total,checked:checked.size,unchecked:total-checked.size,diff:diff.size,review:pending.size};
    stats.querySelectorAll('button').forEach(b=>b.querySelector('b').textContent=counts[b.dataset.filter]);
    el('Finish').textContent=total>checked.size&&checked.size?'Завершить частичную сверку':'Завершить инвентаризацию';
    el('Summary').textContent='Все разделы · Добавлено '+added.length+' · Изменено '+changed.length+' · Удалено '+removed.length;
    el('Title').textContent='Инвентаризация №'+draft.id+(draft.readonly?' · просмотр':'');
    el('Legacy').hidden=!draft.legacy || !counts.unchecked;
    el('Excel').href=path+'/inventory/draft.xlsx?number='+draft.id+'&version='+draft.version;
  }
  function showPreview(report){
    preview.hidden=false;
    el('List').hidden=el('Show').hidden=true;
    el('Totals').textContent=report.stats.map(([key,n])=>key+' '+n).join(' · ');
    const head=node('tr','');
    for(const text of report.headers) head.append(node('th',text));
    preview.querySelector('thead').replaceChildren(head);
    const body=preview.querySelector('tbody');
    body.replaceChildren();
    for(const values of report.rows){
      const tr=node('tr','');
      for(const value of values) tr.append(node('td',value??'—'));
      body.append(tr);
    }
    if(report.stale) el('Error').textContent='Остатки изменились. Вернитесь к сверке и обновите остатки.';
    el('Finish').disabled=report.stale || !!pending.size;
    el('Back').focus();
  }
  function back(){
    preview.hidden=true;
    el('List').hidden=el('Show').hidden=false;
    el('Error').textContent='';
    draw();
  }
  async function send(op,data={},advance=null){
    if(busy)return;
    busy=true;
    el('Error').textContent='';
    const saved=el('Saved');
    const before=saved.textContent;
    saved.textContent=op==='preview'?'Готовим ведомость…':'Сохранение…';
    el('Content').inert=true;
    const controller=new AbortController();
    const timeout=setTimeout(()=>controller.abort(),30000);
    try {
      const res=await fetch(path+'/inventory',{
        method:'POST',signal:controller.signal,headers:{'Content-Type':'application/json'},
        body:JSON.stringify({op,id:draft.id,version:draft.version,...data})
      });
      const result=await res.json();
      if(!res.ok) throw Error(result.detail||'Не удалось сохранить изменения');
      if(op==='remove'||op==='cancel'){busy=false;workUI.clean(form);return location.reload();}
      if(op==='finish'){busy=false;workUI.clean(form);return location.assign(path+'?tab=moves');}
      if(op==='preview'){
        saved.textContent=before;
        el('Content').inert=false;
        showPreview(result);
        return;
      }
      const focus=op==='save'?(data.key||Object.keys(result.items).find(k=>!draft.items[k])):data.key;
      draft=result;
      if(op==='start'){
        box.dataset.countId=String(result.id);
        window.setCountStatus(result.active_count);
      }
      if(op==='start'||op==='refresh'||op==='undo'){
        page=1;query.value='';section.value='all';rows.scrollTop=0;
        mode=op==='refresh'&&draft.review.length?'review':'all';
      }
      if(op==='save'&&!data.key){
        section.value='all';query.value='';mode='all';
      }
      indexDraft();
      saved.textContent=draft.saved_at?'Сохранено '+draft.saved_at:'Черновик сохранён';
      workUI.clean(form);form.hidden=true;
      el('Content').hidden=false;
      el('Content').inert=false;
      draw(advance||focus);
      if(op==='start')resumeView();
      if(advance && filtered.includes(advance)) edit(advance);
    } catch(e) {
      saved.textContent=op==='preview'?before:'Проверьте сохранение';
      const message=e.name==='AbortError'||e instanceof TypeError ?
        (op==='preview'?'Не удалось получить ведомость. Проверьте связь и попробуйте снова.':
        'Нет подтверждения от сервера. Проверьте связь и состояние склада перед повтором.'):e.message;
      if(op==='start'){box.close();window.syncCountStatus();alert(message);}
      else if(box.open){
        el('Error').textContent=message;
        el('Error').scrollIntoView({block:'nearest'});
      } else alert(message);
    } finally {clearTimeout(timeout);busy=false;el('Content').inert=false;el('Loading').hidden=true;}
  }
  window.openCount=()=>{
    if(busy||box.open)return;
    el('Content').hidden=true;el('Loading').hidden=false;
    el('Title').textContent='Инвентаризация';
    el('Activity').hidden=true;preview.hidden=true;
    el('List').hidden=el('Show').hidden=false;
    delete box.dataset.countId;
    box.showModal();
    send('start',{resume:window.activeCountId});
  };
  window.removeStock=async (b,ref,balance,moves)=>{
    const d=b.dataset;
    if(await workUI.ask('Удалить «'+d.name+'» из раздела «'+d.cat+'»? Остаток '+balance+' '+d.unit+'. История сохранится.','Удалить',true))
      send('remove',{ref,balance,moves,name:d.name,confirm:true});
  };
  function edit(k=''){
    if(!form.hidden || draft.readonly)return;
    form.reset();
    if(section.value!=='all')field('category').value=section.value;
    form.dataset.key=k;
    if(k) for(const [f,v] of Object.entries(draft.items[k])) field(f).value=v;
    form.hidden=false;workUI.track(form);
    el('Hint').textContent=k?'Enter — сохранить и перейти дальше. '+row(k).name:'Введите новую позицию';
    if(k&&pending.has(k)){
      const old=draft.base[k];
      el('Hint').textContent=old?'Сейчас по учёту '+old.balance+' '+old.unit+'. Проверьте фактическое количество.':
        'Позиция исчезла со склада. При сохранении она будет добавлена заново после завершения.';
    }
    draw(k);
    const input=field(k?'balance':'name');
    input.focus();input.select();
  }
  function draw(focus=null){
    const {base,items,readonly}=draft;
    el('Cancel').disabled=!form.hidden;
    for(const id of ['Finish','Add','Refresh','Undo']){
      el(id).hidden=!!readonly;
      el(id).disabled=!form.hidden;
    }
    el('Undo').disabled=!draft.can_undo||!form.hidden;
    el('Show').disabled=!form.hidden;
    el('Finish').disabled=!form.hidden||!!pending.size;
    el('Excel').hidden=!form.hidden;
    for(const b of stats.querySelectorAll('button')){
      b.setAttribute('aria-pressed',String(mode===b.dataset.filter));
      b.disabled=!form.hidden;
    }
    query.disabled=section.disabled=size.disabled=!form.hidden;
    el('ResetView').hidden=mode==='all'&&!query.value&&section.value==='all'&&page===1;
    el('ResetView').disabled=!form.hidden;
    rows.replaceChildren();
    const needle=fold(query.value.trim());
    const keys=mode==='diff'?[...diff].sort((a,b)=>order.compare(row(a).name,row(b).name)):sorted;
    filtered=keys.filter(k=>(section.value==='all'||row(k).category===section.value)
      && (mode!=='review'||pending.has(k)) && (mode!=='checked'||checked.has(k))
      && (mode!=='unchecked'||!checked.has(k)) && fold(row(k).name).includes(needle));
    const n=filtered.length,limit=Number(size.value)||n||1,pages=Math.max(1,Math.ceil(n/limit));
    if(focus&&filtered.includes(focus)) page=1+Math.floor(filtered.indexOf(focus)/limit);
    page=Math.min(pages,Math.max(1,page));
    const first=(page-1)*limit;
    el('Range').textContent=page+' / '+pages+' · Найдено '+n;
    el('Prev').disabled=page===1||!form.hidden;
    el('Next').disabled=page===pages||!form.hidden;
    for(const k of filtered.slice(first,first+limit)){
      const r=row(k), old=base[k], removed=!items[k];
      const div=node('div','','bar count-row');
      const title=node('div',r.name,'grow');
      const status=removed?'Удалено':pending.has(k)?'Перепроверить и сохранить':
        checked.has(k)?'Проверено':'Не проверено';
      title.append(node('small',r.category+' · '+status+(!old?' · Новая':''),
                        pending.has(k)||removed?'warn':checked.has(k)?'ok':''));
      const qty=node('strong',removed?old.balance+' → 0 '+r.unit:
        (old&&(old.balance!==r.balance||old.unit!==r.unit||pending.has(k))?
        old.balance+' '+old.unit+' → ':'')+r.balance+' '+r.unit);
      div.append(title,qty);
      function button(text,action){
        const b=node('button',text,'btn btn-ghost');
        b.onclick=action;b.disabled=!form.hidden;
        div.append(b);
        return b;
      }
      if(!readonly&&!removed){
        if(!pending.has(k)){
          const mark=button(checked.has(k)?'✓ Проверено':'Проверить',()=>send('mark',{key:k}));
          mark.setAttribute('aria-pressed',String(checked.has(k)));
          mark.title=checked.has(k)?'Снять отметку':'Подтвердить текущее количество';
        }
        button(pending.has(k)?'Перепроверить':'Изменить',()=>edit(k));
        if(canDelete)button('✕',async()=>{
          if(await workUI.ask('Удалить «'+r.name+'» ('+r.category+', '+r.balance+' '+r.unit+') из черновика?','Удалить',true))
            send('delete',{key:k,confirm:true});
        }).setAttribute('aria-label','Удалить '+r.name);
      }
      rows.append(div);
      if(k===focus){
        div.classList.add('focused');
        rows.scrollTop=div.offsetTop-rows.offsetTop;
      }
    }
    if(!rows.childElementCount)rows.textContent='По выбранным условиям позиций нет';
  }
  form.onkeydown=e=>{
    if(e.key==='Enter' && !e.isComposing && e.target===field('balance')){
      e.preventDefault();
      if(e.repeat||busy)return;
      const i=filtered.indexOf(form.dataset.key);
      nextKey=i<0?null:filtered.slice(i+1).find(k=>draft.items[k]);
      form.requestSubmit();
      nextKey=null;
    }
  };
  form.onsubmit=e=>{
    e.preventDefault();
    const data=Object.fromEntries(new FormData(form));
    send('save',{...data,balance:Number(data.balance),key:form.dataset.key},nextKey);
  };
  function resetPage(){page=1;rows.scrollTop=0;draw();}
  stats.onclick=e=>{
    const b=e.target.closest('button');
    if(!b||b.disabled)return;
    mode=b.dataset.filter;
    if(!preview.hidden) back();
    query.value='';section.value='all';resetPage();
  };
  query.oninput=section.onchange=resetPage;
  el('ResetView').onclick=()=>{mode='all';query.value='';section.value='all';resetPage();};
  size.onchange=()=>{try{localStorage.setItem(box.dataset.size,size.value);}catch{}resetPage();};
  el('Prev').onclick=()=>{page--;rows.scrollTop=0;draw();};
  el('Next').onclick=()=>{page++;rows.scrollTop=0;draw();};
  el('Add').onclick=()=>edit();
  el('Discard').onclick=async()=>{if(busy||!await workUI.discard(form))return;form.hidden=true;el('Error').textContent='';draw();};
  el('Show').onclick=()=>send('preview');
  el('Back').onclick=back;
  el('Expand').onclick=()=>{
    const full=box.classList.toggle('expanded');
    el('Expand').textContent=full?'Свернуть':'На весь экран';
    el('Expand').setAttribute('aria-pressed',String(full));
  };
  el('Close').onclick=async()=>{
    if(busy)return;
    if(!form.hidden&&!await workUI.ask('Закрыть без сохранения открытой строки? Остальной черновик сохранится.','Закрыть без сохранения',true))return;
    workUI.clean(form);rememberView();box.close();
  };
  box.oncancel=e=>{e.preventDefault();el('Close').click();};
  window.addEventListener('beforeunload',e=>{
    if(busy||box.open&&!form.hidden){e.preventDefault();e.returnValue='';}
  });
  el('Finish').onclick=async()=>{
    if(!sorted.length&&Object.keys(draft.base).length){
      if(await workUI.ask('Все позиции отмечены к удалению. Склад останется пустым. Дата полной сверки не изменится.','Подтвердить удаление всех позиций',true))send('finish',{confirm_empty:true});
      return;
    }
    if(!checked.size&&sorted.length){
      if(await workUI.ask('Нет проверенных позиций. Отметьте проверенные строки или закройте окно, чтобы продолжить позже. Все правки в черновике сохранены.','Закрыть черновик'))el('Close').click();
      return;
    }
    const partial=checked.size<sorted.length;
    const warning=partial?'Частичная инвентаризация. Проверено '+checked.size+' из '+sorted.length+'. Непроверенные остатки и дата полной сверки сохранятся.\n':'';
    if(await workUI.ask(warning+el('Summary').textContent+'. Применить изменения по всем разделам и страницам?',el('Finish').textContent))send('finish');
  };
  el('Undo').onclick=()=>send('undo');
  el('Cancel').onclick=async()=>{
    if(await workUI.ask((draft.readonly?'Это черновик другого сотрудника. ':'')+'Отменить всю инвентаризацию №'+draft.id+'? Все правки черновика будут потеряны. Для перерыва нажмите «Закрыть черновик».','Отменить инвентаризацию',true))send('cancel');
  };
  el('Refresh').onclick=async()=>{
    if(await workUI.ask('Сверить с текущим складом? Введённые значения сохранятся. Изменившиеся позиции нужно будет перепроверить.','Сверить'))send('refresh');
  };
})();
