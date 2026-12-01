"""A tiny SQLite key/value cache with a time-to-live, so repeat scans don't burn rate limit."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
from pathlib import Path


def default_cache_path() -> Path:
    base = os.environ.get("DIBS_CACHE_DIR") or os.environ.get("XDG_CACHE_HOME")
    root = Path(base) if base else Path.home() / ".cache"
    if not os.environ.get("DIBS_CACHE_DIR"):
        root = root / "dibs"
    return root / "cache.sqlite3"


class Cache:
    def __init__(self, path: Path | str | None = None, ttl_seconds: int = 3600) -> None:
        self.path = Path(path) if path else default_cache_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.ttl = ttl_seconds
        self._db = sqlite3.connect(self.path)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, stored_at REAL, value TEXT)"
        )
        self._db.commit()

    @staticmethod
    def make_key(*parts: object) -> str:
        raw = json.dumps(parts, sort_keys=True, default=str)
        return hashlib.sha256(raw.encode()).hexdigest()

    def get(self, key: str, now: float | None = None) -> object | None:
        row = self._db.execute(
            "SELECT stored_at, value FROM cache WHERE key = ?", (key,)
        ).fetchone()
        if row is None:
            return None
        stored_at, value = row
        if (now if now is not None else time.time()) - stored_at > self.ttl:
            return None
        return json.loads(value)

    def set(self, key: str, value: object, now: float | None = None) -> None:
        self._db.execute(
            "INSERT OR REPLACE INTO cache (key, stored_at, value) VALUES (?, ?, ?)",
            (key, now if now is not None else time.time(), json.dumps(value)),
        )
        self._db.commit()

    def clear(self) -> int:
        n = self._db.execute("DELETE FROM cache").rowcount
        self._db.commit()
        return n

    def close(self) -> None:
        self._db.close()
