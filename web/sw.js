// Minimal offline-aware shell cache. Never intercepts API/MCP mutations or fakes offline orders.
const CACHE = "twiggy-genie-shell-v1";
const SHELL = ["/", "/static/manifest.json"];

self.addEventListener("install", event => {
  event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(SHELL)).catch(() => {}));
  self.skipWaiting();
});

self.addEventListener("activate", event => {
  event.waitUntil(
    caches.keys().then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
  );
  self.clients.claim();
});

self.addEventListener("fetch", event => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || url.pathname.startsWith("/api/") || url.pathname.startsWith("/mcp")) {
    return;
  }
  event.respondWith(
    fetch(event.request).catch(() => caches.match(event.request).then(hit => hit || caches.match("/")))
  );
});
