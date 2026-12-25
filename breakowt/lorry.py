"""Dale's cousin's cattle truck, driven the way a truck is; and the pickups, Chuck's and Dale's (Ride).

It goes where its back axle's pointing, so it can't slide sideways or turn on the spot (it used to do both, lining
itself up with the pasture gate). A Route is laid out as straights and bends; drive() takes the truck along one: easing
off for the bends, leaning on them a little, stopping without a jolt, and beeping if it's going backwards.
"""
from __future__ import annotations

import math

from ursina import time

AXLE = -1.65                # where the back axle is, along the truck from its middle
WHEELBASE = 5.05
DRIVE = 1.5                 # it keeps to this side of the drive: there's a bale against the other
TIGHTEST = 7.0              # metres: as tight as it turns
STEP = 0.05
PULL, BRAKE, GRIP = 1.9, 2.2, 2.4       # m/s2: away from a stop, to one, and sideways on a bend


class Route:
    """Where the back axle goes. x, z, heading: where the truck (its middle) starts. back: in reverse."""

    def __init__(self, x, z, heading, back=False, axle=AXLE):
        r = math.radians(heading)
        self.back, self.axle = back, axle
        self.x, self.z, self.h = x + math.sin(r) * axle, z + math.cos(r) * axle, r
        self.pts = [(self.x, self.z, self.h, 0.0)]      # (x, z, heading, how hard it's turning), every STEP metres

    def _go(self, bend):
        d = -STEP if self.back else STEP
        self.h += bend * STEP
        self.x += math.sin(self.h - bend * STEP / 2) * d
        self.z += math.cos(self.h - bend * STEP / 2) * d
        self.pts.append((self.x, self.z, self.h, bend))

    def straight(self, metres):
        for _ in range(round(metres / STEP)):
            self._go(0.0)
        return self

    def turn(self, degrees, radius=TIGHTEST):
        """Round to the right (or left: minus), winding the wheel on and off again."""
        a = math.radians(degrees)
        n = max(2, round(1.5 * abs(a) * radius / STEP))
        for i in range(n):
            u = (i + 0.5) / n
            self._go(a * 6 * u * (1 - u) / (n * STEP))
        return self

    def corner(self, degrees, radius, onto):
        """Straight on till it's time to turn, and round, to come out on the line through onto (x, z)."""
        d = -1.0 if self.back else 1.0
        probe = Route(0.0, 0.0, math.degrees(self.h), self.back, 0.0).turn(degrees, radius)
        ax, az, bx, bz = math.sin(self.h) * d, math.cos(self.h) * d, math.sin(probe.h), math.cos(probe.h)
        gap = (self.x + probe.x - onto[0]) * bz - (self.z + probe.z - onto[1]) * bx
        far = -gap / (ax * bz - az * bx)
        if far < -STEP:
            raise ValueError(f"too late to turn {degrees} onto {onto}: {far:.1f} m")
        return self.straight(far).turn(degrees, radius)

    def until(self, x, z):
        """Straight on till the truck's middle is level with here."""
        s, c = math.sin(self.h), math.cos(self.h)
        far = ((x - self.x) * s + (z - self.z) * c + self.axle) * (-1 if self.back else 1)
        if far < -STEP:
            raise ValueError(f"already {-far:.1f} m past {x, z}")
        return self.straight(far)

    @property
    def length(self):
        return (len(self.pts) - 1) * STEP

    def at(self, s):
        """The truck's middle, its heading in degrees, and how hard it's turning, s metres along."""
        i = max(0, min(len(self.pts) - 1, s / STEP))
        a, b, k = self.pts[int(i)], self.pts[min(len(self.pts) - 1, int(i) + 1)], i - int(i)
        x, z, h, c = (p + (q - p) * k for p, q in zip(a, b))
        return x - math.sin(h) * self.axle, z - math.cos(h) * self.axle, math.degrees(h), c

    def speeds(self, top, grip=GRIP, brake=BRAKE, end=0.0):
        """How fast to be going at each point: no faster than the bend there allows, or than it can stop from (end: how fast
        it's still going at the end of it)."""
        v = [min(top, math.sqrt(grip / abs(c)) if abs(c) > 1e-4 else top) for _, _, _, c in self.pts]
        v[-1] = min(v[-1], end)
        for i in range(len(v) - 2, -1, -1):
            v[i] = min(v[i], math.sqrt(v[i + 1] ** 2 + 2 * brake * STEP))
        return v


def to_the_gate():
    """Thursday: down the drive, a swing toward the yard, and back up to the pasture gate, tail first."""
    came = Route(DRIVE, 34.0, 180.0).straight(66.35).turn(-45)
    x, z, h, _ = came.at(came.length)
    return came, Route(x, z, h, back=True).turn(-45).straight(8.85 + DRIVE)


def to_the_plant(x, z):
    """And off, from the gate, round to the processing plant's big door."""
    return Route(x, z, 90.0).straight(26).turn(28).straight(8).turn(-28).straight(14.3)


# ---- the pickups. Chuck's is parked nose out at HOME; the drive's x 0, the road to the house z 23
HOME = (74.0, 36.0)
NOSE_IN = (73.2, 36.0)          # ... and nose in, when he's come back for his shoes: room to back out short of the fence
P_AXLE = -1.95                  # their back axle, from the middle
P_TIGHT = 3.6
P_GRIP, P_BRAKE, P_PULL = 5.0, 5.0, 4.0


def pickup_off():
    """Off to bowling: down to the road, along it, and up the drive."""
    return Route(*HOME, 180.0, axle=P_AXLE).corner(90, 5.0, (60.0, 23.0)).corner(90, 6.0, (0.9, 60.0)).until(0.9, 120.0)


def pickup_home():
    """And back again: down the drive, along the road, and in by the house."""
    return Route(-0.9, 110.0, 180.0, axle=P_AXLE).corner(-90, 6.0, (30.0, 23.0)).corner(-90, 4.4, NOSE_IN).until(*NOSE_IN)


def pickup_out():
    """Off again, having gone in nose first: backs out onto the road, then away."""
    out = Route(*NOSE_IN, 0.0, back=True, axle=P_AXLE).corner(-90, P_TIGHT, (60.0, 23.0))
    x, z, h, _ = out.at(out.length)
    return out, Route(x, z, h, axle=P_AXLE).corner(90, 6.0, (0.9, 60.0)).until(0.9, 120.0)


def dales(x, z, heading):
    """Dale, up the road from outside: onto the verge at an angle, or swinging right round across the gate."""
    if heading == 90:
        return Route(0.0, 119.0, 180.0, axle=P_AXLE).straight(7.0).turn(40, 7.0).corner(-130, 5.0, (x, z)).until(x, z)
    return Route(0.0, 124.0, 180.0, axle=P_AXLE).corner(heading - 180, 8.0, (x, z)).until(x, z)


class Ride:
    """A pickup going along a route, a step at a time. rolling: the speed it's already doing; end: what it's doing when it's
    gone (0: it stops there)."""

    def __init__(self, truck, route, top, rolling=0.0, end=0.0):
        self.truck, self.route = truck, route
        self.limit = route.speeds(top, P_GRIP, P_BRAKE, end)
        self.s, self.v, self.nod = 0.0, min(rolling, self.limit[0]), 0.0
        self.t = 0.0                    # since it stopped: it rocks on its springs

    def step(self, dt):
        """Returns whether it's got there."""
        truck, dt = self.truck, min(dt, 0.05)
        way = -1 if self.route.back else 1
        if self.s < self.route.length - 0.004:
            was = self.v
            self.v = max(0.2, min(self.limit[min(len(self.limit) - 1, int(self.s / STEP) + 1)], self.v + P_PULL * dt))
            self.s = min(self.route.length, self.s + self.v * dt)
            x, z, h, bend = self.route.at(self.s)
            push = way * (self.v - was) / max(dt, 1e-4)
            self.nod += (max(-5.0, min(5.0, push)) - self.nod) * min(1.0, dt * 5)
            truck.position = (x, 0, z)
            truck.rotation = (-0.3 * self.nod, h, -0.3 * way * bend * self.v ** 2)
            return False
        self.v = 0.0
        self.t += dt
        truck.rotation_x, truck.rotation_z = -0.3 * self.nod * math.exp(-5 * self.t) * math.cos(9 * self.t), 0.0
        if self.t < 0.7:
            return False
        truck.rotation_x = 0.0
        return True

    @property
    def pitch(self):
        """How fast its engine's going, for the loop."""
        return 0.95 + 0.04 * self.v


def revs(v, back=False):
    """How fast the engine loop plays at v m/s: up through each gear, then down a bit as it changes."""
    if back:
        return 0.9 + 0.13 * v
    for lo, hi in ((0.0, 2.4), (2.4, 5.2), (5.2, 11.0)):
        if v < hi:
            return (0.85 if lo == 0.0 else 1.02) + (0.55 if lo == 0.0 else 0.38) * (v - lo) / (hi - lo)
    return 1.4


def drive(g, truck, route, top, key="truck", rolling=0.0, watch=None):
    """A generator: along the route, a frame at a time, then a moment settling on its springs. rolling: the speed it's
    already doing. watch(k): every frame, how far along it is (0..1)."""
    limit = route.speeds(top)
    way = -1 if route.back else 1
    s, v, nod, rev = 0.0, rolling, 0.0, revs(rolling, route.back)
    if route.back:
        g.audio.loop("truck_beep", "loop_reversing", vol=0.4, pos=(truck.x, 1, truck.z), rng=70, group="sfx", fade=0.05)
    try:
        while s < route.length - 0.004:
            dt = min(0.05, time.dt)
            was = v
            v = max(0.15, min(limit[min(len(limit) - 1, int(s / STEP) + 1)], v + PULL * dt))
            s = min(route.length, s + v * dt)
            x, z, h, bend = route.at(s)
            truck.position, truck.rotation_y = (x, 0, z), h
            truck.roll(way * v * dt, way * math.degrees(math.atan(bend * WHEELBASE)))
            # the body dips its nose as it brakes, sits back as it pulls away, and leans out of a bend
            push = way * (v - was) / max(dt, 1e-4)
            nod += (max(-2.5, min(2.5, push)) - nod) * min(1.0, dt * 4)
            truck.body.rotation_x, truck.body.rotation_z = -0.45 * nod, -0.5 * way * bend * v * v
            rev += (revs(v, route.back) - rev) * min(1.0, dt * 6)
            g.audio.set_loop(key, pos=(x, 1, z), pitch=rev)
            if route.back:
                g.audio.set_loop("truck_beep", pos=(x, 1, z))
            if watch is not None:
                watch(s / route.length)
            yield None
    finally:
        if route.back:
            g.audio.stop_loop("truck_beep", 0.05)
    g.audio.play("air_brake", vol=0.6, pos=(truck.x, 0.6, truck.z), rng=60)
    t = 0.0
    while t < 0.8:
        t += min(0.05, time.dt)
        truck.body.rotation_x = -0.45 * nod * math.exp(-4 * t) * math.cos(8 * t)
        g.audio.set_loop(key, pitch=rev + (0.85 - rev) * min(1.0, t * 2.5))
        yield None
    truck.body.rotation = (0, 0, 0)
