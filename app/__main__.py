"""Run with:  python3 -m app            (from the project folder)
          python3 -m app --config /path/to/config.toml
"""
import argparse
import logging
import signal
import sys
from pathlib import Path

from . import config
from .db import DB
from .seed import load_seed_recipes, seed_ingredients, seed_shop_items
from .server import App, make_server
from .settings import Settings
from .store import Store


def main():
    ap = argparse.ArgumentParser(description="Ruokalista – recipes, weekly menu and grocery list")
    ap.add_argument("--config", help="path to config.toml")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")

    cfg = config.load(args.config)
    db = DB(cfg.db_path)
    if db.created:
        seed_ingredients(db)
        logging.info("new database at %s, starter ingredients added", cfg.db_path)
    if seed_shop_items(db):
        logging.info("everyday non-food items added to the dictionary")
    store = Store(db)
    # recipes from the one-time bulk import, if its file is next to the database
    added = load_seed_recipes(db, store, Path(cfg.db_path).parent / "seed_recipes.json")
    if added:
        logging.info("%d recipes added from seed_recipes.json", added)
    settings = Settings(db, cfg.tz)
    settings.warm_calendar()            # read the calendars while the server starts
    httpd = make_server(App(cfg, store, settings))
    # systemd stops the service with SIGTERM: exit cleanly so the database is closed properly
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    logging.info("ruokalista on http://%s:%d", cfg.host, cfg.port)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        db.close()


if __name__ == "__main__":
    main()
