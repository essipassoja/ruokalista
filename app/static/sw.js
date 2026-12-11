// Service worker: makes the app installable and lets it open without a connection, e.g. in the
// shop with a weak signal. Everything is network first; the cached copy is used when the Pi can't
// be reached (or, for the app's own files, is slow to answer: see SLOW_MS). Recipe data is cached too, so recipes opened before can be read offline
// (pages then show "App not reachable"). Changes are never cached: they need the Pi.
const CACHE = "ruokalista-v15";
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

// The app's own files (pages, scripts, styles) are taken from the cache if the network hasn't
// answered in this time: with a weak signal the app opens at once, and the new copy is saved for
// next time. Data (/api/) always waits for the Pi, so the shopping list never shows old ticks.
const SLOW_MS = 2500;

self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin) return;
  const isApi = url.pathname.startsWith("/api/");
  if (isApi && !CACHED_API.includes(url.pathname)) return;
  const net = fetch(e.request).then((r) => {
    if (r.ok) { const copy = r.clone(); return caches.open(CACHE).then((c) => c.put(e.request, copy)).then(() => r, () => r); }
    return r;
  });
  e.waitUntil(net.catch(() => {}));          // the cache is updated even if the old copy was shown
  const fallback = () => fromCache(e.request, url);
  if (isApi) {
    e.respondWith(net.catch(fallback));
    return;
  }
  e.respondWith(new Promise((resolve) => {
    let done = false;
    const answer = (r) => { if (!done) { done = true; resolve(r); } };
    net.then(answer, () => fallback().then(answer));
    setTimeout(async () => {
      if (!done && await caches.match(e.request)) answer(await fallback());
    }, SLOW_MS);
  }));
});
