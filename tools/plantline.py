"""Playing both cows, the way out of the plant (breakowt/coopline.py), with the real keys: for the checks."""
import math

from breakowt import coopline as L
from breakowt.world import PLANT_BACK


class Solo:
    def __init__(self, app, g):
        self.app, self.g = app, g

    @property
    def c(self):
        return self.g.coop

    def step(self, n=1):
        for _ in range(n):
            self.app.step()

    def until(self, f, frames=400):
        for _ in range(frames):
            if f():
                return True
            self.app.step()
        return bool(f())

    def put(self, x, z, yaw=0.0, y=0.0):
        self.g.player.teleport(x, y, z, yaw)
        self.step(3)

    def tab(self):
        self.g.input("tab")
        self.step(4)

    def walk(self, on):
        from ursina import held_keys
        held_keys["w"] = int(on)

    def push_in(self):
        """Shove the trolley along its groove till it clicks in under the hooks."""
        self.put(L.TROLLEY_X, self.c.st["kt"] - 1.4, 0.0)
        self.walk(1)
        ok = self.until(lambda: self.c.st["kt"] == L.RAIL_Z, 500)
        self.walk(0)
        self.step(3)
        return ok

    def hop_up(self):
        self.put(L.TROLLEY_X + 1.5, self.c.st["kt"], 270.0)
        self.walk(1)
        self.step(5)
        self.g.input("space")
        self.step(12)
        self.walk(0)
        self.step(12)
        return self.g.player.y > 0.8

    def at(self):
        """How far down the room the cow you're in has got, on her hook."""
        ln = self.c._own().line
        return None if ln.riding is None else ln.riding[0] + ln.kl - ln.riding[1]

    def ride(self, tuck=True, stop_at=L.CORD_X - 0.5):
        """From the trolley, with the other cow on the pedal. Returns where she got to, or None if something had her off."""
        g = self.g
        g.player.yaw = 90.0
        g.input("e")
        if not self.until(lambda: self.at() is not None, 60):
            return None
        up = False
        for _ in range(1200):
            x = self.at()
            if x is None or x >= stop_at:
                break
            if tuck and not up and x > L.FENCE_X - 0.9:
                g.input("c")
                up = True
            self.app.step()
        return self.at()

    def incident(self):
        """All of it. Returns whether they've had one."""
        c = self.c
        if not self.push_in():
            return False
        self.tab()
        self.put(*L.PEDAL, 120.0)
        self.tab()
        for _ in range(6):                      # (the press has her about one time in three)
            if not self.hop_up():
                continue
            if self.ride() is not None:
                self.g.input("e")
                return self.until(lambda: c.st["ki"], 60)
            self.step(20)
        return False

    def out(self):
        """Both of them round the tables and out of the back door. (Walking it, for the first.)"""
        from ursina import held_keys
        p = self.g.player
        self.put(66.6, -34.3, 90.0)
        ok = True
        for x, z in ((70.6, -34.7), (74.4, PLANT_BACK), (78.4, PLANT_BACK)):
            for _ in range(200):
                if math.hypot(x - p.x, z - p.z) < 0.5:
                    break
                p.yaw = math.degrees(math.atan2(x - p.x, z - p.z))
                held_keys["w"] = 1
                self.app.step()
            else:
                ok = False
        held_keys["w"] = 0
        self.c.core.other.update(x=78.6, y=0.0, z=-39.0)
        self.step(6)
        return ok
