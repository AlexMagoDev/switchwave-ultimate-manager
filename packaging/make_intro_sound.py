"""Makes shum/assets/sounds/intro.wav (a ~3 s rock guitar lick) and notify.wav (one guitar note for the notices), composed and synthesized here (Karplus-Strong plucked
string + soft overdrive + short echo). No samples or recordings are used, so it has no third-party rights.
Run: python packaging/make_intro_sound.py"""

import wave
from pathlib import Path

import numpy as np

RATE = 44100
rng = np.random.default_rng(7)  # fixed seed: the same file every time


def pluck(freq: float, dur: float, bend: float = 0.0) -> np.ndarray:
    """One plucked string; bend raises the pitch (in semitones) during the first third, like a guitar bend."""
    n = int(RATE * dur)
    period = RATE / freq
    buf = rng.uniform(-1, 1, int(period) + 2)
    out = np.empty(n)
    pos = 0.0
    for i in range(n):
        p = period / (2 ** (bend * min(1.0, i / (n / 3)) / 12)) if bend else period
        j = int(pos) % len(buf)
        k = (j + 1) % len(buf)
        out[i] = buf[j]
        buf[j] = 0.996 * 0.5 * (buf[j] + buf[k])
        pos += len(buf) / p
    return out * np.minimum(1.0, np.linspace(40, 0, n))  # fade the tail to avoid clicks


def note(name: str) -> float:
    names = {"E": 4, "F#": 6, "G": 7, "A": 9, "B": 11, "D": 2}
    letter, octave = name[:-1], int(name[-1])
    return 440.0 * 2 ** ((names[letter] + 12 * (octave + 1) - 69) / 12)


# E minor pentatonic run up, a bend and a long last note (beats of 0.12 s)
LICK = [("E4", 1), ("G4", 1), ("A4", 1), ("B4", 1), ("D5", 1), ("E5", 1), ("G5", 2),
        ("E5", 1), ("D5", 1), ("B4", 2), ("A4", 2, 2.0), ("B4", 8)]
BEAT = 0.12

total = int(RATE * (sum(x[1] for x in LICK) * BEAT + 1.2))
mix = np.zeros(total)
t = 0
for item in LICK:
    name, beats = item[0], item[1]
    bend = item[2] if len(item) > 2 else 0.0
    s = pluck(note(name), beats * BEAT + 0.35, bend)
    mix[t:t + len(s)] += s
    t += int(beats * BEAT * RATE)

mix = np.tanh(mix * 3.0) * 0.6  # overdrive
echo = int(0.18 * RATE)
mix[echo:] += 0.3 * mix[:-echo]
mix *= np.minimum(1.0, np.linspace(6, 0, total) * 1.2)  # last 0.8 s fade out
mix = (mix / np.abs(mix).max() * 0.7 * 32767).astype(np.int16)

dest = Path(__file__).resolve().parents[1] / "shum" / "assets" / "sounds" / "intro.wav"
with wave.open(str(dest), "wb") as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(RATE)
    w.writeframes(mix.tobytes())
print(dest, f"{total / RATE:.1f} s")

# notify.wav: the notices' sound, "tan-tan": two soft, warm plucks (G3 then D4) with a light reverb that fades out
rng = np.random.default_rng(3)
n = int(RATE * 1.8)
note_mix = np.zeros(n)
for f, gain, delay in ((note("G3"), 0.9, 0), (note("D4"), 0.75, int(0.17 * RATE))):
    s = pluck(f, 1.8 - delay / RATE)
    note_mix[delay:delay + len(s)] += gain * s
note_mix = np.tanh(note_mix * 1.2)  # warm, no distortion
note_mix = np.convolve(note_mix, np.ones(9) / 9, mode="same")  # rounder: the bright top is taken off
wet = np.zeros(n)  # light reverb: a few feedback echoes of different lengths, quieter each time
for ms, fb in ((29, 0.42), (37, 0.38), (44, 0.34), (53, 0.3)):
    d = int(RATE * ms / 1000)
    buf = note_mix.copy()
    for k in range(d, n):
        buf[k] += fb * buf[k - d]
    wet += buf
note_mix = 0.75 * note_mix + 0.25 * wet / 4
note_mix *= np.exp(-np.linspace(0, 3.6, n))  # it goes down with time
note_mix[-int(0.25 * RATE):] *= np.linspace(1, 0, int(0.25 * RATE))  # a clean fade at the end
note_mix = (note_mix / np.abs(note_mix).max() * 0.55 * 32767).astype(np.int16)
dest2 = dest.with_name("notify.wav")
with wave.open(str(dest2), "wb") as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(RATE)
    w.writeframes(note_mix.tobytes())
print(dest2, f"{n / RATE:.1f} s")

# outro.wav: the closing sound, the opening lick's mirror: the same guitar going DOWN the scale, slowing down and
# resting on a low E that rings out with reverb ("it's over"), quieter than the opening
rng = np.random.default_rng(11)
OUTRO = [("G5", 1), ("E5", 1), ("D5", 1), ("B4", 1.5), ("A4", 1.5), ("G4", 2), ("E4", 3), ("B3", 3), ("E3", 14)]
total = int(RATE * (sum(x[1] for x in OUTRO) * BEAT + 1.0))
out = np.zeros(total)
t = 0
for name, beats in OUTRO:
    s = pluck(note(name), beats * BEAT + 0.45)
    end = min(total, t + len(s))
    out[t:end] += s[:end - t] * (0.8 if name != "E3" else 1.0)
    t += int(beats * BEAT * RATE)
out = np.tanh(out * 1.8) * 0.6  # a little drive, softer than the opening
out = np.convolve(out, np.ones(5) / 5, mode="same")
wet = np.zeros(total)
for ms, fb in ((31, 0.45), (41, 0.4), (53, 0.36), (67, 0.32)):
    d = int(RATE * ms / 1000)
    buf = out.copy()
    for k in range(d, total):
        buf[k] += fb * buf[k - d]
    wet += buf
out = 0.7 * out + 0.3 * wet / 4
out *= np.minimum(1.0, np.linspace(3.2, 0, total) * 1.1)  # the long fade of the last note
out = (out / np.abs(out).max() * 0.55 * 32767).astype(np.int16)
dest3 = dest.with_name("outro.wav")
with wave.open(str(dest3), "wb") as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(RATE)
    w.writeframes(out.tobytes())
print(dest3, f"{total / RATE:.1f} s")
