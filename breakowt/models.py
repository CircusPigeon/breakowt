"""Character and prop models, built from primitives with a shared atlas."""
from __future__ import annotations

import math
import random

import numpy as np

from ursina import Entity, scene

from .engine.assets import tex
from .engine.meshbuilder import MeshBuilder, rot_matrix
from .engine.shading import FARM_SHADER, makeover_on, no_shadow
from .texgen import ATLAS, ATLAS_H, ATLAS_W


def uvr(key, inset=0.0):
    x0, y0, x1, y1 = ATLAS[key]
    ix = (x1 - x0) * inset
    iy = (y1 - y0) * inset
    return ((x0 + ix) / ATLAS_W, 1 - (y1 - iy) / ATLAS_H, (x1 - ix) / ATLAS_W, 1 - (y0 + iy) / ATLAS_H)


WHITE = uvr("white", 0.35)

PINK = (0.96, 0.66, 0.70, 1)
HOOF = (0.16, 0.13, 0.11, 1)
HORN = (0.93, 0.89, 0.76, 1)
EYEW = (1, 1, 1, 1)
PUPIL = (0.04, 0.04, 0.05, 1)
NOSTRIL = (0.38, 0.14, 0.18, 1)
SKIN = (0.95, 0.76, 0.64, 1)
MUSTACHE = (0.45, 0.28, 0.14, 1)
BOOT = (0.32, 0.21, 0.13, 1)
BRASS = (0.85, 0.7, 0.25, 1)
DARK = (0.12, 0.12, 0.13, 1)
RED = (0.75, 0.12, 0.1, 1)
METAL = (0.62, 0.64, 0.68, 1)
WOOD = (0.6, 0.43, 0.26, 1)


def blob_shadow(parent, w, d, alpha=0.5, y=0.045):
    """A soft dark ellipse on the ground under a character."""
    mb = MeshBuilder().box((0, y, 0), (w, 0.001, d), uv_rect=(0, 0, 1, 1), faces=[4])
    e = Entity(parent=parent, model=mb.build(), texture=tex("blob_shadow"), shader=FARM_SHADER,
               color=(0, 0, 0, alpha))
    e.set_shader_input("u_unlit", 1.0)
    from panda3d.core import TransparencyAttrib
    e.setTransparency(TransparencyAttrib.MAlpha)
    e.setDepthWrite(False)
    e.setBin("transparent", 0)
    no_shadow(e)
    return e


def _rounded(mb, on):
    """box() or, with the makeover, soft_box(): same call shape, plus a corner radius."""
    def f(pos, size, radius, color=(1, 1, 1, 1), uv_rect=None, rot=(0, 0, 0)):
        if on:
            mb.soft_box(pos, size, color=color, rot=rot, radius=radius, uv_rect=uv_rect)
        else:
            mb.box(pos, size, color=color, rot=rot, uv_rect=uv_rect)
    return f


# eyelid colour per hide (the hide's base colour, slightly shaded)
_LID = {"hide_bw": (0.88, 0.86, 0.82, 1), "hide_brown": (0.88, 0.86, 0.82, 1), "hide_black": (0.14, 0.12, 0.12, 1),
        "hide_gray": (0.7, 0.69, 0.67, 1), "hide_red": (0.48, 0.21, 0.14, 1), "hide_dun": (0.68, 0.55, 0.38, 1)}


class _SoftMB(MeshBuilder):
    """A MeshBuilder whose boxes come out with softly rounded edges (the makeover's people)."""
    def box(self, pos, size, color=(1, 1, 1, 1), rot=(0, 0, 0), uv_density=0.5, faces=None, uv_mode="local",
            uv_rect=None):
        r = min(0.07, 0.3 * min(size))
        if faces is not None or uv_mode != "local" or r < 0.01:
            return MeshBuilder.box(self, pos, size, color=color, rot=rot, uv_density=uv_density, faces=faces,
                                   uv_mode=uv_mode, uv_rect=uv_rect)
        return self.soft_box(pos, size, color=color, rot=rot, radius=r, uv_rect=uv_rect, uv_density=uv_density)


def _mb():
    return _SoftMB() if makeover_on() else MeshBuilder()


def part(parent, mb: MeshBuilder, texture="atlas", **kw):
    if parent is None:
        parent = scene          # (Entity(parent=None) is hung from nothing: it's there, and it's never drawn)
    m = mb.build(solid_rect=WHITE if texture == "atlas" else None)
    if m is None:
        return Entity(parent=parent, **kw)
    return Entity(parent=parent, model=m, texture=tex(texture), shader=FARM_SHADER, **kw)


# --------------------------------------------------------------------------
# cows
# --------------------------------------------------------------------------

def talk_nod(left):
    """A talking cow's nod, in degrees, with `left` seconds of talking to go. It dies away over the last of them and
    ends level (it used to run one frame past the end and jump back)."""
    left = max(0.0, left)
    return math.sin(left * 18) * 8 * min(1.0, left / 0.3)


def _outward(r):
    """This picture the right way round on the +x side of a box, which is the outside of an ear tag (it read 51, backwards)."""
    return r[2], r[1], r[0], r[3]


class CowModel(Entity):
    def __init__(self, hide="hide_bw", bull=False, horns=False, tag="tag_blank", acc=(), scale_=1.0,
                 bell=False, pupils=None, parent=None, **kw):
        super().__init__(parent=parent or scene, **kw)
        self.hide_key = hide
        self.bull = bull
        self.horns = horns or bull
        self.tag = tag
        self.acc = set(acc)
        self.bell = bell
        self.scale_ = scale_
        self.pupil_off = pupils or [(random.uniform(-0.03, 0.03), random.uniform(-0.03, 0.02)) for _ in range(2)]
        self.phase = random.uniform(0, 6.28)
        self.t = random.uniform(0, 10)
        self.graze = 0.0
        self.graze_target = 0.0
        self.head_yaw = 0.0
        self.head_yaw_target = 0.0
        self.head_pitch_extra = 0.0
        self.talk_t = 0.0
        self.lying = 0.0
        self.lying_target = 0.0
        self.crouch = 0.0           # sneaking: body low, legs bent (a co-op cow you left crouched stays down)
        self.crouch_target = 0.0
        self.tucked = 0.0           # hanging by her teeth with her legs up (coopline.py): all four out in front, her nose in the air
        self._leg_rx = [0.0, 0.0, 0.0, 0.0]
        self._body_y = 0.0
        self.rig = Entity(parent=self, scale=scale_)
        self.shadow = blob_shadow(self, 1.5 * scale_ * (1.1 if bull else 1.0), 2.5 * scale_ * (1.1 if bull else 1.0), 0.6)
        self.build()

    def build(self):
        for c in list(self.rig.children):
            c.parent = None
            c.remove_node()
        H = uvr(self.hide_key, 0.02)
        sz = 1.1 if self.bull else 1.0
        self.body = Entity(parent=self.rig)
        self.lantern = None
        mb = MeshBuilder()
        MK = makeover_on()
        rb = _rounded(mb, MK)
        rb((0, 1.06, 0), (0.92 * sz, 0.8 * sz, 1.68 * sz), 0.22, uv_rect=H)
        rb((0, 1.14, -0.72 * sz), (0.88 * sz, 0.72 * sz, 0.36), 0.16, uv_rect=H)
        rb((0, 0.72, 0.05), (0.8 * sz, 0.22, 1.3 * sz), 0.1, uv_rect=H)
        # the neck (narrower than the head with the makeover, or its top shows as a rim round the head)
        rb((0, 1.27, 0.86 * sz), ((0.44 if MK else 0.54) * sz, 0.58 * sz, 0.42), 0.14, uv_rect=H)
        if MK:
            # a little shoulder hump and hip bones, so the silhouette reads as a cow and not a crate
            rb((0, 1.43, 0.5 * sz), (0.7 * sz, 0.16, 0.5), 0.07, uv_rect=H)
            for hx in (-0.3, 0.3):
                rb((hx * sz, 1.42, -0.66 * sz), (0.2, 0.12, 0.24), 0.05, uv_rect=H)
        if not self.bull:
            rb((0, 0.6, -0.35), (0.4, 0.2, 0.38), 0.08, color=PINK, uv_rect=WHITE)
            for tx in (-0.1, 0.1):
                for tz in (-0.46, -0.24):
                    rb((tx, 0.46, tz), (0.06, 0.12, 0.06), 0.025, color=PINK, uv_rect=WHITE)
        if self.bell:
            mb.box((0, 1.0, 1.12 * sz), (0.18, 0.2, 0.12), color=BRASS, uv_rect=WHITE)
            mb.box((0, 1.16, 1.06 * sz), (0.5, 0.05, 0.05), color=(0.35, 0.22, 0.12, 1), uv_rect=WHITE)
        if "shawl" in self.acc and MK:
            # a blanket draped over the shoulders: a rounded shell a little bigger than the body, so it
            # follows the curve of the back and only shows above the flanks, with a fringe along each hem
            mb.soft_box((0, 1.255, 0.45), (0.97 * sz, 0.55, 0.6), radius=0.24, color=(0.55, 0.3, 0.6, 1),
                        uv_rect=WHITE)
            for sx in (-1, 1):
                for i in range(6):
                    mb.box((sx * (0.46 * sz + 0.012), 1.17, 0.2 + i * 0.1), (0.025, 0.12, 0.03),
                           color=(0.6, 0.35, 0.65, 1), uv_rect=WHITE)
        elif "shawl" in self.acc:
            mb.box((0, 1.4, 0.72), (1.0, 0.18, 0.7), color=(0.55, 0.3, 0.6, 1), uv_rect=WHITE)
            for i in range(5):
                mb.box((-0.4 + i * 0.2, 1.22, 1.0), (0.05, 0.3, 0.05), color=(0.6, 0.35, 0.65, 1), uv_rect=WHITE)
        if "bowtie" in self.acc:
            mb.box((-0.1, 1.08, 1.09), (0.16, 0.14, 0.06), color=RED, uv_rect=WHITE, rot=(0, 0, 20))
            mb.box((0.1, 1.08, 1.09), (0.16, 0.14, 0.06), color=RED, uv_rect=WHITE, rot=(0, 0, -20))
            mb.box((0, 1.08, 1.11), (0.07, 0.08, 0.06), color=(0.5, 0.05, 0.05, 1), uv_rect=WHITE)
        if "lantern" in self.acc:
            # Diogenes' lamp, on a cord round the neck: he carried one in broad daylight, looking for an honest man
            cz = 1.16 * sz
            lamp = MeshBuilder()        # (a part of its own: he gives it away on the last co-op level)
            lamp.box((0, 1.16, 1.06 * sz), (0.52, 0.04, 0.04), color=(0.3, 0.22, 0.14, 1), uv_rect=WHITE)
            lamp.box((0, 1.04, cz), (0.02, 0.22, 0.02), color=(0.3, 0.22, 0.14, 1), uv_rect=WHITE)
            lamp.box((0, 0.86, cz), (0.16, 0.04, 0.16), color=(0.18, 0.18, 0.2, 1), uv_rect=WHITE)
            lamp.box((0, 0.74, cz), (0.13, 0.2, 0.13), color=(1.0, 0.85, 0.45, 1), uv_rect=WHITE)
            lamp.box((0, 0.62, cz), (0.16, 0.04, 0.16), color=(0.18, 0.18, 0.2, 1), uv_rect=WHITE)
            for sx in (-1, 1):
                for sz2 in (-1, 1):
                    lamp.box((sx * 0.07, 0.74, cz + sz2 * 0.07), (0.02, 0.22, 0.02), color=(0.18, 0.18, 0.2, 1),
                             uv_rect=WHITE)
            self.lantern = part(self.body, lamp)
        part(self.body, mb)

        self.head = Entity(parent=self.body, position=(0, 1.4, 1.02 * sz))
        self.build_head()

        self.legs = []
        leg_uv = H
        for lx, lz in [(-0.3, 0.62), (0.3, 0.62), (-0.3, -0.62), (0.3, -0.62)]:
            pv = Entity(parent=self.body, position=(lx * sz, 0.78, lz * sz))
            lm = MeshBuilder()
            lrb = _rounded(lm, MK)
            lrb((0, -0.36, 0), (0.2, 0.72, 0.22), 0.07, uv_rect=leg_uv)
            lrb((0, -0.72, 0.01), (0.23, 0.12, 0.26), 0.035, color=HOOF, uv_rect=WHITE)
            if MK:
                # the split in the hoof
                lm.box((0, -0.72, 0.13), (0.015, 0.11, 0.02), color=(0.08, 0.07, 0.06, 1), uv_rect=WHITE)
            part(pv, lm)
            self.legs.append(pv)

        self.tail = Entity(parent=self.body, position=(0, 1.36, -0.9 * sz))
        tm = MeshBuilder()
        if MK:
            tm.soft_box((0, -0.36, -0.03), (0.06, 0.72, 0.06), radius=0.028, uv_rect=H)
            tm.sphere((0, -0.8, -0.03), 0.09, color=(0.16, 0.13, 0.11, 1), segs=7, rings=5, scale=(1, 1.5, 1))
        else:
            tm.box((0, -0.36, -0.03), (0.06, 0.72, 0.06), uv_rect=H)
            tm.box((0, -0.76, -0.03), (0.13, 0.18, 0.13), color=(0.16, 0.13, 0.11, 1), uv_rect=WHITE)
        part(self.tail, tm)

    def build_head(self):
        for c in list(self.head.children):
            c.parent = None
            c.remove_node()
        H = uvr(self.hide_key, 0.02)
        hm = MeshBuilder()
        MK = makeover_on()
        rb = _rounded(hm, MK)
        rb((0, 0.02, 0.28), (0.52, 0.52, 0.6), 0.1, uv_rect=H)
        rb((0, -0.13, 0.65), (0.48, 0.32, 0.24), 0.1, color=PINK, uv_rect=WHITE)
        if MK:
            for nx in (-0.11, 0.11):
                hm.sphere((nx, -0.1, 0.77), 0.042, color=NOSTRIL, segs=8, rings=5, scale=(1, 0.75, 0.4))
            # the mouth sits up on the flat of the muzzle (lower down it poked out under the rounded edge)
            hm.soft_box((0, -0.185, 0.766), (0.26, 0.022, 0.02), radius=0.008, color=NOSTRIL, uv_rect=WHITE)
            # a tuft of hair between the ears, in the hide's base colour
            tuft = _LID.get(self.hide_key, (0.9, 0.88, 0.85, 1))
            for k, (tx, ty) in enumerate([(-0.06, 0.29), (0.025, 0.305), (0.09, 0.285)]):
                hm.sphere((tx, ty, 0.3), 0.055, color=tuft, segs=7, rings=5, scale=(1, 1.25, 0.8),
                          rot=(15, 0, (k - 1) * 25))
        else:
            for nx in (-0.11, 0.11):
                hm.box((nx, -0.1, 0.775), (0.08, 0.06, 0.02), color=NOSTRIL, uv_rect=WHITE)
            hm.box((0, -0.24, 0.77), (0.32, 0.025, 0.02), color=NOSTRIL, uv_rect=WHITE)
        self.ears = []
        for sx in (-1, 1):
            if MK:
                # ears on their own pivots so they can flick
                pv = Entity(parent=self.head, position=(sx * 0.25, 0.14, 0.2))
                em = MeshBuilder()
                em.soft_box((sx * 0.12, 0, 0), (0.27, 0.07, 0.16), radius=0.03, uv_rect=H, rot=(0, 0, sx * 18))
                em.soft_box((sx * 0.13, 0.002, 0.012), (0.2, 0.05, 0.1), radius=0.02, color=PINK, uv_rect=WHITE,
                            rot=(0, 0, sx * 18))
                part(pv, em)
                self.ears.append(pv)
            else:
                hm.box((sx * 0.37, 0.14, 0.2), (0.26, 0.07, 0.15), uv_rect=H, rot=(0, 0, sx * 18))
                hm.box((sx * 0.37, 0.14, 0.215), (0.2, 0.05, 0.1), color=PINK, uv_rect=WHITE,
                       rot=(0, 0, sx * 18))
        if self.horns:
            L = 0.34 if self.bull else 0.2
            for sx in (-1, 1):
                if self.bull:
                    hm.cylinder((sx * 0.2, 0.22, 0.18), 0.07, L, color=HORN, segs=8, rot=(0, 0, -sx * 70),
                                radius_top=0.035, uv_density=1.0)
                    hm.cone((sx * 0.5, 0.33, 0.18), 0.04, 0.2, color=HORN, segs=6, rot=(0, 0, -sx * 10))
                else:
                    hm.cone((sx * 0.16, 0.26, 0.18), 0.055, L, color=HORN, segs=6, rot=(0, 0, -sx * 22))
        # googly eyes. With the makeover the white's centre sits right on the face (z 0.58), so half of it
        # bulges a clear 5 cm out of the head. It used to sit 5 cm further in and only grazed the face, so the
        # whites were nearly flush with it: they flickered in and out with distance and angle, and the black
        # pupils were left floating on the hide's black patches.
        EX, EY, ER, EZ = (0.14, 0.16, 0.082, 0.585) if MK else (0.19, 0.17, 0.105, 0.52)
        PZ = 0.036 if MK else 0.055
        for i, sx in enumerate((-1, 1)):
            hm.sphere((sx * EX, EY, EZ), ER, color=EYEW, segs=12, rings=8, scale=(1, 1, 0.55))
            ox, oy = self.pupil_off[i]
            if MK:
                ox *= 0.85
            hm.sphere((sx * EX + ox, EY - 0.015 + oy, EZ + PZ), 0.05 if not MK else 0.046, color=PUPIL, segs=8,
                      rings=5, scale=(1, 1, 0.5))
            if MK:
                # a shine in each eye, just proud of the pupil
                hm.sphere((sx * EX + ox + 0.016, EY + 0.003 + oy, EZ + PZ + 0.022), 0.013, color=(1, 1, 1, 1),
                          segs=6, rings=4, scale=(1, 1, 0.4))
        self.lids = []
        if MK:
            # eyelids: a pivot at the top of each eye; scaling it down the eye is a blink. Deep enough (z 0.8 of
            # its radius) to cover the pupil and its shine, which stand proud of the white: a shallower lid let
            # the pupil poke through a closed eye.
            for sx in (-1, 1):
                pv = Entity(parent=self.head, position=(sx * EX, EY + ER + 0.006, EZ))
                lm = MeshBuilder()
                lm.sphere((0, -(ER + 0.006), 0.003), ER + 0.006, color=_LID.get(self.hide_key, (0.9, 0.88, 0.85, 1)),
                          segs=12, rings=8, scale=(1, 1, 0.8))
                part(pv, lm)
                # hidden while the eye is open (squashed flat, the lid showed as a rim along the top of the head)
                pv.hide()
                self.lids.append(pv)
        # ear tag
        if self.tag and MK and self.ears:
            # on the ear's own pivot, so it moves with the ear instead of floating when the ear flicks
            tm_ = MeshBuilder()
            tm_.box((0.19, -0.08, 0.04), (0.02, 0.14, 0.14), uv_rect=_outward(uvr(self.tag, 0.05)), rot=(0, 0, 18))
            part(self.ears[1], tm_)
        elif self.tag:
            hm.box((0.44, 0.06, 0.24), (0.02, 0.14, 0.14), uv_rect=_outward(uvr(self.tag, 0.05)), rot=(0, 0, 18))
        if "wig" in self.acc:
            W = (0.97, 0.96, 0.93, 1)
            for (x, y, z, r) in [(0, 0.36, 0.22, 0.2), (-0.16, 0.34, 0.1, 0.16), (0.16, 0.34, 0.1, 0.16),
                                 (-0.3, 0.18, 0.12, 0.13), (0.3, 0.18, 0.12, 0.13), (-0.32, 0.0, 0.1, 0.12),
                                 (0.32, 0.0, 0.1, 0.12), (0, 0.3, -0.05, 0.17), (-0.3, -0.16, 0.08, 0.1),
                                 (0.3, -0.16, 0.08, 0.1)]:
                hm.sphere((x, y, z), r, color=W, segs=8, rings=6)
            hm.box((0, 0.18, -0.2), (0.1, 0.34, 0.1), color=W, uv_rect=WHITE)
            hm.box((0, 0.02, -0.22), (0.2, 0.08, 0.06), color=DARK, uv_rect=WHITE)
        if "laurel" in self.acc:
            # a laurel wreath: small leaves in a ring round the top of the head, between the ears
            LG = (0.33, 0.5, 0.22, 1)
            for k in range(14):
                a = k / 14 * 6.283
                lx, lz = math.cos(a) * 0.27, 0.24 + math.sin(a) * 0.3
                hm.box((lx, 0.29, lz), (0.1, 0.035, 0.05), color=LG, uv_rect=WHITE,
                       rot=(0, -math.degrees(a) + 35, 15 if k % 2 else -15))
        if "daisy" in self.acc:
            cx, cy, cz = (0.2, 0.3, 0.15) if MK else (0.3, 0.3, 0.12)
            for k in range(7):
                a = k / 7 * 6.283
                hm.box((cx + math.cos(a) * 0.07, cy + math.sin(a) * 0.07, cz), (0.07, 0.04, 0.02),
                       color=(1, 1, 1, 1), uv_rect=WHITE, rot=(0, 0, math.degrees(a)))
            hm.sphere((cx, cy, cz + 0.01), 0.04, color=(1, 0.8, 0.1, 1), segs=6, rings=4)
        if "clover" in self.acc:
            # a Golden Clover tucked behind the ear: the Garden's currency, worn like a shop sign
            cx, cy, cz = (-0.21, 0.29, 0.15) if MK else (-0.32, 0.28, 0.14)
            G = (1.0, 0.82, 0.15, 1)
            for k in range(3):
                a = k / 3 * 6.283 + 0.4
                hm.sphere((cx + math.cos(a) * 0.055, cy + math.sin(a) * 0.055, cz), 0.05, color=G, segs=8, rings=5,
                          scale=(1, 1, 0.35))
            hm.box((cx + 0.02, cy - 0.09, cz), (0.02, 0.12, 0.02), color=(0.7, 0.55, 0.1, 1), uv_rect=WHITE,
                   rot=(0, 0, -15))
        if "glasses" in self.acc:
            for sx in (-1, 1):
                hm.cylinder((sx * EX, 0.17, EZ + 0.08), ER + 0.015, 0.02, color=DARK, segs=12, rot=(90, 0, 0),
                            caps=True)
            hm.box((0, 0.2, EZ + 0.09), (max(0.06, 2 * EX - 2 * ER) if MK else 0.16, 0.025, 0.02), color=DARK, uv_rect=WHITE)
        if "bucket" in self.acc:
            # upside down on top of his head, at a jaunty angle, sitting between the horns
            hm.cylinder((0, 0.27, 0.27), 0.17, 0.27, color=METAL, segs=14, radius_top=0.135, rot=(-6, 0, 10))
            hm.cylinder((0, 0.265, 0.27), 0.18, 0.03, color=(0.5, 0.52, 0.55, 1), segs=14, rot=(-6, 0, 10))
            for sx in (-1, 1):
                hm.box((sx * 0.17, 0.33, 0.27), (0.02, 0.06, 0.02), color=DARK, uv_rect=WHITE, rot=(0, 0, 10))
            hm.box((0.005, 0.47, 0.27), (0.36, 0.015, 0.015), color=DARK, uv_rect=WHITE, rot=(0, 0, 10))
        if "moustache" in self.acc:
            if MK:
                # narrower and rounded, to sit on the rounded muzzle instead of past its corners
                hm.soft_box((0, -0.02, 0.775), (0.38, 0.08, 0.05), radius=0.025, color=MUSTACHE, uv_rect=WHITE)
            else:
                hm.box((0, -0.02, 0.78), (0.44, 0.08, 0.05), color=MUSTACHE, uv_rect=WHITE)
        if "chuckhat" in self.acc:
            hm.cylinder((0, 0.27, 0.22), 0.42, 0.03, color=(0.86, 0.75, 0.45, 1), segs=14)
            hm.cylinder((0, 0.29, 0.22), 0.24, 0.2, color=(0.9, 0.78, 0.48, 1), segs=12)
        part(self.head, hm)

    def set_acc(self, name, on=True):
        if on:
            self.acc.add(name)
        else:
            self.acc.discard(name)
        self.build_head()

    def set_tag(self, tag):
        self.tag = tag
        self.build_head()

    # ------------------------------------------------------------------
    def animate(self, dt, speed=0.0, look_target=None, world_yaw=None):
        """speed in m/s; look_target: world (x,z) to turn the head toward.

        Writes rotations straight to Panda (setHpr) instead of through Ursina's property setters,
        which matters with ~50 cows on screen. Ursina rotation (x, y, z) == Panda HPR (-y, -x, z)."""
        self.t += dt
        self.phase += dt * (2.6 + speed * 2.6) if speed > 0.05 else 0
        amp = min(1.0, speed / 2.5) * 26
        s = math.sin(self.phase)
        lr = self._leg_rx
        if speed > 0.05:
            lr[0] = lr[3] = s * amp
            lr[1] = lr[2] = -s * amp
            by = abs(math.cos(self.phase)) * 0.035 * min(1.0, speed / 2)
        else:
            k = max(0.0, 1 - dt * 8)
            for i in range(4):
                lr[i] *= k
            by = self._body_y * k
        self._body_y = by
        # lying down
        self.lying += (self.lying_target - self.lying) * min(1, dt * 2)
        lh = (0.0, 0.0, 0.0, 0.0)
        if self.lying > 0.01:
            by -= self.lying * 0.55
            # Folded under, the way a cow lies: front legs tucked back under the chest, hind legs forward and
            # out to the side. (They used to stick straight out front and back, like a table's.) Each hind leg
            # turns out so it doesn't lie inside the front leg on the same side.
            for i in range(4):
                lr[i] = (80 if i < 2 else -75) * self.lying
            lh = (0.0, 0.0, -32.0 * self.lying, 32.0 * self.lying)
        # crouched: body down and the legs splayed under it (an offset at draw time, not added into lr, which
        # carries over from frame to frame)
        self.crouch += (self.crouch_target - self.crouch) * min(1, dt * 6)
        ck = self.crouch * (1.0 - min(1.0, self.lying * 2.0)) * (1.0 - self.tucked)
        # legs splayed out to the sides (like a cat flattening itself) and tucked a little under the body
        cb = (12.0 * ck, 12.0 * ck, -12.0 * ck, -12.0 * ck)
        cr = (-26.0 * ck, 26.0 * ck, -26.0 * ck, 26.0 * ck)
        if ck > 0.001:
            # as far down as the slanted legs take the hips, so the hooves stay on the grass
            by -= self.legs[0].getY() * (1.0 - math.cos(math.radians(12.0 * ck)) * math.cos(math.radians(26.0 * ck)))
        self.body.setY(by)
        walk_k = min(1.0, speed / 2.0) if speed > 0.05 else 0.0
        # visual only (no game state, no RNG): a slow breath when standing still, and now and then a
        # quick swat of the tail. The seed just keeps a herd from breathing and swatting in unison.
        seed = getattr(self, "_fx_seed", None)
        if seed is None:
            seed = self._fx_seed = (id(self) % 997) / 997.0
        still = max(0.0, 1.0 - speed)
        br = math.sin(self.t * (1.4 + seed * 0.4) + seed * 6.28) * 0.014 * still
        self.body.setScale(1.0 + br * 0.6, 1.0 + br, 1.0 + br * 0.25)
        ears = getattr(self, "ears", None)
        if ears:
            # the makeover's livelier cow: the body rolls with its stride, the ears flick, the eyes blink
            self.body.setR(math.sin(self.phase) * 2.2 * walk_k)
            ecyc = 4.0 + seed * 3.0
            eph = (self.t + seed * 7.0) % ecyc
            flick = math.sin(eph / 0.35 * math.pi) * (1 - eph / 0.35) if eph < 0.35 else 0.0
            for j, e in enumerate(ears):
                sx = -1 if j == 0 else 1
                which = 1.0 if (int((self.t + seed * 7.0) / ecyc) + j) % 2 == 0 else 0.25
                droop = math.sin(self.t * 0.9 + j * 1.7 + seed * 4) * 4 + walk_k * math.sin(self.phase * 2) * 6
                e.setHpr(flick * 18 * which * sx, flick * 10 * which, sx * (droop + flick * 30 * which))
            bcyc = 3.2 + seed * 2.6
            bph = (self.t + seed * 5.0) % bcyc
            # a blink is the lid sliding down over 0.06 s, staying shut 0.04 s and lifting over 0.08 s (it used to
            # pop fully shut for a frame or two and vanish again)
            if bph < 0.06:
                shut = bph / 0.06
            elif bph < 0.10:
                shut = 1.0
            elif bph < 0.18:
                shut = 1.0 - (bph - 0.10) / 0.08
            else:
                shut = 0.0
            for l in self.lids:
                if shut > 0.02:
                    l.show()
                    l.setScale(1, shut, 1)
                else:
                    l.hide()
        swat = 0.0
        cycle = 6.0 + seed * 4.0
        ph = (self.t + seed * 11.0) % cycle
        if ph < 0.7:
            swat = math.sin(ph / 0.7 * math.pi * 3) * 32 * (1 - ph / 0.7)
        for i, lg in enumerate(self.legs):
            lg.setHpr(lh[i], -(lr[i] + cb[i] + (-68.0 if i < 2 else -72.0) * self.tucked), cr[i])
        self.tail.setHpr(0, -12 - abs(swat) * 0.3, math.sin(self.t * 2.1) * 14 + math.sin(self.t * 5.3) * 4 + swat)
        # head
        if look_target is not None:
            dx = look_target[0] - self.getX()
            dz = look_target[1] - self.getZ()
            yaw = -self.getH() if world_yaw is None else world_yaw
            ang = math.degrees(math.atan2(dx, dz)) - yaw
            ang = (ang + 180) % 360 - 180
            self.head_yaw_target = max(-55, min(55, ang))
        else:
            self.head_yaw_target = math.sin(self.t * 0.3) * 8
        self.head_yaw += (self.head_yaw_target - self.head_yaw) * min(1, dt * 4)
        self.graze += (self.graze_target - self.graze) * min(1, dt * 2)
        nod = 0.0
        if self.talk_t > 0:
            self.talk_t -= dt
            nod = talk_nod(self.talk_t)
        rx = self.graze * 45 + nod + self.head_pitch_extra + math.sin(self.t * 1.3) * 2 - 38.0 * self.tucked
        if getattr(self, "ears", None):
            rx += math.cos(self.phase * 2) * 4.5 * walk_k   # head bobs with each step
        self.head.setHpr(-self.head_yaw, -rx, 0)


# --------------------------------------------------------------------------
# farmer
# --------------------------------------------------------------------------

def salad_bowl(mb):
    """Dale's good potato salad. You can see the raisins."""
    mb.cylinder((0, 0, 0), 0.12, 0.13, color=(0.35, 0.55, 0.75, 1), segs=14, radius_top=0.2)
    mb.sphere((0, 0.12, 0), 0.18, color=(0.96, 0.9, 0.62, 1), segs=12, rings=7, scale=(1, 0.5, 1))
    for k in range(9):
        a = k * 2.4
        r = 0.04 + 0.012 * k
        mb.sphere((r * math.cos(a), 0.205 - r * 0.22, r * math.sin(a)), 0.02, color=(0.2, 0.1, 0.09, 1), segs=6, rings=4)


LINEN = (0.95, 0.94, 0.9, 1)


def _ball(mb, pos, r, color, segs=18, rings=12, scale=(1, 1, 1), rot=(0, 0, 0), rect=None):
    """A smooth ball or egg. rect: a patch of the atlas to cover it in, four times round, folded so no seam shows."""
    mb.sphere(pos, r, color=color, segs=segs, rings=rings, scale=scale, rot=rot)
    if rect is not None:
        uv, (u0, v0, u1, v1) = mb.uv[-1], rect
        fold = lambda t, n: np.abs((t * n + 1) % 2 - 1)         # noqa: E731
        mb.uv[-1] = np.stack([u0 + fold(uv[:, 0], 4) * (u1 - u0), v0 + fold(uv[:, 1], 2) * (v1 - v0)], axis=1).astype(np.float32)
        mb.mapped[-1] = True


def _cloth(mb, grid, color, rect=WHITE):
    """A sheet of cloth through a grid of points (rows running down it, columns left to right as you look at its outside),
    seen from both sides."""
    P = np.asarray(grid, dtype=np.float64)
    R, C = P.shape[:2]
    n = np.cross(np.gradient(P, axis=0), np.gradient(P, axis=1))
    n /= np.linalg.norm(n, axis=2, keepdims=True) + 1e-9
    u0, v0, u1, v1 = rect
    uv = [(u0 + (u1 - u0) * c / (C - 1), v1 - (v1 - v0) * r / (R - 1)) for r in range(R) for c in range(C)]
    tris = [t for r in range(R - 1) for c in range(C - 1) for a in (r * C + c,) for t in ((a, a + C, a + C + 1), (a, a + C + 1, a + 1))]
    mb._push(P.reshape(-1, 3), n.reshape(-1, 3), uv, color, tris)
    mb._push(P.reshape(-1, 3), -n.reshape(-1, 3), uv, color, [t[::-1] for t in tris])


def _band(mb, y, h, w, d, r, color, rect=WHITE):
    """A band round something soft_box shaped (w by d, corners rounded by r), standing a little proud of it."""
    ring = []
    for i, (cx, cz) in enumerate(((1, 1), (1, -1), (-1, -1), (-1, 1))):
        for k in range(6):
            a = math.pi / 2 * (i + k / 5)
            ring.append((cx * (w / 2 - r), cz * (d / 2 - r), math.sin(a), math.cos(a)))
    ring.append(ring[0])
    _cloth(mb, [[(x + nx * (r + o), y + t * h / 2, z + nz * (r + o)) for x, z, nx, nz in ring]
                for t, o in ((1, -0.008), (0.8, 0.009), (-0.8, 0.009), (-1, -0.008))], color, rect)


# over a shoulder: up his back, over the top and down his front, as (height, how far forward)
STRAP = ((0.45, -0.226), (0.6, -0.226), (0.74, -0.222), (0.834, -0.197), (0.902, -0.129), (0.928, -0.035), (0.928, 0.035),
         (0.902, 0.129), (0.834, 0.197), (0.76, 0.222), (0.7, 0.238))


def _strap(mb, x, x_back, half, color, rect=WHITE, path=STRAP):
    rows = []
    for i, (y, z) in enumerate(path):
        t = i / (len(path) - 1)
        cx, d = x_back + (x - x_back) * min(1.0, t * 2), math.hypot(y - 0.72, z) or 1.0
        dy, dz = (y - 0.72) / d * 0.02, z / d * 0.02            # its edges go down to the shirt
        rows.append([(cx - half, y - dy, z - dz), (cx - half * 0.8, y, z), (cx + half * 0.8, y, z), (cx + half, y - dy, z - dz)])
    _cloth(mb, rows, color, rect)


class FarmerModel(Entity):
    def __init__(self, parent=None, outfit="day", **kw):
        super().__init__(parent=parent or scene, **kw)
        self.outfit = outfit
        self.t = 0.0
        self.phase = 0.0
        self.pose = "idle"
        self.pose_t = 0.0
        self.tool_name = None
        self.rig = Entity(parent=self)
        self.shadow = blob_shadow(self, 1.0, 0.85, 0.55)
        self.build()

    def _colors(self):
        o = self.outfit
        if o == "pajamas":
            return dict(shirt=(0.55, 0.7, 0.9, 1), pants=(0.55, 0.7, 0.9, 1), shirt_uv=WHITE, pants_uv=WHITE, hat="nightcap",
                        belly=(0.55, 0.7, 0.9, 1))
        if o == "underwear":
            return dict(shirt=(0.97, 0.97, 0.95, 1), pants=SKIN, shirt_uv=WHITE, pants_uv=WHITE, hat="straw", briefs=True,
                        belly=(0.97, 0.97, 0.95, 1))
        if o == "dale":
            # a hat, a moustache and an apron. From a distance, in bad light, he could be anybody
            return dict(shirt=(0.36, 0.56, 0.42, 1), pants=(0.6, 0.5, 0.34, 1), shirt_uv=WHITE, pants_uv=WHITE, hat="straw",
                        belly=(0.95, 0.94, 0.9, 1), band=(0.2, 0.35, 0.6, 1))
        return dict(shirt=(1, 1, 1, 1), pants=(1, 1, 1, 1), shirt_uv=uvr("plaid", 0.02), pants_uv=uvr("denim", 0.02), hat="straw",
                    belly=(0.2, 0.3, 0.52, 1))

    def build(self):
        for c in list(self.rig.children):
            c.parent = None
            c.remove_node()
        C, o = self._colors(), self.outfit
        shirt = dict(color=C["shirt"], uv_rect=C["shirt_uv"])
        pants = dict(color=C["pants"], uv_rect=C["pants_uv"])
        bare = o == "underwear"
        self.hips = Entity(parent=self.rig, position=(0, 0.95, 0))
        tm = MeshBuilder()
        self._torso(tm, C, shirt, pants)
        part(self.hips, tm)
        # legs that bend at the knee
        self.legs, self.knees = [], []
        for sx in (-1, 1):
            pv = Entity(parent=self.hips, position=(sx * 0.15, 0.02, 0))
            lm = MeshBuilder()
            lm.soft_box((0, -0.2, 0), (0.26, 0.54, 0.29), radius=0.12, **pants)
            if bare:
                lm.soft_box((0, -0.07, 0), (0.285, 0.2, 0.32), radius=0.1, color=LINEN, uv_rect=WHITE)      # (his briefs)
            part(pv, lm)
            kn = Entity(parent=pv, position=(0, -0.44, 0))
            sm = MeshBuilder()
            sm.soft_box((0, -0.17, 0), (0.2, 0.44, 0.22) if bare else (0.225, 0.46, 0.245), radius=0.095, **pants)
            self._foot(sm, o, sx)
            part(kn, sm)
            self.legs.append(pv)
            self.knees.append(kn)
        # arms that bend at the elbow, with hands on the ends of them
        self.arms, self.elbows = [], []
        for sx in (-1, 1):
            pv = Entity(parent=self.hips, position=(sx * 0.36, 0.84, 0))
            am = MeshBuilder()
            skin = dict(color=SKIN, uv_rect=WHITE)
            r = 0.09 if bare else 0.106
            am.soft_box((0, -0.18, 0), (r * 1.9, 0.36, r * 2), radius=0.088, **(skin if bare else shirt))
            _ball(am, (0, -0.055, 0), r * 1.04, SKIN if bare else C["shirt"], scale=(1, 1.1, 1.02),
                  rect=None if bare else C["shirt_uv"])
            part(pv, am)
            el = Entity(parent=pv, position=(0, -0.32, 0))
            fm = MeshBuilder()
            if o in ("day", "dale"):
                fm.soft_box((0, -0.03, 0), (0.195, 0.1, 0.205), radius=0.035, **shirt)          # sleeves rolled up
                fm.soft_box((0, -0.16, 0), (0.125, 0.32, 0.135), radius=0.06, **skin)
            elif bare:
                fm.soft_box((0, -0.14, 0), (0.13, 0.36, 0.14), radius=0.06, **skin)
            else:
                fm.soft_box((0, -0.12, 0), (0.18, 0.36, 0.19), radius=0.08, **shirt)
                _band(fm, -0.275, 0.05, 0.18, 0.19, 0.08, LINEN)
            fm.soft_box((0, -0.335, 0.012), (0.085, 0.13, 0.125), radius=0.04, **skin)
            fm.soft_box((-sx * 0.008, -0.41, 0.026), (0.075, 0.1, 0.115), radius=0.035, rot=(-14, 0, 0), **skin)
            fm.soft_box((-sx * 0.045, -0.35, 0.07), (0.04, 0.1, 0.045), radius=0.019, rot=(-24, 0, -sx * 16), **skin)
            part(el, fm)
            self.arms.append(pv)
            self.elbows.append(el)
        self.hand_r = Entity(parent=self.elbows[1], position=(0, -0.36, 0.06))
        self.head = Entity(parent=self.hips, position=(0, 0.92, 0))
        self._face(C)
        self.tool = None
        if self.tool_name:
            self.set_tool(self.tool_name)

    def _torso(self, tm, C, shirt, pants):
        o = self.outfit
        W = dict(color=LINEN, uv_rect=WHITE)
        skin = dict(color=SKIN, uv_rect=WHITE)
        tm.soft_box((0, 0.1, 0), (0.56, 0.36, 0.42), radius=0.17, **(W if o == "underwear" else pants))
        # sloping shoulders, for the arms to come out of
        _ball(tm, (0, 0.79, 0), 0.3, SKIN if o == "underwear" else C["shirt"], scale=(1.28, 0.42, 0.6), segs=24,
              rect=None if o == "underwear" else C["shirt_uv"])
        if o == "underwear":
            # a vest that was the right size once: tucked in at the back, and given up on at the front
            tm.soft_box((0, 0.7, 0), (0.62, 0.42, 0.38), radius=0.17, **skin)
            _ball(tm, (0, 0.28, 0.1), 0.345, SKIN, segs=26, rings=18, scale=(1.02, 0.86, 0.9))
            _ball(tm, (0, 0.385, 0.085), 0.352, LINEN, segs=26, rings=18, scale=(1.02, 0.86, 0.92))
            tm.soft_box((0, 0.4, -0.05), (0.6, 0.66, 0.37), radius=0.16, **W)
            tm.soft_box((0, 0.58, 0.01), (0.53, 0.36, 0.415), radius=0.15, **W)
            for sx in (-1, 1):
                _strap(tm, sx * 0.15, sx * 0.15, 0.04, LINEN)
            _ball(tm, (0, 0.135, 0.372), 0.017, (0.6, 0.38, 0.32, 1), segs=8, rings=5)
            _band(tm, 0.05, 0.055, 0.565, 0.425, 0.17, (0.3, 0.4, 0.8, 1))
            return
        tm.soft_box((0, 0.68, 0), (0.62, 0.46, 0.41), radius=0.17, **shirt)
        for sx in (-1, 1):                              # the collar
            tm.soft_box((sx * 0.075, 0.895, 0.115), (0.15, 0.035, 0.11), radius=0.015, rot=(28, sx * 24, -sx * 16), **shirt)
        if o == "day":
            denim = dict(color=(1, 1, 1, 1), uv_rect=uvr("denim", 0.02))
            pale = dict(color=(1.25, 1.25, 1.2, 1), uv_rect=uvr("denim", 0.02))
            _ball(tm, (0, 0.31, 0.095), 0.355, (1, 1, 1, 1), scale=(1.0, 0.93, 0.92), rect=uvr("denim", 0.02))
            tm.soft_box((0, 0.6, 0.262), (0.38, 0.33, 0.06), radius=0.028, rot=(-24, 0, 0), **denim)
            tm.soft_box((0, 0.6, 0.29), (0.19, 0.15, 0.03), radius=0.013, rot=(-24, 0, 0), **pale)          # the bib pocket
            tm.box((0, 0.665, 0.279), (0.19, 0.012, 0.03), color=(0.75, 0.55, 0.25, 1), uv_rect=WHITE, rot=(-24, 0, 0))
            for sx in (-1, 1):
                _strap(tm, sx * 0.155, sx * 0.05, 0.04, (1, 1, 1, 1), uvr("denim", 0.3))
                _ball(tm, (sx * 0.155, 0.725, 0.243), 0.03, BRASS, segs=10, rings=6, scale=(1, 1, 0.6))
                _ball(tm, (sx * 0.3, 0.24, 0.06), 0.022, BRASS, segs=8, rings=5, scale=(0.6, 1, 1))
                tm.soft_box((sx * 0.13, 0.165, -0.207), (0.15, 0.14, 0.035), radius=0.015, rot=(-4, 0, 0), **pale)      # back pockets
            # a handkerchief, poking up out of one of them. (Hanging down, it was a tail when he sat.)
            for x, y, a in ((0.115, 0.245, 14), (0.15, 0.25, -12)):
                tm.soft_box((x, y, -0.218), (0.05, 0.075, 0.022), radius=0.01, rot=(-6, 0, a), color=(0.78, 0.16, 0.14, 1), uv_rect=WHITE)
        elif o == "dale":
            _ball(tm, (0, 0.31, 0.085), 0.345, C["pants"], scale=(1.0, 0.93, 0.9))
            # the apron: one cloth from the bib to the hem, over the belly. (height, half its width, how far out in the
            # middle and at the edges)
            rows = ((0.875, 0.2, 0.236, 0.222), (0.74, 0.215, 0.25, 0.226), (0.64, 0.235, 0.28, 0.24), (0.53, 0.27, 0.352, 0.25),
                    (0.42, 0.3, 0.408, 0.25), (0.31, 0.315, 0.428, 0.245), (0.18, 0.315, 0.424, 0.235), (0.05, 0.305, 0.4, 0.24),
                    (-0.1, 0.3, 0.375, 0.26), (-0.3, 0.31, 0.36, 0.28))
            _cloth(tm, [[(w * k / 6, y, ze + (zf - ze) * math.sqrt(1 - (0.97 * k / 6) ** 2)) for k in range(-6, 7)]
                        for y, w, zf, ze in rows], LINEN)
            for sx in (-1, 1):
                _strap(tm, sx * 0.17, sx * 0.09, 0.02, LINEN, path=STRAP[3:9])
                # the strings, round to the back, tied in a bow
                _cloth(tm, [[(sx * x, y, z) for x, z in ((0.31, 0.26), (0.355, 0.1), (0.35, -0.02), (0.25, -0.19), (0.0, -0.243))[::sx]]
                            for y in (0.345, 0.31)], LINEN)
                tm.soft_box((sx * 0.07, 0.29, -0.25), (0.13, 0.06, 0.03), radius=0.013, rot=(0, 0, sx * 24), **W)
            am = MeshBuilder()
            am.quad((0, 0.7, 0.272), (0.38, 0.38), rot=(9, 180, 0))
            part(self.hips, am, texture="apron")
        else:
            _ball(tm, (0, 0.32, 0.09), 0.35, C["belly"], scale=(1.0, 0.95, 0.9))
            for y, z in ((0.76, 0.21), (0.6, 0.325), (0.44, 0.392), (0.28, 0.41)):
                _ball(tm, (0, y, z), 0.02, LINEN, segs=8, rings=5)

    @staticmethod
    def _foot(sm, o, sx):
        if o == "underwear":            # odd socks: he dressed in the dark, or he was in the bath
            sock = (0.86, 0.85, 0.8, 1)
            sm.soft_box((0, -0.36, 0), (0.205, 0.26, 0.22), radius=0.09, color=sock, uv_rect=WHITE)
            for y in (-0.275, -0.325):
                _band(sm, y, 0.026, 0.205, 0.22, 0.09, (0.75, 0.2, 0.16, 1) if sx < 0 else (0.2, 0.4, 0.68, 1))
            sm.soft_box((0, -0.465, 0.075), (0.19, 0.125, 0.35), radius=0.058, color=sock, uv_rect=WHITE)
            return
        if o == "pajamas":
            slip = (0.62, 0.2, 0.18, 1)
            sm.soft_box((0, -0.4, 0), (0.24, 0.05, 0.26), radius=0.022, color=LINEN, uv_rect=WHITE)
            sm.soft_box((0, -0.45, 0.075), (0.215, 0.14, 0.38), radius=0.06, color=slip, uv_rect=WHITE)
            sm.box((0, -0.518, 0.075), (0.165, 0.024, 0.32), color=(0.3, 0.2, 0.15, 1), uv_rect=WHITE)
            _ball(sm, (0, -0.37, 0.19), 0.04, LINEN, segs=8, rings=6)
            return
        cuff = dict(color=(1.35, 1.35, 1.3, 1), uv_rect=uvr("denim", 0.02)) if o == "day" else \
            dict(color=(0.5, 0.41, 0.27, 1), uv_rect=WHITE)
        sm.soft_box((0, -0.34, 0), (0.245, 0.085, 0.265), radius=0.035, **cuff)
        if o == "day" and sx > 0:       # a knee he's been through, and what he had to mend it with
            sm.soft_box((0, -0.03, 0.108), (0.16, 0.17, 0.04), radius=0.017, rot=(0, 0, 6), color=(1, 1, 1, 1), uv_rect=uvr("plaid", 0.02))
        dark = (BOOT[0] * 0.55, BOOT[1] * 0.55, BOOT[2] * 0.55, 1)
        sm.soft_box((0, -0.41, -0.005), (0.19, 0.16, 0.215), radius=0.06, color=BOOT, uv_rect=WHITE)
        sm.soft_box((0, -0.452, 0.085), (0.215, 0.125, 0.36), radius=0.058, color=BOOT, uv_rect=WHITE)
        _ball(sm, (0, -0.45, 0.19), 0.105, (BOOT[0] * 1.15, BOOT[1] * 1.15, BOOT[2] * 1.15, 1), segs=12, rings=8, scale=(1.02, 0.62, 0.85))
        sm.soft_box((0, -0.512, 0.085), (0.196, 0.036, 0.35), radius=0.017, color=dark, uv_rect=WHITE)
        for z in (0.045, 0.085, 0.125):
            sm.box((0, -0.385 - (z - 0.045) * 0.35, z), (0.11, 0.012, 0.014), color=(0.8, 0.72, 0.5, 1), uv_rect=WHITE)

    def _face(self, C):
        """Narrow eyes, a drinker's nose, three days of stubble, and a moustache he's prouder of than the farm."""
        o = self.outfit
        lid, blush = (0.86, 0.65, 0.54, 1), (0.95, 0.6, 0.52, 1)
        hm = MeshBuilder()
        hm.cylinder((0, -0.06, 0), 0.105, 0.14, color=lid, segs=14)
        _ball(hm, (0, 0.26, 0.0), 0.2, SKIN, segs=22, rings=15, scale=(0.95, 1.12, 1.0))
        _ball(hm, (0, 0.15, 0.03), 0.172, SKIN, segs=20, rings=13, scale=(1.08, 0.78, 1.0))
        _ball(hm, (0, 0.132, 0.034), 0.172, (0.8, 0.63, 0.53, 1), segs=20, rings=13, scale=(1.06, 0.74, 1.0))       # stubble
        _ball(hm, (0, 0.045, 0.045), 0.12, SKIN, segs=16, rings=10, scale=(1.1, 0.55, 1.0))                        # his other chin
        # what's left of his hair, round the back and sides
        hair = (0.42, 0.3, 0.2, 1)
        _ball(hm, (0, 0.235, -0.04), 0.2, hair, segs=20, rings=13, scale=(1.0, 0.75, 0.96))
        for sx in (-1, 1):
            _ball(hm, (sx * 0.17, 0.245, 0.05), 0.062, hair, segs=12, rings=9, scale=(0.36, 1.35, 0.6))
            _ball(hm, (sx * 0.2, 0.245, -0.005), 0.056, SKIN, segs=12, rings=8, scale=(0.5, 1.05, 0.8))
            _ball(hm, (sx * 0.216, 0.245, 0.006), 0.034, blush, segs=10, rings=6, scale=(0.4, 1, 0.75))
            _ball(hm, (sx * 0.118, 0.217, 0.138), 0.05, blush, segs=14, rings=9, scale=(1, 0.8, 0.34), rot=(0, sx * 38, 0))
            # eyes: whites, a pupil in each, and a heavy lid coming down over the lot
            _ball(hm, (sx * 0.074, 0.3, 0.157), 0.043, EYEW, segs=14, rings=9, scale=(1.05, 1, 0.75))
            _ball(hm, (sx * 0.068, 0.293, 0.183), 0.0185, PUPIL, segs=10, rings=7, scale=(1, 1.05, 0.55))
            hm.sphere((sx * 0.074, 0.302, 0.157), 0.0475, color=lid, segs=14, rings=6, scale=(1.05, 1.0, 0.78), rot=(8, 0, -sx * 14), dome=True)
            hm.soft_box((sx * 0.08, 0.367, 0.168), (0.115, 0.036, 0.05), radius=0.017, color=MUSTACHE, uv_rect=WHITE,
                        rot=(0, sx * 20, sx * 14))
            _ball(hm, (sx * 0.036, 0.214, 0.198), 0.03, (0.93, 0.57, 0.5, 1), segs=10, rings=7)
            # the moustache: out from under the nose, down, and up again at the ends
            for x, y, z, r, sc, rot in ((0.058, 0.166, 0.196, 0.062, (1.3, 0.72, 0.72), (0, sx * 20, sx * -16)),
                                        (0.128, 0.137, 0.158, 0.05, (1.3, 0.72, 0.75), (0, sx * 42, sx * -24)),
                                        (0.178, 0.135, 0.112, 0.03, (1.2, 0.75, 0.8), (0, sx * 55, sx * 22)),
                                        (0.2, 0.16, 0.098, 0.018, (0.9, 1.3, 0.9), (0, 0, sx * -20))):
                _ball(hm, (sx * x, y, z), r, MUSTACHE, segs=14, rings=9, scale=sc, rot=rot)
        _ball(hm, (0, 0.24, 0.214), 0.06, (0.93, 0.53, 0.47, 1), segs=14, rings=10, scale=(1, 0.95, 1))
        _ball(hm, (0, 0.1, 0.183), 0.04, (0.76, 0.45, 0.4, 1), segs=12, rings=7, scale=(1.4, 0.42, 0.6))
        if o == "day":                  # something to chew
            hm.cylinder((0.045, 0.108, 0.2), 0.006, 0.24, color=(0.86, 0.74, 0.36, 1), segs=6, rot=(62, 34, 0))
            _ball(hm, (0.17, 0.225, 0.385), 0.018, (0.9, 0.78, 0.4, 1), segs=8, rings=6, scale=(0.8, 0.8, 2.2), rot=(-26, 34, 0))
        if C["hat"] == "nightcap":
            red = (0.9, 0.3, 0.3, 1)
            hm.cylinder((0, 0.372, 0), 0.232, 0.06, color=LINEN, segs=22, radius_top=0.216)
            hm.cylinder((0, 0.41, 0), 0.208, 0.2, color=red, segs=18, radius_top=0.12, rot=(-12, 0, 0))
            hm.cylinder((0, 0.6, -0.04), 0.122, 0.17, color=red, segs=14, radius_top=0.03, rot=(-62, 0, 0))
            _ball(hm, (0, 0.67, -0.2), 0.055, LINEN, segs=12, rings=8)
        else:
            hm.cylinder((0, 0.435, 0), 0.231, 0.055, color=C.get("band", RED), segs=20, radius_top=0.226)
        part(self.head, hm)
        if C["hat"] == "straw":
            sm = MeshBuilder()
            sm.cylinder((0, 0.4, 0), 0.43, 0.035, color=(1, 1, 1, 1), segs=24, radius_top=0.24, uv_density=2)
            sm.cylinder((0, 0.43, 0), 0.224, 0.155, color=(1, 1, 1, 1), segs=20, radius_top=0.198, uv_density=2)
            sm.sphere((0, 0.585, 0), 0.198, color=(1, 1, 1, 1), segs=20, rings=6, scale=(1, 0.34, 1), dome=True, uv_density=2)
            part(self.head, sm, texture="straw")

    def set_outfit(self, outfit):
        if outfit != self.outfit:
            self.outfit = outfit
            self.build()

    def set_tool(self, name):
        self.tool_name = name
        if self.tool is not None:
            self.tool.parent = None
            self.tool.remove_node()
            self.tool = None
        if not name:
            return
        mb = MeshBuilder()
        if name == "pitchfork":
            mb.box((0, 0, 0.2), (0.04, 0.04, 1.6), color=WOOD, uv_rect=WHITE)
            mb.box((0, 0, 1.02), (0.3, 0.03, 0.04), color=METAL, uv_rect=WHITE)
            for x in (-0.13, 0, 0.13):
                mb.box((x, 0, 1.2), (0.025, 0.025, 0.36), color=METAL, uv_rect=WHITE)
        elif name == "clipboard":
            mb.box((0, 0.05, 0.15), (0.26, 0.34, 0.02), color=WOOD, uv_rect=WHITE, rot=(-60, 0, 0))
            mb.box((0, 0.07, 0.16), (0.22, 0.26, 0.022), color=(0.97, 0.97, 0.95, 1), uv_rect=WHITE, rot=(-60, 0, 0))
        elif name == "flashlight":
            mb.cylinder((0, 0, 0), 0.04, 0.26, color=DARK, segs=8, rot=(90, 0, 0))
            mb.cylinder((0, 0, 0.24), 0.055, 0.06, color=(1, 1, 0.8, 1), segs=8, rot=(90, 0, 0))
        elif name == "wrench":
            mb.box((0, 0, 0.12), (0.05, 0.03, 0.34), color=METAL, uv_rect=WHITE)
            mb.box((0, 0, 0.3), (0.12, 0.03, 0.08), color=METAL, uv_rect=WHITE)
        elif name == "rope":
            mb.cylinder((0, -0.05, 0.05), 0.14, 0.08, color=(0.8, 0.7, 0.45, 1), segs=10)
        elif name == "knife":
            mb.box((0, 0, 0.05), (0.04, 0.05, 0.14), color=DARK, uv_rect=WHITE)
            mb.box((0, 0, 0.25), (0.015, 0.06, 0.26), color=(0.85, 0.87, 0.9, 1), uv_rect=WHITE)
        elif name == "bowling_ball":
            mb.sphere((0, -0.05, 0.1), 0.14, color=(0.2, 0.3, 0.8, 1), segs=10, rings=7)
        elif name == "hammer":
            mb.box((0, 0, 0.15), (0.04, 0.04, 0.4), color=WOOD, uv_rect=WHITE)
            mb.box((0, 0, 0.35), (0.16, 0.06, 0.06), color=DARK, uv_rect=WHITE)
        elif name == "bucket":
            mb.cylinder((0, -0.3, 0.05), 0.16, 0.3, color=METAL, segs=10, radius_top=0.19)
        elif name == "salad":
            salad_bowl(mb)
        elif name == "oilcan":
            mb.cylinder((0, -0.1, 0.05), 0.08, 0.14, color=RED, segs=8)
            mb.box((0, 0.05, 0.14), (0.02, 0.02, 0.2), color=METAL, uv_rect=WHITE, rot=(-30, 0, 0))
        self.tool = part(self.hand_r, mb)

    # ------------------------------------------------------------------
    def animate(self, dt, speed=0.0, pose=None):
        self.t += dt
        if pose is not None and pose != self.pose:
            self.pose = pose
            self.pose_t = 0.0
        self.pose_t += dt
        p = self.pose
        L, R = self.legs
        AL, AR = self.arms
        self.rig.rotation_x = 0
        self.rig.y = self.rig.z = 0
        self.hips.rotation_z = 0
        self.head.rotation_x = 0
        # knees and elbows: how far each is bent, left and right (a knee bends back, an elbow forward)
        kn, eb = (4.0, 4.0), (12.0, 0.0 if self.tool_name else 12.0)
        if p in ("walk", "run") or speed > 0.1:
            rate = 5.5 if speed < 3 else 9.0
            self.phase += dt * rate * max(0.6, speed / 2.2)
            a = min(1.0, speed / 2.0) * (30 if speed < 3 else 45)
            s = math.sin(self.phase)
            L.rotation_x = s * a
            R.rotation_x = -s * a
            AL.rotation_x = -s * a * 0.8
            if self.tool_name in ("flashlight", "pitchfork", "clipboard", "rope", "knife", "salad"):
                AR.rotation_x = -70 if self.tool_name == "flashlight" else -50
            else:
                AR.rotation_x = s * a * 0.8
            self.hips.y = 0.95 + abs(math.cos(self.phase)) * 0.04
            self.hips.rotation_z = math.sin(self.phase) * 3
            # the leg that's swinging forward picks its foot up
            c, k, e = math.cos(self.phase), (38.0 if speed < 3 else 75.0) * min(1.0, speed / 1.5), 22.0 if speed < 3 else 75.0
            kn = 5 + max(0.0, -c) * k, 5 + max(0.0, c) * k
            eb = e, 0.0 if self.tool_name else e
        else:
            for lg in (L, R):
                lg.rotation_x *= max(0, 1 - dt * 10)
            self.hips.y = 0.95 + math.sin(self.t * 2) * 0.01
            if p == "work":
                AR.rotation_x = -60 + math.sin(self.t * 9) * 35
                AL.rotation_x = -30
                self.head.rotation_x = 20
            elif p == "sharpen":
                AR.rotation_x = -60 + math.sin(self.t * 5) * 15
                AL.rotation_x = -55 + math.sin(self.t * 5 + 1) * 12
                self.head.rotation_x = 25
            elif p == "talk":
                AR.rotation_x = -30 + math.sin(self.t * 6) * 20
                AL.rotation_x = -10
                eb = 15.0, 0.0 if self.tool_name else 45.0
                self.head.rotation_x = math.sin(self.t * 9) * 6
            elif p == "look":
                self.head.rotation_y = math.sin(self.pose_t * 1.8) * 60
                AL.rotation_x = AR.rotation_x = -5
            elif p == "point":
                AR.rotation_x = -90
                AL.rotation_x = 0
            elif p == "count":
                AR.rotation_x = -45
                AL.rotation_x = -60
                self.head.rotation_x = 10 + math.sin(self.t * 3) * 6
                self.head.rotation_y = math.sin(self.t * 0.9) * 35
            elif p == "ow":
                AL.rotation_x = -150
                AR.rotation_x = -10
                self.head.rotation_z = math.sin(self.t * 8) * 8
            elif p == "lunge":
                k = min(1.0, self.pose_t / 0.25)
                AR.rotation_x = -80 * k
                AL.rotation_x = -80 * k
                self.rig.rotation_x = 20 * k
            elif p == "windup":
                AR.rotation_x = -150 + math.sin(self.t * 20) * 5
                AL.rotation_x = -140
                self.rig.rotation_x = -10
            elif p == "stuck":
                AR.rotation_x = -80 + math.sin(self.t * 20) * 8
                AL.rotation_x = -80 + math.sin(self.t * 20 + 1) * 8
                self.rig.rotation_x = 25
            elif p == "fallen":
                k = min(1.0, self.pose_t / 0.35)
                self.rig.rotation_x = 88 * k
                self.rig.y = 0.25 * k
                AL.rotation_x = AR.rotation_x = -160 * k
            elif p in ("sleep", "sleep_look"):
                # flat on his back; "sleep_look": something woke him and his head turns on the pillow
                self.rig.rotation_x = -88
                self.rig.y = 0.8
                kn = eb = (0.0, 0.0)
                AL.rotation_x = AR.rotation_x = 0
                if p == "sleep_look":
                    self.head.rotation_y = math.sin(self.pose_t * 1.6) * 45
            elif p in ("nap", "sit"):
                # sitting in a chair; "nap" leans back with the head lolling
                self.hips.y = 0.55
                L.rotation_x = R.rotation_x = -85
                kn = 85.0, 85.0
                self.rig.rotation_x = -10 if p == "nap" else 0
                self.rig.z = 0.1 if p == "nap" else 0       # (leaning on the chair's back, not through it)
                AL.rotation_x = AR.rotation_x = -25 if p == "nap" else -40
                self.head.rotation_x = -22 + math.sin(self.t * 0.8) * 3 if p == "nap" else 0
            elif p == "hurt":
                self.rig.rotation_x = -15
                AL.rotation_x = AR.rotation_x = -40
            elif p == "throw":
                k = self.pose_t / 0.4
                AR.rotation_x = -160 + min(1, k) * 200
            elif p == "shrug":
                AL.rotation_x = AR.rotation_x = -40
                eb = 50.0, 50.0
                self.hips.rotation_z = 0
            else:
                # idle: arms hang with a slight sway in time with the breathing (visual only)
                sway = math.sin(self.t * 2) * 3
                AL.rotation_x += (sway - AL.rotation_x) * min(1, dt * 6)
                AR.rotation_x += ((-20 if self.tool_name else -sway) - AR.rotation_x) * min(1, dt * 6)
                self.head.rotation_y *= max(0, 1 - dt * 3)
        if p in ("point", "lunge", "windup", "stuck", "fallen", "throw"):
            eb = 0.0, 0.0
        f = min(1.0, dt * 14)
        for j, want in ((*zip(self.knees, kn), *zip(self.elbows, (-eb[0], -eb[1])))):
            j.rotation_x += (want - j.rotation_x) * f


# --------------------------------------------------------------------------
# rooster
# --------------------------------------------------------------------------

class RoosterModel(Entity):
    def __init__(self, parent=None, headband=False, **kw):
        super().__init__(parent=parent or scene, **kw)
        self.t = 0
        self.rig = Entity(parent=self)
        blob_shadow(self, 0.6, 0.7, 0.4, y=0.03)
        mb = MeshBuilder()
        body = (0.85, 0.35, 0.12, 1)
        mb.sphere((0, 0.45, 0), 0.26, color=body, segs=10, rings=7, scale=(0.9, 0.9, 1.2))
        mb.box((0, 0.6, -0.3), (0.06, 0.4, 0.2), color=(0.1, 0.35, 0.25, 1), uv_rect=WHITE, rot=(-30, 0, 0))
        mb.box((0.06, 0.62, -0.28), (0.04, 0.36, 0.16), color=(0.08, 0.2, 0.4, 1), uv_rect=WHITE, rot=(-40, 0, 10))
        # a neck, up into the head (and still in it when that's down pecking or back crowing)
        mb.cylinder((0, 0.47, 0.11), 0.16, 0.26, color=body, segs=10, radius_top=0.085, rot=(22, 0, 0))
        for sx in (-1, 1):
            # a thigh, with the leg going up inside it (the legs stopped 2 cm short of him)
            mb.cylinder((sx * 0.08, 0.16, 0.02), 0.026, 0.19, color=body, segs=8, radius_top=0.075)
            mb.box((sx * 0.08, 0.12, 0.02), (0.03, 0.26, 0.03), color=(0.95, 0.75, 0.2, 1), uv_rect=WHITE)
            mb.box((sx * 0.08, 0.0, 0.06), (0.08, 0.02, 0.12), color=(0.95, 0.75, 0.2, 1), uv_rect=WHITE)
        part(self.rig, mb)
        self.head = Entity(parent=self.rig, position=(0, 0.68, 0.22))
        hm = MeshBuilder()
        hm.sphere((0, 0.06, 0), 0.12, color=body, segs=8, rings=6)
        hm.box((0, 0.2, 0), (0.04, 0.12, 0.16), color=(0.9, 0.1, 0.1, 1), uv_rect=WHITE)
        hm.box((0, -0.06, 0.1), (0.04, 0.1, 0.06), color=(0.9, 0.1, 0.1, 1), uv_rect=WHITE)
        hm.cone((0, 0.04, 0.1), 0.04, 0.1, color=(0.95, 0.75, 0.2, 1), segs=5, rot=(90, 0, 0))
        for sx in (-1, 1):
            hm.sphere((sx * 0.08, 0.1, 0.06), 0.035, color=EYEW, segs=6, rings=4)
            hm.sphere((sx * 0.1, 0.1, 0.07), 0.018, color=PUPIL, segs=5, rings=3)
        if headband:
            hm.cylinder((0, 0.12, 0), 0.125, 0.04, color=(0.85, 0.1, 0.1, 1), segs=10)
            hm.box((0, 0.13, -0.16), (0.03, 0.03, 0.1), color=(0.85, 0.1, 0.1, 1), uv_rect=WHITE, rot=(30, 0, 0))
            hm.box((0.03, 0.1, -0.19), (0.03, 0.03, 0.1), color=(0.85, 0.1, 0.1, 1), uv_rect=WHITE, rot=(50, 20, 0))
        part(self.head, hm)

    def animate(self, dt, speed=0.0, peck=False):
        self.t += dt
        self.rig.y = abs(math.sin(self.t * 12)) * 0.05 * min(1, speed)
        if peck:
            self.head.rotation_x = 40 + math.sin(self.t * 25) * 20
        else:
            self.head.rotation_x = math.sin(self.t * 3) * 10
            self.head.z = 0.22 + math.sin(self.t * 6) * 0.03


# --------------------------------------------------------------------------
# vehicles and props
# --------------------------------------------------------------------------

def tractor_model(parent=None, **kw):
    root = Entity(parent=parent or scene, **kw)
    mb = MeshBuilder()
    G = (0.18, 0.5, 0.2, 1)
    Y = (0.95, 0.8, 0.15, 1)
    mb.box((0, 1.25, 0.9), (1.0, 0.9, 2.0), color=G, uv_rect=WHITE)
    mb.box((0, 1.05, -0.5), (1.3, 0.5, 1.4), color=G, uv_rect=WHITE)
    mb.box((0, 1.5, -0.6), (0.7, 0.12, 0.6), color=(0.15, 0.15, 0.15, 1), uv_rect=WHITE)
    mb.box((0, 1.85, -0.9), (0.7, 0.6, 0.1), color=(0.15, 0.15, 0.15, 1), uv_rect=WHITE)
    mb.box((0, 1.25, 1.92), (0.8, 0.7, 0.06), color=(0.2, 0.2, 0.2, 1), uv_rect=WHITE)
    mb.cylinder((0.3, 1.7, 1.3), 0.06, 1.0, color=DARK, segs=8)
    # steering wheel: a rim (not a solid disc, which blocked the driver's view) tipped back toward the seat,
    # on a column running down and forward into the dash
    wc = np.array([0.0, 1.74, 0.12])
    tilt = 55.0
    Rw = rot_matrix(tilt, 0, 0)
    rim, n_seg = 0.17, 16
    for k in range(n_seg):
        a0, a1 = 2 * math.pi * k / n_seg, 2 * math.pi * (k + 1) / n_seg
        mid = (a0 + a1) / 2
        p = wc + Rw @ np.array([math.cos(mid) * rim, math.sin(mid) * rim, 0.0])
        mb.box(tuple(p), (2 * rim * math.sin(math.pi / n_seg) + 0.01, 0.026, 0.026), color=DARK, uv_rect=WHITE,
               rot=(tilt, 0, math.degrees(mid) + 90))
    for k in range(3):
        a = math.pi / 2 + 2 * math.pi * k / 3
        p = wc + Rw @ np.array([math.cos(a) * rim / 2, math.sin(a) * rim / 2, 0.0])
        mb.box(tuple(p), (rim, 0.018, 0.018), color=DARK, uv_rect=WHITE, rot=(tilt, 0, math.degrees(a)))
    col_dir = Rw @ np.array([0.0, 0.0, 1.0])
    mb.box(tuple(wc + col_dir * 0.24), (0.04, 0.04, 0.48), color=DARK, uv_rect=WHITE, rot=(tilt, 0, 0))
    for sx in (-1, 1):
        mb.cylinder((sx * 0.75, 0.85, -0.6), 0.85, 0.45, color=(0.12, 0.12, 0.12, 1), segs=16,
                    rot=(0, 0, 90 if sx < 0 else -90))
        mb.cylinder((sx * 0.8, 0.85, -0.6), 0.45, 0.42, color=Y, segs=12, rot=(0, 0, 90 if sx < 0 else -90))
        mb.cylinder((sx * 0.6, 0.45, 1.4), 0.45, 0.3, color=(0.12, 0.12, 0.12, 1), segs=14,
                    rot=(0, 0, 90 if sx < 0 else -90))
        mb.cylinder((sx * 0.64, 0.45, 1.4), 0.25, 0.28, color=Y, segs=10, rot=(0, 0, 90 if sx < 0 else -90))
    part(root, mb)
    lm = MeshBuilder()
    for sx in (-1, 1):
        lm.quad((sx * 0.505, 1.35, 1.0), (1.3, 0.33), rot=(0, -90 * sx, 0))
    Entity(parent=root, model=lm.build(), texture=tex("john_steer"), shader=FARM_SHADER)
    root.exhaust_top = (0.3, 2.7, 1.3)
    return root


# Chuck stands about 2.5 m in his hat. The pickup was built at real-truck size (cab roof under 2 m), so next to him
# it looked like a toy he couldn't fold himself into. Built the same, then scaled up as a whole: cab roof 2.5 m,
# 6 m long, 2.5 m wide.
PICKUP_SCALE = 1.3
CHROME, TYRE, GLASS, SHINE = (0.74, 0.76, 0.8, 1), (0.1, 0.1, 0.105, 1), (0.17, 0.24, 0.3, 1), (0.4, 0.52, 0.6, 1)


def _wheel(mb, x, y, z, r, w, hub):
    """A road wheel at the side of something (x < 0: the left), its middle at (x, y, z): tyre, rim and hub cap."""
    s = 1 if x > 0 else -1
    rot = (0, 0, -90 * s)           # (a cylinder stands on its foot: tip it over to point out of that side)
    mb.cylinder((x - s * w / 2, y, z), r, w, color=TYRE, segs=20, rot=rot)
    mb.cylinder((x + s * w / 2, y, z), r * 0.66, 0.012, color=(0.2, 0.2, 0.21, 1), segs=18, rot=rot)
    mb.cylinder((x + s * w / 2, y, z), r * 0.56, 0.03, color=hub, segs=16, rot=rot, radius_top=r * 0.46)
    mb.sphere((x + s * (w / 2 + 0.03), y, z), r * 0.2, color=CHROME, segs=10, rings=6, scale=(0.45, 1, 1))


def _cab_top(mb, body, y0, y1, bottom, top):
    """The windowed half of a cab: narrower at the roof, painted, with dark glass let into all four sides.
    bottom, top: (half width, back z, front z) at y0 and at y1."""
    ring = lambda y, b: [np.array(q) for q in ((-b[0], y, b[1]), (b[0], y, b[1]), (b[0], y, b[2]), (-b[0], y, b[2]))]
    lo, hi = ring(y0, bottom), ring(y1, top)
    mid = (sum(lo) + sum(hi)) / 8
    for i in range(4):
        a, b, c, d = lo[i], lo[(i + 1) % 4], hi[(i + 1) % 4], hi[i]
        n = np.cross(b - a, d - a)
        n = n / np.linalg.norm(n)
        if n @ (a - mid) < 0:
            n = -n

        def at(u, v, out):          # a point on that side: u along it, v up it
            return tuple((a + (b - a) * u) * (1 - v) + (d + (c - d) * u) * v + n * out)
        mb.poly([a, b, c, d], color=body)
        e = 0.1 if i % 2 else 0.07          # (the doors have fatter pillars than the windscreen)
        mb.poly([at(e, 0.1, 0.012), at(1 - e, 0.1, 0.012), at(1 - e, 0.9, 0.012), at(e, 0.9, 0.012)], color=GLASS)
        for u, w in ((0.2, 0.13), (0.38, 0.05)):        # the sky, across the glass
            mb.poly([at(u, 0.12, 0.018), at(u + w, 0.12, 0.018), at(u + w + 0.16, 0.88, 0.018),
                     at(u + 0.16, 0.88, 0.018)], color=SHINE)
    return lo, hi


def pickup_model(parent=None, color_=(0.7, 0.12, 0.1, 1), trim=(0.9, 0.86, 0.76, 1), sticker="bumper_chuck",
                 load="hay", **kw):
    """An old farm pickup: round lamps, a chrome face, a bed you can see into, and something in it.
    load: "hay" (Chuck's: a bale and the spare) or "grill" (Dale's: a man of one idea)."""
    kw.setdefault("scale", PICKUP_SCALE)
    root = Entity(parent=parent or scene, **kw)
    mb = MeshBuilder()
    body, under = color_, (0.13, 0.12, 0.12, 1)
    dark = (color_[0] * 0.55, color_[1] * 0.55, color_[2] * 0.55, 1)
    # what it's built on
    for sx in (-1, 1):
        mb.box((sx * 0.45, 0.5, -0.4), (0.12, 0.14, 4.3), color=under, uv_rect=WHITE)
    for z in (1.1, -1.6):
        mb.cylinder((-0.8, 0.42, z), 0.07, 1.6, color=under, segs=8, rot=(0, 0, -90))
    mb.cylinder((0.6, 0.42, -2.6), 0.05, 1.1, color=(0.35, 0.3, 0.27, 1), segs=8, rot=(90, 0, 0))
    # nose: a rounded bonnet between two fenders
    mb.soft_box((0, 0.98, 1.2), (1.36, 0.52, 1.34), radius=0.12, color=body, uv_rect=WHITE)
    mb.box((0, 0.7, 1.15), (1.5, 0.3, 1.3), color=dark, uv_rect=WHITE)
    mb.box((0, 1.243, 1.22), (0.05, 0.012, 1.1), color=CHROME, uv_rect=WHITE)
    for sx in (-1, 1):
        mb.soft_box((sx * 0.8, 0.88, 1.13), (0.32, 0.56, 1.46), radius=0.12, color=body, uv_rect=WHITE)
    # the cab
    mb.soft_box((0, 0.92, 0.06), (1.9, 0.76, 1.3), radius=0.08, color=body, uv_rect=WHITE)
    _cab_top(mb, body, 1.27, 1.86, (0.87, -0.56, 0.72), (0.76, -0.48, 0.36))
    mb.soft_box((0, 1.89, -0.06), (1.62, 0.12, 0.98), radius=0.055, color=body, uv_rect=WHITE)
    for sx in (-1, 1):
        for z in (-0.52, 0.6):                                          # the doors
            mb.box((sx * 0.951, 0.93, z), (0.006, 0.6, 0.016), color=dark, uv_rect=WHITE)
        mb.box((sx * 0.96, 1.08, -0.36), (0.03, 0.035, 0.17), color=CHROME, uv_rect=WHITE)
        mb.box((sx * 0.95, 0.86, 0.04), (0.014, 0.075, 1.06), color=trim, uv_rect=WHITE)
        mb.box((sx * 0.95, 1.33, 0.56), (0.14, 0.02, 0.02), color=CHROME, uv_rect=WHITE)
        mb.soft_box((sx * 1.02, 1.42, 0.55), (0.05, 0.22, 0.16), radius=0.02, color=CHROME, uv_rect=WHITE)
        mb.box((sx * 0.9, 0.52, 0.04), (0.2, 0.06, 1.1), color=under, uv_rect=WHITE)      # the step
    # the bed: a floor, four sides, and wheel arches standing out from them
    mb.box((0, 0.76, -1.58), (1.66, 0.08, 1.98), color=(0.3, 0.22, 0.15, 1), uv_rect=WHITE)
    for i in range(5):
        mb.box((-0.6 + i * 0.3, 0.803, -1.58), (0.03, 0.01, 1.94), color=CHROME, uv_rect=WHITE)
    for sx in (-1, 1):
        mb.box((sx * 0.86, 0.9, -1.6), (0.1, 0.56, 2.04), color=body, uv_rect=WHITE)
        mb.soft_box((sx * 0.86, 1.2, -1.6), (0.17, 0.08, 2.1), radius=0.035, color=body, uv_rect=WHITE)
        mb.soft_box((sx * 0.9, 0.86, -1.6), (0.2, 0.46, 1.3), radius=0.09, color=body, uv_rect=WHITE)
    mb.box((0, 0.98, -0.62), (1.66, 0.46, 0.06), color=body, uv_rect=WHITE)
    mb.soft_box((0, 0.95, -2.6), (1.66, 0.52, 0.09), radius=0.03, color=body, uv_rect=WHITE)
    mb.box((0, 0.97, -2.648), (1.2, 0.26, 0.008), color=dark, uv_rect=WHITE)
    # wheels, in the dark of their arches
    for sx in (-1, 1):
        for z in (1.1, -1.6):
            mb.cylinder((sx * 0.7, 0.44, z), 0.52, 0.275, color=(0.05, 0.05, 0.055, 1), segs=20, rot=(0, 0, -90 * sx))
            _wheel(mb, sx * 0.86, 0.42, z, 0.42, 0.28, trim)
        mb.box((sx * 0.84, 0.36, -2.12), (0.24, 0.4, 0.02), color=under, uv_rect=WHITE)    # mud flaps
    # its face
    mb.box((0, 0.93, 1.862), (1.1, 0.36, 0.03), color=(0.07, 0.07, 0.08, 1), uv_rect=WHITE)
    for i in range(5):
        mb.box((0, 0.79 + i * 0.07, 1.88), (1.06, 0.022, 0.03), color=CHROME, uv_rect=WHITE)
    for y in (0.745, 1.115):
        mb.box((0, y, 1.875), (1.16, 0.03, 0.05), color=CHROME, uv_rect=WHITE)
    for sx in (-1, 1):
        mb.cylinder((sx * 0.76, 0.96, 1.8), 0.17, 0.1, color=CHROME, segs=18, rot=(90, 0, 0))
        mb.sphere((sx * 0.76, 0.96, 1.895), 0.135, color=(1.0, 0.96, 0.8, 1), segs=14, rings=8, scale=(1, 1, 0.4))
        mb.box((sx * 0.76, 0.72, 1.86), (0.16, 0.06, 0.03), color=(0.95, 0.55, 0.15, 1), uv_rect=WHITE)
        mb.soft_box((sx * 0.78, 1.0, -2.655), (0.13, 0.26, 0.03), radius=0.012, color=(0.8, 0.08, 0.06, 1), uv_rect=WHITE)
    mb.soft_box((0, 0.55, 1.93), (1.96, 0.17, 0.12), radius=0.05, color=CHROME, uv_rect=WHITE)
    mb.soft_box((0, 0.56, -2.67), (1.9, 0.2, 0.1), radius=0.04, color=CHROME, uv_rect=WHITE)
    mb.box((0.0, 0.555, 1.995), (0.36, 0.15, 0.012), color=trim, uv_rect=WHITE)
    mb.box((0.42, 0.56, -2.724), (0.36, 0.15, 0.012), color=trim, uv_rect=WHITE)
    # and what's in the back
    if load == "hay":
        mb.soft_box((-0.28, 1.04, -1.12), (0.94, 0.46, 0.62), radius=0.05, uv_rect=uvr("hay", 0.02), rot=(0, 8, 0))
        for dx in (-0.22, 0.22):
            mb.soft_box((-0.28 + dx, 1.04, -1.12 - dx * 0.14), (0.03, 0.475, 0.635), radius=0.05, color=(0.6, 0.36, 0.16, 1),
                        uv_rect=WHITE, rot=(0, 8, 0))
        mb.cylinder((0.3, 0.81, -1.98), 0.38, 0.22, color=TYRE, segs=18)            # the spare
        mb.cylinder((0.3, 1.03, -1.98), 0.2, 0.012, color=(0.45, 0.32, 0.25, 1), segs=14)
    elif load == "grill":
        black = (0.09, 0.09, 0.1, 1)
        mb.sphere((0.1, 1.3, -1.35), 0.42, color=black, segs=18, rings=12, scale=(1, 0.86, 1))
        mb.cylinder((0.1, 1.29, -1.35), 0.43, 0.035, color=CHROME, segs=20)
        mb.box((0.1, 1.69, -1.35), (0.2, 0.05, 0.05), color=(0.6, 0.42, 0.25, 1), uv_rect=WHITE)
        for a in (30, 150, 270):
            x, z = math.cos(math.radians(a)) * 0.24, math.sin(math.radians(a)) * 0.24
            mb.cylinder((0.1 + x, 0.8, -1.35 + z), 0.025, 0.36, color=CHROME, segs=6)
        mb.soft_box((-0.45, 0.98, -2.15), (0.6, 0.36, 0.4), radius=0.05, color=(0.8, 0.16, 0.12, 1), uv_rect=WHITE)     # a cool box
        mb.soft_box((-0.45, 1.19, -2.15), (0.63, 0.08, 0.43), radius=0.03, color=(0.95, 0.94, 0.9, 1), uv_rect=WHITE)
    part(root, mb)
    if sticker:
        sm = MeshBuilder()
        sm.quad((-0.4, 0.56, -2.727), (0.72, 0.17), uv_rect=(0, 0, 1, 1))
        Entity(parent=root, model=sm.build(), texture=tex(sticker), shader=FARM_SHADER)
    return root


class CattleTruck(Entity):
    """The cattle truck: its wheels go round and its front ones steer (lorry.drive). .door: the tailgate."""

    def __init__(self, parent=None, **kw):
        super().__init__(parent=parent or scene, **kw)
        self.body = Entity(parent=self)         # (all but the wheels: it rocks on its springs)
        self.wheels = []        # (the hub it turns on, the wheel, whether it steers)
        self.spin = 0.0

    def roll(self, metres, steer=0.0):
        self.spin = (self.spin + math.degrees(metres / 0.5)) % 360
        for hub, wheel, steers in self.wheels:
            wheel.rotation_x = self.spin
            if steers:
                hub.rotation_y = steer


def cattle_truck_model(parent=None, **kw):
    root = CattleTruck(parent=parent, **kw)
    mb = MeshBuilder()
    W, rail = (0.9, 0.9, 0.88, 1), (0.75, 0.75, 0.78, 1)
    # the cab: a blunt nose, a windscreen, a face, and somebody's name for it over the top
    mb.soft_box((0, 1.27, 3.3), (2.3, 1.26, 1.8), radius=0.12, color=W, uv_rect=WHITE)
    _cab_top(mb, W, 1.86, 2.7, (1.1, 2.45, 4.12), (1.0, 2.5, 3.82))
    mb.soft_box((0, 2.75, 3.16), (2.12, 0.14, 1.46), radius=0.06, color=W, uv_rect=WHITE)
    mb.box((0, 0.6, 3.3), (2.0, 0.3, 1.7), color=DARK, uv_rect=WHITE)
    mb.box((0, 1.3, 4.2), (1.3, 0.5, 0.03), color=(0.07, 0.07, 0.08, 1), uv_rect=WHITE)
    for i in range(5):
        mb.box((0, 1.12 + i * 0.09, 4.215), (1.26, 0.03, 0.03), color=CHROME, uv_rect=WHITE)
    for sx in (-1, 1):
        mb.cylinder((sx * 0.88, 1.28, 4.14), 0.17, 0.09, color=CHROME, segs=18, rot=(90, 0, 0))
        mb.sphere((sx * 0.88, 1.28, 4.225), 0.135, color=(1.0, 0.96, 0.8, 1), segs=14, rings=8, scale=(1, 1, 0.4))
        for z in (2.62, 3.86):
            mb.box((sx * 1.151, 1.3, z), (0.006, 1.0, 0.018), color=(0.5, 0.5, 0.5, 1), uv_rect=WHITE)
        mb.box((sx * 1.16, 1.55, 2.78), (0.03, 0.04, 0.18), color=CHROME, uv_rect=WHITE)
        mb.box((sx * 1.15, 1.12, 3.24), (0.014, 0.12, 1.2), color=(0.7, 0.16, 0.13, 1), uv_rect=WHITE)
        mb.box((sx * 1.2, 2.2, 3.98), (0.2, 0.025, 0.025), color=CHROME, uv_rect=WHITE)
        mb.soft_box((sx * 1.3, 2.1, 3.98), (0.06, 0.4, 0.2), radius=0.02, color=DARK, uv_rect=WHITE)
        mb.cylinder((sx * 0.98, 0.8, 2.36), 0.07, 2.9, color=CHROME, segs=10)               # the stacks
        mb.box((sx * 1.0, 1.0, -2.94), (0.16, 0.16, 0.03), color=(0.8, 0.08, 0.06, 1), uv_rect=WHITE)
    for i in range(5):
        mb.soft_box((-0.8 + i * 0.4, 2.85, 3.7), (0.14, 0.07, 0.08), radius=0.025, color=(0.98, 0.62, 0.15, 1), uv_rect=WHITE)
    mb.soft_box((0, 0.66, 4.24), (2.36, 0.26, 0.16), radius=0.06, color=CHROME, uv_rect=WHITE)
    # what it's for
    mb.box((0, 0.8, 0.0), (2.4, 0.3, 6.0), color=DARK, uv_rect=WHITE)
    for i in range(6):
        y = 1.1 + i * 0.4
        for sx in (-1, 1):
            mb.box((sx * 1.2, y, -0.2), (0.06, 0.22, 5.4), color=rail, uv_rect=WHITE)
    for sx in (-1, 1):
        for i in range(6):
            mb.box((sx * 1.22, 2.15, -2.86 + i * 1.07), (0.07, 2.42, 0.09), color=(0.6, 0.6, 0.63, 1), uv_rect=WHITE)
    mb.box((0, 3.4, -0.2), (2.46, 0.08, 5.5), color=rail, uv_rect=WHITE)
    mb.box((0, 2.2, 2.5), (2.46, 2.4, 0.08), color=(0.7, 0.7, 0.72, 1), uv_rect=WHITE)
    for sx in (-1, 1):
        for zz in (3.4, -1.0, -2.3):
            hub = Entity(parent=root, position=(sx * 1.07, 0.5, zz))
            wm = MeshBuilder()
            _wheel(wm, 0.001 * sx, 0, 0, 0.5, 0.34, (0.78, 0.78, 0.8, 1))
            for k in range(6):          # (the nuts: without them you can't see it turning)
                a = math.radians(60 * k)
                wm.box((sx * 0.185, 0.2 * math.sin(a), 0.2 * math.cos(a)), (0.03, 0.05, 0.05), color=DARK, uv_rect=WHITE)
            root.wheels.append((hub, part(hub, wm), zz > 0))
        mb.cylinder((sx * 0.86, 0.52, 3.4), 0.6, 0.3, color=(0.05, 0.05, 0.055, 1), segs=20, rot=(0, 0, -90 * sx))
        mb.box((sx * 1.06, 0.42, -2.86), (0.34, 0.5, 0.02), color=DARK, uv_rect=WHITE)
    part(root.body, mb)
    root.door = Entity(parent=root.body, position=(0, 1.0, -2.95))
    dm = MeshBuilder()
    dm.box((0, 1.2, 0), (2.4, 2.4, 0.08), color=(0.7, 0.7, 0.72, 1), uv_rect=WHITE)
    part(root.door, dm)
    return root


def rock_model(parent=None, **kw):
    e = Entity(parent=parent or scene, **kw)
    mb = MeshBuilder()
    mb.sphere((0, 0, 0), 0.12, color=(0.55, 0.54, 0.5, 1), segs=7, rings=5, scale=(1.2, 0.8, 1.0))
    part(e, mb)
    return e


def _loop(mb, c, r, wide, thick, col, up=False, n=14):
    """A flat ring: lying down, or (up) standing and facing you."""
    for k in range(n):
        a = math.tau * k / n
        s, t = math.sin(a) * r, math.cos(a) * r
        along = math.tau * (r + wide / 2) / n * 1.06
        if up:
            mb.box((c[0] + s, c[1] + t, c[2]), (along, wide, thick), color=col, uv_rect=WHITE, rot=(0, 0, -math.degrees(a)))
        else:
            mb.box((c[0] + s, c[1], c[2] + t), (along, thick, wide), color=col, uv_rect=WHITE, rot=(0, math.degrees(a), 0))


def item_model(name, parent=None, **kw):
    """Small 3D model for an item (world pickup or held in the mouth)."""
    e = Entity(parent=parent or scene, **kw)
    mb = MeshBuilder()
    texname = "atlas"
    if name == "rock":
        mb.sphere((0, 0, 0), 0.12, color=(0.55, 0.54, 0.5, 1), segs=7, rings=5, scale=(1.2, 0.8, 1.0))
    elif name == "radio":
        mb.box((0, 0, 0), (0.42, 0.26, 0.14), color=(0.72, 0.25, 0.2, 1), uv_rect=WHITE)
        mb.cylinder((-0.1, 0, 0.07), 0.08, 0.01, color=DARK, segs=10, rot=(90, 0, 0))
        mb.box((0.1, 0.04, 0.072), (0.14, 0.06, 0.01), color=(0.95, 0.92, 0.75, 1), uv_rect=WHITE)
        mb.box((0.15, 0.3, 0), (0.015, 0.4, 0.015), color=METAL, uv_rect=WHITE, rot=(0, 0, -20))
        mb.box((0, 0.16, 0), (0.3, 0.03, 0.03), color=DARK, uv_rect=WHITE)
    elif name == "pliers":
        mb.box((-0.03, 0, -0.08), (0.03, 0.02, 0.2), color=RED, uv_rect=WHITE, rot=(0, 10, 0))
        mb.box((0.03, 0, -0.08), (0.03, 0.02, 0.2), color=RED, uv_rect=WHITE, rot=(0, -10, 0))
        mb.box((0, 0, 0.08), (0.04, 0.025, 0.12), color=METAL, uv_rect=WHITE)
    elif name in ("key", "tractor_key", "house_key", "cabinet_key"):
        # all one flat piece: a ring to hold it by, a collar, the shaft and its teeth
        c = {"tractor_key": (0.2, 0.6, 0.25, 1), "cabinet_key": (0.6, 0.45, 0.25, 1), "house_key": METAL}.get(name, BRASS)
        _loop(mb, (0, 0, -0.065), 0.036, 0.016, 0.014, c)
        mb.box((0, 0, -0.022), (0.036, 0.016, 0.016), color=c, uv_rect=WHITE)
        mb.box((0, 0, 0.04), (0.018, 0.014, 0.14), color=c, uv_rect=WHITE)
        for z, w in ((0.073, 0.022), (0.099, 0.032)):
            mb.box((0.009 + w / 2, 0, z), (w, 0.014, 0.016), color=c, uv_rect=WHITE)
    elif name == "jerrycan":
        mb.box((0, 0, 0), (0.18, 0.4, 0.32), color=(0.78, 0.15, 0.12, 1), uv_rect=WHITE)
        mb.box((0, 0.24, 0.08), (0.06, 0.1, 0.06), color=DARK, uv_rect=WHITE)
        mb.box((0, 0.22, -0.06), (0.04, 0.05, 0.16), color=(0.6, 0.1, 0.08, 1), uv_rect=WHITE)
    elif name == "sparkplug":
        mb.cylinder((0, -0.06, 0), 0.02, 0.06, color=METAL, segs=6)
        mb.cylinder((0, 0.0, 0), 0.03, 0.03, color=METAL, segs=6)
        mb.cylinder((0, 0.03, 0), 0.02, 0.08, color=(0.95, 0.95, 0.95, 1), segs=8)
    elif name == "bucket":
        mb.cylinder((0, -0.15, 0), 0.15, 0.3, color=METAL, segs=12, radius_top=0.18)
        mb.cylinder((0, 0.135, 0), 0.165, 0.02, color=(0.22, 0.2, 0.18, 1), segs=12)
        mb.cylinder((0, 0.145, 0), 0.185, 0.012, color=(0.5, 0.52, 0.55, 1), segs=12)
        # the handle: one bent wire, each piece running on into the next, hooked into an ear either side of the rim
        bend = [(math.cos(math.pi * k / 20) * 0.183, 0.14 + math.sin(math.pi * k / 20) * 0.15) for k in range(21)]
        for (x0, y0), (x1, y1) in zip(bend, bend[1:]):
            mb.box(((x0 + x1) / 2, (y0 + y1) / 2, 0), (math.hypot(x1 - x0, y1 - y0) + 0.006, 0.011, 0.011), color=DARK,
                   uv_rect=WHITE, rot=(0, 0, math.degrees(math.atan2(y1 - y0, x1 - x0))))
        for sx in (-1, 1):
            mb.box((sx * 0.184, 0.128, 0), (0.014, 0.05, 0.036), color=METAL, uv_rect=WHITE)
    elif name == "boot":
        # a green wellington: shaft with a lighter rolled top and a dark opening, foot, rounded toe, thick sole
        G = (0.2, 0.45, 0.22, 1)
        mb.box((0, -0.095, 0.075), (0.15, 0.03, 0.34), color=(0.12, 0.1, 0.08, 1), uv_rect=WHITE)
        mb.box((0, -0.04, 0.05), (0.14, 0.09, 0.24), color=G, uv_rect=WHITE)
        mb.sphere((0, -0.06, 0.17), 0.072, color=G, segs=10, rings=6, scale=(1, 0.75, 1.1))
        mb.box((0, 0.1, 0), (0.14, 0.36, 0.16), color=G, uv_rect=WHITE)
        mb.box((0, 0.29, 0), (0.155, 0.04, 0.175), color=(0.3, 0.56, 0.3, 1), uv_rect=WHITE)
        mb.box((0, 0.3, 0), (0.11, 0.023, 0.13), color=(0.05, 0.07, 0.05, 1), uv_rect=WHITE)
    elif name == "rubber_chicken":
        Yl = (0.98, 0.85, 0.2, 1)
        mb.sphere((0, 0, 0), 0.1, color=Yl, segs=8, rings=6, scale=(1, 0.8, 1.4))
        mb.box((0, 0.1, 0.16), (0.04, 0.2, 0.04), color=Yl, uv_rect=WHITE, rot=(30, 0, 0))
        mb.sphere((0, 0.2, 0.22), 0.05, color=Yl, segs=6, rings=4)
        mb.box((0, 0.26, 0.22), (0.02, 0.04, 0.06), color=RED, uv_rect=WHITE)
    elif name == "shotgun":
        mb.box((0, 0, 0.3), (0.05, 0.05, 0.8), color=(0.3, 0.3, 0.32, 1), uv_rect=WHITE)
        mb.box((0, -0.02, -0.2), (0.06, 0.1, 0.35), color=(0.5, 0.3, 0.15, 1), uv_rect=WHITE, rot=(10, 0, 0))
        mb.box((0, -0.035, 0.12), (0.055, 0.04, 0.25), color=(0.5, 0.3, 0.15, 1), uv_rect=WHITE)
    elif name == "plank":
        mb.box((0, 0, 0), (0.25, 0.05, 2.2), color=(0.72, 0.55, 0.35, 1), uv_rect=WHITE)
    elif name == "fuse":
        mb.cylinder((0, -0.06, 0), 0.03, 0.12, color=(0.95, 0.95, 0.9, 1), segs=8, rot=(0, 0, 0))
        mb.cylinder((0, -0.08, 0), 0.032, 0.03, color=BRASS, segs=8)
        mb.cylinder((0, 0.05, 0), 0.032, 0.03, color=BRASS, segs=8)
    elif name == "cowbell":
        mb.cylinder((0, -0.08, 0), 0.08, 0.16, color=BRASS, segs=4, radius_top=0.05)
        mb.box((0, 0.1, 0), (0.03, 0.05, 0.03), color=(0.35, 0.22, 0.12, 1), uv_rect=WHITE)
    elif name == "egg":
        mb.sphere((0, 0, 0), 0.05, color=(0.98, 0.95, 0.88, 1), segs=8, rings=6, scale=(1, 1.3, 1))
    elif name in ("page", "score", "photo", "email"):
        if name == "photo":
            mb.box((0, 0, 0), (0.26, 0.2, 0.02), color=(0.4, 0.28, 0.18, 1), uv_rect=WHITE)
            for sz in (-1, 1):
                mb.box((0, 0, sz * 0.011), (0.21, 0.15, 0.002), color=(0.62, 0.55, 0.42, 1), uv_rect=WHITE)
                mb.box((0.02, -0.01, sz * 0.013), (0.08, 0.1, 0.002), color=(0.32, 0.2, 0.12, 1), uv_rect=WHITE)
        else:
            mb.box((0, 0, 0), (0.22, 0.28, 0.01), color=(0.97, 0.94, 0.84, 1), uv_rect=WHITE)
            # a few lines of ink (or a stave) on both sides so it reads as paper
            ink = (0.2, 0.22, 0.35, 1) if name != "score" else (0.15, 0.12, 0.1, 1)
            rows = 6 if name != "score" else 5
            for sz in (-1, 1):
                for k in range(rows):
                    y = 0.09 - k * (0.035 if name != "score" else 0.018)
                    w = 0.16 if (name == "score" or k % 3 != 2) else 0.1
                    mb.box((-(0.16 - w) / 2, y, sz * 0.006), (w, 0.006, 0.002), color=ink, uv_rect=WHITE)
                if name == "score":
                    for k in range(5):
                        mb.box((-0.06 + k * 0.03, 0.055 - (k % 3) * 0.009, sz * 0.007), (0.012, 0.01, 0.002),
                               color=ink, uv_rect=WHITE)
    elif name == "glasses":
        for sx in (-1, 1):
            _loop(mb, (sx * 0.052, 0, 0), 0.037, 0.009, 0.009, DARK, up=True)
            mb.box((sx * 0.09, 0.012, 0.055), (0.007, 0.009, 0.11), color=DARK, uv_rect=WHITE)
        mb.box((0, 0.008, 0), (0.034, 0.009, 0.009), color=DARK, uv_rect=WHITE)
    elif name == "pencil":
        mb.box((0, 0, 0), (0.015, 0.015, 0.18), color=(0.98, 0.8, 0.2, 1), uv_rect=WHITE)
    elif name == "horseshoe":
        for k in range(7):
            a = math.pi * (k / 6) - math.pi
            mb.box((math.cos(a) * 0.07, 0, math.sin(a) * 0.07 + 0.03), (0.03, 0.02, 0.04), color=METAL,
                   uv_rect=WHITE, rot=(0, -math.degrees(a), 0))
    elif name == "coffee":
        mb.cylinder((0, -0.06, 0), 0.05, 0.12, color=(0.95, 0.95, 0.95, 1), segs=10)
    elif name == "tincan":
        mb.cylinder((0, -0.06, 0), 0.05, 0.12, color=METAL, segs=10)
    elif name == "bottle":
        G = (0.25, 0.55, 0.3, 1)
        mb.cylinder((0, -0.1, 0), 0.045, 0.14, color=G, segs=10)
        mb.cylinder((0, 0.04, 0), 0.045, 0.03, color=G, segs=10, radius_top=0.018)
        mb.cylinder((0, 0.07, 0), 0.017, 0.07, color=G, segs=8)
    elif name == "shoes":
        mb.box((-0.06, 0, 0), (0.08, 0.06, 0.2), color=(0.8, 0.15, 0.15, 1), uv_rect=WHITE)
        mb.box((0.06, 0, 0), (0.08, 0.06, 0.2), color=(0.15, 0.4, 0.8, 1), uv_rect=WHITE)
    elif name == "chimes":
        mb.cylinder((0, 0.1, 0), 0.08, 0.02, color=WOOD, segs=10)
        for k in range(5):
            a = k / 5 * 6.283
            x, z, top = math.sin(a) * 0.06, math.cos(a) * 0.06, 0.05 - k * 0.02
            mb.cylinder((x, -0.12, z), 0.012, top + 0.12, color=METAL, segs=5)
            mb.box((x, (top + 0.105) / 2, z), (0.005, 0.105 - top + 0.01, 0.005), color=(0.8, 0.76, 0.66, 1), uv_rect=WHITE)
    elif name == "moustache":
        mb.box((0, 0, 0), (0.2, 0.04, 0.03), color=MUSTACHE, uv_rect=WHITE)
    elif name == "hat":
        mb.cylinder((0, 0, 0), 0.3, 0.02, color=(0.86, 0.75, 0.45, 1), segs=12)
        mb.cylinder((0, 0.02, 0), 0.16, 0.14, color=(0.9, 0.78, 0.48, 1), segs=10)
    elif name == "wrench":
        mb.box((0, 0, 0), (0.03, 0.02, 0.24), color=METAL, uv_rect=WHITE)
    elif name == "ammo_tin":
        mb.box((0, 0, 0), (0.44, 0.26, 0.22), color=(0.36, 0.48, 0.22, 1), uv_rect=WHITE)
        mb.box((0, 0.14, 0), (0.46, 0.04, 0.24), color=(0.3, 0.4, 0.18, 1), uv_rect=WHITE)
        mb.box((0, 0.18, 0), (0.15, 0.04, 0.04), color=DARK, uv_rect=WHITE)
        for sz in (-0.112, 0.112):
            mb.box((0, 0.02, sz), (0.22, 0.08, 0.005), color=(0.95, 0.85, 0.25, 1), uv_rect=WHITE)
    elif name == "shells":
        for k in (-0.035, 0.035):
            mb.box((k, 0, 0.02), (0.05, 0.05, 0.1), color=(0.75, 0.12, 0.1, 1), uv_rect=WHITE)
            mb.box((k, 0, -0.045), (0.056, 0.056, 0.032), color=(0.85, 0.7, 0.3, 1), uv_rect=WHITE)
    elif name == "clover":
        G = (1.0, 0.82, 0.15, 1)
        for k in range(3):
            a = k / 3 * 6.283 + 0.5
            mb.sphere((math.sin(a) * 0.08, 0.02, math.cos(a) * 0.08), 0.07, color=G, segs=8, rings=5, scale=(1, 0.3, 1))
        mb.box((0, -0.05, -0.05), (0.02, 0.02, 0.14), color=(0.7, 0.55, 0.1, 1), uv_rect=WHITE, rot=(30, 0, 0))
    else:
        mb.box((0, 0, 0), (0.15, 0.15, 0.15), color=(0.8, 0.8, 0.8, 1), uv_rect=WHITE)
    part(e, mb, texture=texname)
    return e
