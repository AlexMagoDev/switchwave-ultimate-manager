"""Derive Hard/Medium/Easy from a higher difficulty.

Adapted from chartgen/reduce.py — https://github.com/ErnestSarna/chartgen (MIT License,
Copyright (c) Ernest Sarna; see THIRD_PARTY_LICENSES.md). Kept: the per-tier grid rules, the
order-preserving lane compression, the chord-shape rules and the tier ratios that chartgen
calibrated against 800 hand-made four-tier charts. Removed: the rating model and the vendored
EasyChartGenerator path. Added: derivation from Hard or Medium when Expert is absent, and sustain
trimming so no note overlaps the next one on the same lane (Switch Hero rejects overlapping
MIDI note-ons).

Notes are (tick, lane, sustain): lanes 0–4 = green..orange, 7 = open.
"""

from __future__ import annotations

OPEN = 7
Note = tuple[int, int, int]

MEDIUM_LANES = {0: 0, 1: 1, 2: 2, 3: 2, 4: 3, OPEN: 0}
EASY_LANES = {0: 0, 1: 1, 2: 1, 3: 2, 4: 2, OPEN: 0}
HARD_MAX_NPS = 4.5
TIER_RATIO = {1: 0.58, 0: 0.41, 2: 0.81}  # difficulty index -> share of Expert positions
MIN_ADJACENT_RATIO = 0.53


def _by_tick(notes: list[Note]) -> dict[int, list[Note]]:
    out: dict[int, list[Note]] = {}
    for n in notes:
        out.setdefault(n[0], []).append(n)
    return out


def _sixteenth_chains(ticks: list[int], resolution: int) -> dict[int, int]:
    chain: dict[int, int] = {}
    run = [ticks[0]] if ticks else []
    for prev, cur in zip(ticks, ticks[1:]):
        if cur - prev < resolution // 2:
            run.append(cur)
        else:
            for t in run:
                chain[t] = len(run)
            run = [cur]
    for t in run:
        chain[t] = len(run)
    return chain


def _cap_chord(group: list[Note], max_notes: int) -> list[Note]:
    fretted = sorted((n for n in group if n[1] != OPEN), key=lambda n: n[1])
    opens = [n for n in group if n[1] == OPEN]
    kept = (opens[:1] + fretted)[:max_notes] if not fretted else fretted[:max_notes]
    return kept or group[:max_notes]


def _remap(notes: list[Note], table: dict[int, int]) -> list[Note]:
    return [(t, table[lane], s) for t, lane, s in notes]


def _dedupe(notes: list[Note]) -> list[Note]:
    best: dict[tuple[int, int], Note] = {}
    for n in notes:
        k = (n[0], n[1])
        if k not in best or n[2] > best[k][2]:
            best[k] = n
    return sorted(best.values())


def _cap_bar_density(ticks: list[int], resolution: int, per_bar_cap: int) -> list[int]:
    bar = 4 * resolution
    capped: list[int] = []
    i = 0
    while i < len(ticks):
        start = (ticks[i] // bar) * bar
        bar_ticks = [t for t in ticks[i:] if t < start + bar]
        i += len(bar_ticks)
        over = len(bar_ticks) - per_bar_cap
        if over > 0:
            fine = [t for t in bar_ticks if t % resolution not in (0, resolution // 2)]
            drop = set(fine[:over])
            over -= len(drop)
            if over > 0:
                off8 = [t for t in bar_ticks if t % resolution == resolution // 2 and t not in drop]
                drop.update(off8[1::2][:over])
            bar_ticks = [t for t in bar_ticks if t not in drop]
        capped.extend(bar_ticks)
    return capped


def reduce_hard(top: list[Note], resolution: int, bpm: float | None = None) -> list[Note]:
    groups = _by_tick(top)
    ticks = sorted(groups)
    chains = _sixteenth_chains(ticks, resolution)
    kept = []
    for tick in ticks:
        pos = tick % resolution
        fine = pos not in (0, resolution // 2)
        if fine and chains.get(tick, 1) > 4 and 0 < pos < resolution // 2:
            continue
        kept.append(tick)
    if bpm:
        kept = _cap_bar_density(kept, resolution, max(4, int(round(HARD_MAX_NPS * 4 * 60.0 / bpm))))
    out: list[Note] = []
    for tick in kept:
        out.extend(_cap_chord(groups[tick], 2))
    return sorted(out)


def reduce_medium(top: list[Note], resolution: int) -> list[Note]:
    groups = _by_tick(top)
    out: list[Note] = []
    for tick in sorted(groups):
        if tick % resolution not in (0, resolution // 2):
            continue
        out.extend(_cap_chord(groups[tick], 2))
    return _dedupe(_remap(out, MEDIUM_LANES))


def reduce_easy(top: list[Note], resolution: int) -> list[Note]:
    groups = _by_tick(top)
    out: list[Note] = []
    last = -resolution * 8
    for tick in sorted(groups):
        pos = tick % resolution
        keep = pos == 0 or (tick - last >= 2 * resolution and pos == resolution // 2)
        if not keep:
            continue
        out.extend(_cap_chord(groups[tick], 1))
        last = tick
    return _dedupe(_remap(out, EASY_LANES))


def enforce_chord_rules(diff: int, notes: list[Note]) -> list[Note]:
    """Green+Orange pairs off Hard, Green+Blue off Medium (unplayable shapes)."""
    groups = _by_tick(notes)
    fixed: list[Note] = []
    for tick in sorted(groups):
        held = {lane: sus for _, lane, sus in groups[tick]}
        fretted = sorted(x for x in held if x != OPEN)
        if diff == 2 and 0 in held and 4 in held and len(fretted) == 2:
            held.setdefault(3, held.pop(4))
        if diff == 1 and 0 in held and 3 in held:
            held.setdefault(2, held.pop(3))
        fixed.extend((tick, lane, held[lane]) for lane in sorted(held))
    return fixed


def _thin_to_ratio(ticks: list[int], resolution: int, target: int) -> list[int]:
    if len(ticks) <= target:
        return ticks

    def rank(t: int) -> int:
        pos = t % resolution
        return 2 if pos == 0 else 1 if pos == resolution // 2 else 0

    keep = set(range(len(ticks)))
    need = len(ticks) - target
    for level in (0, 1, 2):
        if need <= 0:
            break
        idx = [i for i in sorted(keep) if rank(ticks[i]) == level]
        if not idx:
            continue
        take = min(need, len(idx))
        step = len(idx) / take
        for j in range(take):
            keep.discard(idx[int(j * step)])
        need -= take
    return [t for i, t in enumerate(ticks) if i in keep]


def trim_overlaps(notes: list[Note]) -> list[Note]:
    """A sustain may not run into the next note on the same lane (game rule for MIDI)."""
    out = sorted(notes)
    next_on: dict[int, int] = {}
    res: list[Note] = []
    for t, lane, sus in reversed(out):
        nxt = next_on.get(lane)
        if nxt is not None and t + sus > nxt:
            sus = max(0, nxt - t)
        res.append((t, lane, sus))
        next_on[lane] = t
    return sorted(res)


def derive(top: list[Note], top_diff: int, missing: list[int], resolution: int,
           bpm: float | None = None) -> dict[int, list[Note]]:
    """top: notes of the highest existing difficulty (index top_diff, 3 = Expert).
    Returns {difficulty index: notes} for each index in `missing` below top_diff."""
    base_positions = len({t for t, _, _ in top})
    # positions the ladder targets are relative to Expert; scale when starting lower
    base_share = 1.0 if top_diff == 3 else TIER_RATIO[top_diff]
    rules = {2: lambda n: reduce_hard(n, resolution, bpm), 1: lambda n: reduce_medium(n, resolution),
             0: lambda n: reduce_easy(n, resolution)}
    out: dict[int, list[Note]] = {}
    previous = base_positions
    for d in (2, 1, 0):
        if d >= top_diff:
            continue
        notes = enforce_chord_rules(d, rules[d](top))
        share = TIER_RATIO[d] / base_share
        target = max(1, min(int(base_positions * share), previous - 1))
        target = min(max(target, int(MIN_ADJACENT_RATIO * previous)), max(1, previous - 1))
        kept = set(_thin_to_ratio(sorted(_by_tick(notes)), resolution, target))
        tier = trim_overlaps([n for n in notes if n[0] in kept])
        previous = len(kept)
        if d in missing:
            out[d] = tier
    return out
