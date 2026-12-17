"""A recipe written by Claude (or another assistant) and pasted into the app.

instructions() is the text given to the assistant: the format, and our ingredient list, so it uses the
names we have. draft() reads the answer into a draft for the recipe editor, not saved. An ingredient is
only matched by its exact name: "coconut milk" must not quietly become milk. Ones we don't have are left
to be chosen or added in the editor, with both names and the store section ready.
"""
from __future__ import annotations

import json
import math
import re

from . import vocab
from .store import MAX_ITEMS, MAX_NAME, MAX_STEPS, MAX_TEXT, fold
from .webimport import UNIT_WORDS, split_line

MAX_PASTE = 100_000
EXAMPLE = {
    "name_fi": "Lohikeitto", "name_en": "Salmon soup", "desc_fi": "", "desc_en": "",
    "category": "food", "dish": "complete", "main_ingredient": "fish", "day_type": "either", "season": "any",
    "portions": 4, "prep_min": 15, "cook_min": 25, "keeps_days": 2, "reheats": True, "source_url": "",
    "ingredients": [
        {"fi": "Lohifilee", "en": "Salmon fillet", "amount": 400, "unit": "g", "note_fi": "kuutioina", "note_en": "diced"},
        {"heading_fi": "Tarjoiluun", "heading_en": "To serve"},
        {"fi": "Saaristolaisleipä", "en": "Archipelago bread", "amount": None, "unit": "", "section": "bread"},
    ],
    "steps": [{"fi": "Kuori ja kuutioi perunat.", "en": "Peel and dice the potatoes."}],
}


def _food(ingredients: list[dict]) -> list[dict]:
    return [g for g in ingredients if g["section"] not in vocab.NON_FOOD]


def instructions(ingredients: list[dict]) -> str:
    choices = lambda table: ", ".join(f"{k} ({en})" for k, _, en in table if k)   # noqa: E731
    units = ", ".join(f"{u[0]} ({u[2]})" if u[0] != u[2] else u[0] for u in vocab.UNITS if u[0])
    sections = ", ".join(f"{k} ({en})" for k, _, en in vocab.SECTIONS if k not in vocab.NON_FOOD)
    names = "\n".join(f"{g['name_fi']} | {g['name_en']}" for g in _food(ingredients))
    return f"""You turn recipes into a format I can paste into my recipe app, Ruokalista. I send a recipe as a \
screenshot, a photo, a link, text or just an idea. Reply with ONE code block holding one JSON object in exactly \
this shape, and nothing else unless something important was unreadable. One recipe per reply.

```json
{json.dumps(EXAMPLE, ensure_ascii=False, indent=1)}
```

Rules:
- Write everything in both Finnish (fi) and English (en); translate what's missing.
- Keep the recipe's amounts and portions as they are. Never invent an amount: use null when none is given.
- amount is a plain number (1.5, not "1 1/2"); for a range use the smaller number. unit is one of: {units}; or "" \
for none. Convert cups, ounces, pounds and Fahrenheit to metric.
- Each ingredient: use the exact names from my list below when the list has the same thing. If it doesn't, don't \
pick a near match: give your own short basic name in both languages and add "section", one of: {sections}.
- How it's cut or prepared goes in note_fi / note_en, not in the name. A part of the recipe (sauce, topping) starts \
with a heading line, as in the example.
- An ingredient that can be used instead of the one before it ("butter or margarine") is its own line right after \
it, with "or": true, and its own amount if the recipe gives one.
- One thing to do per step, in short sentences, with no step numbers.
- category: {choices(vocab.CATEGORIES)}
- dish: {choices(vocab.DISHES)}
- main_ingredient: {choices(vocab.MAIN_INGREDIENTS)}; or ""
- day_type: {choices(vocab.DAY_TYPES)}
- season: {choices(vocab.SEASONS)}
- prep_min and cook_min: minutes, or null. keeps_days: days the leftovers keep in the fridge. reheats: true or false.
- source_url: the recipe's web address if I gave one, otherwise "".

My ingredient list (Finnish | English):
{names}
"""


# ---------------- reading the answer ----------------
def _find(text: str) -> dict:
    """The recipe's JSON, wherever it is in the pasted text."""
    dec = json.JSONDecoder(strict=False)
    for s in (text, text.translate({0x201C: '"', 0x201D: '"', 0xA0: " "})):      # as is first, then curly quotes fixed
        found, at, tries = [], s.find("{"), 0
        while at >= 0 and tries < 100:
            tries += 1
            try:
                x, end = dec.raw_decode(s, at)
            except (json.JSONDecodeError, RecursionError):
                end = at + 1
            else:
                if isinstance(x, dict) and isinstance(x.get("ingredients"), list) and (x.get("name_fi") or x.get("name_en")):
                    found.append(x)
            at = s.find("{", end)
        if len(found) > 1:
            raise ValueError("Liitä yksi resepti kerrallaan / Paste one recipe at a time")
        if found:
            return found[0]
    raise ValueError("Tekstistä ei löytynyt reseptiä. Kopioi Clauden vastauksen koko koodilaatikko. / "
                     "No recipe found in the text. Copy the whole code box from Claude's answer.")


def _str(d: dict, key: str, limit: int = MAX_NAME) -> str:
    v = d.get(key)
    return v.strip()[:limit].strip() if isinstance(v, str) else ""


def _num(v, lo: float, hi: float, default=None, whole=False):
    """A number within limits; anything else gives the default, to be filled in by hand."""
    if isinstance(v, str):
        v = split_line(v)[0]                     # "1 1/2", "1,5", "2-3"
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not lo <= v <= hi:
        return default
    return round(v) if whole else v


def draft(text, ingredients: list[dict]) -> dict:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Liitä resepti ensin / Paste the recipe first")
    if len(text) > MAX_PASTE:
        raise ValueError("Teksti on liian pitkä / The text is too long")
    r = _find(text)
    by_fi, by_en = ({fold(g[k]): g for g in _food(ingredients) if g[k]} for k in ("name_fi", "name_en"))
    sections = vocab.keys(vocab.SECTIONS) - vocab.NON_FOOD
    items, unmatched = [], 0
    for x in r["ingredients"]:
        if not isinstance(x, dict):
            continue
        hfi, hen = _str(x, "heading_fi"), _str(x, "heading_en")
        if hfi or hen:
            items.append({"heading": True, "note_fi": hfi, "note_en": hen})
            continue
        fi, en = _str(x, "fi"), _str(x, "en")
        if not fi and not en:
            continue
        g = by_fi.get(fold(fi)) or by_en.get(fold(en))
        unit = _str(x, "unit")
        unit = unit if unit in vocab.UNIT else UNIT_WORDS.get(unit.lower(), "")
        it = {"ingredient_id": g["id"] if g else None, "amount": _num(x.get("amount"), 0, 100000), "unit": unit,
              "note_fi": _str(x, "note_fi"), "note_en": _str(x, "note_en"), "search": fi or en,
              "alt": x.get("or") is True and bool(items) and not items[-1].get("heading")}
        if not g:
            unmatched += 1
            section = _str(x, "section")
            it["new"] = {"name_fi": fi, "name_en": en, "section": section if section in sections else "other"}
        items.append(it)
    steps = []
    for x in r.get("steps") if isinstance(r.get("steps"), list) else []:
        if isinstance(x, dict) and (_str(x, "fi") or _str(x, "en")):
            steps.append({"text_fi": _str(x, "fi", MAX_TEXT), "text_en": _str(x, "en", MAX_TEXT)})
    if len(items) > MAX_ITEMS or len(steps) > MAX_STEPS:
        raise ValueError(f"Enintään {MAX_ITEMS} ainesosariviä ja {MAX_STEPS} vaihetta / "
                         f"At most {MAX_ITEMS} ingredient lines and {MAX_STEPS} steps")
    pick = lambda k, table, default: _str(r, k) if _str(r, k) in vocab.keys(table) else default   # noqa: E731
    url = _str(r, "source_url", 500)
    return {
        "name_fi": _str(r, "name_fi"), "name_en": _str(r, "name_en"),
        "desc_fi": _str(r, "desc_fi", MAX_TEXT), "desc_en": _str(r, "desc_en", MAX_TEXT),
        "category": pick("category", vocab.CATEGORIES, "food"), "dish": pick("dish", vocab.DISHES, "complete"),
        "main_ingredient": pick("main_ingredient", vocab.MAIN_INGREDIENTS, ""),
        "day_type": pick("day_type", vocab.DAY_TYPES, "either"), "season": pick("season", vocab.SEASONS, "any"),
        "portions": _num(r.get("portions"), 0.5, 100, 4), "keeps_days": _num(r.get("keeps_days"), 0, 30, 2, whole=True),
        "prep_min": _num(r.get("prep_min"), 0, 10000, whole=True), "cook_min": _num(r.get("cook_min"), 0, 10000, whole=True),
        "reheats": r.get("reheats") is not False, "source_url": url if re.match(r"https?://", url) else "",
        "items": items, "steps": steps, "unmatched": unmatched,
    }
