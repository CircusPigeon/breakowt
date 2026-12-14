"""Co-op check: two real copies of the game, a host and a guest, play all three co-op levels together.

    xvfb-run -a python tools/coopcheck.py [SHOT_DIR] [--size 640x360] [--host-size 1280x720]

Starts both copies (each in its own process, talking over UDP on this machine), drives each cow with a small
bot that plays its part (one holds a latch while the other holds the other one; one moos to lure Chuck while
the other steals the feed; one works the gate lever while the other waits at the plank, then both carry it),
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
        if self.last_pos is not None and math.hypot(p.x - self.last_pos[0], p.z - self.last_pos[1]) > 6:
            self.last_pos = (p.x, p.z)
            raise Caught()
        self.last_pos = (p.x, p.z)

    def walk(self, x, z, run=False, tol=0.9, timeout=60.0, route=None):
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
                self.shot("1_two_keys_latches", face=(o["x"], o["z"]) if o else None)
                self.overview("1_two_keys_overview", (-6, 14, -14), (-20, 0, -35))
        ex, ez = coop.L1_EXIT
        yield from self.walk(ex + (0 if host else 1.5), ez + (0 if host else 1.5), run=True)
        yield from self.wait_until(lambda: gs().get("lv") != 0, 60, "level 2")

    def level2(self):
        from breakowt import coop
        if self.role == "join":
            yield from self._decoy()
        else:
            yield from self._thief()

    def _chuck_away(self):
        ch = self.chuck()
        if not ch:
            return False
        px, pz = coop_post()
        return ch[5] == "?" and math.hypot(ch[0] - px, ch[1] - pz) > 8

    def _decoy(self):
        from breakowt import coop
        gs = self.gs
        moo_at = (18.0, -24.0)
        hide = (30.0, -11.0)
        yield from self.walk(*moo_at, route=[(-12.0, -22.0), (14.0, -14.0)])
        n = 0
        while gs().get("lv") == 1 and gs().get("ph") == "play":
            yield from self.walk(*moo_at)
            ch = self.chuck()
            self.g.input("m")
            n += 1
            self.say(f"moo #{n} to lure Chuck")
            yield from self.stand(0.6)
            if n == 1 and "l2_decoy" not in self.taken:
                self.taken.add("l2_decoy")
                yield from self.stand(1.4)
                ch = self.chuck()
                self.shot("2_decoy_chuck_coming", face=(ch[0], ch[1]) if ch else None)
            yield from self.walk(*hide, run=True)
            # wait until Chuck's back at his post, then do it again
            yield from self.wait_until(lambda: gs().get("lv") != 1 or (self.chuck() and self.chuck()[5] == "" and
                                       math.hypot(self.chuck()[0] - coop.L2_POST[0],
                                                  self.chuck()[1] - coop.L2_POST[1]) < 2.5), 90, "Chuck back")

    def _thief(self):
        from breakowt import coop
        gs = self.gs
        stage = (-8.0, -52.0)
        yield from self.walk(*stage)
        while gs().get("lv") == 1 and gs().get("ph") == "play":
            sk = gs().get("sk", [])
            if 0 in sk:
                yield from self.walk(coop.L2_CART[0] + 1.2, coop.L2_CART[1] + 1.2, run=True)
                self.say("sack in the cart:", sum(1 for c in gs().get("sk", []) if c == -2), "of", len(sk))
                continue
            home = [i for i, c in enumerate(sk) if c == -1]
            if not home:
                yield
                continue
            yield from self.walk(*stage)
            yield from self.wait_until(lambda: gs().get("lv") != 1 or self._chuck_away(), 120, "Chuck to leave")
            if gs().get("lv") != 1:
                return
            i = home[0]
            sx, sz = coop.L2_SACKS[i]
            yield from self.walk(sx, sz, run=True, tol=0.8)
            yield from self.frames(4)
            if 0 in gs().get("sk", []) and "l2_sack" not in self.taken:
                self.taken.add("l2_sack")
                yield from self.walk(0.0, -46.0, run=True)
                self.overview("2_decoy_sack_overview", (-14, 10, -34), (4, 0, -44))

    def level3(self):
        from breakowt import coop
        gs = self.gs
        host = self.role == "host"
        pk = lambda: gs().get("pk") or [coop.L3_PLANK[0], coop.L3_PLANK[1], 90, 0]
        if not gs().get("gt") and not host:
            lx, lz = coop.L3_LEVER
            yield from self.walk(lx - 1.6, lz, tol=0.5, route=[(-20.0, 44.0), (30.0, 44.0)])
            self.say("on the lever")
            yield from self.wait_until(lambda: gs().get("gt"), 20, "the gate to open")
            if "l3_lever" not in self.taken:
                self.taken.add("l3_lever")
                self.shot("3_grid_lever_gate_open", face=(0.0, 86.0))
        if not gs().get("ld"):
            # both to the plank's pile (the lever cow comes back round the south side)
            x0, z0 = pk()[0], pk()[1]
            me = (x0 - 1.0, z0 - 1.2) if host else (x0 + 1.0, z0 + 1.2)
            yield from self.walk(*me, route=None if host else [(30.0, 44.0), (-20.0, 44.0)])
            self.say("at the plank")
            yield from self.wait_until(lambda: (self.other() and math.hypot(self.other()["x"] - pk()[0],
                                                                            self.other()["z"] - pk()[1]) < 3.0
                                                 and gs().get("gt")), 120, "the other cow at the plank")
            # go when Chuck's on the far side of his round, walking away
            yield from self.wait_until(lambda: self.chuck() and self.chuck()[0] > 9, 90, "Chuck on the far side")
            self.say("carrying the plank")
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
                    self.shot("4_grid_carry_plank", face=(o["x"], o["z"]) if o else None)
                yield
            yield from self.wait_until(lambda: gs().get("ld") or gs().get("lv") != 2, 20, "the plank to go down")
            self.say("plank laid")
        yield from self.walk(0.0 + (1.0 if host else -1.0), 94.0, run=True)
        if host and "l3_out" not in self.taken:
            self.taken.add("l3_out")
            self.overview("5_grid_out_overview", (10, 9, 102), (0, 0, 82))
        yield from self.wait_until(lambda: gs().get("ph") != "play" or gs().get("lv") != 2, 30, "the level to end")


def coop_post():
    from breakowt import coop
    return coop.L2_POST[0], coop.L2_POST[1]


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
                        f"sk {gs.get('sk')} pk {gs.get('pk')} gt {gs.get('gt')} sc {gs.get('sc')}")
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
