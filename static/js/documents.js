document.addEventListener('DOMContentLoaded', () => {
  const el = id => document.getElementById(id);
  const permissions = document.body.dataset;
  const edit = permissions.edit === 'true';
  const upload = permissions.upload === 'true';
  const remove = permissions.delete === 'true';
  const section = el('docSection'), search = el('docSearch'), type = el('fileType');
  const content = el('mainContent'), status = el('saveState');
  const pref = 'documents.' + permissions.account;
  let key, schema, entries = [], revision = 0, busy = false;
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
    if (!response.ok) throw Error();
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
      entry.node.hidden = !entry.text.includes(q) || !!(type.value && type.value !== entry.type);
      if (!entry.node.hidden) count++;
    }
    el('docCount').textContent = (schema.type === 'table' ? 'Строк' : 'Файлов') + ': ' + count + ' из ' + entries.length;
    el('emptyDoc').hidden = count > 0;
    el('emptyDoc').textContent = entries.length ? 'Ничего не найдено' :
      schema.type === 'table' ? 'В таблице пока нет строк' : 'Файлы ещё не загружены';
    if (reset) content.scrollTop = 0;
  }
  search.oninput = type.onchange = () => applyFilter();

  async function load(next, keep = false) {
    if (blocked()) {
      section.value = key;
      history.replaceState(null, '', '#' + key);
      return;
    }
    section.value = next;
    if (!section.value) section.value = 'vto_8';
    key = section.value;
    history.replaceState(null, '', '#' + key);
    const token = ++revision;
    document.title = section.selectedOptions[0].textContent + ' · Документы';
    search.disabled = true;
    const group = section.selectedOptions[0].parentElement.label;
    el('docGroup').textContent = group;
    section.title = group + ' · ' + section.selectedOptions[0].textContent;
    if (!keep) search.value = type.value = '';
    entries = [];
    schema = null;
    status.textContent = el('docCount').textContent = '';
    for (const id of ['addRow','editSchema','upload','camera','resetWidths','docView','fileType']) el(id).hidden = true;
    content.innerHTML = '<div class="empty-state">Загрузка…</div>';
    content.scrollLeft = content.scrollTop = 0;
    try {
      const schemas = await api('schema');
      if (token !== revision) return;
      const config = schemas[key];
      const table = config.type === 'table';
      const data = await api(key + (table ? '/rows' : '/files'));
      if (token !== revision) return;
      schema = config;
      search.disabled = false;
      search.placeholder = table ? 'Поиск по таблице…' : 'Название файла, автор или дата…';
      el('addRow').hidden = el('editSchema').hidden = !table || !edit;
      el('upload').hidden = el('camera').hidden = table || !upload;
      type.hidden = el('docView').hidden = table;
      if (table) showTable(data);
      else showFiles(data);
      content.insertAdjacentHTML('beforeend', '<div id="emptyDoc" class="empty-state"></div>');
      applyFilter();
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
      return `<th style="width:${width};min-width:${width}">${esc(col.name)}
        <span class="resizer" data-index="${i}" title="Изменить ширину только для себя"></span></th>`;
    });
    content.innerHTML = `<table class="doc-table" id="mainTable"><thead><tr>${headers.join('')}
      ${remove ? '<th class="delete-col" aria-label="Удаление"></th>' : ''}</tr></thead><tbody></tbody></table>`;
    const body = el('mainTable').tBodies[0];
    for (const row of rows) appendRow(body, row);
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
    const entry = {node, row, text:''};
    entries.push(entry);
    function index() {
      entry.text = schema.cols.map(col => fold(row.data[col.name])).join(' ');
    }
    index();
    for (const col of schema.cols) {
      const cell = node.insertCell();
      cell.dataset.label = col.name;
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
        row.data = {...row.data, [col.name]:input.value};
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
        await api('rows/' + id, 'PATCH', {data});
        if (entry.row.data === data) dirty.delete(entry);
      }
      status.textContent = 'Сохранено';
      if (search.value && !content.contains(document.activeElement)) applyFilter(false);
    } catch {
      status.textContent = 'Есть несохранённые изменения';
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
    catch { toast('Операция не выполнена. Повторите попытку', 'error'); return false; }
    finally {
      busy = false;
      section.disabled = false;
      content.inert = el('docActions').inert = el('schemaModal').inert = false;
    }
  }
  el('addRow').onclick = async () => {
    let result;
    if (!await action(async () => { result = await api(key + '/rows','POST',{data:{}}); })) return;
    appendRow(el('mainTable').tBodies[0], {id:result.id, data:{}});
    search.value = '';
    applyFilter(false);
    const input = entries.at(-1).node.querySelector('input');
    input.scrollIntoView({block:'center'});
    input.focus();
  };
  async function deleteEntry(entry, path, question) {
    if (!confirm(question)) return;
    if (!await action(() => api(path + '/' + entry.row.id, 'DELETE'))) return;
    entry.node.remove();
    entries.splice(entries.indexOf(entry), 1);
    applyFilter(false);
    toast('Удалено', 'success');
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
    content.innerHTML = (upload ? '<div class="upload-zone">Перетащите файлы сюда · Фото, PDF, Word, Excel</div>' : '') +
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
      if (upload) node.querySelector('.rename').onclick = async () => {
        const name = prompt('Введите новое имя файла', file.original_name)?.trim();
        if (!name || name === file.original_name) return;
        if (await action(() => api('files/' + file.id + '/rename','PATCH',{name}))) {
          setName(name);
          applyFilter(false);
        }
      };
      if (remove) node.querySelector('.doc-delete').onclick = () =>
        deleteEntry(entry, 'files', 'Удалить файл «' + file.original_name + '»?');
      entries.push(entry);
      el('filesGrid').append(node);
    }
  }

  async function uploadFiles(files) {
    if (!upload || !files.length || !schema || schema.type === 'table' || blocked()) return;
    const target = key;
    const failed = [];
    await action(async () => {
      for (const [i,file] of files.entries()) {
        status.textContent = 'Загрузка ' + (i + 1) + ' из ' + files.length;
        const data = new FormData();
        data.append('file', file);
        try { await api(target + '/upload','POST', data); }
        catch { failed.push(file.name); }
      }
    });
    const count = files.length - failed.length;
    if (failed.length) toast('Не загружено: ' + esc(failed.join(', ')), 'error');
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
    el('schemaModal').classList.add('show');
  };
  el('newColumn').onclick = () => column().firstChild.focus();
  el('cancelSchema').onclick = () => el('schemaModal').classList.remove('show');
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
    if (deleted.length && !confirm('Удалить столбцы со всеми их данными?\n' + deleted.map(c => c.name).join(', '))) return;
    if (await action(() => api(key + '/schema', 'POST', {schema:cols}))) {
      el('cancelSchema').click();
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
    if (e.key !== 'Escape' || busy) return;
    if (el('schemaModal').classList.contains('show')) el('cancelSchema').click();
    else if (!e.target.matches('input,select') && document.body.classList.contains('doc-focus')) focus.click();
  });
  load(location.hash.slice(1));
});
