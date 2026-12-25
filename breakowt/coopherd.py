"""Co-op: The Whole Herd. One night, the whole farm, and everybody in the pasture to get out of it.

There's no order to it. The herd follows whoever's mooing (herdmind.py), so one of you leads while the other one sees to the
gates, or to Chuck. How many get out before the truck comes at dawn is the score.

The host's copy runs the herd, and sends where they all are in a packet of their own (netproto "herd"); every copy draws them
with the farm's own forty-two cows. st["doors"] is which of BUTT_DOORS are open, st["ways"] which ways off the farm are.
"""
from __future__ import annotations

import math
import random

from ursina import camera, scene

from . import herdmind as hm
from . import netproto
from .cooplevel import BY_OAK, OwnLevel
from .engine.meshbuilder import MeshBuilder
from .models import WHITE, cord
from .player import at_the_lips
from .world import COWSHED, FARM, GATE_PASTURE, PASTURE, in_pond, terrain_y

NIGHT = 720.0               # how long till the truck
# doors a headbutt opens (and shuts): (the door, where it is)
BUTT_DOORS = [("pasture_gate", (GATE_PASTURE[0], (GATE_PASTURE[1] + GATE_PASTURE[2]) / 2), 3.6),
              ("shed_door", (-4.0, -22.0), 3.2)]
BUTT_REACH, BUTT_WIDE = 2.6, 65.0       # how far in front of her a headbutt lands, and how far to the side
# the ways off the farm: (what it's called, the middle of the gap, which way is out, half the gap's width)
WAYS = [("the hole in the south fence", (10.0, -78.0), (0.0, -1.0), 1.1),
        ("the steps over the east fence", (80.0, 6.0), (1.0, 0.0), 1.4)]
SOUTH, EAST = 0, 1
MEND_FROM = [(9.0, -75.6), (76.0, 8.6)]         # where Chuck stands to mend each of them
SNIPS = 4                   # strands of wire
# what's lying about to be picked up: st["things"] is [x, z, who has it, which way it lies] for each
CUTTERS, BALES = 0, (1, 2, 3, 4)
LYING, LAID = -1, -3        # (who has it: nobody, or it's one of the steps)
HAY_BY = (39.0, -4.0)       # the bales are about here, behind the barn
SNIP, LAY, TAKE = 1, 2, 10  # what a cow can ask for (TAKE + which)
MEND_AFTER, MEND_CALM, MEND_SECS = 6, 9.0, 7.0          # he mends it once this many are out by it, and it's gone quiet
GONE = 34.0                 # this far off the farm, she's out of sight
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
        if abs(x - 79.0) > 4.0 or abs(z - 6.0) > 4.0:
            return 0.0
        if 79.8 <= x < 81.0 and abs(z - 6.0) < 1.4 and self.ways() >> EAST & 1:
            return 1.8                  # (over the fence: she's in the air till she's past it)
        return self.ph.ground(x, z, 2.0, 0.0)[0]

    def move(self, x, z, dx, dz):
        return self.ph.move(x, z, dx, dz, 0.6, self.up(x, z), 1.5, include_dynamic=False, climb=1.0, swept=False)

    def clear(self, ax, az, bx, bz):
        if max(ax, bx) < 74.0 or min(abs(az - 6.0), abs(bz - 6.0)) > 9.0:
            return self.w._segment_clear((ax, 0, az), (bx, 0, bz), 0.6)
        n = max(1, int(math.hypot(bx - ax, bz - az) / 0.4))
        for k in range(n + 1):
            x, z = ax + (bx - ax) * k / n, az + (bz - az) * k / n
            if self.ph.blocked_at(x, z, 0.6, max(self.up(x - 0.8, z), self.up(x, z), self.up(x + 0.8, z)) + 0.1, 1.7):
                return False
        return True

    def path(self, ax, az, bx, bz):
        if off_farm(ax, az) == off_farm(bx, bz):
            return self._round(ax, az, bx, bz)
        # from one side of the fence to the other, there's only the ways out that are open: the shortest way by one of them
        best = None
        for i, (_, (x, z), (ox, oz), _) in enumerate(WAYS):
            if not self.ways() >> i & 1:
                continue
            thro = [(x - ox * 3.4, z - oz * 3.4), (x + ox * 3.0, z + oz * 3.0)]
            if off_farm(ax, az):
                thro.reverse()
            to = self._round(ax, az, *thro[0]) or ([thro[0]] if self.clear(ax, az, *thro[0]) else [])
            if not to:
                continue
            on = [(bx, bz)] if self.clear(*thro[1], bx, bz) else self._round(*thro[1], bx, bz) or [(bx, bz)]
            way = to + ([thro[0]] if math.dist(to[-1], thro[0]) > 0.5 else []) + [thro[1]] + on
            far = sum(math.dist(p, q) for p, q in zip([(ax, az)] + way, way))
            if best is None or far < best[0]:
                best = far, way
        return best[1] if best else []

    def _round(self, ax, az, bx, bz):
        return [(q[0], q[2]) for q in self.w.find_path((ax, 0, az), (bx, 0, bz), check_legs=True)]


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


class HerdLevel(OwnLevel):
    DATA = dict(
        key="herd", name="The Whole Herd", sub="They follow whoever's mooing",
        sky="night", spawn=(-31.0, -37.0, 90.0), friend=BY_OAK,
        plan="Everybody's in the pasture and the truck comes at dawn. The herd follows whoever's mooing. Find ways off the farm, "
             "and get as many of them out as you can. Chuck will mend whatever you used last.",
        places=[(-18.0, -35.0, "Pasture gate"), (-8.0, -22.0, "Tool shed"), (10.0, -78.0, "South fence"),
                (39.0, -4.0, "Hay"), (79.0, 6.0, "Broken fence")],
        line=["The truck's coming at dawn, and this time it's for all of us. So I think all of us should go.",
              "Moo, and they'll follow you. They won't ask where. I've always found that worrying, but tonight it's handy.",
              "The gate's only latched. Put your head to it."],
        ask=["Say you can get forty of them out, or go back for the last two and lose ten. What do you do?",
             "Now say I'm one of the two."],
        hints=[["The pasture gate's only latched. Put your head down and butt it (left click).",
                "Then moo (M), and whoever hears you comes along."],
               ["The south fence is only wire. Chuck's cutters are in the tool shed, and the door's no stronger than the gate.",
                "Or there's the broken bit of the east fence. It's too high to step over, but it isn't three bales of hay high. "
                "The hay's behind the barn."],
               "They're following whoever mooed last. Lead them out, then come back for the rest."])
    MUSIC = "music_night"
    RUN_REACH = 18.0
    HERD = "whole"              # (coop._herd_place asks herd_spots, and leaves moving them to herd_draw)
    LINES = {"shoo": "Get back in there! Go on!",
             "herd_out": "Who let you lot out?",
             "rope_on": "Gotcha. Come on. Home.",
             "rope_1": "I had my boots off. I had my boots OFF.",
             "rope_2": "The other cows just stand there. You ever think of tryin' that?",
             "rope_3": "Don't look at me like that. You did this.",
             "rope_4": "Forty years I've been doin' this, and never once did a cow say sorry.",
             "rope_home": "There. And that gate STAYS shut.",
             "rope_lost": "Hey! That's my good rope!",
             "mend_go": "How'd they get out THERE?",
             "mend_done": "That'll hold. That'll hold till mornin', anyway."}
    ROPE = True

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
        self.gaps, self.steps = {}, 0               # each way out that's open on this screen, and how many steps are up
        self.bits, self.tow, self.towed = [], [], -1            # the rope as it's drawn, and the way he's walked her

    # ---------------------------------------------------------------- the host's rules
    def host_start(self):
        c, st = self.c, self.c.st
        st["doors"], st["ways"] = 0, 0
        st["things"] = self._at_first()
        st["snip"], st["laid"], st["left"] = 0, [], NIGHT       # (laid: which bales, in order)
        st["by"], st["last"], st["quiet"], st["mend"], st["mend_t"] = [0] * len(WAYS), -1, 0.0, -1, 0.0
        self.herd = hm.Herd(self.herd_spots(), self.ground)
        self.moos, self.who, self.shoo_t = {}, None, 0.0
        st["rope"], st["shut"] = -1, 0      # who he's got; and whether he means to shut the gate when he's out of the pen
        c.chuck.start_patrol(ROUTE, night=True, torch=True)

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
        from .coop import L1_CUTTERS
        for s in self.c.bale_cols:              # (last time's, if it's being started over)
            if s is not None:
                s.enabled = False
        out = [[L1_CUTTERS[0], L1_CUTTERS[1], LYING, 0.0]]
        for _ in BALES:
            out.append(self._hay_spot(out))
        return out

    def _ways(self):
        return self.c.st.get("ways", 0) if self.c.host and self.c.st else self.was["wy"]

    def _hay_spot(self, others):
        """Somewhere behind the barn for a bale to lie, clear of the others."""
        rnd, best = random.Random(77 + len(others)), None
        for _ in range(400):
            x, z = HAY_BY[0] + rnd.uniform(-5.0, 5.0), HAY_BY[1] + rnd.uniform(-6.0, 6.0)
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
            h.step(dt, {pid: (p["x"], p["z"]) for pid, p in players.items()})
            self._leaving()
            self._rope(dt, players)
            self._chuck_and_them(dt)
            self._mend(dt)
        c.core.set_herd(hm.pack(h.cows), netproto.ms(c.t))
        out, left = h.out(), int(st["left"])
        steps = [("Butt the pasture gate open", bool(st["doors"] & 1) or out > 0),
                 ("Find a way off the farm: cut the south fence (the cutters are in the tool shed), or stack three bales at the "
                  "broken fence in the east", bool(st["ways"])),
                 (f"Moo, and lead them out ({out}/{len(h.cows)})", False)]
        ob = c._objective("Get everyone out", steps, info=[f"{left // 60}:{left % 60:02d} till the truck comes"])
        return ob, out == len(h.cows) or st["left"] <= 0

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
            if i >= 0 and st["ways"] >> i & 1 and st["by"][i] >= MEND_AFTER and st["quiet"] > MEND_CALM and \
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
        st["ways"] &= ~(1 << i)
        st["mend"], st["by"][i], st["last"] = -1, 0, -1
        if i == SOUTH:
            st["snip"] = 0
        else:
            for k in st["laid"]:                        # he's taken his hay back
                st["things"][k] = self._hay_spot([t for i, t in enumerate(st["things"]) if i != k])
            st["laid"] = []
        c._chuck_line("mend_done", (ch.x, 0.0, ch.z))
        ch.end_errand()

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
        if hit:
            return True
        for i, (_, (dx, dz), reach) in enumerate(BUTT_DOORS):
            if in_front(x, z, yaw, dx, dz, reach):
                st["doors"] ^= 1 << i
                return True
        return False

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
        elif code == LAY and mine in BALES:
            self._lay(mine, p["x"], p["z"])
        elif code == SNIP and mine == CUTTERS and st["snip"] < SNIPS:
            x, z = WAYS[SOUTH][1]
            if math.hypot(p["x"] - x, p["z"] - z) < 4.8:
                st["snip"] += 1
                if st["snip"] == SNIPS:
                    st["ways"] |= 1 << SOUTH

    def _lay(self, k, x, z):
        """Bale k, onto the steps, if that's where she is and they want another."""
        from .coop import L2_STAIR, L2_STEPS
        st = self.c.st
        if len(st["laid"]) >= len(L2_STEPS) or math.hypot(x - L2_STAIR[0], z - L2_STAIR[1]) > 4.8:
            return False
        st["things"][k] = [*L2_STAIR, LAID, 0.0]
        st["laid"].append(k)
        if len(st["laid"]) == len(L2_STEPS):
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
                "ld": len(st["laid"]), "sp": st["snip"], "rp": st["rope"], "ho": self.herd.out() if self.herd else 0}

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
        self.gaps, self.steps = {}, 0
        self.c.bale_cols = [None] * len(BALES)
        self.c.ents += [self.cutters, self.cutters_fp, self.noose, self.bale_fp] + self.bits + self.bales
        self.tow, self.towed = [], -1
        self.raw, self.rows = None, []
        self.glides = [netproto.Glide(angles=(2,)) for _ in self.g.herd]
        self.was = {"db": 0, "wy": 0, "sp": 0, "who": [LYING] * (1 + len(BALES))}

    def clear(self):
        super().clear()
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
        cam = camera.world_position
        for h, (x, z, yaw, f, spd) in zip(self.g.herd, rows):
            away = f & 7 == hm.OUT
            off = max(PASTURE[0] - x, x - 80.0, -78.0 - z, z - 86.0, 0.0)
            on = off < GONE
            if h.model.enabled != on:
                h.model.enabled = on
            h.col.enabled = on and not away
            h.col.r = 0.6                   # (you can squeeze between them)
            h.x, h.z, h.yaw = x, z, yaw
            h.y += (max(terrain_y(x, z) if off > 0 else 0.0, self.ground.up(x, z)) - h.y) * min(1.0, dt * 9.0)
            h._apply()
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
        rp = gs.get("rp", -1)
        if rp != self.towed:
            self.towed, self.tow = rp, []
        me = rp == c.my_id()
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
        return gs.get("rp", -1) == pid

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

    def past_exit(self, x, z):
        return False                    # (nobody's done till they've all gone: you come back in for the rest)

    def way_out(self):
        (x, z), (ox, oz) = WAYS[SOUTH][1:3]
        return x, z, ox, oz

    def action(self, gs):
        if gs.get("ph") != "play":
            return None
        from .coop import ACT_R, BALE_REACH, L2_STAIR, L2_STEPS, bale_dist
        me, p = self.c.my_id(), self.g.player
        mine = self._mine(me, gs)
        if mine is None:
            # (from the nearest side of a bale: it's longer than it's wide)
            near = [(bale_dist([t[0], t[1], 0.0, t[3]], p.x, p.z) - BALE_REACH - 0.5 if k in BALES else
                     math.hypot(p.x - t[0], p.z - t[1]) - ACT_R["cutters"] - 0.5, k)
                    for k, t in enumerate(self._things(gs)) if t[2] == LYING]
            d, k = min(near, default=(99.0, 0))
            if d < 0.0 and p.y < 0.6:
                return TAKE + k, "[E] Take the wire cutters" if k == CUTTERS else "[E] Pick up the hay bale"
            return None
        x, z = WAYS[SOUTH][1]
        if mine == CUTTERS and gs.get("sp", 0) < SNIPS and math.hypot(p.x - x, p.z - z) < 3.4:
            return SNIP, "[E] Snip the wire"
        if mine in BALES and gs.get("ld", 0) < len(L2_STEPS) and math.hypot(p.x - L2_STAIR[0], p.z - L2_STAIR[1]) < 3.8:
            return LAY, "[E] Put the bale on the steps"
        return None

    def spots(self, gs):
        if not gs.get("db", 0) & 1:
            return [(-20.5, 0, -35.0, 1.0, "Gate")]
        if not gs.get("wy", 0):
            mine = self._mine(self.c.my_id(), gs)
            if mine == CUTTERS:
                return [(10.0, 0, -75.8, 1.0, "Fence")]
            if mine in BALES:
                return [(76.6, 0, 6.0, 1.0, "Broken fence")]
            hay = [(t[0], 0, t[1], 1.0, "Hay") for k, t in enumerate(self._things(gs)) if k in BALES and t[2] == LYING][:1]
            return [(-2.0, 0, -22.0, 1.0, "Tool shed")] + hay
        return [(x - ox * 2.4, 0, z - oz * 2.4, 1.2, "Way out") for i, (_, (x, z), (ox, oz), _) in enumerate(WAYS)
                if gs["wy"] >> i & 1]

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
        laid = gs.get("ld", 0)
        if laid < self.steps:
            self._shut(EAST)                    # he's had his hay back
            self.steps = 0
        for k in range(self.steps, laid):
            self._added(EAST, lambda k=k: c._lay_step(k))
            g.audio.play("bonk", vol=0.7, pos=(79.0, 0.5, 6.0), rng=40)
        self.steps = laid
        if wy & 1 and SOUTH not in self.gaps:
            self._added(SOUTH, lambda: c._open_gap("south", 8.9, 11.1, 0.0))
            w.set_wire_patch(True)
            g.audio.play("metal_clang", vol=0.8, pos=(10.0, 1.0, -78.0), rng=50)
        elif not wy & 1 and SOUTH in self.gaps:
            self._shut(SOUTH)
            w.set_wire_patch(False)
            g.audio.play("metal_clang", vol=0.8, pitch=0.8, pos=(10.0, 1.0, -78.0), rng=50)
        for i, (name, _, _, _) in enumerate(WAYS):
            if self.was["wy"] >> i & 1 and not wy >> i & 1:
                g.ui.toast(f"Chuck's mended {name}.")
        self.was.update(db=db, wy=wy, sp=sp)
        self._show_things(gs)
        self._show_rope(gs)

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
        from .coop import L2_STEPS
        c, me = self.c, self.c.my_id()
        things = self._things(gs)
        if len(things) != 1 + len(self.bales):
            return
        self._show_cutters(things[CUTTERS])
        step = 0
        self.bale_fp.enabled = self._mine(me, gs) in BALES and not self.g.cam_free
        for i, (e, k) in enumerate(zip(self.bales, BALES)):
            x, z, who, yaw = things[k]
            e.enabled = not (who == me and self.bale_fp.enabled)
            e.scale = 1.0
            solid = None
            if who == LAID:
                sx, sz, y0 = L2_STEPS[min(step, len(L2_STEPS) - 1)]
                step += 1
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
            self.cutters.position, self.cutters.rotation = (x, 0.04, z), (90, 30, 0)
