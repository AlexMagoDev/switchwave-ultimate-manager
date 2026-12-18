"""Incremental export: compare the PC library with the destination, show the plan, then copy only what
is new or changed. Nothing on the destination is ever deleted; files of the game outside the songs
folder are never named. Overwritten files are first copied to a backup folder on the PC."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Callable

from ..core.paths import format_size
from ..install.installer import BLOCKED_EXT
from .targets import OLD, PART, ExportError, ExportInterrupted

SKIP_NAMES = {"desktop.ini", "thumbs.db", ".ds_store"}
CHART_NAMES = ("notes.chart", "notes.mid")
BACKUP_MAX = 64 * 1024 * 1024  # charts, song.ini, covers; large audio/video are the PC's own files anyway
SPACE_MARGIN = 64 * 1024 * 1024


@dataclass
class FileOp:
    rel: str
    local: Path
    size: int
    action: str  # new | update
    old_size: int = 0


@dataclass
class SongPlan:
    rel_dir: str
    name: str
    status: str = "igual"  # nova | atualizar | igual | erro
    files: list[FileOp] = field(default_factory=list)
    error: str = ""

    @property
    def bytes(self) -> int:
        return sum(f.size for f in self.files)


@dataclass
class ExportPlan:
    target: str
    songs: list[SongPlan] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    free: int | None = None
    error: str = ""

    def count(self, status: str) -> int:
        return sum(1 for s in self.songs if s.status == status)

    @property
    def total_bytes(self) -> int:
        return sum(s.bytes for s in self.songs)

    @property
    def growth(self) -> int:
        return sum(f.size - f.old_size for s in self.songs for f in s.files)

    @property
    def file_count(self) -> int:
        return sum(len(s.files) for s in self.songs)

    def summary(self) -> str:
        s = (f"{self.count('nova')} músicas novas, {self.count('atualizar')} para atualizar, "
             f"{self.count('igual')} já iguais no destino")
        if self.count("erro"):
            s += f", {self.count('erro')} com problema"
        s += f". {self.file_count} arquivos, {format_size(self.total_bytes)} a copiar"
        if self.free is not None:
            s += f"; espaço livre no destino: {format_size(self.free)}"
        return s + "."


def song_files(folder: Path) -> list[Path]:
    out = []
    for p in sorted(folder.iterdir(), key=lambda x: x.name.lower()):
        n = p.name.lower()
        if not p.is_file() or p.is_symlink() or n.startswith(".") or n in SKIP_NAMES:
            continue
        if p.suffix.lower() in BLOCKED_EXT:
            continue
        out.append(p)
    # the chart goes last: a new song copied halfway has no chart yet, so the game simply does not list it
    return sorted(out, key=lambda p: (p.name.lower() in CHART_NAMES, p.name.lower()))


def plan_export(target, songs: list[dict], library_root: str, progress: Callable[[int, int], None] | None = None,
                cancel: Callable[[], bool] | None = None) -> ExportPlan:
    plan = ExportPlan(target.desc, free=target.free_space())
    root = Path(library_root)
    parents: dict[str, dict | None] = {}
    for i, s in enumerate(songs):
        if cancel and cancel():
            plan.error = "Cancelado"
            break
        if progress:
            progress(i, len(songs))
        folder = Path(s["folder"])
        try:
            rel_dir = folder.relative_to(root).as_posix()
        except ValueError:
            rel_dir = ""
        sp = SongPlan(rel_dir, s.get("name") or s.get("folder_name") or folder.name)
        plan.songs.append(sp)
        if not rel_dir or rel_dir == ".":
            sp.status, sp.error = "erro", "Fora da biblioteca"
            continue
        try:
            local = song_files(folder)
        except OSError as e:
            sp.status, sp.error = "erro", f"Não consegui ler a pasta no PC: {e}"
            continue
        parent = str(PurePosixPath(rel_dir).parent)
        parent = "" if parent == "." else parent
        if parent not in parents:
            parents[parent] = target.listdir(parent)
        listing = parents[parent]
        here = listing.get(PurePosixPath(rel_dir).name.lower()) if listing is not None else None
        if here is not None and not here.is_dir:
            sp.status, sp.error = "erro", "No destino existe um arquivo com o nome desta pasta"
            continue
        remote = target.listdir(rel_dir) if here is not None else None
        for f in local:
            st = f.stat()
            r = remote.get(f.name.lower()) if remote else None
            rel = f"{rel_dir}/{r.name if r else f.name}"
            if r is None:
                sp.files.append(FileOp(rel, f, st.st_size, "new"))
            elif r.is_dir:
                sp.status, sp.error = "erro", f"No destino, {f.name} é uma pasta"
                break
            elif r.size != st.st_size or st.st_mtime > r.mtime + target.tolerance:
                sp.files.append(FileOp(rel, f, st.st_size, "update", r.size))
        if sp.status == "erro":
            sp.files = []
            continue
        sp.status = "nova" if remote is None else "atualizar" if sp.files else "igual"
    if progress:
        progress(len(songs), len(songs))
    if plan.free is not None and plan.growth > plan.free - SPACE_MARGIN:
        plan.error = (f"Falta espaço no destino: precisa de {format_size(plan.growth)} e há "
                      f"{format_size(plan.free)} livres (deixo {format_size(SPACE_MARGIN)} de folga)")
    return plan


@dataclass
class ExportResult:
    copied: int = 0
    bytes: int = 0
    songs_done: list[str] = field(default_factory=list)
    failed: dict[str, str] = field(default_factory=dict)
    backups: int = 0
    backup_dir: str = ""
    interrupted: str = ""
    cancelled: bool = False
    started: float = field(default_factory=time.time)
    finished: float = 0.0


def run_export(target, plan: ExportPlan, backup_dir: Path | None,
               progress: Callable[[int, int, str], None] | None = None,
               cancel: Callable[[], bool] | None = None) -> ExportResult:
    res = ExportResult(backup_dir=str(backup_dir or ""))
    total = plan.total_bytes
    done = 0

    def moved(n: int) -> None:
        nonlocal done
        done += n
        res.bytes += n

    todo = [s for s in plan.songs if s.files and s.status in ("nova", "atualizar")]
    for s in todo:
        if cancel and cancel():
            res.cancelled = True
            break
        if progress:
            progress(done, total, s.name)
        try:
            target.makedirs(s.rel_dir)
            for op in s.files:
                if cancel and cancel():
                    raise ExportError("Cancelado")
                if op.action == "update" and backup_dir and op.old_size <= BACKUP_MAX:
                    try:
                        data = target.get(op.rel)
                        dest = backup_dir / op.rel
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        dest.write_bytes(data)
                        res.backups += 1
                    except ExportInterrupted:
                        raise
                    except Exception as e:  # noqa: BLE001 - backup failure stops this song, not the export
                        raise ExportError(f"Não consegui guardar a cópia de segurança de {op.rel}: {e}")
                target.put(op.local, op.rel, moved, cancel)
                res.copied += 1
                if progress:
                    progress(done, total, s.name)
            res.songs_done.append(s.name)
        except ExportInterrupted as e:
            res.interrupted = str(e)
            break
        except ExportError as e:
            if str(e) == "Cancelado":
                res.cancelled = True
                break
            res.failed[s.name] = str(e)
        except OSError as e:
            res.failed[s.name] = f"Erro ao ler no PC: {e}"
    res.finished = time.time()
    return res


def export_report(plan: ExportPlan, res: ExportResult, simulated: bool = False) -> str:
    t = time.strftime("%d/%m/%Y %H:%M", time.localtime(res.started))
    lines = [f"Exportação — {t}", f"Destino: {plan.target}", "", "Comparação: " + plan.summary()]
    if simulated:
        lines += ["", "Modo de simulação: nada foi copiado."]
    else:
        mins = max(0, int(res.finished - res.started))
        lines += ["", f"Copiados: {res.copied} arquivos ({format_size(res.bytes)}) de {len(res.songs_done)} músicas, "
                      f"em {mins // 60} min {mins % 60} s."]
        if res.backups:
            lines.append(f"Arquivos substituídos no destino: {res.backups}, com cópia de segurança em {res.backup_dir}")
        if res.interrupted:
            lines += ["", "INTERROMPIDA: " + res.interrupted]
        if res.cancelled:
            lines += ["", "Cancelada por você. O que já foi copiado está completo; rode de novo para continuar."]
    if res.failed:
        lines += ["", "Com falha (as outras seguiram):"] + [f"  - {k}: {v}" for k, v in res.failed.items()]
    errs = [s for s in plan.songs if s.status == "erro"]
    if errs:
        lines += ["", "Não exportadas:"] + [f"  - {s.name}: {s.error}" for s in errs]
    lines += ["", "Nada foi apagado no destino. Configurações, pontuações e progresso do jogo ficam fora da pasta "
                  "songs e não foram tocados. Nomes de pasta iguais aos do PC: as pontuações continuam valendo."]
    return "\n".join(lines)


__all__ = ["ExportPlan", "ExportResult", "FileOp", "SongPlan", "export_report", "plan_export", "run_export",
           "song_files", "PART", "OLD"]
