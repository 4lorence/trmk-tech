// Крестик, жест и Escape вызывают тот же обработчик, что и «Отмена».
// Старые формы остаются на месте, включая уже заполненные при потоковой загрузке.
(() => {
  const phone=matchMedia('(max-width:760px), (max-width:1099px) and (max-height:500px)');
  function prepare(root) {
    const body=root.querySelector('.sheet-scroll')||root, head=root.querySelector('.sheet-heading');
    const cancel=root.querySelector('.modal-btns .btn-ghost');
    const extra=root.querySelector('.sheet-extra');
    const close=root.querySelector('.sheet-x');
    // У окна выбора раздела свой обработчик закрытия, изменения не вносит.
    if(cancel)close.onclick=()=>cancel.click();
    body.querySelectorAll('.modal-field').forEach((row,i)=>{
      const label=row.querySelector('label'), field=row.querySelector('input,textarea,select');
      if(!label||!field||label.htmlFor)return;
      if(!field.id)field.id=root.id+'-field-'+i;
      label.htmlFor=field.id;
    });
    let gesture=null,watch=null,opener=null;
    head.addEventListener('pointerdown',e=>{
      if(!phone.matches||!e.isPrimary||e.pointerType==='mouse'||e.target.closest('button'))return;
      gesture=e;head.setPointerCapture(e.pointerId);
    });
    // Убираем синтетическое касание после свайпа, чтобы первое нажатие в подтверждении сработало.
    head.addEventListener('touchmove',e=>{
      if(!gesture||!e.cancelable||e.touches.length!==1)return;
      const t=e.touches[0];
      if(t.clientY-gesture.clientY>Math.abs(t.clientX-gesture.clientX))e.preventDefault();
    },{passive:false});
    head.addEventListener('lostpointercapture',()=>{gesture=null;});
    head.addEventListener('pointerup',e=>{
      if(gesture?.pointerId!==e.pointerId)return;
      const dy=e.clientY-gesture.clientY, dx=e.clientX-gesture.clientX;
      gesture=null;
      if(dy>65 && dy>Math.abs(dx)*1.5)close.click();
    });
    const toggled=()=>{
      const open=root.matches('dialog')?root.open:root.classList.contains('show');
      if(!open){
        watch?.abort();watch=null;
        if(opener?.isConnected&&!document.querySelector('dialog[open],.modal-overlay.show'))opener.focus({preventScroll:true});
        opener=null;
        return;
      }
      if(watch)return;
      if(!root.contains(document.activeElement))opener=document.activeElement;
      body.scrollTop=0;
      if(extra)extra.open=!phone.matches||[...extra.querySelectorAll('input,textarea')].some(n=>n.value);
      const viewport=window.visualViewport;
      watch=new AbortController();
      const fit=()=>{
        root.style.setProperty('--sheet-height',(viewport?.height||innerHeight)+'px');
        root.style.setProperty('--sheet-top',(viewport?.offsetTop||0)+'px');
        const field=document.activeElement;
        if(phone.matches&&body.contains(field)){
          const rect=field.getBoundingClientRect(),area=body.getBoundingClientRect();
          if(rect.top<area.top||rect.bottom>area.bottom)field.scrollIntoView({block:'nearest'});
        }
      };
      for(const type of ['resize','scroll'])viewport?.addEventListener(type,fit,{passive:true,signal:watch.signal});
      fit();
      if(!root.contains(document.activeElement))root.querySelector('.sheet-x').focus({preventScroll:true});
    };
    new MutationObserver(toggled).observe(root,{attributes:true,attributeFilter:['class','open']});
    toggled();
    // Введённые дополнительные поля не скрываем после поворота экрана.
    if(extra)phone.addEventListener('change',()=>{if(!phone.matches)extra.open=true;});
  }
  document.querySelectorAll('.editor-sheet').forEach(prepare);
  document.addEventListener('keydown',e=>{
    if(document.querySelector('dialog[open]'))return;
    const root=document.querySelector('.editor-sheet.show');
    if(!root)return;
    if(e.key==='Escape'){
      e.preventDefault();e.stopPropagation();
      root.querySelector('.modal-btns .btn-ghost').click();
    }else if(e.key==='Tab'){
      const fields=[...root.querySelectorAll('button,input,textarea,select,summary,[href]')]
        .filter(n=>!n.disabled&&n.getClientRects().length);
      if(fields.length&&(!root.contains(e.target)||e.target===(e.shiftKey?fields[0]:fields.at(-1)))){
        e.preventDefault();(e.shiftKey?fields.at(-1):fields[0]).focus();
      }
    }
  },true);
})();
