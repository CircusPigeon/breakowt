"""The view from inside a bush: leaves in the very corners of the screen only (Ethan: the frame round every edge
was too much). Clear in the middle and along the middle of every edge; something in each corner.

    python -m unittest tools/test_bushframe.py
"""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class BushFrame(unittest.TestCase):
    def setUp(self):
        from breakowt.bushview import leaf_frame_image
        self.a = np.asarray(leaf_frame_image())[..., 3].astype(np.float32) / 255.0
        self.h, self.w = self.a.shape

    def test_middle_and_edges_clear(self):
        a, h, w = self.a, self.h, self.w
        self.assertLess(a[h // 5: 4 * h // 5, w // 5: 4 * w // 5].max(), 0.01, "the middle of the screen is clear")
        # the middle of each edge: nothing there (the middle half of the top and bottom, the middle third of the sides)
        for strip in (a[:12, w // 4: 3 * w // 4], a[-12:, w // 4: 3 * w // 4],
                      a[h // 3: 2 * h // 3, :12], a[h // 3: 2 * h // 3, -12:]):
            self.assertLess(strip.max(), 0.01, "the middle of every edge is clear")

    def test_corners_have_leaves(self):
        a, h, w = self.a, self.h, self.w
        c = h // 8
        for corner in (a[:c, :c], a[:c, -c:], a[-c:, :c], a[-c:, -c:]):
            self.assertGreater(corner.mean(), 0.3, "each corner has leaves")

    def test_small(self):
        self.assertLess(self.a.mean(), 0.08, "the leaves cover only a little of the screen")


if __name__ == "__main__":
    unittest.main()
