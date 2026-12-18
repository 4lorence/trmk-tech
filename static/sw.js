const CACHE_NAME = 'mto-cache-v1';

self.addEventListener('install', (e) => {
  self.skipWaiting();
});

self.addEventListener('activate', (e) => {
  e.waitUntil(clients.claim());
});

self.addEventListener('fetch', (e) => {
  if (e.request.method !== 'GET') return;
  const url = new URL(e.request.url);
  
  // Не кэшируем API запросы (чтобы всегда были свежие данные)
  if (url.pathname.startsWith('/api/')) return;
  
  e.respondWith(
    caches.match(e.request).then((cached) => {
      if (cached) {
        // Отдаем из кэша, но в фоне обновляем
        fetch(e.request).then((response) => {
          if (response.ok) {
            caches.open(CACHE_NAME).then((cache) => cache.put(e.request, response));
          }
        }).catch(() => {});
        return cached;
      }
      
      // Если нет в кэше, качаем из сети
      return fetch(e.request).then((response) => {
        if (!response || response.status !== 200 || response.type !== 'basic') {
          return response;
        }
        const responseClone = response.clone();
        caches.open(CACHE_NAME).then((cache) => cache.put(e.request, responseClone));
        return response;
      });
    })
  );
});
