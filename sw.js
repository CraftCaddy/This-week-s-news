// Bay Area Beer Weekly offline support: keeps the page and the latest edition so the app opens without a connection.
// Data files are fetched fresh first and fall back to the saved copy when offline.
const CACHE = 'bayareabeerweekly-v3';
const SHELL = ['./', 'index.html', 'assets/cc.js', 'assets/leaflet/leaflet.js', 'assets/leaflet/leaflet.css', 'icons/icon-192.png'];
self.addEventListener('install', e => { e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting())); });
self.addEventListener('activate', e => { e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim())); });
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || u.origin !== location.origin) return;
  // Network first for everything on this site, so Friday's edition always shows; saved copy when offline
  e.respondWith(fetch(e.request).then(r => { if (r.ok) { const copy = r.clone(); caches.open(CACHE).then(c => c.put(e.request, copy)); } return r; })
    .catch(() => caches.match(e.request, {ignoreSearch: true}).then(r => r || caches.match('index.html'))));
});
