"""Co-op: standing on each other. Space beside another cow (a friend's, or one of the herd) takes you up onto her back, and you
go where she goes till you walk off her, hop off, or she goes under something you don't fit under. A hop from up there is a big
one: it clears a fence.

Everybody works out her own standing, and says whose back she's on and whereabouts ("on" in her state: [which cow, how far to
the right, how far forward]), so that every screen can put her on that cow wherever it's drawing her. `which` is a player's
number, or HERD + a place in the farm's herd.
"""
from __future__ import annotations

import math

from .npc import ang_diff
from .player import RADIUS, STEP_UP
from .world import COWSHED, HOUSE, SHED

HERD = 100
BACK = 1.42                     # how high a cow's back is
REACH, WIDE = 2.8, 70.0         # how near you have to be to get up, and how far off to the side of you she can be
HALF_W, HALF_L = 0.5, 0.95      # how far from the middle of her there's something to stand on
LEAP, ARC = 0.42, 0.5           # how long getting up takes, and how far over a straight line it goes
LOW = (COWSHED, SHED, HOUSE)
SPRING = 7.2                    # how fast you leave her back when you hop (player.HOP_VEL off the ground)


class Rides:
    def __init__(self, c):
        self.c, self.g = c, c.g
        self.on = None                          # [which, right, forward]: whose back this cow's on
        self.leap = None                        # on the way up: [which, how long so far, from x, y, z]
        self.last = None                        # where that cow was last frame
        self.off_col = None                     # her collider, out of your way till you're clear of her
        self.ease = {}                          # each other cow: how far she's got from her own word to that cow's back
        self.load = None                        # who's on yours
        self.floor = self.g.phys.add_floor(0.0, 0.0, 0.0, 0.0, BACK, surface="grass", enabled=False)

    def destroy(self):
        self.drop()
        self._collider(None)
        if self.floor in self.g.phys.floors:
            self.g.phys.floors.remove(self.floor)

    # ---- the other cow
    def cow(self, which):
        """Where that cow is on this screen: x, y, z, yaw. None if she's no use to stand on."""
        g = self.g
        if which >= HERD:
            h = g.herd[which - HERD] if which - HERD < len(g.herd) else None
            if h is None or not h.model.enabled or h.model.lying > 0.3:
                return None
            return h.x, h.y, h.z, h.yaw
        if which == self.c.my_id():
            p = g.player
            return p.x, p.y, p.z, p.yaw
        r = self.c.remotes.get(which)
        return (r.x, r.y, r.z, r.yaw) if r is not None else None

    def _spot(self, on):
        """That place on that cow's back, in the world."""
        at = self.cow(on[0])
        if at is None:
            return None
        x, y, z, yaw = at
        s, c = math.sin(math.radians(yaw)), math.cos(math.radians(yaw))
        return x + c * on[1] + s * on[2], y + BACK, z - s * on[1] + c * on[2], yaw

    def _her_state(self, which):
        return self.c.core.peers().get(which) or {} if which < HERD else {}

    def _near(self):
        """The cow you'd get up on: the one most in front of you."""
        p, best = self.g.player, None
        cows = [*self.c.remotes, *(HERD + i for i in range(len(self.g.herd)))]
        for which in cows:
            at = self.cow(which)
            if at is None or abs(at[1] - p.y) > 0.7 or self._her_state(which).get("on"):
                continue
            dx, dz = at[0] - p.x, at[2] - p.z
            d = math.hypot(dx, dz)
            off = abs(ang_diff(math.degrees(math.atan2(dx, dz)), p.yaw))
            if d < REACH and (off < WIDE or d < 0.6) and (best is None or d + off / 60.0 < best[0]):
                best = d + off / 60.0, which
        return best[1] if best else None

    # ---- this one
    def hop(self):
        """Space. True if it was to do with somebody's back."""
        g, p = self.g, self.g.player
        if self.leap is not None:
            return True
        if p.hop_cd > 0 or p.frozen or p.stay_put:
            return False
        if self.on is not None:
            self.drop()
            p.y_vel, p.hop_cd = SPRING, 0.5
            g.audio.play("boing", vol=0.5, pitch=0.8)
            return True
        which = self._near() if p.y_vel == 0 and not self.load else None
        if which is None:
            return False
        self.leap = [which, 0.0, p.x, p.y, p.z]
        p.hop_cd = 0.5
        g.audio.play("boing", vol=0.45)
        return True

    def drop(self):
        """Off her, if you're on anybody (or on your way up)."""
        self.on = self.leap = self.last = None
        self.floor.enabled = False

    def _collider(self, which):
        """That cow's no longer in your way (which: None for nobody)."""
        col = self.g.herd[which - HERD].col if which is not None and which >= HERD else None
        if col is self.off_col:
            return
        if self.off_col is not None:
            self.off_col.solid = True
        self.off_col = col
        if col is not None:
            col.solid = False

    def update(self, dt, play):
        p = self.g.player
        if not play or p.frozen:
            self.drop()
        if self.leap is not None:
            self._leaping(dt)
        elif self.on is not None:
            self._standing()
        elif play and p.y_vel < 0:
            self._landing()
        if self.on is None and self.leap is None and self.off_col is not None and \
                math.hypot(self.off_col.x - p.x, self.off_col.z - p.z) > RADIUS + self.off_col.r:
            self._collider(None)

    def _leaping(self, dt):
        p, lp = self.g.player, self.leap
        self._collider(lp[0])
        to = self._spot([lp[0], 0.0, 0.0])
        if to is None:
            self.drop()
            return
        lp[1] += dt
        k = min(1.0, lp[1] / LEAP)
        x, y, z = (a + (b - a) * k for a, b in zip(lp[2:], to))
        p.x, p.z = self.g.phys.move(p.x, p.z, x - p.x, z - p.z, RADIUS, p.y, 1.5, ignore=p.col, climb=STEP_UP)
        self._height(y + ARC * 4 * k * (1 - k))
        if k >= 1.0:
            self.leap = None
            if math.hypot(p.x - to[0], p.z - to[2]) > HALF_W:
                return                          # (there was something in the way)
            self.on, self.last = [lp[0], 0.0, 0.0], self.cow(lp[0])
            self.g.audio.play("thump", vol=0.4, pitch=1.2)
            self._floor(to)

    def _landing(self):
        """Coming down on top of a cow, you land on her: you can go right across a herd like that."""
        p = self.g.player
        for which in (*self.c.remotes, *(HERD + i for i in range(len(self.g.herd)))):
            at = self.cow(which)
            if at is None or not -0.3 < p.y - at[1] - BACK < 0.2 or self._her_state(which).get("on"):
                continue
            s, c = math.sin(math.radians(at[3])), math.cos(math.radians(at[3]))
            dx, dz = p.x - at[0], p.z - at[2]
            right, on = dx * c - dz * s, dx * s + dz * c
            if abs(right) < HALF_W and abs(on) < HALF_L:
                self.on, self.last = [which, right, on], at
                self._collider(which)
                self._floor((at[0], at[1] + BACK, at[2]))
                p.y, p.y_vel = at[1] + BACK, 0.0
                p._apply()
                self.g.audio.play("thump", vol=0.4, pitch=1.2)
                return

    def _height(self, y):
        p = self.g.player
        p.cam_y += p.y - y if y < p.y - 0.4 else 0.0
        p.y, p.y_vel = y, 0.0
        p.vx = p.vz = 0.0
        p.col.x, p.col.z = p.x, p.z
        p._apply()

    def _floor(self, at):
        f, r = self.floor, HALF_L + 1.5
        f.x0, f.x1, f.z0, f.z1, f.h0, f.enabled = at[0] - r, at[0] + r, at[2] - r, at[2] + r, at[1], True

    def _standing(self):
        """You go where she goes, and you can walk about up there, as far as there's any of her under you."""
        p, at = self.g.player, self.cow(self.on[0])
        if at is None:
            self.drop()
            return
        was, self.last = self.last or at, at
        turn = math.radians(at[3] - was[3])
        dx, dz = p.x - was[0], p.z - was[2]     # (round with her, as she turns)
        to = at[0] + dx * math.cos(turn) + dz * math.sin(turn), at[2] - dx * math.sin(turn) + dz * math.cos(turn)
        if math.hypot(to[0] - p.x, to[1] - p.z) > 1.5:
            self.drop()                         # (one of you's been put somewhere else)
            return
        p.x, p.z = self.g.phys.move(p.x, p.z, to[0] - p.x, to[1] - p.z, RADIUS, p.y, 1.5, ignore=p.col, climb=STEP_UP)
        s, c = math.sin(math.radians(at[3])), math.cos(math.radians(at[3]))
        dx, dz = p.x - at[0], p.z - at[2]
        self.on[1:] = dx * c - dz * s, dx * s + dz * c
        if abs(self.on[1]) > HALF_W or abs(self.on[2]) > HALF_L:
            self.drop()
            return
        if self._low(p.x, p.z):                 # (a doorway's for one cow at a time)
            self.drop()
            self.g.audio.play("bonk", vol=0.7)
            p.shake = 0.4
            return
        self._floor((at[0], at[1] + BACK, at[2]))
        p.y = at[1] + BACK
        p.col.x, p.col.z = p.x, p.z
        p._apply()

    @staticmethod
    def _low(x, z):
        """Under a roof with no room on it for two cows, one on the other."""
        return any(x0 < x < x1 and z0 < z < z1 for x0, x1, z0, z1 in LOW)

    def swap(self, other):
        """Practising alone, you've gone into the other cow: whose back each of you's on goes with her."""
        mine = self.send().get("on")
        self.drop()
        self.on = other.pop("on", None)
        if mine:
            other["on"] = mine

    def send(self):
        return {"on": [self.on[0], round(self.on[1], 2), round(self.on[2], 2)]} if self.on is not None else {}

    # ---- the others
    def seat(self, dt):
        """Every other cow who's on somebody's back, onto it, wherever this screen has that somebody."""
        c, was, self.load = self.c, self.load, None
        for pid, r in c.remotes.items():
            on = (c.core.peers().get(pid) or {}).get("on")
            to = self._spot(on) if on else None
            if on and on[0] == c.my_id():
                self.load = pid
            k = self.ease[pid] = min(1.0, self.ease.get(pid, 0.0) + dt / 0.15) if to is not None else 0.0
            if to is None:
                continue
            if c.solo and self._low(r.x, r.z):
                c.core.other.pop("on")
                c.core.other["y"] = 0.0
                continue
            r.x, r.y, r.z = (a + (b - a) * k for a, b in zip((r.x, r.y, r.z), to))
            r.model.setPos(r.x, r.y, r.z)
            if c.solo:                          # (nobody's sending: this is where she is)
                c.core.other.update(x=r.x, y=r.y, z=r.z)
        if self.load is not None and was is None:
            self.g.player.shake = max(self.g.player.shake, 0.2)
            self.g.audio.play("thump", vol=0.5)
