"""Nothing jumps for a single frame: a talking cow's nod ends level, a Moo-dal's banner drops in from the top, and the
trailer's cuts are cuts (and trailer.py would notice if one weren't)."""
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]


class BlinkTest(unittest.TestCase):
    def test_nod_ends_level(self):
        from breakowt.models import talk_nod
        for fps in (30, 60, 144):
            left, nods = 0.9, []
            while left > -0.1:
                left -= 1 / fps
                nods.append(talk_nod(left))
            self.assertGreater(max(nods), 5, "it still nods")
            self.assertEqual(nods[-1], 0)
            end = nods[-int(fps * 0.2):]
            self.assertLess(max(abs(a - b) for a, b in zip(end, end[1:])), 80 / fps, "no jump at the end")

    def test_banner_only_drops(self):
        from breakowt.ui import BANNER_T, banner_y
        ys = [banner_y(BANNER_T - i / 60) for i in range(240)]
        self.assertGreater(ys[0], ys[-1] + 0.1, "it starts above its place")
        self.assertTrue(all(a >= b for a, b in zip(ys, ys[1:])), "and only comes down")

    def test_camera_cuts(self):
        import trailer_scenes as scenes
        keys = [(0.0, 0, 0, 90, 0), (2.12, 9, 0, 90, 0), (2.12, 20, 5, 0, 1), (3.0, 20, 6, 0, 1)]
        xs = [scenes.path_at(keys, i / 30)[0] for i in range(90)]
        self.assertTrue(all(x <= 9 or x == 20 for x in xs), "no frame between the two places")

    def test_a_blink_is_noticed(self):
        try:
            import film
        except ImportError:
            self.skipTest("needs PyAV")
        import numpy as np

        def clip(path, odd):
            w = film.Writer(path, 320, 180)
            for i in range(40):
                a = np.zeros((180, 320, 4), np.uint8)
                a[60:120, 40 + i:120 + i] = 200
                if i == odd:
                    a[:, 160:] = 120
                w.add(a.tobytes())
            w.close()
        with tempfile.TemporaryDirectory() as d:
            clip(Path(d) / "a.mkv", None)
            clip(Path(d) / "b.mkv", 20)
            self.assertEqual(film.blinks(Path(d) / "a.mkv"), [])
            self.assertEqual([i for i, _ in film.blinks(Path(d) / "b.mkv")], [20])


if __name__ == "__main__":
    unittest.main()
