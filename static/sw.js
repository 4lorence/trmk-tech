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
  if (!Number.isSafeInteger(payload?.job) || payload.job<1) return;
  const printer=String(payload.printer||'Ферма 3D-печати').slice(0,100);
  event.waitUntil(self.registration.showNotification('Печать завершена · '+printer,{
    body:'Нажмите, чтобы указать количество и принять партию на склад ТЭЧ.',
    icon:'/pwa/tech-192.png',tag:'trmk-print-'+payload.job,
    data:{job:payload.job},lang:'ru'
  }));
});
self.addEventListener('notificationclick',event=>{
  const job=event.notification.data?.job;
  const test=event.notification.data?.test===true;
  const farm=test || event.notification.data?.enabled===true;
  if (!farm && (!Number.isSafeInteger(job)||job<1))return;
  event.notification.close();
  const path=farm?'/printers':'/uchet/tech-warehouse?category=3d&job='+job;
  const link=new URL(path,self.location.origin).href;
  event.waitUntil((async()=>{
    const tabs=await self.clients.matchAll({type:'window',includeUncontrolled:true});
    const same=tabs.find(client=>client.url===link);
    // Не уводим сотрудника со страницы с несохранёнными данными.
    if(same)return same.focus();
    return self.clients.openWindow(link);
  })());
});
