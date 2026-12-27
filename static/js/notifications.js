(() => {
  'use strict';
  const triggers = [...document.querySelectorAll('[data-notice-open]')];
  if (!triggers.length || !Number(document.querySelector('#drawer')?.dataset.account)) return;
  const dialog = document.createElement('dialog');
  dialog.id = 'notificationCenter';
  dialog.setAttribute('aria-labelledby','noticeTitle');
  dialog.innerHTML = '<div class="notice-panel"><header class="notice-header"><h2 id="noticeTitle">Уведомления</h2><button type="button" data-close aria-label="Закрыть">✕</button></header><nav class="notice-controls" aria-label="Фильтры"><button data-view="all" aria-pressed="true">Все</button><button data-view="unread" aria-pressed="false">Непрочитанные</button><button data-view="settings" aria-pressed="false">Настройки</button></nav><div class="notice-scroll" data-content></div><footer class="notice-footer"><span data-status role="status"></span><button data-read-all>Прочитать все</button><button data-retry hidden>Повторить</button></footer></div>';
  document.body.append(dialog);
  const el = (sel) => dialog.querySelector(sel);
  const content = el('[data-content]'), status = el('[data-status]');
  let view='all', latest=null, snapshot=null, more=false, cursor=0, busy=false, loading=false, seq=0, opener=null, dirty=false;
  const request = async (path='', options={}) => {
    const res = await fetch('/api/notifications'+path, {cache:'no-store',...options});
    if (!res.ok) throw new Error(String(res.status));
    return res.json();
  };
  const button = (label, action) => {const b=document.createElement('button');b.type='button';b.textContent=label;b.onclick=action;return b;};
  function updateBadge(data) {
    for (const t of triggers) {
      const badge=t.querySelector('.notice-badge');
      badge.hidden=!data.unread;badge.textContent=data.unread>99?'99+':data.unread;
      t.setAttribute('aria-label','Уведомления'+(data.unread?', непрочитанных: '+data.unread:''));
    }
    const edge=document.querySelector('.rail-edge');
    if(edge){
      let b=edge.querySelector('.notice-badge');
      if(!b){b=document.createElement('b');b.className='notice-badge notice-edge-badge';edge.append(b);}
      b.hidden=!data.unread;b.textContent=data.unread>99?'99+':data.unread;
      edge.setAttribute('aria-label','Открыть меню'+(data.unread?', непрочитанных уведомлений: '+data.unread:''));
    }
    window.trmkMobile?.dockBadge(data.unread);
  }
  function message(text){const p=document.createElement('div');p.className='notice-state';p.textContent=text;content.replaceChildren(p);}
  function syncFooter(){
    el('[data-read-all]').hidden=view==='settings';
    el('[data-read-all]').disabled=busy||!snapshot?.unread;
    status.textContent=snapshot?snapshot.unread+' непрочитанных':'';
  }
  const groups=new Map();
  function noticeEntry(n){
    const row=document.createElement('article');
    row.className='notice-entry'+(n.read?'':' unread');
    row.dataset.tone=['print_error','stock_critical'].includes(n.kind)?'error':n.kind==='print_finished'?'success':'info';
    const link=document.createElement('a');
    link.href=n.href;
    const title=document.createElement('strong');title.textContent=n.title;
    const body=document.createElement('p');body.textContent=n.body;
    const time=document.createElement('time');
    const date=new Date(n.created*1000);
    time.dateTime=date.toISOString();
    time.textContent=date.toLocaleString('ru-RU',{dateStyle:'short',timeStyle:'short'});
    link.append(title,body);
    link.addEventListener('click',e=>{
      if(e.defaultPrevented)return;
      if(!n.read)fetch('/api/notifications/read',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({id:n.id}),keepalive:true}).then(r=>{
          if(r.ok){n.read=true;row.classList.remove('unread');row.querySelector('button')?.remove();refresh(true);}
        }).catch(()=>{});
      if(e.ctrlKey||e.metaKey||e.shiftKey||e.altKey)return;
      dialog.close();
      if(link.href===location.href&&link.hash){
        e.preventDefault();
        window.dispatchEvent(new Event('hashchange'));
      }
    });
    row.append(link,time);
    if(!n.read)row.append(button('Прочитано',()=>mutate('/read','POST',{id:n.id})));
    return row;
  }
  function renderItems(data, append=false){
    if(!append){content.replaceChildren();cursor=0;groups.clear();}
    content.querySelector('.notice-more')?.remove();
    if(!data.items.length&&!append){message(view==='unread'?'Все уведомления прочитаны':'Пока нет уведомлений');return;}
    for(const n of data.items){
      // Одинаковое событие за один день. Каждая запись сохраняет собственную ссылку и отметку.
      const key=JSON.stringify([n.kind,n.title,n.body,n.href,new Date(n.created*1000).toDateString()]);
      const row=noticeEntry(n);
      let group=groups.get(key);
      if(!group){
        const box=document.createElement('div');
        box.className='notice-group';
        box.append(row);content.append(box);
        group={box,count:1,details:null};groups.set(key,group);
      }else{
        if(!group.details){
          group.details=document.createElement('details');
          group.details.append(document.createElement('summary'));
          group.box.append(group.details);
        }
        group.details.append(row);
        group.details.firstElementChild.textContent='Ещё таких событий · '+group.count;
        group.count++;
      }
      cursor=n.id;
    }
    more=data.more;
    if(more){const box=document.createElement('div');box.className='notice-more';box.append(button('Показать ещё',()=>refresh(true,true)));content.append(box);}
  }
  function renderSettings(data){
    const box=document.createElement('div');box.className='notice-settings';
    const intro=document.createElement('p');intro.textContent='Выберите события, которые хотите получать. Настройки сохраняются в вашей учётной записи.';box.append(intro);
    for(const k of data.settings.kinds){
      const label=document.createElement('label'), input=document.createElement('input');input.type='checkbox';input.checked=k.enabled;input.dataset.kind=k.kind;input.onchange=()=>{dirty=true;};label.append(input,document.createTextNode(k.label));box.append(label);
    }
    const label=document.createElement('label'),input=document.createElement('input');input.type='checkbox';input.checked=data.settings.toast;input.id='noticeToast';input.onchange=()=>{dirty=true;};label.append(input,document.createTextNode('Показывать всплывающие уведомления на сайте'));box.append(label);
    const save=button('Сохранить настройки',()=>mutate('/preferences','PUT',{disabled:[...box.querySelectorAll('[data-kind]:not(:checked)')].map(i=>i.dataset.kind),toast:input.checked}));save.className='notice-primary';box.append(save);content.replaceChildren(box);
  }
  async function refresh(force=false,append=false){
    if((document.hidden&&!force)||busy||(!force&&loading))return;
    if(append&&loading)return;
    const token=++seq,current=view;loading=true;
    try{
      const data=await request('?unread='+(current==='unread')+(append?'&before='+cursor:'')+(!dialog.open?'&summary=true':''));
      if(token!==seq)return;
      updateBadge(data);el('[data-retry]').hidden=true;
      if(latest!==null&&data.latest>latest&&data.unread&&data.settings.toast&&!dialog.open){
        window.toast?.('Есть новые уведомления','info');
      }
      const changed=!snapshot||data.latest!==snapshot.latest||data.unread!==snapshot.unread;
      latest=data.latest;snapshot=data;syncFooter();
      if(dialog.open && current===view){
        if(view==='settings'){if(!dirty&&(force||!content.querySelector('.notice-settings')))renderSettings(data);}
        else if(force||!content.querySelector('.notice-entry')||(!append&&cursor===0))renderItems(data,append);
        else if(!append&&changed&&content.scrollTop<5)renderItems(data);
      }
    }catch(e){if(token!==seq)return;status.textContent='Не удалось обновить';el('[data-retry]').hidden=false;if(dialog.open&&!content.querySelector('.notice-entry,.notice-settings'))message('Нет связи с сервером. Попробуйте ещё раз.');}
    finally{if(token===seq)loading=false;}
  }
  async function mutate(path,method,payload){
    if(busy)return;busy=true;seq++;loading=false;syncFooter();
    try{await request(path,{method,headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});dirty=false;if(path==='/preferences')window.toast?.('Настройки сохранены','success');}
    catch(e){window.toast?.('Не удалось сохранить','error');busy=false;syncFooter();status.textContent='Не удалось сохранить. Повторите действие.';return;}
    busy=false;await refresh(true);
  }
  function switchView(next){
    if(dirty&&!window.confirm('Настройки не сохранены. Отменить изменения?'))return;
    dirty=false;view=next;for(const b of dialog.querySelectorAll('[data-view]'))b.setAttribute('aria-pressed',String(b.dataset.view===view));message('Загрузка…');syncFooter();refresh(true);
  }
  for(const b of dialog.querySelectorAll('[data-view]'))b.onclick=()=>switchView(b.dataset.view);
  el('[data-read-all]').onclick=()=>snapshot&&mutate('/read','POST',{through:snapshot.latest});
  el('[data-retry]').onclick=()=>refresh(true);
  function close(){if(!dirty||window.confirm('Настройки не сохранены. Закрыть?')){dirty=false;dialog.close();}}
  el('[data-close]').onclick=close;
  dialog.addEventListener('cancel',e=>{e.preventDefault();close();});
  dialog.addEventListener('close',()=>{opener?.focus();});
  for(const t of triggers)t.addEventListener('click',()=>{
    opener=t;
    if(document.body.classList.contains('drawer-open')){window.toggleDrawer?.();opener=document.querySelector('.header .burger')||t;}
    if(!dialog.open){dialog.showModal();switchView('all');}
  });
  setInterval(()=>refresh(),45000);
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh();});
  window.addEventListener('focus',()=>refresh());
  window.addEventListener('online',()=>refresh());
  refresh();
})();
