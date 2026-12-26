"""The tune under the trailer's second half: a hoedown on the pasture's own melody (synth.PASTURE_A), at two beats a second,
so that every cut in trailer_scenes.ALL lands on a beat. Banjo, bass and harmonica for the co-op levels; everything stops
for Everybody Out's card and the herd has a chord to itself; then the lot of them, a tone higher; and it ends on the oldest
joke in music, with cows for the last two notes.

    python -B tools/trailer_music.py out.wav

It's written out in beats from where the co-op card comes up. The noises (a butt, a hen, a moo) go on the frames they happen
on, which trailer_scenes gives it."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from breakowt import synth as sy  # noqa: E402

SR = sy.SR
FPS, BEAT_FRAMES = 30, 15
BEAT = BEAT_FRAMES / FPS
# in beats: the co-op levels, everything stopping for the card, the herd, the run up to the end card, and the end
LEVELS, STOP, HERD, RISE, END, LAST = 4, 24, 30, 54, 60, 70
UP = 2                                      # semitones: the second half's key over the first's

CHORDS = {"G": ("G2", "D2", ["G3", "B3", "D4", "G4"]), "C": ("C3", "G2", ["G3", "C4", "E4", "G4"]),
          "D": ("D2", "A2", ["F#3", "A3", "D4", "F#4"]), "D7": ("D2", "A2", ["F#3", "C4", "D4", "A4"])}
# the theme as it's played on the farm, and the same thing as a fiddler would
PLAIN = [[("B4", 1), ("D5", 1), ("G5", 1.5), ("F#5", .5)], [("E5", 1.5), ("D5", .5), ("C5", 1), ("E5", 1)],
         [("D5", 1.5), ("B4", .5), ("G4", 1), ("B4", 1)], [("A4", 2), ("D5", 1), ("C5", 1)]]
RUN = [("A4", .5), ("B4", .5), ("C5", .5), ("D5", .5), ("E5", .5), ("F#5", .5), ("A5", .5), ("F#5", .5)]
FAST = [[("B4", .5), ("D5", .5), ("G5", .5), ("F#5", .5), ("G5", .5), ("D5", .5), ("B4", .5), ("D5", .5)],
        [("E5", .5), ("G5", .5), ("E5", .5), ("C5", .5), ("E5", .5), ("D5", .5), ("C5", .5), ("E5", .5)],
        [("D5", .5), ("E5", .5), ("D5", .5), ("B4", .5), ("G4", .5), ("A4", .5), ("B4", .5), ("G4", .5)],
        [("A4", .5), ("B4", .5), ("A4", .5), ("F#4", .5), ("A4", 1), ("D5", 1)],
        [("C5", .5), ("E5", .5), ("G5", .5), ("E5", .5), ("D5", .5), ("F#5", .5), ("A5", .5), ("F#5", .5)],
        [("G5", .5), ("D5", .5), ("B4", .5), ("D5", .5), ("G5", 1), ("B5", 1)]]
ROLL = [0, 1, 3, 2, 0, 1, 3, 2, 1, 3, 2, 0, 1, 3, 2, 3]     # which string, sixteenth by sixteenth


class Band:
    def __init__(self):
        n = round(LAST * BEAT * SR) + 2 * SR
        self.left, self.right = np.zeros(n), np.zeros(n)
        self.rng = np.random.default_rng(47)

    def play(self, beat, x, gain=1.0, pan=0.0, loose=0.004):
        """x at this beat. pan: -1 left to 1 right. loose: nobody's exactly on it (seconds)."""
        i = max(0, round((beat * BEAT + self.rng.uniform(-loose, loose)) * SR))
        x = x[:max(0, len(self.left) - i)]
        a = (pan + 1) * math.pi / 4
        self.left[i:i + len(x)] += x * gain * math.cos(a) * 1.414
        self.right[i:i + len(x)] += x * gain * math.sin(a) * 1.414

    def line(self, beat, notes, inst, gain, pan=0.0, up=0, gate=0.9):
        for n, b in notes:
            if n != "R":
                self.play(beat, inst(sy.midi(sy.nm(n) + up), b * BEAT * gate, 1.0), gain, pan)
            beat += b
        return beat


def clap():
    t = sy.tt(0.16)
    x = sum(sy.bandpass(sy.noise(len(t)), 900, 3200) * np.exp(-np.maximum(0, t - d) / 0.03) * (t >= d) for d in (0.0, 0.011, 0.023))
    return x * 0.8


def strum(tones, up, dur=0.13):
    out = np.zeros(int((dur + 0.05) * SR))
    for k, n in enumerate(tones):
        x = sy.pluck(sy.midi(sy.nm(n) + 12 + up), dur, 1.0, bright=0.7, decay=0.985)
        i = int(k * 0.006 * SR)
        out[i:i + len(x)] += x[:len(out) - i]
    return out


def crash(dur=1.6):
    return sy.highpass(sy.noise(int(dur * SR)), 4500) * np.exp(-sy.tt(dur) / 0.4)


def rhythm(b, beat, chord, up=0, full=False, beats=4):
    """A bar of the band behind the tune."""
    root, fifth, tones = CHORDS[chord]
    for k in range(beats):
        n = sy.nm(root if k % 2 == 0 else fifth) + up
        b.play(beat + k, sy.upright_bass(sy.midi(n), BEAT * 0.8, 1.0), 0.27 if k % 2 == 0 else 0.22)
        if full:
            b.play(beat + k, sy.tuba(sy.midi(n), BEAT * 0.4, 1.0), 0.19 if k % 2 == 0 else 0.15)
        b.play(beat + k + 0.5, strum(tones, up), 0.34 if full else 0.26, 0.45)
        if k % 2:
            b.play(beat + k, clap(), 0.5 if full else 0.3, -0.15)
        else:
            b.play(beat + k, sy.kick(0.28, 1.0), 0.36 if full else 0.24)
    strings = [sy.nm(t) + up for t in tones]
    for i in range(beats * 4):
        accent = 1.0 if i % 4 == 0 else 0.72
        x = sy.pluck(sy.midi(strings[ROLL[i % 16]] + 12), 0.4, 1.0, bright=0.95, decay=0.99)
        b.play(beat + i / 4 + (0.02 if i % 2 else 0.0), x, (0.4 if full else 0.34) * accent, -0.45)
        if full:
            b.play(beat + i / 4, sy.brush(1.0), 0.3 if i % 4 == 2 else 0.13, 0.2)


def hit(b, beat, chord, up, gain=1.0):
    """All together, once."""
    root, _, tones = CHORDS[chord]
    r = sy.midi(sy.nm(root) + up)
    b.play(beat, sy.kick(0.4, 1.0), 0.55 * gain)
    b.play(beat, sy.snare(0.3, 1.0), 0.42 * gain)
    b.play(beat, sy.tuba(r, 0.35, 1.0), 0.3 * gain)
    b.play(beat, sy.upright_bass(r, 0.5, 1.0), 0.28 * gain)
    b.play(beat, strum(tones, up, 0.5), 0.6 * gain, -0.3)
    for k, n in enumerate(tones[1:]):
        b.play(beat, sy.fiddle(sy.midi(sy.nm(n) + 12 + up), 0.25, 1.0), 0.3 * gain, 0.2 + 0.15 * k)


def herd(b, beat, notes, dur, gain):
    """The cows, in the chord they were asked for."""
    voices = ["moozart", "cowleen", "moomaw", "sirloin", "cowpernicus"]
    for k, n in enumerate(notes):
        v = voices[k % len(voices)] if voices[k % len(voices)] in sy.VOICES else "moozart"
        x = sy.sung_moo(sy.midi(n), dur * (1 - 0.03 * k), v)
        b.play(beat + 0.03 * k, x / (np.abs(x).max() + 1e-9), gain, -0.6 + 1.2 * k / max(1, len(notes) - 1), loose=0.012)


def tune(noises=()):
    """The whole of it: (2, n) samples, from the co-op card coming up to the end. noises: [(seconds, samples, gain, pan)]."""
    b = Band()
    # the co-op card: a banjo on its own, a stamp, and somebody mooing over the fence
    for i in range(LEVELS * 4):
        s = sy.nm(CHORDS["G" if i < 12 else "D7"][2][ROLL[i % 16]]) + 12
        b.play(i / 4 + (0.02 if i % 2 else 0), sy.pluck(sy.midi(s), 0.42, 1.0, bright=0.95, decay=0.99), 0.52 if i % 4 else 0.66, -0.3)
    for k in range(LEVELS):
        b.play(k, sy.kick(0.28, 1.0), 0.34 + 0.05 * k)
        if k % 2:
            b.play(k, clap(), 0.2, -0.15)
    b.line(LEVELS - 1, [("D4", .5), ("F#4", .5)], sy.harmonica, 0.5, 0.2)
    # the levels
    for i, c in enumerate(["G", "C", "G", "D", "D7"]):
        rhythm(b, LEVELS + 4 * i, c, full=i == 4)
    at = LEVELS
    for bar in PLAIN:
        b.line(at, bar, sy.harmonica, 0.66, 0.18)
        at += 4
    b.line(at, RUN, sy.fiddle, 0.6, 0.3)
    b.line(at, RUN, sy.harmonica, 0.44, 0.1)
    # Everybody Out: they all stop, the herd has the chord, and the fiddler can't wait
    hit(b, STOP, "G", 0)
    b.play(STOP, crash(), 0.22, 0.2)
    herd(b, STOP + 0.75, [55, 59, 62, 67, 47], 2.8 * BEAT, 0.4)
    for k, g in ((4, 0.5), (4.5, 0.4), (5, 0.7), (5.25, 0.5), (5.5, 0.8), (5.75, 0.8)):
        b.play(STOP + k, sy.snare(0.16, 1.0), 0.55 * g, 0.1)
    b.line(STOP + 4, [("D4", .25), ("E4", .25), ("F#4", .25), ("G4", .25), ("A4", .25), ("B4", .25), ("C5", .25), ("C#5", .25)],
           sy.fiddle, 0.8, 0.3, up=UP, gate=1.0)
    # the herd: everybody, a tone up
    b.play(HERD, crash(), 0.24, 0.2)
    for i, (c, bar) in enumerate(zip(["G", "C", "G", "D", "C", "G"], FAST)):
        rhythm(b, HERD + 4 * i, c, UP, full=True)
        b.line(HERD + 4 * i, bar, sy.fiddle, 0.86, 0.3, up=UP)
        b.line(HERD + 4 * i, bar, sy.kazoo, 0.2, -0.1, up=UP)
        b.line(HERD + 4 * i, bar, sy.harmonica, 0.32, 0.05, up=UP - 12)
        for k in (0, 1.5, 3):
            b.play(HERD + 4 * i + k, sy.bell808(0.3, 1.0), 0.2, 0.55)
    # the run up
    rhythm(b, RISE, "D7", UP, full=True, beats=4)
    for i in range(16):
        b.play(RISE + 2 + i / 4, sy.snare(0.12, 1.0), 0.14 + 0.03 * i, 0.1)
    up16 = ["D4", "E4", "F#4", "A4", "D5", "C5", "A4", "F#4", "A4", "B4", "C5", "D5", "E5", "F#5", "G5", "A5"]
    b.line(RISE, [(n, .25) for n in up16], sy.fiddle, 0.8, 0.3, up=UP, gate=1.0)
    b.line(RISE + 4, [("A5", .5), ("B5", .5), ("C6", .5), ("C#6", .5)], sy.fiddle, 0.76, 0.3, up=UP)
    b.line(RISE, [("D3", 1), ("E3", 1), ("F#3", 1), ("A3", 1), ("B3", .5), ("C4", .5), ("C#4", .5), ("D4", .5)], sy.tuba, 0.2, 0.0, up=UP - 12)
    b.play(RISE + 4, sy.slide_whistle(420, 1500, 2 * BEAT), 0.24, -0.3)
    # shave and a haircut...
    b.play(END, crash(2.4), 0.3, 0.2)
    tag = [(0, "G4", "G", 1.0), (1, "D4", "G", 0.6), (1.5, "D4", "G", 0.6), (2, "E4", "C", 0.8), (3, "D4", "G", 0.8)]
    for k, n, c, g in tag:
        hit(b, END + k, c, UP, 0.8 * g)
        for inst, gain, o in ((sy.fiddle, 0.85, 12), (sy.kazoo, 0.2, 12), (sy.harmonica, 0.6, 0)):
            b.play(END + k, inst(sy.midi(sy.nm(n) + UP + o), BEAT * 0.5, 1.0), gain * (0.6 + 0.4 * g), 0.15)
    # ...two bits
    herd(b, END + 5, [sy.nm(n) + UP for n in ("A3", "D4", "F#4", "D3")], 0.8 * BEAT, 0.42)
    hit(b, END + 5, "D", UP, 0.45)
    herd(b, END + 6, [sy.nm(n) + UP for n in ("G3", "B3", "D4", "G2", "G4")], 2.4 * BEAT, 0.36)
    hit(b, END + 6, "G", UP, 1.0)
    b.play(END + 6, crash(2.0), 0.2, 0.2)
    b.play(END + 8.5, sy.bell808(0.5, 1.0), 0.16, 0.4)
    x = np.stack([b.left, b.right])
    # a barn's worth of room round it, and then the noises, dry
    n = x.shape[1]
    wet = np.stack([sy.reverb(ch, decay=0.9, wet=1.0, tone=4500)[:n] for ch in x])
    wet *= np.sqrt(np.mean(x ** 2)) / (np.sqrt(np.mean(wet ** 2)) + 1e-9)
    x = x + 0.16 * wet
    for secs, s, gain, pan in noises:
        i = round(secs * SR)
        s = s[:max(0, n - i)] / (np.abs(s).max() + 1e-9)
        a = (pan + 1) * math.pi / 4
        x[0, i:i + len(s)] += s * gain * math.cos(a) * 1.414
        x[1, i:i + len(s)] += s * gain * math.sin(a) * 1.414
    x = x[:, :round(LAST * BEAT * SR)]
    k = round(0.35 * SR)
    x[:, -k:] *= np.linspace(1, 0, k)
    return (np.tanh(x / np.abs(x).max() * 1.25) / math.tanh(1.25)).astype(np.float32)      # (a soft ceiling for the loudest hits)


if __name__ == "__main__":
    import wave
    a = tune()
    with wave.open(sys.argv[1], "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((a.T * 0.9 * 32767).astype("<i2").tobytes())
    print(f"{a.shape[1] / SR:.1f} s")
