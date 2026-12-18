"""Local SQLite catalog of the library. Only describes files; never changes them."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from dataclasses import asdict
from pathlib import Path

from ..library.issues import issue
from ..library.scanner import ScanResult, SongRecord, find_duplicates

SCHEMA_VERSION = 1

_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS songs (
    id INTEGER PRIMARY KEY,
    root TEXT NOT NULL,
    folder TEXT NOT NULL UNIQUE,
    rel_path TEXT, folder_name TEXT, signature TEXT,
    name TEXT, artist TEXT, album TEXT, year TEXT, genre TEXT, charter TEXT,
    length_ms INTEGER, chart_type TEXT, chart_md5 TEXT, guitar_diffs TEXT,
    lyric_count INTEGER, has_video INTEGER, video_size INTEGER, has_cover INTEGER, cover_file TEXT,
    total_size INTEGER, file_count INTEGER, parse_error TEXT,
    worst_severity TEXT, issue_codes TEXT, norm_key TEXT,
    data TEXT NOT NULL,
    last_scan INTEGER
);
CREATE INDEX IF NOT EXISTS songs_root ON songs(root);
CREATE INDEX IF NOT EXISTS songs_norm ON songs(norm_key);
CREATE INDEX IF NOT EXISTS songs_md5 ON songs(chart_md5);
CREATE TABLE IF NOT EXISTS scans (
    id INTEGER PRIMARY KEY, root TEXT, started REAL, seconds REAL,
    found INTEGER, reused INTEGER, removed INTEGER, cancelled INTEGER
);
"""

_COLUMNS = (
    "root folder rel_path folder_name signature name artist album year genre charter length_ms "
    "chart_type chart_md5 guitar_diffs lyric_count has_video video_size has_cover cover_file "
    "total_size file_count parse_error worst_severity issue_codes norm_key data last_scan"
).split()


def _worst(issues: list[dict]) -> str:
    sev = {i["severity"] for i in issues}
    return "erro" if "erro" in sev else "aviso" if "aviso" in sev else "info" if sev else ""


class Catalog:
    def __init__(self, path: str | Path):
        self.path = str(path)
        self.game = "switch"  # which game's rules songs() reports (Settings.game)
        self._lock = threading.Lock()
        from ..core.dbopen import open_db

        self.conn = open_db(self.path, _SCHEMA)  # damaged: set aside and rebuilt by the next scan
        self.conn.execute("INSERT OR IGNORE INTO meta VALUES ('schema', ?)", (str(SCHEMA_VERSION),))
        self.conn.commit()

    def close(self) -> None:
        from ..core.dbopen import close_db

        close_db(self.conn)

    def signatures(self, root: str) -> dict[str, str]:
        with self._lock:
            rows = self.conn.execute("SELECT folder, signature FROM songs WHERE root=?", (root,)).fetchall()
        return {r["folder"]: r["signature"] for r in rows}

    def apply_scan(self, result: ScanResult) -> dict:
        """Store a scan: new/changed rows replaced, unchanged kept, vanished removed,
        duplicate flags recomputed over the whole root."""
        now = time.time_ns()  # scan token: strictly increasing, even for scans in the same second
        root = result.root
        with self._lock, self.conn:
            for rec in result.songs:
                if rec.reused:
                    self.conn.execute("UPDATE songs SET last_scan=? WHERE folder=?", (now, rec.folder))
                else:
                    self._upsert(root, rec, now)
            removed = 0
            if not result.cancelled:
                removed = self.conn.execute(
                    "DELETE FROM songs WHERE root=? AND (last_scan IS NULL OR last_scan<?)", (root, now)
                ).rowcount
            self.conn.execute(
                "INSERT INTO scans(root, started, seconds, found, reused, removed, cancelled) VALUES (?,?,?,?,?,?,?)",
                (root, time.time(), result.seconds, len(result.songs), result.reused, removed, int(result.cancelled)),
            )
            self._recompute_duplicates(root)
        return {"found": len(result.songs), "reused": result.reused, "removed": removed}

    def _upsert(self, root: str, rec: SongRecord, now: int) -> None:
        data = asdict(rec)
        data["issues"] = [i for i in rec.issues if i["code"] != "DUPLICADA"]
        row = {
            "root": root, "folder": rec.folder, "rel_path": rec.rel_path, "folder_name": rec.folder_name,
            "signature": rec.signature, "name": rec.name, "artist": rec.artist, "album": rec.album,
            "year": rec.year, "genre": rec.genre, "charter": rec.charter, "length_ms": rec.length_ms,
            "chart_type": rec.chart_type, "chart_md5": rec.chart_md5, "guitar_diffs": rec.guitar_diffs,
            "lyric_count": rec.lyric_count, "has_video": int(bool(rec.video_file)), "video_size": rec.video_size,
            "has_cover": int(bool(rec.cover_file)), "cover_file": rec.cover_file, "total_size": rec.total_size,
            "file_count": rec.file_count, "parse_error": rec.parse_error,
            "worst_severity": _worst(data["issues"]),
            "issue_codes": " ".join(sorted({i["code"] for i in data["issues"]})),
            "norm_key": rec.norm_key, "data": json.dumps(data, ensure_ascii=False), "last_scan": now,
        }
        cols = ",".join(_COLUMNS)
        marks = ",".join("?" for _ in _COLUMNS)
        updates = ",".join(f"{c}=excluded.{c}" for c in _COLUMNS if c != "folder")
        self.conn.execute(
            f"INSERT INTO songs({cols}) VALUES ({marks}) ON CONFLICT(folder) DO UPDATE SET {updates}",
            [row[c] for c in _COLUMNS],
        )

    def _recompute_duplicates(self, root: str) -> None:
        rows = self.conn.execute("SELECT folder, data FROM songs WHERE root=?", (root,)).fetchall()
        recs: dict[str, dict] = {r["folder"]: json.loads(r["data"]) for r in rows}
        shells = []
        for d in recs.values():
            s = SongRecord(folder=d["folder"], rel_path="", folder_name=d["folder_name"], signature="")
            s.name, s.artist, s.chart_md5 = d["name"], d["artist"], d["chart_md5"]
            shells.append(s)
        dup_of: dict[str, set[str]] = {}
        for folders in find_duplicates(shells).values():
            for f in folders:
                dup_of.setdefault(f, set()).update(x for x in folders if x != f)
        for folder, d in recs.items():
            base = [i for i in d["issues"] if i["code"] != "DUPLICADA"]
            if folder in dup_of:
                names = sorted(Path(x).name for x in dup_of[folder])
                base.append(issue("DUPLICADA", "; ".join(names[:5])))
            if base != d["issues"]:
                d["issues"] = base
                self.conn.execute(
                    "UPDATE songs SET data=?, worst_severity=?, issue_codes=? WHERE folder=?",
                    (json.dumps(d, ensure_ascii=False), _worst(base),
                     " ".join(sorted({i["code"] for i in base})), folder),
                )

    def songs(self, root: str) -> list[dict]:
        with self._lock:
            rows = self.conn.execute(
                "SELECT data FROM songs WHERE root=? ORDER BY artist COLLATE NOCASE, name COLLATE NOCASE", (root,)
            ).fetchall()
        from ..library.issues import for_game

        return [for_game(json.loads(r["data"]), self.game) for r in rows]

    def recent_folders(self, root: str) -> list[str]:
        """Folders newest first: a song keeps its id when rescanned, so new ids are new songs."""
        with self._lock:
            rows = self.conn.execute("SELECT folder FROM songs WHERE root=? ORDER BY id DESC", (root,)).fetchall()
        return [r[0] for r in rows]

    def stats(self, root: str) -> dict:
        with self._lock:
            q = self.conn.execute
            total, size, videos = q(
                "SELECT COUNT(*), COALESCE(SUM(total_size),0), COALESCE(SUM(video_size),0) FROM songs WHERE root=?",
                (root,),
            ).fetchone()
            counts = {}
            for code in ("SEM_VIDEO", "SEM_LETRA", "SEM_CAPA", "DIFICULDADES_INCOMPLETAS", "DUPLICADA",
                         "VIDEO_GRANDE", "METADADOS_INCOMPLETOS", "TEXTO_NAO_ASCII"):
                counts[code] = q(
                    "SELECT COUNT(*) FROM songs WHERE root=? AND (' '||issue_codes||' ') LIKE ?",
                    (root, f"% {code} %"),
                ).fetchone()[0]
            errors = q("SELECT COUNT(*) FROM songs WHERE root=? AND worst_severity='erro'", (root,)).fetchone()[0]
            last = q("SELECT * FROM scans WHERE root=? ORDER BY id DESC LIMIT 1", (root,)).fetchone()
        return {"total": total, "size": size, "video_size": videos, "errors": errors, "counts": counts,
                "last_scan": dict(last) if last else None}
