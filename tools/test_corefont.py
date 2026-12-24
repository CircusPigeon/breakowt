"""The Mac's fonts (engine/coreprofile): a title that already has its words can still be given its font. Panda won't change the
background of a font that has drawn a letter, and that was a crash on the loading screen of every real Mac."""
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


class CoreFont(unittest.TestCase):
    def test_font_that_has_drawn(self):
        import importlib.util
        from panda3d.core import Filename, FontPool, TextNode, getModelPath
        from breakowt.engine.coreprofile import glyphs_in_colour
        fonts = Path(importlib.util.find_spec("ursina").origin).parent / "fonts"
        getModelPath().appendPath(Filename.fromOsSpecific(str(fonts)))
        f = FontPool.loadFont(next(p.name for p in sorted(fonts.iterdir()) if p.suffix == ".ttf"))
        f.setPixelsPerUnit(37)
        t = TextNode("title")
        t.setFont(f)
        t.setText("BREAKOWT")
        t.generate()
        self.assertGreater(f.getNumPages(), 0)
        glyphs_in_colour(f)
        self.assertAlmostEqual(f.getBg()[2], 0.996, places=3)
        self.assertEqual(f.getPixelsPerUnit(), 37)
        t.setText("SEVEN DAYS")
        t.generate()
        self.assertGreater(f.getNumPages(), 0)


class CoreShaders(unittest.TestCase):
    def test_no_old_versions_left(self):
        """What the interface is drawn with, after boot's change: no version an M1 turns down."""
        os.environ.setdefault("BREAKOWT_SAVE_DIR", os.devnull)
        from breakowt.engine.boot import _shaders_for_core_profile
        from ursina.shaders.text_shader import text_shader
        from ursina.shaders.unlit_shader import unlit_shader
        from ursina.shaders.unlit_with_fog_shader import unlit_with_fog_shader
        _shaders_for_core_profile()
        for s in (text_shader, unlit_shader, unlit_with_fog_shader):
            for part in (s.vertex, s.fragment):
                self.assertIn("#version 150", part)
                self.assertNotIn("#version 130", part)


if __name__ == "__main__":
    unittest.main()
