const $ = id => document.getElementById(id);
const rights = new Set(document.body.dataset.rights.split(' '));
const form = $('modelForm'), editor = $('editor'), details = $('details');
const filters = {category:'Все категории', material:'Все материалы', format:'Все форматы'};
let items = [], archive = false, limit = 24, current, editing, loadId = 0, detailId = 0;
let fileFilter = 'all';
const size = n => n < 1048576 ? Math.ceil(n / 1024) + ' КБ' : (n / 1048576).toFixed(1) + ' МБ';
const date = value => new Date(value).toLocaleDateString('ru-RU');
const fold = value => value.toLowerCase().replaceAll('ё', 'е');
const art = (id, file) => file.preview ?
  `<img loading="lazy" alt="Предпросмотр модели" src="/api/models/${id}/${file.version}/preview">` :
  `<span class="placeholder"><svg viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="2">
  <path d="M24 3 5 14v20l19 11 19-11V14L24 3ZM5 14l19 11 19-11M24 25v20M14 9l19 11v9"/></svg>${esc(file.format||'Файл модели отсутствует')}</span>`;

async function request(path, data) {
  const response = await fetch('/api/models' + path, data ? {method:'POST', body:data} : {});
  const result = await response.json().catch(() => null);
  if (!response.ok || !result) {
    throw Error(typeof result?.detail === 'string' ? result.detail : 'Не удалось выполнить запрос. Проверьте соединение и данные.');
  }
  return result;
}

const unit = m => m.as_set && m.set_size===1 ? 'компл.' : 'шт.';
function counters(m) {
  const left=m.made-m.issued;
  const pack=m.set_size>1?`<span class="pack-info">По ${m.set_size} шт. · ${Math.floor(left/m.set_size)} компл.${left%m.set_size?' + '+(left%m.set_size)+' шт.':''}</span>`:'';
  return `<span class="print-counts" data-counts="${m.id}">
    <span>Изготовлено<b>${m.made} ${unit(m)}</b></span>
    <span>Выдано<b>${m.issued} ${unit(m)}</b></span>
    <span class="model-balance" data-empty="${left<=0}">Остаток<b>${left} ${unit(m)}</b></span>${pack}</span>`;
}
function applyCounts(m){
  for(const item of [current,...items.filter(x=>x.id===m.id)]){
    if(item?.id!==m.id || item.made>m.made || item.issued>m.issued)continue;
    Object.assign(item,m);
    document.querySelectorAll(`[data-counts="${m.id}"]`).forEach(el=>{
      el.outerHTML=counters(item);
    });
  }
}
// Источник черновика — конкретное задание, даже когда совпадают названия.
let draftSequence=0, lastDraftTarget='', lastDraftContent='';
async function syncDrafts(){
  if(!rights.has('receive')||archive||document.hidden)return;
  const token=++draftSequence, panel=$('productionDrafts');
  try{
    const response=await fetch('/api/print-stock/drafts',{cache:'no-store'});
    if(!response.ok)throw Error();
    const rows=await response.json();
    if(token!==draftSequence||archive)return;
    const target=location.hash.match(/^#draft-(\d+)$/)?.[1];
    const found=rows.some(r=>String(r.job_id)===target);
    if(found)rows.sort((a,b)=>Number(String(b.job_id)===target)-Number(String(a.job_id)===target));
    panel.hidden=!rows.length&&!target;
    panel.querySelector('summary').textContent='Черновики с фермы · '+rows.length;
    const html=rows.map(r=>{
      const state={new:'Новое изделие',choose:'Уточните изделие',file:'Без модели'}[r.state];
      const title=r.title||r.task_name||r.filename||'Задание печати';
      const url=r.ready?'/uchet/tech-warehouse?category=3d&job='+r.job_id:
        r.model_id?'/models#model-'+r.model_id:'/printers#printer-'+r.printer_id;
      const link=r.ready?'Принять на склад':r.model_id?'Открыть изделие':'На ферму';
      return `<article id="draft-${r.job_id}">
        <small>${esc(r.printer)} · №${r.job_id} · ${r.ready?'К приёмке':'Идёт печать'}</small>
        <strong>${esc(title)}</strong>
        <span>${state}${!r.ready&&!r.model_id?' · Название и файл можно указать при приёмке':''}</span>
        <a href="${url}">${link} →</a>
      </article>`;
    }).join('');
    const content=target&&!found?'<p>Это задание уже обработано или больше не активно.</p>'+html:html;
    if(lastDraftContent!==content){
      $('draftCards').innerHTML=content;
      lastDraftContent=content;
    }
    if(target&&lastDraftTarget!==target){
      panel.open=true;
      ($('draft-'+target)||panel).scrollIntoView({block:'center'});
      lastDraftTarget=target;
    }
  }catch{if(token===draftSequence)panel.hidden=true;}
}

let checking=false;
async function syncCounts(){
  if(document.hidden||archive||checking)return;
  checking=true;
  try{
    syncDrafts();
    const rows=await request('/counts');
    const known=new Map(items.map(m=>[m.id,m]));
    if(!editor.open&&!panel.open&&!details.open&&
        rows.some(r=>!known.has(r.id)||!!known.get(r.id).filename!==!!r.has_file)){
      await load();
      return;
    }
    for(const row of rows){
      const changed=m=>m?.id===row.id&&(m.made<row.made||m.issued<row.issued||m.set_size!==row.set_size||m.as_set!==row.as_set);
      if(changed(known.get(row.id))||changed(current))applyCounts(row);
    }
  }catch{ /* Сохраняем последние значения до следующего опроса. */ }
  finally{checking=false;}
}
setInterval(syncCounts,15000);
document.addEventListener('visibilitychange',syncCounts);
window.addEventListener('focus',syncCounts);

function matching(values) {
  const query = fold($('modelSearch').value.trim());
  const selected = Object.keys(filters).filter(k => values[k]);
  const rows = items.filter(m => (fileFilter==='all'||(fileFilter==='with')===!!m.filename) && selected.every(k => m[k] === values[k]) &&
    fold([m.title,m.category,m.tags,m.notes,m.filename,m.author,m.material].join(' ')).includes(query));
  return {query, selected, rows};
}

function render() {
  const missing=items.filter(m=>!m.filename).length;
  if(!missing)fileFilter='all';
  const totals={all:items.length,with:items.length-missing,missing};
  $('productTools').hidden=!missing;
  for(const btn of $('fileFilters').children){
    btn.setAttribute('aria-pressed',String(fileFilter===btn.dataset.file));
    btn.querySelector('b').textContent=totals[btn.dataset.file];
  }
  $('missingNote').hidden=archive||fileFilter==='missing';
  $('missingNote').querySelector('span').textContent='Изделий без файла модели · '+missing;
  const {query, selected, rows} = matching(workUI.values(Object.keys(filters)));
  $('modelFilterCount').hidden = !selected.length;
  $('modelFilterCount').textContent = selected.length;
  $('showModelFilters').classList.toggle('has-filters', !!selected.length);
  if ($('order').selectedIndex === 1) rows.sort((a,b) => a.title.localeCompare(b.title,'ru',{numeric:true}));
  if ($('order').selectedIndex === 2) rows.sort((a,b) => b.size-a.size);
  $('found').textContent = rows.length + ' из ' + items.length;
  workUI.filters(['modelSearch',...Object.keys(filters)],$('clear'),!!(query||selected.length||$('order').selectedIndex||fileFilter!=='all'),$('found'));
  $('more').hidden = rows.length <= limit;
  $('gallery').innerHTML = rows.slice(0, limit).map(m => `
    <button class="model-card" data-id="${m.id}">
      <span class="model-art${m.filename?'':' no-model'}">${art(m.id,m)}${m.filename?`<span class="card-top"><span>${esc(m.format)}</span><span>v${m.version}</span></span>`:''}</span>
      <span class="caption"><small>${esc(m.category)}${m.material ? ' · ' + esc(m.material) : ''}</small>
      <strong>${esc(m.title)}</strong><small>${m.filename?size(m.size):'Без модели'} · ${date(m.updated)}</small>${counters(m)}</span>
    </button>`).join('') || `<div class="empty-models"><h2>${items.length ? 'Модели не найдены' : archive ? 'Архив пуст' : 'Здесь будут модели для печати'}</h2>
      <p>${items.length ? 'Измените запрос или сбросьте фильтры.' : !archive && rights.has('create') ? 'Нажмите «Добавить», чтобы загрузить первый файл.' : ''}</p></div>`;
}

function chooseFileFilter(filter){
  fileFilter=filter;
  if(filter==='missing')$('format').value='';
  limit=24;
  render();
}
$('fileFilters').onclick=e=>{
  const btn=e.target.closest('button');
  if(btn)chooseFileFilter(btn.dataset.file);
};
$('missingNote').onclick=()=>{
  $('modelSearch').value=$('category').value=$('material').value='';
  chooseFileFilter('missing');
};

const modelFields=['modelSearch',...Object.keys(filters),'order'];
// В панели изменяются копии фильтров. Отмена и смена ширины не затрагивают каталог.
const panel = $('modelFilters');
function choices() {
  return Object.fromEntries([...$('modelChoices').querySelectorAll('select')].map(s => [s.name, s.value]));
}
function previewFilters() {
  $('applyModelFilters').textContent = 'Показать · ' + matching(choices()).rows.length;
}
$('showModelFilters').onclick = () => {
  $('modelChoices').replaceChildren(...Object.keys(filters).map(key => {
    const source = $(key), field = source.cloneNode(true), label = document.createElement('label');
    field.removeAttribute('id');
    field.removeAttribute('data-filter-active');
    field.name = key;
    field.value = source.value;
    label.append(source.getAttribute('aria-label'), field);
    return label;
  }));
  previewFilters();
  panel.showModal();
};
$('modelChoices').onchange = previewFilters;
$('cancelModelFilters').onclick = () => panel.close();
$('resetModelFilters').onclick = () => {
  for (const field of $('modelChoices').querySelectorAll('select')) field.value = '';
  previewFilters();
};
$('applyModelFilters').onclick = () => {
  workUI.apply(Object.keys(filters),choices());
  panel.close();
  limit = 24;
  render();
};
window.addEventListener('resize', () => {
  if (panel.open && !matchMedia('(max-width:760px)').matches) panel.close();
});
let savedModels=location.hash?null:workUI.read();
if(savedModels?.archive&&rights.has('archive'))archive=true;
const modelView=()=>({...workUI.values(modelFields),limit,archive,fileFilter});
workUI.remember(()=>savedModels?null:modelView(),null,d=>({order:d.order,format:d.format,archive:d.archive}));
async function load(reset=false) {
  const token = ++loadId;
  $('showModelFilters').disabled = true;
  $('newModel').hidden = archive || !rights.has('create');
  $('live').setAttribute('aria-pressed', String(!archive));
  $('archived').setAttribute('aria-pressed', String(archive));
  if(reset){$('modelSearch').value='';fileFilter='all';}
  if(archive)$('productionDrafts').hidden=true;
  else syncDrafts();
  try {
    const data = await request('?archive=' + archive);
    if (token !== loadId) return;
    items = data;
    for (const [k,label] of Object.entries(filters)) {
      const values = [...new Set(items.map(m => m[k]).filter(Boolean))].sort((a,b)=>a.localeCompare(b,'ru'));
      const prev = $(k).value;
      $(k).replaceChildren(new Option(label,''), ...values.map(v => new Option(v,v)));
      if (!reset && values.includes(prev)) $(k).value = prev;
      if (k === 'category') $('categories').replaceChildren(...values.map(v => new Option(v,v)));
    }
    limit = 24;
    if(savedModels&&!reset){
      workUI.apply(modelFields,savedModels);
      if(['with','missing'].includes(savedModels.fileFilter))fileFilter=savedModels.fileFilter;
      limit=Math.max(24,Number(savedModels.limit)||24);
      workUI.restore(savedModels.pos);
    }
    savedModels=null;
    render();
  } catch (e) {
    items = [];
    render();
    const message=document.createElement('p');message.textContent=e.message;
    const retry=document.createElement('button');retry.className='btn';retry.textContent='Повторить';retry.onclick=()=>load();
    $('gallery').replaceChildren(message,retry);
  } finally {
    if (token === loadId) $('showModelFilters').disabled = false;
  }
}

function sheetName(project,number){
  return project.labels?.[number] || project.filename+(number?' · №'+number:'');
}

function editSheet(file,url,project,number,remove,index){
  const m=current, dialog=$('sheetDialog'),form=$('sheetForm'),input=$('sheetName');
  const save=$('sheetSave'),cancel=$('sheetCancel'),error=form.querySelector('[role=alert]');
  const name=sheetName(project,number);
  $('sheetHeading').textContent=remove?'Удалить стол?':'Переименовать стол';
  $('sheetSummary').textContent=remove?
    $('plateCount').textContent+' «'+name+'» будет удалён из карточки «'+m.title+'» (v'+file.version+'). Модель, остальные столы и содержимое исходного 3MF сохранятся.':
    'Название изменится только в карточке. Файл '+project.filename+' останется прежним.';
  input.value=name.slice(0,100);
  input.disabled=$('sheetLabel').hidden=remove;
  error.textContent='';
  save.textContent=remove?'Удалить стол':'Сохранить';
  save.classList.toggle('destructive',remove);
  cancel.onclick=()=>dialog.close();
  dialog.oncancel=e=>{if(save.disabled)e.preventDefault();};
  form.onsubmit=async e=>{
    e.preventDefault();
    if(save.disabled)return;
    const label=input.value.trim();
    if(!remove&&!label){error.textContent='Введите название стола';input.focus();return;}
    const data=new FormData();
    data.set('plate',project.id||0);
    data.set('sheet',number);
    data.set('revision',m.revision);
    data.set('action',remove?'delete':'rename');
    if(remove)data.set('confirmed','true');
    else data.set('label',label);
    save.disabled=cancel.disabled=true;
    try{
      const result=await request('/'+m.id+'/'+file.version+'/sheet',data);
      m.revision=result.revision;
      if(remove)project.sheets=project.sheets.filter(n=>n!==number);
      else project.labels[number]=label;
      dialog.close();
      setupPlates(file,url,index);
      if($('platePanel').hidden)$('versions').focus();
      else $('plateSelect').focus();
    }catch(err){error.textContent=err.message;}
    finally{save.disabled=cancel.disabled=false;}
  };
  dialog.showModal();
  if(remove)cancel.focus();
  else input.select();
}

function setupPlates(file,url,initial=0) {
  const sheets=[];
  for(const project of [...(file.format==='3MF'?[file]:[]),...(file.plates||[])]){
    for(const number of project.sheets??[0])sheets.push({project,number});
  }

  const panel=$('platePanel'),stage=$('plateStage'),mesh=$('modelStage');
  const select=$('plateSelect'),standalone=file.format!=='3MF';
  select.replaceChildren();
  panel.hidden=!sheets.length;
  if(panel.hidden){
    mesh.hidden=false;
    stage.replaceChildren();
    $('plateDownload').replaceChildren();
    return;
  }
  if(standalone)select.add(new Option('Модель · '+file.filename,-1));
  sheets.forEach(({project,number},i)=>{
    select.add(new Option('Стол '+(i+1)+' · '+sheetName(project,number),i));
  });
  const arrows=panel.querySelectorAll('.plate-arrow');
  arrows.forEach(b=>b.hidden=select.length<2);
  function display(index){
    select.selectedIndex=index;
    const i=Number(select.value);
    mesh.hidden=i>=0;
    stage.hidden=i<0;
    stage.replaceChildren();
    $('plateDownload').replaceChildren();
    $('plateCount').textContent=i<0?'Столов: '+sheets.length:'Стол '+(i+1)+' из '+sheets.length;
    const actions=$('sheetActions');
    if(actions)actions.hidden=i<0;
    if(i<0)return;
    const {project,number}=sheets[i];
    if(actions){
      $('renameSheet').onclick=()=>editSheet(file,url,project,number,false,index);
      $('deleteSheet').onclick=()=>editSheet(file,url,project,number,true,index);
    }
    const query=new URLSearchParams();
    if(project.id)query.set('plate',project.id);
    if(rights.has('download')&&project.id){
      const link=document.createElement('a');
      link.className='btn btn-primary';
      link.href=url+'download?'+query;
      link.download=project.filename;
      link.textContent='↓ Скачать 3MF · '+size(project.size);
      $('plateDownload').append(link);
    }
    const fallback=()=>{stage.textContent='В файле нет доступной миниатюры стола';};
    if(!number&&!project.preview)return fallback();
    if(number)query.set('sheet',number);
    const img=new Image();
    img.alt='Стол '+(i+1)+' · '+sheetName(project,number);
    img.onerror=()=>{if(img.parentNode===stage)fallback();};
    img.src=url+'preview?'+query;
    stage.append(img);
  }
  select.onchange=()=>display(select.selectedIndex);
  const move=delta=>display((select.selectedIndex+delta+select.length)%select.length);
  arrows[0].onclick=()=>move(-1);
  arrows[1].onclick=()=>move(1);
  panel.onkeydown=e=>{
    if(e.target.matches('button')&&['ArrowLeft','ArrowRight'].includes(e.key)){
      e.preventDefault();
      move(e.key==='ArrowLeft'?-1:1);
    }
  };
  display(Math.min(initial,select.length-1));
}

let historySequence=0;
function productTab(history){
  $('modelOverview').setAttribute('aria-pressed',String(!history));
  $('modelHistory').setAttribute('aria-pressed',String(history));
  $('detailsBody').hidden=history;
  $('productLedger').hidden=!history;
  details.scrollTop=0;
  if(history)loadLedger();
  else historySequence++;
}
$('modelOverview').onclick=()=>productTab(false);
$('modelHistory').onclick=()=>productTab(true);
async function loadLedger(page=1){
  const token=++historySequence, ledger=$('productLedger');
  if(page===1)ledger.textContent='Загружаем историю…';
  else ledger.lastElementChild.remove();
  try{
    const data=await request('/'+current.id+'/history?page='+page);
    if(token!==historySequence||!details.open)return;
    if(page===1){
      ledger.innerHTML='<p>Показаны зарегистрированные партии и выдачи. Ранние остатки могут быть без записи об изготовлении.</p>';
      if(!data.items.length)ledger.textContent='Зарегистрированных партий и выдач пока нет.';
    }
    for(const entry of data.items){
      const row=document.createElement('article');
      const made=entry.kind==='made', n=entry.set_size, amount=entry.qty*n;
      const source=made?(entry.farm?entry.printer||'С фермы':'Из каталога'):(entry.recipient||'Со склада');
      const detail=n>1?' · '+entry.qty+' компл. × '+n+' шт.':'';
      const [day,clock]=(entry.stamp||'').split(' ');
      const when=clock?day.split('-').reverse().join('.')+' · '+clock:'Дата не указана';
      row.dataset.kind=entry.kind;
      row.innerHTML=`<time>${esc(when)}</time>
        <div><strong>${made?'Изготовление':'Выдача'}</strong><small>${esc(source+detail)}</small></div>
        <b>${made?'+':'−'}${amount.toLocaleString('ru-RU')} ${esc(n>1?'шт.':entry.unit)}</b>`;
      ledger.append(row);
    }
    if(!data.more)return;
    ledger.insertAdjacentHTML('beforeend','<button class="btn">Показать ещё</button>');
    ledger.lastElementChild.onclick=()=>loadLedger(page+1);
  }catch(e){
    if(token!==historySequence)return;
    if(page===1)ledger.textContent=e.message;
    ledger.insertAdjacentHTML('beforeend','<button class="btn">Повторить загрузку</button>');
    ledger.lastElementChild.onclick=()=>loadLedger(page);
  }
}

function showFile(file={}) {
  const m = current, url = `/api/models/${m.id}/${file.version}/`;
  const interactive = rights.has('download') && ['STL','OBJ'].includes(file.format);
  $('detailsBody').innerHTML = `
    <div class="model-view">
    <div class="stage${file.filename?'':' no-model'}" id="modelStage">${art(m.id,file)}
      ${!file.filename&&rights.has('edit')&&!m.archived?'<button class="btn btn-primary" id="attachModel">＋ Загрузить 3D-модель</button>':''}${interactive ? '<button id="rotate" class="btn btn-primary">Открыть в 3D</button>' : ''}</div>
    <div id="platePanel" hidden>
      <div class="stage" id="plateStage" hidden></div>
      <button class="plate-arrow prev" aria-label="Предыдущий стол">‹</button>
      <button class="plate-arrow next" aria-label="Следующий стол">›</button>
      <div class="plate-tools">
        <strong id="plateCount" aria-live="polite"></strong>
        <select class="select" id="plateSelect" aria-label="Модель и столы"></select>
        ${rights.has('edit')&&!m.archived?`<div id="sheetActions" hidden>
          <button class="btn btn-ghost" id="renameSheet">Переименовать</button>
          <button class="btn btn-ghost" id="deleteSheet">Удалить стол</button>
        </div>`:''}
        <div id="plateDownload"></div>
      </div>
    </div>
    </div>
    <div class="model-info">
      <div class="model-meta">${[m.category,m.material,...m.tags.split(',')].map(v=>v.trim()).filter(Boolean).map(v=>'<span>'+esc(v)+'</span>').join('')}</div>
      ${counters(m)}
      ${rights.has('edit')&&!m.archived?`<form id="produce">
        <label>Новая партия, ${unit(m)}<input class="input" type="number" inputmode="numeric" name="qty" min="1" step="1" max="1000000" placeholder="0" required></label>
        <button class="btn btn-primary" type="submit">+ Изготовлено</button>
        <small role="status">${m.set_size>1?'Вводите число деталей. Остаток перейдёт в следующий комплект.':'Готовые изделия появятся в киоске.'}</small>
      </form>`:''}
      ${file.filename?`<select class="select" aria-label="Версия файла" id="versions"></select>
      <div><strong>${esc(file.filename)}</strong><br><small>${size(file.size)} · ${esc(file.author)} · ${date(file.created)}</small></div>
      ${file.changes ? '<p>'+esc(file.changes)+'</p>' : ''}
      ${file.dimensions ? '<div>Габариты X × Y × Z<br><strong>'+esc(file.dimensions)+'</strong><br><small>В единицах файла. Проверьте масштаб в слайсере.</small></div>' : ''}
      ${rights.has('download') ? `<a class="btn btn-primary" href="${url}download" download>↓ Скачать оригинал ${esc(file.format)} · v${file.version}</a>` : ''}`:''}
      ${m.notes ? '<div><h3>О модели и печати</h3><p>'+esc(m.notes)+'</p></div>' : ''}
      <div class="actions">
        ${rights.has('edit') && !m.archived ? '<button class="btn btn-ghost" id="editModel">Изменить</button><button class="btn btn-ghost" id="modelLabel">QR-этикетка</button>' : ''}
        ${rights.has('archive') ? '<button class="btn btn-ghost" id="moveModel">'+(m.archived?'Восстановить':'В архив')+'</button>' : ''}
      </div>
    </div>`;
  if(file.filename)setupPlates(file,url);
  if($('attachModel'))$('attachModel').onclick=()=>{edit(m);form.elements.upload.focus();};
  if ($('modelLabel')) $('modelLabel').onclick = () => window.trmkLabel({
    title: '3D-изделие · №' + m.id, name: m.title,
    meta: m.as_set ? 'Комплект' + (m.set_size>1 ? ' · '+m.set_size+' шт.' : '') : 'Поштучно',
    url: '/api/models/'+m.id+'/label?revision='+m.revision
  });
  const batch=$('produce');
  if(batch)batch.onsubmit=async e=>{
    e.preventDefault();
    const button=batch.querySelector('button'),status=batch.querySelector('small');
    if(button.disabled)return;
    const data=new FormData(batch);
    if(!await workUI.ask(`Записать изготовление «${m.title}» — ${data.get('qty')} ${unit(m)}?`,'Записать'))return;
    data.set('revision',m.revision);
    button.disabled=true;
    try{
      const result=await request('/'+m.id+'/produce',data);
      applyCounts({...result,id:m.id});
      batch.reset();
      status.textContent=(m.set_size>1?'Изготовлено · ':'Добавлено в киоск · ')+data.get('qty')+' '+unit(m);
    }catch(error){status.textContent=error.message;}
    finally{button.disabled=false;}
  };
  if(file.filename){
    $('versions').replaceChildren(...m.files.map(f => new Option(`v${f.version} · ${date(f.created)}${f.version === m.version ? ' · Текущая' : ''}`, f.version)));
    $('versions').value = file.version;
    $('versions').onchange = e => showFile(m.files.find(f => f.version === Number(e.target.value)));
  }
  if ($('editModel')) $('editModel').onclick = () => edit(m);
  if ($('moveModel')) $('moveModel').onclick = async () => {
    if (!await workUI.ask((m.archived ? 'Восстановить' : 'Переместить в архив') + ' «' + m.title + '»?',m.archived?'Восстановить':'В архив',!m.archived)) return;
    const data = new FormData();
    data.set('revision', m.revision);
    data.set('archived', !m.archived);
    try {
      await request('/'+m.id+'/archive', data);
      details.close();
      load();
    } catch (e) { details.querySelector('[role=alert]').textContent = e.message; }
  };
  if (interactive) $('rotate').onclick = async e => {
    const button = e.currentTarget;
    button.disabled = true;
    button.textContent = 'Загрузка…';
    try {
      const [r, {showMesh}] = await Promise.all([fetch(url+'mesh'), import('./model-viewer.js?v=22')]);
      if (!r.ok) throw Error();
      const mesh = new Float32Array(await r.arrayBuffer());
      if (button.isConnected && details.open) showMesh(button.parentNode, mesh);
    } catch {
      button.disabled = false;
      button.textContent = 'Повторить загрузку 3D';
    }
  };
}

async function openModel(id) {
  const token = ++detailId;
  $('modelTabs').hidden=true;
  productTab(false);
  $('modelTitle').textContent = 'Загрузка…';
  $('detailsBody').replaceChildren();
  details.querySelector('[role=alert]').textContent = '';
  if (!details.open) details.showModal();
  try {
    const data = await request('/'+id);
    if (token !== detailId || !details.open) return;
    current = data;
    applyCounts({id:data.id,made:data.made,issued:data.issued,as_set:data.as_set,set_size:data.set_size});
    $('modelTitle').textContent = data.title;
    showFile(data.files[0]);
    $('modelTabs').hidden=false;
    details.scrollTop = 0;
  } catch (e) { $('modelTitle').textContent = e.message; }
}

function setOptions(){
  const show=form.elements.as_set.value==='1';
  $('setField').hidden=!show;
  form.elements.set_size.disabled=!show;
  const left=(editing?.made||0)-(editing?.issued||0);
  const size=form.elements.set_size.valueAsNumber;
  $('modeHint').textContent=!editing?.made?'Способ выдачи можно изменить в любое время.':
    !show?`Доступно поштучно: ${left} шт. Предыдущие выдачи сохранятся.`:
    size>=2&&form.elements.set_size.validity.valid?
    `Из ${left} шт. доступно комплектов: ${Math.floor(left/size)}. Вне комплектов: ${left%size} шт.`:
    'Укажите число одинаковых деталей в одном комплекте.';
}
$('issueMode').onchange=setOptions;
form.elements.set_size.oninput=setOptions;

function edit(m) {
  editing = m;
  form.reset();
  form.elements.plates.setCustomValidity('');
  $('plateNames').textContent='';
  form.elements.upload.setCustomValidity("");
  for (const name of ['title','category','material','tags','notes']) form.elements[name].value = m?.[name] || '';
  form.elements.as_set.value=String(m?.as_set||0);
  form.elements.set_size.value=m?.set_size>1?m.set_size:'';
  setOptions();
  form.elements.upload.required = !m;
  $('formTitle').textContent = m ? 'Карточка и новая версия' : 'Добавить модель';
  $('versionHelp').hidden = !m;
  $('plateHelp').textContent=m?.files.length?'Столы добавятся к текущей версии. Если выбран новый основной файл, столы сохранятся с ним.':'Без основного файла модели первый проект 3MF станет основным.';
  $('changeBox').hidden = true;
  form.querySelector('[role=alert]').textContent = '';
  workUI.track(form);editor.showModal();
  editor.scrollTop = 0;
}
form.elements.plates.onchange=({target})=>{
  const files=Array.from(target.files);
  form.elements.upload.required=!editing&&!files.length;
  if(!editing&&files.length&&!form.elements.title.value){
    form.elements.title.value=files[0].name.replace(/\.3mf$/i,'').slice(0,140);
  }
  target.setCustomValidity(files.length>16?'До 16 проектов за одно сохранение':
    files.some(f=>!f.name.toLowerCase().endsWith('.3mf')||f.size>50*1024*1024)?'Нужны файлы 3MF до 50 МБ каждый':'');
  $('plateNames').textContent=files.map(f=>f.name).join(' · ');
};
form.elements.upload.onchange = e => {
  const file = e.target.files[0];
  $('changeBox').hidden = !file;
  e.target.setCustomValidity(file?.size > 50*1024*1024 ? 'Файл больше 50 МБ' : '');
  if (file && !form.elements.title.value) form.elements.title.value = file.name.replace(/\.[^.]+$/, '').slice(0,140);
};
form.onsubmit = async e => {
  e.preventDefault();
  const data = new FormData(form);
  if (editing) {
    data.set('mid',editing.id);
    data.set('revision',editing.revision);
  }
  if (!form.elements.plates.files.length) data.delete('plates');
  if (!form.elements.upload.files.length) {
    data.delete('upload');
    if(!editing?.files.length&&data.has('plates')){
      const [first,...rest]=data.getAll('plates');
      data.set('upload',first);
      data.delete('plates');
      for(const file of rest)data.append('plates',file);
    }
  }
  const release=workUI.start(form,form.querySelector('[type=submit]'));if(!release)return;
  try {
    const result = await request('',data);
    workUI.clean(form);editor.close();
    if (details.open) $('detailsBody').replaceChildren();
    await load(!editing);
    await openModel(result.id);
  } catch (error) { form.querySelector('[role=alert]').textContent = error.message; }
  finally { release(); }
};
editor.querySelector('.close').onclick = workUI.protectDialog(editor,form);
details.querySelector('.close').onclick = () => details.close();
details.onclose = () => {
  if (details.open) return;
  $('detailsBody').replaceChildren();
  if (location.hash.startsWith('#model-')) history.replaceState(null,'',location.pathname);
};
$('archived').hidden = !rights.has('archive');
$('newModel').hidden = !rights.has('create');
$('newModel').onclick = () => edit(null);
$('gallery').onclick = e => {
  const card = e.target.closest('[data-id]');
  if (card) openModel(card.dataset.id);
};
$('archived').onclick = () => { archive = true; load(true); };
$('live').onclick = () => { archive = false; load(true); };
$('clear').onclick = () => {
  const saved=modelView(), pos=workUI.position();
  toast('Фильтры сброшены','info',()=>{
    workUI.apply(modelFields,saved);
    limit=saved.limit;fileFilter=saved.fileFilter;
    render();
    workUI.restore(pos);
  });
  $('modelSearch').value = '';
  for (const k of Object.keys(filters)) $(k).value = '';
  fileFilter='all';$('order').selectedIndex=0;limit=24;render();
};
$('more').onclick = () => { limit += 24; render(); };
document.querySelector('.library-tools').oninput = () => { savedModels=null; limit = 24; render(); };
function followLink(changed=false) {
  const match = location.hash.match(/^#model-(\d+)$/);
  if (match) openModel(Number(match[1]));
  else if(changed&&location.hash.startsWith('#draft-'))syncDrafts();
}
window.addEventListener('hashchange',()=>followLink(true));
load();
followLink();
