"""Co-op check: two real copies of the game, a host and a guest, play all three co-op levels together.

    xvfb-run -a python tools/coopcheck.py [SHOT_DIR] [--size 640x360] [--host-size 1280x720]

Starts both copies (each in its own process, talking over UDP on this machine), drives each cow with a small
bot that plays its part (level 1: a latch each, then one holds the shed door while the other fetches the cutters,
then one moos Chuck away while the other cuts the fence; level 2: one gives the other a leg up into the loft, the
loft cow shoves the bales down and carries them to the fence while the other keeps Chuck busy, then both climb
over; level 3: one keeps watch from the hay stack while the other works the lever, then both carry the plank),
saves screenshots from both sides, and prints how each level went. Exit code 0 when both saw the ending.
"""
from __future__ import annotations

import math
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

PORT = 47593
FPS = 30
DT = 1.0 / FPS


class Caught(Exception):
    pass


class Bot:
    def __init__(self, app, g, role, shots):
        self.app, self.g, self.role, self.shots = app, g, role, shots
        self.log = []
        self.last_pos = None
        self.taken = set()

    # ---------------------------------------------------------------- reading the game
    @property
    def c(self):
        return self.g.coop

    def gs(self):
        c = self.c
        if c is None:
            return {}
        return (c.gs if c.host else c.core.game) or {}

    def me(self):
        return 0 if self.role == "host" else (self.c.core.my_id if self.c else None)

    def other(self):
        c = self.c
        if c is None:
            return None
        for pid, st in c.core.peers().items():
            if "x" in st:
                return st
        return None

    def chuck(self):
        ch = self.gs().get("ch") or []
        return ch if len(ch) >= 7 else None

    def say(self, *a):
        line = f"[{self.role} {self.g.coop.t if self.g.coop else 0:6.1f}s] " + " ".join(str(x) for x in a)
        print(line, flush=True)
        self.log.append(line)

    # ---------------------------------------------------------------- acting
    def shot(self, name, face=None):
        from harness import shot
        p = self.g.player
        if face is not None:
            p.yaw = math.degrees(math.atan2(face[0] - p.x, face[1] - p.z))
            p.pitch = -4
            for _ in range(3):
                self.app.step()
        path = shot(self.app, str(Path(self.shots) / f"{self.role}_{name}"))
        self.say("shot", path.name)

    def overview(self, name, cam, look):
        from breakowt.game import aim_camera
        from ursina import camera
        from harness import shot
        g = self.g
        g.cam_detach()
        camera.position = cam
        aim_camera(look)
        path = shot(self.app, str(Path(self.shots) / f"{self.role}_{name}"))
        g.cam_attach()
        self.say("shot", path.name)

    def frames(self, n):
        for _ in range(int(n)):
            yield

    def wait_until(self, cond, timeout=120.0, what=""):
        t = 0.0
        while not cond():
            yield
            t += DT
            if t > timeout:
                raise TimeoutError(f"{self.role}: waited {timeout:.0f}s for {what}")

    def _check_caught(self):
        p = self.g.player
        if self.last_pos is not None and math.hypot(p.x - self.last_pos[0], p.z - self.last_pos[1]) > 6 and \
                self.g.coop is not None and self.g.coop.level >= 0:
            self.last_pos = (p.x, p.z)
            raise Caught()
        self.last_pos = (p.x, p.z)

    def walk(self, x, z, run=False, tol=0.9, timeout=60.0, route=None, direct=False):
        """Walk (or gallop) there with the real controls, along the farm's paths."""
        from ursina import held_keys
        g = self.g
        p = g.player
        self.last_pos = (p.x, p.z)
        pts = list(route or []) + [(x, z)]
        t = 0.0
        stall_t, last, side_n = 0.0, (p.x, p.z), 0
        try:
            for wx, wz in pts:
                if direct:          # straight there (lofts, bales: places the ground's paths don't know)
                    path = [(wx, wz)]
                else:
                    path = g.world.find_path((p.x, p.y, p.z), (wx, 0.0, wz))
                    path = [(q[0], q[2]) for q in path]
                for i, (px, pz) in enumerate(path):
                    final = i == len(path) - 1
                    while math.hypot(p.x - px, p.z - pz) > (tol if final else 1.4):
                        p.yaw = math.degrees(math.atan2(px - p.x, pz - p.z))
                        p.pitch = 0
                        held_keys["w"] = 1
                        held_keys["shift"] = 1 if run else 0
                        yield
                        self._check_caught()
                        t += DT
                        if t > timeout:
                            raise TimeoutError(f"{self.role}: walk to ({x},{z}) stuck at ({p.x:.1f},{p.z:.1f})")
                        stall_t += DT
                        if stall_t > 1.2:
                            if math.hypot(p.x - last[0], p.z - last[1]) < 0.4:
                                side_n += 1
                                held_keys["w"] = 0
                                k = "d" if side_n % 2 else "a"
                                held_keys[k] = 1
                                for _ in range(20):
                                    yield
                                held_keys[k] = 0
                            stall_t, last = 0.0, (p.x, p.z)
        finally:
            held_keys["w"] = 0
            held_keys["shift"] = 0
            held_keys["a"] = 0
            held_keys["d"] = 0

    def stand(self, secs):
        p = self.g.player
        self.last_pos = (p.x, p.z)
        for _ in range(int(secs * FPS)):
            yield
            self._check_caught()

    # ---------------------------------------------------------------- the plan
    def run(self):
        g = self.g
        lv_seen = -1
        yield from self.wait_until(lambda: self.gs().get("ph") in ("intro", "play"), 90, "the first level")
        while True:
            gs = self.gs()
            if g.coop is None:
                self.say("back at the title")
                return
            ph, lv = gs.get("ph"), gs.get("lv", 0)
            if ph == "end":
                yield from self.frames(FPS * 2.5)
                if "ending" not in self.taken:
                    self.taken.add("ending")
                    self.shot("6_ending")
                yield from self.wait_until(lambda: g.coop is None, 30, "the title")
                self.say("ending seen; final score", gs.get("sc"))
                return
            if ph != "play":
                yield
                continue
            if lv != lv_seen:
                lv_seen = lv
                self.say(f"level {lv + 1} starts, score {gs.get('sc')}")
            try:
                yield from (self.level1, self.level2, self.level3)[lv]()
            except Caught:
                self.say("caught by Chuck, back to the start")
                yield from self.frames(10)
            except TimeoutError as e:
                self.say("plan stalled, starting this level's plan again:", e)
                yield from self.frames(10)
            # wait for the level to change (or the plan to be needed again)
            t = 0.0
            while self.gs().get("lv") == lv and self.gs().get("ph") == "play" and t < 2.0:
                yield
                t += DT

    def level1(self):
        from breakowt import coop
        host = self.role == "host"
        gs = self.gs
        if not gs().get("gt"):
            lx, lz = coop.L1_LATCHES[0 if host else 1]
            yield from self.walk(lx, lz, tol=0.5)
            self.say("on my latch")
            yield from self.wait_until(lambda: gs().get("gt") or gs().get("lv") != 0, 60, "the gate")
            if host and "l1" not in self.taken:
                self.taken.add("l1")
                yield from self.frames(25)
                o = self.other()
                self.shot("1_latches", face=(o["x"], o["z"]) if o else None)
        hide = (-13.5, -28.5)
        inside = lambda q: q is not None and -12 < q["x"] < -4 and -26 < q["z"] < -18
        p = self.g.player
        if host and inside({"x": p.x, "z": p.z}):
            # shut in the shed (the door cow got caught): wait for the door, then out
            yield from self.walk(-5.6, -22.0, direct=True, tol=0.5)
            yield from self.wait_until(lambda: gs().get("dr"), 120, "the door again")
            yield from self.walk(-2.6, -21.6, direct=True)
        if not host and inside(self.other()) and not gs().get("dr"):
            yield from self.walk(hide[0] + 1.2, hide[1], route=[(-16.0, -35.0)])
            yield from self.wait_until(self._chuck_north, 90, "Chuck round the back of the shed")
            px, pz = coop.L1_SHED_PLATE
            yield from self.walk(px, pz, tol=0.5, run=True, route=[(-13.0, -27.8), (-3.0, -27.8)])
            yield from self.wait_until(lambda: self.other() and not inside(self.other()), 30, "the host out")
        if gs().get("cb", -1) < 0 and not gs().get("cd") and not self._cutters_out():
            # the shed: the guest holds the door plate, the host fetches the cutters
            yield from self.walk(hide[0] + (0 if host else 1.2), hide[1], route=[(-16.0, -35.0)])
            yield from self.wait_until(self._chuck_north, 90, "Chuck round the back of the shed")
            if host:
                yield from self.walk(-3.0, -27.5, run=True, route=[(-13.0, -27.5)])
                yield from self.walk(-2.6, -21.6)
                yield from self.wait_until(lambda: gs().get("dr"), 10, "the shed door")
                yield from self.walk(*coop.L1_CUTTERS, tol=1.3, direct=True, route=[(-6.0, -22.0)])
                yield from self.wait_until(lambda: gs().get("cb") == 0, 4, "the cutters")
                self.say("got the cutters")
                if "l1_shed" not in self.taken:
                    self.taken.add("l1_shed")
                    self.shot("1_shed_cutters", face=(-4.0, -22.0))
                yield from self.walk(-2.6, -21.6, direct=True, route=[(-6.0, -22.0)])
                yield from self.walk(*hide)
            else:
                px, pz = coop.L1_SHED_PLATE
                yield from self.walk(-3.0, -27.8, run=True, route=[(-13.0, -27.8)])
                yield from self.walk(px, pz, tol=0.5)
                self.say("holding the shed door")
                yield from self.wait_until(lambda: gs().get("cb", -1) >= 0 and self.other() and
                                           self.other()["x"] > -3.5, 30, "the host out of the shed")
                yield from self.walk(*hide, route=[(-3.0, -27.8)])
        if not gs().get("cd"):
            if host:
                stage = (-10.0, -44.0)
                yield from self.walk(*stage)
                while not gs().get("cd") and gs().get("lv") == 0:
                    yield from self.wait_until(self._chuck_east, 120, "Chuck lured east")
                    yield from self.walk(*coop.L1_CUT, tol=0.8, run=True)
                    self.say("cutting")
                    yield from self.wait_until(lambda: gs().get("cd") or not self._chuck_east(), 20, "the cut")
                    if "l1_cut" not in self.taken:
                        self.taken.add("l1_cut")
                        self.shot("1_cutting", face=(coop.L1_CUT[0], coop.L1_CUT[1] - 2))
                    if not gs().get("cd"):
                        yield from self.walk(*stage, run=True)
            else:
                yield from self._pingpong([(38.0, -50.0), (60.0, -72.0)], lambda: gs().get("cd") or
                                          gs().get("lv") != 0, route=[(-4.0, -34.0), (20.0, -45.0)])
        cx, cz = coop.L1_CUT
        yield from self.walk(cx + (0.4 if host else -0.4), cz + 0.8, run=True)
        yield from self.walk(cx + (0.4 if host else -0.4), cz - 5.0, direct=True)
        if host and "l1_out" not in self.taken:
            self.taken.add("l1_out")
            self.overview("1_out_overview", (10, 8, -88), (10, 0, -72))
        yield from self.wait_until(lambda: gs().get("lv") != 0, 60, "level 2")

    def _cutters_out(self):
        gs = self.gs()
        return gs.get("ob") and gs["ob"][1][1]

    def _chuck_north(self):
        ch = self.chuck()
        return bool(ch) and ((ch[1] > -16.5 and ch[0] < 2.0 and not (45 < ch[2] < 135) and ch[5] == "")
                             or ch[1] < -50)

    def _chuck_east(self):
        ch = self.chuck()
        return bool(ch) and ch[0] > 26 and ch[1] > -74 and ch[5] != "!"

    def _pingpong(self, spots, done, route=None):
        """Keep Chuck busy: moo from one spot, walk to the other while he comes to look, moo again from there."""
        i = 0
        yield from self.walk(*spots[0], route=route)
        n = 0
        while not done():
            ch = self.chuck()
            if ch and ch[5] == "!" and ch[7] == self.me():
                i = max(range(len(spots)), key=lambda k: math.hypot(spots[k][0] - ch[0], spots[k][1] - ch[1]))
                yield from self.walk(*spots[i], run=True)
                continue
            from breakowt import coop
            p, t = self.g.player, 0.0
            while not done() and t < 90.0:      # moo once he's near enough to hear it
                ch = self.chuck()
                if ch and math.hypot(ch[0] - p.x, ch[1] - p.z) < coop.MOO_REACH - 4.0:
                    break
                yield
                t += DT
            self.g.input("m")
            mx, mz = p.x, p.z
            n += 1
            if n % 5 == 1:
                self.say(f"moo #{n} to lure Chuck")
            if n == 2 and "decoy" not in self.taken:
                self.taken.add("decoy")
                yield from self.stand(1.2)
                ch = self.chuck()
                self.shot("2_decoy_chuck_coming" if self.gs().get("lv") == 1 else "1_decoy_chuck_coming",
                          face=(ch[0], ch[1]) if ch else None)
            ch = self.chuck()
            if ch:      # next, the spot farthest from him, so the walk there never heads his way
                i = max(range(len(spots)), key=lambda k: math.hypot(spots[k][0] - ch[0], spots[k][1] - ch[1]))
            else:
                i = (i + 1) % len(spots)
            yield from self.walk(*spots[i], run=bool(ch) and math.hypot(ch[0] - p.x, ch[1] - p.z) < 18.0)
            sx, sz = mx, mz
            t = 0.0
            while not done() and t < 14.0:
                ch = self.chuck()
                if ch and (math.hypot(ch[0] - sx, ch[1] - sz) < 4.0 or (ch[5] == "" and t > 3.0)):
                    break
                yield
                t += DT

    def level2(self):
        from breakowt import coop
        host = self.role == "host"
        gs = self.gs
        p = self.g.player
        bl = lambda: gs().get("bl") or [-1] * len(coop.L2_BALES)
        if any(c == -1 for c in bl()):
            if host:
                if p.y < 2.5:
                    bx, bz = coop.L2_BRACE
                    yield from self.walk(bx + 1.5, bz, tol=0.4, route=[(22.0, -13.0), (17.0, 0.0)])
                    self.say("waiting for a leg up")
                    yield from self.wait_until(lambda: p.y > 2.5, 40, "the leg up")
                    self.say("in the loft")
                    if "l2_lift" not in self.taken:
                        self.taken.add("l2_lift")
                        yield from self.frames(10)
                        self.shot("2_loft_up", face=(15.5, 9.0))
                for i, (x, z) in enumerate(coop.L2_BALES):
                    if bl()[i] == -1:
                        yield from self.walk(x, z - 1.0 if z > 7 else z, tol=0.8, direct=True)
                        yield from self.wait_until(lambda: bl()[i] != -1, 4, f"bale {i} to go over")
                        self.say(f"shoved bale {i}")
                # down the gap in the railing, over the tractor
                yield from self.walk(22.0, 5.0, direct=True)
                yield from self.walk(22.0, -4.0, direct=True, tol=1.2)
            else:
                bx, bz = coop.L2_BRACE
                yield from self.walk(bx, bz, tol=0.35, route=[(20.0, -13.0), (16.0, -2.0)])
                self.say("bracing")
                yield from self.wait_until(lambda: (gs().get("bu") or [0])[0] > 0, 40, "the lift")
                yield from self.walk(4.0, 24.0, route=[(19.0, -12.0), (4.0, -12.0)])
                yield from self.wait_until(lambda: all(c != -1 for c in bl()), 90, "the bales down")
        if len(gs().get("bo") or []) < len(coop.L2_BALES):
            if host:
                while len(gs().get("bo") or []) < len(coop.L2_BALES) and gs().get("lv") == 1:
                    left = [i for i, c in enumerate(bl()) if c == -2]
                    if not left:
                        yield
                        continue
                    i = left[0]
                    yield from self.wait_until(self._chuck_north_of_barn, 150, "Chuck lured north of the barn")
                    yield from self.walk(*coop.L2_DROPS[i], tol=0.7, route=[(22.0, -4.0)])
                    yield from self.wait_until(lambda: bl()[i] == 0, 3, "picking up the bale")
                    yield from self.walk(coop.L2_STAIR[0] - 1.6, coop.L2_STAIR[1], tol=1.0,
                                         route=[(22.0, -12.0), (36.0, -9.0), (66.0, 0.0)])
                    self.say("bale laid:", len(gs().get("bo") or []))
                    if "l2_carry" not in self.taken:
                        self.taken.add("l2_carry")
                        self.overview("2_stairs_overview", (66, 7, -4), (79, 0, 6))
                    if len(gs().get("bo") or []) < len(coop.L2_BALES):
                        yield from self.walk(77.0, 1.0)      # out of his sight by the fence until he's lured off again
                        yield from self.wait_until(self._chuck_north_of_barn, 150, "Chuck lured north again")
                        yield from self.walk(36.0, -9.0, route=[(66.0, 0.0)])
            else:
                # wait out of sight north-west of the barn; moo him back north if he comes to the yard
                yield from self.walk(4.0, 24.0)
                while len(gs().get("bo") or []) < len(coop.L2_BALES) and gs().get("lv") == 1:
                    ch = self.chuck()
                    if ch and ch[1] < 14 and ch[5] != "!" and math.hypot(ch[0] - p.x, ch[1] - p.z) < 24.0:
                        self.g.input("m")
                        self.say("moo to pull Chuck off the yard")
                        yield from self.walk(-16.0, 52.0, run=True)
                        yield from self.stand(8.0)
                        yield from self.walk(4.0, 24.0)
                    yield
        # up the steps and over
        sx, sz = coop.L2_STAIR
        off = -0.6 if host else 0.6
        yield from self.walk(75.0, sz + off, direct=p.x > 60, route=[(36.0, -9.0), (66.0, 0.0)] if p.x < 40 else None)
        yield from self.climb_east(sz + off, 82.0)
        if host and "l2_out" not in self.taken:
            self.taken.add("l2_out")
            self.shot("2_over_the_fence", face=(70.0, 6.0))
        yield from self.wait_until(lambda: gs().get("lv") != 1, 60, "level 3")

    def _chuck_north_of_barn(self):
        ch = self.chuck()
        return bool(ch) and ch[1] > 34 and ch[5] == ""      # on his rounds, round the back of the house

    def _chuck_sw(self):
        ch = self.chuck()
        return bool(ch) and ch[0] < 34 and ch[1] < -18 and ch[5] != "!"

    def climb_east(self, z, x_end):
        """Walk east, hopping, up the bale steps and over the fence."""
        from ursina import held_keys
        p = self.g.player
        t = 0.0
        self.last_pos = None
        try:
            while p.x < x_end:
                p.yaw = 90.0 - max(-30, min(30, (z - p.z) * 20))
                held_keys["w"] = 1
                if int(t * FPS) % 12 == 0:
                    self.g.input("space")
                yield
                t += DT
                if t > 20:
                    raise TimeoutError(f"{self.role}: stuck climbing at ({p.x:.1f},{p.y:.1f},{p.z:.1f})")
        finally:
            held_keys["w"] = 0
        self.say(f"over the fence at y {p.y:.1f}")

    def climb_to(self, x, z, y_min):
        """Hop up onto something until standing at least y_min high near (x, z)."""
        from ursina import held_keys
        p = self.g.player
        t = 0.0
        try:
            while not (p.y >= y_min - 0.05 and math.hypot(p.x - x, p.z - z) < 0.6):
                p.yaw = math.degrees(math.atan2(x - p.x, z - p.z))
                held_keys["w"] = 1 if math.hypot(p.x - x, p.z - z) > 0.3 else 0
                if int(t * FPS) % 12 == 0:
                    self.g.input("space")
                yield
                t += DT
                if t > 15:
                    raise TimeoutError(f"{self.role}: couldn't climb to ({x},{z}) y {y_min}: at "
                                       f"({p.x:.1f},{p.y:.1f},{p.z:.1f})")
        finally:
            held_keys["w"] = 0

    def level3(self):
        from breakowt import coop
        gs = self.gs
        host = self.role == "host"
        p = self.g.player
        pk = lambda: gs().get("pk") or [coop.L3_PLANK[0], coop.L3_PLANK[1], 90, 0]
        lx, lz, ltop = coop.L3_LOOK[-1]
        if not gs().get("gt"):
            if not host:
                ax, az, _ = coop.L3_LOOK[0]
                yield from self.walk(ax - 1.4, az, tol=0.5)
                yield from self.climb_to(ax, az, 0.9)
                yield from self.climb_to(lx, lz, ltop)
                self.say("on lookout")
                if "l3_look" not in self.taken:
                    self.taken.add("l3_look")
                    yield from self.frames(15)
                    ch = self.chuck()
                    self.shot("3_lookout_sees_chuck", face=(ch[0], ch[1]) if ch else (0.0, 68.0))
                yield from self.wait_until(lambda: gs().get("gt"), 120, "the gate")
            else:
                yield from self.wait_until(lambda: gs().get("lk"), 60, "the lookout")
                yield from self.walk(coop.L3_LEVER[0] - 1.6, coop.L3_LEVER[1], tol=0.5,
                                     route=[(-20.0, 44.0), (30.0, 44.0)])
                self.say("on the lever")
                yield from self.wait_until(lambda: gs().get("gt"), 20, "the gate to open")
                if "l3_lever" not in self.taken:
                    self.taken.add("l3_lever")
                    self.shot("3_lever_gate_open", face=(0.0, 86.0))
        if not gs().get("ld"):
            x0, z0 = pk()[0], pk()[1]
            if p.y > 0.5:
                yield from self.walk(lx - 3.0, lz - 1.5, direct=True)
            me = (x0 - 1.0, z0 - 1.2) if host else (x0 + 1.0, z0 + 1.2)
            yield from self.walk(*me, route=[(30.0, 44.0), (-20.0, 44.0)] if p.x > 0 else None)
            self.say("at the plank")
            yield from self.wait_until(lambda: (self.other() and math.hypot(self.other()["x"] - pk()[0],
                                                                            self.other()["z"] - pk()[1]) < 3.0
                                                 and gs().get("gt")), 120, "the other cow at the plank")
            yield from self.wait_until(lambda: self.chuck() and self.chuck()[0] > 9, 90, "Chuck on the far side")
            self.say("carrying the plank in the dark")
            gx, gz = coop.L3_GRID
            off = -1.0 if host else 1.0
            route = [(-22.0 + off * 0.3, 77.0 + off), (-10.0, 78.0 + off)]
            carry = self.walk(gx - 1.0 + off * 0.2, gz + off, route=route, tol=0.6)
            n = 0
            for _ in carry:
                n += 1
                if n == 70 and host and "l3_carry" not in self.taken:
                    self.taken.add("l3_carry")
                    o = self.other()
                    self.shot("3_carry_plank_dark", face=(o["x"], o["z"]) if o else None)
                yield
            yield from self.wait_until(lambda: gs().get("ld") or gs().get("lv") != 2, 20, "the plank to go down")
            self.say("plank laid")
        yield from self.walk(0.0 + (1.0 if host else -1.0), 94.0, run=True)
        if host and "l3_out" not in self.taken:
            self.taken.add("l3_out")
            self.overview("3_out_overview", (10, 9, 102), (0, 0, 82))
        yield from self.wait_until(lambda: gs().get("ph") != "play" or gs().get("lv") != 2, 30, "the level to end")


def player(role, shots, size, fps):
    global FPS, DT
    FPS, DT = fps, 1.0 / fps
    import harness
    from breakowt import coop, netproto
    os.environ["BREAKOWT_SAVE_DIR"] = tempfile.mkdtemp(prefix=f"coop_{role}_")
    app, g = harness.boot(size=size, fps=fps)
    if size[1] < 600:
        g.apply_quality("low")
    netproto.SEND_HZ = 20.0
    g.story.start(0)
    harness.step(app, 20)
    if role == "host":
        g.story.open_title("coop")
        harness.step(app, 5)
        harness.shot(app, str(Path(shots) / "host_0_title_coop_menu"))
        coop.begin(g, "host", name="Ethan", port=PORT)
    else:
        g.story.open_title("coop_join")
        g.story.title_field.text = f"127.0.0.1:{PORT}"
        harness.step(app, 3)
        harness.shot(app, str(Path(shots) / "join_0_title_join"))
        coop.begin(g, "join", f"127.0.0.1:{PORT}", name="Bessie")
    coop.STUCK_HINT = 25.0          # the bots wait a lot on purpose; let Moocrates' unasked hint show up sooner
    bot = Bot(app, g, role, shots)
    plan = bot.run()
    said = ""
    ok = False
    lobby_shot = False
    t0 = time.monotonic()
    try:
        while time.monotonic() - t0 < 1500:
            app.step()
            time.sleep(0.003)
            if role == "host" and not lobby_shot and g.coop is not None and g.coop.gs.get("ph") == "wait" \
                    and g.coop.t > 2.0:
                lobby_shot = True
                harness.shot(app, str(Path(shots) / "host_0_lobby"))
            pt = g.ui.popup.text if g.ui.popup_bg.enabled else ""
            if pt and pt != said:
                said = pt
                bot.say("Moocrates says:", pt.replace("\n", " ")[:110])
                lv = bot.gs().get("lv", 0)
                hn = bot.gs().get("hn", 0)
                f = g.coop.friend if g.coop else None
                if pt.startswith("Moocrates") and f is not None and role == "host" and f"line{lv}" not in bot.taken \
                        and bot.gs().get("ph") == "play" and hn == 0 and lv == 0:
                    bot.taken.add(f"line{lv}")
                    for _ in range(12):
                        app.step()
                    bot.shot(f"{lv + 1}_moocrates_line", face=(f.x, f.z))
                elif hn and "hint" not in bot.taken and role == "join":
                    bot.taken.add("hint")
                    for _ in range(12):
                        app.step()
                    bot.shot("7_moocrates_hint")
            if g.coop is not None and int(g.coop.t / 10) != int((g.coop.t - DT) / 10):
                gs = bot.gs()
                p = g.player
                bot.say(f"lv {gs.get('lv')} {gs.get('ph')} me ({p.x:.0f},{p.z:.0f}) chuck {gs.get('ch')} "
                        f"sg {gs.get('sg')} cb {gs.get('cb')} bl {gs.get('bl')} lk {gs.get('lk')} pk {gs.get('pk')} gt {gs.get('gt')} "
                        f"sc {gs.get('sc')}" + (f" chuck->{g.coop.chuck.mode} {[(round(q[0]), round(q[2])) for q in g.coop.chuck.path[-1:]]} ri {g.coop.chuck.ri}" if role == "host" else ""))
            try:
                next(plan)
            except StopIteration:
                ok = "ending" in bot.taken
                break
    except Exception:
        import traceback
        traceback.print_exc()
    from ursina import held_keys
    held_keys["w"] = 0
    print(f"COOPCHECK {role}: {'OK' if ok else 'FAILED'}", flush=True)
    os._exit(0 if ok else 1)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("shots", nargs="?", default=None)
    ap.add_argument("--size", default="640x360", help="window size for both (small runs much faster)")
    ap.add_argument("--host-size", default=None, help="the host's window size, for screenshots")
    ap.add_argument("--fps", type=int, default=20)
    a = ap.parse_args()
    shots = Path(a.shots or tempfile.mkdtemp(prefix="coopshots_")).resolve()
    shots.mkdir(parents=True, exist_ok=True)
    py = sys.executable
    h = subprocess.Popen([py, "-B", __file__, "host", str(shots), a.host_size or a.size, str(a.fps)], cwd=str(ROOT))
    time.sleep(6.0)
    j = subprocess.Popen([py, "-B", __file__, "join", str(shots), a.size, str(a.fps)], cwd=str(ROOT))
    rc = [h.wait(), j.wait()]
    print("COOPCHECK", "OK" if rc == [0, 0] else f"FAILED {rc}", "screenshots in", shots, flush=True)
    return 0 if rc == [0, 0] else 1


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in ("host", "join"):
        w, h = (int(v) for v in sys.argv[3].split("x"))
        player(sys.argv[1], sys.argv[2], (w, h), int(sys.argv[4]))
    else:
        sys.exit(main())
