"""30-second previews to listen before downloading: Deezer's public search (no account, no key).

Only the song title and artist are sent; nothing from the library. Previews are streamed, not saved.
"""

from __future__ import annotations

import time
import urllib.parse

from ..matching.normalize import match_key
from .http import RateLimiter, get_json

SEARCH = "https://api.deezer.com/search?limit=5&q="
_limiter = RateLimiter(0.1)  # Deezer allows 50 requests in 5 s: one every 0.1 s keeps within it
_cache: dict[tuple[str, str], tuple[float, dict | None]] = {}
TTL = 20 * 60  # the preview links expire


def pick(data: list, name: str, artist: str, length_ms: int = 0) -> dict | None:
    """The first result by the same artist (else the first one) that has a preview. With the chart's length,
    the version whose length is closest (a live or extended version is a different song for the chart)."""
    usable = [t for t in data if isinstance(t, dict) and t.get("preview")]
    want = match_key(artist)
    same = [t for t in usable if want and want in match_key((t.get("artist") or {}).get("name", ""))]
    pool = same or usable
    if length_ms and pool:
        pool = sorted(pool, key=lambda t: abs((t.get("duration") or 0) * 1000 - length_ms))  # stable: rank kept
    t = (pool or [None])[0]
    if not t:
        return None
    return {"url": t["preview"], "cover": (t.get("album") or {}).get("cover_medium", ""),
            "title": t.get("title", name), "artist": (t.get("artist") or {}).get("name", artist),
            "duration_ms": int(t.get("duration") or 0) * 1000}


def find_preview(name: str, artist: str, fetch=get_json, length_ms: int = 0) -> dict | None:
    key = (name.strip(), artist.strip(), length_ms // 5000)
    hit = _cache.get(key)
    if not hit or time.time() - hit[0] > TTL:
        doc = fetch(SEARCH + urllib.parse.quote(f"{artist} {name}".strip()), _limiter)
        hit = _cache[key] = (time.time(), pick(doc.get("data") or [] if isinstance(doc, dict) else [], name, artist,
                                               length_ms))
    return hit[1]


def other_version(preview: dict | None, length_ms: int) -> bool:
    """The preview's song is much longer or shorter than the chart: probably another version (live, remix…)."""
    d = (preview or {}).get("duration_ms") or 0
    return bool(d and length_ms and abs(d - length_ms) / length_ms > 0.15)


TRACKS = "https://api.deezer.com/search?limit={n}&q="


def search_tracks(text: str, limit: int = 25, fetch=get_json) -> list[dict]:
    """Songs that exist, with or without a chart anywhere (title, artist, album, seconds, cover, preview url).
    Only the typed text is sent."""
    text = text.strip()
    if not text:
        return []
    doc = fetch(TRACKS.format(n=max(1, min(50, limit))) + urllib.parse.quote(text), _limiter)
    out, seen = [], set()
    for t in doc.get("data") or [] if isinstance(doc, dict) else []:
        if not isinstance(t, dict) or not t.get("title"):
            continue
        artist = (t.get("artist") or {}).get("name", "")
        key = (match_key(t["title"]), match_key(artist))
        if key in seen:
            continue
        seen.add(key)
        out.append({"title": t["title"], "artist": artist, "album": (t.get("album") or {}).get("title", ""),
                    "seconds": int(t.get("duration") or 0), "cover": (t.get("album") or {}).get("cover_medium", ""),
                    "url": t.get("preview") or ""})
    return out


ALBUMS = "https://api.deezer.com/search/album?limit=10&q="
ALBUM_TRACKS = "https://api.deezer.com/album/{id}/tracks?limit=200"


def album_tracks(album: str, artist: str = "", fetch=get_json) -> tuple[str, str, list[dict]]:
    """Every song of an album, from Deezer's public catalog: (album title, artist, songs as in search_tracks plus
    isrc). Only the album and artist names are sent. Empty list when no album by that name exists."""
    doc = fetch(ALBUMS + urllib.parse.quote(f"{artist} {album}".strip()), _limiter)
    data = [a for a in (doc.get("data") or [] if isinstance(doc, dict) else []) if isinstance(a, dict) and a.get("id")]
    want_t, want_a = match_key(album), match_key(artist)

    def score(a):
        t, ar = match_key(a.get("title", "")), match_key((a.get("artist") or {}).get("name", ""))
        return ((t == want_t) * 4 + (want_t in t or t in want_t) * 2 +
                (bool(want_a) and (want_a in ar or ar in want_a)) * 3)
    data = [a for a in data if score(a) >= 2]
    if not data:
        return album, artist, []
    best = max(data, key=score)
    doc = fetch(ALBUM_TRACKS.format(id=int(best["id"])), _limiter)
    cover = best.get("cover_medium", "")
    out = []
    for t in doc.get("data") or [] if isinstance(doc, dict) else []:
        if isinstance(t, dict) and t.get("title"):
            out.append({"title": t["title"], "artist": (t.get("artist") or {}).get("name", ""),
                        "album": best.get("title", album), "seconds": int(t.get("duration") or 0),
                        "cover": cover, "url": t.get("preview") or "", "isrc": t.get("isrc", "")})
    return best.get("title", album), (best.get("artist") or {}).get("name", artist), out


def without_charts(tracks: list[dict], results: list) -> list[dict]:
    """The tracks no chart result covers (same artist and the title inside the chart's name, or the reverse)."""
    def covered(t):
        tk, ak = match_key(t["title"]), match_key(t["artist"])
        for r in results:
            rk, ra = match_key(r.name), match_key(r.artist)
            if ak and ra and (ak in ra or ra in ak) and tk and rk and (tk in rk or rk in tk):
                return True
        return False
    return [t for t in tracks if not covered(t)]


# ---------------------------------------------------------------- big covers (only title and artist are sent)

ITUNES = "https://itunes.apple.com/search?entity=song&limit=5&term="


def hd_cover(url: str) -> str:
    """The same cover in a big size: Deezer 1000×1000, iTunes 1200×1200 (other links unchanged)."""
    import re

    if "dzcdn.net" in url or "deezer" in url:
        return re.sub(r"/\d+x\d+-", "/1000x1000-", url)
    if "mzstatic.com" in url:
        return re.sub(r"/\d+x\d+bb\.", "/1200x1200bb.", url)
    return url


def _cover_queries(name: str, artist: str) -> list[tuple[str, str]]:
    """(text to search, artist expected) from the most to the least exact: the whole names, then without
    "(TV Size)", "[chartgen]", "feat. …", then the first artist only, then the title alone."""
    import re

    clean = re.sub(r"\s*[\(\[][^\)\]]*[\)\]]", "", name or "").strip() or name
    clean = re.sub(r"\s+(feat\.?|ft\.?|with)\s.*$", "", clean, flags=re.I).strip() or clean
    first = re.split(r"\s*(?:,|&| x | feat\.?| ft\.?|/)\s*", artist or "", maxsplit=1)[0].strip()
    out = [(f"{artist} {name}".strip(), artist), (f"{artist} {clean}".strip(), artist),
           (f"{first} {clean}".strip(), first), (clean, first)]
    return list(dict.fromkeys(q for q in out if q[0]))


MB_RECORDING = "https://musicbrainz.org/ws/2/recording?fmt=json&limit=5&query="
CAA_FRONT = "https://coverartarchive.org/release/{id}/front-500"
_mb_limiter = RateLimiter(1.1)  # MusicBrainz asks for at most one request a second


def find_hd_cover(name: str, artist: str = "", fetch=get_json, deadline: float = 25.0) -> str:
    """A big cover for this song. It does not give up at the first miss: Deezer (1000×1000), iTunes
    (1200×1200) and MusicBrainz/Cover Art Archive, each with the exact names and then simpler ones, and a
    source that fails (offline, busy) is tried once more, until `deadline` seconds have passed. "" when none."""
    start = time.monotonic()

    from ..matching.finder import title_similarity

    def right(title: str) -> bool:  # the same song (not just the same artist): "Jane" is not "Stranger"
        clean = _cover_queries(name, "")[-1][0]  # without "[chartgen]", "(TV Size)", "feat. …"
        return title_similarity([name, clean], title or "") >= 85

    def deezer(q, want):
        doc = fetch(SEARCH + urllib.parse.quote(q), _limiter)
        data = [t for t in (doc or {}).get("data") or [] if isinstance(t, dict)]
        data = [t for t in data if right(t.get("title", ""))]
        same = [t for t in data if want and want in match_key((t.get("artist") or {}).get("name", ""))]
        for t in same or ([] if want else data):
            url = (t.get("album") or {}).get("cover_xl") or ""
            if url:
                return url
        return ""

    def itunes(q, want):
        doc = fetch(ITUNES + urllib.parse.quote(q), _limiter)
        res = [t for t in (doc or {}).get("results") or [] if isinstance(t, dict)]
        res = [t for t in res if right(t.get("trackName", ""))]
        same = [t for t in res if want and want in match_key(t.get("artistName", ""))]
        for t in same or ([] if want else res):
            if t.get("artworkUrl100"):
                return hd_cover(t["artworkUrl100"])
        return ""

    def musicbrainz(q, want):
        doc = fetch(MB_RECORDING + urllib.parse.quote(q), _mb_limiter)
        for rec in (doc or {}).get("recordings") or []:
            names = " ".join(a.get("name", "") for a in rec.get("artist-credit") or [] if isinstance(a, dict))
            if (want and want not in match_key(names)) or not right(rec.get("title", "")):
                continue
            for rel in rec.get("releases") or []:
                if isinstance(rel, dict) and rel.get("id"):
                    return CAA_FRONT.format(id=rel["id"])  # (a release with no picture: the download says so)
        return ""

    failed: list[tuple] = []
    for q, art in _cover_queries(name, artist):
        want = match_key(art)
        for source in (deezer, itunes, musicbrainz):
            if time.monotonic() - start > deadline:
                return ""
            try:
                url = source(q, want)
            except Exception:  # noqa: BLE001 - offline or busy: once more later
                failed.append((source, q, want))
                continue
            if url:
                return url
    for source, q, want in failed:  # the ones that did not answer, once more after a short wait
        if time.monotonic() - start > deadline:
            break
        time.sleep(1.5)
        try:
            url = source(q, want)
        except Exception:  # noqa: BLE001
            continue
        if url:
            return url
    return ""


ARTIST = "https://api.deezer.com/search/artist?limit=1&q="
ARTIST_TOP = "https://api.deezer.com/artist/{id}/top?limit={n}"
ARTIST_RELATED = "https://api.deezer.com/artist/{id}/related?limit=8"


def related_tracks(artists: list[str], have: set[tuple[str, str]], room: int, fetch=get_json,
                   cancel=lambda: False) -> list[dict]:
    """Songs to grow a list ("Encontrar músicas relacionadas"): the best-known songs of the list's own artists,
    then of similar artists (Deezer's public API; only artist names are sent). Never a song already in `have`
    (match_key of title and artist). At most `room` songs."""
    out: list[dict] = []
    seen = set(have)

    # every request at once (they were one after another: ~15 s; now about 1-2 s), the order kept as before
    from concurrent.futures import ThreadPoolExecutor

    def get(url):
        try:
            return fetch(url, _limiter)
        except Exception:  # noqa: BLE001 - one artist that fails never stops the others
            return {}

    def data(doc):
        return [x for x in (doc.get("data") or [] if isinstance(doc, dict) else []) if isinstance(x, dict)]

    def take_from(doc) -> None:
        for t in data(doc):
            if len(out) >= room or not t.get("title"):
                continue
            artist = (t.get("artist") or {}).get("name", "")
            key = (match_key(t["title"]), match_key(artist))
            if key in seen:
                continue
            seen.add(key)
            out.append({"title": t["title"], "artist": artist, "album": (t.get("album") or {}).get("title", ""),
                        "seconds": int(t.get("duration") or 0),
                        "cover": (t.get("album") or {}).get("cover_medium", "")})

    from concurrent.futures import wait

    def quick(fn, args, limit: float) -> list:
        """Every request at once; what is back within `limit` seconds (in order), a slow one is not waited for."""
        futs = [pool.submit(fn, a) for a in args]
        wait(futs, timeout=limit)
        return [f.result() for f in futs if f.done()]

    names = list(dict.fromkeys(a for a in artists if a))[:10]
    pool = ThreadPoolExecutor(8)
    try:
        found = quick(lambda n: get(ARTIST + urllib.parse.quote(n)), names, 4.0)
        ids = [d[0]["id"] for d in map(data, found) if d and d[0].get("id")]
        if cancel():
            return out
        for doc in quick(lambda i: get(ARTIST_TOP.format(id=i, n=10)), ids, 4.0):
            take_from(doc)
        if len(out) < room and not cancel():  # similar artists only when the list's own ones did not fill it
            related = quick(lambda i: get(ARTIST_RELATED.format(id=i)), ids, 2.5)
            others = list(dict.fromkeys(a["id"] for doc in related for a in data(doc) if a.get("id")))
            need = -(-(room - len(out)) // 5)  # five songs each: only as many artists as the room left needs
            for doc in quick(lambda i: get(ARTIST_TOP.format(id=i, n=5)), others[:need + 3], 2.0):
                take_from(doc)
    finally:
        pool.shutdown(wait=False, cancel_futures=True)  # a late answer is not waited for
    return out
