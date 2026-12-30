"""Anime metadata sources (see SOURCES.md, read 2026-12-03).

AniList   POST https://graphql.anilist.co (no key): identifies the anime (romaji/english/native titles,
          synonyms, season, MAL id). It has no theme songs.
AnimeThemes  GET https://api.animethemes.moe/anime?q=…&include=animethemes.song.artists,
          animethemes.animethemeentries,resources (JSON:API, docs in github.com/AnimeThemes/
          animethemes-api-docs; 90 requests/min). The most complete OP/ED list. On 2026-12-03 it answered
          503 from this machine: we report "indisponível" and never try to get around it.
Jikan     GET https://api.jikan.moe/v4/anime/{mal_id}/themes (MyAnimeList data; route in jikan-rest
          routes/web.v4.php). Strings like '1: "Title (日本語)" by Artist (eps 1-25)'.
Wikidata  SPARQL https://query.wikidata.org/sparql, property P942 (theme music) on the item with
          P8729 (AniList ID) or P4086 (MyAnimeList ID). CC0, partial coverage (no OP/ED number).
Only the anime name / ids are sent, never the library.
"""

from __future__ import annotations

import re
import urllib.parse
from dataclasses import dataclass, field
from typing import Callable

from ..matching.identify import TrackQuery, _latin, parse_track
from ..matching.japanese import has_japanese
from ..matching.normalize import fold
from ..providers.cache import WebCache
from ..providers.http import HttpError, RateLimiter, get_json, post_json

ANILIST = "https://graphql.anilist.co"
ANIMETHEMES = "https://api.animethemes.moe/anime"
JIKAN = "https://api.jikan.moe/v4/anime/{}/themes"
WIKIDATA = "https://query.wikidata.org/sparql"
_SEASONS = {"WINTER": "inverno", "SPRING": "primavera", "SUMMER": "verão", "FALL": "outono"}
KINDS = {"OP": "Abertura", "ED": "Encerramento", "IN": "Insert song", "TEMA": "Tema"}


@dataclass
class Anime:
    id: int  # AniList id
    id_mal: int = 0
    romaji: str = ""
    english: str = ""
    native: str = ""
    synonyms: list[str] = field(default_factory=list)
    season: str = ""
    year: int = 0
    format: str = ""
    episodes: int = 0

    @property
    def title(self) -> str:
        return self.romaji or self.english or self.native

    @property
    def names(self) -> list[str]:
        out = []
        for n in [self.romaji, self.english, self.native, *self.synonyms]:
            if n and fold(n) not in {fold(x) for x in out}:
                out.append(n)
        return out

    @property
    def when(self) -> str:
        s = _SEASONS.get(self.season, "")
        return f"{s} {self.year}".strip() if self.year else s


@dataclass
class Theme:
    kind: str  # OP, ED, IN, TEMA
    sequence: int = 0
    title: str = ""  # Latin title when known
    title_native: str = ""
    artists: list[str] = field(default_factory=list)
    episodes: str = ""
    source: str = ""
    anime: str = ""

    @property
    def label(self) -> str:
        n = f" {self.sequence}" if self.sequence else ""
        return f"{self.kind}{n}" if self.kind != "TEMA" else "Tema"

    def key(self) -> str:
        base = re.sub(r"[\[(（【][^\])）】]*[\])）】]", " ", self.title or self.title_native)
        return " ".join(fold(base).split()) or fold(self.title or self.title_native)


def _split_native(title: str) -> tuple[str, str]:
    """'Latin Title (日本語)' -> ('Latin Title', '日本語'); a title only in Japanese goes to native."""
    title = title.strip()
    m = re.match(r"^(.*?)\s*[(（]([^()（）]+)[)）]\s*$", title)
    if m and has_japanese(m.group(2)) and not has_japanese(m.group(1)):
        return m.group(1).strip(), m.group(2).strip()
    if m and has_japanese(m.group(1)) and not has_japanese(m.group(2)):  # "一途 (Ichizu)"
        return m.group(2).strip(), m.group(1).strip()
    if has_japanese(title):
        return "", title
    return title, ""


class AniList:
    name = "AniList"
    QUERY = ("query($s:String){Page(perPage:15){media(search:$s,type:ANIME,sort:SEARCH_MATCH){"
             "id idMal title{romaji english native} synonyms season seasonYear format episodes}}}")

    def __init__(self, cache: WebCache | None = None):
        self.cache = cache or WebCache(None)
        self.limiter = RateLimiter(0.7)

    def search(self, text: str) -> list[Anime]:
        text = text.strip()
        if not text:
            return []
        key = "anilist:search:" + fold(text)
        doc = self.cache.get(key)
        if doc is None:
            doc = post_json(ANILIST, {"query": self.QUERY, "variables": {"s": text}}, self.limiter, timeout=8)
            self.cache.put(key, doc)
        media = (((doc or {}).get("data") or {}).get("Page") or {}).get("media") or []
        out = []
        for m in media:
            if not isinstance(m, dict) or not isinstance(m.get("id"), int):
                continue
            t = m.get("title") or {}
            out.append(Anime(m["id"], m.get("idMal") or 0, t.get("romaji") or "", t.get("english") or "",
                             t.get("native") or "", [s for s in m.get("synonyms") or [] if isinstance(s, str)][:8],
                             m.get("season") or "", m.get("seasonYear") or 0, m.get("format") or "",
                             m.get("episodes") or 0))
        return out

    POPULAR = ("query($p:Int){Page(page:$p,perPage:50){media(type:ANIME,sort:POPULARITY_DESC){"
               "title{romaji english} synonyms}}}")

    def popular_names(self, pages: int = 6) -> list[str]:
        """Names of the ~300 most popular anime, for "você quis dizer…?" when a typo finds nothing at all
        (AniList's search finds nothing for "blech"). The pages come in parallel and stay in the web cache."""
        from concurrent.futures import ThreadPoolExecutor

        def page(p):
            key = f"anilist:popular:{p}"
            doc = self.cache.get(key)
            if doc is None:
                try:
                    doc = post_json(ANILIST, {"query": self.POPULAR, "variables": {"p": p}}, timeout=8)
                except (HttpError, OSError):
                    return None
                self.cache.put(key, doc)
            return doc

        out = []
        with ThreadPoolExecutor(pages) as pool:  # 6 requests at once, far below AniList's 90 per minute
            docs = list(pool.map(page, range(1, pages + 1)))
        for doc in docs:
            for m in (((doc or {}).get("data") or {}).get("Page") or {}).get("media") or []:
                t = (m or {}).get("title") or {}
                out += [n for n in (t.get("romaji"), t.get("english"), *(m.get("synonyms") or [])[:3])
                        if isinstance(n, str) and n]
        return out


def _closeness(typed: str, name: str) -> float:
    """0-100. The start of a long name counts too: "kase no uta" is close to "Kaze no Utagoe Monogatari"."""
    from rapidfuzz import fuzz

    return max(fuzz.ratio(typed, name), 0.97 * fuzz.ratio(typed, name[:len(typed) + 1]))


def suggest_name(client, text: str, min_score: float = 80) -> str:
    """'Você quis dizer…?': first the most popular anime (one cached list, so it is quick), then each word of
    the name searched on its own (villand saga -> Vinland Saga). Returns "" when nothing is close enough."""
    from concurrent.futures import ThreadPoolExecutor

    target, best, score = fold(text), "", 0.0

    def consider(names):
        nonlocal best, score
        for n in names:
            r = _closeness(target, fold(n))
            if r > score:
                best, score = n, r

    if hasattr(client, "popular_names"):
        consider(client.popular_names())
    if score < min_score:
        words = sorted({w for w in target.split() if len(w) >= 3}, key=len, reverse=True)[:3]

        def look(w):
            try:
                return [n for a in client.search(w) for n in a.names]
            except (HttpError, OSError):
                return []

        with ThreadPoolExecutor(3) as pool:
            for names in pool.map(look, words):
                consider(names)
    return best if score >= min_score and fold(best) != target else ""


class Kitsu:
    """Plan B for finding the anime when AniList is down: GET https://kitsu.io/api/edge/anime?filter[text]=…
    (JSON:API, no key). Its "mappings" carry the AniList and MyAnimeList ids, so every song source still works."""
    name = "Kitsu"
    URL = "https://kitsu.io/api/edge/anime?"

    def __init__(self, cache: WebCache | None = None):
        self.cache = cache or WebCache(None)

    def search(self, text: str) -> list[Anime]:
        url = self.URL + urllib.parse.urlencode({"filter[text]": text.strip(), "page[limit]": 15,
                                                 "include": "mappings",
                                                 "fields[mappings]": "externalSite,externalId"})
        doc = self.cache.get(url)
        if doc is None:
            doc = get_json(url, timeout=8, headers={"Accept": "application/vnd.api+json"})
            self.cache.put(url, doc)
        ids = {m.get("id"): (m.get("attributes") or {}) for m in (doc or {}).get("included") or []
               if isinstance(m, dict)}
        out = []
        for a in (doc or {}).get("data") or []:
            at = (a or {}).get("attributes") or {}
            got = {"anilist/anime": 0, "myanimelist/anime": 0}
            for ref in (((a.get("relationships") or {}).get("mappings") or {}).get("data") or []):
                m = ids.get((ref or {}).get("id")) or {}
                if m.get("externalSite") in got and str(m.get("externalId", "")).isdigit():
                    got[m["externalSite"]] = int(m["externalId"])
            t = at.get("titles") or {}
            start = str(at.get("startDate") or "")
            month = int(start[5:7]) if start[5:7].isdigit() else 0
            season = ("WINTER", "WINTER", "SPRING", "SPRING", "SPRING", "SUMMER", "SUMMER", "SUMMER", "FALL",
                      "FALL", "FALL", "WINTER")[month - 1] if month else ""
            out.append(Anime(got["anilist/anime"], got["myanimelist/anime"], t.get("en_jp") or at.get("canonicalTitle") or "",
                             t.get("en") or t.get("en_us") or "", t.get("ja_jp") or "",
                             [x for x in at.get("abbreviatedTitles") or [] if isinstance(x, str)][:8], season,
                             int(start[:4]) if start[:4].isdigit() else 0, str(at.get("subtype") or "").upper(),
                             at.get("episodeCount") or 0))
        return out


class AnimeThemes:
    name = "AnimeThemes"

    def __init__(self, cache: WebCache | None = None):
        self.cache = cache or WebCache(None)
        self.limiter = RateLimiter(0.8)  # far below the documented 90 requests/min

    def themes(self, anime: Anime) -> list[Theme]:
        params = {"q": anime.romaji or anime.title, "page[size]": "10",
                  "include": "animethemes.song.artists,animethemes.animethemeentries,resources"}
        url = ANIMETHEMES + "?" + urllib.parse.urlencode(params)
        doc = self.cache.get(url)
        if doc is None:
            doc = get_json(url, self.limiter, timeout=8)
            self.cache.put(url, doc)
        items = [a for a in (doc or {}).get("anime") or [] if isinstance(a, dict)]
        pick = None
        for a in items:  # the entry linked to the same AniList id wins
            for r in a.get("resources") or []:
                if (str(r.get("site", "")).lower() == "anilist" and str(r.get("external_id")) == str(anime.id)):
                    pick = a
        if pick is None:
            names = {fold(n) for n in anime.names}
            pick = next((a for a in items if fold(a.get("name", "")) in names), None)
        if pick is None:
            return []
        out = []
        for t in pick.get("animethemes") or []:
            song = t.get("song") or {}
            title, native = _split_native(song.get("title") or "")
            entries = t.get("animethemeentries") or []
            eps = next((e.get("episodes") for e in entries if e.get("episodes")), "") or ""
            kind = t.get("type") if t.get("type") in ("OP", "ED") else "IN"
            out.append(Theme(kind, int(t.get("sequence") or 0), title, native,
                             [x.get("name") for x in song.get("artists") or [] if x.get("name")],
                             str(eps), self.name, anime.title))
        return out


_JIKAN_LINE = re.compile(r'^\s*(?:#?(\d+)\s*:\s*)?["“](.+?)["”]\s*(?:by\s+(.+?))?\s*'
                         r'(?:\((?:eps?|episodes?)\s*([^)]*)\))?\s*$', re.IGNORECASE)


def parse_jikan_theme(text: str, kind: str, index: int) -> Theme | None:
    m = _JIKAN_LINE.match(text or "")
    if not m:
        return None
    title, native = _split_native(m.group(2))
    artists = []
    if m.group(3):
        artist = re.sub(r"\s*\([^)]*\)\s*$", "", m.group(3)).strip()  # "Singer (本名)" -> "Singer"
        artists = [a.strip() for a in re.split(r"\s*(?:,|&| and | feat\.? )\s*", artist) if a.strip()]
    return Theme(kind, int(m.group(1) or index), title, native, artists, (m.group(4) or "").strip(), "Jikan")


_SONG_TYPE = re.compile(r"^(Opening|Ending)\s*(\d+)?", re.I)


def parse_anisong(row: dict, anime_title: str = "") -> Theme | None:
    """One AnisongDB row -> Theme. Dubs and rebroadcasts are skipped. songLength is the TV cut, so it is
    never used as the song's duration."""
    if not isinstance(row, dict) or row.get("isDub") or row.get("isRebroadcast") or not row.get("songName"):
        return None
    m = _SONG_TYPE.match(row.get("songType") or "")
    kind, seq = (("OP" if m.group(1).lower() == "opening" else "ED"), int(m.group(2) or 0)) if m else ("IN", 0)
    title, native = _split_native(row["songName"])
    artist = (row.get("songArtist") or "").strip()
    return Theme(kind, seq, title, native, [artist] if artist else [], "", "AnisongDB", anime_title)


class AnisongDB:
    """anisongdb.com: OP/ED/insert songs of every season with the AniList id of each (fast, no key).
    One search per typed name serves every season in the list."""
    name = "AnisongDB"
    URL = "https://anisongdb.com/api/search_request"

    def __init__(self, cache: WebCache | None = None, timeout: float = 10):
        self.cache = cache or WebCache(None)
        self.limiter = RateLimiter(0.5)
        self.timeout = timeout
        self.recent: list[list[dict]] = []  # answers of the last searches (the typed name covers every season)

    def rows(self, text: str) -> list[dict]:
        text = text.strip()
        if not text:
            return []
        key = "anisongdb:" + fold(text)
        doc = self.cache.get(key)
        if doc is None:
            doc = post_json(self.URL, {"anime_search_filter": {"search": text, "partial_match": True},
                                       "and_logic": False, "ignore_duplicate": False, "opening_filter": True,
                                       "ending_filter": True, "insert_filter": True}, self.limiter, self.timeout)
            self.cache.put(key, doc)
        rows = [r for r in doc if isinstance(r, dict)] if isinstance(doc, list) else []
        self.recent = [rows, *self.recent[:4]]
        return rows

    @staticmethod
    def of(rows: list[dict], anime: Anime) -> list[dict]:
        return [r for r in rows if str((r.get("linked_ids") or {}).get("anilist")) == str(anime.id)]

    def themes(self, anime: Anime) -> list[Theme]:
        out, seen = [], set()
        known = next((self.of(rows, anime) for rows in self.recent if self.of(rows, anime)), None)
        answers = [known] if known else (self.of(self.rows(q), anime)
                                         for q in dict.fromkeys(x for x in (anime.romaji, anime.english) if x))
        for got in answers:
            for r in got:
                t = parse_anisong(r, anime.title)
                if t and (t.kind, t.sequence, t.key()) not in seen:
                    seen.add((t.kind, t.sequence, t.key()))
                    out.append(t)
            if out:
                break
        return out


class Jikan:
    name = "Jikan (MyAnimeList)"

    def __init__(self, cache: WebCache | None = None, timeout: float = 7):
        self.cache = cache or WebCache(None)
        self.limiter = RateLimiter(1.0)
        self.timeout = timeout

    def search(self, text: str) -> list[Anime]:
        """Plan B when AniList is down: MyAnimeList's own search (GET /v4/anime?q=…). Its ids are MAL ids;
        the AniList id stays 0, so the sources that need it (AnisongDB) are simply skipped."""
        url = "https://api.jikan.moe/v4/anime?" + urllib.parse.urlencode({"q": text.strip(), "limit": 15, "sfw": "true"})
        doc = self.cache.get(url)
        if doc is None:
            doc = get_json(url, self.limiter, timeout=self.timeout)
            self.cache.put(url, doc)
        out = []
        for m in (doc or {}).get("data") or []:
            if not isinstance(m, dict) or not isinstance(m.get("mal_id"), int):
                continue
            out.append(Anime(0, m["mal_id"], m.get("title") or "", m.get("title_english") or "",
                             m.get("title_japanese") or "",
                             [x for x in m.get("title_synonyms") or [] if isinstance(x, str)][:8],
                             str(m.get("season") or "").upper(), m.get("year") or 0,
                             str(m.get("type") or "").upper(), m.get("episodes") or 0))
        return out

    def themes(self, anime: Anime) -> list[Theme]:
        if not anime.id_mal:
            return []
        url = JIKAN.format(anime.id_mal)
        doc = self.cache.get(url)
        if doc is None:
            doc = get_json(url, self.limiter, timeout=self.timeout)
            self.cache.put(url, doc)
        data = (doc or {}).get("data") or {}
        out = []
        for kind, key in (("OP", "openings"), ("ED", "endings")):
            for i, s in enumerate(data.get(key) or [], 1):
                t = parse_jikan_theme(s, kind, i)
                if t:
                    t.anime = anime.title
                    out.append(t)
        return out


class Wikidata:
    name = "Wikidata"

    def __init__(self, cache: WebCache | None = None):
        self.cache = cache or WebCache(None)
        self.limiter = RateLimiter(1.0)

    def themes(self, anime: Anime) -> list[Theme]:
        ids = f'?a wdt:P8729 "{int(anime.id)}"'
        if anime.id_mal:
            ids = f'{{ {ids} }} UNION {{ ?a wdt:P4086 "{int(anime.id_mal)}" }}'
        q = (f'SELECT DISTINCT ?s ?en ?ja ?perf WHERE {{ {ids} . ?a wdt:P942 ?s . '
             '?s rdfs:label ?en . FILTER(lang(?en)="en") '
             'OPTIONAL { ?s rdfs:label ?ja . FILTER(lang(?ja)="ja") } '
             'OPTIONAL { ?s wdt:P175 ?p . ?p rdfs:label ?perf . FILTER(lang(?perf)="en") } } LIMIT 200')
        url = WIKIDATA + "?" + urllib.parse.urlencode({"query": q, "format": "json"})
        doc = self.cache.get(url)
        if doc is None:
            doc = get_json(url, self.limiter, headers={"Accept": "application/sparql-results+json"}, retries=1)
            self.cache.put(url, doc)
        songs: dict[str, Theme] = {}
        for b in ((doc or {}).get("results") or {}).get("bindings") or []:
            sid = (b.get("s") or {}).get("value", "")
            en = (b.get("en") or {}).get("value", "")
            if not sid or not en:
                continue
            t = songs.setdefault(sid, Theme("TEMA", 0, en, (b.get("ja") or {}).get("value", ""), [], "", self.name,
                                            anime.title))
            perf = (b.get("perf") or {}).get("value", "")
            if perf and perf not in t.artists:
                t.artists.append(perf)
        return list(songs.values())


_MARKER = re.compile(r"\b(op|ed|opening|ending|ost|soundtrack|theme|tv ?size|anime|insert|from)\b", re.I)
_SEQ = re.compile(r"\b(OP|ED)\s*\(?\s*(?:OP|ED)?\s*(\d{1,2})\b|\b(Opening|Ending)\s*(\d{1,2})\b", re.I)


def chart_theme(name: str, album: str, artist: str, anime_names: list[str]) -> tuple[str, int] | None:
    """Does a chart say it belongs to this anime? Returns (kind, sequence) or None.
    The anime name must appear in the title/album next to an anime marker or inside brackets, so the
    band's album that shares the anime's name is not taken for the anime."""
    text = f"{name} {album}"
    low = fold(text)
    hit = None
    for n in anime_names:
        f = fold(n)
        if len(f) >= 3 and re.search(r"(?<![a-z0-9])" + re.escape(f) + r"(?![a-z0-9])", low):
            hit = n
            break
    if not hit:
        return None
    bracketed = re.search(r"[\[(][^\])]*" + re.escape(hit), text, re.I)
    if not bracketed and not _MARKER.search(text):
        return None
    m = _SEQ.search(text)
    if m:
        kind = (m.group(1) or m.group(3) or "")[:2].upper()
        kind = "OP" if kind == "OP" else "ED"
        return kind, int(m.group(2) or m.group(4))
    return "TEMA", 0


class ChorusCharts:
    """Charts in Chorus Encore whose title or album names the anime (charters often write
    'Jujutsu Kaisen [OP 4]'). Gives the songs that already have a chart."""
    name = "Charts no Chorus"

    def __init__(self, provider):
        self.provider = provider

    def themes(self, anime: Anime) -> list[Theme]:
        names = [n for n in anime.names if n]
        queries = [n for n in dict.fromkeys([anime.romaji, anime.english]) if n and _latin(n)][:2]
        out: dict[str, Theme] = {}
        for qtext in queries:
            results, _total = self.provider.search(qtext)
            for r in results:
                got = chart_theme(r.name, r.album, r.artist, names)
                if not got:
                    continue
                plain = re.sub(r"\s*[\[(](?:tv ?size|full(?: version| size)?)[\])]", "", r.name, flags=re.I)
                for n in names:  # "Song Title (Anime Op 2)" -> "Song Title"
                    plain = re.sub(r"\s*[\[(][^\])]*" + re.escape(n) + r"[^\])]*[\])]", "", plain, flags=re.I)
                plain = plain.strip() or r.name
                title, native = _split_native(plain)  # the version is the user's choice, not the chart's
                t = Theme(got[0], got[1], title, native, [r.artist] if r.artist else [], "", self.name, anime.title)
                out.setdefault(t.key() + "|" + fold(r.artist), t)
        return list(out.values())


@dataclass
class ThemeList:
    anime: Anime
    themes: list[Theme] = field(default_factory=list)
    status: dict[str, str] = field(default_factory=dict)  # source name -> what happened (pt-BR)


DOWN_FOR = 10 * 60  # a source that failed is skipped for a while, so the next season does not wait again
MAX_WAIT, EXTRA_WAIT = 20.0, 3.0  # seconds
_down: dict[str, float] = {}


def find_themes(anime: Anime, sources: list, cancel: Callable[[], bool] | None = None) -> ThemeList:
    """Ask every source at the same time; songs are merged in source order (best first), the first one
    that lists a song keeps it."""
    import time
    from concurrent.futures import ThreadPoolExecutor

    out = ThemeList(anime)

    def ask(src):
        if time.time() - _down.get(src.name, 0) < DOWN_FOR:
            return None, "indisponível há pouco (tentando de novo em alguns minutos)"
        try:
            return src.themes(anime), ""
        except HttpError as e:
            _down[src.name] = time.time()
            return None, ("indisponível agora (o servidor recusou: erro %s)" % e.code if e.code
                          else f"indisponível agora ({e})")
        except OSError as e:  # timeouts, no connection
            _down[src.name] = time.time()
            return None, f"indisponível agora ({e.__class__.__name__})"

    from concurrent.futures import FIRST_COMPLETED, wait

    pool = ThreadPoolExecutor(max(1, len(sources)))
    futs = [pool.submit(ask, s) for s in sources]
    start, grace = time.monotonic(), None
    pending = set(futs)
    while pending and time.monotonic() - start < MAX_WAIT:
        if cancel and cancel():
            break
        if grace is None and any(f.done() and f.result()[0] for f in futs):
            grace = time.monotonic() + EXTRA_WAIT  # songs arrived: slow sources get a few seconds more
        if grace is not None and time.monotonic() >= grace:
            break
        _done, pending = wait(pending, timeout=0.2, return_when=FIRST_COMPLETED)
    pool.shutdown(wait=False)
    answers = []
    for s, f in zip(sources, futs):
        if f.done():
            answers.append(f.result())
        else:  # only slow: asked again next time (errors above are what mark a source as down)
            answers.append((None, "demorou demais; ignorada nesta busca"))
    seen: dict[str, Theme] = {}
    for src, (got, err) in zip(sources, answers):
        if cancel and cancel():
            break
        if got is None:
            out.status[src.name] = err
            continue
        new = 0
        for t in got:
            k = t.key()
            if not k:
                continue
            old = seen.get(k)
            if old is None:
                seen[k] = t
                out.themes.append(t)
                new += 1
            else:  # complete what the better source lacked
                old.title = old.title or t.title
                old.title_native = old.title_native or t.title_native
                old.artists = old.artists or t.artists
                if old.kind == "TEMA" and t.kind != "TEMA":
                    old.kind, old.sequence = t.kind, t.sequence
        out.status[src.name] = (f"{len(got)} música(s), {new} nova(s)" if got else "nada cadastrado")
    order = {"OP": 0, "ED": 1, "IN": 2, "TEMA": 3}
    out.themes.sort(key=lambda t: (order.get(t.kind, 9), t.sequence or 999))
    return out


def theme_query(t: Theme, anime: Anime, tv_size: bool = False, any_version: bool = False) -> TrackQuery:
    """A chart search for one theme: the Latin title first, the Japanese one as a variant, the anime
    name as album. tv_size asks for the short broadcast cut (charts are usually the full song)."""
    q = parse_track(t.title or t.title_native, t.artists, anime.title)
    if t.title and t.title_native:
        q.add_title(t.title_native)
    if t.title and _latin(t.title) and has_japanese(t.title_native):
        q.official.setdefault("title", t.title)
        q.official.setdefault("source", t.source)
    if tv_size and "TV Size" not in q.versions:
        q.versions.append("TV Size")
    q.any_version = any_version and not tv_size
    q.only = "tv" if tv_size else "" if any_version else "full"
    q.official["anime"] = f"{anime.title} {t.label}".strip()
    q.official["anime_name"] = anime.english or anime.title  # as the other charts get it (naming.py)
    q.notes.append(f"{anime.title} — {KINDS.get(t.kind, t.kind)}{' ' + str(t.sequence) if t.sequence else ''}")
    return q
