"""The user's own library as a source: shows what is already installed."""

from __future__ import annotations

from typing import Callable

from rapidfuzz import fuzz

from ..matching.normalize import fold
from .base import ChartResult, Provider


class LocalLibrary(Provider):
    id = "local"
    name = "Minha biblioteca"
    description = "Músicas que você já tem instaladas."

    def __init__(self, songs: Callable[[], list[dict]]):
        self._songs = songs

    def search(self, text: str, page: int = 1):
        q = fold(text)
        out = []
        for s in self._songs():
            hay = fold(" ".join((s["name"], s["artist"], s.get("original_name", ""), s.get("original_artist", ""),
                                 s["folder_name"])))
            if fuzz.token_set_ratio(q, hay) < 80 and q not in hay:
                continue
            out.append(ChartResult(
                provider=self.id, id=s["folder"], name=s.get("original_name") or s["name"] or s["folder_name"],
                artist=s.get("original_artist") or s["artist"], album=s["album"], year=s["year"], genre=s["genre"],
                charter=s["charter"], length_ms=s["length_ms"], parts=dict(s["instruments"]),
                other_parts=list(s["other_tracks"]), has_lyrics=bool(s["lyric_count"]), has_video=bool(s["video_file"]),
                local_folder=s["folder"],
            ))
        return out, len(out)
