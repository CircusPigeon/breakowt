"""The --playtest notes (breakowt/playtest.py): a made-up sitting, and what the file says about it."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from breakowt.playtest import KEEP_EVERY, Log, clock  # noqa: E402


class PlaytestTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.log = Log(Path(self.tmp.name) / "playtests", now="2026-12-21 14.05.00")

    def text(self):
        return self.log.path.read_text(encoding="utf-8")

    def play(self, seconds):
        for _ in range(seconds):
            self.log.tick(1.0)

    def test_a_sitting(self):
        log = self.log
        log.step("Monday", "d1_wake")
        self.play(20)
        log.finished("d1_wake")
        log.step("Monday", "d1_shed")
        self.play(300)
        log.hint(1, "Look up.")
        log.caught("at x 4, z -9")
        self.play(45)
        log.note("leaves the game")
        t = self.text()
        self.assertIn("6:05 of play", t)
        self.assertIn("Stopped 5:45 into d1_shed (Monday).", t)
        self.assertIn("asks for a hint (1): Look up.", t)
        rows = [line.split() for line in t.split("longest first):\n")[1].split("\n\n")[0].splitlines()]
        self.assertEqual([r[2] for r in rows], ["d1_shed", "d1_wake"])
        self.assertEqual(" ".join(rows[0][3:]), "1 hint, 1 x caught (not finished)")
        self.assertEqual(rows[1][3:], [])

    def test_coming_back_to_a_step_carries_on_with_it(self):
        self.log.step("Monday", "d1_shed")
        self.play(10)
        self.log.note("the title screen")
        self.log.step("Monday", "d1_shed")
        self.play(10)
        self.log.finished("d1_shed")
        self.log.step("Monday", "d1_shed")          # the day again, from the start
        self.assertEqual([s[2] for s in self.log.steps], [20.0, 0.0])

    def test_pulling_the_plug_loses_at_most_half_a_minute(self):
        self.log.step("Friday", "d5_inside")
        self.play(600)
        said = self.text().split(" of play")[0].split("\n")[-1]
        minutes, seconds = said.split(":")
        self.assertGreaterEqual(int(minutes) * 60 + int(seconds), 600 - KEEP_EVERY - 1)

    def test_clock(self):
        self.assertEqual([clock(5), clock(65), clock(3725)], ["0:05", "1:05", "1:02:05"])


if __name__ == "__main__":
    unittest.main()
