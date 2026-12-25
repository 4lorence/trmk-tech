// Только параметры отображения. Черновики, поля редактирования и выделенные строки не сохраняем.
window.workUI = (() => {
  const id = key => document.getElementById(key);
  const scope = () => 'trmk.view.' + id('drawer')?.dataset.account + '.';
  function read(path = location.pathname) {
    try { return JSON.parse(sessionStorage.getItem(scope()+path)) || {}; } catch { return {}; }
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
      if (typeof value !== 'string') continue;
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
  function remember(snapshot,box) {
    window.addEventListener('pagehide',()=>{
      if (!id('drawer') || leaving) return;
      const data=snapshot();
      if (data) write({...data,pos:position(box)});
    });
  }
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
      remember(()=>({query:query()}),box);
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
  return {read,values,apply,position,restore,remember,ask};
})();
