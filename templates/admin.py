"""Отдельная админ-страница: пользователи + права + история изменений."""
import json
from templates.shared import ICONS
from config import PERMISSION_GROUPS, PERMISSIONS_DEF
from utils import _esc

def _admin_lists(user=None):
    labels = (("kiosk", "Получатель в киоске"), ("registry", "Заказчик в закупках"))
    controls = ""
    for section, label in labels:
        key = "show_in_" + section
        attrs = f'name="{key}"' if user is None else f'data-list="{section}"'
        checked = "checked" if user and user.get(key) else ""
        controls += f'<label class="perm-check"><input type="checkbox" {attrs} {checked}> {label}</label>'
    return f'<div class="admin-lists"><b>Показывать в списках</b>{controls}</div>'


ADMIN_SECTIONS = {
    "users": "Пользователи", "roles": "Роли", "sessions": "Сессии",
    "history": "Журнал", "visits": "Посещения", "analytics": "Аналитика склада",
    "backups": "Копии", "server": "Сервер", "settings": "Настройки", "updates": "Обновления",
}


def _render_user_row(u) -> str:
    uid = u.get("id") or 0
    name = _esc(u.get("username") or "")
    role = u.get("role") or "user"
    has_login = bool(u.get("password_hash"))
    initial = _esc((u.get("username") or "")[:1].upper())
    portrait = f'<span class="portrait" aria-hidden="true">{initial}</span>'
    activity = '<p class="muted profile-loading" aria-hidden="true">Загрузка…</p>'
    profile = '<button type="button" class="aBtn profile-loading" disabled>Профиль</button>'
    
    if role == "admin":
        return f"""
        <div class="user-item admin-row" data-uid="{uid}">
          <div class="user-row">
            <div class="user-info">{portrait}
              <span class="user-name">{name}</span>
              <span class="chip chip-med">Администратор</span>
              {'<span class="chip chip-low" style="color:var(--success)">Вход</span>' if has_login else ''}
              {activity}
            </div>
            <div class="user-actions">{profile}
              <button type="button" class="aBtn list-toggle" aria-expanded="false"
                aria-controls="lists-{uid}">В списках</button>
            </div>
          </div>
          <div class="list-settings" id="lists-{uid}">{_admin_lists(u)}</div>
        </div>"""
        
    try: perms = set(json.loads(u.get("permissions") or "[]"))
    except Exception: perms = set()
    
    login_badge = '<span class="chip chip-low" style="border-color:var(--success);color:var(--success)">Вход</span>' if has_login else '<span class="chip chip-low">Только имя</span>'
    
    checks_html = ""
    for group_name, group_perms in PERMISSION_GROUPS.items():
        checks_html += f'<details class="permission-group"><summary>{group_name}</summary><div class="perm-group-checks">'
        for key, label in group_perms.items():
            checked = "checked" if key in perms else ""
            checks_html += f'<label class="perm-check"><input type="checkbox" data-perm="{key}" {checked} onchange="togglePerm({uid},this)"> {label}</label>'
        checks_html += '</div></details>'
    
    
    return f"""
    <div class="user-item account-row" data-uid="{uid}">
      <div class="user-row">
        <div class="user-info">{portrait}
          <span class="user-name">{name}</span>
          <span class="chip chip-low">Пользователь</span>
          {login_badge}
          {activity}
        </div>
        <div class="user-actions">{profile}
          <button type="button" class="aBtn open-rights" aria-haspopup="dialog" aria-controls="rights-{uid}">Права</button>
        </div>
      </div>
      <dialog id="rights-{uid}" class="editor-sheet rights-sheet" aria-labelledby="rights-title-{uid}">
        <div class="sheet-heading">
          <h3 id="rights-title-{uid}">{name}<small>Права · <span data-role-label></span></small></h3>
          <button class="sheet-x" type="button" aria-label="Закрыть" autofocus>×</button>
        </div>
        <input type="search" class="input permission-filter" placeholder="Найти разрешение" aria-label="Найти разрешение">
        <div class="sheet-scroll">
          <div class="account-tools">
            <button type="button" class="aBtn" data-account-action="password">{ICONS["key"]} Пароль</button>
            <button type="button" class="aBtn" data-account-action="delete">{ICONS["trash"]} Удалить</button>
          </div>
          <small class="access-help">Выберите доступные разделы. Для документов и базы знаний также нужно право просмотра. Киоск требует пароль и временно приостанавливает остальные права.</small>
          <div class="perm-checks">{checks_html}</div>
          <p data-empty-perms hidden>Разрешений не найдено</p>
        </div>
        <small data-perm-status role="status"></small>
        <div class="modal-btns">
          <button type="button" class="btn btn-ghost">Отмена</button>
          <button type="button" class="btn btn-primary" data-save-perms disabled onclick="savePerms({uid})">Сохранить права</button>
        </div>
      </dialog>
    </div>"""

ENTITY_LABELS = {"document":"Документы", "task":"Задача", "info":"База знаний", "administration":"Управление", "user": "Пользователь", "model": "3D-модель", "battery": "АКБ", "warehouse": "Склад", "warehouse_item": "Склад (архив)", "tech_warehouse": "Склад ТЭЧ", "item": "Закупка", "user_session": "Сессия"}
ACTION_LABELS = {
    "download": ("Скачивание", "chip-low"),
    "view": ("Просмотр", "chip-low"),
    "update": ("Изменение", "chip-med"),
    "create": ("Добавление", "chip-low"),
    "delete": ("Удаление", "chip-crit"),
    "restore": ("Восстановление", "chip-low"),
    "logout": ("Выход","chip-low"),
    "login": ("Вход", "chip-high")
}

def _audit_details(row):
    details = row.get("details") or ""
    if row.get("entity_type") == "user":
        import re
        labels = {key: f"{group}: {label}" for group, perms in PERMISSION_GROUPS.items() for key, label in perms.items()}
        if details.startswith("Права · ") or " · права " in details or details.startswith("Создание · "):
            pattern = r"(?<![\w.])(?:" + "|".join(re.escape(k) for k in sorted(labels, key=len, reverse=True)) + r")(?![\w.])"
            details = re.sub(pattern, lambda m: labels[m.group()], details)
    return details


def _render_audit_rows(rows) -> str:
    if not rows: return '<div class="empty">История изменений пуста</div>'
    html = ""
    for r in rows:
        act_label, act_cls = ACTION_LABELS.get(r.get("action"), (r.get("action"), "chip-low"))
        entity_label = ENTITY_LABELS.get(r.get("entity_type"), r.get("entity_type"))
        details = _esc(_audit_details(r))
        uname = _esc(r.get("user_name") or "—")
        dt = _esc(r.get("created_at") or "")
        
        rollback_btn = ""
        if r.get("entity_type") != "warehouse_item" and r.get("old_data") and r.get("action") not in ("create", "login"):
            rollback_btn = f'<button class="btn btn-ghost btn-sm" onclick="rollbackAudit({r["id"]})" title="Откатить">↺</button>'
            
        html += f"""
        <tr data-action="{r.get('action')}">
          <td class="cell-date">{dt}</td>
          <td class="cell-user">{uname}</td>
          <td><span class="chip {act_cls}">{act_label}</span></td>
          <td class="cell-entity">{entity_label}</td>
          <td class="cell-details">{details}</td>
          <td class="cell-action">{rollback_btn}</td>
        </tr>"""
    return html


def _render_visit_rows(rows) -> str:
    if not rows: return '<div class="empty">Посещений пока нет</div>'
    html = ""
    for r in rows:
        uname = _esc(r.get("user_name") or "Гость")
        path = _esc(r.get("path") or "")
        ip = _esc(r.get("ip") or "unknown")
        dt = _esc(r.get("created_at") or "")
        
        display_path = path
        if path == "/": display_path = "Главная (Дашборд)"
        elif path == "/registry": display_path = "Реестр закупок"
        elif path == "/uchet/warehouse": display_path = "Склад"
        elif path == "/uchet/tech-warehouse": display_path = "Склад ТЭЧ"
        elif path == "/kiosk": display_path = "Киоск (ТЭЧ)"
        elif path == "/uchet/akb": display_path = "АКБ"
        elif path == "/admin": display_path = "Админка"
        elif path == "/search": display_path = "Поиск"
        
        html += f"""
        <tr>
          <td class="cell-date">{dt}</td>
          <td class="cell-user">{uname}</td>
          <td class="cell-entity"><span style="color:var(--text-primary)">{display_path}</span></td>
          <td class="cell-details" style="font-family:var(--font-mono);font-size:11px;color:var(--text-muted)">{ip}</td>
        </tr>"""
    return html


ADMIN_HTML = r"""<!DOCTYPE html>
<html lang="ru"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<meta name="theme-color" content="#09090b"><title>Админ-панель · Реестр закупок</title>
<script>__THEME_INIT__</script>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:var(--font-sans);color:var(--text-primary);background:var(--bg-base);padding:20px 14px 80px;}
.wrap{max-width:1180px;margin:0 auto;display:flex;flex-direction:column;gap:16px}
.header{display:flex;align-items:center;gap:12px;padding:12px 16px}
.logo{width:36px;height:36px;border-radius:var(--radius-sm);background:var(--surface-1);display:flex;align-items:center;justify-content:center;font-size:18px;}
h1{font-size:15px;font-weight:600;letter-spacing:-.02em;}
.status{font-size:12px;color:var(--text-secondary);margin-top:2px;display:flex;align-items:center;gap:6px}
.dot{width:6px;height:6px;border-radius:50%;}

.tabs {display: flex; gap: 4px; padding: 4px; background: var(--surface-1); border-radius: var(--radius-md); overflow-x: auto;}
.tab-btn {flex: 1; padding: 10px; border-radius: var(--radius-sm); border: none; font-family: inherit; font-size: 13px; font-weight: 500; color: var(--text-secondary); background: transparent; cursor: pointer; transition: 0.15s; display: flex; align-items: center; justify-content: center; gap: 8px; white-space: nowrap;}
.tab-btn:hover { color: var(--text-primary); }
.tab-btn.active { background: var(--surface-2); color: var(--text-primary); font-weight: 600;}
.tab-content { display: none; flex-direction: column; gap: 16px; }
.tab-content.active { display: flex; animation: fadeIn 0.2s ease-out; }
@keyframes fadeIn { from { opacity: 0; transform: translateY(4px); } to { opacity: 1; transform: translateY(0); } }

.panel{padding:16px;background:var(--surface-0);border:1px solid var(--border-color);border-radius:var(--radius-md);}
.panel h2{font-size:12px;font-weight:600;text-transform:uppercase;letter-spacing:.05em;color:var(--text-secondary);margin-bottom:16px;}

.add-user-box{margin-bottom:16px;padding:12px;background:var(--surface-1);border-radius:var(--radius-sm);border:1px solid var(--border-color);}
.add-user-summary{cursor:pointer;font-size:13px;font-weight:500;color:var(--text-primary);user-select:none;list-style:none;display:flex;align-items:center;gap:6px;}
.add-user-summary::-webkit-details-marker{display:none}
.add-user-summary::before{content:'+';font-size:16px;font-weight:600;color:var(--text-secondary);}
.add-user-box[open] .add-user-summary::before{content:'-';}
.user-form{margin-top:16px;display:flex;flex-direction:column;gap:12px}
.user-form-row{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.user-form-row .input{flex:1;min-width:130px}
.user-form-row .select{width:auto;min-width:140px}

.admin-row .user-row{padding-bottom:8px}
.admin-lists{display:flex;align-items:center;gap:4px 20px;flex-wrap:wrap;font-size:12px;color:var(--text-secondary)}
.admin-lists label{min-height:38px}
.user-form [hidden]{display:none!important}
.user-list{display:flex;flex-direction:column;gap:8px;}
.user-item:not(details){padding:12px 16px;}
.user-row{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;flex:1;}
.user-info{display:flex;align-items:center;gap:8px;flex-wrap:wrap;min-width:0;flex:1}
.user-name{font-size:13px;font-weight:500;color:var(--text-primary);white-space:nowrap}
.user-actions{display:flex;gap:4px;flex-shrink:0;}
.user-desc{font-size:12px;color:var(--text-secondary);margin-top:4px}

.perm-checks { display: flex; flex-direction: column; gap: 24px; }
.perm-group-container { display: flex; flex-direction: column; gap: 8px; }
.perm-group-title { font-size: 11px; font-weight: 700; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.05em; border-bottom: 1px solid var(--border-color); padding-bottom: 4px; }
.perm-group-checks { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 12px; }
.perm-check { display: flex; align-items: center; gap: 8px; cursor: pointer; user-select: none; font-size: 13px; color: var(--text-primary); }

/* Стили для фильтров в истории */
.audit-filters { display: flex; gap: 8px; flex-wrap: wrap; padding: 12px 16px; border-bottom: 1px solid var(--border-color); }
.filter-chip { padding: 4px 12px; border-radius: 20px; border: 1px solid var(--border-color); background: var(--surface-1); color: var(--text-secondary); font-size: 12px; font-weight: 500; cursor: pointer; transition: 0.15s; }
.filter-chip:hover { border-color: var(--text-secondary); color: var(--text-primary); }
.filter-chip.active { background: var(--text-primary); color: var(--bg-base); border-color: var(--text-primary); }

.audit-search{padding:12px 16px;border-bottom:1px solid var(--border-color)}
.audit-table{width:100%;border-collapse:collapse;font-size:13px}
.audit-table th{text-align:left;padding:10px 16px;font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:.04em;color:var(--text-secondary);border-bottom:1px solid var(--border-color);background:var(--surface-1);}
.audit-table td{padding:12px 16px;border-bottom:1px solid var(--border-color);vertical-align:top}
.audit-table tbody tr:hover td{background:var(--surface-1)}
.audit-table tbody tr:last-child td{border-bottom:none}
.cell-date{font-family:var(--font-mono);color:var(--text-muted);font-size:11px;white-space:nowrap}
.cell-user{color:var(--text-primary);font-weight:500;white-space:nowrap}
.cell-entity{color:var(--text-secondary);font-size:12px;white-space:nowrap}
.cell-details{color:var(--text-primary);font-size:12.5px;overflow-wrap:anywhere}
.cell-action{width:60px;text-align:right}

.empty{padding:40px;text-align:center;color:var(--text-secondary);font-size:13px}

.modal-overlay{display:none;position:fixed;inset:0;background:rgba(0,0,0,0.6);backdrop-filter:blur(4px);z-index:150;align-items:center;justify-content:center;padding:20px;}
.modal-overlay.show{display:flex;}
.modal{width:100%;max-width:400px;padding:24px;border-radius:var(--radius-lg);background:var(--surface-0);border:1px solid var(--border-color);box-shadow:0 20px 60px -20px rgba(0,0,0,0.8);}
.modal h3{font-size:15px;font-weight:600;color:var(--text-primary);margin-bottom:16px;}
.modal h3 span{color:var(--accent)}
.modal-body{margin-bottom:20px;display:flex;flex-direction:column;gap:12px}
.modal-hint{font-size:12px;color:var(--text-muted)}
.modal-btns{display:flex;gap:10px;justify-content:flex-end}

.audit-cards{display:none;flex-direction:column;padding:0;gap:0;background:var(--surface-0);}
.audit-card{padding:16px;border-bottom:1px solid var(--border-color);display:flex;flex-direction:column;gap:8px;}
.audit-card:last-child{border-bottom:none;}
.audit-card-head{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
.audit-card-when{font-size:11px;color:var(--text-muted);font-family:var(--font-mono);}
.audit-card-who{font-size:13px;color:var(--text-primary);font-weight:500}
.audit-card-details{font-size:12.5px;color:var(--text-primary);overflow-wrap:anywhere;line-height:1.5}

.toasts{position:fixed;top:16px;right:16px;z-index:200;display:flex;flex-direction:column;gap:8px;pointer-events:none;}
.toast{background:var(--surface-0);border:1px solid var(--border-color);color:var(--text-primary);padding:12px 16px;border-radius:var(--radius-md);font-size:13px;min-width:240px;max-width:340px;box-shadow:0 10px 40px -10px rgba(0,0,0,0.5);transform:translateX(120%);transition:transform .25s;pointer-events:auto;display:flex;align-items:flex-start;gap:10px;}
.toast.show{transform:translateX(0)}
.toast.success{border-left:3px solid var(--success)}
.toast.error{border-left:3px solid var(--danger)}
.toast.info{border-left:3px solid var(--accent)}

.btn-download {
  display: inline-flex; align-items: center; justify-content: center; gap: 8px;
  padding: 12px 20px; border-radius: var(--radius-md); font-size: 13px; font-weight: 600;
  text-decoration: none; transition: 0.2s; cursor: pointer; border: 1px solid transparent;
  background: var(--surface-1); color: var(--text-primary); border-color: var(--border-color);
  flex: 1; min-width: 200px;
}
.btn-download:hover { background: var(--surface-2); border-color: var(--text-secondary); }

@media(max-width:760px){
  body{padding:10px 10px calc(80px + env(safe-area-inset-bottom, 0px));}
  .wrap{gap:12px;}
  .header{padding:10px 12px;gap:8px;}
  h1{font-size:14px;}
  .tab-btn{padding:10px;font-size:12px;}
  .panel{padding:14px;}
  .input,.select{font-size:16px;padding:10px 12px;min-height:44px}
  .user-form-row{flex-direction:column;align-items:stretch}
  .user-form-row .input,.user-form-row .select{width:100%}
  .user-form-row .btn{min-height:44px}

  .audit-table{display:none}
  .audit-cards{display:flex}
  .toasts{top:10px;right:10px;left:10px}
  .toast{min-width:auto;max-width:none}
  .modal-btns{flex-direction:column-reverse}
  .modal-btns .btn{width:100%;justify-content:center;min-height:44px}
  .btn-download { width: 100%; }
}
__DRAWER_CSS__
</style><link rel="stylesheet" href="/static/admin.css"><script defer src="/static/js/admin.js?v=53"></script></head>
<body class="admin3" data-more="__MORE__" data-report-zone="__REPORT_ZONE__" data-admin-id="__ADMIN_ID__">
__DRAWER_HTML__
<div class="toasts" id="toasts"></div>
<div class="wrap">
  <div class="glass header">
    <button class="burger" onclick="toggleDrawer()">☰</button>
    <div class="logo">3.0</div>
    <div>
      <h1>Администрирование</h1>
      <div class="status"><span class="dot" style="background:var(--warning)"></span><span><span id="summary">Управление сайтом</span></span></div>
    </div>
  </div>

  <nav class="tabs" aria-label="Администрирование">__ADMIN_TABS__</nav>
  <select class="select admin-jump" aria-label="Раздел администрирования"
          onchange="location.assign('?tab='+this.value)">__ADMIN_OPTIONS__</select>
  <div id="alerts" role="status" __ALERT_STATE__></div>
  <div id="adminPage" hidden></div>
  <div id="tab-users" class="tab-content __CONTENT_USERS__">
    <div class="panel">
      <div class="ux-tools"><input id="findUser" class="input search" type="search" placeholder="Найти пользователя" aria-label="Найти пользователя"><button id="userReset" class="btn" hidden>Сбросить</button><small id="userFound" role="status">Найдено __USERS_COUNT__ из __USERS_COUNT__</small></div>
      <h2>Учетные записи (__USERS_COUNT__)</h2>
      <details class="add-user-box">
        <summary class="add-user-summary">Добавить пользователя</summary>
        <form method="POST" action="/api/admin/users" class="user-form" inert>
          <div class="user-form-row">
            <input type="text" name="username" class="input" placeholder="Имя / позывной" required maxlength="80">
            <input type="password" name="password" class="input" placeholder="Пароль (опц.)" autocomplete="new-password">
            <select name="role" class="select">
              <option value="user">Пользователь</option>
              <option value="admin">Администратор</option>
            </select>
            <button type="submit" class="btn btn-primary">Добавить</button>
          </div>
          <div hidden id="newAdminLists">__ADMIN_LISTS__</div>
          <div class="perm-checks">__ADD_CHECKS__</div>
          <p style="font-size:11px;color:var(--text-muted);margin-top:8px">
            Без пароля — только имя. С паролем — может войти. Права применяются к роли «Пользователь».
          </p>
        </form>
      </details>
      <div class="user-list" inert>__USER_ROWS__</div>
    </div>
  </div>

  <div id="tab-history" class="tab-content __CONTENT_HISTORY__">
    <div class="panel" style="padding:0;overflow:hidden">
      
      <!-- ФИЛЬТРЫ ИСТОРИИ -->
      <div class="audit-filters">
        <button class="filter-chip active" onclick="setAuditFilter('all', this)">Все</button>
        <button class="filter-chip" onclick="setAuditFilter('create', this)">Создание</button>
        <button class="filter-chip" onclick="setAuditFilter('update', this)">Изменение</button>
        <button class="filter-chip" onclick="setAuditFilter('delete', this)">Удаление</button>
        <button class="filter-chip" onclick="setAuditFilter('view', this)">Просмотр</button>
        <button class="filter-chip" onclick="setAuditFilter('login', this)">Входы</button>
      </div>

      <div class="audit-search">
        <input type="text" id="auditSearch" class="input" aria-label="Поиск по истории" placeholder="Поиск по истории (пользователь, детали)…">
      </div>
      <table class="audit-table">
        <thead><tr>
          <th>Когда</th><th>Кто</th><th>Действие</th><th>Объект</th><th>Детали</th><th></th>
        </tr></thead>
        <tbody id="auditBody">__AUDIT_ROWS__</tbody>
      </table>
      <div class="audit-cards" id="auditCards">__AUDIT_CARDS__</div>
    </div>
  </div>

  <div id="tab-visits" class="tab-content __CONTENT_VISITS__">
    <div class="panel" style="padding:0;overflow:hidden">
      <div class="audit-search">
        <input type="text" id="visitSearch" class="input" aria-label="Поиск по посещениям" placeholder="Поиск по посещениям…">
      </div>
      <table class="audit-table">
        <thead><tr>
          <th>Когда</th><th>Кто</th><th>Страница</th><th>IP-адрес</th>
        </tr></thead>
        <tbody id="visitBody">__VISIT_ROWS__</tbody>
      </table>
      <div class="audit-cards" id="visitCards">__VISIT_CARDS__</div>
    </div>
  </div>
</div>

<div id="pwdModal" class="modal-overlay editor-sheet" onclick="if(event.target===this)closePwdModal()">
  <div class="modal" role="dialog" aria-modal="true" aria-labelledby="pwdModalTitle">
    <div class="sheet-heading"><h3 id="pwdModalTitle">Пароль для <span id="pwdName"></span></h3><button type="button" class="sheet-x" aria-label="Закрыть">×</button></div>
    <div class="sheet-scroll">
      <div class="modal-body">
        <input type="password" id="pwdInput" class="input" placeholder="Новый пароль" autocomplete="new-password">
        <input type="password" id="pwdConfirm" class="input" placeholder="Повторите пароль" autocomplete="new-password">
        <p class="modal-hint">Оставьте пустым чтобы запретить вход</p>
      </div>
    </div>
    <div class="modal-btns">
      <button class="btn btn-ghost" onclick="closePwdModal()">Отмена</button>
      <button class="btn btn-primary" onclick="savePwd()">Сохранить</button>
    </div>
  </div>
</div>

<div id="rollbackModal" class="modal-overlay" onclick="if(event.target===this)closeRollbackModal()">
  <div class="modal">
    <h3>Откатить изменение?</h3>
    <p style="font-size:13px;color:var(--text-secondary);margin-bottom:20px;line-height:1.5;">Система вернет данные в состояние, которое было до выбранного действия. Это действие также будет записано в историю.</p>
    <div class="modal-btns">
      <button class="btn btn-ghost" onclick="closeRollbackModal()">Отмена</button>
      <button class="btn btn-primary" id="rollbackConfirmBtn" onclick="confirmRollback()">Откатить</button>
    </div>
  </div>
</div>



<script>
let currentAuditFilter = 'all';

let rollbackLogId = null;
function rollbackAudit(id) { rollbackLogId = id; document.getElementById('rollbackModal').classList.add('show'); }
function closeRollbackModal() { document.getElementById('rollbackModal').classList.remove('show'); rollbackLogId = null; }
async function confirmRollback() {
  if (!rollbackLogId) return;
  const btn = document.getElementById('rollbackConfirmBtn'); btn.disabled = true; btn.textContent = '...';
  try {
    const r = await fetch(`/api/admin/audit/${rollbackLogId}/rollback`, {method: 'POST'});
    if (!r.ok) { const err = await r.json().catch(()=> ({})); throw new Error(err.detail || 'Ошибка'); }
    toast('Успешно откачено', 'success'); setTimeout(() => location.reload(), 600);
  } catch(e) { toast(e.message, 'error'); } finally { btn.disabled = false; btn.textContent = 'Откатить'; closeRollbackModal(); }
}

function applyKioskMode(root) {
  const box=root.querySelector('[data-perm="kiosk"],[name="perm"][value="kiosk"]');
  if(!box)return;
  const role=root.querySelector('[name="role"]');
  if(role){
    const admin=role.value==='admin';
    root.querySelector('.perm-checks').hidden=admin;
    root.querySelector('#newAdminLists').hidden=!admin;
    box.disabled=admin;
    if(box.disabled)box.checked=false;
    root.querySelector('[name="password"]').required=box.checked;
  }
  root.querySelectorAll('input[data-perm],input[name="perm"]').forEach(el=>{
    if(el!==box)el.disabled=box.checked || role?.value==='admin';
  });
  const badge=root.querySelector('.user-info .chip');
  if(badge){
    badge.textContent=box.defaultChecked?'Киоск':'Пользователь';
    root.querySelector('[data-role-label]').textContent=box.checked?'Киоск':'Пользователь';
  }
}
document.querySelectorAll('.account-row,form.user-form').forEach(root=>{
  applyKioskMode(root);
  if(root.matches('form'))root.addEventListener('change',()=>applyKioskMode(root));
});
document.querySelectorAll('.admin-row input[data-list]').forEach(box=>{
  box.onchange=async()=>{
    const uid=box.closest('[data-uid]').dataset.uid;
    box.disabled=true;
    try {
      const r=await fetch('/api/admin/users/'+uid+'/visibility',{
        method:'PATCH', headers:{'Content-Type':'application/json'},
        body:JSON.stringify({section:box.dataset.list,visible:box.checked})
      });
      if(!r.ok)throw Error();
      box.checked=(await r.json()).visible;
      toast('Настройка списка сохранена','success');
    }catch{
      box.checked=!box.checked;
      toast('Не удалось сохранить настройку. Обновите страницу.','error');
    }finally{box.disabled=false;}
  };
});
function togglePerm(uid) {
  const item=document.querySelector(`.account-row[data-uid="${uid}"]`);
  if(!item)return;
  applyKioskMode(item);
  const changes=[...item.querySelectorAll('input[data-perm]')].filter(c=>c.checked!==c.defaultChecked);
  item.querySelector('[data-save-perms]').disabled=!changes.length;
  item.querySelector('[data-perm-status]').textContent=changes.length?'Несохранённых изменений · '+changes.length:'';
}

async function savePerms(uid) {
  const item=document.querySelector(`.account-row[data-uid="${uid}"]`);
  if(!item)return;
  const btn=item.querySelector('[data-save-perms]');
  if(btn.disabled)return;
  const root=item.querySelector('.perm-checks');
  const release=workUI.start(root,btn);
  if(!release)return;
  try {
    // Поиск и режим киоска меняют только представление. Передаём также скрытые отметки.
    const checks=[...root.querySelectorAll('input[data-perm]')];
    const perms=checks.filter(c=>c.checked).map(c=>c.dataset.perm);
    const r=await fetch('/api/admin/users/'+uid+'/permissions',{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({permissions:perms})});
    if(!r.ok)throw Error((await r.json()).detail||'Не удалось сохранить права');
    checks.forEach(c=>c.defaultChecked=c.checked);
    workUI.clean(root);
    item.querySelector('dialog').close();
    toast('Права сохранены','success');
  }catch(e){
    item.querySelector('[data-perm-status]').textContent=e.message+' · Изменения не сохранены';
  }finally{
    release();
    if(!workUI.dirty(root))togglePerm(uid);
  }
}
async function deleteUser(uid, name) {
  if (!await workUI.ask(`Удалить пользователя "${name}"?`, "Удалить", true)) return;
  try { const r = await fetch(`/api/admin/users/${uid}`, {method: 'DELETE'}); if (!r.ok) { toast((await r.json()).detail||'Ошибка', 'error'); return; } toast('Удалено', 'success'); setTimeout(() => location.reload(), 400); } catch(e) { toast('Ошибка', 'error'); }
}
let pwdUserId = null;
function openPwdModal(uid, name) { pwdUserId = uid; document.getElementById('pwdName').textContent = name; document.getElementById('pwdInput').value = ''; document.getElementById('pwdConfirm').value = ''; workUI.track(document.getElementById('pwdModal')); document.getElementById('pwdModal').classList.add('show'); }
async function closePwdModal(saved=false) {
  const box=document.getElementById('pwdModal');
  if(!saved&&!await workUI.discard(box))return;
  workUI.clean(box);box.classList.remove('show');pwdUserId=null;
  document.getElementById('pwdInput').value=document.getElementById('pwdConfirm').value='';
}
async function savePwd() {
  const pwd = document.getElementById('pwdInput').value; const conf = document.getElementById('pwdConfirm').value;
  if (pwd !== conf) { toast('Пароли не совпадают', 'error'); return; }
  if (pwd && pwd.length < 4) { toast('Минимум 4 символа', 'error'); return; }
  const release=workUI.start(document.getElementById('pwdModal'));if(!release)return;
  try { const r = await fetch(`/api/admin/users/${pwdUserId}/password`, { method: 'PATCH', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({password: pwd}) }); if (!r.ok) { toast((await r.json()).detail||'Ошибка', 'error'); return; } toast(pwd ? 'Пароль установлен' : 'Вход отключён', 'success'); closePwdModal(true); setTimeout(() => location.reload(), 400); } catch(e) { toast('Ошибка', 'error'); } finally {release();}
}

// Умный поиск и фильтры для истории
function applyAuditFilters() {
  const q = document.getElementById('auditSearch').value.toLowerCase().trim();
  
  document.querySelectorAll('#auditBody tr,#auditCards .audit-card').forEach(tr => {
    const action = tr.dataset.action;
    const text = tr.textContent.toLowerCase();
    const matchAction = (currentAuditFilter === 'all' || action === currentAuditFilter);
    const matchText = text.includes(q);
    tr.style.display = (matchAction && matchText) ? '' : 'none';
  });
}

function setAuditFilter(filter, btn) {
  currentAuditFilter = filter;
  document.querySelectorAll('.audit-filters .filter-chip').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  applyAuditFilters();
}

document.getElementById('auditSearch').addEventListener('input', applyAuditFilters);

// Поиск в посещениях (простой)
document.getElementById('visitSearch').addEventListener('input', (e) => {
  const q = e.target.value.toLowerCase().trim();
  document.querySelectorAll('#visitBody tr,#visitCards .audit-card').forEach(tr => {
    tr.style.display = tr.textContent.toLowerCase().includes(q) ? '' : 'none';
  });
});

document.addEventListener('keydown', e => { if (e.key === 'Escape') { if (document.getElementById('pwdModal').classList.contains('show')) closePwdModal(); if (document.getElementById('rollbackModal').classList.contains('show')) closeRollbackModal(); } });
</script>
</body></html>"""


def render_admin_page(users: list, audit_rows: list, visit_rows: list, active_tab: str = "users") -> str:
    add_checks = ""
    for group_name, group_perms in PERMISSION_GROUPS.items():
        add_checks += f'<div class="perm-group-container"><div class="perm-group-title">{group_name}</div><div class="perm-group-checks">'
        for key, label in group_perms.items():
            add_checks += f'<label class="perm-check"><input type="checkbox" name="perm" value="{key}"> {label}</label>'
        add_checks += '</div></div>'

    links, options = [], []
    for key, title in ADMIN_SECTIONS.items():
        active = " active" if key == active_tab else ""
        current = ' aria-current="page"' if key == active_tab else ""
        selected = " selected" if key == active_tab else ""
        links.append(f'<a href="?tab={key}" class="tab-btn{active}"{current}>{title}</a>')
        options.append(f'<option value="{key}"{selected}>{title}</option>')

    user_rows = "".join(_render_user_row(u) for u in users)
    audit_rows_html = _render_audit_rows(audit_rows)
    visit_rows_html = _render_visit_rows(visit_rows)

    audit_cards = ""
    if not audit_rows:
        audit_cards = '<div class="empty">История изменений пуста</div>'
    else:
        for r in audit_rows:
            act_label, act_cls = ACTION_LABELS.get(r.get("action"), (r.get("action"), "chip-low"))
            entity_label = ENTITY_LABELS.get(r.get("entity_type"), r.get("entity_type"))
            
            rollback_btn = ""
            if r.get("entity_type") != "warehouse_item" and r.get("old_data") and r.get("action") not in ("create", "login"):
                rollback_btn = f'<button class="btn btn-ghost btn-sm" onclick="rollbackAudit({r["id"]})" style="margin-top:6px">↺ Откатить</button>'
                
            audit_cards += f"""
            <div class="audit-card" data-action="{r.get('action','')}">
              <div class="audit-card-head">
                <span class="audit-card-who">{_esc(r.get("user_name") or "—")}</span>
                <span class="chip {act_cls}">{act_label}</span>
              </div>
              <div class="audit-card-details">{_esc(_audit_details(r))}</div>
              <div class="audit-card-when">{_esc(r.get("created_at") or "")} · {entity_label}</div>
              {rollback_btn}
            </div>"""

    visit_cards = ""
    if not visit_rows:
        visit_cards = '<div class="empty">Посещений пока нет</div>'
    else:
        for r in visit_rows:
            uname = _esc(r.get("user_name") or "Гость")
            path = _esc(r.get("path") or "")
            ip = _esc(r.get("ip") or "unknown")
            dt = _esc(r.get("created_at") or "")
            
            display_path = path
            if path == "/": display_path = "Главная"
            elif path == "/registry": display_path = "Реестр"
            elif path == "/uchet/warehouse": display_path = "Склад"
            elif path == "/uchet/tech-warehouse": display_path = "Склад ТЭЧ"
            elif path == "/kiosk": display_path = "Киоск (ТЭЧ)"
            elif path == "/uchet/akb": display_path = "АКБ"
            elif path == "/admin": display_path = "Админка"
            elif path == "/search": display_path = "Поиск"

            visit_cards += f"""
            <div class="audit-card" data-action="{r.get('action','')}">
              <div class="audit-card-head">
                <span class="audit-card-who">{uname}</span>
                <span style="font-family:var(--font-mono);font-size:11px;color:var(--text-muted)">{ip}</span>
              </div>
              <div class="audit-card-details" style="font-weight:500;margin-top:4px">📍 {display_path}</div>
              <div class="audit-card-when">{dt}</div>
            </div>"""

    tab_users_cls = "active" if active_tab == "users" else ""
    tab_history_cls = "active" if active_tab == "history" else ""
    tab_visits_cls = "active" if active_tab == "visits" else ""

    return (
        ADMIN_HTML
        .replace("__ALERT_STATE__", 'class="checking" aria-label="Проверяем состояние сервера"' if active_tab == "users" else "hidden")
        .replace("__ADMIN_TABS__", "".join(links))
        .replace("__ADMIN_OPTIONS__", "".join(options))
        .replace("__USERS_COUNT__", str(len(users)))
        .replace("__ADMIN_LISTS__", _admin_lists())
        .replace("__ADD_CHECKS__", add_checks)
        .replace("__USER_ROWS__", user_rows)
        .replace("__AUDIT_ROWS__", audit_rows_html)
        .replace("__AUDIT_CARDS__", audit_cards)
        .replace("__VISIT_ROWS__", visit_rows_html)
        .replace("__VISIT_CARDS__", visit_cards)
        .replace("__TAB_USERS__", tab_users_cls)
        .replace("__TAB_HISTORY__", tab_history_cls)
        .replace("__TAB_VISITS__", tab_visits_cls)
        .replace("__CONTENT_USERS__", tab_users_cls)
        .replace("__CONTENT_HISTORY__", tab_history_cls)
        .replace("__CONTENT_VISITS__", tab_visits_cls)
    )
