"""The cattle truck's routes: it only ever goes where its back axle's pointing, and it can stop from any speed."""
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from breakowt import lorry  # noqa: E402


class LorryTest(unittest.TestCase):
    def routes(self):
        came, back = lorry.to_the_gate()
        return came, back, lorry.to_the_plant(-11.5, -35.0)

    def test_ends_at_the_gate(self):
        came, back, _ = self.routes()
        x, z, h, _ = back.at(back.length)
        self.assertLess(math.hypot(x + 11.5, z + 35.0), 0.05)       # (trailer_scenes waits for it to be parked there)
        self.assertAlmostEqual(h, 90.0, delta=0.1)
        a, b = came.at(came.length), back.at(0.0)
        self.assertLess(math.hypot(a[0] - b[0], a[1] - b[1]), 0.01)

    def test_never_sideways_nor_too_tight(self):
        for r in self.routes():
            for (x0, z0, h0, _), (x1, z1, h1, c) in zip(r.pts, r.pts[1:]):
                mid = (h0 + h1) / 2
                self.assertLess(abs((x1 - x0) * math.cos(mid) - (z1 - z0) * math.sin(mid)), 1e-6)
                self.assertLess(abs(c), 1.0 / lorry.TIGHTEST + 1e-6)

    def test_speeds(self):
        for r in self.routes():
            v = r.speeds(9.0)
            self.assertEqual(v[-1], 0.0)
            for a, b, (_, _, _, c) in zip(v, v[1:], r.pts):
                self.assertLess(a * a - b * b, 2 * lorry.BRAKE * lorry.STEP + 1e-6)
                self.assertLess(a * a * abs(c), lorry.GRIP + 1e-6)


if __name__ == "__main__":
    unittest.main()
