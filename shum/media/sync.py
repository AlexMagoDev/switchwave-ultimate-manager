"""Find where the chart's audio sits inside the video's audio.

Both sounds become an "onset envelope" (how much new sound starts every 10 ms: spectral flux),
then a cross-correlation finds the shift that lines them up best. That shift is exactly
Switch Hero's `video_start_time`: time in video = time in audio + video_start_time
(include/video.hpp, videoClock).

The answer comes with a confidence (how much the best shift stands out from all the others).
A low confidence means the video is probably another version (live, TV size vs full, a
different mix): the program then says so instead of pretending.
"""

from __future__ import annotations

from dataclasses import dataclass

RATE = 8000
HOP = 80  # 10 ms
FRAME = 512


@dataclass
class SyncResult:
    offset_ms: int  # video_start_time
    confidence: float  # peak z-score; >= 8 is reliable, < 5 is doubtful
    overlap_s: float

    @property
    def reliable(self) -> bool:
        return self.confidence >= 8

    @property
    def label(self) -> str:
        if self.confidence >= 12:
            return "alta"
        if self.confidence >= 8:
            return "boa"
        if self.confidence >= 5:
            return "duvidosa"
        return "não encontrada"


def onset_envelope(x):
    import numpy as np

    x = np.asarray(x, dtype=np.float32)
    if len(x) < FRAME * 4:
        return np.zeros(1, dtype=np.float32)
    n = 1 + (len(x) - FRAME) // HOP
    idx = np.arange(FRAME)[None, :] + HOP * np.arange(n)[:, None]
    win = np.hanning(FRAME).astype(np.float32)
    env = np.empty(n, dtype=np.float32)
    prev = None
    step = 4096  # frames per block: keeps memory small for long songs
    for a in range(0, n, step):
        frames = x[idx[a:a + step]] * win
        mag = np.log1p(np.abs(np.fft.rfft(frames, axis=1)) * 10)
        if prev is None:
            prev = mag[:1]
        diff = np.diff(np.vstack([prev, mag]), axis=0)
        env[a:a + len(mag)] = np.maximum(diff, 0).sum(axis=1)
        prev = mag[-1:]
    env -= env.mean()
    sd = env.std()
    return env / sd if sd > 0 else env


def find_offset(chart_audio, video_audio, max_shift_s: float = 180) -> SyncResult:
    """Both inputs: mono samples at RATE. Returns video_start_time and confidence."""
    import numpy as np

    c, v = onset_envelope(chart_audio), onset_envelope(video_audio)
    if len(c) < 200 or len(v) < 200:
        return SyncResult(0, 0.0, 0.0)
    n = 1
    while n < len(c) + len(v):
        n *= 2
    corr = np.fft.irfft(np.fft.rfft(v, n) * np.conj(np.fft.rfft(c, n)), n)
    max_lag = int(max_shift_s * 1000 / 10)
    lags = np.concatenate([np.arange(0, min(max_lag, len(v)) + 1), -np.arange(1, min(max_lag, len(c)) + 1)])
    vals = corr[lags % n]
    # normalise by the overlap length so short overlaps do not win by accident
    overlap = np.minimum(len(v) - np.maximum(lags, 0), len(c) + np.minimum(lags, 0)).astype(np.float64)
    need = min(3000, 0.5 * min(len(c), len(v)))  # at least 30 s (or half the shorter one) in common
    ok = overlap >= need
    if not ok.any():
        return SyncResult(0, 0.0, 0.0)
    score = np.where(ok, vals / np.maximum(overlap, 1), -np.inf)
    best = int(np.argmax(score))
    peak = float(score[best])  # ~ correlation coefficient of the two envelopes (both unit variance)
    others = score.copy()
    near = np.abs(lags - lags[best]) <= 25  # ±250 ms around the peak belong to it
    others[near] = -np.inf
    second = float(others[np.isfinite(others)].max()) if np.isfinite(others).any() else 0.0
    ratio = peak / second if second > 1e-9 else 10.0
    # one number for the user: 0-20, >= 8 reliable. Same recording gives r ~0.3-0.9 and a clear
    # peak (ratio > 2); different songs/versions give r < 0.15 and ratio ~1.
    conf = max(0.0, min(20.0, peak * 20 * min(ratio, 4) / 2))
    return SyncResult(int(lags[best]) * 10, round(conf, 1), float(overlap[best]) / 100)
