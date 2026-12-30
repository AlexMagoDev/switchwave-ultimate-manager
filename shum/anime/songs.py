"""The songs of the best known anime kept on this PC (AniSongDB, by the list of the most popular ones of AniList): from
which anime a song is, answered at once and also in the hours AniSongDB does not take searches by song. Renewed once a
month, in the background; nothing about the user's songs is sent to get it."""

from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path

from ..matching.normalize import fold, match_key
from ..providers.http import HttpError, RateLimiter, post_json

ANILIST = "https://graphql.anilist.co"
BY_IDS = "https://anisongdb.com/api/mal_ids_request"
PAGES, DAYS = 40, 30  # 50 anime a page
KEEP = ("songName", "songArtist", "songType", "animeENName", "animeJPName", "animeAltName", "animeVintage", "animeType")
QUERY = "query($p:Int){Page(page:$p,perPage:50){media(type:ANIME,sort:POPULARITY_DESC){idMal}}}"


def title_keys(title: str) -> set[str]:
    """How a title is looked up: written the same, or with the same sounds."""
    from .naming import _bare, _romaji
    from .sources import _split_native

    out = set()
    for t in (title, _bare(title), *_split_native(title or "")):
        out |= {match_key(t or "").replace(" ", ""), _romaji(t or "")}
    return out - {""}


class AnimeSongs:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.limiter = RateLimiter(1.0)
        self._lock = threading.Lock()
        self._rows: list[dict] | None = None
        self._title: dict[str, list[int]] = {}
        self._artist: dict[str, list[int]] = {}
        self._names: dict[str, set[str]] = {}
        self._running = False

    def _load(self) -> None:
        with self._lock:
            if self._rows is not None:
                return
            try:
                rows = [dict(zip(KEEP, r)) for r in json.loads(self.path.read_text(encoding="utf-8"))]
            except (OSError, ValueError, TypeError):
                rows = []
            title, artist, names = {}, {}, {}
            for i, r in enumerate(rows):
                for k in title_keys(r["songName"]):
                    title.setdefault(k, []).append(i)
                for w in set(re.findall(r"\w{3,}", fold(r["songArtist"] or ""))):
                    artist.setdefault(w, []).append(i)
                every = [r["animeENName"], r["animeJPName"], *(r["animeAltName"] or [])]
                names.setdefault(match_key(r["animeENName"] or r["animeJPName"] or ""), set()).update(x for x in every if x)
            self._title, self._artist, self._names, self._rows = title, artist, names, rows

    def ready(self) -> bool:
        self._load()
        return bool(self._rows)

    def by_title(self, title: str) -> list[dict]:
        self._load()
        with self._lock:  # (a renewed list may take its place meanwhile)
            rows, index = self._rows or [], self._title
        return [rows[i] for i in sorted({i for k in title_keys(title) for i in index.get(k, ())}) if i < len(rows)]

    def by_artist(self, artist: str) -> list[dict]:
        self._load()
        words = re.findall(r"\w{3,}", fold(artist))
        with self._lock:
            rows, index = self._rows or [], self._artist
        sets = [set(index.get(w, ())) for w in words]
        return [rows[i] for i in sorted(set.intersection(*sets)) if i < len(rows)] if sets else []

    def theme(self, show: str, which: str = "") -> list[dict]:
        """"Opening 2" (or every song) of the anime with that very name (in any language)."""
        from .naming import short

        self._load()
        same = (lambda n: match_key(n)) if which else (lambda n: match_key(short(n)))  # (every song: of any season)
        key = same(show)
        shows = {k for k, v in self._names.items() if key and any(same(n) == key for n in v)}
        return [r for r in self._rows or [] if which in ("", r["songType"])
                and match_key(r["animeENName"] or r["animeJPName"] or "") in shows]

    def other_names(self, anime: str) -> list[str]:
        """The anime's names in every language (the English one: the Japanese one), its seasons' too."""
        self._load()
        key = match_key(anime)
        return sorted(set().union(*(v for k, v in self._names.items() if k == key or len(key) >= 5 and k.startswith(key + " ")))
                      - {anime}) if key else []

    def match_name(self, typed: str) -> str:
        """The real name of an anime typed without its accents, apostrophes or spaces; "" when none is like that."""
        from ..matching.normalize import closeness, found_in

        self._load()
        got = {n for v in self._names.values() for n in v if found_in(typed, n)} if len(match_key(typed)) >= 3 else ()
        return min(got, key=lambda n: (closeness(typed, (n,)), len(n))) if got else ""

    def fresh(self) -> bool:
        try:
            return time.time() - self.path.stat().st_mtime < DAYS * 86400
        except OSError:
            return False

    def refresh(self, done=lambda: None) -> None:
        if self._running or self.fresh():
            return
        self._running = True
        threading.Thread(target=self._refresh, args=(done,), daemon=True).start()

    def _refresh(self, done=lambda: None) -> None:
        got: dict[tuple, list] = {}
        whole = False
        try:
            for page in range(1, PAGES + 1):
                for attempt in range(3):
                    try:
                        media = post_json(ANILIST, {"query": QUERY, "variables": {"p": page}}, self.limiter)["data"]["Page"]["media"]
                        ids = [m["idMal"] for m in media if m.get("idMal")]
                        rows = post_json(BY_IDS, {"mal_ids": ids}, self.limiter) if ids else []
                        break
                    except HttpError as e:
                        if attempt == 2 or e.code not in (429, 503):
                            raise
                        time.sleep(20)
                for r in rows if isinstance(rows, list) else ():
                    if isinstance(r, dict) and r.get("songName") and not r.get("isDub") and not r.get("isRebroadcast"):
                        row = [r.get(k) for k in KEEP]
                        got.setdefault(tuple(map(str, row[:4])), row)
            whole = True
        except Exception:  # noqa: BLE001 - offline or refused half way: what came is better than nothing
            pass
        try:
            if whole and got or len(got) > 1000 and not self.ready():
                tmp = self.path.with_suffix(".tmp")
                tmp.write_text(json.dumps(list(got.values()), ensure_ascii=False), encoding="utf-8")
                os.replace(tmp, self.path)
                if not whole:  # looked for again in two days, not in a month
                    old = time.time() - (DAYS - 2) * 86400
                    os.utime(self.path, (old, old))
                with self._lock:
                    self._rows = None
                done()
        except Exception:  # noqa: BLE001 - offline or refused: the old list stays, tried again another time
            pass
        finally:
            self._running = False
