"""Fixes for running Ursina in an OpenGL 3.2 core profile, which is the only modern GL macOS offers.

macOS hands out GLSL 1.40+ only in a core profile (boot.py asks for one there). Four things Ursina
relies on behave differently in a core profile, and each one blanks the screen or the text:

1. An entity with no texture still samples p3d_Texture0. With nothing bound, a core profile reads
   whatever was last on texture unit 0 (often a font page), so plain coloured shapes come out wrong.
   A 1x1 white texture at the lowest priority under the scene and the UI fills that gap; any entity
   with its own texture still wins.
2. Panda renders font glyphs into alpha-only textures, which a core profile samples as solid boxes.
   Giving the glyph background a (practically invisible) different colour makes Panda use RGBA pages.
3. Ursina marks entities TransparencyAttrib "dual", which Panda draws in two passes split by an
   alpha test. A core profile has no alpha test, so the first pass draws every pixel opaque: the
   UI's invisible full-screen fade cards cover the screen. The UI is forced to plain alpha blending
   (it's flat and drawn in order, so nothing needs the dual split there).
4. Ursina's full-screen camera.overlay quad (colour "clear", for its own fades; BREAKOWT never uses
   it) is drawn opaque and covers everything. It's switched off.

Reproduced and checked on Linux with BREAKOWT_GL_CORE=1 (Mesa core profile), and on GitHub's Macs (.github/workflows/mac.yml).
"""
from __future__ import annotations


def glyphs_in_colour(f):
    """Item 2 above, for one font. Cleared first: once it has drawn a letter Panda won't change its background, and a real
    Mac (an M1) crashed on the loading screen, where a title gets its font after its words."""
    ppu, lh = f.getPixelsPerUnit(), f.getLineHeight()
    f.clear()
    f.setBg((1, 1, 0.996, 0))
    f.setPixelsPerUnit(ppu)
    f.setLineHeight(lh)


def apply():
    from panda3d.core import PNMImage, Texture, TransparencyAttrib
    from ursina import Text, camera, scene

    img = PNMImage(1, 1, 4)
    img.fill(1, 1, 1)
    img.alphaFill(1)
    white = Texture("core_profile_white")
    white.load(img)
    scene.setTexture(white, -1000)
    camera.ui.setTexture(white, -1000)

    camera.overlay.enabled = False
    camera.ui.setTransparency(TransparencyAttrib.M_alpha, 1)

    if getattr(Text, "_core_profile_patched", False):
        return
    prop = Text.font
    orig = prop.fset

    def font_setter(self, value):
        orig(self, value)
        f = getattr(self, "_font", None)
        if f is not None and hasattr(f, "setBg") and tuple(f.getBg())[:3] == (1.0, 1.0, 1.0):
            glyphs_in_colour(f)
            if self.text:
                self.text = self.raw_text       # (its letters went with the old pages)

    Text.font = property(prop.fget, font_setter)
    Text._core_profile_patched = True
