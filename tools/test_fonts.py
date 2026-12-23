"""The game borrows its fonts from the computer it's on: the right ones on each system, and one style out of a .ttc."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from breakowt.engine import assets, fontfiles  # noqa: E402

# what a Mac has of the names the game has ever asked for (macOS 15, December 2026)
ON_A_MAC = ["Arial.ttf", "Arial Bold.ttf", "Impact.ttf", "Georgia.ttf", "Georgia Bold.ttf", "Georgia Italic.ttf", "Seravek.ttc",
            "SuperClarendon.ttc", "Rockwell.ttc", "Menlo.ttc", "Bradley Hand Bold.ttf", "Comic Sans MS.ttf", "Courier New.ttf",
            "Trebuchet MS.ttf", "Trebuchet MS Bold.ttf", "Times New Roman.ttf"]


def drawn(path, index=0):
    im = Image.new("L", (900, 60))
    ImageDraw.Draw(im).text((4, 4), "BREAKOWT Seven Days to Steak 47", font=ImageFont.truetype(str(path), 36, index=index), fill=255)
    return im


class FontTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def test_a_mac_gets_the_fonts_picked_for_it(self):
        """A Mac's disk doesn't tell impact.ttf from Impact.ttf, which is how the Windows list got as far as it did."""
        lower = {f.lower(): f for f in ON_A_MAC}
        real = fontfiles.find
        with mock.patch.object(assets.sys, "platform", "darwin"), mock.patch.object(assets, "FONT_DIR", self.dir), \
                mock.patch.object(fontfiles, "find", lambda n, dirs: lower.get(n.lower())), \
                mock.patch.object(fontfiles, "face_number", lambda src, style: 1), \
                mock.patch.object(fontfiles, "extract_face", lambda src, i, dst: None), \
                mock.patch.object(assets.shutil, "copyfile", lambda a, b: None):
            got = assets.setup_fonts()
        self.assertIs(fontfiles.find, real)
        self.assertEqual(got, {"ui": "Seravek-Bold.ttf", "body": "Seravek-Regular.ttf", "title": "SuperClarendon-Black.ttf",
                               "hand": "Bradley Hand Bold.ttf", "mono": "Menlo-Regular.ttf", "serif": "Georgia.ttf",
                               "serif_i": "Georgia Italic.ttf"})

    def test_capitals_do_not_matter(self):
        (self.dir / "CoopBL.ttf").write_bytes(b"x")
        found = fontfiles.find("COOPBL.TTF", [str(self.dir / "nowhere"), str(self.dir)])
        self.assertEqual(os.path.basename(found).lower(), "coopbl.ttf")
        self.assertIsNone(fontfiles.find("impact.ttf", [str(self.dir)]))

    def test_one_face_out_of_a_collection(self):
        """Every face of whatever collection this computer has comes out drawing exactly as it does in there."""
        src = next((p for n in ("cambria.ttc", "Seravek.ttc", "Menlo.ttc", "msgothic.ttc") if (p := fontfiles.find(n, assets.FONT_SEARCH))), None)
        if src is None:
            self.skipTest("no font collections on this computer")
        names = set()
        for i in range(2):
            style = ImageFont.truetype(src, 12, index=i).getname()
            out = self.dir / f"face{i}.ttf"
            fontfiles.extract_face(src, i, out)
            self.assertEqual(ImageFont.truetype(str(out), 12).getname(), style)
            self.assertEqual(drawn(out).tobytes(), drawn(src, i).tobytes())
            names.add(style)
        self.assertEqual(len(names), 2)
        self.assertIsNone(fontfiles.face_number(src, "No Such Style"))
        self.assertEqual(os.listdir(self.dir).count("face0.ttf.part"), 0)

    def test_a_broken_collection_is_passed_over(self):
        bad = self.dir / "Bad.ttc"
        for data in (b"", b"junk" * 10, b"ttcf" + b"\0\1\0\0" + b"\0\0\0\1" + b"\0\0\0\x10" + b"\0" * 4):
            bad.write_bytes(data)
            with mock.patch.object(assets, "FONT_SEARCH", [str(self.dir)]), mock.patch.object(assets, "FONT_DIR", self.dir):
                self.assertIsNone(assets._bring_font("Bad.ttc:Black"))


if __name__ == "__main__":
    unittest.main()
