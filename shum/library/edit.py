"""song.ini edits: plan (preview, nothing written) then apply (through core.safewrite).

Only song.ini is touched. Unknown keys, comments, other sections and line order are kept.
When a song has no song.ini, one is created (the game reads it after the .chart, so its
values win, as in src/song.cpp).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ..core.safewrite import Journal, SafeWriteError, sha1
from ..formats.songini import SongIni
from ..matching.japanese import ORIGINAL_NAME_KEY, display_fields

EDITABLE = ("name", "artist", "album", "year", "genre", "charter")
LABELS_PT = {"name": "Título", "artist": "Artista", "album": "Álbum", "year": "Ano", "genre": "Gênero",
             "charter": "Charter", ORIGINAL_NAME_KEY: "Título original", "shum_original_artist": "Artista original",
             "shum_romaji_source": "Origem do romaji"}


@dataclass
class IniPlan:
    folder: str
    file: str
    old_values: dict[str, str]
    changes: dict[str, str]  # key -> new value (only keys that actually change)
    old_sha1: str | None  # None: song.ini will be created
    new_bytes: bytes = b""
    note: str = ""  # e.g. "romaji automático: revise"
    error: str = ""

    @property
    def song_label(self) -> str:
        return Path(self.folder).name


def _find_ini(folder: Path) -> Path | None:
    for p in folder.iterdir():
        if p.name.lower() == "song.ini" and p.is_file():
            return p
    return None


def plan_ini_edit(folder: str | Path, changes: dict[str, str], note: str = "") -> IniPlan:
    """Preview a song.ini change. Reads only."""
    folder = Path(folder)
    path = _find_ini(folder)
    if path is None:
        ini, old_sha, old_vals = SongIni(lines=["[song]"], encoding="utf-8", newline="\r\n"), None, {}
        path = folder / "song.ini"
    else:
        data = path.read_bytes()
        ini, old_sha = SongIni.parse_bytes(data), sha1(data)
        old_vals = ini.values()
    real = {k.lower(): v.strip() for k, v in changes.items()
            if v is not None and old_vals.get(k.lower(), "") != v.strip()}
    for k, v in real.items():
        if "\n" in v or "\r" in v:
            return IniPlan(str(folder), str(path), old_vals, real, old_sha, error=f"{k}: quebra de linha não é permitida")
        ini.set(k, v)
    return IniPlan(str(folder), str(path), old_vals, real, old_sha, ini.to_bytes() if real else b"", note)


def validator(plan: IniPlan):
    """New bytes must parse, carry the new values and keep every other key unchanged."""

    def check(data: bytes) -> None:
        vals = SongIni.parse_bytes(data).values()
        for k, v in plan.changes.items():
            if vals.get(k) != v:
                raise ValueError(f"campo {k} não ficou como esperado")
        for k, v in plan.old_values.items():
            if k not in plan.changes and vals.get(k) != v:
                raise ValueError(f"campo {k} seria perdido")

    return check


@dataclass
class ApplyReport:
    batch_id: str = ""
    applied: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    simulated: bool = False


def apply_plans(journal: Journal, root: str, plans: list[IniPlan], description: str,
                simulate: bool = False) -> ApplyReport:
    """Apply each plan independently: one failure never stops the others."""
    rep = ApplyReport(simulated=simulate)
    todo = [p for p in plans if p.changes and not p.error]
    rep.skipped = [f"{p.song_label}: {p.error or 'nada a mudar'}" for p in plans if p not in todo]
    if simulate:
        rep.applied = [f"{p.song_label} (simulação: nada gravado)" for p in todo]
        return rep
    if not todo:
        return rep
    rep.batch_id = journal.new_batch(description, root)
    for p in todo:
        try:
            journal.write(root, p.file, p.new_bytes, rep.batch_id,
                          f"song.ini: {', '.join(p.changes)}", p.old_sha1, validator(p))
            rep.applied.append(p.song_label)
        except SafeWriteError as e:
            rep.failed.append(f"{p.song_label}: {e}")
            journal.mark_failed(rep.batch_id)
    return rep


def plan_title_fix(song: dict, official_name: str = "", official_artist: str = "", source: str = "") -> IniPlan | None:
    """Make a Japanese title readable in-game (romaji in name/artist, original kept).

    song: a catalog row (dict). Songs already fixed are left alone."""
    vals = dict(song.get("ini_values") or {})
    if vals.get(ORIGINAL_NAME_KEY) or vals.get("shum_original_artist"):
        return None
    name = song["name"] or song["folder_name"]
    ch = display_fields(name, song["artist"], official_name, official_artist, source)
    if not ch:
        return None
    note = "romaji automático: confira" if ch.get("shum_romaji_source") == "automatico" else ""
    return plan_ini_edit(song["folder"], ch, note)
