"""Provider interface, result model and the parallel search that queries every source."""

from __future__ import annotations

from ..i18n import Shown

import time
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from typing import Callable

OK, EMPTY, ERROR, DISABLED = "ok", "sem_resultados", "erro", "desativado"
STATUS_PT = Shown({OK: "respondeu", EMPTY: "sem resultados", ERROR: "indisponível", DISABLED: "desativado"})


@dataclass
class ChartResult:
    provider: str  # provider id
    id: str  # id inside the provider
    name: str
    artist: str
    album: str = ""
    year: str = ""
    genre: str = ""
    charter: str = ""
    length_ms: int = 0
    parts: dict[str, str] = field(default_factory=dict)  # "Guitar" -> "EMHX" (five-fret parts only)
    other_parts: list[str] = field(default_factory=list)  # drums, vocals… (not playable in Switch Hero 0.4)
    has_lyrics: bool = False
    has_video: bool = False
    has_solos: bool = False
    note_counts: dict[str, int] = field(default_factory=dict)  # "Guitar X" -> 811
    other_diffs: dict[str, str] = field(default_factory=dict)  # "Bateria" -> "EMHX" (not five-fret)
    description: str = ""  # free text from the source (e.g. "This is a cover of …")
    art_url: str = ""
    page_url: str = ""
    downloadable: bool = False
    local_folder: str = ""  # for the local-library provider
    raw: dict = field(default_factory=dict, repr=False)
    # filled by the ranking step
    confidence: int = 0
    reasons: list[str] = field(default_factory=list)
    versions: list[str] = field(default_factory=list)

    @property
    def guitar(self) -> str:
        return self.parts.get("Guitar", "")


@dataclass
class ProviderResponse:
    provider: str
    name: str
    status: str
    results: list[ChartResult] = field(default_factory=list)
    total: int = 0
    message: str = ""
    seconds: float = 0.0


class Provider:
    id = "base"
    name = "Base"
    can_download = False
    description = ""

    def search(self, text: str, page: int = 1) -> tuple[list[ChartResult], int]:
        """Return (results, total available). Raise any exception on failure."""
        raise NotImplementedError

    def download(self, result: ChartResult, dest: str, progress=None, cancel=None) -> str:
        """Download the package for result into dest (a file path). Returns the format ('sng')."""
        raise NotImplementedError(f"{self.name} não oferece download")


def search_all(providers: list[Provider], text: str, timeout: float = 30,
               on_response: Callable[[ProviderResponse], None] | None = None, page: int = 1) -> list[ProviderResponse]:
    """Query every provider at once; one failing or slow source never blocks the others.
    page > 1: only sources that page their results (they have per_page) are asked."""
    if page > 1:
        providers = [p for p in providers if hasattr(p, "per_page")]

    def run(p: Provider) -> ProviderResponse:
        t0 = time.perf_counter()
        try:
            results, total = p.search(text, page) if page > 1 else p.search(text)
            st = OK if results else EMPTY
            resp = ProviderResponse(p.id, p.name, st, results, total)
        except Exception as e:  # noqa: BLE001 - reported to the user per provider
            resp = ProviderResponse(p.id, p.name, ERROR, message=str(e) or type(e).__name__)
        resp.seconds = time.perf_counter() - t0
        if on_response:
            on_response(resp)
        return resp

    out: list[ProviderResponse] = []
    if not providers:
        return out
    ex = ThreadPoolExecutor(max_workers=len(providers))
    futures = {ex.submit(run, p): p for p in providers}
    done, pending = wait(futures, timeout=timeout)
    ex.shutdown(wait=False, cancel_futures=True)  # a stuck source must not hold the others
    for f in done:
        out.append(f.result())
    for f in pending:
        p = futures[f]
        out.append(ProviderResponse(p.id, p.name, ERROR, message="tempo esgotado"))
    order = {p.id: i for i, p in enumerate(providers)}
    return sorted(out, key=lambda r: order[r.provider])
