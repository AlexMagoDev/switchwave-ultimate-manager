"""notes.mid reader mirroring Switch Hero 0.4 `parseMidi` (src/song.cpp).

Raises FormatError for every case where the game itself throws, so the catalog can
flag songs the console will refuse.
"""

from __future__ import annotations

from pathlib import Path

from . import MAX_FILE_BYTES, FormatError
from .summary import ChartSummary
from .tempo import TempoMap

TRACKS = {
    "PART GUITAR": "Guitar",
    "T1 GEMS": "Guitar",
    "PART BASS": "Bass",
    "PART RHYTHM": "Rhythm",
    "PART GUITAR COOP": "Co-op",
    "PART KEYS": "Keys",
}
_OTHER = {"PART DRUMS": "Bateria", "PART REAL_DRUMS_PS": "Bateria", "HARM1": "Harmonias vocais",
          "PART GUITAR GHL": "Guitarra 6 trastes", "PART BASS GHL": "Baixo 6 trastes"}


class _Reader:
    __slots__ = ("b", "pos", "end")

    def __init__(self, b: bytes, pos: int = 0, end: int | None = None):
        self.b, self.pos, self.end = b, pos, len(b) if end is None else end

    def byte(self) -> int:
        if self.pos >= self.end:
            raise FormatError("Evento MIDI truncado")
        v = self.b[self.pos]
        self.pos += 1
        return v

    def be(self, n: int) -> int:
        v = 0
        for _ in range(n):
            v = (v << 8) | self.byte()
        return v

    def vlq(self) -> int:
        v = 0
        for _ in range(4):
            c = self.byte()
            v = (v << 7) | (c & 0x7F)
            if not c & 0x80:
                return v
        raise FormatError("Inteiro MIDI de tamanho variável inválido")

    def take(self, n: int) -> bytes:
        if n > self.end - self.pos:
            raise FormatError("Dados MIDI truncados")
        out = self.b[self.pos : self.pos + n]
        self.pos += n
        return out


def _text(b: bytes) -> str:
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode("cp1252", errors="replace")


def parse_midi_bytes(data: bytes) -> ChartSummary:
    s = ChartSummary(kind="mid")
    r = _Reader(data)
    if r.take(4) != b"MThd":
        raise FormatError("Cabeçalho MIDI ausente")
    length = r.be(4)
    if length < 6:
        raise FormatError("Cabeçalho MIDI inválido")
    fmt, count, division = r.be(2), r.be(2), r.be(2)
    if fmt > 1 or not division or division & 0x8000:
        raise FormatError("Somente MIDI PPQN formato 0/1 é suportado pelo Switch Hero")
    if count > 1024:
        raise FormatError("MIDI com trilhas demais")
    s.resolution = division
    r.take(length - 6)
    tempos: list[tuple[int, float]] = []
    last_tick = 0
    other: set[str] = set()
    for _ in range(count):
        if r.take(4) != b"MTrk":
            raise FormatError("Trilha MIDI ausente")
        payload = r.take(r.be(4))
        t = _Reader(payload)
        tick = 0
        running = 0
        name = ""
        texts: list[str] = []
        active: dict[int, int] = {}
        pitches: dict[int, list[int]] = {}  # pitch -> [count, max end tick]
        opens = False
        buf, end = payload, len(payload)
        pos = 0  # the hot loop reads bytes inline (same checks as _Reader, much faster on big charts)
        while pos < end:
            c = buf[pos]  # pos < end here
            pos += 1
            if c < 0x80:  # most deltas fit in one byte
                tick += c
            else:
                v = c & 0x7F
                for _ in range(3):
                    if pos >= end:
                        raise FormatError("Evento MIDI truncado")
                    c = buf[pos]
                    pos += 1
                    v = (v << 7) | (c & 0x7F)
                    if not c & 0x80:
                        break
                else:
                    raise FormatError("Inteiro MIDI de tamanho variável inválido")
                tick += v
            if tick > (1 << 40):
                raise FormatError("Tick MIDI fora do limite")
            if pos >= end:
                raise FormatError("Evento MIDI truncado")
            b = buf[pos]
            pos += 1
            status, first = b, -1
            if b < 0x80:
                if not running:
                    raise FormatError("MIDI sem running status")
                status, first = running, b
            if status == 0xFF:
                t.pos = pos
                typ = t.byte()
                body = t.take(t.vlq())
                pos = t.pos
                if typ == 3:
                    name = _text(body).strip()
                elif 1 <= typ <= 15:
                    txt = _text(body)
                    texts.append(txt)
                    if txt in ("[ENHANCED_OPENS]", "ENHANCED_OPENS"):
                        opens = True
                if typ == 0x51:
                    if len(body) != 3:
                        raise FormatError("Tempo MIDI inválido")
                    us = int.from_bytes(body, "big")
                    if not us:
                        raise FormatError("Tempo MIDI zero")
                    tempos.append((tick, 60_000_000 / us))
                if typ == 0x2F:
                    break
                continue
            if status in (0xF0, 0xF7):
                t.pos = pos
                t.take(t.vlq())
                pos = t.pos
                continue
            if status >= 0xF0:
                raise FormatError("Evento de sistema MIDI não suportado pelo Switch Hero")
            running = status
            if first >= 0:
                a = first
            elif pos < end:
                a = buf[pos]
                pos += 1
            else:
                raise FormatError("Evento MIDI truncado")
            kind = status >> 4
            if kind in (0xC, 0xD):
                v = 0
            elif pos < end:
                v = buf[pos]
                pos += 1
            else:
                raise FormatError("Evento MIDI truncado")
            if a > 127 or v > 127:
                raise FormatError("Byte de dados MIDI inválido")
            key = ((status & 15) << 8) | a
            if kind == 9 and v:
                if key in active:  # the game throws here, whatever the track
                    raise FormatError(
                        f"Note-on MIDI sobreposto (trilha {name or '?'}) — o Switch Hero rejeita o chart"
                    )
                active[key] = tick
            elif kind == 8 or (kind == 9 and not v):
                start = active.pop(key, None)
                if start is not None:
                    e = pitches.setdefault(a, [0, 0])
                    e[0] += 1
                    if tick > e[1]:
                        e[1] = tick
        upper = name.upper()
        if name == "PART VOCALS":
            s.vocals_track = True
            s.lyric_count += sum(1 for x in texts if x and not x.startswith("["))
            continue
        if name == "EVENTS":
            for x in texts:
                tl = x.strip().strip("[]").lower()
                if tl.startswith(("section ", "section_", "prc_")):
                    s.section_count += 1
            continue
        if upper in _OTHER:
            other.add(_OTHER[upper])
        inst = TRACKS.get(name)
        if inst is None:
            continue
        # The game throws on unclosed notes only for instrument tracks it reads.
        if active:
            raise FormatError(f"Notas MIDI não fechadas em {name} — o Switch Hero rejeita o chart")
        if 116 in pitches or 103 in pitches:
            s.star_power = True
        if 116 in pitches and 103 in pitches:
            s.solos = True
        for d in range(4):
            base = 60 + d * 12
            lanes = range(base - 1, base + 5) if opens else range(base, base + 5)
            n = sum(pitches.get(p, [0])[0] for p in lanes)
            if n:
                s.notes.setdefault(inst, {})[d] = s.notes.get(inst, {}).get(d, 0) + n
                last_tick = max([last_tick] + [pitches[p][1] for p in lanes if p in pitches])
    s.tempo_count = len(tempos)
    s.other_tracks = sorted(other)
    s.tempo = TempoMap.build(s.resolution, tempos)
    s.length_seconds = s.tempo.seconds(last_tick)
    if not s.playable:
        s.warnings.append("Nenhuma trilha de 5 trastes com notas")
    return s


def read_midi(path: str | Path) -> ChartSummary:
    p = Path(path)
    if p.stat().st_size > MAX_FILE_BYTES:
        raise FormatError("MIDI maior que 64 MiB — o Switch Hero rejeita")
    with open(p, "rb") as f:
        return parse_midi_bytes(f.read())
