/*
 * Takrar Mitra service worker: caches the APP SHELL ONLY (static files + an offline page).
 * It never caches API responses (/api/*), tracking pages, or any page with personal data:
 * page navigations always go to the network; only when offline is the generic /offline page shown.
 */
const VERSION = "tm-shell-v1";
const SHELL = [
  "/offline",
  "/manifest.json",
  "/icons/icon.svg",
  "/icons/icon-192.png",
  "/icons/icon-512.png",
  "/fonts/noto-sans-devanagari-devanagari-wght-normal.woff2",
  "/fonts/noto-sans-devanagari-latin-wght-normal.woff2",
];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(VERSION).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== VERSION).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

function isStatic(url) {
  return url.pathname.startsWith("/_next/static/") || url.pathname.startsWith("/fonts/") ||
    url.pathname.startsWith("/icons/") || url.pathname === "/manifest.json";
}

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/api/")) return; // never touch API traffic

  if (req.mode === "navigate") {
    // network only; generic offline page as fallback (not cached per URL, so no personal data is stored)
    event.respondWith(fetch(req).catch(() => caches.match("/offline")));
    return;
  }

  if (isStatic(url)) {
    // immutable hashed assets: cache first, then network (and remember)
    event.respondWith(
      caches.match(req).then((hit) => hit || fetch(req).then((res) => {
        if (res.ok && res.type === "basic") {
          const copy = res.clone();
          caches.open(VERSION).then((c) => c.put(req, copy));
        }
        return res;
      })),
    );
  }
});
