"""Smoke: soft puffs that swell, drift and thin out, for the tractor's pipe and the plant's chimney.

They were solid grey balls (you could count the sides), which is what a cow riding behind the pipe had to look round.
A puff thins away as it comes up to your eyes, so you can always see where you're going."""
from __future__ import annotations

import math
import random

from ursina import Entity, camera, destroy

from .engine.assets import tex
from .engine.meshbuilder import MeshBuilder
from .engine.shading import FARM_SHADER, SHADOW_MASK

CLOSE = (1.0, 4.5)      # metres from your eyes: gone, and all there


def puff_size(k):
    """How far it's swelled, 0 to 1, k of the way through its life: fast out of the pipe, then slower and slower."""
    return 1 - (1 - max(0.0, min(1.0, k))) ** 2.2


def puff_alpha(k):
    """How thick it is, 0 to 1: it's there almost at once, and thins to nothing with no jump at the end."""
    k = max(0.0, min(1.0, k))
    return min(1.0, k / 0.1) * (1 - k) ** 1.5


class Puff:
    def __init__(self, pos, start=0.2, end=1.1, life=1.7, rise=1.3, drift=(0.35, 0.1), col=(0.5, 0.5, 0.52), alpha=0.5):
        from .life import _fade_entity
        self.e = Entity(position=pos, billboard=True)
        # (each one turned its own way, so you don't see the same cloud over and over)
        self.q = Entity(parent=self.e, model=MeshBuilder().quad((0, 0, 0), (1, 1), double=True).build(), texture=tex("smoke"),
                        shader=FARM_SHADER, rotation_z=random.uniform(0, 360))
        _fade_entity(self.q)
        self.q.hide(SHADOW_MASK)
        self.start, self.end, self.life, self.rise = start, end, life, rise * random.uniform(0.85, 1.15)
        self.drift = [d + random.uniform(-0.12, 0.12) for d in drift]
        self.col, self.alpha = col, alpha
        self.t, self.alive = 0.0, True
        self.update(0.0)

    def update(self, dt):
        self.t += dt
        k = self.t / self.life
        if k >= 1.0:
            self.remove()
            return
        slow = 1 - 0.55 * k             # (it loses its push as it goes up)
        self.e.position += (self.drift[0] * dt, self.rise * slow * dt, self.drift[1] * dt)
        self.e.scale = self.start + (self.end - self.start) * puff_size(k)
        d = math.dist(tuple(camera.world_position), tuple(self.e.position))
        near = max(0.0, min(1.0, (d - CLOSE[0]) / (CLOSE[1] - CLOSE[0])))
        self.q.color = (*self.col, self.alpha * puff_alpha(k) * near)

    def remove(self):
        if self.alive:
            destroy(self.e)
        self.alive = False


class Chimney:
    """A chimney with something burning under it, for a minute."""

    def __init__(self, pos):
        self.pos, self.puffs = pos, []
        self.t, self.spawn, self.alive = 0.0, 0.0, True

    def update(self, dt):
        self.t += dt
        self.spawn -= dt
        if self.spawn <= 0 and self.t < 60:
            self.spawn = 0.3
            self.puffs.append(Puff(self.pos, start=0.9, end=7.0, life=8.0, rise=1.7, drift=(0.75, 0.15),
                                   col=(0.36, 0.35, 0.37), alpha=0.6))
        for pf in self.puffs:
            pf.update(dt)
        self.puffs = [pf for pf in self.puffs if pf.alive]

    def remove(self):
        for pf in self.puffs:
            pf.remove()
        self.puffs, self.alive = [], False
