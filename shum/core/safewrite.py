"""The only way this program changes a file in the library.

Every write:
  1. is checked to stay strictly inside the authorised library folder (no symlinks);
  2. is refused if the file changed since the preview the user approved (hash check);
  3. backs the old file up outside the library and verifies the backup;
  4. writes to a temporary file in the same folder, validates it, then swaps it in
     atomically (os.replace), so an interruption leaves the old file or the new one,
     never half of one;
  5. is recorded in a journal (history.sqlite3) so it can be restored later.
Restoring goes through the same path, so a restore can itself be undone.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import sqlite3
import stat
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .card import clear_archive_bit
from .paths import UnsafePathError, ensure_inside

SPACE_MARGIN = 50 * 1024 * 1024


class SafeWriteError(Exception):
    """A write was refused or failed; the library file is unchanged. Message in Portuguese."""


def sha1(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


def file_sha1(path: str | os.PathLike) -> str:
    with open(path, "rb") as f:
        return sha1(f.read())


_SCHEMA = """
CREATE TABLE IF NOT EXISTS batches (
    id TEXT PRIMARY KEY, created REAL, description TEXT, root TEXT, kind TEXT,
    restores TEXT, count INTEGER DEFAULT 0, failed INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS changes (
    id INTEGER PRIMARY KEY, batch_id TEXT, created REAL, root TEXT, file TEXT,
    backup TEXT, old_sha1 TEXT, new_sha1 TEXT, action TEXT, description TEXT
);
CREATE INDEX IF NOT EXISTS changes_batch ON changes(batch_id);
"""


@dataclass
class Batch:
    id: str
    created: float
    description: str
    root: str
    kind: str  # "edit" | "restore"
    restores: str | None
    count: int
    failed: int


def _why(e: OSError) -> str:
    """The usual reasons in plain words."""
    code, win = e.errno, getattr(e, "winerror", None)
    if win == 19 or code == 30:
        return "o cartão ou a pasta está protegido contra gravação (veja a trava na lateral do cartão SD)"
    if code == 13 or win == 5:
        return "o Windows não deixou gravar (o cartão SD pode estar com a trava ligada, ou o arquivo aberto em outro programa)"
    if code == 28 or win == 112:
        return "falta espaço no cartão ou no disco"
    if win in (21, 55, 433, 1006, 1117, 1167):
        return "o cartão ou o disco foi desconectado, ou está com defeito"
    return str(e)


class Journal:
    def __init__(self, data_dir: str | os.PathLike):
        self.dir = Path(data_dir)
        self.backups = self.dir / "backups"
        self.backups.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        from .dbopen import open_db

        self.conn = open_db(self.dir / "history.sqlite3", _SCHEMA)  # a damaged file is set aside, never lost

    def close(self) -> None:
        from .dbopen import close_db

        close_db(self.conn)

    def new_batch(self, description: str, root: str, kind: str = "edit", restores: str | None = None) -> str:
        bid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
        with self._lock, self.conn:
            self.conn.execute(
                "INSERT INTO batches(id, created, description, root, kind, restores) VALUES (?,?,?,?,?,?)",
                (bid, time.time(), description, root, kind, restores),
            )
        return bid

    def _record(self, batch_id: str, root: str, file: str, backup: str | None, old: str | None, new: str | None,
                description: str, action: str) -> None:
        """action: 'write' (replaced), 'create' (new file), 'delete' (removed, kept in backup)."""
        with self._lock, self.conn:
            self.conn.execute(
                "INSERT INTO changes(batch_id, created, root, file, backup, old_sha1, new_sha1, action, description)"
                " VALUES (?,?,?,?,?,?,?,?,?)",
                (batch_id, time.time(), root, file, backup, old, new, action, description),
            )
            self.conn.execute("UPDATE batches SET count=count+1 WHERE id=?", (batch_id,))

    def mark_failed(self, batch_id: str) -> None:
        with self._lock, self.conn:
            self.conn.execute("UPDATE batches SET failed=failed+1 WHERE id=?", (batch_id,))

    def batches(self) -> list[Batch]:
        with self._lock:
            rows = self.conn.execute("SELECT * FROM batches WHERE count>0 OR failed>0 ORDER BY created DESC").fetchall()
        return [Batch(**dict(r)) for r in rows]

    def changes(self, batch_id: str) -> list[dict]:
        with self._lock:
            rows = self.conn.execute("SELECT * FROM changes WHERE batch_id=? ORDER BY id", (batch_id,)).fetchall()
        return [dict(r) for r in rows]

    def restored_by(self, batch_id: str) -> list[str]:
        with self._lock:
            rows = self.conn.execute("SELECT id FROM batches WHERE restores=? AND count>0", (batch_id,)).fetchall()
        return [r["id"] for r in rows]

    # ------------------------------------------------------------------ writing

    def write(self, root: str | os.PathLike, target: str | os.PathLike, data: bytes, batch_id: str,
              description: str, expected_old_sha1: str | None,
              validate: Callable[[bytes], None] | None = None) -> None:
        """Replace (or create, when expected_old_sha1 is None) one file safely."""
        root, target = Path(root), Path(target)
        try:
            ensure_inside(root, target)
        except UnsafePathError as e:
            raise SafeWriteError(str(e)) from None
        if target.parent.is_symlink() or target.is_symlink():
            raise SafeWriteError("Links simbólicos não são modificados")
        if not target.parent.is_dir():
            raise SafeWriteError(f"Pasta não encontrada: {target.parent}")
        exists = target.exists()
        if exists and not target.is_file():
            raise SafeWriteError(f"Não é um arquivo: {target.name}")
        old = None
        if expected_old_sha1 is None:
            if exists:
                raise SafeWriteError(f"{target.name} apareceu depois da prévia; nada foi alterado")
        else:
            if not exists:
                raise SafeWriteError(f"{target.name} sumiu depois da prévia; nada foi alterado")
            old = file_sha1(target)
            if old != expected_old_sha1:
                raise SafeWriteError(f"{target.name} mudou depois da prévia; nada foi alterado")
        if validate:
            try:
                validate(data)
            except Exception as e:
                raise SafeWriteError(f"O conteúdo novo não passou na validação: {e}") from None
        old_size = target.stat().st_size if exists else 0
        for where in {self.backups, target.parent}:
            if shutil.disk_usage(where).free < old_size + len(data) + SPACE_MARGIN:
                raise SafeWriteError(f"Pouco espaço livre em {where}; nada foi alterado")

        backup = None
        if exists:
            bdir = self.backups / batch_id
            bdir.mkdir(parents=True, exist_ok=True)
            backup = bdir / f"{uuid.uuid4().hex[:10]}_{target.name}"
            shutil.copy2(target, backup)
            if file_sha1(backup) != old:
                backup.unlink(missing_ok=True)
                raise SafeWriteError("Falha ao verificar o backup; nada foi alterado")

        tmp = target.parent / f".shum-{uuid.uuid4().hex[:8]}.tmp"
        try:
            with open(tmp, "xb") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            if file_sha1(tmp) != sha1(data):
                raise SafeWriteError("Falha ao verificar o arquivo novo; nada foi alterado")
            if target.exists() and not os.access(target, os.W_OK):  # marked "read only" (charts copied from a disc)
                os.chmod(target, stat.S_IREAD | stat.S_IWRITE)
            os.replace(tmp, target)
            folder = root
            for part in Path(os.path.relpath(target.parent, root)).parts:  # a new folder on the card is seen as one
                folder = folder / part
                clear_archive_bit(folder)
        except OSError as e:
            raise SafeWriteError(f"Erro ao gravar {target.name}: {_why(e)}; o arquivo original continua intacto") from None
        finally:
            if tmp.exists():
                tmp.unlink(missing_ok=True)
        self._record(batch_id, str(root), str(target), str(backup) if backup else None, old, sha1(data), description,
                     "write" if backup else "create")

    def remove(self, root: str | os.PathLike, target: str | os.PathLike, batch_id: str, description: str,
               expected_sha1: str) -> None:
        """Remove a file only after keeping a verified copy in the backups (used by restores)."""
        root, target = Path(root), Path(target)
        try:
            ensure_inside(root, target)
        except UnsafePathError as e:
            raise SafeWriteError(str(e)) from None
        if target.is_symlink() or not target.is_file():
            raise SafeWriteError(f"Não é um arquivo: {target.name}")
        if file_sha1(target) != expected_sha1:
            raise SafeWriteError(f"{target.name} mudou; nada foi removido")
        bdir = self.backups / batch_id
        bdir.mkdir(parents=True, exist_ok=True)
        keep = bdir / f"{uuid.uuid4().hex[:10]}_{target.name}"
        shutil.copy2(target, keep)
        if file_sha1(keep) != expected_sha1:
            keep.unlink(missing_ok=True)
            raise SafeWriteError("Falha ao verificar o backup; nada foi removido")
        target.unlink()
        self._record(batch_id, str(root), str(target), str(keep), expected_sha1, None, description, "delete")

    # ---------------------------------------------------------------- restoring

    def restore_batch(self, batch_id: str) -> tuple[str, list[str]]:
        """Put back every file of a batch. Returns (restore batch id, problems).

        A file that changed again after the batch is skipped and reported, so a later
        edit (by the user or another program) is never silently overwritten."""
        changes = self.changes(batch_id)
        if not changes:
            raise SafeWriteError("Lote sem alterações")
        root = changes[0]["root"]
        with self._lock:
            row = self.conn.execute("SELECT description FROM batches WHERE id=?", (batch_id,)).fetchone()
        label = row["description"] if row else batch_id
        rid = self.new_batch(f"Desfazer: {label}", root, kind="restore", restores=batch_id)
        problems: list[str] = []
        for c in reversed(changes):  # newest first
            target = Path(c["file"])
            try:
                if c["action"] == "delete":  # undo a removal: recreate from the backup
                    data = Path(c["backup"]).read_bytes()
                    if sha1(data) != c["old_sha1"]:
                        raise SafeWriteError(f"Backup de {target.name} danificado")
                    if not target.parent.exists():
                        ensure_inside(root, target.parent)
                        target.parent.mkdir(parents=True)
                    self.write(root, target, data, rid, f"recriado (restauração de {batch_id})", None)
                    continue
                if not target.exists():
                    raise SafeWriteError(f"{target.name} não existe mais")
                if file_sha1(target) != c["new_sha1"]:
                    raise SafeWriteError(f"{target.name} foi alterado depois; não restaurado")
                if c["action"] == "create":
                    self.remove(root, target, rid, f"removido (criado em {batch_id})", c["new_sha1"])
                else:
                    data = Path(c["backup"]).read_bytes()
                    if sha1(data) != c["old_sha1"]:
                        raise SafeWriteError(f"Backup de {target.name} danificado")
                    self.write(root, target, data, rid, f"restaurado de {batch_id}", c["new_sha1"])
            except (SafeWriteError, OSError, UnsafePathError) as e:
                problems.append(f"{target.parent.name}/{target.name}: {e}")
                self.mark_failed(rid)
        # A folder the batch created (an install) goes away once it is empty again.
        for d in {str(Path(c["file"]).parent) for c in changes if c["action"] == "create"}:
            p = Path(d)
            try:
                if p.is_dir() and not any(p.iterdir()) and ensure_inside(root, p):
                    p.rmdir()
            except (OSError, UnsafePathError):
                pass
        return rid, problems
