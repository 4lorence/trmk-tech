PANEL = """
<style>
#countBox{margin:auto;padding:20px;width:min(960px,96vw);max-height:94dvh;border:1px solid var(--border-color);border-radius:16px;background:var(--surface-0);color:var(--text-primary)}
#countBox::backdrop{background:#0b1220ad}
#countBox .bar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:10px 0}
#countBox [hidden]{display:none!important}
#countBox .grow{flex:1;min-width:145px}
#countBox .small{font-size:13px;color:var(--text-secondary)}
#countRows{max-height:40dvh;overflow:auto}
#countRows .bar{padding:9px 4px;border-bottom:1px solid var(--border-color);overflow-wrap:anywhere}
#countForm{padding:12px;background:var(--surface-1);border-radius:12px}
#countForm label{font-size:12px}
#countForm input,#countForm select{display:block;width:100%;margin-top:5px}
#countError{color:var(--danger)}
</style>
<dialog id="countBox" aria-labelledby="countTitle">
<div class="bar"><h2 class="grow" id="countTitle">Инвентаризация</h2>
<button class="btn btn-ghost" onclick="document.getElementById('countBox').close()">Закрыть черновик</button></div>
<div class="active-count" role="status" id="countActivity" hidden></div>
<p class="small" id="countHelp">Фильтры меняют только список. Завершение применит черновик ко всем разделам.</p>
<p id="countLoading" role="status" hidden>Загружаем остатки…</p>
<div id="countContent" hidden>
<div class="bar"><input id="countQuery" class="input grow" placeholder="Поиск по названию">
<select id="countSection" class="select" aria-label="Раздел инвентаризации"><option value="all">Все разделы</option>COUNT_OPTIONS</select>
<button id="countRefresh" class="btn btn-ghost">Обновить остатки</button>
<button id="countAdd" class="btn btn-primary">+ Добавить</button></div>
<form id="countForm" class="bar" hidden>
<label class="grow">Наименование<input class="input" name="name" required></label>
<label>Раздел<select class="select" name="category">COUNT_OPTIONS</select></label>
<label style="width:76px">Ед. изм.<input class="input" name="unit" value="шт." required></label>
<label style="width:110px">По факту<input class="input" name="balance" type="number" step="0.01" min="0" required></label>
<button class="btn btn-primary">Сохранить</button>
<button type="button" class="btn btn-ghost" id="countDiscard">Отмена</button>
</form>
<p id="countError" role="alert"></p>
<div class="bar">
<label class="small">На странице <select class="select" id="countSize"><option>20</option><option>50</option><option value="all">Все</option></select></label>
<button id="countPrev" class="btn btn-ghost">← Назад</button>
<span id="countRange" role="status" class="small"></span>
<button id="countNext" class="btn btn-ghost">Далее →</button>
<label class="small"><input type="checkbox" id="countReview"> Перепроверить</label>
</div>
<div id="countRows"></div>
<p class="small" id="countSummary"></p>
<div class="bar">
<button class="btn btn-ghost" style="color:var(--danger)" id="countCancel">Отменить инвентаризацию</button>
<span class="grow"></span><button class="btn btn-primary" id="countFinish">Завершить инвентаризацию</button>
</div>
</div></dialog>
<script>
(()=>{
const el = id=>document.getElementById('count'+id);
const box=el('Box'), form=el('Form'), rows=el('Rows'), query=el('Query');
const order=new Intl.Collator('ru',{numeric:true,sensitivity:'base'});
let draft={}, busy=false, page=1, sorted=[];
const section=el('Section'), size=el('Size'), reviewOnly=el('Review');
const fold=s=>s.toLowerCase().replaceAll('ё','е');
try { size.value=localStorage.getItem('STORE_SIZE-count')||'20'; } catch {}
if(!size.value) size.value='20';
async function send(op, data={}) {
  if(busy) return;
  busy=true;
  el('Error').textContent='';
  try {
    const res=await fetch('STORE_PATH/inventory',{
      method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({op,id:draft.id,version:draft.version,...data})
    });
    const result=await res.json();
    if(!res.ok) throw Error(result.detail||'Не удалось сохранить изменения');
    if(op==='remove'||op==='cancel') return location.reload();
    if(op==='finish') return location.assign('STORE_PATH?tab=moves');
    const focusKey=op==='save'?(data.key||Object.keys(result.items).find(k=>!draft.items[k])):null;
    draft=result;
    if(op==='start'){
      box.dataset.countId=String(result.id);
      window.setCountStatus(result.active_count);
    }
    sorted=Object.keys(draft.items).sort((a,b)=>order.compare(draft.items[a].name,draft.items[b].name));
    form.hidden=true;
    if(op==='start'||op==='refresh'){
      page=1;query.value='';reviewOnly.checked=false;
      section.value=op==='refresh'?'all':new URLSearchParams(location.search).get('category')||'all';
      if(!section.value)section.value='all';
    }
    if(focusKey){
      const r=draft.items[focusKey];
      if(section.value!=='all' && section.value!==r.category)section.value=r.category;
      if(!fold(r.name).includes(fold(query.value.trim())))query.value='';
    }
    if(!draft.review.length)reviewOnly.checked=false;
    el('Content').hidden=false;
    draw(focusKey);
  } catch(e) {
    if(op==='start'){box.close();window.syncCountStatus();alert(e.message);}
    else if(box.open) el('Error').textContent=e.message;
    else alert(e.message);
  } finally {busy=false;el('Loading').hidden=true;}
}
window.openCount=()=>{
  if(busy)return;
  el('Content').hidden=true;el('Loading').hidden=false;
  el('Title').textContent='Инвентаризация';
  el('Activity').hidden=true;
  delete box.dataset.countId;
  box.showModal();send('start',{resume:window.activeCountId});
};
window.removeStock=(b,ref,balance,moves)=>{
  const d=b.dataset;
  if(confirm('Удалить «'+d.name+'» из раздела «'+d.cat+'»? Остаток '+balance+' '+d.unit+'. История сохранится.'))
    send('remove',{ref,balance,moves,confirm:true});
};
function edit(k=''){
  if(!form.hidden || busy) return;
  form.reset();
  if(section.value!=='all')form.elements.namedItem('category').value=section.value;
  form.dataset.key=k;
  if(k) for(const [field,v] of Object.entries(draft.items[k])) form.elements.namedItem(field).value=v;
  form.hidden=false;
  form.elements.namedItem(k?'balance':'name').focus();
  draw();
}
function draw(focusKey=null){
  const {base,items,review,readonly}=draft;
  const keys=sorted;
  const added=keys.filter(k=>!base[k]).length;
  const removed=Object.keys(base).filter(k=>!items[k]).length;
  const changed=keys.filter(k=>base[k]&&Object.keys(items[k]).some(f=>items[k][f]!==base[k][f])).length;
  el('Summary').textContent='Всего '+keys.length+' · Добавлено '+added+' · Изменено '+changed+' · Удалено '+removed+' · Перепроверить '+review.length;
  el('Title').textContent='Инвентаризация №'+draft.id+(readonly?' · просмотр':'');
  for(const id of ['Finish','Add','Refresh']){
    el(id).hidden=!!readonly;
    el(id).disabled=!form.hidden;
  }
  rows.replaceChildren();
  const needle=fold(query.value.trim()),pending=new Set(review);
  const filtered=keys.filter(k=>(section.value==='all'||items[k].category===section.value)
    &&(!reviewOnly.checked||pending.has(k))&&fold(items[k].name).includes(needle));
  const n=filtered.length, limit=Number(size.value)||n||1, pages=Math.max(1,Math.ceil(n/limit));
  if(focusKey&&filtered.includes(focusKey))page=1+Math.floor(filtered.indexOf(focusKey)/limit);
  page=Math.min(pages,Math.max(1,page));
  const start=(page-1)*limit;
  el('Range').textContent=page+' / '+pages+' · Найдено '+n;
  el('Prev').disabled=page===1;el('Next').disabled=page===pages;
  reviewOnly.disabled=!review.length;
  for(const k of filtered.slice(start,start+limit)){
    const r=items[k], old=base[k];
    const div=document.createElement('div');
    div.className='bar';
    const title=document.createElement('div');
    title.className='grow';
    title.textContent=r.name;
    const sub=document.createElement('div');
    sub.className='small';
    sub.textContent=r.category+(pending.has(k)?' · Перепроверить и сохранить':!old?' · Новая':'');
    if(pending.has(k)) sub.style.color='var(--danger)';
    title.append(sub);
    const qty=document.createElement('strong');
    qty.textContent=(old&&old.balance!==r.balance?old.balance+' → ':'')+r.balance+' '+r.unit;
    div.append(title,qty);
    function button(text,action){
      const b=document.createElement('button');
      b.className='btn btn-ghost'; b.textContent=text; b.onclick=action; b.disabled=!form.hidden;
      div.append(b);
    }
    if(!readonly){
      button('Изменить',()=>edit(k));
      if(ALLOW_DELETE) button('✕',()=>{
        if(confirm('Удалить «'+r.name+'» ('+r.category+', '+r.balance+' '+r.unit+') из черновика?'))
          send('delete',{key:k,confirm:true});
      });
    }
    rows.append(div);
    if(k===focusKey){
      div.style.borderLeft='3px solid var(--success)';
      rows.scrollTop=div.offsetTop-rows.offsetTop;
    }
  }
  if(!rows.childElementCount) rows.textContent='Нет позиций';
}
form.onsubmit=e=>{
  e.preventDefault();
  const data=Object.fromEntries(new FormData(form));
  send('save',{...data,balance:Number(data.balance),key:form.dataset.key});
};
function resetPage(){page=1;rows.scrollTop=0;draw();}
query.oninput=section.onchange=reviewOnly.onchange=resetPage;
size.onchange=()=>{try{localStorage.setItem('STORE_SIZE-count',size.value);}catch{} resetPage();};
el('Prev').onclick=()=>{page--;rows.scrollTop=0;draw();};
el('Next').onclick=()=>{page++;rows.scrollTop=0;draw();};
el('Add').onclick=()=>edit();
el('Discard').onclick=()=>{form.hidden=true;el('Error').textContent='';draw();};
el('Finish').onclick=()=>{
  if(confirm(el('Summary').textContent+'. Применить изменения по всем разделам и страницам?')) send('finish');
};
el('Cancel').onclick=()=>{if(confirm('Отменить весь черновик? Остатки не изменятся.')) send('cancel');};
el('Refresh').onclick=()=>{
  if(confirm('Изменившиеся на складе строки будут заменены текущими остатками. Их нужно пересчитать. Остальные правки сохранятся.')) send('refresh');
};
})();
</script>
"""


def status_banner(active, path="/uchet/tech-warehouse"):
    import json
    initial = json.dumps(active, ensure_ascii=False).replace("<", "\\u003c")
    return """
<style>
.active-count{display:flex;align-items:center;gap:10px;background:var(--surface-1);
 border:1px solid #d9902977;border-left:4px solid #dd941d;border-radius:10px;
 padding:12px 14px;font-weight:600;overflow-wrap:anywhere;color:var(--text-primary)}
.active-count[hidden]{display:none}
.active-count::before{content:'';flex:none;width:9px;height:9px;border-radius:50%;
 background:#e9a326;box-shadow:0 0 0 4px #e9a32622}
#countActivity{margin-bottom:10px}
</style>
<div id="activeCountBanner" class="active-count" role="status" hidden></div>
<script>
(()=>{
 const banner=document.getElementById('activeCountBanner');
 const btn=document.getElementById('openInventory');
 const box=document.getElementById('countBox');
 const inside=document.getElementById('countActivity');
 let revision=0;
 window.setCountStatus=active=>{
   revision++;
   window.activeCountId=active?.id??null;
   const title=active?'Идёт инвентаризация №'+active.id+' · Инициатор — '+active.author:'';
   banner.hidden=!active;
   if(banner.textContent!==title)banner.textContent=title;
   if(btn){
     btn.disabled=!!active&&!active.can_open;
     btn.textContent=!active?'Инвентаризация':active.own?'Продолжить инвентаризацию':
       active.can_open?'Открыть инвентаризацию':'Идёт инвентаризация';
   }
   if(box?.open && box.dataset.countId){
     if(String(active?.id)!==box.dataset.countId){
       box.close();
       alert('Инвентаризация закрыта в другом окне. Обновите страницу для просмотра остатков.');
     }else{
       inside.hidden=false;
       if(inside.textContent!==title)inside.textContent=title;
     }
   }
 };
 window.syncCountStatus=async()=>{
   if(document.hidden)return;
   const token=++revision;
   try{
     const response=await fetch('""" + path + """/inventory/status',{cache:'no-store'});
     if(!response.ok)throw Error();
     const current=await response.json();
     if(token===revision)window.setCountStatus(current);
   }catch{
     if(token!==revision)return;
     banner.hidden=false;
     banner.textContent='Не удалось обновить статус инвентаризации';
     if(box?.open)inside.textContent=banner.textContent;
   }
 };
 window.setCountStatus(""" + initial + """);
 setInterval(window.syncCountStatus,15000);
 document.addEventListener('visibilitychange',window.syncCountStatus);
 window.addEventListener('focus',window.syncCountStatus);
 window.addEventListener('pageshow',e=>{if(e.persisted)window.syncCountStatus();});
})();
</script>"""
