"""JSON API + static file server (standard library only)."""
from __future__ import annotations

import json
import logging
import mimetypes
import re
from email.utils import formatdate, parsedate_to_datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from datetime import date

from . import pasteimport, vocab
from .config import Config
from .groceries import Groceries
from .photos import Photos
from .planner import Planner
from .settings import Settings
from .store import Store
from .webimport import import_recipe

STATIC = Path(__file__).parent / "static"
# the service worker and manifest are served from the root so they control the whole app
PAGES = {
    "/": "today/index.html", "/recipes": "recipes/index.html", "/recipes/new": "edit/index.html",
    "/ingredients": "ingredients/index.html", "/settings": "settings/index.html", "/plan": "plan/index.html",
    "/groceries": "groceries/index.html",
    "/sw.js": "sw.js", "/manifest.webmanifest": "manifest.webmanifest",
}
PAGE_PATTERNS = [
    (re.compile(r"/recipes/\d+"), "recipe/index.html"),
    (re.compile(r"/recipes/\d+/edit"), "edit/index.html"),
]
# read by other apps' pages on the home network (sahkovahti's front page shows today's menu)
OPEN_ROUTES = {"/api/today"}
mimetypes.add_type("application/manifest+json", ".webmanifest")
mimetypes.add_type("text/javascript", ".js")
MAX_BODY = 1_000_000   # a long recipe is a few kB
MAX_PHOTO = 8_000_000
log = logging.getLogger("http")


def _one(q: dict, key: str) -> str:
    v = q.get(key)
    if not v:
        raise ValueError(f"{key} puuttuu / {key} is missing")
    return v[0]


class App:
    def __init__(self, cfg: Config, store: Store, settings: Settings, planner: Planner | None = None):
        self.cfg, self.store, self.settings = cfg, store, settings
        self.planner = planner or Planner(store.db, store, settings)
        self.groceries = Groceries(store.db, store, settings, self.planner)
        self.photos = Photos(store.db, Path(cfg.db_path).parent / "photos")

    # ---------------- endpoints ----------------
    def vocab(self, _q):
        return vocab.as_json()

    def shops(self, _q):
        return {"shops": self.settings.shops(), "members": [{"id": m["id"], "name": m["name"]} for m in self.settings.members()]}

    def ingredients(self, _q):
        return {"ingredients": self.store.ingredients(), "shops": self.settings.shops()}

    def recipes(self, _q):
        return {"recipes": self.store.recipes()}

    def recipe(self, q):
        return self.store.recipe(_one(q, "id"))

    def save_ingredient(self, _q, body):
        return self.store.save_ingredient(body)

    def delete_ingredient(self, _q, body):
        return self.store.delete_ingredient(body.get("id"))

    def save_recipe(self, _q, body):
        return self.store.save_recipe(body)

    def delete_recipe(self, _q, body):
        self.photos.delete_recipe(body.get("id"))
        return self.store.delete_recipe(body.get("id"))

    def photo_upload(self, q, data: bytes):
        return self.photos.add(_one(q, "recipe"), data, q["taken"][0] if q.get("taken") else None)

    def photo_cover(self, _q, body):
        return self.photos.set_cover(body.get("id"))

    def photo_delete(self, _q, body):
        return self.photos.delete(body.get("id"))

    def import_recipe(self, _q, body):
        url = body.get("url")
        if not isinstance(url, str) or not url.strip():
            raise ValueError("Anna osoite / Give the address")
        return import_recipe(url, self.store.ingredients())

    def paste_help(self, _q):
        return {"text": pasteimport.instructions(self.store.ingredients())}

    def paste_recipe(self, _q, body):
        return pasteimport.draft(body.get("text"), self.store.ingredients())

    def favourite(self, _q, body):
        return self.store.set_favourite(body.get("id"), body.get("favourite"))

    def food_holidays(self, _q):
        return {"holidays": self.settings.food.all(), "dates": self.settings.food.next_dates(self.settings.today())}

    def settings_page(self, _q):
        return self.settings.page()

    def save_settings(self, _q, body):
        return self.settings.save(body)

    def prefs(self, _q):
        return self.settings.prefs()

    def days(self, q):
        try:
            start = date.fromisoformat(q["from"][0]) if q.get("from") else self.settings.today()
            n = int(q["days"][0]) if q.get("days") else 21
        except ValueError:
            raise ValueError("from=YYYY-MM-DD, days=1..120") from None
        if not 1 <= n <= 120:
            raise ValueError("days=1..120")
        return self.settings.days(start, n)

    # ---------------- the planner ----------------
    def plan(self, q):
        if q.get("start"):
            try:
                start = date.fromisoformat(q["start"][0])
            except ValueError:
                raise ValueError("start=YYYY-MM-DD") from None
        else:
            start = self.planner.default_start()
        if start.weekday() != 5:
            raise ValueError("Jakso alkaa lauantaina / A period starts on a Saturday")
        return self.planner.view_for(start)

    def today(self, q):
        try:
            start = date.fromisoformat(q["from"][0]) if q.get("from") else self.settings.today()
            n = int(q["days"][0]) if q.get("days") else 7
        except ValueError:
            raise ValueError("from=YYYY-MM-DD, days=1..31") from None
        if not 1 <= n <= 31:
            raise ValueError("days=1..31")
        return self.planner.menu(start, n)

    def plan_candidates(self, q):
        return self.planner.candidates({k: v[0] for k, v in q.items()})

    def plan_create(self, _q, body):
        return self.planner.create(body)

    def plan_delete(self, _q, body):
        return self.planner.delete(body.get("id"))

    def plan_suggest(self, _q, body):
        return self.planner.suggest(body.get("id"))

    def plan_people(self, _q, body):
        return self.planner.set_people(body)

    def plan_specials(self, _q, body):
        return self.planner.add_specials(body)

    def plan_status(self, _q, body):
        return self.planner.set_status(body)

    def plan_day(self, _q, body):
        return self.planner.set_day(body)

    def plan_holiday(self, _q, body):
        return self.planner.holiday_dish(body)

    def session_save(self, _q, body):
        return self.planner.save_session(body)

    def session_delete(self, _q, body):
        return self.planner.delete_session(body)

    def session_lock(self, _q, body):
        return self.planner.lock_session(body)

    def session_swap(self, _q, body):
        return self.planner.swap_session(body)

    def session_side(self, _q, body):
        return self.planner.add_side(body)

    # ---------------- the grocery list ----------------
    def grocery_list(self, q):
        return self.groceries.view(q["plan"][0] if q.get("plan") else None)

    def grocery_add(self, _q, body):
        return self.groceries.add(body)

    def grocery_remove(self, _q, body):
        return self.groceries.remove(body)

    def grocery_link(self, _q, body):
        return self.groceries.link(body)

    def grocery_tick(self, _q, body):
        return self.groceries.tick(body)

    def grocery_untick(self, _q, body):
        return self.groceries.clear_ticks(body)

    def grocery_order(self, _q, body):
        return self.groceries.set_order(body)

    def plan_regulars(self, q):
        return self.groceries.regulars_for(_one(q, "plan"))

    def plan_set_regulars(self, _q, body):
        return self.groceries.set_regulars(body)

    def grocery_more(self, q):
        return self.groceries.more(_one(q, "plan"))

    def grocery_add_more(self, _q, body):
        return self.groceries.add_more(body)

    def grocery_shop(self, _q, body):
        return self.groceries.set_shop(body)

    def regulars(self, _q):
        return self.groceries.regulars()

    def regular_save(self, _q, body):
        return self.groceries.save_regular(body)

    def regular_delete(self, _q, body):
        return self.groceries.delete_regular(body)

    ROUTES = {
        "/api/vocab": "vocab", "/api/ingredients": "ingredients", "/api/shops": "shops", "/api/recipes": "recipes",
        "/api/recipe": "recipe", "/api/recipes/paste-help": "paste_help", "/api/settings": "settings_page", "/api/prefs": "prefs", "/api/days": "days", "/api/holidays": "food_holidays", "/api/today": "today",
        "/api/plan": "plan", "/api/plan/candidates": "plan_candidates",
        "/api/groceries": "grocery_list", "/api/groceries/regulars": "plan_regulars", "/api/groceries/more": "grocery_more", "/api/regulars": "regulars",
    }
    POST_ROUTES = {
        "/api/ingredients/save": "save_ingredient", "/api/ingredients/delete": "delete_ingredient",
        "/api/recipes/save": "save_recipe", "/api/recipes/delete": "delete_recipe",
        "/api/recipes/favourite": "favourite", "/api/recipes/import": "import_recipe", "/api/recipes/paste": "paste_recipe", "/api/settings/save": "save_settings",
        "/api/plan/create": "plan_create", "/api/plan/delete": "plan_delete", "/api/plan/suggest": "plan_suggest",
        "/api/plan/people": "plan_people", "/api/plan/specials": "plan_specials", "/api/plan/status": "plan_status", "/api/plan/day": "plan_day",
        "/api/plan/session/save": "session_save", "/api/plan/session/delete": "session_delete",
        "/api/plan/session/lock": "session_lock", "/api/plan/session/swap": "session_swap",
        "/api/plan/session/side": "session_side",
        "/api/plan/holiday": "plan_holiday", "/api/photos/cover": "photo_cover", "/api/photos/delete": "photo_delete",
        "/api/groceries/add": "grocery_add", "/api/groceries/remove": "grocery_remove", "/api/groceries/link": "grocery_link",
        "/api/groceries/tick": "grocery_tick", "/api/groceries/untick": "grocery_untick",
        "/api/groceries/order": "grocery_order", "/api/groceries/more": "grocery_add_more", "/api/groceries/shop": "grocery_shop", "/api/groceries/regulars/set": "plan_set_regulars",
        "/api/regulars/save": "regular_save", "/api/regulars/delete": "regular_delete",
    }


def page_for(path: str) -> str | None:
    if path in PAGES:
        return PAGES[path]
    for pattern, page in PAGE_PATTERNS:
        if pattern.fullmatch(path):
            return page
    return None


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        server_version = "Ruokalista/1.0"

        def log_message(self, fmt, *args):
            log.debug("%s - %s", self.address_string(), fmt % args)

        def _send(self, code, body: bytes, ctype: str, cache: str = "no-store", modified: str | None = None):
            self.send_response(code)
            if urlparse(self.path).path in OPEN_ROUTES:
                self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            self.send_header("X-Content-Type-Options", "nosniff")
            if modified:
                self.send_header("Last-Modified", modified)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code, obj):
            self._send(code, json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8")

        def _body(self):
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_BODY:
                raise ValueError("Liian suuri pyyntö / Request too large")
            raw = self.rfile.read(n) if n else b""
            try:
                body = json.loads(raw) if raw.strip() else {}
            except (json.JSONDecodeError, UnicodeDecodeError):
                raise ValueError("Pyyntö ei ole JSONia / Request body is not valid JSON") from None
            if not isinstance(body, dict):
                raise ValueError("Pyyntö ei ole JSON-olio / Request body must be a JSON object")
            return body

        def _dispatch(self, routes, post=False):
            u = urlparse(self.path)
            name = routes.get(u.path)
            if not name:
                return False
            try:
                q = parse_qs(u.query)
                fn = getattr(app, name)
                self._json(200, fn(q, self._body()) if post else fn(q))
            except ValueError as e:
                self._json(400, {"error": str(e)})
            except Exception as e:
                log.exception("api error")
                self._json(500, {"error": f"{type(e).__name__}: {e}"})
            return True

        def do_GET(self):
            if self._dispatch(app.ROUTES):
                return
            path = urlparse(self.path).path
            if path.startswith("/photos/"):
                return self._photo(path.removeprefix("/photos/"))
            rel = page_for(path)
            if rel is None and path.startswith("/static/"):
                rel = path.removeprefix("/static/")
            f = (STATIC / rel).resolve() if rel else None
            if f is None or STATIC.resolve() not in f.parents or not f.is_file():
                return self._send(404, b"not found", "text/plain")
            # "no-cache" makes the browser ask every time; Last-Modified lets us answer "unchanged"
            # without sending the file again
            mtime = int(f.stat().st_mtime)
            since = self.headers.get("If-Modified-Since")
            try:
                if since and int(parsedate_to_datetime(since).timestamp()) >= mtime:
                    self.send_response(304)
                    self.send_header("Cache-Control", "no-cache")
                    self.end_headers()
                    return
            except (TypeError, ValueError):
                pass
            ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
            if ctype.startswith("text/") or ctype.endswith(("javascript", "json")):
                ctype += "; charset=utf-8"
            self._send(200, f.read_bytes(), ctype, "no-cache", formatdate(mtime, usegmt=True))

        def _photo_upload(self):
            """A photo is sent as the JPEG itself (image/jpeg needs a CORS preflight too)."""
            u = urlparse(self.path)
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if not 0 < n <= MAX_PHOTO:
                    raise ValueError("Kuva puuttuu tai on liian suuri / The photo is missing or too large")
                self._json(200, app.photo_upload(parse_qs(u.query), self.rfile.read(n)))
            except ValueError as e:
                self._json(400, {"error": str(e)})
            except Exception as e:
                log.exception("photo upload")
                self._json(500, {"error": f"{type(e).__name__}: {e}"})

        def _photo(self, name: str):
            f = app.photos.path(name)
            if f is None or not f.is_file():
                return self._send(404, b"not found", "text/plain")
            # a photo's name never changes and is never reused: it can be kept for good
            self._send(200, f.read_bytes(), "image/jpeg", "public, max-age=31536000, immutable")

        def do_POST(self):
            # JSON only: browsers can't send that cross-site without a CORS preflight (which we
            # never answer), so a random web page can't change recipes on the home network.
            ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            if urlparse(self.path).path == "/api/photos/upload":
                if ctype != "image/jpeg":
                    return self._json(415, {"error": "Content-Type must be image/jpeg"})
                return self._photo_upload()
            if ctype != "application/json":
                return self._json(415, {"error": "Content-Type must be application/json"})
            if not self._dispatch(app.POST_ROUTES, post=True):
                self._send(404, b"not found", "text/plain")

    return Handler


def make_server(app: App) -> ThreadingHTTPServer:
    httpd = ThreadingHTTPServer((app.cfg.host, app.cfg.port), make_handler(app))
    httpd.daemon_threads = True
    return httpd
