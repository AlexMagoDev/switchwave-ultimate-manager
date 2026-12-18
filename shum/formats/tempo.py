"""Tick <-> seconds conversion, identical to Switch Hero's Song::seconds/tickAt."""

from __future__ import annotations

import bisect
from dataclasses import dataclass


@dataclass
class TempoMap:
    resolution: int
    ticks: list[int]
    bpms: list[float]
    secs: list[float]

    @classmethod
    def build(cls, resolution: int, changes: list[tuple[int, float]]) -> "TempoMap":
        """changes: (tick, bpm). An implicit 120 BPM at tick 0 is added, as the game does."""
        ticks, bpms = [0], [120.0]
        for tick, bpm in sorted(changes, key=lambda c: c[0]):
            if bpm <= 0:
                raise ValueError("BPM inválido")
            if tick == ticks[-1]:
                bpms[-1] = bpm
            else:
                ticks.append(tick)
                bpms.append(bpm)
        secs = [0.0]
        for i in range(1, len(ticks)):
            secs.append(secs[-1] + (ticks[i] - ticks[i - 1]) * 60.0 / (resolution * bpms[i - 1]))
        return cls(resolution, ticks, bpms, secs)

    def seconds(self, tick: int) -> float:
        i = max(0, bisect.bisect_right(self.ticks, tick) - 1)
        return self.secs[i] + (tick - self.ticks[i]) * 60.0 / (self.resolution * self.bpms[i])

    def tick_at(self, seconds: float) -> float:
        i = max(0, bisect.bisect_right(self.secs, seconds) - 1)
        return self.ticks[i] + (seconds - self.secs[i]) * self.resolution * self.bpms[i] / 60.0
