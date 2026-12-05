const CACHE = "northstar-shell-v1";
const SHELL = ["/", "/dashboard", "/manifest.webmanifest"];
self.addEventListener("install", event => {
  event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(key => key !== CACHE).map(key => caches.delete(key)))).then(() => self.clients.claim()));
});
self.addEventListener("fetch", event => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin) return;
  // Never cache API data, generated media, job state, credentials or downloads.
  if (url.pathname.startsWith("/api/") || url.pathname.startsWith("/orchestration/") ||
      url.pathname.startsWith("/products") || url.pathname.startsWith("/jobs") ||
      url.pathname.startsWith("/assets") || url.pathname.startsWith("/providers") ||
      url.pathname.startsWith("/models") || url.pathname.startsWith("/benchmarks") ||
      url.pathname.startsWith("/work/") || url.pathname.startsWith("/execution/") ||
      url.pathname.startsWith("/health") || url.pathname.endsWith(".mp4")) return;
  event.respondWith(fetch(request).then(response => {
    if (response.ok && (url.pathname === "/" || url.pathname === "/dashboard" || url.pathname === "/manifest.webmanifest")) {
      const copy = response.clone();
      caches.open(CACHE).then(cache => cache.put(request, copy));
    }
    return response;
  }).catch(() => caches.match(request).then(cached => cached || new Response("Northstar is offline. Reconnect to access production data.", {status: 503, headers: {"Content-Type":"text/plain"}}))));
});