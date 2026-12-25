"""Tests for the open farm's herd (breakowt/herdmind.py), on little farms made of walls.
No game engine needed:  python -m unittest tools.test_herdmind"""
import math
import random
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from breakowt import herdmind as hm  # noqa: E402

DT = 1 / 30


class Farm:
    """walls: (x0, x1, z0, z1) each. gate: the two ends of the one way through, if there is one."""
    R = 0.6

    def __init__(self, walls=(), gate=None):
        self.walls, self.gate, self.asked = walls, gate, 0

    def hit(self, x, z):
        r = self.R
        return any(a - r < x < b + r and c - r < z < d + r for a, b, c, d in self.walls)

    def move(self, x, z, dx, dz):
        if not self.hit(x + dx, z):
            x += dx
        if not self.hit(x, z + dz):
            z += dz
        return x, z

    def clear(self, ax, az, bx, bz):
        n = max(1, int(math.hypot(bx - ax, bz - az) / 0.4))
        return not any(self.hit(ax + (bx - ax) * i / n, az + (bz - az) * i / n) for i in range(n + 1))

    def path(self, ax, az, bx, bz):
        self.asked += 1
        if self.clear(ax, az, bx, bz):
            return [(bx, bz)]
        for ends in (self.gate, self.gate[::-1]) if self.gate else ():
            pts = [(ax, az), *ends, (bx, bz)]
            if all(self.clear(*p, *q) for p, q in zip(pts, pts[1:])):
                return pts[1:]
        return []


# a fence down x = 0 with a gate six metres wide in it, as the pasture's is
FENCE = ((-0.2, 0.2, -60.0, -3.0), (-0.2, 0.2, 3.0, 60.0))
GATE = ((-2.5, 0.0), (2.5, 0.0))


def bunch(n=42, x=-5.0, gap=2.2):
    return [(x - gap * (i // 7), gap * (i % 7 - 3), 0.0, i % 5 == 0) for i in range(n)]


def closest(herd):
    return min(math.hypot(a.x - b.x, a.z - b.z) for a in herd.cows for b in herd.cows if a.i < b.i)


class HerdTests(unittest.TestCase):
    def herd(self, spots, farm=None, seed=1):
        return hm.Herd(spots, farm or Farm(), random.Random(seed))

    def test_only_those_who_hear_come(self):
        h = self.herd([(0, 5, 0, False), (0, hm.HEARD + 2, 0, True)])
        self.assertEqual(h.moo(0, 0.0, 0.0), 1)
        self.assertEqual([c.state for c in h.cows], [hm.FOLLOW, hm.GRAZE])
        self.assertEqual(h.moo(0, 0.0, 0.0), 0)             # (she was coming already)
        self.assertEqual(h.following(0), 1)

    def test_whoever_mooed_last_leads(self):
        h = self.herd([(0, 0, 0, False)])
        h.moo(0, 0.0, 5.0)
        self.assertEqual(h.moo(1, 5.0, 0.0), 1)
        self.assertEqual((h.following(0), h.following(1)), (0, 1))

    def test_they_lose_interest(self):
        h = self.herd(bunch(7))
        h.moo(0, 0.0, 0.0)
        for _ in range(int((hm.LOYAL + 1) / DT)):
            h.step(DT, {0: (0.0, 0.0)})
        self.assertEqual(h.following(0), 0)

    def test_the_whole_herd_gets_through_a_gate(self):
        for seed in range(3):
            h, x, t, near = self.herd(bunch(), Farm(FENCE, GATE), seed), -3.0, 0.0, 9.0
            while t < 32.0:
                if round(t / DT) % 150 == 0:
                    h.moo(0, x, 0.0)
                x = min(28.0, x + 4.0 * DT)
                h.step(DT, {0: (x, 0.0)})
                near = min(near, closest(h))
                t += DT
            self.assertEqual(sum(c.x > 0 for c in h.cows), 42, f"seed {seed}")
            self.assertGreater(near, 0.8, f"seed {seed}: two of them walked through each other")
            self.assertGreater(closest(h), 1.1, f"seed {seed}: two of them are standing in each other")

    def test_out_through_a_hole_with_room_for_one(self):
        hole = ((-0.2, 0.2, -60.0, -1.1), (-0.2, 0.2, 1.1, 60.0))
        for seed in range(3):
            h, x, t = self.herd(bunch(24), Farm(hole, GATE), seed), -3.0, 0.0
            while t < 30.0 and h.out() < 24:
                if round(t / DT) % 150 == 0:
                    h.moo(0, x, 0.0)
                x = min(6.0, x + 4.0 * DT)
                h.step(DT, {0: (x, 0.0)})
                for c in h.cows:
                    if c.x > 1.4 and c.state != hm.OUT:
                        h.send_out(c, [(c.x + 40.0, c.z + (c.i % 9 - 4) * 3.0)])
                t += DT
            self.assertEqual(h.out(), 24, f"seed {seed}: still wedged in it after {t:.0f} s")

    def test_you_can_walk_back_through_them(self):
        # they've bunched up behind her at the gate, and she's forgotten something: against forty of them, coming her way
        for seed in range(3):
            h, x, z, t = self.herd(bunch(), Farm(FENCE, GATE), seed), 3.0, 0.0, 0.0
            h.moo(0, x, z)
            for _ in range(int(4 / DT)):
                h.step(DT, {0: (x, z)})
            while x > -14.0 and t < 20.0:
                nx = x - 4.0 * DT                   # (stopped by any of them that's in the way, as the player is)
                if all(math.hypot(c.x - nx, c.z - z) > 1.15 or abs(c.x - nx) > abs(c.x - x) for c in h.cows):
                    x = nx
                h.step(DT, {0: (x, z)})
                t += DT
            self.assertLess(t, 10.0, f"seed {seed}: still at x = {x:.1f}")

    def test_round_a_corner_they_go_the_way_you_went(self):
        # out of the gate, then back along the far side of the fence, where they can't see you
        h, farm = self.herd(bunch(14), Farm(FENCE, GATE)), None
        way, at, t = [(4.0, 0.0), (4.0, 25.0)], [-3.0, 0.0], 0.0
        while t < 30.0:
            if round(t / DT) % 150 == 0:
                h.moo(0, *at)
            if way:
                d = math.hypot(way[0][0] - at[0], way[0][1] - at[1])
                st = min(d, 4.0 * DT)
                if d > 1e-6:
                    at = [at[0] + (way[0][0] - at[0]) / d * st, at[1] + (way[0][1] - at[1]) / d * st]
                if d <= st:
                    way.pop(0)
            h.step(DT, {0: tuple(at)})
            t += DT
        self.assertEqual(sum(c.x > 0 and math.hypot(c.x - 4, c.z - 25) < 12 for c in h.cows), 14)

    def test_mooing_over_a_fence(self):
        # there's a way round: they find it. There isn't: they give up, and don't keep working it out
        spots = [(-3.0 - i, 15.0, 0.0, False) for i in range(4)]
        for gate, over in ((GATE, 4), (None, 0)):
            farm = Farm(FENCE if gate else ((-0.2, 0.2, -90.0, 90.0),), gate)
            h = self.herd(spots, farm)
            h.moo(0, 3.0, 15.0)
            for _ in range(int(15 / DT)):
                before = farm.asked
                h.step(DT, {0: (3.0, 15.0)})
                self.assertLessEqual(farm.asked - before, 2)
            self.assertEqual(sum(c.x > 0 for c in h.cows), over)
            self.assertLess(farm.asked, 40)

    def test_a_fright_spreads_and_passes(self):
        h = self.herd(bunch(42, gap=2.0) + [(60.0, 0.0, 0.0, False)])
        self.assertGreater(h.scare(-5.0, 0.0, 3.0), 0)
        most = 0
        for _ in range(int(12 / DT)):
            h.step(DT, {})
            most = max(most, sum(c.state == hm.BOLT for c in h.cows))
        self.assertGreater(most, 8)
        self.assertEqual(sum(c.state == hm.BOLT for c in h.cows), 0)
        self.assertEqual(h.cows[-1].state, hm.GRAZE)        # she was nowhere near it

    def test_a_bolting_cow_doesnt_run_at_a_wall_for_long(self):
        h = self.herd([(-3.0, 20.0, 0.0, False)], Farm(FENCE, GATE))
        h.bolt(h.cows[0], math.pi / 2, 3.0)
        stuck = 0
        while h.cows[0].state == hm.BOLT:
            h.step(DT, {})
            stuck += h.cows[0].speed < 0.5
        self.assertLess(stuck * DT, 1.2)

    def test_home_and_out(self):
        h = self.herd([(10.0, 0.0, 0.0, False), (12.0, 4.0, 0.0, False)], Farm(FENCE, GATE))
        self.assertTrue(h.send_home(h.cows[0], -10.0, 0.0))
        h.send_out(h.cows[1], [(20.0, 4.0), (30.0, 4.0)])
        self.assertFalse(h.send_home(h.cows[1], -10.0, 0.0))
        self.assertFalse(h.bolt(h.cows[1], 0.0))
        self.assertEqual(h.moo(0, 11.0, 2.0), 1)            # (one who's going home can be called back; one who's out can't)
        h.send_home(h.cows[0], -10.0, 0.0)
        for _ in range(int(12 / DT)):
            h.step(DT, {})
        self.assertLess(h.cows[0].x, -8.0)
        self.assertGreater(h.cows[1].x, 28.0)
        self.assertEqual(h.out(), 1)

    def test_packing(self):
        h = self.herd(bunch() + [(-77.9, 85.5, 359.9, True)])
        h.cows[3].state = hm.OUT
        s = hm.pack(h.cows, [(1.25, -2.5, 90.0, 200)])
        self.assertLess(len(s), 380)
        got = hm.unpack(s, 44)
        for c, (x, z, yaw, f) in zip(h.cows, got):
            self.assertAlmostEqual(c.x, x, delta=0.01)
            self.assertAlmostEqual(c.z, z, delta=0.01)
            self.assertLess(abs(hm.turn(c.yaw, yaw)), 1.5)
            self.assertEqual((f & 7, bool(f & 8)), (c.state, c.lie))
        self.assertEqual(got[43][3], 200)
        for bad in ("", "!!", "AAAA", None, 7, s[:-4], "\u00e9"):
            self.assertIsNone(hm.unpack(bad, 44), repr(bad))

    def test_its_quick(self):
        h = self.herd(bunch(), Farm(FENCE, GATE))
        h.moo(0, -3.0, 0.0)
        t = time.perf_counter()
        for _ in range(150):
            h.step(DT, {0: (-3.0, 0.0), 1: (5.0, 5.0)})
        self.assertLess((time.perf_counter() - t) / 150, 0.008)


if __name__ == "__main__":
    unittest.main()
