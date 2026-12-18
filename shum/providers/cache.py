"""Small on-disk cache of web answers (search results, names), so repeated work is instant
and the free services are not asked the same thing twice."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path


class WebCache:
    def __init__(self, path: str | Path | None, ttl_days: float = 30):
        self.ttl = ttl_days * 86400
        self._lock = threading.Lock()
        self.conn = None
        if path:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            from ..core.dbopen import open_db

            self.conn = open_db(path, "CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, created REAL, value TEXT);")
        self._mem: dict[str, tuple[float, object]] = {}

    def get(self, key: str):
        now = time.time()
        with self._lock:
            hit = self._mem.get(key)
            if hit and now - hit[0] < self.ttl:
                return hit[1]
            if self.conn:
                row = self.conn.execute("SELECT created, value FROM cache WHERE key=?", (key,)).fetchone()
                if row and now - row[0] < self.ttl:
                    value = json.loads(row[1])
                    self._mem[key] = (row[0], value)
                    return value
        return None

    def put(self, key: str, value) -> None:
        now = time.time()
        with self._lock:
            self._mem[key] = (now, value)
            if self.conn:
                with self.conn:
                    self.conn.execute("INSERT OR REPLACE INTO cache VALUES (?,?,?)",
                                      (key, now, json.dumps(value, ensure_ascii=False)))

    def close(self) -> None:
        from ..core.dbopen import close_db

        close_db(self.conn)
