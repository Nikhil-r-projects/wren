/* Keeps the app shell available offline. API calls always go to the engine and are never cached. */
const CACHE = "wren-app-v5";
const SHELL = ["./", "index.html", "app.css", "app.js", "store.js", "config.js", "mishti.js", "qrcode.js", "canvas.js", "board.js", "icon.svg", "manifest.webmanifest",
  "fonts/space-grotesk-latin-400-normal.woff2", "fonts/space-grotesk-latin-500-normal.woff2", "fonts/space-grotesk-latin-700-normal.woff2",
  "fonts/caveat-latin-600-normal.woff2", "fonts/ibm-plex-mono-latin-500-normal.woff2"];
self.addEventListener("install", (e) => { e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting())); });
self.addEventListener("activate", (e) => { e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim())); });
self.addEventListener("fetch", (e) => {
  const u = new URL(e.request.url);
  const scope = new URL(self.registration.scope).pathname;
  if (e.request.method !== "GET" || u.origin !== location.origin || !u.pathname.startsWith(scope) || u.pathname.endsWith("config.json")) return;
  e.respondWith(fetch(e.request).then((r) => { const copy = r.clone(); caches.open(CACHE).then((c) => c.put(e.request, copy)); return r; })
    .catch(() => caches.match(e.request).then((r) => r || caches.match("index.html"))));
});
