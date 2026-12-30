"""The Japanese charts of Chorus Encore kept on this PC (about 2,500, two megabytes, renewed once a week): an anime
song of a playlist is answered at once, without a question to the site. Only genre names are sent to get them."""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

from .base import ChartResult

GENRES = ("j-rock", "j-pop", "j-metal", "japanese", "anime", "vocaloid")
DAYS = 7


class AnimeShelf:
    def __init__(self, path: str | Path, source):
        self.path, self.source = Path(path), source  # source: ChorusEncore (advanced())
        self._index: dict[str, list[ChartResult]] | None = None
        self._lock = threading.Lock()
        self._running = False

    def _load(self) -> dict[str, list[ChartResult]]:
        from ..anime.naming import _romaji

        with self._lock:
            if self._index is None:
                self._index = {}
                try:
                    for d in json.loads(self.path.read_text(encoding="utf-8")):
                        r = ChartResult(**{k: v for k, v in d.items() if k in ChartResult.__dataclass_fields__})
                        self._index.setdefault(_romaji(r.name), []).append(r)
                except (OSError, ValueError, TypeError, AttributeError):
                    self._index = {}
            return self._index

    def search(self, titles: list[str]) -> list[ChartResult]:
        """Copies of the charts with one of these titles, however romanised."""
        from dataclasses import replace

        from ..anime.naming import _romaji

        index, out = self._load(), {}
        for t in titles:
            for r in index.get(_romaji(t), ()) if _romaji(t) else ():
                out[r.id] = replace(r, reasons=[], versions=[])
        return list(out.values())

    def fresh(self) -> bool:
        try:
            return time.time() - self.path.stat().st_mtime < DAYS * 86400
        except OSError:
            return False

    def refresh(self, busy=lambda: False) -> None:
        """In the background, when the list is missing or a week old. busy(): the user is searching; it waits."""
        if self._running or self.fresh():
            return
        self._running = True
        threading.Thread(target=self._refresh, args=(busy,), daemon=True).start()

    def _refresh(self, busy) -> None:
        try:
            got: dict[str, ChartResult] = {}
            for genre in GENRES:
                page, found = 1, 1
                while (page - 1) * 250 < found:
                    while busy():
                        time.sleep(1)
                    rows, found = self.source.advanced(page=page, per_page=250, genre=genre)
                    got.update((r.id, r) for r in rows if r.guitar)
                    page += 1
            page, found = 1, 1
            while (page - 1) * 50 < found and page <= 6:  # the short TV versions, whatever their genre (about 100)
                while busy():
                    time.sleep(1)
                rows, found = self.source.search("tv size", page)
                got.update((r.id, r) for r in rows if r.guitar)
                page += 1
            if got:
                tmp = self.path.with_suffix(".tmp")
                tmp.write_text(json.dumps([r.__dict__ for r in got.values()], ensure_ascii=False), encoding="utf-8")
                os.replace(tmp, self.path)
                self._index = None
        except Exception:  # noqa: BLE001 - offline or refused: the old list stays, tried again another time
            pass
        finally:
            self._running = False
