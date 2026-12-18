"""Chuck and the farm's edge: he never ends up shut outside his own gate.

    xvfb-run -a python tools/chuckgate.py

Found by the two-cow playthrough: on level 3 Chuck chased a cow out through the open main gate, the spring
pulled it shut behind him, and he stood outside it for the rest of the level, walking into the bars. Checks:
  1. a cow past the gate is out: he drops the chase at the fence instead of following her off the farm
  2. the gate's spring doesn't shut while Chuck (or a cow) is standing in the gateway
  3. a noise over the fence brings him to the fence, not out through it
  4. after the gate shuts with him back inside, he walks his round again (he isn't stuck)
  5. level 1: after he shuts the pasture gate, one cow at it lifts it again, from either side (two bars every
     time could leave one cow in the yard and the other shut in the pasture for good)
Exit code 0 when all pass.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))


def main():
    os.environ["BREAKOWT_SAVE_DIR"] = tempfile.mkdtemp(prefix="chuckgate_")
    import harness
    from breakowt import coop
    from breakowt.world import GATE_Z
    app, g = harness.boot(size=(640, 360), fps=30)
    g.story.start(0)
    harness.step(app, 20)
    coop.begin(g, "solo", level=2)
    for _ in range(3000):
        app.step()
        if g.coop is not None and getattr(g.coop, "phase", None) == "play":
            break
    c = g.coop
    ch = c.chuck
    me = c.my_id()
    fails = []

    def check(ok, what):
        print(("ok   " if ok else "FAIL ") + what, flush=True)
        if not ok:
            fails.append(what)

    def run(secs):
        for _ in range(int(secs * 30)):
            app.step()

    # 1. a chase toward a cow that's already out through the open gate
    c.st["gate"], c.st["open_t"] = 1, 30.0
    g.player.teleport(2.0, 0.0, GATE_Z + 4.0)
    ch.place(2.0, GATE_Z - 6.0, 0.0)
    ch.mode, ch.target, ch.susp[me] = "chase", me, 1.0
    run(3.0)
    check(ch.mode != "chase", f"chase dropped when she's out (mode {ch.mode})")
    check(ch.z < GATE_Z - 0.3, f"he stayed on the farm (z {ch.z:.2f}, gate line {GATE_Z})")

    # 2. the spring waits while he's in the gateway
    g.player.teleport(-40.0, 0.0, 40.0)
    ch.place(0.5, GATE_Z - 0.4, 0.0)
    ch.path = []
    ch.mode = "look"
    ch.look_t = 3.0
    c.st["open_t"] = 0.05
    run(1.0)
    check(c.st["gate"] == 1, "gate held open while Chuck stands in it")
    run(12.0)
    check(c.st["gate"] == 0, f"gate shut once he walked clear (Chuck at {ch.x:.1f},{ch.z:.1f})")
    check(ch.z < GATE_Z - 0.3, f"and he's inside it (z {ch.z:.2f})")

    # 3. a noise over the fence
    ch.place(10.0, 70.0, 0.0)
    ch.mode, ch.calm_t = "patrol", 0.0
    heard = ch.hear((12.0, 0.0, GATE_Z + 9.0), 70.0)
    goal = ch.path[-1] if ch.path else None
    check(heard and goal is not None and goal[2] < GATE_Z - 1.0,
          f"a noise outside sends him to the fence, not through it (goal {goal})")

    # 4. he gets back to his round afterwards and keeps moving
    # (his round has stops where he stands and looks, so count the distance walked over a while)
    run(15.0)
    moved, last = 0.0, (ch.x, ch.z)
    for _ in range(30 * 25):
        app.step()
        moved += ((ch.x - last[0]) ** 2 + (ch.z - last[1]) ** 2) ** 0.5
        last = (ch.x, ch.z)
    check(moved > 15.0, f"walking his round again ({ch.mode}, walked {moved:.1f} m in 25 s)")

    # 5. level 1: once Chuck has shut the pasture gate, one cow at it (from the yard side) lifts it again, so
    #    one cow out in the yard and one shut in the pasture can't get stuck
    c.leave()
    for _ in range(60):
        app.step()
    coop.begin(g, "solo", level=0)
    for _ in range(3000):
        app.step()
        if g.coop is not None and getattr(g.coop, "phase", None) == "play":
            break
    c = g.coop
    c.chuck.set_on(False)
    c.st["gate"], c.st["shut"] = 1, 1
    g.player.teleport(*coop.GATE_LIFT[1][:1], 0.0, coop.GATE_LIFT[1][1])
    run(0.5)
    check(not c.gs.get("gt"), "the gate starts shut (as Chuck left it)")
    run(2.0)
    check(bool(c.gs.get("gt")), "one cow on the yard side lifts it again")
    print("CHUCKGATE", "OK" if not fails else f"FAILED {len(fails)}", flush=True)
    os._exit(1 if fails else 0)


if __name__ == "__main__":
    main()
