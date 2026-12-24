"""Smoke swells and thins out to nothing: no popping in or out (the puffs used to be solid, and vanish at full size)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


class PuffTest(unittest.TestCase):
    def test_swells_and_thins_away(self):
        from breakowt.smoke import puff_alpha, puff_size
        n = 100
        size, thick = [puff_size(i / n) for i in range(n + 1)], [puff_alpha(i / n) for i in range(n + 1)]
        self.assertEqual((size[0], size[-1]), (0.0, 1.0))
        self.assertTrue(all(a <= b for a, b in zip(size, size[1:])), "it only ever gets bigger")
        self.assertEqual((thick[0], thick[-1]), (0.0, 0.0))
        self.assertLess(max(abs(b - a) for a, b in zip(thick, thick[1:])), 0.11, "and comes and goes smoothly")
        self.assertLess(thick[90], 0.05, "gone by the end, not cut off")


if __name__ == "__main__":
    unittest.main()
