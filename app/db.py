"""SQLite storage. The schema grows in numbered steps (MIGRATIONS); PRAGMA user_version records
how many have been applied, so an existing database is upgraded in place on start-up."""
from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

MIGRATIONS = [
    # 1: ingredient dictionary and recipes
    """
    CREATE TABLE ingredients (
        id          INTEGER PRIMARY KEY,
        name_fi     TEXT NOT NULL DEFAULT '',
        name_en     TEXT NOT NULL DEFAULT '',
        section     TEXT NOT NULL DEFAULT 'other',   -- vocab.SECTIONS
        buy_unit    TEXT NOT NULL DEFAULT '',        -- vocab.UNITS, the unit we buy it in
        perishable  INTEGER NOT NULL DEFAULT 0,      -- spoils easily
        pantry      INTEGER NOT NULL DEFAULT 0       -- always at home: salt, oil, flour…
    );
    CREATE TABLE recipes (
        id              INTEGER PRIMARY KEY,
        name_fi         TEXT NOT NULL DEFAULT '',
        name_en         TEXT NOT NULL DEFAULT '',
        desc_fi         TEXT NOT NULL DEFAULT '',
        desc_en         TEXT NOT NULL DEFAULT '',
        category        TEXT NOT NULL DEFAULT 'food',     -- vocab.CATEGORIES
        day_type        TEXT NOT NULL DEFAULT 'either',   -- vocab.DAY_TYPES
        season          TEXT NOT NULL DEFAULT 'any',      -- vocab.SEASONS
        portions        REAL NOT NULL DEFAULT 4,          -- adult portions the recipe makes
        keeps_days      INTEGER NOT NULL DEFAULT 2,       -- how long leftovers keep
        reheats         INTEGER NOT NULL DEFAULT 1,       -- good as next day's lunch
        not_for_kids    INTEGER NOT NULL DEFAULT 0,
        main_ingredient TEXT NOT NULL DEFAULT '',         -- vocab.MAIN_INGREDIENTS
        prep_min        INTEGER,
        cook_min        INTEGER,
        favourite       INTEGER NOT NULL DEFAULT 0,
        notes           TEXT NOT NULL DEFAULT '',
        source_url      TEXT NOT NULL DEFAULT '',
        created         TEXT NOT NULL DEFAULT (datetime('now')),
        updated         TEXT NOT NULL DEFAULT (datetime('now'))
    );
    -- one row per ingredient line, or a heading line ("Kastike / Sauce") when ingredient_id is NULL
    CREATE TABLE recipe_items (
        recipe_id     INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
        pos           INTEGER NOT NULL,
        ingredient_id INTEGER REFERENCES ingredients(id),
        amount        REAL,
        unit          TEXT NOT NULL DEFAULT '',
        note_fi       TEXT NOT NULL DEFAULT '',   -- "hienonnettuna" / heading text
        note_en       TEXT NOT NULL DEFAULT '',   -- "finely chopped"
        PRIMARY KEY (recipe_id, pos)
    );
    CREATE INDEX recipe_items_ingredient ON recipe_items(ingredient_id);
    CREATE TABLE recipe_steps (
        recipe_id INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
        pos       INTEGER NOT NULL,
        text_fi   TEXT NOT NULL DEFAULT '',
        text_en   TEXT NOT NULL DEFAULT '',
        PRIMARY KEY (recipe_id, pos)
    );
    CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
    """,
    # 2: family members and holiday periods (the rest of the settings is JSON in meta)
    """
    CREATE TABLE members (
        id          INTEGER PRIMARY KEY,
        name        TEXT NOT NULL,
        birth_year  INTEGER NOT NULL,
        weight      REAL,                            -- own portion size; NULL = from the age group
        lunch_days  TEXT NOT NULL DEFAULT '1111111', -- usual lunch at home, Mon..Sun
        pos         INTEGER NOT NULL DEFAULT 0
    );
    CREATE TABLE holiday_periods (
        id       INTEGER PRIMARY KEY,
        name_fi  TEXT NOT NULL DEFAULT '',
        name_en  TEXT NOT NULL DEFAULT '',
        start    TEXT NOT NULL,                      -- YYYY-MM-DD, first day
        end      TEXT NOT NULL                       -- last day, included
    );
    """,
    # 3: the weekly planner
    """
    -- weekday or weekend changed by hand in the planner; beats everything else
    CREATE TABLE day_overrides (
        date  TEXT PRIMARY KEY,                      -- YYYY-MM-DD
        type  TEXT NOT NULL                          -- weekday | weekend
    );
    -- one plan per shopping period, which starts on a Saturday
    CREATE TABLE plans (
        id          INTEGER PRIMARY KEY,
        start       TEXT NOT NULL UNIQUE,            -- the Saturday the period starts
        shop_day    TEXT NOT NULL,                   -- sat | fri, as it was when planned
        status      TEXT NOT NULL DEFAULT 'draft',   -- draft | confirmed
        attendance  TEXT NOT NULL DEFAULT '{}',      -- JSON: who is home for lunch, who is away for dinner
        guests      TEXT NOT NULL DEFAULT '{}',      -- JSON: {"YYYY-MM-DD dinner": {"adults": 2, "kids": 1}}
        created     TEXT NOT NULL DEFAULT (datetime('now')),
        updated     TEXT NOT NULL DEFAULT (datetime('now'))
    );
    -- one recipe cooked once; it covers one or more meals (the first one, then leftovers)
    CREATE TABLE sessions (
        id         INTEGER PRIMARY KEY,
        plan_id    INTEGER NOT NULL REFERENCES plans(id) ON DELETE CASCADE,
        recipe_id  INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
        cook_date  TEXT,                             -- NULL: baking etc. "sometime this week"
        locked     INTEGER NOT NULL DEFAULT 0,       -- kept when suggesting again
        scale      REAL                              -- set by hand; NULL = worked out from who eats
    );
    CREATE INDEX sessions_plan ON sessions(plan_id);
    CREATE TABLE session_slots (
        session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
        date       TEXT NOT NULL,
        meal       TEXT NOT NULL,                    -- breakfast | lunch | dinner
        PRIMARY KEY (session_id, date, meal)
    );
    """,
    # 4: the grocery list. Lines from recipes are worked out from the plan every time, so they follow
    # changes to it; only what we add ourselves (regular and own items) and the ticks are stored.
    # The names are copied, so an item keeps its name if its dictionary entry is deleted.
    """
    CREATE TABLE regular_items (
        id            INTEGER PRIMARY KEY,
        ingredient_id INTEGER REFERENCES ingredients(id) ON DELETE SET NULL,
        text_fi       TEXT NOT NULL DEFAULT '',
        text_en       TEXT NOT NULL DEFAULT '',
        amount        REAL,
        unit          TEXT NOT NULL DEFAULT '',
        every         TEXT NOT NULL DEFAULT 'week',   -- week | 2weeks | month | ask
        pos           INTEGER NOT NULL DEFAULT 0
    );
    CREATE TABLE grocery_items (
        id            INTEGER PRIMARY KEY,
        plan_id       INTEGER NOT NULL REFERENCES plans(id) ON DELETE CASCADE,
        ingredient_id INTEGER REFERENCES ingredients(id) ON DELETE SET NULL,
        text_fi       TEXT NOT NULL DEFAULT '',
        text_en       TEXT NOT NULL DEFAULT '',
        amount        REAL,
        unit          TEXT NOT NULL DEFAULT '',
        list          TEXT NOT NULL DEFAULT 'main',   -- main | extra
        source        TEXT NOT NULL,                  -- regular | own
        regular_id    INTEGER REFERENCES regular_items(id) ON DELETE SET NULL,
        created       TEXT NOT NULL DEFAULT (datetime('now'))
    );
    CREATE INDEX grocery_items_plan ON grocery_items(plan_id);
    -- a ticked line; amounts is what the line said when it was ticked, so a line that grows
    -- afterwards (a bigger dish) shows up again
    CREATE TABLE grocery_ticks (
        plan_id  INTEGER NOT NULL REFERENCES plans(id) ON DELETE CASCADE,
        key      TEXT NOT NULL,
        amounts  TEXT NOT NULL DEFAULT '',
        PRIMARY KEY (plan_id, key)
    );
    """,
    # 5: holiday food. The built-in holidays (holidays.FOOD_HOLIDAYS) get a row here only once
    # something about them is changed in settings; our own holidays always have one.
    """
    CREATE TABLE holidays (
        key      TEXT PRIMARY KEY,                -- a built-in's key (joulu…), or own_N
        name_fi  TEXT NOT NULL DEFAULT '',
        name_en  TEXT NOT NULL DEFAULT '',
        start    TEXT,                            -- own: MM-DD every year, or YYYY-MM-DD once; built-in: NULL
        end      TEXT,
        meals    TEXT,                            -- JSON [[day index, meal], ...]; NULL = the built-in default
        active   INTEGER NOT NULL DEFAULT 1
    );
    CREATE TABLE recipe_holidays (
        recipe_id INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
        holiday   TEXT NOT NULL,
        mode      TEXT NOT NULL DEFAULT 'sometimes',   -- always | sometimes
        PRIMARY KEY (recipe_id, holiday)
    );
    ALTER TABLE recipes ADD COLUMN cook_ahead INTEGER NOT NULL DEFAULT 0;   -- made this many days before it's eaten
    ALTER TABLE recipes ADD COLUMN order_days INTEGER;                      -- order or buy this many days before the holiday
    ALTER TABLE recipes ADD COLUMN order_fi TEXT NOT NULL DEFAULT '';
    ALTER TABLE recipes ADD COLUMN order_en TEXT NOT NULL DEFAULT '';
    ALTER TABLE sessions ADD COLUMN holiday TEXT;                           -- added as this holiday's food
    """,
    # 6: our own photos (the files are in data/photos/)
    """
    CREATE TABLE photos (
        id         INTEGER PRIMARY KEY,
        recipe_id  INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
        file       TEXT NOT NULL UNIQUE,
        taken      TEXT NOT NULL,                    -- the day it was cooked
        cover      INTEGER NOT NULL DEFAULT 0,       -- shown in the recipe list and the planner
        created    TEXT NOT NULL DEFAULT (datetime('now'))
    );
    CREATE INDEX photos_recipe ON photos(recipe_id);
    """,
    # 7: package sizes, in the unit we buy it in (chicken 400 g, eggs 6 kpl): the grocery list rounds up to them
    """
    ALTER TABLE ingredients ADD COLUMN pack_size REAL;
    """,
    # 8: the usual dinner days of each family member (Mon..Sun, like lunch_days), and special food: recipes
    #    made from something we don't always have (moose, reindeer…), never suggested on their own
    """
    ALTER TABLE members ADD COLUMN dinner_days TEXT NOT NULL DEFAULT '1111111';
    ALTER TABLE recipes ADD COLUMN special INTEGER NOT NULL DEFAULT 0;
    """,
    # 9: shops. The grocery list covers more than food: each dictionary item is bought in one or more
    #    kinds of shop (none listed: the main one, the grocery store), and some are bought for someone
    #    (shampoo for mum, diapers for both kids). for_ids: family member ids, comma separated.
    """
    CREATE TABLE shops (
        id       INTEGER PRIMARY KEY,
        name_fi  TEXT NOT NULL DEFAULT '',
        name_en  TEXT NOT NULL DEFAULT '',
        main     INTEGER NOT NULL DEFAULT 0,      -- the grocery store: recipes, the extra run
        pos      INTEGER NOT NULL DEFAULT 0
    );
    INSERT INTO shops(id, name_fi, name_en, main, pos) VALUES
        (1, 'Ruokakauppa', 'Grocery store', 1, 0),
        (2, 'Lihakauppa', 'Butcher', 0, 1),
        (3, 'Apteekki', 'Pharmacy', 0, 2),
        (4, 'Vaatekauppa', 'Clothes shop', 0, 3),
        (5, 'Rautakauppa', 'Hardware store', 0, 4);
    CREATE TABLE ingredient_shops (
        ingredient_id INTEGER NOT NULL REFERENCES ingredients(id) ON DELETE CASCADE,
        shop_id       INTEGER NOT NULL REFERENCES shops(id) ON DELETE CASCADE,
        pos           INTEGER NOT NULL DEFAULT 0,  -- the first is where it goes on the list
        PRIMARY KEY (ingredient_id, shop_id)
    );
    ALTER TABLE ingredients ADD COLUMN per_person INTEGER NOT NULL DEFAULT 0;   -- ask who it's for
    ALTER TABLE grocery_items ADD COLUMN for_ids TEXT NOT NULL DEFAULT '';
    ALTER TABLE grocery_items ADD COLUMN shop_id INTEGER REFERENCES shops(id) ON DELETE SET NULL;
    ALTER TABLE regular_items ADD COLUMN for_ids TEXT NOT NULL DEFAULT '';
    -- a line moved to another of its shops for one week's list
    CREATE TABLE grocery_shop_choice (
        plan_id  INTEGER NOT NULL REFERENCES plans(id) ON DELETE CASCADE,
        key      TEXT NOT NULL,
        shop_id  INTEGER NOT NULL REFERENCES shops(id) ON DELETE CASCADE,
        PRIMARY KEY (plan_id, key)
    );
    """,
    # 10: side dishes. A food recipe is a complete meal, a main dish that needs a side, or a side dish
    #     (mashed potatoes, pasta, rice). A side is cooked with its main: side_of is the main's session,
    #     and the side covers the same meals.
    """
    ALTER TABLE recipes ADD COLUMN dish TEXT NOT NULL DEFAULT 'complete';
    ALTER TABLE sessions ADD COLUMN side_of INTEGER REFERENCES sessions(id) ON DELETE CASCADE;
    """,
    # 11: the next list: things noticed to be running out, collected any day without a week plan. They move
    #     to a week's own items (grocery_items) when that week is confirmed.
    """
    CREATE TABLE next_items (
        id            INTEGER PRIMARY KEY,
        ingredient_id INTEGER REFERENCES ingredients(id) ON DELETE SET NULL,
        text_fi       TEXT NOT NULL DEFAULT '',
        text_en       TEXT NOT NULL DEFAULT '',
        amount        REAL,
        unit          TEXT NOT NULL DEFAULT '',
        for_ids       TEXT NOT NULL DEFAULT '',
        shop_id       INTEGER REFERENCES shops(id) ON DELETE SET NULL,
        added         TEXT NOT NULL               -- the day it was put on the list
    );
    """,
    # 12: several weeks ahead: each week added on the grocery page is its own list to collect things on, until
    #     its menu is confirmed. What was on the one next list goes to the week after the last confirmed one.
    """
    CREATE TABLE grocery_weeks (start TEXT PRIMARY KEY);      -- a Saturday, like plans.start
    ALTER TABLE next_items ADD COLUMN week TEXT NOT NULL DEFAULT '';
    UPDATE next_items SET week = max(date('now', 'localtime', '-6 days', 'weekday 6'),
        coalesce((SELECT date(max(start), '+7 days') FROM plans WHERE status='confirmed'), ''));
    INSERT INTO grocery_weeks SELECT DISTINCT week FROM next_items;
    """,
    # 13: cooking timers, kept here so they go on when the page is closed; a message goes to ntfy when one runs out
    """
    CREATE TABLE timers (
        id         INTEGER PRIMARY KEY,
        recipe_id  INTEGER REFERENCES recipes(id) ON DELETE SET NULL,
        name_fi    TEXT NOT NULL DEFAULT '',          -- "Vaihe 3 · 20 min"
        name_en    TEXT NOT NULL DEFAULT '',
        total      INTEGER NOT NULL,                  -- seconds, as started
        end_at     REAL NOT NULL,                     -- unix time it runs out
        click      TEXT NOT NULL DEFAULT '',          -- the recipe's address, opened from the notification
        sent       INTEGER NOT NULL DEFAULT 0         -- ran out and handled (closing it deletes the row)
    );
    """,
    # 14: a dish we didn't cook last week moves to this week: carried_from is last week's session. The
    #     ingredients were bought already, so it's left off the grocery list, and the old one counts as not cooked.
    """
    ALTER TABLE sessions ADD COLUMN carried_from INTEGER REFERENCES sessions(id) ON DELETE SET NULL;
    CREATE INDEX sessions_carried ON sessions(carried_from);
    """,
    # 15: details on what we add to the list ("AA, 1.5 V" for batteries), and ingredients that can replace the
    #     one above them in a recipe (butter or margarine). Which one we buy is chosen per week's list:
    #     grocery_choices holds the chosen one of each such group; a group without a row gets its first line.
    """
    ALTER TABLE grocery_items ADD COLUMN note TEXT NOT NULL DEFAULT '';
    ALTER TABLE next_items ADD COLUMN note TEXT NOT NULL DEFAULT '';
    ALTER TABLE regular_items ADD COLUMN note TEXT NOT NULL DEFAULT '';
    ALTER TABLE recipe_items ADD COLUMN alt INTEGER NOT NULL DEFAULT 0;     -- or the ingredient line above it
    CREATE TABLE grocery_choices (
        plan_id       INTEGER NOT NULL REFERENCES plans(id) ON DELETE CASCADE,
        recipe_id     INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
        ingredient_id INTEGER NOT NULL REFERENCES ingredients(id) ON DELETE CASCADE,
        PRIMARY KEY (plan_id, recipe_id, ingredient_id)
    );
    """,
]


class DB:
    def __init__(self, path: Path | str):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")   # safe with WAL, fewer flushes to the SD card
        self._lock = threading.RLock()
        self.created = self._migrate()

    def _migrate(self) -> bool:
        """Apply the schema steps not yet in the file. Returns True for a brand new database."""
        with self._lock:
            done = self._conn.execute("PRAGMA user_version").fetchone()[0]
            for n, sql in enumerate(MIGRATIONS[done:], start=done + 1):
                # one step is one transaction: it is applied whole or not at all
                try:
                    self._conn.executescript(f"BEGIN;\n{sql}\nPRAGMA user_version={n};\nCOMMIT;")
                except Exception:
                    if self._conn.in_transaction:
                        self._conn.execute("ROLLBACK")
                    raise
            return done == 0

    @contextmanager
    def tx(self):
        """One transaction: everything inside is saved together, or nothing if an error is raised."""
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                yield self._conn
                self._conn.execute("COMMIT")
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise

    def query(self, sql: str, args=()) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._conn.execute(sql, args).fetchall()]

    def get_meta(self, key: str) -> str | None:
        rows = self.query("SELECT value FROM meta WHERE key=?", (key,))
        return rows[0]["value"] if rows else None

    def set_meta(self, key: str, value: str):
        with self.tx() as c:
            c.execute("INSERT INTO meta(key, value) VALUES(?, ?) "
                      "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))

    def copy_to(self, path: Path | str):
        """A complete copy in one file (no -wal file beside it), also while the app is in use."""
        with self._lock:
            self._conn.execute("VACUUM INTO ?", (str(path),))

    def close(self):
        with self._lock:
            self._conn.close()
