"""What the game says is said to a player: nothing on screen sends them to a file, or talks about ports and routers.
(Ethan, of "COOP.md has ways round it": "Why would you mention coop.md ?? This is supposed to be a polished game!")
No game engine needed:  python -m unittest tools.test_plain_words"""
import ast
import re
import unittest
from pathlib import Path

GAME = Path(__file__).resolve().parents[1] / "breakowt"
SHOP_TALK = re.compile(r"\.(md|txt|py|log|json)\b|\bREADME\b|\bGitHub\b|\bports?\b|\brouters?\b|\bUDP\b|\bUPnP\b|\bNAT\b|\bIP\b|\baddress\b|"
                       r"\bserver\b|\bTailscale\b|\bconsole\b|\bPython\b|\bfolder\b|\btraceback\b|\bexception\b", re.I)
# ways of putting things that Ethan's pulled up, or that say nothing ("The others can still move, and so can Chuck": "weird").
# A line that says what's happening, or what to do, says it straight; the jokes are for the cows and Chuck
WORN = re.compile(r", and so (can|is|are|do|does|did|will) |\bvibes\b|held together (with|by) [\w ]+ and (hope|optimism|spite|prayer)|"
                  r"[Ii]t doesn't need to be\b|\bat things\. |\bLive a little\b", re.I)
# the words these are given aren't shown: they go in the log, are how to run it from a terminal, or are only for --debug
TOLD_TO_US = {"print", "say", "note", "add_argument", "check", "compile", "popup_sub"} | {f"{e}Error" for e in ("Value", "Runtime", "OS", "Attribute", "Type")}
OURS = {"netfind.py", "selftest.py", "playtest.py"}     # (netfind's notes on a router are for the log: coop.py has the words for players)


def shown(path):
    """[(line, words)]: every string in a file that reads like words and could get to the screen."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    ours = set()
    for n in ast.walk(tree):
        body = getattr(n, "body", None)
        if isinstance(body, list) and body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
            ours.add(id(body[0].value))         # (a docstring)
        if isinstance(n, ast.Call) and getattr(n.func, "id", getattr(n.func, "attr", "")) in TOLD_TO_US:
            ours |= {id(m) for m in ast.walk(n)}
    return [(n.lineno, n.value) for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in ours and re.search(r"[a-z] [A-Za-z]", n.value)]


class PlainWords(unittest.TestCase):
    def test_nothing_sends_a_player_to_a_file(self):
        found, read = [], 0
        for path in sorted(GAME.glob("*.py")):
            if path.name not in OURS:
                words = shown(path)
                read += len(words)
                found += [f"{path.name}:{line}: {s!r}" for line, s in words if SHOP_TALK.search(s)]
        self.assertGreater(read, 1500, "it's hardly reading anything")
        self.assertEqual(found, [])

    def test_no_worn_out_lines(self):
        self.assertEqual([f"{path.name}:{line}: {s!r}" for path in sorted(GAME.glob("*.py")) if path.name not in OURS
                          for line, s in shown(path) if WORN.search(s)], [])
        for s in ("The others can still move, and so can Chuck.", "It isn't deep. It doesn't need to be.",
                  "This stretch of railing is held together with baling twine and optimism."):
            self.assertTrue(WORN.search(s), s)

    def test_it_would_notice(self):
        for s in ("Your router won't let in anyone farther off. COOP.md has ways round it.", "the co-op port is already in use.",
                  "that address didn't work.", "Check free disk space and folder access."):
            self.assertTrue(SHOP_TALK.search(s), s)


if __name__ == "__main__":
    unittest.main()
