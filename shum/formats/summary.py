"""What a chart contains, as Switch Hero would see it."""

from __future__ import annotations

from dataclasses import dataclass, field

from .tempo import TempoMap

INSTRUMENTS = ("Guitar", "Bass", "Rhythm", "Co-op", "Keys")
DIFF_LETTERS = "EMHX"  # Easy, Medium, Hard, Expert
DIFF_NAMES_PT = ("Fácil", "Médio", "Difícil", "Expert")


@dataclass
class ChartSummary:
    kind: str  # "chart" | "mid"
    resolution: int = 192
    # instrument -> {difficulty index: note count}
    notes: dict[str, dict[int, int]] = field(default_factory=dict)
    lyric_count: int = 0
    section_count: int = 0
    tempo_count: int = 0
    star_power: bool = False
    solos: bool = False
    other_tracks: list[str] = field(default_factory=list)  # e.g. drums, vocals (not playable)
    length_seconds: float = 0.0
    metadata: dict[str, str] = field(default_factory=dict)  # .chart [Song] block
    warnings: list[str] = field(default_factory=list)
    tempo: TempoMap | None = None
    vocals_track: bool = False  # MIDI has a PART VOCALS track (even without words)

    def difficulties(self, instrument: str = "Guitar") -> str:
        d = self.notes.get(instrument, {})
        return "".join(DIFF_LETTERS[i] for i in range(4) if d.get(i, 0) > 0)

    @property
    def playable(self) -> bool:
        return any(c > 0 for d in self.notes.values() for c in d.values())
