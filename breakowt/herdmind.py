"""What forty-nine cows do when you moo at them: the herd on the open farm (coopherd.py), on the host's machine.

A cow is always doing one of five things. GRAZE: whatever she likes, in no hurry. FOLLOW: she heard you moo, so she's coming
along behind you, the way you went if she can't see you, until it's been a while since you mooed. BOLT: something frightened
her (a bang, a headbutt, Chuck), so she's off, and the ones beside her may go too. HOME: Chuck's shooed her back. OUT: she's
off the farm, and nobody's getting her back.

No engine in here, so tools/test_herdmind.py can try it on farms of its own. The farm is whatever it's given as w:
  w.move(x, z, dx, dz)  -> (x, z)       a step, stopped by whatever's in the way
  w.clear(ax, az, bx, bz) -> bool       whether a cow could walk straight there
  w.path(ax, az, bx, bz) -> [(x, z)]    the way round, or [] if there isn't one
"""
from __future__ import annotations

import base64
import math
import random
import struct

import numpy as np

GRAZE, FOLLOW, BOLT, HOME, OUT = range(5)

HEARD = 24.0            # how far off a cow hears a moo and comes
KEPT = 40.0             # ... and one who's already coming hears the next from further back
LOYAL = 24.0            # seconds she keeps coming after your last moo
WALK, HURRY, RUN = 4.3, 6.2, 7.6
ROOM = 1.9              # cows nearer than this, middle to middle, shove each other over
BODY = 1.4              # ... and nearer than this they'd be standing in each other, so they're moved apart
MAKE_WAY = 2.1          # ... and how near you can come before one gives you some room
LANE, AHEAD = 1.5, 6.0  # you're walking at them: they clear this much either side of you, this far in front
CATCHING = 3.2          # how near a bolting cow has to be to set you off as well
KEEP = 220              # how much of the way a leader went is remembered (metres, near enough)


def turn(a, b):
    return (a - b + 180.0) % 360.0 - 180.0


class Trail:
    """The way somebody's been, a point to the metre. Points are numbered for good, so a cow can hold her place on it while
    the far end's forgotten."""

    def __init__(self):
        self.pts, self.base = [], 0

    def add(self, x, z):
        if not self.pts or math.hypot(x - self.pts[-1][0], z - self.pts[-1][1]) > 1.0:
            self.pts.append((x, z))
            if len(self.pts) > KEEP:
                del self.pts[0]
                self.base += 1

    @property
    def end(self):
        return self.base + len(self.pts)

    def __getitem__(self, k):
        return self.pts[max(0, k - self.base)]


class Cow:
    __slots__ = ("i", "x", "z", "yaw", "vx", "vz", "state", "who", "t", "k", "way", "lie", "look_t", "sees", "slow_t", "ring",
                 "dir", "speed", "spread", "pace", "calm", "aside", "pressed", "tight")

    def __init__(self, i, x, z, yaw, lie=False):
        self.i, self.x, self.z, self.yaw = i, x, z, yaw
        self.vx = self.vz = 0.0
        self.state, self.who, self.lie = GRAZE, -1, lie
        self.t = 0.0            # how long till she's had enough of what she's doing
        self.k = 0              # her place on the leader's trail
        self.way = []           # a way round of her own, when there's one to walk
        self.look_t, self.sees = 0.0, False
        self.slow_t = 0.0       # how long she's been getting nowhere
        self.ring = 2.3 + (i % 7) * 0.85        # how close she comes: not all of them to the same spot
        self.pace = 0.94 + (i * 37 % 13) / 100.0
        self.dir = 0.0
        self.speed = 0.0        # how fast she's really going
        self.spread = 0
        self.calm = 0.0         # just been frightened: not again for a moment
        self.aside = 0.0        # getting out of somebody's way, for this much longer
        self.pressed = 0.0      # somebody's waiting behind her, and was a moment ago
        self.tight = False      # she's in a gateway or a hole: nowhere to stop


class Herd:
    def __init__(self, spots, world, rng=None):
        """spots: (x, z, yaw, lying down) for each of them."""
        self.w, self.rnd = world, rng or random.Random()
        self.cows = [Cow(i, *s) for i, s in enumerate(spots)]
        for c in self.cows:
            c.t = self.rnd.uniform(2.0, 20.0)
        self.trails = {}
        self.at, self.heading = {}, {}          # where each of you was a moment ago, and which way you were going
        self.moo_at = {}        # whose moo -> when the last was
        self.now = 0.0
        self.asks = 0           # ways round worked out this frame (they take a moment each)

    # ---------------------------------------------------------------- what happens to them
    def moo(self, pid, x, z):
        """She's mooed: everyone near enough to hear comes along. Returns how many weren't already."""
        self.moo_at[pid] = self.now
        tr = self.trails.setdefault(pid, Trail())
        tr.add(x, z)
        new = 0
        for c in self.cows:
            if c.state in (OUT, BOLT):
                continue
            d = math.hypot(c.x - x, c.z - z)
            mine = c.state == FOLLOW and c.who == pid
            if d > (KEPT if mine else HEARD):
                continue
            c.t = LOYAL
            if not mine:
                new += 1
                c.state, c.who, c.lie = FOLLOW, pid, False
                c.k, c.way, c.look_t, c.slow_t = tr.end - 1, [], 0.0, 0.0
        return new

    def scare(self, x, z, r, secs=2.6, only=None):
        """A bang there: everyone within r of it runs from it."""
        n = 0
        for c in self.cows if only is None else only:
            if math.hypot(c.x - x, c.z - z) < r and self.bolt(c, math.atan2(c.x - x, c.z - z), secs):
                n += 1
        return n

    def bolt(self, c, way, secs=2.6, spread=2):
        """Off she goes, that way (radians, as a yaw is). spread: how far down the line it can still catch on."""
        if c.state in (OUT, BOLT) or c.calm > 0:
            return False
        c.state, c.lie, c.dir, c.way = BOLT, False, way + self.rnd.uniform(-0.3, 0.3), []
        c.t, c.spread, c.slow_t = secs * self.rnd.uniform(0.8, 1.25), spread, 0.0
        return True

    def send_home(self, c, x, z):
        """Chuck's got her turned round: back to there."""
        if c.state in (OUT, BOLT) or c.state == HOME:
            return False
        c.state, c.lie, c.who = HOME, False, -1
        c.way = self.w.path(c.x, c.z, x, z)
        c.t, c.slow_t = 60.0, 0.0
        if not c.way:
            c.state, c.t = GRAZE, 8.0
        return True

    def send_out(self, c, way):
        c.state, c.lie, c.who, c.way, c.t, c.slow_t = OUT, False, -1, list(way), 0.0, 0.0

    def out(self):
        return sum(c.state == OUT for c in self.cows)

    def following(self, pid):
        return sum(c.state == FOLLOW and c.who == pid for c in self.cows)

    # ---------------------------------------------------------------- every frame
    def step(self, dt, players, up=()):
        """players: {pid: (x, z)}: who's about to be followed, and walked round. up: the ones who are on somebody's back, so
        there's no walking round them."""
        self.now += dt
        self.asks = 0
        for pid, (x, z) in players.items():
            self.trails.setdefault(pid, Trail()).add(x, z)
        push = self._elbows()
        self._make_way(dt, {k: at for k, at in players.items() if k not in up}, push)
        was = [(c.x, c.z) for c in self.cows]
        tried, going = [], []
        for c in self.cows:
            c.t -= dt
            c.calm = max(0.0, c.calm - dt)
            c.pressed = max(0.0, c.pressed - dt)
            tx, tz, spd = (self._graze, self._follow, self._bolt, self._home, self._out)[c.state](c, dt, players)
            px, pz = push[c.i]
            if c.aside > 0:
                c.aside -= dt
                if c.state in (GRAZE, FOLLOW):
                    spd, c.lie = 0.0, False
            still = spd < 0.05
            if still and math.hypot(px, pz) < 0.45:
                px = pz = 0.0               # standing about, only just touching: nobody minds
            wx = wz = 0.0
            if not still:
                d = math.hypot(tx - c.x, tz - c.z)
                if d > 1e-6:
                    wx, wz = (tx - c.x) / d * spd, (tz - c.z) / d * spd
            tried.append(spd)
            k = min(1.0, dt * 5.0)
            c.vx += (wx - c.vx) * k
            c.vz += (wz - c.vz) * k
            going.append([c.vx + px * 2.6, c.vz + pz * 2.6])
        self._queue(going)
        for c, (vx, vz) in zip(self.cows, going):
            if abs(vx) + abs(vz) > 1e-3:
                c.x, c.z = self.w.move(c.x, c.z, vx * dt, vz * dt)
        self._apart(dt)
        for c, (ox, oz), spd in zip(self.cows, was, tried):
            c.speed = math.hypot(c.x - ox, c.z - oz) / dt
            # getting nowhere, for as long as she's trying to
            c.slow_t = c.slow_t + dt if spd > 1.0 and c.speed < spd * 0.25 else max(0.0, c.slow_t - dt * 2)
            if spd > 0.05 and c.speed > 0.25:
                want = math.degrees(math.atan2(c.vx, c.vz))
                c.yaw = (c.yaw + max(-260.0 * dt, min(260.0 * dt, turn(want, c.yaw)))) % 360.0

    def _make_way(self, dt, players, push):
        """You're walking at them: whoever's in front of you steps aside, and so does whoever she steps into."""
        for pid, (x, z) in players.items():
            ox, oz = self.at.get(pid, (x, z))
            self.at[pid] = x, z
            vx, vz = (x - ox) / dt, (z - oz) / dt
            v = math.hypot(vx, vz)
            # (leaning on one that won't budge isn't getting you anywhere, so the way you were going counts for a bit longer)
            if v > 0.8:
                self.heading[pid] = vx / v, vz / v, self.now
            wx, wz, when = self.heading.get(pid, (0.0, 0.0, -9.0))
            going = self.now - when < 1.5
            for c in self.cows:
                dx, dz = c.x - x, c.z - z
                r = math.hypot(dx, dz)
                if r > AHEAD or r < 1e-4 or c.state == OUT:
                    continue
                on, off = dx * wx + dz * wz, dx * wz - dz * wx          # how far ahead of you, and to your right
                if going and on > 0 and abs(off) < LANE:
                    # she stops coming, and gets over to the side she's on; or if there's no side to get to, she backs off
                    c.aside = 0.5
                    side = 1.0 if off >= 0 else -1.0
                    k = 1.7 * (1.0 - on / AHEAD)
                    if not self.w.clear(c.x, c.z, c.x + wz * side * 1.2, c.z - wx * side * 1.2):
                        side *= 0.3
                    push[c.i][0] += (wz * side + wx * 0.8) * k
                    push[c.i][1] += (-wx * side + wz * 0.8) * k
                elif r < MAKE_WAY:
                    k = (MAKE_WAY - r) / MAKE_WAY * 2.0
                    push[c.i][0] += dx / r * k
                    push[c.i][1] += dz / r * k

    def _elbows(self):
        """How hard each one's being shoved over by the others being too close: [x, z] each."""
        n = len(self.cows)
        at = np.array([(c.x, c.z) for c in self.cows], float).reshape(-1, 2)
        d = at[:, None, :] - at[None, :, :]
        r = np.hypot(d[..., 0], d[..., 1])
        r[np.arange(n), np.arange(n)] = 99.0
        near = np.clip((ROOM - r) / ROOM, 0.0, 1.0)
        near[r < 1e-4] = 0.0
        return ((d / np.maximum(r, 1e-4)[..., None]) * near[..., None]).sum(1).tolist()

    def _near(self, r):
        """Every two of them within r of each other: (i, j, how far, the way from i to j)."""
        at = np.array([(c.x, c.z) for c in self.cows], float).reshape(-1, 2)
        d = at[None, :, :] - at[:, None, :]
        r2 = (d * d).sum(2)
        i, j = np.nonzero(np.triu(r2 < r * r, 1))
        far = np.sqrt(r2[i, j])
        way = d[i, j] / np.maximum(far, 1e-6)[:, None]
        return list(zip(i.tolist(), j.tolist(), far.tolist(), way.tolist()))

    def _queue(self, going):
        """Nobody walks into the back of the cow in front: she waits, or goes at her pace."""
        pairs, cows, turn_ = self._near(BODY + 0.9), self.cows, self._turns()
        for _ in range(4):
            for i, j, far, (nx, nz) in pairs:
                a, b = going[i], going[j]
                an, bn = a[0] * nx + a[1] * nz, b[0] * nx + b[1] * nz
                over = an - bn - (far - BODY) * 5.0
                if over <= 0:
                    continue
                # whoever's walking at the other one gives way: both, if they're walking at each other
                wa, wb = max(0.0, an), max(0.0, -bn)
                k = wa / (wa + wb) if wa + wb > 1e-6 else 0.5
                # ... unless one of them's getting out of your way: then whoever she backs into makes room for her
                ya, yb = cows[i].aside, cows[j].aside
                if ya > yb + 0.02 and wa > 0:
                    k, cows[j].aside = 0.0, max(yb, ya - 0.05)
                elif yb > ya + 0.02 and wb > 0:
                    k, cows[i].aside = 1.0, max(ya, yb - 0.05)
                elif turn_[i] is not None and turn_[j] is not None:
                    k = 1.0 if turn_[i] < turn_[j] else 0.0
                (cows[j] if k > 0.5 else cows[i]).pressed = 0.7
                a[0] -= nx * over * k
                a[1] -= nz * over * k
                b[0] += nx * over * (1 - k)
                b[1] += nz * over * (1 - k)

    def _turns(self):
        """Whose turn it is where there's only room for one: whoever's further along goes first, and the rest let her. (They
        all gave way to each other, and a dozen of them stood wedged in a hole in the fence for good.)"""
        out = []
        for c in self.cows:
            if c.state == FOLLOW and c.who in self.trails:
                x, z = self.trails[c.who][c.k]
                out.append(c.k - math.hypot(x - c.x, z - c.z))
            elif c.way:
                out.append(-sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip([(c.x, c.z)] + c.way, c.way)))
            else:
                out.append(None)
        return out

    def _apart(self, dt):
        """Whatever they were after, no two of them end up in the same place."""
        turn_ = self._turns()
        for i, j, _, _ in self._near(BODY):
            a, b = self.cows[i], self.cows[j]
            dx, dz = a.x - b.x, a.z - b.z
            r = math.hypot(dx, dz)
            if r >= BODY:
                continue                    # (one of them's been moved already)
            if r < 1e-3:
                dx, dz, r = 1.0, 0.0, 1.0
            by, k = min(BODY - r, 6.0 * dt) / r, 0.5
            if turn_[i] is not None and turn_[j] is not None:
                k = 0.9 if turn_[i] < turn_[j] else 0.1
            a.x, a.z = self.w.move(a.x, a.z, dx * by * k, dz * by * k)
            b.x, b.z = self.w.move(b.x, b.z, -dx * by * (1 - k), -dz * by * (1 - k))

    def _graze(self, c, dt, players):
        if c.way:
            tx, tz = c.way[0]
            if math.hypot(tx - c.x, tz - c.z) > 0.6 and c.slow_t < 1.0:
                return tx, tz, 1.2
            c.way, c.t = [], self.rnd.uniform(6.0, 20.0)
        elif c.t <= 0:
            c.t = self.rnd.uniform(8.0, 22.0)
            if self.rnd.random() < 0.25:
                c.lie = not c.lie
            elif not c.lie:
                a, r = self.rnd.uniform(0, math.tau), self.rnd.uniform(2.0, 6.0)
                x, z = c.x + math.sin(a) * r, c.z + math.cos(a) * r
                if self.w.clear(c.x, c.z, x, z):
                    c.way, c.slow_t = [(x, z)], 0.0
        return c.x, c.z, 0.0

    def _done(self, c, secs=None):
        c.state, c.who, c.way = GRAZE, -1, []
        c.t = self.rnd.uniform(3.0, 9.0) if secs is None else secs

    def _follow(self, c, dt, players):
        lead = players.get(c.who)
        if lead is None or c.t <= 0:
            self._done(c)
            return c.x, c.z, 0.0
        tr = self.trails[c.who]
        lx, lz = lead[0], lead[1]
        d = math.hypot(lx - c.x, lz - c.z)
        c.look_t -= dt
        if c.look_t <= 0:
            c.look_t = self.rnd.uniform(0.35, 0.6)
            c.sees = d < 20.0 and self.w.clear(c.x, c.z, lx, lz)
            c.tight = d < c.ring + 1.0 and self._tight(c, lx - c.x, lz - c.z)
            if not c.sees and not c.way and c.k + 4 < tr.end and self.w.clear(c.x, c.z, *tr[c.k + 4]):
                c.k += 4                    # cutting a corner
        pace = (WALK if d < 9.0 else HURRY if d < 20.0 else RUN) * c.pace
        if c.sees:
            c.k, c.way = tr.end - 1, []
            # (as near as she likes to come; or right up to you, if she's standing in everybody's way)
            ring = c.ring if c.pressed <= 0 and not c.tight else 2.0
            if d < ring:
                return c.x, c.z, 0.0
            return lx, lz, pace * min(1.0, 0.25 + (d - ring) / 1.6)
        if c.slow_t > 1.4 or (not c.way and c.k <= tr.base and tr.base > 0) or self._lost(c, tr):
            if self.asks < 2:
                self.asks += 1
                c.way, c.slow_t = self.w.path(c.x, c.z, lx, lz), 0.0
                c.k = tr.end - 1
                if not c.way:               # there's no way to her: she'd come if she could
                    self._done(c, 4.0)
                    return c.x, c.z, 0.0
        if c.way:
            while c.way and math.hypot(c.way[0][0] - c.x, c.way[0][1] - c.z) < 1.1:
                c.way.pop(0)
            if c.way:
                return (*c.way[0], pace)
        while c.k < tr.end - 1 and math.hypot(tr[c.k][0] - c.x, tr[c.k][1] - c.z) < 1.5:
            c.k += 1
        return (*tr[c.k], pace)

    def _tight(self, c, dx, dz):
        """Whether there's something close on both sides of her, facing that way."""
        d = math.hypot(dx, dz)
        if d < 1e-3:
            return False
        sx, sz = dz / d * 1.6, -dx / d * 1.6
        for on in (-0.9, 0.0, 0.9):         # (just in front of it and just past it are no better)
            x, z = c.x + dx / d * on, c.z + dz / d * on
            if not self.w.clear(x, z, x + sx, z + sz) and not self.w.clear(x, z, x - sx, z - sz):
                return True
        return False

    def _lost(self, c, tr):
        """She can't even see where you went from here (you mooed at her over a fence)."""
        if c.way or c.look_t < 0.34:
            return False
        x, z = tr[c.k]
        return math.hypot(x - c.x, z - c.z) > 3.0 and not self.w.clear(c.x, c.z, x, z)

    def _bolt(self, c, dt, players):
        if c.t <= 0:
            c.calm = 2.5
            self._done(c, self.rnd.uniform(1.0, 3.0))
            return c.x, c.z, 0.0
        if c.spread > 0 and self.rnd.random() < dt * 5.0:
            for o in self.cows:             # ... and the ones beside her go too
                if o is not c and math.hypot(o.x - c.x, o.z - c.z) < CATCHING:
                    self.bolt(o, c.dir, max(1.2, c.t), c.spread - 1)
        if c.slow_t > 0.35:                 # into something: off along it
            c.slow_t = 0.0
            for a in (0.8, -0.8, 1.6, -1.6, 2.4, -2.4, math.pi):
                if self.w.clear(c.x, c.z, c.x + math.sin(c.dir + a) * 4.0, c.z + math.cos(c.dir + a) * 4.0):
                    c.dir += a
                    break
        return c.x + math.sin(c.dir) * 5.0, c.z + math.cos(c.dir) * 5.0, RUN * c.pace

    def _along(self, c, pace):
        while c.way and math.hypot(c.way[0][0] - c.x, c.way[0][1] - c.z) < 1.3:
            c.way.pop(0)
        if c.slow_t > 2.5 and c.way:        # somebody's standing on it: near enough
            c.way.pop(0)
            c.slow_t = 0.0
        return (*c.way[0], pace * c.pace) if c.way else None

    def _home(self, c, dt, players):
        on = self._along(c, 3.4)
        if on is None or c.t <= 0:
            self._done(c)
            return c.x, c.z, 0.0
        return on

    def _out(self, c, dt, players):
        return self._along(c, WALK) or (c.x, c.z, 0.0)


# ---- the herd in a packet: six bytes a cow
def pack(cows, more=()):
    """cows: anything with x, z, yaw, state, lie. more: (x, z, yaw, a number to 255) for each loose thing."""
    b = b"".join(struct.pack("<hhBB", _cm(c.x), _cm(c.z), int(c.yaw % 360.0 / 1.40625) & 255, c.state | (8 if c.lie else 0))
                 for c in cows)
    b += b"".join(struct.pack("<hhBB", _cm(x), _cm(z), int(yaw % 360.0 / 1.40625) & 255, int(n) & 255) for x, z, yaw, n in more)
    return base64.b64encode(b).decode("ascii")


def _cm(v):
    return max(-32000, min(32000, int(round(v * 200.0))))


def unpack(s, n=None):
    """[(x, z, yaw, the last byte)], or None if it's not one of ours."""
    try:
        b = base64.b64decode(s, validate=True)
    except (ValueError, TypeError):
        return None
    if len(b) % 6 or (n is not None and len(b) != n * 6):
        return None
    return [(x / 200.0, z / 200.0, y * 1.40625, f) for x, z, y, f in struct.iter_unpack("<hhBB", b)]
