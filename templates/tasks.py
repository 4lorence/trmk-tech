"""Шаблон страницы Задачи."""

from templates.shared import ICONS

TASKS_HTML = r"""<!DOCTYPE html>
<html lang="ru"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<meta name="theme-color" content="#09090b"><title>Задачи</title>
<script>__THEME_INIT__</script>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:var(--font-sans);color:var(--text-primary);background:var(--bg-base);padding:20px 14px 80px;}
.wrap{max-width:900px;margin:0 auto;display:flex;flex-direction:column;gap:16px}
.header{display:flex;align-items:center;gap:12px;padding:12px 16px}
.logo{width:36px;height:36px;border-radius:var(--radius-sm);background:var(--surface-1);display:flex;align-items:center;justify-content:center;font-size:18px;}
h1{font-size:15px;font-weight:600;letter-spacing:-.02em;}
.status{font-size:12px;color:var(--text-secondary);margin-top:2px;display:flex;align-items:center;gap:6px}
.dot{width:6px;height:6px;border-radius:50%;}

.tabs {display: flex; gap: 4px; padding: 4px; background: var(--surface-1); border-radius: var(--radius-md); overflow-x: auto; margin-bottom: 16px;}
.tab-btn {flex: 1; padding: 10px; border-radius: var(--radius-sm); border: none; font-family: inherit; font-size: 13px; font-weight: 500; color: var(--text-secondary); background: transparent; cursor: pointer; transition: 0.15s; display: flex; align-items: center; justify-content: center; gap: 8px; white-space: nowrap;}
.tasks-page[data-assign=false] #tabBtnStats {display:none}
.tab-btn:hover { color: var(--text-primary); }
.tab-btn.active { background: var(--surface-2); color: var(--text-primary); font-weight: 600;}
.tab-content { display: none; flex-direction: column; gap: 12px; }
.tab-content.active { display: flex; animation: fadeIn 0.2s ease-out; }
@keyframes fadeIn { from { opacity: 0; transform: translateY(4px); } to { opacity: 1; transform: translateY(0); } }

.task-list { display: flex; flex-direction: column; gap: 12px; }

.task-card { 
  background: var(--surface-0); 
  border: 1px solid var(--border-color); 
  border-radius: var(--radius-md); 
  padding: 16px; 
  display: flex; 
  flex-direction: column; 
  gap: 12px; 
  transition: 0.15s; 
  position: relative;
}
.task-card.done { opacity: 0.6; background: var(--surface-1); }
.task-card:hover { border-color: var(--text-muted); }

.task-card.assigned-to-me { border-left: 4px solid var(--accent); }

/* Стили для просроченных задач */
.task-card.overdue { border-color: rgba(239,68,68,0.4); }
.task-card.overdue.assigned-to-me { border-left-color: var(--danger); }
.badge-overdue { background: rgba(239,68,68,0.15); color: #f87171; border: 1px solid rgba(239,68,68,0.3); padding: 2px 6px; border-radius: 4px; font-size: 10px; font-weight: 700; letter-spacing: 0.5px; }

.task-header { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; }
.task-title { font-size: 14px; font-weight: 600; color: var(--text-primary); }
.task-card.done .task-title { text-decoration: line-through; color: var(--text-secondary); }
.task-desc { font-size: 13px; color: var(--text-secondary); white-space: pre-wrap; }
.task-meta { display: flex; gap: 12px; flex-wrap: wrap; font-size: 11px; color: var(--text-muted); align-items: center;}
.task-meta span { display: flex; align-items: center; gap: 4px; }
.task-meta strong { color: var(--text-primary); font-weight: 500; }

.status-badge { padding: 4px 8px; border-radius: 4px; font-size: 11px; font-weight: 600; border: 1px solid transparent; cursor: pointer; transition: 0.15s; }
.status-todo { background: rgba(239,68,68,0.1); color: #f87171; border-color: rgba(239,68,68,0.2); }
.status-progress { background: rgba(245,158,11,0.1); color: #fbbf24; border-color: rgba(245,158,11,0.2); }
.status-done { background: rgba(16,185,129,0.1); color: #34d399; border-color: rgba(16,185,129,0.2); }
.status-badge:hover { opacity: 0.8; }

.note-box { background: var(--surface-1); border-radius: var(--radius-sm); padding: 12px; margin-top: 8px; border: 1px dashed var(--border-color); }
.note-box label { font-size: 11px; text-transform: uppercase; color: var(--text-muted); font-weight: 600; margin-bottom: 6px; display: block; }
.note-box textarea { width: 100%; background: transparent; border: none; color: var(--text-primary); font-family: inherit; font-size: 13px; resize: vertical; outline: none; min-height: 40px; }

/* Таблица сводки */
.stats-table { width: 100%; border-collapse: collapse; font-size: 13px; background: var(--surface-0); border-radius: var(--radius-md); overflow: hidden; border: 1px solid var(--border-color); }
.stats-table th, .stats-table td { padding: 12px 16px; text-align: left; border-bottom: 1px solid var(--border-color); }
.stats-table th { background: var(--surface-1); font-weight: 600; font-size: 11px; text-transform: uppercase; color: var(--text-secondary); }
.stats-table tr:last-child td { border-bottom: none; }
.stats-table tr:hover td { background: var(--surface-1); }
.stats-table .num { font-family: var(--font-mono); font-weight: 600; text-align: center; }
.text-success { color: var(--success); }
.text-warning { color: var(--warning); }
.text-danger { color: var(--danger); }

.empty-state { text-align: center; color: var(--text-muted); padding: 40px; font-size: 13px; }

@media(max-width:760px){
  body{padding:10px 10px calc(80px + env(safe-area-inset-bottom, 0px));}
  .wrap{gap:12px;}
  .header{padding:10px 12px;gap:8px;}
  h1{font-size:14px;}
  .task-card { padding: 14px; }
  .stats-table th, .stats-table td { padding: 10px 8px; font-size: 12px; }
}
__DRAWER_CSS__
</style>
</head>
<body class="tasks-page" data-assign="__CAN_ASSIGN__">
__DRAWER_HTML__
<div class="toasts" id="toasts"></div>
<div class="wrap" role="main">
  <div class="glass header">
    <button class="burger" onclick="toggleDrawer()">☰</button>
    <div class="logo">✅</div>
    <div>
      <h1>Задачи</h1>
      <div class="status">__STATUS_HTML__</div>
    </div>
  </div>

  <div>
    <div class="tabs">
      <button class="tab-btn active" id="tabBtnTasks" onclick="switchTab('tasks')">""" + ICONS["tasks"] + r""" Мои задачи</button>
      <button class="tab-btn" id="tabBtnStats" onclick="switchTab('stats')">""" + ICONS["stats"] + r""" Сводка по сотрудникам</button>
    </div>
    
    <div id="tab-tasks" class="tab-content active">
      <div class="ux-tools">
        <input id="taskSearch" type="search" class="search" placeholder="Поиск задач…" aria-label="Поиск задач">
        <select id="taskFilter" class="select" aria-label="Статус задачи"><option value="">Все статусы</option><option value="todo">К выполнению</option><option value="progress">В работе</option><option value="done">Выполнено</option></select>
        <button id="taskReset" class="btn btn-ghost" hidden>Сбросить</button>
        <span id="taskCount" role="status"></span>
      </div>
      <div id="taskEmpty" class="empty-state" hidden></div>
      <div id="taskList" class="task-list">
        <div class="skeleton-card">
          <div class="skeleton skeleton-title" style="width: 40%"></div>
          <div class="skeleton skeleton-text" style="width: 80%"></div>
        </div>
      </div>
    </div>
    
    <div id="tab-stats" class="tab-content">
      <div id="statsContainer"></div>
    </div>
  </div>
</div>

<button class="fab" onclick="openTaskModal()" title="Новая задача" aria-label="Новая задача">+</button>

<div id="taskModal" class="modal-overlay editor-sheet" onclick="if(event.target===this)closeTaskModal()">
  <div class="modal" role="dialog" aria-modal="true" aria-labelledby="taskModalTitle">
    <div class="sheet-heading"><h3 id="taskModalTitle">Новая задача</h3><button type="button" class="sheet-x" aria-label="Закрыть">×</button></div>
    <div class="sheet-scroll">
      <div class="modal-field">
        <label>Заголовок *</label>
        <input type="text" id="taskTitle" class="input" placeholder="Что нужно сделать?" required>
      </div>
      <div class="modal-field">
        <label>Описание</label>
        <textarea id="taskDesc" class="input" rows="3" placeholder="Детали задачи..."></textarea>
      </div>
      <div id="assignBox" style="display:none">
        <div class="modal-row-2">
          <div class="modal-field">
            <label>Кому назначить?</label>
            <select id="taskAssign" class="select"></select>
            <small id="assignError" role="alert" style="color:var(--danger)"></small>
          </div>
          <div class="modal-field">
            <label>Срок выполнения</label>
            <input type="date" id="taskDue" class="input">
          </div>
        </div>
      </div>
    </div>
    <div class="modal-btns">
      <button class="btn btn-ghost" onclick="closeTaskModal()">Отмена</button>
      <button class="btn btn-primary" id="taskSubmit" onclick="submitTask()">Создать</button>
    </div>
  </div>
</div>



<script>
const CAN_ASSIGN = __CAN_ASSIGN__;
const CURRENT_USER = __CURRENT_USER__;
const taskAssign = document.getElementById('taskAssign');
const assignError = document.getElementById('assignError');

function showAssignees(choices, choose=false) {
  taskAssign.replaceChildren(new Option('Себе ('+CURRENT_USER+')',CURRENT_USER));
  for (const [name,id] of choices) {
    if (name===CURRENT_USER) continue;
    const option=new Option(name,name);
    option.dataset.uid=id;
    taskAssign.add(option);
  }
  if (choose) {
    const prompt=new Option('Выберите исполнителя','');
    prompt.disabled=true;
    taskAssign.prepend(prompt);
    taskAssign.selectedIndex=0;
  }
}
if (CAN_ASSIGN) {
  document.getElementById('assignBox').style.display = 'block';
  showAssignees(__USERS_LIST__);
  taskAssign.onchange=()=>{assignError.textContent='';};
}

function switchTab(tab) {
  document.getElementById('tabBtnTasks').classList.toggle('active', tab === 'tasks');
  document.getElementById('tabBtnStats').classList.toggle('active', tab === 'stats');
  document.getElementById('tab-tasks').classList.toggle('active', tab === 'tasks');
  document.getElementById('tab-stats').classList.toggle('active', tab === 'stats');
  
  return tab==='tasks'?loadTasks():loadStats();
}

let taskLoad=0;
const taskFields=['taskSearch','taskFilter'];
const taskNotes=new Map(), displayedNotes=new Map();
const taskWrites=new Set();
function filterTasks(){
  const q=document.getElementById('taskSearch').value.trim().toLocaleLowerCase('ru').replaceAll('ё','е'),
    status=document.getElementById('taskFilter').value;
  const cards=[...document.querySelectorAll('#taskList .task-card')];
  let count=0;
  for(const card of cards){
    card.hidden=!!(status&&card.dataset.status!==status)||!card.dataset.search.toLocaleLowerCase('ru').replaceAll('ё','е').includes(q);
    if(!card.hidden)count++;
  }
  const empty=document.getElementById('taskEmpty');
  empty.hidden=!!count||!cards.length;
  empty.textContent='Не найдено. Измените поиск или сбросьте фильтры.';
  const counter=document.getElementById('taskCount');
  counter.textContent=cards.length?'Найдено '+count+' из '+cards.length:'';
  workUI.filters(taskFields,document.getElementById('taskReset'),!!(q||status),counter);
}
function retryTasks(container,message,fn){
  const box=document.createElement('div');box.className='empty-state';
  box.textContent=message+' ';
  const button=document.createElement('button');button.className='btn';button.textContent='Повторить';button.onclick=fn;
  box.append(button);container.replaceChildren(box);
}
async function loadTasks() {
  const container = document.getElementById('taskList');
  const token=++taskLoad;
  try {
    const r = await fetch(`/api/tasks`);
    if(!r.ok)throw Error();
    const tasks = await r.json();
    if(token!==taskLoad)return;
    const drafts=new Map([...container.querySelectorAll('textarea[data-task-note]')].filter(n=>n.value!==n.dataset.saved||taskNotes.has(n.dataset.taskNote)||document.activeElement===n).map(n=>[n.dataset.taskNote,n]));
    
    displayedNotes.clear();
    for(const t of tasks)displayedNotes.set(t.id,t.user_note||'');
    if (tasks.length === 0) {
      container.innerHTML = `<div class="ui-empty"><strong>У вас пока нет задач</strong>
        <span>${CAN_ASSIGN?'Здесь будут задачи, которые вы создали или получили.':'Здесь будут назначенные вам задачи.'}</span>
        <button type="button" class="btn btn-primary" onclick="openTaskModal()">Создать задачу</button></div>`;
      filterTasks();
      return;
    }
    
    container.innerHTML = tasks.map(t => renderTask(t)).join('');
    for(const n of container.querySelectorAll('textarea[data-task-note]')){
      const old=drafts.get(n.dataset.taskNote);
      if(old)n.replaceWith(old);else n.dataset.saved=n.value;
    }
    filterTasks();
  } catch(e) {
    if(token===taskLoad){
      if(container.querySelector(".task-card"))toast("Не удалось обновить задачи. Список сохранён.","error");
      else retryTasks(container,"Не удалось загрузить задачи.",loadTasks);
    }
  }
}

function renderTask(t) {
  const isDone = t.status === 'done';
  const isMyTask = t.assigned_to === CURRENT_USER;
  const isAssignedByMe = t.created_by === CURRENT_USER && t.assigned_to !== CURRENT_USER;
  
  const assignedToMeClass = (isMyTask && t.created_by !== CURRENT_USER) ? 'assigned-to-me' : '';
  
  // Проверка на просрочку
  const today = new Date().toISOString().split('T')[0];
  const isOverdue = !isDone && t.due_date && t.due_date < today;
  const overdueClass = isOverdue ? 'overdue' : '';
  
  const statusClass = t.status === 'done' ? 'status-done' : t.status === 'progress' ? 'status-progress' : 'status-todo';
  const statusText = t.status === 'done' ? 'Выполнено' : t.status === 'progress' ? 'В работе' : 'К выполнению';
  
  let dueHtml = '';
  if (t.due_date) {
    dueHtml = `<span style="${isOverdue ? 'color:var(--danger);font-weight:600' : ''}">Срок: <strong>${esc(t.due_date)}</strong></span>`;
  }
  
  let overdueBadge = isOverdue ? `<span class="badge-overdue">ПРОСРОЧЕНО</span>` : '';

  let authorHtml = '';
  if (isAssignedByMe) {
    authorHtml = `<span class="chip chip-med">Кому: ${esc(t.assigned_to)}</span>`;
  } else if (isMyTask && t.created_by !== CURRENT_USER) {
    authorHtml = `<span class="chip chip-high">От: ${esc(t.created_by)}</span>`;
  }
  
  let noteHtml = '';
  if (isMyTask) {
    noteHtml = `
      <div class="note-box">
        <label>Мое примечание (видит руководитель)</label>
        <textarea data-task-note="${t.id}" onblur="saveNote(${t.id}, this)" placeholder="Добавить комментарий...">${esc(t.user_note)}</textarea>
      </div>
    `;
  } else {
    if (t.user_note) {
      noteHtml = `
        <div class="note-box" style="border-style:solid;border-color:var(--accent);background:rgba(99,102,241,0.05)">
          <label style="color:var(--accent)">Примечание исполнителя</label>
          <div style="font-size:13px;color:var(--text-primary);white-space:pre-wrap">${esc(t.user_note)}</div>
        </div>
      `;
    }
  }

  let statusHtml = '';
  if (isMyTask) {
    statusHtml = `
      <div style="display:flex;justify-content:flex-start;gap:8px;flex-wrap:wrap;margin-top:4px">
        <button class="status-badge status-todo" onclick="setStatus(${t.id}, 'todo')" aria-pressed="${t.status==='todo'}">К выполнению</button>
        <button class="status-badge status-progress" onclick="setStatus(${t.id}, 'progress')" aria-pressed="${t.status==='progress'}">В работе</button>
        <button class="status-badge status-done" onclick="setStatus(${t.id}, 'done')" aria-pressed="${t.status==='done'}">Выполнено</button>
      </div>
    `;
  } else {
    statusHtml = `<div style="margin-top:4px"><span class="status-badge ${statusClass}" style="cursor:default">${statusText}</span></div>`;
  }

  return `
    <div data-task-id="${t.id}" data-status="${esc(t.status)}" data-search="${esc([t.title,t.description,t.created_by,t.assigned_to].join(" "))}" class="task-card ${isDone ? 'done' : ''} ${assignedToMeClass} ${overdueClass}">
      <div class="task-header">
        <div style="flex:1">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <div class="task-title">${esc(t.title)}</div>
            ${overdueBadge}
          </div>
          ${t.description ? `<div class="task-desc" style="margin-top:6px">${esc(t.description)}</div>` : ''}
        </div>
        <button class="btn btn-ghost btn-sm" style="color:var(--danger);flex-shrink:0" onclick="deleteTask(${t.id})">✕</button>
      </div>
      
      <div class="task-meta">
        ${authorHtml}
        ${dueHtml}
        <span>🕒 ${esc(t.created_at)}</span>
      </div>
      
      ${statusHtml}
      ${noteHtml}
    </div>
  `;
}

// --- Статистика ---
async function loadStats() {
  const container = document.getElementById('statsContainer');
  container.innerHTML = `<div class="skeleton skeleton-row" style="height: 100px;"></div>`;

  try {
    const r = await fetch('/api/tasks/stats');
    if(!r.ok)throw Error();
    const stats = await r.json();
    
    if (stats.length === 0) {
      container.innerHTML = `<div class="empty-state">Сотрудникам пока не назначали задач</div>`;
      return;
    }
    
    let html = `<div style="overflow-x:auto;">
      <table class="stats-table">
        <thead>
          <tr>
            <th>Сотрудник</th>
            <th style="text-align:center">Всего</th>
            <th style="text-align:center">Новые</th>
            <th style="text-align:center">В работе</th>
            <th style="text-align:center">Выполнено</th>
            <th style="text-align:center">Просрочено</th>
          </tr>
        </thead>
        <tbody>`;
        
    stats.forEach(s => {
      html += `<tr>
        <td style="font-weight:600;">${esc(s.username)}</td>
        <td class="num" data-label="Всего">${s.total}</td>
        <td class="num" data-label="Новые">${s.todo}</td>
        <td class="num text-warning" data-label="В работе">${s.progress}</td>
        <td class="num text-success" data-label="Выполнено">${s.done}</td>
        <td class="num ${s.overdue?'text-danger':''}" data-label="Просрочено">${s.overdue}</td>
      </tr>`;
    });
    
    html += `</tbody></table></div><p class="stats-caption">Просроченные уже учтены в новых задачах и задачах в работе.</p>`;
    container.innerHTML = html;
  } catch(e) {
    retryTasks(container,"Не удалось загрузить статистику.",loadStats);
  }
}

async function setStatus(id, status) {
  if(taskWrites.has(id))return;
  taskWrites.add(id);
  const card=document.querySelector('[data-task-id="'+id+'"]');
  const buttons=[...card.querySelectorAll('button.status-badge')];
  buttons.forEach(b=>b.disabled=true);
  try {
    const r = await fetch(`/api/tasks/${id}`, {
      method: 'PATCH', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({status})
    });
    if (!r.ok) throw new Error();
    await loadTasks();
  } catch(e) { toast('Не удалось изменить статус. Повторите попытку.', 'error'); }
  finally{taskWrites.delete(id);buttons.forEach(b=>b.disabled=false);}
}

async function saveNote(id, field) {
  const key=String(id);
  if(!field||field.dataset.saved===field.value||taskNotes.has(key))return;
  taskNotes.set(key,true);field.setAttribute('aria-busy','true');
  try {
    // If the user types again during the request, save the latest text next.
    while(field.dataset.saved!==field.value){
      const draft=field.value, note=draft.trim();
      const r=await fetch('/api/tasks/'+id,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({user_note:note,previous_note:field.dataset.saved})});
      if(r.status===409){
        const {detail:{current}}=await r.json();
        if(field.value!==draft)continue;
        const choice=await workUI.compare('Примечание',draft,current);
        if(choice==='cancel')return;
        field.dataset.saved=current;
        if(choice==='current'){field.value=current;return;}
        continue;
      }
      if(!r.ok)throw Error();
      field.dataset.saved=note;
      if(field.value===draft)field.value=note;
    }
    toast('Примечание сохранено','success');
  }catch{toast('Примечание не сохранено. Выделите поле и выйдите из него для повторной попытки.','error');}
  finally{taskNotes.delete(key);field.removeAttribute('aria-busy');}
}
window.addEventListener('beforeunload',event=>{
  if(taskNotes.size||[...document.querySelectorAll('textarea[data-task-note]')].some(f=>f.value!==f.dataset.saved)){
    event.preventDefault();event.returnValue='';
  }
});
async function deleteTask(id) {
  const card=document.querySelector('[data-task-id="'+id+'"]');
  if(!card)return;
  const note=card.querySelector('textarea[data-task-note]');
  if(taskNotes.has(String(id))||taskWrites.has(id)||note&&note.value!==note.dataset.saved){
    toast('Дождитесь сохранения изменений перед удалением.','error');return;
  }
  const previous={status:card.dataset.status,user_note:note?note.dataset.saved:displayedNotes.get(id)};
  if (!await workUI.ask('Удалить задачу вместе с примечанием?','Удалить',true)) return;
  try {
    const r = await fetch('/api/tasks/'+id, {method:'DELETE',headers:{'Content-Type':'application/json'},body:JSON.stringify({previous})});
    if(r.status===409)toast('Задача изменилась. Удаление отменено. Проверьте новые данные.','error');
    else if(r.status===404)toast('Задача уже удалена.','error');
    else if (!r.ok)throw new Error();
    await loadTasks();
  } catch(e) { toast('Ошибка', 'error'); }
}

function openTaskModal() {
  assignError.textContent='';
  if(CAN_ASSIGN)taskAssign.value=CURRENT_USER;
  document.getElementById('taskTitle').value = '';
  document.getElementById('taskDesc').value = '';
  document.getElementById('taskDue').value = '';
  const modal=document.getElementById('taskModal');workUI.track(modal);modal.classList.add('show');
  setTimeout(() => document.getElementById('taskTitle').focus(), 60);
}
async function closeTaskModal(saved=false) {
  const modal=document.getElementById('taskModal');
  if(!saved&&!await workUI.discard(modal))return;
  workUI.clean(modal);modal.classList.remove('show');
}

async function submitTask() {
  const title = document.getElementById('taskTitle').value.trim();
  if (!title) { toast('Введите заголовок', 'error'); return; }
  
  const payload = {
    title: title,
    description: document.getElementById('taskDesc').value.trim(),
  };
  
  if (CAN_ASSIGN) {
    if(!taskAssign.value){assignError.textContent='Выберите исполнителя.';return;}
    payload.assigned_to=taskAssign.value;
    if(taskAssign.value!==CURRENT_USER) payload.assigned_uid=Number(taskAssign.selectedOptions[0].dataset.uid);
    payload.due_date = document.getElementById('taskDue').value;
  }
  
  const release=workUI.start(document.getElementById('taskModal'),document.getElementById('taskSubmit'),'Создание…');if(!release)return;
  try {
    const r = await fetch('/api/tasks', {
      method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)
    });
    if(r.status===422){
      const result=await r.json();
      if(result.choices)showAssignees(result.choices,true);
      assignError.textContent=typeof result.detail==='string'?result.detail:'Проверьте исполнителя.';
      return;
    }
    if (!r.ok) throw new Error();
    toast('Задача создана', 'success');
    closeTaskModal(true);
    await switchTab('tasks');
  } catch(e) { toast('Не удалось создать задачу. Проверьте соединение и повторите.', 'error'); }
  finally{release();}
}

document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && document.getElementById('taskModal').classList.contains('show')) closeTaskModal();
});

document.addEventListener('DOMContentLoaded', async () => {
  const saved=workUI.read();
  workUI.apply(taskFields,saved);
  document.getElementById('taskSearch').oninput=document.getElementById('taskFilter').onchange=filterTasks;
  document.getElementById('taskReset').onclick=()=>{
    const previous=workUI.values(taskFields);
    document.getElementById('taskSearch').value=document.getElementById('taskFilter').value='';
    filterTasks();toast('Фильтры сброшены','info',()=>{workUI.apply(taskFields,previous);filterTasks();});
  };
  workUI.remember(()=>({stats:document.getElementById('tab-stats').classList.contains('active'),...workUI.values(taskFields)}),null,d=>({stats:d.stats,taskFilter:d.taskFilter}));
  async function revealTask(){
    const match=location.hash.match(/^#task-(\d+)$/);
    if(!match)return false;
    workUI.apply(taskFields,{taskSearch:'',taskFilter:''});
    await switchTab('tasks');
    const card=document.querySelector('[data-task-id="'+match[1]+'"]');
    if(card){
      card.classList.add('result-focus');
      card.scrollIntoView({block:'center'});
    }else if(!document.querySelector('#taskList .empty-state')){
      toast('Задача больше недоступна','info');
    }
    return true;
  }
  window.addEventListener('hashchange',revealTask);
  if(!await revealTask()){
    await switchTab(CAN_ASSIGN&&saved.stats?'stats':'tasks');
    workUI.restore(saved.pos);
  }
});
</script>
</body></html>"""
