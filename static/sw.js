// Проверку доступа к страницам и файлам всегда выполняет сервер.
self.addEventListener('install', event => event.waitUntil(self.skipWaiting()));
self.addEventListener('activate', event => {
  event.waitUntil(caches.delete('mto-cache-v1').then(() => self.clients.claim()));
});
