"""Find the best chart for one song (from a playlist, a list or a search).

1. Names: the title is cleaned into variants (identify.py); for Japanese/Chinese titles and
   artists the official Latin names come from MusicBrainz, automatic romaji only as a fallback.
2. Searches: a few queries per source (title + artist, other names, artist alone), cached.
3. Score: title and artist similarity, version (TV Size/Full…) and duration agreement.
4. Pick: among near-certain matches, prefer lead guitar in all four difficulties, then lyrics.
"""

from __future__ import annotations

from ..i18n import Shown

import re
from functools import lru_cache
from dataclasses import dataclass, field
from typing import Callable

from rapidfuzz import fuzz

from ..providers.base import ChartResult, Provider
from ..providers.cache import WebCache
from .identify import TrackQuery, _latin, add_romaji
from .japanese import has_japanese
from .normalize import fold, has_native, match_key, same_words, sound_key, title_key
from .rank import detect_versions, preference, is_tv_size

FOUND, REVIEW, MISSING, ERROR_ST = "encontrado", "revisar", "nao_encontrado", "erro"
STATUS_PT = Shown({FOUND: "Chart encontrado", REVIEW: "Conferir", MISSING: "Chart não encontrada", ERROR_ST: "Erro na busca"})

_PAREN = re.compile(r"\s*[\(\[][^\)\]]*[\)\]]")
_DASH_TAIL = re.compile(r"\s+[-–~]\s+.*$")


@lru_cache(maxsize=65536)
def _title_forms(name: str) -> tuple[str, ...]:
    forms = [name, _PAREN.sub(" ", name), _DASH_TAIL.sub("", _PAREN.sub(" ", name))]
    return tuple(dict.fromkeys(title_key(f) for f in forms if title_key(f)))


def title_similarity(variants: list[str], name: str) -> int:
    best = 0
    for v in variants:
        kv = title_key(v)
        if not kv:  # a name of symbols only ("$$$"): those very symbols
            if fold(v).strip() and fold(v).replace(" ", "") == fold(_PAREN.sub(" ", name)).replace(" ", ""):
                best = 100
            continue
        for f in _title_forms(name):
            s = fuzz.ratio(kv, f)
            if kv == f:
                s = 100
            else:
                short, long_ = sorted((kv, f), key=len)
                if len(short) >= 4 and long_.startswith(short + " ") and \
                        long_[len(short) + 1:].split()[0] in _SOURCE_WORDS:
                    s = max(s, 88)  # "title" vs "title from show no 8"; never "title" vs "title says"
                elif re.findall(r"\d+", kv) != re.findall(r"\d+", f):
                    s = min(s, 60)  # "2 Minutes to Midnight" is not "Minutes to Midnight"; "22" is not "2"
                elif not same_words(kv, f):
                    s = min(s, 70)  # a word more or less is another song: "love" / "love game"
            best = max(best, int(s))
        if has_native(v) != has_native(name):  # one in Japanese/Chinese, the other in Latin letters
            sv, sn = sound_key(v).replace(" ", ""), sound_key(_PAREN.sub(" ", name)).replace(" ", "")
            if len(sv) >= 3 and len(sn) >= 3:
                best = max(best, int(fuzz.ratio(sv, sn)) - 5)  # a little below a written match
    return best


# words that start only a note about the same song ("from ...", "feat. ...", "tv size"), never another title
_SOURCE_WORDS = {"from", "feat", "ft", "featuring", "with", "op", "ed", "opening", "ending", "tv", "version", "ver",
                 "remaster", "remastered", "remasterizada", "edit", "radio", "full", "size", "tema", "abertura",
                 "encerramento", "ost", "soundtrack"}


def artist_similarity(variants: list[str], artist: str) -> int:
    if not variants:
        return 75  # unknown artist: neutral
    ra = fold(artist)
    best = 0
    for v in variants:
        fv = fold(v)
        if not fv:
            continue
        s = max(fuzz.token_sort_ratio(fv, ra), fuzz.ratio(fv.replace(" ", ""), ra.replace(" ", "")))
        if len(fv) >= 3 and re.search(r"(^|[\s,&/])" + re.escape(fv) + r"($|[\s,&/])", ra):
            s = max(s, 95)  # one of several credited artists
        if has_native(v) != has_native(artist):  # 大原ゆい子 vs Yuiko Ohara (any word order)
            from itertools import permutations

            native, latin = (v, artist) if has_native(v) else (artist, v)
            n = sound_key(native).replace(" ", "")
            words = sound_key(latin).split()[:4]
            s = max(s, max(fuzz.ratio(n, "".join(p)) for p in permutations(words)) - 5)
        best = max(best, int(s))
    return best


def match_score(q: TrackQuery, r: ChartResult) -> tuple[int, list[str]]:
    t = title_similarity(q.titles, r.name)
    a = artist_similarity(q.artist_names, r.artist)
    s = 0.6 * t + 0.4 * a
    cap = 100
    if t < 80:
        cap = t  # a different title ("Titles" for "Title") is never found, however right the artist
    reasons = []
    reasons.append("título confere" if t >= 95 else "título parecido" if t >= 80 else "título diferente")
    if q.artist_names:
        reasons.append("artista confere" if a >= 90 else "artista parecido" if a >= 75 else "artista diferente")
        if a < 60:
            cap = min(cap, 55)  # another artist: never "found" by itself (found starts at 60); still an option
    rv = set(r.versions or detect_versions(r.name, r.album, r.description))
    qv = set(q.versions)
    if "TV Size" in qv:
        if "TV Size" in rv:
            s += 5
            reasons.append("também é TV Size")
        elif r.length_ms and r.length_ms > 150000:
            s -= 8
            reasons.append("versão completa (a pedida é TV Size)")
    elif "TV Size" in rv and not q.any_version:
        s -= 10
        reasons.append("é TV Size (a pedida é completa)")
    for tag in ("Cover", "Ao vivo", "Remix", "Acelerada", "Instrumental"):
        if tag in rv and tag not in qv:
            s -= 15 if tag in ("Ao vivo", "Cover") else 6  # a live or cover chart is a last choice
            reasons.append(f"versão {tag}")
    if q.duration_ms and r.length_ms:
        diff = abs(r.length_ms - q.duration_ms) / q.duration_ms
        if diff <= 0.06:
            s += 3
            reasons.append("duração confere")
        elif diff > 0.25:
            s -= 12
            reasons.append(f"duração diferente ({r.length_ms // 60000}:{r.length_ms // 1000 % 60:02d})")
    return max(0, min(cap, 100, int(round(s)))), reasons


def fits(q: TrackQuery, r: ChartResult) -> bool:
    """Is it the version asked for? ("Só TV Size", "Só Full" in Modo Anime)"""
    return not q.only or (q.only == "tv") == is_tv_size(r.name, r.album, r.description, r.length_ms)


def order_key(r: ChartResult):
    # The whole song before its TV cut (who asks for the cut gives it more confidence, or accepts nothing else).
    # Near-certain matches are treated as equal so the better chart wins (EMHX guitar, lyrics).
    return (-(min(r.confidence, 92) // 4), is_tv_size(r.name, r.album, r.description, r.length_ms), -preference(r), -r.confidence)


@dataclass
class FindResult:
    query: TrackQuery
    status: str = MISSING
    candidates: list[ChartResult] = field(default_factory=list)
    searches: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    other_version: bool = False  # found, but only in the version that was not asked for (TrackQuery.only)

    @property
    def best(self) -> ChartResult | None:
        return self.candidates[0] if self.candidates else None


def enrich(q: TrackQuery, mb, log: Callable[[str], None] | None = None) -> None:
    """Official Latin names first (MusicBrainz), automatic romaji after."""
    if mb is not None:
        try:
            if q.needs_romaji() or any(has_japanese(t) for t in q.titles[:1]):
                latin_artist = next((a for a in q.artist_names if _latin(a)), q.artist)
                for alias in mb.title_aliases(q.titles[0], latin_artist):
                    q.add_title(alias)
                    q.official.setdefault("title", alias)
            # one name in our letters is enough to search with (the others are mostly the writers, seconds each)
            known = any(_latin(a) for a in q.artist_names)
            for a in list(q.artist_names):
                if not known and not _latin(a):
                    for alias in mb.artist_aliases(a):
                        q.add_artist(alias)
                        q.official.setdefault("artist", alias)
        except Exception as e:  # noqa: BLE001 - names are a bonus; the search goes on
            if log:
                log(f"MusicBrainz indisponível: {e}")
    add_romaji(q)


def plan_queries(q: TrackQuery) -> list[str]:
    if not q.titles and q.title:  # a query made by hand (not through parse_track)
        q.add_title(q.title)
    latin_titles = [t for t in q.titles if _latin(t)]
    artist = next((a for a in q.artist_names if _latin(a)), "")
    out = []
    if q.only == "tv" and latin_titles:
        out.append(f"{latin_titles[0]} tv size")
    for t in latin_titles[:3]:
        out.append(f"{t} {artist}".strip())
    if q.titles and (not latin_titles or has_japanese(q.titles[0])):
        out.append(f"{q.titles[0]} {q.artist}".strip())  # some charts keep the kanji
    if latin_titles and (q.official.get("anime") or any(ord(c) > 127 for c in artist)) and len(latin_titles[0]) >= 4:
        out.append(latin_titles[0])  # the title alone: the site does not match "a" with "ô", and an anime's song
        # is often credited in another way (a foreign band, the singer, the character); match_score still checks who
    if artist:
        out.append(artist)  # every chart of the artist, matched by title locally
    # with the accents it came with: the site finds a name with accents by its accents, never without them
    return list({fold(x): " ".join(x.casefold().split()) for x in reversed(out) if x.strip()}.values())[::-1]


class ChartFinder:
    def __init__(self, providers: list[Provider], mb=None, cache: WebCache | None = None):
        self.providers = providers
        self.mb = mb
        self.cache = cache or WebCache(None, ttl_days=1)
        self.anime = None  # (TrackQuery) → bool: adds the names an anime song has in the anime base (AnimeNamer.names_for)
        self.anime_here = lambda: False  # are those names kept on this PC (no question to a site)?
        self.shelf = None  # charts kept on this PC (providers.shelf.AnimeShelf), asked before any site

    def _search(self, p: Provider, text: str) -> list[ChartResult]:
        key = f"search:{p.id}:{text}"
        hit = self.cache.get(key)
        if hit is not None:
            return [ChartResult(**{k: v for k, v in d.items() if k in ChartResult.__dataclass_fields__})
                    for d in hit]
        results, _ = p.search(text)
        self.cache.put(key, [r.__dict__ | {"confidence": 0, "reasons": [], "versions": []} for r in results])
        return results

    def quick(self, q: TrackQuery, cancel: Callable[[], bool] | None = None) -> FindResult | None:
        """One question to each source, the most likely one: the answer when it is certain, else None (find() then
        looks everywhere; what was asked here is not asked again)."""
        if self.anime and self.anime_here() and not q.official.get("anime"):
            self.anime(q)
        short = lambda r: not q.only and "TV Size" not in q.versions and is_tv_size(  # noqa: E731
            r.best.name, r.best.album, r.best.description, r.best.length_ms)  # the whole one may be under another name
        near = self._near(q)
        if near is not None and not short(near):
            return near
        if has_japanese((q.titles or [q.title])[0]):
            return None  # its Latin name is needed first
        res = self._find(q, cancel, quick=True)
        return res if res.status == FOUND and res.best.confidence >= 90 and not short(res) else None

    def _near(self, q: TrackQuery) -> FindResult | None:
        """The song among the charts kept on this PC, when it is certain."""
        if self.shelf is None:
            return None
        add_romaji(q)
        cands = self.shelf.search(q.titles)
        for r in cands:
            self._judge(q, r)
        cands = sorted((r for r in cands if r.confidence >= 90 and r.guitar and fits(q, r)), key=order_key)[:15]
        return FindResult(q, FOUND, cands) if cands else None

    @staticmethod
    def _judge(q: TrackQuery, r: ChartResult) -> None:
        r.versions = detect_versions(r.name, r.album, r.description)
        r.confidence, r.reasons = match_score(q, r)
        r.reasons.append("guitarra nas 4 dificuldades" if r.guitar == "EMHX" else
                         f"guitarra só em {r.guitar}" if r.guitar else "sem guitarra principal")

    def find(self, q: TrackQuery, cancel: Callable[[], bool] | None = None) -> FindResult:
        """The quick ways first: the names it came with (Japanese read by the program itself); then, as an anime's song,
        the names Modo Anime would use; the official names of MusicBrainz, seconds each, only when those fail."""
        res = self._near(q) or self._find(q, cancel, names=False)
        stop = lambda: res.status == ERROR_ST or bool(cancel and cancel())  # noqa: E731
        if res.status == FOUND and res.best.confidence >= 75 or stop():
            return res
        if self.anime and not q.official.get("anime") and self.anime(q):
            res = self._better(res, self._near(q) or self._find(q, cancel, names=False))
            if res.status == FOUND or stop():
                return res
        if self.mb is not None and (any(has_japanese(t) for t in q.titles[:1])
                                    or not any(_latin(a) for a in q.artists)):
            res = self._better(res, self._find(q, cancel))
        return res

    @staticmethod
    def _better(a: FindResult, b: FindResult) -> FindResult:
        if b.status == FOUND and (a.status != FOUND or b.best.confidence > a.best.confidence):
            return b
        b.other_version = b.other_version or a.other_version
        return b if a.status != FOUND and b.candidates else a

    def _find(self, q: TrackQuery, cancel: Callable[[], bool] | None = None, quick: bool = False,
              names: bool = True) -> FindResult:
        res = FindResult(q)
        enrich(q, self.mb if names and not quick else None, res.errors.append)
        seen: dict[tuple[str, str], ChartResult] = {}
        queries = plan_queries(q)[:1 if quick else None]
        failures = 0

        def ask(p):  # one source's searches, in order (each source is another site: they are asked together)
            out, sure = [], False
            for i, text in enumerate(queries):
                if cancel and cancel():
                    break
                if i == len(queries) - 1 and len(queries) > 1 and sure:
                    break  # already sure; skip the broad artist-only search
                try:
                    found = self._search(p, text)
                except Exception as e:  # noqa: BLE001 - reported per song
                    out.append((text, None, e))
                    continue
                sure = sure or any(match_score(q, r)[0] >= 92 for r in found)
                out.append((text, found, None))
            return out

        from concurrent.futures import ThreadPoolExecutor

        with ThreadPoolExecutor(max(1, len(self.providers))) as pool:
            answers = list(pool.map(ask, self.providers))  # (in the sources' order: the same result every time)
        if cancel and cancel():
            return res
        for p, asked in zip(self.providers, answers):
            for text, found, err in asked:
                res.searches.append(f"{p.name}: {text}")
                if err is not None:
                    failures += 1
                    res.errors.append(f"{p.name}: {err}")
                    continue
                for r in found:
                    if (r.provider, r.id) in seen:
                        continue
                    self._judge(q, r)
                    seen[(r.provider, r.id)] = r
        cands = [r for r in seen.values() if r.confidence >= 50 and fits(q, r)]
        res.other_version = any(r.confidence >= 60 and r.guitar and not fits(q, r) for r in seen.values())
        res.candidates = sorted(cands, key=order_key)[:15]
        # the game plays the guitar part: a chart with only drums (or vocals…) is no chart for it. The first one
        # WITH guitar comes first; none with guitar: "chart não encontrada" (the AI can make one), never "encontrada"
        playable = [c for c in res.candidates if c.guitar and c.confidence >= 60]
        if playable and playable[0] is not res.candidates[0]:
            res.candidates.remove(playable[0])
            res.candidates.insert(0, playable[0])
        best = res.best
        if failures and failures == len(res.searches):
            res.status = ERROR_ST
        elif best and best.guitar and best.confidence >= 60:
            # a clear answer, never a "Conferir" left hanging: from 60% it is the song (the reasons say if it is
            # another version, e.g. TV Size); below, "chart não encontrada" (candidates stay to pick by hand)
            res.status = FOUND
        else:
            res.status = MISSING
        return res


_LIB_INDEX: dict = {"key": None}


def _bare(name: str) -> str:
    """A library title without the AI generator's mark ("Live to Tell [chartgen]" is "Live to Tell")."""
    return re.sub(r"\s*\[chartgen\]\s*$|\s+ia chartgen(?: \(\d+\))?\s*$", "", name or "", flags=re.I).strip()


def _library_index(songs: list[dict]) -> dict:
    """Every title form of the library, built once per library list (not once per compared song)."""
    key = (id(songs), len(songs), songs[0].get("folder") if songs else "", songs[-1].get("folder") if songs else "")
    if _LIB_INDEX["key"] != key:
        rows = []
        for i, s in enumerate(songs):
            for name in {_bare(s.get("original_name") or s["name"]), _bare(s["name"])}:
                if name:
                    rows += [(f, i) for f in _title_forms(name)]
        _LIB_INDEX.update(key=key, rows=rows, forms=[f for f, _ in rows])
    return _LIB_INDEX


def library_match(q: TrackQuery, songs: list[dict]) -> dict | None:
    """The song already in the library that is this track, if any (original or romaji names)."""
    from rapidfuzz import process

    idx = _library_index(songs)
    near: set[int] = set()  # songs whose title can reach 70 (the others can never score the 85 needed)
    for v in q.titles:
        kv = match_key(v)
        if not kv:
            continue
        for _f, _s, j in process.extract(kv, idx["forms"], scorer=fuzz.ratio, score_cutoff=70, limit=None):
            near.add(idx["rows"][j][1])
        if len(kv) >= 4:
            near.update(i for f, i in idx["rows"] if f.startswith(kv + " ") or kv.startswith(f + " "))
    best, best_s = None, 0
    for s in (songs[i] for i in sorted(near)):
        for name, artist in ((_bare(s.get("original_name") or s["name"]), s.get("original_artist") or s["artist"]),
                             (_bare(s["name"]), s["artist"])):
            if not name or title_similarity(q.titles, name) < 70:
                continue  # title under 70: match_score is capped at it, below the 85 needed (same answer, fast)
            r = ChartResult("local", s["folder"], name, artist, length_ms=s.get("length_ms") or 0)
            sc, _ = match_score(q, r)
            if sc > best_s:
                best, best_s = s, sc
    return best if best_s >= 85 else None
