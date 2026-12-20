"""What you see from inside a bush: deliberate, not glitchy.

Before this, pushing into a shrub put the camera through its leaf spheres: big flat slabs of leaf sliced across
the view and flickered as you turned, and nothing said you were hidden. Now, while your camera is inside a
shrub's leaves:

- that shrub's own leaves dissolve away (a dithered cut in its leaf batch's shader, only while you're in one,
  so it costs nothing the rest of the time and never touches any other bush or tree),
- a few out-of-focus leaves sit in the very corners of the screen, lit like the time of day,
- and a small "HIDDEN" cue shows whenever the hiding rules say Chuck can't see you (in a bush, in the hay, or
  crouched in long grass), the same rules as before: Game.player_hidden in the story, coop.hidden_at in co-op.

Single player, co-op (solo and online, host and guest alike): it only ever looks at your own camera and cow.
"""
from __future__ import annotations

import math
import random

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from panda3d.core import Vec4 as PVec4
from ursina import Entity, Shader, Texture, camera, color, time, window

from .engine.assets import tex
from .engine.shading import FARM_SHADER

CELL = 6.0                  # shrub lookup grid (m)
IN_R = 1.3                  # your camera counts as inside a shrub within this many of its radii (sideways) ...
TOP_K, TOP_PAD = 1.47, 0.25  # ... and below its top (1.47 radii up) plus this
CUT_R = 1.75                # the leaves cut away: everything of that shrub, its side lobes too (radii, sideways)
CUT_TOP = 0.3               # and up to this above its top
FRAME_RATE, CUE_RATE, CUT_RATE = 6.0, 8.0, 5.0
CORNER_REACH = 0.3           # the leaves reach this far in from each corner (a fraction of the screen's height)
HIDE_CHECK = 0.1            # seconds between hiding-rule checks (they walk the zone list)

# the leaf batch's own shader with one thing added at the top of main(): drop this shrub's fragments, dithered
# by k so it dissolves over a few frames instead of popping
CUT_SNIPPET = """uniform vec4 u_bush;
uniform float u_bush_k;
void main() {
    {
        vec2 bd = wpos.xz - u_bush.xy;
        if (dot(bd, bd) < u_bush.z && wpos.y < u_bush.w) {
            float n = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))));
            if (n < u_bush_k) discard;
        }
    }
"""


def _cut_fragment(src):
    i = src.find("void main() {")
    if i < 0:
        return None
    return src[:i] + CUT_SNIPPET + src[i + len("void main() {"):]


def leaf_frame_image(w=640, h=360, seed=7):
    """Out-of-focus leaves in the very corners of the screen only (Ethan: the whole-edge frame was too much),
    clear everywhere else. Its own random generator, so it never touches the game's."""
    rng = random.Random(seed)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx, cy = w / 2, h / 2
    reach = CORNER_REACH * h            # how far in from a corner the leaves come

    def corner(x, y):       # 1 right in a corner, 0 at `reach` from the nearest one (and everywhere further in)
        dc = min(math.hypot(x - kx, y - ky) for kx in (0, w) for ky in (0, h))
        return max(0.0, 1.0 - dc / reach)
    placed = 0
    for _ in range(9000):
        if placed >= 150:
            break
        x, y = rng.uniform(-20, w + 20), rng.uniform(-20, h + 20)
        q = corner(x, y)
        if rng.random() > q * 1.6 - 0.1:
            continue
        placed += 1
        size = rng.uniform(16, 32) * (0.7 + 0.4 * q)
        # leaves point roughly in towards the middle, give or take
        ang = math.atan2(cy - y, cx - x) + rng.uniform(-0.9, 0.9)
        L, W = size, size * rng.uniform(0.34, 0.5)
        pts = []
        for k in range(14):
            t = k / 13
            r = math.sin(t * math.pi) ** 0.8 * W / 2
            pts.append((t * L - L * 0.15, r))
        pts += [(px, -py) for px, py in reversed(pts)]
        ca, sa = math.cos(ang), math.sin(ang)
        poly = [(x + px * ca - py * sa, y + px * sa + py * ca) for px, py in pts]
        g = rng.uniform(0.55, 1.0)
        shade = (int(rng.uniform(24, 46) * g), int(rng.uniform(62, 104) * g), int(rng.uniform(22, 40) * g))
        d.polygon(poly, fill=shade + (255,))
        # a midrib, a shade lighter
        d.line([(x - L * 0.1 * ca, y - L * 0.1 * sa), (x + L * 0.8 * ca, y + L * 0.8 * sa)],
               fill=(min(255, shade[0] + 22), min(255, shade[1] + 30), min(255, shade[2] + 16), 255), width=2)
    img = img.filter(ImageFilter.GaussianBlur(2.6))     # this close to your eyes, leaves are out of focus
    a = np.asarray(img).astype(np.float32)
    yy, xx = np.mgrid[0:h, 0:w]
    dc = np.min(np.stack([np.hypot(xx - kx, yy - ky) for kx in (0, w) for ky in (0, h)]), axis=0)
    q = np.clip(1.0 - dc / reach, 0, 1)
    # a faint green-black shade under the leaves, in the corners only
    under = q * q * (3 - 2 * q) * 0.3
    la = a[..., 3] / 255.0
    out = np.zeros_like(a)
    base = np.array([10, 24, 10], np.float32)
    for c in range(3):
        out[..., c] = a[..., c] * la + base[c] * (1 - la)
    out[..., 3] = np.clip(la * np.clip(q * 3.0, 0, 1) + under * (1 - la), 0, 1) * 255
    return Image.fromarray(out.astype(np.uint8), "RGBA")


class BushView:
    def __init__(self, g):
        self.g = g
        self.grid: dict[tuple[int, int], list] = {}
        for s in getattr(g.world, "shrubs", []):
            x, z, r = s
            R = r * CUT_R
            for i in range(int(math.floor((x - R) / CELL)), int(math.floor((x + R) / CELL)) + 1):
                for j in range(int(math.floor((z - R) / CELL)), int(math.floor((z + R) / CELL)) + 1):
                    self.grid.setdefault((i, j), []).append(s)
        leaves = tex("leaves")
        self.leaf_ents = [e for e in getattr(g.world, "entities", []) if getattr(e, "texture", None) is leaves]
        self.cut_shader = None
        self._orig = {}
        self.cur = None             # the shrub (x, z, r) your camera's in, or None
        self.cut_on = None          # the shrub whose leaves are cut away right now
        self.cut_k = 0.0
        self.frame_a = 0.0
        self.cue_a = 0.0
        self.hidden = False
        self.hide_t = 0.0
        self.light = 1.0
        self._aspect = None
        # the frame and the cue hang off the HUD: whatever hides the HUD (title, cutscenes) hides them too. The
        # frame sits just in front of the screen's vignette, behind every bit of HUD text
        hud = g.ui.hud
        self.frame = Entity(parent=hud, model="quad", texture=Texture(leaf_frame_image()), z=0.9,
                            color=color.rgba(1, 1, 1, 0), enabled=False)
        self.cue = Entity(parent=hud, position=(0, -0.405, -0.02), enabled=False)
        from .ui import txt, CREAM
        self.cue_bg = Entity(parent=self.cue, model="quad", texture=tex("soft_circle"), scale=(0.26, 0.075),
                             color=color.rgba(0.02, 0.06, 0.02, 0.0), z=0.01)
        self.cue_icon = Entity(parent=self.cue, model="quad", texture=Texture(self._leaf_icon()), scale=0.034,
                               x=-0.058, color=color.rgba(1, 1, 1, 0))
        self.cue_text = txt(self.cue, "HIDDEN", 0.012, 0.0, 0.85, CREAM, origin=(0, 0))
        self._cue_col = CREAM
        self._fit()
        self.driver = Entity(name="bushview")
        self.driver.update = self.update

    @staticmethod
    def _leaf_icon():
        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        pts = []
        for k in range(16):
            t = k / 15
            pts.append((8 + t * 48, 32 - math.sin(t * math.pi) ** 0.8 * 15))
        pts += [(x, 64 - y) for x, y in reversed(pts)]
        d.polygon(pts, fill=(150, 205, 110, 255))
        d.line([(8, 32), (56, 32)], fill=(70, 120, 50, 255), width=3)
        return img.rotate(35, resample=Image.BICUBIC)

    def _fit(self):
        A = window.aspect_ratio
        if A != self._aspect:
            self._aspect = A
            self.frame.scale = (A + 0.02, 1.02)

    # ------------------------------------------------------------------
    def shrub_at(self, x, y, z):
        """The shrub whose leaves (x, y, z) is in, or None."""
        for s in self.grid.get((int(math.floor(x / CELL)), int(math.floor(z / CELL))), ()):
            sx, sz, r = s
            if (x - sx) ** 2 + (z - sz) ** 2 < (r * IN_R) ** 2 and y < r * TOP_K + TOP_PAD:
                return s
        return None

    def _hide_cells(self):
        """The hiding zones (bushes, hay, long grass) by grid cell, rebuilt if the zone list changes."""
        zones = self.g.phys.zones
        if getattr(self, "_zone_n", -1) != len(zones):
            self._zone_n = len(zones)
            self._zone_grid = {}
            for zn in zones:
                if zn.name != "hide":
                    continue
                for i in range(int(math.floor(zn.x0 / CELL)), int(math.floor(zn.x1 / CELL)) + 1):
                    for j in range(int(math.floor(zn.z0 / CELL)), int(math.floor(zn.z1 / CELL)) + 1):
                        self._zone_grid.setdefault((i, j), []).append(zn)
        return self._zone_grid

    def _hidden_now(self):
        g = self.g
        p = g.player
        # the rules walk every zone on the farm; only ask them when you're actually standing in a hiding zone
        # (or, in the story, a scripted hiding place has said so)
        if not (g.state != "coop" and g.flags.get("_hiding")):
            near = self._hide_cells().get((int(math.floor(p.x / CELL)), int(math.floor(p.z / CELL))), ())
            if not any(zn.contains(p.x, p.z, p.y) for zn in near):
                return False
        if g.state == "coop":
            from .coop import hidden_at
            return hidden_at(g, {"x": p.x, "z": p.z, "y": p.y, "crouch": p.crouching})
        return g.player_hidden()

    def _set_cut(self, s):
        """Cut shrub s's leaves away (or none: s None). Only touches the leaf batch's shader on a change."""
        if s == self.cut_on:
            return
        if s is not None and self.cut_shader is None:
            frag = _cut_fragment(FARM_SHADER.fragment)
            if frag is None or not self.leaf_ents:
                self.cut_shader = False
            else:
                sh = Shader(name="farm_shader_bushcut", language=Shader.GLSL, vertex=FARM_SHADER.vertex,
                            fragment=frag, default_input={})
                sh.compile()
                self.cut_shader = sh._shader
        if self.cut_shader is False:
            self.cut_on = s
            return
        if s is not None:
            x, z, r = s
            R = r * CUT_R
            v = PVec4(x, z, R * R, r * TOP_K + CUT_TOP)
            for e in self.leaf_ents:
                if self.cut_on is None:
                    self._orig[id(e)] = e.getShader()
                    e.setShader(self.cut_shader)
                e.setShaderInput("u_bush", v)
                e.setShaderInput("u_bush_k", float(self.cut_k))
        else:
            for e in self.leaf_ents:
                o = self._orig.get(id(e))
                if o is not None:
                    e.setShader(o)
            self._orig = {}
        self.cut_on = s

    def _set_k(self, k):
        if abs(k - self.cut_k) < 1e-4:
            return
        self.cut_k = k
        if self.cut_on is not None and self.cut_shader:
            for e in self.leaf_ents:
                e.setShaderInput("u_bush_k", float(k))

    # ------------------------------------------------------------------
    def update(self):
        g = self.g
        dt = min(time.dt, 0.05)
        if g.state == "paused":
            return
        # wherever the camera is, a bush it's inside has its leaves cut (in a conversation too, when the HUD is
        # away); the frame and the cue are the cow's own view, so they need her eyes (and hang off the HUD)
        live = g.state in ("play", "coop")
        s = None
        if live:
            cp = camera.getPos(g.env.render) if hasattr(g.env, "render") else camera.world_position
            s = self.shrub_at(cp[0], cp[1], cp[2])
        self.cur = s
        # the shrub's leaves: dissolve away while you're in it, back when you step out
        if s is not None:
            if s != self.cut_on:
                if self.cut_on is not None:
                    self._set_k(0.0)        # straight from one bush into the next: start the new one fresh
                self._set_cut(s)
            self._set_k(min(1.0, self.cut_k + dt * CUT_RATE))
        elif self.cut_on is not None:
            k = max(0.0, self.cut_k - dt * CUT_RATE * 1.5)
            self._set_k(k)
            if k <= 0.0:
                self._set_cut(None)
        # the hiding rules, a few times a second
        self.hide_t -= dt
        if self.hide_t <= 0:
            self.hide_t = HIDE_CHECK
            self.hidden = bool(live and not g.cam_free and self._hidden_now())
            st = g.env.state
            lum = st["sun_col"][0] + st["amb_sky"][0]
            self.light = max(0.18, min(1.0, (lum - 0.1) / 1.2))
        eyes = s is not None and not g.cam_free
        fa = self.frame_a + ((1.0 if eyes else 0.0) - self.frame_a) * min(1.0, dt * FRAME_RATE)
        ca = self.cue_a + ((1.0 if self.hidden else 0.0) - self.cue_a) * min(1.0, dt * CUE_RATE)
        if fa < 0.01 and not eyes:
            fa = 0.0
        if ca < 0.01 and not self.hidden:
            ca = 0.0
        key = (fa, self.light)
        if key != getattr(self, "_frame_key", None) or (fa > 0 and self.frame.enabled is False):
            self._frame_key = key
            self.frame_a = fa
            self.frame.enabled = fa > 0
            if fa > 0:
                self._fit()
                k = self.light          # the leaves are lit like the time of day: dark shapes at night
                self.frame.color = color.rgba(k, k, k, fa * 0.9)
        if ca != self.cue_a or (ca > 0 and self.cue.enabled is False):
            self.cue_a = ca
            self.cue.enabled = ca > 0
            if ca > 0:
                c = self._cue_col
                self.cue_text.color = color.rgba(c[0], c[1], c[2], ca)
                self.cue_icon.color = color.rgba(1, 1, 1, ca)
                self.cue_bg.color = color.rgba(0.02, 0.06, 0.02, 0.7 * ca)

    def state(self):
        """For tests: what the bush view is doing right now."""
        return {"shrub": self.cur, "cut": self.cut_on, "k": self.cut_k, "frame": self.frame_a, "cue": self.cue_a,
                "hidden": self.hidden}
