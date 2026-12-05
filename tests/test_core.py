"""Run: python3 -m unittest discover -s tests -v   (from the project folder)"""
import json
import sys
import threading
import unittest
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import Config  # noqa: E402
from app.db import DB, MIGRATIONS  # noqa: E402
from app.seed import INGREDIENTS, load_seed_recipes, seed_ingredients  # noqa: E402
from app.server import App, make_server, page_for  # noqa: E402
from app.settings import Settings  # noqa: E402
from app.store import Store, fold  # noqa: E402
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


class SeedRecipesTest(unittest.TestCase):
    def test_load_once(self):
        import tempfile
        s = new_store()
        self.addCleanup(s.db.close)
        data = {"ingredients": [["Raparperi", "Rhubarb", "produce", "kg", True, False]],
                "recipes": [{"name_fi": "Raparperipiirakka", "name_en": "Rhubarb pie", "category": "baked",
                             "portions": 8, "keeps_days": 0,
                             "items": [{"heading": True, "note_fi": "Täyte", "note_en": "Filling"},
                                       {"ingredient": "Raparperi", "amount": 500, "unit": "g"},
                                       {"ingredient": "sokeri", "amount": 2, "unit": "dl"}],
                             "steps": [{"text_fi": "Paista.", "text_en": "Bake."}]}]}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "seed_recipes.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            self.assertEqual(load_seed_recipes(s.db, s, path), 1)
            self.assertEqual(load_seed_recipes(s.db, s, path), 0)          # not twice
            rec = s.recipe(s.recipes()[0]["id"])
            self.assertEqual([i["name_fi"] for i in rec["items"] if not i["heading"]], ["Raparperi", "Sokeri"])
            self.assertTrue(rec["perishable"])                              # the new ingredient spoils easily
            s.delete_recipe(rec["id"])
            self.assertEqual(load_seed_recipes(s.db, s, path), 0)          # a deleted one stays deleted
            self.assertEqual(load_seed_recipes(s.db, s, Path(tmp) / "missing.json"), 0)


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


class ServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = new_store()
        cfg = Config(host="127.0.0.1", port=0)
        cls.httpd = make_server(App(cfg, cls.store, Settings(cls.store.db, cfg.tz)))
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def call(self, path, body=None, ctype="application/json"):
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.base + path, data=data, headers={"Content-Type": ctype} if data else {})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, r.read(), r.headers
        except urllib.error.HTTPError as e:
            with e:
                return e.code, e.read(), e.headers

    def test_pages(self):
        for path in ("/", "/recipes", "/recipes/new", "/recipes/12", "/recipes/12/edit", "/ingredients", "/settings",
                     "/sw.js", "/manifest.webmanifest", "/static/app.js", "/static/icons/icon-192.png"):
            with self.subTest(path=path):
                code, body, _ = self.call(path)
                self.assertEqual(code, 200)
                self.assertTrue(body)
        self.assertEqual(self.call("/static/../server.py")[0], 404)
        self.assertEqual(self.call("/nothing")[0], 404)
        self.assertEqual(page_for("/recipes/12/edit"), "edit/index.html")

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

    def test_post_needs_json(self):
        code, _, _ = self.call("/api/recipes/delete", {"id": 1}, ctype="text/plain")
        self.assertEqual(code, 415)


if __name__ == "__main__":
    unittest.main()
