"""Notes for watching somebody else play: `python main.py --playtest` (or BREAKOWT.exe --playtest).

Writes one plain text file per sitting into the game's own folder, under playtests/: how long each part took, when they
asked for a hint, where Chuck caught them, and what they were doing when they stopped. It stays on this computer:
nothing is sent anywhere, and without --playtest nothing is written.
"""
from __future__ import annotations

import time

from .engine import assets

DIR = assets.USER / "playtests"
KEEP_EVERY = 30.0       # seconds: a sitting that ends with the plug pulled is still right to within this


def clock(s):
    s = int(s)
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


class Log:
    def __init__(self, folder=None, now=None):
        folder = folder or DIR
        folder.mkdir(parents=True, exist_ok=True)
        self.started = now or time.strftime("%Y-%m-%d %H.%M.%S")
        self.path = folder / f"{self.started}.txt"
        self.t = 0.0            # seconds of play: the title and the pause menu don't count
        self.lines = []
        self.steps = []         # [day, step, seconds, hints, caught, knocked out, finished]
        self.cur = None
        self._saved = 0.0
        self.write()

    # ------------------------------------------------------------------
    def tick(self, dt):
        self.t += dt
        if self.cur is not None:
            self.cur[2] += dt
        if self.t - self._saved > KEEP_EVERY:
            self.write()

    def note(self, text):
        self.lines.append((self.t, text))
        self.write()

    def step(self, day, key):
        """They've started a part of the day (or come back to one they'd left)."""
        if self.cur is not None and self.cur[:2] == [day, key]:
            return
        self.cur = next((s for s in self.steps if s[:2] == [day, key] and not s[6]), None)
        if self.cur is None:
            self.cur = [day, key, 0.0, 0, 0, 0, False]
            self.steps.append(self.cur)
        self.note(f"{day}: starts {key}")

    def finished(self, key):
        if self.cur is not None and self.cur[1] == key:
            self.cur[6] = True
            took = self.cur[2]
            self.cur = None
            self.note(f"finishes {key} after {clock(took)}")

    def hint(self, level, text):
        self._count(3)
        self.note(f"asks for a hint ({level}): {text}")

    def caught(self, where):
        self._count(4)
        self.note(f"caught by Chuck {where}")

    def knocked_out(self):
        self._count(5)
        self.note("knocked out by Chuck")

    def _count(self, i):
        if self.cur is not None:
            self.cur[i] += 1

    # ------------------------------------------------------------------
    def report(self):
        out = [f"BREAKOWT playtest, {self.started}", f"{clock(self.t)} of play", ""]
        if self.cur is not None:
            out += [f"Stopped {clock(self.cur[2])} into {self.cur[1]} ({self.cur[0]}).", ""]
        if self.steps:
            out += ["Where the time went (longest first):"]
            for day, key, s, hints, caught, ko, done in sorted(self.steps, key=lambda s: -s[2]):
                bits = [f"{n} {what}{'s' if n != 1 and what == 'hint' else ''}" for n, what in
                        ((hints, "hint"), (caught, "x caught"), (ko, "x knocked out")) if n]
                out.append(f"  {clock(s):>8}  {day:<9} {key:<14} {', '.join(bits)}{'' if done else '  (not finished)'}"
                           .rstrip())
            out.append("")
        out += ["What happened:"] + [f"  {clock(t):>8}  {text}" for t, text in self.lines]
        return "\n".join(out) + "\n"

    def write(self):
        self._saved = self.t
        try:
            self.path.write_text(self.report(), encoding="utf-8")
        except OSError:
            pass        # a full disk or a read-only folder: the game matters more than the notes
