"""Walking into things, and standing still once a co-op level's cleared.

    xvfb-run -a python tools/bumpcheck.py

Single player and co-op (solo test mode):
  * walking into a stack of buckets or a trash can knocks it over (Ethan: walking into them did nothing; the
    old check went by the speed you actually moved at, which is nothing once its collider has stopped you);
  * sneaking into one leaves it standing (sneak past if you'd rather it stayed up);
  * walking past one, not into it, leaves it standing.
Co-op: cows shoulder each other aside instead of walking through each other, but can always squeeze past, and one who's
standing still stays where she is. The first cow out waits there while the level's still on: she can wander about a bit, but
not off, and not back in the others' way. Once a level's cleared you see everyone gallop off, and can't move until the next
one starts (walking on under "Level cleared!" took you through the long grass); you can again once it has.
Out of breath: she says so, the bar goes red, and she can gallop again a moment later.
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
    far = math.hypot(p.x - x0, p.z - z0)
    check(p.tether is not None and far > 2.0, f"co-op: the first cow out can wander about while she waits (moved {far:.2f} m)")
    for yaw in (180.0, 90.0, 0.0, 270.0):
        p.yaw = yaw
        held_keys["w"] = held_keys["shift"] = 1
        for _ in range(90):
            steps(1)
            far = max(far, math.hypot(p.x - x0, p.z - z0))
            inmost = p.z if yaw == 180.0 else max(inmost, p.z)
        held_keys["w"] = held_keys["shift"] = 0
    check(far < 2 * coop.WAIT_ROOM + 0.3, f"co-op: but not off into the hills (never more than {far:.2f} m)")
    check(inmost < z0 + 0.3, f"co-op: nor back into the gap the others need (z {inmost:.2f}, out at {z0:.2f})")
    p.yaw = 180.0
    check(c.gs.get("ph") == "play", "co-op: one cow out doesn't end the level")
    p.teleport(gx, 0.0, coop.L1_OUT_Z + 6.0, 0.0)
    steps(5)
    x0, z0 = p.x, p.z
    held_keys["w"] = 1
    steps(30)
    held_keys["w"] = 0
    check(p.tether is None and math.hypot(p.x - x0, p.z - z0) > 1.0, "co-op: back inside, she's free again")
    # walking into the other cow: held up, not stopped, and she stays put
    o = c.core.other
    ox, oz = -30.0, -40.0
    o["x"], o["y"], o["z"], o["yaw"], o["spd"] = ox, 0.0, oz, 90.0, 0.0
    p.teleport(ox, 0.0, oz - 6.0, 0.0)
    steps(30)
    held_keys["w"] = 1
    near, t_in, t_free, side = 9.0, 0, 0, 0.0
    for _ in range(240):
        steps(1)
        d = math.hypot(p.x - o["x"], p.z - o["z"])
        near = min(near, d)
        t_in += d < coop.COW_ROOM
        t_free += 1
        if p.z > oz + 3.0:
            break
    held_keys["w"] = 0
    walk = 2 * coop.COW_ROOM / 4.0 * 30         # how many frames it'd take to walk straight through her
    check(t_in > walk * 1.4, f"co-op: the other cow's in the way ({t_in} frames to get by, {walk:.0f} straight through her)")
    check(p.z > oz + 3.0, f"co-op: but you can squeeze past her (in {t_free / 30:.1f} s)")
    check(math.hypot(o["x"] - ox, o["z"] - oz) < 0.01, "co-op: and she isn't moved off what she's standing on")
    steps(30)                                   # (she's done walking)
    p.teleport(ox + 0.6, 0.0, oz, 90.0)
    steps(40)
    check(math.hypot(p.x - ox, p.z - oz) < 0.7, "co-op: standing still next to her, you aren't moved either")
    held_keys["w"] = 1
    steps(3)
    held_keys["w"] = 0
    steps(30)
    check(math.hypot(p.x - o["x"], p.z - o["z"]) > coop.COW_ROOM - 0.12,
          f"co-op: stop inside her and you're eased out ({math.hypot(p.x - o['x'], p.z - o['z']):.2f} m apart)")
    # out of breath
    p.teleport(-34.0, 0.0, -52.0, 0.0)
    steps(5)
    heard = []
    play = g.audio.play
    g.audio.play = lambda name, *a, **k: (heard.append(name), play(name, *a, **k))[1]
    p.stamina = 0.06
    held_keys["w"] = held_keys["shift"] = 1
    red, walked, again = False, False, False
    for _ in range(80):
        steps(1)
        red = red or (g.ui.stam.enabled and g.ui.stam.color[0] > 0.8 and g.ui.stam.color[1] < 0.3)
        walked = walked or (red and p.speed < 4.3)
        again = again or (walked and p.galloping)
    held_keys["w"] = held_keys["shift"] = 0
    g.audio.play = play
    check(heard.count("cow_puff") >= 1 and red and walked, f"out of breath: she puffs, the bar's red, and she's down to a walk "
                                                       f"(puffs {heard.count('cow_puff')}, red {red}, walking {walked})")
    check(again, "out of breath: she can gallop again once she's got it back")
    p.stamina = 1.0
    # cleared: no moving
    p.teleport(-30.0, 0.0, -40.0, 0.0)
    steps(5)
    c._set_phase("clear")
    until(lambda: c.gs.get("ph") == "clear", 120)
    steps(20)
    a = [(e.x, e.z) for e in c.away_ents]
    x0, z0 = p.x, p.z
    held_keys["w"] = 1
    steps(45)
    held_keys["w"] = 0
    b = [(e.x, e.z) for e in c.away_ents]
    check(c.away and g.cam_free and len(a) == 3 and all(math.dist(u, v) > 5.0 for u, v in zip(a[:2], b[:2])),
          "co-op: cleared, and both cows gallop off, with Chuck too late behind them")
    check(not p.body.enabled and not any(r.model.enabled for r in c.remotes.values()), "co-op: and nobody's there twice")
    check(math.hypot(p.x - x0, p.z - z0) < 0.05, f"co-op: no moving once the level's cleared "
                                                 f"(moved {math.hypot(p.x - x0, p.z - z0):.2f} m)")
    until(lambda: c.gs.get("ph") == "play" and g.ui.card_alpha < 0.01, 1200)
    c.chuck.set_on(False)
    check(not c.away and not c.away_ents and not g.cam_free, "co-op: the next level's from your own eyes again")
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
