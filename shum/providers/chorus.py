"""Chorus Encore (enchor.us), the community Clone Hero chart index.

Endpoints confirmed in Switch Hero 0.4 (src/enchor.cpp, include/enchor.hpp) and by a live
request on 2026-12-02 (see SOURCES.md):
  search:   POST https://api.enchor.us/search
  package:  https://files.enchor.us/<md5>[_novideo].sng
  cover:    https://files.enchor.us/<albumArtMd5>.jpg
"""

from __future__ import annotations

import re
import time

from .base import ChartResult, Provider
from .http import HttpError, RateLimiter, download, post_json

SEARCH_URL = "https://api.enchor.us/search"
FILES = "https://files.enchor.us/"
_MD5 = re.compile(r"^[0-9a-fA-F]{32}$")
_TAG = re.compile(r"<[^>]*>")
_DIFF = {"easy": "E", "medium": "M", "hard": "H", "expert": "X"}
_FIVE_FRET = {"guitar": "Guitar", "bass": "Bass", "rhythm": "Rhythm", "guitarcoop": "Co-op", "keys": "Keys"}
_OTHER = {"drums": "Bateria", "vocals": "Vocais", "guitarghl": "Guitarra 6 trastes", "bassghl": "Baixo 6 trastes"}
MAX_PACKAGE = 1024 * 1024 * 1024


def _text(v) -> str:
    return re.sub(r"\s+", " ", _TAG.sub("", v)).strip() if isinstance(v, str) else ""


def parse_chart(c: dict) -> ChartResult | None:
    md5 = c.get("md5")
    if not isinstance(md5, str) or not _MD5.match(md5):
        return None  # anything else would build a bad download URL
    notes = c.get("notesData") if isinstance(c.get("notesData"), dict) else {}
    counts: dict[str, dict[str, int]] = {}
    for n in notes.get("noteCounts") or []:
        if isinstance(n, dict) and n.get("difficulty") in _DIFF and isinstance(n.get("count"), (int, float)):
            counts.setdefault(n.get("instrument"), {})[_DIFF[n["difficulty"]]] = int(n["count"])
    parts = {}
    note_counts = {}
    for api, name in _FIVE_FRET.items():
        d = counts.get(api, {})
        letters = "".join(x for x in "EMHX" if d.get(x, 0) > 0)
        if letters:
            parts[name] = letters
            for x in letters:
                note_counts[f"{name} {x}"] = d[x]
    other = [label for api, label in _OTHER.items() if api in counts or api in (notes.get("instruments") or [])]
    other_diffs = {label: "".join(x for x in "EMHX" if counts.get(api, {}).get(x, 0) > 0)
                   for api, label in _OTHER.items() if counts.get(api)}
    if notes.get("hasVocals") and "Vocais" not in other:
        other.append("Vocais")
    art = c.get("albumArtMd5")
    video = bool(c.get("hasVideoBackground"))
    return ChartResult(
        provider="chorus", id=md5, name=_text(c.get("name")), artist=_text(c.get("artist")),
        album=_text(c.get("album")), year=_text(c.get("year")).lstrip(", "), genre=_text(c.get("genre")),
        charter=_text(c.get("charter")), length_ms=int(c.get("song_length") or 0) if isinstance(c.get("song_length"), (int, float)) else 0,
        parts=parts, other_parts=other, has_lyrics=bool(notes.get("hasLyrics")), has_video=video,
        has_solos=bool(notes.get("hasSoloSections")), note_counts=note_counts, other_diffs=other_diffs,
        description=_text(c.get("loading_phrase")),
        art_url=FILES + art + ".jpg" if isinstance(art, str) and _MD5.match(art) else "",
        page_url="https://www.enchor.us/", downloadable=True,
        raw={"md5": md5, "hasVideoBackground": video, "drivePath": c.get("drivePath", "")},
    )


class ChorusEncore(Provider):
    id = "chorus"
    name = "Chorus Encore"
    can_download = True
    description = "Índice comunitário de charts de Clone Hero (enchor.us). Busca e download oficiais via API."

    def __init__(self, per_page: int = 50):
        self.per_page = per_page
        # the site allows 50 a minute and says how many are left (RateLimiter.note); never several at the same time
        self.limiter = RateLimiter(0.6)
        self._down = 0.0  # until when a busy answer is taken as it is (it was already waited for)

    def _ask(self, url: str, body: dict):
        """Busy for a moment (502, 503, 504, 429) is no answer: asked again, twice, everybody waiting meanwhile."""
        for pause in (2, 5, 0):
            try:
                return post_json(url, body, self.limiter)
            except HttpError as e:
                if e.code not in (429, 502, 503, 504) or time.monotonic() < self._down:
                    raise
                if not pause:
                    self._down = time.monotonic() + 30
                    raise
                self.limiter.hold(pause)

    def search(self, text: str, page: int = 1):
        body = {"search": text or "*", "per_page": self.per_page, "page": page, "instrument": "guitar",
                "difficulty": None, "drumType": None, "drumsReviewed": False, "sort": None, "source": "api"}
        doc = self._ask(SEARCH_URL, body)
        if not isinstance(doc, dict) or not isinstance(doc.get("data"), list):
            raise ValueError(doc.get("error") if isinstance(doc, dict) and doc.get("error") else "resposta inesperada")
        results = [r for r in (parse_chart(c) for c in doc["data"] if isinstance(c, dict)) if r]
        return results, int(doc.get("found") or len(results))

    def advanced(self, page: int = 1, per_page: int = 50, **filters):
        """Filtered search (genre, artist, instrument, difficulty) -> (results, found)."""
        from ..explore import advanced_body

        doc = self._ask(SEARCH_URL + "/advanced", advanced_body(page=page, per_page=per_page, **filters))
        if not isinstance(doc, dict) or not isinstance(doc.get("data"), list):
            raise ValueError(doc.get("error") if isinstance(doc, dict) and doc.get("error") else "resposta inesperada")
        results = [r for r in (parse_chart(c) for c in doc["data"] if isinstance(c, dict)) if r]
        return results, int(doc.get("found") or len(results))

    def download(self, result: ChartResult, dest: str, progress=None, cancel=None, with_video: bool = False) -> str:
        md5 = result.raw.get("md5", "")
        if not _MD5.match(md5):
            raise ValueError("identificador inválido")
        # Without video by default: the background video is re-added later, compressed (Central de vídeos).
        suffix = "_novideo" if result.raw.get("hasVideoBackground") and not with_video else ""
        download(f"{FILES}{md5}{suffix}.sng", dest, MAX_PACKAGE, progress, cancel, self.limiter)
        return "sng"
