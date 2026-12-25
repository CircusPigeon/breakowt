"""Nobody gets out of the farm but by the way out: walks and hops a cow at every bit of the fence, on every co-op level,
from the ground and off anything she can stand on; then has bales laid where she's standing (Ethan got out of level 2
early that way: the bale took up her room and shoved her out through the fence).

    python -B tools/leakcheck.py [level place ...]
"""
import math
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["BREAKOWT_SAVE_DIR"] = tempfile.mkdtemp(prefix="leak_")
import harness

app, g = harness.boot(size=(480, 320), fps=30)
from breakowt import coop
from breakowt.player import HOP_VEL, RADIUS, STEP_UP
from breakowt.world import FARM

bad = []
HOP = HOP_VEL * HOP_VEL / 40.0


def check(ok, what):
    print(("  ok    " if ok else "  BAD   ") + what)
    if not ok:
        bad.append(what)


def steps(n):
    for _ in range(n):
        app.step()


def outside(x, z):
    return not (FARM[0] < x < FARM[1] and FARM[2] < z < FARM[3])


def leaks():
    """Everywhere just inside the fence, at every height she could be at there: does a walk outwards come out?"""
    ph, p = g.phys, g.player
    x0, x1, z0, z1 = FARM
    out = []
    n = 0
    for side in range(4):
        a, b = (z0, z1) if side < 2 else (x0, x1)
        t = a + 0.5
        while t < b:
            for off in (0.8, 1.6):
                x, z = [(x0 + off, t), (x1 - off, t), (t, z0 + off), (t, z1 - off)][side]
                dx, dz = [(-1, 0), (1, 0), (0, -1), (0, 1)][side]
                tops = {0.0}
                for f in ph.floors:
                    if f.enabled and f.x0 <= x <= f.x1 and f.z0 <= z <= f.z1:
                        tops.add(round(f.height(x, z), 2))
                for y in tops:
                    for up in (0.0, HOP * 0.6, HOP):
                        if ph.blocked_at(x, z, 0.1, y=y + up, h=1.5) or (y > 0 and up == 0.0 and y > 2.5):
                            continue
                        n += 1
                        cx, cz = x, z
                        for _ in range(14):
                            cx, cz = ph.move(cx, cz, dx * 0.2, dz * 0.2, RADIUS, y + up, 1.5, ignore=p.col, climb=STEP_UP)
                        if outside(cx, cz) and ph.ground(cx, cz, 0.0)[0] < 0.5:
                            out.append((round(x, 1), round(z, 1), round(y + up, 2)))
            t += 0.5
    return out, n


levels = [int(a) for a in sys.argv[1:]] or list(range(len(coop.LEVELS)))
for lv in levels:
    if g.coop is None:
        coop.begin(g, "solo", level=lv)
    else:
        g.coop._host_level(lv, "play")
    for _ in range(600):
        app.step()
        if g.coop is not None and g.coop.gs and g.coop.gs.get("ph") == "play" and g.coop.level == lv and g.ui.card_alpha < 0.01:
            break
    c, p = g.coop, g.player
    c.chuck.set_on(False)
    steps(5)
    out, n = leaks()
    check(not out, f"level {coop.level_no(lv)} ({coop.LEVELS[lv]['name']}): no way through the fence from {n} spots {out[:6]}")
    if lv == 1:
        # laying each step with her standing in every part of where it goes (and the other cow with her)
        worst, missed = [], []
        for k in range(coop.L2_NEED):
            for x in (77.2, 77.8, 78.4, 79.0, 79.3):
                for z in (4.6, 5.4, 6.0, 6.7, 7.4):
                    c._clear_level()            # (as a restart does: the last one's bales are still there otherwise)
                    c._build_level(1)
                    c._host_level(1, "play")
                    steps(4)
                    c.chuck.set_on(False)
                    st = c.st
                    st["tr"], st["lift"] = coop.L2_TROUGH_OUT, 1
                    st["bales"] = [-2] * 4
                    st["bp"] = [[60.0 + 3 * i, 20.0, 0.0, 0.0] for i in range(4)]
                    for i in range(k):
                        st["bales"][i] = -3
                        st["order"].append(i)
                    steps(2)
                    p.teleport(x, 0.0, z, 90.0)
                    steps(3)
                    st["bales"][k] = c.my_id()
                    steps(2)
                    g.input("e")
                    steps(8)
                    if k < coop.L2_NEED - 1 and c.steps_laid != k + 1:
                        missed.append((k + 1, x, z))
                    if k < coop.L2_NEED - 1 and outside(p.x, p.z):
                        worst.append((k + 1, x, z, round(p.x, 2), round(p.y, 2)))
        check(not missed, f"level 2: every one of those bales went down ({len(missed)} didn't: {missed[:3]})")
        check(not worst, f"level 2: a bale laid where she's standing doesn't put her out of the farm {worst[:4]} ({len(worst)})")
        # and put down anywhere along the inside of the fence, or against the pasture's
        worst = []
        for x, z, yaw in [(79.3, 20.0, 90.0), (79.3, 20.0, 0.0), (79.3, -40.0, 180.0), (40.0, -77.3, 180.0), (-17.3, -50.0, 270.0),
                          (-18.7, -50.0, 90.0), (79.3, 3.0, 45.0), (79.3, 9.2, 135.0)]:
            c._host_level(1, "play")
            steps(4)
            st = c.st
            st["tr"], st["lift"] = coop.L2_TROUGH_OUT, 1
            st["bales"] = [c.my_id(), -4, -2, -2]
            p.teleport(x, 0.0, z, yaw)
            was = p.x < -18, outside(p.x, p.z)
            steps(3)
            g.input("e")
            steps(8)
            if (p.x < -18, outside(p.x, p.z)) != was:
                worst.append((x, z, yaw, round(p.x, 2), round(p.z, 2)))
        check(not worst, f"level 2: putting one down by a fence leaves her on her own side of it {worst}")
print("LEAKS" if bad else "leakcheck: all good")
sys.stdout.flush()
os._exit(1 if bad else 0)
