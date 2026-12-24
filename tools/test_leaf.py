"""test_leaf.py -- a door standing open is solid: walked into, walked round, and looked through."""
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from breakowt.engine.physics import Physics  # noqa: E402

R = 0.55


class LeafTest(unittest.TestCase):
    def setUp(self):
        self.ph = Physics()
        self.leaf = self.ph.add_leaf(0.0, 0.0, 4.0, 0.0, 5.0)
        self.leaf.enabled = True

    def swing(self, deg):
        a = math.radians(deg)
        self.leaf.swing(math.cos(a), math.sin(a))

    def test_cant_be_walked_through(self):
        for deg in range(0, 360, 15):
            self.swing(deg)
            a = math.radians(deg)
            fx, fz = -math.sin(a), math.cos(a)              # straight at it
            for along in (0.5, 2.0, 3.5):
                x, z = math.cos(a) * along - fx * 2, math.sin(a) * along - fz * 2
                for _ in range(120):
                    x, z = self.ph.move(x, z, fx * 0.07, fz * 0.07, R)
                self.assertAlmostEqual(x * fx + z * fz, -(R + self.leaf.half), places=3)

    def test_slides_round_the_end(self):
        x, z = 3.8, -2.0
        for _ in range(200):
            x, z = self.ph.move(x, z, 0.03, 0.06, R)
        self.assertGreater(z, 1.0)

    def test_open_side_is_free(self):
        self.swing(105)
        self.assertEqual(self.ph.move(2.0, -1.0, 0.0, 2.0, R), (2.0, 1.0))

    def test_shoved_as_it_swings(self):
        x, z = 2.0, 1.5                     # stood where it's about to go
        for deg in range(0, 106, 2):
            self.swing(deg)
            nx, nz = self.ph.resolve(x, z, R)
            self.assertLess(math.hypot(nx - x, nz - z), 0.35)
            x, z = nx, nz
        self.assertFalse(self.ph.blocked_at(x, z, R - 0.001))

    def test_not_whoever_is_opening_it(self):
        x, z = 2.0, 1.5
        for deg in range(0, 106, 2):
            self.leaf.turn(deg, moving=True)
            x, z = self.ph.move(x, z, 0.0, 0.0, R, swept=False)
        self.assertEqual((x, z), (2.0, 1.5))

    def test_right_on_its_line(self):
        x, z = self.ph.resolve(2.0, 0.0, R)
        self.assertFalse(self.ph.blocked_at(x, z, R - 0.001))

    def test_sight(self):
        self.swing(90)
        self.assertFalse(self.ph.line_of_sight((-2, 1.5, 2), (2, 1.5, 2)))
        self.assertAlmostEqual(self.ph.raycast((-2, 1.5, 2), (2, 1.5, 2)), (2 - self.leaf.half) / 4)
        self.assertTrue(self.ph.line_of_sight((-2, 1.5, 4.5), (2, 1.5, 4.5)))      # past its end
        self.assertTrue(self.ph.line_of_sight((-2, 6.0, 2), (2, 6.0, 2)))          # over it
        self.leaf.enabled = False
        self.assertTrue(self.ph.line_of_sight((-2, 1.5, 2), (2, 1.5, 2)))


if __name__ == "__main__":
    unittest.main()
