"""Persistent import queue (§19): the list being imported is saved after every step, so closing the app
(or a crash, or a power cut) never loses where it stopped. Saved atomically as JSON in the app data
folder; it holds only song names, chart ids and results — no credentials, no library files."""

from __future__ import annotations

import json
import os
import tempfile
import time
from dataclasses import asdict, fields
from pathlib import Path

from ..matching.finder import FindResult
from ..matching.identify import TrackQuery
from ..providers.base import ChartResult
from .batch import FAILED, IN_LIBRARY, INSTALLED, QUEUED, PENDING, ImportItem

VERSION = 1
DONE_STATES = {IN_LIBRARY, INSTALLED}


def _only_known(cls, data: dict) -> dict:
    names = {f.name for f in fields(cls)}
    return {k: v for k, v in (data or {}).items() if k in names}


def _chart(d: dict | None) -> ChartResult | None:
    return ChartResult(**_only_known(ChartResult, d)) if isinstance(d, dict) else None


def item_to_dict(it: ImportItem) -> dict:
    d = {k: getattr(it, k) for k in ("state", "library_folder", "message", "checked", "installed_folder",
                                      "installed_path", "video", "lyrics")}
    d["query"] = asdict(it.query)
    d["chosen"] = asdict(it.chosen) if it.chosen else None
    if it.find:
        d["find"] = {"status": it.find.status, "searches": it.find.searches, "errors": it.find.errors,
                     "candidates": [asdict(c) for c in it.find.candidates[:10]]}
    return d


def item_from_dict(d: dict) -> ImportItem:
    q = TrackQuery(**_only_known(TrackQuery, d.get("query") or {"title": "?"}))
    it = ImportItem(q)
    for k in ("state", "library_folder", "message", "checked", "installed_folder", "installed_path", "video",
              "lyrics"):
        if k in d:
            setattr(it, k, d[k])
    it.chosen = _chart(d.get("chosen"))
    f = d.get("find")
    if isinstance(f, dict):
        it.find = FindResult(q, f.get("status", ""), [c for c in map(_chart, f.get("candidates") or []) if c],
                             list(f.get("searches") or []), list(f.get("errors") or []))
    from ..matching.finder import match_score

    for c in ([it.chosen] if it.chosen else []) + (it.find.candidates if it.find else []):
        if not c.confidence:  # lists saved before 0.8.10 kept 0%
            c.confidence, c.reasons = match_score(q, c)
    if it.state == QUEUED:  # was waiting when the app closed
        it.state = it.find.status if it.find else PENDING
    from ..matching.finder import FOUND, MISSING, REVIEW

    if it.state in (FOUND, REVIEW) and it.chosen is not None and not it.chosen.guitar:
        # a list saved before the guitar rule: a chart the game cannot play (no guitar) is no chart. Another one
        # of the same song with guitar takes its place; none: "chart não encontrada" (the AI can make one)
        other = next((c for c in (it.find.candidates if it.find else []) if c.guitar and c.confidence >= 60), None)
        it.chosen = other
        if other is None:
            it.state = MISSING
            if it.find:
                it.find.status = MISSING
    return it


class ImportQueue:
    def __init__(self, path: str | os.PathLike):
        self.path = Path(path)

    def save(self, name: str, items: list[ImportItem], options: dict | None = None) -> None:
        doc = {"version": VERSION, "name": name, "updated": time.time(), "options": options or {},
               "items": [item_to_dict(it) for it in items]}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".fila-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(doc, f, ensure_ascii=False)
            os.replace(tmp, self.path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    def load(self) -> tuple[str, list[ImportItem], dict] | None:
        try:
            doc = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(doc, dict) or doc.get("version") != VERSION:
            return None
        items = []
        for d in doc.get("items") or []:
            try:
                items.append(item_from_dict(d))
            except (TypeError, ValueError):
                continue  # one damaged entry never loses the rest
        return doc.get("name", ""), items, doc.get("options") or {}

    def pending(self) -> int:
        """Songs not finished yet (not installed, not in the library, not failed for good)."""
        got = self.load()
        if not got:
            return 0
        return sum(1 for it in got[1] if it.state not in DONE_STATES and it.state != FAILED)

    def clear(self) -> None:
        self.path.unlink(missing_ok=True)
