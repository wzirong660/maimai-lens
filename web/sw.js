/* 舞萌链路 service worker: precache the app shell + offline chart data. */
importScripts('./data/version.js');

const VERSION = self.MAIMAI_VERSION || 'dev';
const CACHE_NAME = 'maimai-path-' + VERSION;
const APP_SHELL = [
  './',
  './index.html',
  './style.css',
  './path.js',
  './pathsimple.js',
  './b50.js',
  './b50poster.js',
  './poster.js',
  './chaintree.js',
  './vendor/jsqr.js',
  './vendor/leaflet/leaflet.js',
  './vendor/leaflet/leaflet.css',
  './vendor/leaflet/images/layers.png',
  './vendor/leaflet/images/layers-2x.png',
  './vendor/leaflet/images/marker-icon.png',
  './vendor/leaflet/images/marker-icon-2x.png',
  './vendor/leaflet/images/marker-shadow.png',
  './vendor/leaflet/LICENSE',
  './arcadetools.js',
  './arcades.js',
  './audio.js',
  './app.js',
  './manifest.webmanifest',
  './data/charts.json',
  './data/aliases.json',
  './data/taxonomy.js',
  './data/version.js',
  './icons/icon-192.png',
  './icons/icon-512.png',
  './icons/apple-touch-icon.png',
  './icons/favicon-32.png'
];

self.addEventListener('install', function (event) {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then(function (cache) { return cache.addAll(APP_SHELL); })
      .then(function () { return self.skipWaiting(); })
  );
});

self.addEventListener('activate', function (event) {
  event.waitUntil(
    caches.keys()
      .then(function (keys) {
        return Promise.all(keys.filter(function (key) {
          return key.indexOf('maimai-path-') === 0 && key !== CACHE_NAME;
        }).map(function (key) { return caches.delete(key); }));
      })
      .then(function () { return self.clients.claim(); })
  );
});

function offlineNavigation() {
  return caches.match('./index.html').then(function (cached) {
    return cached || caches.match('./');
  });
}

self.addEventListener('fetch', function (event) {
  const request = event.request;
  if (request.method !== 'GET') return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  // B50 credentials and live scores must always come from the local API.
  // Never serve or runtime-cache /api/* responses.
  if (url.pathname === '/api' || url.pathname.indexOf('/api/') === 0) return;

  if (request.mode === 'navigate') {
    event.respondWith(
      offlineNavigation().then(function (cached) {
        if (cached) return cached;
        return fetch(request).then(function (response) {
          if (response && response.ok) {
            const copy = response.clone();
            caches.open(CACHE_NAME).then(function (cache) { cache.put('./index.html', copy); });
          }
          return response;
        });
      }).catch(function () {
        return new Response('现在离线，这个页面还没缓存过；联网后再试。', {
          status: 503,
          headers: { 'Content-Type': 'text/plain; charset=utf-8' }
        });
      })
    );
    return;
  }

  event.respondWith(
    caches.match(request, { ignoreSearch: true }).then(function (cached) {
      if (cached) return cached;
      return fetch(request).then(function (response) {
        if (response && response.ok && response.type === 'basic') {
          const copy = response.clone();
          caches.open(CACHE_NAME).then(function (cache) { cache.put(request, copy); });
        }
        return response;
      }).catch(function () {
        return new Response('这个资源还没离线缓存，联网后再试。', {
          status: 503,
          headers: { 'Content-Type': 'text/plain; charset=utf-8' }
        });
      });
    })
  );
});
