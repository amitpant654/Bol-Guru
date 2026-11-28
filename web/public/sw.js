// BoloGuru service worker (CLAUDE.md §4: it must never cache API responses or child data).
// Cache-first ONLY for Next's content-hashed build assets and the app icons. Everything else
// (all /api/* including SSE, every page, anything with child data) is not intercepted at all,
// so it always goes to the network and is never stored here.
const CACHE = "bologuru-static-v1";

function cacheable(url) {
  return url.origin === self.location.origin && (url.pathname.startsWith("/_next/static/") || /^\/icon-\d+\.png$/.test(url.pathname));
}

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || !cacheable(url)) return; // network, uncached
  event.respondWith(
    caches.open(CACHE).then(async (cache) => {
      const hit = await cache.match(event.request);
      if (hit) return hit;
      const response = await fetch(event.request);
      if (response.ok) await cache.put(event.request, response.clone());
      return response;
    }),
  );
});
