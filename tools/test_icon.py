"""The program's icon is the yellow sign off the trailer page, with nothing behind it, at every size Windows asks for.

    python -m unittest discover -s tools -p "test_icon.py"
"""
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from breakowt.texgen import app_icon, save_icon  # noqa: E402

SIZES = (256, 128, 64, 48, 40, 32, 24, 20, 16)


class IconTest(unittest.TestCase):
    def test_nothing_behind_the_sign(self):
        for n in SIZES + (512,):
            a = np.asarray(app_icon(n)).astype(int)
            self.assertEqual(a.shape, (n, n, 4))
            for y, x in ((0, 0), (0, -1), (-1, 0), (-1, -1)):
                self.assertEqual(a[y, x, 3], 0, f"{n}: a corner's filled in")
            solid = a[a[..., 3] > 200]
            red = (solid[:, 0] > 110) & (solid[:, 1] < 70)
            self.assertFalse(red.any(), f"{n}: red in it")

    def test_it_is_a_yellow_sign_that_fills_the_picture(self):
        for n in SIZES:
            a = np.asarray(app_icon(n)).astype(int)
            on = a[..., 3] > 128
            ys, xs = np.nonzero(on)
            self.assertLessEqual(xs.min(), n * 0.06 + 1)
            self.assertGreaterEqual(xs.max(), n * 0.94 - 2)
            yellow = on & (a[..., 0] > 200) & (a[..., 1] > 150) & (a[..., 2] < 110)
            dark = on & (a[..., :3].max(axis=-1) < 90)
            self.assertGreater(yellow.sum() / on.sum(), 0.3, f"{n}: yellow")
            self.assertGreater(dark.sum() / on.sum(), 0.15, f"{n}: the cow, the fence and the edge")

    def test_the_file_has_every_size(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "sign.ico"
            save_icon(p)
            with Image.open(p) as im:
                self.assertEqual(im.info["sizes"], {(n, n) for n in SIZES})


if __name__ == "__main__":
    unittest.main()
