PANEL = """
<link rel="stylesheet" href="/static/inventory.css?v=14">
<dialog id="countBox" aria-labelledby="countTitle" data-path="STORE_PATH" data-size="STORE_SIZE-count" data-delete="ALLOW_DELETE">
<header class="bar">
<div class="grow"><small>STORE_TITLE</small><h2 id="countTitle">Инвентаризация</h2></div>
<button class="btn btn-ghost" id="countExpand" aria-pressed="false">На весь экран</button>
<button class="btn btn-ghost" id="countClose">Закрыть черновик</button>
</header>
<div class="active-count" role="status" id="countActivity" hidden></div>
<p id="countLoading" role="status" hidden>Загружаем остатки…</p>
<div id="countContent" hidden>
<div class="bar count-progress">
  <strong id="countPercent"></strong><progress id="countBar" max="100" aria-label="Прогресс сверки"></progress>
  <span id="countSaved" role="status"></span>
</div>
<div id="countStats" aria-label="По всем разделам">
  <button data-filter="all">Всего <b></b></button>
  <button data-filter="checked">Проверено <b></b></button>
  <button data-filter="unchecked">Осталось <b></b></button>
  <button data-filter="diff">Расхождения <b></b></button>
  <button data-filter="review">Перепроверить <b></b></button>
</div>
<p id="countLegacy" hidden>В прежней версии отмечены только добавленные и изменённые строки. Для совпавших остатков подтвердите проверку.</p>
<p id="countError" role="alert"></p>
<div id="countList">
<div class="bar">
<input type="search" id="countQuery" class="input grow" aria-label="Поиск по названию" placeholder="Поиск по названию">
<select id="countSection" class="select" aria-label="Раздел инвентаризации"><option value="all">Все разделы</option>COUNT_OPTIONS</select>
<button id="countResetView" class="btn btn-ghost" hidden>К началу списка</button>
<button id="countRefresh" class="btn btn-ghost">Обновить остатки</button>
<button id="countUndo" class="btn btn-ghost">Отменить действие</button>
<button id="countAdd" class="btn btn-primary">+ Добавить</button>
</div>
<form id="countForm" class="bar" hidden>
<label class="grow">Наименование<input class="input" name="name" required></label>
<label>Раздел<select class="select" name="category">COUNT_OPTIONS</select></label>
<label>Ед. изм.<input class="input" name="unit" value="шт." required></label>
<label>По факту<input class="input" name="balance" type="number" step="0.01" min="0" inputmode="decimal" required></label>
<button class="btn btn-primary" type="submit">Сохранить</button>
<button type="button" class="btn btn-ghost" id="countDiscard">Отмена</button>
<small id="countHint"></small>
</form>
<div class="bar count-pages">
<label>На странице <select class="select" id="countSize"><option>20</option><option>50</option><option value="all">Все</option></select></label>
<button id="countPrev" class="btn btn-ghost">← Назад</button>
<span id="countRange" role="status"></span>
<button id="countNext" class="btn btn-ghost">Далее →</button>
</div>
<div id="countRows"></div>
</div>
<section id="countPreview" hidden>
<div class="bar"><h3 class="grow">Предпросмотр ведомости</h3>
<button class="btn btn-ghost" id="countBack">Вернуться к сверке</button></div>
<p id="countTotals"></p><div class="table-wrap"><table><thead></thead><tbody id="countPreviewRows"></tbody></table></div>
</section>
<p id="countSummary"></p>
<footer class="bar">
<button class="btn btn-ghost" id="countCancel">Отменить инвентаризацию</button>
<a id="countExcel" class="btn btn-ghost">Черновик Excel</a>
<span class="grow"></span>
<button class="btn btn-ghost" id="countShow">Ведомость</button>
<button class="btn btn-primary" id="countFinish">Завершить инвентаризацию</button>
</footer>
</div></dialog>
<script id="inventoryScript" src="/static/js/inventory.js?v=47" async></script>
"""


def status_banner(active, path="/uchet/tech-warehouse"):
    import json
    initial = json.dumps(active, ensure_ascii=False).replace("<", "\\u003c")
    return """
<style>
.active-count{display:flex;align-items:center;gap:10px;background:var(--surface-1);
 border:1px solid #d9902977;border-left:4px solid #dd941d;border-radius:10px;
 padding:12px 14px;font-weight:600;overflow-wrap:anywhere;color:var(--text-primary)}
.active-count[hidden]{display:none}
.active-count::before{content:'';flex:none;width:9px;height:9px;border-radius:50%;
 background:#e9a326;box-shadow:0 0 0 4px #e9a32622}
#countActivity{margin-bottom:10px}
</style>
<div id="activeCountBanner" class="active-count" role="status" hidden></div>
<script>
(()=>{
 const banner=document.getElementById('activeCountBanner');
 const btn=document.getElementById('openInventory');
 const box=document.getElementById('countBox');
 const inside=document.getElementById('countActivity');
 if(box?.dataset.delete==='true' && !window.removeStock){
   window.removeStock=()=>alert('Модуль склада ещё не готов. Повторите действие.');
 }
 let revision=0;
 // Отдельно проверяем готовность окна и право открыть текущий черновик.
 let allowed=false;
 function enableCount(){
   if(btn)btn.disabled=!allowed || !window.openCount;
 }
 document.getElementById('inventoryScript')?.addEventListener('load',enableCount);
 window.setCountStatus=active=>{
   revision++;
   window.activeCountId=active?.id??null;
   const title=active?'Идёт инвентаризация №'+active.id+' · Инициатор — '+active.author:'';
   banner.hidden=!active;
   if(banner.textContent!==title)banner.textContent=title;
   if(btn){
     allowed=!active || active.can_open;
     enableCount();
     btn.textContent=!active?'Инвентаризация':active.own?'Продолжить инвентаризацию':
       active.can_open?'Открыть инвентаризацию':'Идёт инвентаризация';
   }
   if(box?.open && box.dataset.countId){
     if(String(active?.id)!==box.dataset.countId){
       box.close();
       alert('Инвентаризация закрыта в другом окне. Обновите страницу для просмотра остатков.');
     }else{
       inside.hidden=false;
       if(inside.textContent!==title)inside.textContent=title;
     }
   }
 };
 window.syncCountStatus=async()=>{
   if(document.hidden)return;
   const token=++revision;
   try{
     const response=await fetch('""" + path + """/inventory/status',{cache:'no-store'});
     if(!response.ok)throw Error();
     const current=await response.json();
     if(token===revision)window.setCountStatus(current);
   }catch{
     if(token!==revision)return;
     banner.hidden=false;
     banner.textContent='Не удалось обновить статус инвентаризации';
     if(box?.open)inside.textContent=banner.textContent;
   }
 };
 window.setCountStatus(""" + initial + """);
 setInterval(window.syncCountStatus,15000);
 document.addEventListener('visibilitychange',window.syncCountStatus);
 window.addEventListener('focus',window.syncCountStatus);
 window.addEventListener('pageshow',e=>{if(e.persisted)window.syncCountStatus();});
})();
</script>"""
