"""Getting out of the plant, at the start of the last level (cooptruck.py asks this for it).

They're in the holding pen, and the back door only ever unlocks in an emergency. The board on the wall says there hasn't
been one in 4,212 days. So they have one. The rail overhead carries its hooks down the room while a cow stands on the
pedal; the other gets up on the trolley, takes a hook in her teeth and rides it out over the fence, legs up, and past
the press that stamps GRADE A on whatever goes by, to the emergency cord, which hangs too high for anybody with her feet
on the floor. She can't say a word with her mouth full, so whoever's on the pedal has to watch, and stop her short of the
press when it's coming.

In c.st: kt where the trolley is along its groove, kr whether the line's running, kl how far it's run, kg who's on it
([cow, where she bit, kl when she did]), kp the press's clock, ki whether there's been an incident, ko the pen's gate.
Each copy of the game works out what happens to its own cow up there from what it's drawing, and tells the host.
"""
from __future__ import annotations

import math

from ursina import Entity, scene

from . import models
from .engine.assets import tex
from .engine.meshbuilder import MeshBuilder
from .engine.shading import FARM_SHADER
from .player import EYE

RAIL_Z, TIP = -41.0, 2.97                   # the rail of hooks, and how high the hooks' points are
HOOK_X, HOOK_GAP, HOOKS = 57.6, 1.75, 10    # (world.build_plant_inside hangs them)
SPEED = 1.15
TROLLEY_X, TROLLEY = 59.0, (1.5, 0.9, 0.93)     # it runs north and south in a groove; how wide, deep and high it is
TRACK = (-46.4, -36.4)
UNDER = 0.6                                 # this close to the rail's near enough under it
ROLL = 0.9
STICKS = 1.5                                # it clicks in under the rail, and takes this long a push to shift again
PEDAL, PEDAL_R = (57.8, -33.7), 1.2
COAST = 16.0                                # with one cow left in the game, the line runs on this long without her
FENCE_X, FENCE_H = 65.0, 1.45
MOUTH = (0.0, -0.185, 0.775)                # on her head
GATE = (-37.3, -34.9)                       # the pen's gate, in the fence at the back door's end
PRESS_X, PRESS_R, PRESS_Z = 68.6, 0.75, -38.5
PRESS_EVERY, PRESS_EVERY_SOLO = 3.8, 6.0
PRESS_DOWN, PRESS_WARN = 0.8, 1.7           # how long it stays out, and how long before it's back in the lamp comes on
CORD_X, CORD_R = 72.2, 1.0
END_X = 74.4
REACH = 1.15
FRONT, BACK = 0.65, 0.45                    # how near the fence her mouth is when her hooves would catch on it, and past it
REAR = 2.75                                 # how far behind her mouth the back of her is with her legs up, near enough
HANG, UP = 62.0, 1.0                        # how steeply she hangs by her teeth, and with her legs up
TUCK, TUCK_REST = 1.7, 0.8                  # how long she can hold her legs up, and before she can again
BITE, LET, FENCE, STAMP, END, CORD, LATCH = 21, 22, 23, 24, 25, 26, 27      # what a cow can ask for
STEEL, DARK, RED, YELLOW = (0.72, 0.75, 0.79, 1), (0.3, 0.32, 0.35, 1), (0.8, 0.1, 0.08, 1), (0.95, 0.76, 0.16, 1)


def hook_near(x, kl):
    """Where the hook nearest x is."""
    first = HOOK_X + kl % HOOK_GAP
    k = max(0, min(HOOKS - 1, round((x - first) / HOOK_GAP)))
    return first + k * HOOK_GAP


def press_out(kp, every):
    """How far out the press is (0 to 1), and whether its lamp's on."""
    if kp <= 0:
        return 0.0, False
    left = every - kp % every
    out = 0.0 if left > PRESS_DOWN else min(1.0, (PRESS_DOWN - left) / 0.1, left / 0.25)
    return out, left < PRESS_WARN


def _pipe(mb, a, b, r, col):
    """A round bar from a to b, along x, y or z."""
    d = [q - p for p, q in zip(a, b)]
    L = math.hypot(*d)
    rot = (0, 0, 0) if abs(d[1]) > 1e-6 else ((90, 0, 0) if abs(d[2]) > 1e-6 else (0, 0, -90))
    lo = tuple(min(p, q) for p, q in zip(a, b))
    mb.cylinder(lo, r, L, color=col, segs=8, rot=rot)


def _picture(name, pos, size, yaw, parent=None):
    return Entity(parent=scene if parent is None else parent, model="quad", texture=tex(name), shader=FARM_SHADER,
                  position=pos, scale=size, rotation_y=yaw)


def make_trolley():
    from .coop import _ent
    mb = MeshBuilder()
    w, d, h = TROLLEY
    mb.box((0, h - 0.03, 0), (w, 0.06, d), color=STEEL, uv_rect=models.WHITE)
    mb.box((0, 0.36, 0), (w - 0.14, 0.04, d - 0.14), color=STEEL, uv_rect=models.WHITE)
    for sx in (-1, 1):
        for sz in (-1, 1):
            x, z = sx * (w / 2 - 0.07), sz * (d / 2 - 0.07)
            mb.box((x, h / 2 + 0.04, z), (0.06, h - 0.14, 0.06), color=STEEL, uv_rect=models.WHITE)
            mb.cylinder((x - 0.02, 0.09, z), 0.09, 0.04, color=(0.1, 0.1, 0.11, 1), segs=10, rot=(0, 0, -90))
    return _ent(mb)


def make_pen():
    """The holding pen's fence across the room, with a gap where the gate goes."""
    from .coop import _ent
    mb = MeshBuilder()
    for z0, z1 in ((-49.8, GATE[0]), (GATE[1], -32.2)):
        for y in (0.35, 0.72, 1.09, FENCE_H):
            _pipe(mb, (FENCE_X, y, z0), (FENCE_X, y, z1), 0.03, STEEL)
        n = max(1, round((z1 - z0) / 2.2))
        for k in range(n + 1):
            z = z0 + (z1 - z0) * k / n
            z = min(max(z, -49.76), -32.24)
            _pipe(mb, (FENCE_X, 0.0, z), (FENCE_X, FENCE_H + 0.04, z), 0.045, STEEL)
    return _ent(mb)


def make_pen_gate():
    """It slides along behind the fence. (Its middle's at the origin.)"""
    from .coop import _ent
    mb = MeshBuilder()
    half = (GATE[1] - GATE[0]) / 2
    for y in (0.3, 0.84, 1.38):
        _pipe(mb, (0, y, -half), (0, y, half), 0.03, YELLOW)
    for k in range(5):
        z = -half + 0.04 + (2 * half - 0.08) * k / 4
        _pipe(mb, (0, 0.3, z), (0, 1.38, z), 0.03, YELLOW)
    mb.box((0.06, 0.95, -half + 0.12), (0.06, 0.1, 0.3), color=RED, uv_rect=models.WHITE)
    return _ent(mb)


def make_pedal():
    from .coop import _ent
    base = MeshBuilder()
    base.box((0, 0.06, 0), (1.0, 0.06, 0.8), color=DARK, uv_rect=models.WHITE)
    base.box((0, 0.13, 0.42), (1.0, 0.2, 0.06), color=DARK, uv_rect=models.WHITE)
    e = _ent(base, position=(PEDAL[0], 0, PEDAL[1]))
    top = MeshBuilder()
    top.box((0, 0, -0.36), (0.9, 0.05, 0.7), color=YELLOW, uv_rect=models.WHITE)
    for k in range(4):
        top.box((0, 0.03, -0.12 - 0.16 * k), (0.8, 0.02, 0.05), color=(0.15, 0.14, 0.12, 1), uv_rect=models.WHITE)
    e.tread = Entity(parent=e, position=(0, 0.17, 0.38), rotation_x=-9)     # (hinged at the back)
    models.part(e.tread, top)
    return e


def make_press():
    """The machine that stamps them. Its ram comes out over the line, sideways on."""
    from .coop import _ent
    mb = MeshBuilder()
    mb.box((0, 1.25, 0), (1.5, 2.5, 1.5), color=(0.42, 0.5, 0.48, 1), uv_rect=models.WHITE)
    mb.box((0, 2.55, 0), (1.6, 0.1, 1.6), color=DARK, uv_rect=models.WHITE)
    mb.box((0, 0.08, 0), (1.64, 0.16, 1.64), color=DARK, uv_rect=models.WHITE)
    mb.cylinder((0, 1.75, -0.92), 0.2, 0.2, color=DARK, segs=14, rot=(90, 0, 0))
    e = _ent(mb, position=(PRESS_X, 0, PRESS_Z))
    ram = MeshBuilder()
    ram.cylinder((0, 0, -0.35), 0.11, 1.6, color=STEEL, segs=12, rot=(90, 0, 0))
    ram.cylinder((0, 0, -0.45), 0.55, 0.12, color=DARK, segs=22, rot=(90, 0, 0))
    e.ram = Entity(parent=e, position=(0, 1.75, -0.75))
    models.part(e.ram, ram)
    _picture("stamp_grade_a", (0, 0, -0.456), (0.98, 0.98), 0, parent=e.ram)
    lamp = MeshBuilder()
    lamp.sphere((0, 0, 0), 0.13, color=(1.0, 0.45, 0.08, 1), segs=10, rings=6)
    e.lamp = models.part(e, lamp)
    e.lamp.position = (0, 2.7, -0.5)
    return e


def make_cord():
    """The emergency stop: a red cord off the ceiling with a handle on the end, beside the rail."""
    from .coop import _ent
    mb = MeshBuilder()
    mb.cylinder((0, 2.86, 0), 0.018, 3.1, color=RED, segs=6)
    mb.cylinder((-0.17, 2.82, 0), 0.045, 0.34, color=RED, segs=10, rot=(0, 0, -90))
    return _ent(mb, position=(CORD_X, 0, RAIL_Z - 0.42))


def make_cord_sign():
    """Its sign, on a board of its own beside it (hung on the cord, the cord ran down through the words)."""
    from .coop import _ent
    mb = MeshBuilder()
    w, h, y = 1.3, 0.7, 3.5
    mb.box((0, y, 0), (w + 0.06, h + 0.06, 0.04), color=DARK, uv_rect=models.WHITE)
    for sx in (-1, 1):
        mb.cylinder((sx * 0.5, y + h / 2, 0), 0.015, 5.98 - y - h / 2, color=DARK, segs=6)
    e = _ent(mb, position=(CORD_X, 0, RAIL_Z - 1.45), rotation_y=90)
    _picture("sign_estop", (0, y, -0.026), (w, h), 0, parent=e)
    return e


class Line:
    """The plant's half of TruckLevel."""

    def __init__(self, level):
        self.lvl, self.c, self.g = level, level.c, level.g
        self.built = False
        self.kl = 0.0               # how far the line's run, as this copy draws it
        self.riding = self.fell = None
        self.pid = None
        self.tuck = self.tuck_cd = self.asked_t = self.hang_t = self.up = 0.0
        self.hung = set()

    # ---------------------------------------------------------------- the host's rules
    def start(self, st):
        st.update(kt=TRACK[0], kr=0, kl=0.0, kg=[], kp=0.0, ki=0, ko=0, coast=0.0, pedal=0, stick=0.0)

    def every(self):
        return PRESS_EVERY_SOLO if self.c.solo else PRESS_EVERY

    def host(self, dt, players, n, play):
        st = self.c.st
        st["kg"] = [r for r in st["kg"] if r[0] in players]
        up = {r[0] for r in st["kg"]}
        st["pedal"] = int(any(math.hypot(p["x"] - PEDAL[0], p["z"] - PEDAL[1]) < PEDAL_R for pid, p in players.items()
                              if pid not in up))
        st["coast"] = COAST if st["pedal"] and n < 2 else max(0.0, st["coast"] - dt)
        run = play and not st["ki"] and (st["pedal"] or st["coast"] > 0)
        st["kr"] = int(run)
        if run:
            st["kl"] += SPEED * dt
        if not st["ki"] and (run or up):
            st["kp"] += dt
        elif st["kp"] > 0:                      # nobody about: it finishes what it's doing and stops
            st["kp"] = 0.0 if not press_out(st["kp"], self.every())[1] else st["kp"] + dt
        if play:
            self._roll(dt, st, players, up)
        if self.c.solo:                         # the cow you've left hanging there has nobody to tuck her legs up
            for r in list(st["kg"]):
                if r[0] != self.c.my_id():
                    why = self.meets(r[1] + st["kl"] - r[2], False, st["kp"])
                    if why:
                        st["kg"].remove(r)
                        x, z = self.lands(why, r[1] + st["kl"] - r[2])
                        self.c.core.other.update(x=x, y=0.0, z=z)

    def _roll(self, dt, st, players, up):
        """Walk into the trolley and it goes, unless there's somebody standing on it."""
        z = st["kt"]
        w, d, h = TROLLEY
        if any(p.get("y", 0.0) > 0.4 and abs(p["x"] - TROLLEY_X) < w / 2 + 0.3 and abs(p["z"] - z) < d / 2 + 0.3
               for pid, p in players.items() if pid not in up):
            return
        for pid, p in players.items():
            dz = z - p["z"]
            if pid in up or p.get("y", 0.0) > 0.4 or abs(p["x"] - TROLLEY_X) > w / 2 + 0.3 or \
                    not d / 2 < abs(dz) < d / 2 + 1.05 or p.get("spd", 0.0) < 0.2:
                continue
            if math.cos(math.radians(p.get("yaw", 0.0))) * math.copysign(1.0, dz) > 0.6:
                if st["stick"] > 0:
                    st["stick"] -= dt
                    return
                to = z + math.copysign(ROLL * dt, dz)
                if (z - RAIL_Z) * (to - RAIL_Z) < 0:
                    to, st["stick"] = RAIL_Z, STICKS
                st["kt"] = max(TRACK[0], min(TRACK[1], to))
                return
        if st["kt"] == RAIL_Z:
            st["stick"] = STICKS

    def asked(self, pid, code, p):
        st = self.c.st
        mine = next((r for r in st["kg"] if r[0] == pid), None)
        if code == BITE:
            x = hook_near(p["x"], st["kl"])
            if mine is None and not st["ki"] and p.get("y", 0.0) > 0.6 and abs(p["x"] - x) < REACH + 0.6 and \
                    abs(st["kt"] - RAIL_Z) < UNDER and all(abs(r[1] + st["kl"] - r[2] - x) > 0.8 for r in st["kg"]):
                st["kg"].append([pid, round(x, 3), round(st["kl"], 3)])
        elif code == LATCH:
            st["ko"] = 1
        elif mine is not None and code in (LET, FENCE, STAMP, END, CORD):
            st["kg"].remove(mine)
            if code == CORD:
                self._incident(st)

    def _incident(self, st):
        c = self.c
        st.update(ki=1, ko=1, kr=0)
        self.lvl._comes_running((77.5, 0.0, -38.0), 400.0, linger=5.0, react="door")    # right across the farm

    def caught(self, pid):
        st = self.c.st
        st["kg"] = [r for r in st["kg"] if r[0] != pid]

    def block(self):
        st = self.c.st
        return {"kt": round(st["kt"], 2), "kr": st["kr"], "kl": round(st["kl"], 2), "kg": [list(r) for r in st["kg"]],
                "kp": round(st["kp"], 2), "ki": st["ki"], "ko": st["ko"]}

    # ---------------------------------------------------------------- what's in the way of a cow on a hook
    def meets(self, x, tucked, kp):
        if -FRONT < x - FENCE_X < BACK and not tucked:
            return FENCE
        if abs(x - PRESS_X) < PRESS_R and press_out(kp, self.every())[0] > 0.5:
            return STAMP
        return END if x > END_X else None

    @staticmethod
    def lands(why, x):
        """Where she comes down."""
        x = {FENCE: FENCE_X - 1.3, STAMP: PRESS_X - 1.5, END: END_X - 1.0}.get(why, x)
        if abs(x - FENCE_X) < 1.0:
            x = FENCE_X + math.copysign(1.0, x - FENCE_X)
        return x, RAIL_Z - (1.3 if why == STAMP else 0.4)

    # ---------------------------------------------------------------- everyone: the props
    def build(self):
        from . import coop
        c, g = self.c, self.g
        ph = g.phys
        self.kl, self.riding, self.fell, self.pid, self.hung = 0.0, None, None, None, set()
        self.kt = TRACK[0]
        w, d, h = TROLLEY
        self.trolley, self.gate, self.press = make_trolley(), make_pen_gate(), make_press()
        self.pedal, self.cord = make_pedal(), make_cord()
        groove = MeshBuilder()
        for sx in (-1, 1):
            groove.box((TROLLEY_X + sx * (w / 2 - 0.07), 0.036, sum(TRACK) / 2), (0.08, 0.012, TRACK[1] - TRACK[0] + 1.2),
                       color=(0.12, 0.12, 0.13, 1), uv_rect=models.WHITE)
        plate = coop.make_plate(*PEDAL, PEDAL_R, "Runs the line")
        c.plates.append(plate)
        self.zero = _picture("plant_board_zero", (56.275, 3.0, -37.0), (2.4, 1.0), -90)
        self.zero.enabled = False
        self.zero.set_shader_input("u_emissive", 0.7)
        c.ents += [self.trolley, self.gate, self.press, self.pedal, self.cord, self.zero, plate, make_pen(),
                   coop._ent(groove), _picture("sign_pedal", (PEDAL[0], 1.6, -32.25), (1.3, 0.78), 0),
                   _picture("sign_incident", (75.75, 1.62, -38.0), (1.5, 0.94), 90),
                   make_cord_sign()]
        # the trolley: a box you can hop up on, filed under everywhere it can go
        self.box = ph.add_box_c(TROLLEY_X, sum(TRACK) / 2, w, TRACK[1] - TRACK[0] + d, 0.0, h, tag="climb", sight=False)
        self.top = ph.add_floor(TROLLEY_X - w / 2, TROLLEY_X + w / 2, 0.0, 1.0, h, surface="wood")
        self.gate_box = ph.add_box(FENCE_X - 0.1, FENCE_X + 0.1, *GATE, 0.0, 3.0, sight=False)
        c.floors.append(self.top)
        c.cols += [self.box, self.gate_box, ph.add_box_c(PRESS_X, PRESS_Z, 1.5, 1.5, 0.0, 2.6),
                   ph.add_box(FENCE_X - 0.1, FENCE_X + 0.1, -49.8, GATE[0], 0.0, 3.0, sight=False),
                   ph.add_box(FENCE_X - 0.1, FENCE_X + 0.1, GATE[1], -32.2, 0.0, 3.0, sight=False)]
        self.was = {"kr": 0, "ki": 0, "ko": 0, "out": 0.0, "kt": self.kt}
        self.bell_t, self.bell_n = 0.0, 0
        self.built = True
        self._place()

    def _place(self):
        w, d, _ = TROLLEY
        self.trolley.position = (TROLLEY_X, 0.0, self.kt)
        self.box.z0, self.box.z1 = self.top.z0, self.top.z1 = self.kt - d / 2, self.kt + d / 2

    def clear(self):
        if not self.built:
            return
        self.built = False
        self._off(None)
        for pid in list(self.hung):
            r = self.c.remotes.get(pid)
            if r is not None:
                self._down(pid, r)
        self.hung = set()
        self.g.world.plant_hooks.x = 0.0
        self.g.audio.stop_loop("plant_line", 0.3)
        self.g.env.set_lamp("coop_press", None)

    # ---------------------------------------------------------------- everyone: hanging on
    def _rider(self, gs, pid):
        """[where she bit, how far the line had run], or None."""
        for r in gs.get("kg") or []:
            if isinstance(r, list) and len(r) == 3 and r[0] == pid:
                return r[1:]
        return None

    def local(self, dt, gs):
        if not self.built or gs.get("lv") != self.lvl.lv:
            return
        c, me = self.c, self.c.my_id()
        # the line, smoothly: run it here, and let the host's word for it pull it straight
        if gs.get("kr"):
            self.kl += SPEED * dt
        off = gs.get("kl", 0.0) - self.kl
        self.kl += off if c.host or abs(off) > 1.5 else off * min(1.0, dt * 3)
        r = self._rider(gs, me)
        if me != self.pid:                      # (practising alone: you're in the other cow now)
            self._off(None)
            self.pid = me
        if r is None:
            if self.riding is not None:
                self._off(self.fell if self.fell is not None else LET)
            return
        if self.riding is None:
            self._on()
        self.riding = r
        self._ride(dt, gs, r[0] + self.kl - r[1])

    def _on(self):
        g, p = self.g, self.g.player
        self.fell, self.tuck, self.tuck_cd, self.hang_t = None, 0.0, 0.0, 0.0
        self.up = 0.0
        p.crouch_toggle = False
        g.audio.play("chain", vol=0.7, pitch=1.1)
        self.lvl._hint("[C] legs up    [E] let go")

    def _off(self, why):
        """why: what had her off it (None: she's been put somewhere else already)."""
        if self.riding is None:
            return
        g, p = self.g, self.g.player
        x = self.riding[0] + self.kl - self.riding[1]
        self.riding = self.fell = None
        p.stay_put = False
        p.crouch_toggle = False
        self.lvl._hint(None)
        if why is None:
            return
        x, z = g.phys.resolve(*self.lands(why, x), 0.55, include_dynamic=False)[:2]
        p.teleport(x, 0.9, z, p.yaw)
        if why in (FENCE, STAMP, END):
            g.audio.play("bonk" if why == STAMP else "metal_clang", vol=0.9)
            p.shake = 0.7
            g.ui.toast({FENCE: "The fence caught your hooves. Get your legs up (C) just before it.",
                        STAMP: "GRADE A, it says, all down one side. It's the best mark you've ever had.",
                        END: "End of the line. You went straight past the cord."}[why])

    def _ride(self, dt, gs, x):
        g, p = self.g, self.g.player
        self.hang_t += dt
        self.tuck = max(0.0, self.tuck - dt)
        self.tuck_cd = max(0.0, self.tuck_cd - dt)
        self.up += ((1.0 if self.tuck > 0 else 0.0) - self.up) * min(1.0, dt * 10)
        eye = TIP - 0.42 + 0.2 * self.up + 0.03 * math.sin(self.hang_t * 3.1)
        p.x, p.y, p.z = x - 0.62, eye - EYE, RAIL_Z + 0.12
        p.y_vel = p.speed = p.vx = p.vz = 0.0
        p.crouching = self.tuck > 0
        p.eye = p.cam_y = EYE
        p.col.x, p.col.z = p.x, p.z
        p._apply()
        self.asked_t -= dt
        if gs.get("ph") != "play" or self.asked_t > 0:
            return
        why = self.fell if self.fell is not None else self.meets(x, self.tuck > 0, gs.get("kp", 0.0))
        if why is not None:
            self._say(why)

    def _say(self, what):
        self.fell, self.asked_t = what, 0.8     # (said again if it never got there)
        self.lvl.ask(what)

    def at_cord(self):
        return self.riding is not None and abs(self.riding[0] + self.kl - self.riding[1] - CORD_X) < CORD_R

    def place_others(self, dt, gs):
        if not self.built:
            return
        c = self.c
        for pid, r in c.remotes.items():
            got = self._rider(gs, pid)
            if got is None:
                if pid in self.hung:
                    self._down(pid, r)
                continue
            first = pid not in self.hung
            self.hung.add(pid)
            x = got[0] + self.kl - got[1]
            tucked = (c.core.peers().get(pid) or {}).get("crouch") and r.model.enabled
            # her mouth's over the fence long before the back of her is: she isn't let down through the rail
            if not first and r.hang < 20.0 and 0.0 < x - FENCE_X < REAR:
                tucked = True
            want = UP if tucked else HANG + 3.0 * math.sin(c.t * 2.3)
            r.hang = want if first else r.hang + (want - r.hang) * min(1.0, dt * 10)
            a = math.radians(r.hang)
            r.model.tucked = max(0.0, min(1.0, (HANG - r.hang) / (HANG - UP)))
            r.model.rotation = (-r.hang, 90, 0)
            # her mouth stays on the hook, wherever her head is, and the rest of her hangs off it
            off = scene.getRelativePoint(r.model.head, MOUTH) - r.model.getPos(scene)
            r.x, r.y, r.z = x - off[0], TIP + 0.04 - off[1], RAIL_Z + 0.16 - off[2]
            r.model.setPos(r.x, r.y, r.z)
            # her shadow's on the floor under her, not on whatever her feet are pointing at
            sh = r.model.shadow
            mid = x - 0.25 - 0.9 * math.cos(a)
            sh.setPos(scene, mid, 0.0, RAIL_Z + 0.16)
            sh.setHpr(scene, -90, 0, 0)
            sh.setScale(scene, 0.85, 1.0, 0.45 + 0.4 * math.cos(a))
        o = c.core.other if c.solo else None
        if o:
            got = self._rider(gs, 1 - c.active)
            if got is not None:
                o.update(x=got[0] + self.kl - got[1], y=1.1, z=RAIL_Z, yaw=90.0, spd=0.0, crouch=False)

    def _down(self, pid, r):
        """Off the hook, and the right way up."""
        self.hung.discard(pid)
        r.model.rotation_x = r.model.tucked = 0
        r.model.shadow.setPosHprScale(0, 0, 0, 0, 0, 0, 1, 1, 1)

    # ---------------------------------------------------------------- everyone: keys and words
    def under(self, gs):
        return abs(gs.get("kt", TRACK[0]) - RAIL_Z) < UNDER

    def action(self, gs):
        p = self.g.player
        if not self.built or gs.get("ph") != "play" or self.riding is not None:
            return None
        if not gs.get("ki") and p.y > 0.6 and abs(p.x - TROLLEY_X) < 1.2 and self.under(gs) and \
                abs(hook_near(p.x, self.kl) - p.x) < REACH:
            return BITE, "[E] Take the hook in your teeth"
        if not gs.get("ko") and 0.2 < p.x - FENCE_X < 1.7 and GATE[0] - 0.4 < p.z < GATE[1] + 0.4:
            return LATCH, "[E] Undo the pen's gate"
        return None

    def key(self, key, gs):
        if self.riding is None or gs.get("ph") != "play":
            return False
        if key in ("c", "control", "left control"):
            if self.tuck_cd <= 0:
                self.tuck, self.tuck_cd = TUCK, TUCK + TUCK_REST
                self.g.audio.play("chain", vol=0.35, pitch=1.4)
            return True
        if key == "e":
            if self.fell is None:
                self._say(CORD if self.at_cord() else LET)
            return True
        if key == "m":
            self.g.ui.toast("Mmf.")
            return True
        return key in ("space", "q", "r")

    def cue(self, gs):
        if not self.built or gs.get("ph") != "play" or gs.get("ki"):
            return None
        p = self.g.player
        if self.riding is not None:
            if self.at_cord():
                return "[E] Pull the cord!"
            x = self.riding[0] + self.kl - self.riding[1]
            if x < FENCE_X and x > FENCE_X - 3.4:
                return "Lift your legs over the fence (C). You can't hold them up for long."
            if not gs.get("kr"):
                return "The line's stopped. You're hanging by your teeth."
            return None
        if abs(p.x - CORD_X) < 1.8 and abs(p.z - RAIL_Z) < 1.8:
            return "The emergency stop. Too high up for anybody with her feet on the floor."
        if p.x > 72.0 and p.z > -39.5:
            return "The back door. It only unlocks if there's an incident."
        if p.y > 0.6 and abs(p.x - TROLLEY_X) < 1.2 and not self.under(gs):
            return "The hooks are over there. The trolley has to be under them."
        return None

    def pedal_line(self, gs):
        """What the cow on the pedal's told."""
        if gs.get("ki"):
            return None
        if gs.get("kg"):
            return "She's on the hook. Step off to stop her before the press, then back on when it's out of the way."
        return "The line runs while you stand on the pedal."

    def spots(self, gs):
        pedal = (PEDAL[0], 0, PEDAL[1], PEDAL_R, "Runs the line")
        if gs.get("kg"):
            return [pedal, (CORD_X, 0, RAIL_Z, 0.9, "The cord")]
        if not self.under(gs):
            return [(TROLLEY_X, 0, RAIL_Z, 1.0, "Push the trolley here")]       # (a ring that went along with it looked broken)
        return [pedal, (TROLLEY_X, TROLLEY[2], RAIL_Z, 0.6, "Up here")]

    def hints(self, gs):
        if gs.get("kg"):
            return ["Legs up (C) for the fence. You can only hold them up a moment, so don't go early.",
                    "Whoever's on the pedal, watch the press. Stop her short of it, and send her through once it's gone "
                    "in. She can't tell you. Her mouth's full."]
        if self.under(gs):
            return ["One of you up on the trolley, and take a hook in your teeth (E).",
                    "The other one stands on the yellow pedal in the corner. The line only runs with a hoof on it."]
        return ["They've gone four thousand days without an incident, it says on the wall. The red cord at the far end's "
                "for having one. It's too high for a cow, unless she's hanging up.",
                "Those hooks go straight past it. The trolley's on wheels, so push it in under them."]

    # ---------------------------------------------------------------- everyone: draw what the host says
    def show(self, dt, gs):
        if not self.built:
            return
        c, g, w, was = self.c, self.g, self.g.world, self.was
        w.plant_hooks.x = self.kl % HOOK_GAP
        kt = gs.get("kt", TRACK[0])
        self.kt = kt if c.host else self.kt + (kt - self.kt) * min(1.0, dt * 12)
        self._place()
        if kt == RAIL_Z and was["kt"] != RAIL_Z:
            was["kt"] = kt
            g.audio.play("metal_clang", vol=0.5, pitch=1.3, pos=(TROLLEY_X, 0.5, kt), rng=18)
        elif abs(kt - was["kt"]) > 0.35:
            was["kt"] = kt
            g.audio.play("door_creak", vol=0.3, pitch=1.6, pos=(TROLLEY_X, 0.5, kt), rng=18)
        run, inc = int(bool(gs.get("kr"))), int(bool(gs.get("ki")))
        if run != was["kr"]:
            g.audio.play("metal_clang", vol=0.5, pitch=0.8, pos=(HOOK_X, 3.6, RAIL_Z), rng=30)
            if run:
                g.audio.loop("plant_line", "loop_generator", vol=0.5, pos=(HOOK_X, 3.6, RAIL_Z), rng=30, group="sfx")
            else:
                g.audio.stop_loop("plant_line", 0.4)
        want = -2.0 if (gs.get("pl") or [0])[0] else -9.0
        self.pedal.tread.rotation_x += (want - self.pedal.tread.rotation_x) * min(1.0, dt * 14)
        out, lit = press_out(gs.get("kp", 0.0), self.every())
        ram = self.press.ram
        ram.z += (-0.75 - 1.3 * out - ram.z) * min(1.0, dt * 26)
        if out > 0.5 and was["out"] <= 0.5:
            g.audio.play("metal_clang", vol=0.8, pitch=0.55, pos=(PRESS_X, 1.8, RAIL_Z), rng=30)
        self.press.lamp.set_shader_input("u_emissive", 1.6 if lit else 0.0)
        g.env.set_lamp("coop_press", (PRESS_X, 2.9, PRESS_Z - 0.9), 5.0, (1.0, 0.5, 0.12), 1.3) if lit else \
            g.env.set_lamp("coop_press", None)
        open_ = int(bool(gs.get("ko")))
        half = (GATE[1] - GATE[0]) / 2
        z = GATE[0] + half + (GATE[1] - GATE[0] if open_ else 0.0)
        if open_ != was["ko"]:
            self.gate_box.enabled = not open_
            g.audio.play("metal_clang", vol=0.6, pitch=1.2, pos=(FENCE_X, 1.0, z), rng=30)
        self.gate.position = (FENCE_X + 0.1, 0.0, self.gate.z + (z - self.gate.z) * min(1.0, dt * 5) if self.gate.z else z)
        if inc and not was["ki"]:
            self.zero.enabled = True
            self.cord.y = -0.25
            self.bell_t, self.bell_n = 0.0, 24
            g.ui.toast("AN INCIDENT! The back door's unlocked, and Chuck heard the bell. Out!")
        if inc:
            self.bell_t -= dt
            if self.bell_n > 0 and self.bell_t <= 0:
                self.bell_t, self.bell_n = 0.42, self.bell_n - 1
                g.audio.play("bell_single", vol=0.7, pitch=1.7, pos=(74.0, 3.0, -38.0), rng=60)
            # and its red light, going round
            on = (c.lt if c.host else c.t) % 1.0 < 0.5
            g.env.set_lamp("coop_exit", (75.0, 2.5, -35.9), 12.0, (1.0, 0.15, 0.08), 2.2 if on else 0.5)
        was.update(kr=run, ki=inc, ko=open_, out=out)
