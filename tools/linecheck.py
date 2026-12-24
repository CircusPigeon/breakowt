"""The way out of the plant (co-op's last level), played alone with both cows: python -B tools/linecheck.py [shots]

That it can be done, that nothing short of it opens the door, everything that can go wrong on the way to the cord, that
nobody can get stuck, and that it's all put back afterwards.
"""
import math
import os
import sys
import tempfile
from pathlib import Path

os.environ["BREAKOWT_SAVE_DIR"] = tempfile.mkdtemp(prefix="linecheck_")
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import harness  # noqa: E402
from plantline import L, Solo  # noqa: E402

FAILS = []


def check(ok, what):
    print(("  ok   " if ok else "  FAIL ") + what, flush=True)
    if not ok:
        FAILS.append(what)


def main():
    shots = Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="linecheck_"))
    shots.mkdir(parents=True, exist_ok=True)
    from breakowt import coop, texgen
    from breakowt.world import PLANT_LAMPS
    app, g = harness.boot(size=(960, 640), fps=30)
    s = Solo(app, g)
    p, w = g.player, g.world
    look = lambda name: harness.shot(app, str(shots / name))
    # ---- the story's plant: lit from end to end, and the hooks where they hang
    g.story.start(0)
    s.step(5)
    check(not any(w.lamps[k]["on"] for k in PLANT_LAMPS), "in the story the plant's dark to begin with")
    for k in PLANT_LAMPS:
        w.set_lamp(k, True)
    s.put(74.0, -41.0, 235.0)
    s.step(10)
    look("0_story_plant")
    for k in PLANT_LAMPS:
        w.set_lamp(k, False)
    lv = 3
    coop.begin(g, "solo", level=lv)
    ready = lambda: g.coop is not None and g.coop.gs.get("ph") == "play" and g.coop.level == lv and g.ui.card_alpha < 0.01
    s.until(ready, 900)
    c = g.coop
    c.chuck.set_on(False)
    st = lambda: c.st
    own = c._own()
    lamps = [w.lamps[k] for k in PLANT_LAMPS]
    for x, z in ((57.5, -48.8), (57.5, -33.2), (74.5, -48.8), (66.0, -48.8)):
        lit = sum(q["intensity"] * max(0.0, 1.0 - math.dist(q["pos"], (x, 1.0, z)) / q["radius"]) ** 2 for q in lamps)
        check(lit > 0.12, f"the corner at ({x}, {z}) is lit ({lit:.2f})")
    # ---- the other cows: only the two of you
    near = [k for k, cow in g.cows.items() if cow.visible and own._in_plant({"x": cow.x, "z": cow.z})]
    check(not near, f"nobody else is shut in there {near}")
    # ---- what doesn't work
    door = w.doors["plant_back"]
    s.put(74.6, coop.PLANT_BACK, 90.0)
    s.walk(1)
    s.step(40)
    s.walk(0)
    check(p.x < 76.0 and not door.is_open, "the back door's shut, and it stays shut")
    check("incident" in (own.cue(c.gs) or ""), "and it says why")
    s.put(L.CORD_X, L.RAIL_Z, 90.0)
    check(own.line.action(c.gs) is None and "Too high" in (own.cue(c.gs) or ""), "the cord's out of reach from the floor")
    g.input("space")
    top = 0.0
    for _ in range(20):
        s.step()
        top = max(top, p.y)
        if own.line.action(c.gs) is not None:
            top = 9.0
    check(top < 1.0, "hopping doesn't reach it either")
    s.put(66.0, -36.1, 270.0)
    check((own.line.action(c.gs) or [0])[0] == L.LATCH, "from outside the pen its gate undoes")
    s.put(64.0, -36.1, 90.0)
    check(own.line.action(c.gs) is None, "but not from inside")
    s.walk(1)
    s.step(40)
    s.walk(0)
    check(p.x < 64.95, "and you can't walk out of the pen")
    s.put(L.TROLLEY_X, L.RAIL_Z, 90.0)
    check(own.line.action(c.gs) is None, "you can't get at the hooks off the floor")
    # ---- the trolley
    check([q[4] for q in own.spots(c.gs)] == ["Push the trolley here"], "H: where the trolley goes")
    a = own.spots(c.gs)
    check(s.push_in(), "walking into it pushes the trolley, and it clicks in under the hooks")
    s.put(L.TROLLEY_X, L.TRACK[0] - 1.4)
    z0 = st()["kt"]
    st().update(kt=L.TRACK[0], stick=0.0)
    s.step(2)
    s.walk(1)
    s.step(25)
    b = own.spots(c.gs)
    s.walk(0)
    check(st()["kt"] > L.TRACK[0] + 0.2 and a == b, "the ring stays put while the trolley rolls")
    st()["kt"] = z0
    s.step(5)
    check([q[4] for q in own.spots(c.gs)] == ["Runs the line", "Up here"], "H: the pedal, and up on the trolley")
    check(s.hop_up(), f"you can hop up on it ({p.y:.2f})")
    look("1_on_the_trolley")
    z0 = st()["kt"]
    c.core.other.update(x=L.TROLLEY_X, y=0.0, z=z0 - 1.0, yaw=0.0, spd=3.0)
    s.step(60)
    check(st()["kt"] == z0, "and it won't be shoved out from under you")
    # ---- the line
    c.core.other.update(x=61.0, y=0.0, z=-44.0, spd=0.0)
    g.input("e")
    check(s.until(lambda: s.at() is not None, 60), "E takes a hook in her teeth")
    x = s.at()
    s.step(30)
    check(abs(s.at() - x) < 0.01 and "stopped" in (own.cue(c.gs) or ""), "with nobody on the pedal she just hangs there")
    g.input("e")
    check(s.until(lambda: s.at() is None and p.y < 1.0, 60), "E again lets go")
    s.step(20)
    s.tab()
    s.put(*L.PEDAL, 130.0)
    s.step(5)
    check(st()["kr"] == 1 and "line runs" in (own.line.pedal_line(c.gs) or ""), "the line runs while a cow's on the pedal")
    s.tab()
    s.hop_up()
    got = s.ride(tuck=False)
    s.step(10)
    check(got is None and p.x < L.FENCE_X, f"legs down, the fence has her off, back in the pen ({p.x:.1f})")
    # the press: down whenever she gets to it
    was = own.line.every
    own.line.every = lambda: 0.5                # (always out)
    s.hop_up()
    got = s.ride()
    s.step(10)
    check(got is None and L.FENCE_X < p.x < L.PRESS_X, f"the press has her off, on the far side of the fence ({p.x:.1f})")
    look("2_grade_a")
    own.line.every = was
    s.put(66.0, -36.1, 270.0)
    g.input("e")
    check(s.until(lambda: st()["ko"], 30) and not own.line.gate_box.enabled, "so she undoes the gate, and can have another go")
    check(not door.is_open, "(the back door's still shut)")
    # past the cord
    own.line.every = lambda: 1e6                # (never out)
    s.hop_up()
    got = s.ride(stop_at=99.0)
    s.step(10)
    check(got is None and p.x > L.CORD_X and not st()["ki"], f"past the cord, she comes off at the end of the line ({p.x:.1f})")
    own.line.every = was
    # the cow on the pedal, stopping her short of it
    s.hop_up()
    g.input("e")
    s.until(lambda: s.at() is not None, 60)
    s.tab()
    s.step(20)
    p.yaw = 128.0
    s.step(3)
    look("3_from_the_pedal")
    s.put(61.0, -37.0, 100.0)
    x0 = (st()["kg"] or [[0, 0, 0]])[0]
    a = x0[1] + st()["kl"] - x0[2]
    s.step(30)
    check(st()["kg"] and abs(x0[1] + st()["kl"] - x0[2] - a) < 0.05, "stepping off the pedal stops her where she is")
    r = next(iter(c.remotes.values()))
    head = r.model.head.getPos(g.app.render if hasattr(g, "app") else app.render)
    check(head[1] > 2.2 or r.model.rotation_x < -40, "and you can see her hanging there by her teeth")
    s.put(*L.PEDAL, 120.0)
    s.tab()
    g.input("e")
    s.step(20)
    # ---- and the whole thing
    c._host_level(lv, "intro")
    s.step(5)
    s.until(ready, 900)
    c.chuck.place(3.0, 40.0, 0.0)
    c.chuck.set_on(True)
    check(st()["ki"] == 0 and st()["ko"] == 0 and st()["kt"] == L.TRACK[0] and not own.line.zero.enabled,
          "started over: the trolley, the gate and the board are back as they were")
    check(s.incident(), "the trolley, the pedal, the fence, the press and the cord: that's an incident")
    s.step(10)
    check(door.is_open and st()["ko"] and own.line.zero.enabled, "the back door and the pen are open, and the board says 0")
    check(c.chuck.mode == "investigate", f"and Chuck's coming ({c.chuck.mode})")
    look("4_incident")
    c.chuck.set_on(False)
    c._catch(1 - c.my_id())
    s.step(30)
    check(own._in_plant(c.core.other) and not own.line.gate_box.enabled, "caught now, she's back in the pen, and it's open")
    check(s.out() and st()["away"] == 1, f"you can walk out of the back door from there ({p.x:.1f}, {p.z:.1f})")
    check(any("lanterns" in t for t, d in c.gs["ob"]), "and what's next is the lanterns")
    # ---- and it's all put back
    c.leave()
    s.step(10)
    check(w.plant_hooks.x == 0.0 and not door.is_open, "after leaving, the plant's as it was")
    left = {"coop_exit", "coop_press", *PLANT_LAMPS} & set(g.env.lamps)
    check(not left, f"and dark {left}")
    check(texgen.tex_plant_board("0").tobytes() != texgen.tex_plant_board().tobytes(), "(the board really has two faces)")
    print("LINECHECK " + ("OK" if not FAILS else f"FAILED ({len(FAILS)}): " + "; ".join(FAILS)), "shots in", shots, flush=True)
    os._exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
