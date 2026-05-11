const CACHE = 'trae-solo-v6';
const ASSETS = [
  '/',
  '/css/chat.css',
  '/js/stream-manager.js',
  '/js/app.js',
];

self.addEventListener('install', function(e) {
  e.waitUntil(
    caches.open(CACHE).then(function(cache) {
      return Promise.allSettled(
        ASSETS.map(function(url) { return cache.add(url); })
      );
    })
  );
  self.skipWaiting();
});

self.addEventListener('activate', function(e) {
  e.waitUntil(
    caches.keys().then(function(keys) {
      return Promise.all(
        keys.filter(function(k) { return k !== CACHE; }).map(function(k) { return caches.delete(k); })
      );
    }).then(function() { return clients.claim(); })
  );
});

self.addEventListener('fetch', function(e) {
  e.respondWith(
    caches.match(e.request).then(function(r) {
      return r || fetch(e.request).then(function(resp) {
        if (resp.status === 200 && e.request.method === 'GET' && e.request.url.startsWith(self.location.origin)) {
          var c = caches.open(CACHE);
          c.then(function(cache) { cache.put(e.request, resp.clone()); });
        }
        return resp;
      });
    })
  );
});
