"""JSON API + static file server (standard library only)."""
from __future__ import annotations

import gzip
import hashlib
import json
import logging
import mimetypes
import re
import sys
from email.utils import formatdate, parsedate_to_datetime
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from datetime import date

from . import pasteimport, vocab
from .config import Config
from .export import Export
from .groceries import Groceries
from .photos import Photos
from .planner import Planner, saturday_on_or_before
from .settings import Settings
from .store import Store
from .timers import Timers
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
MIN_GZIP = 1000        # shorter answers fit in one packet anyway
log = logging.getLogger("http")


def _one(q: dict, key: str) -> str:
    v = q.get(key)
    if not v:
        raise ValueError(f"{key} puuttuu / {key} is missing")
    return v[0]


class App:
    def __init__(self, cfg: Config, store: Store, settings: Settings, planner: Planner | None = None,
                 timers: Timers | None = None):
        self.cfg, self.store, self.settings = cfg, store, settings
        self.planner = planner or Planner(store.db, store, settings)
        self.timers = timers or Timers(store.db, settings)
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

    def export(self, q) -> Export:
        return Export(self.store.db, self.photos, _one(q, "what"), q.get("photos", ["1"])[0] != "0", self.settings.today())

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

    # ---------------- cooking timers ----------------
    def timer_list(self, _q):
        return self.timers.list()

    def timer_start(self, _q, body):
        return self.timers.start(body)

    def timer_dismiss(self, _q, body):
        return self.timers.dismiss(body)

    def timer_test(self, _q, body):
        return self.timers.test(body)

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
        if q.get("week") == ["1"]:          # the days of this week before it too (the Today page)
            first = saturday_on_or_before(start)
            start, n = first, (start - first).days + n
        return self.planner.menu(start, n)

    def plan_candidates(self, q):
        return self.planner.candidates({k: v[0] for k, v in q.items()})

    def plan_create(self, _q, body):
        return self.planner.create(body)

    def plan_delete(self, _q, body):
        self.planner.draft(body.get("id"))          # a confirmed week isn't deleted: stop before its list is touched
        self.groceries.week_deleted(body.get("id"))
        return self.planner.delete(body.get("id"))

    def plan_suggest(self, _q, body):
        return self.planner.suggest(body.get("id"))

    def plan_people(self, _q, body):
        return self.planner.set_people(body)

    def plan_specials(self, _q, body):
        return self.planner.add_specials(body)

    def plan_status(self, _q, body):
        answer = self.planner.set_status(body)
        if body.get("confirmed"):
            self.groceries.week_confirmed(body.get("id"))
        return answer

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

    def session_extend(self, _q, body):
        return self.planner.extend_session(body)

    def session_move(self, _q, body):
        return self.planner.move_cooking(body)

    def plan_carry(self, _q, body):
        return self.planner.carry(body)

    # ---------------- the grocery list ----------------
    def grocery_list(self, q):
        return self.groceries.view(q["plan"][0] if q.get("plan") else None)

    def grocery_add(self, _q, body):
        return self.groceries.add(body)

    def grocery_remove(self, _q, body):
        return self.groceries.remove(body)

    def grocery_link(self, _q, body):
        return self.groceries.link(body)

    def week_add(self, _q, body):
        return self.groceries.week_add(body)

    def week_remove(self, _q, body):
        return self.groceries.week_remove(body)

    def next_add(self, _q, body):
        return self.groceries.next_add(body)

    def next_more(self, _q, body):
        return self.groceries.next_more(body)

    def next_remove(self, _q, body):
        return self.groceries.next_remove(body)

    def next_link(self, _q, body):
        return self.groceries.next_link(body)

    def next_move(self, _q, body):
        return self.groceries.next_move(body)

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

    def grocery_choose(self, _q, body):
        return self.groceries.choose(body)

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
        "/api/timers": "timer_list",
    }
    POST_ROUTES = {
        "/api/ingredients/save": "save_ingredient", "/api/ingredients/delete": "delete_ingredient",
        "/api/recipes/save": "save_recipe", "/api/recipes/delete": "delete_recipe",
        "/api/recipes/favourite": "favourite", "/api/recipes/import": "import_recipe", "/api/recipes/paste": "paste_recipe", "/api/settings/save": "save_settings",
        "/api/plan/create": "plan_create", "/api/plan/delete": "plan_delete", "/api/plan/suggest": "plan_suggest",
        "/api/plan/people": "plan_people", "/api/plan/specials": "plan_specials", "/api/plan/carry": "plan_carry", "/api/plan/status": "plan_status", "/api/plan/day": "plan_day",
        "/api/plan/session/save": "session_save", "/api/plan/session/delete": "session_delete",
        "/api/plan/session/lock": "session_lock", "/api/plan/session/swap": "session_swap",
        "/api/plan/session/side": "session_side", "/api/plan/session/extend": "session_extend", "/api/plan/session/move": "session_move",
        "/api/plan/holiday": "plan_holiday", "/api/photos/cover": "photo_cover", "/api/photos/delete": "photo_delete",
        "/api/groceries/add": "grocery_add", "/api/groceries/remove": "grocery_remove", "/api/groceries/link": "grocery_link",
        "/api/groceries/week/add": "week_add", "/api/groceries/week/remove": "week_remove",
        "/api/groceries/next/add": "next_add", "/api/groceries/next/more": "next_more", "/api/groceries/next/remove": "next_remove",
        "/api/groceries/next/link": "next_link", "/api/groceries/next/move": "next_move",
        "/api/groceries/tick": "grocery_tick", "/api/groceries/untick": "grocery_untick",
        "/api/groceries/order": "grocery_order", "/api/groceries/more": "grocery_add_more", "/api/groceries/shop": "grocery_shop", "/api/groceries/choose": "grocery_choose", "/api/groceries/regulars/set": "plan_set_regulars",
        "/api/regulars/save": "regular_save", "/api/regulars/delete": "regular_delete",
        "/api/timers/start": "timer_start", "/api/timers/dismiss": "timer_dismiss", "/api/timers/test": "timer_test",
    }


def page_for(path: str) -> str | None:
    if path in PAGES:
        return PAGES[path]
    for pattern, page in PAGE_PATTERNS:
        if pattern.fullmatch(path):
            return page
    return None


def static_version() -> str:
    """Changes whenever one of the app's own files (or the word lists) does. It goes into sw.js, so
    phones notice an update and fetch all the files again."""
    digest = hashlib.sha256(json.dumps(vocab.as_json(), ensure_ascii=False).encode())
    for f in sorted(STATIC.rglob("*")):
        if f.is_file():
            digest.update(f.relative_to(STATIC).as_posix().encode() + b"\0" + f.read_bytes())
    return digest.hexdigest()[:12]


@lru_cache(maxsize=64)
def _gzip_file(f: Path, _mtime_ns: int) -> bytes:
    return gzip.compress(f.read_bytes(), 9, mtime=0)


class Chunks:
    """Sends a file whose length isn't known beforehand. If the connection breaks, the closing piece
    is missing and the browser knows that the download failed."""

    def __init__(self, out):
        self.out = out

    def write(self, data) -> int:
        if data:
            self.out.write(b"%x\r\n" % len(data) + bytes(data) + b"\r\n")
        return len(data)

    def flush(self):
        self.out.flush()

    def end(self):
        self.out.write(b"0\r\n\r\n")


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        server_version = "Ruokalista/1.0"
        # Connections stay open between requests, so a page's files don't each wait for a new one.
        # The limit is longer than the 90 s after which Tailscale's proxy closes an idle one
        # itself, so it never sends a request into a connection that was just closed here.
        protocol_version = "HTTP/1.1"
        timeout = 120
        wbufsize = 64 * 1024              # headers and body leave together
        disable_nagle_algorithm = True    # and without waiting for the previous answer's receipt

        def log_message(self, fmt, *args):
            log.debug("%s - %s", self.address_string(), fmt % args)

        def _send(self, code, body: bytes, ctype: str, cache: str = "no-store", modified: str | None = None,
                  packed: bytes | None = None):
            """packed: the body already compressed, if the caller has it."""
            text = ctype.startswith(("text/", "application/json", "application/manifest"))
            if text and len(body) >= MIN_GZIP and "gzip" in (self.headers.get("Accept-Encoding") or ""):
                body, encoding = packed or gzip.compress(body, 5, mtime=0), "gzip"
            else:
                encoding = None
            self.send_response(code)
            if urlparse(self.path).path in OPEN_ROUTES:
                self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            self.send_header("X-Content-Type-Options", "nosniff")
            if text:
                self.send_header("Vary", "Accept-Encoding")
            if encoding:
                self.send_header("Content-Encoding", encoding)
            if modified:
                self.send_header("Last-Modified", modified)
            if self.close_connection:
                self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code, obj):
            self._send(code, json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8")

        def _read(self, n: int) -> bytes:
            """The request's body. Only after it has been read can the connection take another
            request (do_POST marks it to be closed until then)."""
            raw = self.rfile.read(n) if n else b""
            if not self.headers.get("Transfer-Encoding"):
                self.close_connection = self._close_after
            return raw

        def _body(self):
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_BODY:
                raise ValueError("Liian suuri pyyntö / Request too large")
            raw = self._read(n)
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
                code, answer = 200, fn(q, self._body()) if post else fn(q)
            except ConnectionError:           # the phone went away: nobody to answer
                raise
            except ValueError as e:
                code, answer = 400, {"error": str(e)}
            except Exception as e:
                log.exception("api error")
                code, answer = 500, {"error": f"{type(e).__name__}: {e}"}
            self._json(code, answer)
            return True

        def do_GET(self):
            if self.headers.get("Content-Length") or self.headers.get("Transfer-Encoding"):
                self.close_connection = True      # a body we won't read
            if self._dispatch(app.ROUTES):
                return
            path = urlparse(self.path).path
            if path == "/api/export":
                return self._export()
            if path.startswith("/photos/"):
                return self._photo(path.removeprefix("/photos/"))
            rel = page_for(path)
            if rel is None and path.startswith("/static/"):
                rel = path.removeprefix("/static/")
            f = (STATIC / rel).resolve() if rel else None
            if f is None or STATIC.resolve() not in f.parents or not f.is_file():
                return self._send(404, b"not found", "text/plain")
            if rel == "sw.js":
                body = f.read_text(encoding="utf-8").replace("__VERSION__", static_version()).encode()
                return self._send(200, body, "text/javascript; charset=utf-8", "no-cache")
            # "no-cache" makes the browser ask every time; Last-Modified lets us answer "unchanged"
            # without sending the file again
            stat = f.stat()
            mtime = int(stat.st_mtime)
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
            packed = _gzip_file(f, stat.st_mtime_ns) if ctype.endswith("charset=utf-8") else None
            self._send(200, f.read_bytes(), ctype, "no-cache", formatdate(mtime, usegmt=True), packed)

        def _export(self):
            try:
                export = app.export(parse_qs(urlparse(self.path).query))
            except ValueError as e:
                return self._json(400, {"error": str(e)})
            except Exception as e:
                log.exception("export")
                return self._json(500, {"error": f"{type(e).__name__}: {e}"})
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Disposition", f'attachment; filename="{export.filename}"')
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            after, self.close_connection = self.close_connection, True     # if it's cut short
            out = Chunks(self.wfile)
            export.write(out)
            out.end()
            self.close_connection = after

        def _photo_upload(self):
            """A photo is sent as the JPEG itself (image/jpeg needs a CORS preflight too)."""
            u = urlparse(self.path)
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if not 0 < n <= MAX_PHOTO:
                    raise ValueError("Kuva puuttuu tai on liian suuri / The photo is missing or too large")
                code, answer = 200, app.photo_upload(parse_qs(u.query), self._read(n))
            except ConnectionError:
                raise
            except ValueError as e:
                code, answer = 400, {"error": str(e)}
            except Exception as e:
                log.exception("photo upload")
                code, answer = 500, {"error": f"{type(e).__name__}: {e}"}
            self._json(code, answer)

        def _photo(self, name: str):
            f = app.photos.path(name)
            if f is None or not f.is_file():
                return self._send(404, b"not found", "text/plain")
            # a photo's name never changes and is never reused: it can be kept for good
            self._send(200, f.read_bytes(), "image/jpeg", "public, max-age=31536000, immutable")

        def do_POST(self):
            # closed after this request unless _read gets its whole body
            self._close_after, self.close_connection = self.close_connection, True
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


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64       # a page opens several connections at once; the default is 5

    def handle_error(self, request, client_address):
        # a phone that loses its signal or closes the page mid-answer is not an error
        if isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            log.debug("%s went away", client_address[0])
        else:
            log.exception("request from %s", client_address[0])


def make_server(app: App) -> ThreadingHTTPServer:
    return Server((app.cfg.host, app.cfg.port), make_handler(app))
