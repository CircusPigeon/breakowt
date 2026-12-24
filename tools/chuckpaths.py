"""Chuck can always get back to his round, on every co-op level.

The farm's nav graph is built for the story. Each co-op level adds things of its own (level 1's hay by the shed,
fences, a trough, props) that some nav edges now run through, and Chuck, sent along one of those, walked into the
hay, dropped the waypoint, was sent the same way again and stood there for the rest of the game (found by the
two-bot playthrough: 300 s stuck south of the shed hay). Chuck's paths check each leg now (World.find_path
check_legs).

Two checks per level:
  1. Static: from a grid of free spots near his rounds to every point of every round, the path he'd be given has
     every leg clear of colliders (r 0.4).
  2. Walking (level 1): Chuck is put down at spots in the hay's corner, told to go back to his round, and has to
     get there.
Run under a virtual display like the other tools. Exit code 1 on any failure."""
import math
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("BREAKOWT_SAVE_DIR", tempfile.mkdtemp())
import harness  # noqa: E402

FAILS = []
# CHUCKPATHS_OLD=1: run as before the fix (no leg checks), to see the check catch it
LEGS = os.environ.get("CHUCKPATHS_OLD") != "1"


def check(ok, what):
    print(("  ok   " if ok else "  FAIL ") + what, flush=True)
    if not ok:
        FAILS.append(what)


def main():
    app, g = harness.boot(size=(480, 270), fps=30)
    from breakowt import coop

    def run(s):
        for _ in range(max(1, int(s * 30))):
            app.step()

    g.story.start(0)
    run(0.7)

    def start(lv):
        if g.coop is not None:
            g.coop.leave()
            run(2.0)
        coop.begin(g, "solo", level=lv)
        for _ in range(4000):
            app.step()
            c = g.coop
            if c is not None and c.gs.get("ph") == "play" and g.ui.card_alpha < 0.01:
                break
        run(0.5)
        return g.coop

    routes = {0: [coop.L1_ROUTE_SHED, coop.L1_ROUTE_SOUTH], 1: [coop.L2_ROUTE], 2: [coop.L3_ROUTE],
              3: [coop.cooptruck.L4_ROUTE]}
    for lv in range(4):
        print(f"LEVEL {lv + 1}", flush=True)
        c = start(lv)
        w, ph = g.world, g.phys
        # the cows out of the way (they're colliders too)
        g.player.teleport(-52.0, 0.0, -5.0, 0.0)
        c.core.other.update(x=-49.0, z=-5.0)
        run(0.3)
        c.chuck.check_legs = c.chuck.check_legs and LEGS
        check(c.chuck.check_legs, "Chuck's paths check their legs against the level's things")
        pts = sorted({(p[0], p[1]) for r in routes[lv] for p in r})
        # free spots within 12 m of his round's points, on a 2 m grid, that he could walk to his round from
        starts = set()
        for px, pz in pts:
            for i in range(-6, 7):
                for j in range(-6, 7):
                    x, z = round(px + 2 * i), round(pz + 2 * j)
                    if math.hypot(x - px, z - pz) <= 12 and not ph.blocked_at(x, z, 0.6, 0.0, 1.7):
                        starts.add((x, z))
        bad, tried, shut_in = [], 0, 0
        for sx, sz in sorted(starts):
            s = (float(sx), 0.0, float(sz))
            home = (pts[0][0], 0.0, pts[0][1])
            ni = w.nearest_node(s, 0.0)
            if ni is None or not w._segment_clear(s, w.nav_nodes[ni]) or \
                    (len(w.find_path(s, home)) == 1 and not w._segment_clear(s, home)):
                # off the farm, inside a shut building or a pen, or a pocket with no nav node in plain reach:
                # nowhere he walks from
                shut_in += 1
                continue
            for px, pz in pts:
                tried += 1
                path = w.find_path(s, (px, 0.0, pz), check_legs=LEGS)
                legs = [s] + path
                for a, b in zip(legs, legs[1:]):
                    if abs(a[1] - b[1]) < 0.5 and not w._segment_clear(a, b, 0.4):
                        bad.append(((sx, sz), (px, pz), (round(a[0], 1), round(a[2], 1)),
                                    (round(b[0], 1), round(b[2], 1))))
                        break
        real = bad
        for b in real[:8]:
            print("     blocked:", b)
        check(not real, f"{tried} paths from {len(starts) - shut_in} spots to his rounds: every leg clear "
                        f"({len(real)} blocked)")
        if lv == 0:
            ch = c.chuck
            for sx, sz in [(0.08, -26.65), (-1.5, -23.0), (-2.0, -26.0), (0.0, -24.5), (-1.0, -28.5)]:
                ch.place(sx, sz, 0.0)
                ch.route = list(coop.L1_ROUTE_SHED)
                ch.via = 0
                ch.ri = 3                       # (3, -15): north-east of the hay's corner
                ch.pause_t = 0.0
                ch.paused_here = False
                ch.mode = "patrol"
                ch.goto((3.0, 0.0, -15.0), speed=2.2)
                ch.mode = "return"
                got = None
                for f in range(30 * 40):
                    app.step()
                    if math.hypot(ch.x - 3.0, ch.z + 15.0) < 1.6 or ch.ri != 3:
                        got = f / 30
                        break
                check(got is not None, f"Chuck from ({sx}, {sz}) in the hay's corner gets back to his round"
                      + (f" ({got:.0f} s)" if got is not None else f" (stuck at ({ch.x:.1f}, {ch.z:.1f}))"))
    g.coop.leave()
    run(1.0)
    print("FAILS:", len(FAILS))
    for f in FAILS:
        print("  -", f)
    os._exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
