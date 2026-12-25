"""Co-op: The Hay Run. Out of the barn and through the main gate on Chuck's own tractor.

He's loaded it with hay for Dale to take away, up in the barn, and he's left the pasture gate open. The battery's flat, so one cow sits at the wheel while the other shoves, and only the one shoving can see when it's
rolling fast enough to let the clutch out. After that the hay does two jobs. Nobody outside can see who's driving, so
Chuck takes it for Dale; and the driver can't see out. So the other cow gets up on top and tells her where to go, by
stamping if they've no other way of talking: left, right, go, whoa. She can see everything, and be seen: Chuck will
let a load of hay go by, but not a cow standing on one. When he looks round she lies flat, and then nobody can see.

The driver's copy of the game runs the tractor, and sends where it is ("tc"); the host takes that as where it is, and
decides the rest (what's been hit, what Chuck makes of it, who's aboard). Before it starts the host rolls it.
"""
from __future__ import annotations

import math
import random

from ursina import Entity, camera, destroy

from . import models, netproto
from .cooplevel import BY_OAK, CALL_KEYS, GO, OUT_OF_SIGHT, OwnLevel
from .engine.assets import tex
from .engine.meshbuilder import MeshBuilder
from .engine.shading import FARM_SHADER
from .npc import ang_diff
from .vehicle import MAX_SPEED, Tractor
from .world import BARN, GATE_Z

PARK = (22.0, -0.2, 180.0)          # where he's left it: nose to the doors, the load just clear of the loft
ROLL_MAX = 7.3                      # how far it rolls before its nose is against the doors
ROLL_ACC, ROLL_TOP = 0.5, 2.7       # one cow's shove
ROLL_BACK = 0.7                     # it settles back into its ruts if nobody's shoving
CLUTCH_V = 1.7                      # fast enough for the engine to catch
PUSH_R = 1.6
# the load, in the tractor's own space (x right, y up, z ahead): a bale across the bonnet, one either side of the
# seat, and a flat bed behind stacked to NEST_Y, where there's a hollow to lie in
NEST_Y = 2.5
SEAT_EYE = (0.0, 2.1, -0.55)
SLOTS = [(0.0, NEST_Y, -2.5), (0.6, NEST_Y, -2.5), (0.0, 0.7, -4.0)]    # where the lookouts ride (two share the hay)
PAIR = [(-0.6, NEST_Y, -2.5), (0.6, NEST_Y, -2.5), (0.0, 0.7, -4.0)]
LOAD = (1.25, -3.75, 2.05)          # half its width, its back end and its nose
EYE_UP, EYE_DOWN = 1.42, 0.38       # standing up on the hay, and flat in it (below the rim of it)
# the drive's dirt is 7 m wide. Chuck's churns stand about on it in rows, each leaving one way through
CHURNS = [(-3.0, 14.0), (-1.7, 14.3), (-0.4, 13.9),
          (3.0, 30.0), (1.7, 30.4), (0.4, 29.9),
          (-3.1, 46.0), (-1.8, 45.7), (-0.5, 46.2),
          (-3.4, 61.0), (-2.2, 61.3), (2.2, 60.8), (3.4, 61.2)]
CHURN_R = 0.3
VERGE, DRIVE_FROM, DRIVE_TO = 5.4, 16.0, 80.0       # off the dirt by this much, along this stretch, is on his grass
GRASS_SECS = 2.5
GATE_SPEED = 5.0                    # any slower and the chain holds
OUT_Z = 89.5
GRID_Z = 85.0                       # past the cattle grid: a cow on foot can't get over it, but the tractor can
HID_NEAR = 2.7                      # this close he can see in past the hay, to whoever's at the wheel
ROUTE = [(-10.0, 24.0, 3.0, 90.0), (-10.0, 56.0), (12.0, 56.0, 3.0, 250.0), (14.0, 24.0)]
WHEEL, UP, DOWN, CLUTCH = 1, 2, 3, 4        # what a cow can ask for

HAY_LEVEL = dict(
    key="tractor", name="The Hay Run", sub="The one at the wheel can't see. The one who can see can't steer",
    sky="overcast", spawn=(-31.0, -37.0, 90.0), friend=BY_OAK,
    plan="Chuck's piled hay on the tractor for Dale, so high you can't see who's driving. Get it out of the barn, up the drive "
         "and through the main gate, in the north. He'll think you're Dale.",
    places=[(22.0, 2.0, "Tractor"), (0.0, 78.0, "Main gate")],
    line=["Chuck's been piling hay on the tractor for Dale, up in the barn. It's higher than the cab now. Nobody could tell you "
          "who was driving it.",
          "So one of you could. Up the drive to the main gate, in the north, and don't stop when you get there.",
          "The battery's flat, so one of you gets in and the other one shoves. He's left our gate open, and the barn's side "
          "door."],
    ask=["One of you has the wheel and one of you has the eyes. So which of you is driving?",
         "Take your time. If you hit something, I'll ask again, and I expect you'll both change your answer."],
    hints=[["It's in the barn. Go in by the side door, on the west. One of you takes the wheel (E), and the other gets "
            "behind the hay and shoves.",
            "It has to be going at a good walk before she lets the clutch out (Space), and she can't see how fast "
            "that is. You can, so give it a kick."],
           ["The doors are straight ahead. They open outwards.", "They've never been opened by a tractor, but it comes "
            "to the same thing."],
           ["She can't see a thing over that hay. Somebody get up on the back of it (E).",
            "Then stamp for her with WASD: left, right, go, whoa. She'll feel it come down through the bales."],
           ["Out of the doors, right, and right again: that's the drive. North from there, in and out of his churns.",
            "He thinks you're Dale. So lie flat (C) when he looks round: he can't see a cow at the wheel, but he can "
            "see one on the roof. And stay off his grass."],
           ["The gate's chained, so take it at a run. If it holds, back up and take a longer one.",
            "And whoever's up on the hay, lie flat for it. That sign's lower than it looks."],
           "Through the gate, everyone."])

HAY_LINES = {
    # he thinks it's Dale, right up to the end
    "start": "That you, Dale?",
    "wave": "Afternoon, Dale!",
    "barn_go": "Dale? Was that my barn door?",
    "barn_at": "They OPEN, Dale. You just had to pull on 'em.",
    "churn1_go": "Dale! What'd you hit?",
    "churn1_at": "That's a good churn, Dale. That WAS a good churn.",
    "churn2_go": "You been drinkin', Dale?",
    "churn2_at": "I'm sendin' you a bill for these.",
    "churn3_go": "DALE! There's a whole FIELD to miss 'em by!",
    "churn3_at": "Fine. Milk's cancelled.",
    "bump_go": "Dale? You stuck?",
    "bump_at": "He don't look behind him. He don't look in FRONT of him.",
    "grass_go": "Dale! Off the grass!",
    "grass_at": "I just had this grass the way I like it.",
    "dive": "Dale! I'm STANDIN' here!",
    "gate": "That gate was CHAINED, Dale!",
}


def make_churn():
    """A milk churn: a fat can with a neck, a lid and two ears."""
    from .coop import _ent
    mb = MeshBuilder()
    zinc, dark = (0.74, 0.76, 0.78, 1), (0.5, 0.52, 0.55, 1)
    mb.cylinder((0, 0, 0), 0.29, 0.72, color=zinc, segs=14, radius_top=0.28)
    mb.cylinder((0, 0.72, 0), 0.28, 0.14, color=zinc, segs=14, radius_top=0.17)
    mb.cylinder((0, 0.86, 0), 0.17, 0.12, color=zinc, segs=12, radius_top=0.19)
    mb.cylinder((0, 0.98, 0), 0.21, 0.06, color=dark, segs=12, radius_top=0.16)
    for y in (0.1, 0.6):
        mb.cylinder((0, y, 0), 0.3, 0.04, color=dark, segs=14)
    for sx in (-1, 1):
        mb.box((sx * 0.27, 0.86, 0), (0.05, 0.18, 0.05), color=dark, uv_rect=models.WHITE)
        mb.box((sx * 0.22, 0.94, 0), (0.12, 0.04, 0.05), color=dark, uv_rect=models.WHITE)
    return _ent(mb)


class HayTractor(Tractor):
    """The story's tractor, with a load on, that anybody's copy can draw and only the driver's drives."""

    def __init__(self, level):
        g = level.g
        super().__init__(g, g.world.tractor, on_smash=level.smashed)
        self.level = level
        self.knock = lambda k: None         # (the host sees what's been run over)
        w = g.world
        self.smashables = [("barn", [w.doors["barn_left"], w.doors["barn_right"]]),
                           ("gate", [w.doors["main_left"], w.doors["main_right"]])]
        self.least = {"gate": GATE_SPEED}
        self.seat.position = SEAT_EYE
        self.look_pitch = 0.0
        self.puff_thick = 0.6               # there's a cow up there trying to see past it
        self.hands = False                  # you're the one at the wheel
        self.held_back = False              # ... but it's not going any further (the level's not on, or it's out)

    def place(self, x, z, yaw):
        self.x, self.z, self.yaw = x, z, yaw
        self.ent.position = (x, 0, z)
        self.ent.rotation_y = yaw

    def at(self, lx, lz):
        """The spot on the ground lx to the right of its middle and lz ahead."""
        r = math.radians(self.yaw)
        s, c = math.sin(r), math.cos(r)
        return self.x + c * lx + s * lz, self.z - s * lx + c * lz

    def inside(self, x, z):
        """(x, z) in its own space: how far to the right, and how far ahead."""
        r = math.radians(self.yaw)
        s, c = math.sin(r), math.cos(r)
        dx, dz = x - self.x, z - self.z
        return dx * c - dz * s, dx * s + dz * c

    def sit(self):
        """Into the seat: your eyes are its eyes."""
        g, p = self.g, self.g.player
        self.hands = True
        g.vehicle = self
        p.driving, p.galloping, p.speed = True, False, 0.0
        p.y = 0.0
        self.look_yaw, self.look_pitch = 0.0, 0.0
        self.eyes()
        if p.held:
            p.held.enabled = False

    def eyes(self):
        if not self.g.cam_free and camera.parent != self.seat:
            camera.parent = self.seat
            camera.position = (0, 0, 0)
            camera.rotation = (0, 0, 0)

    def stand(self):
        """Out of it again."""
        g, p = self.g, self.g.player
        self.hands = False
        g.vehicle = None
        p.driving = False
        if not g.cam_free:
            camera.parent = p.head
            camera.position = (0, 0, 0)
            camera.rotation = (0, 0, 0)
            camera.fov = p.fov_base
        if p.held:
            p.held.enabled = True

    def steering(self, dt):
        if not self.hands:
            return 0.0, 0.0
        thr, steer = super().steering(dt)
        return (min(0.0, thr) if self.held_back else thr), steer        # (she can still back up for somebody)

    def carry_driver(self, dt):
        if self.hands:
            self.eyes()
            super().carry_driver(dt)


class HayRun(OwnLevel):
    DATA = HAY_LEVEL
    MUSIC = "music_pasture"
    RUN_REACH = 22.0
    LINES = HAY_LINES
    # in the stall by the ladder; under the loft's far corner; and out on the drive, between two rows of churns
    CLOVERS = [(13.25, 9.75), (28.0, 8.0), (-1.5, 49.5)]
    # the two who are in the barn already
    TALK = {
        "cowpernicus": dict(at=(30.5, -5.5, 285.0), say=[
            "She'll say left. You'll go left. Has it struck you how rare that is?",
            "You're both facing the same way. Most of the arguments I've heard were two cows nose to nose, each of "
            "them saying left."],
            more=["If you want to agree with somebody, go and stand behind her. It's quicker than reasoning."]),
        "moozart": dict(at=(27.9, 1.9, 200.0), say=[
            "At any one instant that tractor's exactly where it is. It isn't going anywhere. There's no room in an "
            "instant to go anywhere.",
            ("you", "Moo. (Then how does it get to the gate?)"),
            "I've been over it a hundred times. It shouldn't. Mind the churns."],
            more=["If he asks how fast you were going when you hit the door, you can tell him: at the time, you "
                  "weren't."]),
    }

    def __init__(self, c, lv):
        super().__init__(c, lv)
        self.tr = None
        self.role = None            # what you are just now: "driver", which slot on the hay (0-2), or None
        self.churns = []
        self.churn_cols = []
        self.body = []
        self.smash = 0              # 1 the barn's doors, 2 the gate: what this copy's driven through
        self.eye = EYE_UP
        self.glide, self.glide_of = None, None      # somebody else's driving, smoothly (and whose)
        self.heading = None         # which way the tractor pointed last frame: you turn with it
        self.eyed_t = 0.0

    # ---------------------------------------------------------------- the host's rules
    def host_start(self):
        self.c.st.update(driver=-1, ride=[-1] * len(SLOTS), on=0, roll=0.0, gone=0.0, tc=[*PARK, 0.0], hits=[], nhit=0,
                         bdoor=0, coughs=0, thuds=0, off=[0, -1, 0], grass_t=0.0, grass_n=0, waved=0, bumps=None,
                         dive_cd=0.0, said=0, hay_out=[])
        self.c.chuck.start_patrol(ROUTE, night=False)

    def _aboard(self, st, pid):
        return pid == st["driver"] or pid in st["ride"]

    def senses(self, players):
        st, ch = self.c.st, self.c.chuck
        for pid, p in players.items():
            if not self._aboard(st, pid):
                continue
            p["y"] = 0.0            # (up on the hay isn't out of his reach, as the loft is)
            if pid == st["driver"]:          # (once he's after her he knows full well who's driving)
                p["hid"] = 0 if ch.mode == "chase" and ch.target == pid else 1
            else:
                p["hid"] = OUT_OF_SIGHT if p.get("crouch") else 0

    def asked(self, pid, code, p):
        c, st = self.c, self.c.st
        if code == WHEEL:
            if not self._aboard(st, pid) and self._reach(p, st["driver"] < 0) == WHEEL:
                st["driver"] = pid
                st["bumps"] = None
        elif code == UP:
            if not self._aboard(st, pid) and self._reach(p, False) and -1 in st["ride"]:
                st["ride"][st["ride"].index(-1)] = pid
        elif code == DOWN:
            if pid == st["driver"] and abs(st["tc"][3]) < 1.5:
                st["driver"] = -1
            elif pid in st["ride"]:
                st["ride"][st["ride"].index(pid)] = -1
        elif code == CLUTCH and pid == st["driver"] and not st["on"]:
            self._clutch(st, alone=len(getattr(c, "_last_players", {}) or {}) < 2)

    def _clutch(self, st, alone=False):
        if st["roll"] >= CLUTCH_V or alone:
            st["on"] = 1
            st["tc"][3] = max(st["roll"], CLUTCH_V)
            self._chuck_says("start", 60.0)
        elif st["roll"] > 0.15:
            st["roll"] = 0.0
            st["coughs"] += 1

    def _reach(self, p, free):
        """Which part of it a cow on the ground could climb onto from where she is: the wheel (if it's free), the
        hay, or neither."""
        if self.tr is None or p.get("y", 0.0) > 1.0:
            return None
        lx, lz = self.tr.inside(p["x"], p["z"])
        if free and abs(lx) < 3.3 and -1.6 < lz < 3.4:
            return WHEEL
        if abs(lx) < 3.3 and -6.4 < lz < 3.4:
            return UP
        return None

    def _gs(self):
        return (self.c.gs if self.c.host else self.c.core.game) or {}

    def caught(self, pid, p):
        st = self.c.st
        if pid == st["driver"]:
            st["driver"] = -1
        st["ride"] = [-1 if r == pid else r for r in st["ride"]]

    def _chuck_says(self, key, reach=999.0):
        c, ch, t = self.c, self.c.chuck, self.c.st["tc"]
        if math.hypot(ch.x - t[0], ch.z - t[1]) < reach:
            c._chuck_line(key, (ch.x, 0.0, ch.z))

    def _noise(self, reach, kind, at=None, linger=7.0):
        """Something Chuck hears the tractor do. kind: a pair of his lines, for setting off and for getting there."""
        t = self.c.st["tc"]
        x, z = at or (t[0], t[1])
        if self.c.chuck.hear((x, 0.0, z), reach, linger=linger, react=kind) and kind and kind + "_go" in HAY_LINES:
            self.c._chuck_line(kind + "_go", (x, 0.0, z))

    def _hit(self, at=None):
        """It's run something over: churns, buckets, Chuck."""
        st = self.c.st
        st["nhit"] += 1
        n = min(st["nhit"], 3)
        self._noise(80.0, f"churn{n}" if st["nhit"] <= 3 else None, at)

    def host(self, dt, players, n, need):
        c, st, tr = self.c, self.c.st, self.tr
        play = c.phase == "play"
        if tr is None:                          # (the farm's being built this very frame)
            return [], False
        if st["driver"] not in players:
            st["driver"] = -1
        st["ride"] = [r if r in players else -1 for r in st["ride"]]
        t = st["tc"]
        if st["on"]:
            self._adopt(st, players)
        elif play:
            self._roll(dt, st, players, need)
        if play:
            self._run_over(dt, st, players)
            self._what_chuck_thinks(dt, st, players)
        if t[3] > 0.5 and st["gate"]:           # the sign over the gate, for anyone still standing up on the hay
            for i, pid in enumerate(st["ride"][:2]):
                if pid >= 0 and not players[pid].get("crouch") and GATE_Z - 1.0 < players[pid]["z"] < GATE_Z + 0.8:
                    self._pitch_off(st, i, sign=1)
        if play and st["gate"]:         # (as it starts they're all still where the last level left them)
            for pid, p in players.items():
                if p["z"] > OUT_Z and pid not in st["hay_out"]:
                    st["hay_out"].append(pid)
        outn = sum(1 for pid in players if pid in st["hay_out"])
        up = any(r >= 0 for r in st["ride"])
        north = t[1] > 66.0 or st["gate"]
        steps = [("Start the tractor, in the barn, northeast across the yard: one of you takes the wheel and the other shoves from "
                  "behind till it catches", bool(st["on"])),
                 ("Drive it out through the barn doors: they're straight ahead, and they'll give", bool(st["bdoor"])),
                 ("Get somebody up on top of the hay (E): whoever's driving can't see over it, so she stamps which way to go",
                  up or bool(north)),
                 ("Up the drive to the main gate, in the north, in and out of the milk churns: lie flat (C) when Chuck looks round",
                  bool(north)),
                 ("Go through the main gate at a run: the chain won't give for less. Heads down for the sign", bool(st["gate"])),
                 (f"Everyone out through the main gate ({outn}/{n})", False)]
        info = [f"Things hit: {st['nhit']}"] if st["nhit"] else []
        return c._objective("out the main gate, by tractor", steps, info=info), bool(st["gate"]) and outn == n

    @staticmethod
    def _pitch_off(st, i, sign=0):
        """Off she comes. "of" tells her own copy so: a count, whose turn it was, and whether it was the sign."""
        st["off"] = [st["off"][0] + 1, st["ride"][i], sign]
        st["ride"][i] = -1

    def _adopt(self, st, players):
        """The driver's word for where it is, what it's gone through and what it's run into."""
        w = st["driver"]
        c = self.c
        if w < 0:
            st["tc"][3] = 0.0
            return
        if w == c.my_id() or c.solo:
            got = self._report()
        else:
            got = (c.core.peers().get(w) or {}).get("tc")
        if not got or len(got) < 6:
            return
        st["tc"] = [got[0], got[1], got[2], got[3]]
        if st["bumps"] is not None and got[4] > st["bumps"]:
            self._noise(45.0, "bump")
            for i, pid in enumerate(st["ride"]):        # everyone who was standing up on it isn't, now
                if pid >= 0 and not players[pid].get("crouch"):
                    self._pitch_off(st, i)
        st["bumps"] = got[4]
        smash = int(got[5])
        if smash & 1 and not st["bdoor"]:
            st["bdoor"] = 1
            self._noise(200.0, "barn", (BARN[0] + 12.0, BARN[2] - 3.0), linger=9.0)
        if smash & 2 and not st["gate"]:
            st["gate"] = 1
            self._chuck_says("gate")

    def _roll(self, dt, st, players, need):
        """Dead weight: it goes while someone shoves it, and settles back when they stop."""
        tr = self.tr
        bx, bz = tr.at(0.0, LOAD[1] - 0.75)
        shoving = any(math.hypot(p["x"] - bx, p["z"] - bz) < PUSH_R for pid, p in players.items()
                      if not self._aboard(st, pid))
        v = st["roll"]
        if shoving and st["driver"] >= 0:
            v = min(ROLL_TOP, max(0.0, v) + ROLL_ACC * dt)
        elif v > 0:
            v = max(0.0, v - 0.9 * dt)
        elif st["gone"] > 0:
            v = -ROLL_BACK
        gone = st["gone"] + v * dt
        if gone >= ROLL_MAX:
            gone, v = ROLL_MAX, 0.0
            st["thuds"] += 1
            st["gone"] = ROLL_MAX - 0.6         # it bounces off, and has to come back for another go
            gone = st["gone"]
        elif gone <= 0:
            gone, v = 0.0, max(0.0, v)
        st["gone"], st["roll"] = gone, v
        r = math.radians(PARK[2])
        st["tc"] = [PARK[0] + math.sin(r) * gone, PARK[1] + math.cos(r) * gone, PARK[2], v]
        # practising alone, you can't be in the seat and behind it: the cow you left there knows when
        w = st["driver"]
        if self.c.solo and w >= 0 and w != self.c.my_id() and v >= CLUTCH_V + 0.3:
            self._clutch(st)

    def _run_over(self, dt, st, players):
        c, tr = self.c, self.tr
        t = st["tc"]
        if not st["on"] or abs(t[3]) < 0.3:
            return
        half, back, nose = LOAD
        for i, (x, z) in enumerate(CHURNS):
            if i not in st["hits"]:
                lx, lz = tr.inside(x, z)
                if abs(lx) < half + CHURN_R and back - CHURN_R < lz < nose + CHURN_R:
                    st["hits"].append(i)
                    self._hit((x, z))
        for k in self.g.knockables:
            if not k["down"]:
                lx, lz = tr.inside(k["x"], k["z"])
                if abs(lx) < half + 0.4 and back - 0.4 < lz < nose + 0.4:
                    c._set_knocked(k, True)
                    self._hit((k["x"], k["z"]))
        ch = c.chuck
        st["dive_cd"] = max(0.0, st["dive_cd"] - dt)
        if t[3] > 1.2 and st["dive_cd"] <= 0 and ch.mode != "off":
            lx, lz = tr.inside(ch.x, ch.z)
            if abs(lx) < half + 0.4 and 0.0 < lz < nose + 1.6:
                # out of its way, with a yell, and then a good look at who's driving
                side = 1.0 if lx >= 0 else -1.0
                x, z = tr.at(side * (half + 1.6), lz + 0.6)
                ch.x, ch.z = self.g.phys.resolve(x, z, 0.42, ignore=ch.col)[:2]
                ch.path, ch.mode, ch.look_t, ch.marker = [], "look", 3.0, "!"
                ch._apply()
                st["dive_cd"] = 4.0
                st["nhit"] += 1
                c._chuck_line("dive", (ch.x, 0.0, ch.z))

    def _what_chuck_thinks(self, dt, st, players):
        """It's Dale. Dale waves; Dale's on the grass. Unless there's a cow on it and he can get to her."""
        c, ch, t, tr = self.c, self.c.chuck, st["tc"], self.tr
        if ch.mode == "off":
            return
        x, z, speed = t[0], t[1], abs(t[3])
        d = math.hypot(x - ch.x, z - ch.z)
        if ch.mode == "chase" and self._aboard(st, ch.target):
            lx, lz = tr.inside(ch.x, ch.z)
            if speed < 2.0 and abs(lx) < LOAD[0] + 1.3 and LOAD[1] - 1.3 < lz < LOAD[2] + 1.3:
                pid = ch.target                 # it's standing there, so he just lifts her down off it
                c._catch(pid)
                ch.susp[pid] = 0.0
                ch._go_home()
                ch.marker = ""
                return
        if not st["on"] or not st["bdoor"]:
            return
        inview = d < 34.0 and abs(ang_diff(math.degrees(math.atan2(x - ch.x, z - ch.z)), ch.yaw)) < 55
        if not st["waved"] and inview and ch.mode == "patrol" and speed > 1.0:
            st["waved"] = 1
            c._chuck_line("wave", (ch.x, 0.0, ch.z))
        off = DRIVE_FROM < z < DRIVE_TO and abs(x) > VERGE
        st["grass_t"] = st["grass_t"] + dt if off and speed > 0.5 else 0.0
        if st["grass_t"] > GRASS_SECS and ch.mode in ("patrol", "return") and st["grass_n"] < 3:
            st["grass_t"] = -8.0
            st["grass_n"] += 1
            self._noise(70.0, "grass" if st["grass_n"] == 1 else None, linger=5.0)

    def block(self):
        st = self.c.st
        t = st["tc"]
        return {"wh": st["driver"], "rd": list(st["ride"]), "on": st["on"],
                "tc": [round(t[0], 2), round(t[1], 2), round(t[2] % 360, 1), round(t[3], 2)],
                "hi": list(st["hits"]), "nh": st["nhit"], "db": st["bdoor"], "of": list(st["off"]),
                "cf": [st["coughs"], st["thuds"]], "bd": int(st["nhit"] == 0)}

    # ---------------------------------------------------------------- everyone: the props
    def build(self):
        from . import coop
        c, g, w = self.c, self.g, self.g.world
        ph = g.phys
        for col in (w.colliders["tractor"], w.tractor_floor):
            col.enabled = False
            c.hidden.append(col)
        w.doors["barn_side"].set_open(True, instant=True)
        self.parked = (tuple(w.tractor.position), w.tractor.rotation_y)
        self.tr = HayTractor(self)
        self.tr.place(*PARK)
        self.role, self.smash, self.heading = None, 0, None
        self.load = []
        self._load_up(coop)
        # what you bump into: a run of circles down the middle of it, which go where it goes
        self.body = [(ph.add_dynamic(0, 0, r, 0, 2.6, sight=False), lz) for lz, r in
                     ((1.1, 1.05), (-0.6, 1.2), (-2.2, 1.25), (-2.9, 1.25))]
        self.churns, self.churn_cols = [], []
        for i, (x, z) in enumerate(CHURNS):
            e = make_churn()
            e.position = (x, 0.02, z)
            e.rotation_y = i * 47.0
            self.churns.append(e)
            self.churn_cols.append(ph.add_circle(x, z, CHURN_R, 0.0, 1.0))
        c.ents += self.churns
        c.cols += self.churn_cols
        self.down = set()
        self.was = {"on": 0, "cf": [0, 0], "db": 0, "gt": 0, "nh": 0, "of": 0}
        self.hint = None
        self._body_to()

    def _load_up(self, coop):
        """The hay, and the flat bed it's on, fixed to the tractor."""
        tr = self.tr.ent

        def bale(x, y, z, turn=0.0, scale=(1, 1, 1)):
            b = coop.make_bale()
            b.parent = tr
            b.position, b.rotation_y, b.scale = (x, y, z), turn, scale
            self.load.append(b)
        bale(0.0, 1.7, 1.1, 90.0)                               # across the bonnet
        for sx in (-1, 1):
            bale(sx * 0.86, 1.7, -0.42, 0.0, (0.42, 1, 0.64))       # either side of the seat, with a chink by the first
            for y in (0.7, 1.6):
                bale(sx * 0.6, y, -2.55)                        # the stack behind, two deep and two across
        mb = MeshBuilder()
        W = models.WHITE
        wood, iron = coop.WOODC, (0.2, 0.2, 0.22, 1)
        mb.box((0, 0.62, -2.6), (2.5, 0.14, 2.5), color=wood, uv_rect=W)
        mb.box((0, 0.62, -4.0), (1.5, 0.1, 0.55), color=wood, uv_rect=W)
        for sx in (-1, 1):
            mb.box((sx * 0.45, 0.52, -2.3), (0.12, 0.1, 3.4), color=iron, uv_rect=W)
            mb.cylinder((sx * 1.1, 0.32, -3.0), 0.32, 0.16, color=(0.12, 0.12, 0.12, 1), segs=12, rot=(0, 0, 90))
        # the hollow on top: a rim of loose hay to lie behind
        hay = MeshBuilder()
        lo = NEST_Y - 0.05
        hay.soft_box((0, lo + 0.3, -1.52), (2.35, 0.62, 0.34), radius=0.12, uv_density=0.8)
        for sx in (-1, 1):
            hay.soft_box((sx * 1.08, lo + 0.24, -2.55), (0.3, 0.5, 1.8), radius=0.12, uv_density=0.8)
        self.load.append(models.part(tr, hay, texture="hay"))
        rnd = random.Random(7)
        for _ in range(26):
            a = rnd.uniform(0, 360)
            x, z = rnd.choice([(rnd.uniform(-1.1, 1.1), -1.52), (rnd.choice((-1.08, 1.08)), rnd.uniform(-3.4, -1.7))])
            mb.box((x, lo + rnd.uniform(0.45, 0.66), z), (0.02, 0.02, rnd.uniform(0.25, 0.5)),
                   color=(0.93, 0.8, 0.45, 1), uv_rect=W, rot=(rnd.uniform(-25, 25), a, 0))
        self.load.append(models.part(tr, mb))
        # what the driver's looking at for the whole of it: straw, and the label
        mb = MeshBuilder()
        for _ in range(150):
            x, y = rnd.uniform(-1.05, 1.05), rnd.uniform(1.76, 2.54)
            if abs(x) < 0.29 and abs(y - 2.27) < 0.2:
                continue
            shade = rnd.choice([(0.98, 0.86, 0.5, 1), (0.9, 0.74, 0.36, 1), (0.6, 0.46, 0.2, 1)])
            mb.box((x, y, 0.492), (rnd.uniform(0.1, 0.34), 0.007, 0.008), color=shade, uv_rect=W,
                   rot=(0, rnd.uniform(-9, 9), rnd.gauss(0, 24)))
        self.load.append(models.part(tr, mb))
        self.load.append(Entity(parent=tr, model="quad", texture=tex("hay_tag"), shader=FARM_SHADER,
                                position=(0.0, 2.27, 0.47), scale=(0.5, 0.3125), rotation_z=-3))

    def _body_to(self):
        """Its colliders, to where it is; out of the way of a cow who's on it."""
        for col, lz in self.body:
            col.x, col.z = self.tr.at(0.0, lz)
            col.enabled = self.role is None

    def clear(self):
        super().clear()
        g, w = self.g, self.g.world
        if self.tr is None:
            return
        self._step_off(None)
        for pf in self.tr.puffs:
            pf.remove()
        g.audio.stop_loop("tractor", 0.5)
        destroy(self.tr.seat)
        for e in self.load:
            destroy(e)
        self.load = []
        for col, _ in self.body:
            g.phys.remove(col)
        self.body = []
        w.tractor.position, w.tractor.rotation_y = self.parked
        w.tractor.rotation_z = 0
        self.tr = None
        self._hint(None)

    # ---------------------------------------------------------------- everyone: getting on, riding, getting off
    def _role(self, gs, pid):
        if gs.get("lv") != self.lv:
            return None
        if gs.get("wh", -1) == pid:
            return "driver"
        rd = gs.get("rd") or []
        return rd.index(pid) if pid in rd else None

    def _slot(self, i, gs):
        """Where the cow in that place on the hay stands, in the tractor's space: two of them shuffle up."""
        rd = gs.get("rd") or []
        two = len(rd) > 1 and rd[0] != -1 and rd[1] != -1
        return (PAIR if two else SLOTS)[i]

    def _spot(self, i, gs):
        lx, y, lz = self._slot(i, gs)
        x, z = self.tr.at(lx, lz)
        return x, y, z

    def _step_on(self, role):
        p = self.g.player
        self.role = role
        self.role_t = 0.0
        self.caught0 = (self._gs().get("cg") or {}).get(str(self.c.my_id()), 0)
        self.heading = None
        if role == "driver":
            self.tr.sit()
            self._hint("[E] get down")
        else:
            self.eye = EYE_DOWN if p.crouch_toggle else EYE_UP
            self._hint("[C] lie flat    [E] get down")

    def _step_off(self, where):
        """where: the spot you come down on, or None to stay wherever you've been put."""
        p = self.g.player
        was, self.role = self.role, None
        if was is None:
            return
        if was == "driver":
            self.tr.stand()
            p.yaw = self.tr.yaw
        else:
            p.crouch_toggle = False
        p.stay_put = False
        self._hint(None)
        if where is not None:
            x, z = self.g.phys.resolve(where[0], where[1], 0.55, include_dynamic=False)[:2]
            p.teleport(x, 0.0, z, p.yaw)

    def local(self, dt, gs):
        c, g, p, tr = self.c, self.g, self.g.player, self.tr
        if tr is None:
            return
        me = c.my_id()
        role = self._role(gs, me)
        if role != self.role:
            here = (gs.get("cg") or {}).get(str(me), 0)
            off = gs.get("of") or [0, -1, 0]
            if self.role is not None and role is None and not self._swapped(me):
                if here > self.caught0 or gs.get("rs", 0) != c.last_rs:
                    self._step_off(None)                            # Chuck's put you back at the start
                elif self.role == "driver":
                    self._step_off(tr.at(-2.2, -0.4))
                elif off[1] == me and off[0] > self.was["of"]:
                    self._step_off((max(-3.4, min(3.4, p.x)), 85.2) if off[2] else tr.at(0.0, -5.0))
                    g.audio.play("bonk" if off[2] else "thump", vol=1.0)
                    p.shake = 0.8
                    g.ui.toast("HAPPY ACRES, right between the eyes." if off[2] else
                               "Off you came. Lie flat (C) before the next one.")
                else:
                    self._step_off(tr.at(0.0, -5.0))
            else:
                self._step_off(None)
            if role is not None:
                self._step_on(role)
            self.pid = me
        self.pid = me
        self._drive(dt, gs, me)
        if role is not None and role != "driver":
            self._ride(dt, gs, role)
        elif role == "driver":
            p.x, p.y, p.z = tr.x, 0.0, tr.z
            p.crouching = False
        self._body_to()

    def _swapped(self, me):
        return getattr(self, "pid", me) != me           # practising alone: you're in the other cow now

    def _drive(self, dt, gs, me):
        """Where the tractor is: driven here if it's yours to drive, and drawn where the host says if it isn't."""
        c, g, tr = self.c, self.g, self.tr
        wh = gs.get("wh", -1)
        tc = gs.get("tc") or [*PARK, 0.0]
        on = bool(gs.get("on"))
        mine = on and wh >= 0 and (wh == me or c.solo)
        if mine:
            if not tr.active:
                tr.active = True
                tr.place(tc[0], tc[1], tc[2])
                tr.speed, tr.bumps = tc[3], 0
            tr.held_back = gs.get("ph") != "play" or tr.z > OUT_Z + 6.0
            tr.update(dt)
        else:
            tr.active = False
            # somebody else is driving: go by what she says herself, with her own times. (What the host says is hers too,
            # a moment older, and it's no ride at all on the back of something that goes along in jerks)
            says = c.core.peers().get(wh) or {} if on and wh >= 0 else {}
            k = min(1.0, dt * 12)
            if says.get("tc") and says.get("at") is not None:
                if self.glide_of != wh:
                    self.glide, self.glide_of = netproto.Glide(angles=(2,)), wh
                tc, k = self.glide.follow(says["at"], says["tc"][:4], dt), min(1.0, dt * 30)
            far = math.hypot(tc[0] - tr.x, tc[1] - tr.z) > 8.0
            x, z = (tc[0], tc[1]) if far else (tr.x + (tc[0] - tr.x) * k, tr.z + (tc[1] - tr.z) * k)
            tr.place(x, z, tc[2] if far else tr.yaw + ang_diff(tc[2], tr.yaw) * k)
            tr.speed = tc[3]
            if on:
                g.audio.set_loop("tractor", pos=(tr.x, 1.5, tr.z), pitch=0.8 + abs(tr.speed) / MAX_SPEED * 0.5)
                tr.smoke(dt, abs(tr.speed) > 1.0)
            if self.role == "driver":
                if g.controls_enabled():
                    tr.look_about(dt)
                tr.carry_driver(dt)
            for pf in tr.puffs:
                pf.update(dt)
            tr.puffs = [pf for pf in tr.puffs if pf.alive]

    def _report(self):
        tr = self.tr
        return [round(tr.x, 2), round(tr.z, 2), round(tr.yaw % 360, 1), round(tr.speed, 2), tr.bumps, self.smash]

    def send(self):
        out = super().send()
        if self.role == "driver" and self.tr is not None and self.tr.active:
            out["tc"] = self._report()
        return out

    def _ride(self, dt, gs, i):
        """Up on the hay: you go where it goes and turn when it turns, but you look where you like."""
        p, tr = self.g.player, self.tr
        x, y, z = self._spot(i, gs)
        if self.heading is not None:
            p.yaw += ang_diff(tr.yaw, self.heading)
        self.heading = tr.yaw
        want = EYE_DOWN if p.crouching else EYE_UP
        self.eye += (want - self.eye) * min(1.0, dt * 9)
        p.x, p.y, p.z, p.y_vel, p.speed = x, y, z, 0.0, 0.0
        p.vx = p.vz = 0.0
        p.eye = p.cam_y = self.eye
        p.col.x, p.col.z = x, z
        p._apply()
        self.role_t += dt
        if self.g.controls_enabled():
            self.stick_calls()

    def place_others(self, dt, gs):
        c, tr = self.c, self.tr
        if tr is None:
            return
        for pid, r in c.remotes.items():
            role = self._role(gs, pid)
            if role is None:
                continue
            if role == "driver":
                x, z = tr.at(0.0, -0.95)
                y, yaw = 0.78, tr.yaw
            else:
                x, y, z = self._spot(role, gs)
                yaw = tr.yaw + max(-40.0, min(40.0, ang_diff(r.yaw, tr.yaw)))
            r.x, r.y, r.z = x, y, z
            r.model.setPos(x, y, z)
            r.model.setH(-yaw)
        if c.solo and c.core.other:
            o = c.core.other
            role = self._role(gs, 1 - c.active)
            if role is not None:
                x, y, z = self._spot(role, gs) if role != "driver" else (tr.x, 0.0, tr.z)
                o.update(x=x, y=y, z=z, yaw=o.get("yaw", 0.0) if role != "driver" else tr.yaw, spd=0.0)

    def holding(self, gs):
        return self.role is not None

    def busy(self, pid, gs):
        return self._role(gs, pid) is not None

    # ---------------------------------------------------------------- everyone: keys and words
    def action(self, gs):
        p = self.g.player
        if self.tr is None or gs.get("ph") != "play":
            return None
        if self.role is not None:
            return None                         # (E gets you down: it's in the corner, not in your face)
        got = self._reach({"x": p.x, "y": p.y, "z": p.z}, gs.get("wh", -1) == -1)
        if got == WHEEL:
            return WHEEL, "[E] Take the wheel"
        if got == UP and gs.get("on") and -1 in (gs.get("rd") or []):
            return UP, "[E] Climb up on the hay"
        return None

    def key(self, key, gs):
        if gs.get("ph") != "play" or self.tr is None:
            return False
        g = self.g
        if self.role is None:
            if key == "space" and self._shoving(gs):        # a kick, to tell the one at the wheel
                self.call(GO)
                return True
            return False
        if key == "e":
            if self.role == "driver" and abs(self.tr.speed) > 1.4:
                g.ui.toast("Stop first.")
            else:
                self.ask(DOWN)
            return True
        if self.role == "driver":
            if key == "space":
                if not gs.get("on"):
                    self.ask(CLUTCH)
                return True
            return key in ("c", "q", "r")
        if key == "space":
            return True
        if key in CALL_KEYS:
            self.call(CALL_KEYS[key])
            return True
        return False

    def cue(self, gs):
        if gs.get("ph") != "play" or self.tr is None:
            return None
        on, rd = gs.get("on"), gs.get("rd") or []
        v = (gs.get("tc") or [0, 0, 0, 0])[3]
        if self.role == "driver":
            if not on:
                return "Rolling. Space lets the clutch out. Too soon, and it only coughs." if v > 0.2 else \
                    "The battery's flat. She needs a shove from behind."
            if gs.get("db") and all(r == -1 for r in rd):
                return "All you can see is hay. Somebody has to get up on it and look for you."
            if self.down_there(gs):
                return "She's lying flat. Neither of you can see a thing."
            return None
        if self.role is not None:
            if self.role_t < 9.0:
                return "You're her eyes. Stamp with WASD: left, right, go, whoa. Lie flat (C) when Chuck looks round."
            return None
        if gs.get("gt"):
            z = self.g.player.z
            if z < GRID_Z and not self.tr.inside(self.g.player.x, z)[1] > -8.0:
                return "You can't cross the grid on foot. Somebody'll have to back up for you."
            if z > OUT_Z and self._left_behind():
                return "One of you's still in there, and she can't cross the grid. Go back for her."
            return None
        if self._shoving(gs):
            if gs.get("wh", -1) == -1:
                return "Nobody's at the wheel. One of you gets in first."
            if v < CLUTCH_V + 0.1:
                return "Shoving. It's hardly moving." if v < 0.8 else "Shoving. It's rolling, but not fast enough yet."
            return "That'll do it!" if self.c.solo else "That's fast enough! Give it a kick (Space), so she knows."
        return None

    def _shoving(self, gs):
        """Down behind it, where a shove does some good, with the engine still dead."""
        p = self.g.player
        x, z = self.tr.at(0.0, LOAD[1] - 0.75)
        return not gs.get("on") and p.y < 1.0 and math.hypot(p.x - x, p.z - z) < PUSH_R

    def down_there(self, gs):
        """Whether everyone up on the hay's lying flat (the driver feels them drop)."""
        rd = [r for r in (gs.get("rd") or []) if r != -1]
        peers = self.c.core.peers()
        return bool(rd) and all((peers.get(r) or {}).get("crouch") for r in rd)

    def spots(self, gs):
        sg, tr = gs.get("sg", 0), self.tr
        if tr is None:
            return []
        if sg == 0:
            p = self.g.player
            if not (BARN[0] < p.x < BARN[1] and BARN[2] < p.z < BARN[3]):
                return [(BARN[0] - 0.9, 0, 0.7, 1.1, "In by the side door")]
            x, z = tr.at(-2.3, -0.3)
            bx, bz = tr.at(0.0, LOAD[1] - 0.75)
            out = [(bx, 0, bz, 1.2, "Shove")]
            return out if gs.get("wh", -1) != -1 else [(x, 0, z, 1.0, "Take the wheel")] + out
        if sg == 1:
            return [(22.0, 0, BARN[2] - 2.0, 1.4, "Through the doors")]
        if sg == 2:
            x, z = tr.at(0.0, -5.0)
            return [(x, 0, z, 1.1, "Up on the hay")]
        if sg == 3:
            z = min(66.0, max(-14.0, tr.z + 14.0))
            return [(2.4 if z < 22 else 0.0, 0, z, 1.6, "Up the drive")]
        return [(0.0, 0, GATE_Z, 1.6, "Through the gate")]

    def way_out(self):
        # (in front of the tractor, wherever it's stopped)
        tr = self.tr
        return 0.0, max(OUT_Z, tr.z + 1.0) if tr is not None and tr.z > OUT_Z - 8.0 else OUT_Z, 0.0, 1.0

    def past_exit(self, x, z):
        # (while one of you is still inside, the others can go back for her: she can't cross the grid on foot)
        return self.role is None and z > OUT_Z + 2.5 and not self._left_behind()

    def _left_behind(self):
        """Whether any cow but you is still on the farm."""
        me = self.c.my_id()
        return any(pid != me and st.get("z", 99.0) < GRID_Z for pid, st in self.c.core.peers().items())

    # ---------------------------------------------------------------- everyone: draw what the host says
    def smashed(self, name):
        """This copy's just driven through something: open here at once, and the host hears of it."""
        self.smash |= 1 if name == "barn" else 2
        if name == "gate":
            self.g.world.chain.enabled = False

    def show(self, dt, gs):
        c, g, w, tr = self.c, self.g, self.g.world, self.tr
        if tr is None:
            return
        was = self.was
        pos = (tr.x, 1.5, tr.z)
        on = int(bool(gs.get("on")))
        if on and not was["on"]:
            g.audio.play("tractor_start", vol=1.0, pos=pos, rng=70)
            g.audio.loop("tractor", "loop_tractor", vol=0.6, pos=pos, rng=70, group="sfx")
            g.ui.toast("She's running. The doors are straight ahead." if self.role == "driver" else
                       "She's running! Stand clear of the doors.")
        cf = gs.get("cf") or [0, 0]
        if cf[0] > was["cf"][0]:
            g.audio.play("tractor_start", vol=0.6, pitch=0.6, pos=pos, rng=40)
            g.ui.toast("It coughed and stopped. It wasn't going fast enough.")
        if cf[1] > was["cf"][1]:
            g.audio.play("thump", vol=1.0, pos=pos, rng=40)
            g.audio.play("door_creak", vol=0.6, pitch=0.6, pos=pos, rng=40)
            g.ui.toast("Nose against the doors. Let it roll back, and let the clutch out sooner.")
        v = (gs.get("tc") or [0, 0, 0, 0])[3]
        self.eyed_t -= dt
        if not on and abs(v) > 0.1 and self.eyed_t <= 0:
            self.eyed_t = 0.9
            g.audio.play("door_creak", vol=0.25, pitch=0.5 + abs(v) * 0.12, pos=pos, rng=25)
        for i in gs.get("hi") or []:
            if i not in self.down and 0 <= i < len(self.churns):
                self._topple(i)
        nh = gs.get("nh", 0)
        if nh > was["nh"]:
            g.ui.toast({1: "That was one of Chuck's. He heard it.", 2: "And another."}.get(nh, "He'll have none left."))
            if self.role is not None:
                g.player.shake = max(g.player.shake, 0.35)
        db, gt = int(bool(gs.get("db"))), int(bool(gs.get("gt")))
        if db and not was["db"]:
            for k in ("barn_left", "barn_right"):
                w.doors[k].set_open(True)
            if self.role != "driver":
                g.audio.play("gate_smash", vol=1.0, pos=(22.0, 2.0, BARN[2]), rng=80)
                g.audio.play("wood_crack", vol=0.8, pos=(22.0, 2.0, BARN[2]), rng=80)
        if gt and not was["gt"]:
            for k in ("main_left", "main_right"):
                w.doors[k].set_open(True)
            w.chain.enabled = False
            if self.role != "driver":
                g.audio.play("gate_smash", vol=1.0, pos=(0.0, 1.5, GATE_Z), rng=90)
            g.audio.play("chain", vol=0.8, pitch=0.8, pos=(0.0, 1.5, GATE_Z), rng=70)
        self.was = {"on": on, "cf": list(cf), "db": db, "gt": gt, "nh": nh, "of": (gs.get("of") or [0])[0]}
        self.hear_calls(dt, self.role is not None, gs)

    def _topple(self, i):
        """Over goes a churn, away from whatever hit it."""
        self.down.add(i)
        e, col = self.churns[i], self.churn_cols[i]
        g = self.g
        if col in self.c.cols:
            self.c.cols.remove(col)
            g.phys.remove(col)
        x, z = CHURNS[i]
        lx, _ = self.tr.inside(x, z)
        r = math.radians(self.tr.yaw)
        side = 1.0 if lx >= 0 else -1.0
        e.rotation_y = self.tr.yaw + 90.0 * side + random.uniform(-25, 25)
        e.animate_rotation_x(88, duration=0.35)
        e.animate_position((x + math.cos(r) * side * 1.5, 0.3, z - math.sin(r) * side * 1.5), duration=0.45)
        g.audio.play("metal_clang", vol=1.0, pitch=0.7 + 0.1 * (i % 3), pos=(x, 0.5, z), rng=60)
        g.audio.play("crash", vol=0.6, pos=(x, 0.5, z), rng=60)
