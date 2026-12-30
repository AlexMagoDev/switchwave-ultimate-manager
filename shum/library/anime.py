"""Which charts of the library are anime: from what is written in each one and, last, from the artist's others."""

from __future__ import annotations

import re
from collections import Counter

from ..matching.japanese import has_japanese

_GENRE = re.compile(r"anime|anisong|vocaloid|japan|^j[ -]?(pop|rock|metal|rap|punk|core|hip|r&b|music)|^j-")
_ALBUM = re.compile(r"\banime|\b(openings?|endings?) (theme|song|collection)|\bopenings\b|\bendings\b")


def looks_anime(song: dict) -> bool:
    """The chart says it itself: a Japanese genre, an album of openings, Japanese names (kept by the program when it
    changes them to letters the game draws) or downloaded from Modo Anime."""
    ini = song.get("ini_values") or {}
    if ini.get("shum_anime") or _GENRE.search((song.get("genre") or "").strip().lower()):
        return True
    if _ALBUM.search((song.get("album") or "").lower()):
        return True
    return any(has_japanese(t or "") for t in (song.get("name"), song.get("artist"), ini.get("shum_original_name"),
                                              ini.get("shum_original_artist")))


def anime_folders(songs: list[dict]) -> set[str]:
    """The folders of every anime chart: the ones above, and the others of an artist whose charts are mostly anime (one
    with "Rock" written among many J-Rock)."""
    found = {s["folder"] for s in songs if looks_anime(s)}
    total = Counter((s.get("artist") or "").strip().lower() for s in songs)
    anime = Counter((s.get("artist") or "").strip().lower() for s in songs if s["folder"] in found)
    return found | {s["folder"] for s in songs
                    if (a := (s.get("artist") or "").strip().lower()) and anime[a] * 2 > total[a]}
