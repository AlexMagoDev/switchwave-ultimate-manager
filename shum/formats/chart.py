""".chart reader mirroring Switch Hero 0.4 `parseChart` (src/song.cpp)."""

from __future__ import annotations

from pathlib import Path

from . import MAX_FILE_BYTES, FormatError, decode_text
from .summary import ChartSummary
from .tempo import TempoMap

_DIFFS = ("Easy", "Medium", "Hard", "Expert")
_INST = {
    "Single": "Guitar",
    "DoubleBass": "Bass",
    "SingleBass": "Bass",
    "DoubleRhythm": "Rhythm",
    "DoubleGuitar": "Co-op",
    "Keyboard": "Keys",
}
_OTHER = ("Drums", "Vocals", "GHLGuitar", "GHLBass", "GHLRhythm", "GHLCoop")


def _unquote(v: str) -> str:
    v = v.strip()
    return v[1:-1] if len(v) >= 2 and v[0] == '"' and v[-1] == '"' else v


def _int(s: str) -> int:
    try:
        n = int(s)
    except ValueError:
        raise FormatError(f"Número inválido no chart: {s!r}") from None
    if n < 0 or n > (1 << 40):
        raise FormatError(f"Número inválido no chart: {s!r}")
    return n


def track_of(section: str) -> tuple[str, int] | None:
    for d, name in enumerate(_DIFFS):
        if section.startswith(name):
            inst = _INST.get(section[len(name):])
            if inst:
                return inst, d
    return None


def parse_chart_text(text: str) -> ChartSummary:
    s = ChartSummary(kind="chart")
    section = ""
    has_res = False
    tempos: list[tuple[int, float]] = []
    last_tick = 0
    other: set[str] = set()
    for line_no, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line in "{}" or line.startswith("//"):
            continue
        if line[0] == "[" and line[-1] == "]":
            section = line[1:-1]
            continue
        if "=" not in line:
            raise FormatError(f"Linha malformada no .chart (linha {line_no}) — o Switch Hero rejeita o chart")
        k, v = (x.strip() for x in line.split("=", 1))
        if section == "Song":
            s.metadata[k.lower()] = _unquote(v)
            if k == "Resolution":
                res = _int(v)
                if res == 0 or res > 1_000_000:
                    raise FormatError("Resolution inválida no .chart")
                s.resolution, has_res = res, True
            continue
        if section == "Events":
            parts = v.split(None, 1)
            if parts and parts[0] == "E" and len(parts) > 1:
                t = _unquote(parts[1]).lower()
                if t.startswith("lyric "):
                    s.lyric_count += 1
                elif t.startswith("section ") or t.startswith("prc_"):
                    s.section_count += 1
            continue
        if section == "SyncTrack":
            parts = v.split()
            if parts and parts[0] == "B" and len(parts) > 1:
                try:
                    bpm = float(parts[1]) / 1000
                except ValueError:
                    raise FormatError("BPM inválido no .chart") from None
                if bpm <= 0:
                    raise FormatError("BPM inválido no .chart")
                tempos.append((_int(k), bpm))
            continue
        tr = track_of(section)
        if tr is None:
            for o in _OTHER:
                if section.endswith(o) and any(section.startswith(d) for d in _DIFFS):
                    other.add("Bateria" if o == "Drums" else "Vocais" if o == "Vocals" else "Guitarra 6 trastes")
            continue
        tick = _int(k)
        parts = v.split()
        if not parts:
            continue
        if parts[0] == "N" and len(parts) >= 3:
            lane, length = _int(parts[1]), _int(parts[2])
            if lane <= 4 or lane == 7:
                inst, d = tr
                s.notes.setdefault(inst, {}).setdefault(d, 0)
                s.notes[inst][d] += 1
                last_tick = max(last_tick, tick + length)
        elif parts[0] == "S" and len(parts) >= 2 and parts[1] == "2":
            s.star_power = True
        elif parts[0] == "E" and len(parts) >= 2 and parts[1] == "solo":
            s.solos = True
    if not has_res:
        raise FormatError(".chart sem 'Resolution' na seção [Song] — o Switch Hero rejeita")
    s.tempo_count = len(tempos)
    s.other_tracks = sorted(other)
    try:
        s.tempo = TempoMap.build(s.resolution, tempos)
        s.length_seconds = s.tempo.seconds(last_tick)
    except ValueError as e:
        raise FormatError(str(e)) from None
    if not s.playable:
        s.warnings.append("Nenhuma trilha de 5 trastes com notas")
    return s


def read_chart(path: str | Path) -> ChartSummary:
    p = Path(path)
    if p.stat().st_size > MAX_FILE_BYTES:
        raise FormatError("Chart maior que 64 MiB — o Switch Hero rejeita")
    with open(p, "rb") as f:
        text, _ = decode_text(f.read())
    return parse_chart_text(text)
