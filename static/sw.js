// Один обработчик для двух приложений. Не сохраняем ответы, не повторяем операции.
self.addEventListener('install', event => event.waitUntil(self.skipWaiting()));
self.addEventListener('activate', event => {
  event.waitUntil(caches.delete('mto-cache-v1').then(() => self.clients.claim()));
});
self.addEventListener('fetch', event => {
  if (event.request.mode !== 'navigate' || event.request.method !== 'GET') return;
  event.respondWith(fetch(event.request).catch(() => new Response(
    `<!doctype html><html lang="ru"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Нет соединения</title>
    <body style="font:16px system-ui;text-align:center;padding:15vh 16px;background:#102238;color:white">
    <h2>Нет связи с сервером</h2><p>Проверьте подключение и повторите попытку.</p>
    <a href="" style="display:inline-block;padding:14px;color:#42e5c4">Повторить</a></body></html>`,
    {status:503,headers:{'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store'}}
  )));
});

function idleAlert(payload) {
  const {idle,device,total,grouped}=payload;
  if (!Number.isSafeInteger(device) || device<1 || !Number.isSafeInteger(total) ||
      idle.length<1 || idle.length>8 || total<idle.length ||
      !idle.every(p=>Number.isSafeInteger(p?.id)&&p.id>0&&typeof p.name==='string'&&
        Number.isSafeInteger(p.minutes)&&p.minutes>=5)) return;
  const first=idle[0];
  const plural=(n,one,few,many)=>n%100>=11&&n%100<=14?many:
    n%10===1?one:n%10>=2&&n%10<=4?few:many;
  const title=total===1?'TRMK TECH · Простой принтера':
    'TRMK TECH · '+plural(total,'Простаивает ','Простаивают ','Простаивают ')+
    total+plural(total,' принтер',' принтера',' принтеров');
  const body=total===1 ? first.name+' простаивает уже '+first.minutes+
    plural(first.minutes,' минуту',' минуты',' минут')+'. Принтер свободен и ожидает нового задания.' :
    idle.map(p=>p.name+' — '+p.minutes+' мин').join(' · ')+(total>idle.length?' · ещё '+(total-idle.length):'');
  return self.registration.showNotification(title,{
    body,lang:'ru',icon:'/pwa/tech-192.png',tag:'trmk-idle-'+(grouped?'group':first.id),renotify:true,
    data:{idle:true,device},actions:[{action:'open',title:'Открыть ферму'},
      {action:'snooze',title:'Отложить на 30 минут'}]
  });
}

async function snooze(device) {
  try {
    const res=await fetch('/api/print-stock/push/alerts/snooze',{
      method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({device,pause:true})
    });
    if(res.ok) {
      const result=await res.json();
      if(result.device===device) {
        const tabs=await self.clients.matchAll({type:'window',includeUncontrolled:true});
        for (const tab of tabs) {
          if(new URL(tab.url).pathname==='/printers')
            tab.postMessage({type:'trmk-alert-pause',device,until:result.snooze_until});
        }
        return;
      }
    }
  } catch {}
  return self.registration.showNotification('TRMK TECH · Не удалось отложить',{
    body:'Откройте ферму и проверьте подписку на этом устройстве.',
    tag:'trmk-snooze-error',data:{idle:true},lang:'ru'
  });
}

// Уникальный номер задания одинаков во всех вкладках. Не доверяем ссылкам из push.
self.addEventListener('push', event => {
  let payload;
  try {payload=event.data.json();} catch {return;}
  if (payload?.test===true) {
    event.waitUntil(self.registration.showNotification('TRMK · Проверка уведомлений',{
      body:'Уведомления о завершении печати работают на этом устройстве.',
      icon:'/pwa/tech-192.png',tag:'trmk-print-test',data:{test:true},lang:'ru'
    }));
    return;
  }
  if (Array.isArray(payload?.idle)) {
    const notice=idleAlert(payload);
    if(notice)event.waitUntil(notice);
    return;
  }
  if (!Number.isSafeInteger(payload?.job) || payload.job<1) return;
  const printer=String(payload.printer||'Ферма 3D-печати').slice(0,100);
  event.waitUntil(Promise.all([
    self.registration.showNotification('Печать завершена · '+printer,{
      body:'Нажмите, чтобы указать количество и принять партию на склад ТЭЧ.',
      icon:'/pwa/tech-192.png',tag:'trmk-print-'+payload.job,
      data:{job:payload.job},lang:'ru'
    }),
    self.clients.matchAll({type:'window',includeUncontrolled:true}).then(tabs=>{
      for(const tab of tabs) {
        if(new URL(tab.url).pathname==='/printers')
          tab.postMessage({type:'trmk-print-finished',job:payload.job});
      }
    })
  ]));
});
self.addEventListener('notificationclick',event=>{
  const job=event.notification.data?.job;
  const test=event.notification.data?.test===true;
  const farm=test || event.notification.data?.enabled===true;
  const idle=event.notification.data?.idle===true;
  if (!farm && !idle && (!Number.isSafeInteger(job)||job<1))return;
  event.notification.close();
  if(idle && event.action==='snooze' && Number.isSafeInteger(event.notification.data.device)){
    event.waitUntil(snooze(event.notification.data.device));
    return;
  }
  const path=idle?'/printers?show=idle':farm?'/printers':'/uchet/tech-warehouse?category=3d&job='+job;
  const link=new URL(path,self.location.origin).href;
  event.waitUntil((async()=>{
    const tabs=await self.clients.matchAll({type:'window',includeUncontrolled:true});
    if(!farm && !idle){
      const printers=tabs.find(tab=>new URL(tab.url).pathname==='/printers');
      if(printers){
        try {
          await printers.focus();
          printers.postMessage({type:'trmk-open-receipt',job});
          return;
        } catch { /* Вкладка могла закрыться. Сохраняем прямой переход на склад. */ }
      }
    }
    const same=tabs.find(client=>client.url===link);
    // Не уводим сотрудника со страницы с несохранёнными данными.
    if(same)return same.focus();
    return self.clients.openWindow(link);
  })());
});
