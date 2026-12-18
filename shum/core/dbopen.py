"""Opening the program's own SQLite files (catalog, history, web cache) so they are not damaged, and so a damaged
one never stops the program nor loses its data.

Protection:
- WAL with synchronous=FULL: every change is on the disk before the program goes on, so a power cut or a forced
  shutdown loses at most the change being written, never the file;
- one SwitchWave at a time (see ui.app.run): two programs never write the same file;
- a good copy ("<name>.bom") is made at every start after the file passes SQLite's own check;
- on close, pending changes are written into the main file (no loose -wal file left behind).
If a file is still damaged (disk failure, antivirus or a cloud sync tool touching it), it is not deleted: it is
renamed "<name>.danificado-<date>" and the last good copy is put back (or a new file starts)."""

from __future__ import annotations

import shutil
import sqlite3
import time
from pathlib import Path

DAMAGED: list[str] = []  # names set aside in this run, for one notice to the user
RESTORED: list[str] = []  # of those, the ones brought back from the last good copy


def open_db(path: str | Path, schema: str = "") -> sqlite3.Connection:
    path = Path(path)
    good = Path(str(path) + ".bom")
    try:
        conn = _open(path, schema)
    except sqlite3.DatabaseError:
        stamp = time.strftime("%Y%m%d-%H%M%S")
        for suffix in ("", "-wal", "-shm"):
            f = Path(str(path) + suffix)
            if f.exists():
                f.rename(f.with_name(f"{path.name}.danificado-{stamp}{suffix}"))
        DAMAGED.append(path.name)
        if good.is_file():
            shutil.copy2(good, path)
            try:
                conn = _open(path, schema)
                RESTORED.append(path.name)
                return conn
            except sqlite3.DatabaseError:
                path.unlink(missing_ok=True)
        return _open(path, schema)
    _save_good_copy(conn, good)
    return conn


def close_db(conn: sqlite3.Connection | None) -> None:
    """Writes the pending changes into the main file, then closes."""
    if conn is None:
        return
    try:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    except sqlite3.Error:
        pass
    conn.close()


def _open(path: Path, schema: str) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), check_same_thread=False, timeout=15)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=FULL")
        if conn.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise sqlite3.DatabaseError("quick_check failed")
        if schema:
            conn.executescript(schema)
        return conn
    except sqlite3.DatabaseError:
        conn.close()
        raise


def _save_good_copy(conn: sqlite3.Connection, good: Path) -> None:
    """SQLite's own online backup (consistent even while in use), written beside and then swapped in."""
    tmp = Path(str(good) + ".tmp")
    try:
        dest = sqlite3.connect(str(tmp))
        try:
            conn.backup(dest)
        finally:
            dest.close()
        tmp.replace(good)
    except (sqlite3.Error, OSError):
        tmp.unlink(missing_ok=True)  # no copy this time; the file itself is fine
