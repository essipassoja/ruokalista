"""Run: python3 -m unittest discover -s tests -v   (from the project folder)"""
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import Config  # noqa: E402
from app.db import DB, MIGRATIONS  # noqa: E402
from app.seed import INGREDIENTS, seed_ingredients  # noqa: E402
from app.planner import Planner  # noqa: E402
from app.server import App, make_server, page_for  # noqa: E402
from app.settings import Settings  # noqa: E402
from app.store import Store, fold  # noqa: E402
from app.timers import Timers  # noqa: E402
from app import vocab  # noqa: E402


def new_store():
    db = DB(":memory:")
    seed_ingredients(db)
    return Store(db)


def ing_id(store, name_fi):
    return next(g["id"] for g in store.ingredients() if g["name_fi"] == name_fi)


class FoldTest(unittest.TestCase):
    def test_accents_case_spaces(self):
        self.assertEqual(fold("  Pähkinä  Öljy "), "pahkina oljy")
        self.assertEqual(fold("Crème fraîche"), "creme fraiche")


class SeedTest(unittest.TestCase):
    def test_seed_is_valid(self):
        sections, units = vocab.keys(vocab.SECTIONS), vocab.keys(vocab.UNITS)
        fi = [fold(x[0]) for x in INGREDIENTS]
        en = [fold(x[1]) for x in INGREDIENTS]
        self.assertEqual(len(fi), len(set(fi)), "duplicate Finnish name")
        self.assertEqual(len(en), len(set(en)), "duplicate English name")
        for name_fi, name_en, section, unit, *_ in INGREDIENTS:
            self.assertIn(section, sections, name_fi)
            self.assertIn(unit, units, name_fi)


class DBTest(unittest.TestCase):
    def test_new_then_reopened(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            db = DB(Path(d) / "x.db")
            self.assertTrue(db.created)
            self.assertEqual(db.query("PRAGMA user_version")[0]["user_version"], len(MIGRATIONS))
            db.set_meta("a", "1")
            db.close()
            db = DB(Path(d) / "x.db")
            self.assertFalse(db.created)
            self.assertEqual(db.get_meta("a"), "1")
            db.close()


class IngredientTest(unittest.TestCase):
    def setUp(self):
        self.s = new_store()
        self.addCleanup(self.s.db.close)

    def test_add_and_edit(self):
        g = self.s.save_ingredient({"name_fi": "Puolukka", "name_en": "", "section": "produce", "buy_unit": "g",
                                    "perishable": True})
        self.assertTrue(g["perishable"])
        g = self.s.save_ingredient({**g, "name_en": "Lingonberry"})
        self.assertEqual(self.s.ingredient(g["id"])["name_en"], "Lingonberry")

    def test_needs_a_name(self):
        with self.assertRaisesRegex(ValueError, "at least one language"):
            self.s.save_ingredient({"name_fi": " ", "name_en": ""})

    def test_duplicate_ignores_case_and_accents(self):
        with self.assertRaisesRegex(ValueError, "already"):
            self.s.save_ingredient({"name_fi": "maito"})
        with self.assertRaisesRegex(ValueError, "already"):
            self.s.save_ingredient({"name_fi": "Uusi", "name_en": "MILK"})
        with self.assertRaisesRegex(ValueError, "already"):
            self.s.save_ingredient({"name_fi": "  KASVISLIEMIKUUTIO "})

    def test_unknown_section(self):
        with self.assertRaisesRegex(ValueError, "section"):
            self.s.save_ingredient({"name_fi": "X", "section": "nope"})

    def test_cannot_delete_used(self):
        milk = ing_id(self.s, "Maito")
        self.s.save_recipe({"name_fi": "Puuro", "portions": 2, "keeps_days": 1,
                            "items": [{"ingredient_id": milk, "amount": 5, "unit": "dl"}]})
        with self.assertRaisesRegex(ValueError, "Puuro"):
            self.s.delete_ingredient(milk)
        self.s.delete_ingredient(ing_id(self.s, "Ketsuppi"))
        self.assertNotIn("Ketsuppi", [g["name_fi"] for g in self.s.ingredients()])


class RecipeTest(unittest.TestCase):
    def setUp(self):
        self.s = new_store()
        self.addCleanup(self.s.db.close)
        self.rice, self.milk, self.salmon = (ing_id(self.s, n) for n in ("Puuroriisi", "Täysmaito", "Lohifilee"))

    def porridge(self, **kw):
        return {"name_fi": "Riisipuuro", "name_en": "Rice porridge", "category": "breakfast", "portions": "4",
                "keeps_days": 2, "items": [
                    {"heading": True, "note_fi": "Puuro", "note_en": "Porridge"},
                    {"ingredient_id": self.rice, "amount": "2,5", "unit": "dl"},
                    {"ingredient_id": self.milk, "amount": 1, "unit": "l", "note_fi": "lämmin", "note_en": "warm"},
                    {"heading": True},   # empty heading is dropped
                ], "steps": [{"text_fi": "Keitä 45 min.", "text_en": "Simmer for 45 min."}, {"text_fi": "", "text_en": ""}],
                **kw}

    def test_save_and_read_back(self):
        r = self.s.save_recipe(self.porridge())
        self.assertEqual(r["portions"], 4)
        self.assertEqual([it["heading"] for it in r["items"]], [True, False, False])
        self.assertEqual(r["items"][1]["amount"], 2.5)
        self.assertEqual(r["items"][2]["name_en"], "Whole milk")
        self.assertEqual(len(r["steps"]), 1)
        self.assertFalse(r["perishable"])

    def test_perishable_comes_from_ingredients(self):
        r = self.s.save_recipe({"name_fi": "Lohikeitto", "portions": 4, "keeps_days": 2,
                                "items": [{"ingredient_id": self.salmon, "amount": 400, "unit": "g"}]})
        self.assertTrue(r["perishable"])
        listed = next(x for x in self.s.recipes() if x["id"] == r["id"])
        self.assertTrue(listed["perishable"])
        self.assertIn("Salmon fillet", listed["ingredient_names"])

    def test_update_replaces_lines(self):
        r = self.s.save_recipe(self.porridge())
        r2 = self.s.save_recipe({**self.porridge(), "id": r["id"], "items": [{"ingredient_id": self.rice, "amount": 3, "unit": "dl"}]})
        self.assertEqual(r2["id"], r["id"])
        self.assertEqual(len(r2["items"]), 1)
        self.assertEqual(len(self.s.recipes()), 1)

    def test_checks(self):
        bad = [
            ({"name_fi": "", "name_en": ""}, "at least one language"),
            ({"portions": 0}, "portions"),
            ({"portions": "lots"}, "number"),
            ({"keeps_days": 1.5}, "whole number"),
            ({"category": "dessert"}, "category"),
            ({"source_url": "javascript:alert(1)"}, "http"),
            ({"items": [{"amount": 1}]}, "choose an ingredient"),
            ({"items": [{"ingredient_id": 99999}]}, "not found"),
            ({"items": [{"ingredient_id": self.rice, "unit": "bucket"}]}, "unit"),
        ]
        for change, msg in bad:
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, msg):
                self.s.save_recipe(self.porridge(**change))
        self.assertEqual(self.s.recipes(), [])   # nothing half-saved

    def test_drink(self):
        r = self.s.save_recipe({"name_fi": "Glögi", "name_en": "Mulled wine", "category": "drink", "portions": 6,
                                "keeps_days": 3, "items": [{"ingredient_id": self.milk, "amount": 1, "unit": "l"}]})
        self.assertEqual(r["category"], "drink")

    def test_preserve(self):
        r = self.s.save_recipe({"name_fi": "Etikkapunajuuret", "name_en": "Pickled beetroot", "category": "preserve", "keeps_days": 0,
                                "portions": 4, "items": [{"ingredient_id": self.milk, "amount": 1, "unit": "l"}]})
        self.assertEqual(r["category"], "preserve")

    def test_favourite_and_delete(self):
        r = self.s.save_recipe(self.porridge())
        self.s.set_favourite(r["id"], True)
        self.assertTrue(self.s.recipe(r["id"])["favourite"])
        self.s.delete_recipe(r["id"])
        with self.assertRaisesRegex(ValueError, "not found"):
            self.s.recipe(r["id"])
        self.assertEqual(self.s.db.query("SELECT COUNT(*) n FROM recipe_items")[0]["n"], 0)


class HolidayTest(unittest.TestCase):
    def test_easter(self):
        from app.holidays import easter
        self.assertEqual(easter(2025), date(2025, 4, 20))
        self.assertEqual(easter(2026), date(2026, 4, 5))
        self.assertEqual(easter(2027), date(2027, 3, 28))

    def test_2026(self):
        from app.holidays import public_holidays
        days = {k: d for d, k in public_holidays(2026)}
        self.assertEqual(days["good_friday"], date(2026, 4, 3))
        self.assertEqual(days["ascension"], date(2026, 5, 14))
        self.assertEqual(days["midsummer_eve"], date(2026, 6, 19))
        self.assertEqual(days["midsummer"], date(2026, 6, 20))
        self.assertEqual(days["all_saints"], date(2026, 10, 31))
        self.assertEqual(len(days), 14)
        self.assertEqual({k: d for d, k in public_holidays(2027)}["all_saints"], date(2027, 11, 6))


class CalendarSourceTest(unittest.TestCase):
    """A slow calendar must not hold up the pages: they get the last copy while a new one is read."""

    def test_old_copy_while_reading(self):
        import time
        from zoneinfo import ZoneInfo
        from app.ical import CalendarSource
        gate, reads = threading.Event(), []

        class Slow(CalendarSource):
            def _read(self, url):
                reads.append(url)
                if len(reads) > 1:
                    gate.wait(5)
                return f"v{len(reads)}", []

        cal, urls, d = Slow(ZoneInfo("Europe/Helsinki")), ["https://x/a.ics"], date(2027, 1, 11)
        cals, _ = cal.events(urls, d, d)              # never read before: waits for it
        self.assertEqual(cals[0]["name"], "v1")
        cal._cache[urls[0]]["next"] = 0               # 15 minutes later
        t = time.perf_counter()
        cals, _ = cal.events(urls, d, d)
        self.assertLess(time.perf_counter() - t, 0.5)  # answered at once, from the old copy
        self.assertEqual(cals[0]["name"], "v1")
        cal.events(urls, d, d)                         # still reading: no second download
        self.assertEqual(len(reads), 2)
        reading = cal._busy.get(urls[0])
        gate.set()
        if reading:
            reading.join(5)
        self.assertEqual(cal.events(urls, d, d)[0][0]["name"], "v2")


class SettingsTest(unittest.TestCase):
    def setUp(self):
        from zoneinfo import ZoneInfo
        self.s = Settings(DB(":memory:"), ZoneInfo("Europe/Helsinki"))
        self.addCleanup(self.s.db.close)

    def test_defaults_and_checks(self):
        v = self.s.values()
        self.assertEqual(v["shop_day"], "sat")
        self.assertEqual(v["portion_weights"]["adult"], 1.0)
        for bad, msg in [({"shop_day": "mon"}, "shop_day"), ({"perishable_days": 1.5}, "whole"),
                         ({"holidays_off": ["xmas"]}, "holiday"), ({"calendar_urls": "ftp://x/y"}, "https"),
                         ({"portion_weights": {"adult": 9}}, "adult")]:
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, msg):
                self.s.save({"settings": bad})

    def test_save_members_and_periods(self):
        page = self.s.save({"settings": {"season_mode": "summer", "section_order": ["dairy"]},
                            "members": [{"name": "Essi", "birth_year": 1990, "lunch_days": "1111011"},
                                        {"name": "Taapero", "birth_year": self.s.today().year - 1}],
                            "periods": [{"name_fi": "Joululoma", "name_en": "Christmas holiday",
                                         "start": "2026-12-20", "end": "2027-01-06"}]})
        self.assertEqual(page["settings"]["season_mode"], "summer")
        self.assertEqual(page["settings"]["section_order"][0], "dairy")
        self.assertEqual(len(page["settings"]["section_order"]), len(vocab.SECTIONS))
        essi, kid = page["members"]
        self.assertEqual((essi["group"], essi["portion"], essi["lunch_days"]), ("adult", 1.0, "1111011"))
        self.assertEqual((kid["group"], kid["portion"]), ("toddler", 0.3))
        # change one, drop the other
        page = self.s.save({"settings": {}, "members": [{**essi, "weight": 1.2}], "periods": []})
        self.assertEqual([(m["name"], m["portion"]) for m in page["members"]], [("Essi", 1.2)])
        self.assertEqual(page["periods"], [])
        with self.assertRaisesRegex(ValueError, "name"):
            self.s.save({"members": [{"name": "", "birth_year": 1990}]})
        with self.assertRaisesRegex(ValueError, "before"):
            self.s.save({"periods": [{"name_fi": "X", "start": "2026-02-02", "end": "2026-02-01"}]})
        self.assertEqual(len(self.s.members()), 1)   # nothing half-saved

    def test_day_types(self):
        self.s.save({"settings": {"holidays_off": ["epiphany"], "calendar_words": "loma, vapaa"},
                     "periods": [{"name_fi": "Joululoma", "name_en": "Christmas holiday", "start": "2026-12-21", "end": "2026-12-23"}]})
        events = [{"all_day": True, "date": "2026-12-14", "last_date": "2026-12-15", "title": "Essin LOMA"},
                  {"all_day": True, "date": "2026-12-16", "title": "Hammaslääkäri"},
                  {"all_day": False, "date": "2026-12-17", "title": "vapaa iltapäivä"}]
        days = {d["date"]: d for d in self.s.days(date(2026, 12, 4), 34, calendar_events=events)["days"]}
        want = {"2026-12-04": ("weekday", None), "2026-12-05": ("weekend", "weekend"),
                "2026-12-07": ("weekday", None), "2026-12-14": ("weekend", "calendar"), "2026-12-15": ("weekend", "calendar"),
                "2026-12-16": ("weekday", None), "2026-12-17": ("weekday", None),
                "2026-12-21": ("weekend", "period"), "2026-12-24": ("weekend", "public"),
                "2027-01-01": ("weekend", "public"), "2027-01-06": ("weekday", None)}
        for iso, (kind, source) in want.items():
            with self.subTest(day=iso):
                self.assertEqual((days[iso]["type"], days[iso]["source"]), (kind, source))
        self.assertEqual(days["2026-12-08"]["type"], "weekday")   # a Tuesday
        self.assertEqual(days["2026-12-21"]["en"], "Christmas holiday")
        self.assertEqual(days["2026-12-24"]["fi"], "Jouluaatto")


class PlannerTest(unittest.TestCase):
    START = date(2027, 1, 16)    # a Saturday with no holidays around it

    def setUp(self):
        import random
        from zoneinfo import ZoneInfo
        self.store = new_store()
        self.addCleanup(self.store.db.close)
        self.settings = Settings(self.store.db, ZoneInfo("Europe/Helsinki"))
        year = self.settings.today().year
        self.settings.save({"settings": {"season_mode": "winter"}, "members": [
            {"name": "Essi", "birth_year": 1990, "lunch_days": "1101100"},     # at the office on Wed
            {"name": "Partner", "birth_year": 1990, "lunch_days": "1111111"},
            {"name": "Taapero", "birth_year": year - 1, "lunch_days": "1111111"}]})
        self.planner = Planner(self.store.db, self.store, self.settings, random.Random(1))
        ing = lambda fi, en, p: self.store.save_ingredient({"name_fi": fi, "name_en": en, "perishable": p})["id"]  # noqa: E731
        self.fish, self.rice = ing("Testikala", "Test fish", True), ing("Testiriisi", "Test rice", False)

    def recipe(self, name, perishable=False, **kw):
        r = {"name_fi": name, "name_en": name, "category": "food", "portions": 4, "keeps_days": 2, "reheats": True,
             "items": [{"ingredient_id": self.fish if perishable else self.rice, "amount": 1, "unit": "kg"}], **kw}
        return self.store.save_recipe(r)["id"]

    def many(self):
        for i in range(10):
            self.recipe(f"Pata {i}", main_ingredient=["beef", "chicken", "vegetarian"][i % 3])
        for i in range(3):
            self.recipe(f"Kala {i}", perishable=True, main_ingredient="fish")
        self.recipe("Grilli", season="summer")
        self.recipe("Pizza", day_type="weekend", reheats=False)
        self.recipe("Tulinen 1", not_for_kids=True)
        self.recipe("Tulinen 2", not_for_kids=True)

    def test_frame(self):
        fr = self.planner.frame(self.START, "sat")
        self.assertEqual(len(fr["days"]), 8)
        self.assertEqual((fr["days"][0]["meals"], fr["days"][1]["meals"], fr["days"][7]["meals"]),
                         (["dinner"], ["lunch", "dinner"], ["lunch"]))
        self.assertEqual((fr["shop_date"], fr["main_until"]), ("2027-01-16", "2027-01-18"))   # Sat..Mon
        self.assertEqual(fr["extra_run"], {"date": "2027-01-21", "until": "2027-01-23"})      # Thu..Sat
        fr = self.planner.frame(self.START, "fri")
        self.assertEqual((len(fr["days"]), fr["days"][0]["meals"], fr["days"][6]["meals"]), (7, ["lunch", "dinner"], ["lunch", "dinner"]))
        self.assertEqual((fr["shop_date"], fr["main_until"]), ("2027-01-15", "2027-01-17"))   # Fri..Sun

    def test_attendance_defaults(self):
        fr = self.planner.frame(self.START, "sat")
        essi = self.settings.members()[0]
        lunch = self.planner.default_attendance(fr, self.settings.members())["lunch"][str(essi["id"])]
        self.assertNotIn("2027-01-20", lunch)          # Wednesday at the office
        self.assertIn("2027-01-23", lunch)             # Saturday: everyone home
        self.assertIn("2027-01-21", lunch)

    def test_suggest_follows_the_rules(self):
        self.many()
        for seed in range(15):
            with self.subTest(seed=seed):
                self.planner.rng.seed(seed)
                v = self.planner.view_for(self.START)
                if v["plan"]:
                    self.planner.delete(v["plan"]["id"])
                v = self.planner.create({"start": self.START.isoformat()})
                plan = v["plan"]
                self.assertEqual(plan["warnings"], [])                      # every dinner and lunch covered
                days = {d["date"]: d for d in v["frame"]["days"]}
                for x in plan["sessions"]:
                    codes = {w["code"] for w in x["warnings"]}
                    self.assertFalse(codes & {"season", "day_type", "perishable", "kids", "in_plan", "reheats", "keeps"},
                                     (x["recipe"]["name_fi"], x["cook_date"], codes))
                    self.assertNotEqual(x["window"], "late")
                    if x["recipe"]["day_type"] == "weekend":
                        self.assertEqual(days[x["cook_date"]]["type"], "weekend")
                self.assertLessEqual(plan["kids_count"], 1)
                self.assertEqual(len({x["recipe_id"] for x in plan["sessions"]}), len(plan["sessions"]))
                # each lunch comes from an earlier dinner
                for sl in plan["slots"]:
                    if sl["meal"] == "lunch" and sl["sessions"]:
                        x = next(s for s in plan["sessions"] if s["id"] == sl["sessions"][0])
                        self.assertLess(x["cook_date"], sl["date"])

    def test_scale_kids_and_warnings(self):
        stew = self.recipe("Pata")
        hot = self.recipe("Tulinen", not_for_kids=True)
        grill = self.recipe("Grilli", perishable=True, season="summer", reheats=False)
        v = self.planner.create({"start": self.START.isoformat(), "suggest": False})
        pid = v["plan"]["id"]
        # Monday dinner (3 people: 1 + 1 + 0.3) and Tuesday lunch (all home: 2.3) = 4.6 portions, recipe makes 4
        v = self.planner.save_session({"plan_id": pid, "recipe_id": stew,
                                       "slots": [{"date": "2027-01-18", "meal": "dinner"}, {"date": "2027-01-19", "meal": "lunch"}]})
        x = v["plan"]["sessions"][0]
        self.assertEqual((x["portions_needed"], x["scale"], x["warnings"], x["window"]), (4.6, 1.25, [], "main"))
        # bought as whole batches instead: more than is eaten is fine (leftovers), and "2x" is understood
        for typed, want in (("2x", 2.0), ("×1", 1.0), ("1,5", 1.5)):
            v = self.planner.save_session({**{k: x[k] for k in ("id", "recipe_id", "cook_date", "slots")}, "scale": typed})
            self.assertEqual((v["plan"]["sessions"][0]["scale"], v["plan"]["sessions"][0]["scale_set"]), (want, True))
        # not for kids: the toddler gets Piltti instead. A dinner chosen by hand also feeds the next lunch.
        v = self.planner.save_session({"plan_id": pid, "recipe_id": hot, "slots": [{"date": "2027-01-17", "meal": "dinner"}]})
        x = next(s for s in v["plan"]["sessions"] if s["recipe_id"] == hot)
        self.assertEqual([(sl["date"], sl["meal"]) for sl in x["slots"]], [("2027-01-17", "dinner"), ("2027-01-18", "lunch")])
        self.assertEqual((x["portions_needed"], x["piltti"]), (4.0, 2))
        # a second one breaks the limit; summer food in winter; fresh fish on Wednesday; leftovers that don't reheat
        hot2 = self.recipe("Tulinen 2", not_for_kids=True)
        v = self.planner.save_session({"plan_id": pid, "recipe_id": hot2, "slots": [{"date": "2027-01-22", "meal": "dinner"}]})
        self.assertIn("kids", {w["code"] for s in v["plan"]["sessions"] if s["recipe_id"] == hot2 for w in s["warnings"]})
        v = self.planner.save_session({"plan_id": pid, "recipe_id": grill,
                                       "slots": [{"date": "2027-01-20", "meal": "dinner"}, {"date": "2027-01-21", "meal": "lunch"}]})
        x = next(s for s in v["plan"]["sessions"] if s["recipe_id"] == grill)
        # fresh food on Wednesday: the extra run moves from Thursday to Wednesday so it fits
        self.assertEqual({w["code"] for w in x["warnings"]}, {"season", "reheats"})
        self.assertEqual((x["window"], v["frame"]["extra_run"]["date"], v["frame"]["extra_run"].get("moved")), ("extra", "2027-01-20", True))
        # with fresh fish on Saturday as well, no extra run day fits both: the usual day, and a warning
        fish2 = self.recipe("Kala lauantaina", perishable=True)
        v = self.planner.save_session({"plan_id": pid, "recipe_id": fish2, "slots": [{"date": "2027-01-23", "meal": "lunch"}]})
        x = next(s for s in v["plan"]["sessions"] if s["recipe_id"] == grill)
        self.assertEqual((x["window"], v["frame"]["extra_run"]["date"]), ("late", "2027-01-21"))
        self.assertIn("perishable", {w["code"] for w in x["warnings"]})
        # the gaps are shown: e.g. Sunday dinner is covered, Saturday's isn't
        codes = [w["code"] for w in v["plan"]["warnings"]]
        self.assertIn("dinner_uncovered", codes)
        self.assertIn("lunch_uncovered", codes)

    def test_extra_run_and_swap_and_lock(self):
        fish = self.recipe("Lohikeitto", perishable=True)
        v = self.planner.create({"start": self.START.isoformat(), "suggest": False})
        pid = v["plan"]["id"]
        v = self.planner.save_session({"plan_id": pid, "recipe_id": fish, "slots": [{"date": "2027-01-21", "meal": "dinner"}]})
        self.assertEqual(v["plan"]["sessions"][0]["window"], "extra")
        self.assertEqual(v["plan"]["extra_run"]["date"], "2027-01-21")
        self.assertEqual([i["en"] for i in v["plan"]["extra_run"]["items"]], ["Test fish"])
        # a chosen dish is locked and survives suggesting again; swapping gives another recipe
        self.many()
        v = self.planner.suggest(pid)
        sid = next(s["id"] for s in v["plan"]["sessions"] if s["recipe_id"] == fish)
        self.assertTrue(next(s for s in v["plan"]["sessions"] if s["id"] == sid)["locked"])
        v = self.planner.swap_session({"id": sid})
        self.assertNotEqual(next(s for s in v["plan"]["sessions"] if s["id"] == sid)["recipe_id"], fish)

    def test_history(self):
        stew = self.recipe("Pata")
        pid = self.planner.create({"start": "2026-11-21", "suggest": False})["plan"]["id"]      # in the past
        self.planner.save_session({"plan_id": pid, "recipe_id": stew, "slots": [{"date": "2026-11-22", "meal": "dinner"}]})
        self.assertEqual(self.store.recipe(stew)["history"], [])                 # only confirmed weeks count
        self.planner.set_status({"id": pid, "confirmed": True})
        self.assertEqual(self.store.recipe(stew)["history"], ["2026-11-22"])
        r = next(x for x in self.store.recipes() if x["id"] == stew)
        self.assertEqual((r["cooked"], r["last_cooked"]), (1, "2026-11-22"))

    def test_people_and_day_type(self):
        self.many()
        v = self.planner.create({"start": self.START.isoformat()})
        pid, plan = v["plan"]["id"], v["plan"]
        wed = next(s for s in plan["slots"] if s["date"] == "2027-01-20" and s["meal"] == "lunch")
        self.assertEqual(wed["people"], 2)                     # Essi is at the office
        att = plan["attendance"]
        essi = str(self.settings.members()[0]["id"])
        att["lunch"][essi] = att["lunch"][essi] + ["2027-01-20"]
        v = self.planner.set_people({"id": pid, "attendance": att, "guests": {"2027-01-22 dinner": {"adults": 2, "kids": 0}}})
        wed = next(s for s in v["plan"]["slots"] if s["date"] == "2027-01-20" and s["meal"] == "lunch")
        fri = next(s for s in v["plan"]["slots"] if s["date"] == "2027-01-22" and s["meal"] == "dinner")
        self.assertEqual((wed["people"], fri["people"], fri["portions"]), (3, 5, 4.3))
        with self.assertRaisesRegex(ValueError, "Guests"):
            self.planner.set_people({"id": pid, "attendance": att, "guests": {"2027-01-22 dinner": {"adults": -1}}})
        v = self.planner.set_day({"plan_id": pid, "date": "2027-01-20", "type": "weekend"})
        day = next(d for d in v["frame"]["days"] if d["date"] == "2027-01-20")
        self.assertEqual((day["type"], day["source"]), ("weekend", "manual"))
        v = self.planner.set_day({"plan_id": pid, "date": "2027-01-20", "type": None})
        self.assertEqual(next(d for d in v["frame"]["days"] if d["date"] == "2027-01-20")["type"], "weekday")
        v = self.planner.set_status({"id": pid, "confirmed": True})
        self.assertEqual(v["plan"]["status"], "confirmed")

    def test_confirmed_week_is_locked(self):
        self.many()
        server = App(Config(db_path=Path("unused/x.db")), self.store, self.settings, self.planner)
        v = self.planner.create({"start": self.START.isoformat()})
        pid, s = v["plan"]["id"], v["plan"]["sessions"][0]
        slots = [{"date": x["date"], "meal": x["meal"]} for x in s["slots"]]
        server.groceries.add({"plan": pid, "text_fi": "Vessapaperi"})
        changes = {
            "suggest": lambda: server.plan_suggest(None, {"id": pid}),
            "people": lambda: server.plan_people(None, {"id": pid, "attendance": v["plan"]["attendance"], "guests": {}}),
            "specials": lambda: server.plan_specials(None, {"id": pid, "specials": []}),
            "day": lambda: server.plan_day(None, {"plan_id": pid, "date": "2027-01-20", "type": "weekend"}),
            "holiday": lambda: server.plan_holiday(None, {"plan_id": pid, "holiday": "x", "recipe_id": s["recipe_id"], "on": True}),
            "new": lambda: server.session_save(None, {"plan_id": pid, "recipe_id": s["recipe_id"], "slots": slots}),
            "save": lambda: server.session_save(None, {"id": s["id"], "recipe_id": s["recipe_id"], "slots": slots, "scale": 3}),
            "lock": lambda: server.session_lock(None, {"id": s["id"], "locked": True}),
            "swap": lambda: server.session_swap(None, {"id": s["id"]}),
            "side": lambda: server.session_side(None, {"id": s["id"]}),
            "remove": lambda: server.session_delete(None, {"id": s["id"]}),
            "delete": lambda: server.plan_delete(None, {"id": pid}),
        }
        tables = ("plans", "sessions", "session_slots", "day_overrides", "grocery_items", "next_items")
        everything = lambda: {t: self.planner.db.query(f"SELECT * FROM {t}") for t in tables}   # noqa: E731
        server.plan_status(None, {"id": pid, "confirmed": True})
        before = everything()
        for name, change in changes.items():
            with self.subTest(name), self.assertRaisesRegex(ValueError, "is confirmed"):
                change()
        self.assertEqual(everything(), before)
        # the grocery list still takes items, and undoing the confirmation brings the changes back
        server.groceries.add({"plan": pid, "text_fi": "Patterit"})
        server.plan_status(None, {"id": pid, "confirmed": False})
        for name in ("save", "day", "swap", "remove", "suggest", "delete"):
            changes[name]()
        self.assertEqual(self.planner.db.query("SELECT * FROM plans"), [])


class SideDishTest(PlannerTest):
    """Mains that need a side dish get one; side dishes are never a dinner on their own."""
    test_frame = test_attendance_defaults = test_suggest_follows_the_rules = None
    test_scale_kids_and_warnings = test_extra_run_and_swap_and_lock = test_people_and_day_type = test_history = None
    test_confirmed_week_is_locked = None

    def setUp(self):
        super().setUp()
        self.many()
        self.sides = {self.recipe(n, dish="side") for n in ("Perunamuusi", "Pasta", "Riisi", "Uunijuurekset")}
        self.mains = {self.recipe(f"Lihapullat {i}", dish="needs_side") for i in range(4)}

    def plan(self, seed=0):
        self.planner.rng.seed(seed)
        v = self.planner.view_for(self.START)
        if v["plan"]:
            self.planner.delete(v["plan"]["id"])
        return self.planner.create({"start": self.START.isoformat()})["plan"]

    def check_sides(self, plan):
        by = {x["id"]: x for x in plan["sessions"]}
        for x in plan["sessions"]:
            if x["recipe_id"] in self.sides:
                self.assertIsNotNone(x["side_of"], x["recipe"]["name_fi"])        # never a dinner of its own
                main = by[x["side_of"]]
                self.assertEqual((x["slots"], x["cook_date"]), (main["slots"], main["cook_date"]))
            if x["recipe"]["dish"] == "needs_side":
                self.assertEqual(sum(1 for y in plan["sessions"] if y["side_of"] == x["id"]), 1, x["recipe"]["name_fi"])
                self.assertFalse(x["needs_side"])
            if x["recipe"]["dish"] == "complete":
                self.assertFalse(any(y["side_of"] == x["id"] for y in plan["sessions"]))

    def test_suggested_mains_get_sides(self):
        used = set()
        for seed in range(12):
            plan = self.plan(seed)
            self.assertEqual(plan["warnings"], [])
            self.check_sides(plan)
            used |= {x["recipe_id"] for x in plan["sessions"] if x["side_of"]}
        self.assertGreater(len(used), 2)                                     # some variety

    def test_side_follows_its_main(self):
        plan = self.plan()
        main = next(x for x in plan["sessions"] if x["recipe_id"] in self.mains)
        # moved to cover only its dinner: the side follows
        v = self.planner.save_session({"id": main["id"], "recipe_id": main["recipe_id"], "slots": main["slots"][:1]})
        self.check_sides(v["plan"])
        # changed to a complete meal: the side goes; back to one that needs a side: a side comes
        other = self.recipe("Kokonainen", dish="complete")
        v = self.planner.save_session({"id": main["id"], "recipe_id": other, "slots": main["slots"][:1]})
        self.assertFalse(any(x["side_of"] == main["id"] for x in v["plan"]["sessions"]))
        free = next(m for m in self.mains if m not in {x["recipe_id"] for x in v["plan"]["sessions"]})
        v = self.planner.save_session({"id": main["id"], "recipe_id": free, "slots": main["slots"][:1]})
        self.check_sides(v["plan"])
        # deleting the main takes its side
        side = next(x for x in v["plan"]["sessions"] if x["side_of"] == main["id"])
        v = self.planner.delete_session({"id": main["id"]})
        self.assertNotIn(side["id"], {x["id"] for x in v["plan"]["sessions"]})

    def test_side_has_its_own_amount(self):
        plan = self.plan()
        side = next(x for x in plan["sessions"] if x["side_of"])
        main = next(x for x in plan["sessions"] if x["id"] == side["side_of"])
        body = {k: side[k] for k in ("id", "recipe_id", "cook_date", "slots")}
        by = {x["id"]: x for x in self.planner.save_session({**body, "scale": "2"})["plan"]["sessions"]}
        self.assertEqual((by[side["id"]]["scale"], by[side["id"]]["slots"]), (2.0, main["slots"]))
        self.assertEqual((by[main["id"]]["scale"], by[main["id"]]["scale_set"]), (main["scale"], False))
        # the main is changed: the side keeps its amount
        v = self.planner.save_session({**{k: main[k] for k in ("id", "recipe_id", "cook_date")}, "slots": main["slots"][:1], "scale": "1"})
        self.check_sides(v["plan"])
        self.assertEqual(next(x for x in v["plan"]["sessions"] if x["id"] == side["id"])["scale"], 2.0)

    def test_choose_swap_and_suggest_a_side(self):
        plan = self.plan()
        main = next(x for x in plan["sessions"] if x["recipe_id"] in self.mains)
        side = next(x for x in plan["sessions"] if x["side_of"] == main["id"])
        v = self.planner.swap_session({"id": side["id"]})
        new = next(x for x in v["plan"]["sessions"] if x["id"] == side["id"])
        self.assertIn(new["recipe_id"], self.sides - {side["recipe_id"]})
        self.planner.delete_session({"id": side["id"]})
        v = self.planner.view(plan["id"])
        self.assertTrue(next(x for x in v["plan"]["sessions"] if x["id"] == main["id"])["needs_side"])
        # chosen by hand: the same meals as the main whatever was sent
        pasta = next(r for r in self.sides if self.store.recipe(r)["name_fi"] == "Pasta")
        v = self.planner.save_session({"plan_id": plan["id"], "recipe_id": pasta, "side_of": main["id"], "slots": []})
        self.check_sides(v["plan"])
        self.planner.delete_session({"id": next(x["id"] for x in v["plan"]["sessions"] if x["side_of"] == main["id"])})
        v = self.planner.add_side({"id": main["id"]})
        self.check_sides(v["plan"])
        # suggesting again keeps a locked main with its side
        self.planner.lock_session({"id": main["id"], "locked": True})
        before = next(x["recipe_id"] for x in self.planner.view(plan["id"])["plan"]["sessions"] if x["side_of"] == main["id"])
        v = self.planner.suggest(plan["id"])
        self.assertEqual(next(x["recipe_id"] for x in v["plan"]["sessions"] if x["side_of"] == main["id"]), before)
        self.check_sides(v["plan"])
        with self.assertRaises(ValueError):
            self.planner.save_session({"plan_id": plan["id"], "recipe_id": pasta, "side_of": 99999})

    def test_chosen_by_hand_asks_for_the_side(self):
        """A main chosen by hand gets no side of its own: the page asks which one (ask_side)."""
        plan = self.plan()
        x = next(s for s in plan["sessions"] if s["recipe"]["dish"] == "complete" and not s["side_of"] and s["slots"])
        main = next(m for m in self.mains if m not in {s["recipe_id"] for s in plan["sessions"]})
        v = self.planner.save_session({"id": x["id"], "recipe_id": main, "slots": x["slots"], "ask_side": True})
        y = next(s for s in v["plan"]["sessions"] if s["id"] == x["id"])
        self.assertTrue(y["needs_side"])
        v = self.planner.save_session({"plan_id": plan["id"], "recipe_id": next(iter(self.sides)), "side_of": x["id"], "slots": []})
        self.check_sides(v["plan"])

    def test_several_mains_and_sides_for_one_meal(self):
        """Christmas dinner: ham, fish and a casserole, with several sides; added by hand."""
        plan = self.plan()
        x = next(s for s in plan["sessions"] if s["recipe"]["dish"] == "complete" and not s["side_of"] and s["slots"])
        dinner = [x["slots"][0]]
        fish = self.recipe("Kala", dish="complete")
        ham = next(m for m in self.mains if m not in {s["recipe_id"] for s in plan["sessions"]})
        v = self.planner.save_session({"plan_id": plan["id"], "recipe_id": fish, "slots": dinner})
        v = self.planner.save_session({"plan_id": plan["id"], "recipe_id": ham, "slots": dinner, "ask_side": True})
        mains = [s for s in v["plan"]["sessions"] if not s["side_of"] and dinner[0] in s["slots"]]
        self.assertEqual({s["recipe_id"] for s in mains}, {x["recipe_id"], fish, ham})
        slot = next(sl for sl in v["plan"]["slots"] if (sl["date"], sl["meal"]) == (dinner[0]["date"], dinner[0]["meal"]))
        self.assertEqual(len(slot["sessions"]), 3)
        # sides: two for the ham, one for the fish (a complete meal keeps a side added by hand)
        hid = next(s["id"] for s in mains if s["recipe_id"] == ham)
        fid = next(s["id"] for s in mains if s["recipe_id"] == fish)
        self.planner.add_side({"id": hid})
        v = self.planner.add_side({"id": hid})
        v = self.planner.save_session({"plan_id": plan["id"], "recipe_id": next(iter(self.sides)), "side_of": fid, "slots": []})
        sides = lambda v, mid: [s["recipe_id"] for s in v["plan"]["sessions"] if s["side_of"] == mid]   # noqa: E731
        self.assertEqual(len(set(sides(v, hid))), 2)                         # not the same side twice
        self.assertEqual(len(sides(v, fid)), 1)
        # moving the fish to cover its leftovers too: its side still comes along
        v = self.planner.save_session({"id": fid, "recipe_id": fish, "slots": dinner + x["slots"][1:]})
        self.assertEqual(len(sides(v, fid)), 1)
        self.planner.suggest(plan["id"])                                     # chosen by hand: kept
        v = self.planner.view(plan["id"])
        self.assertEqual((len(sides(v, hid)), len(sides(v, fid))), (2, 1))
        # the fish changed to another complete dish: its sides were for the fish, they go
        other = self.recipe("Kalakeitto", dish="complete")
        v = self.planner.save_session({"id": fid, "recipe_id": other, "slots": dinner})
        self.assertEqual(sides(v, fid), [])

    def test_no_side_dishes_yet(self):
        with self.store.db.tx() as c:
            c.execute("UPDATE recipes SET dish='complete' WHERE dish='side'")
        plan = self.plan()
        self.assertTrue(any(x["needs_side"] for x in plan["sessions"]) or
                        not any(x["recipe"]["dish"] == "needs_side" for x in plan["sessions"]))
        main = next((x for x in plan["sessions"] if x["needs_side"]), None)
        if main:
            with self.assertRaises(ValueError):
                self.planner.add_side({"id": main["id"]})


class TwoDayTest(PlannerTest):
    """A dish that reheats well and keeps 2 days is cooked for two days: dinner, the next day's lunch and dinner."""
    test_frame = test_attendance_defaults = test_suggest_follows_the_rules = None
    test_scale_kids_and_warnings = test_extra_run_and_swap_and_lock = test_people_and_day_type = test_history = None
    test_confirmed_week_is_locked = None
    D = lambda d, m="dinner": {"date": d, "meal": m}   # noqa: E731

    def plan(self, seed=0, **body):
        self.planner.rng.seed(seed)
        v = self.planner.view_for(self.START)
        if v["plan"]:
            self.planner.delete(v["plan"]["id"])
        return self.planner.create({"start": self.START.isoformat(), **body})["plan"]

    @staticmethod
    def mains(plan):
        return [x for x in plan["sessions"] if x["recipe"]["category"] == "food" and not x["side_of"] and x["slots"]]

    @staticmethod
    def dinners(x):
        return [s["date"] for s in x["slots"] if s["meal"] == "dinner"]

    def test_suggested_dishes_last_two_days(self):
        self.many()
        for seed in range(10):
            with self.subTest(seed=seed):
                plan = self.plan(seed)
                self.assertEqual(plan["warnings"], [])                       # every meal still covered
                two = [x for x in self.mains(plan) if len(self.dinners(x)) == 2]
                self.assertGreaterEqual(len(two), 2)
                for x in two:
                    d1, d2 = self.dinners(x)
                    self.assertEqual((date.fromisoformat(d2) - date.fromisoformat(d1)).days, 1)
                    self.assertEqual(x["cook_date"], d1)
                    self.assertTrue(x["recipe"]["reheats"] and x["recipe"]["keeps_days"] >= 2, x["recipe"]["name_fi"])
                    self.assertFalse({w["code"] for w in x["warnings"]} & {"reheats", "keeps", "perishable"})
                    self.assertIn(TwoDayTest.D(d2, "lunch"), x["slots"])     # the next day's lunch in between
                # 7 dinners (Sat..Fri), cooked on at most 5 days instead of 7
                self.assertLessEqual(len({x["cook_date"] for x in self.mains(plan)}), 5)

    def test_one_day_when_nothing_lasts(self):
        for i in range(10):
            self.recipe(f"Keitto {i}", keeps_days=1)
        plan = self.plan()
        self.assertTrue(all(len(self.dinners(x)) == 1 for x in self.mains(plan)))
        self.assertEqual(plan["warnings"], [])

    def test_weekend_and_swap_keep_two_days(self):
        self.many()
        plan = self.plan(3)
        x = next(x for x in self.mains(plan) if len(self.dinners(x)) == 2)
        v = self.planner.swap_session({"id": x["id"]})
        y = next(s for s in v["plan"]["sessions"] if s["id"] == x["id"])
        self.assertNotEqual(y["recipe_id"], x["recipe_id"])
        self.assertTrue(y["recipe"]["reheats"] and y["recipe"]["keeps_days"] >= 2)
        # Saturday and Sunday pair up like any days
        self.assertTrue(any(self.dinners(s) == ["2027-01-16", "2027-01-17"] for s in self.mains(plan)) or
                        any(self.dinners(s) == ["2027-01-17", "2027-01-18"] for s in self.mains(plan)))

    def test_plus_one_day(self):
        stew = self.recipe("Pata")
        pid = self.plan(suggest=False)["id"]
        v = self.planner.save_session({"plan_id": pid, "recipe_id": stew, "slots": [TwoDayTest.D("2027-01-18")]})
        sid = v["plan"]["sessions"][0]["id"]
        x = self.planner.extend_session({"id": sid})["plan"]["sessions"][0]
        self.assertEqual(x["slots"], [TwoDayTest.D("2027-01-18"), TwoDayTest.D("2027-01-19", "lunch"), TwoDayTest.D("2027-01-19"),
                                      TwoDayTest.D("2027-01-20", "lunch")])            # and the lunch after, from the pot
        self.assertEqual(x["warnings"], [])
        self.assertGreater(x["scale"], 1.5)                                          # cooked for all of them
        other = self.recipe("Keitto")
        self.planner.save_session({"plan_id": pid, "recipe_id": other, "slots": [TwoDayTest.D("2027-01-20")]})
        with self.assertRaises(ValueError):                                          # the next dinner is taken
            self.planner.extend_session({"id": sid})
        last = self.planner.save_session({"plan_id": pid, "recipe_id": self.recipe("Kana"), "slots": [TwoDayTest.D("2027-01-22")]})
        lid = next(s["id"] for s in last["plan"]["sessions"] if s["cook_date"] == "2027-01-22")
        with self.assertRaises(ValueError):                                          # no dinner after the period
            self.planner.extend_session({"id": lid})

    def test_special_food_lasts_two_days_and_trims_a_dish(self):
        self.many()
        moose = self.recipe("Hirvikäristys", special=True)
        plan = self.plan(specials=[{"recipe_id": moose, "date": "2027-01-19"}])
        m = next(x for x in plan["sessions"] if x["recipe_id"] == moose)
        self.assertEqual(self.dinners(m), ["2027-01-19", "2027-01-20"])
        self.assertEqual(plan["warnings"], [])
        # added later on the second day of a suggested dish: that dish only ends a day earlier
        elk = self.recipe("Poronkäristys", special=True)
        x = next(x for x in self.mains(plan) if len(self.dinners(x)) == 2 and not x["locked"])
        d2 = self.dinners(x)[1]
        v = self.planner.add_specials({"id": plan["id"], "specials": [{"recipe_id": elk, "date": d2}]})
        y = next(s for s in v["plan"]["sessions"] if s["id"] == x["id"])
        self.assertEqual(self.dinners(y), self.dinners(x)[:1])
        self.assertIn(TwoDayTest.D(d2, "lunch"), y["slots"])                         # that lunch still from it
        self.assertEqual(v["plan"]["warnings"], [])


class LastWeekTest(PlannerTest):
    """Eating out, last week's dishes we didn't cook (moved to this week, not bought again), the Today page's week."""
    test_frame = test_attendance_defaults = test_suggest_follows_the_rules = None
    test_scale_kids_and_warnings = test_extra_run_and_swap_and_lock = test_people_and_day_type = test_history = None
    test_confirmed_week_is_locked = None
    PREV = PlannerTest.START - timedelta(days=7)

    def slot(self, plan, day, meal):
        return next(s for s in plan["slots"] if (s["date"], s["meal"]) == (day, meal))

    def test_eating_out(self):
        self.many()
        fr = self.planner.frame(self.START, "sat")
        att = {**self.planner.default_attendance(fr, self.settings.members()), "out": ["2027-01-19 dinner", "2027-01-20 lunch"]}
        plan = self.planner.create({"start": self.START.isoformat(), "attendance": att,
                                    "guests": {"2027-01-19 dinner": {"adults": 2, "kids": 0}}})["plan"]
        for day, meal in (("2027-01-19", "dinner"), ("2027-01-20", "lunch")):
            sl = self.slot(plan, day, meal)
            self.assertEqual((sl["out"], sl["sessions"], sl["people"]), (True, [], 0))   # guests eat out with us
        self.assertEqual(plan["warnings"], [])
        # changed later: a suggested dinner on a meal now eaten out goes
        cooked = next(x for x in plan["sessions"] if x["slots"] and x["slots"][0]["meal"] == "dinner" and not x["locked"]
                      and not x["side_of"] and x["slots"][0]["date"] != "2027-01-16")
        day = cooked["slots"][0]["date"]
        v = self.planner.set_people({"id": plan["id"], "attendance": {**att, "out": att["out"] + [f"{day} dinner"]}, "guests": {}})
        self.assertNotIn(cooked["id"], {x["id"] for x in v["plan"]["sessions"]})
        self.assertTrue(self.slot(v["plan"], day, "dinner")["out"])
        with self.assertRaises(ValueError):
            self.planner.set_people({"id": plan["id"], "attendance": {**att, "out": ["2027-03-01 dinner"]}, "guests": {}})

    def last_week(self):
        """Last week planned and confirmed: a stew with a side, and fish."""
        bean = self.store.save_ingredient({"name_fi": "Testipapu", "name_en": "Test bean"})["id"]
        stew = self.store.save_recipe({"name_fi": "Papupata", "name_en": "Bean stew", "category": "food", "portions": 4,
                                       "keeps_days": 2, "reheats": True, "dish": "needs_side",
                                       "items": [{"ingredient_id": bean, "amount": 1, "unit": "kg"}]})["id"]
        rice = self.recipe("Riisi", dish="side")
        fish = self.recipe("Lohi", perishable=True)
        pid = self.planner.create({"start": self.PREV.isoformat(), "suggest": False})["plan"]["id"]
        self.planner.save_session({"plan_id": pid, "recipe_id": stew, "slots": [{"date": "2027-01-14", "meal": "dinner"}]})
        v = self.planner.save_session({"plan_id": pid, "recipe_id": fish, "slots": [{"date": "2027-01-15", "meal": "dinner"}]})
        main = next(x["id"] for x in v["plan"]["sessions"] if x["recipe_id"] == stew)
        if not any(x["side_of"] == main for x in v["plan"]["sessions"]):
            self.planner.save_session({"plan_id": pid, "recipe_id": rice, "side_of": main, "slots": []})
        self.planner.set_status({"id": pid, "confirmed": True})
        return pid, stew, fish

    def test_not_cooked_moves_to_this_week(self):
        self.many()
        pid, stew, fish = self.last_week()
        opts = self.planner.view_for(self.START)["carry_options"]
        self.assertEqual([o["recipe_id"] for o in opts], [stew, fish])           # mains only, in cooking order
        self.assertEqual(len(opts[0]["sides"]), 1)
        old = opts[0]["id"]
        v = self.planner.create({"start": self.START.isoformat(), "carry": [old]})
        plan = v["plan"]
        x = next(s for s in plan["sessions"] if s["recipe_id"] == stew)
        self.assertTrue(x["carried"] and x["locked"])
        self.assertEqual(x["slots"][0], {"date": "2027-01-16", "meal": "dinner"})   # the first free dinner
        side = [s for s in plan["sessions"] if s["side_of"] == x["id"]]
        self.assertEqual(len(side), 1)
        self.assertTrue(side[0]["carried"])                                      # its side came along, bought too
        self.assertEqual(plan["warnings"], [])
        self.assertEqual([o["recipe_id"] for o in v["carry_options"]], [fish])   # asked about only once
        # last week shows it as not cooked; the stew is not on this week's grocery list
        prev = self.planner.view(pid)["plan"]
        self.assertTrue(next(s for s in prev["sessions"] if s["id"] == old)["moved"])
        from app.groceries import Groceries
        g = Groceries(self.store.db, self.store, self.settings, self.planner)
        self.planner.set_status({"id": plan["id"], "confirmed": True})
        lines = g.view(plan["id"])["lines"]
        self.assertFalse(any(ln["en"] == "Test bean" for ln in lines))
        self.planner.set_status({"id": plan["id"], "confirmed": False})
        # the fish later, from the planner's button: perishable, bought a week ago
        v = self.planner.carry({"id": plan["id"], "sessions": [opts[1]["id"]]})
        f = next(s for s in v["plan"]["sessions"] if s["recipe_id"] == fish)
        self.assertIn("bought_earlier", {w["code"] for w in f["warnings"]})
        self.assertEqual(v["carry_options"], [])
        with self.assertRaises(ValueError):                                      # not twice
            self.planner.carry({"id": plan["id"], "sessions": [opts[1]["id"]]})
        self.assertEqual(v["plan"]["warnings"], [])

    def test_today_page_shows_the_week_so_far(self):
        server = App(Config(db_path=Path("unused/x.db")), self.store, self.settings, self.planner)
        d = server.today({"from": ["2027-01-20"], "week": ["1"]})
        self.assertEqual((d["days"][0]["date"], len(d["days"])), ("2027-01-16", 11))   # Sat..Wed, then 7 days on
        d = server.today({"from": ["2027-01-16"], "week": ["1"]})
        self.assertEqual((d["days"][0]["date"], len(d["days"])), ("2027-01-16", 7))
        d = server.today({"from": ["2027-01-20"]})                              # sahkovahti: as before
        self.assertEqual(d["days"][0]["date"], "2027-01-20")


class MoveCookingTest(PlannerTest):
    """Arrows on a dish: it's cooked one meal earlier or later; its leftovers stay where they are."""
    test_frame = test_attendance_defaults = test_suggest_follows_the_rules = None
    test_scale_kids_and_warnings = test_extra_run_and_swap_and_lock = test_people_and_day_type = test_history = None
    test_confirmed_week_is_locked = None

    def test_cooked_a_meal_earlier_or_later(self):
        soup, stew, rice = self.recipe("Keitto"), self.recipe("Pata", dish="needs_side"), self.recipe("Riisi", dish="side")
        pid = self.planner.create({"start": self.START.isoformat(), "suggest": False})["plan"]["id"]
        sl = lambda *xs: [{"date": d, "meal": m} for d, m in xs]                # noqa: E731
        # Saturday dinner's soup lasts until Monday lunch
        v = self.planner.save_session({"plan_id": pid, "recipe_id": soup, "locked": False, "slots": sl(
            ("2027-01-16", "dinner"), ("2027-01-17", "lunch"), ("2027-01-17", "dinner"), ("2027-01-18", "lunch"))})
        soup_id = next(x["id"] for x in v["plan"]["sessions"] if x["recipe_id"] == soup)

        def of(v, rid):
            x = next(x for x in v["plan"]["sessions"] if x["recipe_id"] == rid)
            return [(s["date"], s["meal"]) for s in x["slots"]], x["cook_date"], x["locked"]

        def at(v, day, meal):
            return next(s for s in v["plan"]["slots"] if (s["date"], s["meal"]) == (day, meal))["sessions"]
        move = lambda sid, d: self.planner.move_cooking({"id": sid, "dir": d})  # noqa: E731
        # cooked on Sunday lunch instead: Saturday dinner is left empty, the leftovers stay
        v = move(soup_id, 1)
        self.assertEqual(of(v, soup), ([("2027-01-17", "lunch"), ("2027-01-17", "dinner"), ("2027-01-18", "lunch")],
                                       "2027-01-17", True))
        self.assertEqual(at(v, "2027-01-16", "dinner"), [])
        # later still: Sunday lunch can't have leftovers of food not cooked yet
        v = move(soup_id, 1)
        self.assertEqual(of(v, soup)[0], [("2027-01-17", "dinner"), ("2027-01-18", "lunch")])
        # earlier again: the meal it was cooked on gets its leftovers
        v = move(soup_id, -1)
        self.assertEqual(of(v, soup)[0], [("2027-01-17", "lunch"), ("2027-01-17", "dinner"), ("2027-01-18", "lunch")])

        # Monday dinner's stew (with its rice) cooked for Monday lunch: the soup's leftovers leave that meal
        v = self.planner.save_session({"plan_id": pid, "recipe_id": stew, "locked": False, "ask_side": True,
                                       "slots": sl(("2027-01-18", "dinner"), ("2027-01-19", "lunch"))})
        stew_id = next(x["id"] for x in v["plan"]["sessions"] if x["recipe_id"] == stew)
        self.planner.save_session({"plan_id": pid, "recipe_id": rice, "side_of": stew_id, "slots": []})
        v = move(stew_id, -1)
        self.assertEqual(of(v, stew)[:2], ([("2027-01-18", "lunch"), ("2027-01-18", "dinner"), ("2027-01-19", "lunch")],
                                           "2027-01-18"))
        self.assertEqual(of(v, rice)[0], of(v, stew)[0])                    # the side follows its main
        self.assertEqual(of(v, soup)[0], [("2027-01-17", "lunch"), ("2027-01-17", "dinner")])
        # a meal where another dish is cooked can't be taken
        move(soup_id, 1)
        with self.assertRaisesRegex(ValueError, "Another dish"):
            move(soup_id, 1)
        with self.assertRaisesRegex(ValueError, "first or last"):
            v = move(soup_id, -1)
            v = move(soup_id, -1)
            move(soup_id, -1)                    # Saturday dinner is the period's first meal
        with self.assertRaises(ValueError):
            self.planner.move_cooking({"id": soup_id, "dir": 2})
        rice_id = next(x["id"] for x in v["plan"]["sessions"] if x["recipe_id"] == rice)
        with self.assertRaisesRegex(ValueError, "Only a lunch or dinner"):
            move(rice_id, 1)                     # a side moves with its main
        self.planner.set_status({"id": pid, "confirmed": True})
        with self.assertRaisesRegex(ValueError, "confirmed"):
            move(soup_id, 1)


class HolidayFoodTest(PlannerTest):
    """Christmas 2026: 24.–26.12. is Thursday to Saturday, in the period that starts on Saturday 19.12."""
    XMAS = date(2026, 12, 19)
    test_frame = test_attendance_defaults = test_suggest_follows_the_rules = None
    test_scale_kids_and_warnings = test_extra_run_and_swap_and_lock = test_people_and_day_type = test_history = None
    test_confirmed_week_is_locked = None

    def test_dates(self):
        from app import holidays
        self.assertEqual(holidays.food_holiday_dates("laskiainen", 2027), (date(2027, 2, 9), date(2027, 2, 9)))
        self.assertEqual(holidays.food_holiday_dates("juhannus", 2027), (date(2027, 6, 25), date(2027, 6, 26)))
        self.assertEqual(holidays.food_holiday_dates("paasiainen", 2027), (date(2027, 3, 26), date(2027, 3, 29)))
        self.assertEqual(holidays.own_dates("12-30", "01-02", 2026), (date(2026, 12, 30), date(2027, 1, 2)))
        self.assertIsNone(holidays.own_dates("02-29", "02-29", 2027))
        self.assertIsNone(holidays.own_dates("2026-05-01", "2026-05-01", 2027))      # once, not every year

    def test_christmas(self):
        self.many()
        ham = self.recipe("Kinkku", perishable=True, keeps_days=5, season="summer", day_type="weekday", cook_ahead=1,
                          order_days=14, order_fi="Tilaa kinkku", order_en="Order the ham", holidays={"joulu": "always"})
        rosolli = self.recipe("Rosolli", keeps_days=3, holidays={"joulu": "always"})
        swede = self.recipe("Lanttulaatikko", keeps_days=4, holidays={"joulu": "sometimes"})
        porridge = self.recipe("Riisipuuro", category="breakfast", holidays={"joulu": "always"})
        tarts = self.recipe("Joulutortut", category="baked", holidays={"joulu": "sometimes"})
        glogi = self.recipe("Glögi", category="drink", holidays={"joulu": "always"})
        v = self.planner.create({"start": self.XMAS.isoformat()})
        plan = v["plan"]
        pid = plan["id"]
        by = {x["recipe_id"]: x for x in plan["sessions"]}
        slots = lambda x: [(s["date"], s["meal"]) for s in x["slots"]]  # noqa: E731
        # the ham is made the day before and eaten until it runs out; the holiday skips its season and day type
        self.assertEqual(by[ham]["cook_date"], "2026-12-23")
        self.assertEqual(slots(by[ham]), [("2026-12-24", "dinner"), ("2026-12-25", "lunch"), ("2026-12-25", "dinner"),
                                          ("2026-12-26", "lunch")])
        self.assertEqual((by[ham]["holiday"], by[ham]["locked"]), ("joulu", True))
        self.assertFalse({w["code"] for w in by[ham]["warnings"]} & {"season", "day_type", "perishable"})
        # fresh food cooked on the 23rd: the extra run moves there from Thursday
        self.assertEqual((by[ham]["window"], v["frame"]["extra_run"]["date"]), ("extra", "2026-12-23"))
        self.assertEqual(slots(by[rosolli])[0], ("2026-12-24", "dinner"))
        self.assertEqual(slots(by[porridge]), [("2026-12-24", "breakfast")])
        # sometimes-dishes, baking and drinks are only offered
        for r in (swede, tarts, glogi):
            self.assertNotIn(r, by)
        hol = plan["holidays"][0]
        self.assertEqual((hol["key"], hol["first"], hol["last"]), ("joulu", "2026-12-24", "2026-12-26"))
        self.assertEqual({d["recipe_id"] for d in hol["dishes"]}, {ham, rosolli, swede, porridge, tarts, glogi})
        self.assertEqual({d["recipe_id"] for d in hol["dishes"] if d["sessions"]}, {ham, rosolli, porridge})
        v = self.planner.holiday_dish({"plan_id": pid, "holiday": "joulu", "recipe_id": tarts, "on": True})
        x = next(s for s in v["plan"]["sessions"] if s["recipe_id"] == tarts)
        self.assertEqual((x["cook_date"], x["slots"]), ("2026-12-24", []))
        v = self.planner.holiday_dish({"plan_id": pid, "holiday": "joulu", "recipe_id": swede, "on": True})
        self.assertIn(("2026-12-24", "dinner"), slots(next(s for s in v["plan"]["sessions"] if s["recipe_id"] == swede)))
        v = self.planner.holiday_dish({"plan_id": pid, "holiday": "joulu", "recipe_id": swede, "on": False})
        self.assertFalse(any(s["recipe_id"] == swede for s in v["plan"]["sessions"]))
        # suggesting again keeps the holiday food; the reminder to order the ham shows
        v = self.planner.suggest(pid)
        self.assertTrue({ham, rosolli, porridge, tarts} <= {s["recipe_id"] for s in v["plan"]["sessions"]})
        self.assertEqual([(r["recipe_id"], r["by"]) for r in v["plan"]["reminders"]], [(ham, "2026-12-10")])
        # two weeks before it shows too, three weeks before it doesn't
        self.assertEqual(len(self.planner.create({"start": "2026-12-05", "suggest": False})["plan"]["reminders"]), 1)
        self.assertEqual(len(self.planner.create({"start": "2026-11-28", "suggest": False})["plan"]["reminders"]), 0)

    def test_today_menu(self):
        ham = self.recipe("Kinkku", keeps_days=5, cook_ahead=1, holidays={"joulu": "always"})
        stew = self.recipe("Pata")
        pid = self.planner.create({"start": self.XMAS.isoformat(), "suggest": False})["plan"]["id"]
        self.planner.save_session({"plan_id": pid, "recipe_id": stew, "slots": [{"date": "2026-12-22", "meal": "dinner"}]})
        m = self.planner.menu(date(2026, 12, 22), 4)
        d22, d23, d24, d25 = m["days"]
        self.assertEqual([x["meal"] for x in d22["meals"]], ["lunch", "dinner"])
        self.assertEqual(d22["meals"][1]["dishes"][0]["recipe_id"], stew)
        self.assertEqual(d23["meals"][0]["dishes"][0]["leftovers"], True)          # Tuesday's stew for Wednesday lunch
        self.assertEqual([(c["recipe_id"], c["ahead"]) for c in d23["cook"]], [(ham, True)])   # the ham is made the day before
        self.assertEqual(d24["meals"][-1]["dishes"][0]["recipe_id"], ham)
        self.assertTrue(d25["meals"][0]["dishes"][0]["leftovers"])
        self.assertEqual(self.planner.menu(date(2027, 3, 1), 2)["days"][0]["plan"], None)

    def test_only_on_its_holiday(self):
        self.many()
        xmas_stew = self.recipe("Joulupata", favourite=True, holidays={"joulu": "sometimes"})
        for seed in range(5):
            self.planner.rng.seed(seed)
            v = self.planner.view_for(self.START)
            if v["plan"]:
                self.planner.delete(v["plan"]["id"])
            v = self.planner.create({"start": self.START.isoformat()})
            self.assertNotIn(xmas_stew, {s["recipe_id"] for s in v["plan"]["sessions"]})

    def test_settings_and_own_holiday(self):
        page = self.settings.page()
        hols = page["food_holidays"]
        self.assertEqual(hols[0]["key"], "joulu")
        joulu = {**hols[0], "meals": [[0, "dinner"]]}                       # no Christmas breakfast
        birthday = {"fi": "Synttärit", "en": "Birthday", "start": "2027-01-19", "end": "2027-01-19", "yearly": True,
                    "meals": [[0, "dinner"]]}
        page = self.settings.save({"settings": {}, "members": page["members"], "periods": [],
                                   "food_holidays": [joulu, birthday]})
        own = next(h for h in page["food_holidays"] if not h["builtin"])
        self.assertEqual((own["key"], own["start"], own["yearly"]), ("own_1", "01-19", True))
        cake = self.recipe("Kakkupata", holidays={"own_1": "always"})
        v = self.planner.create({"start": self.START.isoformat(), "suggest": False})
        x = next(s for s in v["plan"]["sessions"] if s["recipe_id"] == cake)
        self.assertEqual(x["slots"][0], {"date": "2027-01-19", "meal": "dinner"})
        porridge = self.recipe("Riisipuuro", category="breakfast", holidays={"joulu": "always"})
        v = self.planner.create({"start": self.XMAS.isoformat(), "suggest": False})
        self.assertNotIn(porridge, {s["recipe_id"] for s in v["plan"]["sessions"]})
        with self.assertRaisesRegex(ValueError, "invalid meal"):
            self.settings.save({"settings": {}, "members": [], "periods": [], "food_holidays": [{**joulu, "meals": [[5, "dinner"]]}]})
        with self.assertRaisesRegex(ValueError, "Unknown holiday"):
            self.store.save_recipe({"name_fi": "X", "portions": 1, "keeps_days": 1, "holidays": {"nope": "always"}})
        # deleting the own holiday removes its labels
        self.settings.save({"settings": {}, "members": [], "periods": [], "food_holidays": [joulu]})
        self.assertEqual(self.store.recipe(cake)["holidays"], {})


class SpecialFoodTest(PlannerTest):
    """Planning in three steps: who eats which meals (from the usual days in settings), special food
    we have this week, then the menu."""

    def test_dinner_days_from_settings(self):
        year = self.settings.today().year
        self.settings.save({"members": [
            {"name": "Essi", "birth_year": 1990, "lunch_days": "1101100", "dinner_days": "1011110"},  # Tue and Sun out
            {"name": "Partner", "birth_year": 1990},
            {"name": "Taapero", "birth_year": year - 1}]})
        essi, partner = (str(m["id"]) for m in self.settings.members()[:2])
        fr = self.planner.frame(self.START, "sat")
        att = self.planner.default_attendance(fr, self.settings.members())
        self.assertEqual(att["dinner_away"], {essi: ["2027-01-19"]})   # Sunday is a weekend day: everyone home
        v = self.planner.create({"start": self.START.isoformat(), "suggest": False})
        self.assertEqual(v["plan"]["attendance"]["dinner_away"], {essi: ["2027-01-19"]})
        tue = next(sl for sl in v["plan"]["slots"] if sl["date"] == "2027-01-19" and sl["meal"] == "dinner")
        self.assertEqual(tue["people"], 2)
        with self.assertRaises(ValueError):
            self.settings.save({"members": [{"name": "X", "birth_year": 1990, "dinner_days": "11"}]})

    def test_special_food_is_never_suggested(self):
        self.many()
        moose = self.recipe("Hirvikäristys", special=True)
        self.assertTrue(self.store.recipe(moose)["special"])
        for seed in range(8):
            self.planner.rng.seed(seed)
            v = self.planner.view_for(self.START)
            if v["plan"]:
                self.planner.delete(v["plan"]["id"])
            v = self.planner.create({"start": self.START.isoformat()})
            self.assertNotIn(moose, {x["recipe_id"] for x in v["plan"]["sessions"]})
            for x in v["plan"]["sessions"][:3]:
                if x["recipe"]["category"] == "food" and x["slots"]:
                    w = self.planner.swap_session({"id": x["id"]})
                    self.assertNotIn(moose, {y["recipe_id"] for y in w["plan"]["sessions"]})

    def test_chosen_special_food_is_planned_first(self):
        self.many()
        moose = self.recipe("Hirvikäristys", special=True, day_type="weekday")
        reindeer = self.recipe("Poronkäristys", special=True)
        v = self.planner.create({"start": self.START.isoformat(), "specials": [
            {"recipe_id": moose, "date": "2027-01-19"}, {"recipe_id": reindeer, "date": None}]})
        plan = v["plan"]
        by = {x["recipe_id"]: x for x in plan["sessions"]}
        self.assertEqual(by[moose]["cook_date"], "2027-01-19")
        self.assertTrue(by[moose]["locked"] and by[reindeer]["locked"])
        self.assertIn({"date": "2027-01-19", "meal": "dinner"}, by[moose]["slots"])
        self.assertIn({"date": "2027-01-20", "meal": "lunch"}, by[moose]["slots"])     # its leftovers
        self.assertEqual(plan["warnings"], [])                                         # the rest is filled around them
        again = self.planner.suggest(plan["id"])["plan"]
        self.assertTrue({moose, reindeer} <= {x["recipe_id"] for x in again["sessions"]})

    def test_special_food_added_later_replaces_a_suggestion(self):
        self.many()
        moose = self.recipe("Hirvikäristys", special=True)
        v = self.planner.create({"start": self.START.isoformat()})
        pid = v["plan"]["id"]
        before = next(x for x in v["plan"]["sessions"] if x["cook_date"] == "2027-01-20" and x["recipe"]["category"] == "food")
        v = self.planner.add_specials({"id": pid, "specials": [{"recipe_id": moose, "date": "2027-01-20"}]})
        ids = {x["recipe_id"] for x in v["plan"]["sessions"]}
        self.assertIn(moose, ids)
        self.assertNotIn(before["recipe_id"], ids)
        self.assertEqual(v["plan"]["warnings"], [])
        # a dinner chosen by hand is not taken over
        with self.assertRaises(ValueError):
            self.planner.add_specials({"id": pid, "specials": [{"recipe_id": self.recipe("Poro"), "date": "2027-01-20"}]})
        with self.assertRaises(ValueError):
            self.planner.add_specials({"id": pid, "specials": [{"recipe_id": moose, "date": "2027-03-01"}]})


class WebImportTest(unittest.TestCase):
    PAGE = """<html lang="fi"><head><script type="application/ld+json">
    {"@context": "https://schema.org", "@graph": [{"@type": "WebPage"}, {"@type": ["Recipe"], "name": "Broileripata &amp; riisi",
     "description": "<p>Helppo arkiruoka</p>", "recipeYield": ["4 annosta"], "prepTime": "PT15M", "cookTime": "PT1H",
     "image": "https://example.com/kuva.jpg",
     "recipeIngredient": ["400 g broilerin rintafileetä", "1 sipuli", "1½ dl kuohukermaa", "2 x 400 g tomaattimurskaa", "suolaa", "1 tl kurkumaa"],
     "recipeInstructions": [{"@type": "HowToStep", "text": "Pilko sipuli."}, {"@type": "HowToStep", "text": "Paista ja hauduta."}]}]}
    </script></head><body></body></html>"""

    def test_draft(self):
        from app.webimport import draft
        s = new_store()
        self.addCleanup(s.db.close)
        d = draft(self.PAGE, "https://example.com/pata", s.ingredients())
        self.assertEqual((d["name_fi"], d["name_en"], d["desc_fi"], d["lang"]), ("Broileripata & riisi", "", "Helppo arkiruoka", "fi"))
        self.assertEqual((d["portions"], d["prep_min"], d["cook_min"], d["source_url"]), (4, 15, 60, "https://example.com/pata"))
        self.assertNotIn("image", json.dumps(d))                                   # never a picture
        lines = [(i["amount"], i["unit"], i["ingredient_id"] and s.ingredient(i["ingredient_id"])["name_fi"]) for i in d["items"]]
        self.assertEqual(lines[:5], [(400, "g", "Kanan rintafilee"), (1, "", "Sipuli"), (1.5, "dl", "Kuohukerma"),
                                     (800, "g", "Tomaattimurska"), (None, "", "Suola")])
        self.assertIsNone(d["items"][5]["ingredient_id"])                          # turmeric isn't in the dictionary
        self.assertEqual((d["unmatched"], d["items"][5]["search"]), (1, "kurkumaa"))
        self.assertEqual([x["text_fi"] for x in d["steps"]], ["Pilko sipuli.", "Paista ja hauduta."])
        with self.assertRaisesRegex(ValueError, "No recipe"):
            draft("<html><body>Ei reseptiä</body></html>", "https://example.com", [])

    def test_paste_from_claude(self):
        from app.pasteimport import EXAMPLE, draft, instructions
        s = new_store()
        self.addCleanup(s.db.close)
        ings = s.ingredients()
        text = instructions(ings)
        self.assertIn("Lohifilee | Salmon fillet", text)
        r = {**EXAMPLE, "name_fi": "Kookoskeitto \u201dtulinen\u201d", "season": "spring", "portions": "1 1/2", "prep_min": None, "source_url": "javascript:x",
             "ingredients": [{"fi": "lohifilee", "en": "", "amount": "1,5", "unit": "kg"},
                             {"heading_fi": "Kastike", "heading_en": "Sauce"},
                             {"fi": "Erikoinen kookosmaito", "en": "Special coconut milk", "amount": 2, "unit": "can", "section": "canned"},
                             {"fi": "", "en": "salmon fillet", "amount": -1, "unit": "cup"}, "x"]}
        d = draft("Here you go:\n```json\n" + json.dumps(r, ensure_ascii=False) + "\n```\nEnjoy {it}!", ings)
        salmon = ing_id(s, "Lohifilee")
        self.assertEqual([(i.get("ingredient_id"), i.get("amount"), i.get("unit")) for i in d["items"]],
                         [(salmon, 1.5, "kg"), (None, None, None), (None, 2, "tlk"), (salmon, None, "")])
        self.assertTrue(d["items"][1]["heading"])
        self.assertEqual((d["unmatched"], d["items"][2]["new"]),              # never quietly plain milk
                         (1, {"name_fi": "Erikoinen kookosmaito", "name_en": "Special coconut milk", "section": "canned"}))
        self.assertEqual((d["name_fi"], d["season"], d["portions"], d["prep_min"], d["source_url"]),
                         ("Kookoskeitto \u201dtulinen\u201d", "any", 1.5, None, ""))
        self.assertEqual(d["steps"][0]["text_en"], "Peel and dice the potatoes.")
        # the draft can be saved once the missing ingredient is chosen
        d["items"][2]["ingredient_id"] = salmon
        self.assertEqual(len(s.save_recipe(d)["items"]), 4)
        # curly quotes from a phone; then what can't be read
        self.assertEqual(draft('{\u201cname_en\u201d: \u201cSoup\u201d, \u201cingredients\u201d: []}', ings)["name_en"], "Soup")
        one = json.dumps(EXAMPLE)
        for bad, why in (("", "Paste the recipe"), ("hello", "No recipe"), (one[:-40], "No recipe"), (one + one, "one recipe at a time"),
                         ("{" * 5000, "No recipe"), (None, "Paste the recipe")):
            with self.subTest(bad=str(bad)[:20]), self.assertRaisesRegex(ValueError, why):
                draft(bad, ings)

    def test_never_the_home_network(self):
        from app.webimport import fetch
        for url in ("http://127.0.0.1:8081/", "http://192.168.1.10/", "file:///etc/passwd", "http://localhost/"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                fetch(url)


class AddUpTest(unittest.TestCase):
    def test_units(self):
        from app.groceries import add_up
        a = lambda amt, u: {"amount": amt, "unit": u}  # noqa: E731
        self.assertEqual(add_up([(200, "g"), (0.5, "kg")], "kg"), [a(0.7, "kg")])
        self.assertEqual(add_up([(200, "g"), (300, "g")], ""), [a(500, "g")])          # the unit the recipes used
        self.assertEqual(add_up([(800, "g"), (0.5, "kg")], ""), [a(1.3, "kg")])
        self.assertEqual(add_up([(2, "tl"), (1, "rkl")], ""), [a(25, "ml")])
        self.assertEqual(add_up([(1.5, "dl"), (1, "l")], "l"), [a(1.15, "l")])
        self.assertEqual(add_up([(2, ""), (1, "kpl")], "kpl"), [a(3, "kpl")])           # "2 eggs" are pieces
        self.assertEqual(add_up([(500, "g"), (2, "kpl")], "kpl"), [a(2, "kpl"), a(500, "g")])   # can't be added
        self.assertEqual(add_up([(None, ""), (None, "")], ""), [])
        self.assertEqual(add_up([(None, ""), (1, "tl")], ""), [a(1, "tl")])
        self.assertEqual(add_up([(466.666, "g")], "g"), [a(467, "g")])
        self.assertEqual(add_up([(5.25, "kpl"), (0.5, "tlk")], "kpl"), [a(6, "kpl"), a(1, "tlk")])   # whole pieces
        # package sizes, in the unit we buy it in: 438 g in 400 g packs is 2; 410 g is still 1 (within 5 %)
        self.assertEqual(add_up([(438, "g")], "g", 400), [{"amount": 438, "unit": "g", "packs": 2, "pack": 400}])
        self.assertEqual(add_up([(410, "g")], "g", 400)[0]["packs"], 1)
        self.assertEqual(add_up([(8, "kpl"), (2, "dl")], "kpl", 6), [{"amount": 8, "unit": "kpl", "packs": 2, "pack": 6}, a(2, "dl")])

    def test_due(self):
        from app.groceries import is_due
        self.assertTrue(is_due("week", None, "2027-01-16"))
        self.assertTrue(is_due("week", "2027-01-09", "2027-01-16"))
        self.assertFalse(is_due("2weeks", "2027-01-09", "2027-01-16"))
        self.assertTrue(is_due("2weeks", "2027-01-02", "2027-01-16"))
        self.assertFalse(is_due("month", "2026-12-26", "2027-01-16"))
        self.assertTrue(is_due("month", "2026-12-19", "2027-01-16"))
        self.assertFalse(is_due("ask", None, "2027-01-16"))


class GroceryTest(PlannerTest):
    """The grocery list from a plan. Runs on the planner's setup (the family, fish and rice)."""

    def setUp(self):
        super().setUp()
        from app.groceries import Groceries
        self.g = Groceries(self.store.db, self.store, self.settings, self.planner)
        self.milk = ing_id(self.store, "Maito")
        self.salt = ing_id(self.store, "Suola")

    def line(self, v, name_en, lst="main"):
        return next((x for x in v["lines"] if x["en"] == name_en and x["list"] == lst), None)

    # the planner's tests don't run twice
    test_frame = test_attendance_defaults = test_suggest_follows_the_rules = None
    test_scale_kids_and_warnings = test_extra_run_and_swap_and_lock = test_people_and_day_type = test_history = None
    test_confirmed_week_is_locked = None

    def test_list_from_plan(self):
        stew = self.store.save_recipe({"name_fi": "Pata", "portions": 4, "keeps_days": 2, "items": [
            {"ingredient_id": self.rice, "amount": 2, "unit": "dl"}, {"ingredient_id": self.salt, "amount": 1, "unit": "tl"},
            {"ingredient_id": self.milk, "amount": 5, "unit": "dl"}]})["id"]
        fish = self.store.save_recipe({"name_fi": "Lohi", "portions": 4, "keeps_days": 1, "items": [
            {"ingredient_id": self.fish, "amount": 400, "unit": "g"}, {"ingredient_id": self.rice, "amount": 1, "unit": "dl"}]})["id"]
        hot = self.store.save_recipe({"name_fi": "Tulinen", "portions": 4, "keeps_days": 1, "not_for_kids": True, "items": [
            {"ingredient_id": self.rice, "amount": 1, "unit": "dl"}]})["id"]
        pid = self.planner.create({"start": self.START.isoformat(), "suggest": False})["plan"]["id"]
        # Mon dinner + Tue lunch: 4.6 portions → ×1.25. Thu dinner fish (+ Fri lunch: ×1.25) → the extra run
        self.planner.save_session({"plan_id": pid, "recipe_id": stew, "slots": [
            {"date": "2027-01-18", "meal": "dinner"}, {"date": "2027-01-19", "meal": "lunch"}]})
        self.planner.save_session({"plan_id": pid, "recipe_id": fish, "slots": [{"date": "2027-01-21", "meal": "dinner"}]})
        self.planner.save_session({"plan_id": pid, "recipe_id": hot, "slots": [{"date": "2027-01-17", "meal": "dinner"}]})
        self.planner.set_status({"id": pid, "confirmed": True})
        v = self.g.view()                                  # the confirmed plan is found by itself
        self.assertEqual(v["plan"]["id"], pid)
        self.assertEqual(v["extra_run"], "2027-01-21")
        fish_line = self.line(v, "Test fish", "extra")
        self.assertEqual((fish_line["amounts"], fish_line["recipes"]), ([{"amount": 500, "unit": "g"}], [{"fi": "Lohi", "en": ""}]))
        self.assertIsNone(self.line(v, "Test fish", "main"))
        # rice: 2 dl × 1.25 + 1 dl × 1.25 (the fish's rice doesn't spoil: main shop) + 1 dl × the hot dish's scale
        scale = {s["recipe_id"]: s["scale"] for s in self.planner.view(pid)["plan"]["sessions"]}
        self.assertEqual(scale[fish], 1.25)
        self.assertEqual(self.line(v, "Test rice")["amounts"], [{"amount": 2.5 + 1.25 + scale[hot], "unit": "dl"}])
        self.assertTrue(self.line(v, "Salt")["pantry"])
        self.assertEqual(self.line(v, "Piltti baby food")["amounts"], [{"amount": 2, "unit": "prk"}])   # Sun dinner + Mon lunch
        # milk is bought in litres: 5 dl × 1.25
        self.assertEqual(self.line(v, "Milk")["amounts"], [{"amount": 0.62, "unit": "l"}])

        # ticks stay when the line is still the same; a bigger amount shows the line again
        v = self.g.tick({"plan": pid, "key": self.line(v, "Milk")["key"], "ticked": True})
        self.assertTrue(self.line(v, "Milk")["ticked"])
        sid = next(s["id"] for s in self.planner.view(pid)["plan"]["sessions"] if s["recipe_id"] == stew)
        self.planner.set_status({"id": pid, "confirmed": False})
        self.planner.save_session({"id": sid, "recipe_id": stew, "slots": [
            {"date": "2027-01-18", "meal": "dinner"}, {"date": "2027-01-19", "meal": "lunch"}], "scale": 2})
        self.planner.set_status({"id": pid, "confirmed": True})
        ln = self.line(self.g.view(pid), "Milk")
        self.assertEqual((ln["ticked"], ln["was"], ln["amounts"]), (False, [{"amount": 0.62, "unit": "l"}], [{"amount": 1, "unit": "l"}]))
        with self.assertRaisesRegex(ValueError, "no longer"):
            self.g.tick({"plan": pid, "key": "i99999:main", "ticked": True})

        # own items: from the dictionary they join the recipe line, own text is its own line
        v = self.g.add({"plan": pid, "ingredient_id": self.milk, "amount": 1, "unit": "l"})
        self.assertEqual(self.line(v, "Milk")["amounts"], [{"amount": 2, "unit": "l"}])
        v = self.g.add({"plan": pid, "text_fi": "Vessapaperi", "amount": 1, "unit": "pkt"})
        own = next(x for x in v["lines"] if x["fi"] == "Vessapaperi")
        self.assertEqual((own["section"], own["amounts"], own["key"]), ("other", [{"amount": 1, "unit": "pkt"}], "tvessapaperi:main"))
        self.assertIsNone(v["suggest_regular"])
        v = self.g.remove({"id": own["items"][0]["id"]})
        self.assertFalse(any(x["fi"] == "Vessapaperi" for x in v["lines"]))
        with self.assertRaisesRegex(ValueError, "name"):
            self.g.add({"plan": pid, "text_fi": " "})
        # a package size from the dictionary
        self.store.save_ingredient({**self.store.ingredient(self.fish), "buy_unit": "g", "pack_size": 400})
        ln = self.line(self.g.view(pid), "Test fish", "extra")
        self.assertEqual((ln["amounts"][0]["packs"], ln["amounts"][0]["pack"]), (2, 400))

    def test_added_weeks(self):
        from unittest import mock
        server = App(Config(db_path=Path("unused/x.db")), self.store, self.settings, self.planner)
        g = server.groceries
        essi = next(m["id"] for m in self.settings.members() if m["name"] == "Essi")
        reg = g.save_regular({"ingredient_id": self.milk, "amount": 1, "unit": "l", "every": "week"})["regulars"][0]

        def on(day):
            return mock.patch.object(self.settings, "today", return_value=date.fromisoformat(day))

        def names(v):
            return [x["en"] or x["fi"] for w in v["weeks"] for x in w["items"]]

        def starts(v):
            return [w["start"] for w in v["weeks"]]
        with on("2027-01-11"):                              # a Monday, no plans at all
            v = g.view()
            self.assertEqual((v["plan"], v["weeks"], v["new_week"]), (None, [], "2027-01-09"))
            with self.assertRaisesRegex(ValueError, "have changed"):
                g.week_add({"start": "2027-01-16"})
            v = g.week_add({"start": "2027-01-09"})
            self.assertEqual((starts(v), v["weeks"][0]["end"], v["new_week"]), (["2027-01-09"], "2027-01-16", "2027-01-16"))
            self.assertEqual(g.week_add({"start": "2027-01-09"}), v)         # both pressed the button
            g.week_remove({"start": "2027-01-09"})
            self.assertEqual(g.view()["new_week"], "2027-01-09")
            g.week_add({"start": "2027-01-09"})
            w = "2027-01-16"
            g.week_add({"start": w})
            g.next_add({"week": "2027-01-09", "text_fi": "Sitruuna"})
            v = g.next_add({"week": w, "ingredient_id": self.milk, "amount": 2, "unit": "l"})
            self.assertFalse(v["already"])
            v = g.next_add({"week": w, "text_fi": "Hammastikut", "for": [essi], "shop": 3})
            self.assertEqual((v["weeks"][1]["items"][1]["for"], v["weeks"][1]["items"][1]["shop"]), (["Essi"], 3))
            v = g.next_add({"week": w, "text_fi": "hammastikut"})      # again: no second row, nothing forgotten
            self.assertEqual((v["already"], len(v["weeks"][1]["items"]), v["weeks"][1]["items"][1]["for"]), (True, 2, ["Essi"]))
            v = g.view()
            self.assertEqual((v["plan"], names(v), v["new_week"]), (None, ["Sitruuna", "Milk", "Hammastikut"], "2027-01-23"))
            with self.assertRaisesRegex(ValueError, "items on it"):
                g.week_remove({"start": w})
            g.week_add({"start": "2027-01-23"})
            g.next_add({"week": "2027-01-23", "text_fi": "Myohemmin"})
            pid = self.planner.create({"start": "2027-01-16", "suggest": False})["plan"]["id"]
            self.assertEqual(len(names(g.view())), 4)      # a draft doesn't take them
            server.plan_status(None, {"id": pid, "confirmed": True})
            v = g.view(pid)
            # it took its own, and what was left on the week that began without a menu; the later week keeps its own
            self.assertEqual((starts(v), names(v), v["new_week"]), (["2027-01-23"], ["Myohemmin"], "2027-01-30"))
            self.assertTrue(any(x["fi"] == "Sitruuna" for x in v["lines"]))
            self.assertEqual(self.line(v, "Milk")["amounts"], [{"amount": 2, "unit": "l"}])
            own = next(x for x in v["lines"] if x["fi"] == "Hammastikut")
            self.assertEqual((own["for"], own["shop"]), (["Essi"], 3))
            more = g.more(pid)
            self.assertTrue(next(r for r in more["regulars"] if r["id"] == reg["id"])["on_list"])
            self.assertEqual([x["fi"] for x in more["own"]], ["Sitruuna", "Maito", "Hammastikut"])
            w = "2027-01-23"
            g.next_remove({"id": v["weeks"][0]["items"][0]["id"]})
            with self.assertRaisesRegex(ValueError, "confirmed already"):
                g.next_add({"week": "2027-01-16", "text_fi": "Nope"})
        with on("2027-01-20"):                              # midweek: confirming this week again takes nothing
            v = g.next_add({"week": w, "text_fi": "Talouspaperi"})
            g.next_add({"week": w, "text_fi": "Patterit"})
            server.plan_status(None, {"id": pid, "confirmed": False})
            server.plan_status(None, {"id": pid, "confirmed": True})
            self.assertEqual(names(g.view()), ["Talouspaperi", "Patterit"])
            v = g.next_move({"id": v["id"], "plan": pid})   # needed already
            self.assertEqual(names(v), ["Patterit"])
            self.assertTrue(any(x["fi"] == "Talouspaperi" for x in v["lines"]))
            p2 = self.planner.create({"start": "2027-01-23", "suggest": False})["plan"]["id"]
            server.plan_status(None, {"id": p2, "confirmed": True})
            self.assertEqual(names(g.view()), [])
            g.add({"plan": p2, "text_fi": "Ostettu"})
            g.tick({"plan": p2, "key": "tostettu:main", "ticked": True})
            server.plan_status(None, {"id": p2, "confirmed": False})
            server.plan_delete(None, {"id": p2})            # planned again: what we added isn't lost
            v = g.view()
            self.assertEqual(names(v), ["Patterit"])
            self.assertEqual(starts(v), [w])
            rid = v["weeks"][0]["items"][0]["id"]
            v = g.next_link({"id": rid, "ingredient_id": self.salt})
            self.assertEqual(v["weeks"][0]["items"][0]["ingredient_id"], self.salt)
            self.assertEqual(names(g.next_remove({"id": rid})), [])
            with self.assertRaises(ValueError):
                g.next_remove({"id": rid})
            # the Add window for next week: nothing is there twice, and what's bad adds nothing
            more = g.more(w)
            self.assertEqual((more["plan"], more["extra_run"], more["own"]), (0, None, []))
            with self.assertRaises(ValueError):
                g.next_more({"week": w, "items": [{"text_fi": "Ok"}, {"ingredient_id": 99999}]})
            self.assertEqual(names(g.view()), [])
            v = g.next_more({"week": w, "items": [{"ingredient_id": self.milk, "amount": "2", "unit": "l"}, {"text_fi": "Teippi", "shop": 5}]})
            self.assertEqual([(x["fi"], x["amount"], x["shop"]) for x in v["weeks"][0]["items"]], [("Maito", 2, 1), ("Teippi", None, 5)])
            more = g.more(w)
            milk = next(r for r in more["regulars"] if r["id"] == reg["id"])
            # added by hand on the week of the 16th: that counts as bought
            self.assertEqual((milk["on_list"], milk["added"], milk["last"], milk["due"]), (True, False, "2027-01-16", True))
            for x in v["weeks"][0]["items"]:
                g.next_remove({"id": x["id"]})
            self.assertEqual(g.more(pid)["extra_run"], "2027-01-21")
            server.plan_status(None, {"id": pid, "confirmed": False})
            server.plan_delete(None, {"id": pid})           # already shopped for: nothing comes back
            self.assertEqual(names(g.view()), [])
            with self.assertRaises(ValueError):
                g.next_add({"week": w, "text_fi": " "})
            for _ in range(7):
                v = g.week_add({"start": g.view()["new_week"]})
            with self.assertRaisesRegex(ValueError, "At most"):
                g.week_add({"start": v["new_week"]})
        with on("2028-01-01"):                              # long over and empty: gone from the page
            v = g.view()
            self.assertEqual((v["weeks"], v["new_week"]), ([], "2028-01-01"))

    def test_next_list_moves_to_a_week(self):
        """The one "next list" of the older version becomes the week after the last confirmed one."""
        import sqlite3
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "old.db"
            con = sqlite3.connect(path)
            con.executescript("".join(MIGRATIONS[:11]) + "PRAGMA user_version=11;"
                              "INSERT INTO plans(start, shop_day, status) VALUES('2090-01-07', 'sat', 'confirmed');"
                              "INSERT INTO next_items(text_fi, added) VALUES('Hammastahna', '2090-01-09');")
            con.close()
            db = DB(path)
            try:
                self.assertEqual([r["week"] for r in db.query("SELECT week FROM next_items")], ["2090-01-14"])
                self.assertEqual([r["start"] for r in db.query("SELECT start FROM grocery_weeks")], ["2090-01-14"])
            finally:
                db._conn.close()

    def test_which_week_is_shown(self):
        from unittest import mock
        salty = self.store.save_recipe({"name_fi": "Suolainen", "portions": 4, "keeps_days": 1, "items": [
            {"ingredient_id": self.salt, "amount": 1, "unit": "tl"}]})["id"]

        def plan(start):
            pid = self.planner.create({"start": start, "suggest": False})["plan"]["id"]
            self.g.add({"plan": pid, "ingredient_id": self.milk})
            # salt is a pantry item: only "check at home", so it needn't be ticked
            self.planner.save_session({"plan_id": pid, "recipe_id": salty, "slots": [{"date": start, "meal": "dinner"}]})
            self.planner.set_status({"id": pid, "confirmed": True})
            return pid

        def shown(day):
            with mock.patch.object(self.settings, "today", return_value=date.fromisoformat(day)):
                return self.g.view()["plan"]["id"]
        old = plan("2027-01-16")
        self.assertEqual([shown(d) for d in ("2027-01-10", "2027-01-20", "2027-01-23", "2027-02-10")], [old] * 4)
        new = plan("2027-01-23")
        self.assertEqual(shown("2027-01-22"), old)
        self.assertEqual(shown("2027-01-23"), new)              # the Saturday both periods share
        self.assertEqual(shown("2027-01-25"), new)
        milk = self.line(self.g.view(old), "Milk")
        self.g.tick({"plan": old, "key": milk["key"], "ticked": True})
        self.assertEqual(shown("2027-01-20"), new)              # everything bought: the next list
        self.g.tick({"plan": new, "key": self.line(self.g.view(new), "Milk")["key"], "ticked": True})
        self.assertEqual(shown("2027-01-25"), new)              # no next list: stays
        later = plan("2027-02-13")
        self.assertEqual(shown("2027-02-05"), later)            # a gap between periods
        self.settings.save({"settings": {"shop_day": "fri"}})
        friday = plan("2027-02-20")
        self.assertEqual((shown("2027-02-18"), shown("2027-02-19")), (later, friday))

    def test_regular_items(self):
        reg = self.g.save_regular({"ingredient_id": self.milk, "amount": 2, "unit": "l", "every": "week"})["regulars"]
        coffee = self.g.save_regular({"text_fi": "Kahvi", "text_en": "Coffee", "amount": 1, "unit": "pkt", "every": "2weeks"})
        coffee_id = next(r["id"] for r in coffee["regulars"] if r["text_en"] == "Coffee")
        self.g.save_regular({"text_fi": "Kynttilät", "every": "ask"})
        with self.assertRaises(ValueError):
            self.g.save_regular({"text_fi": "X", "every": "daily"})
        p1 = self.planner.create({"start": self.START.isoformat(), "suggest": False})["plan"]["id"]
        r = {x["text_en"] or x["text_fi"]: x for x in self.g.regulars_for(p1)["regulars"]}
        self.assertEqual((r["Milk"]["due"], r["Coffee"]["due"], r["Kynttilät"]["due"]), (True, True, False))
        v = self.g.set_regulars({"plan": p1, "ids": [x["id"] for x in r.values() if x["due"]]})
        self.planner.set_status({"id": p1, "confirmed": True})
        self.assertEqual(self.line(v, "Milk")["amounts"], [{"amount": 2, "unit": "l"}])
        self.assertTrue(self.line(v, "Coffee")["regular"])
        # next week milk is due again, coffee isn't; the week after that, coffee is
        p2 = self.planner.create({"start": "2027-01-23", "suggest": False})["plan"]["id"]
        r = {x["text_en"] or x["text_fi"]: x for x in self.g.regulars_for(p2)["regulars"]}
        self.assertEqual((r["Milk"]["due"], r["Coffee"]["due"], r["Milk"]["last"]), (True, False, "2027-01-16"))
        self.g.set_regulars({"plan": p2, "ids": [reg[0]["id"]]})
        self.planner.set_status({"id": p2, "confirmed": True})
        p3 = self.planner.create({"start": "2027-01-30", "suggest": False})["plan"]["id"]
        self.assertTrue(next(x for x in self.g.regulars_for(p3)["regulars"] if x["id"] == coffee_id)["due"])
        # setting the list again removes what's no longer chosen
        v = self.g.set_regulars({"plan": p1, "ids": []})
        self.assertIsNone(self.line(v, "Milk"))

    def test_own_item_three_weeks_in_a_row(self):
        for i, start in enumerate(("2027-01-02", "2027-01-09", "2027-01-16")):
            pid = self.planner.create({"start": start, "suggest": False})["plan"]["id"]
            v = self.g.add({"plan": pid, "text_fi": "vessapaperi", "list": "main"})
            self.assertEqual(v["suggest_regular"] is not None, i == 2, start)
        self.g.save_regular({**v["suggest_regular"], "every": "2weeks"})
        pid = self.planner.create({"start": "2027-01-23", "suggest": False})["plan"]["id"]
        self.assertIsNone(self.g.add({"plan": pid, "text_fi": "Vessapaperi"})["suggest_regular"])   # it's regular now

    def test_preserving_leaves_out_the_garden(self):
        beet = ing_id(self.store, "Punajuuri")
        vinegar = self.store.save_ingredient({"name_fi": "Etikka", "name_en": "Vinegar", "section": "spices"})["id"]
        pickle = self.store.save_recipe({"name_fi": "Punajuuret", "category": "preserve", "portions": 10, "keeps_days": 30,
                                         "items": [{"ingredient_id": beet, "amount": 2, "unit": "kg"},
                                                   {"ingredient_id": vinegar, "amount": 3, "unit": "dl"}]})["id"]
        pid = self.planner.create({"start": self.START.isoformat(), "suggest": False})["plan"]["id"]
        self.planner.save_session({"plan_id": pid, "recipe_id": pickle, "slots": []})
        v = self.g.view(pid)
        self.assertEqual([x["en"] for x in v["lines"]], ["Vinegar"])

    def test_store_order(self):
        order = self.g.set_order({"order": ["dairy", "produce"]})["section_order"]
        self.assertEqual(order[:3], ["dairy", "produce", "bread"])
        with self.assertRaises(ValueError):
            self.g.set_order({"order": ["nope"]})

    def test_details_on_items(self):
        from unittest import mock
        from app.groceries import join_notes
        self.assertEqual((join_notes("", "AA"), join_notes("AA", "AAA"), join_notes("AA, AAA", "aa"), join_notes("AA", "")),
                         ("AA", "AA, AAA", "AA, AAA", "AA"))
        pid = self.planner.create({"start": self.START.isoformat(), "suggest": False})["plan"]["id"]
        self.planner.set_status({"id": pid, "confirmed": True})
        # batteries, of two kinds: one line, both details on it
        self.g.add({"plan": pid, "text_fi": "Paristot", "amount": 4, "unit": "kpl", "note": " AA "})
        v = self.g.add({"plan": pid, "text_fi": "Paristot", "amount": 2, "unit": "kpl", "note": "AAA"})
        ln = next(x for x in v["lines"] if x["fi"] == "Paristot")
        self.assertEqual((ln["notes"], [x["note"] for x in ln["items"]], ln["amounts"]), (["AA", "AAA"], ["AA", "AAA"], [{"amount": 6, "unit": "kpl"}]))
        with self.assertRaisesRegex(ValueError, "at most"):
            self.g.add({"plan": pid, "text_fi": "Paristot", "note": "x" * 121})
        # a regular item keeps its details, and they go on the list with it
        reg = self.g.save_regular({"ingredient_id": self.milk, "amount": 2, "unit": "l", "every": "week", "note": "laktoositon"})["regulars"][0]
        self.assertEqual(reg["note"], "laktoositon")
        v = self.g.set_regulars({"plan": pid, "ids": [reg["id"]]})
        self.assertEqual(self.line(v, "Milk")["notes"], ["laktoositon"])
        # collected on a week without a menu: added again with other details, then onto the week's list
        with mock.patch.object(self.settings, "today", return_value=date(2027, 1, 11)):
            self.planner.set_status({"id": pid, "confirmed": False})
            self.planner.delete(pid)
            self.g.week_add({"start": "2027-01-09"})
            self.g.week_add({"start": "2027-01-16"})
            self.g.next_add({"week": "2027-01-16", "text_fi": "Paristot", "note": "AA"})
            v = self.g.next_add({"week": "2027-01-16", "text_fi": "paristot", "note": "9 V"})
            self.assertEqual(v["weeks"][1]["items"][0]["note"], "AA, 9 V")
            pid = self.planner.create({"start": "2027-01-16", "suggest": False})["plan"]["id"]
            self.planner.set_status({"id": pid, "confirmed": True})
            self.g.week_confirmed(pid)
            ln = next(x for x in self.g.view(pid)["lines"] if x["fi"] == "Paristot")
            self.assertEqual(ln["notes"], ["AA, 9 V"])

    def test_or_ingredients(self):
        new = lambda fi, en: self.store.save_ingredient({"name_fi": fi, "name_en": en})["id"]    # noqa: E731
        butter, marg, oil = new("Testivoi", "T butter"), new("Testimargariini", "T margarine"), new("Testiöljy", "T oil")
        cake = self.store.save_recipe({"name_fi": "Kakku", "category": "baked", "portions": 8, "keeps_days": 3, "items": [
            {"ingredient_id": butter, "amount": 200, "unit": "g", "alt": True},      # nothing above it: not an "or"
            {"ingredient_id": marg, "amount": 200, "unit": "g", "alt": True},
            {"ingredient_id": oil, "amount": 1, "unit": "dl", "alt": True},          # butter, margarine or oil
            {"heading": True, "note_fi": "Pinnalle"},
            {"ingredient_id": self.milk, "amount": 1, "unit": "dl", "alt": True},    # after a heading: not an "or"
            {"ingredient_id": self.rice, "amount": 1, "unit": "dl"}]})
        self.assertEqual([it["alt"] for it in cake["items"]], [False, True, True, False, False, False])
        plain = self.recipe("Muu pata")
        listed = {r["id"]: r["has_options"] for r in self.store.recipes()}          # the planner asks about these
        self.assertEqual((listed[cake["id"]], listed[plain]), (True, False))
        pid = self.planner.create({"start": self.START.isoformat(), "suggest": False})["plan"]["id"]
        self.planner.save_session({"plan_id": pid, "recipe_id": cake["id"], "slots": []})
        v = self.g.view(pid)
        names = lambda v: sorted(x["en"] for x in v["lines"])                         # noqa: E731
        self.assertEqual(names(v), ["Milk", "T butter", "Test rice"])                  # the recipe's first by default
        self.assertEqual(len(v["choices"]), 1)
        grp = v["choices"][0]["groups"]
        self.assertEqual(([o["name_en"] for o in grp[0]["options"]], grp[0]["chosen"]), (["T butter", "T margarine", "T oil"], butter))
        v = self.g.choose({"plan": pid, "recipe": cake["id"], "ingredient": oil})
        self.assertEqual((names(v), v["choices"][0]["groups"][0]["chosen"]), (["Milk", "T oil", "Test rice"], oil))
        self.assertEqual(self.line(v, "T oil")["amounts"], [{"amount": 1, "unit": "dl"}])
        v = self.g.choose({"plan": pid, "recipe": cake["id"], "ingredient": marg})
        self.assertEqual(names(v), ["Milk", "T margarine", "Test rice"])
        self.assertEqual(self.store.db.query("SELECT count(*) AS n FROM grocery_choices")[0]["n"], 1)
        self.assertEqual(self.g.more(pid)["choices"][0]["groups"][0]["chosen"], marg)     # the Add window shows it too
        with self.assertRaisesRegex(ValueError, "no such option"):
            self.g.choose({"plan": pid, "recipe": cake["id"], "ingredient": self.milk})
        other = self.recipe("Muu")
        with self.assertRaisesRegex(ValueError, "isn't on this week"):
            self.g.choose({"plan": pid, "recipe": other, "ingredient": butter})


class ShopTest(GroceryTest):
    """The list covers more than food: kinds of shop, items bought in several, and who they're for."""
    test_list_from_plan = test_regular_items = test_own_item_three_weeks_in_a_row = None
    test_details_on_items = test_or_ingredients = None

    def setUp(self):
        super().setUp()
        from app.seed import seed_shop_items
        self.assertGreater(seed_shop_items(self.store.db), 20)
        self.assertEqual(seed_shop_items(self.store.db), 0)            # only once
        self.diapers, self.shampoo = ing_id(self.store, "Vaipat"), ing_id(self.store, "Shampoo")
        self.essi, self.partner, self.kid = (m["id"] for m in self.settings.members())

    def test_starter_items(self):
        g = self.store.ingredient(self.diapers)
        self.assertEqual((g["section"], g["per_person"], g["shops"]), ("baby_care", True, [1, 3]))
        self.assertEqual(self.store.ingredient(self.milk)["shops"], [1])          # none set: the grocery store
        g = self.store.save_ingredient({**g, "shops": [3]})
        self.assertEqual(g["shops"], [3])
        with self.assertRaises(ValueError):
            self.store.save_ingredient({**g, "shops": []})
        with self.assertRaises(ValueError):
            self.store.save_ingredient({**g, "shops": [99]})

    def test_lines_have_shops_and_people(self):
        self.recipe("Kalakeitto", perishable=True)
        pid = self.planner.create({"start": self.START.isoformat()})["plan"]["id"]
        self.g.add({"plan": pid, "ingredient_id": self.shampoo, "for": [self.partner, self.essi]})
        self.g.add({"plan": pid, "ingredient_id": self.shampoo, "for": [self.essi]})
        v = self.g.add({"plan": pid, "ingredient_id": self.diapers, "for": [self.kid], "amount": 1, "unit": "pkt"})
        sh = self.line(v, "Shampoo")
        self.assertEqual((sh["for"], sh["shop"], sh["shops"]), (["Essi", "Partner"], 1, [1, 3]))
        self.assertEqual({tuple(x["shops"]) for x in v["lines"] if x["en"] == "Test fish"}, {(1,)})   # food: the grocery store
        v = self.g.set_shop({"plan": pid, "key": sh["key"], "shop": 3})
        self.assertEqual(self.line(v, "Shampoo")["shop"], 3)
        with self.assertRaises(ValueError):
            self.g.set_shop({"plan": pid, "key": sh["key"], "shop": 4})          # not sold in the clothes shop
        v = self.g.add({"plan": pid, "text_fi": "Talvihaalari", "shop": 4, "for": [self.kid]})
        own = next(x for x in v["lines"] if x["fi"] == "Talvihaalari")
        self.assertEqual((own["shop"], own["for"]), (4, ["Taapero"]))
        with self.assertRaises(ValueError):
            self.g.add({"plan": pid, "ingredient_id": self.shampoo, "for": [999]})
        self.assertEqual({s["id"] for s in v["shops"]}, {1, 2, 3, 4, 5})
        self.assertEqual([m["name"] for m in v["members"]], ["Essi", "Partner", "Taapero"])

    def test_shops_in_settings(self):
        shops = self.settings.shops()
        renamed = [{**s, "name_fi": s["name_fi"] + " X"} if s["id"] == 2 else s for s in shops if s["id"] != 5]
        page = self.settings.save({"shops": [*renamed, {"name_fi": "Eläinkauppa", "name_en": "Pet shop"}]})
        self.assertEqual([s["name_fi"] for s in page["shops"]],
                         ["Ruokakauppa", "Lihakauppa X", "Apteekki", "Vaatekauppa", "Eläinkauppa"])
        self.assertNotIn(5, self.store.ingredient(ing_id(self.store, "Roskapussit"))["shops"])   # with the shop
        with self.assertRaises(ValueError):
            self.settings.save({"shops": [s for s in page["shops"] if not s["main"]]})
        with self.assertRaises(ValueError):
            self.settings.save({"shops": [{"name_fi": ""}]})

    def test_what_we_usually_buy(self):
        deo = ing_id(self.store, "Deodorantti")
        start = date.fromisoformat(self.START.isoformat())
        plans = []
        for week in range(10):
            pid = self.planner.create({"start": (start + timedelta(days=7 * week)).isoformat(), "suggest": False})["plan"]["id"]
            plans.append(pid)
            if week in (0, 4):                      # deodorant every four weeks
                self.g.add({"plan": pid, "ingredient_id": deo, "for": [self.essi]})
            if week == 2:
                self.g.add({"plan": pid, "text_fi": "Kynttilät"})        # once: no pattern yet
            self.planner.set_status({"id": pid, "confirmed": True})
        usual = lambda pid: {x["text_fi"]: x for x in self.g.usual(pid)}   # noqa: E731
        u = usual(plans[6])
        self.assertEqual((u["Deodorantti"]["every_days"], u["Deodorantti"]["due"]), (28, False))   # two weeks since
        self.assertNotIn("Kynttilät", u)
        u = usual(plans[8])
        self.assertTrue(u["Deodorantti"]["due"])
        self.assertEqual(u["Deodorantti"]["for"], [self.essi])
        m = self.g.more(plans[8])
        self.assertEqual(m["usual"][0]["text_fi"], "Deodorantti")
        # added on "What else?" together with a regular item; then it's no longer offered for that week
        reg = self.g.save_regular({"ingredient_id": self.milk, "amount": 2, "unit": "l", "every": "week"})["regulars"][0]
        v = self.g.add_more({"plan": plans[8], "regulars": [reg["id"]],
                             "items": [{"ingredient_id": deo, "for": [self.essi]}, {"text_fi": "Lahja", "shop": 4}]})
        self.assertEqual(self.line(v, "Deodorant")["for"], ["Essi"])
        self.assertTrue(self.line(v, "Milk")["regular"])
        self.assertNotIn("Deodorantti", usual(plans[8]))
        with self.assertRaises(ValueError):          # one bad item: nothing is added
            self.g.add_more({"plan": plans[9], "items": [{"text_fi": "Ok"}, {"ingredient_id": 99999}]})
        self.assertEqual(self.g.view(plans[9])["lines"], [])

    def test_regular_item_for_someone(self):
        r = self.g.save_regular({"ingredient_id": self.diapers, "every": "2months", "for": [self.kid]})["regulars"][0]
        self.assertEqual((r["for"], r["every"]), ([self.kid], "2months"))
        pid = self.planner.create({"start": self.START.isoformat(), "suggest": False})["plan"]["id"]
        v = self.g.set_regulars({"plan": pid, "ids": [r["id"]]})
        self.assertEqual(self.line(v, "Diapers")["for"], ["Taapero"])


class TimerTest(unittest.TestCase):
    def setUp(self):
        self.store = new_store()
        self.settings = Settings(self.store.db, Config().tz)
        self.sent = []
        self.t = Timers(self.store.db, self.settings, sender=lambda *a, **k: self.sent.append((a, k)))

    def set_topic(self, topic, server="https://ntfy.sh"):
        self.settings.save({"settings": {**self.settings.values(), "ntfy_topic": topic, "ntfy_server": server}})

    def test_start_list_dismiss(self):
        v = self.t.start({"seconds": 1200, "name_fi": "Vaihe 3 · 20 min", "name_en": "Step 3 · 20 min",
                          "recipe_id": 999, "click": "javascript:alert(1)"}, now=1000)
        [x] = v["timers"]
        self.assertEqual((x["end_at"], x["total"], x["recipe_id"], x["sent"]), (2200, 1200, None, False))
        self.assertEqual(v["now"], 1000)
        self.assertEqual(self.store.db.query("SELECT click FROM timers")[0]["click"], "")
        self.assertEqual(self.t.dismiss({"id": x["id"]})["timers"], [])
        for bad in ({"seconds": 0}, {"seconds": 25 * 3600}, {"seconds": "x"}, {}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.t.start(bad)

    def test_rings_once_through_ntfy(self):
        self.set_topic("ruokalista-test")
        self.t.start({"seconds": 60, "name_fi": "Pasta · 1 min", "name_en": "Pasta · 1 min",
                      "click": "http://pi:8081/recipes/1"}, now=1000)
        self.assertEqual(self.t.check(now=1059), [])
        self.assertEqual(len(self.t.check(now=1061)), 1)
        self.assertEqual(self.t.check(now=1065), [])          # not again
        [(args, kw)] = self.sent
        self.assertEqual(args[:2], ("https://ntfy.sh", "ruokalista-test"))
        self.assertEqual(args[3], "Pasta · 1 min")            # the same name twice is shown once
        self.assertEqual((kw["priority"], kw["click"]), (5, "http://pi:8081/recipes/1"))
        self.assertTrue(self.t.list(now=1065)["timers"][0]["sent"])
        self.assertEqual(self.t.list(now=1060 + 13 * 3600)["timers"], [])   # forgotten ones go away

    def test_no_topic_or_too_old(self):
        self.t.start({"seconds": 60}, now=1000)
        self.assertEqual(len(self.t.check(now=1100)), 1)       # handled, nothing to send to
        self.set_topic("abc")
        self.t.start({"seconds": 60}, now=2000)
        self.t.check(now=2060 + 3600)                         # the server was off when it ran out
        self.assertEqual(self.sent, [])

    def test_failed_send_is_not_repeated(self):
        self.set_topic("abc")

        def boom(*a, **k):
            raise OSError("no network")
        self.t.sender = boom
        self.t.start({"seconds": 1}, now=1000)
        self.assertEqual(len(self.t.check(now=1002)), 1)
        self.assertIn("no network", self.t.last_error)
        self.assertEqual(self.t.check(now=1004), [])

    def test_settings_check_topic_and_server(self):
        s = self.settings.values()
        self.assertEqual((s["ntfy_server"], s["ntfy_topic"]), ("https://ntfy.sh", ""))
        self.set_topic("my_topic-1", "https://ntfy.example.org/")
        self.assertEqual(self.settings.values()["ntfy_server"], "https://ntfy.example.org")
        for topic, server in (("has space", "https://ntfy.sh"), ("ä", "https://ntfy.sh"), ("ok", "ftp://x")):
            with self.subTest(topic=topic, server=server), self.assertRaises(ValueError):
                self.set_topic(topic, server)
        with self.assertRaises(ValueError):
            self.t.test({"ntfy_topic": ""})
        self.assertEqual(self.t.test({"ntfy_topic": "abc", "ntfy_server": ""}), {"ok": True})
        self.assertEqual(self.sent[-1][0][:2], ("https://ntfy.sh", "abc"))


class ServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import tempfile
        cls.store = new_store()
        cls.tmp = tempfile.TemporaryDirectory()
        cfg = Config(host="127.0.0.1", port=0, db_path=Path(cls.tmp.name) / "test.db")   # photos go next to it
        cls.httpd = make_server(App(cfg, cls.store, Settings(cls.store.db, cfg.tz)))
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.tmp.cleanup()

    def call(self, path, body=None, ctype="application/json"):
        data = None if body is None else body if isinstance(body, bytes) else json.dumps(body).encode()
        req = urllib.request.Request(self.base + path, data=data, headers={"Content-Type": ctype} if data else {})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, r.read(), r.headers
        except urllib.error.HTTPError as e:
            with e:
                return e.code, e.read(), e.headers

    def test_pages(self):
        for path in ("/", "/recipes", "/recipes/new", "/recipes/12", "/recipes/12/edit", "/ingredients", "/settings",
                     "/plan", "/groceries", "/sw.js", "/manifest.webmanifest", "/static/app.js", "/static/icons/icon-192.png"):
            with self.subTest(path=path):
                code, body, _ = self.call(path)
                self.assertEqual(code, 200)
                self.assertTrue(body)
        self.assertEqual(self.call("/static/../server.py")[0], 404)
        self.assertEqual(self.call("/nothing")[0], 404)
        self.assertEqual(page_for("/recipes/12/edit"), "edit/index.html")

    def test_connection_stays_open(self):
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=5)
        self.addCleanup(c.close)

        def ask(method, path, body=None, headers={}):
            c.request(method, path, body, headers)
            r = c.getresponse()
            return r.status, r.read(), r.headers

        js = {"Content-Type": "application/json"}
        self.assertEqual(ask("GET", "/api/vocab")[0], 200)
        sock = c.sock
        code, _, headers = ask("GET", "/static/app.js")
        self.assertEqual(ask("GET", "/static/app.js", headers={"If-Modified-Since": headers["Last-Modified"]})[:2], (304, b""))
        self.assertEqual(ask("POST", "/api/recipes/save", b'{"name_fi": ""}', js)[0], 400)
        self.assertEqual(ask("GET", "/nothing")[0], 404)
        self.assertIs(c.sock, sock)             # all on the same connection
        # a body that wasn't read must not be taken for the next request
        for path, headers in (("/api/recipes/save", {"Content-Type": "text/plain"}), ("/api/nothing", js)):
            code, _, got = ask("POST", path, b"GET /api/vocab HTTP/1.1\r\n\r\n", headers)
            self.assertIn(code, (404, 415))
            self.assertEqual(got["Connection"], "close")
            self.assertEqual(ask("GET", "/api/prefs")[0], 200)

    def test_compression(self):
        import gzip
        for path in ("/api/vocab", "/static/app.js", "/plan"):
            with self.subTest(path=path):
                plain = self.call(path)
                self.assertIsNone(plain[2]["Content-Encoding"])
                req = urllib.request.Request(self.base + path, headers={"Accept-Encoding": "gzip, br"})
                with urllib.request.urlopen(req) as r:
                    packed = r.read()
                    self.assertEqual(r.headers["Content-Encoding"], "gzip")
                self.assertLess(len(packed), len(plain[1]))
                self.assertEqual(gzip.decompress(packed), plain[1])

    def test_service_worker_follows_the_files(self):
        import re
        import shutil
        import tempfile
        from unittest import mock
        from app import server
        text = self.call("/sw.js")[1].decode()
        self.assertIn(f'"ruokalista-{server.static_version()}"', text)
        shell = re.findall(r'"(/[^"]*)"', text[text.index("const SHELL"):text.index("];")])
        for path in shell:                       # one missing file would stop phones from updating
            with self.subTest(path=path):
                self.assertEqual(self.call(path)[0], 200)
        static = ROOT / "app" / "static"
        for f in static.rglob("*"):              # pages never ask the Pi for these: all must be listed
            if f.suffix in (".js", ".css") and f.name != "sw.js":
                self.assertIn("/static/" + f.relative_to(static).as_posix(), shell)
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp).resolve() / "static"
            shutil.copytree(static, copy)
            with mock.patch.object(server, "STATIC", copy):
                before = server.static_version()
                (copy / "plan" / "plan.js").write_text("changed", encoding="utf-8")
                self.assertNotEqual(server.static_version(), before)

    def test_export(self):
        import io
        import sqlite3
        import zipfile
        from app.export import SHARED_TABLES
        db = self.store.db
        rid = self.store.save_recipe({"name_fi": "Vietävä", "portions": 2, "keeps_days": 1, "items": [
            {"ingredient_id": ing_id(self.store, "Riisi"), "amount": 2, "unit": "dl"}], "steps": [{"text_fi": "Keitä."}]})["id"]
        jpeg = b"\xff\xd8\xff" + b"kuva" * 50
        photo = json.loads(self.call(f"/api/photos/upload?recipe={rid}", jpeg, "image/jpeg")[1])["photos"][0]["url"]
        secret = "https://calendar.example/salainen-osoite/basic.ics"
        before = db.get_meta("settings")
        with db.tx() as c:
            c.execute("INSERT INTO meta(key, value) VALUES('settings', ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                      (json.dumps({"calendar_urls": secret, "default_lang": "en"}),))
            c.execute("INSERT INTO members(name, birth_year) VALUES('Salanimi', 1990)")
            c.execute("INSERT INTO next_items(text_fi, added) VALUES('Salatuote', '2031-01-01')")
            c.execute("INSERT INTO holidays(key, name_fi, start, end) VALUES('own_77', 'Salasynttärit', '05-05', '05-05')")
            c.execute("INSERT INTO recipe_holidays(recipe_id, holiday) VALUES(?, 'own_77')", (rid,))
            plan = c.execute("INSERT INTO plans(start, shop_day) VALUES('2031-01-04', 'sat')").lastrowid
            c.execute("INSERT INTO grocery_items(plan_id, text_fi, source) VALUES(?, 'Salaostos', 'own')", (plan,))

        def restored(query):
            code, body, headers = self.call("/api/export?" + query)
            self.assertEqual((code, headers["Content-Type"]), (200, "application/zip"))
            self.assertRegex(headers["Content-Disposition"], r'filename="ruokalista-\w+-\d{4}-\d\d-\d\d\.zip"')
            z = zipfile.ZipFile(io.BytesIO(body))
            self.assertIsNone(z.testzip())
            folder = Path(self.tmp.name) / query.replace("=", "-").replace("&", "-")
            z.extractall(folder)
            return z.namelist(), folder / "ruokalista.db"

        private = [secret, "Salanimi", "Salasynttärit", "Salaostos", "Salatuote"]
        names, path = restored("what=all")
        self.assertIn(photo.lstrip("/"), names)
        raw = path.read_bytes()
        for text in private:
            self.assertIn(text.encode(), raw)
        names, path = restored("what=share")
        self.assertIn(photo.lstrip("/"), names)
        raw = path.read_bytes()
        for text in private:                     # not even in the deleted parts of the file
            self.assertNotIn(text.encode(), raw)
        copy = DB(path)                          # the app starts on it
        self.addCleanup(copy.close)
        self.assertFalse(copy.created)
        self.assertEqual(copy.query("PRAGMA foreign_key_check"), [])
        shared = Store(copy)
        self.assertEqual(len(shared.recipes()), len(self.store.recipes()))
        self.assertEqual(len(shared.ingredients()), len(self.store.ingredients()))
        rec = shared.recipe(rid)
        self.assertEqual((rec["items"][0]["name_fi"], rec["steps"][0]["text_fi"], len(rec["photos"])), ("Riisi", "Keitä.", 1))
        page = Settings(copy, Config().tz).page()
        self.assertEqual((page["members"], page["settings"]["calendar_urls"], page["settings"]["default_lang"]), ([], "", "en"))
        tables = {r["name"] for r in copy.query("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertLessEqual(SHARED_TABLES, tables)
        for t in tables - SHARED_TABLES - {"photos"}:
            self.assertEqual(copy.query(f"SELECT count(*) AS n FROM {t}")[0]["n"], 0, t)
        names, _ = restored("what=share&photos=0")
        self.assertFalse([n for n in names if n.startswith("photos/")])
        self.assertEqual(self.call("/api/export?what=x")[0], 400)
        self.assertEqual(self.call("/api/export")[0], 400)
        with db.tx() as c:                       # the other tests share this database
            c.execute("DELETE FROM meta WHERE key='settings'")
            if before is not None:
                c.execute("INSERT INTO meta(key, value) VALUES('settings', ?)", (before,))
            c.execute("DELETE FROM members WHERE name='Salanimi'")
            c.execute("DELETE FROM next_items")
            c.execute("DELETE FROM holidays WHERE key='own_77'")
            c.execute("DELETE FROM plans WHERE id=?", (plan,))
        self.call("/api/recipes/delete", {"id": rid})

    def test_every_page_file_exists(self):
        static = ROOT / "app" / "static"
        for html in static.rglob("*.html"):
            text = html.read_text(encoding="utf-8")
            import re
            for ref in re.findall(r'(?:src|href)="(/static/[^"]+)"', text):
                with self.subTest(page=html.name, ref=ref):
                    self.assertTrue((static / ref.removeprefix("/static/")).is_file())

    def test_api_round_trip(self):
        code, body, _ = self.call("/api/vocab")
        self.assertEqual(code, 200)
        self.assertIn("units", json.loads(body))
        rice = ing_id(self.store, "Riisi")
        code, body, _ = self.call("/api/recipes/save", {"name_fi": "Riisi", "portions": 2, "keeps_days": 2,
                                                        "items": [{"ingredient_id": rice, "amount": 2, "unit": "dl"}]})
        self.assertEqual(code, 200, body)
        rid = json.loads(body)["id"]
        code, body, _ = self.call(f"/api/recipe?id={rid}")
        self.assertEqual(json.loads(body)["items"][0]["name_en"], "Rice")
        code, body, _ = self.call("/api/recipes/save", {"name_fi": ""})
        self.assertEqual(code, 400)
        self.assertIn("at least one language", json.loads(body)["error"])
        code, body, _ = self.call("/api/recipe?id=nope")
        self.assertEqual(code, 400)

    def test_settings_api(self):
        code, body, _ = self.call("/api/settings")
        self.assertEqual(code, 200)
        self.assertIn("age_groups", json.loads(body))
        code, body, _ = self.call("/api/settings/save", {"settings": {"default_lang": "en"},
                                                          "members": [{"name": "A", "birth_year": 1985}]})
        self.assertEqual(code, 200, body)
        self.assertEqual(json.loads(self.call("/api/prefs")[1])["default_lang"], "en")
        code, body, _ = self.call("/api/days?from=2026-12-24&days=3")
        self.assertEqual([d["type"] for d in json.loads(body)["days"]], ["weekend"] * 3)
        self.assertEqual(self.call("/api/days?days=500")[0], 400)

    def test_groceries_api(self):
        code, body, _ = self.call("/api/groceries")
        self.assertEqual(code, 200, body)
        self.assertIsNone(json.loads(body)["plan"])                   # nothing confirmed yet
        code, body, _ = self.call("/api/regulars/save", {"text_fi": "Kahvi", "text_en": "Coffee", "every": "week"})
        self.assertEqual((code, json.loads(body)["regulars"][-1]["text_en"]), (200, "Coffee"))
        self.assertEqual(self.call("/api/groceries/tick", {"plan": 999, "key": "x"})[0], 400)

    def test_today_api_is_open(self):
        code, body, headers = self.call("/api/today?days=3")
        self.assertEqual((code, len(json.loads(body)["days"])), (200, 3))
        self.assertEqual(headers["Access-Control-Allow-Origin"], "*")             # sahkovahti's page reads it
        self.assertIsNone(self.call("/api/plan")[2]["Access-Control-Allow-Origin"])
        self.assertEqual(self.call("/api/today?days=99")[0], 400)

    def test_photos(self):
        rid = json.loads(self.call("/api/recipes/save", {"name_fi": "Kuvaresepti", "portions": 2, "keeps_days": 1})[1])["id"]
        jpeg = bytes([0xFF, 0xD8, 0xFF, 0xE0]) + b"x" * 1000
        code, body, _ = self.call(f"/api/photos/upload?recipe={rid}&taken=2026-12-05", jpeg, ctype="image/jpeg")
        self.assertEqual(code, 200, body)
        first = json.loads(body)["photos"][0]
        self.assertTrue(first["cover"])                                       # the first one is the cover
        code, body, headers = self.call(first["url"])
        self.assertEqual((code, body, headers["Content-Type"]), (200, jpeg, "image/jpeg"))
        second = json.loads(self.call(f"/api/photos/upload?recipe={rid}", jpeg, ctype="image/jpeg")[1])["photos"]
        new = next(p for p in second if not p["cover"])
        photos = json.loads(self.call("/api/photos/cover", {"id": new["id"]})[1])["photos"]
        self.assertEqual([p["id"] for p in photos if p["cover"]], [new["id"]])
        r = next(x for x in json.loads(self.call("/api/recipes")[1])["recipes"] if x["id"] == rid)
        self.assertEqual(r["cover"], new["url"])
        # deleting the cover: the other one becomes the cover, and the file is gone from the disk
        photos = json.loads(self.call("/api/photos/delete", {"id": new["id"]})[1])["photos"]
        self.assertEqual([(p["id"], p["cover"]) for p in photos], [(first["id"], True)])
        self.assertEqual(self.call(new["url"])[0], 404)
        # not a JPEG, the wrong type, a made-up file name
        self.assertEqual(self.call(f"/api/photos/upload?recipe={rid}", b"GIF89a", ctype="image/jpeg")[0], 400)
        self.assertEqual(self.call(f"/api/photos/upload?recipe={rid}", jpeg, ctype="application/json")[0], 415)
        self.assertEqual(self.call("/photos/../test.db")[0], 404)
        # deleting the recipe deletes its photos' files
        self.call("/api/recipes/delete", {"id": rid})
        self.assertEqual(self.call(first["url"])[0], 404)
        self.assertEqual(list((Path(self.tmp.name) / "photos").iterdir()), [])

    def test_post_needs_json(self):
        code, _, _ = self.call("/api/recipes/delete", {"id": 1}, ctype="text/plain")
        self.assertEqual(code, 415)


if __name__ == "__main__":
    unittest.main()
