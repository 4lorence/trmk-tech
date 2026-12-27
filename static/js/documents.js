document.addEventListener('DOMContentLoaded', () => {
  const el = id => document.getElementById(id);
  const permissions = document.body.dataset;
  const edit = permissions.edit === 'true';
  const upload = permissions.upload === 'true';
  const remove = permissions.delete === 'true';
  const section = el('docSection'), search = el('docSearch'), type = el('fileType');
  const content = el('mainContent'), status = el('saveState');
  let savedDocs=workUI.read();
  const docFields=['docSearch','fileType','searchColumn'];
  workUI.remember(()=>schema?{key,folder,sortName:schema.cols?.[sortIndex]?.name,order,...workUI.values(docFields)}:null,content);
  const pref = 'documents.' + permissions.account;
  let key, schema, entries = [], revision = 0, busy = false;
  const quick = ['favorites','recent','trash'];
  let folder = '', activeCell = null, sortIndex = -1, order = 1;
  let pinned = 0;
  const undo = [], selected = new Set();
  let listMode = false;
  const dirty = new Set();
  let saving = false;
  const fold = value => String(value ?? '').toLowerCase().replaceAll('ё', 'е');
  const endpoint = suffix => '/api/documents/' + suffix;
  function setting(name, fallback) {
    try { return JSON.parse(localStorage.getItem(pref + name)) ?? fallback; }
    catch { return fallback; }
  }
  function remember(name, value) {
    try { localStorage.setItem(pref + name, JSON.stringify(value)); } catch {}
  }
  async function api(path, method = 'GET', data) {
    const options = {method};
    if (data instanceof FormData) options.body = data;
    else if (data) {
      options.headers = {'Content-Type':'application/json'};
      options.body = JSON.stringify(data);
    }
    const response = await fetch(endpoint(path), options);
    if (!response.ok) {
      const error=Error(String(response.status));
      try {error.detail=(await response.json()).detail;} catch {}
      throw error;
    }
    return response.json();
  }

  function blocked() {
    if (!busy && !dirty.size && !el('schemaModal').classList.contains('show')) return false;
    toast('Сначала завершите текущую операцию', 'error');
    return true;
  }
  window.addEventListener('beforeunload', event => {
    if (busy || dirty.size) {
      event.preventDefault();
      event.returnValue = true;
    }
  });

  function applyFilter(reset = true) {
    if (!schema || !el('emptyDoc')) return;
    const q = fold(search.value.trim());
    let count = 0;
    for (const entry of entries) {
      const col = el('searchColumn').value;
      const text = schema.type === 'table' && col ? fold(entry.row.data[col]) : entry.text;
      entry.node.hidden = !text.includes(q) || !!(type.value && type.value !== entry.type) ||
        !!(folder && entry.row.folder !== folder && !entry.row.folder?.startsWith(folder + '/'));
      if (!entry.node.hidden) count++;
    }
    el('docCount').textContent = (['table','row-trash'].includes(schema.type) ? 'Строк' : 'Файлов') + ': ' + count + ' из ' + entries.length;
    workUI.filters(docFields,el('docReset'),!!(q||type.value||el('searchColumn').value||folder),el('docCount'));
    el('emptyDoc').hidden = count > 0;
    if(!count){
      const empty=el('emptyDoc');
      const filtered=!!(q||type.value||folder||el('searchColumn').value);
      const label=filtered?'Ничего не найдено':schema.type==='row-trash'?'Нет удалённых строк':
        schema.type==='deadlines'?'Нет записей с такими сроками':schema.type==='table'?'В таблице пока нет строк':
        key==='trash'?'Корзина файлов пуста':key==='favorites'?'В избранном пока нет файлов':
        key==='recent'?'Вы ещё не открывали файлы':'В этом разделе пока нет файлов';
      const title=document.createElement('strong');
      title.textContent=label;empty.replaceChildren(title);
      if(filtered||!el('addRow').hidden){
        const button=document.createElement('button');
        button.className='btn btn-ghost';
        button.textContent=filtered?'Сбросить фильтры':'Добавить строку';
        button.onclick=()=>el(filtered?'docReset':'addRow').click();
        empty.append(button);
      }
    }
    if (reset) content.scrollTop = 0;
  }
  search.oninput = type.onchange = () => applyFilter();
  el('docReset').onclick=()=>{
    if(!schema)return;
    const saved={key,...workUI.values(docFields),folder,pos:workUI.position(content)};
    for(const name of docFields)el(name).value='';
    folder='';if(schema.type==='scans')folders();applyFilter();
    toast('Фильтры сброшены','info',()=>{
      if(saved.key!==key)return;workUI.apply(docFields,saved);folder=saved.folder;if(schema.type==='scans')folders();
      applyFilter(false);workUI.restore(saved.pos,content);
    });
  };

  async function load(next, keep = false) {
    if (blocked()) {
      section.value = key;
      history.replaceState(null, '', '#' + key);
      return;
    }
    section.value = next;
    if (!section.value) section.value = 'vto_8';
    if (key !== section.value) folder = '';
    key = section.value;
    activeCell = null;
    undo.length = 0;
    selected.clear();
    sortIndex = -1;
    el('docInfo').hidden = el('folderBar').hidden = el('sheetBar').hidden = true;
    el('undoCell').disabled = true;
    tree.querySelector('.tree-folders')?.remove();
    highlightTree();
    history.replaceState(null, '', '#' + key);
    const token = ++revision;
    document.title = section.selectedOptions[0].textContent + ' · Документы';
    search.disabled = true;
    const group = section.selectedOptions[0].parentElement.label;
    el('docGroup').textContent = group + ' / ' + section.selectedOptions[0].textContent;
    section.title = group + ' · ' + section.selectedOptions[0].textContent;
    updatePickerTitle();
    if (!keep) search.value = type.value = '';
    el('searchColumn').value='';el('docReset').hidden=true;
    entries = [];
    schema = null;
    status.textContent = el('docCount').textContent = '';
    for (const id of ['addRow','editSchema','upload','camera','resetWidths','docView','fileType']) el(id).hidden = true;
    content.innerHTML = '<div class="empty-state mobile-loading" role="status">Загружаем документы…</div>';
    content.scrollLeft = content.scrollTop = 0;
    try {
      const schemas = await api('schema');
      if (token !== revision) return;
      const due = key.startsWith('due-');
      const trash = key === 'row-trash';
      const config = trash ? {type:'row-trash'} : due ? {type:'deadlines'} : quick.includes(key) ? {type:'scans'} : schemas[key];
      const table = config.type === 'table';
      const data = await api(trash ? 'row-trash' : due ? 'deadlines/' + key.slice(4) : key + (table ? '/rows' : '/files'));
      if (token !== revision) return;
      schema = config;
      if(savedDocs?.key===key&&typeof savedDocs.folder==='string')folder=savedDocs.folder;
      search.disabled = false;
      search.placeholder = table ? 'Поиск по таблице…' : 'Название файла, автор или дата…';
      el('addRow').hidden = el('editSchema').hidden = !table || !edit;
      el('upload').hidden = el('camera').hidden = table || trash || due || quick.includes(key) || !upload;
      type.hidden = el('docView').hidden = table || due || trash;
      if (trash) showRemovedRows(data);
      else if (due) showDeadlines(data);
      else if (table) showTable(data);
      else showFiles(data);
      content.insertAdjacentHTML('beforeend', '<div id="emptyDoc" class="ui-empty"></div>');
      if(savedDocs?.key===key){
        workUI.apply(docFields,savedDocs);
        const i=schema.cols?.findIndex(c=>c.name===savedDocs.sortName);
        if(i>=0)sortTable(i,savedDocs.order===-1?-1:1);
        workUI.restore(savedDocs.pos,content);
      }
      savedDocs=null;
      applyFilter(false);
    } catch {
      if (token !== revision) return;
      content.innerHTML = '<div class="empty-state">Не удалось открыть раздел. <button class="btn btn-ghost">Повторить</button></div>';
      content.querySelector('button').onclick = () => load(key, true);
    }
  }
  section.onchange = () => load(section.value);
  window.addEventListener('hashchange', () => load(location.hash.slice(1)));

  function widthsKey() { return '.widths.' + key; }
  function showTable(rows) {
    const widths = setting(widthsKey(), {});
    const headers = schema.cols.map((col,i) => {
      const saved = widths[col.name];
      const width = Number.isFinite(saved) ? saved + 'px' : /^\d+(px|%)$/.test(col.width) ? col.width : '150px';
      return `<th style="width:${width};min-width:${width}"><button class="sort-doc" data-col="${i}">${esc(col.name)} <span>↕</span></button>
        <span class="resizer" data-index="${i}" title="Изменить ширину только для себя"></span></th>`;
    });
    content.innerHTML = `<table class="doc-table" id="mainTable"><thead><tr>${headers.join('')}
      ${remove ? '<th class="delete-col" aria-label="Удаление"></th>' : ''}</tr></thead><tbody></tbody></table>`;
    const body = el('mainTable').tBodies[0];
    setupSheet();
    for (const row of rows) appendRow(body, row);
    pinColumns();
    el('resetWidths').hidden = !Object.keys(widths).length;
    el('mainTable').onpointerdown = event => {
      const handle = event.target.closest('.resizer');
      if (!handle) return;
      const th = handle.parentElement, start = event.clientX, width = th.offsetWidth;
      const column = schema.cols[handle.dataset.index].name;
      const storageKey = widthsKey();
      // Учитываем реальную ширину колонок, когда браузер растянул таблицу.
      const headers = [...th.parentElement.cells];
      const pixels = headers.map(cell => cell.offsetWidth);
      headers.forEach((cell, i) => { cell.style.width = pixels[i] + 'px'; });
      handle.setPointerCapture(event.pointerId);
      handle.onpointermove = move => {
        const size = Math.max(54, Math.round(width + move.clientX - start));
        th.style.minWidth = th.style.width = size + 'px';
      };
      handle.onlostpointercapture = () => {
        handle.onpointermove = null;
        if (!th.isConnected) return;
        remember(storageKey, {...setting(storageKey, {}), [column]:th.offsetWidth});
        el('resetWidths').hidden = false;
        pinColumns();
      };
    };
  }
  el('resetWidths').onclick = () => {
    if (blocked()) return;
    remember(widthsKey(), {});
    load(key, true);
  };

  function appendRow(body, row) {
    const node = body.insertRow();
    node.dataset.id = row.id;
    const entry = {node, row, saved:row.data, text:''};
    entries.push(entry);
    function index() {
      entry.text = schema.cols.map(col => fold(row.data[col.name])).join(' ');
    }
    entry.index = index;
    index();
    for (const col of schema.cols) {
      const cell = node.insertCell();
      cell.dataset.label = col.name;
      cell.tabIndex = edit ? -1 : 0;
      cell.onclick = () => selectCell(cell);
      cell.addEventListener('focusin', cell.onclick);
      cell.onkeydown = navigate;
      cell.onpaste = paste;
      cell.dataset.due = row.deadlines?.[col.name] || '';
      const value = row.data[col.name] ?? '';
      if (!edit) { cell.textContent = value; continue; }
      const input = document.createElement('input');
      input.className = 'cell-input';
      input.value = value;
      input.setAttribute('aria-label', col.name);
      input.onkeydown = e => {
        if (e.key === 'Enter') input.blur();
        if (e.key === 'Escape') input.value = row.data[col.name] ?? '';
      };
      input.onchange = () => {
        const before = row.data;
        row.data = {...row.data, [col.name]:input.value};
        rememberUndo([{id:row.id, previous:row.data, data:before}]);
        index();
        dirty.add(entry);
        saveRows();
      };
      cell.append(input);
    }
    if (remove) {
      const cell = node.insertCell();
      cell.className = 'delete-col';
      cell.innerHTML = '<button class="doc-delete" title="Удалить строку">✕</button>';
      cell.firstChild.onclick = () => deleteEntry(entry, 'rows', 'Удалить эту строку?');
    }
  }

  // Сериализуем сохранения. Повторная правка строки во время запроса попадёт в следующий пакет.
  async function saveRows() {
    if (saving) return;
    saving = true;
    el('retrySave').hidden = true;
    status.textContent = 'Сохранение…';
    try {
      while (dirty.size) {
        const [entry] = dirty;
        const {id, data} = entry.row;
        const result = await api('rows/' + id, 'PATCH', {data, previous:entry.saved});
        entry.saved = data;
        entry.row.deadlines = result.deadlines;
        schema.cols.forEach((c,i) => entry.node.cells[i].dataset.due = result.deadlines?.[c.name] || '');
        if (entry.row.data === data) dirty.delete(entry);
      }
      status.textContent = 'Сохранено';
      if (search.value && !content.contains(document.activeElement)) applyFilter(false);
    } catch (error) {
      status.textContent = error.message === '409' ? 'Строка изменена в другом окне. Скопируйте правки перед обновлением.' : 'Есть несохранённые изменения';
      el('retrySave').hidden = false;
    } finally { saving = false; }
  }
  el('retrySave').onclick = saveRows;

  async function action(work) {
    if (busy || dirty.size) {
      toast('Дождитесь сохранения изменений', 'error');
      return false;
    }
    busy = true;
    section.disabled = true;
    content.inert = el('docActions').inert = el('schemaModal').inert = true;
    try { await work(); return true; }
    catch (error) {
      toast(typeof error.detail==='string' ? error.detail : 'Операция не выполнена. Повторите попытку','error');
      return false;
    }
    finally {
      busy = false;
      section.disabled = false;
      content.inert = el('docActions').inert = el('schemaModal').inert = false;
    }
  }
  el('addRow').onclick = async () => {
    let result;
    if (!await action(async () => { result = await api(key + '/rows','POST',{data:{}}); })) return;
    appendRow(el('mainTable').tBodies[0], result);
    pinColumns();
    search.value = '';
    applyFilter(false);
    const input = entries.at(-1).node.querySelector('input');
    input.scrollIntoView({block:'center'});
    input.focus();
  };
  function describeRow(row) {
    return Object.entries(row.data).filter(([,v])=>v!==''&&v!=null)
      .map(([name,value])=>name+' — '+value).join('\n')||'Пустая строка';
  }
  async function restoreRow(id) {
    let restored;
    if(!await action(async()=>{restored=await api('row-trash/'+id+'/restore','POST');}))return;
    if(key===restored.section||key==='row-trash')await load(key,true);
    toast('Строка восстановлена','success');
  }
  function showRemovedRows(rows) {
    search.placeholder='Поиск по удалённым строкам…';
    content.replaceChildren();
    for(const row of rows){
      const title=[...section.options].find(o=>o.value===row.section)?.textContent||row.section;
      const node=document.createElement('article');
      node.className='due-link';
      const text=describeRow(row);
      const header=document.createElement('strong');
      header.textContent=title+' · '+row.deleted+' · '+row.author;
      const values=document.createElement('div');
      values.style.cssText='white-space:pre-wrap;overflow-wrap:anywhere;max-height:12rem;overflow:auto';
      values.textContent=text;
      const expiry=document.createElement('small');
      expiry.textContent='Восстановить до '+row.expires;
      const button=document.createElement('button');
      button.className='btn btn-ghost';button.textContent='Вернуть строку';
      button.onclick=()=>restoreRow(row.id);
      node.append(header,values,expiry,button);
      entries.push({node,row,text:fold(node.textContent)});content.append(node);
    }
  }
  async function deleteEntry(entry, path, question) {
    if(blocked())return;
    const token=revision;
    const row=path==='rows';
    const previous=row?entry.saved:undefined;
    if(row)question='Переместить строку в корзину на 30 дней?\n\n'+describeRow(entry.row);
    if(!await workUI.ask(question,row?'В корзину':'Удалить',true)||token!==revision)return;
    let result,stale=false;
    const ok=await action(async()=>{
      try{result=await api(path+'/'+entry.row.id,'DELETE',row?{previous}:undefined);}
      catch(error){stale=row&&['404','409'].includes(error.message);throw error;}
    });
    if(!ok){
      if(stale&&token===revision){
        await load(key,true);
        const updated=entries.find(e=>e.row.id===entry.row.id)?.node;
        if(updated){
          if(updated.hidden)el('docReset').click();
          updated.classList.add('selected-row');updated.scrollIntoView({block:'center'});
        }
      }
      return;
    }
    el('docInfo').hidden = true;
    selected.delete(entry.row.id);
    entry.node.remove();
    entries.splice(entries.indexOf(entry), 1);
    applyFilter(false);
    if (path === 'files') folders();
    else {
      for(let i=undo.length-1;i>=0;i--){
        undo[i]=undo[i].filter(change=>change.id!==entry.row.id);
        if(!undo[i].length)undo.splice(i,1);
      }
      el('undoCell').disabled=!undo.length;activeCell=null;
    }
    if(path==='files'){
      toast('Файл в корзине', 'success',async()=>{
        if(await action(()=>state(entry.row,'restore'))){
          toast('Файл восстановлен','success');
          if(key===entry.row.section||quick.includes(key))await load(key,true);
        }
      });
    }else toast('Строка в корзине на 30 дней','success',()=>restoreRow(result.trash_id));
  }

  function fileView() {
    el('filesGrid').classList.toggle('as-list', listMode);
    el('docView').textContent = listMode ? 'Плитки' : 'Список';
  }
  el('docView').onclick = () => {
    listMode = !listMode;
    remember('.list', listMode);
    fileView();
  };
  function showFiles(files) {
    content.innerHTML = (upload && !quick.includes(key) ? '<div class="upload-zone">Перетащите файлы сюда · Фото, PDF, Word, Excel</div>' : '') +
      '<div class="files-grid" id="filesGrid"></div>';
    listMode = setting('.list', false);
    fileView();
    for (const file of files) {
      const ext = file.filename.split('.').pop().toLowerCase();
      const kind = /^(jpg|jpeg|png|webp|gif)$/.test(ext) ? 'image' :
        ext === 'pdf' ? 'pdf' : ext.startsWith('doc') ? 'word' : 'excel';
      const src = '/static/uploads/documents/' + encodeURIComponent(file.filename);
      const node = document.createElement('article');
      node.className = 'file-card';
      node.innerHTML = `
        <a class="file-preview" href="${src}" target="_blank" rel="noopener" aria-label="Открыть файл">
          ${kind === 'image' ? `<img loading="lazy" src="${src}" alt="">` : esc(ext.toUpperCase())}
        </a>
        <div class="file-info"><div class="file-name"></div>${esc(file.created_at)} · ${esc(file.uploaded_by)}</div>
        <div class="file-actions"><a href="${src}" class="btn btn-ghost btn-sm">Скачать</a>
          ${upload ? '<button class="rename btn btn-ghost btn-sm">Переименовать</button>' : ''}
          ${remove ? '<button class="doc-delete" title="Удалить файл">✕</button>' : ''}
        </div>`;
      const entry = {node, row:file, type:kind};
      function setName(name) {
        file.original_name = name;
        entry.text = fold([name, file.created_at, file.uploaded_by].join(' '));
        node.querySelector('.file-name').textContent = name;
        node.querySelector('.file-actions a').download = name;
        node.querySelector('.file-preview').title = name;
      }
      setName(file.original_name);
      decorateFile(entry, src);
      const actions=node.querySelector('.file-actions');
      const more=document.createElement('button');
      more.className='btn btn-ghost file-more';
      more.textContent='•••';
      more.setAttribute('aria-label','Действия с файлом');
      more.setAttribute('aria-expanded','false');
      more.onclick=()=>more.setAttribute('aria-expanded',String(more.getAttribute('aria-expanded')!=='true'));
      actions.append(more);
      const del=actions.querySelector('.doc-delete');
      if(del)del.setAttribute('aria-label','Удалить файл');
      if (upload && !file.trashed_at) node.querySelector('.rename').onclick = async () => {
        const name = prompt('Введите новое имя файла', file.original_name)?.trim();
        if (!name || name === file.original_name) return;
        if (await action(() => api('files/' + file.id + '/rename','PATCH',{name}))) {
          setName(name);
          applyFilter(false);
        }
      };
      if (remove && !file.trashed_at) node.querySelector('.doc-delete').onclick = () =>
        deleteEntry(entry, 'files', 'Переместить в корзину файл «' + file.original_name + '»?');
      entries.push(entry);
      el('filesGrid').append(node);
    }
    folders();
  }

  async function uploadFiles(files) {
    if (!upload || !files.length || !schema || schema.type !== 'scans' || quick.includes(key) || blocked()) return;
    const target = key, destination = folder;
    const failed = [];
    await action(async () => {
      for (const [i,file] of files.entries()) {
        status.textContent = 'Загрузка ' + (i + 1) + ' из ' + files.length;
        const data = new FormData();
        data.append('file', file);
        try { await api(target + '/upload?folder=' + encodeURIComponent(destination),'POST', data); }
        catch { failed.push(file.name); }
      }
    });
    const count = files.length - failed.length;
    if (failed.length) toast('Не загружено: ' + failed.join(', '), 'error');
    else toast('Загружено файлов: ' + count, 'success');
    await load(target);
  }
  for (const [button,field] of [['upload','fileInput'],['camera','cameraInput']]) {
    el(button).onclick = () => el(field).click();
    el(field).onchange = e => {
      uploadFiles([...e.target.files]);
      e.target.value = '';
    };
  }
  document.addEventListener('dragover', e => e.preventDefault());
  document.addEventListener('drop', e => {
    e.preventDefault();
    if (content.contains(e.target)) uploadFiles([...e.dataTransfer.files]);
  });

  function column(name = '', width = '150px') {
    const row = document.createElement('div');
    row.className = 'schema-row';
    row.dataset.original = name;
    row.innerHTML = `<input class="input col-name" aria-label="Название столбца" placeholder="Название">
      <input class="input col-width" aria-label="Ширина">
      <button class="doc-delete" title="Убрать столбец">✕</button>`;
    row.children[0].value = name;
    row.children[1].value = width;
    row.lastChild.onclick = () => row.remove();
    el('schemaCols').append(row);
    return row;
  }
  el('editSchema').onclick = () => {
    if (blocked()) return;
    el('schemaCols').replaceChildren();
    schema.cols.forEach(c => column(c.name, c.width));
    workUI.track(el('schemaModal'));
    el('schemaModal').classList.add('show');
  };
  el('newColumn').onclick = () => column().firstChild.focus();
  el('cancelSchema').onclick = async () => {
    if(!busy && await workUI.discard(el('schemaModal')))el('schemaModal').classList.remove('show');
  };
  el('saveSchema').onclick = async () => {
    const cols = [...el('schemaCols').children].map(row => ({
      originalName:row.dataset.original, name:row.children[0].value.trim(),
      width:row.children[1].value.trim().replace(/^(\d+)$/, '$1px')
    }));
    if (!cols.length || cols.some(c => !c.name) || new Set(cols.map(c => fold(c.name))).size !== cols.length) {
      toast('Укажите уникальные названия столбцов', 'error');
      return;
    }
    if (cols.some(c => !/^[1-9]\d*(px|%)$/.test(c.width))) {
      toast('Проверьте ширину столбцов, например 150px или 20%', 'error');
      return;
    }
    const deleted = schema.cols.filter(c => !cols.some(v => v.originalName === c.name));
    if (deleted.length && !await workUI.ask('Удалить столбцы со всеми их данными?\n' + deleted.map(c => c.name).join(', '),'Удалить',true)) return;
    if (await action(() => api(key + '/schema', 'POST', {schema:cols, previous:schema.cols}))) {
      workUI.clean(el('schemaModal'));
      el('schemaModal').classList.remove('show');
      remember(widthsKey(), {});
      await load(key, true);
    }
  };

  const focus = el('docFocus');
  focus.onclick = () => {
    const on = document.body.classList.toggle('doc-focus');
    focus.setAttribute('aria-pressed', String(on));
    focus.title = on ? 'Свернуть (Esc)' : 'Развернуть';
    focus.setAttribute('aria-label', focus.title);
  };
  document.addEventListener('keydown', e => {
    if (e.key !== 'Escape' || busy || document.querySelector('dialog[open]')) return;
    if (el('schemaModal').classList.contains('show')) el('cancelSchema').click();
    else if (!e.target.matches('input,select') && document.body.classList.contains('doc-focus')) focus.click();
  });
  // Навигация: один набор разделов для дерева, прямых ссылок и мобильного меню.
  const tree = el('docTree');
  for (const group of section.querySelectorAll('optgroup')) {
    const details = document.createElement('details');
    details.innerHTML = '<summary>' + esc(group.label) + '</summary>';
    for (const option of group.children) {
      const link = document.createElement('a');
      link.textContent = option.textContent;
      link.href = '#' + option.value;
      link.onclick = event => {
        event.preventDefault();
        if (picker.open) closePicker();
        if (matchMedia('(max-width:1100px)').matches) tree.hidden = true;
        load(option.value);
      };
      details.append(link);
    }
    if (group.lastElementChild.value === 'due-soon') {
      details.open = true;
      tree.prepend(details);
    } else tree.append(details);
  }
  function highlightTree() {
    for (const link of tree.querySelectorAll('a')) {
      const current = link.hash === '#' + key;
      link.classList.toggle('current', current);
      if (current) link.parentElement.open = true;
    }
  }
  const phone=matchMedia('(max-width:760px)');
  const picker=el('sectionPicker'), query=el('sectionFilter');
  function updatePickerTitle(){
    const toggle=el('treeToggle');
    toggle.textContent=phone.matches?section.selectedOptions[0].textContent+'  ⌄':'☰ Разделы';
    toggle.setAttribute('aria-label',phone.matches?'Выбрать раздел · '+section.title:'Разделы');
  }
  function filterSections(){
    const value=fold(query.value.trim());
    let visible=0;
    for(const group of tree.querySelectorAll('details')){
      const heading=group.querySelector('summary').textContent;
      let count=0;
      for(const row of group.querySelectorAll('a,button')){
        row.hidden=!fold(heading+' '+row.textContent).includes(value);
        if(!row.hidden)count++;
      }
      group.hidden=!count;
      group.open=value?!!count:group.dataset.wasOpen==='true';
      visible+=count;
    }
    el('noSection').hidden=!!visible;
    tree.scrollTop=0;
  }
  function closePicker(){
    if(!picker.contains(tree))return;
    query.value='';filterSections();
    tree.hidden=true;el('docWorkspace').prepend(tree);
    picker.close();
  }
  function arrangePicker(){
    closePicker();
    const host=phone.matches?el('phoneUploads'):el('docActions');
    host.append(el('camera'),el('upload'));
    section.hidden=phone.matches;
    updatePickerTitle();
  }
  picker.querySelector('button').onclick=closePicker;
  picker.oncancel=e=>{e.preventDefault();closePicker();};
  picker.onclick=e=>{if(e.target===picker&&e.clientY<picker.getBoundingClientRect().top)closePicker();};
  query.oninput=filterSections;
  phone.addEventListener('change',arrangePicker);
  arrangePicker();
  tree.hidden = innerWidth <= 1100 || setting('.hideTree', false);
  matchMedia('(max-width:1100px)').addEventListener('change', e => {
    tree.hidden = e.matches || setting('.hideTree',false);
    info.hidden = true;
  });
  el('treeToggle').onclick = () => {
    if (document.body.classList.contains('doc-focus')) focus.click();
    if(phone.matches){
      for(const d of tree.querySelectorAll('details'))d.dataset.wasOpen=String(d.open);
      picker.append(tree);tree.hidden=false;picker.showModal();
      tree.querySelector('.current')?.scrollIntoView({block:'nearest'});
      return;
    }
    tree.hidden = !tree.hidden;
    if (innerWidth > 1100) remember('.hideTree',tree.hidden);
    pinColumns();
  };
  document.addEventListener('click', event => {
    if (!picker.open && innerWidth <= 1100 && !tree.contains(event.target) && !el('treeToggle').contains(event.target)) tree.hidden = true;
  });
  const info = el('docInfo'), bodyInfo = el('infoBody');
  el('closeInfo').onclick = () => { info.hidden = true; pinColumns(); };
  function showDeadlines(rows) {
    search.placeholder = 'Поиск по срокам и записям…';
    content.replaceChildren();
    for (const row of rows) {
      const title = [...section.options].find(o => o.value === row.section)?.textContent || row.section;
      const node = document.createElement('button');
      node.className = 'due-link';
      const dates = Object.entries(row.deadlines).filter(([,flag]) => key === 'due-' + flag)
        .map(([name]) => name + ' · ' + row.data[name]).join(', ');
      node.innerHTML = '<b>' + esc(title) + ' — ' + esc(dates) + '</b><span>' +
        esc(Object.values(row.data).filter(Boolean).join(' · ')) + '</span>';
      node.onclick = async () => {
        await load(row.section);
        const target = entries.find(e => e.row.id === row.id)?.node;
        target?.scrollIntoView({block:'center'});
        target?.classList.add('selected-row');
      };
      entries.push({node, row, text:fold(node.textContent)});
      content.append(node);
    }
  }

  function setupSheet() {
    el('sheetBar').hidden = false;
    el('undoCell').hidden = !edit;
    el('searchColumn').replaceChildren(new Option('Все столбцы',''), ...schema.cols.map(c => new Option(c.name,c.name)));
    el('searchColumn').onchange = () => applyFilter();
    pinned = Math.min(schema.cols.length, Number(setting('.pin.' + key,0)));
    for (const button of content.querySelectorAll('.sort-doc')) button.onclick = () => {
      const i=Number(button.dataset.col);sortTable(i,sortIndex===i?-order:1);content.scrollTop=0;
    };
  }
  function sortTable(i,direction) {
    order=direction;sortIndex=i;
    const name=schema.cols[i].name;
    entries.sort((a,b)=>order*String(a.row.data[name]??'').localeCompare(String(b.row.data[name]??''),'ru',{numeric:true}));
    el('mainTable').tBodies[0].append(...entries.map(e=>e.node));
    for(const button of content.querySelectorAll('.sort-doc')){
      const active=Number(button.dataset.col)===i;
      button.firstElementChild.textContent=!active?'↕':order>0?'↑':'↓';
      button.parentElement.setAttribute('aria-sort',!active?'none':order>0?'ascending':'descending');
    }
  }
  function selectCell(cell) {
    activeCell?.classList.remove('current-cell');
    activeCell = cell;
    cell.classList.add('current-cell');
  }
  const visible = () => entries.filter(e => !e.node.hidden);
  function navigate(event) {
    const cell = event.currentTarget;
    if (event.key === 'z' && (event.ctrlKey || event.metaKey) && edit &&
        event.target.value === String(entries.find(e => e.node === cell.parentElement)?.row.data[cell.dataset.label] ?? '')) {
      event.preventDefault();
      el('undoCell').click();
      return;
    }
    if (event.altKey || event.metaKey || event.ctrlKey) return;
    const offsets = {ArrowUp:[-1,0],ArrowDown:[1,0],ArrowLeft:[0,-1],ArrowRight:[0,1],Tab:[0,event.shiftKey?-1:1]};
    if (!offsets[event.key]) return;
    const input = event.target;
    if (event.key === 'ArrowLeft' && input.selectionStart > 0) return;
    if (event.key === 'ArrowRight' && input.selectionEnd < input.value?.length) return;
    const rows = visible();
    const [dy,dx] = offsets[event.key];
    let y = rows.findIndex(e => e.node === cell.parentElement) + dy;
    let x = cell.cellIndex + dx;
    if (event.key === 'Tab') {
      if (x < 0) { y--; x = schema.cols.length-1; }
      if (x >= schema.cols.length) { y++; x = 0; }
    }
    if (!rows[y] || x < 0 || x >= schema.cols.length) return;
    event.preventDefault();
    const target = rows[y].node.cells[x];
    (target.firstElementChild || target).focus();
    target.firstElementChild?.select();
    target.scrollIntoView({block:'nearest',inline:'nearest'});
  }
  function pinColumns() {
    const table = el('mainTable');
    if (!table) return;
    let offset = 0;
    const widths = [...table.tHead.rows[0].cells].map(th => th.offsetWidth);
    widths.forEach((width,i) => {
      const pin = i < pinned && offset + width < content.clientWidth - 100;
      for (const row of table.rows) {
        row.cells[i].classList.toggle('pinned',pin);
        row.cells[i].style.left = pin ? offset + 'px' : '';
      }
      offset += width;
    });
    el('pinCell').textContent = pinned ? 'Открепить' : 'Закрепить';
  }
  new ResizeObserver(pinColumns).observe(content);
  el('pinCell').title = 'Закрепить столбцы до выбранной ячейки включительно';
  el('pinCell').onclick = () => {
    pinned = pinned ? 0 : (activeCell?.cellIndex || 0) + 1;
    remember('.pin.' + key,pinned);
    pinColumns();
  };
  el('cellHistory').onclick = async () => {
    if (!activeCell) return toast('Сначала выберите ячейку');
    const cell = activeCell;
    const name = cell.dataset.label;
    try {
      const changes = await api('rows/' + cell.parentElement.dataset.id + '/history?field=' + encodeURIComponent(name));
      if (!cell.isConnected || activeCell !== cell) return;
      info.hidden = false;
      bodyInfo.innerHTML = '<h3>История ячейки</h3><b>' + esc(name) + '</b>' +
        (changes.map(c => `<p>${esc(c.author)} · ${esc(c.changed_at)}<br>${esc(c.old || '—')} → ${esc(c.new || '—')}</p>`).join('') || '<p>Изменений пока нет</p>');
    } catch { toast('Не удалось открыть историю','error'); }
  };

  function rememberUndo(changes) {
    undo.push(changes);
    if (undo.length > 30) undo.shift();
    el('undoCell').disabled = false;
  }
  async function applyRange(changes, reverting = false) {
    if (!changes.length || blocked()) return;
    let result;
    const columns = schema.cols.map(c => c.name);
    if (!await action(async () => {
      result = await api(key + '/range','POST',{rows:changes, columns});
    })) return;
    const byId = new Map(result.map(r => [r.id, r]));
    const reverse = [];
    for (const change of changes) {
      if (change.id == null) continue;
      const entry = entries.find(e => e.row.id === change.id);
      if (change.remove) {
        entry.node.remove();
        entries.splice(entries.indexOf(entry),1);
        continue;
      }
      const updated = byId.get(change.id);
      reverse.push({id:change.id, data:change.previous, previous:updated.data});
      entry.row.data = entry.saved = updated.data;
      entry.index();
      columns.forEach((name, i) => {
        const cell = entry.node.cells[i];
        cell.firstChild.value = updated.data[name] ?? '';
        cell.dataset.due = updated.deadlines?.[name] || '';
      });
      byId.delete(change.id);
    }
    for (const row of byId.values()) {
      appendRow(el('mainTable').tBodies[0], row);
      reverse.push({id:row.id, previous:row.data, data:{}, remove});
    }
    if (reverting) undo.pop();
    else rememberUndo(reverse);
    el('undoCell').disabled = !undo.length;
    status.textContent = reverting ? 'Изменение отменено' : 'Диапазон сохранён';
    applyFilter(false);
    pinColumns();
  }
  el('undoCell').onclick = () => applyRange(undo.at(-1), true);

  function readTSV(text) {
    const result = [];
    let line = [], field = '', quoted = false;
    text = text.replace(/\r\n?/g, '\n').replace(/\n$/, '');
    for (let i=0; i<text.length; i++) {
      const c = text[i];
      if (quoted && c === '"' && text[i+1] === '"') { field += '"'; i++; }
      else if (c === '"' && (quoted || !field)) quoted = !quoted;
      else if (!quoted && (c === '\t' || c === '\n')) {
        line.push(field);
        field = '';
        if (c === '\n') { result.push(line); line = []; }
      } else field += c;
    }
    line.push(field);
    result.push(line);
    return result;
  }
  async function paste(event) {
    const text = event.clipboardData.getData('text/plain');
    if (!edit || !/[\n\t]/.test(text)) return;
    event.preventDefault();
    const matrix = readTSV(text);
    const cell = event.currentTarget, x = cell.cellIndex;
    const rows = visible(), y = rows.findIndex(e => e.node === cell.parentElement);
    if (matrix.some(line => x + line.length > schema.cols.length)) return toast('Не хватает столбцов для вставки','error');
    const changes = matrix.map((line,i) => {
      const row = rows[y+i]?.row;
      const values = Object.fromEntries(line.map((value,j) => [schema.cols[x+j].name,value]));
      return {id:row?.id, previous:row?.data, data:{...row?.data,...values}};
    });
    const extra = changes.filter(c => !c.id).length;
    if (await workUI.ask('Вставить диапазон? Строк: ' + matrix.length + '. Будет добавлено: ' + extra +
        (extra && !remove ? '. При отмене новые строки останутся пустыми.' : ''),'Вставить')) applyRange(changes);
  }

  el('excel').onclick = () => exportSheet('xlsx');
  el('exportPdf').onclick = () => exportSheet('pdf');
  async function exportSheet(format) {
    if (blocked()) return;
    const name = key;
    try {
      const response = await fetch(endpoint(name + '/xlsx?pdf=' + (format === 'pdf')), {method:'POST',
        headers:{'Content-Type':'application/json'},body:JSON.stringify(visible().map(e => e.row.id))});
      if (!response.ok) throw Error();
      const a = document.createElement('a');
      a.href = URL.createObjectURL(await response.blob());
      a.download = name + '.' + format;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href),30000);
    } catch {
      if (format === 'pdf' && name === key && await workUI.ask('Экспорт недоступен. Открыть печать для сохранения в PDF?','Открыть печать')) el('printDocs').click();
      else toast('Не удалось выгрузить таблицу','error');
    }
  };
  el('printDocs').onclick = () => {
    if (blocked()) return;
    const print = document.createElement('div');
    print.id = 'printDocsTable';
    print.innerHTML = '<h2>' + esc(section.title) + '</h2><table><thead><tr>' +
      schema.cols.map(c => '<th>' + esc(c.name) + '</th>').join('') + '</tr></thead><tbody>' +
      visible().map(e => '<tr>' + schema.cols.map(c => '<td>' + esc(e.row.data[c.name] ?? '') + '</td>').join('') + '</tr>').join('') +
      '</tbody></table>';
    document.body.append(print);
    window.print();
    print.remove();
  };

  // Папки — метки внутри раздела. Физические пути к сканам не меняются.
  const source = file => '/static/uploads/documents/' + encodeURIComponent(file.filename);
  const state = (file, op, extra = {}) => api('files/' + file.id + '/state','POST',{op,...extra});
  function folders() {
    const bar = el('folderBar');
    bar.replaceChildren();
    bar.hidden = quick.includes(key);
    if (bar.hidden) return;
    tree.querySelector('.tree-folders')?.remove();
    const paths = new Set(['']);
    for (const entry of entries) {
      const parts = entry.row.folder.split('/').filter(Boolean);
      parts.forEach((_,i) => paths.add(parts.slice(0,i+1).join('/')));
    }
    if (!paths.has(folder)) folder = '';
    const branches = document.createElement('div');
    branches.className = 'tree-folders';
    tree.querySelector('.current')?.after(branches);
    for (const path of [...paths].sort((a,b) => a.localeCompare(b,'ru'))) {
      const button = document.createElement('button');
      button.className = 'btn btn-ghost';
      button.textContent = path ? '▸ ' + path : 'Все файлы';
      button.setAttribute('aria-pressed',String(path === folder));
      button.onclick = () => { folder = path; folders(); applyFilter(); };
      bar.append(button);
      if (path) {
        const link = document.createElement('button');
        const parts = path.split('/');
        link.textContent = '↳ ' + parts.at(-1);
        link.style.paddingLeft = Math.min(60, parts.length * 12) + 'px';
        link.title = path;
        link.onclick = () => {if(picker.open)closePicker();button.click();};
        branches.append(link);
      }
    }
    if (selected.size) {
      const merge = document.createElement('button');
      merge.className = 'btn btn-primary';
      merge.textContent = 'Собрать PDF (' + selected.size + ')';
      merge.onclick = async () => {
        if (selected.size > 20) return toast('За один раз можно объединить до 20 фото');
        if (await action(() => api(key + '/combine','POST',[...selected]))) {
          folder = '';
          await load(key);
          toast('PDF создан в порядке выбора фото','success');
        }
      };
      bar.append(merge);
    }
  }

  function decorateFile(entry, src) {
    const {row:file,node,type:kind} = entry;
    const preview = node.querySelector('.file-preview');
    if (kind === 'pdf' && !file.trashed_at) {
      const image = new Image();
      image.alt = 'PDF';
      image.loading = 'lazy';
      image.onerror = () => { preview.textContent = 'PDF'; };
      image.src = endpoint('files/' + file.id + '/preview?thumb=true');
      preview.replaceChildren(image);
    }
    const actions = node.querySelector('.file-actions');
    const details = document.createElement('button');
    details.className = 'btn btn-ghost properties';
    details.textContent = 'Свойства';
    details.onclick = () => properties(file);
    actions.prepend(details);
    if (file.trashed_at) {
      actions.querySelector('.rename')?.remove();
      actions.querySelector('.doc-delete')?.remove();
      if (remove) {
        const restore = document.createElement('button');
        restore.className = 'btn btn-primary restore';
        restore.textContent = 'Восстановить';
        restore.onclick = async () => {
          if (await action(() => state(file,'restore'))) await load(key,true);
        };
        actions.append(restore);
      }
      return;
    }
    preview.onclick = event => {
      event.preventDefault();
      state(file,'open').catch(() => toast('Не удалось обновить недавние','error'));
      if (kind === 'image' || kind === 'pdf') openPreview(file,kind,src);
      else if (/\.(docx|xlsx)$/i.test(file.filename)) openOffice(file, src);
      else properties(file);
    };
    const favorite = document.createElement('button');
    favorite.className = 'favorite';
    function updateStar() {
      favorite.setAttribute('aria-pressed', String(!!file.favorite));
      favorite.title = file.favorite ? 'Убрать из избранного' : 'В избранное';
      favorite.textContent = file.favorite ? '★' : '☆';
    }
    updateStar();
    favorite.onclick = async () => {
      if (!await action(() => state(file,'favorite',{value:!file.favorite}))) return;
      file.favorite = !file.favorite;
      updateStar();
      if (key === 'favorites') await load(key,true);
    };
    node.append(favorite);
    if (kind === 'image' && upload && !quick.includes(key)) {
      const pick = document.createElement('input');
      pick.type = 'checkbox';
      pick.title = 'Включить в PDF';
      pick.setAttribute('aria-label',pick.title);
      pick.className = 'merge-pick';
      pick.onchange = () => {
        if (pick.checked) selected.add(file.id);
        else selected.delete(file.id);
        folders();
      };
      node.append(pick);
    }
  }
  let infoToken = 0;
  async function properties(file) {
    const token = ++infoToken;
    info.hidden = false;
    const origin = [...section.options].find(o => o.value === file.section);
    bodyInfo.innerHTML = `<h3>${esc(file.original_name)}</h3>
      <p>${esc(origin?.parentElement.label)} / ${esc(origin?.textContent)} / ${esc(file.folder)}</p>
      <p>${esc(file.uploaded_by)} · ${esc(file.created_at)}</p>
      <a class="btn btn-ghost" href="${source(file)}" download="${esc(file.original_name)}">Скачать</a>`;
    if (file.trashed_at) {
      const p = document.createElement('p');
      p.textContent = 'Удалил: ' + file.trashed_by + ' · ' + file.trashed_at;
      bodyInfo.append(p);
    } else if (upload) {
      const move = document.createElement('button');
      move.className = 'btn btn-ghost';
      move.textContent = 'Переместить в папку';
      move.onclick = async () => {
        const path = prompt('Путь внутри раздела, например 2026/Апрель. Пустое поле — корень.',file.folder);
        if (path === null) return;
        const dest = path.split('/').map(s => s.trim()).filter(Boolean).join('/');
        if (await action(() => state(file,'folder',{folder:dest}))) {
          folder = dest;
          if (quick.includes(key)) folder = '';
          await load(key);
        }
      };
      const label = document.createElement('label');
      label.className = 'btn btn-primary';
      label.textContent = 'Загрузить новую версию';
      const input = document.createElement('input');
      input.hidden = true;
      input.type = 'file';
      input.accept = el('fileInput').accept;
      input.onchange = async () => {
        if (!input.files.length) return;
        const form = new FormData();
        form.append('file', input.files[0]);
        if (await action(() => api(file.section + '/upload?version_of=' + file.id, 'POST',form))) await load(key,true);
      };
      label.append(input);
      bodyInfo.append(move,label);
    }
    const title = document.createElement('h4');
    title.textContent = 'Версии · ' + file.version;
    bodyInfo.append(title);
    try {
      const versions = await api('files/' + file.id + '/versions');
      if (token !== infoToken || !title.isConnected) return;
      versions.forEach((v,i) => {
        const item = document.createElement('p');
        item.innerHTML = `<a href="${source(v)}" download="${esc(v.original_name)}">№${versions.length-i} · ${esc(v.original_name)}</a><br>${esc(v.uploaded_by)} · ${esc(v.created_at)}`;
        if (upload && !file.trashed_at) {
          const revert = document.createElement('button');
          revert.className = 'btn btn-ghost';
          revert.textContent = 'Сделать текущей';
          revert.onclick = async () => {
            if (await workUI.ask('Вернуть эту версию? Текущая останется в истории.','Вернуть') &&
                await action(() => state(file,'revert',{version:v.id}))) await load(key,true);
          };
          item.append(revert);
        }
        bodyInfo.append(item);
      });
    } catch { toast('Не удалось получить версии','error'); }
  }

  const previewDialog = el('docPreview'), area = el('previewArea');
  let previewRevision = 0;
  previewDialog.onclose = () => { previewRevision++; area.replaceChildren(); };
  el('closePreview').onclick = () => previewDialog.close();
  async function openOffice(file, src) {
    const rev = ++previewRevision;
    for (const id of ['prevPdf','nextPdf','pdfCount','zoomIn','zoomOut','rotate']) el(id).hidden = true;
    el('previewName').textContent = file.original_name;
    area.textContent = 'Загрузка…';
    previewDialog.showModal();
    try {
      const result = await api('files/' + file.id + '/text');
      if (rev !== previewRevision) return;
      const text = document.createElement('pre');
      text.textContent = 'Фрагмент без форматирования\n\n' + result.text;
      area.replaceChildren(text);
    } catch {
      if (rev === previewRevision) area.innerHTML = `<a class="btn btn-ghost" download="${esc(file.original_name)}" href="${src}">Скачать оригинал</a>`;
    }
  }
  async function openPreview(file, kind, src) {
    let zoom = 1, angle = 0;
    el('previewName').textContent = file.original_name;
    previewDialog.showModal();
    const canvas = document.createElement('canvas');
    const image = new Image();
    function draw() {
      if (!image.naturalWidth) return;
      const swapped = angle % 180 !== 0;
      const w = swapped ? image.naturalHeight : image.naturalWidth;
      const h = swapped ? image.naturalWidth : image.naturalHeight;
      const scale = Math.min(1,2400/Math.max(w,h));
      canvas.width = w * scale;
      canvas.height = h * scale;
      const ctx = canvas.getContext('2d');
      ctx.translate(canvas.width/2, canvas.height/2);
      ctx.rotate(angle * Math.PI / 180);
      ctx.scale(scale,scale);
      ctx.drawImage(image,-image.naturalWidth/2,-image.naturalHeight/2);
      canvas.style.width = Math.min(area.clientWidth-12,(area.clientHeight-12)*w/h) * zoom + 'px';
    }
    el('zoomIn').onclick = () => { zoom = Math.min(5,zoom*1.25); draw(); };
    el('zoomOut').onclick = () => { zoom = Math.max(.25,zoom/1.25); draw(); };
    el('rotate').onclick = () => { angle += 90; draw(); };
    async function render(page) {
      const rev = ++previewRevision;
      area.textContent = 'Загрузка…';
      for (const id of ['prevPdf','nextPdf','pdfCount']) el(id).hidden = true;
      for (const id of ['zoomIn','zoomOut','rotate']) el(id).hidden = false;
      let url = src;
      try {
        if (kind === 'pdf') {
          const result = await fetch(endpoint('files/' + file.id + '/preview?page=' + page));
          if (!result.ok) throw Error();
          const blob = await result.blob();
          if (rev !== previewRevision) return;
          url = URL.createObjectURL(blob);
          const pages = Number(result.headers.get('X-Pages'));
          el('pdfCount').textContent = (page + 1) + ' / ' + pages;
          el('prevPdf').hidden = !page;
          el('nextPdf').hidden = page+1 >= pages;
          el('pdfCount').hidden = false;
          el('prevPdf').onclick = () => render(page-1);
          el('nextPdf').onclick = () => render(page+1);
        }
        image.src = url;
        await image.decode();
        if (rev !== previewRevision) return;
        area.replaceChildren(canvas);
        area.scrollTop = area.scrollLeft = 0;
        draw();
      } catch {
        if (rev !== previewRevision) return;
        for (const id of ['zoomIn','zoomOut','rotate']) el(id).hidden = true;
        area.innerHTML = kind === 'pdf' ? `<iframe title="PDF" src="${src}"></iframe>` : 'Изображение недоступно';
      } finally { if (url !== src) URL.revokeObjectURL(url); }
    }
    await render(0);
  }
  load(location.hash.slice(1)||savedDocs.key||section.value);
});
