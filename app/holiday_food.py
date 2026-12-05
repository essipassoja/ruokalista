"""Holidays with their own food: the built-in ones (Christmas, Easter, Midsummer…, dates worked out
each year) and our own (birthdays, name days…), each with its holiday meals, e.g. Christmas Eve
breakfast and dinner. Recipes are labelled with holidays, "always" or "sometimes"; the planner uses
these to fill the holiday meals.
"""
from __future__ import annotations

import json
import re
from datetime import date, timedelta

from . import holidays
from .db import DB
from .store import _text

MEALS = ("breakfast", "lunch", "dinner")
MODES = ("always", "sometimes")
MAX_OWN, MAX_DAYS = 30, 31


def _meals(v, n_days: int, what: str) -> list[list]:
    if not isinstance(v, list):
        raise ValueError(f"{what}: virheelliset ateriat / invalid meals")
    out = []
    for x in v:
        if not (isinstance(x, list) and len(x) == 2 and isinstance(x[0], int) and not isinstance(x[0], bool)
                and 0 <= x[0] < n_days and x[1] in MEALS):
            raise ValueError(f"{what}: virheellinen ateria / invalid meal")
        out.append([x[0], x[1]])
    return sorted({tuple(x): x for x in out}.values(), key=lambda x: (x[0], MEALS.index(x[1])))


def _own_dates(h: dict) -> tuple[str, str]:
    """An own holiday's start and end as stored: MM-DD for every year, else YYYY-MM-DD."""
    try:
        first, last = date.fromisoformat(str(h.get("start"))), date.fromisoformat(str(h.get("end")))
    except ValueError:
        raise ValueError("Juhlan päivä muodossa VVVV-KK-PP / A holiday's date as YYYY-MM-DD") from None
    if last < first:
        raise ValueError("Juhla loppuu ennen kuin alkaa / A holiday ends before it starts")
    if (last - first).days >= MAX_DAYS:
        raise ValueError(f"Juhla enintään {MAX_DAYS} päivää / A holiday is at most {MAX_DAYS} days")
    if h.get("yearly"):
        return first.strftime("%m-%d"), last.strftime("%m-%d")
    return first.isoformat(), last.isoformat()


def _length(start: str, end: str) -> int:
    if len(start) == 5:
        span = holidays.own_dates(start, end, 2028) or holidays.own_dates(start, end, 2027)   # 2028 has 29.2.
        return (span[1] - span[0]).days + 1 if span else 1
    return (date.fromisoformat(end) - date.fromisoformat(start)).days + 1


class HolidayFood:
    def __init__(self, db: DB):
        self.db = db

    # ---------------- reading ----------------
    def all(self) -> list[dict]:
        """Every holiday: built-in ones first (with changes from settings), then our own."""
        rows = {r["key"]: r for r in self.db.query("SELECT * FROM holidays")}
        out = []
        for key, (fi, en, meals) in holidays.FOOD_HOLIDAYS.items():
            r = rows.get(key) or {}
            out.append({"key": key, "builtin": True, "fi": fi, "en": en, "start": None, "end": None,
                        "meals": json.loads(r["meals"]) if r.get("meals") else [list(m) for m in meals],
                        "active": bool(r.get("active", 1))})
        for r in sorted((r for r in rows.values() if r["key"].startswith("own_")), key=lambda r: (r["start"], r["key"])):
            out.append({"key": r["key"], "builtin": False, "fi": r["name_fi"], "en": r["name_en"], "start": r["start"],
                        "end": r["end"], "meals": json.loads(r["meals"] or "[]"), "active": bool(r["active"]),
                        "yearly": len(r["start"]) == 5})
        return out

    def keys(self) -> set[str]:
        return {h["key"] for h in self.all()}

    def dates(self, h: dict, year: int) -> tuple[date, date] | None:
        if h["builtin"]:
            return holidays.food_holiday_dates(h["key"], year)
        return holidays.own_dates(h["start"], h["end"], year)

    def occurrences(self, d0: date, d1: date, *, include_off=False) -> list[dict]:
        """The holidays with a day between d0 and d1, with the dates of their holiday meals."""
        out = []
        for h in self.all():
            if not h["active"] and not include_off:
                continue
            for year in range(d0.year - 1, d1.year + 1):
                span = self.dates(h, year)
                if not span or span[1] < d0 or span[0] > d1:
                    continue
                first, last = span
                meals = [((first + timedelta(days=i)).isoformat(), m) for i, m in h["meals"]
                         if first + timedelta(days=i) <= last]
                out.append({"key": h["key"], "fi": h["fi"], "en": h["en"], "first": first.isoformat(),
                            "last": last.isoformat(), "meals": meals})
        return sorted(out, key=lambda x: x["first"])

    def next_dates(self, today: date) -> dict[str, str]:
        """When each holiday is next (or now), for the settings page."""
        out = {}
        for h in self.all():
            for year in (today.year - 1, today.year, today.year + 1):
                span = self.dates(h, year)
                if span and span[1] >= today:
                    out[h["key"]] = f"{span[0].isoformat()}/{span[1].isoformat()}"
                    break
        return out

    # ---------------- saving (inside the settings transaction) ----------------
    def check(self, items) -> list[dict]:
        if not isinstance(items, list) or len(items) > len(holidays.FOOD_HOLIDAYS) + MAX_OWN:
            raise ValueError(f"Enintään {MAX_OWN} omaa juhlaa / At most {MAX_OWN} own holidays")
        out = []
        for h in items:
            if not isinstance(h, dict):
                raise ValueError("Virheellinen juhla / Invalid holiday")
            key = h.get("key")
            if key in holidays.FOOD_HOLIDAYS:
                first, last = holidays.food_holiday_dates(key, 2027)
                name = holidays.FOOD_HOLIDAYS[key][1]
                out.append({"key": key, "meals": _meals(h.get("meals", []), (last - first).days + 1, name),
                            "active": bool(h.get("active", True))})
                continue
            if key is not None and not (isinstance(key, str) and re.fullmatch(r"own_\d+", key)):
                raise ValueError("Tuntematon juhla / Unknown holiday")
            fi, en = _text(h, "fi", 80), _text(h, "en", 80)
            if not fi and not en:
                raise ValueError("Anna juhlalle nimi / Give the holiday a name")
            start, end = _own_dates(h)
            out.append({"key": key, "name_fi": fi, "name_en": en, "start": start, "end": end,
                        "meals": _meals(h.get("meals", []), _length(start, end), fi or en),
                        "active": bool(h.get("active", True))})
        return out

    def save(self, c, items: list[dict]):
        """Replaces the holiday settings; own holidays not sent any more were deleted on the page,
        and so are their recipe labels."""
        keep = {h["key"] for h in items if h["key"]}
        gone = [r["key"] for r in c.execute("SELECT key FROM holidays WHERE key LIKE 'own_%'").fetchall() if r["key"] not in keep]
        for k in gone:
            c.execute("DELETE FROM holidays WHERE key=?", (k,))
            c.execute("DELETE FROM recipe_holidays WHERE holiday=?", (k,))
        n = c.execute("SELECT coalesce(max(CAST(substr(key, 5) AS INTEGER)), 0) FROM holidays WHERE key LIKE 'own_%'").fetchone()[0]
        for h in items:
            if h["key"] in holidays.FOOD_HOLIDAYS:
                c.execute("INSERT INTO holidays(key, meals, active) VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET "
                          "meals=excluded.meals, active=excluded.active", (h["key"], json.dumps(h["meals"]), int(h["active"])))
                continue
            if not h["key"]:
                n += 1
                h["key"] = f"own_{n}"
            c.execute("INSERT INTO holidays(key, name_fi, name_en, start, end, meals, active) VALUES(?,?,?,?,?,?,?) "
                      "ON CONFLICT(key) DO UPDATE SET name_fi=excluded.name_fi, name_en=excluded.name_en, start=excluded.start, "
                      "end=excluded.end, meals=excluded.meals, active=excluded.active",
                      (h["key"], h["name_fi"], h["name_en"], h["start"], h["end"], json.dumps(h["meals"]), int(h["active"])))
