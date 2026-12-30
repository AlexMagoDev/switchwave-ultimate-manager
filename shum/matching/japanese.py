"""Japanese text: detection, romanisation and the in-game display name.

Decision (PROGRESS.md, 2026-12-02): Switch Hero 0.4 fonts are ASCII, so kanji/kana show
as '?'. When the user applies the fix, song.ini `name`/`artist` get an ASCII (romaji)
version and the original text is kept in `shum_original_name` / `shum_original_artist`
(the game ignores unknown keys). The folder is never renamed. Search and matching always
use the original text too, so videos, lyrics and charts can still be found.

Automatic romaji can be wrong for song titles (a reading of the kanji can differ from the official one), so an official romanisation from a metadata source always wins and an
automatic one is marked for review.
"""

from __future__ import annotations

import re
import unicodedata

ORIGINAL_NAME_KEY = "shum_original_name"
ORIGINAL_ARTIST_KEY = "shum_original_artist"
ROMAJI_SOURCE_KEY = "shum_romaji_source"  # "fonte:<nome>" | "automatico"

_JP = re.compile(r"[぀-ヿㇰ-ㇿ㐀-䶿一-鿿ｦ-ﾟ]")
_kakasi = None


def has_japanese(text: str) -> bool:
    return bool(_JP.search(text or ""))


def auto_romaji(text: str) -> str:
    """Hepburn romaji via pykakasi (GPL-3.0). Latin parts are kept as they are."""
    global _kakasi
    if _kakasi is None:
        import pykakasi

        _kakasi = pykakasi.kakasi()
    parts = [p["hepburn"] or p["orig"] for p in _kakasi.convert(unicodedata.normalize("NFKC", text))]
    out = re.sub(r"\s+", " ", " ".join(parts)).strip()
    return " ".join(w[:1].upper() + w[1:] if w[:1].isalpha() and w.islower() else w for w in out.split(" "))


def to_ascii(text: str) -> str:
    """What the game can draw: accents dropped, anything else non-ASCII removed."""
    t = unicodedata.normalize("NFKD", unicodedata.normalize("NFKC", text or ""))
    t = "".join(c for c in t if 32 <= ord(c) < 127)
    return re.sub(r"\s+", " ", t).strip()


def needs_fix(text: str) -> bool:
    """True when the game would draw '?' (accents alone are just dropped, which reads fine)."""
    t = unicodedata.normalize("NFKD", unicodedata.normalize("NFKC", text or ""))
    return any(not (32 <= ord(c) < 127) and unicodedata.category(c) != "Mn" for c in t)


def _latin_beside(artist: str) -> str:
    """An artist written both ways, "日本語 (Latin Name)" or "Latin Name (日本語)": the Latin one."""
    m = re.match(r"^(.*?)\s*[(（\[]([^()（）\[\]]+)[)）\]]\s*$", artist or "")
    if not m:
        return ""
    return next((to_ascii(x) for x in (m.group(2).strip(), m.group(1).strip())
                 if not needs_fix(x) and sum(c.isalpha() for c in x) >= 2 and not re.match(r"(?i)cv\b|feat|ft\b", x)), "")


def display_fields(name: str, artist: str, official_name: str = "", official_artist: str = "",
                   source: str = "") -> dict[str, str]:
    """song.ini changes that make a title readable in-game. Empty dict when nothing to do.

    official_*: romanisation from a metadata source (AnimeThemes, MusicBrainz, the chart site).
    """
    changes: dict[str, str] = {}
    auto = False
    for key, value, official, orig_key in (("name", name, official_name, ORIGINAL_NAME_KEY),
                                           ("artist", artist, official_artist, ORIGINAL_ARTIST_KEY)):
        if not value or not needs_fix(value):
            continue
        own = _latin_beside(value) if key == "artist" else ""
        if official and not needs_fix(official):
            shown = to_ascii(official)
        elif own:
            shown = own
        elif has_japanese(value):
            shown, auto = to_ascii(auto_romaji(value)), True
        else:
            shown = ""  # other scripts: no romaniser yet, leave it to the user
        if shown:
            changes[key] = shown
            changes[orig_key] = value
    if changes:
        changes[ROMAJI_SOURCE_KEY] = "automatico" if auto else f"fonte:{source or 'desconhecida'}"
    return changes
