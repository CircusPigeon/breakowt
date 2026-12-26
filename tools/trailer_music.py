"""The trailer's co-op half: the pasture's tune as a hoedown, played by the farm's band (breakowt/band.py) at two beats a second, so that
every cut in trailer_scenes.ALL lands on a beat. (The story half is the first trailer's own recording, tools/trailer_audio.m4a.)

    python -B tools/trailer_music.py coop.wav

Everything stops for Everybody Out's card and the herd has a chord to itself; then the lot of them, a tone higher, to the end of the
tune. It's all written in beats. The noises (a butt, a hen, a moo) go on the frames they happen on, which trailer_scenes gives it."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from breakowt import synth as sy  # noqa: E402
from breakowt.band import CHORDS, FAST, PLAIN, ROLL, RUN, UP16, Band, clap, crash, hit, rhythm, strum  # noqa: E402

SR = sy.SR
FPS = 30
# ---- the co-op half. In beats: the levels, everything stopping for the card, the herd, the run up to the end card, and the end
BEAT_FRAMES = 15
BEAT = BEAT_FRAMES / FPS
LEVELS, STOP, HERD, RISE, END, LAST = 4, 24, 30, 54, 60, 70
UP = 2                                      # semitones: the second half's key over the first's


def herd(b, beat, notes, dur, gain):
    """The cows, in the chord they were asked for."""
    voices = ["moozart", "cowleen", "moomaw", "sirloin", "cowpernicus"]
    for k, n in enumerate(notes):
        v = voices[k % len(voices)] if voices[k % len(voices)] in sy.VOICES else "moozart"
        x = sy.sung_moo(sy.midi(n), dur * (1 - 0.03 * k), v)
        b.play(beat + 0.03 * k, x / (np.abs(x).max() + 1e-9), gain, -0.6 + 1.2 * k / max(1, len(notes) - 1), loose=0.012)


def tune(noises=()):
    """The co-op half: (2, n) samples, from the co-op card coming up to the end. noises: [(seconds, samples, gain, pan)]."""
    b = Band(LAST, BEAT)
    # the co-op card: a banjo on its own, a stamp, and somebody mooing over the fence
    for i in range(LEVELS * 4):
        s = sy.nm(CHORDS["G" if i < 12 else "D7"][2][ROLL[i % 16]]) + 12
        b.play(i / 4 + (0.02 if i % 2 else 0), sy.pluck(sy.midi(s), 0.42, 1.0, bright=0.95, decay=0.99),
               (0.52 if i % 4 else 0.66) * min(1.0, 0.45 + i / 14), -0.3)          # (out of the black, not all at once)
    for k in range(LEVELS):
        b.play(k, sy.kick(0.28, 1.0), 0.2 + 0.05 * k)
        if k % 2:
            b.play(k, clap(), 0.16, -0.15)
    b.line(LEVELS - 1, [("D4", .5), ("F#4", .5)], sy.harmonica, 0.5, 0.2)
    # the levels
    for i, c in enumerate(["G", "C", "G", "D", "D7"]):
        rhythm(b, LEVELS + 4 * i, c, full=i == 4, low=0.5)
    at = LEVELS
    for bar in PLAIN:
        b.line(at, bar, sy.harmonica, 0.66, 0.18)
        at += 4
    b.line(at, RUN, sy.fiddle, 0.6, 0.3)
    b.line(at, RUN, sy.harmonica, 0.44, 0.1)
    # Everybody Out: they all stop, the herd has the chord, and the fiddler can't wait
    hit(b, STOP, "G", 0, 0.75, low=0.5)
    b.play(STOP, crash(), 0.08, 0.2)
    b.play(STOP, strum(CHORDS["G"][2], 0, 2.4), 0.4, -0.2)
    b.play(STOP, sy.upright_bass(sy.midi(sy.nm("G2")), 4 * BEAT, 1.0), 0.24)
    herd(b, STOP + 0.75, [55, 59, 62, 67, 47], 2.8 * BEAT, 0.3)
    for k, g in ((4, 0.5), (4.5, 0.4), (5, 0.7), (5.25, 0.5), (5.5, 0.8), (5.75, 0.8)):
        b.play(STOP + k, sy.snare(0.16, 1.0), 0.3 * g, 0.1)
    b.line(STOP + 4, [("D4", .25), ("E4", .25), ("F#4", .25), ("G4", .25), ("A4", .25), ("B4", .25), ("C5", .25), ("C#5", .25)],
           sy.fiddle, 0.6, 0.3, up=UP, gate=1.0)
    # the herd: a tone up, and no louder than they've been (band.jig without the kazoo, the cowbell and most of the tuba. Ethan: "the
    # music at the very end is a little too much [...] I meant like the last 20 seconds", which is from here)
    for i, (c, bar) in enumerate(zip(["G", "C", "G", "D", "C", "G"], FAST)):
        at = HERD + 4 * i
        rhythm(b, at, c, UP, full=True, level=0.8, low=0.3)
        b.line(at, bar, sy.fiddle, 0.6, 0.3, up=UP)
        b.line(at, bar, sy.harmonica, 0.34, 0.05, up=UP - 12)
    # the run up. From here they ease off
    rhythm(b, RISE, "D7", UP, full=True, level=0.72, low=0.2)
    b.line(RISE, [(n, .25) for n in UP16], sy.fiddle, 0.54, 0.3, up=UP, gate=1.0)
    b.line(RISE + 4, [("A5", .5), ("B5", .5), ("C6", .5), ("C#6", .5)], sy.fiddle, 0.46, 0.3, up=UP)
    b.line(RISE + 4, [("B3", .5), ("C4", .5), ("C#4", .5), ("D4", .5)], sy.upright_bass, 0.26, 0.0, up=UP - 12)
    # the end card: once more down the tune, and home
    last = [("D6", .5), ("B5", .5), ("G5", .5), ("B5", .5), ("A5", .5), ("F#5", .5), ("D5", .5), ("F#5", .5)]
    rhythm(b, END, "G", UP, beats=2, level=1.1)
    rhythm(b, END + 2, "D7", UP, beats=2, level=1.0)
    b.line(END, last, sy.fiddle, 0.56, 0.3, up=UP)
    b.line(END, last, sy.harmonica, 0.36, 0.05, up=UP - 12)
    home = END + 4
    b.play(home, sy.kick(0.4, 1.0), 0.2)
    root = sy.midi(sy.nm("G2") + UP)
    b.play(home, sy.upright_bass(root, 5 * BEAT, 1.0), 0.32)
    b.play(home, strum(CHORDS["G"][2], UP, 2.2), 0.6, -0.2)
    for n, pan in (("G5", 0.35), ("D5", 0.2), ("B4", 0.05)):
        x = sy.fiddle(sy.midi(sy.nm(n) + UP), 4 * BEAT, 1.0)
        b.play(home, x * np.minimum(1, np.linspace(1.5, 0, len(x))), 0.16, pan)
    b.play(home, sy.harmonica(sy.midi(sy.nm("G4") + UP), 3.5 * BEAT, 1.0), 0.24, 0.1)
    x = b.mix()
    n = x.shape[1]
    # the noises go on top, dry
    for secs, s, gain, pan in noises:
        lay(x, secs, s / (np.abs(s).max() + 1e-9), gain, pan)
    x = x[:, :round(LAST * BEAT * SR)]
    k = round(1.2 * SR)
    x[:, -k:] *= np.cos(np.linspace(0, math.pi / 2, k)) ** 2
    return _ceiling(x, 0.8)


def lay(x, secs, s, gain, pan=0.0):
    """One sound, mono, into x at that second."""
    i = max(0, round(secs * SR))
    s = s[:max(0, x.shape[1] - i)]
    a = (pan + 1) * math.pi / 4
    x[0, i:i + len(s)] += s * gain * math.cos(a) * 1.414
    x[1, i:i + len(s)] += s * gain * math.sin(a) * 1.414


def _ceiling(x, drive):
    """Up to full scale, with a soft top for the loudest hits. drive: how hard it's pushed into it."""
    return (np.tanh(x / np.abs(x).max() * drive) / math.tanh(drive)).astype(np.float32)


if __name__ == "__main__":
    import wave
    a = tune()
    with wave.open(sys.argv[1], "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((a.T * 0.9 * 32767).astype("<i2").tobytes())
    print(f"{a.shape[1] / SR:.1f} s, by the bar", [round(float(10 * np.log10((a[:, i:i + SR * 2] ** 2).mean() + 1e-9)), 1)
                                                  for i in range(0, a.shape[1] - SR // 2, SR * 2)])
