"""Our own photos of the food: taken with the phone (the page makes them about 1600 px JPEG before
sending), saved as files in data/photos/ next to the database. One photo of a recipe is its cover.
The app never fetches pictures from anywhere else.
"""
from __future__ import annotations

import os
import re
import secrets
from datetime import date
from pathlib import Path

from .db import DB
from .store import _id

MAX_BYTES = 8_000_000             # a resized photo is a few hundred kB; a phone's original can be a few MB
MAX_PER_RECIPE = 60
FILE_RE = re.compile(r"\d+-[0-9a-f]{16}\.jpg")


class Photos:
    def __init__(self, db: DB, folder: Path | str):
        self.db, self.dir = db, Path(folder)

    @staticmethod
    def url(file: str) -> str:
        return "/photos/" + file

    def of(self, recipe_id: int) -> list[dict]:
        rows = self.db.query("SELECT id, file, taken, cover FROM photos WHERE recipe_id=? ORDER BY cover DESC, taken DESC, id DESC",
                             (recipe_id,))
        for r in rows:
            r["cover"], r["url"] = bool(r["cover"]), self.url(r.pop("file"))
        return rows

    def path(self, name: str) -> Path | None:
        """The file for /photos/<name>, or None: only names the app made itself."""
        return self.dir / name if FILE_RE.fullmatch(name) else None

    def add(self, recipe_id, data: bytes, taken: str | None) -> dict:
        rid = _id(recipe_id, "recipe")
        if not self.db.query("SELECT 1 FROM recipes WHERE id=?", (rid,)):
            raise ValueError("Reseptiä ei löydy / Recipe not found")
        if not data.startswith(b"\xff\xd8\xff"):
            raise ValueError("Kuvan pitää olla JPEG / The photo must be a JPEG")
        try:
            taken = date.fromisoformat(taken).isoformat() if taken else date.today().isoformat()
        except ValueError:
            raise ValueError("taken: VVVV-KK-PP / YYYY-MM-DD") from None
        if self.db.query("SELECT count(*) AS n FROM photos WHERE recipe_id=?", (rid,))[0]["n"] >= MAX_PER_RECIPE:
            raise ValueError(f"Enintään {MAX_PER_RECIPE} kuvaa / At most {MAX_PER_RECIPE} photos")
        self.dir.mkdir(parents=True, exist_ok=True)
        name = f"{rid}-{secrets.token_hex(8)}.jpg"
        tmp = self.dir / (name + ".part")
        tmp.write_bytes(data)
        os.replace(tmp, self.dir / name)              # never a half-written photo
        try:
            with self.db.tx() as c:
                first = not c.execute("SELECT 1 FROM photos WHERE recipe_id=?", (rid,)).fetchone()
                c.execute("INSERT INTO photos(recipe_id, file, taken, cover) VALUES(?,?,?,?)", (rid, name, taken, int(first)))
        except Exception:
            (self.dir / name).unlink(missing_ok=True)
            raise
        return {"photos": self.of(rid)}

    def set_cover(self, photo_id) -> dict:
        rows = self.db.query("SELECT recipe_id FROM photos WHERE id=?", (_id(photo_id, "id"),))
        if not rows:
            raise ValueError("Kuvaa ei löydy / Photo not found")
        rid = rows[0]["recipe_id"]
        with self.db.tx() as c:
            c.execute("UPDATE photos SET cover=(id=?) WHERE recipe_id=?", (int(photo_id), rid))
        return {"photos": self.of(rid)}

    def delete(self, photo_id) -> dict:
        """Deleted from the Pi too. If it was the cover, the newest other photo becomes the cover."""
        rows = self.db.query("SELECT recipe_id, file, cover FROM photos WHERE id=?", (_id(photo_id, "id"),))
        if not rows:
            raise ValueError("Kuvaa ei löydy / Photo not found")
        p = rows[0]
        with self.db.tx() as c:
            c.execute("DELETE FROM photos WHERE id=?", (int(photo_id),))
            if p["cover"]:
                c.execute("UPDATE photos SET cover=1 WHERE id=(SELECT id FROM photos WHERE recipe_id=? "
                          "ORDER BY taken DESC, id DESC LIMIT 1)", (p["recipe_id"],))
        (self.dir / p["file"]).unlink(missing_ok=True)
        return {"photos": self.of(p["recipe_id"])}

    def delete_recipe(self, recipe_id):
        """Before a recipe is deleted: its photo files go too (the rows go with the recipe)."""
        for r in self.db.query("SELECT file FROM photos WHERE recipe_id=?", (_id(recipe_id, "id"),)):
            (self.dir / r["file"]).unlink(missing_ok=True)
