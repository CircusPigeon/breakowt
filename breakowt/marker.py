"""Where to go next: a small yellow marker on the screen over the place, with its name and how far, and a yellow pip on the
compass for when it isn't in front of you. The story's and co-op's both, and what the cows in co-op point at looks the same.

It's drawn on the screen, not stood in the field: a thing hung in the air over a door was half inside the roof, or the wall,
or the tree (Ethan: "I dont want the marker to glitch thru stuff"). And it goes a doorway at a time: from the pasture the barn
is the gap in the fence first, then the barn's side door, then wherever it is in the barn ("it needs to tell the user where to
go next").
"""
from __future__ import annotations

import math

from panda3d.core import Point2, Point3
from ursina import Entity, Mesh, application, camera, color, destroy, scene

from .engine.assets import tex

HERE = (3.0, 5.0)           # you're there: it fades out over these metres
OVER = 1.9                  # how far over the ground it points
YELLOW = (0.99, 0.8, 0.27)
STAY = 0.7                  # with two places to go, the other one has to be this much nearer before it changes its mind


def _tip(w, h):
    """A little triangle pointing down, its point at (0, 0)."""
    return Mesh(vertices=[(-w / 2, h, 0), (w / 2, h, 0), (0, 0, 0)], triangles=[(0, 2, 1)], static=True)


class ScreenMark:
    """A pointer and a few words on the screen, over a place in the world."""

    def __init__(self, g, tint=YELLOW):
        from .ui import txt
        self.g, self.tint = g, tint
        self.root = Entity(parent=g.ui.hud, enabled=False, z=0.05)          # (under the rest of the HUD)
        self.back = Entity(parent=self.root, model=_tip(0.034, 0.026), y=-0.005, z=0.002, double_sided=True)
        self.tip = Entity(parent=self.root, model=_tip(0.022, 0.017), z=0.0, double_sided=True)
        # (dark behind the words: yellow on a cream wall, they couldn't be read)
        self.plate = Entity(parent=self.root, model="quad", texture=tex("plate"), y=0.0425, z=0.004)
        self.words = txt(self.root, "", 0, 0.03, 0.98, color.rgba(*tint, 1), origin=(0, -0.5), heading=True)
        self.bearing = None         # which way it is on the compass, while there's anywhere to point
        self._said = None

    def show(self, at, words, alpha=1.0):
        """at: (x, y, z), or None for nowhere. Returns whether it's in front of you."""
        if at is None or alpha <= 0.01:
            self.root.enabled, self.bearing = False, None
            return False
        cam = camera.world_position
        self.bearing = math.degrees(math.atan2(at[0] - cam.x, at[2] - cam.z))
        spot, aspect = Point2(), self.g.ui.aspect
        lens = application.base.cam
        seen = lens.node().getLens().project(lens.getRelativePoint(scene, Point3(*at)), spot) and abs(spot[0]) < 0.97
        self.root.enabled = bool(seen)
        if seen:
            x, y = spot[0] * aspect / 2, spot[1] / 2
            if words != self._said:
                self._said = self.words.text = words
            half = self.words.width * self.words.scale_x / 2
            self.plate.scale = (2 * half + 0.05, 0.044)
            # (the words stay on the screen, and off the two lines at the very bottom and the top)
            self.words.x = max(-aspect / 2 + 0.02 + half, min(aspect / 2 - 0.02 - half, x)) - x
            self.plate.x = self.words.x
            self.root.position = (x, max(-0.34, min(0.4, y)), self.root.z)
            if y > 0.2 and x < self.g.ui.L + self.g.ui.OBJ_W:       # behind the words in the corner
                alpha *= 0.35
            # (and not at all while there's something to read in front of it: bits of it stuck out round the edges)
            mid, y = x + self.words.x, self.root.y
            self.root.enabled = not self.g.ui.message_over(mid - half - 0.025, y, mid + half + 0.025, y + 0.065)
            self.tip.color = self.words.color = color.rgba(*self.tint, alpha)
            self.back.color = color.rgba(0.05, 0.04, 0.03, 0.6 * alpha)
            self.plate.color = color.rgba(1, 1, 1, 0.8 * alpha)
        return seen

    def remove(self):
        destroy(self.root)


class Ways:
    """The farm as somebody walking about in it has it: what's inside what, and the ways in."""

    def __init__(self, g):
        from . import world as W
        self.g = g
        gx, gz0, gz1 = W.GATE_PASTURE
        mx, mz0, mz1 = W.MOOHOLE
        cz = -29.5 + W.COOP_DZ
        # (rect, [(name, x, z, the door's key, whether it's a way in when nothing's open)]), the outside one first
        self.places = [
            (W.PASTURE, [("Pasture gate", gx, (gz0 + gz1) / 2, "pasture_gate", False),
                         ("Gap in the fence", mx, (mz0 + mz1) / 2, None, False)]),
            (W.COWSHED, [("Cowshed doors", -52.0, W.COWSHED[2], None, True)]),
            (W.SHED, [("Shed door", W.SHED[1], (W.SHED[2] + W.SHED[3]) / 2, "shed_door", True)]),
            (W.BARN, [("Side door", W.BARN[0], 0.7, "barn_side", True), ("Barn doors", 22.0, W.BARN[2], "barn_left", False)]),
            (W.HOUSE, [("Front door", 56.0, W.HOUSE[2], "front_door", True), ("Back door", W.HOUSE[1], 41.0, "back_door", False)]),
            (W.PROC, [("Back door", W.PROC[1], W.PLANT_BACK, "plant_back", True)]),
            (W.COOP_RUN, [("Coop gate", W.COOP_RUN[0], -35.0 + W.COOP_DZ, "coop_gate", True)]),
            (W.COOP_HUT, [("Hen house door", W.COOP_HUT[0], cz, "hen_door", True)]),
        ]

    def _open(self, way):
        name, x, z, key, _ = way
        if name == "Gap in the fence":
            return not self.g.world.colliders["moohole"].enabled
        d = self.g.world.doors.get(key) if key else None
        return d is not None and d.is_open

    def _in(self, x, z):
        return [i for i, ((x0, x1, z0, z1), _) in enumerate(self.places) if x0 <= x <= x1 and z0 <= z <= z1]

    def next(self, x, z, goal):
        """(x, y, z, name) of the next place on the way from (x, z) to goal, which is one of those itself: a doorway, or it."""
        here, there = self._in(x, z), self._in(goal[0], goal[2])
        out = [i for i in here if i not in there]
        into = [i for i in there if i not in here]
        for i in ([out[-1]] if out else []) + into[:1]:
            ways = self.places[i][1]
            use = [w for w in ways if self._open(w)] or [w for w in ways if w[4]]
            if use:
                n, wx, wz, _, _ = min(use, key=lambda w: math.hypot(w[1] - x, w[2] - z) + math.hypot(w[1] - goal[0], w[2] - goal[2]))
                if math.hypot(wx - goal[0], wz - goal[2]) < 1.5:
                    return goal
                return wx, 0.0, wz, n
        return goal


class StepMarker:
    """The one over where you're wanted next."""

    def __init__(self, g):
        self.g = g
        self.mark = ScreenMark(g)
        self.ways = Ways(g)
        self.goal = None

    def update(self, goals):
        """goals: every place the step you're on wants you, (x, y, z, name) each; none, and there's no marker."""
        g, p = self.g, self.g.player
        far = lambda s: math.hypot(s[0] - p.x, s[2] - p.z)       # noqa: E731
        if goals:
            near = min(goals, key=far)
            old = next((s for s in goals if self.goal is not None and s[3] == self.goal[3] and
                        math.hypot(s[0] - self.goal[0], s[2] - self.goal[2]) < 2.0), None)
            self.goal = old if old is not None and far(near) > far(old) * STAY else near
        else:
            self.goal = None
        if self.goal is None:
            self.mark.show(None, "")
        else:
            x, y, z, name = self.ways.next(p.x, p.z, self.goal)
            d = math.hypot(x - p.x, z - p.z)
            a = max(0.0, min(1.0, (d - HERE[0]) / (HERE[1] - HERE[0])))
            self.mark.show((x, y + OVER, z), f"{name}  {d:.0f} m", a)
        return self.mark.bearing

    def remove(self):
        self.mark.remove()
