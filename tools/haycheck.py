"""The Hay Run, rule by rule: one copy of the game practising alone, with every cow, churn and Chuck put where the rule
under test needs them. (tools/coopcheck.py plays the level through, with two copies.)

    python -B tools/haycheck.py [SHOT_DIR]
"""
from __future__ import annotations

import math
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def main():
    os.environ["BREAKOWT_SAVE_DIR"] = tempfile.mkdtemp(prefix="hay_save_")
    import harness
    shots = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)
    app, g = harness.boot(size=(1280, 720), fps=30)
    from ursina import held_keys
    from breakowt import coop, coophay
    fails = []

    def check(ok, what):
        print(("ok   " if ok else "FAIL ") + what, flush=True)
        if not ok:
            fails.append(what)

    def step(n=1):
        for _ in range(n):
            app.step()

    def until(cond, secs=10.0):
        for _ in range(int(secs * 30)):
            if cond():
                return True
            app.step()
        return bool(cond())

    def press(*keys, after=3):
        for k in keys:
            g.input(k)
            step(after)

    def look(name):
        if shots:
            harness.shot(app, str(shots / name))

    g.story.start(0)
    step(10)
    lv = next(n for n, L in enumerate(coop.LEVELS) if L["key"] == "tractor")
    w = g.world
    parked = (tuple(w.tractor.position), w.tractor.rotation_y)
    coop.begin(g, "solo", level=lv)
    until(lambda: g.coop is not None and g.coop.gs.get("ph") == "play", 40)
    c, p = g.coop, g.player
    own = c._own()
    ch = c.chuck
    gs = lambda: c.gs
    said = []
    was_line = c._chuck_line
    c._chuck_line = lambda key, *a, **k: (said.append(key), was_line(key, *a, **k))[1]

    def put(x, z, yaw=0.0):
        """The cow you're playing, there."""
        p.teleport(x, 0.0, z, yaw)
        step(2)

    def tractor(x, z, yaw, speed=0.0):
        """The tractor (once it's running), there, going like that."""
        own.tr.place(x, z, yaw)
        own.tr.speed = speed
        c.st["tc"] = [x, z, yaw, speed]
        c.st["bumps"] = own.tr.bumps
        c.st["grass_t"] = 0.0

    def chuck(x, z, face=None):
        """Chuck there, looking at that (or out of it altogether)."""
        ch.set_on(True)
        ch.x, ch.z = x, z
        ch.path, ch.mode, ch.look_t, ch.marker = [], "look", 3.0, ""
        ch.susp.clear()
        if face is not None:
            ch.yaw = math.degrees(math.atan2(face[0] - x, face[1] - z))
        ch._apply()

    chuck_off = lambda: ch.set_on(False)
    chuck_off()

    # ---- the barn
    check(own.tr is not None and not w.colliders["tractor"].enabled, "the tractor's got its load on")
    check(not w.doors["barn_left"].is_open, "the barn's shut")
    step(20)
    put(*own.tr.at(-2.4, 0.0))
    check((c._bale_action(gs()) or [0, 0])[1] == coophay.WHEEL, "E by the seat takes the wheel")
    press("e")
    check(until(lambda: own.role == "driver", 2), "at the wheel")
    check(g.vehicle is own.tr and p.driving, "the keys drive now")
    # the other cow shoves
    o = c.core.other

    def other(x, z, **kw):
        o.update(x=x, y=0.0, z=z, **kw)

    def shove(until_what, secs=20.0):
        for _ in range(int(secs * 30)):
            if until_what():
                return True
            other(*own.tr.at(0.0, coophay.LOAD[1] - 0.75))
            app.step()
        return False
    check(shove(lambda: gs()["tc"][3] > 0.6), "it rolls when she's shoved")
    press("space")
    check(gs()["cf"][0] == 1 and not gs()["on"], "too soon: it coughs and stops")
    check(shove(lambda: gs()["cf"][1] == 1), "too late: its nose hits the doors")
    check(not gs()["db"], "... which stay shut")
    other(19.0, 2.0)
    z = gs()["tc"][1]
    step(60)
    check(gs()["tc"][1] > z + 0.5, "and it settles back when nobody's shoving")
    until(lambda: c.st["gone"] <= 0.01, 12)
    check(shove(lambda: gs()["tc"][3] > coophay.CLUTCH_V + 0.1), "another go")
    press("space")
    check(bool(gs()["on"]), "the engine catches")
    look("1_running")
    # ---- out of the doors
    other(19.0, 2.0)
    chuck(-10.0, 30.0)
    held_keys["w"] = 1
    check(until(lambda: gs()["db"], 8), "through the barn doors")
    check(until(lambda: own.tr.z < -17.0, 8), "and out")
    held_keys["w"] = 0
    check("barn_go" in said and ch.mode == "investigate", "Chuck heard that")
    check(gs()["bd"] == 1, "the doors don't count against you")
    chuck_off()
    # ---- up on the hay: Tab to the other cow and climb on
    until(lambda: abs(own.tr.speed) < 0.1, 6)
    press("tab", after=6)
    check(own.role is None and gs()["wh"] == 0, "Tab: you're the other cow, and the first keeps the wheel")
    put(*own.tr.at(0.0, -5.2))
    check((c._bale_action(gs()) or [0, 0])[1] == coophay.UP, "E at the back climbs up")
    press("e")
    check(until(lambda: own.role == 0, 2), "up on the hay")
    step(20)
    check(p.y > 2.0 and p.eye > 1.2, "standing on top of it")
    press("d")
    check(own.last_call == 2, "D stamps right")
    look("2_on_the_hay")
    # ---- what Chuck can see
    tractor(0.0, 26.0, 0.0)
    step(3)
    me, mate = c.my_id(), 1 - c.my_id()

    def suspects(secs=1.2):
        """How far each of them has got his suspicions up, from 10 m off with the tractor in plain view."""
        chuck(9.0, 32.0, (0.0, 26.0))
        step(int(secs * 30))
        out = ch.susp.get(me, 0.0), ch.susp.get(mate, 0.0)
        chuck_off()
        return out
    mine, hers = suspects()
    check(mine > 0.2, f"Chuck can see a cow standing on the hay ({mine:.2f})")
    check(hers == 0.0, "but not the one at the wheel")
    p.crouch_toggle = True
    step(12)
    mine, hers = suspects()
    check(mine == 0.0 and hers == 0.0, "lying flat, it's a load of hay")
    look("3_lying_flat")
    # ---- a knock
    tractor(0.0, 26.0, 0.0)
    own.tr.bumps += 1
    step(4)
    check(own.role == 0, "a bump: she stays on if she's flat")
    p.crouch_toggle = False
    step(12)
    own.tr.bumps += 1
    step(6)
    check(own.role is None and p.y < 0.5, "and comes off if she's standing")
    look("4_off")
    put(*own.tr.at(0.0, -5.2))
    press("e")
    until(lambda: own.role == 0, 2)
    # ---- churns, the grass, and Chuck in the road
    p.crouch_toggle = True
    step(12)
    press("tab", after=6)
    check(own.role == "driver", "Tab: back at the wheel")
    said.clear()
    x, z = coophay.CHURNS[0]
    chuck(-14.0, 30.0)
    tractor(x, z - 5.0, 0.0, 4.0)
    held_keys["w"] = 1
    check(until(lambda: gs()["nh"] >= 1, 4), "over goes a churn")
    held_keys["w"] = 0
    check(0 in own.down and "churn1_go" in said and ch.mode == "investigate", "Chuck comes to see about it")
    check(gs()["bd"] == 0, "that's the scratch: no Moo-dal")
    look("5_churn")
    said.clear()
    chuck(-20.0, 40.0)
    ch.mode = "patrol"
    tractor(9.0, 34.0, 0.0, 3.0)
    held_keys["w"] = 1
    check(until(lambda: "grass_go" in said, 5), "he minds his grass")
    held_keys["w"] = 0
    said.clear()
    n = gs()["nh"]
    tractor(0.0, 34.0, 0.0, 4.0)
    chuck(0.1, 38.5)
    held_keys["w"] = 1
    check(until(lambda: "dive" in said, 4), "he gets out of the way")
    check(abs(own.tr.inside(ch.x, ch.z)[0]) > 2.0 and gs()["nh"] == n + 1, "to the side, and it counts")
    held_keys["w"] = 0
    # ---- caught: he's after her, and it's standing still
    tractor(0.0, 26.0, 0.0)
    chuck(3.4, 23.0, (0.0, 26.0))
    ch.mode, ch.target, ch.lost_t, ch.repath_t = "chase", c.my_id(), 0.0, 0.0        # (he's made her out)
    n = (gs().get("cg") or {}).get(str(c.my_id()), 0)
    check(until(lambda: (gs().get("cg") or {}).get(str(c.my_id()), 0) > n, 3), "stopped, he lifts her down off it")
    step(10)
    check(own.role is None and gs()["wh"] == -1 and p.z < 0 and g.vehicle is None, "back in the pasture, and nobody driving")
    step(60)
    check(gs()["rd"][0] == 1 - c.my_id(), "and he never found the one lying flat on top")
    chuck_off()
    put(*own.tr.at(-2.4, 0.0))
    press("e")
    check(until(lambda: own.role == "driver", 2), "she can take the wheel again")
    # ---- the gate
    tractor(0.0, 79.0, 0.0, 2.0)
    held_keys["w"] = 0
    held_keys["s"] = 0
    until(lambda: own.tr.speed < 0.3, 6)
    check(not gs()["gt"], "the chain holds at a crawl")
    press("tab", after=6)
    p.crouch_toggle = False
    step(12)
    check(own.role == 0, "she's still up there, standing")
    press("tab", after=6)
    o["crouch"] = False
    tractor(0.0, 74.0, 0.0, 7.0)
    held_keys["w"] = 1
    check(until(lambda: gs()["gt"], 4), "at a run it gives")
    check(until(lambda: gs()["rd"][0] == -1, 3) and gs()["of"][2] == 1, "and the sign takes the lookout")
    until(lambda: own.tr.z > 91.0, 5)
    held_keys["w"] = 0
    step(5)
    check(gs()["ph"] == "play", "one cow short, so it isn't over")
    look("6_out")
    # left behind on the wrong side of the grid: the driver goes back for her
    other(0.5, 78.0)
    step(3)
    check(own._left_behind() and not own.past_exit(0.0, 95.0), "she can go back for one who's left inside")
    held_keys["s"] = 1
    check(until(lambda: own.tr.z < 84.0, 12), "and back over the grid it goes")
    held_keys["s"] = 0
    until(lambda: abs(own.tr.speed) < 0.1, 6)
    press("tab", after=6)
    put(*own.tr.at(0.0, -5.2))
    press("e")
    check(until(lambda: own.role == 0, 2), "she's up again")
    p.crouch_toggle = True
    step(12)
    press("tab", after=6)
    held_keys["w"] = 1
    check(until(lambda: gs()["ph"] != "play", 10), "everyone out: the level's done")
    held_keys["w"] = 0
    look("7_clear")
    # ---- and the farm's put back
    check(until(lambda: gs().get("lv") != lv, 20), "on to the next one")
    step(5)
    check(tuple(w.tractor.position) == parked[0] and w.tractor.rotation_y == parked[1], "the tractor's back where it was")
    check(w.colliders["tractor"].enabled and w.tractor_floor.enabled, "and solid again")
    check(g.vehicle is None and not p.driving and "swap cows" in g.ui.keys_hint.text, "and the keys walk again")
    print("HAYCHECK " + ("OK" if not fails else "FAILED: " + "; ".join(fails)), flush=True)
    os._exit(0 if not fails else 1)


if __name__ == "__main__":
    main()
