"""Starter ingredient dictionary, loaded once into a brand new database.

Everything here can be changed or deleted on the Ingredients page; the bulk import adds the rest.
"""
from __future__ import annotations

from .db import DB

# (Finnish, English, store section, unit we buy it in, spoils easily, pantry staple)
INGREDIENTS = [
    # fruit and vegetables
    ("Peruna", "Potato", "produce", "kg", False, False),
    ("Sipuli", "Onion", "produce", "kpl", False, False),
    ("Punasipuli", "Red onion", "produce", "kpl", False, False),
    ("Valkosipuli", "Garlic", "produce", "kpl", False, False),
    ("Porkkana", "Carrot", "produce", "kg", False, False),
    ("Tomaatti", "Tomato", "produce", "kpl", False, False),
    ("Kurkku", "Cucumber", "produce", "kpl", False, False),
    ("Paprika", "Bell pepper", "produce", "kpl", False, False),
    ("Kesäkurpitsa", "Courgette", "produce", "kpl", False, False),
    ("Parsakaali", "Broccoli", "produce", "kpl", True, False),
    ("Kukkakaali", "Cauliflower", "produce", "kpl", False, False),
    ("Kaali", "Cabbage", "produce", "kpl", False, False),
    ("Lanttu", "Swede", "produce", "kpl", False, False),
    ("Punajuuri", "Beetroot", "produce", "kg", False, False),
    ("Purjo", "Leek", "produce", "kpl", False, False),
    ("Sienet", "Mushrooms", "produce", "rs", True, False),
    ("Salaatti", "Lettuce", "produce", "ruukku", True, False),
    ("Pinaatti", "Spinach", "produce", "pss", True, False),
    ("Tilli", "Dill", "produce", "ruukku", True, False),
    ("Persilja", "Parsley", "produce", "ruukku", True, False),
    ("Basilika", "Basil", "produce", "ruukku", True, False),
    ("Korianteri", "Coriander", "produce", "ruukku", True, False),
    ("Sitruuna", "Lemon", "produce", "kpl", False, False),
    ("Lime", "Lime", "produce", "kpl", False, False),
    ("Omena", "Apple", "produce", "kpl", False, False),
    ("Banaani", "Banana", "produce", "kpl", False, False),
    ("Inkivääri", "Ginger", "produce", "kpl", False, False),
    # meat and fish
    ("Naudan jauheliha", "Minced beef", "meat", "g", True, False),
    ("Sika-nauta-jauheliha", "Mixed minced meat (pork and beef)", "meat", "g", True, False),
    ("Kanan rintafilee", "Chicken breast fillet", "meat", "g", True, False),
    ("Broilerin suikale", "Chicken strips", "meat", "g", True, False),
    ("Broilerin koipireisi", "Chicken leg", "meat", "kg", True, False),
    ("Porsaan sisäfilee", "Pork tenderloin", "meat", "g", True, False),
    ("Naudan paisti", "Beef roast", "meat", "kg", True, False),
    ("Makkara", "Sausage", "meat", "pkt", False, False),
    ("Pekoni", "Bacon", "meat", "pkt", False, False),
    ("Kinkku (leikkele)", "Ham (sliced)", "deli", "pkt", True, False),
    ("Lohifilee", "Salmon fillet", "fish", "g", True, False),
    ("Kirjolohifilee", "Rainbow trout fillet", "fish", "g", True, False),
    ("Seitifilee", "Pollock fillet", "fish", "g", True, False),
    ("Katkaravut", "Prawns", "frozen", "pss", False, False),
    # milk, cheese, eggs and fats
    ("Maito", "Milk", "dairy", "l", False, False),
    ("Täysmaito", "Whole milk", "dairy", "l", False, False),
    ("Kaurajuoma", "Oat drink", "dairy", "l", False, False),
    ("Kuohukerma", "Whipping cream", "dairy", "dl", False, False),
    ("Ruokakerma", "Cooking cream", "dairy", "dl", False, False),
    ("Kermaviili", "Sour cream", "dairy", "prk", False, False),
    ("Ranskankerma", "Crème fraîche", "dairy", "prk", False, False),
    ("Maustamaton jogurtti", "Plain yoghurt", "dairy", "prk", False, False),
    ("Rahka", "Quark", "dairy", "prk", False, False),
    ("Raejuusto", "Cottage cheese", "dairy", "prk", False, False),
    ("Juustoraaste", "Grated cheese", "cheese", "pss", False, False),
    ("Fetajuusto", "Feta cheese", "cheese", "pkt", False, False),
    ("Parmesaani", "Parmesan", "cheese", "pkt", False, False),
    ("Tuorejuusto", "Cream cheese", "cheese", "prk", False, False),
    ("Mozzarella", "Mozzarella", "cheese", "pss", True, False),
    ("Kananmuna", "Egg", "eggs_fats", "kpl", False, False),
    ("Voi", "Butter", "eggs_fats", "pkt", False, False),
    ("Margariini", "Margarine", "eggs_fats", "prk", False, False),
    # dry goods and baking
    ("Riisi", "Rice", "dry", "pss", False, False),
    ("Puuroriisi", "Porridge rice", "dry", "pss", False, False),
    ("Spagetti", "Spaghetti", "dry", "pkt", False, False),
    ("Makaroni", "Macaroni", "dry", "pkt", False, False),
    ("Pasta", "Pasta", "dry", "pkt", False, False),
    ("Nuudelit", "Noodles", "dry", "pkt", False, False),
    ("Kaurahiutaleet", "Rolled oats", "dry", "pss", False, False),
    ("Punaiset linssit", "Red lentils", "dry", "pss", False, False),
    ("Korppujauho", "Breadcrumbs", "dry", "pss", False, True),
    ("Vehnäjauho", "Wheat flour", "baking", "pss", False, True),
    ("Ruisjauho", "Rye flour", "baking", "pss", False, False),
    ("Sokeri", "Sugar", "baking", "pss", False, True),
    ("Fariinisokeri", "Brown sugar", "baking", "pss", False, False),
    ("Tomusokeri", "Icing sugar", "baking", "pss", False, False),
    ("Leivinjauhe", "Baking powder", "baking", "pss", False, True),
    ("Ruokasooda", "Baking soda", "baking", "pss", False, True),
    ("Kuivahiiva", "Dry yeast", "baking", "pss", False, False),
    ("Tuorehiiva", "Fresh yeast", "baking", "pkt", True, False),
    ("Vaniljasokeri", "Vanilla sugar", "baking", "pss", False, True),
    ("Kaakaojauhe", "Cocoa powder", "baking", "pkt", False, False),
    ("Kardemumma", "Cardamom", "baking", "pss", False, True),
    # spices, oils and sauces
    ("Suola", "Salt", "spices", "pkt", False, True),
    ("Mustapippuri", "Black pepper", "spices", "pss", False, True),
    ("Paprikajauhe", "Paprika powder", "spices", "pss", False, True),
    ("Curryjauhe", "Curry powder", "spices", "pss", False, True),
    ("Kaneli", "Cinnamon", "spices", "pss", False, True),
    ("Oregano", "Oregano", "spices", "pss", False, True),
    ("Laakerinlehti", "Bay leaf", "spices", "pss", False, True),
    ("Maustepippuri", "Allspice", "spices", "pss", False, True),
    ("Kasvisliemikuutio", "Vegetable stock cube", "spices", "pkt", False, True),
    ("Kanaliemikuutio", "Chicken stock cube", "spices", "pkt", False, True),
    ("Lihaliemikuutio", "Beef stock cube", "spices", "pkt", False, True),
    ("Rypsiöljy", "Rapeseed oil", "spices", "plo", False, True),
    ("Oliiviöljy", "Olive oil", "spices", "plo", False, True),
    ("Soijakastike", "Soy sauce", "spices", "plo", False, True),
    ("Sinappi", "Mustard", "spices", "plo", False, False),
    ("Ketsuppi", "Ketchup", "spices", "plo", False, False),
    ("Tomaattipyree", "Tomato purée", "canned", "tlk", False, False),
    ("Tomaattimurska", "Crushed tomatoes", "canned", "tlk", False, False),
    ("Kookosmaito", "Coconut milk", "canned", "tlk", False, False),
    ("Kidneypavut", "Kidney beans", "canned", "tlk", False, False),
    ("Kikherneet", "Chickpeas", "canned", "tlk", False, False),
    # bread and frozen
    ("Ruisleipä", "Rye bread", "bread", "pss", False, False),
    ("Paahtoleipä", "Toast bread", "bread", "pss", False, False),
    ("Tortillalätyt", "Tortilla wraps", "bread", "pkt", False, False),
    ("Pakasteherneet", "Frozen peas", "frozen", "pss", False, False),
    ("Wokkivihannekset", "Frozen stir-fry vegetables", "frozen", "pss", False, False),
    ("Lehtitaikina", "Puff pastry", "frozen", "pkt", False, False),
    # baby food
    ("Piltti", "Piltti baby food", "baby", "prk", False, False),
]


# Everyday things that aren't food, added once (also to a database from before shops):
# (Finnish, English, section, unit we buy it in, ask who it's for, shop ids: 1 grocery store,
# 2 butcher, 3 pharmacy, 4 clothes shop, 5 hardware store; the first is where it goes on the list)
SHOP_ITEMS = [
    ("Vaipat", "Diapers", "baby_care", "pkt", True, (1, 3)),
    ("Kosteuspyyhkeet", "Wet wipes", "baby_care", "pkt", False, (1, 3)),
    ("Vauvan vaatteet", "Baby clothes", "clothes", "kpl", True, (4,)),
    ("Shampoo", "Shampoo", "hygiene", "plo", True, (1, 3)),
    ("Hoitoaine", "Conditioner", "hygiene", "plo", True, (1, 3)),
    ("Suihkusaippua", "Shower gel", "hygiene", "plo", False, (1,)),
    ("Deodorantti", "Deodorant", "hygiene", "kpl", True, (1, 3)),
    ("Hammastahna", "Toothpaste", "hygiene", "kpl", True, (1, 3)),
    ("Hammasharja", "Toothbrush", "hygiene", "kpl", True, (1, 3)),
    ("Käsisaippua", "Hand soap", "hygiene", "plo", False, (1,)),
    ("Partaterät", "Razor blades", "hygiene", "pkt", True, (1, 3)),
    ("Terveyssiteet", "Sanitary pads", "hygiene", "pkt", False, (1, 3)),
    ("Vessapaperi", "Toilet paper", "household", "pkt", False, (1,)),
    ("Talouspaperi", "Kitchen roll", "household", "pkt", False, (1,)),
    ("Nenäliinat", "Tissues", "household", "pkt", False, (1,)),
    ("Roskapussit", "Bin bags", "household", "pkt", False, (1, 5)),
    ("Leivinpaperi", "Baking paper", "household", "pkt", False, (1,)),
    ("Foliot", "Aluminium foil", "household", "pkt", False, (1,)),
    ("Pakastepussit", "Freezer bags", "household", "pkt", False, (1,)),
    ("Paristot", "Batteries", "household", "pkt", False, (1, 5)),
    ("Lamput", "Light bulbs", "household", "kpl", False, (1, 5)),
    ("Pyykinpesuaine", "Laundry detergent", "cleaning", "kpl", False, (1,)),
    ("Huuhteluaine", "Fabric softener", "cleaning", "plo", False, (1,)),
    ("Astianpesuaine", "Washing-up liquid", "cleaning", "plo", False, (1,)),
    ("Konetiskiaine", "Dishwasher tablets", "cleaning", "pkt", False, (1,)),
    ("Yleispuhdistusaine", "All-purpose cleaner", "cleaning", "plo", False, (1, 5)),
    ("WC-puhdistusaine", "Toilet cleaner", "cleaning", "plo", False, (1, 5)),
    ("Siivousliinat", "Cleaning cloths", "cleaning", "pkt", False, (1, 5)),
    ("Tiskiharja", "Dish brush", "cleaning", "kpl", False, (1, 5)),
    ("Särkylääke", "Painkillers", "pharmacy", "pkt", True, (3, 1)),
    ("Laastarit", "Plasters", "pharmacy", "pkt", False, (3, 1)),
    ("Aurinkovoide", "Sunscreen", "pharmacy", "plo", False, (3, 1)),
    ("Vitamiinit", "Vitamins", "pharmacy", "pkt", True, (3, 1)),
    ("Sukat", "Socks", "clothes", "pkt", True, (4, 1)),
    ("Alusvaatteet", "Underwear", "clothes", "pkt", True, (4,)),
]


def seed_shop_items(db: DB) -> int:
    """The everyday non-food items, once: skipped if they were added before, and an item already in
    the dictionary under the same name is left as it is. Returns how many were added."""
    from .store import fold

    if db.get_meta("seeded_shop_items"):
        return 0
    with db.tx() as c:
        have = {fold(r[0]) for r in c.execute("SELECT name_fi FROM ingredients")}
        shops = {r[0] for r in c.execute("SELECT id FROM shops")}
        added = 0
        for fi, en, section, unit, per_person, where in SHOP_ITEMS:
            if fold(fi) in have:
                continue
            gid = c.execute("INSERT INTO ingredients(name_fi, name_en, section, buy_unit, per_person) VALUES(?,?,?,?,?)",
                            (fi, en, section, unit, int(per_person))).lastrowid
            c.executemany("INSERT INTO ingredient_shops(ingredient_id, shop_id, pos) VALUES(?,?,?)",
                          [(gid, s, i) for i, s in enumerate(where) if s in shops])
            added += 1
        c.execute("INSERT INTO meta(key, value) VALUES('seeded_shop_items', '1') "
                  "ON CONFLICT(key) DO UPDATE SET value=excluded.value")
    return added


def seed_ingredients(db: DB):
    with db.tx() as c:
        c.executemany("INSERT INTO ingredients(name_fi, name_en, section, buy_unit, perishable, pantry) "
                      "VALUES(?,?,?,?,?,?)", [(fi, en, s, u, int(p), int(pa)) for fi, en, s, u, p, pa in INGREDIENTS])


def load_seed_recipes(db: DB, store, path) -> int:
    """Add recipes from the bulk-import file (data/seed_recipes.json), if there is one.

    The file holds {"ingredients": [[fi, en, section, unit, perishable, pantry], ...],
    "recipes": [{...recipe fields..., "items": [{"ingredient": "Finnish name", ...}], "steps": [...]}]}.
    Ingredients are matched by their Finnish name and added when missing. A recipe is added once:
    its name is remembered, so one deleted in the app does not come back on the next start.
    Returns how many recipes were added.
    """
    import json
    from pathlib import Path

    from .store import fold

    path = Path(path)
    if not path.exists():
        return 0
    data = json.loads(path.read_text(encoding="utf-8"))
    loaded = set(json.loads(db.get_meta("seed_recipes_loaded") or "[]"))
    todo = [r for r in data.get("recipes", []) if fold(r["name_fi"]) not in loaded]
    if not todo:
        return 0

    ids = {fold(i["name_fi"]): i["id"] for i in db.query("SELECT id, name_fi FROM ingredients")}
    new = {fold(row[0]): row for row in data.get("ingredients", [])}
    existing = {fold(r["name_fi"]) for r in db.query("SELECT name_fi FROM recipes")}
    added = 0
    for rec in todo:
        key = fold(rec["name_fi"])
        if key not in existing:
            items = []
            for it in rec.get("items", []):
                it = dict(it)
                name = it.pop("ingredient", None)
                if name is not None:
                    k = fold(name)
                    if k not in ids:
                        if k not in new:
                            raise ValueError(f"{rec['name_fi']}: unknown ingredient {name!r}")
                        fi, en, section, unit, perishable, pantry = new[k]
                        ids[k] = store.save_ingredient({"name_fi": fi, "name_en": en, "section": section,
                                                        "buy_unit": unit, "perishable": perishable,
                                                        "pantry": pantry})["id"]
                    it["ingredient_id"] = ids[k]
                items.append(it)
            store.save_recipe({**rec, "items": items})
            added += 1
        loaded.add(key)
    db.set_meta("seed_recipes_loaded", json.dumps(sorted(loaded), ensure_ascii=False))
    return added
