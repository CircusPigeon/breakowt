"""Chuck's tractor in co-op: the one at the wheel drives it, and everybody sees it where she says it is.

SharedTractor is that much, for any level (coophay.py's has a load of hay on). FarmTractor is the one on the open farm
(coopherd.py): the key's in it, so anybody can get up and drive. It goes through the barn doors and the main gate, it can be heard
all over the farm, and cows get out of its way.

The driver's copy of the game runs it and sends where it is ("tc"); the host takes that as where it is.
"""
from __future__ import annotations

import math

from ursina import camera, destroy

from . import netproto
from .npc import ang_diff
from .vehicle import MAX_SPEED, Tractor
from .world import BARN, GATE_Z

HALF, BACK, NOSE = 1.15, -1.9, 2.05     # half its width, its back end and its nose
GATE_SPEED = 5.0                        # any slower and the chain on the main gate holds
BARN_DOORS, MAIN_GATE = 1, 2            # what it's been through, a bit each
WHEEL, DOWN = 3, 4                      # what a cow can ask for
FAR_OUT = 16.0                          # how far off the farm she can drive it


class SharedTractor(Tractor):
    """The story's tractor, that anybody's copy can draw and only the driver's drives."""

    SEAT = (0.0, 2.35, -0.55)

    def __init__(self, level):
        g = level.g
        super().__init__(g, g.world.tractor, on_smash=level.smashed)
        self.level = level
        self.knock = lambda k: None         # (the host sees what's been run over)
        w = g.world
        self.smashables = [("barn", [w.doors["barn_left"], w.doors["barn_right"]]),
                           ("gate", [w.doors["main_left"], w.doors["main_right"]])]
        self.least = {"gate": GATE_SPEED}
        self.seat.position = self.SEAT
        self.look_pitch = 0.0
        self.hands = False                  # you're the one at the wheel
        self.held_back = False              # ... but it's not going any further (the level's not on, or it's out)
        self.glide, self.glide_of = None, None      # somebody else's driving, smoothly (and whose)

    def place(self, x, z, yaw):
        self.x, self.z, self.yaw = x, z, yaw
        self.ent.position = (x, 0, z)
        self.ent.rotation_y = yaw

    def at(self, lx, lz):
        """The spot on the ground lx to the right of its middle and lz ahead."""
        r = math.radians(self.yaw)
        s, c = math.sin(r), math.cos(r)
        return self.x + c * lx + s * lz, self.z - s * lx + c * lz

    def inside(self, x, z):
        """(x, z) in its own space: how far to the right, and how far ahead."""
        r = math.radians(self.yaw)
        s, c = math.sin(r), math.cos(r)
        dx, dz = x - self.x, z - self.z
        return dx * c - dz * s, dx * s + dz * c

    def sit(self):
        """Into the seat: your eyes are its eyes."""
        g, p = self.g, self.g.player
        self.hands = True
        g.vehicle = self
        p.driving, p.galloping, p.speed = True, False, 0.0
        p.y = 0.0
        self.look_yaw, self.look_pitch = 0.0, 0.0
        self.eyes()
        if p.held:
            p.held.enabled = False

    def eyes(self):
        if not self.g.cam_free and camera.parent != self.seat:
            camera.parent = self.seat
            camera.position = (0, 0, 0)
            camera.rotation = (0, 0, 0)

    def stand(self):
        """Out of it again."""
        g, p = self.g, self.g.player
        self.hands = False
        g.vehicle = None
        p.driving = False
        if not g.cam_free:
            camera.parent = p.head
            camera.position = (0, 0, 0)
            camera.rotation = (0, 0, 0)
            camera.fov = p.fov_base
        if p.held:
            p.held.enabled = True

    def steering(self, dt):
        if not self.hands:
            return 0.0, 0.0
        thr, steer = super().steering(dt)
        return (min(0.0, thr) if self.held_back else thr), steer        # (she can still back up for somebody)

    def carry_driver(self, dt):
        if self.hands:
            self.eyes()
            super().carry_driver(dt)

    def take(self, tc):
        """This copy's driving it from here on."""
        if not self.active:
            self.active = True
            self.place(tc[0], tc[1], tc[2])
            self.speed, self.bumps = tc[3], 0

    def follow(self, c, wh, tc, dt, on=True):
        """Somebody else is driving (wh), or nobody is: go by what she says herself, with her own times. (What the host says, tc,
        is hers too, a moment older, and it's no ride at all on the back of something that goes along in jerks)"""
        self.active = False
        says = c.core.peers().get(wh) or {} if on and wh >= 0 else {}
        k = min(1.0, dt * 12)
        if says.get("tc") and says.get("at") is not None:
            if self.glide_of != wh:
                self.glide, self.glide_of = netproto.Glide(angles=(2,)), wh
            tc, k = self.glide.follow(says["at"], says["tc"][:4], dt), min(1.0, dt * 30)
        far = math.hypot(tc[0] - self.x, tc[1] - self.z) > 8.0
        x, z = (tc[0], tc[1]) if far else (self.x + (tc[0] - self.x) * k, self.z + (tc[1] - self.z) * k)
        self.place(x, z, tc[2] if far else self.yaw + ang_diff(tc[2], self.yaw) * k)
        self.speed = tc[3]
        if on:
            self.g.audio.set_loop("tractor", pos=(self.x, 1.5, self.z), pitch=0.8 + abs(self.speed) / MAX_SPEED * 0.5)
            self.smoke(dt, abs(self.speed) > 1.0)

    def puffing(self, dt):
        for pf in self.puffs:
            pf.update(dt)
        self.puffs = [pf for pf in self.puffs if pf.alive]


class FarmTractor:
    """The open farm's. It belongs to the level (coopherd.HerdLevel), which passes everything on to it."""

    LINES = {"yard_go": "That's my tractor. I'm right here, and that's my tractor.",
             "yard_gate": "MY GATE!"}

    def __init__(self, level):
        self.level, self.c, self.g = level, level.c, level.g
        self.tr = self.parked = None
        self.body = []
        self.mine = False           # you're at the wheel
        self.broke = 0              # what this copy's driven through
        self.was_on = self.was_broke = 0

    # ---------------------------------------------------------------- the host
    def start(self, st):
        t = self.g.world.tractor
        st.update(driver=-1, bumps=None, broke=0, fixed_t=0.0, heard_t=0.0, dive_cd=0.0,
                  tc=[*(self.parked or (t.x, t.z, t.rotation_y)), 0.0])

    def host(self, dt, players):
        c, st, tr = self.c, self.c.st, self.tr
        if tr is None:                          # (the farm's being built this very frame)
            return
        st["fixed_t"] = max(0.0, st["fixed_t"] - dt)
        w = st["driver"]
        if w not in players:
            w = st["driver"] = -1
        if w < 0:
            st["tc"][3] = 0.0
            return
        got = self._report() if w == c.my_id() else (c.core.peers().get(w) or {}).get("tc")
        if not got or len(got) < 6:
            return
        st["tc"] = [float(v) for v in got[:4]]
        x, z, yaw, v = st["tc"]
        ch, herd = c.chuck, self.level.herd
        if st["bumps"] is not None and got[4] > st["bumps"]:
            ch.hear((x, 0.0, z), 60.0, linger=6.0)
        st["bumps"] = got[4]
        new = int(got[5]) & ~st["broke"] if st["fixed_t"] <= 0 else 0      # (she may not have heard yet that he's put it back up)
        if new:
            st["broke"] |= new
            at = (BARN[0] + 12.0, BARN[2] - 3.0) if new & BARN_DOORS else (0.0, GATE_Z - 6.0)
            ch.hear((at[0], 0.0, at[1]), 200.0, linger=8.0)
            herd.scare(*at, 9.0)
            if new & MAIN_GATE:
                c._chuck_line("yard_gate", (ch.x, 0.0, ch.z))
        st["heard_t"] -= dt
        if abs(v) > 1.0 and st["heard_t"] <= 0:
            st["heard_t"] = 2.5
            if ch.hear((x, 0.0, z), 38.0, linger=4.0) and not st.get("told"):
                st["told"] = 1
                c._chuck_line("yard_go", (ch.x, 0.0, ch.z))
        r = math.radians(yaw)
        if v > 1.5:
            herd.scare(x + math.sin(r) * 4.0, z + math.cos(r) * 4.0, 3.6)
        for cow in herd.cows:                   # nobody ends up under it, or in it
            dx, dz = cow.x - x, cow.z - z
            if dx * dx + dz * dz > 16.0:
                continue
            lx, lz = dx * math.cos(r) - dz * math.sin(r), dx * math.sin(r) + dz * math.cos(r)
            room = HALF + 0.8
            if abs(lx) < room and BACK - 0.8 < lz < NOSE + 0.9:
                by = (room if lx >= 0 else -room) - lx
                cow.x, cow.z = self.level.ground.move(cow.x, cow.z, math.cos(r) * by, -math.sin(r) * by)
        for k in self.g.knockables:
            if not k["down"] and abs(v) > 1.0:
                lx, lz = tr.inside(k["x"], k["z"])
                if abs(lx) < HALF + 0.4 and BACK - 0.4 < lz < NOSE + 0.4:
                    c._set_knocked(k, True)
        # Chuck: out of its way if it's moving, and up beside it with his rope if it isn't
        st["dive_cd"] = max(0.0, st["dive_cd"] - dt)
        if ch.mode in ("off", "down", "lead"):
            return
        lx, lz = tr.inside(ch.x, ch.z)
        if v > 1.2 and st["dive_cd"] <= 0 and abs(lx) < HALF + 0.4 and 0.0 < lz < NOSE + 1.6:
            q = tr.at((1.0 if lx >= 0 else -1.0) * (HALF + 1.7), lz + 0.6)
            ch.x, ch.z = self.g.phys.resolve(*q, 0.42, ignore=ch.col)[:2]
            ch.path, ch.mode, ch.look_t, ch.marker = [], "look", 2.0, "!"
            ch._apply()
            st["dive_cd"] = 4.0
        elif abs(v) < 2.0 and ch.mode == "chase" and ch.target == w and math.hypot(ch.x - x, ch.z - z) < 2.9 and w not in c.invuln:
            c._catch(w)

    def asked(self, pid, code, p):
        st = self.c.st
        if code == WHEEL and st["driver"] < 0 and self._by_it(p):
            st["driver"], st["bumps"] = pid, None
        elif code == DOWN and st["driver"] == pid and abs(st["tc"][3]) < 1.5:
            st["driver"] = -1

    def caught(self, pid):
        if self.c.st["driver"] == pid:
            self.c.st["driver"] = -1

    def block(self):
        st = self.c.st
        t = st["tc"]
        return {"wh": st["driver"], "tc": [round(t[0], 2), round(t[1], 2), round(t[2] % 360, 1), round(t[3], 2)], "bk": st["broke"]}

    # ---------------------------------------------------------------- everyone
    def build(self):
        c, g, w = self.c, self.g, self.g.world
        for col in (w.colliders["tractor"], w.tractor_floor):
            col.enabled = False
            c.hidden.append(col)
        if self.parked is None:
            self.parked = (w.tractor.x, w.tractor.z, w.tractor.rotation_y)
        self.tr = SharedTractor(self)
        self.tr.place(*self.parked)
        self.mine, self.broke, self.was_on, self.was_broke = False, 0, 0, 0
        self.body = [(g.phys.add_dynamic(0, 0, 1.1, 0, 2.4, sight=False), lz) for lz in (0.9, -0.7)]
        self._body_to()

    def clear(self):
        g = self.g
        if self.tr is None:
            return
        if self.mine:
            self.tr.stand()
            self.mine = False
        for pf in self.tr.puffs:
            pf.remove()
        g.audio.stop_loop("tractor", 0.5)
        destroy(self.tr.seat)
        for col, _ in self.body:
            g.phys.remove(col)
        self.body = []
        self.tr.place(*self.parked)
        self.tr.ent.rotation_z = 0
        self.tr = None

    def smashed(self, name):
        """This copy's just driven through something: open here at once, and the host hears of it."""
        self.broke |= BARN_DOORS if name == "barn" else MAIN_GATE
        if name == "gate":
            self.g.world.chain.enabled = False

    def _report(self):
        tr = self.tr
        return [round(tr.x, 2), round(tr.z, 2), round(tr.yaw % 360, 1), round(tr.speed, 2), tr.bumps, self.broke]

    def _body_to(self):
        for col, lz in self.body:
            col.x, col.z = self.tr.at(0.0, lz)
            col.enabled = not self.mine

    def _by_it(self, p):
        if self.tr is None or p.get("y", 0.0) > 1.0:
            return False
        lx, lz = self.tr.inside(p["x"], p["z"])
        return abs(lx) < 3.6 and BACK - 1.2 < lz < NOSE + 1.2

    def local(self, dt, gs):
        g, p, tr = self.g, self.g.player, self.tr
        if tr is None:
            return
        wh, tc = gs.get("wh", -1), gs.get("tc") or [*self.parked, 0.0]
        mine = wh == self.c.my_id()
        if mine and not self.mine:
            tr.sit()
        elif self.mine and not mine:
            tr.stand()
            p.yaw = tr.yaw
            if gs.get("rp", -1) != self.c.my_id():
                q = g.phys.resolve(*tr.at(-2.3, -0.4), 0.55, include_dynamic=False)[:2]
            else:
                q = g.phys.resolve(*tr.at(-1.9, -0.4), 0.55, include_dynamic=False)[:2]     # (he's had her off it)
            p.teleport(q[0], 0.0, q[1], p.yaw)
        self.mine = mine
        if mine:
            tr.take(tc)
            tr.held_back = gs.get("ph") != "play" or max(tr.z - 86.0, tr.x - 80.0, -80.0 - tr.x, -78.0 - tr.z) > FAR_OUT
            tr.update(dt)
            p.x, p.y, p.z = tr.x, 0.0, tr.z
            p.crouching = False
        else:
            tr.follow(self.c, wh, tc, dt, on=wh >= 0)
            tr.puffing(dt)
        self._body_to()

    def send(self):
        return {"tc": self._report()} if self.mine and self.tr is not None and self.tr.active else {}

    def place_others(self, gs):
        c, tr, wh = self.c, self.tr, gs.get("wh", -1)
        if tr is None or wh < 0 or wh == c.my_id():
            return
        x, z = tr.at(0.0, -0.95)
        r = c.remotes.get(wh)
        if r is not None:
            r.x, r.y, r.z = x, 0.78, z
            r.model.setPos(x, 0.78, z)
            r.model.setH(-tr.yaw)
        if c.solo and c.core.other:
            c.core.other.update(x=tr.x, y=0.0, z=tr.z, yaw=tr.yaw, spd=0.0)

    def action(self, gs):
        p = self.g.player
        if gs.get("wh", -1) < 0 and self._by_it({"x": p.x, "y": p.y, "z": p.z}):
            return WHEEL, "[E] Drive the tractor"
        return None

    def key(self, key, gs):
        if not self.mine or self.tr is None:
            return False
        if key == "e":
            if abs(self.tr.speed) > 1.4:
                self.g.ui.toast("Stop first.")
            else:
                self.level.ask(DOWN)
            return True
        return key in ("space", "c", "q", "r", "g", "x", "left mouse down")

    def show(self, gs):
        g, w, tr = self.g, self.g.world, self.tr
        if tr is None:
            return
        on, bk = int(gs.get("wh", -1) >= 0), int(gs.get("bk", 0))
        pos = (tr.x, 1.5, tr.z)
        if on and not self.was_on:
            g.audio.play("tractor_start", vol=1.0, pos=pos, rng=70)
            g.audio.loop("tractor", "loop_tractor", vol=0.6, pos=pos, rng=70, group="sfx")
        elif self.was_on and not on:
            g.audio.stop_loop("tractor", 0.8)
        if bk & BARN_DOORS and not self.was_broke & BARN_DOORS:
            for k in ("barn_left", "barn_right"):
                w.doors[k].set_open(True)
            if not self.mine:
                g.audio.play("gate_smash", vol=1.0, pos=(22.0, 2.0, BARN[2]), rng=80)
                g.audio.play("wood_crack", vol=0.8, pos=(22.0, 2.0, BARN[2]), rng=80)
        if bk & MAIN_GATE and not self.was_broke & MAIN_GATE and not self.mine:
            g.audio.play("gate_smash", vol=1.0, pos=(0.0, 1.5, GATE_Z), rng=90)
        if self.was_broke & MAIN_GATE and not bk & MAIN_GATE:
            self.broke &= ~MAIN_GATE            # (he's put it back up)
        self.was_on, self.was_broke = on, bk
