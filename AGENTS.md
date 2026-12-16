# Ruokalista — start here

A home web app for our family: recipes, a weekly menu planner and a grocery list, everything in
Finnish and English side by side. Runs on a Raspberry Pi next to sahkovahti, reached over Tailscale.

## Where things live

| You need | Read |
|---|---|
| What the app does now, run it, deploy it, the API, the module list | [README.md](README.md) |
| How a feature should behave, and why (planner rules, grocery list, holidays…) | [PLAN.md](PLAN.md), the section for it |
| What isn't built yet | [PLAN.md](PLAN.md) § 11 |
| Tables and columns | `app/db.py` (`MIGRATIONS`) |
| Fixed choices: categories, sections, units, in both languages | `app/vocab.py` |
| Defaults that aren't on the Settings page (port, timezone, db path) | `config.toml` |

## Where to go for a task

| Task | Start in |
|---|---|
| Menu suggestions, leftovers, sides, who eats, the planner rules | `app/planner.py`, then `app/static/plan/` |
| Grocery list, regular items, shops, added weeks | `app/groceries.py`, then `app/static/groceries/` |
| Recipes and ingredients: saving, checking | `app/store.py` |
| Weekday/weekend days, holidays, calendars | `app/settings.py`, `app/holidays.py`, `app/holiday_food.py`, `app/ical.py` |
| A new API endpoint | `app/server.py`: a method on `App`, then a row in `ROUTES` or `POST_ROUTES` |
| A new page | `app/static/<page>/`, a row in `PAGES` in `app/server.py`, and its files in `SHELL` in `app/static/sw.js` |
| Button and label text | `app/static/i18n.js` |
| Shared front-end code (header, search, ingredient dialog) | `app/static/app.js`, `app/static/base.css` |
| Backup and the copy to share | `app/export.py` |

## Rules that hold everywhere

- **Python 3.11+ standard library only**; static HTML/CSS/JS with **no external libraries and no build step**.
  On Windows, `pip install tzdata` is the one exception.
- **Both languages everywhere**: stored text, UI labels and error messages, which are `"Finnish / English"`.
- **The schema only grows**: add a new step at the end of `MIGRATIONS`; never edit one that has shipped.
- **No password** in the app: never open the port to the internet, never log or show the calendar address or the ntfy topic.
- **Only our own photos**: nothing ever fetches pictures from the web.
- `data/` and `import/` are out of git (they hold the family's data and recipes copied from websites). Don't commit them.
- The phone keeps a copy of `app/static/`; `sw.js` gets a new version by itself when any file changes.
- Same conventions as sahkovahti (`d:\Documents\sahkovahti`) for layout, README style and deployment.

## Checking a change

- Tests: `python -m unittest discover -s tests` (`python3` on the Pi). Add tests for planner and grocery rules.
- Run it: `python -m app`, then open <http://localhost:8081>.
- Work on a branch, then merge it into `main` with a message saying what it brings (see `git log`).
- When behaviour changes, update the README's "what works" list and the PLAN.md section in the same change.
