"""Repair a notes.mid that Switch Hero rejects because a note starts while the same channel/pitch is
still held ("Overlapping MIDI note-on for same channel/pitch", `src/song.cpp`).

Fix: a note-off is inserted right before the second note-on, at the same tick, so the first note ends
where the second starts. Nothing is removed: every note-on stays, other events keep their order, tracks
without the problem keep their exact bytes. A later note-off with nothing held is ignored by the game
(and by our parser), which is how the original end of the first note is dropped. Written through the
journal (backup, validation, undo)."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

from ..core.safewrite import Journal, SafeWriteError
from ..formats import FormatError
from ..formats.midi import parse_midi_bytes
from ..generate.fill import _chunks, _encode, _events, _track_name


@dataclass
class RepairPlan:
    folder: str
    file: str = ""
    new_bytes: bytes = b""
    old_sha1: str = ""
    fixed: dict[str, int] = field(default_factory=dict)  # track name -> note-offs inserted
    error: str = ""

    def describe(self) -> str:
        if self.error:
            return self.error
        parts = ", ".join(f"{t or 'sem nome'}: {n}" for t, n in self.fixed.items())
        return (f"Encerrar {sum(self.fixed.values())} nota(s) que começam antes da anterior terminar ({parts}). "
                "Nenhuma nota é removida; a nota anterior passa a terminar onde a seguinte começa.")


def _note_ons(events) -> int:
    return sum(1 for _, e in events if e[0] >> 4 == 9 and len(e) > 2 and e[2])


def _fix_track(events) -> tuple[list[tuple[int, bytes]], int]:
    active: set[int] = set()
    out: list[tuple[int, bytes]] = []
    added = 0
    for tick, e in events:
        st = e[0]
        if st < 0xF0:
            kind, ch = st >> 4, st & 15
            if kind == 9 and len(e) > 2 and e[2]:
                key = (ch << 8) | e[1]
                if key in active:
                    out.append((tick, bytes([0x80 | ch, e[1], 0])))
                    added += 1
                active.add(key)
            elif kind == 8 or (kind == 9 and len(e) > 2 and not e[2]):
                active.discard((ch << 8) | e[1])
        out.append((tick, e))
    return out, added


def plan_overlap_fix(folder: str | Path) -> RepairPlan:
    folder = Path(folder)
    plan = RepairPlan(str(folder))
    mid = next((p for p in folder.iterdir() if p.is_file() and p.name.lower() == "notes.mid"), None)
    if not mid:
        plan.error = "Esta música não tem notes.mid"
        return plan
    data = mid.read_bytes()
    plan.file, plan.old_sha1 = str(mid), hashlib.sha1(data).hexdigest()
    try:
        parse_midi_bytes(data)
        plan.error = "O notes.mid já é aceito pelo jogo; nada a consertar"
        return plan
    except FormatError as e:
        if "sobreposto" not in str(e):
            plan.error = f"Este problema não tem conserto automático: {e}"
            return plan
    chunks = _chunks(data)
    new: dict[int, bytes] = {}
    for ci, (typ, a, b) in enumerate(chunks):
        if typ != b"MTrk":
            continue
        events = _events(data[a:b])
        fixed, added = _fix_track(events)
        if added:
            new[ci] = _encode(fixed)
            plan.fixed[_track_name(events)] = added
    if not new:
        plan.error = "Não encontrei as notas sobrepostas"
        return plan
    out = bytearray(data[:chunks[0][1] - 8])
    for ci, (typ, a, b) in enumerate(chunks):
        payload = new.get(ci, data[a:b])
        out += typ + len(payload).to_bytes(4, "big") + payload
    plan.new_bytes = bytes(out)
    try:
        parse_midi_bytes(plan.new_bytes)
    except FormatError as e:
        plan.error, plan.new_bytes = f"Mesmo consertado, o jogo ainda rejeitaria: {e}", b""
    return plan


def repair_validator(plan: RepairPlan, old: bytes):
    old_ons = [_note_ons(_events(old[a:b])) for typ, a, b in _chunks(old) if typ == b"MTrk"]

    def check(data: bytes) -> None:
        try:
            parse_midi_bytes(data)
        except FormatError as e:
            raise SafeWriteError(f"O arquivo consertado não seria aceito: {e}")
        ons = [_note_ons(_events(data[a:b])) for typ, a, b in _chunks(data) if typ == b"MTrk"]
        if ons != old_ons:
            raise SafeWriteError("O conserto mudaria o número de notas; nada foi gravado")
    return check


def apply_overlap_fix(journal: Journal, root: str, plan: RepairPlan, simulate: bool = False) -> str:
    if plan.error or not plan.new_bytes:
        raise SafeWriteError(plan.error or "Nada a gravar")
    if simulate:
        return ""
    old = Path(plan.file).read_bytes()
    if hashlib.sha1(old).hexdigest() != plan.old_sha1:
        raise SafeWriteError("O arquivo mudou depois da prévia; refaça")
    bid = journal.new_batch(f"Consertar notas sobrepostas: {Path(plan.folder).name}", root)
    try:
        journal.write(root, plan.file, plan.new_bytes, bid, "notes.mid: notas sobrepostas encerradas",
                      plan.old_sha1, repair_validator(plan, old))
    except (SafeWriteError, OSError):
        journal.restore_batch(bid)
        raise
    return bid
