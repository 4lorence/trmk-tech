// Reading the session clock never extends it. Only a trusted interaction sends a heartbeat.
(() => {
  let timer, deadline=0, lastSignal=0, throttle=15000, uid, busy=false, suspended;
  function lock() {
    if(suspended)return;
    const dialog=document.createElement('dialog');
    dialog.id='sessionLock';
    dialog.oncancel=e=>e.preventDefault();
    dialog.onkeydown=e=>e.stopPropagation();
    dialog.innerHTML='<h2>Сеанс завершён</h2><p>Войдите в свою учётную запись в новой вкладке и вернитесь сюда, чтобы продолжить работу.</p><a href="/login" target="_blank" rel="noopener">Войти</a><button type="button">Проверить вход</button><small role="status"></small>';
    const style=document.createElement('style');
    style.textContent='#sessionLock{margin:auto;box-sizing:border-box;width:min(380px,94vw);padding:24px;border:0;border-radius:16px;background:#fff;color:#152541;font:16px/1.5 system-ui}#sessionLock::backdrop{background:#edf1f7}#sessionLock p{margin:12px 0 20px}#sessionLock a,#sessionLock button{display:block;width:100%;height:auto;margin:8px 0;padding:12px;text-align:center;border-radius:10px;font:600 16px system-ui;cursor:pointer;box-sizing:border-box;border:0}#sessionLock a{background:#305acb;color:white}#sessionLock button{background:#edf1f7;color:#152541}';
    if(!document.getElementById('sessionLockStyle')){style.id='sessionLockStyle';document.head.append(style);}
    dialog.querySelector('button').onclick=()=>sync(false);
    document.body.append(dialog);
    suspended=dialog;
    dialog.showModal();
  }
  async function sync(touch) {
    if(busy)return;
    busy=true;
    clearTimeout(timer);
    const ctrl=new AbortController();
    const timeout=setTimeout(()=>ctrl.abort(),8000);
    try {
      const r=await fetch('/api/session/activity',{
        method:touch?'POST':'GET',cache:'no-store',signal:ctrl.signal,keepalive:touch,
        ...(touch?{headers:{'Content-Type':'application/json'},body:'{}'}:{})
      });
      if(r.status===401){
        if(suspended)suspended.querySelector('small').textContent='Вход пока не выполнен.';
        lock();return;
      }
      if(!r.ok)throw Error();
      const session=await r.json();
      if(!Number.isFinite(session.remaining))throw Error();
      if(uid!==undefined&&uid!==session.uid){lock();location.replace('/');return;}
      if(suspended){
        if(uid===undefined){location.reload();return;}
        suspended.close();suspended.remove();suspended=null;
      }
      uid=session.uid;
      throttle=session.idle?Math.min(15000,session.idle*100):60000;
      deadline=Date.now()+session.remaining*1000;
      timer=setTimeout(()=>sync(false),Math.min(60000,session.remaining*1000+100));
    } catch {
      if(deadline&&Date.now()>=deadline)lock();
      timer=setTimeout(()=>sync(false),5000);
    } finally {clearTimeout(timeout);busy=false;}
  }
  function interact(event){
    if(!event.isTrusted||document.hidden||suspended||busy||Date.now()-lastSignal<throttle)return;
    lastSignal=Date.now();
    sync(true);
  }
  for(const name of ['pointerdown','keydown','input','wheel','touchstart'])
    document.addEventListener(name,interact,{capture:true,passive:true});
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)sync(false);});
  window.addEventListener('focus',()=>{if(suspended)sync(false);});
  window.addEventListener('trmk-session-config',()=>sync(false));
  sync(false);
})();
