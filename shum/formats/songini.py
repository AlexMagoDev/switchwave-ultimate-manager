"""song.ini reader/writer that preserves every line it does not change.

Reading follows Switch Hero (src/song.cpp `ini`): only the [song] section, keys
lower-cased, surrounding quotes removed, ';' and '#' comments.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from . import MAX_FILE_BYTES, FormatError, decode_text


def _unquote(v: str) -> str:
    v = v.strip()
    if len(v) >= 2 and v[0] == '"' and v[-1] == '"':
        return v[1:-1]
    return v


@dataclass
class SongIni:
    lines: list[str] = field(default_factory=list)
    encoding: str = "utf-8"
    newline: str = "\r\n"

    @classmethod
    def parse_bytes(cls, data: bytes) -> "SongIni":
        text, enc = decode_text(data)
        nl = "\r\n" if "\r\n" in text else "\n"
        return cls(text.splitlines(), enc, nl)

    @classmethod
    def read(cls, path: str | Path) -> "SongIni":
        p = Path(path)
        if p.stat().st_size > MAX_FILE_BYTES:
            raise FormatError("song.ini grande demais")
        with open(p, "rb") as f:
            return cls.parse_bytes(f.read())

    def _song_range(self) -> tuple[int, int] | None:
        start = None
        for i, raw in enumerate(self.lines):
            s = raw.strip()
            if s.startswith("["):
                if start is not None:
                    return start, i
                if s.lower() == "[song]":
                    start = i + 1
        return (start, len(self.lines)) if start is not None else None

    def values(self) -> dict[str, str]:
        out: dict[str, str] = {}
        rng = self._song_range()
        if not rng:
            return out
        for raw in self.lines[rng[0] : rng[1]]:
            s = raw.strip()
            if not s or s[0] in ";#" or "=" not in s:
                continue
            k, v = s.split("=", 1)
            out[k.strip().lower()] = _unquote(v)
        return out

    def get(self, key: str, default: str = "") -> str:
        return self.values().get(key.lower(), default)

    def set(self, key: str, value: str) -> None:
        """Change one key in place (keeps order, comments and unknown keys)."""
        key_l = key.lower()
        rng = self._song_range()
        if rng is None:
            self.lines.insert(0, "[song]")
            rng = self._song_range()
            assert rng is not None
        last_value_line = rng[0] - 1
        for i in range(rng[0], rng[1]):
            s = self.lines[i].strip()
            if s and s[0] not in ";#" and "=" in s:
                last_value_line = i
                if s.split("=", 1)[0].strip().lower() == key_l:
                    self.lines[i] = f"{s.split('=', 1)[0].strip()} = {value}"
                    return
        self.lines.insert(last_value_line + 1, f"{key_l} = {value}")

    def to_bytes(self) -> bytes:
        text = self.newline.join(self.lines) + self.newline
        return text.encode(self.encoding if self.encoding != "cp1252" else "utf-8")
