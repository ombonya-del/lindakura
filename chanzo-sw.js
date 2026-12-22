// Chanzo? (chanzo.theluthi.org) offline shell. Pages come from the network first, so a new episode shows at once;
// the shell is kept for when the phone is offline. Supabase data and media are never cached here.
const V = "chanzo-v3";
const SHELL = ["/", "/chanzo/app.css", "/chanzo/app.js", "/chanzo/app.webmanifest", "/config.json",
  "/assets/fonts/DMSans-Variable.ttf", "/assets/fonts/DMSerifDisplay-Regular.ttf", "/chanzo/icons/icon-192.png", "/chanzo/icons/favicon-32.png"];

self.addEventListener("install", e => {
  e.waitUntil(caches.open(V).then(c => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== V).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener("fetch", e => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin) return;           // Supabase goes straight to the network
  if (u.pathname === "/privacy") return;                                            // the privacy page is its own page
  if (e.request.mode === "navigate") {                                              // "/", "/1", "/2"...: same app shell
    e.respondWith(fetch(e.request).then(r => { const c = r.clone(); caches.open(V).then(x => x.put("/", c)); return r; })
      .catch(() => caches.match("/")));
    return;
  }
  e.respondWith(caches.match(e.request).then(hit => {
    const net = fetch(e.request).then(r => { if (r.ok) { const c = r.clone(); caches.open(V).then(x => x.put(e.request, c)); } return r; });
    return hit || net;
  }));
});
