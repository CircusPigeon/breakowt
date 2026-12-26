"""The band's tunes (breakowt/band.py) go round without a join you could hear, come out of both speakers at one level with the tune on
top, and every piece of music the game asks for is one it makes.    python -B tools/test_band.py"""
import re
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from breakowt import band, synth as sy  # noqa: E402

TUNES = {"music_polka": (band.title_theme, 80 * 60 / 132), "music_farm": (band.pasture_theme, 152 * 60 / 96), "music_hoedown": (band.hoedown, 24.0)}


def db(x):
    return 10 * np.log10(np.mean(x ** 2) + 1e-12)


class Tunes(unittest.TestCase):
    def test_every_tune_the_game_plays_is_made(self):
        made = set(sy.catalog())
        for p in sorted((ROOT / "breakowt").glob("*.py")):
            for name in re.findall(r"[\"'](music_[a-z_]+)[\"']", p.read_text(encoding="utf-8")):
                if name not in ("music_", "music_locked", "music_box"):
                    self.assertIn(name, made, f"{p.name} plays {name}")

    def test_they_go_round(self):
        for name, (make, secs) in TUNES.items():
            with self.subTest(name):
                x = sy.master(name, make())
                self.assertEqual(x.shape, (2, round(secs * sy.SR)))
                self.assertLess(np.abs(x).max(), 0.9)
                # the step from the last sample to the first is no bigger than the steps round about it
                near = np.abs(np.diff(np.concatenate([x[:, -2000:], x[:, :2000]], axis=1), axis=1))
                self.assertLessEqual(np.abs(x[:, 0] - x[:, -1]).max(), near.max() * 1.0001)
                self.assertLess(np.abs(x[:, 0] - x[:, -1]).max(), 0.12)
                self.assertLess(abs(db(x[0]) - db(x[1])), 2.5, "one speaker's much louder than the other")
                bars = [db(x[:, i:i + 4 * sy.SR]) for i in range(0, x.shape[1] - 4 * sy.SR, 4 * sy.SR)]
                self.assertGreater(min(bars), max(bars) - 12, f"a hole in it: {np.round(bars)}")

    def test_you_can_hear_the_tune(self):
        """The same bar with the tune and without: it's worth at least as much as everything behind it."""
        for inst, gain, back in ((sy.harmonica, 0.66, band.rhythm), (sy.harmonica, 0.45, band.amble)):
            a, b = band.Band(4, 0.5), band.Band(4, 0.5)
            a.line(0, band.PLAIN[0], inst, gain)
            back(b, 0, "G")
            self.assertGreater(db(a.mix()), db(b.mix()), back.__name__)


if __name__ == "__main__":
    unittest.main()
