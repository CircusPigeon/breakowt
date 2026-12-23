"""Dale. All week he's an email, a hat and a moustache; on Sunday he turns up.

Which Dale depends on Friday (story flag "dale_cancelled", set at Chuck's computer):

    you answered his email      he's read it, and he's driven over to have it out with Chuck about the raisins. The two
                                of them stand in the yard and argue, and neither has eyes for a cow.
    you left it alone           he's six hours early for the barbecue, hungry, and parked across the main gate. The
                                tractor has to shift his truck: ram it, back up, ram it again.

Either way he watches the showdown from the road.
"""
from __future__ import annotations

import math
import random

from ursina import Entity, destroy

from . import models
from .engine.assets import tex
from .engine.meshbuilder import MeshBuilder
from .engine.shading import FARM_SHADER
from .npc import Walker

ARGUE_CHUCK = (40.0, 0, 18.0)       # in the yard, on his way round from the house
ARGUE_DALE = (42.4, 0, 18.4)
WATCH = (-6.3, 0, 88.0)             # outside the fence, left of the gate
PARKED = (-10.2, 92.6, 205)         # his truck on the verge, when he's come to argue

ARGUMENT = [
    ("dale", "\"It has RAISINS in it, Dale.\" In CAPITALS, Charles!"),
    ("chuck", "I never wrote that! I LIKE raisins!"),
    ("dale", "Do you?"),
    ("chuck", "...I don't MIND 'em."),
    ("dale", "Nine years you been eatin' that potato salad."),
    ("chuck", "Nine years I been eatin' AROUND 'em, Dale!"),
    ("dale", "So it's TRUE!"),
    ("chuck", "That ain't what I SAID!"),
    ("dale", "A raisin is just a grape that's been through somethin', Charles."),
    ("chuck", "Did you practise that?"),
    ("dale", "In the truck."),
    ("chuck", "And I ain't a VEGETARIAN! Look at me!"),
    ("dale", "That's what I said! I said, that don't sound like Charles. And THEN I got to the raisins."),
    ("chuck", "Somebody got in my COMPUTER, Dale!"),
    ("dale", "Who? WHO, Charles? The COWS?"),
    ("chuck", "...They been LOOKIN' at me funny."),
    ("dale", "Don't you change the subject."),
    ("dale", "It was my mama's recipe."),
    ("chuck", "I KNOW it was your mama's recipe, Dale. Nobody had the heart."),
    ("dale", "..."),
    ("dale", "NOBODY? Who's NOBODY? Who ELSE?"),
    ("chuck", "...The church."),
]
WAITING = ["Take your time, buddy! Low and slow!", "Is she s'posed to be UP?", "That's good tenderizin', Chuck!",
           "I'm gettin' real hungry here, buddy!", "I brought my own FORK!"]
SIDING = ["That's it, cow! Get him in the KIDNEY!", "Ask him about the RAISINS!"]


class Dale(Walker):
    def __init__(self, g, pos, yaw=0.0):
        super().__init__(g, pos[0], pos[2], yaw, 0.42)
        self.name = "Dale"
        self.model = models.FarmerModel(outfit="dale")
        self.model.set_tool("salad")
        self.col = g.phys.add_dynamic(self.x, self.z, 0.42, 0, 1.9, owner=self)
        self.pose = "idle"
        self.alive = True
        self._apply()

    def _apply(self):
        self.model.position = (self.x, self.y, self.z)
        self.model.rotation_y = self.yaw
        self.col.x, self.col.z = self.x, self.z

    def teleport(self, pos, yaw=None):
        self.x, self.y, self.z = pos
        self.path = []
        self.face_target = None
        if yaw is not None:
            self.yaw = yaw
        self._apply()

    def update(self, dt):
        spd = self._step(dt, self.col)
        self._apply()
        pose = ("run" if self.walk_speed > 3.5 else "walk") if self.path else self.pose
        self.model.animate(dt, spd if self.path else 0.0, pose)

    def say(self, text, force=False):
        kind = "question" if text.endswith("?") else "angry" if text.endswith("!") else \
            "short" if len(text) < 18 else "medium" if len(text) < 45 else "long"
        g = self.g
        g.audio.play(f"farmer_{kind}_{random.randrange(2)}", vol=1.0, pitch=0.8, pos=(self.x, 1.7, self.z), rng=60,
                     group="voice")
        if force or math.hypot(g.player.x - self.x, g.player.z - self.z) < 38:
            g.ui.bark_line(text, "Dale")

    def remove(self):
        if self.alive:
            self.alive = False
            self.g.phys.remove(self.col)
            destroy(self.model)


class Argument:
    """Chuck and Dale in the yard. A line waits until you're near enough to hear it, so you never miss one."""

    def __init__(self, g, dale):
        self.g, self.f, self.dale = g, g.farmer, dale
        self.i, self.t = 0, 1.0
        self.alive = True
        self.noticed = False        # you've walked right up to them
        self.two = False            # there are two Dales

    def update(self, dt):
        g, f, d = self.g, self.f, self.dale
        if not self.alive or g.cutscene:
            return
        self.t -= dt
        p = g.player
        near = math.hypot(p.x - f.x, p.z - f.z)
        if near < 9 and p.disguised and not self.two and self.t < 1.5:
            self.two = True
            f.say("Dale? ...Then who am I TALKIN' to?", force=True)
            self.t = 3.4
            return
        if near < 5 and not p.disguised and not self.noticed and self.t < 1.5:
            self.noticed = True
            f.say("Not NOW, forty-seven!", force=True)
            self.t = 2.6
            return
        if self.t > 0:
            return
        if self.two is True:
            self.two = "done"
            d.say("Don't you look at him, Charles. You look at ME.", force=True)
            self.t = 3.6
            return
        if self.i >= len(ARGUMENT):
            f.pose = d.pose = "idle"        # nothing left to say, and neither of them is leaving first
            return
        if near > 36:
            f.pose = d.pose = "talk"
            return
        who, text = ARGUMENT[self.i]
        self.i += 1
        (f if who == "chuck" else d).say(text)
        f.pose = "point" if who == "chuck" and text.isupper() else "talk" if who == "chuck" else "idle"
        d.pose = "talk" if who == "dale" and text != "..." else "idle"
        self.t = max(2.4, 1.3 + len(text) * 0.055)

    def remove(self):
        self.alive = False


class DaleTruck:
    """His pickup. Parked across the gate it takes two good rams: the first turns it, the second puts it in the
    ditch."""
    #         x     z     yaw  roll  y
    ACROSS = [(0.6, 89.8, 90, 0, 0.0), (0.9, 91.2, 72, 0, 0.0), (9.6, 105.5, 35, 90, 1.2)]
    HARD = 4.2          # m/s: any slower and it only dents the paint

    def __init__(self, g, pos, yaw):
        self.g = g
        self.ent = models.pickup_model(color_=(0.24, 0.42, 0.52, 1), sticker="bumper_dale", load="grill", position=pos,
                                       rotation_y=yaw)
        self.col = None
        self.stage = None       # how far it's been shoved (0-2) once it's across the gate
        self.move = None
        self.cd = 0.0
        self.alive = True

    def place(self, x, z, yaw, roll=0.0, y=0.0):
        self.ent.position = (x, y, z)
        self.ent.rotation = (0, yaw, roll)

    def _collide(self):
        g = self.g
        if self.col is not None:
            g.phys.remove(self.col)
        e = self.ent
        r = math.radians(e.rotation_y)
        fx, fz = math.sin(r), math.cos(r)
        # the model runs from 3.4 m behind its origin to 2.4 m in front of it, 2.5 m wide
        cx, cz = e.x - fx * 0.47, e.z - fz * 0.47
        hw, hl = 1.24, 2.9
        ex, ez = abs(fz) * hw + abs(fx) * hl, abs(fx) * hw + abs(fz) * hl
        self.col = g.phys.add_box(cx - ex, cx + ex, cz - ez, cz + ez, 0, 2.3, sight=False, tag="dale_truck")

    def arrive(self, x, z, yaw, dur=2.6):
        """Up the road and into its place. Generator."""
        from ursina import time
        g = self.g
        x0, z0, yaw0 = self.ent.x, self.ent.z, self.ent.rotation_y
        g.audio.loop("dale_truck", "loop_truck", vol=0.9, pos=(x0, 1, z0), rng=90, group="sfx", pitch=1.15)
        turn = ((yaw - yaw0 + 180) % 360) - 180
        t = 0.0
        while t < dur:
            t = min(dur, t + time.dt)
            k = t / dur
            e = 1 - (1 - k) ** 2                    # brakes all the way in
            s = max(0.0, (k - 0.45) / 0.55)
            s = s * s * (3 - 2 * s)                 # and swings round at the end
            self.place(x0 + (x - x0) * s, z0 + (z - z0) * e, yaw0 + turn * s)
            g.audio.set_loop("dale_truck", pos=(self.ent.x, 1, self.ent.z), pitch=1.15 - 0.4 * k)
            yield None
        g.audio.stop_loop("dale_truck", 0.6)
        self._collide()

    def across(self):
        self.stage = 0
        self.place(*[self.ACROSS[0][i] for i in (0, 1, 2)])
        self._collide()

    @property
    def blocking(self):
        return self.stage is not None and self.stage < 2

    def ram(self, tr):
        """Has the tractor's nose just met it? 'shove', 'dent' or None."""
        if not self.blocking or self.cd > 0 or self.col is None:
            return None
        r = math.radians(tr.yaw)
        nx, nz = tr.x + math.sin(r) * 2.3, tr.z + math.cos(r) * 2.3
        c = self.col
        if not (c.x0 - 0.3 <= nx <= c.x1 + 0.3 and c.z0 - 0.3 <= nz <= c.z1 + 0.3) or tr.speed < 0.8:
            return None
        g = self.g
        self.cd = 0.5
        if tr.speed < self.HARD:
            tr.speed = -1.0
            tr.shake = 0.3
            tr.bump_cd = 0.6
            g.audio.play("thump", vol=0.9)
            return "dent"
        tr.speed = -2.5
        tr.shake = 0.8
        tr.bump_cd = 0.6
        g.audio.play("crash", vol=1.0)
        g.audio.play("metal_clang", vol=0.8, pitch=0.7)
        a = self.ACROSS[self.stage]
        self.stage += 1
        self.move = [0.0, a, self.ACROSS[self.stage]]
        b = self.ACROSS[self.stage]
        self.place(*b)
        self._collide()                 # out of the way at once; the eye catches up below
        self.place(*a)
        return "shove"

    def update(self, dt):
        self.cd = max(0.0, self.cd - dt)
        if self.move:
            self.move[0] = t = min(1.0, self.move[0] + dt / (0.4 if self.stage < 2 else 0.8))
            a, b = self.move[1:]
            k = 1 - (1 - t) ** 2
            v = [a[i] + (b[i] - a[i]) * k for i in range(5)]
            v[4] += math.sin(t * math.pi) * (0.15 if self.stage < 2 else 1.1)
            self.place(*v)
            if t >= 1.0:
                self.move = None
                if self.stage == 2:
                    self.g.audio.play("gate_smash", vol=0.8, pos=(b[0], 1, b[1]), rng=60)

    def remove(self):
        if self.alive:
            self.alive = False
            self.g.audio.stop_loop("dale_truck", 0.2)
            if self.col is not None:
                self.g.phys.remove(self.col)
            destroy(self.ent)


class Salad:
    """The good potato salad, on its way to Chuck."""

    def __init__(self, start, target, flight=0.9):
        self.a, self.b, self.T, self.t = start, target, flight, 0.0
        mb = MeshBuilder()
        models.salad_bowl(mb)
        self.ent = Entity(model=mb.build(solid_rect=models.WHITE), texture=tex("atlas"), shader=FARM_SHADER,
                          position=start, scale=1.3)
        self.alive = True

    def update(self, dt):
        self.t = min(self.T, self.t + dt)
        k = self.t / self.T
        self.ent.position = (self.a[0] + (self.b[0] - self.a[0]) * k,
                             self.a[1] + (self.b[1] - self.a[1]) * k + 5.0 * k * (1 - k),
                             self.a[2] + (self.b[2] - self.a[2]) * k)
        self.ent.rotation_x += dt * 420
        if self.t >= self.T:
            self.remove()

    def remove(self):
        if self.alive:
            self.alive = False
            destroy(self.ent)
