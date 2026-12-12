// Service worker: makes the app installable, quick to open, and usable without a connection, e.g.
// in the shop with a weak signal.
// - The app's own files (pages, scripts, styles) always come from the phone's copy, without asking
//   the Pi. The server puts a version in place of __VERSION__ that changes whenever any of them
//   does; the browser then runs "install", which fetches them all again. So they are always all
//   from the same version, and nothing here needs changing by hand.
// - Data (/api/) always comes from the Pi, so the shopping list never shows old ticks. The last
//   copy is used only when the Pi can't be reached (pages then show "App not reachable").
// - Changes are never cached: they need the Pi.
const CACHE = "ruokalista-__VERSION__";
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
const CACHED_API = ["/api/shops", "/api/recipes", "/api/recipe", "/api/ingredients", "/api/plan", "/api/groceries", "/api/holidays", "/api/today"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys()
    .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

const inCache = async (key) => (await caches.open(CACHE)).match(key, { ignoreVary: true });

async function fetchAndKeep(req) {
  const r = await fetch(req);
  if (r.ok) {
    const copy = r.clone();
    caches.open(CACHE).then((c) => c.put(req, copy)).catch(() => {});
  }
  return r;
}

// the app's own file for this address, or null
function shellFile(path) {
  for (const [re, page] of TEMPLATES) if (re.test(path)) return page;
  return SHELL.includes(path) ? path : null;
}

async function data(req) {
  try {
    return await fetchAndKeep(req);
  } catch {
    const hit = await inCache(req);
    if (!hit) return Response.error();
    // tell the page this is an old copy
    const headers = new Headers(hit.headers);
    headers.set("X-From-Cache", "1");
    return new Response(await hit.blob(), { status: hit.status, headers });
  }
}

async function other(req) {
  try {
    return await fetchAndKeep(req);
  } catch {
    return (await inCache(req)) || (req.mode === "navigate" && await inCache("/")) || Response.error();
  }
}

self.addEventListener("fetch", (e) => {
  const req = e.request, url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== location.origin) return;
  const own = shellFile(url.pathname);
  if (own) e.respondWith(inCache(own).then((hit) => hit || fetch(req)));
  // a photo's name is never reused, so a kept copy is always right
  else if (url.pathname.startsWith("/photos/")) e.respondWith(inCache(req).then((hit) => hit || fetchAndKeep(req)));
  else if (CACHED_API.includes(url.pathname)) e.respondWith(data(req));
  else if (!url.pathname.startsWith("/api/")) e.respondWith(other(req));
});
