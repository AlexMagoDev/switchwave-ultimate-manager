"""Readers (and later writers) for Clone Hero / Switch Hero song files."""

MAX_FILE_BYTES = 64 * 1024 * 1024  # Switch Hero refuses charts over 64 MiB


class FormatError(ValueError):
    """The file would be rejected by Switch Hero (message in Portuguese)."""


def decode_text(data: bytes) -> tuple[str, str]:
    """Decode like Switch Hero: UTF-8 BOM, UTF-16 BOM, else raw bytes.

    Returns (text, encoding). Raw bytes that are not valid UTF-8 are decoded as cp1252
    so the text can still be shown; the encoding is reported so writers can keep it.
    """
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8", errors="replace"), "utf-8-sig"
    if data.startswith(b"\xff\xfe") or data.startswith(b"\xfe\xff"):
        if len(data) % 2:
            raise FormatError("Texto UTF-16 truncado")
        return data.decode("utf-16"), "utf-16"
    try:
        return data.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace"), "cp1252"
