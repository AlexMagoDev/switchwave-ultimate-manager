"""Bass and keys for an AI chart (optional, asked by the user on 2026-12-04).

chartgen writes only the guitar (`*Single`). Its default separator (BS-RoFormer SW) also gives a bass and a
piano stem, so for each of them:
  1. chartgen's own Python separates the song again (instant when chartgen kept the separation in its cache)
     and writes the stem as a WAV in OUR temporary folder; it also says how much of the song the stem plays.
     A stem that is almost silent (the song has no bass or no piano) is skipped.
  2. chartgen runs on that WAV (fast mode, no lyrics): a full guitar-style chart of the stem.
  3. Its notes are moved into the main notes.chart as `*DoubleBass` / `*Keyboard`
     (Switch Hero: DoubleBass→Bass, Keyboard→Keys, src/song.cpp). The stem chart has its own tempo map, so
     every tick goes tick → seconds (stem's SyncTrack) → tick (main SyncTrack).
Only notes are added (a few KB); the stem audio never goes into the song folder and the temporary folder is
deleted. Each extra instrument is one more chartgen run, so it takes clearly longer.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Callable

from ..i18n import tr

# stem -> .chart section. Switch Hero (src/song.cpp) and Clone Hero read the same names: DoubleBass→Bass,
# Keyboard→Keys, DoubleRhythm→Rhythm, DoubleGuitar→Co-op (COMPATIBILITY.md). The games have no 5-fret "vocals"
# part, so the singer's melody played on buttons (as in Fortnite Festival) goes to Rhythm.
PARTS = {"bass": "DoubleBass", "piano": "Keyboard", "vocals": "DoubleRhythm", "guitar": "DoubleGuitar"}
NAMES_PT = {"bass": "baixo", "piano": "teclado", "vocals": "voz", "guitar": "guitarra separada"}
INI_DIFF = {"bass": "diff_bass", "piano": "diff_keys", "vocals": "diff_rhythm", "guitar": "diff_guitar_coop"}
MIN_SHARE = 0.15  # the stem must be audible in at least this share of the song
DIFFS = ("Easy", "Medium", "Hard", "Expert")

# Runs inside chartgen's own environment (its separator, numpy and soundfile). argv: audio, output folder.
STEM_SCRIPT = r"""
import json, sys
import numpy as np
import soundfile as sf
from chartgen import stems
audio, out = sys.argv[1], sys.argv[2]
st = stems.separate(audio, backend="sw") or {}
info = {}
mix = sum(np.abs(st[k]) for k in ("drums", "bass", "vocals", "guitar", "piano", "sw_other") if k in st)
for name in ("bass", "piano", "vocals", "guitar"):
    y = st.get(name)
    if y is None:
        continue
    hop = 2205
    n = len(y) // hop
    if not n:
        continue
    rms = np.sqrt((y[:n * hop].reshape(n, hop) ** 2).mean(axis=1))
    ref = np.sqrt((mix[:n * hop].reshape(n, hop) ** 2).mean(axis=1)).max() or 1.0
    info[name] = float((rms > 0.05 * ref).mean())
    sf.write(f"{out}/{name}.wav", y.astype("float32"), stems.SR)
print("SHUM_STEMS " + json.dumps(info))
"""


def _sections(text: str) -> dict[str, list[str]]:
    out, name, body = {}, None, None
    for line in text.splitlines():
        s = line.strip()
        m = re.fullmatch(r"\[(.+)\]", s)
        if m:
            name, body = m.group(1), None
        elif s == "{" and name:
            body = out.setdefault(name, [])
        elif s == "}":
            name, body = None, None
        elif body is not None and s:
            body.append(s)
    return out


def _resolution(sec: dict[str, list[str]]) -> int:
    for line in sec.get("Song", []):
        m = re.fullmatch(r"Resolution\s*=\s*(\d+)", line)
        if m:
            return int(m.group(1))
    return 192


def _tempos(sec: dict[str, list[str]]) -> list[tuple[int, int]]:
    out = []
    for line in sec.get("SyncTrack", []):
        m = re.fullmatch(r"(\d+)\s*=\s*B\s+(\d+)", line)
        if m:
            out.append((int(m.group(1)), int(m.group(2))))
    return sorted(out) or [(0, 120000)]


class TempoMap:
    def __init__(self, resolution: int, tempos: list[tuple[int, int]]):
        self.res = resolution
        self.points = []  # (tick, seconds at tick, bpm*1000)
        t, last_tick, last_bpm = 0.0, 0, tempos[0][1] if tempos[0][0] == 0 else 120000
        if tempos[0][0] != 0:
            self.points.append((0, 0.0, last_bpm))
        for tick, bpm in tempos:
            t += (tick - last_tick) * 60000.0 / (last_bpm * self.res)
            self.points.append((tick, t, bpm))
            last_tick, last_bpm = tick, bpm

    def seconds(self, tick: int) -> float:
        p = max((p for p in self.points if p[0] <= tick), key=lambda p: p[0])
        return p[1] + (tick - p[0]) * 60000.0 / (p[2] * self.res)

    def tick(self, seconds: float) -> int:
        p = max((p for p in self.points if p[1] <= seconds), key=lambda p: p[1], default=self.points[0])
        return max(0, round(p[0] + (seconds - p[1]) * p[2] * self.res / 60000.0))


def merge_part(main_chart: Path, part_chart: Path, part: str) -> int:
    """Copies the guitar notes of part_chart into main_chart as `<Diff><part>`; returns how many notes."""
    main_text = main_chart.read_text(encoding="utf-8-sig")
    main, other = _sections(main_text), _sections(part_chart.read_text(encoding="utf-8-sig"))
    src = TempoMap(_resolution(other), _tempos(other))
    dst = TempoMap(_resolution(main), _tempos(main))

    def move(tick: int) -> int:
        return dst.tick(src.seconds(tick))

    blocks, count = [], 0
    for diff in DIFFS:
        lines = []
        for line in other.get(f"{diff}Single", []):
            m = re.fullmatch(r"(\d+)\s*=\s*([NS])\s+(\d+)\s+(\d+)", line)
            if not m:
                continue  # events (solo markers) are left out
            tick, kind, val, length = int(m.group(1)), m.group(2), m.group(3), int(m.group(4))
            new = move(tick)
            new_len = move(tick + length) - new if length else 0
            lines.append((new, kind, val, max(0, new_len)))
            count += kind == "N"
        if lines:
            body = "\n".join(f"  {t} = {k} {v} {n}" for t, k, v, n in sorted(lines, key=lambda x: (x[0], x[1], x[2])))
            blocks.append(f"[{diff}{part}]\n{{\n{body}\n}}\n")
    if blocks:
        drop = [n for n in main if n.endswith(part)]  # a second run replaces, never duplicates
        text = main_text
        for n in drop:
            text = re.sub(r"\[" + re.escape(n) + r"\]\s*\{[^}]*\}\s*", "", text)
        main_chart.write_text(text.rstrip() + "\n" + "".join(blocks), encoding="utf-8")
    return count


def _set_ini(song_dir: Path, keys: dict[str, str]) -> None:
    ini = song_dir / "song.ini"
    if not ini.is_file():
        return
    lines = ini.read_text(encoding="utf-8-sig").splitlines()
    have = {ln.split("=", 1)[0].strip().lower(): i for i, ln in enumerate(lines) if "=" in ln}
    for k, v in keys.items():
        if k in have:
            lines[have[k]] = f"{k} = {v}"
        else:
            lines.append(f"{k} = {v}")
    ini.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _separate(cg, audio: Path, work: Path, cpu_only: bool, economy: bool, cancel) -> tuple[int, str]:
    """Runs STEM_SCRIPT with chartgen's Python; Cancelar stops it."""
    import time

    from .chartgen import BELOW_NORMAL, NO_WINDOW, ChartgenError, _kill_tree

    script = work / "shum_stems.py"
    script.write_text(STEM_SCRIPT, encoding="utf-8")
    python = cg.python_amd if cg.python_amd and not cpu_only else cg.python
    from .chartgen import gpu_env

    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONPATH=str(cg.folder))
    env.update(gpu_env(python == cg.python_amd and not cpu_only))
    if cpu_only:
        env["CUDA_VISIBLE_DEVICES"] = env["HIP_VISIBLE_DEVICES"] = ""
    with tempfile.TemporaryFile() as outf:
        proc = subprocess.Popen([python, str(script), str(audio), str(work)], cwd=cg.folder, env=env, stdout=outf,
                                stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                creationflags=NO_WINDOW | BELOW_NORMAL)
        start = time.monotonic()
        while proc.poll() is None:
            if (cancel and cancel()) or time.monotonic() - start > 40 * 60:
                _kill_tree(proc)
                raise ChartgenError("Cancelado" if cancel and cancel() else
                                    "A separação passou de 40 min e foi interrompida")
            time.sleep(0.5)
        outf.seek(0)
        return proc.returncode, outf.read().decode("utf-8", "replace")


def add_parts(cg, song_dir: Path, name: str, artist: str, run_chartgen, cpu_only: bool = False,
              economy: bool = False, cancel: Callable[[], bool] | None = None,
              temp: str | None = None, which: tuple[str, ...] = ("bass", "piano")) -> list[str]:
    """Adds bass and keys to the chart chartgen wrote in song_dir (a temporary folder, before installing).
    Returns notes for the user ("baixo: 812 notas", "teclado: a música quase não tem")."""
    from .chartgen import AUDIO_EXT, ChartgenError

    chart = song_dir / "notes.chart"
    audio = next((p for p in sorted(song_dir.iterdir())
                  if p.stem.lower() == "song" and p.suffix.lower() in AUDIO_EXT), None)  # not song.ini
    if not chart.is_file() or audio is None:
        return ["baixo e teclado: a chart da guitarra não tem o formato esperado"]
    notes: list[str] = []
    work = Path(tempfile.mkdtemp(prefix="shum-parts-", dir=temp))
    try:
        code, out_text = _separate(cg, audio, work, cpu_only, economy, cancel)
        line = next((ln for ln in out_text.splitlines() if ln.startswith("SHUM_STEMS ")), "")
        if code != 0 or not line:
            return ["baixo e teclado: o chartgen não conseguiu separar os instrumentos"]
        shares = json.loads(line.split(" ", 1)[1])
        diff = ""
        ini = (song_dir / "song.ini").read_text(encoding="utf-8-sig") if (song_dir / "song.ini").is_file() else ""
        m = re.search(r"^diff_guitar\s*=\s*(-?\d+)", ini, re.M)
        if m:
            diff = m.group(1)
        for stem, part in PARTS.items():
            if stem not in which:
                continue
            if cancel and cancel():
                raise ChartgenError("Cancelado")
            wav = work / f"{stem}.wav"
            share = shares.get(stem, 0.0)
            if not wav.is_file() or share < MIN_SHARE:
                notes.append(tr("{0}: a música quase não tem, não foi gerado").format(tr(NAMES_PT[stem])))
                continue
            out = work / f"out-{stem}"
            out.mkdir()
            try:
                part_dir = run_chartgen(cg, wav, out, name, artist, cpu_only=cpu_only, economy=economy, fast=True,
                                        lyrics=False, cancel=cancel)
                n = merge_part(chart, part_dir / "notes.chart", part)
            except ChartgenError as e:
                if "Cancelado" in str(e):
                    raise
                notes.append(tr("{0}: não deu certo ({1})").format(tr(NAMES_PT[stem]), e))
                continue
            if n:
                notes.append(tr("{0}: {1} notas").format(tr(NAMES_PT[stem]), n))
                if diff:
                    _set_ini(song_dir, {INI_DIFF[stem]: diff})
            else:
                notes.append(tr("{0}: nenhuma nota").format(tr(NAMES_PT[stem])))
    finally:
        import shutil

        shutil.rmtree(work, ignore_errors=True)  # the stems never stay on disk
    return notes


def add_parts_to_song(cg, journal, root: str, folder: str, name: str, artist: str, run_chartgen,
                      which: tuple[str, ...], cpu_only: bool = False, economy: bool = False,
                      cancel: Callable[[], bool] | None = None, temp: str | None = None) -> tuple[list[str], str]:
    """Gerar outros instrumentos: parts for a song already in the library. The work is done on a copy in a temporary
    folder; only notes.chart and song.ini change in the song's folder, through the journal (backed up, the History
    undoes it). Returns (notes for the user, batch id or "")."""
    import shutil

    from ..core.paths import ensure_inside
    from ..core.safewrite import file_sha1
    from .chartgen import AUDIO_EXT

    folder_p = Path(folder)
    ensure_inside(root, folder_p)
    chart = folder_p / "notes.chart"
    audio = next((p for p in sorted(folder_p.iterdir())
                  if p.stem.lower() == "song" and p.suffix.lower() in AUDIO_EXT), None)
    if not chart.is_file():
        return [tr("só funciona com charts .chart (esta música usa notes.mid)")], ""
    if audio is None:
        return [tr("precisa do arquivo song (a música inteira) na pasta; esta tem o áudio separado por instrumento")], ""
    have = set(re.findall(r"^\[(?:Easy|Medium|Hard|Expert)(\w+)\]", chart.read_text(encoding="utf-8-sig"), re.M))
    skip = [s for s in which if PARTS[s] in have or (s == "bass" and "SingleBass" in have)]
    which = tuple(s for s in which if s not in skip)  # a part the song has (made by people) never changes
    if not which:
        return [tr("{0}: a música já tem").format(tr(NAMES_PT[s])) for s in skip], ""
    stage = Path(tempfile.mkdtemp(prefix="shum-parts-song-", dir=temp))
    try:
        for p in (chart, audio, folder_p / "song.ini"):
            if p.is_file():
                shutil.copy2(p, stage / p.name)
        notes = [tr("{0}: a música já tem").format(tr(NAMES_PT[s])) for s in skip]
        notes += add_parts(cg, stage, name, artist, run_chartgen, cpu_only, economy, cancel, temp, which)
        changed = [n for n in ("notes.chart", "song.ini") if (stage / n).is_file() and (folder_p / n).is_file()
                   and (stage / n).read_bytes() != (folder_p / n).read_bytes()]
        if not changed:
            return notes, ""
        batch = journal.new_batch(f"Instrumentos com IA: {folder_p.name}", str(root))
        try:
            for n in changed:
                journal.write(root, folder_p / n, (stage / n).read_bytes(), batch, "instrumentos gerados com IA",
                              file_sha1(folder_p / n))
        except Exception:
            journal.restore_batch(batch)  # never half: the chart and its song.ini change together
            raise
        return notes, batch
    finally:
        shutil.rmtree(stage, ignore_errors=True)
