"""A controller, without one: a pretend one's sticks, triggers and buttons, and the words on screen that change with it."""
import ast
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from breakowt import pad as pads  # noqa: E402
from breakowt.netfind import ALPHABET  # noqa: E402
from breakowt.pad import MENU, NAMES, PLAY, REPEAT_FIRST, TALK, Pad, spin  # noqa: E402

# a mention of a key, as the game's words make them
KEYISH = re.compile(r"\[(?:E|Q|R|M|H|C|F|G|Tab|Space|Enter|Esc|Shift)\]|\b(?:WASD|Shift|Tab|Esc|Enter|Space|Ctrl)\b|[Cc]lick|"
                    r"\bmouse\b|\barrow keys?\b|\bwheel\b|(?<![\w'\"-])[EQRHCFGMJ](?![\w'.\-:])")
# ... and what looks like one and isn't
NOT_KEYS = ("Personal Space", "Click. Ol' Bessie's empty", "'A + H, 1998'", "the wheel", "grinding wheel", "Invert mouse Y",
            "mouse down", "%Y%m%d")


class Pretend:
    """A controller to press the buttons of. axes and down are what it says; None: unplugged."""

    def __init__(self, style="xbox"):
        self.axes, self.down, self.name, self.there, self.shook = {}, set(), style, True, []

    def read(self):
        return (dict(self.axes), set(self.down)) if self.there else None

    def style(self):
        return self.name

    def shake(self, strong, weak):
        self.shook.append((strong, weak))


def held(style="xbox"):
    p = Pad(Pretend(style))
    p.source.down = {"a"}
    p.update(0.02)
    p.source.down = set()
    p.update(0.02)
    return p


class PadTest(unittest.TestCase):
    def test_nothing_until_its_touched(self):
        p = Pad(Pretend())
        self.assertEqual(p.update(0.02), [])
        self.assertTrue(p.connected)
        self.assertFalse(p.active)
        self.assertEqual(p.words("Press E to take it."), "Press E to take it.")
        p.source.axes = {"left_x": 0.15, "right_y": -0.1}       # a stick that doesn't quite come back to the middle
        p.update(0.02)
        self.assertFalse(p.active)
        self.assertEqual(p.move, (0.0, 0.0))

    def test_a_press_counts_once(self):
        p = Pad(Pretend())
        p.source.down = {"x"}
        self.assertEqual([p.update(0.02) for _ in range(3)], [["x"], [], []])
        p.source.down = set()
        p.update(0.02)
        p.source.down = {"x"}
        self.assertEqual(p.update(0.02), ["x"])

    def test_sticks(self):
        p = Pad(Pretend())
        p.source.axes = {"left_y": 1.0}
        p.update(0.02)
        self.assertEqual(p.move, (0.0, 1.0))
        p.source.axes = {"left_x": 0.7, "left_y": 0.7}          # right into the corner is no faster than straight on
        p.update(0.02)
        self.assertAlmostEqual(p.move[0] ** 2 + p.move[1] ** 2, 1.0, places=5)
        p.source.axes = {"left_y": 0.5}
        p.update(0.02)
        self.assertTrue(0.3 < p.move[1] < 0.5)
        p.source.axes = {"right_x": 1.0, "right_y": 1.0}
        p.update(0.02)
        right, up = p.look(0.1)
        self.assertTrue(right > 5 and up > 5)
        p.invert = True
        self.assertLess(p.look(0.1)[1], 0)

    def test_triggers(self):
        p = Pad(Pretend())
        got = []
        for v in (0.1, 0.45, 0.35, 0.45, 0.1, 0.9):             # wavering round the halfway mark is one pull, not two
            p.source.axes = {"right_trigger": v}
            got += p.update(0.02)
        self.assertEqual(got, ["rt", "rt"])
        q = Pad(Pretend())
        q.source.down = {"lt"}                                  # (one that has them as buttons)
        self.assertEqual(q.update(0.02), ["lt"])
        self.assertEqual(q.triggers, (1.0, 0.0))

    def test_gallop_ends_with_the_stick(self):
        p = held()
        p.source.axes = {"left_y": 1.0}
        p.update(0.02)
        p.gallop = True
        p.update(0.02)
        self.assertTrue(p.gallop)
        p.source.axes = {}
        p.update(0.02)
        self.assertFalse(p.gallop)

    def test_holding_a_direction_goes_again(self):
        p = held()
        p.source.axes = {"left_y": -1.0}
        p.update(0.02)
        self.assertEqual(p.held_direction(0.02), "down")
        self.assertIsNone(p.held_direction(0.02))
        self.assertEqual(p.held_direction(REPEAT_FIRST), "down")
        p.hush()                    # a menu opened while walking: nothing moves till the stick does
        self.assertIsNone(p.held_direction(5.0))
        p.source.axes = {}
        p.update(0.02)
        self.assertIsNone(p.held_direction(0.02))
        p.source.down = {"up"}
        p.update(0.02)
        self.assertEqual(p.held_direction(0.02), "up")

    def test_unplugged(self):
        p = held()
        p.source.axes = {"left_y": 1.0}
        p.update(0.02)
        p.source.there = False
        self.assertEqual(p.update(0.02), [])
        self.assertEqual((p.connected, p.active, p.move), (False, False, (0.0, 0.0)))

    def test_rumble_stops(self):
        p = held()
        p.rumble(0.5, 0.1)
        for _ in range(8):
            p.update(0.02)
        self.assertEqual(len(p.source.shook), 2)
        self.assertEqual(p.source.shook[-1], (0.0, 0.0))
        p.rumble_on = False
        p.rumble(0.5, 0.1)
        self.assertEqual(len(p.source.shook), 2)

    def test_every_button_has_a_name(self):
        for style, names in NAMES.items():
            for keys in (PLAY, MENU, TALK):
                self.assertLessEqual(set(keys), set(names), style)

    def test_typing(self):
        self.assertEqual(spin("", 1), "A")
        self.assertEqual(spin("", -1), "9")
        self.assertEqual(spin("AB", 1), "AC")
        self.assertEqual(spin("A9", 1), "AA")
        s = ""
        for ch in "K7":
            s += pads.JOIN[0]
            while s[-1] != ch:
                s = spin(s, 1, pads.JOIN)
        self.assertEqual(s, "K7")
        self.assertLessEqual(set(ALPHABET), set(pads.JOIN))


class WordsTest(unittest.TestCase):
    def test_nothing_is_said_twice(self):
        """E is the X button, and X is a key too (it swaps cows)."""
        from breakowt import ui
        p = Pad(Pretend())
        p.active = True
        was, ui.PAD = ui.PAD, p
        try:
            for s, want in (("[E] Talk to Moocrates", "[X] Talk to Moocrates"), ("[X] swap cows", "[Right stick click] swap cows")):
                once = ui.say(s)
                self.assertEqual(once, want)
                self.assertEqual(ui.say(once), want)
                self.assertEqual([ui.say(w) for w in once.split("\n")], [want])
        finally:
            ui.PAD = was

    def test_said_its_own_way(self):
        p = held()
        self.assertEqual(p.words("[E] Talk to Moocrates"), "[X] Talk to Moocrates")
        self.assertEqual(p.words("Moo at him (M), then press Q."), "Moo at him (Y), then press RB.")
        self.assertEqual(held("ps").words("[E] Talk to Moocrates"), "[Square] Talk to Moocrates")
        for s in ("Vitamin E is good for hooves.", "The Q is silent.", "Plan C", "", "A sentence. E."):
            self.assertEqual(p.words(s), s)

    def test_no_key_is_left_over(self):
        """Everything the game says that names a key names a button instead, for both kinds of controller."""
        found = 0
        for f in sorted((ROOT / "breakowt").glob("*.py")):
            if f.name in ("pad.py", "synth.py"):
                continue
            tree = ast.parse(f.read_text(encoding="utf-8"))
            quiet = set()           # what's written about the code, and the tables pad.rows reads
            for n in ast.walk(tree):
                body = getattr(n, "body", None)
                if isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.Module)) and body and isinstance(body[0], ast.Expr):
                    quiet.add(id(body[0].value))
                if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "").endswith("CONTROLS"):
                    quiet |= {id(c) for c in ast.walk(n.value)}
            for n in ast.walk(tree):
                s = n.value if isinstance(n, ast.Constant) else None
                if not isinstance(s, str) or id(n) in quiet or len(s) < 4 or not KEYISH.search(s) or any(x in s for x in NOT_KEYS):
                    continue
                found += 1
                for style in NAMES:
                    said = held(style).words(s)
                    self.assertNotEqual(said, s, f"{f.name}:{n.lineno}")
                    left = KEYISH.search(re.sub("|".join(sorted(map(re.escape, NAMES[style].values()), key=len, reverse=True)), "", said))
                    self.assertIsNone(left, f"{f.name}:{n.lineno} still says {left and left.group(0)!r}: {said!r}")
        self.assertGreater(found, 50)

    def test_the_controls_lists(self):
        from breakowt.coop import COOP_CONTROLS, SOLO_CONTROLS
        from breakowt.game import CONTROLS, control_rows
        rows = control_rows(CONTROLS + COOP_CONTROLS + SOLO_CONTROLS)
        self.assertEqual(Pad(Pretend()).rows(rows), rows)
        for style in NAMES:
            for (was, _), (now, _) in zip(rows, held(style).rows(rows)):
                self.assertNotEqual(was, now)
        # what a row says its button is, is what the button does
        for lists, does in ((CONTROLS, PLAY), (COOP_CONTROLS, pads.PLAY_COOP), (SOLO_CONTROLS, pads.PLAY_SOLO)):
            for key, _, keys in lists:
                m = re.fullmatch(r"\{(\w+)\}", pads.ROWS[key])
                if m and keys:
                    self.assertIn(does[m.group(1)], keys, key)


if __name__ == "__main__":
    unittest.main()
