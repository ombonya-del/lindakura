// Admin app service worker: opens offline, always prefers the network, never caches Supabase data.
const V = "theluthi-admin-v20";
const SHELL = ["/", "/admin/app.css", "/admin/app.js", "/admin/app.webmanifest", "/admin/icon-192.png"];
self.addEventListener("install", e => e.waitUntil(caches.open(V).then(c => c.addAll(SHELL)).then(() => self.skipWaiting())));
self.addEventListener("activate", e => e.waitUntil(caches.keys()
  .then(ks => Promise.all(ks.filter(k => k !== V).map(k => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener("fetch", e => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin || !SHELL.includes(u.pathname)) return;
  e.respondWith(fetch(e.request).then(r => {
    if (r.ok && !r.redirected) { const copy = r.clone(); e.waitUntil(caches.open(V).then(c => c.put(u.pathname, copy))); }
    return r;
  }).catch(() => caches.match(u.pathname)));
});
