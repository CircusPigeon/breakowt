"""The co-op Moo-dals and best times (breakowt/cooptally.py): games played through it by hand, block by block."""
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from breakowt import moodals as M  # noqa: E402
from breakowt.cooptally import CHASE, Tally  # noqa: E402

KEYS = ["cutters", "loft"]


def profile(path):
    """A real Moodals, saving to its own file, with nobody to show a banner to."""
    quiet = SimpleNamespace(play=lambda *a, **k: None, moodal_banner=lambda *a: None)
    M.SAVE_DIR = Path(path)
    return M.Moodals(SimpleNamespace(audio=quiet, ui=quiet, refresh_hotbar=lambda: None, knockables=[],
                                     save_failed=lambda *a: None))


class TallyTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.md = profile(tmp.name)
        self.pn = 0

    def got(self):
        return {m for m in self.md.data["unlocked"]}

    def tally(self, me=0, solo=False, keys=KEYS):
        self.t = 0.0
        return Tally(self.md, keys, lambda: me, solo)

    def play(self, ta, lv, secs, moos=(), cg=None, before=None, chase=-1, step=0.25, **more):
        """One level from its title to "Level cleared!". moos: (second, whose)."""
        count = dict(ta.moos or {"me": 0, 1: 0})
        cg0 = dict(before or {})
        for ph, length in (("intro", 1), ("play", secs), ("clear", 1)):
            self.pn += 1
            for i in range(int(length / step)):
                self.t += step
                now = i * step
                if ph == "play":
                    for s, who in moos:
                        if now <= s < now + step:
                            count[who] += 1
                gs = {"lv": lv, "ph": ph, "pn": self.pn, "tm": secs if ph == "clear" else int(now), "tt": 300,
                      "cg": cg if (cg and ph != "intro") else cg0, "ch": [0, 0, 0, 0, 0, "", 0, chase if ph == "play" else -1]}
                gs.update(more)
                ta.update(step, self.t, gs, dict(count), lambda: True)

    def test_a_clean_quick_level(self):
        self.play(self.tally(), 0, 90)
        self.assertEqual(self.got(), {"coop_clear", "coop_ghost", "coop_quiet", "coop_fast"})
        self.assertEqual(self.md.best_time("cutters", False), 90)
        self.assertIsNone(self.md.best_time("cutters", True))

    def test_a_loud_slow_one_where_you_get_caught(self):
        self.play(self.tally(), 0, 200, moos=[(20, "me")], cg={"0": 1})
        self.assertEqual(self.got(), {"coop_clear", "coop_martyr"})

    def test_a_night_on_the_open_farm(self):
        """How many got out is what counts, and it isn't one of the levels you play right through."""
        ta = self.tally(keys=KEYS + ["herd"])
        self.play(ta, 2, 90, ho=20, hn=42)
        self.assertEqual((self.got(), self.md.most_out(False), ta.note), (set(), 20, ""))
        self.play(ta, 2, 90, ho=21, hn=42)
        self.assertEqual((self.got(), ta.note), ({"coop_half"}, "Your most yet. It was 20."))
        self.play(ta, 2, 90, ho=3, hn=42)
        self.assertEqual((self.md.most_out(False), self.md.most_out(True), ta.note), (21, None, "Your most is 21."))
        self.assertIsNone(self.md.best_time("herd", False))
        self.play(ta, 0, 200)
        self.assertNotIn("coop_run", self.got())
        self.play(ta, 1, 200)
        self.assertIn("coop_run", self.got())
        self.assertEqual(self.md.best_time("run2", False), 300)

    def test_the_other_cow_being_caught_is_not_your_doing(self):
        self.play(self.tally(), 0, 200, moos=[(20, 1)], cg={"1": 1})
        self.assertEqual(self.got(), {"coop_clear"})

    def test_catches_from_an_earlier_level_are_not_this_ones(self):
        self.play(self.tally(), 1, 200, moos=[(20, 1)], cg={"0": 2}, before={"0": 2})
        self.assertEqual(self.got(), {"coop_clear", "coop_ghost"})

    def test_mooing_together_five_times(self):
        ta = self.tally()
        self.play(ta, 0, 200, moos=[(s, w) for s in (10, 30, 50, 70) for w in ("me", 1)] + [(90, "me"), (95, 1)])
        self.assertNotIn("coop_unison", self.got())     # four pairs, and two that weren't together
        self.play(ta, 1, 200, moos=[(10, 1), (10.3, "me")])
        self.assertIn("coop_unison", self.got())

    def test_one_moo_is_only_half_of_one_pair(self):
        ta = self.tally()
        self.play(ta, 0, 200, moos=[(10, "me"), (10.25, 1), (10.5, "me"), (10.75, 1)], step=0.125)
        self.assertEqual(self.md.data["counters"]["unison"], 2)

    def test_chuck_after_you_for_a_while(self):
        self.play(self.tally(), 0, CHASE - 2, chase=0)
        self.assertNotIn("coop_bait", self.got())
        self.play(self.tally(), 0, CHASE + 2, chase=1)      # he's after the other one
        self.assertNotIn("coop_bait", self.got())
        self.play(self.tally(), 0, CHASE + 2, chase=0)
        self.assertIn("coop_bait", self.got())

    def test_leg_ups_count_for_the_cow_underneath(self):
        ta = self.tally(me=0)
        self.play(ta, 1, 60, bu=[1, 0])                     # you went up: that one was hers
        self.assertNotIn("boosts", self.md.data["counters"])
        for _ in range(5):
            self.play(ta, 0, 60)
            self.play(ta, 1, 60, bu=[1, 1])
        self.assertIn("coop_boost", self.got())

    def test_the_whole_game_in_one_go(self):
        ta = self.tally()
        self.play(ta, 1, 150)
        self.assertNotIn("coop_run", self.got())
        self.play(ta, 0, 150)
        self.assertIn("coop_run", self.got())
        self.assertEqual(self.md.best_time("run2", False), 300)

    def test_a_levels_own_feat(self):
        ta = self.tally(keys=["tractor"])
        self.play(ta, 0, 150)
        self.assertNotIn("coop_tractor", self.got())
        ta = self.tally(keys=["tractor"])
        self.play(ta, 0, 150, bd=1)
        self.assertIn("coop_tractor", self.got())

    def test_only_a_better_time_is_kept_and_it_is_there_next_time(self):
        for secs, says in ((150, "your first time"), (130, "your best yet (was 2:30)"), (140, "your best: 2:10")):
            ta = self.tally()
            self.play(ta, 0, secs)
            self.assertEqual(ta.note, says)
        self.assertEqual(profile(self.dir).best_time("cutters", False), 130)

    def test_the_storys_honour_needs_no_friend(self):
        for m in M.MOODALS[:-2]:
            self.md.unlock(m[0])
        self.assertNotIn("all", self.got())
        self.md.unlock(M.MOODALS[-2][0])
        self.assertIn("all", self.got())
        self.assertEqual(self.md.rank(), "Moo-dal of Honor")

    def test_a_damaged_file_does_not_stop_the_game(self):
        for times in ([], {"cutters": 3}, {"cutters": {"duo": "x"}}, {"cutters": {"duo": -4}}):
            self.md.data["times"] = times if isinstance(times, dict) else {}
            self.assertIsNone(self.md.best_time("cutters", False))
            self.md.level_time("cutters", 100, False)
            self.assertEqual(self.md.best_time("cutters", False), 100)


if __name__ == "__main__":
    unittest.main()
