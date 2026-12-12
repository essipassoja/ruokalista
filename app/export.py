"""Downloading the data as a zip: the database and our photos, ready to be unpacked into data/.

Two kinds: "all" is a full backup, and "share" is for giving to someone who starts their own
Ruokalista: recipes, ingredients and shops, without anything about our family.
"""
from __future__ import annotations

import json
import sqlite3
import tempfile
import zipfile
from contextlib import closing
from datetime import date
from pathlib import Path

from .db import DB
from .photos import Photos
from .settings import KEY as SETTINGS_KEY

KINDS = {"all": "ruokalista-backup", "share": "ruokalista-recipes"}
# What a shared copy keeps. These are lists of what to keep, so that anything added to the app later
# stays private until it's listed here.
SHARED_TABLES = {"ingredients", "recipes", "recipe_items", "recipe_steps", "recipe_holidays", "holidays", "shops",
                 "ingredient_shops", "meta"}
SHARED_META = {SETTINGS_KEY, "seeded_shop_items"}
SHARED_SETTINGS = {"section_order", "default_lang"}

README = """RUOKALISTA

Tässä paketissa on Ruokalista-sovelluksen tiedot: tietokanta (ruokalista.db) ja kuvat (photos).
Käyttöönotto: pysäytä sovellus, siirrä sen vanha data-kansio talteen, pura tämä paketti uuteen
data-kansioon ja käynnistä sovellus. Sovelluksen version pitää olla yhtä uusi tai uudempi kuin se,
josta paketti on ladattu.

This package has the data of the Ruokalista app: the database (ruokalista.db) and the photos.
To use it: stop the app, move its old data folder aside, unpack this package into a new data
folder and start the app. The app must be the same version as the one this came from, or newer.
"""


def _clean(con: sqlite3.Connection, photos: bool):
    """Leave only what can be shared."""
    keep = SHARED_TABLES | ({"photos"} if photos else set())
    con.execute("PRAGMA foreign_keys=OFF")
    for (table,) in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall():
        if table not in keep:
            con.execute(f'DELETE FROM "{table}"')
    # our own holidays are birthdays and such
    con.execute("DELETE FROM holidays WHERE key LIKE 'own%'")
    con.execute("DELETE FROM recipe_holidays WHERE holiday LIKE 'own%'")
    for key, value in con.execute("SELECT key, value FROM meta").fetchall():
        if key not in SHARED_META:
            con.execute("DELETE FROM meta WHERE key=?", (key,))
        elif key == SETTINGS_KEY:
            s = {k: v for k, v in json.loads(value).items() if k in SHARED_SETTINGS}
            con.execute("UPDATE meta SET value=? WHERE key=?", (json.dumps(s, ensure_ascii=False), key))
    con.commit()
    con.execute("VACUUM")         # deleted rows would otherwise still be readable inside the file


class Export:
    """Made ready first, so anything wrong is found before the download starts; then written out."""

    def __init__(self, db: DB, photos: Photos, kind: str, with_photos: bool, today: date):
        if kind not in KINDS:
            raise ValueError("what: all | share")
        self.photos = photos
        self.filename = f"{KINDS[kind]}-{today.isoformat()}.zip"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "export.db"
            db.copy_to(path)
            with closing(sqlite3.connect(path)) as con:
                if kind == "share":
                    _clean(con, with_photos)
                self.files = [f for (f,) in con.execute("SELECT file FROM photos ORDER BY id")]
            self.database = path.read_bytes()

    def write(self, out):
        """The zip into a file or a connection. The photos are read one at a time: there can be a lot."""
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as z:
            z.writestr("LUEMINUT-README.txt", README)
            z.writestr("ruokalista.db", self.database)
            for name in self.files:
                f = self.photos.path(name)
                if f and f.is_file():
                    z.write(f, "photos/" + name, zipfile.ZIP_STORED)      # a JPEG doesn't get any smaller
