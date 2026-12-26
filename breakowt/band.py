"""The farm's band: banjo, upright bass, a harmonica, a fiddle that can't wait, and whoever's clapping. The title screen, the
farm by day and co-op's way out are theirs, and so is the trailer (tools/trailer_music.py), so it all sounds like one place.

Everything's written out in beats. A Band is the tape they play onto: Band.play puts a sound down on a beat, and the
functions under it are what each of them does for a bar. The tunes at the bottom are the game's (synth.catalog has them)."""
from __future__ import annotations

import math

import numpy as np

from . import synth as sy

SR = sy.SR

# each chord: the bass's two notes, and what the banjo's four strings are holding
CHORDS = {"G": ("G2", "D2", ["G3", "B3", "D4", "G4"]), "C": ("C3", "G2", ["G3", "C4", "E4", "G4"]),
          "D": ("D2", "A2", ["F#3", "A3", "D4", "F#4"]), "D7": ("D2", "A2", ["F#3", "C4", "D4", "A4"]),
          "Em": ("E2", "B2", ["G3", "B3", "E4", "G4"]), "Bm": ("B2", "F#2", ["F#3", "B3", "D4", "F#4"]),
          "Am": ("A2", "E2", ["A3", "C4", "E4", "A4"]), "F": ("F2", "C3", ["A3", "C4", "F4", "A4"]),
          "G7": ("G2", "D2", ["G3", "B3", "D4", "F4"])}
ROLL = [0, 1, 3, 2, 0, 1, 3, 2, 1, 3, 2, 0, 1, 3, 2, 3]     # which string, sixteenth by sixteenth

# synth.PASTURE_A as a fiddler plays it once there's dancing
PLAIN = [[("B4", 1), ("D5", 1), ("G5", 1.5), ("F#5", .5)], [("E5", 1.5), ("D5", .5), ("C5", 1), ("E5", 1)],
         [("D5", 1.5), ("B4", .5), ("G4", 1), ("B4", 1)], [("A4", 2), ("D5", 1), ("C5", 1)]]
RUN = [("A4", .5), ("B4", .5), ("C5", .5), ("D5", .5), ("E5", .5), ("F#5", .5), ("A5", .5), ("F#5", .5)]
FAST = [[("B4", .5), ("D5", .5), ("G5", .5), ("F#5", .5), ("G5", .5), ("D5", .5), ("B4", .5), ("D5", .5)],
        [("E5", .5), ("G5", .5), ("E5", .5), ("C5", .5), ("E5", .5), ("D5", .5), ("C5", .5), ("E5", .5)],
        [("D5", .5), ("E5", .5), ("D5", .5), ("B4", .5), ("G4", .5), ("A4", .5), ("B4", .5), ("G4", .5)],
        [("A4", .5), ("B4", .5), ("A4", .5), ("F#4", .5), ("A4", 1), ("D5", 1)],
        [("C5", .5), ("E5", .5), ("G5", .5), ("E5", .5), ("D5", .5), ("F#5", .5), ("A5", .5), ("F#5", .5)],
        [("G5", .5), ("D5", .5), ("B4", .5), ("D5", .5), ("G5", 1), ("B5", 1)]]
UP16 = ["D4", "E4", "F#4", "A4", "D5", "C5", "A4", "F#4", "A4", "B4", "C5", "D5", "E5", "F#5", "G5", "A5"]


class Band:
    """`beats` of tape, `beat` seconds to the beat. loop: what runs off the end comes round again at the start."""

    def __init__(self, beats, beat, loop=False, seed=47):
        self.beats, self.beat, self.loop = beats, beat, loop
        self.n = round(beats * beat * SR)
        size = self.n if loop else self.n + 2 * SR
        self.left, self.right = np.zeros(size), np.zeros(size)
        self.rng = np.random.default_rng(seed)

    def play(self, beat, x, gain=1.0, pan=0.0, loose=0.004):
        """x at this beat. pan: -1 left to 1 right. loose: nobody's exactly on it (seconds)."""
        i = round((beat * self.beat + self.rng.uniform(-loose, loose)) * SR)
        a = (pan + 1) * math.pi / 4
        l, r = gain * math.cos(a) * 1.414, gain * math.sin(a) * 1.414
        size = len(self.left)
        if self.loop:
            i %= size
            while len(x):
                part = x[:size - i]
                self.left[i:i + len(part)] += part * l
                self.right[i:i + len(part)] += part * r
                x, i = x[len(part):], 0
            return
        i = max(0, i)
        x = x[:max(0, size - i)]
        self.left[i:i + len(x)] += x * l
        self.right[i:i + len(x)] += x * r

    def line(self, beat, notes, inst, gain, pan=0.0, up=0, gate=0.9):
        """A tune, [(note, beats)] with "R" for a rest, up so many semitones. Returns the beat it ends on."""
        for n, b in notes:
            if n != "R":
                self.play(beat, inst(sy.midi(sy.nm(n) + up), b * self.beat * gate, 1.0), gain, pan)
            beat += b
        return beat

    def second(self, beat, notes, chord, inst, gain, pan=0.0, up=0, gate=0.9):
        """The harmony under a bar of tune: the nearest note of the chord at least a third below."""
        tones = {sy.nm(t) % 12 for t in CHORDS[chord][2]}
        for n, b in notes:
            if n != "R":
                m = next(k for k in range(sy.nm(n) - 3, 0, -1) if k % 12 in tones)
                self.play(beat, inst(sy.midi(m + up), b * self.beat * gate, 1.0), gain, pan)
            beat += b
        return beat

    def mix(self, room=0.16):
        """Everybody, in a barn's worth of room: (2, n) samples."""
        x = np.stack([self.left, self.right])
        n = x.shape[1]
        wet = np.zeros_like(x)
        for ch, w in zip(x, wet):
            y = sy.reverb(ch, decay=0.9, wet=1.0, tone=4500)
            w += y[:n]
            if self.loop:
                tail = y[n:2 * n]
                w[:len(tail)] += tail
        wet *= np.sqrt(np.mean(x ** 2)) / (np.sqrt(np.mean(wet ** 2)) + 1e-9)
        return x + room * wet


# --------------------------------------------------------------------------
# what they play
# --------------------------------------------------------------------------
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


def rhythm(b, beat, chord, up=0, full=False, beats=4, level=1.0, roll=1.0, low=1.0):
    """A bar of the band behind the tune. full: the tuba (low: how much of it), brushes and everyone leaning on it."""
    root, fifth, tones = CHORDS[chord]
    for k in range(beats):
        n = sy.nm(root if k % 2 == 0 else fifth) + up
        b.play(beat + k, sy.upright_bass(sy.midi(n), b.beat * 0.8, 1.0), (0.27 if k % 2 == 0 else 0.22) * level)
        if full:
            b.play(beat + k, sy.tuba(sy.midi(n), b.beat * 0.4, 1.0), (0.19 if k % 2 == 0 else 0.15) * level * low)
        b.play(beat + k + 0.5, strum(tones, up), (0.34 if full else 0.26) * level, 0.45)
        if round(beat + k) % 2:
            b.play(beat + k, clap(), (0.5 if full else 0.3) * level, -0.15)
        else:
            b.play(beat + k, sy.kick(0.28, 1.0), (0.36 if full else 0.24) * level)
    banjo(b, beat, chord, (0.4 if full else 0.34) * level * roll, up, beats, brushed=full)


def banjo(b, beat, chord, gain, up=0, beats=4, brushed=False, dur=0.4, bright=0.95):
    """Three-finger rolls, sixteen to the bar."""
    strings = [sy.nm(t) + up for t in CHORDS[chord][2]]
    for i in range(beats * 4):
        accent = 1.0 if i % 4 == 0 else 0.72
        x = sy.pluck(sy.midi(strings[ROLL[i % 16]] + 12), dur, 1.0, bright=bright, decay=0.99)
        b.play(beat + i / 4 + (0.02 if i % 2 else 0.0), x, gain * accent, -0.45)
        if brushed:
            b.play(beat + i / 4, sy.brush(1.0), 0.3 if i % 4 == 2 else 0.13, 0.2)


def amble(b, beat, chord, level=1.0, bass=True, chop=True, brushes=False):
    """A bar with nobody in a hurry: the banjo picking in eighths, bass on one and three, and a strum in between."""
    root, fifth, tones = CHORDS[chord]
    strings = [sy.nm(t) for t in tones]
    for i, s in enumerate((0, 2, 1, 3, 0, 3, 2, 1)):
        x = sy.pluck(sy.midi(strings[s] + 12), 1.1, 1.0, bright=0.6, decay=0.994)
        b.play(beat + i / 2, x, (0.62 if i % 4 == 0 else 0.5) * level, -0.35, loose=0.007)
    for k in (0, 2):
        if bass:
            b.play(beat + k, sy.upright_bass(sy.midi(sy.nm(root if k == 0 else fifth)), b.beat * 1.7, 1.0), 0.36 * level)
        if chop:
            b.play(beat + k + 1, strum(tones, 0, 0.22), 0.36 * level, 0.45, loose=0.007)
        if brushes:
            b.play(beat + k + 1, sy.brush(1.0), 0.32 * level, 0.2)


def hit(b, beat, chord, up, gain=1.0, low=1.0):
    """All together, once."""
    root, _, tones = CHORDS[chord]
    r = sy.midi(sy.nm(root) + up)
    b.play(beat, sy.kick(0.4, 1.0), 0.55 * gain)
    b.play(beat, sy.snare(0.3, 1.0), 0.42 * gain)
    b.play(beat, sy.tuba(r, 0.35, 1.0), 0.3 * gain * low)
    b.play(beat, sy.upright_bass(r, 0.5, 1.0), 0.28 * gain)
    b.play(beat, strum(tones, up, 0.5), 0.6 * gain, -0.3)
    for k, n in enumerate(tones[1:]):
        b.play(beat, sy.fiddle(sy.midi(sy.nm(n) + 12 + up), 0.25, 1.0), 0.3 * gain, 0.2 + 0.15 * k)


def snare_roll(b, beat, beats, a=0.14, z=0.6):
    for i in range(beats * 4):
        b.play(beat + i / 4, sy.snare(0.12, 1.0), a + (z - a) * i / max(1, beats * 4 - 1), 0.1)


# --------------------------------------------------------------------------
# the game's tunes
# --------------------------------------------------------------------------
def title_theme():
    """The title screen (~36 s, round and round): a verse on the harmonica, again on the fiddle, the chorus with everybody,
    and a quiet bit on the clarinet."""
    b = Band(80, 60 / 132, loop=True)
    verse = [[("E5", .5), ("G5", .5), ("G5", .5), ("E5", .5)], [("D5", .5), ("F5", .5), ("F5", 1)],
             [("D5", .5), ("F5", .5), ("B4", .5), ("D5", .5)], [("C5", .5), ("E5", .5), ("E5", 1)],
             [("A5", .5), ("A5", .5), ("G5", .5), ("E5", .5)], [("F5", .5), ("D5", .5)], [("E5", .5), ("C5", .5)],
             [("D5", .5), ("E5", .25), ("D5", .25), ("B4", .5), ("G4", .5)], [("C5", 1), ("R", 1)]]
    under = [("C", 2), ("G7", 2), ("G7", 2), ("C", 2), ("F", 2), ("G7", 1), ("C", 1), ("G7", 2), ("C", 2)]
    chorus = [[("G4", 1), ("E4", .5), ("G4", .5), ("C5", .5), ("B4", .5), ("A4", .5), ("G4", .5)],
              [("A4", 1), ("F4", .5), ("A4", .5), ("C5", .5), ("A4", .5), ("F4", 1)],
              [("B4", 1), ("G4", .5), ("B4", .5), ("D5", .5), ("C5", .5), ("B4", .5), ("A4", .5)],
              [("G4", .5), ("E4", .5), ("C4", .5), ("E4", .5), ("G4", 1.5), ("R", .5)],
              [("E5", .5), ("D5", .5), ("C5", .5), ("D5", .5), ("E5", 1), ("C5", 1)],
              [("F5", .5), ("E5", .5), ("D5", .5), ("C5", .5), ("A4", 1), ("F4", 1)],
              [("G4", .5), ("A4", .5), ("B4", .5), ("C5", .5), ("D5", 1), ("B4", 1)],
              [("C5", .5), ("G4", .5), ("E4", .5), ("G4", .5), ("C5", 1.5), ("R", .5)]]
    bridge = [[("A4", 1), ("C5", 1), ("F5", 2)], [("E5", 1), ("D5", .5), ("C5", .5), ("G4", 2)],
              [("B4", 1), ("D5", 1), ("G5", 1), ("F5", 1)], [("E5", .5), ("D5", .5), ("C5", 1), ("D5", 1), ("B4", 1)]]
    at = 0
    for again in (False, True):
        for (c, n), bar in zip(under, verse):
            rhythm(b, at, c, beats=n, level=1.1 if again else 1.0)
            if again:
                b.line(at, bar, sy.fiddle, 0.7, 0.3)
                b.second(at, bar, c, sy.harmonica, 0.34, 0.05)
                b.line(at, bar, sy.kazoo, 0.13, -0.1)
            else:
                b.line(at, bar, sy.harmonica, 0.66, 0.18)
            at += n
    b.play(at, crash(), 0.2, 0.2)
    for i, bar in enumerate(chorus):
        c = "CFGC"[i % 4]
        rhythm(b, at, c, full=True)
        if i < 4:
            b.line(at, bar, sy.tuba, 0.2, -0.1, up=-12)
            b.line(at, bar, sy.fiddle, 0.6, 0.3, up=12)
            b.line(at, bar, sy.harmonica, 0.5, 0.1)
        else:
            b.line(at, bar, sy.fiddle, 0.8, 0.3)
            b.second(at, bar, c, sy.harmonica, 0.42, 0.05)
        b.line(at, bar, sy.kazoo, 0.17, -0.1)
        for k in (0, 1.5, 3):
            b.play(at + k, sy.bell808(0.3, 1.0), 0.12, 0.55)
        at += 4
    for bar, cs in zip(bridge, (["F"], ["C"], ["G7"], ["C", "G7"])):
        for k, c in enumerate(cs):
            n = 4 // len(cs)
            banjo(b, at + n * k, c, 0.26, beats=n)
            b.play(at + n * k, sy.upright_bass(sy.midi(sy.nm(CHORDS[c][0])), b.beat * (n - 0.4), 1.0), 0.28)
            b.play(at + n * k + 1, strum(CHORDS[c][2], 0, 0.3), 0.24, 0.45)
        b.line(at, bar, sy.clarinet, 0.62, 0.1)
        at += 4
    for k in (0.5, 0.75):
        b.play(at - 1 + k, sy.snare(0.12, 1.0), 0.3, 0.1)
    b.line(at - 2, [(n, .25) for n in ("G4", "A4", "B4", "C5", "D5", "E5", "F5", "G5")], sy.fiddle, 0.5, 0.3, gate=1.0)
    assert at == 80, at
    return b.mix(0.14)


def pasture_theme():
    """The farm by day (~95 s, round and round): the same tune the trailer has, by the same people, with nowhere to be."""
    A = ["G", "C", "G", "D", "Em", "C", "D", "G"]
    B = ["C", "D", "Bm", "Em", "C", "D", "Am", "D7"]
    b = Band(4 * 38, 60 / 96, loop=True)
    at = 0
    for i, c in enumerate(["G", "G", "C", "D"]):
        amble(b, at, c, bass=i > 1, chop=i > 1)
        at += 4
    for part, chords in enumerate((A, A, B, A)):
        for bar, c in zip(sy.PASTURE_B if part == 2 else sy.PASTURE_A, chords):
            amble(b, at, c, brushes=part > 0)
            if part == 0:
                b.line(at, bar, sy.harmonica, 0.45, 0.18)
            elif part == 1:
                b.line(at, bar, sy.flute, 0.33, 0.25)
                b.second(at, bar, c, sy.harmonica, 0.18, -0.05)
            elif part == 2:
                b.line(at, bar, sy.fiddle, 0.54, 0.3)
            else:
                b.line(at, bar, sy.harmonica, 0.43, 0.1)
                b.second(at, bar, c, sy.fiddle, 0.32, 0.35)
                banjo(b, at, c, 0.26)
                for k in (1, 3):
                    b.play(at + k, clap(), 0.12, -0.15)
            at += 4
    for k in range(2):
        amble(b, at, "G", bass=k == 0, chop=k == 0)
        at += 4
    b.line(at - 8, [("G4", 4), ("R", 4)], sy.harmonica, 0.4, 0.18)
    assert at == b.beats, at
    return b.mix(0.18)


def hoedown():
    """Out, with the cows (~24 s, round and round): co-op's victory, and the end of the trailer."""
    b, up = Band(48, 0.5, loop=True), 2
    b.play(0, crash(), 0.24, 0.2)
    for i, (c, bar) in enumerate(zip(["G", "C", "G", "D", "C", "G"], FAST)):
        jig(b, 4 * i, c, bar, up)
    at = 24
    for c, bar in zip(["G", "C", "G", "D"], PLAIN):
        rhythm(b, at, c, up, full=True)
        b.line(at, bar, sy.harmonica, 0.6, 0.1, up=up)
        b.second(at, bar, c, sy.fiddle, 0.5, 0.3, up=up)
        at += 4
    rhythm(b, at, "D7", up, full=True)
    b.line(at, RUN, sy.fiddle, 0.7, 0.3, up=up)
    b.line(at, RUN, sy.harmonica, 0.4, 0.1, up=up)
    at += 4
    rhythm(b, at, "D7", up, full=True)
    snare_roll(b, at + 2, 2, 0.14, 0.4)
    b.line(at, [(n, .25) for n in UP16], sy.fiddle, 0.8, 0.3, up=up, gate=1.0)
    return b.mix(0.16)


def jig(b, beat, chord, bar, up):
    """A bar of the tune with everybody dancing."""
    rhythm(b, beat, chord, up, full=True)
    b.line(beat, bar, sy.fiddle, 0.86, 0.3, up=up)
    b.line(beat, bar, sy.kazoo, 0.2, -0.1, up=up)
    b.line(beat, bar, sy.harmonica, 0.32, 0.05, up=up - 12)
    for k in (0, 1.5, 3):
        b.play(beat + k, sy.bell808(0.3, 1.0), 0.2, 0.55)
