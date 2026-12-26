"""The trailer's music, played by the farm's band (breakowt/band.py): the pasture's own tune under the story half, at the pace it's
cut to, and the same tune as a hoedown under the co-op half, at two beats a second, so that every cut in trailer_scenes.ALL
lands on a beat in both.

    python -B tools/trailer_music.py story.wav coop.wav

opening() starts on the title with a harmonica on its own. The band comes in on Chuck's headcount, stops dead for the barbecue, has the
fiddle out for the middle of the week, goes quiet when it's dark, and stops again for Sunday; from the tractor on it's the game's
Sunday fight. tune() is the co-op half: everything stops for Everybody Out's card and the herd has a chord to itself; then the lot
of them, a tone higher, to the end of the tune.

It's all written in beats. The noises (a butt, a hen, a moo) go on the frames they happen on, which trailer_scenes gives it."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from breakowt import synth as sy  # noqa: E402
from breakowt.band import (CHORDS, FAST, PLAIN, ROLL, RUN, UP16, Band, banjo, clap, crash, hit, jig, rhythm,  # noqa: E402
                           snare_roll, strum)

SR = sy.SR
FPS = 30
# ---- the story half: 58 frames to a bar, as the old trailer was cut. In beats, what the pictures turn to
STORY_FRAMES = 14.5
CARD, COUNT, OAK = 4, 8, 24
BBQ, HOLE, DUSK, HOUSE, FUSES, SUNDAY, FIGHT = (k + 1 / STORY_FRAMES for k in (36, 40, 56, 64, 72, 80, 86))      # (a frame late, all of them: so's the cut)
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


def opening():
    """The story half as far as the fight: (2, n) samples, FIGHT beats of it."""
    b = Band(FIGHT, STORY_FRAMES / FPS)
    # the title: somebody with a harmonica, leaning on a gate
    root = sy.midi(sy.nm("G2"))
    b.play(0, sy.upright_bass(root, 3.6 * b.beat, 1.0), 0.3)
    b.play(0, strum(CHORDS["G"][2], 0, 0.9), 0.55, -0.3)
    b.line(0.5, [("B4", .5), ("D5", .5), ("G5", 1.5), ("F#5", .5), ("D5", .5)], sy.harmonica, 0.5, 0.15)
    # the farm's sign: the banjo, a boot on the boards, and the tune's first two notes
    banjo(b, CARD, "G", 0.5, beats=3)
    banjo(b, CARD + 3, "D7", 0.5, beats=1)
    for k in range(4):
        b.play(CARD + k, sy.kick(0.28, 1.0), 0.32 + 0.05 * k)
        if k % 2:
            b.play(CARD + k, clap(), 0.22, -0.15)
    b.line(COUNT - 1, [("D4", .5), ("F#4", .5)], sy.harmonica, 0.5, 0.2)
    # Monday: the tune, and a fiddle under it from the oak on
    for i, (c, bar) in enumerate(zip(["G", "C", "G", "D", "Em", "C", "D"], sy.PASTURE_A)):
        at = COUNT + 4 * i
        rhythm(b, at, c, level=1.0 if at < OAK else 1.1)
        b.line(at, bar, sy.harmonica, 0.62, 0.15)
        if at >= OAK:
            b.second(at, bar, c, sy.fiddle, 0.42, 0.3)
    # the barbecue: they stop, on the wrong chord, and it's the fiddler who starts them again
    hit(b, BBQ, "Em", 0, 0.9)
    b.play(BBQ, sy.tuba(sy.midi(sy.nm("E2")), 1.6 * b.beat, 1.0), 0.3)
    for k, g in ((2, 0.3), (2.5, 0.25), (3, 0.4), (3.25, 0.3), (3.5, 0.5), (3.75, 0.5)):
        b.play(BBQ + k, sy.snare(0.14, 1.0), g, 0.1)
    b.line(BBQ + 2, [(n, .25) for n in ("G4", "A4", "B4", "C5", "D5", "E5", "F#5", "A5")], sy.fiddle, 0.7, 0.3, gate=1.0)
    # the middle of the week: the tune's other half, on the fiddle
    b.play(HOLE, crash(), 0.2, 0.2)
    for i, (c, bar) in enumerate(zip(["C", "D", "Bm", "Em"], sy.PASTURE_B)):
        at = HOLE + 4 * i
        rhythm(b, at, c, full=True, level=0.9)
        b.line(at, bar, sy.fiddle, 0.78, 0.3)
        b.second(at, bar, c, sy.harmonica, 0.4, 0.05)
    # it gets dark: the drums go home, and whoever's left goes on tiptoe
    for i, (c, bar) in enumerate(zip(["C", "D", "Am", "D7"], sy.PASTURE_B[4:])):
        at = DUSK + 4 * i
        root, fifth, _ = CHORDS[c]
        banjo(b, at, c, 0.26, dur=0.2, bright=0.6)
        for k in range(4):
            b.play(at + k, sy.upright_bass(sy.midi(sy.nm(root if k % 2 == 0 else fifth)), 0.45 * b.beat, 1.0), 0.28)
            b.play(at + k + 0.5, sy.woodblock(950 if k % 2 == 0 else 720), 0.1, 0.4)
        b.line(at, bar, sy.clarinet, 0.62, 0.1, up=-12)
        if at >= HOUSE:
            b.second(at, bar, c, sy.harmonica, 0.2, 0.3, up=-12)
    # the fuse box: one note, over and over, and a drum coming
    for i in range(16):
        b.play(FUSES + i / 2, sy.upright_bass(sy.midi(sy.nm("E2")), 0.35 * b.beat, 1.0), 0.24 + 0.008 * i)
    banjo(b, FUSES, "Em", 0.3)
    banjo(b, FUSES + 4, "Bm", 0.42)
    for k in range(8):
        b.play(FUSES + k, sy.woodblock(950 if k % 2 == 0 else 720), 0.16, 0.4)
    snare_roll(b, FUSES + 4, 4, 0.06, 0.5)
    b.line(FUSES + 4, [("B4", 1), ("C5", 1), ("C#5", 1), ("D5", .5), ("D#5", .5)], sy.fiddle, 0.5, 0.3, gate=1.0)
    # Sunday: down it comes, and then nothing but a boot
    hit(b, SUNDAY, "Em", 0, 1.0)
    b.play(SUNDAY, crash(2.2), 0.3, 0.2)
    b.play(SUNDAY, sy.tuba(sy.midi(sy.nm("E2") - 12), 2.4 * b.beat, 1.0), 0.32)
    for k, g in ((3, 0.35), (4, 0.42), (5, 0.5), (5.5, 0.55)):
        b.play(SUNDAY + k, sy.kick(0.3, 1.0), g)
    x = b.mix()[:, :round(FIGHT * b.beat * SR)]
    return _ceiling(x)


def tune(noises=()):
    """The co-op half: (2, n) samples, from the co-op card coming up to the end. noises: [(seconds, samples, gain, pan)]."""
    b = Band(LAST, BEAT)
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
        jig(b, HERD + 4 * i, c, bar, UP)
    # the run up
    rhythm(b, RISE, "D7", UP, full=True)
    for i in range(16):
        b.play(RISE + 2 + i / 4, sy.snare(0.12, 1.0), 0.14 + 0.03 * i, 0.1)
    b.line(RISE, [(n, .25) for n in UP16], sy.fiddle, 0.8, 0.3, up=UP, gate=1.0)
    b.line(RISE + 4, [("A5", .5), ("B5", .5), ("C6", .5), ("C#6", .5)], sy.fiddle, 0.76, 0.3, up=UP)
    b.line(RISE, [("D3", 1), ("E3", 1), ("F#3", 1), ("A3", 1), ("B3", .5), ("C4", .5), ("C#4", .5), ("D4", .5)], sy.tuba, 0.2, 0.0, up=UP - 12)
    b.play(RISE + 4, sy.slide_whistle(420, 1500, 2 * BEAT), 0.24, -0.3)
    # the end card: once more down the tune, everybody, and home
    b.play(END, crash(2.0), 0.28, 0.2)
    last = [("D6", .5), ("B5", .5), ("G5", .5), ("B5", .5), ("A5", .5), ("F#5", .5), ("D5", .5), ("F#5", .5)]
    rhythm(b, END, "G", UP, full=True, beats=2)
    rhythm(b, END + 2, "D7", UP, full=True, beats=2)
    b.line(END, last, sy.fiddle, 0.86, 0.3, up=UP)
    b.line(END, last, sy.harmonica, 0.4, 0.05, up=UP - 12)
    b.line(END, last, sy.kazoo, 0.16, -0.1, up=UP - 12)
    home = END + 4
    hit(b, home, "G", UP, 1.0)
    b.play(home, crash(2.4), 0.3, 0.2)
    root = sy.midi(sy.nm("G2") + UP)
    b.play(home, sy.upright_bass(root, 5 * BEAT, 1.0), 0.32)
    b.play(home, sy.tuba(root, 3.5 * BEAT, 1.0), 0.18)
    b.play(home, strum(CHORDS["G"][2], UP, 2.2), 0.7, -0.2)
    for n, pan in (("G5", 0.35), ("D5", 0.2), ("B4", 0.05)):
        x = sy.fiddle(sy.midi(sy.nm(n) + UP), 4 * BEAT, 1.0)
        b.play(home, x * np.minimum(1, np.linspace(1.5, 0, len(x))), 0.42, pan)
    b.play(home, sy.harmonica(sy.midi(sy.nm("G4") + UP), 3.5 * BEAT, 1.0), 0.34, 0.1)
    x = b.mix()
    n = x.shape[1]
    # the noises go on top, dry
    for secs, s, gain, pan in noises:
        lay(x, secs, s / (np.abs(s).max() + 1e-9), gain, pan)
    x = x[:, :round(LAST * BEAT * SR)]
    k = round(0.6 * SR)
    x[:, -k:] *= np.linspace(1, 0, k)
    return _ceiling(x)


def lay(x, secs, s, gain, pan=0.0):
    """One sound, mono, into x at that second."""
    i = max(0, round(secs * SR))
    s = s[:max(0, x.shape[1] - i)]
    a = (pan + 1) * math.pi / 4
    x[0, i:i + len(s)] += s * gain * math.cos(a) * 1.414
    x[1, i:i + len(s)] += s * gain * math.sin(a) * 1.414


def _ceiling(x):
    """As loud as it goes, with a soft top for the loudest hits."""
    return (np.tanh(x / np.abs(x).max() * 1.25) / math.tanh(1.25)).astype(np.float32)


if __name__ == "__main__":
    import wave
    for path, a in ((sys.argv[1], opening()), (sys.argv[2], tune())):
        with wave.open(path, "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes((a.T * 0.9 * 32767).astype("<i2").tobytes())
        print(f"{path}: {a.shape[1] / SR:.1f} s, by the bar", [round(float(10 * np.log10((a[:, i:i + SR * 2] ** 2).mean() + 1e-9)), 1)
                                                             for i in range(0, a.shape[1] - SR // 2, SR * 2)])
