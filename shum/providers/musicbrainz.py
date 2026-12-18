"""MusicBrainz: official Latin names of songs and artists (a Japanese title -> its official romaji).

API: https://musicbrainz.org/doc/MusicBrainz_API (JSON with fmt=json). Rules we follow:
at most one request per second, an identifying User-Agent, retry after 503 ("slow down").
Confirmed live on 2026-12-02: work search returns aliases (official romaji); artist search
returns sort-name and aliases. Only song titles and artist names are sent — never the library.
"""

from __future__ import annotations

import urllib.parse

from ..matching.japanese import has_japanese
from ..matching.normalize import fold
from .cache import WebCache
from .http import RateLimiter, get_json

API = "https://musicbrainz.org/ws/2/"
_LIMITER = RateLimiter(1.1)  # shared by every instance: the limit is per computer


def _latin(t: str) -> bool:
    return bool(t) and not has_japanese(t) and all(ord(c) < 0x2E80 for c in t)


def _esc(t: str) -> str:
    return "".join("\\" + c if c in '+-&|!(){}[]^"~*?:\\/' else c for c in t)


class MusicBrainz:
    name = "MusicBrainz"

    def __init__(self, cache: WebCache | None = None):
        self.cache = cache or WebCache(None)

    def _get(self, path: str, **params) -> dict:
        url = API + path + "?" + urllib.parse.urlencode({**params, "fmt": "json"})
        hit = self.cache.get(url)
        if hit is not None:
            return hit
        doc = get_json(url, _LIMITER, retries=3)
        self.cache.put(url, doc)
        return doc

    def title_aliases(self, title: str, artist: str = "") -> list[str]:
        """Latin names of the work `title` (by `artist` when given), best first."""
        q = f'work:"{_esc(title)}"' + (f' AND artist:"{_esc(artist)}"' if artist else "")
        works = self._get("work", query=q, limit=5).get("works") or []
        if not works and artist:
            works = self._get("work", query=f'work:"{_esc(title)}"', limit=5).get("works") or []
        want = fold(title)
        out: list[str] = []
        for w in works:
            names = [w.get("title", "")] + [a.get("name", "") for a in w.get("aliases") or []]
            if want not in {fold(n) for n in names} or int(w.get("score") or 0) < 80:
                continue
            aliases = sorted(w.get("aliases") or [], key=lambda a: (not a.get("primary"),
                                                                     a.get("locale") not in ("ja-Latn", "en")))
            for n in [w.get("title", "")] + [a.get("name", "") for a in aliases]:
                if _latin(n) and fold(n) not in {fold(x) for x in out}:
                    out.append(n)
        return sorted(out, key=lambda n: "(" in n)[:5]  # "Title" before "Title (Piano)"

    def artist_aliases(self, name: str) -> list[str]:
        """Latin spellings of an artist (Do As Infinity, 高橋洋子 -> Yoko Takahashi…)."""
        arts = self._get("artist", query=f'artist:"{_esc(name)}" OR alias:"{_esc(name)}"', limit=3).get("artists") or []
        want = fold(name).replace(" ", "")
        out: list[str] = []
        for a in arts:
            names = [a.get("name", ""), a.get("sort-name", "")] + [x.get("name", "") for x in a.get("aliases") or []]
            if want not in {fold(n).replace(" ", "") for n in names} or int(a.get("score") or 0) < 80:
                continue
            sort = a.get("sort-name", "")
            if "," in sort:  # "Takahashi, Yoko" -> "Yoko Takahashi"
                last, first = [x.strip() for x in sort.split(",", 1)]
                names.append(f"{first} {last}")
            for n in names:
                if _latin(n) and "," not in n and fold(n) not in {fold(x) for x in out}:
                    out.append(n)
            break  # the best matching artist only
        return out


def soundtrack_tracks(mb: MusicBrainz, text: str, limit: int = 20) -> list[dict]:
    """The songs of a movie's or series' soundtrack named `text` (MusicBrainz release groups of type Soundtrack
    whose title starts with it, the most released first). Only the typed text is sent. Same dicts as Deezer's
    search_tracks: title, artist, album, seconds, cover."""
    want = fold(text)
    if len(want) < 3:
        return []
    groups = mb._get("release-group", query=f'releasegroup:"{_esc(text)}" AND secondarytype:soundtrack',
                     limit=10).get("release-groups") or []
    def named(g: dict) -> bool:  # "Name", "Name: Season 2", "Name (Original Score)"; never a song that only contains the word
        t = g.get("title", "").strip().lower()
        return t == text.strip().lower() or any(t.startswith(text.strip().lower() + c) for c in (":", " (", " -", " –", " ["))

    def series(g: dict) -> bool:
        return any(w in fold(g.get("title", "")) for w in ("season", "series", "film", "movie", "motion picture"))

    # a bare "You" by anyone is not the series: a bare title needs a known soundtrack (3+ releases) or the word
    groups = [g for g in groups if int(g.get("score") or 0) >= 80 and named(g)
              and (len(g.get("releases") or []) >= 3 or series(g) or ":" in g.get("title", "")
                   or "(" in g.get("title", ""))]
    groups.sort(key=lambda g: (-len(g.get("releases") or []), not series(g)))
    out: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for g in groups[:2]:
        rel = (mb._get("release", **{"release-group": g["id"], "inc": "recordings+artist-credits", "limit": 1})
               .get("releases") or [])
        if not rel:
            continue
        for m in rel[0].get("media") or []:
            for t in m.get("tracks") or []:
                artist = ", ".join(a.get("name", "") for a in t.get("artist-credit") or [])
                key = (fold(t.get("title", "")), fold(artist))
                if not t.get("title") or key in seen or len(out) >= limit:
                    continue
                seen.add(key)
                out.append({"title": t["title"], "artist": artist, "album": g.get("title", ""),
                            "seconds": int(t.get("length") or 0) // 1000,
                            "cover": f"https://coverartarchive.org/release-group/{g['id']}/front-250"})
    return out
