"""One-time: the options our recipes wrote in a note ("Voi 275 g, tai margariinia") become "or" lines, so the
grocery list can ask which one to buy. Talks to the running app, so run it on the Pi after updating the app:

    python3 tools/convert_or_lines.py            # shows what it would change, changes nothing
    python3 tools/convert_or_lines.py --apply    # does it

A line is changed only when the recipe, the ingredient and the note are as listed below, and it has no "or" line
yet, so running it twice is safe. Missing alternatives are added to the ingredient list. Options that aren't
something to buy instead (water, "frozen or fresh", "6–10 apples or berries") are left as notes.
"""
from __future__ import annotations

import argparse
import json
import sys
import unicodedata
import urllib.error
import urllib.request

# The ingredients to add when the dictionary hasn't got them: name_fi → (name_en, section, buy_unit)
NEW = {
    "Mascarpone": ("Mascarpone", "cheese", "prk"),
    "Viili": ("Viili", "dairy", "prk"),
    "Mantelirouhe": ("Chopped almonds", "baking", "pss"),
    "Juokseva margariini": ("Liquid margarine", "eggs_fats", "plo"),
    "Kookosrasva": ("Coconut fat", "eggs_fats", "prk"),
    "Tortellini": ("Tortellini", "ready", "pkt"),
    "Kukkakaaliriisi": ("Cauliflower rice", "frozen", "pss"),
}
SAME = object()          # the alternative's amount and unit: as on the line it replaces

# (recipe name, or its start ending in "*"; the line's ingredient; its note now (FI);
#  the alternative; its amount; its unit; the line's note after (FI, EN); the alternative's note (FI, EN))
CHANGES = [
    ("Munkit ja munkkirinkilät", "Rypsiöljy", "tai kookosrasvaa", "Kookosrasva", None, "", ("", ""), ("", "")),
    ("Tiikerikakku", "Voi", "tai margariinia", "Margariini", SAME, SAME, ("", ""), ("", "")),
    ("Toscakakku", "Voi", "tai margariinia", "Margariini", SAME, SAME, ("", ""), ("", "")),
    ("Toscakakku", "Ruokokidesokeri", "tai tavallista sokeria", "Sokeri", SAME, SAME, ("", ""), ("", "")),
    ("Suklaamuffinssit", "Ruokokidesokeri", "tai tavallista sokeria", "Sokeri", SAME, SAME, ("", ""), ("", "")),
    ("Suklaamuffinssit", "Vaniljauute", "tai 2 tl vaniljasokeria", "Vaniljasokeri", 2, "tl", ("", ""), ("", "")),
    ("Mangojuustokakku", "Tuorejuusto", "tai mascarponea", "Mascarpone", SAME, SAME, ("", ""), ("", "")),
    ("Tosca-omenapaistos", "Margariini", "tai voita", "Voi", SAME, SAME, ("", ""), ("", "")),
    ("Tosca-omenapaistos", "Mantelilastut", "50–100 g, tai rouhittuja manteleita", "Mantelirouhe", SAME, SAME,
     ("50–100 g", "50–100 g"), ("50–100 g", "50–100 g")),
    ("Omena-rahkapiirakka", "Piimä", "tai viiliä", "Viili", SAME, SAME, ("", ""), ("", "")),
    ("Munakoiso-pastavuoka", "Tuorepasta", "nauhapastaa tai tortellineja", "Tortellini", SAME, SAME,
     ("nauhapastaa", "tagliatelle"), ("", "")),
    ("Jauhelihauuniperunat", "Rypsiöljy", "tai juoksevaa margariinia", "Juokseva margariini", SAME, SAME, ("", ""), ("", "")),
    ("Pinaattilettupelti", "Rypsiöljy", "tai juoksevaa margariinia", "Juokseva margariini", SAME, SAME, ("", ""), ("", "")),
    ("Halloumi-bowl", "Kuivattu minttu", "tai 1 rkl tuoretta", "Minttu", 1, "rkl", ("", ""), ("", "")),
    ("Lyonin kanapata", "Peruna", "tai riisiä", "Riisi", SAME, SAME, ("", ""), ("", "")),
    ("Butter chicken", "Riisi", "jasmiiniriisiä tai kukkakaaliriisiä", "Kukkakaaliriisi", SAME, SAME,
     ("jasmiiniriisiä", "jasmine rice"), ("", "")),
    ("Butter chicken", "Korianteri", "tai persiljaa", "Persilja", SAME, SAME, ("", ""), ("", "")),
    ("Kurpitsakeitto ja omena-brie-paahtoleipä", "Kasvisfondi", "liemenä, tai kanalientä; lisää jos haluat ohuempaa",
     "Kanafondi", SAME, SAME, ("liemenä; lisää jos haluat ohuempaa", "as stock; more for a thinner soup"),
     ("liemenä", "as stock")),
    ("Kurpitsakeitto ja omena-brie-paahtoleipä", "Korianteri", "tai persiljaa", "Persilja", SAME, SAME, ("", ""), ("", "")),
    ("Kanamarinadi:*", "Kanan rintafilee", "tai koipireisiä", "Broilerin koipireisi", SAME, SAME, ("", ""), ("", "")),
]


def fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", (s or "").casefold())
    return " ".join("".join(ch for ch in s if not unicodedata.combining(ch)).split())


class Api:
    def __init__(self, base: str):
        self.base = base.rstrip("/")

    def get(self, path: str):
        with urllib.request.urlopen(self.base + path, timeout=30) as r:
            return json.load(r)

    def post(self, path: str, body: dict):
        req = urllib.request.Request(self.base + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            raise SystemExit(f"{path}: {e.read().decode(errors='replace')}") from None


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--apply", action="store_true", help="save the changes (without it, only show them)")
    ap.add_argument("--url", default="http://127.0.0.1:8081", help="the app's address")
    args = ap.parse_args()
    api = Api(args.url)

    recipes = api.get("/api/recipes")["recipes"]
    ings = {fold(g["name_fi"]): g for g in api.get("/api/ingredients")["ingredients"]}
    first = api.get(f"/api/recipe?id={recipes[0]['id']}") if recipes else {"items": []}
    if first["items"] and "alt" not in first["items"][0]:
        raise SystemExit("Update the app first (git pull, then sudo systemctl restart ruokalista): "
                         "this version doesn't know \"or\" lines yet.")

    def ingredient(name: str) -> int | None:
        g = ings.get(fold(name))
        if g:
            return g["id"]
        if name not in NEW:
            return None
        en, section, unit = NEW[name]
        print(f"  + new ingredient: {name} / {en}")
        if not args.apply:
            return -1
        g = api.post("/api/ingredients/save", {"name_fi": name, "name_en": en, "section": section, "buy_unit": unit})
        ings[fold(name)] = g
        return g["id"]

    done, skipped = 0, []
    for rname, base, note, alt, amount, unit, base_note, alt_note in CHANGES:
        if rname.endswith("*"):
            hits = [r for r in recipes if r["name_fi"].startswith(rname[:-1])]
        else:
            hits = [r for r in recipes if r["name_fi"] == rname]
        if not hits:
            skipped.append(f"{rname}: no such recipe")
            continue
        for r in hits:
            rec = api.get(f"/api/recipe?id={r['id']}")
            items = rec["items"]
            at = next((i for i, it in enumerate(items) if not it["heading"] and it["name_fi"] == base
                       and fold(it["note_fi"]) == fold(note)), None)
            if at is None:
                if any(not it["heading"] and it["name_fi"] == base and at_alt(items, i) for i, it in enumerate(items)):
                    continue                        # converted already
                skipped.append(f"{r['name_fi']}: no line \"{base}, {note}\"")
                continue
            if at_alt(items, at):
                continue
            line = items[at]
            print(f"{r['name_fi']}: {base} ({note}) → or {alt}")
            alt_id = ingredient(alt)
            if alt_id is None:
                skipped.append(f"{r['name_fi']}: no ingredient \"{alt}\"")
                continue
            line["note_fi"], line["note_en"] = base_note
            items.insert(at + 1, {"heading": False, "ingredient_id": alt_id, "alt": True,
                                  "amount": line["amount"] if amount is SAME else amount,
                                  "unit": line["unit"] if unit is SAME else unit,
                                  "note_fi": alt_note[0], "note_en": alt_note[1]})
            if args.apply:
                api.post("/api/recipes/save", rec)
            done += 1
    print(f"\n{done} line(s) {'changed' if args.apply else 'to change'}.")
    for s in skipped:
        print("  skipped:", s)
    if not args.apply and done:
        print("Nothing saved yet: run again with --apply.")


def at_alt(items: list[dict], i: int) -> bool:
    """The line already has an "or" line under it."""
    return i + 1 < len(items) and bool(items[i + 1].get("alt"))


if __name__ == "__main__":
    sys.exit(main())
