"""Every character the game's words use can be drawn in the fonts it picks, or is swapped for one that can. (Cooper
Black, the titles' face on Windows, has no middle dot, so each day's card had an empty box in the middle of it.)"""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

DAY = "Moo-nday  \u00b7  6 days until steak"


class Face:
    """A font with only these characters."""

    def __init__(self, chars):
        self.chars = chars

    def getGlyph(self, code):
        class Glyph:
            @staticmethod
            def getCharacter():
                return code if chr(code) in self.chars else 0x25a1
        return Glyph()


class TextTest(unittest.TestCase):
    def test_swaps_only_what_the_font_lacks(self):
        from breakowt.ui import drawable
        plain, dotted = Face("\u2022"), Face("\u00b7\u2022")
        self.assertEqual(drawable(DAY, plain), "Moo-nday  \u2022  6 days until steak")
        self.assertEqual(drawable(DAY, dotted), DAY)
        self.assertEqual(drawable("plain words", plain), "plain words")
        self.assertEqual(drawable("", plain), "")

    def test_the_games_words_in_this_computers_fonts(self):
        from panda3d.core import DynamicTextFont, Filename
        from breakowt.engine import assets
        from breakowt.ui import STAND_INS, drawable, font_has
        used = set()
        for f in (ROOT / "breakowt").glob("*.py"):
            if f.name != "texgen.py":           # (signs are painted by PIL, in fonts of their own)
                used |= {c for c in f.read_text(encoding="utf-8") if ord(c) > 126}
        self.assertNotIn("\u00b7", used)        # (Ethan: "I dont like the circle title breaks")
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(assets, "FONT_DIR", Path(tmp)):
            fonts = {role: DynamicTextFont(Filename.fromOsSpecific(str(Path(tmp) / f)), 0)
                     for role, f in assets.setup_fonts().items()}
        self.assertLessEqual({"ui", "body", "title", "hand", "mono"}, set(fonts))
        for role, font in fonts.items():
            for c in used | set("".join(STAND_INS.values())):
                bad = [x for x in drawable(c, font) if not font_has(font, x)]
                self.assertFalse(bad, f"the {role} font can't draw {c!r}")

    def test_names_in_the_middle_of_a_sentence(self):
        from breakowt.items import ITEMS, the
        for name, said in (("Rubber Chicken", "the rubber chicken"), ("Chuck's Rubber Boot", "Chuck's rubber boot"),
                           ("Big Ajax's Lucky Horseshoe", "Big Ajax's lucky horseshoe"), ("Your Old Cowbell", "your old cowbell"),
                           ("Archimoodes' Plan", "Archimoodes' plan")):
            self.assertEqual(the(name), said)
        for v in ITEMS.values():
            self.assertNotRegex(the(v[0]), r"the (chuck|your|big ajax's|archimoodes)")

    def test_chuck_yells_about_what_he_throws(self):
        from breakowt.combat import BOSS_THROW
        for kind, lines in BOSS_THROW.items():
            self.assertTrue(lines, kind)
            for line in lines:
                others = [k for k in (*BOSS_THROW, "milk can", "feed bin") if k != kind and k in line.lower()]
                self.assertFalse(others, f"he throws a {kind} and yells {line!r}")



if __name__ == "__main__":
    unittest.main()
