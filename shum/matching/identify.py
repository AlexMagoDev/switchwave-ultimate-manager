"""What song is this? Clean a title from Spotify/CSV into searchable variants.

Streaming titles carry extras that chart sites do not use:
  "Title - from Show No. 8"            -> "Title"            (note: from Show No. 8)
  "Rage on - TV size"                  -> "Rage on"          (version: TV Size)
  "オトノケ - Otonoke"                  -> "オトノケ" + "Otonoke" (Latin name given by the label)
  "Mayonaka no Door / Stay With Me"    -> both titles
  "BON VOYAGE! (第169-206話 OP)"        -> "BON VOYAGE!"
Every variant is searched; the original text is always kept, so nothing is lost.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from .japanese import auto_romaji, has_japanese
from .normalize import fold
from .rank import detect_versions

# Words that make a " - ..." or "(...)" part a description rather than part of the title.
_DESCRIPTOR = re.compile(
    r"\b(from|ver|version|edit|size|remaster(ed)?|live|mix|remix|feat|ft|op|ed|opening|ending|theme|"
    r"english|japanese|korean|chinese|cover|acoustic|instrumental|inst|anime|tv|movie|film|soundtrack|ost|"
    r"original|only|short|full|single|radio|bonus|demo|edition|director'?s|cut|sped|slowed|nightcore|"
    r"season|episode)\b|第.*話|主題歌|テーマ|オープニング|エンディング|挿入歌|ver\.?$",
    re.I,
)
_VERSION_PHRASE = re.compile(r"\b(tv|full)[\s._-]*(size|edit|ver(sion)?\.?)(\s*ver(sion)?\.?)?", re.I)
_BRACKETS = re.compile(r"\s*[\(\[（【「『][^\)\]）】」』]*[\)\]）】」』]")
_FEAT = re.compile(r"\s+(feat\.?|ft\.?|featuring)\s+.*$", re.I)


def _clean(t: str) -> str:
    t = unicodedata.normalize("NFKC", t)
    return re.sub(r"\s+", " ", t).strip(" -–—~/")


def _latin(t: str) -> bool:
    return bool(t) and not has_japanese(t) and all(ord(c) < 0x2E80 for c in t)


@dataclass
class TrackQuery:
    title: str
    artists: list[str] = field(default_factory=list)
    album: str = ""
    duration_ms: int = 0
    isrc: str = ""
    # filled by parse / enrichment
    titles: list[str] = field(default_factory=list)  # search variants, best first
    artist_names: list[str] = field(default_factory=list)
    versions: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    official: dict[str, str] = field(default_factory=dict)  # "title"/"artist" -> official Latin name + source
    year: str = ""
    source_id: str = ""  # e.g. "spotify:track:<id>"
    link: str = ""  # original page of the song (shown to the user)
    art_url: str = ""  # album art of the song, when the list gives it (shown beside the player button)
    only: str = ""  # "tv": only the short broadcast cut will do; "full": only the whole song
    any_version: bool = False  # "Qualquer versão": neither cut loses points

    @property
    def artist(self) -> str:
        return self.artists[0] if self.artists else ""

    @property
    def label(self) -> str:
        return f"{', '.join(self.artists)} - {self.title}" if self.artists else self.title

    def add_title(self, t: str, first: bool = False) -> None:
        t = _clean(t)
        if t and fold(t) not in {fold(x) for x in self.titles}:
            self.titles.insert(0, t) if first else self.titles.append(t)

    def add_artist(self, a: str, first: bool = False) -> None:
        a = _clean(a)
        if a and fold(a) not in {fold(x) for x in self.artist_names}:
            self.artist_names.insert(0, a) if first else self.artist_names.append(a)

    def needs_romaji(self) -> bool:
        return not any(_latin(t) for t in self.titles)


def split_artists(text: str) -> list[str]:
    parts = re.split(r"\s*(?:,|;|、|&|/| x | X | feat\.? | ft\.? | featuring )\s*", _clean(text or ""))
    return [p for p in (_clean(x) for x in parts) if p]


def parse_track(title: str, artists: list[str] | str = (), album: str = "", duration_ms: int = 0,
                isrc: str = "") -> TrackQuery:
    if isinstance(artists, str):
        artists = split_artists(artists)
    q = TrackQuery(_clean(title), [_clean(a) for a in artists if _clean(a)], _clean(album), int(duration_ms or 0),
                   (isrc or "").strip().upper())
    raw = q.title
    q.versions = detect_versions(raw)
    feat = _FEAT.search(raw)
    if feat:
        q.notes.append(feat.group(0).strip())
        raw = raw[:feat.start()]
    for m in _BRACKETS.finditer(raw):
        q.notes.append(m.group(0).strip())
    base_all = _BRACKETS.sub(" ", raw)
    segs = [s for s in (_clean(x) for x in re.split(r"\s+[-–—~]\s*|\s*[-–—~]\s+", base_all)) if s]
    base = segs[0] if segs else _clean(raw)
    alts = []
    for s in segs[1:]:
        if _DESCRIPTOR.search(s) or _VERSION_PHRASE.search(s):
            q.notes.append(s)
        elif has_japanese(base) and _latin(s):
            alts.append(s)  # "オトノケ - Otonoke": the Latin name of the same song
        else:
            alts.append(f"{base} - {s}")  # a real subtitle: keep the full title as a variant
    base = _clean(_VERSION_PHRASE.sub(" ", base)) or base
    for part in [p for p in re.split(r"\s+/\s+", base) if p.strip()]:
        q.add_title(part)
    for a in alts:
        q.add_title(a)
    if len(q.titles) > 1 and " / " in base:
        q.add_title(base)
    q.add_title(q.title)  # the untouched original, last
    for a in q.artists:
        q.add_artist(a)
        for voice in re.findall(r"[(（]\s*CV\s*[:：.]?\s*([^)）]+)", a, re.I):  # a character: who sings is the voice
            q.add_artist(voice)
    return q


def add_romaji(q: TrackQuery) -> None:
    """Automatic romaji as a last resort (official names from MusicBrainz go first)."""
    clean = q.titles[:1] + [t for t in q.titles[1:] if fold(t) != fold(q.title)]
    for t in clean:
        if has_japanese(t):
            q.add_title(auto_romaji(t))
    for a in list(q.artist_names):
        if has_japanese(a):
            r = auto_romaji(a)
            q.add_artist(r)
            w = r.split()
            if len(w) == 2:  # Japanese names are family-name first; sites often swap them
                q.add_artist(f"{w[1]} {w[0]}")
