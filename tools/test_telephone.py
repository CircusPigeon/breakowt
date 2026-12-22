"""Saturday's game of telephone: walk every route from Hermes to Zeno and see what the herd ends up hearing."""
import sys
import unittest
from itertools import permutations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from breakowt import telephone as t  # noqa: E402

ROUTES = [r for n in range(len(t.MIDDLE) + 1) for r in permutations(t.MIDDLE, n)]


class TelephoneTest(unittest.TestCase):
    def test_only_the_two_mistakes_that_cancel_get_it_through(self):
        right = [set(r) for r in ROUTES if t.outcome(t.run(r)) == "right"]
        self.assertEqual(len(ROUTES), 16)
        self.assertEqual(right, [{"Cassandra", "Sisyphus"}] * 2)        # in either order

    def test_right_means_the_herd_hears_the_plan(self):
        for r in ROUTES:
            m = t.run(r)
            self.assertEqual(t.outcome(m) == "right", t.told(m) == " ".join(t.PLAN), r)

    def test_every_wrong_route_goes_wrong_its_own_way(self):
        self.assertEqual({t.outcome(t.run(r)) for r in ROUTES}, {"right", "wait", "fence", "chuck", "me"})
        for what in ("right", "wait", "fence", "chuck", "me"):
            self.assertTrue(hasattr(t.Telephone, "_" + what), what)

    def test_each_cows_way_with_it(self):
        m = t.fresh()
        self.assertEqual(t.recite(m), "Sunday, at dawn. Wait for the rooster. Then follow the tractor. Don't tell Chuck.")
        self.assertIn("Go and tell Chuck.", t.recite(t.pass_on(m, "Hermes")))
        self.assertEqual(t.recite(t.pass_on(t.pass_on(m, "Hermes"), "Cassandra")), t.recite(m))
        self.assertIn("follow me.", t.recite(t.pass_on(m, "Narcissus")))
        self.assertIn("Don't follow me, whatever you do.", t.recite(t.pass_on(t.pass_on(m, "Narcissus"), "Hermes")))
        self.assertEqual(t.told(m), "Sunday, at dawn. Wait for the rooster.")
        self.assertEqual(t.told(t.pass_on(m, "Sisyphus")), t.recite(m))
        self.assertEqual(m, t.fresh())                                  # nobody changed what you said, only what they said

    def test_everyone_is_in_the_herd_and_has_somewhere_to_stand(self):
        from breakowt.npc import HERD_NAMES, in_keep_clear
        from breakowt.world import PASTURE, in_pond
        self.assertEqual(set(t.SPOTS), {t.FIRST, t.LAST, *t.MIDDLE})
        for name in (*t.SPOTS, *t.CROWD):
            self.assertIn(name, HERD_NAMES[:42])
        x0, x1, z0, z1 = PASTURE
        for name, (x, z, _) in t.SPOTS.items():
            self.assertTrue(x0 + 2 < x < x1 - 2 and z0 + 2 < z < z1 - 2, name)
            self.assertFalse(in_pond(x, z, 1.0) or in_keep_clear(x, z), name)
        self.assertEqual(set(t.HOLDING), {t.LAST, *t.MIDDLE})
        self.assertEqual(set(t.IDLE), {t.LAST, *t.MIDDLE})


if __name__ == "__main__":
    unittest.main()
