"""Import a recipe from a web address: most recipe sites (Valio, K-Ruoka, Kotikokki, Yhteishyvä…)
include the recipe as schema.org/Recipe data in the page. That gives the name, description,
portions, times, ingredient lines and steps, in the page's language; the other language is filled
in by hand. Pictures are never fetched.

The result is a draft for the recipe editor, not saved: ingredient lines are split into amount,
unit and text, and matched to the dictionary where the name is found in the text.
"""
from __future__ import annotations

import html
import ipaddress
import json
import re
import socket
import urllib.error
import urllib.request
from fractions import Fraction
from urllib.parse import urlparse

from . import vocab
from .store import fold

MAX_PAGE = 3_000_000
TIMEOUT = 12
AGENT = "Mozilla/5.0 (compatible; Ruokalista recipe import)"

# how units are written on recipe pages → our units
UNIT_WORDS = {
    "g": "g", "gr": "g", "gramma": "g", "grammaa": "g", "gram": "g", "grams": "g",
    "kg": "kg", "kilo": "kg", "kiloa": "kg",
    "ml": "ml", "cl": "cl", "dl": "dl", "l": "l", "litra": "l", "litraa": "l", "litre": "l", "liter": "l",
    "rkl": "rkl", "ruokalusikka": "rkl", "ruokalusikallinen": "rkl", "tbsp": "rkl", "tablespoon": "rkl", "tablespoons": "rkl",
    "tl": "tl", "teelusikka": "tl", "teelusikallinen": "tl", "tsp": "tl", "teaspoon": "tl", "teaspoons": "tl",
    "mm": "mm", "maustemitta": "mm", "maustemittaa": "mm",
    "kpl": "kpl", "pcs": "kpl", "piece": "kpl", "pieces": "kpl",
    "prk": "prk", "purkki": "prk", "purkkia": "prk", "pkt": "pkt", "paketti": "pkt", "pakettia": "pkt", "pack": "pkt",
    "pss": "pss", "pussi": "pss", "pussia": "pss", "rs": "rs", "rasia": "rs", "rasiaa": "rs",
    "tlk": "tlk", "tölkki": "tlk", "tölkkiä": "tlk", "can": "tlk", "plo": "plo", "pullo": "plo", "pulloa": "plo",
    "kynsi": "kynsi", "kynttä": "kynsi", "clove": "kynsi", "cloves": "kynsi",
    "nippu": "nippu", "nippua": "nippu", "bunch": "nippu", "ruukku": "ruukku", "ruukkua": "ruukku",
    "viipale": "viipale", "viipaletta": "viipale", "slice": "viipale", "slices": "viipale", "ripaus": "ripaus", "pinch": "ripaus",
}
FRACTIONS = {"½": "1/2", "⅓": "1/3", "⅔": "2/3", "¼": "1/4", "¾": "3/4", "⅛": "1/8"}
NUMBER = r"\d+\s+\d+/\d+|\d+(?:[.,]\d+)?(?:\s*/\s*\d+)?"      # 1 1/2 | 1,5 | 1/2 | 400


# ---------------- fetching, never inside the home network ----------------
def _public(host: str) -> None:
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        raise ValueError("Osoitetta ei löydy / Address not found") from None
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if not ip.is_global:
            raise ValueError("Vain julkiset verkkosivut / Only public web pages")


def _check_url(url: str) -> str:
    u = urlparse(url.strip())
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ValueError("Osoitteen pitää alkaa http:// tai https:// / The address must start with http:// or https://")
    _public(u.hostname)
    return url.strip()


class _Redirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _check_url(newurl)                     # a redirect can't lead into the home network either
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url: str) -> tuple[str, str]:
    """(page HTML, final address)."""
    url = _check_url(url)
    opener = urllib.request.build_opener(_Redirects)
    req = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "text/html,application/xhtml+xml"})
    try:
        with opener.open(req, timeout=TIMEOUT) as r:
            raw = r.read(MAX_PAGE + 1)
            charset = r.headers.get_content_charset() or "utf-8"
            final = r.geturl()
    except urllib.error.HTTPError as e:
        raise ValueError(f"Sivu vastasi {e.code} / The page answered {e.code}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise ValueError(f"Sivua ei saatu / Couldn't get the page: {getattr(e, 'reason', e)}") from None
    if len(raw) > MAX_PAGE:
        raise ValueError("Sivu on liian suuri / The page is too large")
    return raw.decode(charset, errors="replace"), final


# ---------------- reading the page ----------------
def _text(v) -> str:
    """Plain text from a value that may hold HTML and entities."""
    if v is None:
        return ""
    if isinstance(v, list):
        v = " ".join(_text(x) for x in v)
    v = re.sub(r"<[^>]+>", " ", html.unescape(str(v)))
    return re.sub(r"\s+", " ", html.unescape(v)).strip()


def _is_recipe(x) -> bool:
    t = x.get("@type") if isinstance(x, dict) else None
    return t == "Recipe" or (isinstance(t, list) and "Recipe" in t)


def find_recipe(page: str) -> dict | None:
    """The schema.org/Recipe object in the page's JSON-LD, wherever it is nested."""
    for block in re.findall(r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', page, re.S | re.I):
        try:
            data = json.loads(block.strip())
        except json.JSONDecodeError:
            continue
        todo = [data]
        while todo:
            x = todo.pop()
            if _is_recipe(x):
                return x
            if isinstance(x, list):
                todo.extend(x)
            elif isinstance(x, dict):
                todo.extend(v for v in x.values() if isinstance(v, (list, dict)))
    return None


def minutes(v) -> int | None:
    """ISO 8601 duration (PT1H30M) → minutes."""
    m = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:\d+S)?)?", str(v or "").strip())
    if not m or not any(m.groups()):
        return None
    d, hh, mm = (int(x or 0) for x in m.groups())
    return d * 1440 + hh * 60 + mm


def _number(s: str) -> float:
    s = s.replace(",", ".").strip()
    if " " in s and "/" in s:                       # 1 1/2
        whole, frac = s.split(None, 1)
        return float(int(whole) + Fraction(frac.replace(" ", "")))
    return float(Fraction(s.replace(" ", ""))) if "/" in s else float(s)


def split_line(line: str) -> tuple[float | None, str, str]:
    """"400 g broilerin rintafileetä" → (400, "g", "broilerin rintafileetä"); "1-2 rkl" takes the first."""
    s = line.strip()
    for k, v in FRACTIONS.items():
        s = re.sub(rf"(\d)\s*{k}", rf"\1 {v}", s).replace(k, v)
    times = re.match(r"^(\d+)\s*[x×]\s*(.*)$", s)       # 2 x 400 g: twice the amount
    if times:
        amount, unit, rest = split_line(times.group(2))
        if amount is not None:
            return amount * int(times.group(1)), unit, rest
    m = re.match(rf"^({NUMBER})(?:\s*[-–]\s*(?:{NUMBER}))?\s*(.*)$", s)
    if not m:
        return None, "", s
    try:
        amount = _number(m.group(1))
    except (ValueError, ZeroDivisionError):
        return None, "", s
    rest = m.group(2)
    w = re.match(r"^([^\W\d]+)\.?\s*(.*)$", rest)
    if w and w.group(1).lower() in UNIT_WORDS:
        return amount, UNIT_WORDS[w.group(1).lower()], w.group(2).strip()
    return amount, "", rest.strip()


def match_ingredient(text: str, ingredients: list[dict]) -> dict | None:
    """The dictionary entry whose name is in the text ("broilerin rintafileetä" finds Broilerin
    rintafilee); the longest name wins. Finnish endings are allowed: "sipulia" finds Sipuli. Failing
    that, the last word of a longer name counts, as a weaker guess: "broilerin rintafileetä" finds
    Kanan rintafilee."""
    t = " " + fold(text) + " "
    found = lambda n: (" " + n) in t or (len(n) > 5 and (" " + n[:-1]) in t)   # noqa: E731  rintafile(etä)
    best, size = None, 0
    for g in ingredients:
        for name in (g["name_fi"], g["name_en"]):
            n = fold(name)
            if len(n) < 3:
                continue
            if found(n):
                score = 1000 + len(n)
            elif " " in n and len(n.rsplit(" ", 1)[1]) >= 5 and found(n.rsplit(" ", 1)[1]):
                score = len(n.rsplit(" ", 1)[1])
            else:
                continue
            if score > size:
                best, size = g, score
    return best


def _steps(v) -> list[str]:
    if isinstance(v, str):
        parts = [p for p in re.split(r"\n+|(?<=\.)\s+(?=\d+\.\s)", _text(v.replace("<br>", "\n"))) if p.strip()]
        return [re.sub(r"^\d+\.\s*", "", p).strip() for p in parts]
    out = []
    for x in v if isinstance(v, list) else [v]:
        if isinstance(x, str):
            out.append(_text(x))
        elif isinstance(x, dict) and x.get("itemListElement"):
            out.extend(_steps(x["itemListElement"]))     # HowToSection
        elif isinstance(x, dict):
            out.append(_text(x.get("text") or x.get("name")))
    return [s for s in out if s]


def draft(page: str, url: str, ingredients: list[dict]) -> dict:
    """A recipe for the editor from the page, in the page's language."""
    r = find_recipe(page)
    if not r:
        raise ValueError("Sivulta ei löytynyt reseptiä (schema.org/Recipe) / No recipe found on the page (schema.org/Recipe)")
    lang = str(r.get("inLanguage") or "")
    if not lang:
        m = re.search(r'<html[^>]*\blang=["\']?([a-zA-Z-]+)', page, re.I)
        lang = m.group(1) if m else "fi"
    lang = "fi" if lang.lower().startswith("fi") else "en"
    other = "en" if lang == "fi" else "fi"
    y = r.get("recipeYield")
    y = y[0] if isinstance(y, list) and y else y
    portions = None
    m = re.search(r"\d+(?:[.,]\d+)?", str(y or ""))
    if m:
        portions = min(100.0, max(0.5, float(m.group(0).replace(",", "."))))
    items, unmatched = [], 0
    for line in r.get("recipeIngredient") or r.get("ingredients") or []:
        line = _text(line)
        if not line:
            continue
        amount, unit, rest = split_line(line)
        g = match_ingredient(rest, ingredients)
        if not g:
            unmatched += 1
        note = "" if g and fold(rest) in (fold(g["name_fi"]), fold(g["name_en"])) else rest
        items.append({"ingredient_id": g["id"] if g else None, "amount": amount, "unit": unit if unit in vocab.UNIT else "",
                      f"note_{lang}": note[:120], f"note_{other}": "", "search": rest[:120]})
    prep, cook = minutes(r.get("prepTime")), minutes(r.get("cookTime"))
    if prep is None and cook is None:
        cook = minutes(r.get("totalTime"))
    return {
        f"name_{lang}": _text(r.get("name"))[:120], f"name_{other}": "",
        f"desc_{lang}": _text(r.get("description"))[:4000], f"desc_{other}": "",
        "portions": portions or 4, "prep_min": prep, "cook_min": cook, "source_url": url[:500],
        "items": items, "steps": [{f"text_{lang}": s[:4000], f"text_{other}": ""} for s in _steps(r.get("recipeInstructions"))],
        "lang": lang, "unmatched": unmatched,
    }


def import_recipe(url: str, ingredients: list[dict]) -> dict:
    page, final = fetch(url)
    return draft(page, final, ingredients)
