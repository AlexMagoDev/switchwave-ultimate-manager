""".sng package reader (spec: github.com/mdsitton/SngFileFormat, MIT).

Defensive: every length and offset is checked against the file size, file names must be
plain names (no folders, drive letters or '..'), counts and sizes are capped.
"""

from __future__ import annotations

import os
import struct
from dataclasses import dataclass
from pathlib import Path

MAX_FILES = 256
MAX_META = 4096
MAX_FIELD = 1 << 20


class SngError(ValueError):
    """Broken or unsafe package (message in Portuguese)."""


@dataclass
class SngEntry:
    name: str
    length: int
    offset: int


@dataclass
class SngPackage:
    path: Path
    version: int
    mask: bytes
    metadata: list[tuple[str, str]]
    files: list[SngEntry]

    def extract_to(self, entry: SngEntry, src, out) -> None:
        """Unmask one file from the open package `src` into the open file `out`.

        The key for byte i is mask[i % 16] ^ (i & 0xFF): it repeats every 256 bytes, so
        chunks that are multiples of 256 can be unmasked with one big-integer XOR."""
        key = bytes(self.mask[i & 15] ^ i for i in range(256))
        chunk = 1 << 20
        big_key = key * (chunk // 256)
        src.seek(entry.offset)
        left = entry.length
        while left:
            data = src.read(min(chunk, left))
            if not data:
                raise SngError("Pacote truncado")
            n = len(data)
            k = big_key[:n]
            out.write((int.from_bytes(data, "little") ^ int.from_bytes(k, "little")).to_bytes(n, "little"))
            left -= n


def safe_name(n: str) -> bool:
    return bool(n) and n not in (".", "..") and not any(c in n for c in '/\\:\0') and not n.startswith(".")


def read_sng(path: str | os.PathLike) -> SngPackage:
    p = Path(path)
    size = p.stat().st_size
    with open(p, "rb") as f:

        def take(n: int) -> bytes:
            b = f.read(n)
            if len(b) != n:
                raise SngError("Pacote truncado")
            return b

        def u(fmt: str) -> int:
            return struct.unpack("<" + fmt, take(struct.calcsize(fmt)))[0]

        def string(n: int) -> str:
            if n > MAX_FIELD:
                raise SngError("Pacote com campo grande demais")
            return take(n).decode("utf-8", errors="replace")

        if take(6) != b"SNGPKG":
            raise SngError("Não é um pacote .sng")
        version = u("I")
        mask = take(16)
        u("Q")  # metadata section length
        count = u("Q")
        if count > MAX_META:
            raise SngError("Pacote com metadados demais")
        meta = [(string(u("I")), string(u("I"))) for _ in range(count)]
        u("Q")  # file index length
        nfiles = u("Q")
        if nfiles > MAX_FILES:
            raise SngError("Pacote com arquivos demais")
        files = []
        seen = set()
        for _ in range(nfiles):
            name = string(u("B"))
            length, offset = u("Q"), u("Q")
            if not safe_name(name):
                raise SngError(f"Pacote com nome de arquivo inseguro: {name!r}")
            if name.lower() in seen:
                raise SngError(f"Pacote com arquivo repetido: {name}")
            seen.add(name.lower())
            if offset > size or length > size - offset:
                raise SngError("Pacote truncado")
            files.append(SngEntry(name, length, offset))
    return SngPackage(p, version, mask, meta, files)
