"""HUD, dialogue box, menus and modal screens."""
from __future__ import annotations

import math
import weakref

from PIL import Image, ImageDraw
from panda3d.core import TextNode
from ursina import Button, Entity, Quad, Slider, Text, Texture, camera, color, destroy, mouse, window

from .engine.assets import tex
from .pad import spin
from . import texgen

C = color.rgba
PANEL = C(0.08, 0.07, 0.06, 0.78)
PANEL_LIGHT = C(0.16, 0.14, 0.12, 0.9)
CREAM = C(0.98, 0.95, 0.86, 1)
BRASS = C(0.98, 0.78, 0.25, 1)
DIM = C(0.75, 0.72, 0.65, 1)
RED = C(0.95, 0.3, 0.25, 1)
GREEN = C(0.5, 0.9, 0.45, 1)
# Headings and titles (the HUD's level/day name, title cards, menu and screen titles, the goal line, the counters
# and captions): brass yellow with a soft dark drop shadow. Ethan likes them yellow; what he didn't like was the sans
# font the small ones were set in (Candara/Arial), so every brass text is drawn in the title's face (YELLOW_FONT, set
# by UI from the "title" font: Cooper Black on Windows), whatever font its call asked for: see txt().
HEAD = BRASS
HEAD_SUB = BRASS
YELLOW_FONT = None
HEAD_SHADOW = (0.04, 0.025, 0.015, 0.8)
HEAD_SHADOW_OFF = 0.075     # a fraction of a line of the text, so the shadow scales with it

SPEAKER_COLORS = {
    "Moocrates": C(0.98, 0.7, 0.45, 1),
    "Archimoodes": C(0.8, 0.8, 1.0, 1),
    "Moogenes": C(1.0, 0.45, 0.4, 1),
    "Moothagoras": C(0.5, 0.85, 1.0, 1),
    "Epicowrus": C(0.75, 0.75, 0.75, 1),
    "Heifercleitus": C(0.9, 0.65, 0.95, 1),
    "Chuck": C(0.95, 0.85, 0.35, 1),
    "Dale": C(0.6, 0.85, 0.6, 1),
    "Cluckydides": C(1.0, 0.55, 0.2, 1),
    "You": C(1.0, 0.95, 0.9, 1),
    "Forty-Seven": C(1.0, 0.95, 0.9, 1),
    "Moodysseus": C(1.0, 0.95, 0.9, 1),
}


def makeover_ui():
    from .engine.shading import makeover_on
    return makeover_on()


def gradient_quad(parent, w, h, left, right, **kw):
    """A quad whose colour runs from `left` to `right` (r, g, b, a) across its width."""
    from ursina import Mesh
    m = Mesh(vertices=[(-0.5, -0.5, 0), (0.5, -0.5, 0), (0.5, 0.5, 0), (-0.5, 0.5, 0)],
             triangles=[(0, 1, 2), (0, 2, 3)],
             colors=[C(*left), C(*right), C(*right), C(*left)], static=True)
    return Entity(parent=parent, model=m, scale=(w, h), **kw)


def shade_box(parent, a, **kw):
    """A shade anchored at its top-left corner that fades out to the right and, over its last 40%, downward.
    Scale it to (w, h); it never ends in a hard edge."""
    from ursina import Mesh
    vs, cs = [], []
    for y, k in ((0, 1.0), (-0.6, 1.0), (-1, 0.0)):
        for x in (0, 1):
            vs.append((x, y, 0))
            cs.append(C(0, 0, 0, a * k) if x == 0 else C(0, 0, 0, 0))
    tris = [(0, 2, 3), (0, 3, 1), (2, 4, 5), (2, 5, 3)]
    m = Mesh(vertices=vs, triangles=tris, colors=cs, static=True)
    return Entity(parent=parent, model=m, **kw)


def panel(parent, x, y, w, h, col=PANEL, radius=0.02, origin=(0, 0), z=0):
    return Entity(parent=parent, model=Quad(radius=radius, aspect=w / h if h else 1), scale=(w, h),
                  position=(x, y, z), color=col, origin=origin)


# the controller, once there's a game (UI sets it): while it's what's being played with, words on screen that name a key
# name its button instead. WText does that for everything; whatever measures or wraps its words first asks say()
PAD = None
_keyed: dict = {}           # the texts on screen that name a key: id -> a weak reference


class Said(str):
    """Words that have had their keys changed to buttons, so nothing does it to them again: the X button (which is E) isn't
    the X key. What it's split into is the same."""
    __slots__ = ()

    def split(self, *how):
        return [Said(p) for p in str.split(self, *how)]


def say(s):
    if PAD is None or not isinstance(s, str) or isinstance(s, Said):
        return s
    out = PAD.words(s)
    return Said(out) if out != s else s


_GLYPH_W: dict = {}
_MEASURE_NODES: dict = {}


def text_width(s, scale=1.0, font=None):
    """How wide s is on screen (UI units) at a txt() scale: measured glyph by glyph, cached per font. Capitals
    and 'W's are a lot wider than 'i's, so a character count can't keep text inside a box."""
    f = font or Text.default_font
    tbl = _GLYPH_W.setdefault(str(f), {})
    node = _MEASURE_NODES.get(str(f))
    if node is None:
        # Text.get_width builds tagged Text: a literal '<' is interpreted as a tag and crashes
        # its alignment path. A TextNode measures the actual font without parsing story text.
        probe = Text("", font=f, use_tags=False, add_to_scene_entities=False)
        node = TextNode("ui_measure")
        node.setFont(probe.font)
        _MEASURE_NODES[str(f)] = node
        destroy(probe)
    w = 0.0
    for ch in s:
        cw = tbl.get(ch)
        if cw is None:
            cw = node.calcWidth(ch) * Text.size
            tbl[ch] = cw
        w += cw
    return w * scale


def wrap_to(s, width, scale=1.0, font=None):
    """Word-wrap s (keeping its own line breaks) so no line is wider than `width` at this scale."""
    s = say(s)
    out = []
    for para in s.split("\n"):
        line = ""
        for word in para.split(" "):
            cand = word if not line else line + " " + word
            if line and text_width(cand, scale, font) > width:
                out.append(line)
                line = word
            else:
                line = cand
            # A long password, code or inventory name must fit too.
            while text_width(line, scale, font) > width and len(line) > 1:
                cut = 1
                while cut < len(line) and text_width(line[:cut + 1], scale, font) <= width:
                    cut += 1
                out.append(line[:cut])
                line = line[cut:]
        out.append(line)
    return type(s)("\n".join(out))


def text_pages(s, width, height, scale=1.0, font=None):
    """Keep the chosen reading size: measure width, then page by the available line height."""
    whole = wrap_to(s, width, scale, font)
    lines = whole.split("\n")
    per = max(1, int(height / (0.031 * scale)))
    return [type(whole)("\n".join(lines[i:i + per])) for i in range(0, len(lines), per)]


def wrap_str(s, width):
    """Greedy word wrap by character count (keeps existing line breaks)."""
    if not width or not s:
        return s
    out = []
    for line in s.split("\n"):
        indent = line[:len(line) - len(line.lstrip(" "))]
        cur = indent
        for word in line.lstrip(" ").split(" "):
            if cur.strip() and len(cur) + 1 + len(word) > width:
                out.append(cur)
                cur = indent + word
            else:
                cur = f"{cur} {word}" if cur.strip() else cur + word
        out.append(cur)
    return "\n".join(out)


# what to draw instead when a font hasn't got a character. Each stand-in is in every face in assets.FONT_CHOICES
STAND_INS = {"\u00b7": "\u2022", "\u2014": "-", "\u2026": "...", "\u00b0": " deg"}
_has_glyph: dict = {}


def font_has(font, ch):
    """Whether this loaded font can draw the character (Panda draws an empty box for one it can't)."""
    key = (id(font), ch)
    if key not in _has_glyph:
        glyph = font.getGlyph(ord(ch))
        _has_glyph[key] = glyph is not None and glyph.getCharacter() == ord(ch)
    return _has_glyph[key]


def can_write(ch):
    """Whether the ordinary words' font has this character."""
    text_width("")
    return ch.isascii() or font_has(_MEASURE_NODES[str(Text.default_font)].getFont(), ch)


def drawable(s, font):
    """The text with any character the font hasn't got swapped for its stand-in: Cooper Black, the titles' face on
    Windows, has no middle dot, and every day's card has one ("Moo-nday  \u00b7  6 days until steak")."""
    if font is None or not isinstance(s, str) or s.isascii():
        return s
    return "".join(c if ord(c) < 127 or c not in STAND_INS or font_has(font, c) else STAND_INS[c] for c in s)


class WText(Text):
    """Text that re-wraps every time it is set (Ursina's wordwrap only applies once).

    Setting the same words again is free: the HUD sets its timer, prompt and labels every frame, nearly always to
    what they already say, and Ursina rebuilds the whole text (new nodes, glyph geometry, alignment) on every set.
    A set only counts as "the same" if the font, origin, line height and tags are too, so Ursina's own re-renders
    after one of those changes (it sets the text to itself) still go through."""
    _wrap_chars = None

    def _set_wrapped(self, value):
        said = say(value)
        sig = (value, said, self._wrap_chars, id(getattr(self, "_font", None)), tuple(getattr(self, "_origin", ()) or ()),
               getattr(self, "_line_height", 1), self.use_tags)
        if sig == getattr(self, "_wt_sig", None) and getattr(self, "raw_text", None) is getattr(self, "_wt_raw", 0):
            return
        if said != value or (PAD is not None and not isinstance(value, Said) and PAD.names_key(value)):
            self._wt_value = value              # to say again when a controller's picked up or put down
            _keyed[id(self)] = weakref.ref(self)
        elif id(self) in _keyed:
            del _keyed[id(self)]
        shown = drawable(said, getattr(self, "_font", None))
        Text.text_setter(self, wrap_str(shown, self._wrap_chars) if self._wrap_chars else shown)
        self._wt_sig, self._wt_raw = sig, self.raw_text

    text = property(Text.text_getter, _set_wrapped)


class HText(WText):
    """A heading: WText with a soft drop shadow, a second copy of the text just behind it and down-right. (Panda3D's
    own TextNode shadow drew over the glyphs in the UI's depth setup and made them look hollow.) The copy follows
    the text, colour (its alpha), font and origin whenever they're set."""
    _shadow = None

    def _shade(self):
        sh = self._shadow
        if sh is None:
            if not hasattr(self, "text_nodes"):
                return              # still in Text.__init__
            sh = self._shadow = WText("", parent=self, use_tags=False, add_to_scene_entities=False)
            sh.position = (HEAD_SHADOW_OFF * Text.size, -HEAD_SHADOW_OFF * Text.size, 0.002)
        new_font = False
        if getattr(self, "_font", None) is not None and getattr(sh, "_font", None) is not self._font:
            # the loaded font itself (Text's font setter takes a file name, and self.font is the loaded font):
            # a heading whose font changes after it has text (the HUD's goal line) used to crash here
            sh._font = self._font
            new_font = True
        if sh.origin != self.origin:
            sh.origin = self.origin
        a = self.color[3] if self.color is not None else 1.0
        r, g, b, sa = HEAD_SHADOW
        sh.color = C(r, g, b, sa * a)
        if new_font or sh.text != self.text:
            Text.text_setter(sh, self.text)

    def _set_wrapped(self, value):
        WText._set_wrapped(self, value)
        self._shade()

    text = property(Text.text_getter, _set_wrapped)

    def _set_color(self, value):
        Text.color_setter(self, value)
        self._shade()

    color = property(lambda self: getattr(self, "_color", None), _set_color)

    def _set_origin(self, value):
        Text.origin_setter(self, value)
        if self._shadow is not None:
            self._shadow.origin = value

    origin = property(Text.origin_getter, _set_origin)

    def _set_font(self, value):
        Text.font_setter(self, value)
        if self._shadow is not None:
            self._shadow.font = value

    font = property(Text.font_getter, _set_font)


def is_yellow(col):
    """Is this colour the brass yellow of the headings class (any alpha)?"""
    try:
        return abs(col[0] - BRASS[0]) < 0.02 and abs(col[1] - BRASS[1]) < 0.02 and abs(col[2] - BRASS[2]) < 0.02
    except (TypeError, IndexError):
        return False


def txt(parent, s, x, y, scale=1.0, col=CREAM, origin=(-0.5, 0.5), wrap=None, font=None, z=-0.01, tags=False,
        heading=False):
    if YELLOW_FONT is not None and is_yellow(col):
        font = YELLOW_FONT          # the yellow class is never in the sans fonts
    t = (HText if heading else WText)("", parent=parent, position=(x, y, z), scale=scale, color=col, origin=origin,
                                      use_tags=tags)
    if font:
        t.font = font
    t._wrap_chars = wrap
    if s:
        t.text = s
    return t


BANNER_T = 4.2      # seconds a Moo-dal's banner is up


def banner_y(left):
    """Where a Moo-dal's banner is with `left` seconds to go: it drops into place over the first 0.3. (It used to be
    made in place, so it showed there for one frame before it dropped in.)"""
    return 0.2 + max(0.0, left - (BANNER_T - 0.3)) * 0.4


def to_do(lines):
    """What's left to do off a list of goals, (text, done) each, one plain line per thing: nothing that's done, and not
    the goal of it all (done None, at the margin). Names indented under a thing go on the end of its line (tell the
    others: Moozart, Moomaw); a note indented under it is a line of its own, after the things to do."""
    out, notes = [], []
    under = None                        # the thing the indented ones belong to, while it's still to do
    for text, done in lines:
        words = text.strip()
        if text.startswith(" "):
            if done:
                continue
            if done is False and under is not None and " " not in words:
                out[under] += (", " if ": " in out[under] else ": ") + words
            else:
                notes.append(words)
        elif done is False:
            under = len(out)
            out.append(words)
        else:
            under = None
    return out + notes


TICKED, UNTICKED = "[x] ", "[ ] "


def checklist(lines):
    """Co-op's list on Tab's page, (text, colour) each: everything done so far, what's to do now and how, and any note about
    it (how long till the truck comes). lines as for to_do, off Coop._objective."""
    out = [(TICKED + t.strip(), DIM) for t, d in lines if d is True and not t.startswith(" ")]
    out += [(UNTICKED + t.strip(), CREAM) for t, d in lines if d is False and not t.startswith(" ")]
    return out + [(t.strip(), DIM) for t, d in lines if d is None and t.startswith(" ")]


def in_short(lines):
    """The same for the corner of the screen, as much as the story has there (Ethan: "story and coop should have similar
    corner text amount"): what's to do now, a short line each, and one note. The rest of a step comes after the colon, and
    that's on Tab's page and in H's hint, with the plan and what's been done."""
    todo = sum(1 for t, d in lines if d is False and not t.startswith(" "))
    rows = to_do([(t if t.startswith(" ") else t.split(": ")[0], d) for t, d in lines])
    return rows[:todo] + rows[todo:][-1:]


def fit(t, scale, room, font=None):
    """This text at this scale, or as much smaller as it has to be to go in that much room: how wide a line comes out is up
    to the font, and that's up to the computer (on a Mac "Level cleared!" went off both sides of the screen)."""
    w = max((text_width(ln, scale, font) for ln in (t.text or "").split("\n")), default=0.0)
    t.scale = scale * min(1.0, room / w) if w > 0 else scale


class UI:
    def __init__(self, g, fonts):
        global YELLOW_FONT, PAD
        PAD = g.pad
        _keyed.clear()
        self.g = g
        self.fonts = fonts
        self._ring, self._ring_on, self._ring_i = None, None, 0
        YELLOW_FONT = fonts.get("title")
        self.reading_scale = 1.0
        self.aspect = window.aspect_ratio
        A = self.aspect
        self.L = -A / 2
        self.R = A / 2
        self.root = Entity(parent=camera.ui)
        self.vignette = Entity(parent=self.root, model="quad", texture=tex("vignette"), scale=(A + 0.02, 1.02), z=1,
                               color=C(1, 1, 1, 1))
        self.hud = Entity(parent=self.root)
        self.modal = None
        self.modal_root = None
        self.toasts = []
        self.obj_box = (0.0, 0.0)       # the goals list, top left: its right edge and its bottom
        self.popup_t = 0.0
        self.bark_t = 0.0
        self.flash_t = 0.0
        self.flash_dur = 0.0
        self.title_t = 0.0

        # --- day header + objectives (top-left)
        self.day_text = txt(self.hud, "", self.L + 0.03, 0.47, 1.35, HEAD, font=fonts.get("title"), heading=True)
        self.day_sub = txt(self.hud, "", self.L + 0.03, 0.425, 0.85, CREAM, heading=True)   # (brass for the name, cream for the rest)
        self.obj_root = Entity(parent=self.hud)
        self.obj_lines, self.obj_coop = [], False
        self.obj_texts = [txt(self.obj_root, "", self.L + 0.03, 0.38 - i * 0.034, 0.95, CREAM, heading=True)
                          for i in range(9)]
        self.mk = makeover_ui()
        if self.mk:
            # a soft shade behind the header so it reads over a bright sky, and a brass rule under it
            # it grows with the objectives list (see set_objectives) and fades out at the bottom as well as the
            # right, so no line of text ever sits across its edge
            self.hud_shade = shade_box(self.hud, 0.42, x=self.L, y=0.5, z=0.02, scale=(0.7, 0.2))
            self.header_rule = Entity(parent=self.hud, model="quad", color=C(0.99, 0.96, 0.9, 0.45),
                                      scale=(0.24, 0.0025), x=self.L + 0.15, y=0.402)

        # --- crosshair + prompt
        self.cross = Entity(parent=self.hud, model=Quad(radius=0.5), scale=0.006, color=C(1, 1, 1, 0.6))
        self.prompt_bg = Entity(parent=self.hud, model=Quad(radius=0.3), color=C(0, 0, 0, 0.55), y=-0.12, scale=(0.3, 0.045),
                                enabled=False)
        if self.mk:
            self.prompt_bg.color = C(0.1, 0.08, 0.06, 0.72)
        self.prompt = txt(self.hud, "", 0, -0.12, 1.05, CREAM, origin=(0, 0))

        # --- popup subtitle (examine text, moo thoughts)
        self.popup_bg = Entity(parent=self.hud, model=Quad(radius=0.3), color=C(0, 0, 0, 0.5), y=-0.3, scale=(0.9, 0.06),
                               enabled=False)
        self.popup = txt(self.hud, "", 0, -0.3, 1.05, C(1, 1, 0.92, 1), origin=(0, 0), wrap=70)

        # --- bark line (farmer mutterings heard at a distance)
        self.bark_bg = Entity(parent=self.hud, model=Quad(radius=0.3), color=C(0, 0, 0, 0.45), y=0.34, scale=(0.9, 0.05),
                              enabled=False)
        self.bark = txt(self.hud, "", 0, 0.34, 1.05, SPEAKER_COLORS["Chuck"], origin=(0, 0), wrap=70)

        # --- meters (bottom-left: the hotbar grows leftwards from the bottom-right corner, so keep clear of it)
        self.stam_winded = False
        self.stam_bg = Entity(parent=self.hud, model="quad", color=C(0, 0, 0, 0.5), position=(self.L + 0.13, -0.465),
                              scale=(0.2, 0.01))
        self.stam = Entity(parent=self.hud, model="quad", color=C(0.95, 0.85, 0.5, 0.9), position=(self.L + 0.03, -0.465),
                           scale=(0.2, 0.01), origin=(-0.5, 0))
        self.susp_icon = txt(self.hud, "", 0, 0.415, 2.4, BRASS, origin=(0, 0), font=fonts.get("title"))
        self.susp_bg = Entity(parent=self.hud, model="quad", color=C(0, 0, 0, 0.5), position=(0, 0.375), scale=(0.24, 0.012))
        self.susp = Entity(parent=self.hud, model="quad", color=BRASS, position=(-0.12, 0.375), scale=(0, 0.012), origin=(-0.5, 0))
        self.hearts = txt(self.hud, "", self.L + 0.03, -0.38, 1.6, RED)
        # a standing reminder of where the journal, the map and hints live
        self.keys_hint = txt(self.hud, "[Tab] journal & map    [H] hint", self.L + 0.03, -0.432, 0.78,
                             C(0.85, 0.82, 0.75, 0.75))
        self.boss_name = txt(self.hud, "", 0, 0.46, 1.1, CREAM, origin=(0, 0))
        self.boss_bg = Entity(parent=self.hud, model="quad", color=C(0, 0, 0, 0.6), position=(0, 0.43), scale=(0.7, 0.018))
        self.boss_bar = Entity(parent=self.hud, model="quad", color=RED, position=(-0.35, 0.43), scale=(0.7, 0.018), origin=(-0.5, 0))
        for e in (self.susp_bg, self.susp, self.boss_bg, self.boss_bar):
            e.enabled = False

        # --- hotbar (bottom-right)
        self.hot_root = Entity(parent=self.hud)
        self.hot_slots = []
        # the counter line (top right): single player's Golden Clovers; anything else that needs a running count
        # (set_counter) uses the same element, so it sits under the co-op compass instead of on top of it
        self.clover_text = txt(self.hud, "", self.R - 0.03, 0.47, 0.95, HEAD_SUB, origin=(0.5, 0.5), heading=True)

        # --- compass (top right): N E S W round a little dial, turning with the camera, so "the south fence" means
        # something; the notch at the top is the way you're looking, and the yellow dot's the way you're going
        self.compass_on = False
        self.compass_heading = None
        self.compass = Entity(parent=self.hud, enabled=False)
        d = self.COMPASS_D
        Entity(parent=self.compass, model=Quad(radius=0.5), color=C(0.99, 0.96, 0.9, 0.35), scale=d + 0.006, z=0.01)
        Entity(parent=self.compass, model=Quad(radius=0.5), color=C(0.07, 0.06, 0.05, 0.72), scale=d, z=0.005)
        from ursina import Mesh
        # the notch: a small cream triangle on the rim, pointing down at the letter for the way you're facing
        Entity(parent=self.compass, model=Mesh(vertices=[(-0.5, 0.5, 0), (0.5, 0.5, 0), (0, -0.5, 0)],
                                               triangles=[(0, 2, 1)], static=True),
               color=C(0.99, 0.96, 0.9, 0.95), scale=(0.014, 0.01), y=d / 2 + 0.002, z=-0.004, double_sided=True)
        self.compass_letters = {}
        for b, letter in ((0, "N"), (90, "E"), (180, "S"), (270, "W")):
            self.compass_letters[b] = txt(self.compass, letter, 0, 0, 0.72, C(1.0, 0.45, 0.35, 1) if b == 0 else CREAM,
                                          origin=(0, 0), font=fonts.get("ui"), z=-0.003, heading=True)
        self.compass_pips = [Entity(parent=self.compass, model=Quad(radius=0.5), scale=0.0125, z=-0.006, enabled=False)
                             for _ in range(5)]
        self._pips = []
        self.set_compass_heading(0.0)
        self.set_compass(True)

        # --- toasts (top-right, under the compass and the counter: see _tr_layout)
        self.toast_root = Entity(parent=self.hud)       # (on the title screen it's on its own: show_hud)
        self.toast_top = 0.425

        # --- dialogue box (grows upward with the number of lines; see dlg_show)
        self.dlg = Entity(parent=self.root, enabled=False)
        self.dlg_deco = None
        if self.mk:
            # the makeover's dialogue box: a drop shadow, a brass frame, a warm panel, a speaker-coloured edge
            self.dlg_deco = dict(
                shadow=Entity(parent=self.dlg, model="quad", color=C(0, 0, 0, 0.35), z=0.006),
                frame=Entity(parent=self.dlg, model="quad", color=C(0.86, 0.66, 0.24, 0.9), z=0.004),
                accent=Entity(parent=self.dlg, model="quad", color=CREAM, z=-0.002),
                rule=Entity(parent=self.dlg, model="quad", color=C(0.98, 0.78, 0.25, 0.5), z=-0.002),
            )
        self.dlg_bg = Entity(parent=self.dlg, model=Quad(radius=0.02, aspect=1.25 / 0.2), scale=(1.25, 0.2), position=(0, -0.36),
                             color=C(0.12, 0.09, 0.07, 0.9) if self.mk else PANEL)
        # the speaker's name takes the speaker's colour (dlg_show), in the ui font: not one of the yellow class
        self.dlg_name = txt(self.dlg, "", -0.6, -0.27, 1.25, CREAM, font=fonts.get("ui"))
        self.dlg_text = txt(self.dlg, "", -0.6, -0.31, 1.18, CREAM, font=fonts.get("body"))
        self.dlg_hint = txt(self.dlg, "[Space]", 0.6, -0.44, 0.8, DIM, origin=(0.5, 0))
        self.dlg_top = -0.26
        self._dlg_quads = {}
        self.dlg_full = ""
        self.dlg_shown = 0.0
        self.dlg_speed = 55.0
        self._dlg_source = ""
        self.dlg_pages = [""]
        self.dlg_page = 0
        self.choice_root = Entity(parent=self.root, enabled=False)
        self.choice_items = []
        self.choice_sel = 0
        self.choice_result = None

        # --- cutscene letterbox, fader, flash, title cards
        self.lb_top = Entity(parent=self.root, model="quad", color=C(0, 0, 0, 1), scale=(A + 0.2, 0.12), y=0.56, z=-0.5)
        self.lb_bot = Entity(parent=self.root, model="quad", color=C(0, 0, 0, 1), scale=(A + 0.2, 0.12), y=-0.56, z=-0.5)
        self.lb = 0.0
        self.lb_target = 0.0
        self.flash_q = Entity(parent=self.root, model="quad", color=C(1, 0, 0, 0), scale=(A + 0.2, 1.2), z=-0.6)
        self.fader = Entity(parent=self.root, model="quad", color=C(0, 0, 0, 0), scale=(A + 0.2, 1.2), z=-0.8)
        self.fade_alpha = 0.0
        self.fade_col = (0, 0, 0)
        self.card_big = txt(self.root, "", 0, 0.04, 4.0, CREAM, origin=(0, 0), font=fonts.get("title"), z=-0.9,
                            heading=True)
        self.card_rows = [txt(self.root, "", 0, -0.06, 1.5, HEAD_SUB, origin=(0, 0), z=-0.9, heading=True) for _ in range(4)]
        self.card_small = self.card_rows[0]
        self.card_alpha = 0.0
        self.center_text = txt(self.root, "", 0, 0.0, 1.4, CREAM, origin=(0, 0), wrap=60, z=-0.95)
        self.hud_visible = True
        self.map_tex = None

    # ------------------------------------------------------------------
    # HUD setters
    # ------------------------------------------------------------------
    # ------------------------------------------------------------------
    # top right: compass (co-op), counter line, then toasts
    # ------------------------------------------------------------------
    COMPASS_D = 0.08        # the dial's diameter (UI units: the window is 1 tall)
    TR_TOP = 0.5 - 0.022    # top edge of whatever sits highest in the top-right corner

    def set_compass(self, on):
        """Show the compass, or hide it."""
        self.compass_on = bool(on)
        self.compass.enabled = self.compass_on
        self._tr_layout()

    def set_compass_heading(self, heading):
        """heading: the way the camera faces, in degrees clockwise from north (+z): Ursina's rotation_y. The letter
        for that direction goes to the top of the dial; east is to its right, as on a map turned to face that way."""
        h = heading % 360.0
        if self.compass_heading is not None and abs((h - self.compass_heading + 180) % 360 - 180) < 0.25:
            return
        self.compass_heading = h
        r = self.COMPASS_D / 2 - 0.0145
        for b, t in self.compass_letters.items():
            a = math.radians(b - h)
            t.x, t.y = r * math.sin(a), r * math.cos(a)

    def set_compass_pips(self, pips):
        """Dots on the rim: (which way, degrees from north; colour) each. The yellow one's where you're wanted next."""
        r = self.COMPASS_D / 2
        for i, e in enumerate(self.compass_pips):
            e.enabled = i < len(pips)
            if e.enabled:
                a = math.radians(pips[i][0] - (self.compass_heading or 0.0))
                e.x, e.y = r * math.sin(a), r * math.cos(a)
                e.color = C(*pips[i][1], 1)

    def compass_top_letter(self):
        """Which letter is nearest the top of the dial (for tests)."""
        return max(self.compass_letters.values(), key=lambda t: t.y).text

    def counter_shown(self):
        return bool(self.clover_text.text) and self.clover_text.enabled

    def set_counter(self, text):
        """The counter line in the top-right corner (Golden Clovers in single player). Reusable: anything that needs
        a count on screen sets it here, and it moves under the compass when that's showing."""
        self.clover_text.text = text or ""
        self._tr_layout()

    def _tr_layout(self):
        if self.compass_on:
            self.compass.position = (self.R - 0.03 - self.COMPASS_D / 2, self.TR_TOP - self.COMPASS_D / 2 - 0.003)
            y = self.TR_TOP - self.COMPASS_D - 0.018          # the counter goes just under the dial...
            self.toast_top = y - (0.045 if self.counter_shown() else 0.0)    # ...and toasts under both
        else:
            y = 0.47                                            # single player: the counter in the corner
            self.toast_top = 0.425
        self.clover_text.x, self.clover_text.y = self.R - 0.03, y

    def set_keys_hint(self, text):
        """The standing key reminder in the bottom-left corner (each mode sets its own)."""
        self.keys_hint.text = text or ""
        self.keys_hint.enabled = bool(text)

    def set_day(self, title, sub):
        # co-op sets this every frame (its sub carries the clock): rebuild the text only when it changes
        if self.day_text.text == title and self.day_sub.text == sub:
            return
        self.day_text.text, self.day_sub.text = title, sub
        fit(self.day_text, 1.35, self.OBJ_W + 0.1, self.fonts.get("title"))
        self._fit_rule()

    def _fit_rule(self):
        """The rule under the header runs the width of what's written over it (it was one length for all of them)."""
        if self.mk:
            w = max([t.width * t.scale_x for t in (self.day_text, self.day_sub) if t.text] or [0.0])
            self.header_rule.scale_x, self.header_rule.x = max(w, 0.001), self.L + 0.03 + w / 2

    OBJ_W = 0.6         # how wide the objectives list on the HUD may get

    def _shade_header(self):
        if getattr(self, "hud_shade", None) is not None:
            self.hud_shade.scale_y = max(0.2, 0.5 - self.obj_box[1] + 0.06)

    def set_objectives(self, lines, coop=False):
        """Top left, the same in the story and in co-op: what there is to do now, one plain line each. The whole list's on
        Tab's page, and in co-op that has the plan and how to do it as well."""
        self.obj_lines, self.obj_coop = lines, coop
        y, right = 0.38, self.L
        rows = in_short(lines) if coop else to_do(lines)
        for i, t in enumerate(self.obj_texts):
            t._wrap_chars = None
            if i < len(rows) and y > -0.05:
                body = wrap_to(say(rows[i]), self.OBJ_W, 0.95)
                t.text = body
                t.y = y
                y -= 0.031 * (body.count("\n") + 1) + 0.008      # (a gap between two things, none inside one)
                right = max(right, t.x + t.width * t.scale_x)
            else:
                t.text = ""
        self.obj_box = (right, y)
        self._shade_header()
        self._place_bark()

    def _place_bark(self):
        """Chuck's line goes across the top; under the goals if it's too long to go beside them."""
        w, h = self.bark_bg.scale_x, self.bark_bg.scale_y
        right, bottom = self.obj_box
        y = 0.34
        if -w / 2 < right + 0.015 and y - h / 2 < 0.4 and bottom < y + h / 2:
            y = min(y, bottom - h / 2 - 0.005)
        self.bark.y = self.bark_bg.y = y

    def message_over(self, x0, y0, x1, y1):
        """Whether one of the boxes that come up with something to read (the messages on the right, Chuck's line, the hint) is
        over any of this bit of the screen."""
        boxes = [(self.R - 0.03 - w, e.y - h / 2, self.R - 0.03, e.y + h / 2) for e, _, h, w in self.toasts]
        boxes += [(b.x - b.scale_x / 2, b.y - b.scale_y / 2, b.x + b.scale_x / 2, b.y + b.scale_y / 2)
                  for b in (self.bark_bg, self.popup_bg) if b.enabled]
        return any(x0 < b[2] and b[0] < x1 and y0 < b[3] and b[1] < y1 for b in boxes)

    def _under_bark(self, top, w, h):
        """Where a toast's top goes: `top`, or under Chuck's line if it's wide enough to run into it."""
        b = self.bark_bg
        if self.bark_t > 0 and self.R - 0.03 - w < b.scale_x / 2 + 0.015 and \
                top - h < b.y + b.scale_y / 2 + 0.01 and top > b.y - b.scale_y / 2 - 0.01:
            return b.y - b.scale_y / 2 - 0.012
        return top

    def keys_changed(self):
        """A controller's been picked up or put down: every text that names a key says it the other way."""
        for k, ref in list(_keyed.items()):
            t = ref()
            if t is None or t.is_empty():
                _keyed.pop(k, None)
            else:
                t.text = t._wt_value
        st = self._modal_state or {}
        if PAD.active:
            if self.modal in ("pause", "menu") and st.get("buttons") and st.get("sel") is None:
                self._menu_hl(0)
        elif self._ring is not None and not self._ring.is_empty():
            destroy(self._ring)

    def set_prompt(self, text):
        if text:
            text = say(text)
            self.prompt.text = text
            w = max(0.22, text_width(text, 1.05) + 0.06)
            self.prompt_bg.scale = (w, 0.045)
            self.prompt_bg.enabled = True
            self.cross.color = BRASS
            self.cross.scale = 0.01
        else:
            self.prompt.text = ""
            self.prompt_bg.enabled = False
            self.cross.color = C(1, 1, 1, 0.55)
            self.cross.scale = 0.006

    def popup_sub(self, text, dur=None):
        n = len(text)
        text = wrap_to(say(text), 1.15, 1.05)
        self.popup._wrap_chars = None
        self.popup.text = text
        lines = text.split("\n")
        w = max(text_width(ln, 1.05) for ln in lines)
        self.popup_bg.scale = (max(0.3, w + 0.06), 0.034 * len(lines) + 0.025)
        self.popup_bg.enabled = True
        self._place_popup()
        self.popup_t = dur if dur else max(3.0, 1.5 + n * 0.045)

    def _place_popup(self):
        """Above the dialogue box while one is up, and above the answers to it (they used to print over each other)."""
        top = self.choice_top if self.choice_root.enabled else self.dlg_top
        self.popup.y = self.popup_bg.y = (top + 0.02 + self.popup_bg.scale_y / 2) if self.dlg.enabled else -0.3

    def bark_line(self, text, speaker="Chuck", dur=None):
        body = wrap_to(f"{speaker}: {text}", 1.15, 1.05)
        self.bark._wrap_chars = None
        self.bark.text = body
        self.bark.color = SPEAKER_COLORS.get(speaker, CREAM)
        lines = body.split("\n")
        self.bark_bg.scale = (max(text_width(ln, 1.05) for ln in lines) + 0.06, 0.034 * len(lines) + 0.025)
        self.bark_bg.enabled = True
        self.bark_t = dur if dur else max(2.5, 1.2 + len(text) * 0.05)
        self._place_bark()
        top = self.toast_top
        for e, _, th, tw in self.toasts:        # (moved at once: sliding there, they'd cross it)
            top = self._under_bark(top, tw, th)
            e.y = min(e.y, top - th / 2)
            top -= th + 0.012

    def toast(self, text, icon=None, col=None):
        """A note in the top-right corner, its box sized to the text (wrapped onto a second line if it's long)."""
        icon_w = 0.05 if icon and tex("icon_" + icon) else 0.0
        pad = 0.022
        max_text = 0.62
        # measured in the font it's drawn in: the yellow one's wider, and those ran off the side of the screen
        font = YELLOW_FONT if is_yellow(col or CREAM) else None
        if text_width(text, font=font) > max_text:
            text = wrap_to(text, max_text, font=font)
        lines = text.count("\n") + 1
        tw = max(text_width(ln, font=font) for ln in text.split("\n"))
        w = tw + 2 * pad + icon_w
        h = 0.05 + (lines - 1) * 0.027
        top = self.toast_top
        for t in self.toasts:
            top = self._under_bark(top, t[3], t[2]) - t[2] - 0.012
        top = self._under_bark(top, w, h)
        e = Entity(parent=self.toast_root, position=(self.R - 0.03, top - h / 2))
        Entity(parent=e, model=Quad(radius=0.3 * 0.05 / h, aspect=w / h), color=PANEL, scale=(w, h), origin=(0.5, 0))
        if icon_w:
            Entity(parent=e, model="quad", texture=tex("icon_" + icon), scale=0.045, x=-w + pad + 0.022, z=-0.01)
        txt(e, text, -w + pad + icon_w, 0.0, 1.0, col or CREAM, origin=(-0.5, 0))
        self.toasts.append([e, 3.5, h, w])

    def relayout(self):
        """The window changed shape (fullscreen toggle, resize): move everything pinned to the left or right edge."""
        A = window.aspect_ratio
        if abs(A - self.aspect) < 1e-3:
            return
        self.aspect, self.L, self.R = A, -A / 2, A / 2
        self.vignette.scale = (A + 0.02, 1.02)
        for e in [self.day_text, self.day_sub, self.hearts, self.keys_hint]:
            e.x = self.L + 0.03
        if self.mk:
            # the header's shade and brass rule stayed where the first window put them
            self.hud_shade.x, self.header_rule.x = self.L, self.L + 0.15
        self.set_objectives(self.obj_lines, self.obj_coop)
        self.stam_bg.x, self.stam.x = self.L + 0.13, self.L + 0.03
        self._tr_layout()
        for t in self.toasts:
            t[0].x = self.R - 0.03
        for e in (self.lb_top, self.lb_bot):
            e.scale_x = A + 0.2
        for e in (self.flash_q, self.fader):
            e.scale_x = A + 0.2
        k, self._hearts_key = getattr(self, "_hearts_key", None), None
        if k:
            self.set_health(*k)
        self.g.refresh_hotbar()
        # Rebuild reading columns after F11/resize instead of retaining the previous window's widths.
        st = getattr(self, "_modal_state", {})
        page = st.get("page", 0)
        if self.modal == "journal":
            self.open_journal(self.g)
            self._journal_page(page)
        elif self.modal == "document":
            self.show_document(**st["source"])
            self._document_page(page)
        elif self.modal == "mail":
            selected = st["sel"]
            self.open_mail(st["msgs"], st["title"])
            self._mail_pick(selected)
            self._document_page(page)
        elif self.modal == "settings":
            self.open_settings(st["close_cb"], st["tab"])
        if self.dlg.enabled:
            complete = self.dlg_page_revealed()
            choices = getattr(self, "_choice_options", None) if self.choice_root.enabled else None
            selected, result = self.choice_sel, self.choice_result
            self.dlg_show(self.dlg_name.text, self._dlg_source)
            # Reflow from the start so a wider window cannot skip text between page boundaries.
            if choices:
                self.dlg_page = len(self.dlg_pages) - 1
                self._dlg_page_show()
            if complete:
                self.dlg_complete()
            if choices:
                self.show_choices(choices)
                self.choice_sel, self.choice_result = selected, result
                self._hl()

    def set_stamina(self, v, visible=True, winded=False):
        """The gallop bar. winded: she's run out and is getting her breath back, so it's red, and bigger, till she has."""
        if winded != self.stam_winded:
            self.stam_winded = winded
            self.stam.color = C(0.9, 0.2, 0.12, 0.95) if winded else C(0.95, 0.85, 0.5, 0.9)
            self.stam.scale_y = self.stam_bg.scale_y = 0.018 if winded else 0.01
        self.stam.scale_x = 0.2 * max(0, v)
        self.stam.enabled = self.stam_bg.enabled = visible and v < 0.99

    def set_suspicion(self, v, state=""):
        on = v > 0.01 or state == "!"
        self.susp.enabled = self.susp_bg.enabled = on and state != "!"
        self.susp.scale_x = 0.24 * min(1.0, v)
        self.susp.color = RED if v > 0.7 else BRASS
        self.susp_icon.text = state if on else ""
        self.susp_icon.color = RED if state == "!" else BRASS

    def set_health(self, n, mx, visible):
        key = (n, mx, visible)
        if getattr(self, "_hearts_key", None) == key:
            return
        self._hearts_key = key
        for e in getattr(self, "_heart_ents", []):
            destroy(e)
        self._heart_ents = []
        if not visible:
            return
        for i in range(mx):
            t = tex("icon_heart" if i < n else "icon_heart_empty")
            e = Entity(parent=self.hud, model="quad", texture=t, scale=0.055, position=(self.L + 0.06 + i * 0.062, -0.4))
            self._heart_ents.append(e)

    def set_boss(self, name, frac, visible=True):
        for e in (self.boss_bg, self.boss_bar):
            e.enabled = visible
        self.boss_name.text = name if visible else ""
        self.boss_bar.scale_x = 0.7 * max(0.0, frac)

    def set_hotbar(self, entries, selected, clovers):
        for s in self.hot_slots:
            destroy(s)
        self.hot_slots = []
        n = len(entries)
        # past ten slots the bar shrinks to keep within the right half of the screen
        k = min(1.0, 10 / max(n, 1))
        step = 0.085 * k
        for i, (key, icon, count, label) in enumerate(entries):
            x = self.R - 0.06 - (n - 1 - i) * step
            e = Entity(parent=self.hot_root, position=(x, -0.43), scale=k)
            sel = i == selected
            Entity(parent=e, model=Quad(radius=0.15), color=C(0.98, 0.78, 0.25, 0.85) if sel else PANEL, scale=0.075)
            if tex("icon_" + icon):
                Entity(parent=e, model="quad", texture=tex("icon_" + icon), scale=0.064, z=-0.01)
            if count and count > 1:
                txt(e, str(count), 0.034, -0.02, 0.9, CREAM, origin=(0.5, 0))
            if i < 10:
                txt(e, "1234567890"[i], -0.034, 0.034, 0.7, DIM if not sel else C(0.1, 0.1, 0.1, 1))
            if sel:
                # keep the label on screen for the right-most slots
                lab_w = text_width(label, 0.85 * k)
                lx = min(0.0, (self.R - 0.02 - lab_w / 2) - x) / k
                txt(e, label, lx, 0.058, 0.85, CREAM, origin=(0, 0))
            self.hot_slots.append(e)
        # Golden Clovers, single player and co-op alike (co-op earns and spends them too)
        self.set_counter(f"Golden Clovers: {clovers}" if clovers else "")

    def flash(self, col, dur=0.3):
        self.flash_q.color = C(col[0], col[1], col[2], 0.45)
        self.flash_q.enabled = True
        self.flash_t = dur
        self.flash_dur = dur

    def letterbox(self, on):
        self.lb_target = 1.0 if on else 0.0

    def show_hud(self, on):
        self.hud_visible = on
        self.hud.enabled = on
        # (why a join code didn't work, or a friend's invite: notes on the title screen were never seen, and turned up in the
        # next game instead)
        self.toast_root.parent = self.root if not on and self.g.state == "title" else self.hud

    def set_fade(self, a, col=(0, 0, 0)):
        self.fade_alpha = a
        self.fade_col = col
        self.fader.color = C(col[0], col[1], col[2], a)

    def title_card(self, big, small="", alpha=1.0):
        if (big, small) != getattr(self, "_card", None):
            self._card = (big, small)
            self.card_big.text = big
            fit(self.card_big, 4.0, self.aspect * 0.9, self.fonts.get("title"))
            # a line of its own each, so that each of them's in the middle; a long one's wrapped, and a bit smaller
            rows = small.split("\n")
            size = 1.5 if max(text_width(r, 1.5) for r in rows) < self.aspect * 0.8 else 1.15
            rows = [ln for r in rows for ln in wrap_to(r, min(1.0, self.aspect * 0.8), size).split("\n")]
            for i, t in enumerate(self.card_rows):
                t.text = rows[i] if i < len(rows) else ""
                t.scale, t.y = size, -0.06 - i * 0.031 * size
        self.card_alpha = alpha
        self.card_big.color = C(CREAM[0], CREAM[1], CREAM[2], alpha)        # the card's title cream, its line brass
        for t in self.card_rows:
            t.color = C(HEAD_SUB[0], HEAD_SUB[1], HEAD_SUB[2], alpha)

    def set_lobby(self, head="", codes=(), note="", ask=""):
        """The host, waiting: what to read out to a friend, big enough to read off somebody's shoulder. codes: (the code,
        who it's for) each. ask: the other way to get them in, over the codes (Steam's). Nothing: put it away."""
        want = (head, tuple(codes), note, ask)
        if want == getattr(self, "_lobby", ("", (), "", "")):
            return
        self._lobby = want
        if getattr(self, "lobby", None) is not None:
            destroy(self.lobby)
        self.lobby = None
        if not head:
            return
        r = self.lobby = Entity(parent=self.root, z=-0.55)
        wide, tall = 0.74 if len(codes) > 1 else 0.6, 0.27 + (0.035 if note else 0.0) + (0.06 if ask else 0.0)
        panel(r, 0, 0, wide, tall, C(0.08, 0.07, 0.06, 0.88))
        y = tall / 2 - 0.045
        txt(r, head, 0, y, 1.05, CREAM, origin=(0, 0))
        if ask:
            txt(r, ask, 0, y - 0.052, 1.05, BRASS, origin=(0, 0))
            y -= 0.06
        step = wide / len(codes)
        for i, (code, who) in enumerate(codes):
            x = (i - (len(codes) - 1) / 2) * step
            txt(r, code, x, y - 0.085, 3.0 if len(codes) == 1 else 2.2, CREAM, origin=(0, 0), font=self.fonts.get("mono"))
            txt(r, f"Join code {who}", x, y - 0.155, 0.85, DIM, origin=(0, 0))
        if note:
            txt(r, note, 0, y - 0.205, 0.75, DIM, origin=(0, 0))

    def set_center_text(self, s, alpha=1.0, col=(0.98, 0.95, 0.86)):
        self.center_text.text = s
        self.center_text.color = C(col[0], col[1], col[2], alpha)

    # ------------------------------------------------------------------
    # dialogue
    # ------------------------------------------------------------------
    LB_H = 0.075            # how much of each letterbox bar shows: the bottom one covers y < -0.425
    DLG_BOTTOM = -0.405     # so the dialogue box sits just above it
    DLG_LINE = 0.032        # one line of body text at scale 1.18

    def dlg_show(self, name, text):
        self.dlg.enabled = True
        self.hot_root.enabled = False       # (nothing in your mouth is any use while you're talking, and it covered the corner)
        self.dlg_name.text = name
        self.dlg_name.color = SPEAKER_COLORS.get(name, CREAM)
        self._dlg_source = text
        self.dlg_page = 0
        width = min(1.25, self.aspect - 0.1)
        scale = 1.18 * self.reading_scale
        self.dlg_pages = text_pages(text, width - 0.08, 0.37, scale, self.fonts.get("body"))
        self._dlg_page_show()

    def _dlg_page_show(self):
        self.dlg_full = self.dlg_pages[self.dlg_page]
        self.dlg_shown = 0.0
        self.dlg_text.text = ""
        self.dlg_hint.enabled = False
        width = min(1.25, self.aspect - 0.1)
        scale = self.reading_scale
        self.dlg_name.scale = 1.25 * scale
        self.dlg_text.scale = 1.18 * scale
        self.dlg_name.x = self.dlg_text.x = -width / 2 + 0.04
        self.dlg_hint.x = width / 2 - 0.04
        name = self.dlg_name.text
        n = self.dlg_full.count("\n") + 1
        h = 0.045 + n * 0.031 * 1.18 * scale + (0.04 * scale if name else 0)
        bottom = self.DLG_BOTTOM
        top = bottom + h
        qk = (width, h)
        if qk not in self._dlg_quads:
            self._dlg_quads[qk] = Quad(radius=0.02, aspect=width / h)
        self.dlg_bg.model = self._dlg_quads[qk]
        self.dlg_bg.scale = (width, h)
        self.dlg_bg.y = bottom + h / 2
        if self.dlg_deco:
            dd = self.dlg_deco
            for key, pad, dx, dy in (("shadow", 0.006, 0.006, -0.008), ("frame", 0.0035, 0, 0)):
                fk = (key, width, h)
                if fk not in self._dlg_quads:
                    self._dlg_quads[fk] = Quad(radius=0.022, aspect=(width + pad * 2) / (h + pad * 2))
                e = dd[key]
                e.model = self._dlg_quads[fk]
                e.scale = (width + pad * 2, h + pad * 2)
                e.x, e.y = dx, bottom + h / 2 + dy
            sc = SPEAKER_COLORS.get(name, CREAM) if name else C(0.86, 0.66, 0.24, 1)
            dd["accent"].color = sc
            dd["accent"].scale = (0.006, max(0.01, h - 0.03))
            dd["accent"].x, dd["accent"].y = -width / 2 + 0.018, bottom + h / 2
            dd["rule"].enabled = bool(name)
            dd["rule"].scale = (min(0.3, width * 0.3), 0.002)
            dd["rule"].x = -width / 2 + 0.04 + min(0.3, width * 0.3) / 2
            dd["rule"].y = top - 0.04 * scale
        self.dlg_name.y = top - 0.012
        self.dlg_text.y = top - (0.045 * scale if name else 0.018)
        self.dlg_hint.y = bottom + 0.018
        self.dlg_hint.text = (f"[Space] next page  {self.dlg_page + 1}/{len(self.dlg_pages)}"
                              if self.dlg_page < len(self.dlg_pages) - 1 else "[Space]")
        self.dlg_top = top
        self._place_popup()         # (at once: a frame later, it flashed up across the box)

    def dlg_hide(self):
        self.dlg.enabled = False
        self.hot_root.enabled = True
        self.choice_root.enabled = False
        self._place_popup()

    def dlg_revealed(self):
        return self.dlg_page_revealed() and self.dlg_page == len(self.dlg_pages) - 1

    def dlg_page_revealed(self):
        return self.dlg_shown >= len(self.dlg_full)

    def dlg_next_page(self):
        if self.dlg_page >= len(self.dlg_pages) - 1:
            return False
        self.dlg_page += 1
        self._dlg_page_show()
        return True

    def dlg_complete(self):
        self.dlg_shown = len(self.dlg_full)
        self.dlg_text.text = self.dlg_full

    def show_choices(self, options):
        self._choice_options = options
        for c in self.choice_items:
            destroy(c)
        self.choice_items = []
        self.choice_root.enabled = True
        self.choice_sel = 0
        self.choice_result = None
        width = min(1.1, self.aspect - 0.12)
        scale = 0.9 * self.reading_scale
        rows = [wrap_to(f"{i + 1}.  {opt}", width - 0.065, scale) for i, opt in enumerate(options)]
        heights = [max(0.048, (row.count("\n") + 1) * 0.031 * scale + 0.02) for row in rows]
        y = self.choice_top = self.dlg_top + 0.018 + sum(heights) + 0.008 * (len(rows) - 1)
        for i, (row, h) in enumerate(zip(rows, heights)):
            y -= h / 2
            b = Button(parent=self.choice_root, text=row, position=(0, y), scale=(width, h),
                       color=PANEL_LIGHT, text_origin=(-0.5, 0), radius=0.25)
            b.text_entity.x = -0.47
            b.text_size = scale
            b.on_click = (lambda i=i: self._pick(i))
            self.choice_items.append(b)
            y -= h / 2 + 0.008
        self._place_popup()
        self._hl()

    def _pick(self, i):
        self.choice_result = i
        self.g.audio.play("blip", vol=0.5)

    def _hl(self):
        for i, b in enumerate(self.choice_items):
            b.color = C(0.98, 0.78, 0.25, 0.95) if i == self.choice_sel else PANEL_LIGHT
            b.text_color = C(0.1, 0.08, 0.05, 1) if i == self.choice_sel else CREAM

    def choice_input(self, key):
        if not self.choice_items:
            return
        if key in ("w", "up arrow", "scroll up"):
            self.choice_sel = (self.choice_sel - 1) % len(self.choice_items)
            self._hl()
        elif key in ("s", "down arrow", "scroll down"):
            self.choice_sel = (self.choice_sel + 1) % len(self.choice_items)
            self._hl()
        elif key in ("enter", "space", "e"):
            self._pick(self.choice_sel)
        elif key in "123456" and len(key) == 1 and key.isdigit():
            i = int(key) - 1
            if i < len(self.choice_items):
                self._pick(i)

    def clear_choices(self):
        for c in self.choice_items:
            destroy(c)
        self.choice_items = []
        self.choice_root.enabled = False
        self._place_popup()

    # ------------------------------------------------------------------
    # modal screens
    # ------------------------------------------------------------------
    def open_modal(self, name):
        self.close_modal()
        self.modal = name
        self.modal_root = Entity(parent=self.root, z=-0.3)
        self.g.set_mouse(False)
        return self.modal_root

    def close_modal(self):
        if self.modal_root is not None:
            destroy(self.modal_root)
        self.modal_root = self._ring = None         # (the ring was on it)
        if self.modal == "journal":
            self.hud.enabled = self.hud_visible
        self.modal = None
        self._modal_state = {}

    def show_document(self, title, body, footer="[E] / [Space] to close", paper=True, style=None):
        """style: 'note' (a sticky note: short scraps), 'paper' (ruled paper: the planner, letters) or
        'screen' (ChuckOS). Longer documents page at the player's chosen reading size."""
        style = style or (("note" if len(body) < 200 and body.count("\n") < 8 else "paper") if paper else "screen")
        r = self.open_modal("document")
        Entity(parent=r, model="quad", color=C(0, 0, 0, 0.6), scale=(3, 2), z=0.1)
        hand, body_f = self.fonts.get("hand"), self.fonts.get("body")
        reading = self.reading_scale
        if style == "note":
            w = h = 0.66
            sheet = Entity(parent=r, rotation_z=-2.5)
            Entity(parent=sheet, model="quad", color=C(0, 0, 0, 0.35), scale=(w, h), position=(0.012, -0.014, 0.06))
            Entity(parent=sheet, model="quad", color=C(0.99, 0.92, 0.5, 1), scale=(w, h), z=0.05)
            Entity(parent=sheet, model="quad", color=C(0.96, 0.86, 0.38, 1), scale=(w, 0.07), y=h / 2 - 0.035, z=0.045)
            Entity(parent=sheet, model="quad", color=C(1, 1, 1, 0.5), scale=(0.2, 0.05), y=h / 2 + 0.005,
                   rotation_z=4, z=0.04)
            ink = C(0.1, 0.12, 0.3, 1)
            x, ty, title_scale, body_scale, body_font = -w / 2 + 0.05, h / 2 - 0.08, 1.25, 1.55, hand
            body_w = w - 0.1
            title_col = C(0.45, 0.35, 0.15, 1)
            foot_col = C(0.85, 0.82, 0.75, 1)
            foot_y = -h / 2 - 0.05
        elif style == "paper":
            w, h = 0.98, 0.88
            sheet = Entity(parent=r, rotation_z=-1.0)
            Entity(parent=sheet, model="quad", color=C(0, 0, 0, 0.35), scale=(w, h), position=(0.014, -0.016, 0.06))
            Entity(parent=sheet, model="quad", texture=tex("paper"), scale=(w, h), color=C(1, 1, 1, 1), z=0.05)
            # ruled lines and the red margin
            for k in range(1, 22):
                Entity(parent=sheet, model="quad", color=C(0.45, 0.6, 0.85, 0.35), scale=(w - 0.04, 0.0025),
                       y=h / 2 - 0.12 - k * 0.034, z=0.045)
            Entity(parent=sheet, model="quad", color=C(0.85, 0.3, 0.3, 0.5), scale=(0.003, h - 0.02),
                   x=-w / 2 + 0.085, z=0.044)
            ink = C(0.12, 0.13, 0.32, 1)
            x, ty, title_scale, body_scale, body_font = -w / 2 + 0.11, h / 2 - 0.035, 1.7, 1.25, hand
            body_w, title_col = w - 0.17, ink
            foot_col = C(0.85, 0.82, 0.75, 1)
            foot_y = -h / 2 - 0.04
        elif style == "ledger":
            # a printout on green-bar paper: the plant's paperwork, in a typewriter face
            w, h = 1.06, 0.88
            sheet = Entity(parent=r, rotation_z=0.6)
            Entity(parent=sheet, model="quad", color=C(0, 0, 0, 0.35), scale=(w, h), position=(0.014, -0.016, 0.06))
            Entity(parent=sheet, model="quad", color=C(0.97, 0.97, 0.94, 1), scale=(w, h), z=0.05)
            for k in range(0, 10):
                Entity(parent=sheet, model="quad", color=C(0.55, 0.8, 0.6, 0.28), scale=(w - 0.1, 0.036),
                       y=h / 2 - 0.17 - k * 0.072, z=0.045)
            for sx in (-1, 1):
                for k in range(16):
                    Entity(parent=sheet, model="circle", color=C(0.82, 0.82, 0.8, 1), scale=0.018,
                           position=(sx * (w / 2 - 0.022), h / 2 - 0.04 - k * 0.054, 0.044))
            ink = C(0.15, 0.15, 0.17, 1)
            mono = self.fonts.get("mono") or body_f
            x, ty, title_scale, body_scale, body_font = -w / 2 + 0.07, h / 2 - 0.035, 1.2, 1.0, mono
            body_w, title_col = w - 0.14, ink
            foot_col = C(0.85, 0.82, 0.75, 1)
            foot_y = -h / 2 - 0.04
        else:
            w, h = 1.05, 0.84
            sheet = r
            Entity(parent=r, model=Quad(radius=0.012, aspect=w / h), scale=(w + 0.012, h + 0.012),
                   color=C(0.55, 0.57, 0.6, 1), z=0.06)
            Entity(parent=r, model="quad", color=C(0.94, 0.95, 0.97, 1), scale=(w, h), z=0.05)
            ink = C(0.08, 0.08, 0.12, 1)
            x, ty, title_scale, body_scale, body_font = -w / 2 + 0.04, h / 2 - 0.012, 1.0, 1.05, self.fonts.get("mono") or body_f
            body_w, title_col = w - 0.08, C(1, 1, 1, 1)
            foot_col = DIM
            foot_y = -h / 2 - 0.035
        title_font = self.fonts.get("ui") if style == "screen" else body_font
        title_text = wrap_to(title, body_w, title_scale * reading, title_font)
        title_h = (title_text.count("\n") + 1) * 0.031 * title_scale * reading
        if style == "screen":
            bar_h = title_h + 0.022
            Entity(parent=r, model="quad", color=C(0.12, 0.3, 0.62, 1), scale=(w, bar_h),
                   y=h / 2 - bar_h / 2, z=0.045)
        txt(sheet, title_text, x, ty, title_scale * reading, title_col, font=title_font)
        by = ty - title_h - 0.02
        pages = text_pages(body, body_w, by - (-h / 2 + 0.085), body_scale * reading, body_font)
        body_ent = txt(sheet, pages[0], x, by, body_scale * reading, ink, font=body_font)
        nav_col = C(0.25, 0.27, 0.3, 1) if style == "screen" else ink
        page_label = txt(sheet, "", 0, -h / 2 + 0.035, 0.8, nav_col, origin=(0, 0))
        st = {"pages": pages, "page": 0, "body": body_ent, "page_label": page_label, "nav": [],
              "source": {"title": title, "body": body, "footer": footer, "paper": paper, "style": style}}
        for label, delta, nx in (("Previous", -1, -w / 2 + 0.11), ("Next", 1, w / 2 - 0.11)):
            b = Button(parent=sheet, text=label, position=(nx, -h / 2 + 0.035), scale=(0.17, 0.041),
                       color=C(0.2, 0.2, 0.2, 0.75), z=-0.02, radius=0.2)
            b.text_size = 0.7
            b.on_click = (lambda delta=delta: self._document_page(delta))
            st["nav"].append(b)
        self._modal_state = st
        self._document_page(0)
        txt(r, footer, 0, foot_y, 0.8, foot_col, origin=(0, 0))
        self.g.audio.play("paper" if style != "screen" else "type", vol=0.7)

    def _document_page(self, delta):
        st = self._modal_state
        st["page"] = max(0, min(len(st["pages"]) - 1, st["page"] + delta))
        st["body"].text = st["pages"][st["page"]]
        st["page_label"].text = f"Page {st['page'] + 1} of {len(st['pages'])}" if len(st["pages"]) > 1 else ""
        for i, b in enumerate(st["nav"]):
            b.enabled = len(st["pages"]) > 1
            b.disabled = st["page"] == (0 if i == 0 else len(st["pages"]) - 1)

    def document_input(self, key):
        if key in ("right arrow", "page down", "scroll down"):
            self._document_page(1)
        elif key in ("left arrow", "page up", "scroll up"):
            self._document_page(-1)
        elif key in ("e", "space", "escape", "enter"):
            return True
        elif key == "left mouse down":
            return mouse.hovered_entity not in self._modal_state["nav"]
        return False

    # --- ChuckOS Mail -----------------------------------------------------
    def open_mail(self, messages, title="ChuckOS Mail"):
        """An inbox: the message list on the left, the open message on the right. messages: list of
        (sender, subject, body). W/S or click to pick a message; E / Space / Esc to close."""
        r = self.open_modal("mail")
        Entity(parent=r, model="quad", color=C(0, 0, 0, 0.6), scale=(3, 2), z=0.1)
        w, h = min(1.3, self.aspect - 0.1), 0.84
        lw = w * 0.32
        reading = self.reading_scale
        Entity(parent=r, model=Quad(radius=0.012, aspect=w / h), scale=(w + 0.012, h + 0.012),
               color=C(0.55, 0.57, 0.6, 1), z=0.06)
        Entity(parent=r, model="quad", color=C(0.96, 0.96, 0.97, 1), scale=(w, h), z=0.05)
        Entity(parent=r, model="quad", color=C(0.12, 0.3, 0.62, 1), scale=(w, 0.055), y=h / 2 - 0.0275, z=0.045)
        txt(r, f"{title}  -  Inbox ({len(messages)})", -w / 2 + 0.02, h / 2 - 0.012, 1.0, C(1, 1, 1, 1),
            font=self.fonts.get("ui"))
        Entity(parent=r, model="quad", color=C(0.88, 0.9, 0.93, 1), scale=(lw, h - 0.055),
               position=(-w / 2 + lw / 2, -0.0275, 0.044))
        st = {"msgs": messages, "title": title, "sel": 0, "rows": [], "pane": None,
              "w": w, "h": h, "lw": lw, "root": r}
        y = h / 2 - 0.09
        for i, (frm, subj, _body) in enumerate(messages):
            sender = wrap_to(frm, lw - 0.04, 0.95 * reading, self.fonts.get("ui"))
            subject = wrap_to(subj, lw - 0.04, 0.8 * reading)
            sender_h = (sender.count("\n") + 1) * 0.031 * 0.95 * reading
            subject_h = (subject.count("\n") + 1) * 0.031 * 0.8 * reading
            row_h = sender_h + subject_h + 0.025
            row = Button(parent=r, z=-0.01, model="quad", color=C(0, 0, 0, 0), scale=(lw - 0.01, row_h),
                         position=(-w / 2 + lw / 2, y - row_h / 2 + 0.01), highlight_color=C(0.12, 0.3, 0.62, 0.12))
            row.on_click = (lambda i=i: self._mail_pick(i))
            txt(r, sender, -w / 2 + 0.02, y, 0.95 * reading, C(0.08, 0.08, 0.12, 1), font=self.fonts.get("ui"))
            txt(r, subject, -w / 2 + 0.02, y - sender_h, 0.8 * reading, C(0.3, 0.32, 0.38, 1))
            st["rows"].append(row)
            y -= row_h
        txt(r, "W/S: message   Left/Right: page   E / Space: close", 0, -h / 2 - 0.035, 0.85,
            C(0.85, 0.82, 0.75, 1), origin=(0, 0))
        self._modal_state = st
        self._mail_pick(0)
        self.g.audio.play("type", vol=0.6)

    def _mail_pick(self, i):
        st = self._modal_state
        if not st or "msgs" not in st:
            return
        st["sel"] = i % len(st["msgs"])
        for k, row in enumerate(st["rows"]):
            row.color = C(0.12, 0.3, 0.62, 0.22) if k == st["sel"] else C(0, 0, 0, 0)
        if st["pane"] is not None:
            destroy(st["pane"])
        w, h, lw, r = st["w"], st["h"], st["lw"], st["root"]
        pane = Entity(parent=r)
        st["pane"] = pane
        frm, subj, body = st["msgs"][st["sel"]]
        x0 = -w / 2 + lw + 0.03
        pw = w - lw - 0.06
        ink = C(0.08, 0.08, 0.12, 1)
        reading = self.reading_scale
        subject = wrap_to(subj, pw, 1.25 * reading, self.fonts.get("ui"))
        txt(pane, subject, x0, h / 2 - 0.08, 1.25 * reading, ink, font=self.fonts.get("ui"))
        fy = h / 2 - 0.08 - (subject.count("\n") + 1) * 0.031 * 1.25 * reading - 0.005
        sender = wrap_to(f"From: {frm}", pw, 0.85 * reading)
        txt(pane, sender, x0, fy, 0.85 * reading, C(0.35, 0.37, 0.42, 1))
        line_y = fy - (sender.count("\n") + 1) * 0.031 * 0.85 * reading - 0.006
        Entity(parent=pane, model="quad", color=C(0.75, 0.77, 0.8, 1), scale=(pw, 0.003),
               position=(x0 + pw / 2, line_y, -0.005))
        by = line_y - 0.02
        st["pages"] = text_pages(body, pw, by - (-h / 2 + 0.085), reading)
        st["page"] = 0
        st["body"] = txt(pane, st["pages"][0], x0, by, reading, ink)
        st["page_label"] = txt(pane, "", x0 + pw / 2, -h / 2 + 0.034, 0.8, DIM, origin=(0, 0))
        st["nav"] = []
        for label, delta, nx in (("Previous", -1, x0 + 0.08), ("Next", 1, x0 + pw - 0.08)):
            b = Button(parent=pane, text=label, position=(nx, -h / 2 + 0.034), scale=(0.15, 0.04),
                       color=C(0.2, 0.2, 0.2, 0.85), z=-0.02, radius=0.2)
            b.text_size = 0.65
            b.on_click = (lambda delta=delta: self._document_page(delta))
            st["nav"].append(b)
        self._document_page(0)

    def mail_input(self, key):
        st = self._modal_state
        if key in ("w", "up arrow", "scroll up"):
            self._mail_pick(st["sel"] - 1)
            self.g.audio.play("blip", vol=0.3)
        elif key in ("s", "down arrow", "scroll down"):
            self._mail_pick(st["sel"] + 1)
            self.g.audio.play("blip", vol=0.3)
        elif key in ("right arrow", "page down"):
            self._document_page(1)
        elif key in ("left arrow", "page up"):
            self._document_page(-1)
        elif key in ("e", "space", "escape", "enter"):
            st["closed"] = True

    def open_combo(self, digits=3, title="Combination lock"):
        r = self.open_modal("combo")
        Entity(parent=r, model="quad", color=C(0, 0, 0, 0.6), scale=(3, 2), z=0.1)
        Entity(parent=r, model=Quad(radius=0.03, aspect=0.8 / 0.5), scale=(0.8, 0.5), color=C(0.55, 0.08, 0.08, 0.97), z=0.05)
        txt(r, title, 0, 0.2, 1.4, CREAM, origin=(0, 0))
        st = {"vals": [0] * digits, "sel": 0, "texts": [], "result": None, "frames": []}
        for i in range(digits):
            x = (i - (digits - 1) / 2) * 0.16
            f = Entity(parent=r, model=Quad(radius=0.2), scale=(0.12, 0.16), position=(x, 0, -0.005),
                       color=C(0.9, 0.88, 0.8, 1))
            t = txt(r, "0", x, 0, 3.0, C(0.1, 0.1, 0.1, 1), origin=(0, 0), font=self.fonts.get("title"))
            st["texts"].append(t)
            st["frames"].append(f)
        txt(r, "Type the digits (or A/D select, W/S change)   Enter open   Esc back", 0, -0.18, 0.9, CREAM,
            origin=(0, 0))
        self._modal_state = st
        self._combo_hl()

    def _combo_hl(self):
        st = self._modal_state
        for i, f in enumerate(st["frames"]):
            f.color = C(0.98, 0.78, 0.25, 1) if i == st["sel"] else C(0.9, 0.88, 0.8, 1)
            st["texts"][i].text = str(st["vals"][i])

    def combo_input(self, key):
        st = self._modal_state
        if key in ("a", "left arrow"):
            st["sel"] = (st["sel"] - 1) % len(st["vals"])
        elif key in ("d", "right arrow"):
            st["sel"] = (st["sel"] + 1) % len(st["vals"])
        elif key in ("w", "up arrow", "scroll up"):
            st["vals"][st["sel"]] = (st["vals"][st["sel"]] + 1) % 10
            self.g.audio.play("type", vol=0.6)
        elif key in ("s", "down arrow", "scroll down"):
            st["vals"][st["sel"]] = (st["vals"][st["sel"]] - 1) % 10
            self.g.audio.play("type", vol=0.6)
        elif key.isdigit() and len(key) == 1:
            st["vals"][st["sel"]] = int(key)
            st["sel"] = min(len(st["vals"]) - 1, st["sel"] + 1)
            self.g.audio.play("type", vol=0.6)
        elif key in ("enter", "e", "space"):
            st["result"] = "".join(str(v) for v in st["vals"])
        elif key == "escape":
            st["result"] = False
        self._combo_hl()

    def open_password(self, title="ChuckOS 95", prompt="Password:"):
        r = self.open_modal("password")
        Entity(parent=r, model="quad", color=C(0, 0, 0, 0.6), scale=(3, 2), z=0.1)
        Entity(parent=r, model=Quad(radius=0.02, aspect=1.0 / 0.6), scale=(1.0, 0.6), color=C(0.16, 0.36, 0.66, 0.98), z=0.05)
        txt(r, title, 0, 0.22, 2.2, CREAM, origin=(0, 0), font=self.fonts.get("title"))
        txt(r, prompt, -0.3, 0.07, 1.2, CREAM, origin=(-0.5, 0))
        Entity(parent=r, model="quad", color=C(1, 1, 1, 1), scale=(0.6, 0.06), y=0.0, z=-0.005)
        t = txt(r, "", -0.29, 0.0, 1.3, C(0.05, 0.05, 0.05, 1), origin=(-0.5, 0), font=self.fonts.get("body"))
        msg = txt(r, "(You type with your nose.)", 0, -0.1, 0.9, CREAM, origin=(0, 0))
        txt(r, "Enter to log in   Esc to give up", 0, -0.22, 0.85, DIM, origin=(0, 0))
        self._modal_state = {"text": "", "t": t, "msg": msg, "result": None}

    def password_input(self, key):
        st = self._modal_state
        if key == "backspace":
            st["text"] = st["text"][:-1]
        elif key in ("up arrow", "down arrow"):     # typing with a controller
            st["text"] = spin(st["text"], 1 if key == "up arrow" else -1)
            self.g.audio.play("type", vol=0.5)
        elif key == "enter":
            st["result"] = st["text"]
        elif key == "escape":
            st["result"] = False
        elif key == "space":
            st["text"] += " "
        elif len(key) == 1 and (key.isalnum()):
            if len(st["text"]) < 22:
                st["text"] += key.upper()
                self.g.audio.play("type", vol=0.5)
        st["t"].text = st["text"] + "_"

    def password_message(self, s):
        if self._modal_state.get("msg"):
            self._modal_state["msg"].text = s
            self._modal_state["result"] = None

    CTRL_ROW = 0.034        # one line of the controls panel
    CTRL_SCALE = 0.85

    def controls_layout(self, rows, ncols=None):
        """Columns for a controls list: [(x, [(key, action), ...]), ...], the panel's width, and its height."""
        n = len(rows)
        ncols = ncols or (1 if n <= 4 else (2 if n <= 10 else 3))
        per = -(-n // ncols)
        cols = [rows[i * per:(i + 1) * per] for i in range(ncols)]
        sc = self.CTRL_SCALE
        gap, pad, colgap = 0.018, 0.04, 0.05
        if ncols == 3 and PAD.active:
            colgap = 0.03               # (a controller's names for things are longer)
        widths = []
        for col in cols:
            kw = max(text_width(k, sc) for k, _ in col)
            aw = max(text_width(a, sc) for _, a in col)
            widths.append((kw, kw + gap + aw))
        w = sum(cw for _, cw in widths) + colgap * (ncols - 1) + 2 * pad
        h = 0.075 + per * self.CTRL_ROW
        out, x = [], -w / 2 + pad
        for col, (kw, cw) in zip(cols, widths):
            out.append((x, kw, col))
            x += cw + colgap
        return out, w, h

    def controls_panel(self, parent, rows, top, ncols=None):
        """The controls, compact: a key and what it does, in columns, on a panel whose top edge is at `top`.
        The same panel in single player and co-op (each mode passes its own keys). Returns its height."""
        cols, w, h = self.controls_layout(rows, ncols)
        panel(parent, 0, top - h / 2, w, h, col=C(0.08, 0.07, 0.06, 0.92), z=0.05)
        txt(parent, "CONTROLS", 0, top - 0.03, 0.9, HEAD, origin=(0, 0), font=self.fonts.get("ui"), heading=True)
        sc = self.CTRL_SCALE
        for x, kw, col in cols:
            for i, (k, a) in enumerate(col):
                y = top - 0.068 - i * self.CTRL_ROW
                txt(parent, k, x + kw, y, sc, CREAM, origin=(0.5, 0), font=self.fonts.get("ui"))
                txt(parent, a, x + kw + 0.018, y, sc, DIM, origin=(-0.5, 0))
        return h

    def open_menu(self, title, options, subtitle="", name="menu", back=True, controls=None):
        """Generic vertical menu. options: list of (label, callback). controls: [(key, what it does)] shown on a
        panel under the menu (the pause menus)."""
        r = self.open_modal(name)
        if controls:
            controls = PAD.rows(controls)
        Entity(parent=r, model="quad", color=C(0, 0, 0, 0.55), scale=(3, 2), z=0.1)
        # (a line at a time: two in one text are both set by the first one's width, and the second ran under Resume)
        rows = subtitle.split("\n") if subtitle else []
        more = 0.03 * max(0, len(rows) - 1)
        h = 0.2 + more + len(options) * 0.07
        ch = self.controls_layout(controls)[2] if controls else 0.0
        gap = 0.02 if controls else 0.0
        mid = (ch + gap) / 2          # the menu moves up so menu + controls sit in the middle together
        Entity(parent=r, model=Quad(radius=0.02, aspect=0.7 / h), scale=(0.7, h), color=PANEL, z=0.05, y=mid)
        txt(r, title, 0, mid + h / 2 - 0.04, 1.8, HEAD, origin=(0, 0.5), font=self.fonts.get("title"), heading=True)
        for i, row in enumerate(rows):
            txt(r, row, 0, mid + h / 2 - 0.11 - i * 0.03, 0.9, DIM, origin=(0, 0.5))
        if controls:
            self.controls_panel(r, controls, mid - h / 2 - gap)
        buttons = []
        for i, (label, cb) in enumerate(options):
            y = mid + h / 2 - 0.17 - more - i * 0.07
            b = Button(parent=r, z=-0.02, text=label, position=(0, y), scale=(0.5, 0.055), color=PANEL_LIGHT, radius=0.25)
            b.on_click = cb
            buttons.append(b)
        self._modal_state = {"back": back, "buttons": buttons, "sel": None}
        if PAD.active:
            self._menu_hl(0)            # there's no pointer to pick with: start on the first

    def _menu_hl(self, i):
        st = self._modal_state
        st["sel"] = i
        for k, b in enumerate(st.get("buttons", [])):
            b.color = C(0.98, 0.78, 0.25, 0.95) if k == i else PANEL_LIGHT
            b.text_color = C(0.1, 0.08, 0.05, 1) if k == i else CREAM

    def menu_input(self, key):
        """Arrows / W S pick, Enter / Space / E press: the pause menu works from the keyboard like the title."""
        st = self._modal_state or {}
        bs = st.get("buttons") or []
        if not bs:
            return False
        sel = st.get("sel")
        if key in ("w", "up arrow", "scroll up"):
            self._menu_hl(len(bs) - 1 if sel is None else (sel - 1) % len(bs))
        elif key in ("s", "down arrow", "scroll down"):
            self._menu_hl(0 if sel is None else (sel + 1) % len(bs))
        elif key in ("enter", "space", "e"):
            if sel is None:
                self._menu_hl(0)
            else:
                bs[sel].on_click()
        else:
            return False
        self.g.audio.play("blip", vol=0.3)
        return True

    # ------------------------------------------------------------------
    # Moo-dals
    # ------------------------------------------------------------------
    def moodal_banner(self, name, desc, reward):
        """A banner under the day header: queued so two unlocks don't overlap."""
        q = getattr(self, "_banner_q", None)
        if q is None:
            q = self._banner_q = []
        q.append((name, desc, reward))
        if getattr(self, "_banner", None) is None:
            self._next_banner()

    def _next_banner(self):
        q = self._banner_q
        if not q:
            self._banner = None
            return
        name, desc, reward = q.pop(0)
        e = Entity(parent=self.root, position=(0, banner_y(BANNER_T), -0.05))
        w = 0.78
        Entity(parent=e, model=Quad(radius=0.02, aspect=w / 0.13), scale=(w, 0.13), color=C(0.1, 0.08, 0.05, 0.9))
        Entity(parent=e, model=Quad(radius=0.02, aspect=w / 0.13), scale=(w + 0.008, 0.138), color=BRASS, z=0.01)
        txt(e, "MOO-DAL EARNED", 0, 0.045, 0.85, HEAD, origin=(0, 0), heading=True)
        txt(e, name, 0, 0.012, 1.45, CREAM, origin=(0, 0), font=self.fonts.get("ui"))
        txt(e, desc, 0, -0.025, 0.78, DIM, origin=(0, 0), wrap=90)
        if reward:
            txt(e, f"+{reward} Golden Clover{'s' if reward > 1 else ''}", 0, -0.052, 0.8, BRASS, origin=(0, 0))
        self._banner = [e, BANNER_T]

    def _update_banner(self, dt):
        b = getattr(self, "_banner", None)
        if not b:
            return
        b[1] -= dt
        e = b[0]
        e.y = banner_y(b[1])
        e.enabled = self.modal is None
        if b[1] <= 0:
            destroy(e)
            self._next_banner()

    # the screens with no list to go down: arrows (or a controller) move a ring about their buttons and sliders
    RINGED = ("settings", "shop", "moodals")

    def _ringables(self):
        """What the ring can sit on, on the open screen: [(entity, x, y, w, h)], tabs first."""
        out = []
        for e in self.modal_root.children:
            if isinstance(e, Slider):
                out.append((e, e.x + 0.1625, e.y, 0.355, 0.034))
            elif isinstance(e, Button) and e.enabled and e.on_click is not None:
                out.append((e, e.x, e.y, e.scale_x, e.scale_y))
        return out

    def ring_show(self):
        """Put the ring round whatever has it (a screen that's been rebuilt, a tab turned, keeps its place)."""
        items = self._ringables()
        if self.modal not in self.RINGED or not items:
            return None
        if self._ring_on != self.modal:
            self._ring_on, self._ring_i = self.modal, 0
        self._ring_i = min(self._ring_i, len(items) - 1)
        e, x, y, w, h = items[self._ring_i]
        if self._ring is not None and not self._ring.is_empty():
            destroy(self._ring)
        edge = 0.007
        self._ring = panel(self.modal_root, x, y, w + 2 * edge, h + 2 * edge, col=CREAM, radius=0.2, z=0.0)
        return items

    def ring_input(self, key):
        """Arrows move the ring to the next thing that way, or a slider along; Enter presses it. LB / RB (Page Up and
        Page Down) turn the tabs. True if the key was for it."""
        turn = {"page up": -1, "page down": 1}.get(key)
        if turn:
            pick, keys = self._modal_state.get("tabs") or (None, [])
            if pick is None:
                return False
            tab = keys[(keys.index(self._modal_state["tab"]) + turn) % len(keys)]
            pick(tab)
            self._ring_i = keys.index(tab)
        elif key in ("up arrow", "down arrow", "left arrow", "right arrow"):
            fresh = self._ring is None or self._ring.is_empty()
            items = self.ring_show()
            if not items:
                return False
            if not fresh:               # (the first press only shows where it is)
                e, x, y, w, h = items[self._ring_i]
                dx, dy = {"up": (0, 1), "down": (0, -1), "left": (-1, 0), "right": (1, 0)}[key.split()[0]]
                if dx and isinstance(e, Slider):
                    e.value = max(e.min, min(e.max, e.value + dx * (e.step or (e.max - e.min) / 20)))
                    e.on_value_changed()
                else:
                    best = None
                    for i, (_, ox, oy, _, _) in enumerate(items):
                        along = (ox - x) * dx + (oy - y) * dy
                        if along > 0.01:
                            cost = along + 3.0 * abs((ox - x) * dy + (oy - y) * dx) * (0.15 if dy else 1.0)
                            if best is None or cost < best[0]:
                                best = (cost, i)
                    if best is not None:
                        self._ring_i = best[1]
        elif key in ("enter", "space", "e"):
            if self._ring is None or self._ring.is_empty():
                self.ring_show()
                return True
            e = self._ringables()[self._ring_i][0]
            if not isinstance(e, Slider):
                e.on_click()
        else:
            return False
        if self.modal in self.RINGED:
            self.ring_show()
        self.g.audio.play("blip", vol=0.3)
        return True

    def _tabs(self, r, tabs, tab, w, y, pick):
        """A row of tabs across a screen w wide: tabs is [(label, key), ...], pick(key) opens one."""
        n = len(tabs)
        each = (w - 0.02 * (n - 1)) / n
        for i, (label, key) in enumerate(tabs):
            b = Button(parent=r, text=label, position=(-w / 2 + each / 2 + i * (each + 0.02), y), scale=(each, 0.046),
                       color=BRASS if key == tab else PANEL_LIGHT, z=-0.02, radius=0.2)
            b.text_size = 0.9
            b.text_color = C(0.1, 0.08, 0.05, 1) if key == tab else CREAM
            b.on_click = (lambda key=key: pick(key))

    MOODAL_ROW = 0.0565
    MOODAL_W = 0.66         # one of its two columns (narrower on a window that's nearly square)
    MOODAL_GAP = 0.04

    def _moodal_w(self):
        return min(self.MOODAL_W, (self.aspect - 0.1 - self.MOODAL_GAP) / 2)

    def open_moodals(self, g, on_close, tab="story"):
        """Every Moo-dal: the story's on one tab, and on the other co-op's, with your best time on each level."""
        from . import moodals as M
        r = self.open_modal("moodals")
        Entity(parent=r, model="quad", color=C(0, 0, 0, 0.78), scale=(3, 2), z=0.1)
        md = g.moodals
        txt(r, "MOO-DALS", 0, 0.478, 1.9, HEAD, origin=(0, 0.5), font=self.fonts.get("title"), heading=True)
        txt(r, f"{md.count_unlocked()} of {len(M.ALL_MOODALS)}. Rank: {md.rank()}. They carry over between "
            "playthroughs.", 0, 0.41, 0.9, DIM, origin=(0, 0.5))
        gap, colw = self.MOODAL_GAP, self._moodal_w()
        w = 2 * colw + gap
        self._tabs(r, [(f"The story: {md.count_unlocked(M.MOODALS)} of {len(M.MOODALS)}", "story"),
                       (f"Co-op: {md.count_unlocked(M.COOP_MOODALS)} of {len(M.COOP_MOODALS)}", "coop")],
                   tab, w, 0.348, lambda key: self.open_moodals(g, on_close, key))
        top = 0.3
        if tab == "coop":
            self._moodal_column(r, md, M.COOP_MOODALS, -w / 2, top)
            self._best_times(r, md, gap / 2, top)
        else:
            per = -(-len(M.MOODALS) // 2)
            for c in (0, 1):
                self._moodal_column(r, md, M.MOODALS[c * per:(c + 1) * per], -w / 2 + c * (colw + gap), top)
        bb = Button(parent=r, z=-0.02, text="Back", position=(0, -0.468), scale=(0.3, 0.045), color=PANEL_LIGHT, radius=0.25)
        bb.text_size = 0.9
        bb.on_click = on_close
        self._modal_state = {"back_cb": on_close, "tab": tab,
                             "tabs": (lambda key: self.open_moodals(g, on_close, key), ["story", "coop"])}

    def _moodal_column(self, r, md, rows, x, top):
        for i, (mid, name, desc, reward, hidden) in enumerate(rows):
            y = top - i * self.MOODAL_ROW
            got = md.unlocked(mid)
            if hidden and not got:
                name, desc = "???", "This one's a secret."
            Entity(parent=r, model=Quad(radius=0.2), scale=0.022, position=(x + 0.012, y - 0.013),
                   color=BRASS if got else C(0.3, 0.28, 0.25, 1))
            txt(r, name, x + 0.035, y, 0.95, CREAM if got else DIM, origin=(-0.5, 0.5))
            prog = md.progress(mid)
            right = f"+{reward}" if got else (f"{prog[0]}/{prog[1]}" if prog else "")
            txt(r, right, x + self._moodal_w(), y, 0.8, BRASS if got else DIM, origin=(0.5, 0.5))
            txt(r, desc, x + 0.035, y - 0.025, 0.68, DIM, origin=(-0.5, 0.5))

    def _best_times(self, r, md, x, top):
        """A panel of your best time on every co-op level, with company and on your own."""
        from .coop import LEVELS, ORDER
        from .moodals import clock
        w, row = self._moodal_w(), 0.052
        h = 0.17 + row * (len(ORDER) + 2)
        panel(r, x + w / 2, top - h / 2, w, h, col=PANEL, z=0.05)
        left, c1, c2 = x + 0.035, x + w - 0.2, x + w - 0.045      # the names, and the right edges of the two times
        txt(r, "BEST TIMES", left, top - 0.035, 1.1, HEAD, origin=(-0.5, 0), font=self.fonts.get("title"), heading=True)
        for label, cx in (("Together", c1), ("Alone", c2)):
            txt(r, label, cx, top - 0.037, 0.8, DIM, origin=(0.5, 0))

        def times(y, name, key, col):
            txt(r, name, left, y, 0.95, col, origin=(-0.5, 0))
            for solo, cx in ((False, c1), (True, c2)):
                best = md.best_time(key, solo)
                txt(r, clock(best) if best else "-", cx, y, 0.95, BRASS if best else DIM, origin=(0.5, 0))
        rule = lambda y: Entity(parent=r, model="quad", color=C(0.99, 0.96, 0.9, 0.18), scale=(w - 0.07, 0.0015),  # noqa: E731
                                position=(x + w / 2, y), z=0.02)
        rule(top - 0.066)
        y = top - 0.097
        for n, lv in enumerate(ORDER):
            times(y, f"{n + 1}.  {LEVELS[lv]['name']}", LEVELS[lv]["key"], CREAM)
            y -= row
        rule(y + row / 2)
        times(y - 0.006, "All of them, in one go", f"run{len(ORDER)}", CREAM)
        y -= row + 0.006
        txt(r, "Everybody Out: most cows out", left, y, 0.95, CREAM, origin=(-0.5, 0))
        for solo, cx in ((False, c1), (True, c2)):
            most = md.most_out(solo)
            txt(r, str(most) if most else "-", cx, y, 0.95, BRASS if most else DIM, origin=(0.5, 0))

    def open_settings(self, on_close, tab="sound"):
        r = self.open_modal("settings")
        g = self.g
        w = min(1.1, self.aspect - 0.12)
        left = -w / 2 + 0.05
        Entity(parent=r, model="quad", color=C(0, 0, 0, 0.6), scale=(3, 2), z=0.1)
        Entity(parent=r, model=Quad(radius=0.02, aspect=w / 0.91), scale=(w, 0.91), color=PANEL, z=0.05)
        txt(r, "Settings", 0, 0.425, 1.8, HEAD, origin=(0, 0.5), font=self.fonts.get("title"), heading=True)
        turn = lambda key: self.open_settings(on_close, key)       # noqa: E731
        self._tabs(r, [("Sound & display", "sound"), ("Comfort & reading", "comfort"), ("Controller", "pad")],
                   tab, w - 0.09, 0.34, turn)

        def slider(label, y, lo, hi, value, step, setter, unit=""):
            txt(r, label, left, y, 0.95, CREAM, origin=(-0.5, 0))
            number = txt(r, "", w / 2 - 0.04, y, 0.85, BRASS, origin=(0.5, 0))
            s = Slider(lo, hi, default=value, step=step, parent=r, z=-0.02,
                       x=0.005, y=y, scale=0.65, dynamic=True)
            s.knob.color = BRASS
            # the number is on the right; Ursina's own one over the knob said it a second time
            s.knob.text_entity.enabled = False
            def changed():
                setter(s.value)
                number.text = (f"{s.value:.0f}{unit}" if step >= 1 else
                               f"{s.value * 100:.0f}%" if unit == "%" else f"{s.value:.2f}")
            s.on_value_changed = changed
            changed()

        def cycle(label, y, owner, field, values, names):
            txt(r, label, left, y, 0.95, CREAM, origin=(-0.5, 0))
            b = Button(parent=r, position=(w / 2 - 0.19, y), scale=(0.3, 0.043), color=PANEL_LIGHT,
                       z=-0.02, radius=0.2)
            b.text_size = 0.9
            def refresh():
                value = getattr(owner, field)
                i = min(range(len(values)), key=lambda i: abs(values[i] - value))
                b.text = names[i]
                return i
            def changed():
                setattr(owner, field, values[(refresh() + 1) % len(values)])
                refresh()
            b.on_click = changed
            refresh()

        if tab == "sound":
            rows = [("Master volume", "master"), ("Music", "music"), ("Sound effects", "sfx"),
                    ("Voices (moos)", "voice"), ("Ambience", "ambient")]
            for i, (label, key) in enumerate(rows):
                slider(label, 0.265 - i * 0.062, 0, 1, g.audio.volumes[key], 0.05,
                       lambda value, key=key: g.audio.volumes.__setitem__(key, value), "%")
            slider("Mouse sensitivity", -0.045, 0.2, 3.0, g.player.sensitivity, 0.05,
                   lambda value: setattr(g.player, "sensitivity", value))
            cycle("Invert mouse Y", -0.108, g.player, "invert_y", [False, True], ["Off", "On"])
            from .game import QUALITY_NAMES
            from .engine import shading as _sh
            txt(r, "Graphics quality", left, -0.171, 0.95, CREAM, origin=(-0.5, 0))
            qb = Button(parent=r, position=(w / 2 - 0.19, -0.171), scale=(0.3, 0.043),
                       color=PANEL_LIGHT, z=-0.02, radius=0.2)
            qb.text_size = 0.9
            def quality_label():
                qb.text = QUALITY_NAMES[g.quality]
            def quality():
                g.cycle_quality()
                quality_label()
            qb.on_click = quality
            quality_label()
            if not _sh.SHADOWS_SUPPORTED:
                txt(r, "Shadows unavailable on this device", left, -0.21, 0.68, DIM)
            fb = Button(parent=r, text="Toggle fullscreen (F11)", position=(0, -0.269),
                       scale=(0.4, 0.045), color=PANEL_LIGHT, z=-0.02, radius=0.2)
            fb.text_size = 0.9
            fb.on_click = g.toggle_fullscreen
        elif tab == "pad":
            from .game import CONTROLS, control_rows
            slider("Look speed", 0.265, 0.3, 2.5, PAD.speed, 0.1, lambda value: setattr(PAD, "speed", value))
            cycle("Invert look", 0.202, PAD, "invert", [False, True], ["Off", "On"])
            cycle("Vibration", 0.139, PAD, "rumble_on", [False, True], ["Off", "On"])
            self.controls_panel(r, PAD.rows(control_rows(CONTROLS), always=True), 0.095, ncols=2)
            if not PAD.connected:
                txt(r, "No controller found. Plug one in any time.", 0, -0.285, 0.9, DIM, origin=(0, 0))
        else:
            slider("Field of view", 0.265, 60, 110, g.player.fov_base, 5,
                   lambda value: setattr(g.player, "fov_base", value), "°")
            levels, names = [0.0, 0.5, 1.0], ["Off", "Reduced", "Full"]
            cycle("Camera bob", 0.192, g.player, "camera_bob", levels, names)
            cycle("Camera roll", 0.119, g.player, "camera_roll", levels, names)
            cycle("Camera shake & lunge", 0.046, g.player, "camera_shake", levels, names)
            cycle("Wider view while sprinting", -0.027, g.player, "sprint_fov", [False, True], ["Off", "On"])
            cycle("Reading text size", -0.1, self, "reading_scale", [1.0, 1.15, 1.3], ["100%", "115%", "130%"])
            body = wrap_to("Changes the size of the words in conversations, documents, mail and the journal.",
                           w - 0.1, 0.9)
            txt(r, body, left, -0.17, 0.9, DIM)
        bb = Button(parent=r, z=-0.02, text="Back", position=(0, -0.382), scale=(0.3, 0.05),
                    color=PANEL_LIGHT, radius=0.25)
        bb.text_size = 0.9

        def _back():
            g.save_settings()
            on_close()
        bb.on_click = _back
        self._modal_state = {"back_cb": _back, "tab": tab, "close_cb": on_close,
                             "tabs": (turn, ["sound", "comfort", "pad"])}

    def open_shop(self, title, entries, clovers, on_buy, on_close):
        """entries: list of (key, label, price, desc, owned)."""
        r = self.open_modal("shop")
        Entity(parent=r, model="quad", color=C(0, 0, 0, 0.6), scale=(3, 2), z=0.1)
        h = 0.3 + len(entries) * 0.085
        Entity(parent=r, model=Quad(radius=0.02, aspect=1.2 / h), scale=(1.2, h), color=PANEL, z=0.05)
        txt(r, title, 0, h / 2 - 0.04, 1.7, HEAD, origin=(0, 0.5), font=self.fonts.get("title"), heading=True)
        txt(r, f"Your Golden Clovers: {clovers}", 0, h / 2 - 0.11, 1.0, CREAM, origin=(0, 0.5))
        # why a Buy does nothing has to show here, on the panel: a toast went up behind it, dimmed, and the shop
        # looked broken. Too dear: the button says so and is greyed; pressed anyway, this line says why.
        cheapest = min((p for _, _, p, _, o in entries if not o), default=0)
        self.shop_note = txt(r, "Find Golden Clovers lying about the farm, or earn Moo-dals." if clovers < cheapest
                             else "", 0, -h / 2 + 0.105, 0.9, DIM, origin=(0, 0))
        for i, (key, label, price, desc, owned) in enumerate(entries):
            y = h / 2 - 0.19 - i * 0.085
            if tex("icon_" + key):
                Entity(parent=r, model="quad", texture=tex("icon_" + key), scale=0.06, position=(-0.54, y))
            txt(r, label, -0.49, y + 0.018, 1.05, CREAM, origin=(-0.5, 0))
            txt(r, desc, -0.49, y - 0.018, 0.8, DIM, origin=(-0.5, 0), wrap=62)
            if owned:
                txt(r, "SOLD", 0.46, y, 1.0, GREEN, origin=(0, 0))
            else:
                dear = clovers < price
                b = Button(parent=r, z=-0.02, text=f"{'Need' if dear else 'Buy'}  {price}", position=(0.45, y),
                           scale=(0.15, 0.05), color=C(0.2, 0.19, 0.17, 0.9) if dear else PANEL_LIGHT, radius=0.25)
                b.text_entity.x = -0.12
                if dear:
                    b.text_entity.color = DIM
                    b.highlight_color = b.color
                b.on_click = (lambda key=key: on_buy(key))
                if tex("icon_clover"):
                    Entity(parent=r, model="quad", texture=tex("icon_clover"), scale=0.036, position=(0.495, y, -0.02))
        bb = Button(parent=r, z=-0.02, text="Leave", position=(0, -h / 2 + 0.05), scale=(0.25, 0.05), color=PANEL_LIGHT, radius=0.25)
        bb.on_click = on_close
        self._modal_state = {"back_cb": on_close}

    def shop_say(self, text):
        """A line on the shop's own panel (Not enough clovers...), in red; a toast if the shop isn't open."""
        note = getattr(self, "shop_note", None)
        if self.modal == "shop" and note is not None and note.enabled:
            note.text = text
            note.color = RED
        else:
            self.toast(text)

    CHAR_W = 0.0122         # average glyph width per unit of text scale, for wrapping to a column width

    def _wrap_for(self, width, scale):
        return max(16, int(width / (self.CHAR_W * scale)))

    def open_journal(self, g):
        """Measured columns with pages, so every objective and item stays readable at the chosen size."""
        r = self.open_modal("journal")
        self.hud.enabled = False        # the HUD's day and objectives would show through the journal's title
        A = self.aspect
        Entity(parent=r, model="quad", color=C(0, 0, 0, 0.78), scale=(3, 2), z=0.1)
        margin, gap = 0.05, 0.05
        W = A - 2 * margin
        mw = min(0.62, W * 0.34)
        colw = (W - mw - 2 * gap) / 2
        x1 = self.L + margin
        x2 = x1 + colw + gap
        coop = g.coop
        fit(txt(r, "JOURNAL" if coop is None else coop.level_title(), x1, 0.47, 1.8, HEAD, font=self.fonts.get("title"),
                heading=True), 1.8, W * 0.62, self.fonts.get("title"))
        reading = self.reading_scale
        subtitle = wrap_to(f"{g.day_title}, {g.day_sub}" if coop is None else say(coop.plan()), W, 0.95 * reading)
        txt(r, subtitle, x1, 0.405, 0.95 * reading, DIM)
        top = 0.405 - (subtitle.count("\n") + 1) * 0.031 * 0.95 * reading - 0.025
        txt(r, "OBJECTIVES", x1, top, 0.95 * reading, HEAD, font=self.fonts.get("ui"), heading=True)
        txt(r, "INVENTORY", x2, top, 0.95 * reading, HEAD, font=self.fonts.get("ui"), heading=True)
        body_top, floor = top - 0.05 * reading, -0.365

        def column_pages(x, blocks, inset=0):
            groups, group, y = [], Entity(parent=r), body_top
            groups.append(group)
            for j, (text, base_scale, col, icon) in enumerate(blocks):
                scale = base_scale * reading
                wrapped = wrap_to(text, colw - inset, scale)
                line_h = 0.031 * scale
                lines = wrapped.split("\n")
                need = len(lines) * line_h + 0.009
                # Keep an item's name with its description whenever the pair fits on one page.
                if icon and j + 1 < len(blocks):
                    desc, desc_scale, _, _ = blocks[j + 1]
                    desc_scale *= reading
                    need += (wrap_to(desc, colw - inset, desc_scale).count("\n") + 1) * 0.031 * desc_scale + 0.009
                if need < body_top - floor and y - need < floor:
                    group, y = Entity(parent=r), body_top
                    groups.append(group)
                for i, line in enumerate(lines):
                    if y - line_h < floor:
                        group, y = Entity(parent=r), body_top
                        groups.append(group)
                    txt(group, line, x + inset, y, scale, col)
                    if i == 0 and icon and tex("icon_" + icon):
                        Entity(parent=group, model="quad", texture=tex("icon_" + icon), scale=0.043,
                               position=(x + 0.022, y - 0.014))
                    y -= line_h
                y -= 0.009
            return groups

        blocks = [((TICKED if done else "- ") + text.strip(), 0.92, DIM if done else CREAM, None)
                  for text, done in g.objective_lines()] if coop is None else \
                 [(text, 0.92, col, None) for text, col in checklist(g.objective_lines())]
        side = g.side_quest_lines() if coop is None else []        # (the story's, and nothing to do with this)
        if side:
            blocks.append((" ", 0.4, DIM, None))
            blocks.append(("FAVOURS", 0.95, HEAD, None))
            blocks.extend((("[x] " if state == "done" else "- ") + text, 0.92,
                           GREEN if state == "done" else CREAM, None) for text, state in side)
        objective_pages = column_pages(x1, blocks)
        inventory = []
        for key, label, count, desc in g.inventory_lines():
            inventory.append((label + (f" x{count}" if count > 1 else ""), 0.92, CREAM, key))
            inventory.append((desc, 0.76, DIM, None))
        if not inventory:
            inventory.append(("Nothing. You are a cow.", 0.85, DIM, None))
        inventory_pages = column_pages(x2, inventory, 0.055)
        st = {"columns": [objective_pages, inventory_pages], "page": 0,
              "count": max(len(objective_pages), len(inventory_pages)), "nav": []}
        st["label"] = txt(r, "", 0, -0.423, 0.85, DIM, origin=(0, 0))
        for label, delta, bx in (("Previous", -1, -0.34), ("Next", 1, 0.34)):
            b = Button(parent=r, text=label, position=(bx, -0.423), scale=(0.2, 0.045),
                       color=PANEL_LIGHT, z=-0.02, radius=0.2)
            b.text_size = 0.8
            b.on_click = (lambda delta=delta: self._journal_page(delta))
            st["nav"].append(b)
        self._modal_state = st
        self._journal_page(0)
        # map
        if self.map_tex is None:
            self.map_tex = Texture(build_map_image())
        mx = self.R - margin - mw / 2
        my = body_top - mw * MAP_H / MAP_W / 2          # (its heading's in line with the other two)
        Entity(parent=r, model="quad", texture=self.map_tex, scale=(mw, mw * MAP_H / MAP_W), position=(mx, my))
        txt(r, "MAP", mx - mw / 2, top, 0.95 * reading, HEAD, font=self.fonts.get("ui"), heading=True)
        # markers
        def to_map(x, z):
            u = (x - MAP_X0) / (MAP_X1 - MAP_X0)
            v = (z - MAP_Z0) / (MAP_Z1 - MAP_Z0)
            return mx - mw / 2 + u * mw, my - mw * MAP_H / MAP_W / 2 + v * mw * MAP_H / MAP_W
        edge = mx + mw / 2

        taken = []                      # what there is on the map to run into: its own labels, then the markers and theirs
        for x0, x1, z0, z1 in map_labels()[1].values():
            (ax, ay), (bx, by) = to_map(x0, z0), to_map(x1, z1)
            taken.append((ax, ay, bx, by))

        def beside(t, px, py, up, others=()):
            """These words next to a dot, on the side of it where there's still map, and the least to run into (others: boxes
            that aren't in taken, because they move about). Where they went: left, bottom, right, top."""
            w, h = t.width * t.scale_x, 0.031 * t.scale_y * 0.8
            best = None
            for x, y in ((px + 0.012, py + up), (px - 0.012 - w, py + up), (px - w / 2, py + 0.012 + h), (px - w / 2, py - 0.012)):
                box = (x, y - h, x + w, y)
                off = max(0.0, box[2] - (edge - 0.004)) + max(0.0, edge - mw + 0.004 - box[0])
                bad = off * 10 + sum(max(0.0, min(box[2], b[2]) - max(box[0], b[0])) * max(0.0, min(box[3], b[3]) - max(box[1], b[1]))
                                     for b in (*taken, *others)) * 100
                if best is None or bad < best[0] - 1e-6:
                    best = (bad, x, y, box)
            t.position = (best[1], best[2], t.z)
            return best[3]
        hide_col = C(0.45, 0.8, 0.4, 1)
        marks = [(*to_map(x, z), label) for x, z, label in g.map_markers()]
        taken += [(px - 0.007, py - 0.007, px + 0.007, py + 0.007) for px, py, _ in marks]
        for px, py, label in marks:
            Entity(parent=r, model=Quad(radius=0.5), color=BRASS if label != "hide" else hide_col,
                   scale=0.014 if label != "hide" else 0.011, position=(px, py, -0.01))
            if label != "hide":
                taken.append(beside(txt(r, label, 0, 0, 0.7, BRASS, heading=True), px, py, 0.01))
        map_bottom = my - mw * MAP_H / MAP_W / 2
        if g.flags.get("star_chart"):
            txt(r, "green: hiding spots", mx - mw / 2, map_bottom - 0.02, 0.72, hide_col)
        # who's where. In co-op the game goes on behind the map, so they move about on it (update)
        self._map_cows = (r, to_map, {}, beside)
        self._map_who()
        # the paging keys only when there's more than one page to turn to
        more = st["count"] > 1
        txt(r, "[Tab] close" + ("    Left/Right or mouse wheel: next page" if more else ""), 0, -0.477, 0.8, DIM,
            origin=(0, 0))
        # the run's counts, top right, level with the title (they used to sit loose under the map, with a
        # "(pause menu)" that no longer pointed anywhere useful)
        from . import moodals as M
        stt = g.stats
        caught = stt.get("caught", 0) if coop is None else coop.times_caught()
        stats = f"Caught {caught}     Moos {stt.get('moos', 0)}     Moo-dals {g.moodals.count_unlocked()} of {len(M.ALL_MOODALS)}"
        self.journal_stats = txt(r, stats, self.R - margin, 0.47 - 0.03, 0.85, HEAD_SUB, origin=(0.5, 0),
                                 heading=True)

    def _map_who(self):
        """The cows on the journal's map: you, and in co-op the others."""
        from ursina import Mesh
        g = self.g
        r, to_map, dots, beside = self._map_cows
        who = [("You", g.player.x, g.player.z, g.player.yaw, RED)] + (g.coop.on_the_map() if g.coop is not None else [])
        for k in [k for k in dots if k not in {w[0] for w in who}]:
            for e in dots.pop(k):
                destroy(e)
        near = [(px - 0.012, py - 0.012, px + 0.012, py + 0.012) for px, py in (to_map(w[1], w[2]) for w in who)]
        for name, x, z, yaw, col in who:
            if name not in dots:
                # an arrowhead, the way she's facing
                dots[name] = (Entity(parent=r, model=Mesh(vertices=[(0, 0.55, 0), (0.4, -0.5, 0), (0, -0.25, 0), (-0.4, -0.5, 0)],
                                                          triangles=[(0, 1, 2), (0, 2, 3)], static=True), color=col,
                                     scale=(0.026, 0.03), double_sided=True),
                              txt(r, name, 0, 0, 0.8, CREAM, heading=True))
            dot, label = dots[name]
            px, py = to_map(x, z)
            dot.position, dot.rotation_z = (px, py, -0.02), yaw
            near.append(beside(label, px, py, -0.012, near))

    def _journal_page(self, delta):
        st = self._modal_state
        st["page"] = max(0, min(st["count"] - 1, st["page"] + delta))
        for groups in st["columns"]:
            for i, group in enumerate(groups):
                group.enabled = i == min(st["page"], len(groups) - 1)
        st["label"].text = f"Page {st['page'] + 1} of {st['count']}" if st["count"] > 1 else ""
        for i, b in enumerate(st["nav"]):
            b.enabled = st["count"] > 1
            b.disabled = st["page"] == (0 if i == 0 else st["count"] - 1)

    def journal_input(self, key):
        if key in ("right arrow", "page down", "scroll down"):
            self._journal_page(1)
        elif key in ("left arrow", "page up", "scroll up"):
            self._journal_page(-1)
        return key in ("tab", "j", "escape")

    # ------------------------------------------------------------------
    def update(self, dt):
        self._update_banner(dt)
        if self.modal == "journal" and self.g.coop is not None:
            self._map_who()
        if PAD.active and self.modal in self.RINGED and (self._ring is None or self._ring.is_empty()):
            self.ring_show()
        # the counter line can be switched on or off directly (clover_text.enabled): keep the toasts under it
        sig = (self.compass_on, self.counter_shown())
        if sig != getattr(self, "_tr_sig", None):
            self._tr_sig = sig
            self._tr_layout()
        # dialogue typewriter
        if self.dlg.enabled and self.dlg_shown < len(self.dlg_full):
            before = int(self.dlg_shown)
            self.dlg_shown = min(len(self.dlg_full), self.dlg_shown + dt * self.dlg_speed)
            n = int(self.dlg_shown)
            if n != before:
                self.dlg_text.text = self.dlg_full[:n]
                if n % 3 == 0:
                    self.g.audio.play("type", vol=0.08, pitch=1.4)
        if self.dlg.enabled:
            self.dlg_hint.enabled = self.dlg_page_revealed() and not self.choice_root.enabled
        if self.popup_t > 0:
            self.popup_t -= dt
            if self.popup_t <= 0:
                self.popup.text = ""
                self.popup_bg.enabled = False
            else:
                # same as the bark below: a menu draws over it, so don't let the line show through
                self.popup.enabled = self.popup_bg.enabled = self.modal is None
        if self.bark_t > 0:
            self.bark_t -= dt
            if self.bark_t <= 0:
                self.bark.text = ""
                self.bark_bg.enabled = False
            else:
                # menus and documents draw over the HUD; keep the bark from showing through them
                self.bark.enabled = self.bark_bg.enabled = self.modal is None
        # toasts
        alive = []
        top = self.toast_top
        for i, t in enumerate(self.toasts):
            t[1] -= dt
            e = t[0]
            top = self._under_bark(top, t[3], t[2])
            e.y += ((top - t[2] / 2) - e.y) * min(1, dt * 8)
            top -= t[2] + 0.012
            if t[1] <= 0:
                destroy(e)
            else:
                alive.append(t)
        self.toasts = alive
        # flash
        if self.flash_t > 0:
            self.flash_t -= dt
            c = self.flash_q.color
            self.flash_q.color = C(c[0], c[1], c[2], 0.45 * max(0, self.flash_t / self.flash_dur))
        elif self.flash_q.enabled:
            self.flash_q.enabled = False        # (clear, it still hides whatever's at its depth on a Mac: the co-op openings' words)
        # letterbox
        self.lb += (self.lb_target - self.lb) * min(1, dt * 3)
        # each bar is a 0.12-tall quad parked just off screen; it slides in until LB_H of it shows
        self.lb_top.y = 0.56 - self.LB_H * self.lb
        self.lb_bot.y = -0.56 + self.LB_H * self.lb


# ---------------------------------------------------------------------------
# map image
# ---------------------------------------------------------------------------
MAP_X0, MAP_X1, MAP_Z0, MAP_Z1 = -84, 84, -82, 92
MAP_W = 600
MAP_H = int(MAP_W * (MAP_Z1 - MAP_Z0) / (MAP_X1 - MAP_X0))


def map_labels():
    """The words on the map itself: the font, and each one's box (x0, x1, z0, z1). ui.show_journal keeps the markers' off them."""
    from . import world as W
    f = texgen.font(texgen.BOLD, 17)
    k = (MAP_X1 - MAP_X0) / MAP_W                   # metres to a dot of the picture
    out = {}
    for label, (x, z) in [("Cowshed", (-52, -4)), ("Pasture", (-64, -26)), ("Shed", (-8, -30)), ("Barn", (22, 2)),
                          ("Coop", W.coop_at(43, -38)), ("House", (56, 39)), ("Processing", (66, -55)), ("Silo", (42, 14)),
                          ("Main gate", (0, 89)), ("Pond", (-45, -60)), ("Oak", (-50, -41))]:
        w = f.getlength(label) * k
        out[label] = (x - w / 2, x + w / 2, z - 9 * k, z + 9 * k)
    return f, out


def build_map_image():
    from . import world as W
    img = Image.new("RGB", (MAP_W, MAP_H), (120, 165, 85))
    d = ImageDraw.Draw(img)

    def P(x, z):
        return ((x - MAP_X0) / (MAP_X1 - MAP_X0) * MAP_W, (1 - (z - MAP_Z0) / (MAP_Z1 - MAP_Z0)) * MAP_H)

    def rect(r, fill, outline=None, width=2):
        x0, x1, z0, z1 = r
        a, b = P(x0, z1), P(x1, z0)
        d.rectangle([a[0], a[1], b[0], b[1]], fill=fill, outline=outline, width=width)

    rect((-3.5, 3.5, 30, 92), (160, 125, 85))
    rect((3.5, 58, 20, 26), (160, 125, 85))
    rect((-16, 40, -46, -12), (160, 125, 85))
    rect((-3.5, 3.5, -12, 30), (160, 125, 85))
    rect((68, 78, 24, 44), (160, 125, 85))
    rect(W.PASTURE, (100, 150, 70), (240, 220, 80), 2)
    cx, cz, rx, rz = W.POND
    a, b = P(cx - rx, cz + rz), P(cx + rx, cz - rz)
    d.ellipse([a[0], a[1], b[0], b[1]], fill=(70, 130, 170))
    for r, col in [(W.COWSHED, (150, 50, 40)), (W.SHED, (130, 95, 60)), (W.BARN, (170, 45, 35)),
                   (W.COOP_HUT, (130, 95, 60)), (W.HOUSE, (225, 215, 185)), (W.PROC, (140, 140, 140))]:
        rect(r, col, (40, 30, 25), 2)
    rect(W.COOP_RUN, None, (90, 70, 50), 1)
    sx, sz = W.SILO
    a, b = P(sx - 3.5, sz + 3.5), P(sx + 3.5, sz - 3.5)
    d.ellipse([a[0], a[1], b[0], b[1]], fill=(180, 180, 185), outline=(40, 40, 40))
    ox, oz = W.OAK
    a, b = P(ox - 4, oz + 4), P(ox + 4, oz - 4)
    d.ellipse([a[0], a[1], b[0], b[1]], fill=(50, 110, 40))
    rect(W.FARM, None, (90, 60, 30), 3)
    rect((-4.3, 4.3, 80.6, 84.4), (60, 60, 60))
    f, labels = map_labels()
    for label, (x0, x1, z0, z1) in labels.items():
        d.text(P((x0 + x1) / 2, (z0 + z1) / 2), label, font=f, fill=(20, 20, 20), anchor="mm")
    return img
