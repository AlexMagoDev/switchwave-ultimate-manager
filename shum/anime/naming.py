"""From which anime is this song? Asked to AnisongDB by the song's title. An answer counts with the same title and:
the same artist, or the anime's name in the chart's album, or no other anime with a song of that (long enough) title.
When that fails, the ways charts differ from it: the single's name (album), another romanisation or a translated title
(the artist's other songs), an album that is the anime's soundtrack, the Japanese store's album names.
The name goes after the chart's title ("Song (Anime)") for the person playing; the program keeps
reading the real title (formats.songini.without_anime)."""

from __future__ import annotations

import re
import time
from os.path import commonprefix

from ..matching.identify import split_artists
from ..matching.japanese import auto_romaji, has_japanese
from ..matching.normalize import fold, match_key
from ..providers.cache import WebCache
from ..providers.http import HttpError, RateLimiter, post_json
from .sources import AnisongDB, parse_anisong

_KINDS = {"OP": 0, "ED": 1, "IN": 2}
_SEASONS = {"winter": 0, "spring": 1, "summer": 2, "fall": 3}


_THEME_ONLY = re.compile(r"\b(opening|ending|op|ed)(\s+(theme|song))?(\s*\d+)?\s*$", re.I)


def _bare(title: str) -> str:
    """Without "(TV Size)", "[…]", "feat. …"."""
    t = re.sub(r"\s*[\(\[][^\)\]]*[\)\]]", "", title or "")
    t = re.sub(r"\s+(feat\.?|ft\.?)\s.*$", "", t, flags=re.I)
    return re.sub(r"\s*-?\s*tv[ -]?(size|edit|version|ver\.?)\s*$", "", t, flags=re.I).strip() or (title or "").strip()


def _first(artist: str) -> str:
    """The main artist of "A feat. B, C"."""
    name = re.split(r"\s+(?:feat\.?|ft\.?|&|x|×)\s+|\s*[,(]", artist or "", maxsplit=1)[0].strip() or artist
    return {"mu's": "μ's"}.get(name.lower(), name)


_COMMON = {"the", "of", "and", "feat", "ft", "band", "with", "no", "club", "official", "music", "channel", "project"}


def _sounds_japanese(title: str) -> bool:
    """Every word made of Japanese syllables: "Kaze no Utagoe", never "Song Title" (many songs share a title like
    that)."""
    words = re.findall(r"[a-z']+", fold(_bare(title)))
    return bool(words) and all(re.fullmatch(r"(?:(?:[kgsztdnhbpmrjwf]|ch|sh|ts|[kgnhbpmr]y|y)?(?:[aiueo])|n'?|([kstpgdbj])(?=\1|ch|sh|ts))+", w)
                               for w in words)


def _same_artist(a: str, b: str) -> bool:
    from rapidfuzz import fuzz

    if a != _first(a) and _same_artist(_first(a), b):  # "Band ft. Someone"
        return True
    ka, kb = match_key(a).replace(" ", ""), match_key(b).replace(" ", "")
    if not ka or not kb:
        return False
    return (min(len(ka), len(kb)) >= 3 and (ka in kb or kb in ka)) or fuzz.token_set_ratio(fold(a), fold(b)) >= 88


def short(name: str) -> str:
    """The anime itself, without the season nor, when long, its subtitle: the game's list has little room."""
    name = " ".join(name.split())
    name = re.sub(r"[\s:-]+((first|second|third|fourth|fifth|final) season|season \d+|\d+(st|nd|rd|th) season)$", "", name,
                  flags=re.I) or name
    head = re.split(r"\s*[:：]\s+", name, maxsplit=1)[0]
    return head if len(name) > 40 and len(head) >= 4 else name


def find_song(themes: list, title: str, artist: str) -> int | None:
    """Which of these songs (Theme) is it: the same title (however romanised), better with the same artist, an
    opening before an ending before an insert song. None: it is not there."""
    from rapidfuzz import fuzz

    want, sound, best = match_key(_bare(title)), _romaji(title), None
    for i, t in enumerate(themes):
        titles = [x for x in (t.title, t.title_native) if x]
        same = any(want and match_key(_bare(x)) == want for x in titles)
        mine = _same_artist(artist, " ".join(t.artists))
        if not same and not (mine and len(sound) >= 4 and fuzz.ratio(sound, _romaji(t.title)) >= 85):
            continue
        rank = (not mine, not same, _KINDS.get(t.kind, 3), i)
        best = rank if best is None else min(best, rank)
    return best[3] if best else None


def _in_album(anime: str, album: str) -> bool:
    words = {w for w in fold(album).split() if len(w) >= 5}
    return bool(words & {w for w in fold(anime).split() if len(w) >= 5} - {"season", "movie", "second", "third"})


def same_show(names: list[str]) -> bool:
    """One anime, whatever the season, film or recap."""
    keys = sorted({match_key(short(n)) for n in names}, key=len)
    return bool(keys) and len(keys[0]) >= 4 and all(k.startswith(keys[0]) for k in keys)


def _romaji(title: str) -> str:
    """The same sounds written the same way: "Kyuukei"/"Kyukei", "wo"/"o", "syoku"/"shoku"."""
    t = re.sub(r"\b(movie|anime|album|tv)?\s*(ver\.?|version|edit|size)\b", " ", fold(_bare(title)))
    t = re.sub(r"\bwo\b", "o", t)
    for a, b in (("sy", "sh"), ("ty", "ch"), ("zy", "j"), ("si", "shi"), ("tu", "tsu"), ("ou", "o"), ("oo", "o"), ("uu", "u"),
                 ("shhi", "shi"), ("ttsu", "tsu")):
        t = t.replace(a, b)
    return "".join(c for c in t if c.isalnum())


def pick_by_artist(rows: list, title: str, artist: str) -> tuple[str, str]:
    """Among an artist's songs: (the anime of the same title written another way, the anime of all or nearly all of
    that artist's songs: a band that lives in it)."""
    from rapidfuzz import fuzz

    want, near, shows = _romaji(title), [], []
    for r in rows:
        t = parse_anisong(r) if isinstance(r, dict) else None
        name = (r.get("animeENName") or r.get("animeJPName") or "").strip() if t else ""
        if not name:
            continue
        mine, close = _same_artist(artist, " ".join(t.artists)), fuzz.ratio(want, _romaji(t.title))
        # the base knows the artist's other names: with a long enough name the search itself is the proof
        if len(want) >= 4 and (close >= 80 and mine or close >= 95 and len(match_key(artist)) >= 8):
            near.append((-close, r.get("animeType") != "TV", _KINDS.get(t.kind, 3), name))
        if mine:
            shows.append((name, t.key(), close))
    if near:
        return short(min(near)[3]), ""
    names = [n for n, _, _ in shows]
    if same_show(names) and (len({k for _, k, _ in shows}) >= 3 or max(c for _, _, c in shows) >= 50):
        return "", short(min(names, key=len))
    if len(names) >= 8:
        for n in sorted(set(names), key=len):
            if sum(same_show([n, x]) for x in names) >= 0.8 * len(names):
                return "", short(n)
    return "", ""


def pick(rows: list, title: str, artist: str, album: str = "") -> str:
    """The anime among AnisongDB's rows: TV before films and specials, openings before endings, the oldest first."""
    want, found, others = match_key(_bare(title)), [], []
    for r in rows:
        t = parse_anisong(r) if isinstance(r, dict) else None
        name = (r.get("animeENName") or r.get("animeJPName") or "").strip() if t else ""
        if not name or not want or want not in (match_key(t.title), match_key(_bare(t.title)), match_key(t.title_native)):
            continue
        season, _, year = (r.get("animeVintage") or "").lower().partition(" ")
        row = (r.get("animeType") != "TV", _KINDS.get(t.kind, 3), int(year) if year.isdigit() else 9999,
               _SEASONS.get(season, 4), name)
        (found if _same_artist(artist, " ".join(t.artists)) or _in_album(name, album) else others).append(row)
    if not found and len(want) >= 12 and same_show([x[4] for x in others]):
        found = others  # another spelling of the artist, or a cover: there is no other anime with this title
    return short(min(found)[4]) if found else ""


_SOUNDTRACK = re.compile(r"\b(ost|(original )?soundtrack|openings?|endings?|bonus cd|theme songs?|insert songs?)\b", re.I)


def from_siblings(songs: list[dict], names: dict[str, str]) -> dict[str, str]:
    """For the charts nobody knew: the anime of another chart of the library with the same artist and album (the other
    songs of that single), or the same song from another album."""
    album, song = {}, {}
    for s in songs:
        name = names.get(s["folder"])
        if name:
            artist = match_key(_first(s["artist"]))
            if match_key(s.get("album") or ""):
                album.setdefault((artist, match_key(s["album"])), set()).add(name)
                album.setdefault(match_key(s["album"]) if len(match_key(s["album"])) >= 12 else None, set()).add(name)
            song.setdefault((artist, _romaji(s["name"])), set()).add(name)
    out = {}
    for s in songs:
        if names.get(s["folder"]) == "":
            artist, key = match_key(_first(s["artist"])), match_key(s.get("album") or "")
            for got in (song.get((artist, _romaji(s["name"]))), album.get((artist, key)) if key else None,
                        album.get(key) if len(key) >= 12 else None):
                if got and same_show(list(got)):
                    out[s["folder"]] = min(got, key=len)
                    break
    return out


class AnimeNamer:
    pause = 8.0
    closed_until = 0.0

    def __init__(self, cache: WebCache | None = None, timeout: float = 10, anilist=None):
        self.cache = cache or WebCache(None)
        self.limiter = RateLimiter(0.7)  # faster than this it answers 429 after a while
        self.timeout = timeout
        self.local = None  # anime.songs.AnimeSongs: the songs of the known anime kept on this PC, asked first
        self.anilist = anilist  # sources.AniList: from the anime's Japanese name to the one shown

    def known(self, title: str, artist: str, album: str = "") -> str | None:
        """What was answered before; None: never asked."""
        doc = self.cache.get(self._key(title, artist, album))
        name = doc.get("name", "") if isinstance(doc, dict) else None
        return name or self._here(title, artist, album) or name

    def _here(self, title: str, artist: str, album: str = "") -> str:
        """From the songs kept on this PC."""
        if self.local is None or not self.local.ready() or not (title or "").strip() or not (artist or "").strip():
            return ""
        return pick(self.local.by_title(title), title, artist, album)

    @staticmethod
    def _key(title: str, artist: str, album: str) -> str:
        return f"animeof5:{fold(_bare(title))}|{fold(artist)}|{fold(album)}"

    def find(self, title: str, artist: str, album: str = "", tries: int = 1) -> str:
        """The anime's name, "" when no answer is certain. HttpError when offline. Sends title, artist or album."""
        if not (title or "").strip() or not (artist or "").strip():
            return ""
        name = self.known(title, artist, album)
        if name is None:
            # the songs kept here come first: they answer also in the hours the base takes no searches
            name = self._by_store_title(title, artist) if self.local is not None and self.local.ready() else ""
            name = name or self._by_title(title, artist, album, tries) or self._by_store_title(title, artist)
            if not name:
                name, band = self._by_artist(title, artist, tries)
                name = (name or self._by_soundtrack(album) or self._by_store(title, artist)
                        or self._by_single(title, artist, album, tries) or band)
            self.cache.put(self._key(title, artist, album), {"name": name})
        return name

    def names_for(self, q) -> bool:
        """The song of a playlist (TrackQuery) as the anime base knows it: its other titles, its credited artists and the
        anime go into the query. True: there is something new to search a chart with. Never an error."""
        from rapidfuzz import fuzz

        from .songs import title_keys

        title, artists = (q.titles or [q.title])[0], q.artist_names or q.artists
        key = f"animesong:{fold(_bare(title))}|{fold(' '.join(artists))}"
        doc = self.cache.get(key)
        here = self.local is not None and self.local.ready()
        if here or not isinstance(doc, dict):
            try:
                t = None
                if here and q.official.get("theme_of"):  # "Show Opening 2": no song's name there
                    those = self._themes(self.local.theme(q.official["theme_of"]))
                    keys = title_keys(title)
                    t = next((x for x in those if keys & (title_keys(x.title) | title_keys(x.title_native))), None)
                    sound = _romaji(title)
                    t = t or next((x for x in those if len(sound) >= 6 and fuzz.ratio(sound, _romaji(x.title)) >= 85), None)
                    # no song named there: the opening itself; one named another way: only when it starts the same
                    those = self._themes(self.local.theme(q.official["theme_of"], q.official["theme"])) if "theme" in q.official else []
                    if not t and those and (_THEME_ONLY.search(title) or len(commonprefix(
                            [match_key(title), match_key(those[0].title)])) >= 5):
                        t = those[0]
                # a Japanese title: also as it sounds ("風の歌声": "Kaze no Utagoe"), only against the list kept here
                for one in dict.fromkeys(x for x in (title, *q.titles, auto_romaji(title) if has_japanese(title) else "") if x and not t):
                    t = self._song(one, [*artists, *(x for x in q.titles if x != one and " / " in q.title)], here)  # "Artist / Song"
                    if t or not here:
                        break
            except (HttpError, OSError, ValueError):
                return False
            doc = {"titles": [x for x in (t.title, t.title_native) if x], "artists": t.artists, "anime": t.anime,
                   "label": t.label} if t else {}
            if not here:
                self.cache.put(key, doc)
        if not doc:
            return False
        before = (len(q.titles), len(q.artist_names))
        for x in reversed(doc["titles"]):  # first: the searches use the first names of the query
            q.add_title(x, first=True)
        for a in doc["artists"]:
            for one in reversed((a, *split_artists(a))):
                q.add_artist(one, first=True)
        q.official["anime"] = f"{doc['anime']} {doc['label']}".strip()
        q.official["anime_name"] = doc["anime"]
        return before != (len(q.titles), len(q.artist_names))

    @staticmethod
    def _themes(rows: list) -> list:
        return [t for r in rows if isinstance(r, dict)
                and (t := parse_anisong(r, (r.get("animeENName") or r.get("animeJPName") or "").strip()))]

    def _song(self, title: str, artists: list[str], here: bool = False):
        """The Theme that is this song: same title and artist; or a long title only one anime has (the channel of a
        video is often not the artist); or, among the artist's songs, the same title romanised another way."""
        artists = list(dict.fromkeys(x for a in artists for x in ((a, auto_romaji(a)) if has_japanese(a) else (a,))))
        got = self._themes(self.local.by_title(title) if here else
                     self._ask(2, song_name_search_filter={"search": _bare(title), "partial_match": False}))
        for a in artists:
            i = find_song(got, title, a)
            if i is not None and _same_artist(a, " ".join(got[i].artists)):
                return got[i]
        if got and same_show([t.anime for t in got]):
            mine = {w for a in artists for w in fold(a).split() if len(w) >= 2} - _COMMON
            if len(match_key(_bare(title))) >= 12 and _sounds_japanese(title) or mine & {w for t in got for a in t.artists for w in fold(a).split()}:
                return got[0]
        for a in artists[:2]:
            if len(_first(a)) >= 3:
                got = self._themes(self.local.by_artist(_first(a)) if here else
                             self._ask(2, artist_search_filter={"search": _first(a), "partial_match": True,
                                                                "group_granularity": 0, "max_other_artist": 99}))
                i = find_song(got, title, a)
                if i is not None:
                    return got[i]
        return None

    def _ask(self, tries: int, **search) -> list:
        body = {**search, "and_logic": True, "ignore_duplicate": False, "opening_filter": True, "ending_filter": True,
                "insert_filter": True}
        while True:
            if time.monotonic() < self.closed_until:
                raise HttpError("A base de animes não aceita pesquisa agora", 503)
            tries -= 1
            try:
                rows = post_json(AnisongDB.URL, body, self.limiter, self.timeout)
                return rows if isinstance(rows, list) else []
            except HttpError as e:
                if e.code == 503:  # in some hours it takes no searches by song: not asked again (nor waited for) for a while
                    self.closed_until = time.monotonic() + 600
                if tries <= 0 or e.code != 429:
                    raise
                time.sleep(self.pause)  # "slow down"

    def _by_title(self, title: str, artist: str, album: str, tries: int) -> str:
        rows = self._ask(tries, song_name_search_filter={"search": _bare(title), "partial_match": False})
        return pick(rows, title, artist, album)

    def _by_store_title(self, title: str, artist: str) -> str:
        """The store writes both titles ("Japanese - English") and the anime base only knows the Japanese one, as it
        sounds: a song known by its English name is found by the other."""
        from ..providers.preview import song_facts

        try:
            facts = song_facts(_bare(title), artist)
        except (HttpError, OSError, ValueError):
            return ""
        for part in re.split(r"\s+[-–—/]\s+", (facts or {}).get("title", "")):
            if has_japanese(part):
                for t in (part, auto_romaji(part)):
                    rows = self.local.by_title(t) if self.local is not None and self.local.ready() else \
                        self._ask(1, song_name_search_filter={"search": _bare(t), "partial_match": False})
                    found = pick(rows, t, artist)
                    if found:
                        return found
        return ""

    def _by_single(self, title: str, artist: str, album: str, tries: int) -> str:
        """The album is often the single: the anime's own song, or the title in Japanese of a translated one."""
        if _SOUNDTRACK.search(album or ""):
            return ""
        for name in [x.strip() for x in re.split(r"\s+/\s+|/(?=\S{4})", album or "") if len(x.strip()) >= 4][:3]:
            if match_key(_bare(name)) != match_key(_bare(title)):
                rows = self._ask(tries, song_name_search_filter={"search": _bare(name), "partial_match": False})
                if not rows and re.search(r"\bwo\b", name):  # the base writes the particle as "o"
                    name = re.sub(r"\bwo\b", "o", name)
                    rows = self._ask(tries, song_name_search_filter={"search": _bare(name), "partial_match": False})
                found = pick([r for r in rows if isinstance(r, dict) and _same_artist(artist, r.get("songArtist") or "")],
                             name, artist)
                if found:
                    return found
        return ""

    def _by_artist(self, title: str, artist: str, tries: int) -> tuple[str, str]:
        first = _first(artist)
        if len(first) < 3:
            return "", ""
        rows = self._ask(tries, artist_search_filter={"search": first, "partial_match": True, "group_granularity": 0,
                                                       "max_other_artist": 99})
        return pick_by_artist(rows, title, first)

    def _shown(self, name: str) -> str:
        """The anime called so (in any language), by AniList; "" when there is none with that very name."""
        key = match_key(name)
        if self.anilist is None or len(key) < 4 and name.isascii() or not name.strip():
            return ""
        for a in self.anilist.search(name):
            if any(fold(n) == fold(name) or len(key) >= 4 and match_key(n) == key or len(key) >= 10 and
                   match_key(n).startswith(key) for n in a.names):
                return short(a.english or a.title)
        return ""

    def _by_soundtrack(self, album: str) -> str:
        """"Some Anime OST", "Some Anime Openings"."""
        m = _SOUNDTRACK.search(album or "")
        return self._shown(album[:m.start()].strip(" -:~(")) if m and m.start() >= 3 else ""

    def _by_store(self, title: str, artist: str) -> str:
        """iTunes in Japan names the anime in the single: TVアニメ「…」オープニングテーマ."""
        import urllib.parse

        from ..providers.http import get_json

        url = "https://itunes.apple.com/search?entity=song&limit=8&country=jp&term="
        try:
            doc = get_json(url + urllib.parse.quote(f"{artist} {_bare(title)}"), self.limiter, self.timeout)
            for r in (doc or {}).get("results") or []:
                m = re.search(r"(?:アニメ|映画|劇場版)[^「『]{0,12}[「『]([^」』]+)[」』]", f"{r.get('collectionName')} {r.get('trackName')}")
                if m and match_key(_bare(r.get("trackName") or "")) == match_key(_bare(title)) \
                        and _same_artist(artist, r.get("artistName") or ""):
                    return self._shown(m.group(1))
        except (HttpError, OSError, ValueError):
            pass  # only an extra way
        return ""

