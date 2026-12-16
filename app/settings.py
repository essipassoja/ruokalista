"""The Settings page: family members, portion sizes, holidays, calendar and planning rules, and
working out whether each day is a weekday or a weekend day.

Settings are kept as JSON in the meta table; family members and holiday periods have their own
tables, because plans will refer to them. Everything is saved together in one transaction.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta

from . import holidays, vocab
from .db import DB
from .holiday_food import HolidayFood
from .ical import CalendarSource
from .store import _bool, _number, _text, fold

KEY = "settings"
DAY_KEYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
AGE_GROUPS = [   # key, from age, Finnish, English
    ("adult", 18, "Aikuinen", "Adult"),
    ("teen", 13, "13–17 v", "13–17 yrs"),
    ("child", 7, "7–12 v", "7–12 yrs"),
    ("small", 3, "3–6 v", "3–6 yrs"),
    ("toddler", 1, "1–2 v", "1–2 yrs"),
    ("baby", 0, "Alle 1 v", "Under 1"),
]
DEFAULTS = {
    "season_mode": "winter",          # summer | winter, switched by hand
    "shop_day": "sat",                # sat | fri
    "extra_run_day": "thu",           # wed | thu | fri
    "perishable_days": 2,             # perishable food cooked at most this many days after shopping
    "kids_limit": 1,                  # "not for kids" meals per planning period
    "piltti": True,                   # Piltti jars on the grocery list for those meals
    "repeat_weeks": 3,                # don't suggest a recipe cooked within this many weeks
    "default_lang": "fi",             # main language on a device that hasn't chosen one
    "portion_weights": {"adult": 1.0, "teen": 1.0, "child": 0.7, "small": 0.5, "toddler": 0.3, "baby": 0.0},
    "holidays_off": [],               # public holidays that don't count as weekend days
    "calendar_urls": "",              # secret iCal addresses, one per line
    "calendar_words": "loma, vapaa, holiday",   # all-day events with these words are days off
    "section_order": [s[0] for s in vocab.SECTIONS],
    "ntfy_server": "https://ntfy.sh",  # where timer messages go
    "ntfy_topic": "",                  # empty: no messages; works like a password
}
MAX_MEMBERS, MAX_PERIODS, MAX_SHOPS = 12, 40, 30
DEFAULT_LUNCH = "1111111"   # Mon..Sun


def age_group(birth_year: int, today: date) -> str:
    age = today.year - birth_year
    return next(k for k, start, _, _ in AGE_GROUPS if age >= start)


def _choice(d, key, allowed):
    v = d.get(key)
    if v not in allowed:
        raise ValueError(f"{key}: tuntematon arvo / unknown value {v!r}")
    return v


def _date(v, what: str) -> str:
    try:
        return date.fromisoformat(str(v)).isoformat()
    except ValueError:
        raise ValueError(f"{what}: päivämäärä muodossa VVVV-KK-PP / date as YYYY-MM-DD") from None


def check_settings(d: dict) -> dict:
    if not isinstance(d, dict):
        raise ValueError("Virheelliset asetukset / Invalid settings")
    s = {**DEFAULTS, **d}
    out = {
        "season_mode": _choice(s, "season_mode", ("summer", "winter")),
        "shop_day": _choice(s, "shop_day", ("sat", "fri")),
        "extra_run_day": _choice(s, "extra_run_day", ("wed", "thu", "fri")),
        "perishable_days": _number(s, "perishable_days", 0, 6, whole=True),
        "kids_limit": _number(s, "kids_limit", 0, 7, whole=True),
        "piltti": bool(_bool(s, "piltti")),
        "repeat_weeks": _number(s, "repeat_weeks", 0, 12, whole=True),
        "default_lang": _choice(s, "default_lang", ("fi", "en")),
        "calendar_words": _text(s, "calendar_words", 300),
    }
    w = s.get("portion_weights")
    if not isinstance(w, dict):
        raise ValueError("portion_weights: virheellinen / invalid")
    out["portion_weights"] = {k: _number({**DEFAULTS["portion_weights"], **w}, k, 0, 3) for k, *_ in AGE_GROUPS}
    off = s.get("holidays_off")
    if not isinstance(off, list) or any(k not in holidays.NAMES for k in off):
        raise ValueError("holidays_off: tuntematon pyhä / unknown holiday")
    out["holidays_off"] = sorted(set(off))
    order = s.get("section_order")
    known = [k for k, *_ in vocab.SECTIONS]
    if not isinstance(order, list) or any(k not in known for k in order):
        raise ValueError("section_order: tuntematon osasto / unknown section")
    order = list(dict.fromkeys(order))
    out["section_order"] = order + [k for k in known if k not in order]   # new sections go last
    lines = [u.strip() for u in str(s.get("calendar_urls") or "").splitlines() if u.strip()]
    # webcal:// is just https:// for calendar apps
    lines = ["https://" + u[len("webcal://"):] if u.lower().startswith("webcal://") else u for u in lines]
    for u in lines:
        if not re.match(r"^https?://[^\s/]+/\S*$", u):
            raise ValueError("Kalenterin osoitteen pitää alkaa https:// / A calendar address must start with https://")
    if len(lines) > 10:
        raise ValueError("Enintään 10 kalenteria / At most 10 calendars")
    out["calendar_urls"] = "\n".join(lines)
    server = str(s.get("ntfy_server") or DEFAULTS["ntfy_server"]).strip().rstrip("/")
    if not re.fullmatch(r"https?://[^\s/]+(/\S*)?", server) or len(server) > 200:
        raise ValueError("ntfy-palvelimen osoitteen pitää alkaa https:// / The ntfy server address must start with https://")
    topic = str(s.get("ntfy_topic") or "").strip()
    if topic and not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", topic):
        raise ValueError("ntfy-aihe: kirjaimet a–z, numerot, - ja _ / ntfy topic: letters a–z, digits, - and _")
    out["ntfy_server"], out["ntfy_topic"] = server, topic
    return out


def check_member(m: dict, today: date) -> dict:
    if not isinstance(m, dict):
        raise ValueError("Virheellinen perheenjäsen / Invalid family member")
    name = _text(m, "name", 60)
    if not name:
        raise ValueError("Anna perheenjäsenelle nimi / Give the family member a name")
    year = _number(m, "birth_year", today.year - 110, today.year, whole=True)
    weight = _number(m, "weight", 0, 3, optional=True)
    days = {}
    for k in ("lunch_days", "dinner_days"):
        days[k] = m.get(k, DEFAULT_LUNCH)
        if not isinstance(days[k], str) or not re.fullmatch(r"[01]{7}", days[k]):
            raise ValueError(f"{k}: virheellinen / invalid")
    return {"id": int(m["id"]) if m.get("id") else None, "name": name, "birth_year": year, "weight": weight, **days}


def check_shop(x: dict) -> dict:
    if not isinstance(x, dict):
        raise ValueError("Virheellinen kauppa / Invalid shop")
    fi, en = _text(x, "name_fi", 60), _text(x, "name_en", 60)
    if not fi and not en:
        raise ValueError("Anna kaupalle nimi / Give the shop a name")
    return {"id": int(x["id"]) if x.get("id") else None, "name_fi": fi, "name_en": en}


def check_period(p: dict) -> dict:
    if not isinstance(p, dict):
        raise ValueError("Virheellinen lomakausi / Invalid holiday period")
    fi, en = _text(p, "name_fi", 80), _text(p, "name_en", 80)
    start, end = _date(p.get("start"), "start"), _date(p.get("end"), "end")
    if end < start:
        raise ValueError(f"{fi or en}: loppu ennen alkua / ends before it starts")
    if (date.fromisoformat(end) - date.fromisoformat(start)).days > 366:
        raise ValueError(f"{fi or en}: enintään vuosi / at most a year")
    return {"id": int(p["id"]) if p.get("id") else None, "name_fi": fi, "name_en": en, "start": start, "end": end}


class Settings:
    def __init__(self, db: DB, tz, calendar: CalendarSource | None = None):
        self.db, self.tz = db, tz
        self.calendar = calendar or CalendarSource(tz)
        self.food = HolidayFood(db)

    def today(self) -> date:
        return datetime.now(self.tz).date()

    def warm_calendar(self) -> None:
        """Start reading the calendars in the background, so the first page needn't wait for them."""
        s = self.values()
        urls = s["calendar_urls"].split("\n") if s["calendar_urls"] else []
        if urls and hasattr(self.calendar, "refresh"):
            self.calendar.refresh(urls)

    # ---------------- reading ----------------
    def values(self) -> dict:
        raw = self.db.get_meta(KEY)
        try:
            return check_settings(json.loads(raw)) if raw else check_settings({})
        except (ValueError, json.JSONDecodeError):
            return check_settings({})   # a broken saved copy shouldn't stop the app

    def members(self) -> list[dict]:
        today, weights = self.today(), self.values()["portion_weights"]
        rows = self.db.query("SELECT id, name, birth_year, weight, lunch_days, dinner_days FROM members ORDER BY pos, id")
        for m in rows:
            m["age"] = today.year - m["birth_year"]
            m["group"] = age_group(m["birth_year"], today)
            m["portion"] = m["weight"] if m["weight"] is not None else weights[m["group"]]
        return rows

    def shops(self) -> list[dict]:
        """The kinds of shop, in order; main: the grocery store, where recipes' ingredients come from."""
        rows = self.db.query("SELECT id, name_fi, name_en, main FROM shops ORDER BY pos, id")
        for r in rows:
            r["main"] = bool(r["main"])
        return rows

    def periods(self) -> list[dict]:
        return self.db.query("SELECT id, name_fi, name_en, start, end FROM holiday_periods ORDER BY start, id")

    def public_holidays(self) -> list[dict]:
        """This year's and next year's, with names, for the settings page."""
        y = self.today().year
        return [{"date": d.isoformat(), "key": k, "fi": holidays.NAMES[k][0], "en": holidays.NAMES[k][1]}
                for year in (y, y + 1) for d, k in holidays.public_holidays(year)]

    def page(self) -> dict:
        return {
            "settings": self.values(), "members": self.members(), "periods": self.periods(), "shops": self.shops(),
            "public_holidays": self.public_holidays(), "holiday_names": holidays.NAMES,
            "age_groups": [{"key": k, "from": a, "fi": fi, "en": en} for k, a, fi, en in AGE_GROUPS],
            "today": self.today().isoformat(),
            "food_holidays": self.food.all(), "food_holiday_dates": self.food.next_dates(self.today()),
        }

    def prefs(self) -> dict:
        """The little every page needs on start; nothing secret."""
        s = self.values()
        return {"default_lang": s["default_lang"], "season_mode": s["season_mode"]}

    # ---------------- saving ----------------
    def save(self, body: dict) -> dict:
        if not isinstance(body, dict):
            raise ValueError("Virheelliset asetukset / Invalid settings")
        today = self.today()
        s = check_settings(body.get("settings", {}))
        members = body.get("members", [])
        periods = body.get("periods", [])
        if not isinstance(members, list) or len(members) > MAX_MEMBERS:
            raise ValueError(f"Enintään {MAX_MEMBERS} perheenjäsentä / At most {MAX_MEMBERS} family members")
        if not isinstance(periods, list) or len(periods) > MAX_PERIODS:
            raise ValueError(f"Enintään {MAX_PERIODS} lomakautta / At most {MAX_PERIODS} holiday periods")
        members = [check_member(m, today) for m in members]
        periods = [check_period(p) for p in periods]
        food = self.food.check(body["food_holidays"]) if "food_holidays" in body else None
        shops = body.get("shops")              # left out: the shops stay as they are
        if shops is not None:
            if not isinstance(shops, list) or not 1 <= len(shops) <= MAX_SHOPS:
                raise ValueError(f"1–{MAX_SHOPS} kauppaa / 1–{MAX_SHOPS} shops")
            shops = [check_shop(x) for x in shops]
            main = [r["id"] for r in self.shops() if r["main"]]
            if main and main[0] not in {x["id"] for x in shops}:
                raise ValueError("Ruokakauppaa ei voi poistaa / The grocery store can't be removed")
        with self.db.tx() as c:
            if shops is not None:
                keep = [x["id"] for x in shops if x["id"]]
                c.execute(f"DELETE FROM shops WHERE main=0 AND id NOT IN ({','.join('?' * len(keep))})", keep)
                for pos, x in enumerate(shops):
                    if x["id"] and c.execute("UPDATE shops SET name_fi=?, name_en=?, pos=? WHERE id=?",
                                             (x["name_fi"], x["name_en"], pos, x["id"])).rowcount:
                        continue
                    c.execute("INSERT INTO shops(name_fi, name_en, pos) VALUES(?,?,?)", (x["name_fi"], x["name_en"], pos))
            if food is not None:
                self.food.save(c, food)
            c.execute("INSERT INTO meta(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                      (KEY, json.dumps(s, ensure_ascii=False)))
            # members and periods not sent any more were removed on the page
            keep = [m["id"] for m in members if m["id"]]
            c.execute(f"DELETE FROM members WHERE id NOT IN ({','.join('?' * len(keep))})", keep)
            for pos, m in enumerate(members):
                vals = (m["name"], m["birth_year"], m["weight"], m["lunch_days"], m["dinner_days"], pos)
                if m["id"] and c.execute("UPDATE members SET name=?, birth_year=?, weight=?, lunch_days=?, dinner_days=?, pos=? "
                                         "WHERE id=?", (*vals, m["id"])).rowcount:
                    continue
                c.execute("INSERT INTO members(name, birth_year, weight, lunch_days, dinner_days, pos) VALUES(?,?,?,?,?,?)", vals)
            keep = [p["id"] for p in periods if p["id"]]
            c.execute(f"DELETE FROM holiday_periods WHERE id NOT IN ({','.join('?' * len(keep))})", keep)
            for p in periods:
                vals = (p["name_fi"], p["name_en"], p["start"], p["end"])
                if p["id"] and c.execute("UPDATE holiday_periods SET name_fi=?, name_en=?, start=?, end=? WHERE id=?",
                                         (*vals, p["id"])).rowcount:
                    continue
                c.execute("INSERT INTO holiday_periods(name_fi, name_en, start, end) VALUES(?,?,?,?)", vals)
        return self.page()

    def set_section_order(self, order) -> list[str]:
        """Only the store order, from the grocery list page (arranged while walking through the store)."""
        s = check_settings({**self.values(), "section_order": order})
        self.db.set_meta(KEY, json.dumps(s, ensure_ascii=False))
        return s["section_order"]

    # ---------------- weekday or weekend ----------------
    def days(self, start: date, n: int, *, calendar_events: list[dict] | None = None) -> dict:
        """Day type for n days from start, with the reason in both languages.
        In order of priority: changed by hand in the planner, holiday period, calendar day off,
        public holiday, Saturday/Sunday."""
        s = self.values()
        end = start + timedelta(days=n - 1)
        cals = []
        if calendar_events is None:
            urls = s["calendar_urls"].split("\n") if s["calendar_urls"] else []
            cals, calendar_events = self.calendar.events(urls, start, end) if urls else ([], [])
        words = [fold(w) for w in re.split(r"[,\n]", s["calendar_words"]) if fold(w)]
        off_by_calendar: dict[str, str] = {}
        for e in calendar_events:
            if e.get("all_day") and any(w in fold(e["title"]) for w in words):
                d, last = date.fromisoformat(e["date"]), date.fromisoformat(e.get("last_date", e["date"]))
                while d <= last:
                    off_by_calendar.setdefault(d.isoformat(), e["title"])
                    d += timedelta(days=1)
        public = {d.isoformat(): k for year in range(start.year, end.year + 1)
                  for d, k in holidays.public_holidays(year) if k not in s["holidays_off"]}
        periods = self.db.query("SELECT name_fi, name_en, start, end FROM holiday_periods WHERE end >= ? AND start <= ?",
                                (start.isoformat(), end.isoformat()))
        manual = {r["date"]: r["type"] for r in self.db.query(
            "SELECT date, type FROM day_overrides WHERE date BETWEEN ? AND ?", (start.isoformat(), end.isoformat()))}
        out = []
        for i in range(n):
            d = start + timedelta(days=i)
            iso = d.isoformat()
            period = next((p for p in periods if p["start"] <= iso <= p["end"]), None)
            if iso in manual:
                out.append({"date": iso, "weekday": DAY_KEYS[d.weekday()], "type": manual[iso], "source": "manual",
                            "fi": "Muutettu käsin", "en": "Changed by hand"})
                continue
            if period:
                kind, why = "period", [period["name_fi"] or period["name_en"], period["name_en"] or period["name_fi"]]
            elif iso in off_by_calendar:
                kind, why = "calendar", [off_by_calendar[iso]] * 2
            elif iso in public:
                kind, why = "public", list(holidays.NAMES[public[iso]])
            elif d.weekday() >= 5:
                kind, why = "weekend", ["Viikonloppu", "Weekend"]
            else:
                kind, why = None, ["", ""]
            out.append({"date": iso, "weekday": DAY_KEYS[d.weekday()], "type": "weekend" if kind else "weekday",
                        "source": kind, "fi": why[0], "en": why[1]})
        return {"days": out, "calendars": cals}
