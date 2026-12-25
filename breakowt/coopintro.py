"""How a co-op level opens: after its title, a few shots of the farm it's going to happen on, with Moocrates talking.

They show where the way out is and what's in the way of it. What to do first is left to him once you're standing there
(the rest of his `line`), and the whole plan to Tab. Ethan: "to explain the setup of roughly how we intend to escape
(without boringly laying it out step by step)".

Every copy plays its own from the same change of phase, as with the getaway at the end; the host's intro phase is that much
longer, and Chuck waits. Once a level's been opened it isn't again, however often it's restarted. Anyone can skip it, for
everybody.
"""
from __future__ import annotations

import math
import os

from ursina import Entity, color, destroy, time
from ursina.models.procedural.quad import Quad

from . import models
from .world import terrain_y

BLACK = 0.35            # it comes up out of the black in this long, and goes back into it


def read_secs(text):
    return max(3.4, 1.3 + len(text) * 0.055)


# A shot: say (what he says over it, out of the level's own `line`) and cams, one after another while he says it, each
# (from, looking at, to, looking at). act(o, k, t) puts whoever's in it where they are, k of the way (0 to 1) through the lot.
# lamp: how bright the light is on what's being looked at, for each of the cams (0 by day is none; at night there's always some).
# chuck: he's in it, as he is.
def _past_the_ribbon(o, k, t):
    """Chuck, along the inside of the south fence, looking anywhere else."""
    o.walk("chuck", 15.0 - 9.5 * k, -72.8, 270.0, 1.6)


def _on_the_breaker(o, k, t):
    o.cow("one", 14.0, -38.6, 180.0)


def _at_the_break(o, k, t):
    """She has a look at it. It's too high."""
    o.cow("one", min(75.6, 71.0 + 1.5 * t), 6.0, 90.0, 1.5 if t < 3.0 else 0.0)


def _under_the_light(o, k, t):
    o.walk("chuck", 42.0 - 1.5 * t, 78.6, 270.0, 1.5, torch=True)
    o.light("yard", 31.0, 5.35, 79.2, 2.4)


def _two_lights(o, k, t):
    """All he ever sees of it."""
    o.walk("chuck", 1.2, 80.5, 0.0, 0.0, "idle", torch=True)
    for n, x in (("left", -0.95), ("right", 0.95)):
        o.light(n, x, 1.25, 134.0 - 34.0 * k, 5.2 - 1.4 * k)


def _all_of_them(o, k, t):
    """One mooing, and a line of them behind her."""
    for i in range(9):
        side = 0.0 if i == 0 else (0.8 if i % 2 else -0.8) + 0.25 * math.sin(i * 2.1)
        o.cow(f"cow{i}", side, 57.0 + 1.55 * t - 1.75 * i, 2.0 * math.sin(t * 0.7 + i), 1.55)


SHOTS = {
    "cutters": [
        dict(say="Chuck never looks at the south fence. It's electric. He thinks that's the same as looking at it.",
             cams=[((13.6, 1.75, -82.6), (10.0, 1.35, -74.0), (11.0, 1.6, -81.2), (9.0, 1.35, -74.0))], act=_past_the_ribbon),
        dict(say="He keeps wire cutters in the little tool shed.",
             cams=[((-0.2, 2.5, -27.6), (-4.6, 1.2, -21.6), (-0.9, 2.2, -26.4), (-4.6, 1.2, -21.8)),
                   ((-8.6, 1.65, -21.0), (-11.84, 1.25, -19.7), (-9.5, 1.55, -20.6), (-11.84, 1.25, -19.7))], lamp=(0, 1.2)),
        dict(say="One of you could cut, if the other one was standing on the breaker.",
             cams=[((22.6, 2.9, -34.0), (15.3, 0.7, -43.7), (21.0, 2.6, -35.4), (14.6, 0.8, -44.4))], act=_on_the_breaker),
    ],
    "loft": [
        dict(say="A bit of the east fence has come down, out past the silo. It's still too high for a cow. It wouldn't be if she "
                 "had something to stand on.",
             cams=[((56.0, 5.6, -6.0), (76.0, 1.0, 6.0), (61.0, 4.4, -3.4), (77.5, 1.0, 6.0)),
                   ((71.6, 1.7, 2.0), (77.6, 1.1, 6.0), (72.6, 1.6, 2.6), (77.6, 1.1, 6.0))], act=_at_the_break),
        dict(say="Chuck's left the barn open, and there's a loft full of loose hay bales. Three would do it.",
             cams=[((13.0, 2.6, -25.0), (22.0, 2.6, -10.0), (16.0, 2.4, -20.5), (22.0, 2.8, -8.0)),
                   ((22.0, 3.2, -5.0), (22.0, 3.3, 7.0), (22.0, 4.2, -1.8), (22.0, 3.6, 7.4))], lamp=(0, 1.5)),
    ],
    "dark": [
        dict(say="The lever for the main gate is up north, under the yard light. He can see you anywhere in that light. So see to "
                 "the light first.",
             cams=[((20.5, 2.6, 71.0), (33.0, 2.3, 77.4), (24.5, 2.2, 72.6), (33.6, 1.9, 77.2))], act=_under_the_light),
        dict(say="And there's a cattle grid in front of the gate. The plank by the hay stack would go over it.",
             cams=[((4.0, 3.4, 67.5), (0.0, 0.2, 79.5), (2.8, 2.9, 69.5), (0.0, 0.2, 80.0)),
                   ((-31.0, 2.7, 63.4), (-28.6, 0.5, 74.0), (-30.6, 2.3, 65.0), (-28.8, 0.5, 74.0))], lamp=(1.6, 2.4)),
    ],
    "truck": [
        dict(say="Five times today he's fetched you two back. So tonight you're in the plant, and the truck comes for you at dawn.",
             cams=[((43.0, 3.4, -23.0), (62.0, 2.6, -40.0), (47.0, 2.9, -27.0), (62.0, 2.6, -40.0))]),
        dict(say="He opens the main gate for nobody but that truck. In the dark, though, all he ever sees of it is two lights.",
             cams=[((4.6, 2.2, 75.0), (1.2, 1.5, 92.0), (4.0, 2.1, 76.4), (1.0, 1.5, 92.0))], act=_two_lights),
    ],
    "tractor": [
        dict(say="Chuck's been piling hay on the tractor for Dale, up in the barn. It's higher than the cab now. Nobody could tell you "
                 "who was driving it.",
             cams=[((15.4, 1.4, -6.4), (22.0, 1.7, 0.0), (23.4, 3.0, -8.4), (22.0, 2.0, 0.0))], lamp=1.0),
        dict(say="So one of you could. Up the drive to the main gate, in the north, and don't stop when you get there.",
             cams=[((1.0, 2.6, 22.0), (0.0, 2.2, 60.0), (0.4, 2.4, 66.0), (0.0, 2.6, 92.0))]),
    ],
    "coat": [
        dict(say="Dale's on the main gate, and he'd only open it for Chuck. So one of you had better be Chuck.",
             cams=[((0.2, 2.5, 80.4), (2.6, 1.65, 88.3), (1.2, 2.35, 82.6), (2.7, 1.65, 88.3))], lamp=0.9),
        dict(say="His boots, his coat and his good hat are all in the house, and he's in the bath. He's left the back door open, and our "
                 "gate.",
             cams=[((53.6, 1.9, 33.6), (57.4, 1.6, 31.5), (54.4, 1.8, 33.0), (57.4, 1.6, 31.5)),
                   ((74.6, 2.3, 48.6), (68.2, 1.5, 41.2), (73.4, 2.1, 46.6), (68.0, 1.5, 41.2))], chuck=True, lamp=(0.5, 0.6)),
    ],
    "herd": [
        dict(say="The truck's coming at dawn, and this time it's for all of us. So I think all of us should go.",
             cams=[((-30.0, 5.2, -54.0), (-46.0, 2.4, -24.0), (-32.0, 4.8, -51.0), (-46.6, 2.6, -23.0))], lamp=2.2),
        dict(say="Moo, and they'll follow you. They won't ask where. I've always found that worrying, but tonight it's handy.",
             cams=[((-5.6, 2.6, 50.0), (0.0, 1.2, 62.0), (-5.2, 2.4, 55.0), (0.4, 1.7, 72.0))], act=_all_of_them, lamp=1.9),
    ],
}
# how many of the boxes in the level's `line` the shots have said already
SAID = {"cutters": 2, "loft": 2, "dark": 2, "truck": 2, "tractor": 2, "coat": 2, "herd": 2}


class Opening:
    def __init__(self, c):
        self.c = c
        self.on = False             # playing now, on this copy
        self.shown = -1             # the level this copy's seen the opening of
        self.opened = set()         # (host) the levels that have had theirs
        self.asked = -1             # the phase you asked to skip
        self.actors = {}
        self.ents = []
        self.words = None
        self.dt, self.lamp, self.chuck_too = 0.0, 0.0, False

    # ---- what there is, and for how long ------------------------------------------------------------
    @staticmethod
    def shots(key):
        # (the checks on the levels themselves go without: tools/harness.py)
        return SHOTS.get(key, []) if os.environ.get("BREAKOWT_OPENINGS", "1") != "0" else []

    def secs(self, key):
        return sum(read_secs(s["say"]) for s in self.shots(key))

    def rest_of(self, level):
        """What he's still got to say when you're standing there."""
        from .coop import LEVELS
        L = LEVELS[level]
        line = [L["line"]] if isinstance(L["line"], str) else list(L["line"])
        return line[SAID.get(L["key"], 0):] if self.shown == level else line

    def due(self, level):
        """(host) How long this level's will be, as it starts: nothing if they've had it."""
        from .coop import LEVELS
        if level in self.opened:
            return 0.0
        self.opened.add(level)
        return self.secs(LEVELS[level]["key"])

    # ---- skipping it ---------------------------------------------------------------------------------
    def key(self, key):
        if self.on and key in ("space", "enter", "escape"):
            self.asked = self.c.last_pn
        return self.on

    def send(self):
        return {"sk": self.asked} if self.asked >= 0 else {}

    def skipped(self, pn, peers):
        return self.asked == pn or any(st.get("sk") == pn for st in peers.values())

    # ---- playing it ----------------------------------------------------------------------------------
    def play(self, level):
        """From black to black. (A script: coop._intro_card runs it once the title's gone.)"""
        from .coop import LEVELS
        c, g = self.c, self.c.g
        shots = self.shots(LEVELS[level]["key"])
        if not shots:
            return
        self.on, self.shown = True, level
        c.away, c.away_ents = True, []          # (the others and their names are out of it, as for the getaway)
        g.ui.lb = g.ui.lb_target = 1.0          # the bars are there already when it comes up
        self._label()
        total, gone = sum(read_secs(s["say"]) for s in shots), 0.0
        try:
            for n, s in enumerate(shots):
                secs, t = read_secs(s["say"]), 0.0
                self._say(s["say"], n)
                for a in self.actors.values():
                    a.enabled = False
                lamp, self.chuck_too = s.get("lamp", 0.0), s.get("chuck", False)
                while t < secs:
                    dt = min(0.05, time.dt)
                    t += dt
                    k = min(0.9999, t / secs)
                    part = k * len(s["cams"])
                    self.lamp = lamp[int(part)] if isinstance(lamp, tuple) else lamp
                    self._camera(s["cams"][int(part)], part % 1.0)
                    if s.get("act"):
                        self.dt = dt
                        s["act"](self, k, t)
                    at = gone + t
                    g.ui.set_fade(max(0.0, 1.0 - at / BLACK, 1.0 - (total - at) / BLACK))
                    yield None
                gone += secs
        finally:
            self.end()

    def _camera(self, cam, k):
        p0, a0, p1, a1 = cam
        k = k * k * (3 - 2 * k) * 0.5 + k * 0.5         # (it's moving when it's cut to, and still moving when it's cut from)
        mix = lambda a, b: tuple(u + (v - u) * k for u, v in zip(a, b))       # noqa: E731
        pos, look = mix(p0, p1), mix(a0, a1)
        self.c.g.cam_set(pos, look)
        self.c.away_light = None
        if self.c.g.env.is_dark or self.lamp:
            d = math.dist(pos, look) or 1.0
            self.c.away_light = ((pos[0], pos[1] + 0.8, pos[2]), tuple((b - a) / d for a, b in zip(pos, look)), 0.6, 0.93, 34.0,
                                 self.lamp or 1.5)

    def _actor(self, who, make):
        m = self.actors.get(who)
        if m is None:
            m = self.actors[who] = make()
            self.ents.append(m)
        m.enabled = True
        return m

    def walk(self, who, x, z, yaw, speed, pose=None, torch=False):
        """Chuck, there, walking (or standing, at no speed)."""
        m = self._actor(who, models.FarmerModel)
        if torch and m.tool_name != "flashlight":
            m.set_tool("flashlight")
        m.position, m.rotation_y = (x, terrain_y(x, z), z), yaw
        m.animate(self.dt, speed, pose or ("walk" if speed else "idle"))

    def cow(self, who, x, z, yaw, speed=0.0):
        """One of the herd. (Not one of the players: it could be anybody's idea.)"""
        hides = ("hide_bw", "hide_dun", "hide_red", "hide_gray")
        m = self._actor(who, lambda: models.CowModel(hide=hides[len(self.actors) % 4], tag="tag_blank", bell=False,
                                                     horns=len(self.actors) % 3 == 1))
        m.position, m.rotation_y = (x, terrain_y(x, z), z), yaw
        m.animate(self.dt, speed, None)

    def light(self, who, x, y, z, size):
        from .cooptruck import make_flare
        m = self._actor(who, make_flare)
        m.position, m.scale = (x, y, z), size

    # ---- the words -----------------------------------------------------------------------------------
    def _label(self):
        from .ui import CREAM, say, text_width, txt
        ui = self.c.g.ui
        self.back = Entity(parent=ui.root, model=Quad(radius=0.3), color=color.rgba(0, 0, 0, 0.5), z=-0.55)
        self.words = txt(ui.root, "", 0, 0, 1.05, color.rgba(1, 1, 0.92, 1), origin=(0, 0), z=-0.6)
        hint = say("[Space] Skip")
        self.skip = txt(ui.root, hint, ui.aspect / 2 - 0.03 - text_width(hint, 0.8), -0.4625, 0.8, CREAM, origin=(-0.5, 0), z=-0.6)
        self.ents += [self.back, self.words, self.skip]

    def _say(self, text, n):
        from .ui import text_width, wrap_to
        c, g = self.c, self.c.g
        f = c.friend
        body = wrap_to(f"{f.name if f is not None else 'Moocrates'}: {text}", 1.15, 1.05)
        self.words.text = body
        lines = body.split("\n")
        self.back.scale = (max(text_width(ln, 1.05) for ln in lines) + 0.06, 0.034 * len(lines) + 0.025)
        self.back.y = self.words.y = -0.415 + self.back.scale_y / 2 + 0.012
        g.audio.play(f"moo_{f.voice if f is not None else 'cowleen'}_{('medium', 'short')[n % 2]}_{n // 2 % 2}", vol=0.8, group="voice")

    def end(self):
        """Back behind your own eyes, in the black (or wherever it had got to when somebody skipped it)."""
        if not self.on:
            return
        self.on = False
        c, g = self.c, self.c.g
        for e in self.ents:
            destroy(e)
        self.actors, self.ents, self.words = {}, [], None
        g.ui.letterbox(False)
        g.ui.lb = 0.0
        c._away_end()
        c.chuck.seen(True)
