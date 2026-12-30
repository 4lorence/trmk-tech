import { $, el, button, fmt, date, fold, api, pack, sortModels, bindReceipt } from './print-receipt.js?v=62';

const tabs = [...document.querySelectorAll('.stock-tabs [data-view]')];
const writable = !document.querySelector('.stock-tabs [data-view="queue"]').hidden;
const list = $('printList'), dialog = $('receipt');
const base = location.pathname+'?category=3d';
let models=[], pending=[], journal=[], more=false, view='stock', page=1, seq=0;
let ready=false;
const receipt = bindReceipt({
  status,
  opened:job=>history.replaceState(null,'',base+'&job='+job.job_id),
  closed:()=>{
    history.replaceState(null,'',base);
    load(true);
  },
  reload:()=>location.reload()
});
function openJob(id) {
  if(writable)receipt.open(id,models);
}

function status(text='',error=false) {
  $('printStatus').textContent = text;
  $('printStatus').dataset.error = String(error);
  if(error) $('printStatus').append(' ',button('Обновить',()=>load()));
}
$('printSection').onchange = () => $('printSection').requestSubmit();

function stockRow(m) {
  const captions=['Изготовлено','Выдано','Остаток'];
  const row=el('div',null,'print-row'+(m?'':' head'));
  const name=el(m?'a':'span',m?m.title:'Наименование','print-name');
  if(m){
    name.href='/models#model-'+m.id;
    const desc=[m.category,m.material,!m.has_file?'Без модели':''].filter(Boolean).join(' · ');
    if(desc)name.append(el('small',desc));
  }
  row.append(name);
  const unit=m?.as_set && m.set_size===1 ? ' компл.' : ' шт.';
  const numbers=m?[m.made,m.issued,m.made-m.issued]:[];
  for (const [i,caption] of captions.entries()) {
    const value=el('div',m?fmt(numbers[i])+unit:caption,'amount');
    if (m && i===2)value.classList.add(numbers[i]>0?'balance':'zero');
    value.dataset.caption=caption;
    row.append(value);
  }
  row.append(el('div',m?pack(m):'Выдача','pack'));
  return row;
}

function activity(r) {
  const queued=view==='queue';
  const row=el('article',null,queued?'print-job':'print-history');
  const printer=el('strong',r.printer||'Из каталога');
  printer.append(el('time',date(queued?r.ended_at:r.created)));
  const detail=el('div');
  detail.append(el('strong',queued?r.task_name||r.filename||'Задание печати':
    r.reason?'Без прихода · '+r.reason:r.title+' · +'+fmt(r.qty)+' '+r.unit));
  const sub=[r.job_id?'№'+r.job_id:'',queued&&r.filename!==r.task_name?r.filename:r.operator];
  detail.append(el('small',sub.filter(Boolean).join(' · ')));
  row.append(printer,detail);
  if(r.job_id)row.append(button(queued?'Принять':'Подробности',()=>openJob(r.job_id)));
  return row;
}
function draw(){
  for(const tab of tabs) {
    const on=tab.dataset.view===view;
    tab.classList.toggle('active',on);
    tab.setAttribute('aria-pressed',String(on));
  }
  $('waiting').textContent=String(pending.length);
  $('waiting').dataset.active=String(pending.length>0);
  $('printQuery').hidden=view!=='stock';
  const query=fold($('printQuery').value);
  const stock=view==='stock', historyView=view==='history';
  const rows=stock?models.filter(m=>fold([m.title,m.category,m.material].join(' ')).includes(query)):
    historyView?journal:pending;
  const size=50;
  if(!historyView)page=Math.max(1,Math.min(page,Math.ceil(rows.length/size)));
  const slice=historyView?rows:rows.slice((page-1)*size,page*size);
  const fragment=document.createDocumentFragment();
  if(stock && rows.length)fragment.append(stockRow());
  for(const item of slice) fragment.append(stock?stockRow(item):activity(item));
  if(!slice.length)fragment.append(el('div',stock?query?'По вашему запросу нет изделий.':'В каталоге пока нет активных моделей.':
    historyView?'Здесь появятся новые партии из каталога и с фермы.':'Все партии обработаны. Новые появятся после завершения печати.','empty'));
  list.replaceChildren(fragment);
  list.setAttribute('aria-busy','false');
  $('previous').hidden=page===1;
  $('next').hidden=historyView?!more:page*size>=rows.length;
  $('printTotal').textContent=historyView?'Журнал новых партий · стр. '+page:
    (stock?'Изделий':'Ожидают приёмки')+' · '+fmt(rows.length)+(rows.length>size?' · стр. '+page:'');
}
async function load(silent=false) {
  const id=++seq;
  try{
    const [data,log] = await Promise.all([api(),view==='history'?api('/history?page='+page):null]);
    if(id!==seq)return false;
    models=sortModels(data.models);
    pending=data.pending;
    if(log){journal=log.items;more=log.more;}
    if(!silent || $('printStatus').dataset.error==='true') status();
    ready=true;
    draw();
    if(target){
      const id=target;
      target=null;
      openJob(id);
    }
    return true;
  }catch(e){
    if(id!==seq)return false;
    list.setAttribute('aria-busy','false');
    if(e.status===401||e.status===403) {
      list.replaceChildren();
      models=[];pending=[];journal=[];ready=false;
      if(dialog.open)dialog.close();
    }
    status(e.message,true);
    return false;
  }
}
function switchView(name,n=1) {
  view=name;page=n;load();
}
tabs.forEach(b=>b.onclick=()=>switchView(b.dataset.view));
$('previous').onclick=()=>switchView(view,page-1);
$('next').onclick=()=>switchView(view,page+1);
$('printQuery').oninput=()=>{page=1;if(ready)draw();};

function refresh(){
  if(!document.hidden&&!dialog.open)load(true);
}
window.addEventListener('focus',refresh);
window.addEventListener('pageshow',e=>{if(e.persisted)refresh();});
document.addEventListener('visibilitychange',refresh);
setInterval(refresh,20000);
let target=new URL(location.href).searchParams.get('job');
if(writable && /^[1-9]\d{0,17}$/.test(target||''))view='queue';
else target=null;
load();
