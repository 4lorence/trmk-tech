import { $, el, api, date, sortModels, bindReceipt } from './print-receipt.js?v=63';

const trigger = $('farmPending'), picker = $('farmReceiptList'), dialog = $('receipt');
const feedback = $('farmReceiptStatus');
let [count, latest] = trigger.dataset.queue.split(':').map(Number);
// Ранее завершённые партии доступны через счётчик. Автоматически показываем
// только новые, в порядке завершения, независимо от номеров заданий.
let cursor = latest, requested = null, current = null, loading = false;
let upcoming = new Set(), noticeTimer;

function status(text,error=false) {
  clearTimeout(noticeTimer);
  feedback.textContent = text;
  feedback.dataset.error = String(error);
  feedback.hidden = false;
  noticeTimer = setTimeout(()=>{feedback.hidden=true;},error?7000:4000);
}

function badge(value) {
  count = value;
  trigger.hidden = !value;
  trigger.querySelector('b').textContent = String(value);
}

function available() {
  return !document.hidden && !current && !document.querySelector(
    'dialog[open], #farmOptions[open], #farmPushPanel:not([hidden]), .modal-overlay.show'
  );
}

const receipt = bindReceipt({
  status,
  opened(job) {
    current = job.job_id;
    $('closeReceipt').textContent = 'Позже';
    $('closeReceipt').setAttribute('aria-label','Отложить приёмку');
    $('receiveTitle').textContent = 'Печать завершена';
  },
  closed(job) {
    current = null;
    if (job.processed_at != null) badge(Math.max(0,count-1));
    else if (!requested) status('Партия №'+job.job_id+' осталась в списке «К приёмке».');
    // Пока форма была открыта, могли завершиться другие печати.
    check();
  },
  reload(id) {
    requested = id;
    dialog.close();
  }
});

function choose(jobs) {
  const box = $('farmReceiptJobs');
  box.replaceChildren();
  for (const job of jobs) {
    const row = el('button');
    row.type = 'button';
    row.append(el('strong',job.printer+' · №'+job.job_id),
      el('small',date(job.ended_at)),el('span',job.task_name||job.filename||'Задание печати'));
    row.onclick = () => {
      requested = job.job_id;
      picker.close();
    };
    box.append(row);
  }
  picker.showModal();
  box.scrollTop = 0;
}

// Не подменяем уже открытую форму и не забираем фокус у других диалогов.
// Перед каждой партией перечитываем каталог с актуальными остатками и ревизиями.
async function check(manual=false) {
  if (loading || !available() || (!manual && !requested && !upcoming.size && latest<=cursor)) return;
  loading = true;
  trigger.disabled = true;
  try {
    const data = await api();
    if (!available()) return;
    const jobs = data.pending.sort((a,b)=>a.event_id-b.event_id);
    badge(jobs.length);
    // Выбор конкретной партии в уведомлении не должен скрыть другие завершения.
    upcoming = new Set(jobs.filter(j=>j.event_id>cursor || upcoming.has(j.job_id)).map(j=>j.job_id));
    latest = jobs.at(-1)?.event_id || 0;
    cursor = Math.max(cursor,latest);
    if (manual && jobs.length>1) {
      choose(jobs);
      return;
    }
    const job = requested ? jobs.find(j=>j.job_id===requested) :
      manual ? jobs[0] : jobs.find(j=>upcoming.has(j.job_id));
    if (!job) {
      if (manual || requested) status('Партия уже обработана или недоступна.');
      requested = null;
      return;
    }
    const opened = await receipt.open(job.job_id,sortModels(data.models),data=>{
      if (!available()) return false;
      if (data.processed_at!=null) {
        status('Партия №'+data.job_id+' уже обработана.');
        badge(Math.max(0,count-1));
        return false;
      }
      return true;
    });
    if (opened || available()) {
      if (requested===job.job_id) requested = null;
      upcoming.delete(job.job_id);
    }
  } catch (error) {
    status(error.message,true);
  } finally {
    trigger.disabled = loading = false;
  }
}

badge(count);
trigger.onclick = () => check(true);
$('closeReceiptList').onclick = () => picker.close();
document.addEventListener('trmk:receipts',event=>{
  const [total, last] = event.detail.split(':').map(Number);
  badge(total);
  latest = last;
  check();
});
document.addEventListener('close',event=>{
  if (event.target!==dialog) check();
},true);
document.addEventListener('visibilitychange',()=>{if (!document.hidden) check();});
navigator.serviceWorker?.addEventListener('message',e=>{
  const msg = e.data;
  if (!Number.isSafeInteger(msg?.job) || msg.job<1 || current===msg.job) return;
  if (msg.type==='trmk-open-receipt') {
    requested = msg.job;
    check();
  } else if (msg.type==='trmk-print-finished') {
    // Web Push может опередить ближайший опрос. Сервер всё равно проверит партию и права.
    latest = Math.max(latest,cursor+1);
    check();
  }
});
