// theluthi service worker: offline shell and fast repeat visits.
// Pages: network first (fresh data and the sign-in check), cached copy when offline.
// Data and fonts: served from cache, refreshed in the background.
// Never cached: Supabase, X and other APIs, so live feeds and sign-in stay live.
const V = "theluthi-v1";
const SHELL = ["/", "/index.html", "/login.html", "/manifest.webmanifest", "/icons/icon-192.png", "/icons/icon-512.png"];

self.addEventListener("install", e => {
  e.waitUntil(caches.open(V).then(c => Promise.allSettled(SHELL.map(u => c.add(u)))).then(() => self.skipWaiting()));
});
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== V).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});

const sameOrigin = url => url.origin === self.location.origin;
const isFont = url => /fonts\.(googleapis|gstatic)\.com$/.test(url.hostname);

self.addEventListener("fetch", e => {
  const req = e.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (!sameOrigin(url) && !isFont(url)) return;             // APIs go straight to the network
  if (url.pathname === "/config.json") return;               // always fresh

  if (req.mode === "navigate") {                             // pages: network first
    e.respondWith(fetch(req).then(res => {
      if (res.ok && !res.redirected) caches.open(V).then(c => c.put(req, res.clone()));
      return res;
    }).catch(() => caches.match(req).then(r => r || caches.match("/index.html"))));
    return;
  }
  e.respondWith(caches.open(V).then(async c => {             // everything else: stale while revalidate
    const hit = await c.match(req);
    const net = fetch(req).then(res => {
      if (res.ok && !res.redirected && (res.type === "basic" || res.type === "cors")) c.put(req, res.clone());
      return res;
    }).catch(() => hit);
    return hit || net;
  }));
});
