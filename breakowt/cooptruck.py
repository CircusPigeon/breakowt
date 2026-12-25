"""The Truck: the last level. Five times that day he's fetched them back, so he's shut them in the plant for the night,
and the truck comes at dawn.

Getting out of there is coopline.py's half. After that: he's mended the hole in the south fence, and the main gate he
only ever opens for the truck. So they're the truck. Two
lanterns side by side make a pair of headlights, and two cows mooing at once make a horn, and he comes down and opens
the gate himself.

One lantern hangs on his porch and the other's round Moogenes' neck, at opposite corners of the farm, so somebody has
to go each way. Lit, one shows a cow up right across the yard, unless she sneaks with it held under her chin. At the
gate it's the other way about: he can't see past the lights, as long as they're level, and up, and nobody moves.

st["lamps"] is where the two lanterns are, [x, z, who has it (-1: nobody)], and st["early"] how far he's got:
0 he's on his round, 1 on his way to the lever, 2 the gate's open and he's walking over to say hello, 3 he's seen.
"""
from __future__ import annotations

import math

import numpy as np
from panda3d.core import ColorBlendAttrib, TransparencyAttrib
from PIL import Image
from ursina import Entity, Texture, camera, color
from ursina.shaders import unlit_shader

from . import models
from .cooplevel import BY_OAK, OUT_OF_SIGHT, OwnLevel
from .coopline import PEDAL, PEDAL_R, RAIL_Z, Line
from .engine.meshbuilder import MeshBuilder
from .engine.shading import SHADOW_MASK
from .player import at_the_lips
from .world import GATE_Z, HOUSE_Y, PLANT_BACK

L4_IN, L4_OUT = (74.2, PLANT_BACK), (78.0, PLANT_BACK)      # either side of the plant's back door
PLANT_LAMP = 1.0           # how bright the plant's lamps are left on, next to the story
L4_TRUCK = 540.0
# round the plant, up the yard, down the drive as far as the gate, past his own porch and back
L4_ROUTE = [(48.0, -28.0), (48.0, -60.0), (28.0, -63.0), (3.0, -40.0), (3.0, -15.0), (0.0, 10.0), (3.0, 40.0),
            (3.0, 62.0, 2.5, 0.0), (20.0, 48.0), (38.0, 24.0), (52.0, 22.0, 2.0, 180.0), (40.0, 18.0), (14.0, -14.0),
            (30.0, -20.0)]
MOOGENES = (-46.0, 26.0, 140.0)
PORCH = (61.4, 26.2)        # the other lantern, on a hook on the porch's corner post, as high as a cow's eyes
HOOK_Y = HOUSE_Y + 1.02
PORCH_BY = (60.7, 27.1)     # where H shows you to stand for it
TAKE_R = 2.0
# ---- being a truck
LEVER = (32.4, 76.0)        # where he works the main gate from
STAND = [(-1.5, 76.0), (1.5, 76.0)]                 # where H shows you to stand (anywhere like it will do)
AT_GATE = (-7.0, 7.0, 66.0, 82.0)
APART, LEVEL = (1.3, 5.0), 1.3                      # headlights: how far apart, and how nearly level
STILL = 0.5
TOGETHER = 1.2                                      # two moos this close are one horn
SLIP = 1.0                                          # the lights can waver this long
BEHIND = 8.0                                        # anyone this close behind them's lost in the glare as well
GLARE = (1.0, 0.8, 0.46)


def make_lantern(parent=None):
    """parent: the camera, for the one in your own mouth: its handle leans back to your lips."""
    mb = MeshBuilder()
    iron, W = (0.18, 0.18, 0.2, 1), models.WHITE
    for s in (-1, 1):
        for t in (-1, 1):
            mb.box((s * 0.08, 0.2, t * 0.08), (0.02, 0.24, 0.02), color=iron, uv_rect=W)
    if parent is None:
        for s in (-1, 1):
            mb.box((s * 0.06, 0.4, 0), (0.02, 0.17, 0.02), color=iron, uv_rect=W, rot=(0, 0, s * 38))
        mb.box((0, 0.46, 0), (0.09, 0.025, 0.03), color=iron, uv_rect=W)
    else:
        for s in (-1, 1):
            mb.box((s * 0.085, 0.32, -0.12), (0.02, 0.02, 0.26), color=iron, uv_rect=W)
        mb.box((0, 0.32, -0.25), (0.19, 0.03, 0.03), color=iron, uv_rect=W)
    for y in (0.04, 0.33):
        mb.box((0, y, 0), (0.2, 0.05, 0.2), color=iron, uv_rect=W)
    e = models.part(parent, mb)
    glass = MeshBuilder()
    glass.box((0, 0.185, 0), (0.14, 0.24, 0.14), color=(1.0, 0.55, 0.26, 1), uv_rect=W)
    models.part(e, glass).set_shader_input("u_emissive", 0.9)
    return e


def make_hook():
    """The iron bracket on the porch post the lantern hangs off."""
    mb = MeshBuilder()
    iron, W = (0.18, 0.18, 0.2, 1), models.WHITE
    top = HOOK_Y + 0.53
    mb.box((61.695, top - 0.06, PORCH[1]), (0.03, 0.26, 0.07), color=iron, uv_rect=W)
    mb.box((61.52, top, PORCH[1]), (0.34, 0.03, 0.03), color=iron, uv_rect=W)
    mb.box((61.57, top - 0.09, PORCH[1]), (0.27, 0.025, 0.025), color=iron, uv_rect=W, rot=(0, 0, -40))
    mb.box((PORCH[0], top - 0.03, PORCH[1]), (0.025, 0.08, 0.025), color=iron, uv_rect=W)
    return models.part(None, mb)


def make_flare():
    """The glare round a lamp, as seen from a way off in the dark."""
    yy, xx = np.mgrid[0:64, 0:64]
    r = np.clip(np.hypot(xx - 31.5, yy - 31.5) / 31.5, 0.0, 1.0)
    v = (0.65 * (1.0 - r) ** 3 + 0.9 * np.clip(1.0 - r * 3.2, 0.0, 1.0)) * 255
    img = np.dstack([np.clip(v, 0, 255)] * 3 + [np.full_like(v, 255)]).astype(np.uint8)
    e = Entity(model="quad", texture=Texture(Image.fromarray(img, "RGBA")), shader=unlit_shader, billboard=True,
               color=color.rgba(1.0, 0.8, 0.5, 1.0))
    e.setTransparency(TransparencyAttrib.M_none)
    e.setAttrib(ColorBlendAttrib.make(ColorBlendAttrib.M_add), 2)
    e.setDepthWrite(False)
    e.setBin("fixed", 20)
    e.hide(SHADOW_MASK)
    return e


class TruckLevel(OwnLevel):
    DATA = dict(
        key="truck", name="The Truck", sub="Five escapes in a day, so he's shut you in the plant. The truck comes at dawn",
        sky="night", spawn=(61.3, -41.0, 90.0), face=(70.5, RAIL_Z),        # (down the line of hooks)
        friend=BY_OAK,
        plan="The main gate opens for nobody but the cattle truck. So get out of the plant, find two lanterns, and come up the "
             "drive side by side in the dark, looking like one.",
        places=[(61.4, 26.2, "Lantern"), (-46.0, 26.0, "Moogenes"), (0.0, 76.0, "Main gate")],
        line=["Five times today he's fetched you two back. So tonight you're in the plant, and the truck comes for you "
              "at dawn.",
              "He opens the main gate for nobody but that truck. In the dark, though, all he ever sees of it is two lights.",
              "That back door only unlocks if there's an incident. I'd have one."],
        ask=["Say one of you gets out and one of you doesn't. Is that half an escape, or none?",
             "Chuck would say half. He counts cows. What do you count?"],
        hints=[["That back door only unlocks if there's an incident."],     # (coopline.Line.hints has these)
               ["The door's open. Chuck's on his way to see what happened, so be somewhere else."],
               ["He opens the main gate for nobody but the truck, so be the truck. There's a lantern on Chuck's porch. "
                "Moogenes has the other, out in the northwest corner.",
                "A lit one shows right across the yard. Sneak, and you've got it under your chin."],
               ["What has two lights, side by side, and comes to that gate in the dark? Stand level with each other on "
                "the drive and keep still.",
                "It's got a horn as well. Moo at the same moment, both of you. He's tired. He'll hear what he expects "
                "to hear."],
               ["He can't see past the lights. Keep them up, keep them level, and don't move till the gate does."],
               "Our plank's still on the grid. Run."])
    MUSIC = "music_night"
    RUN_REACH = 18.0
    HERD = "stalls"
    # north of the plant, and two in the south yard out of the cameras' sweep
    CLOVERS = [(62.0, -12.0), (-5.0, -50.0), (20.0, -50.0)]
    LINES = {
        "door_at": "Zero days. ZERO. I was gonna have a cake at five thousand.",
        "truck_early": "That's the truck. He's early!",
        "truck_gone": "Hello? Where'd he go?",
        "truck_open": "Hold your horses! I'm openin' up!",
        "truck_not": "That ain't no truck.",
    }
    TALK = {
        "moozart": dict(at=None, say=[
            "He shut you two in there with a lock on the door, and he's left our gate wide open. I've been looking at it "
            "all evening.",
            ("you", "Moo. (So you could just walk out?)"),
            "I could. I've been trying to work out what's stopping me, and it isn't the gate."],
            more=["You had it easier. When there's a lock, at least you know what to push."]),
        "moomaw": dict(at=None, say=[
            "So you've seen where Ajax went. Is it clean? I'd heard it was clean.",
            "Four thousand days without an incident, they've got up on the wall in there. I'd love to know what they'd "
            "call an incident, dear."],
            more=["And a lit sign over the way out. In there. It's never crossed their minds that one of us might read "
                  "it."]),
        "sirloin": dict(at=MOOGENES, say=[
            "Another one after my lamp. Go on, then. What's it for?",
            ("you", "Moo. (We're going to pretend to be a truck.)"),
            "All these years I've gone round asking, and that's the first straight answer I've had. Take it. I've "
            "finished looking."],
            more=["You see just as well without it. You only have to stop expecting to find anybody."]),
    }

    def __init__(self, c, lv):
        super().__init__(c, lv)
        self.lanterns, self.flares, self.mine, self.tipped = [], [], None, False
        self.was = {}
        self.moos, self.mooed, self.who = {}, {}, None      # (host) how many moos each cow's made, and when the last was
        self.off_t = self.wait_t = 0.0
        self.line = Line(self)                              # the way out of the plant

    # ---------------------------------------------------------------- the host's rules
    def host_start(self):
        st = self.c.st
        st["lamps"] = [[MOOGENES[0], MOOGENES[1], -1], [PORCH[0], PORCH[1], -1]]
        st["early"], st["lined"], st["horn"] = 0, 0, 0
        st.update(away=0, truck=L4_TRUCK, out4=[])
        self.line.start(st)
        self.moos, self.mooed, self.who = {}, {}, None
        self.off_t = self.wait_t = 0.0
        self.c.chuck.start_patrol(L4_ROUTE, night=True, torch=True)

    def _lights(self, players, need):
        """The two (or, on your own, the one) standing there being headlights: their numbers, or None."""
        x0, x1, z0, z1 = AT_GATE
        up = [pid for _, _, pid in self.c.st["lamps"] if pid in players and not players[pid].get("crouch") and
              x0 < players[pid]["x"] < x1 and z0 < players[pid]["z"] < z1 and players[pid].get("spd", 0.0) < STILL]
        if len(up) < min(need, 2) or not up:
            return None
        if len(up) == 2:
            a, b = players[up[0]], players[up[1]]
            if not APART[0] < abs(a["x"] - b["x"]) < APART[1] or abs(a["z"] - b["z"]) > LEVEL:
                return None
        return up

    def senses(self, players):
        """A lantern shows a cow up from across the yard. Two of them, where the truck's would be, hide her."""
        c, st = self.c, self.c.st
        up = self._lights(players, min(2, len(players))) if st["early"] < 3 else None
        st["lined"] = int(up is not None)
        c.chuck.lit = [(players[pid]["x"], players[pid]["z"], 1.0) for _, _, pid in st["lamps"]
                       if pid in players and not players[pid].get("crouch") and up is None]
        if up is not None:
            z = min(players[pid]["z"] for pid in up)
            for p in players.values():
                if z - 1.0 < p["z"] < z + BEHIND and abs(p["x"]) < 8.0:
                    p["hid"] = OUT_OF_SIGHT

    def _horn(self, players, need):
        """Whether the ones with the lanterns have just mooed at the same moment."""
        c = self.c
        now = {pid: s.get("moo", 0) for pid, s in c.core.peers().items()}
        now[c.my_id()] = c.moo_n
        same = self.who == c.my_id()            # (practising alone, Tab changes which cow the counts belong to)
        self.who = c.my_id()
        for pid, n in now.items():
            if same and pid in self.moos and n > self.moos[pid]:
                self.mooed[pid] = c.lt
        self.moos = now
        up = self._lights(players, need)
        return up is not None and all(c.lt - self.mooed.get(pid, -99.0) < TOGETHER for pid in up)

    def host(self, dt, players, n, need):
        c, st, ch = self.c, self.c.st, self.c.chuck
        play = c.phase == "play"
        self.line.host(dt, players, n, play)
        st["plate"] = [st["pedal"]]
        if play:
            st["truck"] -= dt
            if st["truck"] <= 0:
                c.retry_note = "Headlights in the yard: the truck's here. You're back in the pen."
                c._host_level(self.lv, "intro")
                return [], False
        for lamp in st["lamps"]:
            if lamp[2] >= 0:
                p = players.get(lamp[2])
                if p is None:
                    lamp[2] = -1            # (she's left the game: it's where she was)
                else:
                    lamp[0], lamp[1] = p["x"], p["z"]
        horn = self._horn(players, need)
        if play:
            self._truck(dt, players, horn)
        if play and st["gate"]:         # (as it starts they're all still past the gate, where the last level left them)
            for pid, p in players.items():
                if p["z"] > self.way_out()[1] and abs(p["x"]) < 8.0 and pid not in st["out4"]:
                    st["out4"].append(pid)
        outn = sum(1 for pid in players if pid in st["out4"])
        if play and st["ki"] and not any(self._in_plant(p, 0.5) for p in players.values()):
            st["away"] = 1
        have = sum(1 for lamp in st["lamps"] if lamp[2] >= 0)
        tr = max(0, int(st["truck"]))
        gate = bool(st["gate"])
        steps = [("Get out of the plant by the back door: it only unlocks if there's an incident, so have one", bool(st["ki"])),
                 ("Out of the back door and away from here: Chuck's coming to see what happened", bool(st["away"])),
                 (f"Find two lanterns ({have}/2): one's on Chuck's porch, in the northeast, and Moogenes has the other, over in the "
                  "northwest", have == 2 or gate),
                 ("Be the truck, on the drive just inside the main gate: side by side with a lantern each, keep still, and moo "
                  "together for the horn", st["early"] > 0 or gate),
                 ("Keep the lights up and don't move till Chuck's opened the gate", gate),
                 (f"Everyone out through the main gate ({outn}/{n})", False)]
        ob = c._objective("out the main gate before the truck", steps,
                          info=[f"{tr // 60}:{tr % 60:02d} till the truck comes"])
        return ob, gate and outn == n

    def _comes_running(self, *noise, **how):
        ch = self.c.chuck
        if ch.hear(*noise, **how):
            ch.walk_speed = 4.4

    @staticmethod
    def _in_plant(p, room=0.0):
        return 56.0 - room < p["x"] < 76.0 + room and -50.0 - room < p["z"] < -32.0 + room

    def _truck(self, dt, players, horn):
        """What Chuck makes of it."""
        c, st, ch = self.c, self.c.st, self.c.chuck
        if st["early"] in (1, 2):
            self.off_t = 0.0 if st["lined"] else self.off_t + dt
        if st["early"] == 0:
            if horn and ch.mode not in ("off", "chase"):
                st["early"], st["horn"] = 1, st["horn"] + 1
                self.off_t, self.wait_t = 0.0, 1.0
                ch.errand((LEVER[0], 0.0, LEVER[1]), 3.6)
                c._chuck_line("truck_early", (ch.x, 0.0, ch.z))
        elif st["early"] == 1:
            if ch.mode != "errand":
                st["early"] = 0                 # he's seen somebody
            elif self.off_t > SLIP:
                st["early"] = 0                 # the lights have gone out
                c._chuck_line("truck_gone", (ch.x, 0.0, ch.z))
                ch.end_errand()
                ch.hear((0.0, 0.0, 74.0), 400.0, linger=6.0)
            elif not ch.path:
                ch.yaw = -90.0
                self.wait_t -= dt
                if self.wait_t <= 0:
                    st["early"], st["gate"] = 2, 1
                    c._chuck_line("truck_open", (ch.x, 0.0, ch.z))
                    ch.errand((2.0, 0.0, 73.0), 1.9)
        elif st["early"] == 2:
            close = min((math.hypot(p["x"] - ch.x, p["z"] - ch.z) for p in players.values()), default=99.0)
            if ch.mode != "errand" or self.off_t > 0.4 or close < 7.0 or not ch.path:
                st["early"] = 3
                c._chuck_line("truck_not", (ch.x, 0.0, ch.z))
                if ch.mode == "errand":
                    ch.end_errand()
                    ch.hear((0.0, 0.0, 78.0), 400.0, linger=6.0)

    def asked(self, pid, code, p):
        self.line.asked(pid, code, p)
        lamps = self.c.st["lamps"]
        i = code - 1
        if not 0 <= i < 2 or lamps[i][2] >= 0 or any(lamp[2] == pid for lamp in lamps) or pid in self.c.invuln:
            return
        if math.hypot(p["x"] - lamps[i][0], p["z"] - lamps[i][1]) < TAKE_R + 1.6:
            lamps[i][2] = pid
            if i == 1 and math.hypot(p["x"] - PORCH[0], p["z"] - PORCH[1]) < 5.0:
                self.c.chuck.hear((PORCH[0], 0.0, PORCH[1]), 22.0)      # the porch boards

    def caught(self, pid, p):
        self.line.caught(pid)
        for lamp in self.c.st["lamps"]:
            if lamp[2] == pid:
                lamp[2] = -1                    # she drops it where he caught her

    def block(self):
        st = self.c.st
        return {"bk": st["ki"], "ea": st["early"], "ln": st["lined"], "hn": st["horn"],
                "lm": [[round(x, 1), round(z, 1), pid] for x, z, pid in st["lamps"]], **self.line.block()}

    # ---------------------------------------------------------------- everyone
    def build(self):
        from . import coop
        c, w = self.c, self.g.world
        # the plank they laid over the cattle grid last time: he hasn't noticed
        plank = coop.make_plank()
        plank.position = (0.0, 0.12, 82.5)
        w.colliders["cattle_grid"].enabled = False
        c.ents += [coop.make_exit_sign(), plank]
        c._plant_lights(True)
        self.line.build()
        self.lanterns = [make_lantern(), make_lantern()]
        self.mine = make_lantern(camera)
        at_the_lips(self.mine, (0, 0, 0), 0.62, 0.2)
        self.mine.enabled = False
        self.flares = [make_flare(), make_flare()]
        c.ents += self.lanterns + [self.mine, make_hook()] + self.flares
        self.was = {"hn": 0, "gt": 0, "lm": [-1, -1]}

    def clear(self):
        super().clear()
        for i in range(2):
            self.g.env.set_lamp(f"truck_lamp{i}", None)
        moogenes = self.g.cows.get("sirloin")
        if moogenes is not None and moogenes.model.lantern is not None:
            moogenes.model.lantern.enabled = True
        self.c.chuck.lit = ()
        self.lanterns, self.flares, self.mine = [], [], None
        self.line.clear()

    # ---- (hanging on to a hook)
    def local(self, dt, gs):
        self.line.local(dt, gs)

    def place_others(self, dt, gs):
        self.line.place_others(dt, gs)

    def holding(self, gs):
        return self.line.riding is not None

    def busy(self, pid, gs):
        return self.line._rider(gs, pid) is not None

    def key(self, key, gs):
        return self.line.key(key, gs)

    def hint_lines(self, gs):
        return self.line.hints(gs) if gs.get("sg", 0) == 0 else None

    def past_exit(self, x, z):
        return z > self.way_out()[1] + 2.5

    def _lamps(self, gs):
        lm = gs.get("lm")
        return lm if isinstance(lm, list) and len(lm) == 2 and all(isinstance(v, list) and len(v) == 3 for v in lm) else []

    def _at_home(self, i, lamp):
        return lamp[2] < 0 and math.hypot(lamp[0] - (MOOGENES, PORCH)[i][0], lamp[1] - (MOOGENES, PORCH)[i][1]) < 0.2

    def action(self, gs):
        me, p = self.c.my_id(), self.g.player
        got = self.line.action(gs)
        if got is not None:
            return got
        lamps = self._lamps(gs)
        if gs.get("ph") != "play" or any(lamp[2] == me for lamp in lamps):
            return None
        for i, lamp in enumerate(lamps):
            if lamp[2] >= 0:
                continue
            d = math.hypot(p.x - lamp[0], p.z - lamp[1])
            if i == 0 and self._at_home(i, lamp):
                # he'd like to know what it's for first (Coop._crew_talk)
                if d < 3.2 and ("truck", "sirloin", 0) in self.c.told and not self.c.say_q:
                    return 1, "[E] Take his lantern"
            elif d < TAKE_R:
                return i + 1, "[E] Take the lantern"
        return None

    def carries(self, pid, gs):
        return any(lamp[2] == pid for lamp in self._lamps(gs))

    def put_down(self, pid, x, z):
        for lamp in self.c.st["lamps"]:
            if lamp[2] == pid:
                lamp[0], lamp[1], lamp[2] = x, z, -1

    def stands(self):
        return [(*PEDAL, PEDAL_R, "pedal", self.line.pedal_line, None, None)]

    def cue(self, gs):
        c, p = self.c, self.g.player
        said = self.line.cue(gs)
        if said:
            return said
        if not any(lamp[2] == c.my_id() for lamp in self._lamps(gs)) or gs.get("gt"):
            return None
        x0, x1, z0, z1 = AT_GATE
        if not (x0 < p.x < x1 and z0 < p.z < z1):
            return None
        if gs.get("ea") == 1:
            return "He's coming to open up. Don't move." if gs.get("ln") else "The lights! Side by side, and keep still."
        if gs.get("ln"):
            return "That's the headlights. Now the horn: moo together " + ("(M), then the other cow (N)." if c.solo else "(M).")
        return "Headlights come in pairs: side by side, lanterns up, standing still."

    def spots(self, gs):
        sg = gs.get("sg", 0)
        if sg == 0:
            return self.line.spots(gs)
        if sg == 1:
            return [(L4_OUT[0], 0, L4_OUT[1], 1.0, "Out")]
        if sg == 2:
            return [((PORCH_BY[0], HOUSE_Y, PORCH_BY[1]) if i == 1 and self._at_home(i, lamp) else (lamp[0], 0, lamp[1])) +
                    (1.0, "Lantern")
                    for i, lamp in enumerate(self._lamps(gs)) if lamp[2] < 0]
        if sg in (3, 4):
            return [(x, 0, z, 0.9, "Headlight") for x, z in STAND]
        return [(0.0, 0, GATE_Z - 2.5, 1.5, "Out through the gate")]

    def show(self, dt, gs):
        self._carry_hint(gs)
        c, g, w = self.c, self.g, self.g.world
        if not self.lanterns:
            return
        self.line.show(dt, gs)
        bk = int(bool(gs.get("bk")))
        door = w.doors["plant_back"]
        if bool(bk) != door.is_open:
            door.set_open(bool(bk))
            g.audio.play("door_creak" if bk else "door_close", vol=0.7, pos=(76.2, 1.2, PLANT_BACK), rng=30)
        self._show_lamps(dt, gs)
        hn, gt = gs.get("hn", 0), int(bool(gs.get("gt")))
        if hn > self.was["hn"]:
            g.audio.play("truck_horn", vol=0.9, pitch=0.9, pos=(0.0, 1.5, 78.0), rng=140)
            g.ui.toast("Chuck thinks you're the truck. Keep the lights where they are.")
        if gt and not self.was["gt"]:
            for k in ("main_left", "main_right"):
                w.doors[k].set_open(True)
            w.chain.enabled = False
            g.audio.play("chain", vol=0.8, pitch=0.8, pos=(0.0, 1.5, GATE_Z), rng=70)
            g.audio.play("metal_clang", vol=0.9, pos=(0.0, 1.5, GATE_Z), rng=70)
            g.ui.toast("He's opened the gate. Go!")
        self.was.update(hn=hn, gt=gt)

    def _show_lamps(self, dt, gs):
        c, g = self.c, self.g
        me = c.my_id()
        on = gs.get("ph") in ("intro", "play")
        lamps = self._lamps(gs)
        self.mine.enabled = on and not g.cam_free and any(lamp[2] == me for lamp in lamps)
        moogenes = g.cows.get("sirloin")
        for i, lamp in enumerate(lamps):
            e, who = self.lanterns[i], lamp[2]
            worn = i == 0 and self._at_home(i, lamp)
            if i == 0 and moogenes is not None and moogenes.model.lantern is not None and \
                    moogenes.model.lantern.enabled != worn:
                moogenes.model.lantern.enabled = worn
                if not worn:
                    g.env.set_lamp("coop_lantern", None)
            at = c._mouth_of(who) if who >= 0 else None
            low = 0.0
            if at is not None:
                x, y, z, yaw = at
                low = 1.0 if (g.player.crouching if who == me else c.remotes[who].model.crouch_target) else 0.0
                e.position = (x, y - 0.46, z)          # hanging by its ring
                e.rotation = (0, yaw, 0)
            elif who < 0:
                e.position = (lamp[0], HOOK_Y if i == 1 and self._at_home(i, lamp) else 0.0, lamp[1])
                e.rotation = (0, 20, 0)
            e.enabled = on and not worn and not (who == me and self.mine.enabled)
            fl = self.flares[i]
            fl.enabled = bool(e.enabled and not low)
            if fl.enabled:
                # side by side they're a pair of headlights: twice the glare, and more of it from further off
                d = math.hypot(camera.world_x - e.x, camera.world_z - e.z)
                fl.position = (e.x, e.y + 0.19, e.z)
                fl.scale = (1.1 + 0.05 * min(d, 50.0)) * (1.7 if gs.get("ln") else 1.0)
                k = 0.12 + 0.88 * max(0.0, min(1.0, (d - 3.0) / 12.0))      # (right by it, it's only a lamp)
                fl.color = color.rgba(k, 0.8 * k, 0.5 * k, 1.0)
            if on and not worn:
                g.env.set_lamp(f"truck_lamp{i}", (e.x, e.y + 0.5, e.z), 3.5 if low else 11.0, GLARE, 0.7 if low else 2.2)
            else:
                g.env.set_lamp(f"truck_lamp{i}", None)
            if who != self.was["lm"][i]:
                if who == me and not self.tipped:
                    self.tipped = True
                    g.ui.toast("You've got a lantern. Chuck can see it right across the yard, unless you sneak.")
                    g.audio.play("ding", vol=0.6)
                elif who >= 0 and who != me and not c.solo:
                    g.ui.toast("The other cow's got a lantern.")
                self.was["lm"][i] = who
