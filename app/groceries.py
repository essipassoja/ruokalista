"""The shopping list of a plan: what its recipes need, added up and converted to the unit we buy in,
plus regular items and our own items, in two lists (the main shop and the extra run), with ticks
that both of us can set at the same time.

It covers more than food: each line belongs to a kind of shop (the grocery store, the butcher, the
pharmacy, the clothes shop…), from the shops its dictionary item can be bought in, and can say who
it's for (shampoo for mum and dad, diapers for both kids).

The lines from recipes aren't stored: they are worked out from the plan every time, so swapping a
dish after confirming changes the list by itself. A tick belongs to a line (an ingredient on one of
the two lists), so it stays while that line is still needed.
"""
from __future__ import annotations

import json
import math
import re
from datetime import date, timedelta

from . import vocab
from .db import DB
from .planner import Planner, saturday_on_or_before
from .settings import Settings
from .store import Store, _id, _number, _text, fold, or_groups

LISTS = ("main", "extra")
MAX_NOTE = 120         # details on an item: "AA, 1.5 V"
EVERY = {"week": 7, "2weeks": 14, "month": 28, "2months": 56, "3months": 91, "ask": None}   # how often: days
MAX_OWN = 300
MAX_WEEKS = 8          # added weeks at a time
WEEK = re.compile(r"\d{4}-\d\d-\d\d")          # instead of a plan's id: an added week, by its first day
PILTTI = ("Piltti", "Piltti baby food", "baby", "prk")


# ---------------- adding amounts up ----------------
def nice(x: float) -> float:
    """Rounded for a shopping list: 0.25 kg, 1.5 l, 467 g."""
    if x < 10:
        return round(x, 2)
    if x < 100:
        return round(x, 1)
    return float(round(x))


def add_up(parts: list[tuple[float | None, str]], buy_unit: str = "", pack: float | None = None) -> list[dict]:
    """[(amount, unit)] → [{"amount", "unit"}]. Mass units are added together (g, kg), and so are
    volume units (tl, rkl, dl, l…); each count unit (kpl, pkt…) is added up on its own and rounded
    up to whole pieces. A total
    is shown in the unit we buy it in when that is of the same kind, else in the unit the recipes
    used, or a sensible one (g/kg, ml/dl/l). Lines without an amount ("salt") count only when no
    line has one. The unit we buy it in comes first. With a package size (in the unit we buy it
    in), that amount also says how many packages: 438 g of chicken in 400 g packs is 2 packs; just
    over a package (by less than 5 %) is still one."""
    sums: dict[str, float] = {}           # mass | volume | a count unit → total (g, ml, or pieces)
    seen: dict[str, set] = {}
    for amount, unit in parts:
        if amount is None:
            continue
        u = vocab.UNIT.get(unit) or vocab.UNIT[""]
        kind, size = u[3], u[4]
        if kind == "count":
            kind, size, unit = (unit or "kpl"), 1, (unit or "kpl")   # "2 eggs" is 2 kpl
        sums[kind] = sums.get(kind, 0.0) + amount * size
        seen.setdefault(kind, set()).add(unit)
    bu = vocab.UNIT.get(buy_unit)
    out = []
    for kind, total in sums.items():
        if kind in ("mass", "volume"):
            if bu and bu[3] == kind:
                unit = buy_unit
            elif len(seen[kind]) == 1:
                unit = next(iter(seen[kind]))
            elif kind == "mass":
                unit = "kg" if total >= 1000 else "g"
            else:
                unit = "l" if total >= 1000 else "dl" if total >= 100 else "ml"
            out.append({"amount": nice(total / vocab.UNIT[unit][4]), "unit": unit})
        else:
            out.append({"amount": float(math.ceil(total - 1e-9)) or 1.0, "unit": kind})   # 5.25 onions: buy 6
    if pack:
        for a in out:
            if a["unit"] == buy_unit:
                a["packs"], a["pack"] = max(1, math.ceil(a["amount"] / pack - 0.05)), pack
    first = lambda a: 0 if a["unit"] == buy_unit else 1   # noqa: E731
    return sorted(out, key=first)


def join_notes(old: str, new: str) -> str:
    """Added again with other details (AA batteries, then AAA): both are kept."""
    parts = [x.strip() for x in (old or "").split(",") if x.strip()]
    if new and fold(new) not in {fold(x) for x in parts} and fold(new) != fold(old or ""):
        parts.append(new)
    return ", ".join(parts)[:MAX_NOTE * 2]


def is_due(every: str, last: str | None, start: str) -> bool:
    """A regular item is due when it hasn't been on a confirmed list for its interval. "Ask every
    time" is never ticked beforehand. Skipping it one week brings it back the next."""
    days = EVERY.get(every)
    if days is None:
        return False
    if last is None:
        return True
    return (date.fromisoformat(start) - date.fromisoformat(last)).days >= days


class Groceries:
    def __init__(self, db: DB, store: Store, settings: Settings, planner: Planner):
        self.db, self.store, self.settings, self.planner = db, store, settings, planner

    # ================================================================ which plan
    def _plan_row(self, plan_id) -> dict:
        rows = self.db.query("SELECT id, start, shop_day, status FROM plans WHERE id=?", (_id(plan_id, "plan"),))
        if not rows:
            raise ValueError("Suunnitelmaa ei löydy / Plan not found")
        return rows[0]

    @staticmethod
    def _end(p: dict) -> str:
        return (date.fromisoformat(p["start"]) + timedelta(days=7 if p["shop_day"] == "sat" else 6)).isoformat()

    @staticmethod
    def _shop_date(p: dict) -> str:
        return (date.fromisoformat(p["start"]) - timedelta(days=0 if p["shop_day"] == "sat" else 1)).isoformat()

    def default_plan(self) -> int | None:
        """The confirmed plan we're shopping for now: the latest one whose shopping day has come, so on a
        Saturday shared by two periods it's the new one. Once that one is over, or everything on its
        list is ticked, it's the next one (if there is one)."""
        today = self.settings.today()
        rows = self.db.query("SELECT id, start, shop_day FROM plans WHERE status='confirmed' ORDER BY start")
        if not rows:
            return None
        begun = [p for p in rows if self._shop_date(p) <= today.isoformat()]
        coming = rows[len(begun):]
        if not begun:
            return coming[0]["id"]
        now = begun[-1]
        if coming and (self._end(now) < today.isoformat() or self._all_bought(now["id"])):
            return coming[0]["id"]
        return now["id"]

    def _all_bought(self, plan_id: int) -> bool:
        lines = [ln for ln in self.lines(plan_id)[1] if not ln["pantry"]]      # pantry: only "check at home"
        return bool(lines) and all(ln["ticked"] for ln in lines)

    # ================================================================ the lines
    def _ingredients(self) -> dict[int, dict]:
        rows = self.db.query("SELECT id, name_fi, name_en, section, buy_unit, perishable, pantry, pack_size, per_person "
                             "FROM ingredients")
        shops, main = self.store._shops_of(), self.store.main_shop()
        for r in rows:
            r["shops"] = shops.get(r["id"]) or [main]
        return {r["id"]: r for r in rows}

    def _members(self) -> dict[int, str]:
        return {m["id"]: m["name"] for m in self.settings.members()}

    @staticmethod
    def for_list(v: str) -> list[int]:
        return [int(x) for x in (v or "").split(",") if x.strip().isdigit()]

    def _piltti(self, ings: dict[int, dict]) -> dict:
        """The Piltti jar in the dictionary; added there if someone deleted it."""
        for g in ings.values():
            if fold(g["name_fi"]) == "piltti":
                return g
        with self.db.tx() as c:
            c.execute("INSERT INTO ingredients(name_fi, name_en, section, buy_unit) VALUES(?,?,?,?)", PILTTI)
        ings.update(self._ingredients())
        return next(g for g in ings.values() if fold(g["name_fi"]) == "piltti")

    @staticmethod
    def text_key(fi: str, en: str) -> str:
        return "t" + fold(fi or en)

    def lines(self, plan_id) -> tuple[dict, list[dict]]:
        """(the plan view, the grocery lines)."""
        pv = self.planner.view(plan_id)
        p = pv["plan"]
        ings = self._ingredients()
        main = self.store.main_shop()
        all_shops = [s["id"] for s in self.settings.shops()]
        acc: dict[str, dict] = {}

        def line(key: str, lst: str, g: dict | None, fi="", en="") -> dict:
            if key not in acc:
                acc[key] = {"key": key, "list": lst, "ingredient_id": g["id"] if g else None,
                            "fi": g["name_fi"] if g else fi, "en": g["name_en"] if g else en,
                            "section": g["section"] if g else "other", "buy_unit": g["buy_unit"] if g else "",
                            "pack": g["pack_size"] if g else None,
                            "perishable": bool(g and g["perishable"]), "pantry": bool(g and g["pantry"]),
                            # our own text can be bought anywhere; the extra run is a grocery store trip
                            "shops": [main] if lst == "extra" else (g["shops"] if g else all_shops),
                            "shop": None, "for_ids": [], "notes": [],
                            "parts": [], "recipes": [], "items": [], "regular": False}
            return acc[key]

        recipes: dict[int, dict] = {}
        chosen = self._chosen(p["id"])
        for s in p["sessions"]:
            if s["carried"]:
                continue                                  # moved from last week: bought already
            r = recipes.get(s["recipe_id"]) or recipes.setdefault(s["recipe_id"], self.store.recipe(s["recipe_id"]))
            name = {"fi": r["name_fi"], "en": r["name_en"]}
            for group in or_groups(r["items"]):
                it = self._pick(group, chosen.get(r["id"], set()))      # butter or margarine: only the one we buy
                g = ings.get(it["ingredient_id"])
                if not g:
                    continue
                if r["category"] == "preserve" and g["section"] == "produce":
                    continue                                  # the harvest comes from our garden
                lst = "extra" if s["window"] == "extra" and g["perishable"] else "main"
                ln = line(f"i{g['id']}:{lst}", lst, g)
                ln["parts"].append((it["amount"] * s["scale"] if it["amount"] is not None else None, it["unit"]))
                if name not in ln["recipes"]:
                    ln["recipes"].append(name)
        if p["piltti"]:
            g = self._piltti(ings)
            ln = line(f"i{g['id']}:main", "main", g)
            unit = g["buy_unit"] if (vocab.UNIT.get(g["buy_unit"]) or vocab.UNIT[""])[3] == "count" else "kpl"
            ln["parts"].append((float(p["piltti"]), unit))
            ln["recipes"].append({"fi": "Ei lapsille -ateriat", "en": "Not-for-kids meals"})
        for row in self.db.query("SELECT * FROM grocery_items WHERE plan_id=? ORDER BY id", (p["id"],)):
            g = ings.get(row["ingredient_id"])
            key = (f"i{g['id']}" if g else self.text_key(row["text_fi"], row["text_en"])) + ":" + row["list"]
            ln = line(key, row["list"], g, row["text_fi"], row["text_en"])
            ln["parts"].append((row["amount"], row["unit"]))
            who = self.for_list(row["for_ids"])
            ln["items"].append({"id": row["id"], "source": row["source"], "amount": row["amount"], "unit": row["unit"],
                                "for_ids": who, "note": row["note"]})
            if row["note"] and row["note"] not in ln["notes"]:
                ln["notes"].append(row["note"])
            ln["for_ids"] += [m for m in who if m not in ln["for_ids"]]
            ln["regular"] = ln["regular"] or row["source"] == "regular"
            if ln["shop"] is None and row["shop_id"] in ln["shops"]:
                ln["shop"] = row["shop_id"]          # added for a shop
        ticks = {r["key"]: r["amounts"] for r in self.db.query("SELECT key, amounts FROM grocery_ticks WHERE plan_id=?", (p["id"],))}
        moved = {r["key"]: r["shop_id"] for r in self.db.query("SELECT key, shop_id FROM grocery_shop_choice WHERE plan_id=?",
                                                               (p["id"],))}
        members = self._members()
        out = []
        for ln in acc.values():
            if moved.get(ln["key"]) in ln["shops"]:
                ln["shop"] = moved[ln["key"]]
            ln["shop"] = ln["shop"] or ln["shops"][0]
            ln["for_ids"] = [m for m in members if m in ln["for_ids"]]       # in the family's order
            ln["for"] = [members[m] for m in ln["for_ids"]]
            ln["amounts"] = add_up(ln.pop("parts"), ln["buy_unit"], ln.pop("pack"))
            snap = json.dumps(ln["amounts"])
            tick = ticks.get(ln["key"])
            ln["ticked"] = tick == snap
            # ticked before, but more is needed now (a bigger dish): shown again with what was bought
            ln["was"] = json.loads(tick) if tick is not None and tick != snap else None
            ln["pantry"] = ln["pantry"] and not ln["items"]     # added by hand: it's needed
            out.append(ln)
        return pv, out

    # ================================================================ butter or margarine
    def _chosen(self, plan_id: int) -> dict[int, set[int]]:
        """{recipe id: the ingredients chosen on this week's list from its "or" groups}."""
        out: dict[int, set[int]] = {}
        for r in self.db.query("SELECT recipe_id, ingredient_id FROM grocery_choices WHERE plan_id=?", (plan_id,)):
            out.setdefault(r["recipe_id"], set()).add(r["ingredient_id"])
        return out

    @staticmethod
    def _pick(group: list[dict], chosen: set[int]) -> dict:
        """The line of an "or" group that goes on the list: the chosen one, else the recipe's first."""
        return next((it for it in group if it["ingredient_id"] in chosen), group[0])

    def choices(self, plan_id: int, pv: dict | None = None) -> list[dict]:
        """The week's recipes that have a choice to make ("butter or margarine"), with what's chosen in each."""
        p = (pv or self.planner.view(plan_id))["plan"]
        chosen = self._chosen(p["id"])
        out, seen = [], set()
        for s in p["sessions"]:
            if s["carried"] or s["recipe_id"] in seen:
                continue
            seen.add(s["recipe_id"])
            r = self.store.recipe(s["recipe_id"])
            groups = [{"chosen": self._pick(gr, chosen.get(r["id"], set()))["ingredient_id"],
                       "options": [{k: it[k] for k in ("ingredient_id", "name_fi", "name_en", "amount", "unit", "note_fi", "note_en")}
                                   for it in gr]}
                      for gr in or_groups(r["items"]) if len(gr) > 1]
            if groups:
                out.append({"recipe_id": r["id"], "fi": r["name_fi"], "en": r["name_en"], "groups": groups})
        return out

    def choose(self, d: dict) -> dict:
        """One option of an "or" group chosen for this week's list; the others of the group are dropped."""
        p = self._plan_row(d.get("plan"))
        rec_id, ing_id = _id(d.get("recipe"), "recipe"), _id(d.get("ingredient"), "ingredient")
        if not self.db.query("SELECT 1 FROM sessions WHERE plan_id=? AND recipe_id=?", (p["id"], rec_id)):
            raise ValueError("Reseptiä ei ole tämän viikon ruokalistalla / The recipe isn't on this week's menu")
        group = next((gr for gr in or_groups(self.store.recipe(rec_id)["items"])
                      if len(gr) > 1 and any(it["ingredient_id"] == ing_id for it in gr)), None)
        if group is None:
            raise ValueError("Tätä vaihtoehtoa ei ole reseptissä / The recipe has no such option")
        with self.db.tx() as c:
            c.executemany("DELETE FROM grocery_choices WHERE plan_id=? AND recipe_id=? AND ingredient_id=?",
                          [(p["id"], rec_id, it["ingredient_id"]) for it in group])
            c.execute("INSERT INTO grocery_choices(plan_id, recipe_id, ingredient_id) VALUES(?,?,?)", (p["id"], rec_id, ing_id))
        return self.view(p["id"])

    def _own_texts(self) -> list[dict]:
        """Our own texts used before, for the search."""
        return [{"fi": r["text_fi"], "en": r["text_en"]} for r in self.db.query(
            "SELECT text_fi, text_en, max(id) AS last FROM grocery_items WHERE ingredient_id IS NULL "
            "GROUP BY lower(text_fi), lower(text_en) ORDER BY last DESC LIMIT 100")]

    def view(self, plan_id=None, built: tuple[dict, list[dict]] | None = None) -> dict:
        """built: what lines() just gave, changed to match the change just saved (saves making it again)."""
        if plan_id in (None, ""):
            plan_id = self.default_plan()
        confirmed = self.db.query("SELECT id, start, shop_day, status FROM plans WHERE status='confirmed' ORDER BY start")
        base = {"today": self.settings.today().isoformat(), "section_order": self.settings.values()["section_order"],
                "shops": self.settings.shops(), "members": [{"id": k, "name": v} for k, v in self._members().items()],
                "own_texts": self._own_texts(),
                "plans": [{"id": x["id"], "start": x["start"], "end": self._end(x)} for x in confirmed],
                **self.weeks()}
        if plan_id is None:
            draft = self.db.query("SELECT start FROM plans WHERE status='draft' ORDER BY start DESC LIMIT 1")
            return {**base, "plan": None, "draft": draft[0]["start"] if draft else None}
        pv, lines = built or self.lines(plan_id)
        fr = pv["frame"]
        return {**base,
                "plan": {"id": pv["plan"]["id"], "status": pv["plan"]["status"], "start": fr["start"], "end": fr["end"],
                         "shop_date": fr["shop_date"]},
                "extra_run": fr["extra_run"]["date"] if fr["extra_run"] else None,
                "lines": lines, "choices": self.choices(pv["plan"]["id"], pv)}

    # ================================================================ changing the list
    def _item(self, d: dict) -> dict:
        """An item added by hand: from the dictionary, or our own text."""
        ing_id = _id(d["ingredient_id"], "ingredient_id") if d.get("ingredient_id") else None
        fi, en = _text(d, "text_fi"), _text(d, "text_en")
        if ing_id:
            rows = self.db.query("SELECT name_fi, name_en FROM ingredients WHERE id=?", (ing_id,))
            if not rows:
                raise ValueError("Ainesosaa ei löydy / Ingredient not found")
            fi, en = rows[0]["name_fi"], rows[0]["name_en"]
        elif not fi and not en:
            raise ValueError("Anna tuotteen nimi / Give the item a name")
        unit = d.get("unit") or ""
        if unit not in vocab.UNIT:
            raise ValueError(f"unit: tuntematon / unknown {unit!r}")
        who = d.get("for") or []
        if not isinstance(who, list):
            raise ValueError("for: lista / a list")
        members = self._members()
        who = [m for m in members if m in {_id(x, "for") for x in who}]
        if len(who) != len(set(d.get("for") or [])):
            raise ValueError("Perheenjäsentä ei löydy / Family member not found")
        shop = _id(d["shop"], "shop") if d.get("shop") else None
        if shop is not None and not self.db.query("SELECT 1 FROM shops WHERE id=?", (shop,)):
            raise ValueError("Kauppaa ei löydy / Shop not found")
        return {"ingredient_id": ing_id, "text_fi": fi, "text_en": en,
                "amount": _number(d, "amount", 0, 100000, optional=True), "unit": unit,
                "for_ids": ",".join(map(str, who)), "shop_id": shop, "note": _text(d, "note", MAX_NOTE)}

    def add(self, d: dict) -> dict:
        if not isinstance(d, dict):
            raise ValueError("Virheellinen / Invalid")
        p = self._plan_row(d.get("plan"))
        it = self._insert(p, d)
        return {**self.view(p["id"]), "suggest_regular": self._three_in_a_row(p, it)}

    def _insert(self, p: dict, d: dict) -> dict:
        it = self._item(d)
        lst = d.get("list") or "main"
        if lst not in LISTS:
            raise ValueError("list: main | extra")
        if self.db.query("SELECT count(*) AS n FROM grocery_items WHERE plan_id=?", (p["id"],))[0]["n"] >= MAX_OWN:
            raise ValueError(f"Enintään {MAX_OWN} omaa tuotetta / At most {MAX_OWN} own items")
        with self.db.tx() as c:
            c.execute("INSERT INTO grocery_items(plan_id, ingredient_id, text_fi, text_en, amount, unit, list, source, "
                      "for_ids, shop_id, note) VALUES(?,?,?,?,?,?,?,'own',?,?,?)",
                      (p["id"], it["ingredient_id"], it["text_fi"], it["text_en"], it["amount"], it["unit"], lst,
                       it["for_ids"], it["shop_id"], it["note"]))
        return it

    def add_more(self, d: dict) -> dict:
        """"What else?" after a week is confirmed: the regular items ticked there, and other things
        (household items, items we usually buy about now, anything searched for), in one go."""
        if not isinstance(d, dict):
            raise ValueError("Virheellinen / Invalid")
        p = self._plan_row(d.get("plan"))
        items = d.get("items") or []
        if not isinstance(items, list) or len(items) > 100:
            raise ValueError("items: lista / a list")
        for it in items:
            self._item(it)                       # all checked before anything is added
        if d.get("regulars") is not None:
            self.set_regulars({"plan": p["id"], "ids": d["regulars"]})
        again = [self._three_in_a_row(p, self._insert(p, it)) for it in items]
        return {**self.view(p["id"]), "suggest_regulars": [x for x in again if x]}

    def set_shop(self, d: dict) -> dict:
        """A line moved to another of its shops (meat from the butcher this week)."""
        p = self._plan_row(d.get("plan"))
        shop = _id(d.get("shop"), "shop")
        pv, lines = self.lines(p["id"])
        ln = next((x for x in lines if x["key"] == d.get("key")), None)
        if ln is None:
            raise ValueError("Riviä ei ole enää listalla / The line is no longer on the list")
        if shop not in ln["shops"]:
            raise ValueError("Tätä ei myydä siellä / Not sold in that shop")
        with self.db.tx() as c:
            c.execute("INSERT INTO grocery_shop_choice(plan_id, key, shop_id) VALUES(?,?,?) ON CONFLICT(plan_id, key) "
                      "DO UPDATE SET shop_id=excluded.shop_id", (p["id"], ln["key"], shop))
        ln["shop"] = shop
        return self.view(p["id"], built=(pv, lines))

    def usual(self, plan_id) -> list[dict]:
        """Things we've bought on two or more earlier lists without them being regular items, with how
        often we usually buy them: due when that long has passed since the last time (deodorant every
        two months or so). Not the ones already on this list."""
        p = self._list_row(plan_id)
        ings = self._ingredients()
        rows = self.db.query(
            "SELECT g.ingredient_id, g.text_fi, g.text_en, g.for_ids, g.amount, g.unit, g.note, x.start FROM grocery_items g "
            "JOIN plans x ON x.id=g.plan_id WHERE g.source='own' AND x.status='confirmed' AND x.start<? "
            "ORDER BY x.start, g.id", (p["start"],))
        here = {self._ident(r, ings) for r in self._own_rows(p)}
        regular = {self._ident(r, ings) for r in self.db.query("SELECT ingredient_id, text_fi, text_en FROM regular_items")}
        by: dict[str, dict] = {}
        for r in rows:
            k = self._ident(r, ings)
            if k in here or k in regular:
                continue
            g = ings.get(r["ingredient_id"])
            x = by.setdefault(k, {"ingredient_id": g["id"] if g else None, "text_fi": g["name_fi"] if g else r["text_fi"],
                                  "text_en": g["name_en"] if g else r["text_en"], "section": g["section"] if g else "other",
                                  "shops": g["shops"] if g else [self.store.main_shop()],
                                  "per_person": bool(g and g["per_person"]), "dates": []})
            if r["start"] not in x["dates"]:
                x["dates"].append(r["start"])
            x["for"], x["amount"], x["unit"], x["note"] = self.for_list(r["for_ids"]), r["amount"], r["unit"], r["note"]   # as last time
        out = []
        start = date.fromisoformat(p["start"])
        for x in by.values():
            ds = [date.fromisoformat(s) for s in x.pop("dates")]
            if len(ds) < 2:
                continue
            gaps = sorted((b - a).days for a, b in zip(ds, ds[1:]))
            every = gaps[len(gaps) // 2]
            since = (start - ds[-1]).days
            out.append({**x, "times": len(ds), "every_days": every, "last": ds[-1].isoformat(), "since_days": since,
                        "due": since >= every - 3})
        out.sort(key=lambda x: (not x["due"], -x["times"], fold(x["text_fi"] or x["text_en"])))
        return out[:40]

    def _ident(self, r: dict, ings: dict) -> str:
        g = ings.get(r["ingredient_id"])
        return f"i{g['id']}" if g else self.text_key(r["text_fi"], r["text_en"])

    def _same(self, row: dict, it: dict) -> bool:
        if it["ingredient_id"]:
            return row["ingredient_id"] == it["ingredient_id"]
        return not row["ingredient_id"] and self.text_key(row["text_fi"], row["text_en"]) == \
            self.text_key(it["text_fi"], it["text_en"])

    def _three_in_a_row(self, p: dict, it: dict) -> dict | None:
        """An own item on this week's list and the two weeks' before is offered as a regular item."""
        if any(self._same(r, it) for r in self.db.query("SELECT ingredient_id, text_fi, text_en FROM regular_items")):
            return None
        start = date.fromisoformat(p["start"])
        for back in (1, 2):
            rows = self.db.query("SELECT g.ingredient_id, g.text_fi, g.text_en FROM grocery_items g JOIN plans x "
                                 "ON x.id=g.plan_id WHERE x.start=? AND g.source='own'",
                                 ((start - timedelta(days=7 * back)).isoformat(),))
            if not any(self._same(r, it) for r in rows):
                return None
        return it

    def remove(self, d: dict) -> dict:
        rid = _id(d.get("id"), "id")
        rows = self.db.query("SELECT plan_id FROM grocery_items WHERE id=?", (rid,))
        if not rows:
            raise ValueError("Tuotetta ei löydy / Item not found")
        with self.db.tx() as c:
            c.execute("DELETE FROM grocery_items WHERE id=?", (rid,))
        return self.view(rows[0]["plan_id"])

    def link(self, d: dict) -> dict:
        """Our own item, saved in the dictionary afterwards, becomes that ingredient."""
        rid = _id(d.get("id"), "id")
        rows = self.db.query("SELECT plan_id FROM grocery_items WHERE id=?", (rid,))
        if not rows:
            raise ValueError("Tuotetta ei löydy / Item not found")
        it = self._item({"ingredient_id": d.get("ingredient_id")})
        if not it["ingredient_id"]:
            raise ValueError("ingredient_id puuttuu / missing")
        with self.db.tx() as c:
            c.execute("UPDATE grocery_items SET ingredient_id=?, text_fi=?, text_en=? WHERE id=?",
                      (it["ingredient_id"], it["text_fi"], it["text_en"], rid))
        return self.view(rows[0]["plan_id"])

    def tick(self, d: dict) -> dict:
        p = self._plan_row(d.get("plan"))
        key = d.get("key")
        pv, lines = self.lines(p["id"])
        ln = next((x for x in lines if x["key"] == key), None)
        if ln is None:
            raise ValueError("Riviä ei ole enää listalla / The line is no longer on the list")
        with self.db.tx() as c:
            if d.get("ticked"):
                c.execute("INSERT INTO grocery_ticks(plan_id, key, amounts) VALUES(?,?,?) ON CONFLICT(plan_id, key) "
                          "DO UPDATE SET amounts=excluded.amounts", (p["id"], key, json.dumps(ln["amounts"])))
            else:
                c.execute("DELETE FROM grocery_ticks WHERE plan_id=? AND key=?", (p["id"], key))
        ln["ticked"], ln["was"] = bool(d.get("ticked")), None
        return self.view(p["id"], built=(pv, lines))

    def clear_ticks(self, d: dict) -> dict:
        p = self._plan_row(d.get("plan"))
        with self.db.tx() as c:
            c.execute("DELETE FROM grocery_ticks WHERE plan_id=?", (p["id"],))
        return self.view(p["id"])

    def set_order(self, d: dict) -> dict:
        self.settings.set_section_order(d.get("order"))
        return {"section_order": self.settings.values()["section_order"]}

    # ================================================================ added weeks, not planned yet
    def weeks(self) -> dict:
        """The weeks added on the grocery page, with what's been collected for each before it has a menu, and
        the week that "Add new week" would add. A week that's over stays only while it has something on it."""
        by: dict[str, list] = {}
        for x in self._week_items():
            by.setdefault(x.pop("week"), []).append(x)
        today, shop_day = self.settings.today().isoformat(), self.settings.values()["shop_day"]
        out = [{"start": s, "end": self._end({"start": s, "shop_day": shop_day}), "items": by.get(s, [])}
               for s in self._week_starts()]
        return {"weeks": [w for w in out if w["items"] or w["end"] >= today], "new_week": self._new_week()}

    def _week_starts(self) -> list[str]:
        return [r["start"] for r in self.db.query("SELECT start FROM grocery_weeks ORDER BY start")]

    def _new_week(self) -> str:
        """The week after the newest one, confirmed or added; this week if those are all over."""
        week = saturday_on_or_before(self.settings.today())
        confirmed = self.db.query("SELECT max(start) AS start FROM plans WHERE status='confirmed'")[0]["start"]
        for last in filter(None, [confirmed, *self._week_starts()]):
            week = max(week, date.fromisoformat(last) + timedelta(days=7))
        return week.isoformat()

    def week_add(self, d: dict) -> dict:
        """The page says which week it's adding: when both of us press the button, it's still one week."""
        start, have = d.get("start"), self._week_starts()
        if start not in have:
            if start != self._new_week():
                raise ValueError("Viikot ovat muuttuneet, avaa sivu uudelleen / The weeks have changed, open the page again")
            if len(self.weeks()["weeks"]) >= MAX_WEEKS:
                raise ValueError(f"Enintään {MAX_WEEKS} suunnittelematonta viikkoa / At most {MAX_WEEKS} weeks without a menu")
            with self.db.tx() as c:
                c.execute("INSERT INTO grocery_weeks(start) VALUES(?)", (start,))
        return self.weeks()

    def week_remove(self, d: dict) -> dict:
        """A week added by mistake: only while it's empty."""
        start = self._week(d.get("start"))
        if self.db.query("SELECT 1 FROM next_items WHERE week=?", (start,)):
            raise ValueError("Viikolla on tuotteita / The week has items on it")
        with self.db.tx() as c:
            c.execute("DELETE FROM grocery_weeks WHERE start=?", (start,))
        return self.weeks()

    def _week(self, start) -> str:
        if start not in self._week_starts():
            raise ValueError("Viikkoa ei löydy: ehkä sen ruokalista on jo vahvistettu / "
                             "Week not found: maybe its menu is confirmed already")
        return start

    def _week_items(self) -> list[dict]:
        rows = self.db.query("SELECT * FROM next_items ORDER BY id")
        if not rows:
            return []
        ings, members, main = self._ingredients(), self._members(), self.store.main_shop()
        out = []
        for r in rows:
            g = ings.get(r["ingredient_id"])
            shops = g["shops"] if g else [r["shop_id"] or main]
            who = self.for_list(r["for_ids"])
            out.append({"id": r["id"], "week": r["week"], "ingredient_id": r["ingredient_id"], "fi": g["name_fi"] if g else r["text_fi"],
                        "en": g["name_en"] if g else r["text_en"], "amount": r["amount"], "unit": r["unit"], "note": r["note"],
                        "for": [members[m] for m in members if m in who],
                        "shop": r["shop_id"] if r["shop_id"] in shops else shops[0]})
        return out

    def _list_row(self, plan_id) -> dict:
        """The plan, or an added week as if it were one (id 0, so nothing else belongs to it)."""
        if isinstance(plan_id, str) and WEEK.fullmatch(plan_id):
            return {"id": 0, "start": self._week(plan_id)}
        return self._plan_row(plan_id)

    def _own_rows(self, p: dict) -> list[dict]:
        """What we've added by hand to a plan's list, or to an added week."""
        if p["id"] == 0:
            return self.db.query("SELECT ingredient_id, text_fi, text_en FROM next_items WHERE week=? ORDER BY id", (p["start"],))
        return self.db.query("SELECT ingredient_id, text_fi, text_en FROM grocery_items WHERE plan_id=? AND source='own' "
                             "ORDER BY id", (p["id"],))

    def _next_row(self, d: dict) -> dict:
        rows = self.db.query("SELECT * FROM next_items WHERE id=?", (_id(d.get("id"), "id"),))
        if not rows:
            raise ValueError("Tuotetta ei löydy / Item not found")
        return rows[0]

    def next_add(self, d: dict) -> dict:
        """Something that's running out. Adding it again only changes what was told about it."""
        if not isinstance(d, dict):
            raise ValueError("Virheellinen / Invalid")
        it, week = self._item(d), self._week(d.get("week"))
        rows = self.db.query("SELECT * FROM next_items WHERE week=?", (week,))
        old = next((r for r in rows if self._same(r, it)), None)
        if not old and len(rows) >= MAX_OWN:
            raise ValueError(f"Enintään {MAX_OWN} omaa tuotetta / At most {MAX_OWN} own items")
        with self.db.tx() as c:
            if old:
                amount, unit = (old["amount"], old["unit"]) if it["amount"] is None else (it["amount"], it["unit"])
                who = [m for m in self._members() if m in self.for_list(old["for_ids"]) + self.for_list(it["for_ids"])]
                rid = old["id"]
                c.execute("UPDATE next_items SET amount=?, unit=?, for_ids=?, shop_id=?, note=? WHERE id=?",
                          (amount, unit, ",".join(map(str, who)), it["shop_id"] or old["shop_id"],
                           join_notes(old["note"], it["note"]), rid))
            else:
                rid = c.execute("INSERT INTO next_items(ingredient_id, text_fi, text_en, amount, unit, for_ids, shop_id, added, "
                                "week, note) VALUES(?,?,?,?,?,?,?,?,?,?)",
                                (it["ingredient_id"], it["text_fi"], it["text_en"], it["amount"], it["unit"], it["for_ids"],
                                 it["shop_id"], self.settings.today().isoformat(), week, it["note"])).lastrowid
        return {**self.weeks(), "id": rid, "already": bool(old)}

    def next_more(self, d: dict) -> dict:
        """Several at once, from the Add window."""
        items = d.get("items")
        if not isinstance(items, list) or len(items) > 100:
            raise ValueError("items: lista / a list")
        week = self._week(d.get("week"))
        for it in items:
            self._item(it)                       # all checked before anything is added
        for it in items:
            self.next_add({**it, "week": week})
        return self.weeks()

    def next_remove(self, d: dict) -> dict:
        rid = self._next_row(d)["id"]
        with self.db.tx() as c:
            c.execute("DELETE FROM next_items WHERE id=?", (rid,))
        return self.weeks()

    def next_link(self, d: dict) -> dict:
        """Our own text, saved in the dictionary afterwards, becomes that ingredient."""
        rid = self._next_row(d)["id"]
        it = self._item({"ingredient_id": d.get("ingredient_id")})
        with self.db.tx() as c:
            c.execute("UPDATE next_items SET ingredient_id=?, text_fi=?, text_en=? WHERE id=?",
                      (it["ingredient_id"], it["text_fi"], it["text_en"], rid))
        return self.weeks()

    def _move(self, plan_id: int, ids: list[int]):
        with self.db.tx() as c:
            for i in ids:
                c.execute("INSERT INTO grocery_items(plan_id, ingredient_id, text_fi, text_en, amount, unit, list, source, "
                          "for_ids, shop_id, note) SELECT ?, ingredient_id, text_fi, text_en, amount, unit, 'main', 'own', for_ids, "
                          "shop_id, note FROM next_items WHERE id=?", (plan_id, i))
                c.execute("DELETE FROM next_items WHERE id=?", (i,))

    def next_move(self, d: dict) -> dict:
        """Needed already: onto a planned week's list."""
        p = self._plan_row(d.get("plan"))
        self._move(p["id"], [self._next_row(d)["id"]])
        return self.view(p["id"])

    def week_confirmed(self, plan_id):
        """What was collected for the week goes on its list. So does what's left on an earlier week that began
        without ever getting a menu: nobody shopped for it. Later weeks keep theirs."""
        p = self._plan_row(plan_id)
        which = ("(week=:start OR (week<:start AND week<:today))", {"start": p["start"], "today": self.settings.today().isoformat()})
        self._move(p["id"], [r["id"] for r in self.db.query(f"SELECT id FROM next_items WHERE {which[0]} ORDER BY id", which[1])])
        with self.db.tx() as c:
            c.execute(f"DELETE FROM grocery_weeks WHERE {which[0].replace('week', 'start')}", which[1])

    def week_deleted(self, plan_id):
        """Before a week that hasn't been shopped for is deleted: what we added ourselves stays, on the same
        week without a menu, so making the plan again doesn't lose it."""
        p = self._plan_row(plan_id)
        today = self.settings.today().isoformat()
        if self._shop_date(p) < today:
            return
        ticked = {r["key"] for r in self.db.query("SELECT key FROM grocery_ticks WHERE plan_id=?", (p["id"],))}
        have = self.db.query("SELECT * FROM next_items WHERE week=?", (p["start"],))
        back = []
        for r in self.db.query("SELECT * FROM grocery_items WHERE plan_id=? AND source='own' ORDER BY id", (p["id"],)):
            key = f"i{r['ingredient_id']}" if r["ingredient_id"] else self.text_key(r["text_fi"], r["text_en"])
            if f"{key}:{r['list']}" not in ticked and not any(self._same(x, r) for x in have):
                back.append((r["ingredient_id"], r["text_fi"], r["text_en"], r["amount"], r["unit"], r["for_ids"],
                             r["shop_id"], today, p["start"], r["note"]))
        if not back:
            return
        with self.db.tx() as c:
            c.execute("INSERT OR IGNORE INTO grocery_weeks(start) VALUES(?)", (p["start"],))
            c.executemany("INSERT INTO next_items(ingredient_id, text_fi, text_en, amount, unit, for_ids, shop_id, added, week, "
                          "note) VALUES(?,?,?,?,?,?,?,?,?,?)", back)

    # ================================================================ regular items
    def regulars(self) -> dict:
        rows = self.db.query("SELECT r.*, g.name_fi, g.name_en, g.section FROM regular_items r "
                             "LEFT JOIN ingredients g ON g.id=r.ingredient_id ORDER BY r.pos, r.id")
        for r in rows:
            if r["ingredient_id"]:
                r["text_fi"], r["text_en"] = r.pop("name_fi"), r.pop("name_en")
            else:
                r.pop("name_fi"), r.pop("name_en")
            r["section"] = r["section"] or "other"
            r["for"] = self.for_list(r.pop("for_ids"))
        return {"regulars": rows}

    def save_regular(self, d: dict) -> dict:
        if not isinstance(d, dict):
            raise ValueError("Virheellinen / Invalid")
        it = self._item(d)
        every = d.get("every") or "week"
        if every not in EVERY:
            raise ValueError("every: " + " | ".join(EVERY))
        rid = _id(d["id"], "id") if d.get("id") else None
        vals = (it["ingredient_id"], it["text_fi"], it["text_en"], it["amount"], it["unit"], every, it["for_ids"], it["note"])
        with self.db.tx() as c:
            if rid is None:
                if c.execute("SELECT count(*) FROM regular_items").fetchone()[0] >= MAX_OWN:
                    raise ValueError(f"Enintään {MAX_OWN} vakiotuotetta / At most {MAX_OWN} regular items")
                pos = c.execute("SELECT coalesce(max(pos), 0) + 1 FROM regular_items").fetchone()[0]
                c.execute("INSERT INTO regular_items(ingredient_id, text_fi, text_en, amount, unit, every, for_ids, note, pos) "
                          "VALUES(?,?,?,?,?,?,?,?,?)", (*vals, pos))
            elif not c.execute("UPDATE regular_items SET ingredient_id=?, text_fi=?, text_en=?, amount=?, unit=?, every=?, "
                               "for_ids=?, note=? WHERE id=?", (*vals, rid)).rowcount:
                raise ValueError("Vakiotuotetta ei löydy / Regular item not found")
        return self.regulars()

    def delete_regular(self, d: dict) -> dict:
        with self.db.tx() as c:
            c.execute("DELETE FROM regular_items WHERE id=?", (_id(d.get("id"), "id"),))
        return self.regulars()

    def regulars_for(self, plan_id) -> dict:
        """The regular items for "Add regular items?" when a week is confirmed: which are due, and
        which are on this plan's list already."""
        p = self._list_row(plan_id)
        ings = self._ingredients()
        # bought as a regular item, or the same thing added by hand (noticed to be running out)
        last, last_own = {}, {}
        for r in self.db.query("SELECT g.*, x.start FROM grocery_items g JOIN plans x ON x.id=g.plan_id "
                               "WHERE x.status='confirmed' AND x.id<>? AND x.start<? ORDER BY x.start", (p["id"], p["start"])):
            if r["source"] == "regular":
                last[r["regular_id"]] = r["start"]
            else:
                last_own[self._ident(r, ings)] = r["start"]
        here = {r["regular_id"] for r in self.db.query(
            "SELECT regular_id FROM grocery_items WHERE plan_id=? AND source='regular'", (p["id"],))}
        own = {self._ident(r, ings) for r in self._own_rows(p)}
        out = self.regulars()["regulars"]
        for r in out:
            r["on_list"] = self._ident(r, ings) in own       # put there by hand, e.g. collected before
            r["last"] = max(filter(None, (last.get(r["id"]), last_own.get(self._ident(r, ings)))), default=None)
            r["due"] = is_due(r["every"], r["last"], p["start"])
            r["added"] = r["id"] in here
            g = ings.get(r["ingredient_id"])
            r["shops"] = g["shops"] if g else [self.store.main_shop()]
            r["per_person"] = bool(g and g["per_person"])
        return {"plan": p["id"], "regulars": out}

    def more(self, plan_id) -> dict:
        """Everything the Add window offers, for a plan or an added week: regular items, what we usually buy
        about now, and the family."""
        p = self._list_row(plan_id)
        own = [{"fi": r["text_fi"], "en": r["text_en"]} for r in self._own_rows(p)]
        pv = self.planner.view(p["id"]) if p["id"] else None
        extra = pv["frame"]["extra_run"] if pv else None
        return {**self.regulars_for(plan_id), "usual": self.usual(plan_id), "own": own,
                "choices": self.choices(p["id"], pv) if pv else [],
                "extra_run": extra["date"] if extra else None, "own_texts": self._own_texts(),
                "members": [{"id": k, "name": v} for k, v in self._members().items()], "shops": self.settings.shops()}

    def set_regulars(self, d: dict) -> dict:
        """Puts exactly these regular items on the plan's list (keeping ticks of those that stay)."""
        p = self._plan_row(d.get("plan"))
        ids = d.get("ids")
        if not isinstance(ids, list):
            raise ValueError("ids: lista / a list")
        ids = {_id(x, "ids") for x in ids}
        regs = {r["id"]: r for r in self.db.query("SELECT * FROM regular_items")}
        if ids - set(regs):
            raise ValueError("Vakiotuotetta ei löydy / Regular item not found")
        here = {r["regular_id"] for r in self.db.query(
            "SELECT regular_id FROM grocery_items WHERE plan_id=? AND source='regular'", (p["id"],))}
        with self.db.tx() as c:
            c.execute(f"DELETE FROM grocery_items WHERE plan_id=? AND source='regular' AND "
                      f"(regular_id IS NULL OR regular_id NOT IN ({','.join('?' * len(ids))}))", (p["id"], *ids))
            c.executemany("INSERT INTO grocery_items(plan_id, ingredient_id, text_fi, text_en, amount, unit, list, source, "
                          "regular_id, for_ids, note) VALUES(?,?,?,?,?,?,'main','regular',?,?,?)",
                          [(p["id"], regs[i]["ingredient_id"], regs[i]["text_fi"], regs[i]["text_en"], regs[i]["amount"],
                            regs[i]["unit"], i, regs[i]["for_ids"], regs[i]["note"]) for i in sorted(ids - here)])
        return self.view(p["id"])
