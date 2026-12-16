# Ruokalista — plan

A bilingual (Finnish / English) recipe book, weekly menu planner and grocery list for our family.
Both languages are shown side by side everywhere, so the Finnish gets learned along the way.

Status: agreed 2026-12-05; steps 1–7 of § 12 built. Only sahkovahti's side of "today's menu" is left.

---

## 1. Setup

Same as [sahkovahti](https://github.com/essipassoja/sahkovahti):

- Python 3.11+ standard library only, SQLite in `data/ruokalista.db`, defaults in `config.toml`
- Static HTML/CSS/JS, no external libraries, no build step; installable on the home screen and readable offline
- Runs on the Raspberry Pi as a systemd service (`ruokalista.service`) on **port 8081** (sahkovahti has 8080)
- Away from home through **Tailscale**; no password, like sahkovahti, so the port is never opened to the internet
- **HTTPS with `tailscale serve`** from the start: keeping the screen on while cooking (Wake Lock) and
  full "install app" only work over HTTPS
- One shared database for both of us; no accounts. Kids can be added later.
- `app/ical.py` is copied from sahkovahti for reading Google Calendar
- Over https, pages open from the phone's own copy and only data is fetched from the Pi, so a weak connection
  delays one request per page, not ten. The copy is replaced as a whole when any file changes (`app/static/sw.js`)
- Light on CPU, memory and SD card writes, so both apps fit on the same Pi

## 2. Two languages

- Every text that has meaning, such as recipe names, steps, ingredients, tags, the menu and the grocery list, is stored in both languages.
- Display: the **main language** in normal text, the **other language** smaller and lighter underneath
  (**Maito** / *Milk*). A toggle in the header swaps which one is the main language.
- The main language is chosen **per device** (stored in the browser), so each phone can have its own.
- The app's own buttons and labels come from a small table of Finnish and English text, shown the same two-language way.
- Ingredients are translated **once**, in the ingredient dictionary. Recipes and grocery lists use the dictionary,
  so grocery lists are always in both languages without extra work.

## 3. Recipes

### Recipe
| Field | Notes |
|---|---|
| Name, description (FI + EN) | |
| Category | **Food**, **Breakfast**, **Baked goods**, **Drink** or **Preserving** (garden harvest: pickles, jams, juices…) |
| Kind of dish (food only) | **Complete meal** (default), **Main dish, needs a side**, or **Side dish** (mashed potatoes, pasta, rice, roast vegetables…), see 6 |
| Day type (food only) | **Weekday**, **Weekend** or **Either** |
| Season (food only) | **Summer**, **Winter** or **Any** |
| Portions | how many adult portions the recipe as written makes |
| Keeps for (days) | how long leftovers can be eaten |
| Reheats well | can it be lunch the next day (lunch is always leftovers, see 5) |
| Not for kids | strong spices etc.; the toddler gets Piltti baby food instead (see 5) |
| Special food (food only) | made from something we don't always have (moose, reindeer…): never suggested on its own, chosen in step 2 of planning (see 6) |
| Main ingredient | chicken / beef / pork / fish / vegetarian / …, used to vary the week |
| Holiday | optional: one or more holidays it belongs to (Joulu / Christmas, Pääsiäinen / Easter, …), and **always** or **sometimes** for each, see 6 |
| Prep + cooking time, favourite, notes, source URL | |
| Photos | only our own, see "Photos" below |
| Ingredients | ingredient from the dictionary + amount + unit + optional note ("finely chopped") |
| Steps | numbered, FI + EN |

**Perishable** is not set by hand on the recipe: a recipe is perishable when any of its ingredients is.

### Ingredient dictionary
Name FI + EN, store section, unit we buy it in, **spoils easily** (yes/no),
**pantry staple** (salt, oil, flour… hidden from the grocery list unless asked for).

Units: g, kg, dl, l, rkl (tablespoon), tl (teaspoon), kpl (pieces), pkt (packet), prk (tub). Units of the same kind are
converted when amounts are added together (g ↔ kg, dl ↔ l, tl/rkl ↔ dl); different kinds are listed separately.

### Cooking view
Large text, screen kept on, amounts scaled to the cooking session it was opened from, one step at a time or
the whole recipe, tick off ingredients and steps, timers taken from steps ("simmer 20 min" → start timer),
and a **camera button** for taking a photo of the food (see below).

### Photos
- **Only our own photos.** The app never fetches or copies pictures from websites: not in
  import from a web address, not anywhere else.
- Taken with the phone's camera from the cooking view (or chosen from the phone's photos) and saved to that recipe,
  with the date it was cooked.
- A recipe can have several photos; one is chosen as the **cover**, shown in the recipe list and the planner. Recipes
  without a photo show a plain placeholder.
- The phone makes the photo smaller before sending it (about 1600 px, JPEG), so each is a few hundred kB and the
  Pi's SD card isn't filled up.
- Stored as files in `data/photos/`, next to the database; out of git, and included when backing up `data/`.
- Photos can be deleted, and a deleted photo is removed from the Pi as well.

## 4. Calendar: weekday or weekend

Every day is a **weekday** or a **weekend** day. That decides which recipes fit and who is home for lunch.
Friday is a weekday. The day type comes from, in order of priority:

1. **A change made by hand** on that day in the planner
2. **Holiday periods** in settings (e.g. "Joululoma / Christmas holiday 20.12.–6.1."): every day in them is a weekend day
3. **Google Calendar** (optional): secret iCal address, as in sahkovahti. All-day events whose title contains
   a chosen word (default *loma*, *vapaa*, *holiday*) make those days weekend days
4. **Finnish public holidays**, worked out in the app (Easter by calculation, Midsummer as the Saturday
   between 20 and 26 June, All Saints' Day as the Saturday between 31 Oct and 6 Nov): uudenvuodenpäivä, loppiainen,
   pitkäperjantai, pääsiäispäivä, 2. pääsiäispäivä, vappu, helatorstai, juhannusaatto, juhannuspäivä,
   pyhäinpäivä, itsenäisyyspäivä, jouluaatto, joulupäivä, tapaninpäivä. Each can be switched off.
5. Otherwise Saturday and Sunday are weekend days

A Google Calendar address can be read by anyone who has it, so it is kept only in the database and never shown or logged,
like in sahkovahti.

## 5. The week, meals and portions

### Planning period
- We plan and shop on **Saturday**. The shop covers meals from **Saturday dinner** up to and including the next
  **Saturday lunch**.
- Setting: **shopping day** Saturday or Friday. If we shop on Friday, the period starts at **Saturday lunch**.
- Saturday lunch at the start of a Saturday-shop period is leftovers from the previous period's plan.

### Meal slots
Each day has **lunch** and **dinner**. A **breakfast** slot can be added to any day for a special breakfast
(see "Special breakfasts" in 6); ordinary breakfasts aren't planned, their food comes from regular items (see 7).
Everyone at home eats breakfast, the toddler too. Each family member has a portion size and **usual days they eat
lunch at home**. These are only the starting point; each week's actual days are asked when planning starts (see 6):

| Member | Lunch at home |
|---|---|
| Me | days I work from home (most weekdays) + weekend days |
| Partner | every day (parental leave) |
| Toddler | every day (until daycare starts) |

Portion size comes from age (birth year in settings), default weights, all changeable:

| Age | Weight |
|---|---|
| adult | 1.0 |
| 13–17 | 1.0 |
| 7–12 | 0.7 |
| 3–6 | 0.5 |
| 1–2 | 0.3 |

### Cooking sessions
A week's plan is a set of **cooking sessions**: one recipe, cooked on one day, covering one or more meal
slots. The first is that day's dinner; the rest are leftovers.

> Mon dinner: *Lihakeitto / Meat soup*, which also covers Tue lunch and Wed lunch

The amount to cook = the sum of the portions of everyone eating in every slot it covers, compared with the recipe's
portions. Ingredient amounts are scaled by that. The plan shows it as "cook ×1.5".

### Lunch is always leftovers
- Each lunch is covered by an earlier session whose recipe **reheats well** and whose leftovers are still within
  **keeps for** days.
- The planner picks such recipes often enough and makes the batch big enough.
- If a lunch can't be covered (e.g. after a grill dinner that doesn't reheat), the planner shows a warning on that
  lunch with choices: make more of an earlier dish, or swap a dinner.

### Two-day dishes
We'd rather not cook every day. A dish that **reheats well** and **keeps at least 2 days** is suggested for two days:
that day's dinner, the next day's lunch and dinner, and through the leftover lunches the lunch after that. The
week is filled dinner by dinner: when the next dinner is free (and someone eats it) the planner first looks for such a
dish, and only if none fits the rules takes a one-day dish. Weekends pair up like any other days, so a week is
cooked on about four days instead of seven.
- In the planner the second dinner shows as "↺ Leftovers", like a leftover lunch; ✕ takes it away and ⇄ cooks
  something else that day.
- **+1 day** on a dish makes it last the next day too, when that day's dinner is free.
- ⟳ on a two-day dish suggests another one that lasts two days.
- Special food lasts two days the same way when the next dinner is free. Special food added later on a dish's
  second dinner shortens that dish to one day; one added on its first dinner replaces it, and the dinner it leaves
  free gets a new suggestion.

### Guests
Any meal slot can have **+ guests** (adults and kids), e.g. family for Christmas dinner. They count in the amounts
like family members.

### Not for kids
- Allowed, but at most **1 per planning period** (setting).
- In those sessions the toddler's portion is left out of the amounts. One **Piltti** jar per toddler meal
  is added to the grocery list (can be switched off).

## 6. Weekly planner

### Starting a plan: three steps
A new week is planned in three steps, shown as **1 Who eats · 2 Special food · 3 Menu** at the top.

**1. Who eats which meals? / Kuka syö mitäkin ateriaa?**
- A matrix: the period's days down the side, **lunch** and **dinner** across, and in each cell a button per family
  member, on when they eat that meal. A meal outside the period (the first Saturday's lunch, the last Saturday's
  dinner) shows –.
- It is filled in from each member's **usual lunch days and usual dinner days** in settings (Mon–Sun), so a normal
  week is one tap on **Next**. Weekend days and holidays count everyone in.
- Tap a name to change that meal this week (office days, a hobby evening, a night away).
- **Guests** on the same screen, folded, so the amounts are right from the start.
- Later, if Google Calendar is set up: events with a chosen word (e.g. *toimisto*, *office*) untick that day by themselves.
- The answers are saved with the plan and can be changed later from **Who eats** in the planner. Changing them
  updates which lunches need leftovers, the amounts and the grocery list.

- **Eating out? / Syödäänkö ulkona?** on the same screen: meals the whole family eats somewhere else (guests
  included). Nothing is cooked or bought for them, no leftovers are planned for them, and the plan shows
  "🍽 Eating out". Marking a meal later (Who eats) removes a suggestion cooked for it.

**Last week? / Viime viikko** (only when last week was planned and confirmed): last week's dishes, ticked as
cooked. A dish we didn't cook is unticked and moves to this week's first free dinner, with its sides, locked:
- its ingredients were bought already, so it isn't on this week's grocery list (perishable ones get a reminder to
  cook them soon);
- last week shows it as "Not cooked → next week", and it doesn't count as cooked in the recipe's history;
- each dish is asked about once; the planner's **Last week** button offers the rest after the week is planned.

**Special food? / Onko tällä viikolla erikoisruokia?**
- Special food is food from something we don't always have, like **moose** or **reindeer** meat. A recipe is marked
  *special food* in its editor; the recipe list can filter by it.
- The planner never suggests special food on its own (not when suggesting the week, not when swapping). Here
  the special recipes are listed with tick boxes; each ticked one gets **a chosen dinner** or **any dinner**.
- "Any dinner" puts it where it breaks the fewest rules, on a free dinner before one with a suggestion, and on a
  weekend day if it takes over an hour.
- A chosen special dish is locked, and its leftovers take the next day's lunch like any dinner.
- Special food can also be added to a week that is already planned (**Special food** in the planner): it takes
  its dinner from a suggestion there, but never from a dish chosen by hand or locked.

**3. The menu**: the week is suggested around the special food (see the rules below), and then every meal can be
changed (see "Editing the suggestion").

### Rules it never breaks
1. Only recipes for the current **summer / winter mode** (or *Any*). The mode is a switch changed by hand (the start of
   BBQ season depends on the weather), shown on the planner and in settings.
2. Weekday-type recipes on weekday days, weekend-type recipes on weekend days, *Either* anywhere.
3. A perishable session is cooked **at most N days after the shopping trip** its ingredients come from
   (setting, default 2: with a Saturday shop that is Sat, Sun, Mon).
4. Baked goods, drinks, preserving, breakfasts, special food and side dishes are never picked automatically as a meal (holiday baking, drinks and breakfasts are
   the exceptions, see below).
5. A recipe with a holiday label is only suggested during that holiday (it can still be added by hand at any time).

### Side dishes
Some saved recipes are only the main course (meatballs, a chicken marinade, a stew), so the side dish is decided in
the plan, which also gives variety.
- A side dish is never suggested as a dinner of its own, and isn't offered when choosing a dinner by hand.
- A main that **needs a side** gets one when the week is suggested or a dish swapped (⟳): the side is cooked the same
  day, covers the same meals (its leftovers go to lunch with the main), and is scaled for the same people.
- A main **chosen by hand** (Choose, ⇄ Change the dish, the edit dialog, a leftover lunch cooked instead) asks
  right away **"Choose a side dish"**: the side dishes that fit, **Suggest a side** to let the app pick, and
  **Later** (or **Keep: …** when it had one already).
- Sides follow the rules (season, weekday/weekend, fresh food) and prefer reheating ones when there are leftovers;
  the same side again soon is less likely, but sides may repeat within a week and aren't held back by "not cooked
  in the last N weeks".
- In the planner a side shows under its main ("＋ Perunamuusi ×1.25") with its own ⟳ another side, ⇄ choose,
  ✕ remove. A main without a side shows "No side dish" with **Suggest a side** and **Choose…**.
- Moving the main, changing which meals it covers, or giving it leftovers moves the side too. Changing the main to
  another dish that is a complete meal drops its sides; deleting the main deletes them. Locked mains keep their sides
  when suggesting again.
- **Several sides, several mains** (Christmas dinner: ham, fish and a casserole with their sides): any main, also a
  complete meal, has **＋ Add a side dish** (chosen, or suggested: not one it already has), and any lunch or dinner
  that has a dish has **＋ Another dish**. Each dish is scaled for everyone at that meal; set a smaller amount by hand
  (✎) when everyone eats a bit of each.
- The side's ingredients go on the grocery list like any dish's.

### Preferences it weighs
- Not cooked in the last N weeks (default 3), using what we have cooked before
- Favourites a bit more often
- Different main ingredients one after another
- Few perishable sessions and few extra shopping trips
- Not-for-kids limit (see 5)

### Extra grocery run
- When a perishable session falls outside the main shop's window (typically weekend food in a holiday period, or a
  weekend dinner at the end of a Friday-shop period), its perishable ingredients go on an **extra run** list.
- The extra run's default day is Wednesday or Thursday (setting); the planner may suggest another day when that's
  the only way the rule fits.
- The planner shows it plainly: "Extra run Thu: salmon, dill / Lisäkauppareissu: lohi, tilli".

### Holiday food
Holidays the app knows (dates worked out each year, all changeable in settings):

| Holiday | Days |
|---|---|
| Joulu / Christmas | 24.–26.12. |
| Uusivuosi / New Year | 1.1. |
| Pääsiäinen / Easter | Good Friday – Easter Monday |
| Vappu / May Day | 1.5. |
| Juhannus / Midsummer | Midsummer Eve – Midsummer Day |
| Itsenäisyyspäivä / Independence Day | 6.12. |

You can add your own holidays with a date or date range (e.g. birthdays, name days, *Laskiainen* / Shrove Tuesday).

When a planning period contains a holiday:
- **Holiday meals** are the main meals of the holiday (e.g. Christmas Eve breakfast and dinner); which meals count is
  a setting per holiday, and a holiday breakfast adds the breakfast slot by itself.
  A holiday meal can hold **several dishes** (ham, casseroles, rosolli…): all of that holiday's **always** recipes are
  added, and **sometimes** recipes are offered as tick boxes.
- Holiday recipes skip the summer/winter and weekday/weekend rules.
- Leftovers work as usual: the casseroles cover the next days' lunches and dinners.
- A dish can be **cooked before** the day it is eaten (casseroles two days early, ham overnight). The cooking day and the
  shopping window follow the cooking day.
- Holiday **baking and drinks** (joulutortut, munkit, mämmi, glögi, sima…) are offered as "Add holiday baking and
  drinks?" with tick boxes, never added on their own.
- Recipes can have an **order or buy ahead** note (e.g. "order the ham 2 weeks before"). The app shows it in the planner
  that many days before the holiday.

### Special breakfasts
For breakfasts that need their own shopping, e.g. **Riisipuuro / Rice porridge** on Christmas morning, or pancakes
on a Sunday.
- Breakfast recipes are their own category, with the same fields as food (portions, holiday label, keeps for…).
- **+ Add breakfast** in the planner on any day: choose a breakfast recipe; amounts are scaled for everyone at home.
- With a holiday label marked **always** (e.g. rice porridge for Christmas), the planner adds it to the holiday
  breakfast by itself.
- Its ingredients go onto the grocery list like any other recipe's. Special ingredients are their own dictionary
  items (e.g. **Täysmaito / Whole milk** or **Puuroriisi / Porridge rice**), so they show as their own line and don't
  disappear into the everyday milk from regular items.
- Leftovers work as usual: leftover porridge can cover the next day's breakfast, or be made into something else
  (*riisipiirakka*) as its own recipe.

### Editing the suggestion
- Every meal can be changed: ⇄ **Change the dish** opens the recipe list for that meal (search, filtered to what
  fits), ⟳ swaps it for a new suggestion, and a lunch of leftovers can get a dish of its own instead
- **Lock** sessions we like and suggest the rest again
- Move a session to another day; change which slots it covers (one or more days of leftovers)
- Change a day's type
- **+ Add baking**: on a chosen day or "sometime this week"
- **+ Add drink**: e.g. smoothies or glögi, on a chosen day or "sometime this week"
- **+ Add preserving**: for harvest weeks, e.g. pickled beetroot when the beetroot is ready; the produce comes from
  our garden, so only what we buy (vinegar, sugar, jar lids…) goes onto the grocery list. Preserving recipes are
  used about once a year, so they are only offered here, never suggested
- **+ Add breakfast**: on a chosen day
- Breaking a rule shows a warning but is allowed
- **Confirm week**, which creates the grocery list

## 7. Grocery list

- Made from the confirmed plan: scaled amounts added up per ingredient, converted to the unit we buy in
- Two lists: **Main shop** and **Extra run** (with its day), when there is one
- Grouped by store section, in the order sections come in our store (**Prisma Kempele**). There is a default order, then
  we set our own once by dragging while walking through the store.
- Pantry staples hidden, or shown as a "check you have these" list
- Ticked items are hidden; *Show ticked* / *Hide ticked* is in the list's own box, when something is ticked
- One **Add** button for everything: our own items (e.g. toilet paper) with a search box that finds them in **both
  languages** (see below), regular items and editing them, usual and everyday things. Nothing is ticked beforehand there.
- Both of us can tick items off at the same time; the open list refreshes every few seconds
- Changes after confirming (swapping a dish) update the list but keep ticks on items still needed

### Add new week: collecting things before the week is planned
- **Add new week** is shown only on the newest week's list. It adds the week after it and opens it; the button is then
  on that one and no longer on the earlier ones. An empty week added by mistake can be removed.
- Each added week is its own list, open any day: toothpaste noticed on Monday goes there at once. The grocery page
  opens on the first one that has something on it.
- Confirming a week's menu moves its items to the week's shopping list, where they are like any item we added. Items
  left on an earlier week that never got a menu come along; later weeks keep theirs.
- An item can be moved to the planned week's list by hand, e.g. for the extra run.
- A regular item that's already there isn't ticked again in "What else?".

### Shops: more than food
The list covers everything we buy, not only food: diapers, wipes, deodorant, cleaning things and laundry detergent
from the grocery store, meat from the butcher, clothes from the clothes shop, medicine from the pharmacy…

- **Shops** are kinds of shop, set in Settings: *Ruokakauppa / Grocery store* (the main one: recipes' ingredients and
  the extra run come from there; it can't be removed), *Lihakauppa / Butcher*, *Apteekki / Pharmacy*,
  *Vaatekauppa / Clothes shop*, *Rautakauppa / Hardware store*; add, rename, reorder or remove the rest.
- Every item in the dictionary says **where it can be bought**: one or more shops, the first being where it goes on
  the list (meat: grocery store ★, butcher). An item with none set is bought in the grocery store.
- New store sections for things that aren't food: *Vauvatarvikkeet / Baby care*, *Hygienia / Toiletries*,
  *Siivous ja pyykki / Cleaning and laundry*, *Kodintarvikkeet / Household*, *Apteekki ja terveys / Pharmacy and
  health*, *Vaatteet / Clothes*. Items in these aren't offered as recipe ingredients.
- A starter set of everyday non-food items is added once (diapers, wet wipes, shampoo, deodorant, toothpaste, toilet
  paper, detergents, dishwasher tablets, painkillers, socks…), skipping names already in the dictionary.
- On the list the grocery store comes first, with its extra run, then a panel for each other shop with something on
  it. Shop chips at the top show one shop at a time (with how many are left in each).
- A line can be **moved to another of its shops** for that week (chicken from the butcher this time).
- Adding an item: choose the shop it's for next to the search (an item not sold there goes to its usual shop).

### Who it's for
- Items can be marked **"ask who it's for"** in the dictionary (shampoo, deodorant, diapers, socks, vitamins…).
- Adding one asks **"Who is it for? / Kenelle?"** with a button per family member: one or more (shampoo for mum and
  dad, diapers for both kids), or no one in particular.
- The names are shown on the line ("→ Essi, Partner"); adding it again for someone else adds their name to the line.
- Regular items can be for someone too (diapers every two months for the toddler).

### What else? (after the menu)
When a week is confirmed, the app asks **"What else? / Mitä muuta?"** and then stays on the confirmed week (the
same window as **Add** on the list, with what's due ticked):
1. **Regular items**: the due ones ticked.
2. **Usually bought about now**: learnt from earlier lists. Anything bought on two or more confirmed lists (and not a
   regular item) has its usual interval worked out (the median time between purchases); when that long has
   passed since the last time, it's offered **ticked** ("about every 4 weeks · last 5 wk ago"). Who it was for last
   time is filled in.
3. **Also on the list**: a search for anything, and what's been chosen, each with who it's for where the item asks.
4. **Everyday things** by shop: the non-food items as buttons to tap.
One tap adds everything ticked.

### Search in both languages
The same search is used everywhere: adding items to the grocery list, regular items, ingredients in a recipe, and
the recipe list.
- Typing searches the Finnish and the English names at the same time: *milk* and *maito* both find **Maito** / *Milk*.
- Matches anywhere in the word, so Finnish compound words are found: *maito* finds *kevytmaito*, *kerma* finds *kuohukerma*.
- No need for ä and ö: *pahkina* finds *pähkinä*, for typing on an English keyboard.
- Upper and lower case don't matter.
- Results show both names, with the matching part highlighted, and items from the ingredient dictionary listed first.
- If nothing matches, "Add *…* as a new item" adds it as our own item and offers to save it in the dictionary with
  the other language filled in (it can be left empty and filled in later).

### Regular items
Things we buy that don't come from recipes: breakfast foods, milk, bread, coffee, fruit, toddler's food…

- A list of regular items: ingredient from the dictionary (or own text), amount, **how often** (every week, every
  2 weeks, every month, every 2 or 3 months, or "ask every time") and who it's for, where the item asks.
- On **Confirm week** they are the first part of "What else?" (above): items that are due are already ticked, and
  the rest are listed unticked.
- An item already on the list from a recipe (e.g. milk) is added together with it, not listed twice.
- "Due" counts from the last time the item was on a confirmed list, so skipping it one week brings it back the next week.
- An own item added to the list 3 times in a row is offered as a new regular item.

## 8. Settings page

- Family members: name, birth year, portion weight (changeable), lunch-at-home and dinner-at-home days
- Shops: the kinds of shop we buy from (see 7)
- Summer / winter mode
- Shopping day (Sat / Fri), extra-run day, perishable window (days)
- Not-for-kids limit per period, Piltti on the list on/off
- Holiday periods, which public holidays count, Google Calendar addresses + the words that mark a day off
- "Don't repeat within N weeks"
- Store section order
- Regular items and how often each is bought
- Holidays: dates, which meals are holiday meals, own holidays
- Default main language for new devices

## 9. Getting our recipes in

- Our first 53 recipes came in a **one-time bulk import** while the app was being built. Its code has been removed; a copy
  of the recipes now moves from one Ruokalista to another with **Settings → Backup and sharing** (`app/export.py`).
- **New recipes in the app**: a form with Finnish and English side by side, or **import from a web address**, which reads
  the recipe data (schema.org/Recipe) that most recipe sites include (Valio, K-Ruoka, Kotikokki, Yhteishyvä…).
  The second language is then filled in by hand.
- **Paste from Claude**: Claude on the phone turns a screenshot, photo or idea into a set format, which is pasted into the
  new recipe form. Chosen over connecting Claude to the app directly, which would need a public address for the Pi.
- No way of importing brings pictures: recipes get photos only when we take our own.
- `import/` and `data/` stay **out of git**: they hold recipes copied from other people's websites.

## 10. Pages

| Page | What |
|---|---|
| `/` | Today: lunch and dinner, tap to open the cooking view; the next days below |
| `/recipes` | Browse and search, filters (category, day type, season, perishable, not for kids, favourites) |
| `/recipes/<id>` | Recipe and cooking view; edit |
| `/plan` | This and next period's planner |
| `/groceries` | Current grocery lists, tick items off |
| `/ingredients` | Ingredient dictionary |
| `/settings` | Section 8 |

The JSON API mirrors these, like sahkovahti (`/api/recipes`, `/api/plan`, `/api/groceries`, `/api/settings`…), so
sahkovahti's front page could later show today's menu.

## 11. Database (SQLite)

`ingredients`, `recipes`, `recipe_ingredients`, `recipe_steps`, `tags`, `recipe_tags`, `members`,
`holiday_periods`, `holidays` (built-in and our own: name FI + EN, dates, holiday meals), `recipe_holidays`
(recipe, holiday, always/sometimes), `day_overrides`, `plans` (period, status suggested/confirmed), `sessions`
(plan, recipe, cook date, locked, scale), `session_slots` (session, date, breakfast/lunch/dinner; several sessions can share a
slot, e.g. a holiday meal), `slot_guests` (date, meal, adults, kids), `plan_attendance` (plan, member, date, meal, home yes/no: the
answers to "who is home this week"), `regular_items` (ingredient or own text, amount,
unit, how often), `grocery_weeks` (weeks added before they have a plan), `next_items` (what's collected for them), `grocery_items` (plan, ingredient or own text, amount, unit, list main/extra, from recipe/regular/own,
ticked), `photos` (recipe, file name, date taken, cover yes/no), `meta` (settings as JSON, like sahkovahti).
What we've cooked before comes from confirmed plans.

## 12. Build order

1. **Basics**: project layout as in sahkovahti, database, ingredient dictionary, recipes (add, edit, browse),
   cooking view, both languages. Running on the Pi with `tailscale serve`.
2. **Bulk import** of our screenshots and links. *Done: 53 recipes; the import code has since been removed.*
3. **Settings and calendar**: members, lunch days, holidays and periods, Google Calendar, summer/winter mode.
   *Done together with step 1; regular items and holiday food settings come with their own steps.*
4. **Planner**: sessions, leftovers and lunches, rules, suggesting, editing, baking, guests, confirming. *Done; holiday food comes in step 6, the grocery list from a confirmed week in step 5.*
5. **Grocery list**: main and extra run, store order, shared ticking, regular items. *Done. Lines from recipes are
   worked out from the plan each time instead of being stored, so they follow changes by themselves; only own and
   regular items and the ticks are stored (`grocery_items`, `grocery_ticks`). Regular items are edited on the grocery
   list page (Settings links there). Pieces are rounded up to whole ones; package sizes come in step 7.*
6. **Holiday food**: holiday labels, holiday meals with several dishes, cooking ahead, holiday baking, order-ahead reminders.
   *Done. New Year is 31.12.–1.1. and May Day 30.4.–1.5., so the eve's dinner and sima can belong to them; Laskiainen
   is built in (its date moves with Easter). Built-in holidays can be switched off and their holiday meals changed;
   their dates are always worked out. Food goes to the first holiday lunch or dinner and covers the later holiday
   meals while it keeps. When fresh food cooked ahead doesn't fit the shopping windows, the extra run moves to a day
   that fits them all.*
7. **Extras**: today's menu on sahkovahti, history and favourites, own photos, rounding to package sizes, import from web address.
   *Done here: the Today page (`/`) and `/api/today`, open to other apps' pages on the home network; showing it on
   sahkovahti's front page is a change in sahkovahti. History comes from confirmed weeks. A package size is one number
   per ingredient, in the unit it's bought in. The web import reads JSON-LD; sites without recipe data can't be
   imported, and it never fetches addresses in the home network.*

Tests with `python3 -m unittest discover -s tests`, like sahkovahti: public holiday dates, day types, portion
scaling and unit conversion, adding up grocery items, and the planner's rules (perishable window, lunch coverage,
not-for-kids limit, holiday recipes only on their holiday), and which regular items are due.
