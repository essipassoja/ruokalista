"""Cooking timers kept on the server, so they keep going when the phone is locked or the page is
closed, and every device sees them. When one runs out, a message goes to the ntfy topic set in
Settings (https://ntfy.sh): every phone subscribed to the topic rings.
"""
from __future__ import annotations

import json
import logging
import threading
import time
import urllib.request

from .db import DB
from .settings import Settings, check_settings
from .store import _text

log = logging.getLogger("timers")
CHECK_EVERY_S = 2
MAX_SECONDS = 24 * 3600
MAX_RUNNING = 20
KEEP_DONE_S = 12 * 3600    # a finished timer nobody closed disappears after this
STALE_S = 10 * 60          # no message for a timer that ran out longer ago than this


def send(server: str, topic: str, title: str, message: str, *, tags: list[str] | None = None,
         priority: int = 3, click: str = "") -> None:
    """Publish one message. JSON publishing keeps ä/ö intact (HTTP headers can't)."""
    body = {"topic": topic, "title": title, "message": message, "tags": tags or [], "priority": priority}
    if click:
        body["click"] = click
    req = urllib.request.Request(server.rstrip("/") + "/", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": "ruokalista/1.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        resp.read()


class Timers:
    def __init__(self, db: DB, settings: Settings, sender=send):
        self.db, self.settings, self.sender = db, settings, sender
        self.last_error: str | None = None

    # ---------------- the page ----------------
    def list(self, now: float | None = None) -> dict:
        now = time.time() if now is None else now
        rows = self.db.query("SELECT id, recipe_id, name_fi, name_en, total, end_at, sent FROM timers "
                             "WHERE end_at > ? ORDER BY end_at, id", (now - KEEP_DONE_S,))
        for r in rows:
            r["sent"] = bool(r["sent"])
        # now: the page's clock may be off, it counts from the server's
        return {"timers": rows, "now": now, "notify": bool(self.settings.values()["ntfy_topic"])}

    def start(self, body: dict, now: float | None = None) -> dict:
        now = time.time() if now is None else now
        if not isinstance(body, dict):
            raise ValueError("Virheellinen ajastin / Invalid timer")
        try:
            sec = int(body.get("seconds"))
        except (TypeError, ValueError):
            raise ValueError("seconds puuttuu / seconds is missing") from None
        if not 0 < sec <= MAX_SECONDS:
            raise ValueError("Ajastin on 1 s – 24 h / A timer is 1 s – 24 h")
        recipe = body.get("recipe_id")
        recipe = int(recipe) if recipe and self.db.query("SELECT 1 FROM recipes WHERE id=?", (int(recipe),)) else None
        click = str(body.get("click") or "")
        if not click.startswith(("http://", "https://")) or len(click) > 300:
            click = ""
        with self.db.tx() as c:
            if c.execute("SELECT count(*) FROM timers WHERE end_at > ?", (now,)).fetchone()[0] >= MAX_RUNNING:
                raise ValueError(f"Enintään {MAX_RUNNING} ajastinta / At most {MAX_RUNNING} timers")
            c.execute("INSERT INTO timers(recipe_id, name_fi, name_en, total, end_at, click) VALUES(?,?,?,?,?,?)",
                      (recipe, _text(body, "name_fi", 120), _text(body, "name_en", 120), sec, now + sec, click))
        return self.list(now)

    def dismiss(self, body: dict) -> dict:
        try:
            tid = int(body.get("id"))
        except (TypeError, ValueError):
            raise ValueError("id puuttuu / id is missing") from None
        with self.db.tx() as c:
            c.execute("DELETE FROM timers WHERE id=?", (tid,))
        return self.list()

    def test(self, body: dict) -> dict:
        """A test message to the topic on the settings page, before it is saved."""
        s =check_settings({**self.settings.values(), "ntfy_server": body.get("ntfy_server"),
                            "ntfy_topic": body.get("ntfy_topic")})
        if not s["ntfy_topic"]:
            raise ValueError("Anna aihe / Give the topic")
        try:
            self.sender(s["ntfy_server"], s["ntfy_topic"], "Ruokalista: testi / test",
                        "Ajastimet soivat tässä. / Timers will ring here.", tags=["stopwatch"], priority=4)
        except Exception as e:
            raise ValueError(f"Lähetys epäonnistui / Sending failed: {type(e).__name__}: {e}") from None
        return {"ok": True}

    # ---------------- in the background ----------------
    def check(self, now: float | None = None) -> list[int]:
        """Sends a message for each timer that has run out; returns their ids. Separate from run() for tests."""
        now = time.time() if now is None else now
        due = self.db.query("SELECT id, name_fi, name_en, end_at, click FROM timers WHERE sent=0 AND end_at <= ? "
                            "ORDER BY end_at", (now,))
        if not due:
            return []
        with self.db.tx() as c:
            # old ones nobody closed
            c.execute("DELETE FROM timers WHERE end_at <= ?", (now - KEEP_DONE_S,))
            # marked first: a message that fails is not sent again and again
            c.executemany("UPDATE timers SET sent=1 WHERE id=?", [(t["id"],) for t in due])
        s = self.settings.values()
        if not s["ntfy_topic"]:
            return [t["id"] for t in due]
        for t in due:
            if now - t["end_at"] > STALE_S:
                continue          # ran out while the server was off: no ringing hours later
            name = " / ".join(x for x in dict.fromkeys([t["name_fi"], t["name_en"]]) if x)
            try:
                self.sender(s["ntfy_server"], s["ntfy_topic"], "⏱ Aika loppui! / Time's up!", name or "Ajastin / Timer",
                            tags=["stopwatch"], priority=5, click=t["click"])
                self.last_error = None
                log.info("timer %s: sent", t["id"])
            except Exception as e:  # network down, bad server
                self.last_error = f"{type(e).__name__}: {e}"
                log.warning("timer notification failed: %s", self.last_error)
        return [t["id"] for t in due]

    def run_in_background(self) -> threading.Thread:
        def loop():
            while True:
                try:
                    self.check()
                except Exception:
                    log.exception("timer check failed")
                time.sleep(CHECK_EVERY_S)
        th = threading.Thread(target=loop, daemon=True, name="timers")
        th.start()
        return th
