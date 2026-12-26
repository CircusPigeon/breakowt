"""The trailer's sound: no crickets in it, and nothing starts or stops with a bang where its parts are joined.
python -B tools/test_trailersound.py"""
import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from scipy import signal

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import film  # noqa: E402
import trailer_scenes as ts  # noqa: E402
from breakowt import synth as sy  # noqa: E402


def chirping(x):
    """How much there is of what a cricket does: a pitch between 4.1 and 5.3 kHz that buzzes 45 times a second."""
    e = np.abs(signal.hilbert(signal.sosfilt(signal.butter(4, [4100, 5300], btype="band", fs=film.RATE, output="sos"), x)))
    return np.sqrt((signal.sosfilt(signal.butter(2, [40, 50], btype="band", fs=film.RATE, output="sos"), e) ** 2).mean())


class TrailerSound(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        shots = ts.used()
        cls.at = dict(zip([s[1] for s in shots], np.cumsum([0] + [s[3] for s in shots]) / ts.FPS))
        cls.total = sum(s[3] for s in shots)
        cls.x = ts.soundtrack(HERE / "trailer_audio.m4a", cls.total)

    def test_no_crickets(self):
        with mock.patch.object(sy, "_rng", np.random.default_rng(47)):
            bug = sy.loop_crickets()[:film.RATE * 4] * 0.252        # (as loud as the game has them)
        limit = chirping(bug) / 2
        for name in ("title", "farmhouse", "fusebox", "tractor", "boss"):
            i = round(self.at[name] * film.RATE)
            x = self.x[0][i:i + film.RATE * 4]
            self.assertLess(chirping(x), limit, name)
            self.assertGreater(chirping(x + bug), limit, "it wouldn't notice them")

    def test_the_joins(self):
        self.assertEqual(self.x.shape, (2, round(self.total / ts.FPS * film.RATE)))
        self.assertLess(np.abs(self.x).max(), 1.6)
        k = film.RATE // 10
        loud = np.sqrt((self.x[0][:self.x.shape[1] // k * k].reshape(-1, k) ** 2).mean(1))      # every tenth of a second
        black = round(self.at["card_coop"] * 10)
        fall = loud[black - 20:black + 9]
        self.assertLess(-np.diff(fall).min(), loud[:black].max() * 0.35, "it's cut off at the black")
        self.assertLess(loud[black + 9:black + 13].max(), 0.01, "the black isn't quiet")


if __name__ == "__main__":
    unittest.main()
