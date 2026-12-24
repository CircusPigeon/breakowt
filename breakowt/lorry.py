"""Dale's cousin's cattle truck, driven the way a truck is.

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

    def __init__(self, x, z, heading, back=False):
        r = math.radians(heading)
        self.back = back
        self.x, self.z, self.h = x + math.sin(r) * AXLE, z + math.cos(r) * AXLE, r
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

    @property
    def length(self):
        return (len(self.pts) - 1) * STEP

    def at(self, s):
        """The truck's middle, its heading in degrees, and how hard it's turning, s metres along."""
        i = max(0, min(len(self.pts) - 1, s / STEP))
        a, b, k = self.pts[int(i)], self.pts[min(len(self.pts) - 1, int(i) + 1)], i - int(i)
        x, z, h, c = (p + (q - p) * k for p, q in zip(a, b))
        return x - math.sin(h) * AXLE, z - math.cos(h) * AXLE, math.degrees(h), c

    def speeds(self, top):
        """How fast to be going at each point: no faster than the bend there allows, or than it can stop from."""
        v = [min(top, math.sqrt(GRIP / abs(c)) if abs(c) > 1e-4 else top) for _, _, _, c in self.pts]
        v[-1] = 0.0
        for i in range(len(v) - 2, -1, -1):
            v[i] = min(v[i], math.sqrt(v[i + 1] ** 2 + 2 * BRAKE * STEP))
        return v


def to_the_gate():
    """Thursday: down the drive, a swing toward the yard, and back up to the pasture gate, tail first."""
    came = Route(DRIVE, 34.0, 180.0).straight(66.35).turn(-45)
    x, z, h, _ = came.at(came.length)
    return came, Route(x, z, h, back=True).turn(-45).straight(8.85 + DRIVE)


def to_the_plant(x, z):
    """And off, from the gate, round to the processing plant's big door."""
    return Route(x, z, 90.0).straight(26).turn(28).straight(8).turn(-28).straight(14.3)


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
