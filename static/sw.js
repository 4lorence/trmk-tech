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
