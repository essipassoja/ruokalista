"""config.toml loading (standard library tomllib)."""
from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Config:
    timezone: str = "Europe/Helsinki"
    db_path: Path = ROOT / "data" / "ruokalista.db"
    host: str = "0.0.0.0"
    port: int = 8081

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)


def load(path: str | Path | None = None) -> Config:
    p = Path(path) if path else ROOT / "config.toml"
    raw = tomllib.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
    app = raw.get("app", {})
    cfg = Config()
    cfg.timezone = str(app.get("timezone", cfg.timezone))
    ZoneInfo(cfg.timezone)   # fails early on a typo
    db = Path(app.get("db_path", cfg.db_path))
    cfg.db_path = db if db.is_absolute() else ROOT / db
    cfg.host = str(app.get("host", cfg.host))
    cfg.port = int(app.get("port", cfg.port))
    return cfg
