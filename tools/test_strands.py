"""The grass and the hay: blades and straws you can see, no seam where the picture repeats, and the farm no lighter or
darker for them."""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from breakowt import texgen  # noqa: E402


class StrandsTest(unittest.TestCase):
    def both(self):
        for name, mean in (("grass", texgen.GRASS_MEAN), ("hay", texgen.HAY_MEAN)):
            yield name, mean, np.asarray(getattr(texgen, "tex_" + name)()).astype(float)[..., :3]

    def test_them(self):
        for name, mean, a in self.both():
            with self.subTest(name):
                self.assertLess(np.abs(a.reshape(-1, 3).mean(0) - mean).max(), 4.0)
                g = a.mean(2)
                self.assertGreater(g.std(), 12.0)       # (the old grass was 11, and read as plain green)
                for axis in (0, 1):
                    inside = np.abs(np.diff(g, axis=axis)).mean()
                    seam = np.abs(np.take(g, 0, axis) - np.take(g, -1, axis)).mean()
                    self.assertLess(seam, inside * 1.5)


if __name__ == "__main__":
    unittest.main()
