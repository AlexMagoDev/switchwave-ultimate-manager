"""song.ini edits: plan (preview, nothing written) then apply (through core.safewrite).

Only song.ini is touched. Unknown keys, comments, other sections and line order are kept.
When a song has no song.ini, one is created (the game reads it after the .chart, so its
values win, as in src/song.cpp).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ..core.safewrite import Journal, SafeWriteError, file_sha1, sha1
from ..formats.songini import ANIME_KEY, LAST_MARK, SongIni, with_anime, without_anime, without_mark
from ..matching.japanese import ORIGINAL_NAME_KEY, display_fields, to_ascii

EDITABLE = ("name", "artist", "album", "year", "genre", "charter")
LABELS_PT = {"name": "Título", "artist": "Artista", "album": "Álbum", "year": "Ano", "genre": "Gênero",
             "charter": "Charter", ORIGINAL_NAME_KEY: "Título original", "shum_original_artist": "Artista original",
             "shum_romaji_source": "Origem do romaji", ANIME_KEY: "Anime (ao lado do título)"}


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


def plan_ini_edit(folder: str | Path, changes: dict[str, str], note: str = "", keep_mark: bool = True) -> IniPlan:
    """Preview a song.ini change. Reads only. A chart at the end of the game's list stays there when its artist
    is edited (keep_mark)."""
    folder = Path(folder)
    path = _find_ini(folder)
    if path is None:
        ini, old_sha, old_vals = SongIni(lines=["[song]"], encoding="utf-8", newline="\r\n"), None, {}
        path = folder / "song.ini"
    else:
        data = path.read_bytes()
        ini, old_sha = SongIni.parse_bytes(data), sha1(data)
        old_vals = ini.values()
    if keep_mark and changes.get("artist") and old_vals.get("artist", "").startswith(LAST_MARK):
        changes = {**changes, "artist": LAST_MARK + without_mark(changes["artist"].strip())}
    anime = changes.get(ANIME_KEY)
    if anime is not None or ("name" in changes and old_vals.get(ANIME_KEY)):  # the title carries the anime's name
        anime = to_ascii(old_vals.get(ANIME_KEY, "") if anime is None else anime).strip()
        name = without_anime((changes.get("name") or old_vals.get("name", "")).strip(), old_vals)
        changes = {**changes, ANIME_KEY: anime, "name": with_anime(name, anime)}
        if not name:
            changes.pop("name")
    real = {k.lower(): v.strip() for k, v in changes.items()
            if v is not None and old_vals.get(k.lower(), "") != v.strip()}
    for k, v in real.items():
        if "\n" in v or "\r" in v:
            return IniPlan(str(folder), str(path), old_vals, real, old_sha, error=f"{k}: quebra de linha não é permitida")
        if k == ANIME_KEY and not v:
            ini.drop(k)  # taken out of the title: nothing of it stays in the file
        else:
            ini.set(k, v)
    return IniPlan(str(folder), str(path), old_vals, real, old_sha, ini.to_bytes() if real else b"", note)


def validator(plan: IniPlan):
    """New bytes must parse, carry the new values and keep every other key unchanged."""

    def check(data: bytes) -> None:
        vals = SongIni.parse_bytes(data).values()
        for k, v in plan.changes.items():
            if vals.get(k, "") != v:  # (an empty one may be out of the file)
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


GAME_TAG = ".switchwave-"


def _tell_game(journal: Journal, root: str, p: IniPlan, batch_id: str) -> None:
    """The game keeps a saved list and reads a chart's name and artist again only when the names of the files in its
    folder change (`src/library.cpp`, folderSignature). So a tiny file named after both texts goes in the folder:
    another text, another name. Undone with the rest of the batch."""
    vals = SongIni.parse_bytes(p.new_bytes).values()
    folder = Path(p.file).parent
    tag = folder / (GAME_TAG + sha1(f"{vals.get('name', '')}\n{vals.get('artist', '')}".encode("utf-8"))[:10])
    old = [f for f in folder.iterdir() if f.name.startswith(GAME_TAG) and f != tag]
    if not tag.exists():
        journal.write(root, tag, b"SwitchWave", batch_id, "aviso ao jogo: nome ou artista mudou", None)
    for f in old:
        journal.remove(root, f, batch_id, "aviso antigo ao jogo", file_sha1(f))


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
            if {"name", "artist"} & set(p.changes):
                _tell_game(journal, root, p, rep.batch_id)
        except (SafeWriteError, OSError) as e:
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


def is_last(song: dict) -> bool:
    """Is this chart already marked to stay at the end of the game's list by artist?"""
    return (song.get("ini_values") or {}).get("artist", "").startswith(LAST_MARK)


def plan_last(song: dict, on: bool, anime: str | None = None) -> IniPlan:
    """Send a chart to the end of the game's list by artist, or bring it back. Only texts change:
    the folder keeps its name, so the scores stay. On the way there a Japanese title also becomes readable in-game.
    anime: the name written after the title ("" takes it out, None leaves the title as it is)."""
    fix = plan_title_fix(song) if on else None
    changes = dict(fix.changes) if fix else {}
    real = without_mark(changes.get("artist") or (song.get("ini_values") or {}).get("artist", "") or song["artist"])
    changes["artist"] = LAST_MARK + real if on else real
    if anime is not None:
        changes.setdefault("name", song["name"])
        changes[ANIME_KEY] = anime
    return plan_ini_edit(song["folder"], changes, fix.note if fix else "", keep_mark=False)


def plan_anime_name(song: dict, anime: str) -> IniPlan:
    """Only the anime's name after the title."""
    return plan_ini_edit(song["folder"], {"name": song["name"], ANIME_KEY: anime})
