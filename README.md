# Ruokalista — recipes, weekly menu and grocery list

A small home web app for our family's recipes, in **Finnish and English side by side**, so the Finnish
gets learned along the way. The design and the rules behind it are in [PLAN.md](PLAN.md).

**What works now (version 1):**

- **Recipes**: add, edit, search and browse; name, description, ingredients and steps in both languages;
  category (food / breakfast / baked goods / drink / preserving), weekday or weekend food, season, main ingredient, how long
  leftovers keep, whether it reheats well, "not for kids", favourites. An ingredient line can be marked **or** the
  line above it (butter *or* margarine): the recipe shows them on one line ("Voi TAI Margariini"), and picking
  the recipe in the planner asks which one to buy.
- **Ingredient dictionary**: every ingredient once, in both languages, with its store section, the unit we
  buy it in, "spoils easily" and "always at home". A recipe counts as perishable when any of its ingredients does.
  A new database starts with about a hundred common ingredients.
- **Search in both languages** everywhere: *milk* and *maito* both find **Maito / Milk**, *maito* finds
  *kevytmaito*, and *pahkina* finds *pähkinä*
- **Cooking view**: amounts scaled to any number of portions, tick off ingredients and steps, one step at a time
  in large text with the ingredients list open above it, timers from the step text ("simmer 20 min" → ⏱ 20 min),
  and the screen stays on (over https)
- **Timers run on the Pi**: they keep going when the app is closed, every device sees them, and when one runs out
  every phone subscribed to the ntfy topic set in Settings → Timer notifications rings ([ntfy](https://ntfy.sh),
  free app). An open recipe page beeps too.
- **FI / EN button** in the header swaps the main language on that device; the other language is always shown
  smaller underneath
- **Settings**: family members (age → portion size, usual lunch and dinner days at home), portion sizes by age, summer /
  winter mode, shopping day and the other planning rules, Finnish public holidays (worked out for every year),
  holiday periods, Google Calendar days off, shops, store section order, and the main language for new devices.
  A preview shows the coming four weeks as weekday or weekend days, and why.

- **Menu planner** (`/plan`) in three steps: **1.** who eats which meals, a day × lunch/dinner matrix filled in
  from the usual days in settings (tap a name to change it), guests, and meals we **eat out**; then, if last week
  was planned, **last week's dishes** we didn't cook (they move to this week, and aren't bought again); **2.** special food we have this week
  (moose, reindeer…: recipes marked *special food* are never suggested on their own), each on a chosen dinner or
  wherever it fits best; **3.** the suggested week around them: the rules first (summer/winter, weekday/weekend food, food that
  spoils easily cooked at most N days after a shopping trip, at most one "not for kids" dish with Piltti for the
  toddler), then variety, favourites and nothing cooked in the last weeks. Every dinner's leftovers cover the next
  lunch, and a dish that reheats well and keeps at least 2 days is **cooked for two days** (that dinner, the next day's
  lunch and dinner, and the lunch after), so there's a cooking day only every other day; amounts are scaled to who eats ("cook ×1.25"). Mains that need a side dish (meatballs, chicken marinades…) get one, with variety; a side is never a
  meal on its own and follows its main (same day, same meals, leftovers). Every dish can be changed (⇄ choose another, ⟳ another suggestion,
  a leftover lunch can get its own dish, **+1 day** makes a dish last the next day too, **＋ Another dish** and
  **＋ Add a side dish** for a holiday dinner with several mains and sides); **↑ / ↓** on a dish cook it one meal earlier
  or later (its leftovers stay where they are; a meal it leaves is left to fill by hand); lock, move, change which meals a dish
  covers, switch a day between weekday and weekend, add breakfasts, baking, drinks and preserving, and confirm the
  week. A confirmed week is read-only in the planner: *Undo confirm* brings the editing back. Fresh food cooked late in the week goes on an **extra run** list. Gaps and broken rules are shown, not hidden.

- **Grocery list** (`/groceries`): made from the confirmed week. Each ingredient once, amounts scaled to the week and
  added up (g + kg, tl + rkl + dl…), shown in the unit we buy it in; pieces rounded up. A **main shop** list and an
  **extra run** list (fresh food for the end of the week), grouped by store section in the order we walk through
  Prisma Kempele: arrange the sections once by dragging them on the list. Staples that are always at home are on a
  separate "check you have these" list. Ticked items are hidden (*Show ticked* in the list's box shows them, *Hide ticked* hides them again). **Add** has everything
  for adding: the same two-language search with amount, shop and **details** ("AA" batteries, shown on the line;
  a new item can be saved in the ingredient list), regular items (with details too) and editing them, what we usually buy about now, and everyday things by shop. Both of us can tick items at the same time (the list refreshes every few seconds);
  changing a dish (*Undo confirm*, change, confirm again) updates the list and keeps the ticks, and a line that grows shows up again.
  **More than food**: kinds of shop (grocery store, butcher, pharmacy, clothes shop, hardware store; set in
  Settings), each dictionary item bought in one or more of them, and the list grouped by shop with chips to show one
  at a time; a line can move to another shop that sells it. Everyday non-food items (diapers, shampoo, detergents,
  socks…) are in the dictionary from the start. Items can ask **who they're for** (one or more family members).
  **Which one to buy?**: when a week's recipes give a choice (butter or margarine), only the chosen one goes on
  the list (the recipe's first until chosen); asked when the recipe is picked in the planner, for suggested dishes in
  *What else?*, and changed later at the top of the list.
  **What else?**, the same window when a week is confirmed: regular items (milk, coffee… with how often they're bought, due ones
  ticked), what we **usually buy about now** (the interval learnt from earlier lists, ticked when it's time),
  a search for anything, and everyday things by shop. An own item added three weeks in a row is offered as a
  regular item.
  **Add new week**: things noticed to be running out can be collected any day, without planning the menu first.
  The button is on the newest week's list and adds the week after it; then it's on that one, so several weeks can be
  added. The page opens on an added week that has something on it. Its items move to the shopping list when the
  week's menu is confirmed; one needed sooner can be moved to the planned week's list. An empty added week can be
  removed. Deleting a week that hasn't been shopped for keeps the items we added ourselves.
  Preserving recipes only put what we buy on the list, not the garden produce; "not for kids" meals add Piltti jars.

- **Holiday food**: recipes are marked for Christmas, New Year, Shrove Tuesday, Easter, May Day, Midsummer,
  Independence Day or our own holidays (birthdays…), as **always** or **sometimes**. A week with a holiday meal
  (e.g. Christmas Eve breakfast and dinner, changeable in Settings) gets all the always-dishes on that meal, with
  their leftovers for the next holiday days; sometimes-dishes, holiday baking and drinks are tick boxes. Dishes can be
  **made ahead** (casseroles two days, ham one), and shopping follows the day they're made: if fresh food is then
  cooked too late for the usual extra run, the extra run moves to a day that fits. Holiday recipes skip the
  summer/winter and weekday/weekend rules and are only suggested during their holiday. "Order the ham" reminders
  show on the menu the chosen number of days before.

- **Today** (`/`, the front page): today's lunch and dinner, what to cook today (also ahead for a later day, and
  baking), and the coming days; the days of this week so far are above it, smaller, to see what's still
  uncooked (the page opens at today). A dish opens in the cooking view at the amount the menu says. The same is at
  `/api/today`, which other apps on the home network may read (sahkovahti's front page could show it).

- **History**: what we've cooked comes from the confirmed weeks: "cooked 3 times, last 12 Nov" on a recipe, and the
  recipe list can be sorted by last cooked, most cooked or longest not cooked. Favourites (★) are suggested a bit
  more often.

- **Our own photos**: 📷 on a recipe and in the cooking view opens the phone's camera (or choose one from the
  phone's photos). The phone makes the photo about 1600 px before sending, so each is a few hundred kB. One photo is
  the cover, shown in the recipe list and the planner. Photos are files in `data/photos/`; deleting one deletes the
  file. The app never fetches pictures from anywhere else.

- **Package sizes**: an ingredient can have a package size in the unit it's bought in (chicken 400 g, eggs 6 kpl);
  the grocery list then says "2 × 400 g" with what the recipes need beside it.

- **Import from a web address** (new recipe → 🌐): reads the recipe data (schema.org/Recipe) that most recipe sites
  include: name, description, portions, times, ingredient lines split into amount and unit and matched to the
  ingredient list where possible, and steps, in the page's language. The other language is filled in by hand, and
  ingredients that weren't found are chosen from the list. No pictures. Pages that don't include recipe data
  (e.g. Martat's) can't be imported. The Pi only fetches public pages, never addresses in the home network.

- **Paste from Claude** (new recipe → 📋): for screenshots, photos, cookbooks and ideas. Copy the instructions from the
  window once and give them to Claude, best as the instructions of a project in the Claude app. Then send it a recipe,
  and paste the answer into the app: both languages, ingredients, steps and planning details are filled in for checking.
  Ingredients are matched only by exact name; ones we don't have are marked red and can be added with a tap. The
  instructions include our ingredient list, so copy them again when many ingredients have been added. The app itself
  sends nothing to Claude, and needs no API key.

What isn't built yet is listed in [PLAN.md](PLAN.md) § 11, e.g. showing today's menu on sahkovahti's front page,
which needs a small change in sahkovahti reading `/api/today`.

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

## Backups and sharing the data

Everything is in `data/`: the database and our photos. **Settings → Backup and sharing** downloads it as a zip:

- **Full backup**: everything. It includes the family's details and the secret calendar addresses, so keep it private.
- **Copy to share**: recipes with their notes, ingredients, shops, holiday foods and (if chosen) photos, for someone who starts their own
  Ruokalista. Family members, calendars, our own holidays and holiday periods, week plans, grocery lists and
  regular items are left out.

Recipes copied from websites or books are meant for your own use: share them with family, don't publish them.

A backup can also be made on the Pi, for example from cron:

```bash
curl -fsS -o ruokalista-backup-$(date +%F).zip "http://localhost:8081/api/export?what=all"
```

### Restore a backup, or start from someone's copy

Install the app as above (the same version the zip came from, or newer). Then, in the project folder:

```bash
sudo systemctl stop ruokalista
[ -d data ] && mv data data-old-$(date +%F-%H%M)   # what was there before is kept
mkdir data && unzip ruokalista-*.zip -d data       # the path of the downloaded zip
sudo systemctl start ruokalista
```

When starting from a shared copy, add your own family and calendar in Settings first: the planner counts the portions from them.

## API

All JSON. Changes are `POST` with `Content-Type: application/json`.

| Endpoint | Does |
|---|---|
| `GET /api/vocab` | categories, day types, seasons, main ingredients, store sections and units, in both languages |
| `GET /api/recipes` | all recipes, short form |
| `GET /api/recipe?id=N` | one recipe with ingredients and steps |
| `POST /api/recipes/save` | add (no `id`) or replace a recipe; an ingredient line with `"alt": true` can replace the line above it |
| `POST /api/recipes/favourite` | `{"id": N, "favourite": true}` |
| `POST /api/recipes/delete` | `{"id": N}`; its photos are deleted too |
| `POST /api/recipes/import` | `{"url"}`: a draft recipe from a web page, not saved |
| `GET /api/recipes/paste-help` | `{"text"}`: the instructions for Claude, with our ingredient list |
| `POST /api/recipes/paste` | `{"text"}`: a draft recipe from Claude's answer, not saved |
| `GET /api/ingredients` | the ingredient dictionary, with how many recipes use each |
| `POST /api/ingredients/save` | add or change an ingredient |
| `POST /api/ingredients/delete` | `{"id": N}`; refused while a recipe uses it |
| `GET /api/holidays` | holidays with their own food (built-in and our own), their meals and next dates |
| `POST /api/plan/holiday` | `{"plan_id", "holiday", "recipe_id", "on"}`: a holiday dish on or off |
| `GET /api/settings` | settings, family members, holiday periods, public holidays |
| `POST /api/settings/save` | `{"settings": {...}, "members": [...], "periods": [...], "food_holidays"?: [...]}`, all saved together |
| `GET /api/days?from=YYYY-MM-DD&days=N` | weekday or weekend for each day, with the reason, and calendar status |
| `GET /api/prefs` | default language and season mode (nothing secret) |
| `POST /api/photos/upload?recipe=N&taken=YYYY-MM-DD` | the photo itself, `Content-Type: image/jpeg` |
| `POST /api/photos/cover`, `…/delete` | `{"id"}` |
| `GET /photos/<file>.jpg` | a photo |
| `GET /api/today?from=YYYY-MM-DD&days=N` | each day's meals and what's cooked, from the menus (open to other apps); `&week=1` starts from the week's Saturday |
| `GET /api/plan?start=YYYY-MM-DD` | a period's plan (a Saturday; default: the current one), or the "who's home" defaults |
| `GET /api/plan/candidates?plan=N&date=…&meal=…` | every recipe with what it would break on that meal |
| `POST /api/plan/create` | `{"start", "attendance", "guests", "specials": [{"recipe_id", "date"?}], "suggest": true}` |
| `POST /api/plan/specials` | `{"id", "specials": [{"recipe_id", "date"?}]}`: special food onto a dinner, replacing a suggestion |
| `POST /api/plan/suggest` | `{"id"}`: fill the week again; locked and hand-chosen dishes stay |
| `POST /api/plan/people` | `{"id", "attendance", "guests"}` |
| `POST /api/plan/day` | `{"plan_id", "date", "type": "weekday" \| "weekend" \| null}` |
| `POST /api/plan/status` | `{"id", "confirmed": true}`; while a week is confirmed every other change to its plan is refused until `"confirmed": false` |
| `POST /api/plan/delete` | `{"id"}` |
| `POST /api/plan/session/save` | add or change a dish: `{"id"?, "plan_id", "recipe_id", "cook_date", "slots": [{"date", "meal"}], "scale"?}` |
| `POST /api/plan/session/lock`, `…/swap`, `…/delete` | `{"id", "locked"?}` |
| `POST /api/plan/session/side` | `{"id"}`: suggest a side dish for a main (choose one with `session/save` and `"side_of"`) |
| `POST /api/plan/carry` | `{"id", "sessions": [ids]}`: last week's uncooked dishes (`carry_options` in the plan) onto this week; `create` takes them as `"carry"` |
| `POST /api/plan/session/move` | `{"id", "dir": -1 \| 1}`: the dish cooked one meal earlier or later; its leftovers stay |
| `POST /api/plan/session/extend` | `{"id"}`: +1 day, the dish also covers the next day's lunch and dinner (that dinner must be free) |
| `GET /api/groceries?plan=N` | a plan's grocery list (default: the confirmed week we're shopping for; the next one once everything is ticked) |
| `POST /api/groceries/add` | `{"plan", "ingredient_id" \| "text_fi"/"text_en", "amount"?, "unit"?, "list": "main" \| "extra", "shop"?, "for"?: [member ids], "note"?: "AA"}` |
| `POST /api/groceries/remove`, `…/link` | an own item: `{"id"}`, `{"id", "ingredient_id"}` |
| `POST /api/groceries/week/add`, `…/remove` | `{"start"}`: a week to collect things for before it has a plan (`start` is `new_week` from `GET /api/groceries`, which lists them in `weeks`); only an empty one can be removed |
| `POST /api/groceries/next/add` | an item for an added week: as in `add`, with `week` (its first day) instead of `plan` and `list` |
| `POST /api/groceries/next/more` | several at once: `{"week", "items": [...]}` |
| `POST /api/groceries/next/remove`, `…/link`, `…/move` | `{"id"}`, `{"id", "ingredient_id"}`, `{"id", "plan"}`: onto that plan's list |
| `POST /api/groceries/tick` | `{"plan", "key", "ticked"}`; `…/untick` `{"plan"}` clears them all |
| `POST /api/groceries/order` | `{"order": [section keys]}`: the store order |
| `GET /api/groceries/regulars?plan=N` | regular items, which are due, which are on that list |
| `POST /api/groceries/regulars/set` | `{"plan", "ids": [...]}`: exactly these regular items on the list |
| `GET /api/groceries/more?plan=N` | the Add window (`plan=2026-12-19` for an added week): regular items, what we usually buy about now, the family and shops |
| `POST /api/groceries/more` | `{"plan", "regulars": [ids], "items": [{"ingredient_id" \| "text_fi"/"text_en", "for": [member ids], "amount"?, "unit"?, "shop"?, "note"?}]}` |
| `POST /api/groceries/shop` | `{"plan", "key", "shop"}`: a line to another of its shops |
| `POST /api/groceries/choose` | `{"plan", "recipe", "ingredient"}`: which option of a recipe's "or" group goes on the list (`choices` in `GET /api/groceries` and `…/more`) |
| `GET /api/shops` | the shops and the family members |
| `GET /api/regulars`, `POST /api/regulars/save`, `…/delete` | regular items: `{"id"?, "ingredient_id" \| "text_fi"/"text_en", "amount", "unit", "every": "week" \| "2weeks" \| "month" \| "ask", "note"?}` |
| `GET /api/export?what=all` | all data and photos as a zip; `what=share` leaves out everything about the family, `&photos=0` the photos |
| `GET /api/timers` | running timers (and finished ones not yet closed), with the server's clock `now` |
| `POST /api/timers/start` | `{"seconds", "name_fi", "name_en", "recipe_id"?, "click"?}`: `click` is opened from the notification |
| `POST /api/timers/dismiss` | `{"id"}`: close a timer (stops it if it's still running) |
| `POST /api/timers/test` | `{"ntfy_topic", "ntfy_server"?}`: a test notification, before the settings are saved |

The Settings page has no password, like the rest of the app, and holds the secret calendar address and ntfy topic:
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
  groceries.py     the grocery list: adding amounts up, units, regular and own items, ticks
  photos.py        our own photos, as files next to the database
  timers.py        cooking timers, and the ntfy message when one runs out
  webimport.py     a recipe from a web address (schema.org/Recipe)
  pasteimport.py   a recipe pasted from Claude, and the instructions for writing one
  holidays.py      Finnish public holidays and holiday food dates for any year
  holiday_food.py  holidays with their own food: built-in and our own, holiday meals
  ical.py          calendars from iCal addresses (copied from sahkovahti)
  vocab.py         fixed choices (categories, sections, units…) in both languages
  seed.py          starter ingredients for a new database
  export.py        the data as a zip: full backup, or a copy to share
  server.py        HTTP server + JSON API (standard library)
  static/          the web pages (HTML/CSS/JS, no external libraries or build step)
    base.css, i18n.js, app.js     shared: colours, both languages, menu, search, ingredient dialog
    today/         today's menu (the front page)
    recipes/       recipe list
    recipe/        one recipe and the cooking view
    edit/          recipe editor
    ingredients/   ingredient dictionary
    settings/      settings and the coming days' preview
    plan/          the menu planner
    groceries/     the grocery list
    sw.js          the phone's own copy of the pages (quick to open, works offline), installable app;
                   updates itself when any file in static/ changes
tests/             python3 -m unittest discover -s tests
```
