"""30-second previews to listen before downloading: Deezer's public search (no account, no key).

Only the song title and artist are sent; nothing from the library. Previews are streamed, not saved.
"""

from __future__ import annotations

import re
import time
import urllib.parse

from ..matching.normalize import match_key
from .http import HttpError, RateLimiter, get_json

SEARCH = "https://api.deezer.com/search?limit=10&q="
_itunes_limiter = RateLimiter(1.0)
_limiter = RateLimiter(0.1)  # Deezer allows 50 requests in 5 s: one every 0.1 s keeps within it
_cache: dict[tuple[str, str], tuple[float, dict | None]] = {}
TTL = 20 * 60  # the preview links expire


# somebody else singing or playing it: never the song asked for, unless the name asked for says so too
_COPY = re.compile(r"\bcover(ed|s)?\b|karaoke|カラオケ|オルゴール|\borgel\b|music box|\bmelody\b|\btribute\b|made famous|"
                   r"originally performed|in the style of|歌ってみた|\bnightcore\b|\b8[- ]?bit\b|\blullaby\b|off vocal|"
                   r"\binstrumental\b|\bpiano (ver|arr|solo)|\bguitar (ver|arr)|\[mixed\]", re.I)


def artist_names(artist: str) -> list[str]:
    """Every way the artist may be written in a store: "アルファ (ALPHA)" is both names; "A feat. B": A."""
    from ..matching.identify import split_artists
    from ..matching.japanese import auto_romaji, has_japanese

    out = [artist, re.sub(r"\s*[\(\[（].*$", "", artist or ""), *re.findall(r"[\(\[（]\s*(?:CV[.:：]?\s*)?([^\)\]）]+)", artist or "")]
    out += [x for a in list(out) for x in split_artists(a)[:1]]
    out += [auto_romaji(a) for a in list(out) if has_japanese(a)]
    return list(dict.fromkeys(a.strip() for a in out if len(match_key(a)) >= 2))


def by_artist(track_artist: str, artist: str) -> bool:
    from rapidfuzz import fuzz

    got = match_key(track_artist)
    for a in artist_names(artist):
        want = match_key(a)
        if want == got or min(len(want), len(got)) >= 3 and (want in got or got in want or fuzz.token_sort_ratio(want, got) >= 88
                                                             or fuzz.ratio(want.replace(" ", ""), got.replace(" ", "")) >= 88):
            return True
    return False


def pick(data: list, name: str, artist: str, length_ms: int = 0) -> dict | None:
    """The song itself, by who sings it: the same artist and title; else the same artist, when the store writes the
    title in Japanese; else (the artist written in a way nobody can compare) the best known song of that very title.
    Never a cover, a karaoke or a music box version. With the chart's length, the version whose length is closest."""
    from ..matching.finder import title_similarity
    from ..matching.japanese import has_japanese

    clean = _cover_queries(name, "")[-1][0] if name else name

    def right(title: str) -> bool:
        parts = [title, re.sub(r"\s*[\(\[（].*$", "", title), *re.split(r"\s+[-–—/]\s+", title)]
        return any(title_similarity([name, clean], x) >= 85 for x in parts if x.strip())

    def who(t) -> str:
        return (t.get("artist") or {}).get("name", "")

    usable = [t for t in data if isinstance(t, dict) and t.get("preview")]
    if not _COPY.search(name or ""):
        # (the album's name only counts against somebody else: the artist's own album may be called "Melody")
        usable = [t for t in usable if not _COPY.search(t.get("title", "")) and (
            by_artist(who(t), artist) or not _COPY.search((t.get("album") or {}).get("title", "")))]
    same = [t for t in usable if by_artist(who(t), artist)] if match_key(artist) else []
    pool = [t for t in same if right(t.get("title", ""))] or \
           [t for t in same if has_japanese(t.get("title", "")) != has_japanese(name)][:1]
    if not pool:
        # another artist only when the two names cannot be compared (one in Japanese, the other in our letters)
        pool = sorted((t for t in usable if right(t.get("title", "")) and (
            not match_key(artist) or has_japanese(who(t)) != has_japanese(artist))), key=lambda t: -(t.get("rank") or 0))[:1]
    if not re.search(r"\btv\b", name or "", re.I):  # the whole song before its cut for TV
        pool = sorted(pool, key=lambda t: bool(re.search(r"\btv\b", t.get("title", ""), re.I)))
    if length_ms and pool:
        pool = sorted(pool, key=lambda t: abs((t.get("duration") or 0) * 1000 - length_ms))  # stable: rank kept
    t = (pool or [None])[0]
    if not t:
        return None
    return {"url": t["preview"], "cover": (t.get("album") or {}).get("cover_medium", ""),
            "title": t.get("title", name), "artist": who(t) or artist,
            "duration_ms": int(t.get("duration") or 0) * 1000}


def _itunes_jp(text: str, fetch) -> list[dict]:
    """iTunes Japan's answer in Deezer's words."""
    doc = fetch("https://itunes.apple.com/search?entity=song&limit=10&country=jp&term=" + urllib.parse.quote(text), _itunes_limiter)
    return [{"title": r.get("trackName", ""), "artist": {"name": r.get("artistName", "")}, "preview": r.get("previewUrl", ""),
             "album": {"title": r.get("collectionName", ""), "cover_medium": (r.get("artworkUrl100") or "").replace("100x100bb", "300x300bb")},
             "duration": (r.get("trackTimeMillis") or 0) // 1000}
            for r in (doc or {}).get("results") or [] if isinstance(r, dict)]


def find_preview(name: str, artist: str, fetch=get_json, length_ms: int = 0) -> dict | None:
    key = (name.strip(), artist.strip(), length_ms // 5000)
    hit = _cache.get(key)
    if not hit or time.time() - hit[0] > TTL:
        clean = _cover_queries(name, "")[-1][0] if name.strip() else name
        got, seen, loose = None, set(), None
        # the artist's plain names too: with "アルファ (ALPHA)" the store answers with covers first
        names = sorted(artist_names(artist), key=lambda a: not a.isascii()) or [artist]
        for q in dict.fromkeys(x.strip() for x in (f"{artist} {name}", *(f"{a} {clean}" for a in names[:3]))):
            if q in seen:
                continue
            seen.add(q)
            doc = fetch(SEARCH + urllib.parse.quote(q), _limiter)
            got = pick(doc.get("data") or [] if isinstance(doc, dict) else [], name, artist, length_ms)
            if got and (not match_key(artist) or by_artist(got["artist"], artist)):
                break
            loose, got = loose or got, None
        if not got and match_key(artist):  # the Japanese store has many anime songs Deezer does not
            for q in dict.fromkeys(f"{a} {clean}" for a in names[:2]):
                try:
                    got = pick(_itunes_jp(q, fetch), name, artist, length_ms)
                except (HttpError, OSError, ValueError):
                    break  # busy: only an extra way
                if got:
                    break
        hit = _cache[key] = (time.time(), got or loose)
    return hit[1]


def song_facts(name: str, artist: str, fetch=get_json) -> dict | None:
    """The real song's length, cover and title in the store, by the artist asked for (never a cover's); None: unknown."""
    p = find_preview(name, artist, fetch)
    return {"seconds": p["duration_ms"] // 1000, "cover": p["cover"], "title": p["title"]} if p else None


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
        data = [t for t in data if _COPY.search(name) or not _COPY.search(
            f"{t.get('title', '')} {(t.get('album') or {}).get('title', '')}")]
        same = [t for t in data if want and by_artist((t.get("artist") or {}).get("name", ""), artist)]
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



def find_genre(name: str, artist: str, fetch=get_json) -> str:
    """The song's genre in iTunes ("Anime", "J-Pop", "Rock"…), "" when not found. Anime wins: the same song is there as
    J-Pop on one album and as Anime on another. Only title and artist are sent."""
    from ..matching.finder import title_similarity

    for q, art in _cover_queries(name, artist)[:3]:
        want = match_key(art)
        if not want:
            return ""
        try:
            doc = fetch(ITUNES + urllib.parse.quote(q), _limiter)
        except Exception:  # noqa: BLE001 - offline or busy: the chart goes without a genre
            return ""
        found = [str(t.get("primaryGenreName") or "") for t in (doc or {}).get("results") or [] if isinstance(t, dict)
                 and want in match_key(t.get("artistName", "")) and title_similarity([name], t.get("trackName", "")) >= 85]
        found = [g for g in found if g]
        if found:
            return "Anime" if "Anime" in found else found[0]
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
