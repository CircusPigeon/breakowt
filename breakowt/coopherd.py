"""Co-op: Everybody Out. One night, the whole farm, and everybody in the pasture to get out of it.

There's no order to it. The herd follows whoever's mooing (herdmind.py), so one of you leads while the other one sees to the
gates, or to Chuck. How many get out before the truck comes at dawn is the score, and then it's another night. (The night's also
over if every one of you walks off and leaves the rest.)

There are three ways off the farm: through the south fence (cut it), over the east one (three bales of hay), and out of the main
gate (somebody holds the lever, or drives the tractor through it, and two bales go over the cattle grid). There are only four
bales. Chuck mends whatever they last went out by, and where the hay and the cutters start is different every night.

The host's copy runs the herd, and sends where they all are in a packet of their own (netproto "herd"); every copy draws them
with the farm's own forty-two cows. st["doors"] is which of BUTT_DOORS are open, st["ways"] which ways off the farm are.
"""
from __future__ import annotations

import math
import random

from ursina import Entity, camera, color, scene

from . import herdmind as hm
from . import models, netproto
from .cooplevel import BY_OAK, OwnLevel
from .coopride import Rides
from .cooptractor import DOWN, MAIN_GATE, WHEEL, FarmTractor
from .engine.assets import tex
from .engine.meshbuilder import MeshBuilder
from .engine.shading import FARM_SHADER
from .models import WHITE, cord
from .player import at_the_lips
from .world import BARN, COWSHED, FARM, GATE_PASTURE, GATE_Z, PASTURE, coop_at, in_pond, terrain_y

NIGHT = 720.0               # how long till the truck
# doors a headbutt opens (and shuts): (the door, where it is)
BUTT_DOORS = [("pasture_gate", (GATE_PASTURE[0], (GATE_PASTURE[1] + GATE_PASTURE[2]) / 2), 3.6),
              ("shed_door", (-4.0, -22.0), 3.2),
              ("barn_side", (BARN[0], 0.7), 3.2)]
BUTT_REACH, BUTT_WIDE = 2.6, 65.0       # how far in front of her a headbutt lands, and how far to the side
# the ways off the farm: (what it's called, the middle of the gap, which way is out, half the gap's width)
WAYS = [("the hole in the south fence", (10.0, -78.0), (0.0, -1.0), 1.1),
        ("the steps over the east fence", (80.0, 6.0), (1.0, 0.0), 1.4),
        ("the main gate", (0.0, GATE_Z), (0.0, 1.0), 3.6)]
SOUTH, EAST, NORTH = 0, 1, 2
# just inside each, just outside, and anywhere in between she has to go
THROUGH = [[(10.0, -74.6), (10.0, -81.0)], [(76.6, 6.0), (83.0, 6.0)], [(0.0, 78.6), (0.0, 82.5), (0.0, 89.6)]]
MEND_FROM = [(9.0, -75.6), (76.0, 8.6), (2.2, 78.4)]    # where Chuck stands to mend each of them
MENDED = ["Chuck's mended the south fence.", "Chuck's taken his hay back off the east fence.",
          "Chuck's shut the main gate, and taken his hay back off the grid."]
SNIPS = 4                   # strands of wire
# what's lying about to be picked up: st["things"] is [x, z, who has it, which way it lies] for each
CUTTERS, BALES, HENS = 0, (1, 2, 3, 4), (5, 6, 7, 8)
LYING = -1                  # (who has it: nobody)
LAID = {EAST: -3, NORTH: -4}                    # (... or it's one of the steps there)
GRID_BALES = [(0.0, 81.4, 0.0), (0.0, 83.6, 0.0)]       # across the cattle grid, end to end: x, z, bottom
GRID_HALF = 1.25            # what's left of the grid to fall in starts this far either side of the middle
RAMP = (12.0, 13.7, 87.4, 92.6, 2.3)            # x from and to, z from (the top) and to, and how high it goes: level from there to the fence
LEVER = (32.4, 76.0)        # where you stand to lean on the main gate's lever
LEVER_SECS, LEVER_KEEPS = 1.5, 6.0              # how long till it opens, and how long it stays open after you let go
# where things start, a night's worth each: the cutters (and what to call that), the hay, and which way round Chuck goes
NIGHTS = [dict(cut=(-11.1, -19.7), cut_in="in the tool shed", hay=(39.0, -4.0), hay_by="behind the barn", back=False),
          dict(cut=(13.0, -6.0), cut_in="in the barn, just inside the side door", hay=(58.0, -64.0),
               hay_by="down in the southeast corner", back=True),
          dict(cut=(56.0, 28.6), cut_in="on the farmhouse porch", hay=(-16.0, 58.0), hay_by="over by the drive", back=False)]
SNIP, LAY, THROW, TAKE = 1, 2, 5, 10       # what a cow can ask for (TAKE + which; and cooptractor's two)
HEN_YARD = (-20.0, -4.0, 8.0, 34.0)        # where the hens are to start with (out of their run tonight)
HAT, HAT_SECS = (0, 0.5, 0), 3.4            # where one sits on Chuck's head, and for how long
HEN_FAR, HEN_BUTT = 10.0, 3.5              # how far one goes when she's thrown, and when she's butted
MEND_AFTER, MEND_CALM, MEND_SECS = 6, 9.0, 7.0          # he mends it once this many are out by it, and it's gone quiet
GONE = 34.0                 # this far off the farm, she's out of sight
LEAVING, LEAVE_SECS = 10.0, 10.0                # all of you this far off it for this long, and the night's over
PEN = (-27.0, -35.0)        # where he walks you back to, if he catches you
ROPE_LEN, ROPE_BITS = 2.4, 7
SHOO, SHOO_EVERY = 6.0, 1.6             # how near Chuck has to be to turn one of them round, and how often he does
ROUTE = [(3.0, -40.0), (24.0, -58.0), (48.0, -60.0), (48.0, -28.0), (30.0, -20.0), (3.0, -15.0), (0.0, 10.0), (3.0, 40.0),
         (3.0, 62.0, 2.5, 0.0), (20.0, 48.0), (38.0, 24.0), (52.0, 22.0, 2.0, 180.0), (40.0, 18.0), (14.0, -14.0)]


class Ground:
    """The farm, as far as a cow in the herd's concerned (herdmind.Herd's w)."""

    def __init__(self, g, ways=lambda: 0):
        self.ph, self.w = g.phys, g.world
        self.ways = ways                # which ways out are open, a bit each

    def up(self, x, z):
        """How high she'd be standing there: on the hay, if it's there (nothing else on the farm's for climbing)."""
        if not (abs(x - 79.0) < 4.0 and abs(z - 6.0) < 4.0 or abs(x) < 2.0 and 79.0 < z < 86.0):
            return 0.0
        if 79.8 <= x < 81.0 and abs(z - 6.0) < 1.4 and self.ways() >> EAST & 1:
            return 1.8                  # (over the fence: she's in the air till she's past it)
        return self.ph.ground(x, z, 2.0, 0.0)[0]

    def move(self, x, z, dx, dz):
        return self.ph.move(x, z, dx, dz, 0.6, self.up(x, z), 1.5, include_dynamic=False, climb=1.0, swept=False)

    def clear(self, ax, az, bx, bz):
        east = max(ax, bx) > 74.0 and min(abs(az - 6.0), abs(bz - 6.0)) < 9.0
        north = max(az, bz) > 77.0 and min(abs(ax), abs(bx)) < 9.0
        if not east and not north:
            return self.w._segment_clear((ax, 0, az), (bx, 0, bz), 0.6)
        ex, ez = (0.8, 0.0) if east else (0.0, 0.8)     # (the way you'd step up onto it)
        n = max(1, int(math.hypot(bx - ax, bz - az) / 0.4))
        for k in range(n + 1):
            x, z = ax + (bx - ax) * k / n, az + (bz - az) * k / n
            if self.ph.blocked_at(x, z, 0.6, max(self.up(x - ex, z - ez), self.up(x, z), self.up(x + ex, z + ez)) + 0.1, 1.7):
                return False
        return True

    def path(self, ax, az, bx, bz):
        if off_farm(ax, az) == off_farm(bx, bz):
            return self._round(ax, az, bx, bz)
        # from one side of the fence to the other, there's only the ways out that are open: the shortest way by one of them
        best = None
        for i, thro in enumerate(THROUGH):
            if not self.ways() >> i & 1:
                continue
            thro = list(thro)
            if off_farm(ax, az):
                thro.reverse()
            to = self._round(ax, az, *thro[0]) or ([thro[0]] if self.clear(ax, az, *thro[0]) else [])
            if not to:
                continue
            on = [(bx, bz)] if self.clear(*thro[-1], bx, bz) else self._round(*thro[-1], bx, bz) or [(bx, bz)]
            way = to + ([thro[0]] if math.dist(to[-1], thro[0]) > 0.5 else []) + thro[1:] + on
            far = sum(math.dist(p, q) for p, q in zip([(ax, az)] + way, way))
            if best is None or far < best[0]:
                best = far, way
        return best[1] if best else []

    def _round(self, ax, az, bx, bz):
        return [(q[0], q[2]) for q in self.w.find_path((ax, 0, az), (bx, 0, bz), check_legs=True)]


def _flat(at):
    return at[0], 0, at[1]


def _off(x, z):
    """How far off the farm that is (less than nothing: on it)."""
    return max(PASTURE[0] - x, x - 80.0, -78.0 - z, z - 86.0)


def off_farm(x, z):
    return not (FARM[0] < x < FARM[1] and FARM[2] < z < FARM[3])


def in_front(x, z, yaw, tx, tz, reach=BUTT_REACH, wide=BUTT_WIDE):
    """Whether a headbutt from there, facing that way, lands on something at (tx, tz)."""
    dx, dz = tx - x, tz - z
    d = math.hypot(dx, dz)
    return d < reach and (d < 0.6 or abs(hm.turn(math.degrees(math.atan2(dx, dz)), yaw)) < wide)


ROPE_COLOR = (1.0, 0.92, 0.66, 1)
KNOT = (1.12, 1.15)         # where it's tied, under her chin: how far in front of her middle, and how high


def _bit_of_rope():
    """A metre of it, along z."""
    from .coop import _ent
    mb = MeshBuilder()
    cord(mb, (0, 0, 0), (0, 0, 1), 0.06, ROPE_COLOR)
    return _ent(mb)


def _noose():
    """Round a cow's neck (models.CowModel's, as Moogenes' lamp cord goes), at her own origin."""
    from .coop import _ent
    mb = MeshBuilder()
    for s in (-1, 1):
        cord(mb, (0, 1.58, 0.84), (s * 0.25, 1.5, 0.84), 0.06, ROPE_COLOR)
        cord(mb, (s * 0.25, 1.5, 0.84), (s * 0.25, 1.2, 1.06), 0.06, ROPE_COLOR)
        cord(mb, (s * 0.25, 1.2, 1.06), (0, KNOT[1], KNOT[0]), 0.06, ROPE_COLOR)
    mb.box((0, KNOT[1], KNOT[0]), (0.11, 0.11, 0.11), color=ROPE_COLOR, uv_rect=WHITE)
    return _ent(mb)


def in_pasture(x, z):
    return PASTURE[0] <= x <= PASTURE[1] and PASTURE[2] <= z <= PASTURE[3]


def _slots(i):
    """Where the bales go on that way out, in the order they're laid."""
    from .coop import L2_STEPS
    return L2_STEPS if i == EAST else GRID_BALES


def _wants_hay(x, z, laid, more=0.0):
    """Which of them a bale would go on, put down from there: one that hasn't got all it wants. laid: how many on each."""
    if laid[0] < len(_slots(EAST)) and math.hypot(x - 78.4, z - 6.0) < 3.8 + more:
        return EAST
    if laid[1] < len(GRID_BALES) and abs(x) < 3.2 + more and 76.6 - more < z < 81.4:
        return NORTH
    return None


class HerdLevel(OwnLevel):
    DATA = dict(
        key="herd", name="Everybody Out", sub="They follow whoever's mooing",
        sky="night", spawn=(-31.0, -37.0, 90.0), friend=BY_OAK,
        plan="Everybody's in the pasture and the truck comes at dawn. The herd follows whoever's mooing. Find ways off the farm, "
             "and get as many of them out as you can. Chuck will mend whatever you used last. He can't leave a squawking hen "
             "alone, and a cow standing on another cow can jump a fence.",
        places=[(-18.0, -35.0, "Pasture gate"), (-8.0, -22.0, "Tool shed"), (10.0, -78.0, "South fence"),
                (79.0, 6.0, "Broken fence"), (0.0, 80.0, "Cattle grid"), (32.4, 76.0, "Gate lever"), (22.0, 2.0, "Tractor")],
        line=["The truck's coming at dawn, and this time it's for all of us. So I think all of us should go.",
              "Moo, and they'll follow you. They won't ask where. I've always found that worrying, but tonight it's handy.",
              "The gate's only latched. Put your head to it."],
        ask=["Say you can get forty of them out, or go back for the last two and lose ten. What do you do?",
             "Now say I'm one of the two."],
        hints=[["The pasture gate's only latched. Put your head down and butt it (left click).",
                "Then moo (M), and whoever hears you comes along."],
               "The south fence is only wire, the east one's broken, and nobody's sitting on the main gate.",
               "They're following whoever mooed last. Lead them out, then come back for the rest."])
    MUSIC = "music_night"
    # out in the dark northwest, behind the plant, and round the back of the barn: none of them on the way to anything
    CLOVERS = [(-62.0, 50.0), (66.0, -20.0), (18.0, 28.0)]
    RUN_REACH = 18.0
    HERD = "whole"              # (coop._herd_place asks herd_spots, and leaves moving them to herd_draw)
    LINES = {"shoo": "Get back in there! Go on!",
             "herd_out": "Who let you lot out?",
             "hen_face": "Get it off! Get it OFF!",
             "rope_on": "Gotcha. Come on. Home.",
             "rope_1": "I had my boots off. I had my boots OFF.",
             "rope_2": "The other cows just stand there. You ever think of tryin' that?",
             "rope_3": "Don't look at me like that. You did this.",
             "rope_4": "Forty years I've been doin' this, and never once did a cow say sorry.",
             "rope_home": "There. And that gate STAYS shut.",
             "rope_lost": "Hey! That's my good rope!",
             "mend_go": "How'd they get out THERE?",
             "mend_done": "That'll hold. That'll hold till mornin', anyway.", **FarmTractor.LINES}
    ROPE = True
    AGAIN = 13.0

    def __init__(self, c, lv):
        super().__init__(c, lv)
        self.herd = None                            # (the host's) herdmind.Herd
        self.moos, self.who = {}, None
        self.shoo_t = 0.0
        self.raw, self.glides, self.rows = None, [], []         # (a guest's) the last packet, and where to draw each of them
        self.cutters = self.cutters_fp = None
        self.was = {}
        self.moan_t, self.moans = 0.0, 0            # (the host's) when he next grumbles, and what about
        self.ground = Ground(self.g, self._ways)
        self.noose, self.bales, self.bale_fp = None, [], None
        self.hens, self.hen_fp, self.flying = [], None, []
        self.dawn = None                            # while the ending's on: where they all are in that
        self.gaps, self.steps = {}, [0, 0]          # each way out that's open on this screen, and how many bales are on it
        self.night = NIGHTS[0]                      # (the host's) where things started
        self.next = None                            # ... and which it is next time (the checks say; otherwise it's any other one)
        self.lever = None
        self.tractor, self.rides = FarmTractor(self), Rides(c)
        self.bits, self.tow, self.towed = [], [], -1            # the rope as it's drawn, and the way he's walked her

    # ---------------------------------------------------------------- the host's rules
    def host_start(self):
        c, st = self.c, self.c.st
        self.night = NIGHTS[self.next] if self.next is not None else random.choice([q for q in NIGHTS if q is not self.night])
        st["doors"], st["ways"] = 0, 0
        st["things"] = self._at_first()
        st["snip"], st["laid"], st["left"] = 0, {EAST: [], NORTH: []}, NIGHT        # (laid: which bales, in order)
        st["by"], st["last"], st["quiet"], st["mend"], st["mend_t"] = [0] * len(WAYS), -1, 0.0, -1, 0.0
        st["going"] = 0.0
        st["mends"], st["lean"], st["open"] = [0, 0], 0.0, 0.0  # (how many times he's mended one, and which; the gate's lever)
        self.tractor.start(st)
        self.herd = hm.Herd(self.herd_spots(), self.ground)
        self.moos, self.who, self.shoo_t = {}, None, 0.0
        st["rope"], st["shut"] = -1, 0      # who he's got; and whether he means to shut the gate when he's out of the pen
        c.chuck.start_patrol(ROUTE[::-1] if self.night["back"] else ROUTE, night=True, torch=True)

    def herd_spots(self):
        """Where they all start: about the pasture, off the ways you'd walk. The same on every machine."""
        rnd, spots = random.Random(4906), []
        x0, x1, z0, z1 = PASTURE
        sx, sz, _ = self.DATA["spawn"]
        for _ in range(4000):
            if len(spots) == len(self.g.herd):
                break
            x, z = rnd.uniform(x0 + 3, x1 - 4), rnd.uniform(z0 + 3, z1 - 4)
            if in_pond(x, z, 2.0) or (COWSHED[0] - 3 < x < COWSHED[1] + 3 and z > COWSHED[2] - 3):
                continue
            if math.hypot(x - sx, z - sz) < 7.0 or math.hypot(x + 18.0, z + 35.0) < 9.0 or \
                    math.hypot(x - BY_OAK[0], z - BY_OAK[1]) < 5.0:
                continue
            if any(math.hypot(x - s[0], z - s[1]) < 2.8 for s in spots) or self.g.phys.blocked_at(x, z, 1.1):
                continue
            spots.append((x, z, rnd.uniform(0, 360), rnd.random() < 0.3))
        return spots

    def _at_first(self):
        """Where everything is to start with."""
        for s in self.c.bale_cols:              # (last time's, if it's being started over)
            if s is not None:
                s.enabled = False
        out = [[*self.night["cut"], LYING, 0.0]]
        for _ in BALES:
            out.append(self._hay_spot(out))
        x0, x1, z0, z1 = HEN_YARD
        while len(out) <= HENS[-1]:
            x, z = random.uniform(x0, x1), random.uniform(z0, z1)
            if not self.g.phys.blocked_at(x, z, 0.9) and all(math.hypot(x - t[0], z - t[1]) > 2.5 for t in out):
                out.append([round(x, 2), round(z, 2), LYING, round(random.uniform(0, 360), 1)])
        return out

    def _ways(self):
        return self.c.st.get("ways", 0) if self.c.host and self.c.st else self.was["wy"]

    def _hay_spot(self, others):
        """Somewhere for a bale to lie, where he keeps the hay tonight, clear of the others."""
        rnd, best = random.Random(77 + len(others)), None
        for _ in range(400):
            x, z = self.night["hay"][0] + rnd.uniform(-5.0, 5.0), self.night["hay"][1] + rnd.uniform(-6.0, 6.0)
            room = min(math.hypot(x - t[0], z - t[1]) for t in others)
            if not self.g.phys.blocked_at(x, z, 1.5) and (best is None or room > best[0]):
                best = room, [round(x, 2), round(z, 2), LYING, round(rnd.uniform(0, 180), 1)]
                if room > 3.0:
                    break
        return best[1]

    def _hear_moos(self, players):
        """Anyone who's mooed since the last frame: the herd comes to her."""
        c = self.c
        now = {pid: s.get("moo", 0) for pid, s in c.core.peers().items()}
        now[c.my_id()] = c.moo_n
        same = self.who == c.my_id()            # (practising alone, X changes which cow the counts belong to)
        self.who = c.my_id()
        for pid, n in now.items():
            if same and pid in self.moos and n > self.moos[pid] and pid in players:
                self.herd.moo(pid, players[pid]["x"], players[pid]["z"])
        self.moos = now

    def host(self, dt, players, n, need):
        c, st, h = self.c, self.c.st, self.herd
        play = c.phase == "play"
        for t in st["things"]:
            if t[2] >= 0:
                p = players.get(t[2])
                if p is None:
                    t[2] = LYING
                else:
                    t[0], t[1] = p["x"], p["z"]
        if play:
            st["left"] = max(0.0, st["left"] - dt)
            self._hear_moos(players)
            h.step(dt, {pid: (p["x"], p["z"]) for pid, p in players.items()}, self._up())
            self.tractor.host(dt, players)
            self._main_gate(dt, players)
            self._leaving()
            self._rope(dt, players)
            self._chuck_and_them(dt)
            self._mend(dt)
        c.core.set_herd(hm.pack(h.cows), netproto.ms(c.t))
        out, left = h.out(), int(st["left"])
        gone = play and out and all(_off(p["x"], p["z"]) > LEAVING for p in players.values())
        st["going"] = st["going"] + dt if gone else 0.0
        steps = [("Butt the pasture gate open", bool(st["doors"] & 1) or out > 0),
                 ("Find a way off the farm: south through the wire, east over the broken fence, or north by the main gate",
                  bool(st["ways"])),
                 (f"Moo, and lead them out ({out}/{len(h.cows)})", False)]
        ob = c._objective("Get the whole herd off the farm", steps, info=[f"{left // 60}:{left % 60:02d} till the truck comes"])
        return ob, out == len(h.cows) or st["left"] <= 0 or st["going"] > LEAVE_SECS

    def _main_gate(self, dt, players):
        """It's open while somebody leans on the lever, and for a little after; or for good, once the tractor's been through it."""
        c, st = self.c, self.c.st
        on = any(math.hypot(p["x"] - LEVER[0], p["z"] - LEVER[1]) < 1.9 and p.get("y", 0.0) < 1.0 for p in players.values())
        st["lean"] = st["lean"] + dt if on else 0.0
        if st["lean"] > LEVER_SECS:
            st["open"] = LEVER_KEEPS
        elif st["open"] > 0:
            st["open"] = max(0.0, st["open"] - dt)
            if st["open"] < 0.5:                # (it doesn't shut on anybody)
                who = [(p["x"], p["z"]) for p in players.values()] + [(q.x, q.z) for q in self.herd.cows] + [(c.chuck.x, c.chuck.z)]
                if any(abs(x) < 4.8 and abs(z - GATE_Z) < 1.6 for x, z in who):
                    st["open"] = 0.5
        is_open = st["open"] > 0 or bool(st["broke"] & MAIN_GATE)
        laid = st["laid"][NORTH]
        if laid and st["driver"] >= 0:           # the tractor doesn't stop for hay
            x, z, yaw, _ = st["tc"]
            if abs(x) < 3.5 and 77.0 < z < 88.0:
                self._unlay(NORTH, [(-3.4, 77.6), (3.4, 77.6)])
        st["ways"] = st["ways"] & ~(1 << NORTH) | (is_open and len(laid) == len(GRID_BALES)) << NORTH
        st["main"] = int(is_open)

    def _unlay(self, i, spots=None):
        """The bales on way i come off it: to there, or back to where he keeps the hay."""
        st = self.c.st
        for n, k in enumerate(st["laid"][i]):
            st["things"][k] = [*spots[n], LYING, 90.0] if spots else \
                self._hay_spot([t for j, t in enumerate(st["things"]) if j != k])
        st["laid"][i] = []
        st["ways"] &= ~(1 << i)

    def _leaving(self):
        """Anyone who's gone out through a gap keeps going."""
        for i, (_, (x, z), (ox, oz), half) in enumerate(WAYS):
            if not self.c.st["ways"] >> i & 1:
                continue
            for cow in self.herd.cows:
                past = (cow.x - x) * ox + (cow.z - z) * oz
                side = abs((cow.x - x) * oz - (cow.z - z) * ox)
                if cow.state != hm.OUT and past > 1.4 and side < half + 4.0:
                    a = (cow.i % 9 - 4) * 0.09              # (fanning out over the hill, not in a line)
                    ux, uz = ox * math.cos(a) - oz * math.sin(a), ox * math.sin(a) + oz * math.cos(a)
                    self.herd.send_out(cow, [(cow.x + ux * GONE * 1.3, cow.z + uz * GONE * 1.3)])
                    st = self.c.st
                    st["by"][i], st["last"], st["quiet"] = st["by"][i] + 1, i, 0.0

    def _mend(self, dt):
        """He finds the way the last lot went, and he mends it: so you've to find another, or keep him off it."""
        c, st, ch = self.c, self.c.st, self.c.chuck
        st["quiet"] += dt
        i = st["mend"]
        if i < 0:
            i = st["last"]
            up = i >= 0 and bool(st["laid"][NORTH] if i == NORTH else st["ways"] >> i & 1)
            if up and st["by"][i] >= MEND_AFTER and st["quiet"] > MEND_CALM and \
                    ch.mode in ("patrol", "return"):
                st["mend"], st["mend_t"] = i, 0.0
                ch.errand((MEND_FROM[i][0], 0.0, MEND_FROM[i][1]), 3.0)
                c._chuck_line("mend_go", (ch.x, 0.0, ch.z))
            return
        if ch.mode != "errand":
            st["mend"], st["quiet"] = -1, 0.0           # (he's seen somebody, or he's flat on his face)
            return
        if ch.path:
            return
        x, z = WAYS[i][1]
        ch.yaw = math.degrees(math.atan2(x - ch.x, z - ch.z))
        st["mend_t"] += dt
        if st["mend_t"] < MEND_SECS:
            return
        st["mend"], st["by"][i], st["last"], st["mends"] = -1, 0, -1, [st["mends"][0] + 1, i]
        if i == SOUTH:
            st["snip"] = 0
            st["ways"] &= ~(1 << SOUTH)
        else:
            self._unlay(i)                              # he's taken his hay back
        if i == NORTH:
            st["broke"], st["open"], st["fixed_t"] = st["broke"] & ~MAIN_GATE, 0.0, 2.0
        c._chuck_line("mend_done", (ch.x, 0.0, ch.z))
        ch.end_errand()

    def _up(self):
        """Who's on somebody's back, or up in the air: nobody on the ground steps out of the way of her."""
        return [pid for pid, p in self.c._last_players.items() if p.get("y", 0.0) > 0.6]

    def _chuck_and_them(self, dt):
        """Any of them he finds out in the yard, he turns round; and nobody stays put when he comes running through."""
        c, ch, h = self.c, self.c.chuck, self.herd
        self.shoo_t = max(0.0, self.shoo_t - dt)
        if ch.mode in ("off", "errand", "lead", "down") or ch.wipe > 0:
            return
        loose = sorted((math.hypot(cow.x - ch.x, cow.z - ch.z), cow.i) for cow in h.cows
                       if cow.state not in (hm.OUT, hm.HOME, hm.BOLT) and not in_pasture(cow.x, cow.z))
        if not loose or loose[0][0] > SHOO:
            return
        if ch.mode == "chase":
            h.scare(ch.x, ch.z, 3.0)
        elif self.shoo_t <= 0:
            self.shoo_t = SHOO_EVERY
            if h.send_home(h.cows[loose[0][1]], -30.0, -35.0):
                c._chuck_line("shoo", (ch.x, 0.0, ch.z))

    # ---- caught
    def caught(self, pid, p):
        c, st = self.c, self.c.st
        for t in st["things"]:
            if t[2] == pid:
                t[2] = LYING                    # (she drops it there)
        self.tractor.caught(pid)
        st["rope"], st["shut"] = pid, 0
        self.moan_t, self.moans = 5.0, 0
        c.chuck.lead(pid, PEN)
        c._chuck_line("rope_on", (c.chuck.x, 0.0, c.chuck.z))

    def _let_go(self, line=None):
        """She's off the rope, and he'll need a moment before he's after her again."""
        c, st = self.c, self.c.st
        c.invuln[st["rope"]] = 4.0
        st["rope"] = -1
        if line:
            c._chuck_line(line, (c.chuck.x, 0.0, c.chuck.z))

    def _rope(self, dt, players):
        """Walking her home. He's down, or he's gone to see what that noise was? Then she's loose."""
        c, st, ch = self.c, self.c.st, self.c.chuck
        gx, gz = BUTT_DOORS[0][1]
        if st["rope"] >= 0:
            if st["rope"] not in players:
                st["rope"] = -1
                if ch.mode == "lead":
                    ch._go_home()
                return
            if ch.mode != "lead":
                self._let_go(None if ch.mode == "down" else "rope_lost")
                return
            if math.hypot(ch.x - gx, ch.z - gz) < 4.5:
                st["doors"] |= 1                # (his other hand's for the gate)
            if math.hypot(ch.x - PEN[0], ch.z - PEN[1]) < 1.6:
                self._let_go("rope_home")
                st["shut"] = 1
                ch._go_home()
                return
            self.moan_t -= dt
            if self.moan_t <= 0:
                self.moan_t, self.moans = 7.0, self.moans + 1
                c._chuck_line(f"rope_{(self.moans - 1) % 4 + 1}", (ch.x, 0.0, ch.z))
        elif st["shut"]:
            if ch.mode in ("chase", "down", "investigate"):
                st["shut"] = 0                  # it's gone right out of his head
            elif ch.x > gx + 2.2:
                st["shut"], st["doors"] = 0, st["doors"] & ~1

    def butted(self, pid, x, z, yaw, charge):
        """Host: she's put her head down and butted whatever's in front of her. True if it was something."""
        st, h, hit = self.c.st, self.herd, False
        held = (getattr(self.c, "_last_players", None) or {}).get(st["rope"]) if st["rope"] not in (-1, pid) else None
        if held is not None and in_front(x, z, yaw, held["x"], held["z"]):
            self._let_go("rope_lost")
            ch = self.c.chuck
            ch.mode, ch.look_t, ch.path, ch.marker = "look", 1.6, [], "?"
            return True
        for cow in h.cows:
            if in_front(x, z, yaw, cow.x, cow.z):
                hit = h.bolt(cow, math.radians(yaw), 2.2 if charge else 1.4, spread=2 if charge else 1) or hit
        for k in HENS:
            t = st["things"][k]
            if t[2] == LYING and in_front(x, z, yaw, t[0], t[1]):
                hit = self._send_hen(k, t[0], t[1], yaw, HEN_BUTT) or hit
        if hit:
            return True
        for i, (_, (dx, dz), reach) in enumerate(BUTT_DOORS):
            if in_front(x, z, yaw, dx, dz, reach):
                st["doors"] ^= 1 << i
                return True
        return False

    def _send_hen(self, k, x, z, yaw, far):
        """Host: a hen through the air from there, that way, as far as the first wall, or Chuck. He can't leave one squawking."""
        c, ch = self.c, self.c.chuck
        s, n = math.sin(math.radians(yaw)), math.cos(math.radians(yaw))
        t = self.g.phys.raycast((x, 1.2, z), (x + s * far, 1.2, z + n * far), sight_only=False, ignore=(self.g.player.col,))
        far = far if t is None else max(0.0, far * t - 0.6)
        on = (ch.x - x) * s + (ch.z - z) * n
        hit = ch.mode not in ("off", "down") and 0.0 < on < far + 0.8 and abs((ch.x - x) * n - (ch.z - z) * s) < 0.9
        if hit:
            far = max(0.0, on - 0.7)
        self.c.st["things"][k] = [round(x + s * far, 2), round(z + n * far, 2), LYING, round(yaw % 360.0, 1)]
        if hit:
            if ch.mode == "lead":
                self._let_go()
            ch.splat()
            c._chuck_line("hen_face", (ch.x, 0.0, ch.z))
        else:
            from .coop import HEN_REACH
            c._distract((x + s * far, 0.0, z + n * far), HEN_REACH, "hen")
        return True

    def noise(self, x, z, kind):
        """Host: a bang. Cows don't like them."""
        if self.herd is not None and kind in ("crash", "glass", "thrown"):
            self.herd.scare(x, z, 7.0 if kind == "crash" else 4.5)

    def asked(self, pid, code, p):
        st = self.c.st
        things = st["things"]
        mine = next((k for k, t in enumerate(things) if t[2] == pid), None)
        k = code - TAKE
        if mine is None and 0 <= k < len(things):
            if things[k][2] == LYING and math.hypot(p["x"] - things[k][0], p["z"] - things[k][1]) < 3.6:
                things[k][2] = pid
        elif code in (WHEEL, DOWN):
            if mine is None:
                self.tractor.asked(pid, code, p)
        elif code == THROW and mine in HENS:
            self._send_hen(mine, p["x"], p["z"], p.get("yaw", 0.0), HEN_FAR)
        elif code == LAY and mine in BALES:
            self._lay(mine, p["x"], p["z"])
        elif code == SNIP and mine == CUTTERS and st["snip"] < SNIPS:
            x, z = WAYS[SOUTH][1]
            if math.hypot(p["x"] - x, p["z"] - z) < 4.8:
                st["snip"] += 1
                if st["snip"] == SNIPS:
                    st["ways"] |= 1 << SOUTH

    def _lay(self, k, x, z):
        """Bale k, onto the steps in the east or the grid in the north, if that's where she is and they want another."""
        st = self.c.st
        i = _wants_hay(x, z, [len(st["laid"][EAST]), len(st["laid"][NORTH])], 1.0)
        if i is None:
            return False
        st["things"][k] = [*_slots(i)[len(st["laid"][i])][:2], LAID[i], 0.0]
        st["laid"][i].append(k)
        if i == EAST and len(st["laid"][i]) == len(_slots(i)):
            st["ways"] |= 1 << EAST
        return True

    def carries(self, pid, gs):
        return self._mine(pid, gs) is not None

    @staticmethod
    def _things(gs):
        th = gs.get("th")
        return th if isinstance(th, list) and all(isinstance(t, list) and len(t) == 4 for t in th) else []

    def _mine(self, pid, gs):
        """Which of the things she's carrying, or None."""
        return next((k for k, t in enumerate(self._things(gs)) if t[2] == pid), None)

    def slow(self, gs):
        return self._mine(self.c.my_id(), gs) in BALES

    def put_down(self, pid, x, z):
        for k, t in enumerate(self.c.st["things"]):
            if t[2] == pid and not (k in BALES and self._lay(k, x, z)):
                t[:] = [x, z, LYING, t[3]]

    def block(self):
        st = self.c.st
        return {"db": st["doors"], "wy": st["ways"], "th": [[round(t[0], 1), round(t[1], 1), t[2], t[3]] for t in st["things"]],
                "ld": [len(st["laid"][EAST]), len(st["laid"][NORTH])], "sp": st["snip"], "rp": st["rope"], "mn": list(st["mends"]),
                "mg": st.get("main", 0), "ho": self.herd.out() if self.herd else 0, "hn": len(self.g.herd),
                "go": math.ceil(LEAVE_SECS - st["going"]) if st["going"] > 0 else 0, **self.tractor.block()}

    # ---------------------------------------------------------------- everyone
    def build(self):
        from . import coop
        self.cutters, self.cutters_fp = coop.make_cutters(), coop.make_cutters()
        at_the_lips(self.cutters_fp, (10, 16, 78), 0.62, 0.2)
        self.cutters_fp.enabled = False
        self.bits, self.noose = [_bit_of_rope() for _ in range(ROPE_BITS)], _noose()
        self.bales, self.bale_fp = [coop.make_bale() for _ in BALES], coop.make_bale()
        at_the_lips(self.bale_fp, (6, 90, 0), 0.4, 0.12)
        self.bale_fp.enabled = False
        self.hen_fp = models.RoosterModel()
        self.hens, white = self.g.hens[:len(HENS)], color.rgba(1, 1, 0.95, 1)
        for e in self.hen_fp.rig.children + self.hen_fp.head.children:
            e.color = white
        at_the_lips(self.hen_fp, (0, 90, 0), 0.42, 0.13)
        self.hen_fp.enabled = False
        for h in self.hens:
            h.led, h.path, h.daze = True, [], 0.0
        self.flying = [None] * len(HENS)            # each hen in the air: [seconds in, how long it takes, from x, y, z, whether it's Chuck's face she's headed for]
        self.hat_t = [0.0] * len(HENS)              # (and how long she's still got on his head)
        self.c.ents.append(self.hen_fp)
        self.gaps, self.steps, self.dawn = {}, [0, 0], None
        self.lever = coop.make_lever(34.0, 76.0)
        self.c.cols.append(self.g.phys.add_box_c(34.0, 76.0, 0.5, 0.35, 0.0, 1.0))
        self.c.ents.append(self.lever)
        self.tractor.build()
        self.rides.destroy()
        self.rides = Rides(self.c)
        self._ramp()
        self.c.bale_cols = [None] * len(BALES)
        self.c.ents += [self.cutters, self.cutters_fp, self.noose, self.bale_fp] + self.bits + self.bales
        self.tow, self.towed = [], -1
        self.raw, self.rows = None, []
        self.glides = [netproto.Glide(angles=(2,)) for _ in self.g.herd]
        self.was = {"db": 0, "wy": 0, "sp": 0, "mg": 0, "mn": None, "who": [LYING] * (1 + len(BALES) + len(HENS)), "hens": None}

    def _ramp(self):
        """Where the trucks unload, outside the north fence: up it and over is the way back in, if you've got out and there's
        nobody to get you home."""
        x0, x1, z0, z1, up = RAMP
        c, ph = self.c, self.g.phys
        mb, n, w = MeshBuilder(), 9, x1 - x0
        slope, long = math.degrees(math.atan2(up, z1 - z0)), math.hypot(up, z1 - z0)
        mx, mz = (x0 + x1) / 2, (z0 + z1) / 2
        plain = (0.72, 0.6, 0.45, 1)
        for i in range(n):                      # planks across, with a gap you can see through
            k = (i + 0.5) / n
            mb.box((mx, up * (1 - k) - 0.05, z0 + (z1 - z0) * k), (w, 0.07, long / n - 0.04), rot=(slope, 0, 0), color=plain)
        for k in range(2):
            mb.box((mx, up - 0.05, z0 - 0.26 - 0.5 * k), (w, 0.07, 0.46), color=plain)
        for x in (x0 + 0.06, x1 - 0.06):
            for h in (-0.16, 0.55, 0.95):
                mb.box((x, up + h, z0 - 0.5), (0.09, 0.14, 1.05), color=plain)
            mb.box((x + (0.07 if x > mx else -0.07), (up + 1.05) / 2, z0 - 1.0), (0.12, up + 1.05, 0.12), color=plain)
            for h in (-0.16, 0.55, 0.95):
                mb.box((x, up / 2 + h, mz), (0.09, 0.14, long), rot=(slope, 0, 0), color=plain)
            for k in (0.02, 0.34, 0.66, 0.97):
                top = up * (1 - k) + 1.05
                mb.box((x + (0.07 if x > mx else -0.07), top / 2, z0 + (z1 - z0) * k), (0.12, top, 0.12), color=plain)
            c.cols.append(ph.add_box(x - 0.1, x + 0.1, z0 - 1.05, z1, 0.0, up + 1.0, sight=False))
        e = Entity(model=mb.build(solid_rect=WHITE), texture=tex("wood"), shader=FARM_SHADER)
        c.ents.append(e)
        c.floors.append(ph.add_floor(x0, x1, z0, z1, up, 0.0, "z", surface="wood"))
        c.floors.append(ph.add_floor(x0, x1, z0 - 1.9, z0, up, surface="wood"))

    def clear(self):
        super().clear()
        self.tractor.clear()
        self.rides.destroy()
        for h in self.hens:                     # (back in their run)
            h.led, h.x, h.z = False, *coop_at(random.uniform(38, 46), random.uniform(-40, -34))
            h.model.scale, h.model.rotation, h.model.rig.rotation, h.model.enabled = 0.75, (0, h.yaw, 0), (0, 0, 0), True
        self.hens, self.hen_fp = [], None
        if self.c.solo and self.c.core.other:
            self.c.core.other.pop("on", None)
        for name, _, _ in BUTT_DOORS:
            d = self.g.world.doors[name]
            if d.is_open:
                d.set_open(False, instant=True)
        self.g.world.set_wire_patch(False)
        for h in self.g.herd:
            h.y, h.col.r = 0.0, 0.85
        self.c.core.set_herd(None)
        self.cutters = self.cutters_fp = None       # (not the herd: a restart's made the new one before this clears up)
        self.bits, self.noose, self.bales, self.bale_fp, self.gaps = [], None, [], None, {}

    def herd_draw(self, dt):
        """All of them, where the host has them."""
        if self.c.host:
            if self.herd is None:
                return
            rows = [(cow.x, cow.z, cow.yaw, cow.state | (8 if cow.lie else 0), cow.speed) for cow in self.herd.cows]
        else:
            rows = self._from_the_host(dt)
        rows = self.dawn or rows
        cam = camera.world_position
        for h, (x, z, yaw, f, spd) in zip(self.g.herd, rows):
            away = f & 7 == hm.OUT
            off = max(_off(x, z), 0.0)
            on = off < GONE or self.dawn is not None and away
            if h.model.enabled != on:
                h.model.enabled = on
            h.col.enabled = on and not away
            h.col.r = 0.6                   # (you can squeeze between them)
            h.x, h.z, h.yaw = x, z, yaw
            h.y += (max(terrain_y(x, z) if off > 0 else 0.0, self.ground.up(x, z)) - h.y) * min(1.0, dt * 9.0)
            h._apply()
            h.speak(dt)
            if not on:
                continue
            m, d = h.model, math.hypot(cam.x - x, cam.z - z)
            m.lying_target = 1.0 if f & 8 else 0.0
            h._use_far_model(d > h.lod_dist and m.lying < 0.02 and not f & 8)
            if not h.lod_far and d < 80.0:
                m.animate(dt, spd, None, world_yaw=yaw)

    def _from_the_host(self, dt):
        core = self.c.core
        if core.herd is not None and core.herd is not self.raw:
            got = hm.unpack(core.herd, len(self.g.herd))
            if got is not None:
                self.raw, self.rows = core.herd, got
        out = []
        for h, gl, (x, z, yaw, f) in zip(self.g.herd, self.glides, self.rows):
            at = gl.follow(core.herd_at, (x, z, yaw), dt) or (x, z, yaw)
            v = math.hypot(at[0] - h.x, at[1] - h.z) / max(dt, 1e-3)
            out.append((at[0], at[1], at[2], f, v if v < 15.0 else 0.0))
        return out

    # ---- on the rope
    def local(self, dt, gs):
        """He's got you (or, on your own, the cow you're not in): you go where he went."""
        c, ph = self.c, self.g.phys
        self.tractor.local(dt, gs)
        rp = gs.get("rp", -1)
        if rp != self.towed:
            self.towed, self.tow = rp, []
        me = rp == c.my_id()
        if me:
            self.rides.drop()
        elif c.solo and rp >= 0 and c.core.other.pop("on", None):
            c.core.other["y"] = 0.0
        if rp < 0 or not (me or c.solo):
            return
        who = self.g.player if me else c.core.other
        x, y, z = (who.x, who.y, who.z) if me else (who["x"], who["y"], who["z"])
        ch, tow = c.chuck, self.tow
        if not tow or math.hypot(ch.x - tow[-1][0], ch.z - tow[-1][1]) > 0.4:
            tow.append((ch.x, ch.z))
        while len(tow) > 1 and math.hypot(tow[0][0] - x, tow[0][1] - z) < 0.7:
            tow.pop(0)
        pts = [(x, z)] + tow
        slack = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:])) - ROPE_LEN
        d = math.hypot(tow[0][0] - x, tow[0][1] - z)
        by = min(max(0.0, slack), 5.0 * dt, d)
        if by > 1e-5:
            nx, nz = ph.move(x, z, (tow[0][0] - x) / d * by, (tow[0][1] - z) / d * by, 0.5, y, 1.5, include_dynamic=False)
            if me:
                who.x, who.z = nx, nz
            else:
                who.update(x=nx, z=nz, yaw=math.degrees(math.atan2(tow[0][0] - x, tow[0][1] - z)), spd=by / max(dt, 1e-4))
                c.follow = False

    def busy(self, pid, gs):
        return pid in (gs.get("rp", -1), gs.get("wh", -1))

    def holding(self, gs):
        return self.tractor.mine

    def send(self):
        return {**super().send(), **self.tractor.send(), **self.rides.send()}

    def swapped(self, other):
        self.rides.swap(other)

    def place_others(self, dt, gs):
        self.tractor.place_others(gs)
        self.rides.update(dt, gs.get("ph") == "play" and not self.tractor.mine)
        self.rides.seat(dt)

    def key(self, key, gs):
        if gs.get("ph") != "play":
            return False
        if self.tractor.key(key, gs):
            return True
        if key == "f" and self.c.solo and self.c.core.other.get("on"):
            self.g.ui.toast("Your other cow's up on somebody's back.")
            return True
        if key in ("q", "r") and self._mine(self.c.my_id(), gs) in HENS:
            self.ask(THROW)
            return True
        return key == "space" and not self.slow(gs) and self.rides.hop()

    def _carry_hint(self, gs):
        from . import coop
        if self._mine(self.c.my_id(), gs) in HENS:
            self.g.ui.set_keys_hint("[Q] throw her    [G] put her down    " + (coop.SOLO_HINT if self.c.solo else coop.COOP_HINT))
        else:
            super()._carry_hint(gs)

    def _show_rope(self, gs):
        c, rp = self.c, gs.get("rp", -1)
        at = c._pos_of(rp) if rp >= 0 else None
        mine = rp == c.my_id()
        for b in self.bits:
            b.enabled = at is not None
        self.noose.enabled = at is not None and not mine
        if at is None:
            return
        x, y, z, yaw = at
        a = math.radians(yaw)
        if not mine:
            y += c.remotes[rp].model.body.getY()        # (she's crouching, or in the middle of a step)
            self.noose.position, self.noose.rotation_y = (x, y, z), yaw
        on, up = (0.35, 0.85) if mine else KNOT         # (your own goes down under your chin)
        p0 = tuple(scene.getRelativePoint(c.chuck.model.hand_r, (0, -0.05, 0.05)))
        p1 = (x + math.sin(a) * on, y + up, z + math.cos(a) * on)
        sag = max(0.05, 0.5 - 0.18 * math.dist(p0, p1))
        pts = []
        for i in range(ROPE_BITS + 1):
            k = i / ROPE_BITS
            pts.append((p0[0] + (p1[0] - p0[0]) * k, p0[1] + (p1[1] - p0[1]) * k - sag * 4 * k * (1 - k), p0[2] + (p1[2] - p0[2]) * k))
        for b, p, q in zip(self.bits, pts, pts[1:]):
            dx, dy, dz = q[0] - p[0], q[1] - p[1], q[2] - p[2]
            flat = math.hypot(dx, dz)
            b.position = p
            b.rotation = (-math.degrees(math.atan2(dy, flat)), math.degrees(math.atan2(dx, dz)), 0)
            b.scale_z = max(0.01, math.hypot(flat, dy))

    def cue(self, gs):
        if gs.get("ph") == "play" and gs.get("go"):
            return f"You've all left the farm. The night's over in {gs['go']}."
        return None

    def finale(self, gs):
        """Dawn: whoever got out, off up the road with you in front, and how many that was. The truck's there, and so is Chuck."""
        from ursina import time
        c, g = self.c, self.g
        out, of = int(gs.get("ho", 0)), len(g.herd)
        g.audio.play("fanfare" if out else "dun_dun", vol=0.7)
        yield from g.fade_out(0.4)
        c.away = True
        c.chuck.set_on(False)
        g.ui.show_hud(False)
        g.env.set_preset("sunrise")
        for name in ("main_left", "main_right"):
            g.world.doors[name].set_open(True, instant=True)
        truck, farmer = models.cattle_truck_model(position=(0, 0, 73.0), rotation_y=180), models.FarmerModel()
        farmer.position = (2.6, 0, 89.0)
        c.away_ents += [truck, farmer]
        lead = []
        for i, (pid, name) in enumerate(c._cast()):
            m, _ = c._cast_cow(pid, "" if c.solo else name)
            lead.append((m, (i - (len(c._cast()) - 1) / 2) * 1.9))
            c.away_ents.append(m)
        rnd = random.Random(out)
        jig = [(rnd.uniform(-0.25, 0.25), rnd.uniform(-0.4, 0.4)) for _ in g.herd]
        stay = [(h.x, h.z, h.yaw) for h in g.herd]
        t, T, pace = 0.0, 10.6, 1.55
        title = "Everybody got out" if out == of else f"{out} of {of} got out" if out else "Nobody got out"
        g.audio.music_play("music_hoedown", 0.9, fade=0.5)
        said = False
        while t < T:
            dt = min(0.05, time.dt)
            t += dt
            z0 = 113.0 + pace * t
            for m, x in lead:
                m.position = (x, terrain_y(x, z0), z0)
                m.animate(dt, pace, None)
            rows = []
            for i, (sx, sz, syaw) in enumerate(stay):
                if i < out:                     # (four abreast, and none of them quite in step)
                    x, z = (i % 4 - 1.5) * 1.75 + jig[i][0], z0 - 2.9 - i // 4 * 2.8 + jig[i][1]
                    rows.append((x, z, 0.0, hm.OUT, pace))
                else:
                    rows.append((sx, sz, syaw, hm.GRAZE, 0.0))
            self.dawn = rows
            farmer.animate(dt, 0.0, "look" if t < 4.0 else "shrug")
            k = t / T
            g.cam_set((6.4 + 2.2 * k, 2.3 + 2.6 * k, 129.0 + 13.0 * k), (0.0, 8.4, z0 - 6.0))      # (looking over them: the words go in the sky)
            if not said and t > 1.4:
                said = True
                g.runner.start(g.card(title, c.tally.note, 7.5, sting=False), name="coop_cleared")
            g.ui.set_fade(max(0.0, 1.0 - t / 0.8) if t < 1.0 else max(0.0, (t - T + 0.8) / 0.8))
            yield None
        g.ui.set_fade(1.0)

    def past_exit(self, x, z):
        return False                    # (nobody's done till they've all gone: you come back in for the rest)

    def way_out(self):
        (x, z), (ox, oz) = WAYS[SOUTH][1:3]
        return x, z, ox, oz

    def action(self, gs):
        if gs.get("ph") != "play":
            return None
        from .coop import ACT_R, BALE_REACH, bale_dist
        me, p = self.c.my_id(), self.g.player
        if self.tractor.mine:
            return None
        mine = self._mine(me, gs)
        if mine is None:
            # (from the nearest side of a bale: it's longer than it's wide)
            near = [(bale_dist([t[0], t[1], 0.0, t[3]], p.x, p.z) - BALE_REACH - 0.5 if k in BALES else
                     math.hypot(p.x - t[0], p.z - t[1]) - ACT_R["cutters"] - (0.5 if k == CUTTERS else 0.0), k)
                    for k, t in enumerate(self._things(gs)) if t[2] == LYING]
            d, k = min(near, default=(99.0, 0))
            if d < 0.0 and p.y < 0.6:
                return TAKE + k, "[E] Take the wire cutters" if k == CUTTERS else "[E] Pick up the hay bale" if k in BALES else \
                    "[E] Pick up the hen"
            return self.tractor.action(gs)
        x, z = WAYS[SOUTH][1]
        if mine == CUTTERS and gs.get("sp", 0) < SNIPS and math.hypot(p.x - x, p.z - z) < 3.4:
            return SNIP, "[E] Snip the wire"
        to = _wants_hay(p.x, p.z, gs.get("ld") or [0, 0]) if mine in BALES else None
        if to is not None:
            return LAY, "[E] Put the bale by the fence" if to == EAST else "[E] Put the bale on the cattle grid"
        return None

    def spots(self, gs):
        if not gs.get("db", 0) & 1 and in_pasture(self.g.player.x, self.g.player.z):
            return [(-20.5, 0, -35.0, 1.0, "Gate")]
        if not gs.get("wy", 0):
            mine = self._mine(self.c.my_id(), gs)
            if mine == CUTTERS:
                return [(10.0, 0, -75.8, 1.0, "Fence")]
            ld = gs.get("ld") or [0, 0]
            if mine in BALES:
                return [(76.6, 0, 6.0, 1.0, "Broken fence")] * (ld[0] < 3) + [(0.0, 0, 79.4, 1.0, "Cattle grid")] * (ld[1] < 2)
            if ld[1] == 2 and not gs.get("mg"):
                return [(*_flat(LEVER), 1.2, "Gate lever")]
            things = self._things(gs)
            cut = [(t[0], 0, t[1], 1.0, "Wire cutters") for t in things[:1] if t[2] == LYING]
            hay = [(t[0], 0, t[1], 1.0, "Hay") for k, t in enumerate(things) if k in BALES and t[2] == LYING][:1]
            return cut + hay
        return [(*_flat(THROUGH[i][0]), 1.2, "Way out") for i in range(len(WAYS)) if gs["wy"] >> i & 1]

    def hint_lines(self, gs):
        """What Moocrates says to H while they're looking for a way out: it's not the same every night."""
        if not gs.get("db", 0) & 1 or gs.get("wy", 0):
            return None
        cut, hay = self._where(gs)
        return [f"The south fence is only wire. Chuck's cutters are {cut}." if cut else "The south fence is only wire, and you've got the cutters.",
                f"Three bales of hay would get us over the broken fence in the east. The hay's {hay}." if hay else
                "Three bales of hay would get us over the broken fence in the east.",
                "Or two of them would do for the cattle grid, if somebody leans on the lever for the main gate. Or drives the "
                "tractor through it. He leaves the key in."]

    def _where(self, gs):
        """In words: where the cutters are and where the hay is, if they're still where he keeps them."""
        th = self._things(gs)
        cut = next((q["cut_in"] for q in NIGHTS if th and th[0][2] == LYING and math.dist(q["cut"], th[0][:2]) < 1.5), None)
        hay = next((q["hay_by"] for q in NIGHTS if any(t[2] == LYING and math.dist(q["hay"], t[:2]) < 9.0 for t in th[1:])), None)
        if cut is None and th and th[0][2] == LYING:
            cut = "lying where one of you dropped them"
        return cut, hay

    def show(self, dt, gs):
        self._carry_hint(gs)
        c, g, w = self.c, self.g, self.g.world
        if self.cutters is None:
            return
        db, wy, sp = gs.get("db", 0), gs.get("wy", 0), gs.get("sp", 0)
        for i, (name, (x, z), _) in enumerate(BUTT_DOORS):
            on = bool(db >> i & 1)
            if on != w.doors[name].is_open:
                w.doors[name].set_open(on)
                g.audio.play("metal_clang" if i == 0 else "door_creak", vol=0.8, pos=(x, 1.2, z), rng=50)
        if sp > self.was["sp"]:
            g.audio.play("chain", vol=0.55, pitch=1.6 + 0.2 * (sp % 3), pos=(10.0, 1.0, -78.0), rng=40)
        for n, (i, how) in enumerate(((EAST, c._lay_step), (NORTH, self._lay_grid))):
            laid = (gs.get("ld") or [0, 0])[n]
            if laid < self.steps[n]:
                self._shut(i)                   # he's had his hay back
                self.steps[n] = 0
            for k in range(self.steps[n], laid):
                self._added(i, lambda k=k: how(k))
                x, z, _ = _slots(i)[k]
                g.audio.play("bonk", vol=0.7, pos=(x, 0.5, z), rng=40)
            self.steps[n] = laid
        mg = int(gs.get("mg", 0))
        for name in ("main_left", "main_right"):
            if w.doors[name].is_open != bool(mg):
                w.doors[name].set_open(bool(mg))
        w.chain.enabled = False                 # (it's on the lever tonight)
        self.lever.arm.rotation_x += ((35 if mg and not gs.get("bk", 0) & MAIN_GATE else -35) - self.lever.arm.rotation_x) * min(1.0, dt * 8)
        if mg != self.was["mg"]:
            g.audio.play("metal_clang" if mg else "door_close", vol=0.9, pos=(0.0, 1.5, GATE_Z), rng=90)
        if wy & 1 and SOUTH not in self.gaps:
            self._added(SOUTH, lambda: c._open_gap("south", 8.9, 11.1, 0.0))
            w.set_wire_patch(True)
            g.audio.play("metal_clang", vol=0.8, pos=(10.0, 1.0, -78.0), rng=50)
        elif not wy & 1 and SOUTH in self.gaps:
            self._shut(SOUTH)
            w.set_wire_patch(False)
            g.audio.play("metal_clang", vol=0.8, pitch=0.8, pos=(10.0, 1.0, -78.0), rng=50)
        mn = gs.get("mn") or [0, 0]
        if self.was["mn"] is not None and mn[0] > self.was["mn"][0]:
            g.ui.toast(MENDED[mn[1]])
        self.was.update(db=db, wy=wy, sp=sp, mg=mg, mn=mn)
        self.tractor.show(gs)
        self._show_things(gs)
        self._show_hens(dt, gs)
        self._show_rope(gs)

    def _lay_grid(self, k):
        """Bale k across the cattle grid: something to walk on, and the grid either side of it still there once both are down."""
        c, ph, p = self.c, self.g.phys, self.g.player
        x, z, _ = GRID_BALES[k]
        c.cols.append(ph.add_box_c(x, z, 1.2, 2.2, 0.0, 0.9, tag="climb"))
        c.floors.append(ph.add_floor(x - 0.85, x + 0.85, z - 1.1, z + 1.1, 0.9, surface="hay"))
        p.y = c._up_on(p.x, p.y, p.z, x, z, 0.9)
        if k == len(GRID_BALES) - 1:
            grid = self.g.world.colliders["cattle_grid"]
            grid.enabled = False
            c.hidden.append(grid)
            for x0, x1 in ((grid.x0, -GRID_HALF), (GRID_HALF, grid.x1)):
                c.cols.append(ph.add_box(x0, x1, grid.z0, grid.z1, 0, 1.6, sight=False, tag="grid"))

    def _added(self, i, how):
        """Open way i, remembering what that put in and took out, so it can be shut again."""
        c = self.c
        cols, floors, hidden = len(c.cols), len(c.floors), len(c.hidden)
        c.gap_open = False                      # (co-op's own levels only ever have the one)
        how()
        got = self.gaps.setdefault(i, ([], [], []))
        for have, new in zip(got, (c.cols[cols:], c.floors[floors:], c.hidden[hidden:])):
            have.extend(new)

    def _shut(self, i):
        c, ph = self.c, self.g.phys
        cols, floors, hidden = self.gaps.pop(i, ([], [], []))
        for s in cols:
            ph.remove(s)
            c.cols.remove(s)
        for f in floors:
            if f in ph.floors:
                ph.floors.remove(f)
            c.floors.remove(f)
        for s in hidden:
            s.enabled = True
            c.hidden.remove(s)

    def _show_things(self, gs):
        c, me = self.c, self.c.my_id()
        things = self._things(gs)
        if len(things) != 1 + len(BALES) + len(HENS):
            return
        self._show_cutters(things[CUTTERS])
        step = {who: 0 for who in LAID.values()}
        self.bale_fp.enabled = self._mine(me, gs) in BALES and not self.g.cam_free
        for i, (e, k) in enumerate(zip(self.bales, BALES)):
            x, z, who, yaw = things[k]
            e.enabled = not (who == me and self.bale_fp.enabled)
            e.scale = 1.0
            solid = None
            if who in step:
                slots = _slots(EAST if who == LAID[EAST] else NORTH)
                sx, sz, y0 = slots[min(step[who], len(slots) - 1)]
                step[who] += 1
                e.position, e.rotation_y = (sx, y0, sz), 0
            elif who == LYING:
                e.position, e.rotation_y = (x, 0.0, z), yaw
                solid = (x, z, 0.0)
            else:
                at = c._mouth_of(who)           # (by its string, crosswise)
                if at is not None:
                    r = math.radians(at[3])
                    e.scale, e.rotation_y = 0.6, at[3] + 90
                    e.position = (at[0] + math.sin(r) * 0.16, at[1] - 0.6, at[2] + math.cos(r) * 0.16)
            c._bale_solid(i, solid, yaw)
        for k, t in enumerate(things):
            if t[2] != self.was["who"][k]:
                if t[2] == me:
                    self.g.audio.play("ding" if k == CUTTERS else "bonk", vol=0.5)
                self.was["who"][k] = t[2]

    def _show_hens(self, dt, gs):
        """Pecking about where they've been left, hanging out of somebody's mouth, or in the air."""
        g, c, things = self.g, self.c, self._things(gs)[HENS[0]:]
        if len(things) != len(self.hens):
            return
        me, was = c.my_id(), self.was["hens"] or things
        self.hen_fp.enabled = self._mine(me, gs) in HENS and not g.cam_free
        for i, (h, (x, z, who, yaw), old) in enumerate(zip(self.hens, things, was)):
            m = h.model
            m.enabled = not (who == me and self.hen_fp.enabled)
            if who == LYING and (old[2] != LYING or math.hypot(x - old[0], z - old[1]) > 0.5) and math.hypot(x - h.x, z - h.z) > 2.0:
                self.flying[i] = [0.0, 0.3 + math.hypot(x - h.x, z - h.z) / 14.0, h.x, m.y, h.z,
                                  old[2] != LYING and math.hypot(x - c.chuck.x, z - c.chuck.z) < 1.1]
                g.audio.play("squawk", vol=1.0, pos=(h.x, 1.0, h.z), rng=60)
            fl = self.flying[i]
            if who != LYING:
                at = c._mouth_of(who)
                if at is not None:              # (by the scruff, crosswise, and not happy about it)
                    self.flying[i], self.hat_t[i] = None, 0.0
                    h.x, h.z, h.yaw = at[0], at[2], at[3] + 90.0
                    m.position, m.rotation_y = (at[0], at[1] - 0.52, at[2]), h.yaw
                    m.rig.rotation_z = math.sin(c.t * 9.0 + i) * 9.0
                    m.animate(dt, 0.0, False)
                    if random.random() < dt * 0.35:
                        g.audio.play(f"cluck_{random.randrange(3)}", vol=0.5, pos=(at[0], 1.0, at[2]), rng=30)
                continue
            hat = tuple(scene.getRelativePoint(c.chuck.model.head, HAT))
            if self.hat_t[i] > 0.0:             # on his head, and she can't see any better than he can
                self.hat_t[i] -= dt
                h.x, h.z = hat[0], hat[2]
                m.position, m.rotation_y = hat, h.yaw + math.sin(c.t * 5.0) * 60.0
                m.rig.rotation_z, m.head.rotation_x = math.sin(c.t * 40.0) * 16.0, -30
                if self.hat_t[i] <= 0.0:
                    self.flying[i] = [0.0, 0.5, *hat, False]
                    g.audio.play("squawk", vol=0.8, pos=hat, rng=50)
                continue
            if fl is not None:
                fl[0] += dt
                k = min(1.0, fl[0] / fl[1])
                to = hat if fl[5] else (x, 0.0, z)
                h.x, h.z, h.yaw = fl[2] + (to[0] - fl[2]) * k, fl[4] + (to[2] - fl[4]) * k, yaw
                m.position = (h.x, fl[3] + (to[1] - fl[3]) * k + (0.6 + fl[1]) * (1.2 if fl[5] else 4.0) * k * (1 - k), h.z)
                m.rig.rotation_z = math.sin(fl[0] * 40.0) * 18.0
                m.head.rotation_x = -30
                m.rotation_y = yaw
                if k >= 1.0:
                    self.flying[i], self.hat_t[i] = None, HAT_SECS if fl[5] else 0.0
                continue
            h.x, h.z, h.yaw = x, z, yaw
            m.position, m.rotation_y = (x, g.phys.ground(x, z, 0.5)[0], z), yaw
            m.rig.rotation_z += (0.0 - m.rig.rotation_z) * min(1.0, dt * 6.0)
            m.animate(dt, 0.0, math.sin(c.t * 0.6 + i * 2.1) > 0.2)
        self.was["hens"] = [list(t) for t in things]

    def _show_cutters(self, thing):
        from .coop import L1_CUTTERS, L1_CUTTERS_WALL
        c = self.c
        x, z, who, _ = thing
        self.cutters_fp.enabled = who == c.my_id() and not self.g.cam_free
        self.cutters.enabled = not self.cutters_fp.enabled
        at = c._mouth_of(who) if who >= 0 else None
        if at is not None:
            self.cutters.position, self.cutters.rotation = at[:3], (0, at[3], 90)
        elif math.hypot(x - L1_CUTTERS[0], z - L1_CUTTERS[1]) < 0.12:
            self.cutters.position = (L1_CUTTERS_WALL[0] + 0.02, L1_CUTTERS_WALL[1], L1_CUTTERS_WALL[2])
            self.cutters.rotation = (0, 90, 0)
        else:
            self.cutters.position, self.cutters.rotation = (x, self.g.phys.ground(x, z, 0.5)[0] + 0.04, z), (90, 30, 0)
