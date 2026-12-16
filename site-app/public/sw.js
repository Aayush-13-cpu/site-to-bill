// Offline shell: the app's own files are cached; API calls always go to the network
// (the app keeps unsent data in IndexedDB, not here). Bump CACHE on each release.
const CACHE = 'site-app-v2'

self.addEventListener('install', (event) => {
  self.skipWaiting()
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(['./index.html', './manifest.webmanifest'])))
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((names) => Promise.all(names.filter((n) => n !== CACHE).map((n) => caches.delete(n))))
      .then(() => self.clients.claim()),
  )
})

/** Network first; keep only good answers; fall back to the cached copy (or `fallback`) when offline or failing. */
function networkFirst(req, cacheKey, fallback) {
  return fetch(req)
    .then((res) => {
      if (!res.ok) throw new Error(`HTTP ${res.status}`) // never cache or show an error page
      const copy = res.clone()
      caches.open(CACHE).then((cache) => cache.put(cacheKey, copy))
      return res
    })
    .catch(() => caches.match(cacheKey).then((hit) => hit || (fallback && caches.match(fallback)) || Response.error()))
}

self.addEventListener('fetch', (event) => {
  const req = event.request
  if (req.method !== 'GET' || !req.url.startsWith(self.registration.scope)) return
  if (req.mode === 'navigate') {
    event.respondWith(networkFirst(req, './index.html'))
  } else if (new URL(req.url).pathname.includes('/assets/')) {
    // Hashed file names never change: cache first.
    event.respondWith(caches.match(req).then((hit) => hit || networkFirst(req, req)))
  } else {
    event.respondWith(networkFirst(req, req)) // manifest, icons: refresh when online
  }
})
