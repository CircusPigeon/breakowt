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
from .world import COWSHED, GATE_PASTURE, PASTURE, in_pond, terrain_y

NIGHT = 720.0               # how long till the truck
# doors a headbutt opens (and shuts): (the door, where it is)
BUTT_DOORS = [("pasture_gate", (GATE_PASTURE[0], (GATE_PASTURE[1] + GATE_PASTURE[2]) / 2), 3.6),
              ("shed_door", (-4.0, -22.0), 3.2)]
BUTT_REACH, BUTT_WIDE = 2.6, 65.0       # how far in front of her a headbutt lands, and how far to the side
# the ways off the farm: (what it's called, the middle of the gap, which way is out, half the gap's width)
WAYS = [("the hole in the south fence", (10.0, -78.0), (0.0, -1.0), 1.1)]
SOUTH = 0
SNIPS = 4                   # strands of wire
TAKE_CUTTERS, SNIP = 1, 2   # what a cow can ask for
GONE = 34.0                 # this far off the farm, she's out of sight
PEN = (-27.0, -35.0)        # where he walks you back to, if he catches you
ROPE_LEN, ROPE_BITS = 2.4, 7
SHOO, SHOO_EVERY = 6.0, 1.6             # how near Chuck has to be to turn one of them round, and how often he does
ROUTE = [(3.0, -40.0), (24.0, -58.0), (48.0, -60.0), (48.0, -28.0), (30.0, -20.0), (3.0, -15.0), (0.0, 10.0), (3.0, 40.0),
         (3.0, 62.0, 2.5, 0.0), (20.0, 48.0), (38.0, 24.0), (52.0, 22.0, 2.0, 180.0), (40.0, 18.0), (14.0, -14.0)]


class Ground:
    """The farm, as far as a cow in the herd's concerned (herdmind.Herd's w)."""

    def __init__(self, g):
        self.ph, self.w = g.phys, g.world

    def move(self, x, z, dx, dz):
        return self.ph.move(x, z, dx, dz, 0.6, 0.0, 1.5, include_dynamic=False, swept=False)

    def clear(self, ax, az, bx, bz):
        return self.w._segment_clear((ax, 0, az), (bx, 0, bz), 0.6)

    def path(self, ax, az, bx, bz):
        return [(q[0], q[2]) for q in self.w.find_path((ax, 0, az), (bx, 0, bz), check_legs=True)]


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
             "and get as many of them out as you can.",
        places=[(-18.0, -35.0, "Pasture gate"), (-8.0, -22.0, "Tool shed"), (10.0, -78.0, "South fence")],
        line=["The truck's coming at dawn, and this time it's for all of us. So I think all of us should go.",
              "Moo, and they'll follow you. They won't ask where. I've always found that worrying, but tonight it's handy.",
              "The gate's only latched. Put your head to it."],
        ask=["Say you can get forty of them out, or go back for the last two and lose ten. What do you do?",
             "Now say I'm one of the two."],
        hints=[["The pasture gate's only latched. Put your head down and butt it (left click).",
                "Then moo (M), and whoever hears you comes along."],
               ["The south fence is only wire. Chuck's cutters are in the tool shed, and the door's no stronger than the gate."],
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
             "rope_lost": "Hey! That's my good rope!"}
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
        self.noose = None
        self.bits, self.tow, self.towed = [], [], -1            # the rope as it's drawn, and the way he's walked her

    # ---------------------------------------------------------------- the host's rules
    def host_start(self):
        c, st = self.c, self.c.st
        from .coop import L1_CUTTERS
        st["doors"], st["ways"] = 0, 0
        st["tool"] = [L1_CUTTERS[0], L1_CUTTERS[1], -1]         # the cutters: x, z, who has them
        st["snip"], st["left"] = 0, NIGHT
        self.herd = hm.Herd(self.herd_spots(), Ground(self.g))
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
        if st["tool"][2] >= 0:
            p = players.get(st["tool"][2])
            if p is None:
                st["tool"][2] = -1
            else:
                st["tool"][0], st["tool"][1] = p["x"], p["z"]
        if play:
            st["left"] = max(0.0, st["left"] - dt)
            self._hear_moos(players)
            h.step(dt, {pid: (p["x"], p["z"]) for pid, p in players.items()})
            self._leaving()
            self._rope(dt, players)
            self._chuck_and_them(dt)
        c.core.set_herd(hm.pack(h.cows), netproto.ms(c.t))
        out, left = h.out(), int(st["left"])
        cut = bool(st["ways"] >> SOUTH & 1)
        steps = [("Butt the pasture gate open", bool(st["doors"] & 1)),
                 ("Cut a way through the south fence: the wire cutters are in the tool shed", cut),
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
        if st["tool"][2] == pid:
            st["tool"][2] = -1                  # (she drops them there)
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
        tool = st["tool"]
        if code == TAKE_CUTTERS and tool[2] < 0 and math.hypot(p["x"] - tool[0], p["z"] - tool[1]) < 3.4:
            tool[2] = pid
        elif code == SNIP and tool[2] == pid and st["snip"] < SNIPS:
            x, z = WAYS[SOUTH][1]
            if math.hypot(p["x"] - x, p["z"] - z) < 4.8:
                st["snip"] += 1
                if st["snip"] == SNIPS:
                    st["ways"] |= 1 << SOUTH

    def carries(self, pid, gs):
        return (gs.get("tl") or [0, 0, -1])[2] == pid

    def put_down(self, pid, x, z):
        if self.c.st["tool"][2] == pid:
            self.c.st["tool"][:] = [x, z, -1]

    def block(self):
        st = self.c.st
        return {"db": st["doors"], "wy": st["ways"], "tl": [round(st["tool"][0], 1), round(st["tool"][1], 1), st["tool"][2]],
                "sp": st["snip"], "rp": st["rope"], "ho": self.herd.out() if self.herd else 0}

    # ---------------------------------------------------------------- everyone
    def build(self):
        from . import coop
        self.cutters, self.cutters_fp = coop.make_cutters(), coop.make_cutters()
        at_the_lips(self.cutters_fp, (10, 16, 78), 0.62, 0.2)
        self.cutters_fp.enabled = False
        self.bits, self.noose = [_bit_of_rope() for _ in range(ROPE_BITS)], _noose()
        self.c.ents += [self.cutters, self.cutters_fp, self.noose] + self.bits
        self.tow, self.towed = [], -1
        self.raw, self.rows = None, []
        self.glides = [netproto.Glide(angles=(2,)) for _ in self.g.herd]
        self.was = {"db": 0, "wy": 0, "sp": 0}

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
        self.bits, self.noose = [], None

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
            h.y = terrain_y(x, z) if off > 0 else 0.0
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
        me, p = self.c.my_id(), self.g.player
        tl = gs.get("tl") or [0, 0, -1]
        if tl[2] < 0 and math.hypot(p.x - tl[0], p.z - tl[1]) < 2.2:
            return TAKE_CUTTERS, "[E] Take the wire cutters"
        x, z = WAYS[SOUTH][1]
        if tl[2] == me and gs.get("sp", 0) < SNIPS and math.hypot(p.x - x, p.z - z) < 3.4:
            return SNIP, "[E] Snip the wire"
        return None

    def spots(self, gs):
        if not gs.get("db", 0) & 1:
            return [(-20.5, 0, -35.0, 1.0, "Gate")]
        if not gs.get("wy", 0) & 1:
            tl = gs.get("tl") or [0, 0, -1]
            return [(-2.0, 0, -22.0, 1.0, "Tool shed")] if tl[2] < 0 else [(10.0, 0, -75.8, 1.0, "Fence")]
        return [(10.0, 0, -75.8, 1.2, "Way out")]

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
        if wy & 1 and not c.gap_open:
            c._open_gap("south", 8.9, 11.1, 0.0)
            w.set_wire_patch(True)
            g.audio.play("metal_clang", vol=0.8, pos=(10.0, 1.0, -78.0), rng=50)
        self.was.update(db=db, wy=wy, sp=sp)
        self._show_cutters(gs)
        self._show_rope(gs)

    def _show_cutters(self, gs):
        from .coop import L1_CUTTERS, L1_CUTTERS_WALL
        c = self.c
        x, z, who = gs.get("tl") or [0, 0, -1]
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
