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

    def test_pickups(self):
        """Chuck's and Dale's: they end up where the story has them, by driving there, and clear of the fence and the house."""
        out, away = lorry.pickup_out()
        ways = [(lorry.pickup_off(), (0.9, 120.0, 0.0)), (lorry.pickup_home(), (*lorry.NOSE_IN, 0.0)), (out, None), (away, (0.9, 120.0, 0.0)),
                (lorry.dales(0.6, 89.8, 90), (0.6, 89.8, 90.0)), (lorry.dales(-10.2, 92.6, 205), (-10.2, 92.6, 205.0))]
        for r, end in ways:
            for (x0, z0, h0, _), (x1, z1, h1, c) in zip(r.pts, r.pts[1:]):
                mid = (h0 + h1) / 2
                self.assertLess(abs((x1 - x0) * math.cos(mid) - (z1 - z0) * math.sin(mid)), 1e-6)
                self.assertLess(abs(c), 1.0 / lorry.P_TIGHT + 1e-6)
            for i in range(0, len(r.pts), 10):
                x, z, h, _ = r.at(i * lorry.STEP)
                for along in (-3.4, 2.4):
                    for side in (-1.2, 1.2):
                        a, b = math.sin(math.radians(h)), math.cos(math.radians(h))
                        cx, cz = x + a * along + b * side, z + b * along - a * side
                        self.assertLess(cx, 79.9)
                        self.assertFalse(43.5 < cx < 68.2 and 27.0 < cz < 48.0, f"through the house at {cx:.1f}, {cz:.1f}")
            if end:
                x, z, h, _ = r.at(r.length)
                self.assertLess(math.hypot(x - end[0], z - end[1]), 0.06)
                self.assertAlmostEqual((h - end[2] + 180) % 360, 180.0, delta=0.1)
        a, b = out.at(out.length), away.at(0.0)
        self.assertLess(math.hypot(a[0] - b[0], a[1] - b[1]), 0.01)

    def test_speeds(self):
        for r in self.routes():
            v = r.speeds(9.0)
            self.assertEqual(v[-1], 0.0)
            for a, b, (_, _, _, c) in zip(v, v[1:], r.pts):
                self.assertLess(a * a - b * b, 2 * lorry.BRAKE * lorry.STEP + 1e-6)
                self.assertLess(a * a * abs(c), lorry.GRIP + 1e-6)


if __name__ == "__main__":
    unittest.main()
