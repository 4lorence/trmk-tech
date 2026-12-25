(() => {
  const $ = id => document.getElementById(id);
  const manage = document.body.dataset.manage === '1';
  const form = $('printerForm'), editor = $('printerEditor');
  let current = null;
  async function api(path = '', options = {}) {
    const response = await fetch('/api/printers' + path, options);
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(typeof data.detail === 'string' ? data.detail : 'Ошибка запроса');
    }
    return response.json();
  }
  function open(p) {
    current = p;
    form.reset();
    $('editorError').textContent = '';
    if (p) for (const k of ['name','model','host','serial']) form.elements[k].value = p[k];
    form.elements.enabled.checked = p ? !!p.enabled : true;
    $('accessHint').textContent = p && p.has_access_code ? 'Код сохранён. Оставьте поле пустым, чтобы не менять его.' : 'Код можно указать позже.';
    editor.showModal();
  }
  function node(tag, value, cls) {
    const el = document.createElement(tag);
    el.textContent = value;
    if (cls) el.className = cls;
    return el;
  }
  async function load() {
    try {
      const items = await api();
      $('printerError').textContent = '';
      const gallery = $('gallery');
      gallery.replaceChildren();
      if (!items.length) gallery.append(node('div','Принтеры пока не добавлены','empty-models'));
      for (const p of items) {
        const card = node('article','','model-card');
        const body = node('div','','caption');
        body.append(node('strong',p.name),node('p',p.model+' · '+p.host),node('small',p.serial),node('p',p.enabled?'Ожидает подключения':'Мониторинг отключён'));
        if (manage) {
          const actions = node('div','','actions');
          const edit = node('button','Изменить','btn');
          edit.onclick = () => open(p);
          const del = node('button','Удалить','btn');
          del.onclick = async () => {
            if (!confirm('Удалить принтер «'+p.name+'»?')) return;
            del.disabled = true;
            try { await api('/'+p.id,{method:'DELETE'}); await load(); }
            catch(e) { $('printerError').textContent=e.message; }
            finally { del.disabled=false; }
          };
          actions.append(edit,del); body.append(actions);
        }
        card.append(body); gallery.append(card);
      }
    } catch(e) { $('printerError').textContent=e.message; }
  }
  const discover = $('discoverPrinters');
  discover.hidden = !manage;
  discover.onclick = async () => {
    const results = $('discoveryResults');
    discover.disabled = true;
    results.textContent = 'Поиск принтеров в локальной сети…';
    try {
      const found = await api('/discover', {method:'POST'});
      results.replaceChildren(node('h2','Результаты поиска'));
      if (!found.length) results.append(node('p','Новые принтеры не обнаружены. Можно добавить вручную.'));
      for (const p of found) {
        const row = node('div','','actions');
        row.append(node('p',p.name+' · '+p.host+' · '+(p.serial||'Серийный номер не получен')));
        const add = node('button','Добавить','btn');
        add.onclick = () => {
          open(null);
          for (const k of ['name','model','host','serial']) form.elements[k].value = p[k] || '';
        };
        row.append(add); results.append(row);
      }
    } catch(e) { results.textContent=e.message; }
    finally { discover.disabled=false; }
  };
  $('addPrinter').hidden = !manage;
  $('addPrinter').onclick = () => open(null);
  $('cancelPrinter').onclick = () => editor.close();
  form.onsubmit = async e => {
    e.preventDefault();
    if (!manage) return;
    const submit = form.querySelector('[type=submit]');
    submit.disabled=true;
    const data = Object.fromEntries(new FormData(form));
    data.enabled=form.elements.enabled.checked;
    try {
      await api(current?'/'+current.id:'',{method:current?'PUT':'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
      editor.close(); await load();
    } catch(e) { $('editorError').textContent=e.message; }
    finally { submit.disabled=false; }
  };
  load();
})();
