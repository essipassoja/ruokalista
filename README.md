# Ruokalista — recipes, weekly menu and grocery list

A small home web app for our family's recipes, in **Finnish and English side by side**, so the Finnish
gets learned along the way. The full plan is in [PLAN.md](PLAN.md).

**What works now (version 1):**

- **Recipes**: add, edit, search and browse; name, description, ingredients and steps in both languages;
  category (food / breakfast / baked goods / drink / preserving), weekday or weekend food, season, main ingredient, how long
  leftovers keep, whether it reheats well, "not for kids", favourites
- **Ingredient dictionary**: every ingredient once, in both languages, with its store section, the unit we
  buy it in, "spoils easily" and "always at home". A recipe counts as perishable when any of its ingredients does.
  A new database starts with about a hundred common ingredients.
- **Search in both languages** everywhere: *milk* and *maito* both find **Maito / Milk**, *maito* finds
  *kevytmaito*, and *pahkina* finds *pähkinä*
- **Cooking view**: amounts scaled to any number of portions, tick off ingredients and steps, one step at a time
  in large text, timers from the step text ("simmer 20 min" → ⏱ 20 min), and the screen stays on (over https)
- **FI / EN button** in the header swaps the main language on that device; the other language is always shown
  smaller underneath
- **Settings**: family members (age → portion size, usual lunch days at home), portion sizes by age, summer /
  winter mode, shopping day and the other planning rules, Finnish public holidays (worked out for every year),
  holiday periods, Google Calendar days off, store section order, and the main language for new devices.
  A preview shows the coming four weeks as weekday or weekend days, and why.

- **Weekly menu** (`/plan`): starts with "which days are you home for lunch?" (ticked from the usual days),
  dinners away and guests, then suggests the week: the rules first (summer/winter, weekday/weekend food, food that
  spoils easily cooked at most N days after a shopping trip, at most one "not for kids" dish with Piltti for the
  toddler), then variety, favourites and nothing cooked in the last weeks. Every dinner's leftovers cover the next
  lunch; amounts are scaled to who eats ("cook ×1.25"). Lock, swap, choose yourself, move, change which meals a dish
  covers, switch a day between weekday and weekend, add breakfasts, baking, drinks and preserving, and confirm the
  week. Fresh food cooked late in the week goes on an **extra run** list. Gaps and broken rules are shown, not hidden.

Coming next, in this order: the grocery list, holiday food.
See [PLAN.md](PLAN.md) § 12.

It runs with **only Python 3.11+, no packages to install** (on **Windows** also run `pip install tzdata`).

## Quick start

```bash
cd ruokalista
python3 -m app
```

Open <http://localhost:8081> (or `http://<computer-ip>:8081` from your phone). The database is created in
`data/ruokalista.db` on the first start.

## Run it permanently on the Raspberry Pi

Same as sahkovahti, next to it (sahkovahti uses port 8080, this one 8081):

```bash
sudo cp ruokalista.service /etc/systemd/system/
sudo nano /etc/systemd/system/ruokalista.service   # check User and WorkingDirectory
sudo systemctl enable --now ruokalista
journalctl -u ruokalista -f                          # logs
```

## Use it on the phone, at home and away: Tailscale

Use **https through Tailscale**: it works away from home, and keeping the screen on while cooking and
installing the app on the home screen only work over https. On the Pi:

```bash
sudo tailscale serve --bg --https=8443 http://127.0.0.1:8081
tailscale serve status        # shows the address, e.g. https://raspberrypi.<your-tailnet>.ts.net:8443
```

If sahkovahti isn't using `tailscale serve` on 443, you can use `--https=443` here instead and leave the port
out of the address. Never open the port to the internet: the app has no password.

**Install it like an app:** open the https address, then iPhone/iPad: Share → *Add to Home Screen*;
Android: ⋮ → *Add to Home screen*. Recipes you have opened can then be read without a connection.

## Our recipes (bulk import)

Our own recipes are in `data/seed_recipes.json`, which is not in git because it holds recipes copied
from other people's websites. When the app starts and finds that file next to the database, it adds the
recipes that aren't there yet, and any ingredients they need. Each recipe is added only once, so one deleted in
the app doesn't come back. To get them onto the Pi:

```bash
scp data/seed_recipes.json pi@raspberrypi:ruokalista/data/
ssh pi@raspberrypi sudo systemctl restart ruokalista
```

## Backups

Everything is in `data/` (the database; later also our photos). Copy that folder to back up, e.g.
`sqlite3 data/ruokalista.db ".backup ruokalista-backup.db"` while the app is running.

## API

All JSON. Changes are `POST` with `Content-Type: application/json`.

| Endpoint | Does |
|---|---|
| `GET /api/vocab` | categories, day types, seasons, main ingredients, store sections and units, in both languages |
| `GET /api/recipes` | all recipes, short form |
| `GET /api/recipe?id=N` | one recipe with ingredients and steps |
| `POST /api/recipes/save` | add (no `id`) or replace a recipe |
| `POST /api/recipes/favourite` | `{"id": N, "favourite": true}` |
| `POST /api/recipes/delete` | `{"id": N}` |
| `GET /api/ingredients` | the ingredient dictionary, with how many recipes use each |
| `POST /api/ingredients/save` | add or change an ingredient |
| `POST /api/ingredients/delete` | `{"id": N}`; refused while a recipe uses it |
| `GET /api/settings` | settings, family members, holiday periods, public holidays |
| `POST /api/settings/save` | `{"settings": {...}, "members": [...], "periods": [...]}`, all saved together |
| `GET /api/days?from=YYYY-MM-DD&days=N` | weekday or weekend for each day, with the reason, and calendar status |
| `GET /api/prefs` | default language and season mode (nothing secret) |
| `GET /api/plan?start=YYYY-MM-DD` | a period's plan (a Saturday; default: the current one), or the "who's home" defaults |
| `GET /api/plan/candidates?plan=N&date=…&meal=…` | every recipe with what it would break on that meal |
| `POST /api/plan/create` | `{"start", "attendance", "guests", "suggest": true}` |
| `POST /api/plan/suggest` | `{"id"}`: fill the week again; locked and hand-chosen dishes stay |
| `POST /api/plan/people` | `{"id", "attendance", "guests"}` |
| `POST /api/plan/day` | `{"plan_id", "date", "type": "weekday" \| "weekend" \| null}` |
| `POST /api/plan/status` | `{"id", "confirmed": true}` |
| `POST /api/plan/delete` | `{"id"}` |
| `POST /api/plan/session/save` | add or change a dish: `{"id"?, "plan_id", "recipe_id", "cook_date", "slots": [{"date", "meal"}], "scale"?}` |
| `POST /api/plan/session/lock`, `…/swap`, `…/delete` | `{"id", "locked"?}` |

The Settings page has no password, like the rest of the app, and holds the secret calendar address:
another reason never to open the port to the internet.

Errors come back as `{"error": "Finnish message / English message"}` with status 400.

## Project layout

```
app/
  __main__.py      start-up
  config.py        config.toml loading
  db.py            SQLite storage; the schema grows in numbered steps, applied on start-up
  store.py         recipes and ingredients: checking and saving
  settings.py      settings, family members, holiday periods; weekday or weekend for each day
  planner.py       the weekly menu: who eats, cooking sessions and leftovers, the rules, suggesting
  holidays.py      Finnish public holidays for any year
  ical.py          calendars from iCal addresses (copied from sahkovahti)
  vocab.py         fixed choices (categories, sections, units…) in both languages
  seed.py          starter ingredients for a new database
  server.py        HTTP server + JSON API (standard library)
  static/          the web pages (HTML/CSS/JS, no external libraries or build step)
    base.css, i18n.js, app.js     shared: colours, both languages, menu, search, ingredient dialog
    recipes/       recipe list (the front page for now)
    recipe/        one recipe and the cooking view
    edit/          recipe editor
    ingredients/   ingredient dictionary
    settings/      settings and the coming days' preview
    plan/          the weekly menu
    sw.js          offline copies, installable app
tests/             python3 -m unittest discover -s tests
```
