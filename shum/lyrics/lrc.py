"""LRC reader: "[mm:ss.xx] line", several timestamps per line, [offset:ms] and enhanced
word tags "<mm:ss.xx> word". Empty lines are kept: they mark where the previous line ends."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_STAMP = re.compile(r"\[(\d{1,3}):(\d{1,2}(?:[.:]\d{1,3})?)\]")
_WORD = re.compile(r"<(\d{1,3}):(\d{1,2}(?:[.:]\d{1,3})?)>")
_OFFSET = re.compile(r"^\[offset:\s*([+-]?\d+)\s*\]", re.I | re.M)


@dataclass
class Word:
    time: float
    text: str


@dataclass
class Line:
    time: float
    text: str
    words: list[Word] = field(default_factory=list)  # only when the LRC has word timing


def _secs(m: str, s: str) -> float:
    return int(m) * 60 + float(s.replace(":", "."))


def parse_lrc(text: str) -> list[Line]:
    m = _OFFSET.search(text or "")
    # LRC offset: positive means the lyrics come earlier
    shift = -int(m.group(1)) / 1000 if m else 0.0
    out: list[Line] = []
    for raw in (text or "").splitlines():
        raw = raw.strip()
        stamps = []
        pos = 0
        while True:
            sm = _STAMP.match(raw, pos)
            if not sm:
                break
            stamps.append(_secs(sm.group(1), sm.group(2)))
            pos = sm.end()
        if not stamps:
            continue  # metadata ([ar:...]) or junk
        body = raw[pos:].strip()
        words: list[Word] = []
        if _WORD.search(body):
            parts = _WORD.split(body)
            # parts: [before, m, s, text, m, s, text, ...]
            for i in range(1, len(parts) - 2, 3):
                w = parts[i + 2].strip()
                if w:
                    words.append(Word(_secs(parts[i], parts[i + 1]), w))
            body = " ".join(w.text for w in words)
        for t in stamps:
            t = max(0.0, t + shift)
            out.append(Line(t, body, [Word(max(0.0, w.time + shift), w.text) for w in words]))
    out.sort(key=lambda ln: ln.time)
    return out


def sung_lines(lines: list[Line]) -> list[Line]:
    return [ln for ln in lines if ln.text.strip()]
