"""Playlists for Explorar: one genre from Chorus Encore, or a random list with filters.

Encore has no download counts, so these are never called "mais baixados": a genre list is what Encore
returns for that genre, a random list is a random sample of what matches the filters. The songs then go to
"Importar playlist", which already checks the library, installs in a batch and can be cancelled.
"""

from __future__ import annotations

import random

from .importers.batch import ImportItem
from .matching.finder import FOUND, FindResult, match_score
from .matching.identify import parse_track
from .providers.base import ChartResult

# (label, Encore genre text). The match is partial, so "game" also finds "Video Games".
GENRES = [("Rock", "rock"), ("Metal", "metal"), ("Pop", "pop"), ("Anime", "anime"), ("Punk", "punk"),
          ("Alternativo", "alternative"), ("Indie", "indie"), ("Eletrônica", "electronic"),
          ("Games", "game"), ("J-Rock", "j-rock"),
          # each one checked live on api.enchor.us/search/advanced (2026-12-12): from 151 to 7153 songs
          ("Hard Rock", "hard rock"), ("Rock Clássico", "classic rock"), ("Progressivo", "progressive"),
          ("Metalcore", "metalcore"), ("Death Metal", "death metal"), ("Power Metal", "power metal"),
          ("Nu Metal", "nu metal"), ("Hardcore", "hardcore"), ("Post-hardcore", "post-hardcore"), ("Emo", "emo"),
          ("Grunge", "grunge"), ("Math Rock", "math rock"), ("Ska", "ska"), ("Funk", "funk"), ("Jazz", "jazz"),
          ("Blues", "blues"), ("Hip Hop", "hip hop"), ("Country", "country"), ("Folk", "folk"), ("J-Pop", "j-pop"),
          ("K-Pop", "k-pop"), ("Synthwave", "synthwave"), ("Reggae", "reggae")]
INSTRUMENTS = [("Qualquer", None), ("Guitarra", "guitar"), ("Baixo", "bass"), ("Bateria", "drums"),
               ("Teclado", "keys"), ("Vocais", "vocals")]
DIFFICULTIES = [("Qualquer", None), ("Fácil", "easy"), ("Médio", "medium"), ("Difícil", "hard"),
                ("Expert", "expert")]
PAGE = 50


def advanced_body(genre: str = "", artist: str = "", instrument: str | None = None, difficulty: str | None = None,
                  page: int = 1, per_page: int = PAGE, artist_exact: bool = False) -> dict:
    """Body of POST api.enchor.us/search/advanced (checked live on 2026-12-03)."""
    def f(v: str, exact: bool = False) -> dict:
        return {"value": v, "exact": exact, "exclude": False}

    return {"instrument": instrument, "difficulty": difficulty, "drumType": None, "drumsReviewed": False,
            "sort": None, "source": "api", "name": f(""), "artist": f(artist, artist_exact), "album": f(""), "genre": f(genre),
            "year": f(""), "charter": f(""), "per_page": per_page, "page": page}


def random_playlist(search, size: int = 25, rng: random.Random | None = None, **filters) -> list[ChartResult]:
    """search(page, per_page, **filters) -> (results, found). Samples up to `size` songs from random pages,
    one chart per song (the first chart of a name+artist wins)."""
    rng = rng or random.Random()
    first, found = search(1, PAGE, **filters)
    pages = max(1, -(-found // PAGE))
    pool = [r for r in first if r.guitar]  # no guitar: the game cannot play it (never offered)
    extra = max(2, -(-size // PAGE) + 1)  # enough pages for the size asked, plus some to choose from
    for page in rng.sample(range(2, pages + 1), min(extra, pages - 1)):
        pool += [r for r in search(page, PAGE, **filters)[0] if r.guitar]
    return rng.sample(unique(pool), min(size, len(unique(pool))))


def unique(results: list[ChartResult]) -> list[ChartResult]:
    seen, out = set(), []
    for r in results:
        key = (r.name.casefold(), r.artist.casefold())
        if key not in seen:
            seen.add(key)
            out.append(r)
    return out


def to_import_items(results: list[ChartResult], source: str) -> list[ImportItem]:
    """Already found charts, marked to install: "Importar playlist" only has to download them."""
    items = []
    for r in results:
        if not r.guitar:  # only drums, vocals…: no chart the game can play, left out of the playlist
            continue
        q = parse_track(r.name, [r.artist] if r.artist else [], r.album, r.length_ms)  # search names too
        it = ImportItem(q)
        if not r.confidence:  # scored like any search (it was 0%: nothing had compared it)
            r.confidence, r.reasons = match_score(q, r)
        it.set_find(FindResult(q, FOUND, [r], [source]))
        items.append(it)
    return items
