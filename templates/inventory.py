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
<p class="small" id="countHelp">Сохранённые строки останутся в черновике. Склад и киоск обновятся после завершения.</p>
<div class="bar"><input id="countQuery" class="input grow" placeholder="Поиск по всем разделам">
<button id="countRefresh" class="btn btn-ghost">Обновить остатки</button>
<button id="countAdd" class="btn btn-primary">+ Добавить</button></div>
<form id="countForm" class="bar" hidden>
<label class="grow">Наименование<input class="input" name="name" required></label>
<label>Раздел<select class="select" name="category"><option>основной</option><option>31.40</option></select></label>
<label style="width:76px">Ед. изм.<input class="input" name="unit" value="шт." required></label>
<label style="width:110px">По факту<input class="input" name="balance" type="number" step="0.01" min="0" required></label>
<button class="btn btn-primary">Сохранить</button>
<button type="button" class="btn btn-ghost" id="countDiscard">Отмена</button>
</form>
<p id="countError" role="alert"></p>
<div id="countRows"></div>
<p class="small" id="countSummary"></p>
<div class="bar">
<button class="btn btn-ghost" style="color:var(--danger)" id="countCancel">Отменить инвентаризацию</button>
<span class="grow"></span><button class="btn btn-primary" id="countFinish">Завершить инвентаризацию</button>
</div>
</dialog>
<script>
(()=>{
const el = id=>document.getElementById('count'+id);
const box=el('Box'), form=el('Form'), rows=el('Rows'), query=el('Query');
const order=new Intl.Collator('ru',{numeric:true,sensitivity:'base'});
let draft={}, busy=false;
async function send(op, data={}) {
  if(busy) return;
  busy=true;
  el('Error').textContent='';
  try {
    const res=await fetch('/uchet/tech-warehouse/inventory',{
      method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({op,id:draft.id,version:draft.version,...data})
    });
    const result=await res.json();
    if(!res.ok) throw Error(result.detail||'Не удалось сохранить изменения');
    if(op==='remove'||op==='cancel') return location.reload();
    if(op==='finish') return location.assign('/uchet/tech-warehouse?tab=moves');
    draft=result;
    form.hidden=true;
    if(op!=='delete') query.value='';
    draw();
    if(!box.open) box.showModal();
  } catch(e) {
    if(box.open) el('Error').textContent=e.message;
    else alert(e.message);
  } finally {busy=false;}
}
window.openCount=()=>send('start');
window.removeStock=(b,ref,balance,moves)=>{
  const d=b.dataset;
  if(confirm('Удалить «'+d.name+'» из раздела «'+d.cat+'»? Остаток '+balance+' '+d.unit+'. История сохранится.'))
    send('remove',{ref,balance,moves,confirm:true});
};
function edit(k=''){
  if(!form.hidden || busy) return;
  form.reset();
  form.dataset.key=k;
  if(k) for(const [field,v] of Object.entries(draft.items[k])) form.elements.namedItem(field).value=v;
  form.hidden=false;
  form.elements.namedItem(k?'balance':'name').focus();
  draw();
}
function draw(){
  const {base,items,review,readonly}=draft;
  const keys=Object.keys(items);
  const added=keys.filter(k=>!base[k]).length;
  const removed=Object.keys(base).filter(k=>!items[k]).length;
  const changed=keys.filter(k=>base[k]&&Object.keys(items[k]).some(f=>items[k][f]!==base[k][f])).length;
  el('Summary').textContent='Всего '+keys.length+' · Добавлено '+added+' · Изменено '+changed+' · Удалено '+removed+' · Перепроверить '+review.length;
  el('Title').textContent='Инвентаризация №'+draft.id+(readonly?' · чужой черновик':'');
  for(const id of ['Finish','Add','Refresh']){
    el(id).hidden=!!readonly;
    el(id).disabled=!form.hidden;
  }
  rows.replaceChildren();
  keys.sort((a,b)=>order.compare(items[a].name,items[b].name));
  for(const k of keys){
    const r=items[k], old=base[k];
    if(!(r.name+' '+r.category).toLowerCase().includes(query.value.toLowerCase().trim())) continue;
    const div=document.createElement('div');
    div.className='bar';
    const title=document.createElement('div');
    title.className='grow';
    title.textContent=r.name;
    const sub=document.createElement('div');
    sub.className='small';
    sub.textContent=r.category+(review.includes(k)?' · Перепроверить и сохранить':!old?' · Новая':'');
    if(review.includes(k)) sub.style.color='var(--danger)';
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
  }
  if(!rows.childElementCount) rows.textContent='Нет позиций';
}
form.onsubmit=e=>{
  e.preventDefault();
  const data=Object.fromEntries(new FormData(form));
  send('save',{...data,balance:Number(data.balance),key:form.dataset.key});
};
query.oninput=draw;
el('Add').onclick=()=>edit();
el('Discard').onclick=()=>{form.hidden=true;el('Error').textContent='';draw();};
el('Finish').onclick=()=>{
  if(confirm(el('Summary').textContent+'. Применить изменения к складу и киоску?')) send('finish');
};
el('Cancel').onclick=()=>{if(confirm('Отменить весь черновик? Остатки не изменятся.')) send('cancel');};
el('Refresh').onclick=()=>{
  if(confirm('Изменившиеся на складе строки будут заменены текущими остатками. Их нужно пересчитать. Остальные правки сохранятся.')) send('refresh');
};
})();
</script>
"""
