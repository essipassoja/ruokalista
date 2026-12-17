"""The weekly planner: who eats which meal, cooking sessions and their leftovers, the rules, and
suggesting a week's menu.

A plan covers one shopping period. It starts on a Saturday:
- Saturday shop: Saturday dinner up to and including the next Saturday's lunch (8 days)
- Friday shop:   Saturday lunch up to and including Friday's dinner (7 days)

A cooking session is one recipe cooked once. Its slots are the meals it feeds: the first one is the
meal it's cooked for, the rest are leftovers (lunch is always leftovers). Baking, drinks and
preserving are sessions without slots, on a day or "sometime this week".

Food that spoils easily is cooked at most N days after a shopping trip: the main shop, or the extra
run in the middle of the week. Everything the page shows is worked out here, in view().

Holiday food: a holiday meal in the period (e.g. Christmas Eve dinner) gets all of that holiday's
"always" dishes, cooked ahead when the recipe says so; "sometimes" dishes and holiday baking and
drinks are offered as tick boxes. Holiday recipes skip the season and weekday/weekend rules, and are
only suggested during their holiday.
"""
from __future__ import annotations

import json
import math
import random
from datetime import date, timedelta

from .db import DB
from .holiday_food import HolidayFood
from .settings import DAY_KEYS, Settings
from .store import Store, _id

MEALS = ("breakfast", "lunch", "dinner")
EXTRA_KINDS = ("baked", "drink", "preserve")   # added by hand, never suggested
NO_KIDS_GROUPS = ("toddler", "baby")            # left out of "not for kids" meals, get Piltti instead
MAX_GUESTS = 50
TWO_DAY_KEEPS = 2      # a dish that reheats well and keeps this many days is cooked for two days


def _date(v, what="date") -> date:
    try:
        return date.fromisoformat(str(v))
    except ValueError:
        raise ValueError(f"{what}: päivämäärä muodossa VVVV-KK-PP / date as YYYY-MM-DD") from None


def saturday_on_or_before(d: date) -> date:
    return d - timedelta(days=(d.weekday() - 5) % 7)


def warn(code: str, fi: str, en: str) -> dict:
    return {"code": code, "fi": fi, "en": en}


def fi_date(d: date) -> str:
    return f"{['ma', 'ti', 'ke', 'to', 'pe', 'la', 'su'][d.weekday()]} {d.day}.{d.month}."


def en_date(d: date) -> str:
    return f"{['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'][d.weekday()]} {d.day} " \
           f"{['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][d.month - 1]}"


def _new_session(c, plan_id: int, recipe_id: int, cook, slots, **cols) -> int:
    """A new session and its meals, inside the caller's transaction. cols: locked, holiday, scale, side_of."""
    names = ["plan_id", "recipe_id", "cook_date", *cols]
    sid = c.execute(f"INSERT INTO sessions({', '.join(names)}) VALUES({', '.join('?' * len(names))})",
                    (plan_id, recipe_id, cook, *cols.values())).lastrowid
    _set_slots(c, sid, slots, new=True)
    return sid


def _set_slots(c, sid: int, slots, new=False) -> None:
    """The meals a session covers, replacing the ones it had."""
    if not new:
        c.execute("DELETE FROM session_slots WHERE session_id=?", (sid,))
    c.executemany("INSERT INTO session_slots(session_id, date, meal) VALUES(?,?,?)", [(sid, d, m) for d, m in slots])


class Planner:
    def __init__(self, db: DB, store: Store, settings: Settings, rng: random.Random | None = None):
        self.db, self.store, self.settings = db, store, settings
        self.food = HolidayFood(db)
        self.rng = rng or random.Random()

    # ================================================================ the period
    def default_start(self) -> date:
        """The period to show first: the one we're in, or for a Friday shop on a Friday, the one starting tomorrow."""
        today = self.settings.today()
        if self.settings.values()["shop_day"] == "fri" and today.weekday() == 4:
            today += timedelta(days=1)
        return saturday_on_or_before(today)

    def frame(self, start: date, shop_day: str, *, days: list[dict] | None = None) -> dict:
        s = self.settings.values()
        n = 8 if shop_day == "sat" else 7
        days = days or self.settings.days(start, n)["days"]
        for i, d in enumerate(days):
            d["meals"] = ["lunch", "dinner"]
            if shop_day == "sat" and i == 0:
                d["meals"] = ["dinner"]          # Saturday lunch still comes from last week
            elif shop_day == "sat" and i == n - 1:
                d["meals"] = ["lunch"]           # next Saturday's dinner comes from the next shop
        shop = start if shop_day == "sat" else start - timedelta(days=1)
        fresh = s["perishable_days"]
        main_until = shop + timedelta(days=fresh)
        extra = None
        target = DAY_KEYS.index(s["extra_run_day"])
        for i in range(n):
            d = start + timedelta(days=i)
            if d.weekday() == target and d > main_until:
                extra = {"date": d.isoformat(), "until": (d + timedelta(days=fresh)).isoformat()}
                break
        return {"start": start.isoformat(), "end": (start + timedelta(days=n - 1)).isoformat(), "shop_day": shop_day,
                "shop_date": shop.isoformat(), "main_until": main_until.isoformat(), "extra_run": extra, "days": days}

    @staticmethod
    def slots_of(fr: dict) -> list[tuple[str, str]]:
        return [(d["date"], m) for d in fr["days"] for m in d["meals"]]

    # ================================================================ who eats
    def default_attendance(self, fr: dict, members: list[dict]) -> dict:
        """Who eats which meal, from each member's usual days in settings. Weekend days and
        holidays count everyone in."""
        lunch, away = {}, {}
        usual = lambda m, k, d: d["type"] == "weekend" or m[k][date.fromisoformat(d["date"]).weekday()] == "1"  # noqa: E731
        for m in members:
            mid = str(m["id"])
            lunch[mid] = [d["date"] for d in fr["days"] if "lunch" in d["meals"] and usual(m, "lunch_days", d)]
            out = [d["date"] for d in fr["days"] if "dinner" in d["meals"] and not usual(m, "dinner_days", d)]
            if out:
                away[mid] = out
        return {"lunch": lunch, "dinner_away": away, "out": []}

    def check_people(self, fr: dict, members: list[dict], attendance, guests) -> tuple[dict, dict]:
        if not isinstance(attendance, dict) or not isinstance(guests, dict):
            raise ValueError("Virheelliset tiedot / Invalid attendance")
        dates = {d["date"] for d in fr["days"]}
        ids = {str(m["id"]) for m in members}
        out = {}
        for part in ("lunch", "dinner_away"):
            v = attendance.get(part, {})
            if not isinstance(v, dict):
                raise ValueError(f"{part}: virheellinen / invalid")
            out[part] = {}
            for mid, ds in v.items():
                if str(mid) not in ids:
                    continue                     # removed from the family since
                if not isinstance(ds, list) or any(x not in dates for x in ds):
                    raise ValueError(f"{part}: päivä ei ole tällä jaksolla / a day outside this period")
                out[part][str(mid)] = sorted(set(ds))
        # meals the whole family eats out ("2027-01-22 dinner"): nothing is cooked or bought for them
        eat_out = attendance.get("out", [])
        meals = {f"{d['date']} {m}" for d in fr["days"] for m in d["meals"]}
        if not isinstance(eat_out, list) or any(x not in meals for x in eat_out):
            raise ValueError("Ulkona syöminen: ateria ei ole tällä jaksolla / Eating out: a meal outside this period")
        out["out"] = sorted(set(eat_out))
        g_out = {}
        for key, g in guests.items():
            day, _, meal = str(key).partition(" ")
            if day not in dates or meal not in MEALS or not isinstance(g, dict):
                raise ValueError("Vieraat: virheellinen ateria / Guests: invalid meal")
            a, k = g.get("adults", 0), g.get("kids", 0)
            if not all(isinstance(x, int) and not isinstance(x, bool) and 0 <= x <= MAX_GUESTS for x in (a, k)):
                raise ValueError(f"Vieraita 0–{MAX_GUESTS} / Guests 0–{MAX_GUESTS}")
            if a or k:
                g_out[f"{day} {meal}"] = {"adults": a, "kids": k}
        return out, g_out

    @staticmethod
    def _out(ctx, day: str, meal: str) -> bool:
        """The whole family eats this meal out."""
        return f"{day} {meal}" in ctx["attendance"].get("out", ())

    def _wanted(self, ctx, day: str, meal: str) -> bool:
        """Someone eats this meal at home: family or guests."""
        return not self._out(ctx, day, meal) and bool(self._eaters(ctx, day, meal) or ctx["guests"].get(f"{day} {meal}"))

    def _eaters(self, ctx, day: str, meal: str) -> list[dict]:
        """Family members eating a meal: lunch from the plan's answers (or the usual lunch days for
        someone added later), dinner and breakfast unless away."""
        att, out = ctx["attendance"], []
        if self._out(ctx, day, meal):
            return out
        for m in ctx["members"]:
            mid = str(m["id"])
            if meal == "lunch":
                home = att["lunch"].get(mid)
                if home is None:
                    d = ctx["day"][day]
                    here = d["type"] == "weekend" or m["lunch_days"][date.fromisoformat(day).weekday()] == "1"
                else:
                    here = day in home
            else:
                here = day not in att["dinner_away"].get(mid, [])
            if here:
                out.append(m)
        return out

    def _portions(self, ctx, day: str, meal: str, no_kids: bool) -> tuple[float, int, int]:
        """(portions, people, Piltti jars) for one meal."""
        total, people, piltti = 0.0, 0, 0
        if self._out(ctx, day, meal):
            return total, people, piltti            # eating out, guests too
        for m in self._eaters(ctx, day, meal):
            people += 1
            if no_kids and m["group"] in NO_KIDS_GROUPS:
                piltti += 1
            else:
                total += m["portion"]
        g = ctx["guests"].get(f"{day} {meal}", {})
        total += g.get("adults", 0) * 1.0 + g.get("kids", 0) * ctx["settings"]["portion_weights"]["child"]
        people += g.get("adults", 0) + g.get("kids", 0)
        return total, people, piltti

    # ================================================================ reading
    def _plan(self, plan_id) -> dict:
        rows = self.db.query("SELECT * FROM plans WHERE id=?", (_id(plan_id, "id"),))
        if not rows:
            raise ValueError("Suunnitelmaa ei löydy / Plan not found")
        p = rows[0]
        p["attendance"], p["guests"] = json.loads(p["attendance"]), json.loads(p["guests"])
        p["attendance"].setdefault("lunch", {})
        p["attendance"].setdefault("dinner_away", {})
        p["attendance"].setdefault("out", [])
        return p

    def draft(self, plan_id) -> dict:
        """The plan, for changing it. A confirmed week stays as it is until the confirmation is undone."""
        p = self._plan(plan_id)
        if p["status"] == "confirmed":
            raise ValueError("Viikko on vahvistettu: peru vahvistus ennen muutoksia / "
                             "The week is confirmed: undo the confirmation before changing it")
        return p

    def _sessions(self, plan_id: int) -> list[dict]:
        rows = self.db.query("SELECT id, recipe_id, cook_date, locked, scale, holiday, side_of, carried_from, "
                             "EXISTS (SELECT 1 FROM sessions y WHERE y.carried_from=sessions.id) AS moved "
                             "FROM sessions WHERE plan_id=? ORDER BY id", (plan_id,))
        slots = self.db.query("SELECT s.session_id, s.date, s.meal FROM session_slots s JOIN sessions x ON x.id=s.session_id "
                              "WHERE x.plan_id=?", (plan_id,))
        by = {}
        for s in slots:
            by.setdefault(s["session_id"], []).append((s["date"], s["meal"]))
        for r in rows:
            r["locked"], r["moved"] = bool(r["locked"]), bool(r["moved"])
            r["slots"] = sorted(by.get(r["id"], []), key=lambda x: (x[0], MEALS.index(x[1])))
        return rows

    def _context(self, p: dict) -> dict:
        """Everything the rules need about a plan, read once."""
        start = date.fromisoformat(p["start"])
        fr = self.frame(start, p["shop_day"])
        s = self.settings.values()
        recipes = {r["id"]: r for r in self.store.recipes()}
        since = (start - timedelta(days=7 * s["repeat_weeks"])).isoformat()
        history = {}
        for r in self.db.query("SELECT x.recipe_id, max(x.cook_date) AS last FROM sessions x JOIN plans p ON p.id=x.plan_id "
                               "WHERE p.status='confirmed' AND p.id<>? AND x.cook_date>=? AND x.cook_date<? "
                               "AND NOT EXISTS (SELECT 1 FROM sessions y WHERE y.carried_from=x.id) "
                               "GROUP BY x.recipe_id", (p["id"], since, p["start"])):
            history[r["recipe_id"]] = r["last"]
        hols = self.food.occurrences(start, date.fromisoformat(fr["end"]))
        festive: dict[str, set] = {}             # date → the holidays on that day
        for hol in hols:
            d, last = date.fromisoformat(hol["first"]), date.fromisoformat(hol["last"])
            while d <= last:
                festive.setdefault(d.isoformat(), set()).add(hol["key"])
                d += timedelta(days=1)
        ctx = {"plan": p, "frame": fr, "settings": s, "members": self.settings.members(), "recipes": recipes,
               "attendance": p["attendance"], "guests": p["guests"], "history": history,
               "day": {d["date"]: d for d in fr["days"]}, "sessions": self._sessions(p["id"]),
               "holidays": hols, "festive": festive}
        self._move_extra_run(ctx)
        return ctx

    def _move_extra_run(self, ctx):
        """When fresh food is cooked too late for both the main shop and the usual extra run day
        (a ham made the day before Christmas Eve), the extra run moves to a day that fits them all."""
        fr = ctx["frame"]
        cooks = sorted({x["cook_date"] for x in ctx["sessions"] if x["cook_date"] and x["cook_date"] > fr["main_until"]
                        and ctx["recipes"].get(x["recipe_id"], {}).get("perishable")})
        if not cooks or all(self._fresh_window(ctx, c) == "extra" for c in cooks):
            return
        fresh = ctx["settings"]["perishable_days"]
        d = date.fromisoformat(cooks[0])
        while d.isoformat() > fr["main_until"]:
            if (date.fromisoformat(cooks[-1]) - d).days <= fresh:
                fr["extra_run"] = {"date": d.isoformat(), "until": (d + timedelta(days=fresh)).isoformat(), "moved": True}
                return
            d -= timedelta(days=1)

    @staticmethod
    def _its_holiday(ctx, r: dict, day: str | None) -> bool:
        """Is the day one of the recipe's own holidays?"""
        return bool(day and r.get("holidays") and set(r["holidays"]) & ctx["festive"].get(day, set()))

    # ================================================================ the rules
    def _fresh_window(self, ctx, cook: str | None) -> str:
        """main | extra | late: which shopping trip a dish cooked that day gets its fresh food from."""
        fr = ctx["frame"]
        if cook is None or fr["shop_date"] <= cook <= fr["main_until"]:
            return "main"
        x = fr["extra_run"]
        if x and x["date"] <= cook <= x["until"]:
            return "extra"
        return "late"

    def check(self, ctx, r: dict, cook: str | None, slots: list[tuple[str, str]], session_id=None) -> dict:
        """The warnings for one recipe cooked on a day and covering some meals."""
        s, w = ctx["settings"], []
        meal_kind = r["category"] in ("food", "breakfast")
        window = self._fresh_window(ctx, cook) if r["perishable"] else "main"
        others = [x for x in ctx["sessions"] if x["id"] != session_id]
        # holiday food on its holiday skips the season and weekday/weekend rules
        festive = self._its_holiday(ctx, r, slots[0][0] if slots else cook) or self._its_holiday(ctx, r, cook)
        if r["category"] == "food":
            if r["season"] not in ("any", s["season_mode"]) and not festive:
                w.append(warn("season", "Talviruokaa kesätilassa" if r["season"] == "winter" else "Kesäruokaa talvitilassa",
                              "Winter food in summer mode" if r["season"] == "winter" else "Summer food in winter mode"))
            if cook and cook in ctx["day"] and r["day_type"] != "either" and ctx["day"][cook]["type"] != r["day_type"] \
                    and not festive:
                w.append(warn("day_type", "Viikonloppuruokaa arkipäivänä" if r["day_type"] == "weekend" else "Arkiruokaa viikonloppuna",
                              "Weekend food on a weekday" if r["day_type"] == "weekend" else "Weekday food at the weekend"))
            if r["not_for_kids"]:
                n = sum(1 for x in others if ctx["recipes"].get(x["recipe_id"], {}).get("not_for_kids"))
                if n >= s["kids_limit"]:
                    w.append(warn("kids", f"Jo {n} ei lapsille -ruokaa tällä jaksolla (raja {s['kids_limit']})",
                                  f"Already {n} not-for-kids meal(s) this period (limit {s['kids_limit']})"))
        if window == "late":
            w.append(warn("perishable", "Pilaantuu helposti: liian kauan kauppareissusta",
                          "Spoils easily: too long after a shopping trip"))
        side = r.get("dish") == "side"           # pasta or rice twice a week is fine
        if any(x["recipe_id"] == r["id"] for x in others) and r["category"] == "food" and not side:
            w.append(warn("in_plan", "On jo tällä viikolla", "Already on this week's menu"))
        elif r["id"] in ctx["history"] and r["category"] == "food" and not festive and not side:
            last = date.fromisoformat(ctx["history"][r["id"]])
            w.append(warn("repeat", f"Syötiin viimeksi {fi_date(last)}", f"Last cooked {en_date(last)}"))
        if meal_kind and cook:
            later = [d for d, m in slots if (d, m) != slots[0]] if slots else []
            if later and not r["reheats"]:
                w.append(warn("reheats", "Ei sovi tähteiksi", "Doesn't reheat well"))
            c = date.fromisoformat(cook)
            if any((date.fromisoformat(d) - c).days > r["keeps_days"] for d in later):
                w.append(warn("keeps", f"Säilyy vain {r['keeps_days']} pv", f"Keeps only {r['keeps_days']} days"))
        return {"warnings": w, "window": window}

    # ================================================================ the view
    def view_for(self, start: date) -> dict:
        s = self.settings.values()
        rows = self.db.query("SELECT id FROM plans WHERE start=?", (start.isoformat(),))
        members = self.settings.members()
        base = {"start": start.isoformat(), "today": self.settings.today().isoformat(),
                "prev": (start - timedelta(days=7)).isoformat(), "next": (start + timedelta(days=7)).isoformat(),
                "members": members, "season_mode": s["season_mode"], "kids_limit": s["kids_limit"]}
        if rows:
            return {**base, **self.view(rows[0]["id"])}
        fr = self.frame(start, s["shop_day"])
        return {**base, "frame": fr, "plan": None, "defaults": self.default_attendance(fr, members),
                "carry_options": self.carry_options(start)}

    def view(self, plan_id) -> dict:
        p = self._plan(plan_id)
        ctx = self._context(p)
        fr, s = ctx["frame"], ctx["settings"]
        cover: dict[tuple[str, str], list[int]] = {}
        sessions, piltti_total = [], 0
        extra_items: dict[int, dict] = {}
        for x in ctx["sessions"]:
            r = ctx["recipes"].get(x["recipe_id"])
            if not r:
                continue
            for sl in x["slots"]:
                cover.setdefault(sl, []).append(x["id"])
            chk = self.check(ctx, r, x["cook_date"], x["slots"], x["id"])
            if x["carried_from"] and r["perishable"]:
                chk["warnings"].append(warn("bought_earlier", "Ostettu viime viikolla: tee pian",
                                            "Bought last week: cook it soon"))
            no_kids = r["not_for_kids"]
            need, people, piltti = 0.0, 0, 0
            for d, m in x["slots"]:
                a, b, c = self._portions(ctx, d, m, no_kids)
                need, people, piltti = need + a, people + b, piltti + c
            if x["scale"]:
                scale = x["scale"]
            elif x["slots"]:
                scale = max(0.25, math.ceil(need / r["portions"] * 4 - 1e-9) / 4) if r["portions"] else 1
            else:
                scale = 1.0
            if s["piltti"]:
                piltti_total += piltti
            if r["perishable"] and chk["window"] == "extra":
                for g in self._perishables(r["id"]):
                    extra_items.setdefault(g["id"], {**g, "recipes": []})["recipes"].append(
                        {"fi": r["name_fi"], "en": r["name_en"]})
            sessions.append({
                "id": x["id"], "recipe_id": r["id"], "cook_date": x["cook_date"], "locked": x["locked"], "holiday": x["holiday"],
                "side_of": x["side_of"],
                # from last week, bought then (not on this week's grocery list); moved: not cooked, moved to the next week
                "carried": bool(x["carried_from"]), "moved": x["moved"],
                "needs_side": r["dish"] == "needs_side" and x["slots"] != [] and
                not any(y["side_of"] == x["id"] for y in ctx["sessions"]),
                "slots": [{"date": d, "meal": m} for d, m in x["slots"]], "scale": scale, "scale_set": bool(x["scale"]),
                "portions_needed": round(need, 2), "people": people, "piltti": piltti if s["piltti"] else 0,
                "window": chk["window"], "warnings": chk["warnings"],
                "recipe": {k: r[k] for k in ("name_fi", "name_en", "category", "portions", "perishable", "not_for_kids",
                                              "reheats", "keeps_days", "main_ingredient", "favourite", "day_type", "season",
                                              "cook_ahead", "cover", "dish")},
            })
        slots, warnings = [], []
        first = self.slots_of(fr)[0] if self.slots_of(fr) else None
        breakfasts = {sl for sl in cover if sl[1] == "breakfast"}
        for d in fr["days"]:
            meals = [m for m in MEALS if m in d["meals"] or (d["date"], m) in breakfasts]
            for m in meals:
                portions, people, _ = self._portions(ctx, d["date"], m, False)
                ids = cover.get((d["date"], m), [])
                info = {"date": d["date"], "meal": m, "portions": round(portions, 2), "people": people,
                        "eaters": [e["id"] for e in self._eaters(ctx, d["date"], m)],
                        "guests": ctx["guests"].get(f"{d['date']} {m}"), "sessions": ids,
                        "out": self._out(ctx, d["date"], m)}
                if not ids and people and m in ("lunch", "dinner"):
                    if m == "lunch" and (d["date"], m) == first:
                        info["from_last_week"] = True
                    else:
                        dd = date.fromisoformat(d["date"])
                        w = warn("lunch_uncovered" if m == "lunch" else "dinner_uncovered",
                                 f"{fi_date(dd)}: {'lounaalle ei ole tähteitä' if m == 'lunch' else 'päivällinen puuttuu'}",
                                 f"{en_date(dd)}: {'no leftovers for lunch' if m == 'lunch' else 'no dinner planned'}")
                        info["warning"] = w
                        warnings.append(w)
                slots.append(info)
        kids = sum(1 for x in sessions if x["recipe"]["not_for_kids"] and x["recipe"]["category"] == "food" and not x["side_of"])
        x = fr["extra_run"]
        return {
            "frame": fr,
            "plan": {"id": p["id"], "status": p["status"], "attendance": p["attendance"], "guests": p["guests"],
                     "sessions": sessions, "slots": slots, "warnings": warnings, "kids_count": kids,
                     "piltti": piltti_total,
                     "extra_run": {"date": x["date"], "items": list(extra_items.values())} if x and extra_items else None,
                     "holidays": self._holiday_view(ctx), "reminders": self._reminders(ctx)},
            # last week's dishes still to ask about, while this week is being planned
            "carry_options": self.carry_options(date.fromisoformat(p["start"]), ctx["recipes"])
            if p["status"] == "draft" else [],
            "defaults": self.default_attendance(fr, ctx["members"]),
        }

    # ================================================================ today's menu
    def menu(self, d0: date, n: int) -> dict:
        """What's eaten and cooked on each of n days from d0, from whichever plans cover them: for the
        Today page and for sahkovahti's front page."""
        d1 = d0 + timedelta(days=n - 1)
        rows = self.db.query("SELECT id FROM plans WHERE start BETWEEN ? AND ? ORDER BY start",
                             ((d0 - timedelta(days=8)).isoformat(), d1.isoformat()))
        days = {(d0 + timedelta(days=i)).isoformat(): {"date": (d0 + timedelta(days=i)).isoformat(), "meals": [], "cook": [],
                                                         "plan": None} for i in range(n)}
        for row in rows:
            v = self.view(row["id"])
            p = v["plan"]
            by = {x["id"]: x for x in p["sessions"]}
            for d in v["frame"]["days"]:
                if d["date"] in days:
                    days[d["date"]].update(plan={"id": p["id"], "status": p["status"], "start": v["frame"]["start"]},
                                           type=d["type"], why_fi=d["fi"], why_en=d["en"])
            for sl in p["slots"]:
                if sl["date"] not in days:
                    continue
                dishes = []
                for sid in sl["sessions"]:
                    x = by[sid]
                    first = x["slots"][0]
                    dishes.append({"recipe_id": x["recipe_id"], "fi": x["recipe"]["name_fi"], "en": x["recipe"]["name_en"],
                                   "leftovers": (first["date"], first["meal"]) != (sl["date"], sl["meal"]),
                                   "cook_date": x["cook_date"], "scale": x["scale"], "holiday": x["holiday"],
                                   "side": bool(x["side_of"]), "moved": x["moved"]})
                days[sl["date"]]["meals"].append({"meal": sl["meal"], "people": sl["people"], "dishes": dishes,
                                                  "from_last_week": sl.get("from_last_week", False), "out": sl["out"],
                                                  "missing": bool(sl.get("warning"))})
            for x in p["sessions"]:
                if x["cook_date"] in days:
                    first = x["slots"][0] if x["slots"] else None
                    days[x["cook_date"]]["cook"].append({
                        "recipe_id": x["recipe_id"], "fi": x["recipe"]["name_fi"], "en": x["recipe"]["name_en"],
                        "category": x["recipe"]["category"], "scale": x["scale"],
                        "for": first, "ahead": bool(first and first["date"] > x["cook_date"])})
        for d in days.values():
            d["meals"].sort(key=lambda m: MEALS.index(m["meal"]))
        return {"today": self.settings.today().isoformat(), "days": list(days.values())}

    # ================================================================ holiday food
    def _holiday_view(self, ctx) -> list[dict]:
        """Each holiday in the period, with every recipe labelled for it and whether it's in the plan."""
        out = []
        for hol in ctx["holidays"]:
            dishes = []
            for r in ctx["recipes"].values():
                mode = r["holidays"].get(hol["key"])
                if not mode:
                    continue
                sids = [x["id"] for x in ctx["sessions"] if x["recipe_id"] == r["id"] and x["holiday"] == hol["key"]]
                dishes.append({"recipe_id": r["id"], "fi": r["name_fi"], "en": r["name_en"], "category": r["category"],
                               "mode": mode, "sessions": sids, "fits": self._place(ctx, hol, r) is not None})
            dishes.sort(key=lambda x: (x["mode"] != "always", x["category"], (x["fi"] or x["en"]).lower()))
            out.append({"key": hol["key"], "fi": hol["fi"], "en": hol["en"], "first": hol["first"], "last": hol["last"],
                        "meals": [{"date": d, "meal": m} for d, m in hol["meals"]], "dishes": dishes})
        return out

    def _reminders(self, ctx) -> list[dict]:
        """"Order the ham 2 weeks before": shown from that many days before the holiday until it."""
        fr = ctx["frame"]
        start, end = date.fromisoformat(fr["start"]), date.fromisoformat(fr["end"])
        out = []
        for hol in self.food.occurrences(start, start + timedelta(days=130)):
            first = date.fromisoformat(hol["first"])
            for r in ctx["recipes"].values():
                if hol["key"] not in r["holidays"] or not r["order_days"] or not (r["order_fi"] or r["order_en"]):
                    continue
                by = first - timedelta(days=r["order_days"])
                if by <= end and first >= start:
                    out.append({"recipe_id": r["id"], "fi": r["name_fi"], "en": r["name_en"], "note_fi": r["order_fi"],
                                "note_en": r["order_en"], "by": by.isoformat(), "holiday_fi": hol["fi"],
                                "holiday_en": hol["en"], "date": hol["first"], "mode": r["holidays"][hol["key"]]})
        return sorted(out, key=lambda x: (x["by"], x["fi"]))

    def _place(self, ctx, hol: dict, r: dict) -> tuple[str | None, list] | None:
        """Where a holiday dish goes: (cooking day, meals). Food goes to the first lunch or dinner
        that is a holiday meal, a breakfast recipe to the holiday breakfast; reheating food also
        covers the holiday's later lunches and dinners while it keeps. Baking and drinks have no
        meal: they're made on the first day (or ahead). None: the holiday meal isn't in this period."""
        fr = ctx["frame"]
        days = [d["date"] for d in fr["days"]]
        open_slots = set(self.slots_of(fr))
        cat = r["category"]
        ahead = timedelta(days=r.get("cook_ahead") or 0)

        def cook_on(day: str) -> str:
            c = (date.fromisoformat(day) - ahead).isoformat()
            return max(c, days[0])                        # not before the period starts

        if cat in ("baked", "drink", "preserve"):
            day = hol["first"] if hol["first"] in days else (days[0] if hol["first"] < days[0] <= hol["last"] else None)
            return (cook_on(day), []) if day else None
        if cat == "breakfast":
            target = next(((d, m) for d, m in hol["meals"] if m == "breakfast" and d in days), None)
        else:
            target = next(((d, m) for d, m in hol["meals"] if m in ("lunch", "dinner") and (d, m) in open_slots), None)
        if not target:
            return None
        cook = cook_on(target[0])
        slots = [target]
        if cat == "food" and r["reheats"]:
            c = date.fromisoformat(cook)
            for d, m in self.slots_of(fr):
                if (d, MEALS.index(m)) > (target[0], MEALS.index(target[1])) and d <= hol["last"] \
                        and (date.fromisoformat(d) - c).days <= r["keeps_days"]:
                    slots.append((d, m))
        return cook, slots

    def _add_holiday_food(self, plan_id, only: str | None = None):
        """Every "always" dish of the period's holidays (not baking or drinks: those are offered)."""
        ctx = self._context(self._plan(plan_id))
        for hol in ctx["holidays"]:
            if only and hol["key"] != only:
                continue
            for r in ctx["recipes"].values():
                if r["holidays"].get(hol["key"]) != "always" or r["category"] not in ("food", "breakfast"):
                    continue
                if any(x["recipe_id"] == r["id"] and x["holiday"] == hol["key"] for x in ctx["sessions"]):
                    continue
                place = self._place(ctx, hol, r)
                if place:
                    self._insert_holiday(plan_id, r["id"], hol["key"], *place)

    def _insert_holiday(self, plan_id, recipe_id, key, cook, slots) -> int:
        with self.db.tx() as c:
            return _new_session(c, plan_id, recipe_id, cook, slots, locked=1, holiday=key)

    def holiday_dish(self, body: dict) -> dict:
        """Tick a holiday dish on or off: {"plan_id", "holiday", "recipe_id", "on"}."""
        p = self.draft(body.get("plan_id"))
        ctx = self._context(p)
        hol = next((x for x in ctx["holidays"] if x["key"] == body.get("holiday")), None)
        if not hol:
            raise ValueError("Juhla ei ole tällä jaksolla / The holiday isn't in this period")
        r = ctx["recipes"].get(_id(body.get("recipe_id"), "recipe_id"))
        if not r:
            raise ValueError("Reseptiä ei löydy / Recipe not found")
        have = [x["id"] for x in ctx["sessions"] if x["recipe_id"] == r["id"] and x["holiday"] == hol["key"]]
        if body.get("on"):
            if not have:
                place = self._place(ctx, hol, r)
                if not place:
                    raise ValueError("Juhla-ateria ei ole tällä jaksolla / The holiday meal isn't in this period")
                self._insert_holiday(p["id"], r["id"], hol["key"], *place)
        elif have:
            with self.db.tx() as c:
                c.executemany("DELETE FROM sessions WHERE id=?", [(i,) for i in have])
        return self.view(p["id"])

    def _perishables(self, recipe_id: int) -> list[dict]:
        return self.db.query("SELECT DISTINCT g.id, g.name_fi AS fi, g.name_en AS en FROM recipe_items i "
                             "JOIN ingredients g ON g.id=i.ingredient_id WHERE i.recipe_id=? AND g.perishable AND NOT g.pantry",
                             (recipe_id,))

    # ================================================================ making and changing a plan
    def create(self, body: dict) -> dict:
        start = _date(body.get("start"), "start")
        if start.weekday() != 5:
            raise ValueError("Jakso alkaa lauantaina / A period starts on a Saturday")
        if self.db.query("SELECT 1 FROM plans WHERE start=?", (start.isoformat(),)):
            raise ValueError("Tälle jaksolle on jo suunnitelma / This period already has a plan")
        shop_day = self.settings.values()["shop_day"]
        fr = self.frame(start, shop_day)
        members = self.settings.members()
        att, guests = self.check_people(fr, members, body.get("attendance") or self.default_attendance(fr, members),
                                        body.get("guests") or {})
        with self.db.tx() as c:
            plan_id = c.execute("INSERT INTO plans(start, shop_day, attendance, guests) VALUES(?,?,?,?)",
                                (start.isoformat(), shop_day, json.dumps(att), json.dumps(guests))).lastrowid
        self._add_holiday_food(plan_id)
        self._place_carried(plan_id, body.get("carry") or [])     # bought already: cooked first
        self._place_specials(plan_id, body.get("specials") or [])
        if body.get("suggest", True):
            self.suggest(plan_id)
        return self.view(plan_id)

    def add_specials(self, body: dict) -> dict:
        """Special food added to a plan that exists: it takes a dinner, replacing a suggestion there."""
        p = self.draft(body.get("id"))
        self._place_specials(p["id"], body.get("specials") or [])
        self._fill_dinners(p)                 # a dinner a replaced two-day dish leaves free gets a dish
        self._fill_lunches(p["id"])
        return self.view(p["id"])

    def _place_specials(self, plan_id: int, specials) -> None:
        """Special food we have this week (moose, reindeer…): each on the dinner chosen for it, or on
        the dinner where it fits best. It is locked, so suggesting the rest of the week keeps it."""
        if not isinstance(specials, list) or len(specials) > 14:
            raise ValueError("specials: virheellinen / invalid")
        for sp in specials:
            if not isinstance(sp, dict):
                raise ValueError("specials: virheellinen / invalid")
            ctx = self._context(self._plan(plan_id))
            r = ctx["recipes"].get(_id(sp.get("recipe_id"), "recipe_id"))
            if not r or r["category"] != "food" or r["dish"] == "side":
                raise ValueError("Valitse ruokaresepti / Choose a food recipe")
            all_slots = self.slots_of(ctx["frame"])
            fixed = {sl for x in ctx["sessions"] if x["locked"] or x["holiday"] or
                     ctx["recipes"].get(x["recipe_id"], {}).get("category") != "food" for sl in x["slots"]}
            covered = {sl for x in ctx["sessions"] for sl in x["slots"]}
            dinners = [d for d, m in all_slots if m == "dinner" and (d, m) not in fixed and self._wanted(ctx, d, m)]
            want = sp.get("date") or None
            if want is not None:
                if want not in {d for d, m in all_slots if m == "dinner"}:
                    raise ValueError("Päivällinen ei ole tällä jaksolla / That dinner is not in this period")
                if want not in dinners:
                    raise ValueError("Sille päivälliselle on jo valittu ruoka / That dinner is already chosen")
                day = want
            else:
                if not dinners:
                    raise ValueError("Ei vapaata päivällistä / No free dinner left")
                long = (r["prep_min"] or 0) + (r["cook_min"] or 0) > 60

                def rank(d):
                    chk = self.check(ctx, r, d, [(d, "dinner")])
                    bad = [w for w in chk["warnings"] if w["code"] not in ("repeat", "in_plan")]
                    return (len(bad), (d, "dinner") in covered,
                            long and ctx["day"][d]["type"] != "weekend", self.rng.random())
                day = min(dinners, key=rank)
            self._put_dinner(plan_id, ctx, r, day, fixed)

    def _put_dinner(self, plan_id: int, ctx, r: dict, day: str, fixed: set, carried_from: int | None = None) -> int:
        """A locked dish on a dinner (special food, or one moved from last week), with its leftovers.
        A suggestion cooked for that dinner gives way; one cooked earlier, whose second day it was,
        just ends the day before."""
        all_slots = self.slots_of(ctx["frame"])
        on = [x for x in ctx["sessions"] if (day, "dinner") in x["slots"]]
        old = [x["id"] for x in on if x["slots"][0] == (day, "dinner")]
        cut = [x["id"] for x in on if x["slots"][0] != (day, "dinner")]
        slots = [(day, "dinner")]
        nxt = (date.fromisoformat(day) + timedelta(days=1)).isoformat()
        if (nxt, "lunch") in all_slots and (nxt, "lunch") not in fixed and self._eaters(ctx, nxt, "lunch") \
                and r["reheats"] and r["keeps_days"] >= 1:
            slots.append((nxt, "lunch"))
        gone = set(old) | {x["id"] for x in ctx["sessions"] if x["side_of"] in old}
        left = {sl for x in ctx["sessions"] if x["id"] not in gone for sl in x["slots"]}
        if self.two_day(r) and self._free_dinner(ctx, nxt, all_slots, left):
            slots.append((nxt, "dinner"))   # it lasts two days, like a suggestion would
        with self.db.tx() as c:
            if old:
                c.execute(f"DELETE FROM sessions WHERE id IN ({','.join('?' * len(old))})", old)
            for x in cut:                   # its lunch that day is still eaten from it
                c.execute("DELETE FROM session_slots WHERE session_id=? AND (date>? OR (date=? AND meal='dinner'))",
                          (x, day, day))
            if len(slots) > 1:              # its leftovers take the next lunch from a suggestion's
                c.execute("DELETE FROM session_slots WHERE date=? AND meal='lunch' AND session_id IN "
                          "(SELECT id FROM sessions WHERE plan_id=? AND locked=0 AND holiday IS NULL)", (nxt, plan_id))
            sid = _new_session(c, plan_id, r["id"], day, slots, locked=1, carried_from=carried_from)
        self._tidy_sides(plan_id, add_for=[sid])
        return sid

    # ---------------- dishes we didn't cook last week ----------------
    def _last_week(self, start: date) -> dict | None:
        rows = self.db.query("SELECT id FROM plans WHERE start=? AND status='confirmed'",
                             ((start - timedelta(days=7)).isoformat(),))
        return self._plan(rows[0]["id"]) if rows else None

    def carry_options(self, start: date, recipes: dict | None = None) -> list[dict]:
        """Last week's dishes, to ask whether they were cooked: one that wasn't moves to this week.
        Only the mains (their sides come along), and not those moved already."""
        prev = self._last_week(start)
        if not prev:
            return []
        recipes = recipes or {r["id"]: r for r in self.store.recipes()}
        xs = self._sessions(prev["id"])
        out = []
        for x in xs:
            r = recipes.get(x["recipe_id"])
            if not r or r["category"] != "food" or x["side_of"] or not x["slots"] or x["moved"]:
                continue
            sides = [recipes[y["recipe_id"]] for y in xs if y["side_of"] == x["id"] and y["recipe_id"] in recipes]
            out.append({"id": x["id"], "recipe_id": r["id"], "fi": r["name_fi"], "en": r["name_en"], "cover": r.get("cover"),
                        "cook_date": x["cook_date"], "sides": [{"fi": s["name_fi"], "en": s["name_en"]} for s in sides]})
        return sorted(out, key=lambda o: (o["cook_date"] or "", o["id"]))

    def _place_carried(self, plan_id: int, ids) -> None:
        """Last week's uncooked dishes onto this week's first free dinners (the food is bought and
        waiting), with their sides. Locked; left off the grocery list."""
        if not isinstance(ids, list) or len(ids) > 30:
            raise ValueError("carry: virheellinen / invalid")
        p = self._plan(plan_id)
        allowed = {o["id"] for o in self.carry_options(date.fromisoformat(p["start"]))}
        for raw in ids:
            old_id = _id(raw, "carry")
            if old_id not in allowed:
                raise ValueError("Tätä ruokaa ei voi siirtää / That dish can't be moved")
            old = self.db.query("SELECT id, recipe_id, scale FROM sessions WHERE id=?", (old_id,))[0]
            ctx = self._context(p)
            r = ctx["recipes"][old["recipe_id"]]
            all_slots = self.slots_of(ctx["frame"])
            fixed = {sl for x in ctx["sessions"] if x["locked"] or x["holiday"] or
                     ctx["recipes"].get(x["recipe_id"], {}).get("category") != "food" for sl in x["slots"]}
            covered = {sl for x in ctx["sessions"] for sl in x["slots"]}
            dinners = [d for d, m in all_slots if m == "dinner" and (d, m) not in fixed and self._wanted(ctx, d, m)]
            if not dinners:
                raise ValueError("Ei vapaata päivällistä / No free dinner left")
            day = min(dinners, key=lambda d: ((d, "dinner") in covered, d))   # the first free one
            sid = self._put_dinner(plan_id, ctx, r, day, fixed, carried_from=old_id)
            # its sides were bought too: the same ones come along (instead of a new suggestion)
            sides = self.db.query("SELECT id, recipe_id, scale FROM sessions WHERE side_of=?", (old_id,))
            if sides:
                with self.db.tx() as c:
                    c.execute("DELETE FROM sessions WHERE side_of=?", (sid,))
                    for y in sides:
                        _new_session(c, plan_id, y["recipe_id"], day, [], locked=1, scale=y["scale"],
                                     side_of=sid, carried_from=y["id"])
                self._tidy_sides(plan_id)

    def carry(self, body: dict) -> dict:
        """Last week's uncooked dishes added to a plan that exists already."""
        p = self.draft(body.get("id"))
        self._place_carried(p["id"], body.get("sessions") or [])
        self._fill_dinners(p)
        self._fill_lunches(p["id"])
        return self.view(p["id"])

    def delete(self, plan_id) -> dict:
        p = self.draft(plan_id)
        with self.db.tx() as c:
            c.execute("DELETE FROM plans WHERE id=?", (p["id"],))
        return self.view_for(date.fromisoformat(p["start"]))

    def set_people(self, body: dict) -> dict:
        p = self.draft(body.get("id"))
        fr = self.frame(date.fromisoformat(p["start"]), p["shop_day"])
        att, guests = self.check_people(fr, self.settings.members(), body.get("attendance"), body.get("guests") or {})
        self._touch(p["id"], attendance=json.dumps(att), guests=json.dumps(guests))
        # meals now eaten out: a suggestion cooked for one goes, and no leftovers are eaten then
        out = {tuple(x.split(" ")) for x in att["out"]}
        if out:
            with self.db.tx() as c:
                for x in self._sessions(p["id"]):
                    if x["slots"] and x["slots"][0] in out and not x["locked"] and not x["holiday"] and not x["side_of"]:
                        c.execute("DELETE FROM sessions WHERE id=?", (x["id"],))
                    elif x["slots"] and x["slots"][0] not in out:
                        for d, m in set(x["slots"]) & out:
                            c.execute("DELETE FROM session_slots WHERE session_id=? AND date=? AND meal=?", (x["id"], d, m))
            self._tidy_sides(p["id"])
        self._fill_lunches(p["id"])    # lunches someone is now home for get leftovers where they can
        return self.view(p["id"])

    def set_status(self, body: dict) -> dict:
        p = self._plan(body.get("id"))
        self._touch(p["id"], status="confirmed" if body.get("confirmed") else "draft")
        return self.view(p["id"])

    def set_day(self, body: dict) -> dict:
        p = self.draft(body.get("plan_id"))
        day = _date(body.get("date")).isoformat()
        if day not in {d["date"] for d in self.frame(date.fromisoformat(p["start"]), p["shop_day"])["days"]}:
            raise ValueError("Päivä ei ole tällä jaksolla / A day outside this period")
        kind = body.get("type")
        with self.db.tx() as c:
            if kind is None:
                c.execute("DELETE FROM day_overrides WHERE date=?", (day,))
            elif kind in ("weekday", "weekend"):
                c.execute("INSERT INTO day_overrides(date, type) VALUES(?,?) ON CONFLICT(date) DO UPDATE SET type=excluded.type",
                          (day, kind))
            else:
                raise ValueError("type: weekday | weekend | null")
        return self.view(p["id"])

    def _touch(self, plan_id: int, **cols):
        sets = "".join(f"{k}=?, " for k in cols)
        with self.db.tx() as c:
            c.execute(f"UPDATE plans SET {sets}updated=datetime('now') WHERE id=?", (*cols.values(), plan_id))

    # ---------------- sessions ----------------
    def save_session(self, body: dict) -> dict:
        """Add a session or change one: the recipe, the day, which meals it covers, locked, scale.
        A dish chosen by hand is locked, so suggesting again keeps it."""
        if not isinstance(body, dict):
            raise ValueError("Virheellinen / Invalid")
        sid = _id(body["id"], "id") if body.get("id") else None
        side_of = old_recipe = None
        if sid:
            rows = self.db.query("SELECT plan_id, side_of, recipe_id FROM sessions WHERE id=?", (sid,))
            if not rows:
                raise ValueError("Ateriaa ei löydy / Session not found")
            plan_id, side_of, old_recipe = rows[0]["plan_id"], rows[0]["side_of"], rows[0]["recipe_id"]
        else:
            plan_id = _id(body.get("plan_id"), "plan_id")
            if body.get("side_of"):              # a side dish chosen for a main
                side_of = _id(body["side_of"], "side_of")
                if not self.db.query("SELECT 1 FROM sessions WHERE id=? AND plan_id=? AND side_of IS NULL", (side_of, plan_id)):
                    raise ValueError("Pääruokaa ei löydy / Main dish not found")
        p = self.draft(plan_id)
        ctx = self._context(p)
        r = ctx["recipes"].get(_id(body.get("recipe_id"), "recipe_id"))
        if not r:
            raise ValueError("Reseptiä ei löydy / Recipe not found")
        dates = {d["date"] for d in ctx["frame"]["days"]}
        raw = body.get("slots") or []
        if not isinstance(raw, list):
            raise ValueError("slots: lista / a list")
        slots = []
        for sl in raw:
            d, m = (sl.get("date"), sl.get("meal")) if isinstance(sl, dict) else (None, None)
            if d not in dates or m not in MEALS:
                raise ValueError("Ateria ei ole tällä jaksolla / A meal outside this period")
            slots.append((d, m))
        slots = sorted(set(slots), key=lambda x: (x[0], MEALS.index(x[1])))
        if side_of:                              # cooked and eaten with its main
            main = next(x for x in ctx["sessions"] if x["id"] == side_of)
            if r["category"] != "food":
                raise ValueError("Lisukkeen pitää olla ruokaa / A side dish must be food")
            slots, body = list(main["slots"]), {**body, "cook_date": main["cook_date"]}
        if r["category"] in ("food", "breakfast") and not slots:
            raise ValueError("Valitse ateria / Choose a meal")
        cook = body.get("cook_date") or (slots[0][0] if slots else None)
        if cook is not None and cook not in dates:
            raise ValueError("Päivä ei ole tällä jaksolla / A day outside this period")
        if slots and cook > slots[0][0]:
            raise ValueError("Ruoka tehdään ennen kuin se syödään / Cook before eating")
        scale = body.get("scale")
        if scale in ("", None):
            scale = None
        else:
            try:
                # "1", "1,5", "2x", "×2" all mean the same kind of thing
                scale = float(str(scale).replace(",", ".").strip().strip("xX×*").strip())
            except ValueError:
                raise ValueError("Määrä: luku / Amount: a number") from None
            if not 0.1 <= scale <= 20:
                raise ValueError("Määrä 0,1–20 / Amount 0.1–20")
        locked = bool(body.get("locked", True))
        new = not sid
        with self.db.tx() as c:
            if sid:
                c.execute("UPDATE sessions SET recipe_id=?, cook_date=?, locked=?, scale=? WHERE id=?",
                          (r["id"], cook, int(locked), scale, sid))
                _set_slots(c, sid, slots)
            else:
                sid = _new_session(c, plan_id, r["id"], cook, slots, locked=int(locked), scale=scale, side_of=side_of)
        if new and r["category"] == "food" and not side_of:
            self._fill_lunches(plan_id, back_days=(1,), only=sid)   # a new dinner feeds the next day's lunch
        if not new and not side_of and old_recipe != r["id"]:
            self._drop_sides(sid)
        # its side dish follows (or goes, or a new main that needs one gets one, unless the page asks
        # which side we want: ask_side)
        self._tidy_sides(plan_id, add_for=[] if side_of or body.get("ask_side") else [sid])
        return self.view(plan_id)

    def delete_session(self, body: dict) -> dict:
        sid = _id(body.get("id"), "id")
        rows = self.db.query("SELECT plan_id FROM sessions WHERE id=?", (sid,))
        if not rows:
            raise ValueError("Ateriaa ei löydy / Session not found")
        self.draft(rows[0]["plan_id"])
        with self.db.tx() as c:
            c.execute("DELETE FROM sessions WHERE id=?", (sid,))
        return self.view(rows[0]["plan_id"])

    def lock_session(self, body: dict) -> dict:
        sid = _id(body.get("id"), "id")
        rows = self.db.query("SELECT plan_id FROM sessions WHERE id=?", (sid,))
        if not rows:
            raise ValueError("Ateriaa ei löydy / Session not found")
        self.draft(rows[0]["plan_id"])
        with self.db.tx() as c:
            c.execute("UPDATE sessions SET locked=? WHERE id=?", (int(bool(body.get("locked"))), sid))
        return self.view(rows[0]["plan_id"])

    def swap_session(self, body: dict) -> dict:
        """Another suggestion for the same meals."""
        sid = _id(body.get("id"), "id")
        rows = self.db.query("SELECT plan_id, recipe_id FROM sessions WHERE id=?", (sid,))
        if not rows:
            raise ValueError("Ateriaa ei löydy / Session not found")
        plan_id, old = rows[0]["plan_id"], rows[0]["recipe_id"]
        ctx = self._context(self.draft(plan_id))
        x = next(s for s in ctx["sessions"] if s["id"] == sid)
        if not x["slots"] or ctx["recipes"][old]["category"] != "food":
            raise ValueError("Vain ruoat voi vaihtaa / Only meals can be swapped")
        ctx["sessions"] = [s for s in ctx["sessions"] if s["id"] != sid]
        # a dish that lasts two days is swapped for another that does, when there is one
        two = sum(1 for _, m in x["slots"] if m == "dinner") > 1 and not x["side_of"]
        pick = (two and self._pick(ctx, x["slots"][0][0], x["slots"], exclude={old}, two_day=True)) or \
            self._pick(ctx, x["slots"][0][0], x["slots"], exclude={old}, side=bool(x["side_of"]))
        if not pick:
            raise ValueError("Ei muita sopivia reseptejä / No other recipes fit")
        with self.db.tx() as c:
            c.execute("UPDATE sessions SET recipe_id=?, scale=NULL, locked=0 WHERE id=?", (pick["id"], sid))
        if not x["side_of"]:
            self._drop_sides(sid)
            self._tidy_sides(plan_id, add_for=[sid])     # the new main may need a side, or not
        return self.view(plan_id)

    def move_cooking(self, body: dict) -> dict:
        """A dish cooked one meal earlier or later (dir -1 / +1; lunches and dinners in order, across days). Its
        leftovers stay where they are: moved later, the meal it leaves is left empty to fill by hand, and leftovers
        before the new cooking meal go; moved earlier, the meal it was cooked on gets its leftovers. Another dish's
        leftovers on the new meal leave it (extra leftovers we sort out ourselves); a meal where another dish is
        cooked can't be taken. The dish is locked, so suggesting again keeps it; its sides follow."""
        if not isinstance(body, dict):
            raise ValueError("Virheellinen / Invalid")
        sid = _id(body.get("id"), "id")
        rows = self.db.query("SELECT plan_id FROM sessions WHERE id=?", (sid,))
        if not rows:
            raise ValueError("Ateriaa ei löydy / Session not found")
        p = self.draft(rows[0]["plan_id"])
        ctx = self._context(p)
        x = next(s for s in ctx["sessions"] if s["id"] == sid)
        order = [sl for sl in self.slots_of(ctx["frame"]) if sl[1] != "breakfast"]
        if x["side_of"] or not x["slots"] or x["slots"][0] not in order:
            raise ValueError("Vain lounaan tai päivällisen ruoan voi siirtää / Only a lunch or dinner dish can be moved")
        if body.get("dir") not in (-1, 1):
            raise ValueError("dir: -1 | 1")
        first = x["slots"][0]
        i = order.index(first) + body["dir"]
        if not 0 <= i < len(order):
            raise ValueError("Jakson ensimmäinen tai viimeinen ateria / The first or last meal of the period")
        new = order[i]
        key = lambda s: (s[0], MEALS.index(s[1]))                         # noqa: E731
        others = [y for y in ctx["sessions"] if y["id"] != sid and not y["side_of"] and y["slots"]]
        if any(y["slots"][0] == new for y in others):
            raise ValueError("Sillä aterialla tehdään jo toista ruokaa / Another dish is cooked on that meal")
        slots = [new] + [s for s in x["slots"] if key(s) > key(new)]
        cook = x["cook_date"]
        if cook is None or cook == first[0] or cook > new[0]:
            cook = new[0]                            # cooked on its new meal, unless made days ahead
        with self.db.tx() as c:
            c.execute("UPDATE sessions SET cook_date=?, locked=1 WHERE id=?", (cook, sid))
            _set_slots(c, sid, slots)
            for y in others:
                if new in y["slots"]:                # their leftovers aren't eaten on that meal any more
                    _set_slots(c, y["id"], [s for s in y["slots"] if s != new])
        self._tidy_sides(p["id"])
        return self.view(p["id"])

    def candidates(self, q: dict) -> dict:
        """Recipes for the picker, each with what it would break if chosen for that meal."""
        p = self._plan(q.get("plan"))
        ctx = self._context(p)
        sid = int(q["session"]) if q.get("session") else None
        day = q.get("date") or None
        meal = q.get("meal") or None
        slots = [(day, meal)] if day and meal else []
        if sid:
            x = next((s for s in ctx["sessions"] if s["id"] == sid), None)
            if x and x["slots"]:
                slots = x["slots"]
        cook = slots[0][0] if slots else day
        out = []
        for r in ctx["recipes"].values():
            chk = self.check(ctx, r, cook, slots, sid)
            out.append({"id": r["id"], "warnings": chk["warnings"], "window": chk["window"]})
        return {"candidates": out}

    # ================================================================ suggesting
    def suggest(self, plan_id) -> dict:
        """Fill the week again: unlocked meals are replaced, locked ones and everything added by hand
        (breakfasts, baking, drinks, preserving) stay."""
        p = self.draft(plan_id)
        with self.db.tx() as c:
            # a side dish stays with a main that stays (its own side_of cascade takes the others)
            c.execute("DELETE FROM sessions WHERE plan_id=? AND locked=0 AND holiday IS NULL AND recipe_id IN "
                      "(SELECT id FROM recipes WHERE category='food') AND (side_of IS NULL OR side_of NOT IN "
                      "(SELECT id FROM sessions WHERE plan_id=? AND (locked=1 OR holiday IS NOT NULL)))", (p["id"], p["id"]))
        self._fill_dinners(p)
        self._fill_lunches(p["id"])
        # mains kept from before (locked, chosen by hand, special food) that need a side and have none
        self._tidy_sides(p["id"], add_for=[x["id"] for x in self._sessions(p["id"]) if not x["side_of"]])
        return self.view(p["id"])

    def _fill_dinners(self, p: dict) -> None:
        """A suggestion for every free dinner someone eats, cooked for two days when a dish fits."""
        ctx = self._context(p)
        covered = {sl for x in ctx["sessions"] for sl in x["slots"]}
        all_slots = self.slots_of(ctx["frame"])
        for i, (day, meal) in enumerate(all_slots):
            if meal != "dinner" or (day, meal) in covered or not self._wanted(ctx, day, meal):
                continue
            nxt = (date.fromisoformat(day) + timedelta(days=1)).isoformat()
            want = [(day, "dinner")]
            if (nxt, "lunch") in all_slots and (nxt, "lunch") not in covered and self._eaters(ctx, nxt, "lunch"):
                want.append((nxt, "lunch"))
            # cooked for two days when a dish fits: also the next day's dinner (and, through the
            # leftover lunches, the lunch after that), so there's a cooking day only every other day
            r = None
            if self._free_dinner(ctx, nxt, all_slots, covered):
                r = self._pick(ctx, day, want + [(nxt, "dinner")], two_day=True)
                if r:
                    want = want + [(nxt, "dinner")]
            r = r or self._pick(ctx, day, want)
            if not r:
                continue
            ok = [sl for sl in want if sl[1] == "dinner" or (r["reheats"] and r["keeps_days"] >= 1)]
            sid = self._insert(p["id"], r["id"], day, ok)
            x = {"id": sid, "recipe_id": r["id"], "cook_date": day, "locked": False, "scale": None, "holiday": None,
                 "side_of": None, "slots": ok}
            ctx["sessions"].append(x)
            if r["dish"] == "needs_side":
                self._add_side(ctx, x)
            covered.update(ok)

    def _free_dinner(self, ctx, day: str, all_slots, covered) -> bool:
        """A dinner in the period with nothing on it yet and someone eating it."""
        return (day, "dinner") in all_slots and (day, "dinner") not in covered and self._wanted(ctx, day, "dinner")

    @staticmethod
    def two_day(r: dict) -> bool:
        """Good for two days: reheats well and keeps at least TWO_DAY_KEEPS days."""
        return r["category"] == "food" and r["dish"] != "side" and bool(r["reheats"]) and r["keeps_days"] >= TWO_DAY_KEEPS

    def extend_session(self, body: dict) -> dict:
        """＋1 day: a dish covers the next day's lunch and dinner too (and the lunch after, if it keeps)."""
        sid = _id(body.get("id"), "id")
        rows = self.db.query("SELECT plan_id FROM sessions WHERE id=? AND side_of IS NULL", (sid,))
        if not rows:
            raise ValueError("Ateriaa ei löydy / Session not found")
        ctx = self._context(self.draft(rows[0]["plan_id"]))
        x = next(s for s in ctx["sessions"] if s["id"] == sid)
        dinners = [d for d, m in x["slots"] if m == "dinner"]
        if not dinners or ctx["recipes"][x["recipe_id"]]["category"] != "food":
            raise ValueError("Vain päivällisen voi jatkaa / Only a dinner can go on to the next day")
        all_slots = self.slots_of(ctx["frame"])
        covered = {sl for s in ctx["sessions"] for sl in s["slots"]}
        nxt = (date.fromisoformat(max(dinners)) + timedelta(days=1)).isoformat()
        if (nxt, "dinner") not in all_slots or (nxt, "dinner") in covered or self._out(ctx, nxt, "dinner"):
            raise ValueError("Seuraavan päivän päivällinen ei ole vapaana / The next day's dinner isn't free")
        add = [(nxt, "dinner")]
        if (nxt, "lunch") in all_slots and (nxt, "lunch") not in covered and self._eaters(ctx, nxt, "lunch"):
            add.insert(0, (nxt, "lunch"))
        with self.db.tx() as c:
            c.executemany("INSERT OR IGNORE INTO session_slots(session_id, date, meal) VALUES(?,?,?)",
                          [(sid, d, m) for d, m in add])
        self._fill_lunches(rows[0]["plan_id"], only=sid)   # the lunch after, from the same pot if it keeps
        self._tidy_sides(rows[0]["plan_id"])
        return self.view(rows[0]["plan_id"])

    def _insert(self, plan_id, recipe_id, cook, slots) -> int:
        with self.db.tx() as c:
            return _new_session(c, plan_id, recipe_id, cook, slots)

    def _fill_lunches(self, plan_id, back_days=(1, 2), only=None):
        """Every lunch someone is home for gets leftovers from the dinner before, or the one before
        that, when those keep and reheat. only: just from this session."""
        ctx = self._context(self._plan(plan_id))
        all_slots = self.slots_of(ctx["frame"])
        covered = {sl for x in ctx["sessions"] for sl in x["slots"]}
        first = all_slots[0] if all_slots else None
        adds = []
        for day, meal in all_slots:
            if meal != "lunch" or (day, meal) in covered or (day, meal) == first or not self._eaters(ctx, day, meal):
                continue
            d = date.fromisoformat(day)
            for back in back_days:
                prev = (d - timedelta(days=back)).isoformat()
                # the dish whose dinner that was (cooked that day, or ahead of time for a holiday)
                x = next((s for s in ctx["sessions"] if s["slots"] and s["slots"][0] == (prev, "dinner") and s["cook_date"]
                          and not s["side_of"] and (only is None or s["id"] == only)), None)
                r = ctx["recipes"].get(x["recipe_id"]) if x else None
                if r and r["category"] == "food" and r["reheats"] and \
                        r["keeps_days"] >= (d - date.fromisoformat(x["cook_date"])).days:
                    adds.append((x["id"], day, "lunch"))
                    x["slots"].append((day, "lunch"))
                    covered.add((day, "lunch"))
                    break
        if adds:
            with self.db.tx() as c:
                c.executemany("INSERT OR IGNORE INTO session_slots(session_id, date, meal) VALUES(?,?,?)", adds)
            self._tidy_sides(plan_id)          # the side dishes come along to lunch

    # ---------------- side dishes ----------------
    def _add_side(self, ctx, main: dict, exclude=frozenset()) -> dict | None:
        """A side dish for a main that needs one, cooked with it and eaten at the same meals."""
        cook = main["cook_date"] or (main["slots"][0][0] if main["slots"] else None)
        if not cook or not main["slots"]:
            return None
        r = self._pick(ctx, cook, main["slots"], exclude=exclude, side=True)
        if not r:
            return None
        with self.db.tx() as c:
            sid = _new_session(c, ctx["plan"]["id"], r["id"], main["cook_date"], main["slots"], side_of=main["id"])
        x = {"id": sid, "recipe_id": r["id"], "cook_date": main["cook_date"], "locked": False, "scale": None,
             "holiday": None, "side_of": main["id"], "slots": list(main["slots"])}
        ctx["sessions"].append(x)
        return x

    def _drop_sides(self, main_id: int) -> None:
        """The main became another dish that doesn't need a side: its sides were chosen for the old one."""
        needs = self.db.query("SELECT 1 FROM sessions s JOIN recipes r ON r.id=s.recipe_id "
                              "WHERE s.id=? AND r.dish='needs_side'", (main_id,))
        if not needs:
            with self.db.tx() as c:
                c.execute("DELETE FROM sessions WHERE side_of=?", (main_id,))

    def _tidy_sides(self, plan_id: int, add_for=()) -> None:
        """Side dishes follow their main: the same cooking day and meals. Any main can have sides added
        by hand (several for a holiday dinner); the mains in add_for that need one and have none get one."""
        ctx = self._context(self._plan(plan_id))
        by = {x["id"]: x for x in ctx["sessions"]}
        with self.db.tx() as c:
            for x in ctx["sessions"]:
                main = by.get(x["side_of"]) if x["side_of"] else None
                if not main:
                    continue
                if x["slots"] != main["slots"] or x["cook_date"] != main["cook_date"]:
                    c.execute("UPDATE sessions SET cook_date=? WHERE id=?", (main["cook_date"], x["id"]))
                    _set_slots(c, x["id"], main["slots"])
                    x["slots"], x["cook_date"] = list(main["slots"]), main["cook_date"]
        for mid in add_for:
            main = by.get(mid)
            if main and ctx["recipes"].get(main["recipe_id"], {}).get("dish") == "needs_side" and \
                    not any(y["side_of"] == mid for y in ctx["sessions"]):
                self._add_side(ctx, main)

    def add_side(self, body: dict) -> dict:
        """Suggest a side dish for a main: one that has none, or one more (any main can have several)."""
        mid = _id(body.get("id"), "id")
        rows = self.db.query("SELECT plan_id FROM sessions WHERE id=? AND side_of IS NULL", (mid,))
        if not rows:
            raise ValueError("Ateriaa ei löydy / Session not found")
        ctx = self._context(self.draft(rows[0]["plan_id"]))
        main = next(x for x in ctx["sessions"] if x["id"] == mid)
        has = {x["recipe_id"] for x in ctx["sessions"] if x["side_of"] == mid}   # not the same side twice
        if not self._add_side(ctx, main, exclude=has):
            raise ValueError("Ei sopivaa lisuketta: lisää reseptejä lisukkeiksi / "
                             "No side dish fits: mark some recipes as side dishes")
        return self.view(rows[0]["plan_id"])

    def _pick(self, ctx, cook: str, slots, exclude=frozenset(), side: bool = False, two_day: bool = False) -> dict | None:
        """The best recipe for a dinner (or with side=True, a side dish for one): the rules first, then
        the preferences, with some chance so suggesting again gives a different week.
        two_day: only dishes good for two days (the slots include the next day's dinner)."""
        need_leftovers = len(slots) > 1
        prev_main = None
        earlier = [x for x in ctx["sessions"] if x["cook_date"] and x["cook_date"] < cook and not x.get("side_of") and
                   ctx["recipes"].get(x["recipe_id"], {}).get("category") == "food"]
        # sides already on the menu, and when: the same side again soon is less likely
        sides = [(x["recipe_id"], x["cook_date"]) for x in ctx["sessions"] if x.get("side_of")]
        c0 = date.fromisoformat(cook)
        if earlier:
            prev_main = ctx["recipes"][max(earlier, key=lambda x: x["cook_date"])["recipe_id"]]["main_ingredient"]
        extra_used = any(self._fresh_window(ctx, x["cook_date"]) == "extra" and
                         ctx["recipes"].get(x["recipe_id"], {}).get("perishable") for x in ctx["sessions"])
        best, best_score = None, None
        for relax in (False, True):          # if nothing fits, allow recently cooked recipes
            for r in ctx["recipes"].values():
                if r["category"] != "food" or r["special"] or r["id"] in exclude:
                    continue                     # special food only when we say we have it
                if (r["dish"] == "side") != side:
                    continue                     # a side dish is never a dinner on its own
                if two_day and not self.two_day(r):
                    continue
                if r["holidays"] and not self._its_holiday(ctx, r, cook):
                    continue                     # holiday food only on its holiday
                chk = self.check(ctx, r, cook, slots)
                codes = {x["code"] for x in chk["warnings"]}
                if codes & {"season", "day_type", "perishable", "kids", "in_plan"}:
                    continue
                if "repeat" in codes and not relax:
                    continue
                score = self.rng.random()
                if r["favourite"]:
                    score += 0.5
                if need_leftovers and codes & {"reheats", "keeps"}:
                    score -= 3
                if prev_main and r["main_ingredient"] and r["main_ingredient"] == prev_main and not side:
                    score -= 0.6
                if side:                         # variety: not the same side every time
                    for rid, d in sides:
                        if rid == r["id"]:
                            score -= 0.7
                            if d and abs((date.fromisoformat(d) - c0).days) <= 2:
                                score -= 1.0
                if r["perishable"]:
                    score -= {"main": 0.2, "extra": 0.4 if extra_used else 1.2}.get(chk["window"], 0)
                if best_score is None or score > best_score:
                    best, best_score = r, score
            if best:
                return best
        return None
