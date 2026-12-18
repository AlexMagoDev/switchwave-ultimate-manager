"""LRCLIB (https://lrclib.net/docs.md, read 2026-12-03): free, open lyrics database, no API key.

GET /api/get?track_name&artist_name&album_name&duration (seconds; matches within ±2 s, 404 when absent)
GET /api/search?track_name&artist_name | q (up to 20 records, no paging)
Records: id, trackName, artistName, albumName, duration, instrumental, syncedLyrics (LRC), plainLyrics.
Rules we follow: identify the client in the User-Agent (no personal data), sequential requests with a
pause (the docs suggest 200-500 ms; we wait 0.8 s), honour 429/503 by waiting. Only title, artist and
duration are sent — never the library.
"""

from __future__ import annotations

import urllib.parse

from .. import __version__
from ..providers.cache import WebCache
from ..providers.http import HttpError, RateLimiter, get_json

API = "https://lrclib.net/api/"
_LIMITER = RateLimiter(0.8)
_HEADERS = {"User-Agent": f"switchwave-ultimate-manager/{__version__} (desktop app)"}


class LrcLib:
    name = "LRCLIB"

    def __init__(self, cache: WebCache | None = None):
        self.cache = cache or WebCache(None)

    def _get(self, path: str, **params):
        url = API + path + "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v not in ("", None)})
        hit = self.cache.get(url)
        if hit is not None:
            return hit
        try:
            doc = get_json(url, _LIMITER, headers=_HEADERS, retries=3)
        except HttpError as e:
            if e.code != 404:
                raise
            doc = {}
        self.cache.put(url, doc)
        return doc

    def search(self, track: str, artist: str = "") -> list[dict]:
        doc = self._get("search", track_name=track, artist_name=artist)
        return doc if isinstance(doc, list) else []

    def search_text(self, q: str) -> list[dict]:
        doc = self._get("search", q=q)
        return doc if isinstance(doc, list) else []

    def get(self, track: str, artist: str, duration_s: float = 0) -> dict | None:
        doc = self._get("get", track_name=track, artist_name=artist,
                        duration=int(round(duration_s)) if 1 <= duration_s <= 3600 else None)
        return doc if isinstance(doc, dict) and doc.get("id") else None
