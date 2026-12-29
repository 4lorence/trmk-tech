"""Сенсорный киоск выдачи со склада ТЭЧ."""
from hashlib import sha256
from pathlib import Path

from inventory import CATEGORIES
from templates.shared import MARK, ICONS, install_head, DESIGN_TOKENS, GLASS_SETTINGS_HTML, MOBILE_START
from utils import _esc


# Основные стили встроены, чтобы терминалу не требовался доступ к файлам основного сайта.
WORKSPACE_CSS = (Path(__file__).resolve().parents[1] / "static" / "workspace.css").read_text(encoding="utf-8")


DESIGN_SYSTEM_CSS = (Path(__file__).resolve().parents[1] / "static" / "design-system.css").read_text(encoding="utf-8")
MOBILE_CSS = (Path(__file__).resolve().parents[1] / "static" / "mobile-glass.css").read_text(encoding="utf-8")
MOBILE_JS = (Path(__file__).resolve().parents[1] / "static" / "js" / "mobile-glass.js").read_text(encoding="utf-8")

_STATIC = Path(__file__).resolve().parents[1] / "static"
SCAN_CSS = (_STATIC / "kiosk-scan.css").read_text(encoding="utf-8")
SCAN_JS = "\n".join((_STATIC / "js" / filename).read_text(encoding="utf-8")
                    for filename in ("labels.js", "kiosk-scan.js"))
SCAN_DIALOG = Path(__file__).with_name("kiosk_scan.html").read_text(encoding="utf-8")


def render_kiosk_page(users_list: list, theme_init: str, drawer_css: str, terminal_id: int = 0) -> str:
    users = "".join(
        f'<button type="button" class="user-chip" aria-pressed="false" data-user="{_esc(u)}">{_esc(u)}</button>'
        for u in sorted(users_list, key=str.casefold)
    ) or "<small>Добавьте сотрудников в админ-панели.</small>"
    sections = "".join(f'<option value="{c}">{c.capitalize()}</option>' for c in CATEGORIES)
    return f"""<!DOCTYPE html>
<html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, interactive-widget=resizes-content">
<title>Выдача · ТЭЧ и 3D</title>
{install_head(kiosk=True)}
<script>{theme_init}</script><style>{drawer_css}{WORKSPACE_CSS}{CSS}{DESIGN_SYSTEM_CSS}{MOBILE_CSS}{SCAN_CSS}</style></head>
<body class="kiosk" data-terminal="{terminal_id}" data-version="{KIOSK_VERSION}"><script>{MOBILE_START}</script><main id="screen"><div class="page">
<header>
<div class="brand">{MARK}<b>TRMK <span>TECH</span></b></div>
<div class="grow"><h1>Выдача · ТЭЧ и 3D</h1><small id="count-date">Проверяем дату инвентаризации…</small></div>
<button id="installApp" hidden title="Установить киоск" aria-label="Установить киоск">{ICONS["download"]}<span>Установить</span></button>
<small id="network" role="status">Проверка</small>
<button id="theme" title="Сменить тему" aria-label="Сменить тему">{ICONS["theme"]}</button>
<a href="/logout" title="Выйти" aria-label="Выйти">{ICONS["logout"]}<span>Выйти</span></a></header>
<div id="phoneStrip" role="group" aria-label="Корзины телефонов" hidden></div>
<div id="activity" role="status" hidden></div>
<div id="upgrade" role="status" hidden>Доступна новая версия киоска. <button id="reloadKiosk">Обновить киоск</button></div>
<div id="offline" role="alert" hidden>Не удалось обновить остатки. <button id="retry">Повторить</button></div>

<div class="layout" id="workspace">
<section class="catalog">
<h2><span>1</span> Выберите позицию
<button id="pairButton" type="button" aria-haspopup="dialog" aria-controls="scanDialog">
<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 13v4h3v4m4-8v4h-1m1 3v2m-8-2v2"/></svg>QR-код<b id="phoneCount" hidden></b></button>
<button id="reset" hidden>Сбросить</button></h2>
<div id="picker">
<div class="stock-search"><div class="lookup">{ICONS["search"]}<input type="search" id="searchInput" placeholder="Название или код со сканера" aria-label="Поиск позиции" autocomplete="off"></div>
<button id="syncStock" title="Обновить остатки без сброса корзины" aria-label="Обновить остатки"><svg aria-hidden="true" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M21 12a9 9 0 1 1-3-7l2 2M20 2v5h-5"/></svg> Обновить<small id="stockTime">…</small></button></div>
<div class="filters">
<div id="stockSources" role="group" aria-label="Источник позиций">
<button type="button" data-source="" aria-pressed="true">Все</button>
<button type="button" data-source="tech" aria-pressed="false">Склад ТЭЧ</button>
<button type="button" data-source="3D-печать" aria-pressed="false">3D-печать</button>
</div>
<select id="category" aria-label="Раздел"><option value="">Все разделы</option><option value="tech">Все разделы ТЭЧ</option>{sections}<option value="3D-печать">3D-печать</option></select>
<label><input id="available" type="checkbox"> В наличии</label>
<small id="matches" aria-live="polite"></small><button type="button" id="resetFilters" hidden>Сбросить фильтры</button></div>
<button id="showAllSections" hidden></button>
<div id="resultsList">Загружаем остатки…</div>
</div>
</section>
<div class="checkout" id="checkout">
<section id="recipient">
<h2><span>2</span> Получатель<button type="button" id="selectedUser" hidden></button></h2>
<input type="search" id="findUser" placeholder="Найти сотрудника" aria-label="Поиск сотрудника" autocomplete="off" {"hidden" if len(users_list)<=8 else ""}>
<div class="users-grid">{users}</div><small id="noUsers" hidden>Совпадений нет</small>
</section>
<section id="cartPanel">
<h2><span>3</span> Корзина <b id="cartCount" aria-live="polite">0</b>
<button id="back">↑ Добавить ещё</button></h2>
<button id="leaveScan" hidden></button>
<small id="emptyCart">Нажмите на позицию в списке, чтобы добавить её. Повторное нажатие увеличит количество.</small>
<div id="basket" role="region" aria-label="Позиции в корзине"></div>
</section></div></div></div></main>
<footer>
<div id="banner" role="status" hidden></div>
<div class="issue-bar">
<button id="jump"><span id="jumpLabel">К выбору позиций</span>
<span id="remaining" aria-live="polite"></span></button>
<button id="submitBtn" disabled>Списать</button>
</div>
</footer>
{GLASS_SETTINGS_HTML}
{SCAN_DIALOG}
<script>{JS}</script><script>{SCAN_JS}</script><script>{MOBILE_JS}</script></body></html>"""


CSS = """
*{box-sizing:border-box}
[hidden]{display:none!important}
body{transition:none;margin:0;padding:0;display:grid;grid-template-rows:minmax(0,1fr) auto;height:100vh;height:100dvh;overflow:hidden;background:var(--bg-base);color:var(--text-primary);font:16px/1.4 var(--font-sans);--ink:var(--accent);--amber:#ffce80;--green:#57dfb7;--red:#ffa3a3}
[data-theme=light] body{--ink:var(--accent);--amber:#8b4a04;--green:#047857;--red:#b91c1c;--text-secondary:#52525b}
main{overflow:auto;min-width:0;scroll-padding:12px}
.page,.issue-bar{width:min(1240px,96%);margin:0 auto}
.page{padding:18px 0}
footer{position:relative;background:var(--surface-0);border-top:1px solid var(--border-color);box-shadow:0 -4px 20px #0001;padding:10px 0 calc(10px + env(safe-area-inset-bottom))}
.issue-bar{display:grid;align-items:center;gap:14px;grid-template-columns:minmax(0,1fr) min(40%,360px)}
#jump{display:flex;align-items:center;gap:14px;min-width:0;height:54px;padding:0 12px;text-align:left;background:transparent;border-color:transparent}
#jump:hover{background:var(--surface-1)}
#jumpLabel{color:var(--accent);font-weight:650;flex:none}
#remaining{min-width:0;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
#remaining.error{color:var(--danger)}
#back{display:none}
.catalog h2{min-height:36px}
#resultsList,.users-grid,#basket{scrollbar-gutter:stable}
#basket{overflow:auto;scroll-padding:6px;overflow-anchor:none}
#basket input:focus-visible{outline-offset:-2px}
#basket .remove-line:focus-visible{outline-offset:-3px}
#cartPanel{min-width:0}
@media(min-width:761px) and (min-height:620px){
  .page{height:100%;display:flex;flex-direction:column}
  .page>header,.page>#activity,.page>#upgrade,.page>#offline{flex:none}
  .page .layout{flex:1;min-height:365px;align-items:stretch}
  .catalog,#picker,#cartPanel{display:flex;flex-direction:column;min-height:0}
  #picker{flex:1}
  #picker .lookup,#picker .filters,.catalog h2,#cartPanel h2{flex:none}
  #picker #resultsList{max-height:none;min-height:86px}
  .layout .checkout{min-height:0;grid-template-rows:auto minmax(0,1fr)}
  #recipient .users-grid{max-height:clamp(62px,calc(34dvh - 130px),180px)}
  .layout section{padding:14px 16px}
  .layout h2{margin-bottom:10px}
  #cartPanel #basket{min-height:0}
  #emptyCart{overflow:auto}
}
@media(max-width:760px),(max-height:619px){
  #back{display:block;margin-left:auto;padding:6px;min-height:40px;color:var(--accent);font-size:14px}
  #basket{overflow:visible}
  #cartPanel{scroll-margin:10px}
}
@media(max-width:760px){
  .issue-bar{width:94%;grid-template-columns:minmax(0,1fr) min(46%,210px);gap:8px}
  #jump{flex-direction:column;align-items:flex-start;justify-content:center;gap:2px;padding:0 3px;font-size:14px}
  #remaining{max-width:100%;font-size:13px}
  #jumpLabel{font-size:14px;white-space:nowrap}
  footer #submitBtn{font-size:15px;padding-inline:5px}
}
@media(max-height:480px){
  footer{padding-block:5px}
  footer #submitBtn,#jump{min-height:46px;height:46px}
}
header,.filters,.item-row,h2{display:flex;align-items:center;gap:10px}
header{margin-bottom:20px;gap:14px}
body header a,#theme,#installApp{display:flex;align-items:center;justify-content:center;gap:8px;color:var(--text-secondary);text-decoration:none;background:var(--surface-0);border-color:var(--border-color)}
header a:hover{color:var(--accent)}
.brand{display:flex;align-items:center;gap:9px;font-size:17px;letter-spacing:.03em;padding-right:20px;border-right:1px solid var(--border-color)}
.brand span{color:var(--success)}
.stock-search{display:flex;align-items:stretch;gap:8px;flex:none}
.lookup{position:relative;min-width:0;flex:1}
#syncStock{font-size:13px;min-width:98px;padding:3px 6px;color:var(--accent)}
#stockTime{font-size:12px;font-variant-numeric:tabular-nums}
#showAllSections{flex:none;color:var(--ink);font-size:14px;margin-bottom:6px}
@media(max-width:480px){#picker #searchInput{padding-left:10px;font-size:16px}.lookup svg{display:none}}
.lookup svg{position:absolute;top:50%;left:16px;transform:translateY(-50%);color:var(--text-muted)}
#searchInput{padding-left:44px;min-height:52px}
#reset{margin-left:auto;font-size:14px;background:none;border:none;color:var(--accent);padding:4px;min-height:36px}
.filters{flex-wrap:wrap}
.filters label{display:flex;align-items:center;gap:7px;min-height:44px;cursor:pointer;font-size:14px}
#stockSources{display:flex;align-items:stretch;gap:2px;background:var(--surface-1);padding:3px;border-radius:13px;flex:1 0 auto;max-width:100%}
#stockSources button{flex:1 0 auto;box-shadow:none;padding:6px 9px;border:0;border-radius:10px;font-size:14px;min-height:40px;background:transparent;color:var(--text-secondary)}
#stockSources button[aria-pressed=true]{background:var(--surface-0);box-shadow:var(--shadow-sm);color:var(--accent)}
#picker .filters{gap:6px 10px;margin:9px 0}
#picker .filters select{min-width:0;max-width:min(170px,62%)}
#picker #resultsList .print-totals{color:var(--text-secondary);text-transform:none;font-variant-numeric:tabular-nums;line-height:1.35}
@media(max-width:980px){
  #stockSources{flex-basis:100%}
  #stockSources button{font-size:13px;padding:5px 3px}
}
#available{width:19px;height:19px;accent-color:#315fd5}
#matches{margin-left:auto}
#banner{line-height:1.55}
section{box-shadow:var(--shadow-sm)}
#resultsList:has(.item-row){border-top:1px solid var(--border-color)}
#resultsList .balance{font-size:15px;border-radius:9px;padding:6px 10px;background:#16b99014}
#resultsList .item-row:disabled .balance{background:var(--surface-2)}
#resultsList small{margin-top:3px;font-weight:400;text-transform:capitalize;color:var(--text-muted)}
#resultsList .item-row[aria-pressed=true]{border-radius:11px}
@media(max-width:980px){.brand b{display:none}.brand{border:0;padding:0}}
@media(max-width:760px){
  header a span,#installApp span{display:none}
  body header a,#theme,#installApp{width:42px;padding:4px;flex:none}
  #count-date{font-size:12px}
  .filters select{flex:1}
  .filters #matches{flex-basis:100%;text-align:left}
  h2{flex-wrap:wrap}
  #reset{font-size:13px}
}
@media(max-width:380px){header h1{font-size:17px}.catalog h2{font-size:16px;gap:6px}}

h2 span{display:grid;place-items:center;background:var(--accent-glow);color:var(--ink);border-radius:12px;width:48px;height:48px;flex:none}
.grow{flex:1;min-width:0;overflow-wrap:anywhere}
h1,h2,p{margin:0}
h1{font-size:clamp(20px,3vw,26px);letter-spacing:-.6px}
h2{font-size:18px;margin-bottom:16px}
h2 span{width:28px;height:28px;font-size:14px;border-radius:9px}
small,#remaining{display:block;color:var(--text-secondary);font-size:14px}
button,input:not([type=checkbox]),select,header a{min-height:46px;padding:10px 14px;border-radius:11px;color:inherit;background:var(--surface-1);border:1px solid var(--border-focus);font:inherit;min-width:0}
button,select{cursor:pointer;touch-action:manipulation}
button{font-weight:550;overflow-wrap:anywhere}
button:hover:enabled,button[aria-pressed=true]{border-color:var(--accent);background:var(--accent-glow)}
button[aria-pressed=true]{color:var(--text-primary);box-shadow:inset 0 0 0 1px var(--accent)}
:focus-visible{outline:3px solid var(--accent);outline-offset:1px}
button:disabled{opacity:.55;cursor:default}
input{width:100%}
input::placeholder{color:var(--text-secondary)}
#activity,#upgrade,#offline,#banner{border-radius:12px;padding:13px 16px;margin-bottom:16px;font-weight:600;overflow-wrap:anywhere}
#activity,#upgrade{color:var(--amber);background:#f59e0b14;border:1px solid #d9902966;border-left:4px solid #e5991e}
#offline,#banner.error,#remaining.error{color:var(--red)}
#offline{background:#ef44441a}
#banner{position:absolute;bottom:100%;margin-bottom:6px;max-height:35dvh;overflow:auto;left:50%;transform:translateX(-50%);width:min(94%,660px);background:var(--surface-0);box-shadow:var(--shadow-lg);border:1px solid currentColor;color:var(--green);z-index:10;pointer-events:none}
.layout{display:grid;grid-template-columns:1.35fr 1fr;gap:16px;align-items:start}
section{padding:20px;background:var(--surface-0);border:1px solid var(--border-color);border-radius:18px;min-width:0}
.checkout{display:grid;gap:16px;min-width:0}
.filters{justify-content:space-between;margin:12px 0}
.filters select{max-width:70%}
#matches{text-align:right}
#resultsList,.users-grid{overflow:auto;padding:4px;scroll-padding:5px}
#resultsList{max-height:clamp(260px,56vh,680px)}
.item-row{width:100%;text-align:left;background:transparent;border:0;border-bottom:1px solid var(--border-color);padding:13px 8px;border-radius:0}
.item-row:hover:enabled{border-radius:10px}
.balance{font-variant-numeric:tabular-nums;color:var(--green);max-width:40%;text-align:right}
.item-row:disabled .balance{color:var(--text-secondary)}
.users-grid{display:flex;flex-wrap:wrap;gap:8px;max-height:24vh;margin-top:8px}
.user-chip{flex:auto}
.user-chip[aria-pressed=true]::before{content:'✓ ';color:var(--success)}
#resultsList .item-row:disabled{opacity:.72}

#cartCount{background:var(--accent-glow);color:var(--accent);border-radius:16px;font-size:15px;padding:4px 10px}
.cart-line{border-top:1px solid var(--border-color);padding:12px 0;display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center;gap:6px 10px}
.cart-line small{font-size:13px}
.cart-line .kit-size:not([hidden]){display:block;width:fit-content;margin-top:4px;padding:3px 8px;border-radius:7px;background:var(--accent-glow);color:var(--text-primary);font-size:14px;font-weight:600}
.cart-line.invalid .line-note,.remove-line{color:var(--danger)}
.cart-line.invalid input{border-color:var(--danger)}
.stepper{display:flex;gap:5px;align-items:center}
.stepper button{width:42px;font-size:21px;padding:4px;min-height:44px}
.stepper input{width:86px;padding:8px 3px;text-align:center;appearance:textfield;min-height:44px}
.stepper input::-webkit-inner-spin-button{appearance:none}
.remove-line{background:transparent;border-color:transparent}
.line-note{grid-column:1/-1}

#checkout{scroll-margin:12px}
#resultsList .item-row[aria-pressed=true] small{color:var(--success)}
@media(max-width:1100px){
  .cart-line{grid-template-columns:minmax(0,1fr)}
  .stepper input{flex:1}
}
#submitBtn{background:#315fd5;color:white;font-size:17px;width:100%;min-height:54px;border:none}
#submitBtn:enabled:hover{background:#234ec0}
#submitBtn:disabled{background:var(--surface-2);color:var(--text-secondary);opacity:1}
@media(max-width:760px){
.layout{grid-template-columns:minmax(0,1fr)}
.page{padding-top:14px;width:94%}section{padding:14px}
.brand{display:none}header{gap:6px;margin-bottom:12px}
#theme{padding:8px;font-size:14px}
#resultsList{max-height:36vh}
.filters select{font-size:14px;padding:8px}
}

/* Терминал. Нижняя панель остаётся вне прокручиваемого экрана. */
.kiosk .page>header{gap:10px}
.kiosk .page>header .grow{min-width:0}
.kiosk section{border-radius:16px}
.kiosk h2{font-weight:650;letter-spacing:-.02em}
.kiosk h2>span:first-child{border-radius:50%;font-weight:700}
.kiosk button,.kiosk select{touch-action:manipulation}
.kiosk .lookup input{background:var(--surface-1)}
#syncStock svg{vertical-align:middle}
#network{display:flex;align-items:center;gap:7px;flex:none;color:var(--red);font-size:13px;font-weight:600}
#network.connected{color:var(--green)}
#network::before{content:"";width:8px;height:8px;border-radius:50%;background:currentColor}
#resultsList .item-row{min-height:62px;padding:10px 8px;font-weight:550}
#resultsList .item-row .balance{font:650 16px var(--font-sans);font-variant-numeric:tabular-nums;padding:7px 10px}
#resultsList .item-row[aria-pressed=true]{background:var(--accent-glow);box-shadow:inset 3px 0 var(--accent)}
#resultsList .item-row[aria-pressed=true] small{color:var(--ink)}
#recipient .users-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(126px,100%),1fr));align-content:start;gap:7px;padding:3px;scrollbar-gutter:auto}
#recipient .user-chip{display:flex;align-items:center;text-align:left;gap:8px;min-height:52px;font-weight:550;font-size:16px;line-height:1.2;padding:6px 8px;min-width:0}
#recipient .user-chip[hidden]{display:none}
#recipient .user-chip[aria-pressed=true]{background:var(--primary);color:white;box-shadow:none;border-color:transparent}
#recipient .user-chip::before{display:none}
.initial{display:grid;place-items:center;position:relative;overflow:hidden;border-radius:50%;flex:none;width:32px;height:32px;background:var(--accent-glow);color:var(--accent);font-size:14px;font-weight:700}
.initial img{position:absolute;width:100%;height:100%;object-fit:cover}
[aria-pressed=true] .initial{background:white;color:var(--primary)}
.recipient-name{min-width:0;overflow-wrap:anywhere}
#selectedUser{margin-left:auto;min-height:40px;padding:6px 10px;max-width:100%;font-size:14px;background:var(--accent-glow);color:var(--accent);border:0}
#recipient h2{flex-wrap:wrap}
#recipient:has(#selectedUser:not([hidden])) h2{margin-bottom:6px}
#basket .stepper button{min-width:44px;min-height:46px}
#basket .stepper input{text-align:center;font-size:18px;font-weight:650}
#basket .cart-line{gap:6px 10px}
#basket .line-note{font-size:14px}
.kiosk #submitBtn{background:var(--primary);font-weight:650}
.kiosk #submitBtn:disabled{background:var(--surface-2);color:var(--text-secondary)}
.kiosk #banner{font-size:17px;background:var(--surface-0);box-shadow:0 6px 24px #08112222}
@media(min-width:761px) and (min-height:620px){
  .kiosk .layout{grid-template-columns:minmax(0,1.28fr) minmax(330px,1fr)}
  .kiosk #checkout{grid-template-rows:minmax(0,auto) minmax(168px,1fr)}
  #recipient{min-height:0;display:flex;flex-direction:column}
  #recipient .users-grid{min-height:0;max-height:clamp(64px,calc(34dvh - 130px),310px)}
  #checkout:has(#basket:empty) #recipient .users-grid{max-height:52dvh}
  #recipient:has(#selectedUser:not([hidden])) .users-grid{max-height:clamp(62px,19dvh,190px)}
  #recipient h2,#findUser{flex:none}
  #cartPanel{overflow:auto}
}
@media(max-width:980px){
  .kiosk .layout{gap:10px}
  .kiosk .page>header{gap:7px}

  #network::before{width:11px;height:11px}
  #recipient .users-grid{grid-template-columns:repeat(2,minmax(0,1fr))}
}
@media(max-width:760px){#network{font-size:0;gap:0}}
@media(max-width:520px){
  .kiosk .page>header{flex-wrap:wrap}
  .kiosk .page>header .grow{flex-basis:45%}
  #recipient .user-chip{font-size:15px;padding-inline:5px;gap:6px}
  #recipient .initial{width:28px;height:28px}
  #resultsList .item-row .balance{font-size:15px;padding:6px}
  .kiosk .filters #matches{flex-basis:auto;font-size:13px}
  .kiosk .filters select{min-width:116px}
}
"""
JS = (Path(__file__).resolve().parents[1] / "static/js/activity.js").read_text(encoding="utf-8") + """
const wishes = ['Хорошего дня!', 'Пусть всё получится с первого раза!', 'Лёгкой смены!', 'Удачи в делах!', 'Пусть сегодня всё идёт по плану!', 'Приятных новостей!', 'Пусть хватит времени и на кофе!'];
let wishIndex = Math.floor(Math.random()*wishes.length);
function wish() {
  try { wishIndex = Number(localStorage.getItem('techWish') ?? wishIndex); } catch {}
  wishIndex = (wishIndex + 1) % wishes.length;
  try { localStorage.setItem('techWish',wishIndex); } catch {}
  return wishes[wishIndex];
}
const $=id=>document.getElementById(id);
const search=$('searchInput'),submit=$('submitBtn'),list=$('resultsList');
const fold=s=>s.trim().toLowerCase().replaceAll('ё','е');
const fmt=n=>n.toLocaleString('ru-RU',{maximumFractionDigits:2});
let scanBasket=null;
let items=[],user='',limit=30,busy=false,online=false;
const storageKey='kiosk-pending-'+document.body.dataset.terminal;
let pending='';
try{pending=sessionStorage.getItem(storageKey)||'';}catch{}
function remember(id){
  pending=id;
  try{
    if(id)sessionStorage.setItem(storageKey,id);
    else sessionStorage.removeItem(storageKey);
  }catch{}
}
let stockVersion=0,statusVersion=0,searchTimer,lastSync=0;
const syncButton=$('syncStock'),stockTime=$('stockTime'),showAll=$('showAllSections');
function notify(msg,error=false){
  const b=$('banner');
  b.textContent=msg;b.hidden=false;b.classList.toggle('error',error);
  clearTimeout(b.timer);b.timer=setTimeout(()=>b.hidden=true,3500);
}
$('theme').onclick=()=>{
  const next=document.documentElement.dataset.theme==='light'?'dark':'light';
  document.documentElement.dataset.theme=next;
  try{localStorage.setItem('theme',next);}catch{}
};
let catalogTag='';
async function readKiosk(url,catalog=false){
  const controller=new AbortController();
  const timer=setTimeout(()=>controller.abort(),10000);
  try{
    const headers=catalog&&catalogTag?{'If-None-Match':catalogTag}:{};
    const response=await fetch(url,{cache:'no-store',headers,signal:controller.signal});
    const version=response.headers.get('X-Kiosk-Version');
    if(catalog&&version&&[200,304].includes(response.status)){
      $('upgrade').hidden=version===document.body.dataset.version;
    }
    if(catalog&&response.status===304&&headers['If-None-Match'])return null;
    if([401,403].includes(response.status))location.replace('/login');
    if(!response.ok)throw Error();
    const data=await response.json();
    return catalog?{data,tag:response.headers.get('ETag')||''}:data;
  }finally{clearTimeout(timer);}
}
async function refreshCount(){
  const version=++statusVersion;
  try{
    const {active,finished,caption,recipients,photos,has_scans}=await readKiosk('/api/kiosk/inventory?recipients=true');
    if(version===statusVersion && !busy && recipients)syncRecipients(recipients,photos);
    if(version!==statusVersion)return;
    if(has_scans)window.trmkScan?.restore();
    $('activity').hidden=!active;
    $('activity').textContent=active?'Идёт инвентаризация №'+active.id+' · Проводит '+active.author:'';
    $('count-date').textContent=caption||(finished?'Последняя инвентаризация · '+finished:'Завершённых инвентаризаций пока нет');
  }catch{
    if(version!==statusVersion)return;
    $('activity').hidden=false;
    $('activity').textContent='Не удалось проверить статус инвентаризации';
    $('count-date').textContent='';
  }
}
function matches(all=false){
  const section=$('category').value,q=fold(search.value);
  // Без поиска не заполняем терминал изделиями, которые ещё ни разу не производили.
  return items.filter(r=>(q||!r.model_id||r.balance>0||r.remaining>0||r.issued>0)&&
    (all||((!$('available').checked||r.balance>0)&&
    (!section||(section==='tech'?!r.model_id:r.category===section))))&&
    fold(r.name+' '+r.category).includes(q));
}
function render(){
  const section=$('category').value, source=section&&section!=='3D-печать'?'tech':section;
  $('category').hidden=source==='3D-печать';
  for(const button of $('stockSources').children)
    button.setAttribute('aria-pressed',String(button.dataset.source===source));
  const found=matches(),top=list.scrollTop;
  $('matches').textContent='Найдено '+found.length;
  $('resetFilters').hidden=!(search.value||section!==source||$('available').checked);
  const hidden=fold(search.value)&&($('category').value||$('available').checked)
    ? matches(true).length-found.length : 0;
  showAll.hidden=!hidden;
  showAll.textContent='Скрыто фильтрами · '+hidden+' — показать все совпадения';
  list.replaceChildren();
  if(!found.length)list.textContent='Нет совпадений. Проверьте раздел или измените запрос.';
  for(const r of found.slice(0,limit)){
    const row=document.createElement('button'),name=document.createElement('span'),
          category=document.createElement('small'),balance=document.createElement('span');
    row.className='item-row';name.className='grow';balance.className='balance';
    name.textContent=r.name;category.textContent=sectionOf(r);name.append(category);
    balance.textContent=r.balance>0?fmt(r.balance)+' '+r.unit:'Нет в наличии';
    if(r.model_id&&Number.isFinite(r.issued)&&Number.isFinite(r.remaining)){
      category.style.textTransform='none';
      const totals=document.createElement('small');
      const unit=r.set_size>1?'шт.':r.unit;
      totals.className='print-totals';
      totals.textContent='Выдано '+fmt(r.issued)+' '+unit+' · Осталось '+fmt(r.remaining)+' '+unit;
      if(r.set_size>1&&r.remaining>0&&!r.balance)totals.textContent+=' · Не хватает до комплекта';
      name.append(totals);
    }
    row.dataset.key=keyOf(r);row.dataset.section=sectionOf(r);
    row.disabled=r.balance<=0;row.onclick=()=>add(r);
    row.append(name,balance);list.append(row);
  }
  if(found.length>limit){
    const more=document.createElement('button');
    more.textContent='Показать ещё '+Math.min(30,found.length-limit);
    more.onclick=()=>{limit+=30;render();};list.append(more);
  }
  list.scrollTop=top;update();
}
const keyOf=r=>JSON.stringify([r.name,r.category,r.unit,r.model_id,r.set_size]);
const sourceOf=r=>r.model_id?'3D-печать · №'+r.model_id:r.category;
const sectionOf=r=>sourceOf(r)+(r.set_size>1?' · по '+r.set_size+' шт.':'');
const cart=new Map();
$('reloadKiosk').onclick=()=>{
  if(busy||pending)return;
  if(cart.size&&!confirm('При обновлении корзина очистится без списания. Обновить киоск?'))return;
  location.reload();
};
function make(tag,text,cls){
  const node=document.createElement(tag);
  node.textContent=text;
  if(cls)node.className=cls;
  return node;
}
function add(r,fromCatalog=true){
  if(busy||!online)return;
  const key=keyOf(r),line=cart.get(key);
  if(line){
    if(!line.input.validity.valid||!Number.isFinite(line.input.valueAsNumber))return line.input.focus();
    const n=line.input.valueAsNumber;
    if(n>=r.balance)return notify('В корзине уже весь доступный остаток',true);
    line.input.value=Math.min(r.balance,Math.round((n+1)*100)/100);
  }else{
    const row=make('div','','cart-line'),title=make('div','','grow');
    const meta=make('small',sourceOf(r)+' · '+r.unit);
    title.append(make('strong',r.name),meta);
    if(r.set_size>1)title.append(make('small','В комплекте '+fmt(r.set_size)+' шт.','kit-size'));
    const input=make('input','');
    Object.assign(input,{type:'number',min:'0.01',step:'0.01',inputMode:'decimal',value:Math.min(1,r.balance)});
    if(r.model_id)Object.assign(input,{min:'1',step:'1',inputMode:'numeric'});
    input.setAttribute('aria-label','Количество · '+r.name);
    input.oninput=update;
    const minus=make('button','−'),plus=make('button','+'),remove=make('button','×','remove-line');
    minus.setAttribute('aria-label','Уменьшить · '+r.name);
    plus.setAttribute('aria-label','Увеличить · '+r.name);
    remove.setAttribute('aria-label','Убрать · '+r.name);
    minus.onclick=()=>{input.value=Math.round((input.valueAsNumber-1)*100)/100;update();};
    plus.onclick=()=>add(cart.get(key).record,false);
    remove.onclick=()=>{cart.delete(key);row.remove();update();};
    const controls=make('div','','stepper'),note=make('small','','line-note');
    controls.append(minus,input,plus,remove);
    row.append(title,controls,note);
    $('basket').prepend(row);
    $('basket').scrollTop=0;
    cart.set(key,{record:r,input,minus,plus,note,row});
  }
  update();
  if(!matchMedia('(prefers-reduced-motion: reduce)').matches){
    cart.get(key).row.animate([{backgroundColor:'var(--accent-glow)'},{backgroundColor:'transparent'}],450);
    $('cartCount').animate([{scale:'1.15'},{scale:'1'}],160);
  }
  if(fromCatalog&&fold(search.value)){search.value='';limit=30;list.scrollTop=0;render();}
}
function update(){
  const connection=$('network');
  connection.textContent=online?'На связи':stockVersion?'Нет связи':'Проверка';
  connection.title=connection.textContent;
  connection.classList.toggle('connected',online);
  const selected=$('selectedUser');
  selected.hidden=!user;
  selected.textContent=user+' ×';
  selected.setAttribute('aria-label','Снять выбор · '+user);
  let valid=online&&cart.size>0;
  for(const {record,input,minus,plus,note,row} of cart.values()){
    const n=input.valueAsNumber;
    const ok=input.validity.valid&&Number.isFinite(n)&&record&&n<=record.balance;
    if(!ok)valid=false;
    minus.disabled=!(n>1);
    plus.disabled=!ok||n>=record.balance||!online;
    row.classList.toggle('invalid',!ok);
    const kit=row.querySelector('.kit-size');
    if(kit)kit.hidden=!record;
    input.setAttribute('aria-invalid',String(!ok));
    note.textContent=!record?'Позиция изменилась или недоступна. Уберите её из корзины и выберите заново.':
      !input.validity.valid?(record.model_id?'Введите целое количество от 1':'Введите количество от 0,01 с точностью до сотых'):
      !ok?'Доступно только '+fmt(record.balance)+' '+record.unit:
      (record.set_size>1?'К выдаче '+fmt(n*record.set_size)+' шт. · ':'')+'Останется '+fmt(Math.round((record.balance-n)*100)/100)+' '+record.unit;
  }
  for(const row of list.querySelectorAll('.item-row')){
    const line=cart.get(row.dataset.key);
    row.setAttribute('aria-pressed',String(!!line));
    row.querySelector('small').textContent=row.dataset.section+(line?' · В корзине: '+(line.input.value||'—'):'');
  }
  $('cartCount').textContent=String(cart.size);
  $('jumpLabel').textContent=!online?'Повторить ↻':!cart.size?'К выбору ↑':!valid?'Исправить ↑':
    !user?'Получатель ↑':'Корзина · '+cart.size+' ↑';
  $('jump').disabled=busy;
  $('emptyCart').hidden=!!cart.size;
  $('reset').hidden=!(cart.size||user||$('findUser').value||!$('resetFilters').hidden);
  const status=$('remaining');
  status.textContent=!online?'Нет связи':cart.size&&!valid?'Проверьте количество':
    user?user:cart.size?'Выберите сотрудника':'Корзина пуста';
  status.title=status.textContent;
  status.classList.toggle('error',!online||!!cart.size&&!valid);
  $('reloadKiosk').disabled=busy||!!pending;
  $('workspace').inert=busy||!!pending;
  if(pending){
    $('jump').disabled=true;
    $('jumpLabel').textContent='Выдача не подтверждена';
    status.textContent=busy?'Ждём ответ':'Нужна сверка';
    submit.disabled=busy;
    submit.textContent=busy?'Проверяем…':'Проверить';
    return;
  }
  submit.disabled=busy||!valid||!user||!!scanBasket?.stale;
  submit.textContent=busy?'Списываем…':cart.size?'Списать ('+cart.size+')':'Списать';
}
async function loadItems(force=false){
  if(!force&&(busy||syncButton.disabled))return;
  clearTimeout(searchTimer);
  const version=++stockVersion;
  syncButton.disabled=true;
  stockTime.textContent='Проверяем…';
  try{
    const result=await readKiosk('/api/kiosk/items',true);
    if(version!==stockVersion)return;
    if(result&&!Array.isArray(result.data))throw Error();
    const changed=!online||result!==null;
    online=true;
    if(result){
      catalogTag=result.tag;
      items=result.data;
    }
    if(changed){
      const indexed=new Map(items.map(r=>[keyOf(r),r]));
      for(const [key,line] of cart)line.record=indexed.get(key);
      render();
    }
    lastSync=Date.now();
  }catch{
    if(version!==stockVersion)return;
    online=false;
  }finally{
    if(version===stockVersion){
      syncButton.disabled=false;
      stockTime.textContent=lastSync?new Date(lastSync).toLocaleTimeString('ru-RU'):'Нет данных';
      $('offline').hidden=online;
      update();
    }
  }
}
function filterStock(){
  limit=30;list.scrollTop=0;render();
}
$('resetFilters').onclick=()=>{if(busy)return;search.value='';$('category').value='';$('available').checked=false;clearTimeout(searchTimer);filterStock();update();search.focus();};
showAll.onclick=()=>{
  $('category').value='';$('available').checked=false;
  filterStock();
};
$('stockSources').onclick=e=>{
  const button=e.target.closest('button[data-source]');
  if(!button||busy)return;
  $('category').value=button.dataset.source;
  filterStock();
};
$('category').onchange=$('available').onchange=filterStock;
search.oninput=()=>{
  filterStock();
  clearTimeout(searchTimer);
  if(fold(search.value)){
    // Recheck the catalog after typing, even when the periodic timer was suspended.
    searchTimer=setTimeout(()=>{if(!busy&&fold(search.value))loadItems(true);},450);
  }
};
search.onkeydown=e=>{
  if(e.key!=='Enter'||!fold(search.value))return;
  e.preventDefault();
  const found=matches(),exact=found.filter(r=>fold(r.name)===fold(search.value));
  const options=exact.length?exact:found;
  if(options.length===1&&options[0].balance>0)add(options[0]);
  else if(options.length===1)notify('Нет в наличии',true);
  else if(options.length>1)notify('Несколько совпадений. Выберите нужную строку.');
};
$('jump').onclick=()=>{
  if(!online)return refresh();
  const invalid=$('basket').querySelector('.invalid');
  const target=!cart.size?$('picker'):invalid||(!user?$('recipient'):$('cartPanel'));
  target.scrollIntoView({block:invalid?'center':'start'});
};
$('back').onclick=()=>{search.focus({preventScroll:true});$('picker').scrollIntoView();};
const grid=document.querySelector('.users-grid');
let chips=Array.from(grid.querySelectorAll('.user-chip'));
function filterRecipients(){
  chips.forEach(b=>{
    b.setAttribute('aria-pressed',String(b.dataset.user===user));
    b.hidden=!fold(b.dataset.user).includes(fold($('findUser').value));
  });
  $('noUsers').hidden=!chips.length||chips.some(b=>!b.hidden);
  update();
}
function decorateRecipient(button,photo){
  const name=button.dataset.user;
  const initial=make('span',name.slice(0,1).toUpperCase(),'initial');
  initial.setAttribute('aria-hidden','true');
  button.dataset.photo=photo?String(photo):'';
  if(photo){
    const img=new Image();
    img.alt='';img.loading='lazy';
    img.onerror=()=>img.remove();
    img.src='/api/kiosk/recipient-photo/'+photo;
    initial.append(img);
  }
  button.replaceChildren(initial,make('span',name,'recipient-name'));
}
chips.forEach(b=>decorateRecipient(b));
$('selectedUser').onclick=()=>{user='';$('findUser').value='';filterRecipients();};
function syncRecipients(names,photos={}){
  const photoId=name=>Number.isSafeInteger(photos[name])?photos[name]:null;
  if(chips.length===names.length && chips.every((b,i)=>b.dataset.user===names[i] &&
    b.dataset.photo===String(photoId(names[i])||'')))return;
  if(user && !names.includes(user)){
    user='';
    notify('Получатель больше недоступен. Выберите другого сотрудника.',true);
  }
  chips=names.map(name=>{
    const b=document.createElement('button');
    b.type='button'; b.className='user-chip'; b.dataset.user=name; decorateRecipient(b,photoId(name));
    return b;
  });
  grid.replaceChildren(...chips);
  if(!chips.length)grid.textContent='Добавьте сотрудников в админ-панели.';
  $('findUser').hidden=chips.length<=8;
  if($('findUser').hidden)$('findUser').value='';
  filterRecipients();
}
$('findUser').oninput=()=>{user='';filterRecipients();};
grid.onclick=e=>{
  const btn=e.target.closest('.user-chip');
  if(!btn)return;
  user=btn.dataset.user;
  filterRecipients();
};
function resetIssue(){
  cart.clear();$('basket').replaceChildren();search.value='';limit=30;
  $('category').value='';$('available').checked=false;
  $('findUser').value='';$('findUser').oninput();
  list.scrollTop=0;render();update();
  $('screen').scrollTop=0;
}
$('reset').onclick=()=>{
  if(scanBasket)return $('leaveScan').click();
  if(cart.size&&!confirm('Очистить корзину и сбросить получателя?'))return;
  resetIssue();search.focus();
};
async function send(url,data){
  const controller=new AbortController();
  const timer=setTimeout(()=>controller.abort(),10000);
  try{
    const response=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},
      signal:controller.signal,body:JSON.stringify(data)});
    if([401,403].includes(response.status))location.replace('/login');
    const result=await response.json();
    if(response.ok && ['ok','cancelled'].includes(result.status))return result;
    if([409,422].includes(response.status)&&data.items){
      return {status:'rejected',detail:typeof result.detail==='string'?result.detail:'Проверьте данные выдачи'};
    }
    throw Error();
  }finally{clearTimeout(timer);}
}
async function checkout(lines){
  if(busy)return;
  busy=true;
  const issuing=!!lines;
  if(issuing){
    const bytes=crypto.getRandomValues(new Uint8Array(16));
    remember(Array.from(bytes,x=>x.toString(16).padStart(2,'0')).join(''));
  }
  update();
  if(issuing)submit.textContent='Списываем…';
  try{
    let result;
    if(issuing){
      try{
        result=await send('/api/kiosk/basket',{request_id:pending,items:lines,user_name:user,
          ...(scanBasket?{scan_id:scanBasket.id,scan_revision:scanBasket.revision}:{})});
      }catch{
        submit.textContent='Проверяем…';
      }
    }
    // A check only looks up the receipt or cancels an unprocessed token.
    if(!result)result=await send('/api/kiosk/resolve/'+pending,{});
    remember('');
    if(result.status==='ok'){
      const summary=lines?.length===1?lines[0].name+' — '+fmt(lines[0].qty)+' '+lines[0].unit:
        cart.size?'позиций: '+cart.size:'';
      notify(['Списано №'+(result.id<0?'3D'+(-result.id):result.id),summary,user,wish()].filter(Boolean).join(' · '));
      if(scanBasket)window.trmkScan.finish();
      online=false;resetIssue();
    }else{
      notify(result.detail||'Списания не было. Проверьте корзину перед новой выдачей.',true);
    }
  }catch{
    notify('Нет ответа. Нажмите «Проверить» после восстановления связи.',true);
  }finally{
    busy=false;update();
    if(!pending){
      refreshCount();loadItems(true);
      if(!cart.size&&matchMedia('(pointer:fine)').matches)search.focus({preventScroll:true});
    }
  }
}
submit.onclick=()=>{
  if(busy||submit.disabled)return;
  if(pending)return checkout();
  const lines=Array.from(cart.values(),({record:{name,unit,category,model_id,set_size},input})=>
    ({name,unit,category,model_id,set_size,qty:input.valueAsNumber}));
  return checkout(lines);
};
function refresh(){
  if(document.hidden||busy)return;
  if(pending)return checkout();
  if(syncButton.disabled)return;
  refreshCount();
  loadItems();
}
$('retry').onclick=syncButton.onclick=refresh;
document.addEventListener('visibilitychange',refresh);
window.addEventListener('pageshow',refresh);
window.addEventListener('focus',refresh);
window.addEventListener('online',refresh);
document.addEventListener('resume',refresh);
document.addEventListener('pointerdown',()=>{
  if(Date.now()-lastSync>15000)refresh();
});
setInterval(refresh,15000);
update();refresh();
"""

KIOSK_VERSION = sha256((JS + CSS + WORKSPACE_CSS + DESIGN_TOKENS + DESIGN_SYSTEM_CSS
                        + GLASS_SETTINGS_HTML + MOBILE_START + MOBILE_CSS + MOBILE_JS
                        + SCAN_CSS + SCAN_DIALOG + SCAN_JS).encode()).hexdigest()[:16]
