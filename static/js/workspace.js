// Только параметры отображения. Черновики, поля редактирования и выделенные строки не сохраняем.
window.workUI = (() => {
  const id = key => document.getElementById(key);
  const scope = () => 'trmk.view.' + id('drawer')?.dataset.account + '.';
  const viewKey = path => scope()+path;
  const readStore = (store, key) => {
    try { const data=JSON.parse(window[store].getItem(key)); return data && typeof data==='object' && !Array.isArray(data)?data:{}; }
    catch { return {}; }
  };
  function read(path = location.pathname) {
    return {...readStore('localStorage',viewKey(path)),...readStore('sessionStorage',viewKey(path))};
  }
  function write(value) {
    try { sessionStorage.setItem(scope()+location.pathname, JSON.stringify(value)); } catch {}
  }
  function values(names) {
    return Object.fromEntries(names.map(name=>[name,id(name).value]));
  }
  function apply(names, data) {
    for (const name of names) {
      const field=id(name), value=data[name];
      if (!field || typeof value !== 'string') continue;
      if (!field.options || Array.from(field.options).some(o=>o.value===value)) field.value=value;
    }
  }
  function position(box) {
    return {y:scrollY,top:box?.scrollTop,left:box?.scrollLeft};
  }
  function restore(pos,box) {
    if (!Number.isFinite(pos?.y)) return;
    requestAnimationFrame(()=>{
      if (box) box.scrollTo(pos.left||0,pos.top||0);
      window.scrollTo(0,pos.y);
    });
  }
  // Страницы без собственных фильтров запоминают только прокрутку в этой вкладке.
  // Вызывать после появления содержимого. Глубокие ссылки имеют приоритет.
  function rememberScroll(section=location.pathname) {
    if (!matchMedia('(max-width:760px)').matches || location.hash) return;
    const key = viewKey('scroll.' + section);
    if (!window.scrollY) restore(readStore('sessionStorage',key));
    const save = () => {
      if (leaving || !matchMedia('(max-width:760px)').matches) return;
      try { sessionStorage.setItem(key,JSON.stringify({y:window.scrollY})); } catch {}
    };
    window.addEventListener('pagehide',save);
    document.addEventListener('visibilitychange',()=>{if(document.hidden)save();});
  }
  // Long-lived preferences must be explicit, non-sensitive display choices.
  // Search text, names, page number, scroll and selection remain session-only.
  function remember(snapshot,box,durable=null) {
    const save=()=>{
      if (!id('drawer') || leaving) return;
      const data=snapshot();
      if (!data) return;
      write({...data,pos:position(box)});
      if(durable)try{localStorage.setItem(viewKey(location.pathname),JSON.stringify(durable(data)));}catch{}
    };
    let timer;
    function later(){ clearTimeout(timer); timer=setTimeout(save,180); }
    document.addEventListener('input',later);
    document.addEventListener('change',later);
    document.addEventListener('click',later);
    document.addEventListener('visibilitychange',()=>{if(document.hidden)save();});
    window.addEventListener('pagehide',save);
    return save;
  }
  function filters(names,reset,active, counter=null) {
    for(const name of names){
      const field=id(name);
      if(field)field.toggleAttribute('data-filter-active',!!String(field.value).trim());
    }
    if(reset){reset.hidden=!active;reset.title='Сбросить фильтры';reset.setAttribute('aria-label','Сбросить фильтры');}
    if(counter){counter.setAttribute('role','status');counter.setAttribute('aria-live','polite');}
  }

  // Explicit editor registration; no values are written to storage.
  const tracked=new Map(), pending=new Set(), native=new Set();
  function signature(root){
    return JSON.stringify([...root.querySelectorAll('input:not([type=hidden],[type=button],[type=submit]),select,textarea')].map(f=>
      f.type==='file'?[...f.files].map(x=>[x.name,x.size,x.lastModified]):
      ['checkbox','radio'].includes(f.type)?f.checked:f.value));
  }
  function track(root){if(root)tracked.set(root,signature(root));}
  function clean(root){tracked.delete(root);}
  function dirty(root){return tracked.has(root)&&tracked.get(root)!==signature(root);}
  function locked(root){return pending.has(root)||native.has(root);}
  async function discard(root){
    if(!root||locked(root))return !root;
    if(dirty(root)&&!await ask('Есть несохранённые изменения. Закрыть без сохранения?','Закрыть без сохранения',true))return false;
    clean(root);return true;
  }
  function start(root,button=null,label='Сохранение…'){
    if(!root||locked(root))return null;
    pending.add(root);root.setAttribute('aria-busy','true');
    const wasInert=root.inert;root.inert=true;let released=false;
    const text=button?.textContent,disabled=button?.disabled;
    if(button){button.disabled=true;button.textContent=label;}
    return ()=>{
      if(released)return;released=true;root.inert=wasInert;pending.delete(root);root.removeAttribute('aria-busy');
      if(button){button.disabled=disabled;button.textContent=text;}
    };
  }
  function protectDialog(dialog,root=dialog){
    const close=async()=>{if(await discard(root))dialog.close();};
    dialog.addEventListener('cancel',e=>{e.preventDefault();close();});
    return close;
  }
  window.addEventListener('beforeunload',event=>{
    if([...pending].some(r=>r.isConnected)||[...tracked.keys()].some(r=>r.isConnected&&!native.has(r)&&dirty(r))){
      event.preventDefault();event.returnValue='';
    }
  });
  // Actual native POST submissions only. AJAX handlers preventDefault first.
  // Do not disable the submitter: its name/value may be part of the POST.
  document.addEventListener('focusin',e=>{const f=e.target.closest('form[data-ux-editor]');if(f&&!tracked.has(f))track(f);});
  document.addEventListener('submit',e=>{
    const f=e.target;
    if(f.method!=='post'||e.defaultPrevented||!id('drawer'))return;
    if(native.has(f)){e.preventDefault();return;}
    if(pending.size){
      e.preventDefault();window.toast?.('Дождитесь завершения текущего сохранения.','warning');return;
    }
    const others=[...tracked.keys()].filter(r=>r!==f&&r.isConnected&&dirty(r));
    if(others.length){
      e.preventDefault();
      const submitter=e.submitter;
      ask('В другой форме остались несохранённые изменения. Продолжить без них?','Продолжить',true).then(ok=>{
        if(!ok||!f.isConnected)return;
        others.forEach(clean);
        f.requestSubmit(submitter||undefined);
      });
      return;
    }
    native.add(f);f.setAttribute('aria-busy','true');
    f.dataset.uxSubmitting='true';
  });
  window.addEventListener('pageshow',()=>{
    for(const f of native){f.removeAttribute('aria-busy');delete f.dataset.uxSubmitting;}
    native.clear();
  });
  let leaving=false;
  document.addEventListener('DOMContentLoaded',()=>{
    if(!id('drawer'))return;
    document.addEventListener('click',e=>{
      if(!e.target.closest('a[href="/logout"]'))return;
      leaving=true;
      try{
        for(const key of Object.keys(sessionStorage))if(key.startsWith(scope()))sessionStorage.removeItem(key);
      }catch{}
    });
    if (location.pathname === '/' || location.pathname === '/uchet/warehouse/legacy') rememberScroll();
    // Склады используют серверную пагинацию. Сохраняем только параметры списка.
    const paths=['/uchet/warehouse','/uchet/tech-warehouse'];
    for(const a of document.querySelectorAll('#drawer a[href],.bottom-nav a[href]')){
      if(!paths.includes(a.pathname)||a.search||a.pathname===location.pathname)continue;
      const saved=read(a.pathname);
      if(saved.query)a.search=saved.query;
    }
    const box=document.querySelector('.wrap > .table-wrap');
    if(paths.includes(location.pathname)&&id('stockSearch')){
      const query=()=>{
        const params=new URLSearchParams(location.search);
        for(const k of [...params.keys()])if(!['tab','category','q','page','size','sort','level'].includes(k))params.delete(k);
        return params.toString();
      };
      const saved=read();
      if(!location.hash&&!new URLSearchParams(location.search).has('focus_ref')&&saved.query===query())restore(saved.pos,box);
      remember(()=>({query:query()}),box,data=>{
        const safe=new URLSearchParams(data.query);
        for(const k of [...safe.keys()])if(!['tab','category','size','sort','level'].includes(k))safe.delete(k);
        return {query:safe.toString()};
      });
    }
    document.addEventListener('click',e=>{
      const a=e.target.closest('a[href]');
      if(a&&a.origin===location.origin&&a.pathname!==location.pathname&&!a.target&&!a.download&&
         !e.ctrlKey&&!e.metaKey&&!e.shiftKey&&!e.altKey&&!e.defaultPrevented){
        document.body.classList.add('opening-page');
        setTimeout(()=>document.body.classList.remove('opening-page'),5000);
      }
    });
    window.addEventListener('pageshow',()=>document.body.classList.remove('opening-page'));
  });

  function ask(message, action='Подтвердить', danger=false) {
    if(document.querySelector('#workConfirm')) return Promise.resolve(false);
    const dialog=document.createElement('dialog');
    dialog.id='workConfirm';
    dialog.setAttribute('aria-labelledby','workTitle');
    dialog.setAttribute('aria-describedby','workQuestion');
    dialog.innerHTML='<form method="dialog"><h2 id="workTitle"></h2><p id="workQuestion"></p><footer><button class="btn btn-ghost" value="cancel" autofocus>Назад</button><button class="btn btn-primary" id="workAccept" value="accept"></button></footer></form>';
    dialog.querySelector('h2').textContent=danger?'Подтвердите действие':'Подтверждение';
    dialog.querySelector('p').textContent=message;
    dialog.querySelector('#workAccept').textContent=action;
    dialog.classList.toggle('danger',danger);
    dialog.onkeydown=e=>e.stopPropagation();
    document.body.append(dialog);
    return new Promise(resolve=>{
      dialog.onclose=()=>{dialog.remove();resolve(dialog.returnValue==='accept');};
      dialog.showModal();
    });
  }
  // Keep the draft in the editor until the user chooses a version.
  function compare(label, mine, current) {
    if(document.getElementById('workConfirm')) return Promise.resolve('cancel');
    const dialog=document.createElement('dialog');
    dialog.id='workConfirm';
    dialog.setAttribute('aria-labelledby','workTitle');
    dialog.innerHTML='<form method="dialog"><h2 id="workTitle"></h2><strong>Уже сохранено</strong><p></p><strong>Мой вариант</strong><p></p><footer><button class="btn btn-ghost" value="cancel" autofocus>Назад</button><button class="btn btn-ghost" value="current">Взять сохранённое</button><button class="btn btn-primary" value="mine">Оставить мой вариант</button></footer></form>';
    dialog.querySelector('h2').textContent=label+' уже изменено. Какой вариант оставить?';
    dialog.querySelectorAll('p').forEach((p,i)=>{
      p.style.cssText='max-height:24dvh;overflow:auto;white-space:pre-wrap';
      p.textContent=(i?mine:current)||'Пусто';
    });
    dialog.onkeydown=e=>e.stopPropagation();
    document.body.append(dialog);
    return new Promise(resolve=>{
      dialog.onclose=()=>{dialog.remove();resolve(dialog.returnValue||'cancel');};
      dialog.showModal();
    });
  }
  return {read,values,apply,position,restore,remember,rememberScroll,ask,compare,filters,track,clean,dirty,locked,discard,start,protectDialog};
})();
