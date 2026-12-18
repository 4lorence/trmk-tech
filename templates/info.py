"""Шаблон Базы знаний (Wiki)."""

INFO_HTML = r"""<!DOCTYPE html>
<html lang="ru"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<meta name="theme-color" content="#09090b"><title>База знаний</title>
<script>__THEME_INIT__</script>
<script src="https://cdn.jsdelivr.net/npm/marked/marked.min.js"></script>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@500;600&display=swap" rel="stylesheet">
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:var(--font-sans);color:var(--text-primary);background:var(--bg-base);padding:20px 14px 80px;}
.wrap{max-width:1280px;margin:0 auto;display:flex;flex-direction:column;gap:16px}
.header{display:flex;align-items:center;gap:12px;padding:12px 16px}
.logo{width:36px;height:36px;border-radius:var(--radius-sm);background:var(--surface-1);display:flex;align-items:center;justify-content:center;font-size:18px;}
h1{font-size:15px;font-weight:600;letter-spacing:-.02em;}
.status{font-size:12px;color:var(--text-secondary);margin-top:2px;display:flex;align-items:center;gap:6px}
.dot{width:6px;height:6px;border-radius:50%;}

/* Вкладки (Статьи / Видео) */
.view-tabs { display: flex; gap: 4px; background: var(--surface-1); padding: 4px; border-radius: var(--radius-md); margin-bottom: 16px; width: fit-content; }
.view-tab { padding: 8px 16px; border-radius: var(--radius-sm); font-size: 13px; font-weight: 600; border: none; background: transparent; color: var(--text-secondary); cursor: pointer; transition: 0.15s; }
.view-tab:hover { color: var(--text-primary); }
.view-tab.active { background: var(--surface-2); color: var(--text-primary); }

/* Layout */
.doc-layout { display: flex; gap: 16px; align-items: flex-start; }
.sidebar { width: 300px; flex-shrink: 0; background: var(--surface-0); border: 1px solid var(--border-color); border-radius: var(--radius-md); overflow-y: auto; max-height: calc(100vh - 180px); display: flex; flex-direction: column;}
.content { flex: 1; min-width: 0; background: var(--surface-0); border: 1px solid var(--border-color); border-radius: var(--radius-md); padding: 24px; min-height: 400px; }

/* Sidebar */
.sidebar-search { padding: 12px; border-bottom: 1px solid var(--border-color); }
.sidebar-list { display: flex; flex-direction: column; padding: 8px; }
.sidebar-group { margin-bottom: 12px; }
.sidebar-title { font-size: 11px; font-weight: 700; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.05em; padding: 8px 12px; }
.sidebar-link { display: flex; align-items: center; gap: 8px; padding: 10px 12px; border-radius: var(--radius-sm); font-size: 13px; color: var(--text-secondary); text-decoration: none; transition: 0.15s; cursor: pointer; }
.sidebar-link:hover { background: var(--surface-1); color: var(--text-primary); }
.sidebar-link.active { background: var(--surface-2); color: var(--text-primary); font-weight: 600; border-left: 3px solid var(--accent); }

/* Article Content */
.article-header { margin-bottom: 24px; padding-bottom: 16px; border-bottom: 1px solid var(--border-color); }
.article-title { font-size: 24px; font-weight: 700; color: var(--text-primary); margin-bottom: 8px; }
.article-meta { font-size: 12px; color: var(--text-muted); display: flex; gap: 12px; flex-wrap: wrap; }

/* Markdown Styles */
.md-content { font-size: 14px; line-height: 1.6; color: var(--text-primary); }
.md-content h1, .md-content h2, .md-content h3 { margin-top: 24px; margin-bottom: 12px; font-weight: 600; }
.md-content h1 { font-size: 20px; border-bottom: 1px solid var(--border-color); padding-bottom: 8px; }
.md-content h2 { font-size: 18px; }
.md-content h3 { font-size: 16px; }
.md-content p { margin-bottom: 16px; }
.md-content ul, .md-content ol { margin-bottom: 16px; padding-left: 24px; }
.md-content li { margin-bottom: 4px; }
.md-content blockquote { border-left: 4px solid var(--accent); padding-left: 12px; color: var(--text-secondary); margin-bottom: 16px; font-style: italic; }
.md-content code { font-family: var(--font-mono); background: var(--surface-2); padding: 2px 4px; border-radius: 4px; font-size: 13px; }
.md-content pre { background: var(--surface-1); padding: 12px; border-radius: var(--radius-sm); overflow-x: auto; margin-bottom: 16px; border: 1px solid var(--border-color); }
.md-content pre code { background: transparent; padding: 0; border: none; }
.md-content img { max-width: 100%; border-radius: var(--radius-sm); cursor: zoom-in; margin: 8px 0; border: 1px solid var(--border-color); }
.md-content a { color: var(--accent); text-decoration: none; }
.md-content a:hover { text-decoration: underline; }

/* Attachments */
.attachments-list { display: flex; flex-wrap: wrap; gap: 12px; margin-top: 16px; margin-bottom: 24px; }
.attach-item { display: flex; flex-direction: column; align-items: center; justify-content: center; width: 120px; height: 120px; background: var(--surface-1); border: 1px solid var(--border-color); border-radius: var(--radius-sm); padding: 8px; text-align: center; text-decoration: none; color: var(--text-primary); transition: 0.15s; position: relative; overflow: hidden; }
.attach-item:hover { border-color: var(--text-secondary); }
.attach-icon { font-size: 32px; margin-bottom: 8px; }
.attach-name { font-size: 11px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; width: 100%; }

/* Video Gallery (YouTube-like) */
.video-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 24px; }
.video-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 20px; }
.video-card { background: var(--surface-0); border: 1px solid var(--border-color); border-radius: var(--radius-md); overflow: hidden; cursor: pointer; transition: 0.2s; }
.video-card:hover { transform: translateY(-2px); border-color: var(--text-muted); box-shadow: var(--shadow-md); }
.video-thumb { width: 100%; aspect-ratio: 16/9; background: #000; position: relative; display: flex; align-items: center; justify-content: center; }
.video-thumb img { width: 100%; height: 100%; object-fit: cover; }
.video-thumb .play-icon { position: absolute; font-size: 40px; color: rgba(255,255,255,0.8); text-shadow: 0 2px 10px rgba(0,0,0,0.5); }
.video-info { padding: 12px; }
.video-title { font-size: 14px; font-weight: 600; color: var(--text-primary); display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; margin-bottom: 4px; }
.video-meta { font-size: 12px; color: var(--text-muted); display: flex; justify-content: space-between; }

/* Video Player Modal */
.video-modal { position: fixed; inset: 0; background: rgba(0,0,0,0.9); z-index: 9999; display: none; align-items: center; justify-content: center; padding: 20px; }
.video-modal.show { display: flex; }
.video-modal-content { width: 100%; max-width: 1000px; background: var(--surface-0); border-radius: var(--radius-lg); overflow: hidden; box-shadow: var(--shadow-lg); position: relative; }
.video-modal video { width: 100%; max-height: 80vh; display: block; background: #000; }
.video-modal-close { position: absolute; top: -40px; right: 0; background: transparent; border: none; color: #fff; font-size: 30px; cursor: pointer; }

/* Comments */
.comments-section { margin-top: 40px; border-top: 1px solid var(--border-color); padding-top: 24px; }
.comment-list { display: flex; flex-direction: column; gap: 16px; margin-bottom: 24px; }
.comment-item { background: var(--surface-1); border: 1px solid var(--border-color); border-radius: var(--radius-sm); padding: 12px; }
.comment-header { display: flex; justify-content: space-between; margin-bottom: 8px; font-size: 12px; }
.comment-author { font-weight: 600; color: var(--text-primary); }
.comment-date { color: var(--text-muted); }
.comment-text { font-size: 13px; color: var(--text-secondary); white-space: pre-wrap; }
.comment-delete { background: transparent; border: none; color: var(--danger); font-size: 11px; cursor: pointer; padding: 0; margin-left: 8px; }
.comment-input-box { display: flex; flex-direction: column; gap: 8px; }
.comment-input-box textarea { width: 100%; min-height: 80px; padding: 12px; background: var(--surface-1); border: 1px solid var(--border-color); border-radius: var(--radius-sm); color: var(--text-primary); font-family: inherit; font-size: 13px; resize: vertical; outline: none; }
.comment-input-box textarea:focus { border-color: var(--text-secondary); }

/* Editor */
.editor-tabs { display: flex; gap: 4px; margin-bottom: 8px; }
.editor-tab { padding: 6px 12px; border-radius: 4px; font-size: 12px; font-weight: 500; border: none; background: transparent; color: var(--text-secondary); cursor: pointer; }
.editor-tab.active { background: var(--surface-2); color: var(--text-primary); }
.editor-textarea { width: 100%; min-height: 300px; padding: 12px; background: var(--surface-1); border: 1px solid var(--border-color); border-radius: var(--radius-sm); color: var(--text-primary); font-family: var(--font-mono); font-size: 13px; resize: vertical; outline: none; }

/* Lightbox */
.lightbox { position: fixed; inset: 0; background: rgba(0,0,0,0.9); z-index: 9999; display: none; align-items: center; justify-content: center; padding: 20px; }
.lightbox img { max-width: 95vw; max-height: 95vh; object-fit: contain; border-radius: 4px; }

/* Hide mobile elements */
.mobile-back-btn { display: none; margin-bottom: 12px; }

@media(max-width: 900px) {
  .doc-layout { flex-direction: column; }
  .sidebar { width: 100%; max-height: none; display: none; }
  .sidebar.show { display: flex; }
  .content { width: 100%; padding: 16px; }
  .mobile-back-btn { display: inline-flex; }
  .video-grid { grid-template-columns: 1fr; }
}

/* ВСТАВЛЕНЫ ОБЩИЕ СТИЛИ (ТЕМНАЯ ТЕМА, ШРИФТЫ, МЕНЮ) */
__DRAWER_CSS__
</style>
</head>
<body>
<div class="toasts" id="toasts"></div>
<div class="wrap">
  <div class="glass header">
    <button class="burger" onclick="toggleDrawer()">☰</button>
    <div class="logo">📚</div>
    <div>
      <h1>База знаний</h1>
      <div class="status">__STATUS_HTML__</div>
    </div>
    <div style="margin-left:auto; display:flex; gap:8px;" id="headerActions">
      <button class="btn btn-primary" id="btnNewArticle" onclick="openEditor(null)">➕ Новая статья</button>
    </div>
  </div>

  <div class="view-tabs">
    <button class="view-tab active" id="tab-articles" onclick="switchView('articles')">📖 Статьи</button>
    <button class="view-tab" id="tab-videos" onclick="switchView('videos')">🎬 Видео</button>
  </div>

  <div class="doc-layout">
    <!-- Сайдбар -->
    <div class="sidebar" id="sidebar">
      <div class="sidebar-search">
        <input type="text" id="searchInput" class="input" placeholder="Поиск по базе..." oninput="debouncedSearch()">
      </div>
      <div class="sidebar-list" id="articlesList">
        <div class="skeleton skeleton-row" style="height:40px; margin-bottom:8px; border-radius:4px;"></div>
        <div class="skeleton skeleton-row" style="height:40px; margin-bottom:8px; border-radius:4px;"></div>
      </div>
    </div>

    <!-- Основной контент -->
    <div class="content" id="mainContent">
      <div class="empty-state">Выберите статью в меню слева...</div>
    </div>
  </div>
</div>

<!-- Lightbox для картинок -->
<div class="lightbox" id="lightbox" onclick="this.style.display='none'">
  <img id="lightboxImg" src="" alt="Увеличенное изображение">
</div>

<!-- Модалка видеоплеера -->
<div class="video-modal" id="videoModal" onclick="if(event.target===this)closeVideoModal()">
  <div class="video-modal-content">
    <button class="video-modal-close" onclick="closeVideoModal()">✕</button>
    <video id="modalVideo" controls preload="metadata"></video>
  </div>
</div>

<!-- Модалка загрузки видео -->
<div id="uploadVideoModal" class="modal-overlay" onclick="if(event.target===this)closeUploadVideoModal()">
  <div class="modal">
    <h3>Загрузить видео</h3>
    <div class="modal-field">
      <label>Название видео *</label>
      <input type="text" id="newVideoTitle" class="input" placeholder="Например, Настройка передатчика" required>
    </div>
    <div class="modal-field">
      <label>Описание</label>
      <textarea id="newVideoDesc" class="input" rows="3" placeholder="Краткое описание видео..."></textarea>
    </div>
    <div class="modal-field">
      <label>Файл видео *</label>
      <input type="file" id="newVideoFile" class="input" accept="video/*" required>
    </div>
    <div class="modal-btns">
      <button class="btn btn-ghost" onclick="closeUploadVideoModal()">Отмена</button>
      <button class="btn btn-primary" id="uploadVideoBtn" onclick="submitVideoUpload()">Загрузить</button>
    </div>
  </div>
</div>

__DRAWER_HTML__

<script>
const CAN_CREATE = __CAN_CREATE__;
const CAN_EDIT = __CAN_EDIT__;
const CAN_DELETE = __CAN_DELETE__;
const CAN_COMMENT = __CAN_COMMENT__;
const CURRENT_USER = "__CURRENT_USER__";

let currentArticleId = null;
let searchTimeout = null;
let articlesData = [];
let currentView = 'articles';

function esc(s) { return String(s ?? '').replace(/[&<>"']/g, m => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m])); }
function toast(msg, type='info') {
  const c = document.getElementById('toasts'); const t = document.createElement('div');
  t.className = 'toast ' + type; t.innerHTML = `<span>${msg}</span><button class="toast-close" onclick="this.parentElement.remove()">✕</button><div class="toast-progress"></div>`;
  c.appendChild(t); requestAnimationFrame(() => t.classList.add('show'));
  setTimeout(() => { t.classList.remove('show'); setTimeout(() => t.remove(), 300); }, 3200);
}

function openLightbox(src) {
  document.getElementById('lightboxImg').src = src;
  document.getElementById('lightbox').style.display = 'flex';
}

// --- ЗАГРУЗКА ВИДЕО (МОДАЛКА) ---
function openUploadVideoModal() { document.getElementById('uploadVideoModal').classList.add('show'); }
function closeUploadVideoModal() { document.getElementById('uploadVideoModal').classList.remove('show'); }

async function submitVideoUpload() {
  const title = document.getElementById('newVideoTitle').value.trim();
  const desc = document.getElementById('newVideoDesc').value.trim();
  const fileInput = document.getElementById('newVideoFile');
  
  if (!title || !fileInput.files.length) { toast('Укажите название и выберите файл', 'error'); return; }

  const formData = new FormData();
  formData.append('title', title);
  formData.append('description', desc);
  formData.append('file', fileInput.files[0]);

  const btn = document.getElementById('uploadVideoBtn');
  btn.disabled = true; btn.textContent = 'Сжатие (может занять время)...';

  try {
    const r = await fetch('/api/info/videos/upload', { method: 'POST', body: formData });
    if (!r.ok) throw new Error();
    toast('Видео добавлено', 'success');
    closeUploadVideoModal();
    document.getElementById('newVideoTitle').value = '';
    document.getElementById('newVideoDesc').value = '';
    document.getElementById('newVideoFile').value = '';
    loadVideos();
  } catch(e) { toast('Ошибка загрузки', 'error'); }
  finally { btn.disabled = false; btn.textContent = 'Загрузить'; }
}

// --- ПЕРЕКЛЮЧЕНИЕ ВКЛАДОК ---
function switchView(view) {
  currentView = view;
  document.getElementById('tab-articles').classList.toggle('active', view === 'articles');
  document.getElementById('tab-videos').classList.toggle('active', view === 'videos');

  const sidebar = document.getElementById('sidebar');
  const content = document.getElementById('mainContent');
  const btnNew = document.getElementById('btnNewArticle');

  if (view === 'articles') {
    sidebar.style.display = window.innerWidth <= 900 ? 'none' : 'flex';
    btnNew.style.display = CAN_CREATE ? 'inline-flex' : 'none';
    content.innerHTML = '<div class="empty-state">Выберите статью в меню слева...</div>';
    loadArticles();
  } else {
    sidebar.style.display = 'none';
    btnNew.style.display = 'none';
    loadVideos();
  }
}

// --- ЗАГРУЗКА ВИДЕО (СЕТКА) ---
async function loadVideos() {
  const content = document.getElementById('mainContent');
  const btnUpload = CAN_CREATE ? `<button class="btn btn-primary" onclick="openUploadVideoModal()">➕ Загрузить видео</button>` : '';
  
  content.innerHTML = `
    <div class="video-header">
      <h2 style="font-size:20px;font-weight:700;">Видеоархив</h2>
      ${btnUpload}
    </div>
    <div class="video-grid" id="videoGrid">
      <div class="skeleton skeleton-card" style="height:220px"></div>
      <div class="skeleton skeleton-card" style="height:220px"></div>
      <div class="skeleton skeleton-card" style="height:220px"></div>
    </div>`;

  try {
    const r = await fetch('/api/info/videos');
    const videos = await r.json();
    const grid = document.getElementById('videoGrid');

    if (videos.length === 0) {
      grid.innerHTML = '<div class="empty-state">Видео пока нет.</div>';
      return;
    }

    let html = '';
    videos.forEach(v => {
      const thumbName = v.filename.replace('.mp4', '.jpg');
      const thumbSrc = `/static/uploads/info/${thumbName}`;
      html += `
        <div class="video-card" onclick="openVideoModal('/static/uploads/info/${v.filename}', '${esc(v.article_title)}')">
          <div class="video-thumb">
            <img src="${thumbSrc}" alt="" onerror="this.src='data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSIxMDAlIiBoZWlnaHQ9IjEwMCUiIHZpZXdCb3g9IjAgMCAxNiA5Ij48cmVjdCB3aWR0aD0iMTYiIGhlaWdodD0iOSIgZmlsbD0iIzExMTExMyIvPjx0ZXh0IHg9IjgiIHk9IjQuNSIgZm9udC1zaXplPSIxIiBmaWxsPSIjNTI1MjViIiB0ZXh0LWFuY2hvcj0ibWlkZGxlIj7QktC40LTQtdC+PC90ZXh0Pjwvc3ZnPg=='">
            <span class="play-icon">▶</span>
          </div>
          <div class="video-info">
            <div class="video-title" title="${esc(v.article_title)}">${esc(v.article_title)}</div>
            <div class="video-meta">
              <span>👤 ${esc(v.uploaded_by)}</span>
              <span>${v.created_at.split(' ')[0]}</span>
            </div>
          </div>
        </div>
      `;
    });
    grid.innerHTML = html;
  } catch(e) { toast('Ошибка загрузки видео', 'error'); }
}

function openVideoModal(src, title) {
  const modal = document.getElementById('videoModal');
  const video = document.getElementById('modalVideo');
  video.src = src;
  modal.classList.add('show');
  video.play();
}

function closeVideoModal() {
  const modal = document.getElementById('videoModal');
  const video = document.getElementById('modalVideo');
  video.pause();
  video.src = '';
  modal.classList.remove('show');
}

// --- ЗАГРУЗКА СТАТЕЙ ---
async function loadArticles(q = "") {
  try {
    const r = await fetch(`/api/info/articles?q=${encodeURIComponent(q)}`);
    const data = await r.json();
    articlesData = data;
    renderSidebar(data);
  } catch(e) { toast('Ошибка загрузки списка', 'error'); }
}

function renderSidebar(articles) {
  const container = document.getElementById('articlesList');
  if (articles.length === 0) {
    container.innerHTML = '<div class="empty">Ничего не найдено</div>';
    return;
  }
  
  const groups = {
    'instructions': { name: '📖 Инструкции', items: [] },
    'configs': { name: '⚙️ Настройки', items: [] },
    'templates': { name: '📄 Шаблоны', items: [] },
    'other': { name: '📁 Прочее', items: [] }
  };
  
  articles.forEach(a => {
    if (a.category === 'video') return; // Скрываем видео из списка статей
    const cat = a.category || 'other';
    if (groups[cat]) groups[cat].items.push(a);
    else groups['other'].items.push(a);
  });
  
  let html = '';
  for (const key in groups) {
    if (groups[key].items.length > 0) {
      html += `<div class="sidebar-group"><div class="sidebar-title">${groups[key].name}</div>`;
      groups[key].items.forEach(a => {
        const isActive = currentArticleId === a.id ? ' active' : '';
        html += `<div class="sidebar-link${isActive}" onclick="loadArticle(${a.id})">${esc(a.title)}</div>`;
      });
      html += `</div>`;
    }
  }
  container.innerHTML = html;
}

function debouncedSearch() {
  clearTimeout(searchTimeout);
  searchTimeout = setTimeout(() => {
    loadArticles(document.getElementById('searchInput').value.trim());
  }, 300);
}

// --- СТАТЬИ ---
async function loadArticle(id) {
  currentArticleId = id;
  if (window.innerWidth <= 900) document.getElementById('sidebar').classList.remove('show');
  
  const content = document.getElementById('mainContent');
  content.innerHTML = '<div class="skeleton skeleton-title" style="width:50%"></div><div class="skeleton skeleton-text"></div><div class="skeleton skeleton-text"></div>';
  
  try {
    const r = await fetch(`/api/info/articles/${id}`);
    const data = await r.json();
    
    document.querySelectorAll('.sidebar-link').forEach(el => {
        if (el.getAttribute('onclick') === `loadArticle(${id})`) el.classList.add('active');
        else el.classList.remove('active');
    });
    
    renderArticleView(data);
  } catch(e) { content.innerHTML = 'Ошибка загрузки статьи'; }
}

function renderArticleView(article) {
  const content = document.getElementById('mainContent');
  
  let filesHtml = '';
  let imagesHtml = '';
  
  article.files.forEach(f => {
    const src = `/static/uploads/info/${f.filename}`;
    if (f.file_type === 'image') {
      imagesHtml += `<img src="${src}" onclick="openLightbox('${src}')" alt="${esc(f.original_name)}">`;
    } else if (f.file_type === 'video') {
      filesHtml += `<div class="video-container" style="max-width:100%;margin:16px 0"><video controls preload="metadata" style="width:100%;border-radius:8px;"><source src="${src}" type="video/mp4">Ваш браузер не поддерживает видео.</video></div>`;
    } else {
      filesHtml += `
      <a href="${src}" target="_blank" download="${esc(f.original_name)}" class="attach-item">
        <div class="attach-icon">📄</div>
        <div class="attach-name" title="${esc(f.original_name)}">${esc(f.original_name)}</div>
      </a>`;
    }
  });

  let mdContent = marked.parse(article.content || '');
  const tempDiv = document.createElement('div');
  tempDiv.innerHTML = mdContent;
  tempDiv.querySelectorAll('img').forEach(img => {
    img.onclick = () => openLightbox(img.src);
  });
  mdContent = tempDiv.innerHTML;

  let actionsHtml = '';
  if (CAN_EDIT || CAN_DELETE) {
    actionsHtml = `
      <div style="display:flex; gap:8px;">
        ${CAN_EDIT ? `<button class="btn btn-ghost btn-sm" onclick="openEditor(${article.id})">✏️ Ред.</button>` : ''}
        ${CAN_DELETE ? `<button class="btn btn-ghost btn-sm" style="color:var(--danger)" onclick="deleteArticle(${article.id})">✕ Удалить</button>` : ''}
      </div>
    `;
  }

  let commentsHtml = '';
  if (article.comments && article.comments.length > 0) {
    article.comments.forEach(c => {
      const canDel = (c.user_name === CURRENT_USER || CAN_DELETE || CAN_EDIT);
      commentsHtml += `
        <div class="comment-item">
          <div class="comment-header">
            <span class="comment-author">👤 ${esc(c.user_name)}</span>
            <div>
              <span class="comment-date">${esc(c.created_at)}</span>
              ${canDel ? `<button class="comment-delete" onclick="deleteComment(${c.id}, ${article.id})">Удалить</button>` : ''}
            </div>
          </div>
          <div class="comment-text">${esc(c.text)}</div>
        </div>
      `;
    });
  } else {
    commentsHtml = '<div style="font-size:12px; color:var(--text-muted); margin-bottom:16px;">Комментариев пока нет.</div>';
  }

  content.innerHTML = `
    <button class="btn btn-ghost mobile-back-btn" onclick="document.getElementById('sidebar').classList.add('show'); this.style.display='none';">← К списку статей</button>
    
    <div class="article-header">
      <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:16px; flex-wrap:wrap;">
        <div>
          <h2 class="article-title">${esc(article.title)}</h2>
          <div class="article-meta">
            <span>Автор: <b>${esc(article.author)}</b></span>
            <span>Создано: ${esc(article.created_at)}</span>
            ${article.updated_at !== article.created_at ? `<span>Обновлено: ${esc(article.updated_at)}</span>` : ''}
          </div>
        </div>
        ${actionsHtml}
      </div>
    </div>
    
    <div class="md-content">
      ${mdContent}
    </div>
    
    ${imagesHtml ? `<div style="display:grid; grid-template-columns:repeat(auto-fill, minmax(200px, 1fr)); gap:12px; margin-top:24px;">${imagesHtml.replace(/<img /g, '<img class="md-content" style="width:100%;height:200px;object-fit:cover;border-radius:8px;" ')}</div>` : ''}
    
    ${filesHtml ? `<div class="attachments-list">${filesHtml}</div>` : ''}

    <div class="comments-section">
      <h3 style="font-size:16px; font-weight:600; margin-bottom:16px;">Комментарии (${article.comments.length})</h3>
      <div class="comment-list">${commentsHtml}</div>
      
      ${CAN_COMMENT ? `
      <div class="comment-input-box">
        <textarea id="newCommentText" placeholder="Написать комментарий..."></textarea>
        <div style="text-align:right;">
          <button class="btn btn-primary" onclick="submitComment(${article.id})">Отправить</button>
        </div>
      </div>
      ` : '<div style="font-size:12px;color:var(--text-muted)">У вас нет прав на написание комментариев.</div>'}
    </div>
  `;
  
  if (window.innerWidth <= 900) {
     content.querySelector('.mobile-back-btn').style.display = 'inline-flex';
  }
}

// --- РЕДАКТОР ---
function openEditor(id) {
  let article = null;
  if (id) {
    article = articlesData.find(a => a.id === id);
    if (!article) {
       fetch(`/api/info/articles/${id}`).then(r => r.json()).then(data => {
           openEditorWithData(data);
       });
       return;
    }
  }
  openEditorWithData(article);
}

function openEditorWithData(article) {
  const isEdit = !!article;
  const content = document.getElementById('mainContent');
  if (window.innerWidth <= 900) document.getElementById('sidebar').classList.remove('show');

  const catOptions = {
    'instructions': '📖 Инструкции',
    'configs': '⚙️ Настройки',
    'templates': '📄 Шаблоны',
    'other': '📁 Прочее'
  };
  
  let optionsHtml = '';
  for (const key in catOptions) {
    const sel = (article && article.category === key) ? 'selected' : '';
    optionsHtml += `<option value="${key}" ${sel}>${catOptions[key]}</option>`;
  }

  content.innerHTML = `
    <div class="article-header" style="border-bottom:none; margin-bottom:12px;">
      <h2 class="article-title">${isEdit ? 'Редактирование' : 'Новая статья'}</h2>
    </div>
    
    <div style="display:flex; flex-direction:column; gap:12px;">
      <input type="text" id="editTitle" class="input" placeholder="Заголовок статьи..." value="${article ? esc(article.title) : ''}">
      
      <div>
        <label style="font-size:12px; color:var(--text-secondary); margin-bottom:4px; display:block;">Категория</label>
        <select id="editCategory" class="select">${optionsHtml}</select>
      </div>
      
      <div>
        <div class="editor-tabs">
          <button class="editor-tab active" onclick="switchEditorTab('write')">✏️ Написать</button>
          <button class="editor-tab" onclick="switchEditorTab('preview')">👁 Предпросмотр</button>
        </div>
        <textarea id="editContent" class="editor-textarea" placeholder="Текст статьи (поддерживается Markdown)..." oninput="updatePreview()">${article ? esc(article.content) : ''}</textarea>
        <div id="previewArea" class="md-content" style="display:none; min-height:300px; border:1px solid var(--border-color); padding:12px; border-radius:4px;"></div>
      </div>
      
      <div style="display:flex; gap:12px; margin-top:12px;">
        <button class="btn btn-primary" onclick="saveArticle(${isEdit ? article.id : 'null'})">💾 Сохранить</button>
        <button class="btn btn-ghost" onclick="${isEdit ? `loadArticle(${article.id})` : `document.getElementById('mainContent').innerHTML='<div class=\\'empty-state\\'>Выберите статью...</div>'`}">Отмена</button>
      </div>
    </div>
  `;
  updatePreview();
}

function switchEditorTab(tab) {
  const tabs = document.querySelectorAll('.editor-tab');
  tabs.forEach(t => t.classList.remove('active'));
  if (tab === 'write') {
    tabs[0].classList.add('active');
    document.getElementById('editContent').style.display = 'block';
    document.getElementById('previewArea').style.display = 'none';
  } else {
    tabs[1].classList.add('active');
    document.getElementById('editContent').style.display = 'none';
    document.getElementById('previewArea').style.display = 'block';
    updatePreview();
  }
}

function updatePreview() {
  const text = document.getElementById('editContent').value;
  const preview = document.getElementById('previewArea');
  if (preview) {
    preview.innerHTML = marked.parse(text);
  }
}

async function saveArticle(id) {
  const title = document.getElementById('editTitle').value.trim();
  const category = document.getElementById('editCategory').value;
  const content = document.getElementById('editContent').value;
  
  if (!title) { toast('Введите заголовок', 'error'); return; }
  
  const payload = { title, category, content };
  
  try {
    let url = '/api/info/articles';
    let method = 'POST';
    
    if (id) {
      url += `/${id}`;
      method = 'PATCH';
    }
    
    const r = await fetch(url, {
      method,
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(payload)
    });
    
    if (!r.ok) throw new Error();
    const res = await r.json();
    
    toast('Сохранено', 'success');
    await loadArticles();
    loadArticle(id || res.id);
  } catch(e) { toast('Ошибка сохранения', 'error'); }
}

async function deleteArticle(id) {
  if (!confirm('Удалить статью и все её файлы?')) return;
  try {
    const r = await fetch(`/api/info/articles/${id}`, { method: 'DELETE' });
    if (!r.ok) throw new Error();
    toast('Удалено', 'success');
    currentArticleId = null;
    document.getElementById('mainContent').innerHTML = '<div class="empty-state">Выберите статью...</div>';
    await loadArticles();
  } catch(e) { toast('Ошибка удаления', 'error'); }
}

// --- КОММЕНТАРИИ ---
async function submitComment(articleId) {
  const text = document.getElementById('newCommentText').value.trim();
  if (!text) return;
  
  try {
    const r = await fetch(`/api/info/articles/${articleId}/comments`, {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({ text })
    });
    if (!r.ok) throw new Error();
    toast('Комментарий добавлен', 'success');
    loadArticle(articleId);
  } catch(e) { toast('Ошибка', 'error'); }
}

async function deleteComment(commentId, articleId) {
  if (!confirm('Удалить комментарий?')) return;
  try {
    const r = await fetch(`/api/info/comments/${commentId}`, { method: 'DELETE' });
    if (!r.ok) throw new Error();
    toast('Удалено', 'success');
    loadArticle(articleId);
  } catch(e) { toast('Ошибка', 'error'); }
}

document.addEventListener('DOMContentLoaded', () => {
  switchView('articles');
});
</script>
</body></html>"""
