"""Makes shum/assets/sounds/task_start.wav (two soft notes going up) and task_end.wav (two going down): the
sounds of a task or download starting and ending. Synthesized here (sine tones with a gentle bell-like
overtone and long fades), so they have no third-party rights.
Run: python packaging/make_task_sounds.py"""

import wave
from pathlib import Path

import numpy as np

RATE = 44100
OUT = Path(__file__).resolve().parent.parent / "shum" / "assets" / "sounds"


def tone(freq: float, dur: float) -> np.ndarray:
    """A soft bell-like note: the sine, a quiet octave above, a quick rise and a long smooth fade."""
    t = np.arange(int(RATE * dur)) / RATE
    wave_ = np.sin(2 * np.pi * freq * t) + 0.18 * np.sin(2 * np.pi * 2 * freq * t)
    attack = np.minimum(1.0, t / 0.012)  # 12 ms: no click, still a clear start
    decay = np.exp(-t * 5.5)
    return wave_ * attack * decay


def pluck(freq: float, dur: float) -> np.ndarray:
    """A soft plucked guitar string (Karplus-Strong), darker and shorter than the intro's lick."""
    rng = np.random.default_rng(int(freq))
    n = int(RATE * dur)
    period = int(RATE / freq)
    buf = rng.uniform(-1, 1, period)
    out = np.empty(n)
    for i in range(n):
        out[i] = buf[i % period]
        buf[i % period] = 0.994 * 0.5 * (buf[i % period] + buf[(i + 1) % period])
    t = np.arange(n) / RATE
    return out * np.minimum(1.0, t / 0.004) * np.exp(-t * 3.0)


def chime(freqs: list[float], gap: float = 0.11, dur: float = 0.42, voice=None) -> np.ndarray:
    total = int(RATE * (gap * (len(freqs) - 1) + dur))
    out = np.zeros(total)
    for i, f in enumerate(freqs):
        start = int(RATE * gap * i)
        n = (voice or tone)(f, dur)
        out[start:start + len(n)] += n
    fade = np.ones(total)
    tail = int(RATE * 0.08)
    fade[-tail:] = np.linspace(1, 0, tail)  # the very end goes to silence
    out *= fade
    return out / np.max(np.abs(out)) * 0.42  # soft: well under full volume


def save(name: str, data: np.ndarray) -> None:
    pcm = (data * 32767).astype("<i2")
    with wave.open(str(OUT / name), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm.tobytes())


if __name__ == "__main__":
    E5, A5 = 659.25, 880.0  # a fourth apart: open and calm, going up to start, down to end
    save("task_start.wav", chime([E5, A5]))  # "Suave"
    save("task_end.wav", chime([A5, E5]))
    E3, A3 = 164.81, 220.0  # "Guitarra": two low plucked notes
    save("task_start_guitarra.wav", chime([E3, A3], gap=0.13, dur=0.6, voice=pluck))
    save("task_end_guitarra.wav", chime([A3, E3], gap=0.13, dur=0.6, voice=pluck))
    C6, G6 = 1046.5, 1567.98  # "Sino": a small high bell, shorter
    save("task_start_sino.wav", chime([C6, G6], gap=0.08, dur=0.35))
    save("task_end_sino.wav", chime([G6, C6], gap=0.08, dur=0.35))
    print("ok:", sorted(p.name for p in OUT.glob("task_*.wav")))
