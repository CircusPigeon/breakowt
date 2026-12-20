"""The tractor's exhaust puffs grow, then shrink away to nothing (they used to vanish at full size, near-black)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


class PuffTest(unittest.TestCase):
    def test_grows_then_shrinks_away(self):
        from breakowt.vehicle import PUFF_LIFE, puff_scale
        n = 60
        s = [puff_scale(PUFF_LIFE * i / n) for i in range(n + 1)]
        top = s.index(max(s))
        self.assertTrue(0 < top < n, "the biggest point is mid-life")
        self.assertTrue(all(a <= b + 1e-9 for a, b in zip(s[:top], s[1:top + 1])), "grows up to it")
        self.assertTrue(all(a >= b - 1e-9 for a, b in zip(s[top:], s[top + 1:])), "then shrinks")
        self.assertLess(max(s), 2.7)
        self.assertLess(s[-1], 0.05, "gone by the end, not popping out at full size")


if __name__ == "__main__":
    unittest.main()
