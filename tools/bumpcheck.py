"""Walking into things, and standing still once a co-op level's cleared.

    xvfb-run -a python tools/bumpcheck.py

Single player and co-op (solo test mode):
  * walking into a stack of buckets or a trash can knocks it over (Ethan: walking into them did nothing; the
    old check went by the speed you actually moved at, which is nothing once its collider has stopped you);
  * sneaking into one leaves it standing (sneak past if you'd rather it stayed up);
  * walking past one, not into it, leaves it standing.
Co-op: the first cow out waits there (can't walk off) while the level's still on; once a level's cleared you can't move until the next one starts (walking on under "Level cleared!" took
you through the long grass), and you can again once it has.
Prints ok/FAIL per check and BUMPCHECK OK / FAILED.
"""
from __future__ import annotations

import math
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))


def main():
    os.environ["BREAKOWT_SAVE_DIR"] = tempfile.mkdtemp(prefix="bump_save_")
    import harness
    from ursina import held_keys
    from breakowt import coop
    app, g = harness.boot(size=(960, 540), fps=30)
    fails = []

    def check(ok, what):
        print(("ok   " if ok else "FAIL ") + what, flush=True)
        if not ok:
            fails.append(what)

    def steps(n):
        harness.step(app, n)

    def until(cond, limit=3000):
        for _ in range(limit):
            if cond():
                return True
            app.step()
        return cond()

    def knock(key):
        return next(k for k in g.knockables if k["key"] == key)

    def walk(key, dx, dz, yaw, secs, sneak=False, keys=("w",)):
        """Stand dx, dz off it facing yaw, then hold the keys for secs."""
        k = knock(key)
        p = g.player
        p.teleport(k["x"] + dx, 0.0, k["z"] + dz, yaw)
        p.crouch_toggle = sneak
        steps(5)
        for kk in keys:
            held_keys[kk] = 1
        steps(int(secs * 30))
        for kk in keys:
            held_keys[kk] = 0
        p.crouch_toggle = False
        steps(10)
        return k

    def mode_checks(tag):
        g.audio.play = lambda *a, **kw: None
        k = walk("buckets", 0.0, -2.4, 0.0, 1.2)
        check(k["down"], f"{tag}: walking into the stack of buckets knocks it over")
        k = walk("trashcan", 0.0, -2.4, 0.0, 1.2)
        check(k["down"], f"{tag}: walking into the trash can knocks it over")
        k = walk("trashcan2", 0.0, -2.4, 0.0, 2.0, sneak=True)
        check(not k["down"], f"{tag}: sneaking into the other trash can leaves it standing")
        k = walk("buckets2", 1.6, -2.4, 0.0, 1.5)
        check(not k["down"], f"{tag}: walking past the other buckets, not into them, leaves them standing")
        for key in ("buckets", "trashcan", "trashcan2", "buckets2"):
            k = knock(key)
            k["down"] = False
            k["ent"].rotation = (0, 0, 0)
            k["ent"].y = 0

    # ---------------------------------------------------------------- single player
    g.story.new_game(3)
    free = [0]

    def ready():
        if g.in_dialogue and g.ui.dlg_page_revealed():
            g.input("space")
        free[0] = free[0] + 1 if (g.controls_enabled() and not g.in_dialogue and not g.busy) else 0
        return free[0] > 30
    check(until(ready), "single player: in control after the day's start")
    g.farmer.update = lambda dt: None           # (Chuck stays out of it)
    mode_checks("single player")

    # ---------------------------------------------------------------- co-op
    coop.begin(g, "solo", level=0)
    until(lambda: g.coop is not None and g.coop.gs.get("ph") == "play" and g.ui.card_alpha < 0.01, 900)
    c = g.coop
    c.chuck.set_on(False)
    steps(10)
    mode_checks("co-op")
    # the first cow out waits outside (Ethan: she ran off into the hills while the other was still getting out)
    p = g.player
    gx, gz = coop.L1_CUT
    p.teleport(gx, 0.0, coop.L1_OUT_Z - 3.5, 180.0)
    steps(5)
    x0, z0 = p.x, p.z
    held_keys["w"] = 1
    steps(45)
    held_keys["w"] = 0
    check(p.stay_put and math.hypot(p.x - x0, p.z - z0) < 0.05, f"co-op: the first cow out can't walk off "
                                                           f"(held {p.stay_put}, moved {math.hypot(p.x - x0, p.z - z0):.2f} m)")
    check(c.gs.get("ph") == "play", "co-op: one cow out doesn't end the level")
    p.teleport(gx, 0.0, coop.L1_OUT_Z + 6.0, 0.0)
    steps(5)
    x0, z0 = p.x, p.z
    held_keys["w"] = 1
    steps(30)
    held_keys["w"] = 0
    check(not p.stay_put and math.hypot(p.x - x0, p.z - z0) > 1.0, "co-op: back inside, she moves again")
    # cleared: no moving
    p.teleport(-30.0, 0.0, -40.0, 0.0)
    steps(5)
    c._set_phase("clear")
    until(lambda: c.gs.get("ph") == "clear", 120)
    steps(40)                                   # (the cleared hop lands)
    x0, z0 = p.x, p.z
    held_keys["w"] = 1
    steps(45)
    held_keys["w"] = 0
    check(math.hypot(p.x - x0, p.z - z0) < 0.05, f"co-op: no moving once the level's cleared "
                                                 f"(moved {math.hypot(p.x - x0, p.z - z0):.2f} m)")
    until(lambda: c.gs.get("ph") == "play" and g.ui.card_alpha < 0.01, 1200)
    c.chuck.set_on(False)
    x0, z0 = p.x, p.z
    held_keys["w"] = 1
    steps(30)
    held_keys["w"] = 0
    check(c.level == 1 and math.hypot(p.x - x0, p.z - z0) > 1.0,
          f"co-op: moving again once the next level's started (level {c.level + 1}, "
          f"moved {math.hypot(p.x - x0, p.z - z0):.2f} m)")
    print("BUMPCHECK " + ("OK" if not fails else f"FAILED ({len(fails)})"), flush=True)
    os._exit(0 if not fails else 1)


if __name__ == "__main__":
    main()
