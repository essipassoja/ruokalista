"""Recipes and the ingredient dictionary: checking what is saved, and reading it back.

Every check raises ValueError with a message that the pages show as is, in both languages
("Finnish / English"), so a person can fix the form.
"""
from __future__ import annotations

import re
import unicodedata

from . import holidays, vocab
from .db import DB

MAX_NAME = 120
MAX_TEXT = 4000
MAX_ITEMS = 100
MAX_STEPS = 60
# sessions of confirmed weeks up to today: what we have cooked (not those moved to the next week uncooked)
COOKED = ("FROM sessions x JOIN plans p ON p.id=x.plan_id WHERE p.status='confirmed' AND x.cook_date <= date('now', 'localtime') "
          "AND NOT EXISTS (SELECT 1 FROM sessions y WHERE y.carried_from=x.id)")


def fold(s: str) -> str:
    """Text for comparing and searching: lower case, no accents (ä → a, ö → o, é → e), single spaces.
    The search on the pages does the same, so "pahkina" finds "pähkinä"."""
    s = unicodedata.normalize("NFKD", s.casefold())
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", s).strip()


# ---------------- checking input ----------------
def _text(d: dict, key: str, limit: int = MAX_NAME) -> str:
    v = d.get(key, "")
    if v is None:
        return ""
    if not isinstance(v, str):
        raise ValueError(f"{key}: pitää olla tekstiä / must be text")
    v = v.strip()
    if len(v) > limit:
        raise ValueError(f"{key}: enintään {limit} merkkiä / at most {limit} characters")
    return v


def _choice(d: dict, key: str, table, default: str) -> str:
    v = d.get(key, default)
    v = default if v is None else v
    if v not in vocab.keys(table):
        raise ValueError(f"{key}: tuntematon arvo / unknown value {v!r}")
    return v


def _bool(d: dict, key: str, default: bool = False) -> int:
    v = d.get(key, default)
    if not isinstance(v, (bool, int)) or v not in (0, 1):
        raise ValueError(f"{key}: pitää olla kyllä tai ei / must be true or false")
    return int(v)


def _number(d: dict, key: str, lo: float, hi: float, *, optional=False, whole=False):
    v = d.get(key)
    if v is None or v == "":
        if optional:
            return None
        raise ValueError(f"{key}: puuttuu / missing")
    if isinstance(v, str):
        v = v.strip().replace(",", ".")
    if isinstance(v, bool):
        raise ValueError(f"{key}: pitää olla luku / must be a number")
    try:
        v = float(v)
    except (TypeError, ValueError):
        raise ValueError(f"{key}: pitää olla luku / must be a number") from None
    if not lo <= v <= hi:
        raise ValueError(f"{key}: pitää olla {lo:g}–{hi:g} / must be between {lo:g} and {hi:g}")
    if whole:
        if v != int(v):
            raise ValueError(f"{key}: pitää olla kokonaisluku / must be a whole number")
        return int(v)
    return v


def _id(v, what: str) -> int:
    if isinstance(v, bool) or not isinstance(v, (int, str)):
        raise ValueError(f"{what}: virheellinen tunniste / invalid id")
    try:
        return int(v)
    except ValueError:
        raise ValueError(f"{what}: virheellinen tunniste / invalid id") from None


def or_groups(items: list[dict]) -> list[list[dict]]:
    """A recipe's ingredient lines (not headings), each with the lines that can replace it: a line marked
    alt joins the line above it ("butter" + "or margarine"). Most groups have one line."""
    out: list[list[dict]] = []
    after_line = False
    for it in items:
        if it["ingredient_id"] is None:              # a heading: what comes after it starts again
            after_line = False
            continue
        if it.get("alt") and after_line:
            out[-1].append(it)
        else:
            out.append([it])
        after_line = True
    return out


def _names(fi: str, en: str, what_fi: str, what_en: str):
    if not fi and not en:
        raise ValueError(f"Anna {what_fi} ainakin toisella kielellä / Give the {what_en} in at least one language")


class Store:
    def __init__(self, db: DB):
        self.db = db

    # ---------------- ingredient dictionary ----------------
    def _shops_of(self) -> dict[int, list[int]]:
        """{ingredient id: shop ids, the usual one first}; an item with none is bought in the main shop."""
        out: dict[int, list[int]] = {}
        for r in self.db.query("SELECT ingredient_id, shop_id FROM ingredient_shops ORDER BY ingredient_id, pos, shop_id"):
            out.setdefault(r["ingredient_id"], []).append(r["shop_id"])
        return out

    def main_shop(self) -> int:
        rows = self.db.query("SELECT id FROM shops ORDER BY main DESC, pos, id LIMIT 1")
        return rows[0]["id"] if rows else 1

    def _flags(self, r: dict, shops: dict[int, list[int]], main: int) -> dict:
        r["perishable"], r["pantry"], r["per_person"] = bool(r["perishable"]), bool(r["pantry"]), bool(r["per_person"])
        r["shops"] = shops.get(r["id"]) or [main]
        return r

    def ingredients(self) -> list[dict]:
        rows = self.db.query(
            "SELECT i.*, (SELECT COUNT(DISTINCT recipe_id) FROM recipe_items r WHERE r.ingredient_id=i.id) AS used "
            "FROM ingredients i ORDER BY CASE WHEN name_fi='' THEN name_en ELSE name_fi END COLLATE NOCASE")
        shops, main = self._shops_of(), self.main_shop()
        return [self._flags(r, shops, main) for r in rows]

    def ingredient(self, ing_id) -> dict:
        rows = self.db.query("SELECT * FROM ingredients WHERE id=?", (_id(ing_id, "id"),))
        if not rows:
            raise ValueError("Ainesosaa ei löydy / Ingredient not found")
        return self._flags(rows[0], self._shops_of(), self.main_shop())

    def _same_name(self, c, ing_id, fi: str, en: str):
        """An ingredient with the same name (ignoring case and ä/ö) would be a duplicate."""
        for other in c.execute("SELECT id, name_fi, name_en FROM ingredients").fetchall():
            if other["id"] == ing_id:
                continue
            if (fi and fold(fi) == fold(other["name_fi"])) or (en and fold(en) == fold(other["name_en"])):
                name = other["name_fi"] or other["name_en"]
                raise ValueError(f"\"{name}\" on jo ainesosaluettelossa / is already in the ingredient list")

    def save_ingredient(self, d: dict) -> dict:
        if not isinstance(d, dict):
            raise ValueError("Virheellinen ainesosa / Invalid ingredient")
        fi, en = _text(d, "name_fi"), _text(d, "name_en")
        _names(fi, en, "nimi", "name")
        values = (fi, en, _choice(d, "section", vocab.SECTIONS, "other"),
                  _choice(d, "buy_unit", vocab.UNITS, ""), _bool(d, "perishable"), _bool(d, "pantry"),
                  _number(d, "pack_size", 0.01, 100000, optional=True), _bool(d, "per_person"))
        shops = d.get("shops")                  # left out: the shops stay as they were
        if shops is not None:
            if not isinstance(shops, list) or not shops:
                raise ValueError("Valitse ainakin yksi kauppa / Choose at least one shop")
            shops = list(dict.fromkeys(_id(x, "shops") for x in shops))
        ing_id = _id(d["id"], "id") if d.get("id") else None
        with self.db.tx() as c:
            self._same_name(c, ing_id, fi, en)
            if shops is not None:
                known = {r[0] for r in c.execute("SELECT id FROM shops")}
                if set(shops) - known:
                    raise ValueError("Kauppaa ei löydy / Shop not found")
            if ing_id is None:
                ing_id = c.execute("INSERT INTO ingredients(name_fi, name_en, section, buy_unit, perishable, pantry, pack_size, "
                                   "per_person) VALUES(?,?,?,?,?,?,?,?)", values).lastrowid
            elif not c.execute("UPDATE ingredients SET name_fi=?, name_en=?, section=?, buy_unit=?, perishable=?, "
                               "pantry=?, pack_size=?, per_person=? WHERE id=?", (*values, ing_id)).rowcount:
                raise ValueError("Ainesosaa ei löydy / Ingredient not found")
            if shops is not None:
                c.execute("DELETE FROM ingredient_shops WHERE ingredient_id=?", (ing_id,))
                c.executemany("INSERT INTO ingredient_shops(ingredient_id, shop_id, pos) VALUES(?,?,?)",
                              [(ing_id, s, i) for i, s in enumerate(shops)])
        return self.ingredient(ing_id)

    def delete_ingredient(self, ing_id) -> dict:
        ing_id = _id(ing_id, "id")
        with self.db.tx() as c:
            users = c.execute("SELECT DISTINCT r.name_fi, r.name_en FROM recipe_items i JOIN recipes r ON r.id=i.recipe_id "
                              "WHERE i.ingredient_id=? ORDER BY r.name_fi", (ing_id,)).fetchall()
            if users:
                names = ", ".join(u["name_fi"] or u["name_en"] for u in users[:5])
                raise ValueError(f"Käytössä resepteissä / Used in recipes: {names}")
            c.execute("DELETE FROM ingredients WHERE id=?", (ing_id,))
        return {"ok": True}

    # ---------------- recipes ----------------
    def recipes(self) -> list[dict]:
        rows = self.db.query(
            "SELECT r.id, r.name_fi, r.name_en, r.category, r.day_type, r.season, r.portions, r.not_for_kids, "
            "r.main_ingredient, r.prep_min, r.cook_min, r.favourite, r.updated, r.keeps_days, r.reheats, r.special, r.dish, "
            "r.cook_ahead, r.order_days, r.order_fi, r.order_en, "
            "(SELECT group_concat(h.holiday || ':' || h.mode) FROM recipe_holidays h WHERE h.recipe_id=r.id) AS holidays, "
            # what we've cooked: from confirmed weeks, up to today
            "(SELECT count(DISTINCT x.cook_date) " + COOKED + " AND x.recipe_id=r.id) AS cooked, "
            "(SELECT max(x.cook_date) " + COOKED + " AND x.recipe_id=r.id) AS last_cooked, "
            "(SELECT '/photos/' || f.file FROM photos f WHERE f.recipe_id=r.id AND f.cover) AS cover, "
            "EXISTS(SELECT 1 FROM recipe_items i JOIN ingredients g ON g.id=i.ingredient_id "
            "       WHERE i.recipe_id=r.id AND g.perishable) AS perishable, "
            # butter or margarine: the planner asks which one to buy
            "EXISTS(SELECT 1 FROM recipe_items i WHERE i.recipe_id=r.id AND i.alt) AS has_options, "
            "(SELECT group_concat(g.name_fi || '|' || g.name_en, '|') FROM recipe_items i "
            "  JOIN ingredients g ON g.id=i.ingredient_id WHERE i.recipe_id=r.id) AS ingredient_names "
            "FROM recipes r ORDER BY CASE WHEN r.name_fi='' THEN r.name_en ELSE r.name_fi END COLLATE NOCASE")
        for r in rows:
            for k in ("not_for_kids", "favourite", "perishable", "reheats", "special", "has_options"):
                r[k] = bool(r[k])
            # for searching recipes by what's in them ("lohi" finds the salmon soup)
            r["ingredient_names"] = [n for n in (r["ingredient_names"] or "").split("|") if n]
            r["holidays"] = dict(x.split(":") for x in (r["holidays"] or "").split(",") if x)
        return rows

    def recipe(self, rec_id) -> dict:
        rec_id = _id(rec_id, "id")
        rows = self.db.query("SELECT * FROM recipes WHERE id=?", (rec_id,))
        if not rows:
            raise ValueError("Reseptiä ei löydy / Recipe not found")
        r = rows[0]
        for k in ("reheats", "not_for_kids", "favourite", "special"):
            r[k] = bool(r[k])
        r["items"] = self.db.query(
            "SELECT i.ingredient_id, i.amount, i.unit, i.note_fi, i.note_en, i.alt, g.name_fi, g.name_en, "
            "g.perishable, g.pantry FROM recipe_items i LEFT JOIN ingredients g ON g.id=i.ingredient_id "
            "WHERE i.recipe_id=? ORDER BY i.pos", (rec_id,))
        for it in r["items"]:
            it["heading"] = it["ingredient_id"] is None
            it["perishable"], it["pantry"], it["alt"] = bool(it["perishable"]), bool(it["pantry"]), bool(it["alt"])
        r["perishable"] = any(it["perishable"] for it in r["items"])
        r["steps"] = self.db.query("SELECT text_fi, text_en FROM recipe_steps WHERE recipe_id=? ORDER BY pos",
                                   (rec_id,))
        r["holidays"] = {h["holiday"]: h["mode"] for h in self.db.query(
            "SELECT holiday, mode FROM recipe_holidays WHERE recipe_id=?", (rec_id,))}
        r["photos"] = self.db.query("SELECT id, '/photos/' || file AS url, taken, cover FROM photos WHERE recipe_id=? "
                                    "ORDER BY cover DESC, taken DESC, id DESC", (rec_id,))
        for p in r["photos"]:
            p["cover"] = bool(p["cover"])
        r["history"] = [x["cook_date"] for x in self.db.query(
            "SELECT DISTINCT x.cook_date " + COOKED + " AND x.recipe_id=? ORDER BY x.cook_date DESC", (rec_id,))]
        return r

    def _check_recipe(self, d: dict) -> tuple[dict, list, list]:
        if not isinstance(d, dict):
            raise ValueError("Virheellinen resepti / Invalid recipe")
        name_fi, name_en = _text(d, "name_fi"), _text(d, "name_en")
        _names(name_fi, name_en, "reseptin nimi", "recipe name")
        r = {
            "name_fi": name_fi, "name_en": name_en,
            "desc_fi": _text(d, "desc_fi", MAX_TEXT), "desc_en": _text(d, "desc_en", MAX_TEXT),
            "category": _choice(d, "category", vocab.CATEGORIES, "food"),
            "day_type": _choice(d, "day_type", vocab.DAY_TYPES, "either"),
            "dish": _choice(d, "dish", vocab.DISHES, "complete"),
            "season": _choice(d, "season", vocab.SEASONS, "any"),
            "portions": _number(d, "portions", 0.5, 100),
            "keeps_days": _number(d, "keeps_days", 0, 30, whole=True),
            "reheats": _bool(d, "reheats", True),
            "not_for_kids": _bool(d, "not_for_kids"),
            "main_ingredient": _choice(d, "main_ingredient", vocab.MAIN_INGREDIENTS, ""),
            "prep_min": _number(d, "prep_min", 0, 10000, optional=True, whole=True),
            "cook_min": _number(d, "cook_min", 0, 10000, optional=True, whole=True),
            "favourite": _bool(d, "favourite"),
            "special": _bool(d, "special"),
            "notes": _text(d, "notes", MAX_TEXT),
            "source_url": _text(d, "source_url", 500),
            "cook_ahead": _number(d, "cook_ahead", 0, 14, whole=True) if d.get("cook_ahead") not in (None, "") else 0,
            "order_days": _number(d, "order_days", 1, 120, optional=True, whole=True),
            "order_fi": _text(d, "order_fi", 300), "order_en": _text(d, "order_en", 300),
        }
        if r["category"] != "food":
            r["dish"], r["special"] = "complete", 0      # side dishes and special food are food
        if r["source_url"] and not re.match(r"https?://", r["source_url"]):
            raise ValueError("Lähteen osoitteen pitää alkaa http:// tai https:// / "
                             "The source address must start with http:// or https://")

        items_in, steps_in = d.get("items") or [], d.get("steps") or []
        if not isinstance(items_in, list) or len(items_in) > MAX_ITEMS:
            raise ValueError(f"Enintään {MAX_ITEMS} ainesosariviä / At most {MAX_ITEMS} ingredient lines")
        if not isinstance(steps_in, list) or len(steps_in) > MAX_STEPS:
            raise ValueError(f"Enintään {MAX_STEPS} vaihetta / At most {MAX_STEPS} steps")
        items = []
        for n, it in enumerate(items_in, start=1):
            if not isinstance(it, dict):
                raise ValueError(f"Ainesosarivi {n} on virheellinen / Ingredient line {n} is invalid")
            note_fi, note_en = _text(it, "note_fi"), _text(it, "note_en")
            if it.get("heading"):
                if note_fi or note_en:
                    items.append((None, None, "", note_fi, note_en, 0))
                continue
            if not it.get("ingredient_id"):
                raise ValueError(f"Rivi {n}: valitse ainesosa / Line {n}: choose an ingredient")
            amount = _number(it, "amount", 0, 100000, optional=True)
            # "or the line above" only when there is an ingredient line above it
            alt = _bool(it, "alt") if items and items[-1][0] is not None else 0
            items.append((_id(it["ingredient_id"], f"line {n}"), amount,
                          _choice(it, "unit", vocab.UNITS, ""), note_fi, note_en, alt))
        steps = []
        for st in steps_in:
            if not isinstance(st, dict):
                raise ValueError("Virheellinen vaihe / Invalid step")
            fi, en = _text(st, "text_fi", MAX_TEXT), _text(st, "text_en", MAX_TEXT)
            if fi or en:
                steps.append((fi, en))
        return r, items, steps

    def _check_holidays(self, d: dict) -> dict[str, str]:
        """{holiday key: always | sometimes}: the holidays the recipe belongs to."""
        v = d.get("holidays") or {}
        if not isinstance(v, dict):
            raise ValueError("holidays: virheellinen / invalid")
        known = set(holidays.FOOD_HOLIDAYS) | {r["key"] for r in self.db.query("SELECT key FROM holidays")}
        for k, mode in v.items():
            if k not in known:
                raise ValueError(f"Tuntematon juhla / Unknown holiday {k!r}")
            if mode not in ("always", "sometimes"):
                raise ValueError("Juhla: aina tai joskus / Holiday: always or sometimes")
        return dict(v)

    def save_recipe(self, d: dict) -> dict:
        r, items, steps = self._check_recipe(d)
        labels = self._check_holidays(d)
        rec_id = _id(d["id"], "id") if d.get("id") else None
        cols = list(r)
        with self.db.tx() as c:
            known = {row[0] for row in c.execute("SELECT id FROM ingredients")}
            for n, it in enumerate(items, start=1):
                if it[0] is not None and it[0] not in known:
                    raise ValueError(f"Rivi {n}: ainesosaa ei löydy / Line {n}: ingredient not found")
            if rec_id is None:
                rec_id = c.execute(f"INSERT INTO recipes({', '.join(cols)}) VALUES({', '.join('?' * len(cols))})",
                                   [r[k] for k in cols]).lastrowid
            else:
                sets = ", ".join(f"{k}=?" for k in cols)
                if not c.execute(f"UPDATE recipes SET {sets}, updated=datetime('now') WHERE id=?",
                                 [*(r[k] for k in cols), rec_id]).rowcount:
                    raise ValueError("Reseptiä ei löydy / Recipe not found")
                c.execute("DELETE FROM recipe_items WHERE recipe_id=?", (rec_id,))
                c.execute("DELETE FROM recipe_steps WHERE recipe_id=?", (rec_id,))
            c.executemany("INSERT INTO recipe_items(recipe_id, pos, ingredient_id, amount, unit, note_fi, note_en, alt) "
                          "VALUES(?,?,?,?,?,?,?,?)", [(rec_id, n, *it) for n, it in enumerate(items)])
            c.executemany("INSERT INTO recipe_steps(recipe_id, pos, text_fi, text_en) VALUES(?,?,?,?)",
                          [(rec_id, n, *st) for n, st in enumerate(steps)])
            c.execute("DELETE FROM recipe_holidays WHERE recipe_id=?", (rec_id,))
            c.executemany("INSERT INTO recipe_holidays(recipe_id, holiday, mode) VALUES(?,?,?)",
                          [(rec_id, k, m) for k, m in labels.items()])
        return self.recipe(rec_id)

    def set_favourite(self, rec_id, favourite) -> dict:
        fav = _bool({"favourite": favourite}, "favourite")
        with self.db.tx() as c:
            if not c.execute("UPDATE recipes SET favourite=? WHERE id=?", (fav, _id(rec_id, "id"))).rowcount:
                raise ValueError("Reseptiä ei löydy / Recipe not found")
        return {"ok": True, "favourite": bool(fav)}

    def delete_recipe(self, rec_id) -> dict:
        with self.db.tx() as c:
            c.execute("DELETE FROM recipes WHERE id=?", (_id(rec_id, "id"),))
        return {"ok": True}
