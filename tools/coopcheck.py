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
import struct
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
        self.in_plan = False        # playing a level's plan (not in the menus, or between levels)
        self.taken = set()
        self.asked = set()          # the guest asks Moocrates for a hint (H) once, on level 1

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
        if self.g.coop is not None and self.g.coop.level == 0:
            self.g.player.crouch_toggle = True      # waiting in the open pasture: down in the grass
        p, lv = self.g.player, self.gs().get("lv")
        was = (p.x, p.z)
        while not cond():
            yield
            t += DT
            # he can catch her standing still too: put back at the start, she'd go on from there as if she were still out
            if self.in_plan and math.hypot(p.x - was[0], p.z - was[1]) > 6 and self.gs().get("lv") == lv:
                raise Caught()
            was = (p.x, p.z)
            if t > timeout:
                raise TimeoutError(f"{self.role}: waited {timeout:.0f}s for {what}")

    def _check_caught(self):
        p = self.g.player
        if self.last_pos is not None and math.hypot(p.x - self.last_pos[0], p.z - self.last_pos[1]) > 6 and \
                self.g.coop is not None and self.g.coop.level >= 0:
            self.last_pos = (p.x, p.z)
            raise Caught()
        self.last_pos = (p.x, p.z)

    def walk(self, x, z, run=False, tol=0.9, timeout=60.0, route=None, direct=False, sneak=False):
        """Walk (or gallop) there with the real controls, along the farm's paths."""
        from ursina import held_keys
        g = self.g
        p = g.player
        p.crouch_toggle = sneak
        self.last_pos = (p.x, p.z)
        from breakowt import coop
        if self.gs().get("lv") == 0 and self.gs().get("g1") and not self.gs().get("gt") \
                and (p.x < -18.3) != (x < -18.3) and not direct:
            # level 1, the pasture gate's shut (Chuck found it open) and this walk goes through it: lift it first
            lx, lz = coop.GATE_LIFT[0] if p.x < -18.3 else coop.GATE_LIFT[1]
            gx_, gz_ = coop.GATE_OUTSIDE
            far = lambda: (self.chuck() is None or
                           math.hypot(self.chuck()[0] - gx_, self.chuck()[1] - gz_) > 28.0)
            yield from self.wait_until(far, 150, "Chuck well away from the pasture gate")
            self.say("the pasture gate's shut: lifting it")
            yield from self.walk(lx, lz, tol=0.6, run=True)
            yield from self.wait_until(lambda: self.gs().get("gt"), 10, "the gate to lift")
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
                        if getattr(p, "stay_put", False) or getattr(p, "tether", None):
                            return          # out of the level (or it's cleared): the cow waits there now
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
        from breakowt import coop
        g = self.g
        lv_seen = -1
        yield from self.wait_until(lambda: self.gs().get("ph") in ("intro", "play"), 90, "the first level")
        while True:
            gs = self.gs()
            if g.coop is None:
                self.say("back at the title")
                if os.environ.get("COOPCHECK_UNTIL") and lv_seen >= 0:
                    self.taken.add("ending")        # (the host had only been asked to play this far)
                return
            ph, lv = gs.get("ph"), gs.get("lv", 0)
            if ph == "end":
                yield from self.frames(FPS * 2.5)
                if "ending" not in self.taken:
                    self.taken.add("ending")
                    self.shot("6_ending")
                yield from self.wait_until(lambda: g.coop is None, 45, "the title")
                self.say("ending seen; total time", gs.get("tt"))
                return
            if ph != "play":
                yield
                continue
            if lv != lv_seen:
                lv_seen = lv
                if str(lv) == os.environ.get("COOPCHECK_UNTIL"):       # just the levels before this one
                    self.taken.add("ending")
                    self.say("as far as asked")
                    return
                self.say(f"level {coop.level_no(lv)} starts, time so far {gs.get('tt')}")
            self.in_plan = True
            try:
                yield from self.PLANS[lv](self)
            except Caught:
                self.say("caught by Chuck, back to the start")
                yield from self.frames(10)
            except TimeoutError as e:
                self.say("plan stalled, starting this level's plan again:", e)
                yield from self.frames(10)
            self.in_plan = False
            # wait for the level to change (or the plan to be needed again)
            t = 0.0
            while self.gs().get("lv") == lv and self.gs().get("ph") == "play" and t < 2.0:
                yield
                t += DT

    def level1(self):
        from breakowt import coop
        host = self.role == "host"
        gs = self.gs
        if not gs().get("co"):
            # the cowshed: the host lifts the bar (west end), the guest slides the bolt (east end)
            bx, bz = coop.CS_BAR if host else coop.CS_BOLT
            yield from self.walk(bx, bz, tol=0.5, direct=True)
            self.say("on the bar" if host else "on the bolt")
            yield from self.wait_until(lambda: gs().get("co") or gs().get("lv") != 0, 60, "the cowshed doors")
            if host and "l1_cs" not in self.taken:
                self.taken.add("l1_cs")
                yield from self.frames(20)
                self.shot("1_cowshed_open", face=(-52.0, -20.0))
            # out only once Chuck's gone east of the shed: from his stop by the shed he can see the cowshed door
            yield from self.wait_until(lambda: self.chuck() and self.chuck()[0] > 0.0, 120, "Chuck east of the shed")
            yield from self.walk(-52.0 + (-1.5 if host else 1.5), -15.0, direct=True)
        if not gs().get("gt") and not gs().get("g1"):
            # the hooks are only the first way out; once it's been opened, walk() leans on the shut gate itself
            lx, lz = coop.L1_LATCHES[0 if host else 1]
            # his round stops in front of the pasture gate now: open it only once he's gone up to the barn, so
            # there's time to get out and away before he's back
            yield from self.walk(lx - 1.5, lz, tol=0.6)
            yield from self.wait_until(self._chuck_north, 150, "Chuck up by the barn")
            yield from self.walk(lx, lz, tol=0.5)
            self.say("on my latch")
            yield from self.wait_until(lambda: gs().get("gt") or gs().get("lv") != 0, 60, "the gate")
            if host and "l1" not in self.taken:
                self.taken.add("l1")
                yield from self.frames(25)
                o = self.other()
                self.shot("1_latches", face=(o["x"], o["z"]) if o else None)
        hide = (-13.5, -28.5)
        # after the shed: the corner of the hay stacked by it. Chuck now stops at (-8.5, -34) to look at the
        # pasture gate and walks to it to shut it, a few metres from the old spot west of the shed, and caught the
        # cow coming back there with the cutters. The hay's corner is out of his sight from all of his round.
        corner = (-0.6, -22.8)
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
                yield from self.walk(coop.L1_CUTTERS[0] + 0.5, coop.L1_CUTTERS[1], tol=0.5, direct=True,
                                     route=[(-6.0, -22.0), (-8.0, -20.5)])
                self.g.input("e")       # they hang on the pegboard: E takes them
                yield from self.wait_until(lambda: gs().get("cb") == 0, 4, "the cutters")
                self.say("got the cutters")
                if "l1_shed" not in self.taken:
                    self.taken.add("l1_shed")
                    self.shot("1_shed_cutters", face=(-4.0, -22.0))
                yield from self.walk(-2.6, -21.6, direct=True, route=[(-6.0, -22.0)])
                yield from self.walk(*corner, direct=True)
            else:
                px, pz = coop.L1_SHED_PLATE
                yield from self.walk(-3.0, -27.8, run=True, route=[(-13.0, -27.8)])
                yield from self.walk(px, pz, tol=0.5)
                self.say("holding the shed door")
                yield from self.wait_until(lambda: gs().get("cb", -1) >= 0 and self.other() and
                                           self.other()["x"] > -3.5, 30, "the host out of the shed")
                yield from self.walk(*corner, direct=True)
        if not gs().get("cd"):
            if host:
                yield from self._cutter()
            else:
                yield from self._breaker()
        cx, cz = coop.L1_CUT
        yield from self.walk(cx + (0.4 if host else -0.4), cz + 0.8, run=True)
        yield from self.walk(cx + (0.4 if host else -0.4), cz - 5.0, direct=True)
        if host and "l1_out" not in self.taken:
            self.taken.add("l1_out")
            self.overview("1_out_overview", (10, 8, -88), (10, 0, -72))
        yield from self.wait_until(lambda: gs().get("lv") != 0, 60, "level 2")

    def _live(self):
        return bool((self.gs().get("lv1") or [1])[0])

    def _brk_held(self):
        pl = self.gs().get("pl") or []
        return len(pl) > 3 and bool(pl[3])

    def _cut_ok(self):
        from breakowt import coop
        ch = self.chuck()
        if not (not self._live() and self._brk_held() and bool(ch) and ch[5] != "!"):
            return False
        # far from the cut, and far from the whole run down to it from cover
        (ax, az), (bx, bz) = (-24.0, -56.0), coop.L1_CUT
        vx, vz = bx - ax, bz - az
        k = max(0.0, min(1.0, ((ch[0] - ax) * vx + (ch[1] - az) * vz) / (vx * vx + vz * vz)))
        d_run = math.hypot(ch[0] - (ax + k * vx), ch[1] - (az + k * vz))
        d_brk = math.hypot(ch[0] - coop.L1_BREAKER[0], ch[1] - coop.L1_BREAKER[1])
        # (he hears the snips from 26 m and comes to look, so start well out of earshot)
        return math.hypot(ch[0] - bx, ch[1] - bz) > 30.0 and d_run > 19.0 and d_brk > 21.0

    def _cutter(self):
        """Wait out of sight; cut only while the breaker's held and Chuck's far off; back off the wire the
        moment the breaker cow lets go (a live fence zaps)."""
        from breakowt import coop
        gs = self.gs
        # wait in a bush inside the loop of his south round, out of his way. (It used to be inside the pasture,
        # but now he shuts the gate when he finds it open, and that left the cutter shut in.)
        sx, sz, _ = min(self.g.world.shrubs, key=lambda s: math.hypot(s[0] - 11.0, s[1] + 60.0))
        stage = (sx, sz)
        cx, cz = coop.L1_CUT
        back = (cx, cz + 3.5)
        yield from self.walk(*stage)
        while not gs().get("cd") and gs().get("lv") == 0:
            ca = gs().get("ca") or list(coop.L1_CUTTERS)
            if gs().get("cb", -1) == -1 and math.hypot(ca[0] - coop.L1_CUTTERS[0], ca[1] - coop.L1_CUTTERS[1]) > 0.5:
                # caught with them: they dropped where she was caught. Fetch them (E) once he's well away
                yield from self.wait_until(lambda: self.chuck() and math.hypot(self.chuck()[0] - ca[0],
                                           self.chuck()[1] - ca[1]) > 20.0 and self.chuck()[5] == "", 150,
                                           "Chuck away from the dropped cutters")
                yield from self.walk(ca[0], ca[1], tol=0.6, run=True)
                self.g.input("e")
                yield from self.wait_until(lambda: gs().get("cb") == self.me(), 4, "picking the cutters back up")
                self.say("picked the dropped cutters back up")
                yield from self.walk(*stage)
                continue
            yield from self.wait_until(self._cut_ok, 150, "the breaker off and Chuck lured north")
            yield from self.walk(*back, run=True, tol=0.8)
            if not self._cut_ok():
                yield from self.walk(*stage, run=True)      # not by the wire: it's on his round
                continue
            yield from self.walk(cx, cz, tol=0.8, direct=True)
            self.say("cutting")
            t = 0.0
            while not gs().get("cd") and self._brk_held() and t < 30.0:
                self.g.player.crouch_toggle = True
                ch = self.chuck()
                dch = math.hypot(ch[0] - cx, ch[1] - cz) if ch else 99.0
                if dch < 27.0 or (ch and ch[5] in ("?", "!") and dch < 45.0):
                    break           # within earshot of the snips, or he's noticed something: back off
                self._check_caught()
                yield
                t += DT
            if "l1_cut" not in self.taken:
                self.taken.add("l1_cut")
                self.shot("1_cutting", face=(cx, cz - 2))
            if gs().get("cd"):
                break
            yield from self.walk(*back, direct=True, tol=0.8)       # off the wire before it comes back on
            ch = self.chuck()      # never wait by the wire: it's on his round
            yield from self.walk(*stage, run=bool(ch and math.hypot(ch[0] - cx, ch[1] - cz) < 24.0))

    def _breaker(self):
        """Lean on the breaker; moo Chuck north when he's down by the cut; let go and slip off before he gets
        here; come back once he's gone back to his round."""
        from breakowt import coop
        gs = self.gs
        bx, bz = coop.L1_BREAKER[0], coop.L1_BREAKER[1] + 1.4
        # where to slip off to when he comes past: a bush near the button (in a bush you're hidden, as a player
        # would do), else the two open spots this used to use. His south round runs right past the button now
        # that he also checks the pasture gate, and a cow running across open grass to (30, -30) got caught.
        bushes = [(s[0], s[1]) for s in self.g.world.shrubs if math.hypot(s[0] - bx, s[1] - bz) < 20.0]
        hides = bushes + [(30.0, -30.0), (-2.0, -32.0)]

        def pick_hide(ch):
            ok = [q for q in hides if math.hypot(q[0] - ch[0], q[1] - ch[1]) > 10.0]
            return max(ok or hides, key=lambda q: math.hypot(q[0] - ch[0], q[1] - ch[1])
                       - 0.6 * math.hypot(q[0] - bx, q[1] - bz) + (6.0 if q in bushes else 0.0))
        p = self.g.player
        # go for it once he's up by the barn, as a player would: there's half a minute before his round brings him back.
        # (Any time he was 18 m off would do before, and he was often on his way: three tries and ten minutes)
        yield from self.wait_until(self._chuck_at_barn, 150, "Chuck up by the barn")
        yield from self.walk(bx, bz, tol=0.5)
        moo_t = 0.0
        while not gs().get("cd") and gs().get("lv") == 0:
            ch = self.chuck()
            if not ch:
                yield
                continue
            d_me = math.hypot(ch[0] - bx, ch[1] - bz)
            if (ch[5] == "!" and ch[7] == self.me()) or d_me < 19.0:
                h = pick_hide(ch)
                self.say("letting go of the breaker: Chuck's coming" + (" (into a bush)" if h in bushes else ""))
                yield from self.walk(*h, run=d_me < 9.0)
                p.crouch_toggle = True
                yield from self.wait_until(self._chuck_at_barn, 150, "Chuck back up by the barn")
                yield from self.walk(bx, bz, tol=0.5)
                continue
            if math.hypot(p.x - bx, p.z - bz) > 0.9:
                yield from self.walk(bx, bz, tol=0.5)
            p.crouch_toggle = True
            moo_t -= DT
            d_cut = math.hypot(ch[0] - coop.L1_CUT[0], ch[1] - coop.L1_CUT[1])
            o = self.other()
            cutting = bool(o) and math.hypot(o["x"] - coop.L1_CUT[0], o["z"] - coop.L1_CUT[1]) < 5.0
            if moo_t <= 0 and cutting and d_cut < 24.0 and d_me < coop.MOO_REACH - 3.0 and ch[5] == "":
                self.g.input("m")
                moo_t = 9.0
                self.say("moo from the breaker, to pull Chuck north")
                if "decoy" not in self.taken:
                    self.taken.add("decoy")
                    yield from self.stand(1.0)
                    self.shot("1_breaker_moo", face=(ch[0], ch[1]))
            yield

    def _cutters_out(self):
        gs = self.gs()
        return gs.get("cb", -1) >= 0 or gs.get("cd") or gs.get("sg", 0) >= 3

    def _chuck_north(self):
        ch = self.chuck()
        return bool(ch) and ((ch[1] > -16.5 and ch[0] < 2.0 and not (45 < ch[2] < 135) and ch[5] == "")
                             or ch[1] < -50)

    def _chuck_at_barn(self):
        ch = self.chuck()
        return bool(ch) and ch[1] > -17.0 and ch[0] < 2.0 and ch[5] == ""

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
        down = lambda: sum(1 for c in bl() if c != -1)
        o = self.other
        up_top = lambda: bool(o()) and coop.Coop._up_top(o()["x"], o().get("y", 0.0), o()["z"])
        if (gs().get("tr") or 0.0) < coop.L2_TROUGH_OUT:
            # 0. out of the pasture: both cows shove the trough out of the gap under the sagging wire
            x, z = coop.L2_PUSH
            yield from self.walk(x - 0.2, z + (0.7 if host else -0.7), tol=0.4)
            self.say("shoving the trough")
            yield from self.wait_until(lambda: (gs().get("tr") or 0.0) >= coop.L2_TROUGH_OUT, 40, "the trough")
            if "l2_trough" not in self.taken:
                self.taken.add("l2_trough")
                self.shot("2_trough_out", face=(-15.0, -66.1))
        if p.x < -17.0 and p.z < -40.0:
            yield from self.walk(-14.0, -64.0 if host else -68.0, route=[(-21.0, -66.1), (-15.0, -66.1)])
        if down() < coop.L2_NEED:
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
                # each row of bales: get behind it and walk it to the gap in the railing, where they tip off
                for lane in coop.L2_LANES:
                    row = lambda: [i for i, (x, z) in enumerate(coop.L2_BALES) if abs(x - lane) < 0.3 and bl()[i] == -1]
                    if not row():
                        continue
                    yield from self.wait_until(lambda: self.chuck() and self.chuck()[5] == "" and math.hypot(
                        self.chuck()[0] - lane, self.chuck()[1] - coop.L2_LAND_Z) > 46.0, 120, "Chuck too far off to hear")
                    bp = gs().get("bp") or [[x, z] for x, z in coop.L2_BALES]
                    back = max(bp[i][1] for i in row())
                    yield from self.walk(lane - 1.6, back + coop.BALE_HZ + 0.9, tol=0.5, direct=True)
                    yield from self.walk(lane, back + coop.BALE_HZ + 0.8, tol=0.3, direct=True)
                    yield from self.walk(lane, coop.L2_EDGE + 0.6, tol=0.4, direct=True)
                    yield from self.wait_until(lambda: not row(), 10, f"the row at x {lane} to go over")
                    self.say(f"pushed the row at x {lane} off")
                # down off the edge, beside the tractor
                yield from self.walk(22.0, 5.0, direct=True)
                yield from self.walk(22.0, -4.0, direct=True, tol=1.2)
            else:
                bx, bz = coop.L2_BRACE
                yield from self.walk(bx, bz, tol=0.35, route=[(20.0, -13.0), (16.0, -2.0)])
                self.say("bracing")
                yield from self.wait_until(lambda: (gs().get("bu") or [0])[0] > 0, 40, "the lift")
                yield from self.walk(14.0, 8.0, tol=1.0)        # in the barn, under the loft: out of his sight
                yield from self.wait_until(lambda: down() >= coop.L2_NEED, 240, "the bales down")
        if len(gs().get("bo") or []) < coop.L2_NEED:
            if host:
                while len(gs().get("bo") or []) < coop.L2_NEED and gs().get("lv") == 1:
                    left = [i for i, c in enumerate(bl()) if c == -2 or c == 0]
                    if not left:
                        yield
                        continue
                    i = left[0]
                    yield from self.wait_until(self._chuck_north_of_barn, 150, "Chuck lured north of the barn")
                    if 0 not in bl():
                        b = (gs().get("bp") or [])[i]
                        side = -1.15 if b[0] < 22.0 else 1.15      # the side away from the tractor
                        yield from self.walk(b[0] + side, b[1], tol=0.3, route=[(22.0, -4.0)] if b[0] < 22.0 else [(27.0, -4.0)])
                        self.g.input("e")
                    # (E takes the top one of a stack, which may not be the one walked to)
                    yield from self.wait_until(lambda: 0 in bl(), 3, "picking up the bale")
                    i = bl().index(0)
                    yield from self.walk(coop.L2_STAIR[0] - 1.8, coop.L2_STAIR[1], tol=0.8,
                                         route=[(22.0, -12.0), (36.0, -9.0), (66.0, 0.0)])
                    if len(gs().get("bo") or []) == coop.L2_NEED - 1:
                        # the last one goes on top: it stays in her mouth till the other one's up there to take it
                        if not up_top():
                            self.g.input("e")
                            yield from self.frames(20)
                            if bl()[i] != 0:
                                raise AssertionError("the last bale went down with nobody on top to take it")
                        yield from self.wait_until(up_top, 60, "the other one up on the steps")
                        yield from self.frames(10)
                    self.g.input("e")
                    yield from self.wait_until(lambda: bl()[i] == -3, 3, "laying the bale")
                    self.say("bale laid:", len(gs().get("bo") or []))
                    if "l2_carry" not in self.taken:
                        self.taken.add("l2_carry")
                        self.overview("2_stairs_overview", (66, 7, -4), (79, 0, 6))
                    if len(gs().get("bo") or []) < coop.L2_NEED:
                        # wait crouched down the fence, away from the corner of his round past the house, till he's
                        # round the back of the house again
                        yield from self.walk(77.0, -8.0)
                        self.g.player.crouch_toggle = True
                        yield from self.wait_until(self._chuck_north_of_barn, 150, "Chuck lured north again")
                        self.g.player.crouch_toggle = False
                        yield from self.walk(36.0, -9.0, route=[(66.0, -4.0)])
            else:
                # wait out of sight in the barn; moo him back north if he comes to the yard
                yield from self.walk(14.0, 8.0, tol=1.0, route=[(22.0, -4.0)] if p.z < -10 else None)
                while len(gs().get("bo") or []) < coop.L2_NEED and gs().get("lv") == 1:
                    ch = self.chuck()
                    if len(gs().get("bo") or []) == coop.L2_NEED - 1 and 0 in bl():
                        # she's fetching the last one: up on the first two to take it off her
                        x, z = coop.L2_STEPS[1][:2]
                        yield from self.walk(x - 3.0, z + 0.5, tol=0.8, route=[(22.0, -12.0), (36.0, -9.0), (66.0, 0.0)] if p.x < 40 else None)
                        yield from self.climb_to(x, z, 0.9)
                        self.say("up on the steps for the last bale")
                        yield from self.wait_until(lambda: len(gs().get("bo") or []) >= coop.L2_NEED or gs().get("lv") != 1, 90, "the last bale")
                        break
                    if ch and ch[1] < 14 and ch[5] != "!" and math.hypot(ch[0] - p.x, ch[1] - p.z) < 24.0:
                        self.g.input("m")
                        self.say("moo to pull Chuck off the yard")
                        yield from self.walk(-16.0, 52.0, run=True)
                        yield from self.stand(8.0)
                        yield from self.walk(14.0, 8.0, tol=1.0, route=[(-4.0, -12.0), (22.0, -4.0)])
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
                if getattr(p, "stay_put", False) or getattr(p, "tether", None):
                    break           # over and out: the cow waits there now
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
        ch = self.chuck
        gate_open = lambda: bool(gs().get("br"))
        if not gate_open():
            # 0. out of the pen: the guest braces by the water butt, the host walks into her and climbs over the east
            # fence; the host lifts the drop bar off the pasture gate; the guest walks out through it
            bx, bz = coop.L3_BOOST
            in_pen = lambda: coop.PASTURE[0] < p.x < coop.PASTURE[1] and coop.PASTURE[2] < p.z < coop.PASTURE[3]
            if host:
                if in_pen():
                    yield from self.walk(bx - 3.0, bz, tol=0.5, direct=True)
                    yield from self.wait_until(lambda: any(math.hypot(r.x - bx, r.z - bz) < 1.0
                                                           for r in self.g.coop.remotes.values()), 60, "the guest bracing")
                    from ursina import held_keys
                    held_keys["w"] = 1
                    p.yaw = 90.0
                    try:
                        yield from self.wait_until(lambda: (gs().get("bo3") or [0])[0] >= 1, 20, "the leg up")
                    finally:
                        held_keys["w"] = 0
                    yield from self.frames(40)
                    self.say("over the pasture fence")
                    if "l3_boost" not in self.taken:
                        self.taken.add("l3_boost")
                        self.shot("3_boost_over", face=(bx, bz))
                yield from self.walk(*coop.L3_BAR, tol=0.6, direct=True)
                self.g.input("e")
                yield from self.wait_until(gate_open, 10, "the bar off the gate")
                self.say("lifted the bar off the pasture gate")
                if "l3_bar" not in self.taken:
                    self.taken.add("l3_bar")
                    self.shot("3_pen_gate_open", face=(-18.0, -35.0))
            else:
                yield from self.walk(bx, bz, tol=0.35, direct=True)
                p.yaw = 90.0
                self.say("bracing by the water butt")
                yield from self.wait_until(gate_open, 120, "the gate")
        if not host and coop.PASTURE[0] < p.x < coop.PASTURE[1] and coop.PASTURE[2] < p.z < coop.PASTURE[3]:
            yield from self.walk(-22.0, -36.0, tol=0.8, direct=True)
            yield from self.walk(-14.0, -35.0, tol=0.8, direct=True)
            self.say("out of the pen")
        if host and gs().get("fl", 0) and not gs().get("ld"):
            # 0. the yard light over the lever: the host pops the farmhouse fuse box, then gets away south of the house
            fx, fz = coop.L3_FUSE
            yield from self.walk(fx, fz, tol=0.5, route=[(-20.0, 44.0), (30.0, 42.0)])
            self.say("on the fuse box")
            yield from self.wait_until(lambda: not gs().get("fl") or gs().get("lv") != 2, 20, "the fuse to pop")
            self.say("light's out: away from the house")
            yield from self.walk(10.0, 28.0, run=True, route=[(36.0, 30.0)])
        if not gs().get("ld"):
            # 1. the plank first, both of them, in the dark: go while Chuck's on the far (east) side
            x0, z0 = pk()[0], pk()[1]
            if p.y > 0.5:
                yield from self.walk(lx - 3.0, lz - 1.5, direct=True)
            me = (x0 - 1.0, z0 - 1.2) if host else (x0 + 1.0, z0 + 1.2)
            yield from self.walk(*me, route=[(30.0, 44.0), (-20.0, 44.0)] if p.x > 0 else None)
            self.say("at the plank")
            yield from self.wait_until(lambda: (self.other() and math.hypot(self.other()["x"] - pk()[0],
                                                                            self.other()["z"] - pk()[1]) < 3.0),
                                       300, "the other cow at the plank")
            yield from self.wait_until(lambda: ch() and ch()[0] > 9, 90, "Chuck on the far side")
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
        if not host:
            # 2. the lookout: up the hay stack while Chuck's east, then call the lever, start down before it clunks
            if not gs().get("gt"):
                if p.y < 1.4:
                    yield from self.wait_until(lambda: ch() and ch()[0] > 9, 90, "Chuck east, to cross to the stack")
                    ax, az, _ = coop.L3_LOOK[0]
                    yield from self.walk(ax - 1.4, az, tol=0.5)
                    yield from self.climb_to(ax, az, 0.9)
                    yield from self.climb_to(lx, lz, ltop)
                    self.say("on lookout")
                    if "l3_look" not in self.taken:
                        self.taken.add("l3_look")
                        yield from self.frames(15)
                        c = ch()
                        self.shot("3_lookout_sees_chuck", face=(c[0], c[1]) if c else (0.0, 68.0))
                yield from self.wait_until(lambda: (gs().get("pl") or [0])[0] or gs().get("gt"), 240,
                                           "the lever cow on the lever")
                self.say("lever's going: heading for the gate")
            yield from self.walk(lx - 3.0, lz - 1.5, direct=True)
        else:
            # 3. the lever: wait near it till Chuck's on his south leg, then hold it till it clunks
            if not gs().get("gt"):
                # straight off the grid while Chuck's still east; along the north side, clear of his north leg
                if p.x < 10:
                    yield from self.wait_until(lambda: ch() and ch()[0] > 9, 120, "Chuck east, to cross north of him")
                    route = [(-8.0, 79.0), (8.0, 85.0), (22.0, 85.0)]
                    if p.z < 70:
                        route = [(-30.0, 79.0)] + route
                    yield from self.walk(coop.L3_LEVER[0] - 1.6, coop.L3_LEVER[1] + 3.0, tol=0.8, route=route)
                else:
                    yield from self.walk(coop.L3_LEVER[0] - 1.6, coop.L3_LEVER[1] + 3.0, tol=0.8)
                o = self.other
                gone = lambda: bool(o() and o()["z"] > coop.L3_OUT_Z)     # the other cow's already out: no lookout
                yield from self.wait_until(lambda: (gs().get("lk") or gone()) and ch() and ch()[1] < 64.5
                                           and -12 < ch()[0] < 4, 240, "the lookout's call: Chuck on his south leg")
                yield from self.walk(coop.L3_LEVER[0] - 1.6, coop.L3_LEVER[1], tol=0.5)
                self.say("on the lever")
                yield from self.wait_until(lambda: gs().get("gt"), 20, "the gate to open")
                if "l3_lever" not in self.taken:
                    self.taken.add("l3_lever")
                    self.shot("3_lever_gate_open", face=(0.0, 86.0))
        # 4. everyone out before the spring pulls it shut (if it shut first: work the lever yourself and run)
        gx = 0.0 + (1.0 if host else -1.0)
        if p.x < -5 and p.z > 70:   # from the lookout: straight along the north side, galloping (Chuck's far south)
            yield from self.walk(-6.0, 80.0, direct=True, run=True)
        yield from self.walk(gx, 84.0, tol=1.2, run=not host)
        if not gs().get("gt") and p.z < coop.L3_OUT_Z and (gs().get("pl") or [0])[0]:
            # the lookout set off when the lever started, so she can beat the clunk: wait for it at the grid
            try:
                yield from self.wait_until(lambda: gs().get("gt"), coop.L3_LEVER_SECS + 2.0, "the lever's clunk")
            except TimeoutError:
                pass
        if not gs().get("gt") and p.z < coop.L3_OUT_Z:
            self.say("the gate shut before I got there: back to the lever")
            yield from self.wait_until(lambda: ch() and ch()[1] < 64.5 and -12 < ch()[0] < 4, 240, "Chuck south")
            yield from self.walk(coop.L3_LEVER[0] - 1.6, coop.L3_LEVER[1], tol=0.5, route=[(14.0, 82.0)])
            yield from self.wait_until(lambda: gs().get("gt"), 20, "the gate to open")
            yield from self.walk(gx, 84.0, tol=1.2, run=True)
        yield from self.walk(gx, 94.0, direct=True)
        if host and "l3_out" not in self.taken:
            self.taken.add("l3_out")
            self.overview("3_out_overview", (10, 9, 102), (0, 0, 82))
        yield from self.wait_until(lambda: gs().get("ph") != "play" or gs().get("lv") != 2, 30, "the level to end")


    def level4(self):
        from breakowt import coop
        gs = self.gs
        host = self.role == "host"
        p = self.g.player
        ch = self.chuck
        if not gs().get("ki"):
            yield from (self.plant_hook() if host else self.plant_pedal())
        if 55.5 < p.x < 76.3 and -50.5 < p.z < -31.5:
            # out of the pen's gate, round the tables and away
            pts = [(63.6, -36.1), (66.5, -34.4), (70.6, -34.7), (74.6, coop.PLANT_BACK), (77.8, coop.PLANT_BACK)]
            for q in [q for q in pts if q[0] > p.x + 0.4]:
                yield from self.walk(*q, tol=0.5, direct=True, run=q[0] > 70)
        T = coop.cooptruck
        i = 0 if host else 1
        me = self.g.coop.my_id()

        def mine():
            lm = gs().get("lm") or []
            return len(lm) == 2 and any(v[2] == me for v in lm)
        if not mine() and not gs().get("gt"):
            if p.x > 50.0 and p.z < -30.0:
                # he comes running to the noise: be gone, up the east side, before he's across the yard
                yield from self.walk(79.0 + i, -20.0, run=True, tol=1.5, direct=True)
                yield from self.walk(72.0 + i, 6.0, run=True, tol=1.5)
            lm = gs().get("lm")
            x, z = next(((v[0], v[1]) for v in (lm[i], lm[1 - i]) if v[2] < 0), (None, None))
            if x is None:
                return                      # (the other cow's got both as far as this one knows: look again)
            pts = [(34.0, 46.0), (-12.0, 44.0)] if x < -20.0 and p.x > 10.0 else []
            for q in pts:
                yield from self.past_chuck(*q, run=True, tol=2.0)
            at_home = math.hypot(x - T.MOOGENES[0], z - T.MOOGENES[1]) < 0.2
            yield from self.past_chuck(x + (1.6 if at_home else 0.0), z - (1.6 if at_home else 0.0), tol=1.0)
            for _ in range(40):             # (Moogenes asks what it's for first)
                if mine():
                    break
                self.g.input("e")
                yield from self.stand(0.6)
            if not mine():
                raise TimeoutError(f"{self.role}: no lantern at ({x}, {z})")
            self.say("got a lantern")
            if host and "l4_lantern" not in self.taken:
                self.taken.add("l4_lantern")
                self.shot("4_lantern")
        if not gs().get("gt"):
            sx, sz = T.STAND[i]
            pts = [(-10.0, 50.0)] if host else [(40.0, 46.0)]
            for q in pts if p.z < 60.0 else []:
                yield from self.past_chuck(*q, sneak=True, tol=2.0)     # (it doesn't show, held under her chin)
            yield from self.past_chuck(sx, sz, sneak=True, tol=0.35)
            p.yaw = 0.0
            p.crouch_toggle = False
            self.say("being a headlight")
            t = 0.0
            while not gs().get("gt"):
                if not mine():
                    return
                yield from self.wait_until(lambda: gs().get("ln") or gs().get("gt") or not mine(), 200, "the other headlight")
                if gs().get("ea"):
                    yield from self.stand(0.2)
                    continue
                yield from self.stand(1.0)
                if gs().get("ln") and not gs().get("ea"):
                    self.g.input("m")
                    yield from self.stand(1.5)
                    t += 1.0
                    if t > 20:
                        raise TimeoutError(f"{self.role}: he won't take us for a truck")
                if host and gs().get("ea") and "l4_truck" not in self.taken:
                    self.taken.add("l4_truck")
                    self.overview("4_headlights", (3.0, 1.7, 62.0), (0.0, 1.0, 75.0))
        self.say("the gate's open: running")
        yield from self.walk(0.8 if i else -0.8, 94.0, run=True, direct=True)
        if host and "l4_out" not in self.taken:
            self.taken.add("l4_out")
            self.overview("4_out_overview", (10, 9, 102), (0, 0, 82))
        yield from self.wait_until(lambda: gs().get("ph") != "play" or gs().get("lv") != 3, 30, "the level to end")

    def plant_pedal(self):
        """The guest runs the line, watching the press for the cow who can't say anything."""
        from breakowt import coopline as L
        from ursina import held_keys
        gs, p = self.gs, self.g.player
        line = self.c._own().line
        yield from self.walk(61.0, -38.4, tol=0.6, direct=True)
        yield from self.walk(*L.PEDAL, tol=0.35, direct=True)
        self.say("on the pedal")
        off, t = False, 0.0
        while not gs().get("ki") and gs().get("lv") == 3:
            kg = gs().get("kg") or []
            x = kg[0][1] + line.kl - kg[0][2] if kg else 0.0
            every = line.every()
            left = every - gs().get("kp", 0.0) % every          # till it's gone back in
            need = (L.PRESS_X + L.PRESS_R - x) / L.SPEED + 0.5
            short = L.PRESS_X - L.PRESS_R - 1.6 < x < L.PRESS_X - L.PRESS_R - 0.25
            hold = short and (left < L.PRESS_DOWN + 0.1 or left - L.PRESS_DOWN < need)
            if hold != off:
                off = hold
                if off and "l6_press" not in self.taken:
                    self.taken.add("l6_press")
                    self.shot("6_short_of_the_press", face=(x, L.RAIL_Z))
            # a step off, and a step back on
            to = (L.PEDAL[0] + 2.0, L.PEDAL[1]) if off else L.PEDAL
            far = math.hypot(to[0] - p.x, to[1] - p.z)
            p.yaw = math.degrees(math.atan2(to[0] - p.x, to[1] - p.z)) if far > 0.3 else 120.0
            held_keys["w"] = int(far > 0.3)
            yield
            t += DT
            if t > 240:
                raise TimeoutError("guest: no incident")
        held_keys["w"] = 0

    def plant_hook(self):
        """The host pushes the trolley in, takes a hook and rides it to the cord."""
        from breakowt import coopline as L
        from ursina import held_keys
        gs, p, g = self.gs, self.g.player, self.g
        line = self.c._own().line
        for go in range(8):
            if gs().get("ki") or gs().get("lv") != 3:
                return
            if p.x > L.FENCE_X:                 # she came off on the far side: back in by the gate
                yield from self.walk(67.0, -36.9, tol=0.6, direct=True)
                yield from self.walk(66.0, -36.1, tol=0.4, direct=True)
                if not gs().get("ko"):
                    g.input("e")
                    yield from self.wait_until(lambda: gs().get("ko"), 5, "the pen's gate")
                yield from self.walk(63.4, -36.1, tol=0.5, direct=True)
            if gs()["kt"] != L.RAIL_Z:
                yield from self.walk(61.2, L.TRACK[0] - 1.9, tol=0.5, route=[(61.0, -44.2)], direct=True)
                yield from self.walk(L.TROLLEY_X, gs()["kt"] - 1.7, tol=0.3, direct=True)
                p.yaw = 0.0
                held_keys["w"] = 1
                yield from self.wait_until(lambda: gs()["kt"] == L.RAIL_Z, 20, "the trolley")
                held_keys["w"] = 0
            yield from self.walk(61.2, L.RAIL_Z, tol=0.35, direct=True)
            p.yaw = 270.0
            held_keys["w"] = 1
            for k in range(26):
                if k in (6, 18) and p.y < 0.5:
                    g.input("space")
                if p.y > 0.8 and p.x < L.TROLLEY_X + 0.3:
                    break
                yield
            held_keys["w"] = 0
            yield from self.stand(0.4)
            if p.y < 0.8:
                continue
            p.yaw = 90.0
            yield from self.wait_until(lambda: gs().get("kr"), 40, "the line to run")
            g.input("e")
            yield from self.wait_until(lambda: line.riding is not None, 4, "a hook")
            self.say("on the hook")
            up = False
            while line.riding is not None and not gs().get("ki"):
                x = line.riding[0] + line.kl - line.riding[1]
                if not up and x > L.FENCE_X - 0.95:
                    up = True
                    g.input("c")
                if abs(x - 63.0) < 0.1 and "l6_hook" not in self.taken:
                    self.taken.add("l6_hook")
                    self.shot("6_on_the_hook")
                if x > L.CORD_X - 0.4 and line.fell is None:
                    g.input("e")
                yield
            yield from self.stand(0.6)
            if gs().get("ki"):
                self.say("an incident")
                self.shot("6_incident", face=(75.8, -35.9))
                return
        raise TimeoutError("host: never got to the cord")

    def past_chuck(self, x, z, sneak=False, run=False, tol=0.9):
        """Walk there, but not through where he is: wait, down low, till he's clear of the way."""
        p = self.g.player
        path = [(q[0], q[2]) for q in self.g.world.find_path((p.x, p.y, p.z), (x, 0.0, z))]
        near = 15.0 if sneak else 24.0

        def clear():
            c = self.chuck()
            if not c or c[5] == "!":
                return False
            a = (p.x, p.z)
            for b in path:
                dx, dz = b[0] - a[0], b[1] - a[1]
                n = dx * dx + dz * dz
                k = 0.0 if n < 1e-6 else max(0.0, min(1.0, ((c[0] - a[0]) * dx + (c[1] - a[1]) * dz) / n))
                if math.hypot(a[0] + dx * k - c[0], a[1] + dz * k - c[1]) < near:
                    return False
                a = b
            return True
        if not clear():
            p.crouch_toggle = True
            yield from self.wait_until(clear, 150, f"Chuck clear of the way to ({x:.0f}, {z:.0f})")
        yield from self.walk(x, z, sneak=sneak, run=run, tol=tol, timeout=120.0)

    # ---------------------------------------------------------------- The Hay Run
    # out of the barn, round into the drive, and up it through the gaps between the churns
    HAY_ROAD = [(22.0, -17.0), (15.0, -25.0), (5.5, -22.0), (2.6, -12.0), (2.4, 14.0), (0.0, 22.0), (-2.2, 30.0),
                (0.0, 38.0), (2.2, 46.0), (0.6, 54.0), (0.0, 61.0), (0.0, 72.0), (0.0, 94.0)]

    def drive(self, pts, slow=None, run=False):
        """At the wheel, through each of pts, with the real keys. slow(): ease off for as long as it says so."""
        from ursina import held_keys
        from breakowt.npc import ang_diff
        tr = self.c._own().tr
        t, stuck = 0.0, 0.0
        try:
            for i, (x, z) in enumerate(pts):
                while math.hypot(tr.x - x, tr.z - z) > 2.2 and not (abs(tr.x - x) < 3 and tr.z > z > 0):
                    if self.c._own().role != "driver" or self.gs().get("ph") != "play":
                        return
                    off = ang_diff(math.degrees(math.atan2(x - tr.x, z - tr.z)), tr.yaw)
                    top = 9.0 if run or z > 80 else (3.0 if abs(off) > 25 else 5.0)
                    if slow is not None and slow():
                        top = 0.0
                    held_keys["w"] = int(tr.speed < top)
                    held_keys["s"] = int(tr.speed > top + 1.0)
                    held_keys["d"], held_keys["a"] = int(off > 3), int(off < -3)
                    yield
                    t += DT
                    stuck = stuck + DT if top > 0 and abs(tr.speed) < 0.4 else 0.0
                    if stuck > 2.0:                     # nose against something: back off and have another go
                        for _ in range(int(FPS * 1.6)):
                            held_keys["w"], held_keys["s"] = 0, 1
                            yield
                        stuck = 0.0
                    if t > 240:
                        raise TimeoutError(f"{self.role}: the tractor's stuck at ({tr.x:.1f},{tr.z:.1f}) for {x, z}")
        finally:
            for k in "wasd":
                held_keys[k] = 0

    def level_hay(self):
        from breakowt import coop, coophay
        gs, p, g = self.gs, self.g.player, self.g
        host = self.role == "host"
        me = self.me()
        own = self.c._own()
        lv = gs().get("lv")
        gone = lambda: gs().get("lv") != lv or gs().get("ph") != "play"
        if p.x < 10.0 and own.role is None and not gs().get("db"):      # out of the pasture, and in by the barn's side door
            if p.x < -18.0:
                yield from self.walk(-15.0, -35.0, tol=1.0)
            yield from self.past_chuck(6.5, 0.7 if host else -0.6, tol=0.9)
            yield from self.walk(8.4, 0.7, tol=0.4, direct=True)
            yield from self.walk(13.0, 0.7, tol=0.6, direct=True)
        if host:
            if own.role != "driver":
                yield from self.walk(*own.tr.at(-2.4 if own.tr.at(-2.4, 0)[0] < 30 else 2.4, 0.0), tol=0.7, timeout=90)
                yield from self.frames(3)
                g.input("e")
                yield from self.wait_until(lambda: own.role == "driver" or gone(), 5, "a place at the wheel")
                self.say("at the wheel")
                if "hay_seat" not in self.taken:
                    self.taken.add("hay_seat")
                    yield from self.frames(15)
                    self.shot("h_seat_flat")
            if not gs().get("on"):
                kicks = lambda: ((self.other() or {}).get("cl") or [0])[0]
                k0 = kicks()
                yield from self.wait_until(lambda: gone() or kicks() > k0, 60, "a kick from behind")
                g.input("space")
                yield from self.wait_until(lambda: gone() or gs().get("on"), 4, "the engine")
                self.say("running")
            if not gs().get("db"):
                yield from self.drive([(22.0, -17.0)])
            yield from self.wait_until(lambda: gone() or any(r != -1 for r in gs().get("rd") or [0]), 90, "a lookout")
            if "hay_drive" not in self.taken:
                self.taken.add("hay_drive")
                yield from self.frames(30)
                self.shot("h_seat_lookout")
            road = [q for q in self.HAY_ROAD if q[1] > own.tr.z or own.tr.z < -12 and q[0] < own.tr.x - 1 or q[1] > 0]
            road = [q for q in road if q[1] > own.tr.z + 1 or own.tr.z < -12]
            yield from self.drive(road)
            self.say("things hit:", gs().get("nh"))
            if not gone():
                g.input("e")
                yield from self.frames(10)
                yield from self.walk(0.0, coophay.OUT_Z + 2.0, direct=True)
        else:
            if not gs().get("on") and own.role is None:
                yield from self.wait_until(lambda: gone() or gs().get("wh", -1) != -1, 60, "a driver")
                yield from self.walk(*own.tr.at(-2.6, -4.6), tol=0.8)
                at = lambda: own.tr.at(0.0, coophay.LOAD[1] - 0.75)
                yield from self.walk(*at(), tol=0.5, direct=True)
                from ursina import held_keys
                shot, own.t_kick = False, 0.0
                while not gone() and not gs().get("on"):        # and lean on it
                    x, z = at()
                    far = math.hypot(p.x - x, p.z - z)
                    p.yaw = math.degrees(math.atan2(x - p.x, z - p.z)) if far > 0.35 else own.tr.yaw
                    held_keys["w"] = int(far > 0.35)
                    if gs()["tc"][3] > 1.0 and not shot:
                        shot = True
                        self.shot("h_shove", face=(own.tr.x, own.tr.z))
                    if "kick" in (own.cue(gs()) or "") and own.t_kick < self.c.t:
                        own.t_kick = self.c.t + 1.0
                        g.input("space")
                    yield
                held_keys["w"] = 0
            if own.role is None:
                yield from self.wait_until(lambda: gone() or gs().get("db") and abs(gs()["tc"][3]) < 0.3, 60,
                                           "the tractor to stop outside")
                yield from self.walk(*own.tr.at(0.0, -5.2), tol=0.8)
                yield from self.frames(3)
                g.input("e")
                yield from self.wait_until(lambda: gone() or own.role is not None, 5, "a place on the hay")
                self.say("up on the hay")
                if "hay_up" not in self.taken:
                    self.taken.add("hay_up")
                    yield from self.frames(15)
                    self.shot("h_on_the_hay")
                g.input("a")
            while not gone() and own.role is not None:
                ch = self.chuck()
                near = bool(ch) and math.hypot(ch[0] - p.x, ch[1] - p.z) < 34.0
                p.crouch_toggle = near or p.z > 76.0
                if near and "hay_flat" not in self.taken:
                    self.taken.add("hay_flat")
                    yield from self.frames(15)
                    self.shot("h_lying_flat")
                yield
            if not gone():
                yield from self.walk(0.0, coophay.OUT_Z + 2.0, direct=True)
        yield from self.wait_until(gone, 40, "the level to end")

    # ---------------------------------------------------------------- Tall, Dark and Bovine
    COAT_ROAD = [(56.0, 27.0), (55.0, 23.5), (40.0, 21.5), (16.0, 22.5), (4.0, 30.0), (0.0, 42.0), (0.0, 76.0), (0.0, 84.8)]

    def hush_walk(self, x, z, **kw):
        """Through Chuck's house: walk while he sings, and stand still while he listens."""
        from ursina import held_keys
        own = self.c._own()
        for _ in self.walk(x, z, **kw):
            while own._listening(self.gs()) and self.gs().get("ph") == "play":
                held_keys["w"] = 0
                self.last_pos = (self.g.player.x, self.g.player.z)
                yield
            yield

    def level_coat(self):
        from breakowt import coopcoat as cc
        from breakowt.cooplevel import CALL_KEYS
        gs, p, g = self.gs, self.g.player, self.g
        own = self.c._own()
        lv = gs().get("lv")
        gone = lambda: gs().get("lv") != lv or gs().get("ph") != "play"
        host = self.role == "host"
        keyfor = {v: k for k, v in CALL_KEYS.items() if len(k) == 1}
        legs = not host             # the guest does the walking, and the host's the one on top
        inside = [(66.0, 41.0), (49.0, 41.0), (49.0, 38.0)]
        if p.x < 40.0 and own.place_i is None and not gs().get("co"):   # out of the pasture, and round to his back door
            for q in ((-15.0, -35.0), (40.0, 24.0), (74.0, 24.0), (74.0, 41.0)):
                yield from self.walk(*q, tol=1.4, run=True)
        if own.place_i is None and not gs().get("co"):
            if legs:
                if p.x > 68.0:
                    yield from self.walk(70.0, 41.0, tol=0.6)
                if not gs().get("bo"):
                    yield from self.hush_walk(64.6, 41.0, direct=True, tol=0.6)
                    g.input("e")
                    yield from self.wait_until(lambda: gs().get("bo"), 5, "the boots")
                    self.say("got his boots")
                yield from self.hush_walk(56.0, 32.5, route=[q for q in inside if q[0] < p.x], direct=True, tol=0.5)
                self.shot("c_pegs", face=cc.PEG)
                yield from self.wait_until(lambda: gone() or own.place_i == 0, 120, "her to climb up")
            else:
                yield from self.wait_until(lambda: gone() or gs().get("bo"), 60, "the boots to go")
                if p.x > 68.0:
                    yield from self.walk(70.0, 41.0, tol=0.6)
                yield from self.hush_walk(54.3, 33.6, route=[q for q in inside if q[0] < p.x], direct=True, tol=0.5)
                yield from self.wait_until(lambda: gone() or math.hypot(self.other()["x"] - 56.0, self.other()["z"] - 32.5) < 1.0,
                                           60, "her under the peg")
                yield from self.frames(6)
                g.input("e")
                yield from self.wait_until(lambda: gone() or own.place_i == 1, 5, "a leg up")
                yield from self.frames(6)
                g.input("e")
                yield from self.wait_until(lambda: gone() or gs().get("co"), 5, "the coat")
                self.say("in his coat")
        elif own.place_i is None and not legs:              # they'd come apart somewhere: back together
            o = self.other()
            yield from self.walk(o["x"] + 1.4, o["z"], tol=0.9)
            g.input("e")
            yield from self.frames(20)
        if legs:
            yield from self._coat_legs(own, gone, keyfor)
        else:
            yield from self._coat_eyes(own, gone, keyfor)

    def _coat_legs(self, own, gone, keyfor):
        gs, p, g = self.gs, self.g.player, self.g
        yield from self.wait_until(lambda: gone() or gs().get("co"), 30, "the coat")
        for _ in range(10):
            yield
        if "coat_legs" not in self.taken:
            self.taken.add("coat_legs")
            self.shot("c_inside")
        calls = lambda: ((self.other() or {}).get("cl") or [0, 0])
        heard = calls()[0]

        def busy():
            """Anything but walking: copying Chuck, or kicking out a number for Dale."""
            nonlocal heard
            if own._copying(gs()):
                n, code = calls()
                if n != heard and code in keyfor:
                    heard = n
                    g.input(keyfor[code])
                return True
            return gs().get("dl", [0])[0] == 1
        while not gone() and own.place_i == 0 and gs().get("dl", [0])[0] != 1:
            road = [q for q in self.COAT_ROAD if not (abs(p.z - q[1]) < 1.6 and abs(p.x - q[0]) < 1.6)]
            near = min(range(len(self.COAT_ROAD)), key=lambda i: math.hypot(self.COAT_ROAD[i][0] - p.x, self.COAT_ROAD[i][1] - p.z))
            road = self.COAT_ROAD[near:] if p.z < 29.0 or p.x < 40.0 else [(56.0, 31.2)] + self.COAT_ROAD
            it = self.walk(*road[-1], route=road[:-1], direct=True, tol=1.0, timeout=200)
            for _ in it:
                if busy():
                    it.close()
                    break
                yield
            while not gone() and busy() and gs().get("dl", [0])[0] != 1:
                yield
            yield
        while not gone() and own.place_i == 0 and gs().get("dl", [0])[0] == 1:
            n, code = calls()
            q = gs()["dl"][1]
            if q >= 0 and n != heard:
                heard = n
                topic = next(i for i, (c, _) in enumerate(self._topics()) if c == code)
                if "coat_note" not in self.taken:
                    self.taken.add("coat_note")
                    yield from self.frames(5)
                    self.shot("c_note")
                    self.say("felt", own.sign.big.text if own.sign is not None else "NOTHING: her stamp never came")
                    assert own.sign is not None, "a stamp wasn't felt"
                for _ in range(gs()["fa"][topic]):
                    g.input("space")
                    yield from self.frames(5)
            yield
        if not gone() and gs().get("dl", [0])[0] == 2:
            yield from self.walk(0.0, 92.5, direct=True)
        yield from self.wait_until(gone, 30, "the level to end")

    @staticmethod
    def _topics():
        from breakowt.coopcoat import TOPICS
        return TOPICS

    def _coat_eyes(self, own, gone, keyfor):
        """On top: call what Chuck does, and what Dale's asking about."""
        gs, p, g = self.gs, self.g.player, self.g
        told, asked, still, kicks = None, None, 0.0, 0
        while not gone() and own.place_i is not None:
            m = self.c.st.get("mi")
            if m and m["s"] >= 2:
                ch = self.c.chuck
                p.yaw = math.degrees(math.atan2(ch.x - p.x, ch.z - p.z))
                p.pitch = 8
                if m["s"] == 3 and told != (m["n"], m["odd"]) and m["t"] > 0.5:
                    told = (m["n"], m["odd"])
                    if "coat_mirror" not in self.taken:
                        self.taken.add("coat_mirror")
                        self.shot("c_mirror")
                        r = math.radians(m["yaw"])
                        mx, mz = (ch.x + p.x) / 2, (ch.z + p.z) / 2
                        self.overview("c_mirror_side", (mx + math.cos(r) * 4.6, 1.9, mz - math.sin(r) * 4.6), (mx, 1.35, mz))
                    g.input(keyfor[m["code"]])
            dl = gs().get("dl") or [0, -1, 0, 0]
            if dl[0] == 1 and dl[1] >= 0:
                if asked != dl[3]:
                    asked, still, kicks = dl[3], 0.0, 0
                    self.say("Dale's asking about", self._topics()[dl[1]][1])
                    if "coat_dale" not in self.taken:
                        self.taken.add("coat_dale")
                        p.yaw, p.pitch = 38.0, 6
                        yield from self.frames(4)
                        self.shot("c_dale")
                    g.input(keyfor[self._topics()[dl[1]][0]])
                still = still + DT if dl[2] == kicks and kicks else 0.0
                kicks = dl[2]
                if still > 1.2:
                    g.input("e")
                    still = 0.0
                    yield from self.frames(12)
                    asked = None if (gs().get("dl") or [0, 0, 0, 0])[3] == dl[3] else dl[3]
            yield
        if not gone():
            self.say("off her back")

    PLANS = (level1, level2, level3, level4, level_hay, level_coat)


class Pace:
    """Keeps the two copies' clocks together. Each runs as fast as it can, and how fast that is depends on whose window
    is in front: a guest running at twice the host's speed can't carry a plank with it (or get anywhere near a real
    game's timing). Whoever's ahead waits. The clocks are shared in a small file in the shots folder."""
    GONE = 1e12

    def __init__(self, shots, role):
        import mmap
        from panda3d.core import ClockObject
        path = Path(shots) / "pace.bin"
        if role == "host" or not path.exists():
            path.write_bytes(struct.pack("dd", 0.0, 0.0))
        self.file = open(path, "r+b")
        self.mem = mmap.mmap(self.file.fileno(), 16)
        self.i = 0 if role == "host" else 1
        self.clock = ClockObject.getGlobalClock()
        self.base = self.clock.getFrameTime() - self.other()    # the guest starts at the host's time

    def other(self):
        return struct.unpack_from("d", self.mem, 8 * (1 - self.i))[0]

    def step(self):
        now = self.clock.getFrameTime() - self.base
        struct.pack_into("d", self.mem, 8 * self.i, now)
        t = time.monotonic()
        while 0.0 < self.other() < now - 2.5 * DT and time.monotonic() - t < 5.0:
            time.sleep(0.001)

    def done(self):
        struct.pack_into("d", self.mem, 8 * self.i, self.GONE)


def player(role, shots, size, fps):
    global FPS, DT
    FPS, DT = fps, 1.0 / fps
    os.environ["BREAKOWT_SAVE_DIR"] = tempfile.mkdtemp(prefix=f"coop_{role}_")      # (before breakowt's imported)
    import harness
    from breakowt import coop, netproto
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
        coop.begin(g, "host", name="Ethan", port=PORT, level=int(os.environ.get("COOPCHECK_LEVEL", "0")))
    else:
        g.story.open_title("coop_join")
        g.story.title_field.text = f"127.0.0.1:{PORT}"
        harness.step(app, 3)
        harness.shot(app, str(Path(shots) / "join_0_title_join"))
        coop.begin(g, "join", f"127.0.0.1:{PORT}", name="Bessie")
    bot = Bot(app, g, role, shots)
    plan = bot.run()
    said = ""
    ok = False
    lobby_shot = False
    pace = Pace(shots, role)
    t0 = time.monotonic()
    try:
        while time.monotonic() - t0 < float(os.environ.get("COOPCHECK_LIMIT", "3000")):
            app.step()
            pace.step()
            time.sleep(0.003)
            if role == "host" and not lobby_shot and g.coop is not None and g.coop.gs.get("ph") == "wait" \
                    and g.coop.t > 2.0:
                lobby_shot = True
                harness.shot(app, str(Path(shots) / "host_0_lobby"))
            if role == "join" and "hint" not in bot.asked and bot.gs().get("ph") == "play" \
                    and bot.gs().get("lv") == 0 and bot.gs().get("tm", 0) > 20:
                bot.asked.add("hint")
                g.input("h")
            pt = g.ui.popup.text if g.ui.popup_bg.enabled else ""
            if pt and pt != said:
                said = pt
                bot.say("Moocrates says:", pt.replace("\n", " ")[:110])
                lv = bot.gs().get("lv", 0)
                asked = pt.startswith("Moocrates, from across the farm") or "hint" in bot.asked
                f = g.coop.friend if g.coop else None
                if pt.startswith("Moocrates") and f is not None and role == "host" and f"line{lv}" not in bot.taken \
                        and bot.gs().get("ph") == "play" and not asked and lv == 0:
                    bot.taken.add(f"line{lv}")
                    for _ in range(12):
                        app.step()
                    bot.shot(f"{lv + 1}_moocrates_line", face=(f.x, f.z))
                elif asked and "hint" not in bot.taken and role == "join":
                    bot.taken.add("hint")
                    for _ in range(12):
                        app.step()
                    bot.shot("7_moocrates_hint")
            if g.coop is not None and int(g.coop.t / 10) != int((g.coop.t - DT) / 10):
                gs = bot.gs()
                p = g.player
                bot.say(f"lv {gs.get('lv')} {gs.get('ph')} me ({p.x:.0f},{p.z:.0f}) chuck {gs.get('ch')} "
                        f"sg {gs.get('sg')} cb {gs.get('cb')} bl {gs.get('bl')} lk {gs.get('lk')} pk {gs.get('pk')} gt {gs.get('gt')} "
                        f"t {gs.get('tm')} lv1 {gs.get('lv1')} sn {gs.get('sn')}"
                        + (f" cut {g.coop.st.get('cut', 0):.1f}" if role == "host" and g.coop.level == 0 else "")
                        + (f" chuck->{g.coop.chuck.mode} {[(round(q[0]), round(q[2])) for q in g.coop.chuck.path[-1:]]} ri {g.coop.chuck.ri}" if role == "host" else ""))
            try:
                next(plan)
            except StopIteration:
                ok = "ending" in bot.taken
                break
    except Exception:
        import traceback
        traceback.print_exc()
    pace.done()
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
