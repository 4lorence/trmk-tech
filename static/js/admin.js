(() => {
  const $ = (s, root=document) => root.querySelector(s);
  const el = (tag, cls='', text='') => {
    const n=document.createElement(tag);
    n.className=cls;
    n.textContent=text;
    return n;
  };
  const button = (text, fn, primary=false) => {
    const n=el('button',primary?'aBtn primary':'aBtn',text);
    n.type='button';
    n.onclick=async e=>{
      e.preventDefault();
      n.disabled=true;
      try { await fn(); } catch(err) { toast(err.message,'error'); }
      finally { n.disabled=false; }
    };
    return n;
  };
  const link=(text,url)=>{
    const a=el('a','aBtn',text);
    a.href=url;
    return a;
  };
  const hint=text=>el('p','muted',text);
  const line=(...children)=>{
    const n=el('div','aLine');
    n.append(...children);
    return n;
  };
  const when=t=>t?new Date(t*1000).toLocaleString('ru-RU',{dateStyle:'short',timeStyle:'short'}):'—';
  const size=n=>n==null?'—':n>=1073741824?(n/1073741824).toFixed(1)+' ГБ':(n/1048576).toFixed(2)+' МБ';
  const api=async(path,method='GET',body)=>{
    const props={method};
    if(body instanceof FormData) props.body=body;
    else if(body) {
      props.headers={'Content-Type':'application/json'};
      props.body=JSON.stringify(body);
    }
    const r=await fetch('/api/admin/'+path,props);
    if(r.status===401) location.assign('/login');
    const data=await r.json();
    if(!r.ok) throw Error(typeof data.detail==='string'?data.detail:'Проверьте введённые данные');
    return data;
  };
  const page=$('#adminPage');
  const panel=(title,...nodes)=>{
    const p=el('section','panel aPanel');
    p.append(el('h2','',title),...nodes);
    page.append(p);
    return p;
  };
  const params=new URLSearchParams(location.search);
  const tab=$('.admin-jump').value;
  if(['history','visits'].includes(tab)){
    const form=el('form','aLine');
    const input=el('input','input'), day=el('input','input');
    day.type='date'; day.name='day'; day.value=params.get('day')||'';
    input.name='query'; input.value=params.get('query')||'';
    input.placeholder='Поиск за всё время';
    const key=el('input'); key.type='hidden'; key.name='tab'; key.value=tab;
    const index=Math.max(1,Number(params.get('page'))||1);
    const url=i=>{const p=new URLSearchParams(params); p.set('page',i); return '?'+p;};
    form.append(key,input,day,el('button','aBtn primary','Найти'),link('Сбросить','?tab='+tab));
    if(index>1)form.append(link('← Назад',url(index-1)));
    form.append(hint('Стр. '+index));
    if(document.body.dataset.more==='1')form.append(link('Далее →',url(index+1)));
    $('#tab-'+tab).prepend(form);
    $('.audit-search input',$('#tab-'+tab)).placeholder='Фильтр на этой странице';
  } else if(tab!=='users') page.hidden=false;
  const roles={
    'Администратор':[],
    'Руководитель':['menu.dashboard','menu.registry','menu.warehouse','menu.tech_warehouse','warehouse.reports','tech_warehouse.reports','menu.akb','menu.tasks','tasks.assign','menu.info','info.view','menu.documents','docs.view','menu.models'],
    'Кладовщик':['menu.dashboard','menu.warehouse','warehouse.create','warehouse.edit','warehouse.inventory','warehouse.reports','menu.tasks'],
    'Специалист по закупкам':['menu.dashboard','menu.registry','items.edit','menu.tasks'],
    'Сотрудник':['menu.dashboard','menu.tasks','menu.info','info.view','info.comment'],
    'Наблюдатель':['menu.dashboard','menu.info','info.view'],
    'Киоск':['kiosk']
  };
  const presets=()=>{
    const s=el('select','input');
    s.add(new Option('Сохранить индивидуальные права',''));
    for(const k of Object.keys(roles))s.add(new Option(k,k));
    return s;
  };
  function profile(u,me){
    const path='users/'+u.id+'/';
    const modal=el('dialog','aPanel');
    document.body.append(modal);
    modal.onclose=()=>modal.remove();
    const name=el('input','input');
    name.value=u.username; name.maxLength=80;
    const fixed=u.username==='admin'||u.id===me;
    name.disabled=u.username==='admin';
    const role=el('select','input');
    role.add(new Option('Пользователь','user'));
    role.add(new Option('Администратор','admin'));
    role.value=u.role; role.disabled=fixed;
    const preset=presets();
    preset.disabled=fixed;
    const boxes={};
    const lists=line();
    for(const [k,title] of Object.entries({kiosk:'Киоск',registry:'Закупки',tasks:'Задачи'})){
      const input=el('input'); input.type='checkbox';
      input.checked=k==='tasks'?!!u.show_tasks:u.role==='admin'?
        $('.admin-row[data-uid="'+u.id+'"] [data-list="'+k+'"]').checked:!u['hide_'+k];
      boxes[k]=input;
      const label=el('label'); label.append(input,' '+title);
      lists.append(label);
    }
    const preview=hint('Шаблон заменит права только после сохранения. Отдельные права доступны в строке пользователя.');
    preset.onchange=()=>{
      role.value=preset.value?(preset.value==='Администратор'?'admin':'user'):u.role;
      role.disabled=fixed||!!preset.value;
      preview.textContent=preset.value==='Администратор'?'Полный доступ ко всем разделам управления':
        (roles[preset.value]||[]).map(k=>labels[k]).join(' · ')||'Текущие права сохранятся';
    };
    const save=button('Сохранить',async()=>{
      if(role.value!==u.role&&!await workUI.ask('Изменить роль на «'+role.selectedOptions[0].text+'»?','Применить'))return;
      if(preset.value&&role.value==='user'&&!await workUI.ask('Заменить индивидуальные права выбранным шаблоном?','Применить'))return;
      await api(path+'profile','PATCH',{username:name.value,role:role.value,
        permissions:preset.value&&role.value==='user'?roles[preset.value]:null,
        kiosk:boxes.kiosk.checked,registry:boxes.registry.checked,tasks:boxes.tasks.checked});
      location.reload();
    },true);
    const photo=el('input'); photo.type='file'; photo.accept='image/jpeg,image/png,image/webp';
    const upload=button('Загрузить фото',async()=>{
      if(!photo.files.length)throw Error('Выберите файл до 4 МБ');
      const data=new FormData(); data.append('photo',photo.files[0]);
      await api(path+'avatar','POST',data);
      location.reload();
    });
    const access=async action=>{
      if(!await workUI.ask('Завершить все сеансы пользователя и применить действие?','Завершить',true))return;
      await api(path+'access?action='+action,'POST');
      location.reload();
    };
    const actions=line(button('Выйти на всех устройствах',()=>access('logout')),button('Пароль',()=>{
      modal.close(); openPwdModal(u.id,u.username);
    }));
    if(!fixed){
      if(u.blocked>Date.now()/1000) actions.append(button('Разблокировать',()=>access('unblock')));
      else {
        const duration=el('select','input');
        for(const [k,title] of Object.entries({hour:'На час',day:'На сутки',week:'На неделю',block:'До разблокировки'}))
          duration.add(new Option(title,k));
        actions.append(duration,button('Заблокировать',()=>access(duration.value)));
      }
    }
    modal.append(line(el('h2','','Профиль'),button('Закрыть',()=>modal.close())),
      hint('Имя для входа'),name,line(role,preset),preview,el('b','','Показывать в списках'),lists,save,
      el('hr'),hint('Фото профиля · JPG, PNG или WebP'),line(photo,upload),el('hr'),actions);
    modal.showModal();
  }
  let labels;
  // Формы, локальный фильтр и навигация не зависят от загрузки профилей.
  function setupRights(row){
    const dialog=$('.rights-sheet',row), checks=$('.perm-checks',dialog);
    const filter=$('.permission-filter',dialog), groups=[...checks.children];
    const fold=text=>text.trim().toLowerCase().replaceAll('ё','е');
    const uid=Number(row.dataset.uid);
    const refresh=()=>{
      const q=fold(filter.value);
      let count=0;
      for(const group of groups){
        const heading=$('summary',group).textContent;
        const labels=[...group.querySelectorAll('.perm-check')];
        for(const label of labels)label.hidden=!fold(heading+' '+label.textContent).includes(q);
        group.hidden=labels.every(n=>n.hidden);
        if(!group.hidden)count++;
        group.open=q?!group.hidden:group.dataset.expanded==='true';
      }
      $('[data-empty-perms]',dialog).hidden=!!count;
      $('.account-tools',dialog).hidden=$('.access-help',dialog).hidden=!!q;
      $('.sheet-scroll',dialog).scrollTop=0;
    };
    filter.oninput=refresh;
    for(const group of groups)group.ontoggle=()=>{
      if(!filter.value.trim())group.dataset.expanded=String(group.open);
    };
    $('.open-rights',row).onclick=()=>{
      filter.value='';
      for(const [index,group] of groups.entries())group.dataset.expanded=String(index===0);
      refresh();togglePerm(uid);workUI.track(checks);dialog.showModal();
    };
    async function close(){
      if(!await workUI.discard(checks))return false;
      for(const input of checks.querySelectorAll('input'))input.checked=input.defaultChecked;
      togglePerm(uid);dialog.close();return true;
    }
    $('.modal-btns .btn-ghost',dialog).onclick=close;
    dialog.oncancel=e=>{e.preventDefault();close();};
    dialog.onclick=async e=>{
      const action=e.target.closest('[data-account-action]')?.dataset.accountAction;
      if(!action||!await close())return;
      const name=$('.user-name',row).textContent;
      if(action==='password')openPwdModal(uid,name);
      if(action==='delete')deleteUser(uid,name);
    };
  }
  function setupUsers(){
    document.querySelectorAll(".account-row").forEach(setupRights);
    const form=$('form.user-form');
    const preset=presets();
    preset.options[0].text='Выбрать шаблон прав';
    preset.onchange=()=>{
      const k=preset.value;
      if(!k)return;
      $('[name=role]',form).value=k==='Администратор'?'admin':'user';
      form.querySelectorAll('[name=perm]').forEach(n=>n.checked=roles[k].includes(n.value));
      applyKioskMode(form);
    };
    form.prepend(preset);
    workUI.track(form);
    form.onsubmit=async e=>{
      e.preventDefault();
      const submit=$('[type=submit]',form);
      const release=workUI.start(form,submit);if(!release)return;
      try{
        const r=await fetch(form.action,{method:'POST',body:new FormData(form)});
        if(!r.ok)throw Error((await r.json()).detail||'Не удалось создать пользователя');
        workUI.clean(form);release();location.reload();
      }catch(err){toast(err.message,'error');}
      finally{release();}
    };
    for (const toggle of document.querySelectorAll('.admin-row .list-toggle')) {
      toggle.onclick=()=>toggle.setAttribute('aria-expanded',String(toggle.getAttribute('aria-expanded')!=='true'));
    }
    const query=$('#findUser');
    const saved=workUI.read();
    if(!query.value)workUI.apply(['findUser'],saved);
    workUI.remember(()=>workUI.values(['findUser']));
    query.oninput=()=>{
      let count=0;const rows=[...document.querySelectorAll('.user-item')];
      rows.forEach(n=>{n.hidden=!$('.user-name',n).textContent.toLowerCase().includes(query.value.toLowerCase().trim());if(!n.hidden)count++;});
      $('#userFound').textContent='Найдено '+count+' из '+rows.length;
      workUI.filters(['findUser'],$('#userReset'),!!query.value,$('#userFound'));
    };
    $('#userReset').onclick=()=>{const old=query.value;query.value='';query.oninput();toast('Поиск сброшен','info',()=>{query.value=old;query.oninput();});};
    query.oninput();
    workUI.restore(saved.pos);
    form.inert=false;
    $('.user-list').inert=false;
  }
  function users(data){
    for(const u of data.users){
      const row=$('.user-item[data-uid="'+u.id+'"]');
      if(!row)continue;
      const info=$('.user-info',row);
      if(u.photo){
        const photo=el('img','portrait');
        photo.alt='';
        photo.onload=()=>$('.portrait',info)?.replaceWith(photo);
        photo.src='/api/admin/users/'+u.id+'/avatar';
      }
      const blocked=u.blocked>Date.now()/1000;
      row.classList.toggle('login-blocked',blocked);
      $('.profile-loading',info).replaceWith(hint(blocked?'Заблокирован до '+when(u.blocked):'Активность · '+when(u.last_seen)));
      $('button.profile-loading',row).replaceWith(button('Профиль',()=>profile(u,data.me)));
    }
    clearPendingProfiles();
  }
  function clearPendingProfiles(){
    for(const stub of document.querySelectorAll('.user-item .profile-loading'))stub.remove();
  }
  function sessions(data){
    const p=panel('Активные сессии · '+data.sessions.length,hint('Время последнего обращения обновляется раз в минуту. IP может принадлежать прокси.'),button('Обновить',()=>location.reload()));
    for(const s of data.sessions){
      const box=el('div','aRecord');
      box.append(el('b','',s.username+(s.current?' · это устройство':'')),hint(s.browser+' · '+s.ip),
        hint('Вход '+when(s.started)+' · Активность '+when(s.seen)));
      p.append(line(box,button('Завершить',async()=>{
        if(!await workUI.ask('Завершить сессию '+s.username+'?','Завершить',true))return;
        await api('sessions/'+s.id,'DELETE'); location.reload();
      })));
    }
  }
  function settings(cfg){
    const p=panel('Настройки сайта',hint('Используется местное время сервера. Минимум три последние ежедневные копии сохраняются всегда.'));
    const form=el('form','aGrid');
    for(const [key,title,lo,hi] of [
      ['daily','Ежедневное копирование'],['hour','Час запуска',0,23],['retention','Хранить ежедневные копии, дней',1,365],
      ['disk','Предупреждать при свободном месте ниже, %',1,90],['temperature','Порог температуры, °C',40,100],
      ['idle','Выход при бездействии, мин. (0 отключает)',0,43200],
      ['keep_kiosk','Не завершать по бездействию сеансы киосков'],
      ['keep_farm','Не завершать сеансы экранов фермы (только отдельные пользователи с правами на ферму и просмотр камер)']]){
      const label=el('label','aRecord',title), n=el('input','input');
      n.name=key;
      if(lo===undefined){n.type='checkbox'; n.checked=cfg[key]; n.className='';}
      else {n.type='number'; n.required=true; n.min=lo; n.max=hi; n.value=cfg[key];}
      label.append(n); form.append(label);
    }
    form.append(el('button','aBtn primary','Сохранить настройки'));
    form.onsubmit=async e=>{
      e.preventDefault();
      const body={};
      for(const field of form.elements)if(field.name)body[field.name]=field.type==='checkbox'?field.checked:Number(field.value);
      try{await api('settings','PUT',body); window.dispatchEvent(new Event('trmk-session-config')); toast('Настройки сохранены','success');}catch(err){toast(err.message,'error');}
    };
    p.append(form);
  }
  function backups(d,cfg){
    const p=panel('Резервные копии',hint((cfg.daily?'Ежедневно с '+cfg.hour+':00 · '+cfg.retention+' дн.':'Автокопирование отключено')+
      (d.external?' · внешний диск настроен':' · локально на сервере')),
      hint('Полный архив включает базу, черновики обоих складов, настройки сайта и вложения. Периодически скачивайте его на другое устройство.'),
      line(button('Создать полную копию',async()=>{await api('backups','POST'); location.reload();},true),
        link('Только база','/api/admin/backup/db'),link('Код и файлы','/api/admin/backup/code'),link('Расписание','?tab=settings')));
    if(d.pending)p.append(button('Отменить восстановление',async()=>{
      await api('backups/cancel','POST',{name:d.pending,external:false}); location.reload();
    }));
    for(const b of d.backups){
      const type={manual:'Ручная',daily:'Ежедневная',upgrade:'До обновления',safety:'До восстановления'}[b.name.split('-')[0]];
      const box=el('div','aRecord');
      box.append(el('b','',when(b.time)+' · '+type),hint((b.external?'Внешний диск':'Сервер')+' · '+size(b.size)+' · '+b.name));
      const job={name:b.name,external:b.external};
      const row=line(box,link('Скачать','/api/admin/backups/'+b.name+'?external='+b.external),
        button('Проверить',async()=>alert((await api('backups/verify','POST',job)).message)));
      if(!d.pending)row.append(button('Восстановить',async()=>{
        const confirmation=prompt('При перезапуске службы данные обоих складов, пользователей и сайта будут заменены копией от '+when(b.time)+'. Более поздние изменения останутся в страховочной копии. Введите ВОССТАНОВИТЬ');
        if(!confirmation)return;
        await api('backups/restore','POST',{...job,confirmation}); location.reload();
      }));
      p.append(row);
    }
  }
  function server(d,version){
    const s=d.stats;
    const grid=el('div','aGrid');
    for(const [k,v] of Object.entries({'Процессор':s.cpu==null?'—':s.cpu+' %','Температура':s.temp==null?'—':s.temp+' °C',
       'Оперативная память':size(s.used)+' / '+size(s.memory),'Свободно на диске':size(s.free)+' / '+size(s.total),
       'База данных':size(s.database),'Загруженные файлы':size(s.files),
       'Время работы':s.uptime==null?'—':Math.floor(s.uptime/86400)+' д. '+Math.floor(s.uptime%86400/3600)+' ч. '+Math.floor(s.uptime%3600/60)+' мин.',
       'Последняя копия':when(d.backups[0]?.time),'Версия':version})){
      const box=el('div','aRecord'); box.append(hint(k),el('strong','',v)); grid.append(box);
    }
    panel('Сервер · '+(d.warnings.length?'требует внимания':'работает'),grid,button('Обновить показатели',()=>location.reload()));
  }
  async function analytics(){
    const zone=document.body.dataset.reportZone;
    const timeZone=zone==='МСК'?'Etc/GMT-3':zone;
    const zoneLabel=zone==='Europe/Moscow'?'МСК':zone;
    const dateFormat=new Intl.DateTimeFormat('ru-RU',{timeZone,dateStyle:'short',timeStyle:'short'});
    const dayFormat=new Intl.DateTimeFormat('sv-SE',{timeZone,year:'numeric',month:'2-digit',day:'2-digit'});
    const preferenceKey='warehouseAnalytics.'+document.body.dataset.adminId;
    const period=el('select','input');
    period.setAttribute('aria-label','Период');
    for(const [v,t] of [[1,'24 часа'],[7,'7 дней'],[30,'30 дней'],[90,'90 дней'],[365,'Год'],[0,'Всё время']])period.add(new Option(t,v));
    period.add(new Option('Произвольный период','custom'));
    let prefs={};try{prefs=JSON.parse(localStorage.getItem(preferenceKey)||'{}')||{};}catch(e){}
    period.value=prefs.period||'30';if(!period.value)period.value='30';
    const from=el('input','input'),to=el('input','input');from.type=to.type='date';from.value=prefs.from||dayFormat.format(Date.now()-29*86400000);to.value=prefs.to||dayFormat.format(Date.now());
    from.setAttribute('aria-label','С даты');
    to.setAttribute('aria-label','По дату включительно');
    const dates=line(from,to);dates.hidden=period.value!=='custom';
    const query=()=>period.value==='custom'?'days=0&start_date='+encodeURIComponent(from.value)+'&end_date='+encodeURIComponent(to.value):'days='+period.value;
    const recipient=el('select','input');recipient.add(new Option('Все получатели',''));if(prefs.recipient){recipient.add(new Option(prefs.recipient,prefs.recipient));recipient.value=prefs.recipient;}
    let sortKey=prefs.sortKey||'issues', descending=prefs.descending!==false, cache=null;
    recipient.setAttribute('aria-label','Получатель');
    const dateText=v=>v?dateFormat.format(new Date(v.replace(' ','T')+'Z')):'—';
    const output=el('div','aPanel analytics-compact');
    let view=['overview','people','items','history'].includes(prefs.view)?prefs.view:'overview',historyPage=1;
    const metric=el('select','input');metric.add(new Option('По операциям',''));if(prefs.metric){metric.add(new Option(prefs.metric,prefs.metric));metric.value=prefs.metric;}
    const nav=line(...[['overview','Обзор'],['people','Получатели'],['items','Имущество'],['history','История']].map(([key,title])=>button(title,()=>{view=key;historyPage=1;return load();})));
    nav.classList.add('analytics-nav');
    panel('Аналитика склада ТЭЧ',hint('Выдачи через киоск и с телефона, без 3D-моделей. Время · '+zoneLabel),line(period,recipient,button('Обновить',()=>{cache=null;return load();})),dates,nav,output);
    const fmt=n=>Number(n||0).toLocaleString('ru-RU',{maximumFractionDigits:3});
    const quantities=rows=>rows.map(x=>fmt(x.quantity)+' '+(x.unit||'')).join(' · ')||'—';
    function table(headers,rows,keys=null){
      const wrap=el('div','analytics-scroll'),t=el('table','audit-table analytics-table'),head=el('thead'),hr=el('tr');
      headers.forEach((h,i)=>{const th=el('th');if(keys&&keys[i]){const k=keys[i];th.setAttribute('aria-sort',sortKey===k?(descending?'descending':'ascending'):'none');const btn=button(h+(sortKey===k?(descending?' ↓':' ↑'):' ↕'),()=>{descending=sortKey===k?!descending:k!=='name';sortKey=k;return load();});btn.classList.add('analytics-link');th.append(btn);}else th.textContent=h;hr.append(th);});head.append(hr);t.append(head);
      const body=el('tbody');for(const cells of rows){const tr=el('tr');for(const v of cells){const td=el('td');if(v instanceof Node)td.append(v);else td.textContent=v;tr.append(td);}body.append(tr);}t.append(body);wrap.append(t);return wrap;
    }
    function bars(rows,label,value){
      const box=el('div','aPanel'),max=Math.max(1,...rows.map(value));
      for(const r of rows){const track=el('div','analytics-track'),fill=el('div','analytics-fill');fill.style.width=(100*value(r)/max)+'%';track.append(fill);const row=el('div','analytics-bar');const link=button(label(r),()=>openPerson(r.recipient));link.classList.add('analytics-link');track.title=label(r)+' · '+fmt(value(r));row.append(link,track,el('b','',fmt(value(r))));box.append(row);}return box;
    }
    function itemBrowser(host,filters){
      const search=el('input','input'),limit=el('select','input'),results=el('div');
      search.type='search';
      search.placeholder='Поиск имущества';
      search.setAttribute('aria-label','Поиск имущества');
      limit.setAttribute('aria-label','Позиций на странице');
      results.setAttribute('aria-live','polite');
      for(const size of [20,50,100])limit.add(new Option(String(size),size));
      host.append(el('h2','','Имущество'),line(search,limit),results);
      let timer,generation=0;
      async function renderItems(page=1){
        const token=++generation;
        results.replaceChildren(hint('Загрузка…'));
        try{
          const params=new URLSearchParams({page,size:limit.value,q:search.value});
          const data=await api('warehouse-items?'+filters+'&'+params);
          if(token!==generation||!host.isConnected)return;
          if(!data.total)return results.replaceChildren(hint('Нет совпадений'));
          const first=(page-1)*Number(limit.value);
          const controls=line(hint('Показано '+(first+1)+'–'+(first+data.items.length)+' из '+data.total));
          if(page>1)controls.append(button('Назад',()=>renderItems(page-1)));
          if(data.more)controls.append(button('Далее',()=>renderItems(page+1)));
          results.replaceChildren(controls,table(['Наименование','Категория','Количество','Выдач'],
            data.items.map(r=>[r.name,r.category,quantities([r]),fmt(r.issues)])));
        }catch(e){if(token===generation)results.replaceChildren(hint(e.message));}
      }
      search.oninput=()=>{
        ++generation;
        results.replaceChildren(hint('Поиск…'));
        clearTimeout(timer);
        timer=setTimeout(()=>{if(results.isConnected)renderItems();},250);
      };
      limit.onchange=()=>{clearTimeout(timer);renderItems();};
      renderItems();
    }
    let seq=0;
    async function load(){
      const token=++seq,who=recipient.value;
      output.replaceChildren(hint('Загрузка…'));
      try{
        dates.hidden=period.value!=='custom';if(period.value==='custom'&&(!from.value||!to.value||from.value>to.value))throw Error('Выберите корректный диапазон дат');
        const filters=query()+'&recipient='+encodeURIComponent(who);
        try{localStorage.setItem(preferenceKey,JSON.stringify({period:period.value,from:from.value,to:to.value,recipient:who,view,metric:metric.value,sortKey,descending}));}catch(e){}
        let d;
        if(cache?.key===filters&&Date.now()-cache.time<30000)d=cache.data;
        else{
          d=await api('warehouse-analytics?'+filters+'&include_items=false');
          if(token!==seq)return;
          cache={key:filters,data:d,time:Date.now()};
        }
        recipient.replaceChildren(new Option('Все получатели',''));
        const names=new Set(d.names);
        if(who)names.add(who);
        [...names].sort((a,b)=>a.localeCompare(b,'ru')).forEach(n=>recipient.add(new Option(n,n)));recipient.value=who;
        const selectedUnit=metric.value;
        metric.replaceChildren(new Option('По операциям',''));
        d.units.forEach(r=>metric.add(new Option('Количество · '+r.unit,r.unit)));
        if([...metric.options].some(o=>o.value===selectedUnit))metric.value=selectedUnit;
        [...nav.querySelectorAll('button')].forEach((b,i)=>{const active=['overview','people','items','history'][i]===view;b.classList.toggle('analytics-active',active);b.setAttribute('aria-pressed',String(active));});
        output.replaceChildren();
        const grid=el('div','aGrid');
        for(const [k,v] of [[who?'Дней с выдачами':'Получателей',fmt(who?d.daily.length:d.summary.recipients)],['Выдач',fmt(d.summary.issues)],['Уникальных позиций',fmt(d.unique_items)],['Количество',quantities(d.units)]]){
          const box=el('div','aRecord');box.append(hint(k),el('strong','',v));grid.append(box);
        }
        output.append(el('h2','',who?'Получатель: '+who:'Сводная статистика'),grid);
        if(d.summary.ungrouped)output.append(hint('Старые строки без номера корзины: '+d.summary.ungrouped));
        if(!d.summary.lines){
          output.append(hint('За выбранный период выдач нет.'));
          return;
        }
        if(view==='people'||(view==='overview'&&!who)){
          const list=[...d.recipients];
          const byPerson=new Map();
          for(const row of d.recipient_units){
            if(!byPerson.has(row.recipient))byPerson.set(row.recipient,new Map());
            byPerson.get(row.recipient).set(row.unit,row);
          }
          const unit=metric.value;
          const qty=r=>byPerson.get(r.recipient)?.get(unit)?.quantity||0;
          const value=unit?qty:r=>r.issues;
          const ranked=[...list].sort((a,b)=>value(b)-value(a));
          const switches=el('div','analytics-switches');
          for(const opt of metric.options){
            const btn=button(opt.text,()=>{metric.value=opt.value;return load();});
            btn.classList.toggle('analytics-active',opt.value===unit);
            btn.setAttribute('aria-pressed',String(opt.value===unit));
            switches.append(btn);
          }
          const comparison=el('section','analytics-comparison');
          comparison.append(el('h2','',who?'Получатель':view==='overview'?'Сравнение получателей · топ-5':'Сравнение получателей'),switches,
            bars(view==='overview'?ranked.slice(0,5):ranked,r=>r.recipient,value));
          output.append(comparison);
          if(view==='people'){
            if(!unit&&sortKey==='quantity'){sortKey='issues';descending=true;}
            list.sort((a,b)=>(descending?-1:1)*(sortKey==='name'?a.recipient.localeCompare(b.recipient,'ru'):
              sortKey==='quantity'?qty(a)-qty(b):sortKey==='last_issue'?(a.last_issue||'').localeCompare(b.last_issue||''):
              a[sortKey]-b[sortKey]));
            if(!unit)output.append(hint('Для сортировки по количеству выберите единицу измерения выше.'));
            output.append(table(['Получатель','Выдач','Строк',unit?'Количество · '+unit:'Количество','Последняя выдача'],
              list.map(r=>[Object.assign(button(r.recipient,()=>openPerson(r.recipient)),{className:'analytics-link'}),
                fmt(r.issues),fmt(r.lines),unit?fmt(qty(r)):quantities([...byPerson.get(r.recipient).values()]),dateText(r.last_issue)]),
              ['name','issues','lines',unit?'quantity':null,'last_issue']));
          }
        }
        if(view==='overview'){
          const charts=el('div','analytics-charts'),daily=el('section','aRecord'),cat=el('section','aRecord');
          daily.append(el('h2','','Динамика выдач'));
          const plot=el('div','analytics-plot analytics-fit');
          const {start,end}=d;
          const span=(Date.parse(end)-Date.parse(start))/86400000;
          const monthly=span>90,weekly=!monthly&&span>35;
          const bucket=day=>monthly?day.slice(0,7):weekly?new Date(Date.parse(start)+Math.floor((Date.parse(day)-Date.parse(start))/604800000)*604800000).toISOString().slice(0,10):day;
          const map=new Map();for(let t=Date.parse(start),n=0;t<=Date.parse(end)&&n<36600;t+=86400000,n++)map.set(bucket(new Date(t).toISOString().slice(0,10)),0);
          for(const r of d.daily){const k=bucket(r.day);map.set(k,(map.get(k)||0)+r.issues);}
          const days=[...map].sort((a,b)=>a[0].localeCompare(b[0])),max=Math.max(1,...days.map(r=>r[1])),step=Math.max(1,Math.ceil(max/4)),top=step*4;
          const axis=el('div','analytics-axis');for(let i=4;i>=0;i--)axis.append(el('span','',fmt(i*step)));
          const columns=el('div','analytics-columns');days.forEach(([day,n],i)=>{const col=el('div','analytics-column'),bar=el('div','analytics-vertical');bar.style.height=(n/top*110)+'px';col.title=day+' · '+n+' выдач';col.append(el('span','',n&&days.length<=35?fmt(n):''),bar,el('small','',i%Math.max(1,Math.ceil(days.length/8))===0?monthly?day.slice(5)+'.'+day.slice(2,4):day.slice(8)+'.'+day.slice(5,7):''));columns.append(col);});plot.append(axis,columns);
          daily.append(plot);cat.append(el('h2','','Категории'));
          const colors=['#819fec','#43a58d','#d4aa60','#b58bd5'];
          const units=[...new Set(d.categories.map(r=>r.unit))];
          for(const unit of units){const rows=d.categories.filter(r=>r.unit===unit),total=rows.reduce((a,r)=>a+Number(r.quantity),0);let offset=0;
            const ring=el('div','analytics-ring'),segments=rows.map((r,i)=>{const start=offset;offset+=total?100*r.quantity/total:0;return colors[i%colors.length]+' '+start+'% '+offset+'%';});
            if(total>0)ring.style.background='conic-gradient('+segments.join(',')+')';
            ring.append(el('b','',fmt(total)+' '+unit));const group=el('div','analytics-category-group'),legend=el('div','analytics-legend');group.append(ring,legend);cat.append(group);
            rows.forEach((r,i)=>{const dot=el('span','analytics-dot');dot.style.background=colors[i%colors.length];legend.append(line(dot,el('span','',r.category+' · '+quantities([r])+' · '+(total?100*r.quantity/total:0).toLocaleString('ru-RU',{maximumFractionDigits:1})+'%')));});
          }
          charts.append(daily,cat);output.insertBefore(charts,output.querySelector('.analytics-comparison'));
        }
        if(view==='items'||(who&&view==='overview'))itemBrowser(output,filters);
        if(view==='history'){
          const h=await api('warehouse-history?'+filters+'&page='+historyPage);
          if(token!==seq)return;
          for(const r of h.items){const details=el('details','aRecord');details.append(el('summary','',dateText(r.date)+' · '+r.recipient+' · '+r.lines+' строк'),table(['Наименование','Категория','Количество'],r.items.map(x=>[x.name,x.category,fmt(x.qty)+' '+x.unit])));output.append(details);}
          const pager=line(hint('Страница '+historyPage));
          if(historyPage>1)pager.prepend(button('Назад',()=>{historyPage--;return load();}));
          if(h.more)pager.append(button('Далее',()=>{historyPage++;return load();}));
          output.append(pager);
        }
      }catch(e){if(token===seq)output.replaceChildren(hint(e.message));}
    }
    async function openPerson(name){
      const dialog=el('dialog','analytics-dialog'),body=el('div','aPanel');
      dialog.append(line(el('h2','',name),button('Закрыть ×',()=>dialog.close())),body);
      document.body.append(dialog);dialog.addEventListener('close',()=>dialog.remove(),{once:true});dialog.showModal();
      body.append(hint('Загрузка…'));
      try{
        const filters=query()+'&recipient='+encodeURIComponent(name);
        const d=await api('warehouse-analytics?'+filters+'&include_items=false');
        if(!dialog.open)return;
        body.replaceChildren(hint('Выдач '+fmt(d.summary.issues)+' · Позиций '+fmt(d.unique_items)+' · Получено '+quantities(d.units)),
          table(['Категория','Количество'],d.categories.map(r=>[r.category,quantities([r])])),
          button('История выдач',()=>{
            dialog.close();recipient.value=name;view='history';historyPage=1;
            cache={key:filters,data:d,time:Date.now()};
            return load();
          }));
        itemBrowser(body,filters);
      }catch(e){body.replaceChildren(hint(e.message));}
    }
    period.onchange=recipient.onchange=from.onchange=to.onchange=()=>{historyPage=1;return load();};
    metric.onchange=load;
    await load();
  }
  async function start(){
    if(tab==='analytics'){await analytics();return;}
    if(tab==='users')setupUsers();
    const data=await api('overview');
    labels=data.labels;
    $('#summary').textContent='Пользователи '+data.users.length+' · Сессии '+data.sessions.length+' · '+data.version;
    if(tab==='users')users(data);
    if(tab==='sessions')sessions(data);
    if(tab==='settings')settings(data.settings);
    if(tab==='roles'){
      const grid=el('div','aGrid');
      panel('Шаблоны прав',hint('Выберите шаблон в профиле или при создании. Кладовщику ТЭЧ выдайте отдельные права на Склад ТЭЧ.'),grid,link('К пользователям','?tab=users'));
      for(const [title,keys] of Object.entries(roles)){
        const box=el('div','aRecord');
        box.append(el('b','',title),hint(keys.map(k=>labels[k]).join(' · ')||'Полный доступ к управлению сайтом'));
        grid.append(box);
      }
    }
    const d=await api('status');
    const alerts=$('#alerts');
    if(tab==='users'){
      alerts.classList.remove('checking');
      alerts.removeAttribute('aria-label');
      if(!d.warnings.length){
        alerts.classList.add('healthy');
        alerts.textContent='Предупреждений нет';
      }
    }
    if(d.warnings.length){
      alerts.hidden=false;
      for(const w of d.warnings)alerts.append(el('div','',w));
    }
    if(tab==='backups')backups(d,data.settings);
    if(tab==='server')server(d,data.version);
    if(tab==='updates') panel('Версия · '+data.version,hint('История установленных изменений'),...d.changes.map(c=>el('div','aRecord',c)));
  }
  start().then(()=>{
    if (tab!=='users' && [...params.keys()].every(k=>k==='tab')) workUI.rememberScroll('/admin/'+tab);
  }).catch(e=>{
    clearPendingProfiles();
    const n=$('#alerts');
    n.classList.remove('checking','healthy');
    n.removeAttribute('aria-label');
    n.hidden=false;
    n.textContent=e.message;
  });
})();
