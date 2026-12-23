"""Other players' movement, drawn smoothly from places that come 20 times a second, unevenly (netproto.Glide)."""
import math
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from breakowt.netproto import Glide, clean_ms, clean_state, ms  # noqa: E402


def watch(path, secs=6.0, seed=1, lose=0.0, clock=5000.0):
    """path(t) -> (x, z, yaw), sent as the game sends it (on the first frame 50 ms after the last) down a line that takes
    20 to 45 ms, and drawn by somebody else at 60 frames a second: [(t, what's drawn)]."""
    rng = random.Random(seed)
    sent, t, last = [], 0.0, -1.0
    while t < secs:
        if t - last >= 0.05:
            last = t
            if rng.random() >= lose:
                sent.append((t + rng.uniform(0.020, 0.045), ms(t + clock), path(t)))
        t += 1 / 60 + rng.uniform(-0.002, 0.002)
    g, out, t, got = Glide(angles=(2,)), [], 0.0, None
    while t < secs:
        while sent and sent[0][0] <= t:
            got = sent.pop(0)
        if got:
            out.append((t, g.follow(got[1], got[2], 1 / 60)))
        t += 1 / 60
    return out


def speeds(out, since=1.0):
    return [math.hypot(b[0] - a[0], b[1] - a[1]) / (tb - ta) for (ta, a), (tb, b) in zip(out, out[1:]) if ta > since]


class GlideTests(unittest.TestCase):
    def test_a_steady_walk_looks_steady(self):
        for seed in range(5):
            v = speeds(watch(lambda t: (4.0 * t, 0.0, 0.0), seed=seed))
            self.assertGreater(min(v), 3.5)
            self.assertLess(max(v), 4.5)

    def test_even_with_some_lost(self):
        v = speeds(watch(lambda t: (4.0 * t, 0.0, 0.0), lose=0.1))
        self.assertGreater(sum(3.4 < x < 4.6 for x in v) / len(v), 0.93)

    def test_not_far_behind(self):
        for t, p in watch(lambda t: (4.0 * t, 0.0, 0.0)):
            if t > 1.0:
                self.assertLess(4.0 * t - p[0], 4.0 * 0.2)

    def test_stops_where_she_stops(self):
        out = watch(lambda t: (4.0 * min(t, 3.0), 0.0, 0.0))
        self.assertAlmostEqual(out[-1][1][0], 12.0, places=3)
        self.assertLess(max(p[0] for _, p in out), 12.0 + 4.0 * 0.11)

    def test_turns_the_short_way_round(self):
        out = watch(lambda t: (0.0, 0.0, (350.0 + 10.0 * t) % 360.0))
        d = [abs((b[2] - a[2] + 180) % 360 - 180) for (_, a), (_, b) in zip(out, out[1:])]
        self.assertLess(max(d), 1.0)

    def test_sent_back_to_the_start_isnt_a_slide(self):
        out = watch(lambda t: (0.0 if t < 3 else 40.0, 0.0, 0.0))
        self.assertTrue(all(p[0] in (0.0, 40.0) for _, p in out))

    def test_keeps_up_when_the_clocks_disagree(self):
        g = Glide()                     # (this end runs at half speed, then double: a test on a fake clock, or a slow computer)
        for speed in (0.5, 2.0):
            for i in range(400):
                t = i * 0.05 + (100.0 if speed == 2.0 else 0.0)
                p = g.follow(ms(t), (4.0 * t, 0.0), 0.05 * speed)
            self.assertLess(abs(4.0 * t - p[0]), 4.0 * 0.45)

    def test_an_old_one_changes_nothing(self):
        g = Glide()
        for i in range(5):
            g.feed(1000 + 50 * i, (float(i), 0.0), 1.0 + 0.05 * i)
        before = g.at(1.2)
        g.feed(1000, (99.0, 0.0), 1.21)
        self.assertEqual(g.at(1.2), before)

    def test_a_new_clock_starts_again(self):
        g = Glide()
        g.feed(50_000, (1.0, 0.0), 1.0)
        g.feed(200, (7.0, 0.0), 1.1)
        self.assertEqual(g.at(1.1), [7.0, 0.0])

    def test_what_comes_down_the_line_is_checked(self):
        self.assertEqual(clean_state({"at": 5})["at"], 5)
        for junk in (-1, 1.5, "5", True, None, 10 ** 12):
            self.assertNotIn("at", clean_state({"at": junk}))
        self.assertIsNotNone(clean_ms(ms(1e9)))


if __name__ == "__main__":
    unittest.main()
