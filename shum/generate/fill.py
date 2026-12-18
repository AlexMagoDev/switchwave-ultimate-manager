"""Fill the missing difficulties of a song from its highest existing one (§11).

Nothing that exists is changed: in a .chart only new [HardSingle]-style sections are appended; in a
notes.mid only the instrument track gets new notes (other tracks keep their exact bytes). The result
is validated with our copy of the game's parser (same counts for every existing difficulty, new ones
present, no overlapping notes) and written through the journal together with song.ini markers:
  shum_generated_diffs = Guitar:EMH;Bass:E     (which difficulties were generated)
  shum_generated_by    = regras do chartgen (derivadas do Expert humano)
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

from ..core.safewrite import Journal, SafeWriteError
from ..formats import FormatError, decode_text
from ..formats.chart import _DIFFS, parse_chart_text, track_of
from ..formats.midi import TRACKS, parse_midi_bytes
from ..formats.summary import DIFF_LETTERS, DIFF_NAMES_PT, INSTRUMENTS
from .reduce import OPEN, derive

GEN_KEY = "shum_generated_diffs"
GEN_BY_KEY = "shum_generated_by"
GEN_BY = "regras do chartgen (derivadas da dificuldade mais alta, feita por pessoas)"


@dataclass
class FillPlan:
    folder: str
    kind: str = ""
    chart_file: str = ""
    new_bytes: bytes = b""
    old_sha1: str = ""
    generated: dict[str, str] = field(default_factory=dict)  # instrument -> letters generated
    counts: dict[str, dict[int, int]] = field(default_factory=dict)  # instrument -> {diff: notes}
    source: dict[str, int] = field(default_factory=dict)  # instrument -> difficulty used as base
    error: str = ""
    skipped: list[str] = field(default_factory=list)
    preview: dict = field(default_factory=dict)  # Guitar only: {"tempo", "res", diff index: notes}

    @property
    def label(self) -> str:
        return "; ".join(f"{inst}:{letters}" for inst, letters in self.generated.items())

    def describe(self) -> str:
        if self.error:
            return self.error
        parts = []
        for inst, letters in self.generated.items():
            names = ", ".join(DIFF_NAMES_PT[DIFF_LETTERS.index(x)] for x in letters)
            base = DIFF_NAMES_PT[self.source[inst]]
            parts.append(f"{inst}: {names} (a partir do {base})")
        return "Gerar " + "; ".join(parts) + (". " + " ".join(self.skipped) if self.skipped else "")


def _bpm(summary) -> float | None:
    t = summary.tempo
    if not t or not t.bpms:
        return None
    # weighted by time: the tempo the song spends most of its length in
    best: dict[float, float] = {}
    for i, b in enumerate(t.bpms):
        span = (t.secs[i + 1] - t.secs[i]) if i + 1 < len(t.secs) else max(1.0, summary.length_seconds - t.secs[i])
        best[round(b, 1)] = best.get(round(b, 1), 0) + span
    return max(best, key=best.get)


def _choose(summary, wanted: str = "EMHX") -> dict[str, tuple[int, list[int]]]:
    """instrument -> (base difficulty, [missing difficulties below it])."""
    out = {}
    for inst in INSTRUMENTS:
        d = summary.notes.get(inst, {})
        have = [i for i in range(4) if d.get(i, 0) > 0]
        if not have:
            continue
        top = max(have)
        missing = [i for i in range(top) if i not in have and DIFF_LETTERS[i] in wanted]
        if missing:
            out[inst] = (top, missing)
    return out


# ------------------------------------------------------------------ .chart

def _chart_sections(text: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    name = None
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("[") and line.endswith("]"):
            name = line[1:-1]
            sections.setdefault(name, [])
        elif name is not None and line not in ("{", "}", ""):
            sections[name].append(line)
    return sections


_N = re.compile(r"^(\d+)\s*=\s*N\s+(\d+)\s+(\d+)")
_S = re.compile(r"^(\d+)\s*=\s*S\s+2\s+(\d+)")


def _plan_chart(path: Path, plan: FillPlan, wanted: str) -> None:
    data = path.read_bytes()
    text, enc = decode_text(data)
    if enc.startswith("utf-16"):
        plan.error = "notes.chart em UTF-16 não é suportado para completar dificuldades"
        return
    summary = parse_chart_text(text)
    todo = _choose(summary, wanted)
    if not todo:
        plan.error = "Nenhuma dificuldade a completar (ou falta a mais alta: precisa gerar do áudio)"
        return
    sections = _chart_sections(text)
    by_track = {}
    for name in sections:
        tr = track_of(name)
        if tr:
            by_track[tr] = name
    nl = "\r\n" if "\r\n" in text else "\n"
    blocks = []
    bpm = _bpm(summary)
    for inst, (top, missing) in todo.items():
        src_name = by_track[(inst, top)]
        suffix = src_name[len(_DIFFS[top]):]
        notes, star = [], []
        for line in sections[src_name]:
            m = _N.match(line)
            if m:
                tick, lane, sus = int(m.group(1)), int(m.group(2)), int(m.group(3))
                if lane <= 4 or lane == OPEN:
                    notes.append((tick, lane, sus))
                continue
            m = _S.match(line)
            if m:
                star.append((int(m.group(1)), int(m.group(2))))
        tiers = derive(notes, top, missing, summary.resolution, bpm)
        if inst == "Guitar" or not plan.preview:
            plan.preview = {"inst": inst, "tempo": summary.tempo, "res": summary.resolution, top: notes, **tiers}
        letters = ""
        for d in sorted(tiers):
            if not tiers[d]:
                continue
            events = [(t, 0, f"{t} = N {lane} {sus}") for t, lane, sus in tiers[d]]
            events += [(t, 1, f"{t} = S 2 {length}") for t, length in star]
            events.sort(key=lambda e: (e[0], e[1]))
            name = _DIFFS[d] + suffix
            blocks.append(nl.join([f"[{name}]", "{"] + [f"  {e[2]}" for e in events] + ["}"]))
            letters += DIFF_LETTERS[d]
            plan.counts.setdefault(inst, {})[d] = len(tiers[d])
        if letters:
            plan.generated[inst] = "".join(sorted(letters, key=DIFF_LETTERS.index))
            plan.source[inst] = top
    if not blocks:
        plan.error = "As regras não produziram notas (chart vazio?)"
        return
    body = text.rstrip("\r\n") + nl + nl.join(blocks) + nl
    plan.new_bytes = (b"\xef\xbb\xbf" if enc == "utf-8-sig" else b"") + body.encode(
        "utf-8" if enc.startswith("utf-8") else "cp1252", errors="strict")


# ------------------------------------------------------------------ notes.mid

def _vlq(n: int) -> bytes:
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    return bytes(reversed(out))


def _read_vlq(b: bytes, i: int) -> tuple[int, int]:
    n = 0
    for _ in range(4):
        c = b[i]
        i += 1
        n = (n << 7) | (c & 0x7F)
        if not c & 0x80:
            return n, i
    raise FormatError("VLQ MIDI inválido")


def _chunks(data: bytes) -> list[tuple[bytes, int, int]]:
    """(type, start of payload, end of payload) for every chunk."""
    out, i = [], 0
    while i + 8 <= len(data):
        typ, ln = data[i:i + 4], int.from_bytes(data[i + 4:i + 8], "big")
        out.append((typ, i + 8, i + 8 + ln))
        i += 8 + ln
    return out


def _events(payload: bytes) -> list[tuple[int, bytes]]:
    """(absolute tick, event bytes with explicit status) — running status expanded."""
    ev, i, tick, running = [], 0, 0, 0
    while i < len(payload):
        d, i = _read_vlq(payload, i)
        tick += d
        b = payload[i]
        if b == 0xFF:
            ln, j = _read_vlq(payload, i + 2)
            ev.append((tick, payload[i:j + ln]))
            i = j + ln
            continue
        if b in (0xF0, 0xF7):
            ln, j = _read_vlq(payload, i + 1)
            ev.append((tick, payload[i:j + ln]))
            i = j + ln
            continue
        if b & 0x80:
            running, i = b, i + 1
        if not running:
            raise FormatError("MIDI sem running status")
        size = 1 if running >> 4 in (0xC, 0xD) else 2
        ev.append((tick, bytes([running]) + payload[i:i + size]))
        i += size
    return ev


def _encode(events: list[tuple[int, bytes]]) -> bytes:
    out, last = bytearray(), 0
    for tick, b in events:
        out += _vlq(tick - last) + b
        last = tick
    return bytes(out)


def _track_name(events) -> str:
    for _, b in events:
        if b[0] == 0xFF and b[1] == 3:
            _, j = _read_vlq(b, 2)
            return b[j:].decode("latin-1").strip()
    return ""


def _midi_notes(events, base: int, opens: bool) -> list[tuple[int, int, int]]:
    lanes = {base + k: k for k in range(5)}
    if opens:
        lanes[base - 1] = OPEN
    on: dict[int, int] = {}
    notes = []
    for tick, b in events:
        st = b[0] >> 4
        if st not in (8, 9) or len(b) < 3:
            continue
        pitch, vel = b[1], b[2]
        if pitch not in lanes:
            continue
        if st == 9 and vel:
            on[pitch] = tick
        else:
            start = on.pop(pitch, None)
            if start is not None:
                notes.append((start, lanes[pitch], tick - start))
    return sorted(notes)


def _plan_midi(path: Path, plan: FillPlan, wanted: str) -> None:
    data = path.read_bytes()
    summary = parse_midi_bytes(data)
    todo = _choose(summary, wanted)
    if not todo:
        plan.error = "Nenhuma dificuldade a completar (ou falta a mais alta: precisa gerar do áudio)"
        return
    res = summary.resolution
    bpm = _bpm(summary)
    chunks = _chunks(data)
    new_tracks: dict[int, bytes] = {}
    for ci, (typ, a, b) in enumerate(chunks):
        if typ != b"MTrk":
            continue
        events = _events(data[a:b])
        inst = TRACKS.get(_track_name(events))
        if inst not in todo or inst in plan.generated:
            continue
        top, missing = todo[inst]
        opens = any(e[1][:2] == b"\xff\x01" and b"ENHANCED_OPENS" in e[1] for e in events)
        notes = _midi_notes(events, 60 + 12 * top, opens)
        tiers = derive(notes, top, missing, res, bpm)
        if inst == "Guitar" or not plan.preview:
            plan.preview = {"inst": inst, "tempo": summary.tempo, "res": res, top: notes, **tiers}
        add: list[tuple[int, int, bytes]] = []
        letters = ""
        for d, tier in sorted(tiers.items()):
            if not tier:
                continue
            base = 60 + 12 * d
            mapped = []
            for t, lane, sus in tier:
                pitch = base - 1 if lane == OPEN and opens else base + (0 if lane == OPEN else lane)
                mapped.append((t, pitch, max(1, sus)))
            # remapping opens to green can put two notes on one pitch: keep one, trim overlaps
            uniq = {}
            for t, p, s in mapped:
                uniq[(t, p)] = max(s, uniq.get((t, p), 0))
            by_pitch: dict[int, list[tuple[int, int]]] = {}
            for (t, p), s in uniq.items():
                by_pitch.setdefault(p, []).append((t, s))
            for p, lst in by_pitch.items():
                lst.sort()
                for k, (t, s) in enumerate(lst):
                    end = t + s
                    if k + 1 < len(lst):
                        end = min(end, lst[k + 1][0])
                    end = max(end, t + 1) if k + 1 >= len(lst) or lst[k + 1][0] > t else t
                    add.append((t, 2, bytes([0x90, p, 100])))
                    add.append((end, 0, bytes([0x80, p, 0])))
            letters += DIFF_LETTERS[d]
            plan.counts.setdefault(inst, {})[d] = len(uniq)
        if not letters:
            continue
        end_tick = max(t for t, _ in events) if events else 0
        merged = [(t, 1, k, e) for k, (t, e) in enumerate(events) if e[:2] != b"\xff\x2f"]
        merged += [(t, g, 0, e) for t, g, e in add]
        merged.sort(key=lambda x: (x[0], x[1], x[2]))
        last = max([end_tick] + [t for t, _, _ in add])
        out_events = [(t, e) for t, _, _, e in merged] + [(last, b"\xff\x2f\x00")]
        new_tracks[ci] = _encode(out_events)
        plan.generated[inst] = letters
        plan.source[inst] = top
    if not new_tracks:
        plan.error = "As regras não produziram notas (trilha vazia?)"
        return
    out = bytearray(data[:chunks[0][1] - 8]) if chunks else bytearray()
    for ci, (typ, a, b) in enumerate(chunks):
        payload = new_tracks.get(ci, data[a:b])
        out += typ + len(payload).to_bytes(4, "big") + payload
    plan.new_bytes = bytes(out)


# ------------------------------------------------------------------ public

def chart_file(folder: Path) -> tuple[str, Path] | None:
    files = {p.name.lower(): p for p in folder.iterdir() if p.is_file()}
    if "notes.mid" in files:  # the game prefers notes.mid when both exist
        return "mid", files["notes.mid"]
    if "notes.chart" in files:
        return "chart", files["notes.chart"]
    return None


def plan_fill(folder: str | Path, wanted: str = "EMHX") -> FillPlan:
    folder = Path(folder)
    plan = FillPlan(str(folder))
    found = chart_file(folder)
    if not found:
        plan.error = "Pasta sem notes.chart ou notes.mid"
        return plan
    plan.kind, path = found
    plan.chart_file = str(path)
    plan.old_sha1 = hashlib.sha1(path.read_bytes()).hexdigest()
    try:
        (_plan_midi if plan.kind == "mid" else _plan_chart)(path, plan, wanted)
    except (FormatError, ValueError, IndexError, UnicodeError) as e:
        plan.error = f"Não consegui ler o chart: {e}"
        plan.new_bytes = b""
    return plan


def fill_validator(plan: FillPlan, old_notes: dict):
    def check(data: bytes) -> None:
        s = parse_midi_bytes(data) if plan.kind == "mid" else parse_chart_text(decode_text(data)[0])
        for inst, diffs in old_notes.items():
            for d, n in diffs.items():
                if s.notes.get(inst, {}).get(d) != n:
                    raise SafeWriteError("Uma dificuldade existente mudaria; nada foi gravado")
        for inst, letters in plan.generated.items():
            for x in letters:
                if not s.notes.get(inst, {}).get(DIFF_LETTERS.index(x)):
                    raise SafeWriteError("A dificuldade gerada não foi lida como esperado; nada foi gravado")
    return check


def merged_marker(old: str, plan: FillPlan) -> str:
    parts = {}
    for item in filter(None, (old or "").split(";")):
        inst, _, letters = item.partition(":")
        parts[inst.strip()] = letters.strip()
    for inst, letters in plan.generated.items():
        parts[inst] = "".join(x for x in DIFF_LETTERS if x in parts.get(inst, "") + letters)
    return ";".join(f"{k}:{v}" for k, v in parts.items())


def apply_fill(journal: Journal, root: str, plan: FillPlan, description: str, simulate: bool = False) -> str:
    from ..library.edit import plan_ini_edit, validator
    from ..formats.songini import SongIni

    if plan.error or not plan.new_bytes:
        raise SafeWriteError(plan.error or "Nada a gravar")
    if simulate:
        return ""
    old = Path(plan.chart_file).read_bytes()
    if hashlib.sha1(old).hexdigest() != plan.old_sha1:
        raise SafeWriteError("O chart mudou depois da prévia; refaça")
    old_notes = (parse_midi_bytes(old) if plan.kind == "mid" else parse_chart_text(decode_text(old)[0])).notes
    folder = Path(plan.folder)
    ini_path = next((p for p in folder.iterdir() if p.name.lower() == "song.ini"), None)
    old_marker = SongIni.read(ini_path).values().get(GEN_KEY, "") if ini_path else ""
    ini = plan_ini_edit(folder, {GEN_KEY: merged_marker(old_marker, plan), GEN_BY_KEY: GEN_BY})
    bid = journal.new_batch(description, root)
    try:
        journal.write(root, plan.chart_file, plan.new_bytes, bid, f"dificuldades geradas: {plan.label}",
                      plan.old_sha1, fill_validator(plan, old_notes))
        if not ini.error and ini.changes:
            journal.write(root, ini.file, ini.new_bytes, bid, "song.ini: marca de dificuldades geradas",
                          ini.old_sha1, validator(ini))
    except (SafeWriteError, OSError):
        journal.restore_batch(bid)
        raise
    return bid
