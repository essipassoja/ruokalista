"""Fixed choices used across the app, each with its Finnish and English name.

The server checks saved recipes and ingredients against these, and the pages get them from
/api/vocab, so the names live in one place.
"""
from __future__ import annotations

# (key, Finnish, English)
CATEGORIES = [
    ("food", "Ruoka", "Food"),
    ("breakfast", "Aamiainen", "Breakfast"),
    ("baked", "Leivonnainen", "Baked goods"),
    ("drink", "Juoma", "Drink"),
    ("preserve", "Säilöntä", "Preserving"),
]
DAY_TYPES = [
    ("weekday", "Arkiruoka", "Weekday"),
    ("weekend", "Viikonloppuruoka", "Weekend"),
    ("either", "Kumpi tahansa", "Either"),
]
# what kind of dish a food recipe is: a whole meal, a main that needs a side dish, or a side dish
DISHES = [
    ("complete", "Kokonainen ateria", "Complete meal"),
    ("needs_side", "Pääruoka, tarvitsee lisukkeen", "Main dish, needs a side"),
    ("side", "Lisuke", "Side dish"),
]
SEASONS = [
    ("any", "Ympäri vuoden", "Any season"),
    ("summer", "Kesä", "Summer"),
    ("winter", "Talvi", "Winter"),
]
MAIN_INGREDIENTS = [
    ("", "Ei valittu", "Not chosen"),
    ("chicken", "Kana", "Chicken"),
    ("beef", "Nauta", "Beef"),
    ("pork", "Sika", "Pork"),
    ("minced", "Jauheliha", "Minced meat"),
    ("sausage", "Makkara", "Sausage"),
    ("fish", "Kala", "Fish"),
    ("seafood", "Äyriäiset", "Seafood"),
    ("game", "Riista", "Game"),
    ("vegetarian", "Kasvis", "Vegetarian"),
    ("egg", "Kananmuna", "Egg"),
    ("other", "Muu", "Other"),
]
# Store sections, in a default walking order; the order can be changed later in settings.
SECTIONS = [
    ("produce", "Hedelmät ja vihannekset", "Fruit and vegetables"),
    ("bread", "Leipä", "Bread"),
    ("meat", "Liha", "Meat"),
    ("fish", "Kala", "Fish"),
    ("deli", "Leikkeleet", "Cold cuts"),
    ("dairy", "Maito ja jogurtti", "Milk and yoghurt"),
    ("cheese", "Juustot", "Cheese"),
    ("eggs_fats", "Munat ja rasvat", "Eggs and fats"),
    ("ready", "Valmisruoat", "Ready meals"),
    ("frozen", "Pakasteet", "Frozen"),
    ("dry", "Kuivatuotteet", "Dry goods"),
    ("baking", "Leivonta", "Baking"),
    ("spices", "Mausteet ja kastikkeet", "Spices and sauces"),
    ("canned", "Säilykkeet", "Canned food"),
    ("drinks", "Juomat", "Drinks"),
    ("baby", "Vauvanruoat", "Baby food"),
    ("baby_care", "Vauvatarvikkeet", "Baby care"),
    ("hygiene", "Hygienia", "Toiletries"),
    ("cleaning", "Siivous ja pyykki", "Cleaning and laundry"),
    ("household", "Kodintarvikkeet", "Household"),
    ("pharmacy", "Apteekki ja terveys", "Pharmacy and health"),
    ("clothes", "Vaatteet", "Clothes"),
    ("other", "Muut", "Other"),
]
# sections of things that aren't food: not offered as recipe ingredients
NON_FOOD = {"baby_care", "hygiene", "cleaning", "household", "pharmacy", "clothes"}

# Units: key, Finnish, English, kind, size in the kind's base unit (g or ml).
# Units of the same kind can be converted and added together; "count" units cannot.
UNITS = [
    ("g", "g", "g", "mass", 1),
    ("kg", "kg", "kg", "mass", 1000),
    ("ml", "ml", "ml", "volume", 1),
    ("mm", "mm", "spice measure", "volume", 1),  # maustemitta, 1 ml
    ("tl", "tl", "tsp", "volume", 5),
    ("rkl", "rkl", "tbsp", "volume", 15),
    ("cl", "cl", "cl", "volume", 10),
    ("dl", "dl", "dl", "volume", 100),
    ("l", "l", "l", "volume", 1000),
    ("kpl", "kpl", "pcs", "count", None),
    ("kynsi", "kynsi", "clove", "count", None),
    ("viipale", "viipale", "slice", "count", None),
    ("nippu", "nippu", "bunch", "count", None),
    ("ruukku", "ruukku", "pot", "count", None),
    ("pkt", "pkt", "pack", "count", None),
    ("pss", "pss", "bag", "count", None),
    ("prk", "prk", "tub", "count", None),
    ("rs", "rs", "box", "count", None),
    ("tlk", "tlk", "can", "count", None),
    ("plo", "plo", "bottle", "count", None),
    ("ripaus", "ripaus", "pinch", "count", None),
    ("", "", "", "count", None),                 # no unit: "salt", "2 eggs" written as kpl
]

UNIT = {u[0]: u for u in UNITS}


def keys(table) -> set[str]:
    return {row[0] for row in table}


def as_json() -> dict:
    """Everything the pages need, as {key: {fi, en, ...}} lists in display order."""
    pick = lambda table: [{"key": k, "fi": fi, "en": en} for k, fi, en in table]   # noqa: E731
    return {
        "categories": pick(CATEGORIES),
        "day_types": pick(DAY_TYPES),
        "dishes": pick(DISHES),
        "seasons": pick(SEASONS),
        "main_ingredients": pick(MAIN_INGREDIENTS),
        "sections": [{"key": k, "fi": fi, "en": en, "food": k not in NON_FOOD} for k, fi, en in SECTIONS],
        "units": [{"key": k, "fi": fi, "en": en, "kind": kind, "size": size}
                  for k, fi, en, kind, size in UNITS],
    }
