// Service worker: makes the app installable and lets it open without a connection, e.g. in the
// shop with a weak signal. Everything is network first; the cached copy is used only when the Pi
// can't be reached. Recipe data is cached too, so recipes opened before can be read offline
// (pages then show "App not reachable"). Changes are never cached: they need the Pi.
const CACHE = "ruokalista-v12";
const SHELL = [
  "/", "/recipes", "/recipes/new", "/ingredients", "/settings", "/plan", "/groceries",
  "/static/recipe/index.html", "/static/edit/index.html",
  "/static/base.css", "/static/i18n.js", "/static/app.js", "/static/icons/icon-192.png",
  "/static/recipes/recipes.css", "/static/recipes/recipes.js",
  "/static/recipe/recipe.css", "/static/recipe/recipe.js",
  "/static/edit/edit.css", "/static/edit/edit.js",
  "/static/ingredients/ingredients.css", "/static/ingredients/ingredients.js",
  "/static/settings/settings.css", "/static/settings/settings.js",
  "/static/plan/plan.css", "/static/plan/plan.js",
  "/static/groceries/groceries.css", "/static/groceries/groceries.js",
  "/static/today/today.css", "/static/today/today.js", "/static/recipes/index.html",
  "/api/vocab",
];
// pages with an id in the address are the same file for every id
const TEMPLATES = [[/^\/recipes\/\d+$/, "/static/recipe/index.html"], [/^\/recipes\/\d+\/edit$/, "/static/edit/index.html"]];
const CACHED_API = ["/api/vocab", "/api/shops", "/api/recipes", "/api/recipe", "/api/ingredients", "/api/plan", "/api/groceries", "/api/holidays", "/api/today"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys()
    .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

async function fromCache(req, url) {
  const hit = await caches.match(req);
  if (hit) {
    if (!url.pathname.startsWith("/api/")) return hit;
    // tell the page this is an old copy
    const headers = new Headers(hit.headers);
    headers.set("X-From-Cache", "1");
    return new Response(await hit.blob(), { status: hit.status, headers });
  }
  for (const [re, page] of TEMPLATES) if (re.test(url.pathname)) return caches.match(page);
  if (req.mode === "navigate") return caches.match("/");
  return Response.error();
}

self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin) return;
  if (url.pathname.startsWith("/api/") && !CACHED_API.includes(url.pathname)) return;
  e.respondWith(
    fetch(e.request)
      .then((r) => {
        if (r.ok) { const copy = r.clone(); caches.open(CACHE).then((c) => c.put(e.request, copy)); }
        return r;
      })
      .catch(() => fromCache(e.request, url))
  );
});
