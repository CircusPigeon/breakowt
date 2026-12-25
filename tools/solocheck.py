"""Solo test mode check: one copy of the game, both cows played by one bot that swaps with X.

    xvfb-run -a python tools/solocheck.py [SHOT_DIR] [1,2,3,4]     (which levels, by their place in coop.LEVELS)

Checks the two latches (one cow waits on its latch while you swap to the other), F to follow, the leg up into
the loft, and carrying the plank with the other cow following. Chuck is switched off so nothing interrupts.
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

os.environ["BREAKOWT_SAVE_DIR"] = tempfile.mkdtemp(prefix="solo_save_")       # (before the game's imported: it's settled then)
import coopcheck  # noqa: E402
from plantline import Solo  # noqa: E402


def main():
    shots = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="solo_")
    parts = (sys.argv[2] if len(sys.argv) > 2 else "1,2,3,4").split(",")
    Path(shots).mkdir(parents=True, exist_ok=True)
    import harness
    from breakowt import coop
    from ursina import held_keys
    app, g = harness.boot(size=(960, 540), fps=30)
    g.story.start(0)
    harness.step(app, 20)
    coop.begin(g, "solo")
    bot = coopcheck.Bot(app, g, "solo", shots)
    c = lambda: g.coop
    fails = []

    def check(ok, what):
        print(("ok   " if ok else "FAIL ") + what, flush=True)
        if not ok:
            fails.append(what)

    def run(gen, limit=4000, stop=None):
        n = 0
        for _ in gen:
            app.step()
            n += 1
            if n > limit:
                raise TimeoutError("too long")
            if stop is not None and stop():
                gen.close()         # (the level's done: the cow stands still now, so the walk ends here)
                return

    def steps(n):
        for _ in range(n):
            app.step()

    def until(cond, limit=900):
        for _ in range(limit):
            if cond():
                return True
            app.step()
        return cond()

    def chuck_off():
        c().chuck.set_on(False)

    check(until(lambda: c() is not None and c().gs.get("ph") == "play"), "solo starts level 1 with no one to wait for")
    chuck_off()
    o = c().core.other
    check(bool(o) and "x" in o, "the other cow is there")
    steps(10)
    check(len(c().remotes) == 1, "the other cow is drawn")
    p = g.player
    if "1" in parts:
        # the cowshed: cow 1 lifts the bar, swap, cow 2 slides the bolt
        run(bot.walk(*coop.CS_BAR, tol=0.5, direct=True))
        g.input("x")
        steps(3)
        run(bot.walk(*coop.CS_BOLT, tol=0.5, direct=True))
        check(until(lambda: c().st.get("cs"), 120), "bar and bolt held together: the cowshed opens")
        harness.shot(app, str(Path(shots) / "solo_0_cowshed"))
        g.input("x")
        steps(3)
        # the latches: cow 1 on A, swap, cow 2 on B
        ax, az = coop.L1_LATCHES[0]
        bx, bz = coop.L1_LATCHES[1]
        run(bot.walk(ax, az, tol=0.6))
        here = (p.x, p.z)
        other_before = (o["x"], o["z"])
        g.input("x")
        steps(3)
        check(c().active == 1 and math.hypot(p.x - other_before[0], p.z - other_before[1]) < 0.5,
              "X puts you in the other cow")
        check(math.hypot(o["x"] - here[0], o["z"] - here[1]) < 0.5, "the cow you left stays on its latch")
        run(bot.walk(bx, bz, tol=0.6))
        check(until(lambda: c().st.get("gate"), 120), "both latches held: the pasture gate opens")
        harness.shot(app, str(Path(shots) / "solo_1_latches"))
        # follow: walk back to the first cow, F, then walk off; it should trail a couple of metres behind
        g.input("x")
        steps(3)
        run(bot.walk(bx, bz - 3.0, tol=0.8))
        g.input("f")
        steps(2)
        check(c().follow, "F: the other cow follows")
        run(bot.walk(-10.0, -40.0))
        steps(40)
        d = math.hypot(o["x"] - p.x, o["z"] - p.z)
        check(1.5 < d < 3.5, f"it keeps a couple of metres behind ({d:.1f} m)")
        p.yaw = math.degrees(math.atan2(o["x"] - p.x, o["z"] - p.z))
        steps(4)
        harness.shot(app, str(Path(shots) / "solo_2_follow"))
        g.input("f")
        steps(2)
        check(not c().follow, "F again: it stays")
        m0 = o.get("moo", 0)
        g.input("n")
        steps(2)
        check(o.get("moo", 0) == m0 + 1, "N: the other cow moos")
    if "2" in parts:
        # the leg up (level 2)
        c()._host_level(1)
        check(until(lambda: c().gs.get("lv") == 1 and c().gs.get("ph") == "play", 300), "level 2 starts")
        chuck_off()
        steps(10)
        # out of the pasture first: both cows on the trough shove it out of the gap under the sagging wire
        px, pz = coop.L2_PUSH
        run(bot.walk(px - 0.2, pz + 0.7, tol=0.4))
        g.input("x")
        steps(3)
        run(bot.walk(px - 0.2, pz - 0.7, tol=0.4))
        check(until(lambda: (c().gs.get("tr") or 0.0) >= coop.L2_TROUGH_OUT, 300),
              "both cows on the trough: it goes out and leaves a gap")
        for zz in (-64.0, -68.0):
            run(bot.walk(-14.0, zz, route=[(-21.0, -66.1), (-15.0, -66.1)], tol=0.8))
            check(p.x > -15.0, "through the gap where the trough was, and round it")
            g.input("x")
            steps(3)
        run(bot.walk(*coop.L2_BRACE, tol=0.5))
        g.input("x")
        steps(3)
        run(bot.walk(coop.L2_BRACE[0] + 1.2, coop.L2_BRACE[1] + 0.6, tol=0.4))
        check(until(lambda: p.y > 2.0, 200), "a leg up: the cow you're in goes up into the loft")
        g.input("x")
        steps(3)
        check(p.y < 1.0 and o["y"] > 2.0, "swap back down: the loft cow stays up there")
        g.input("x")
        steps(3)
        check(p.y > 2.0, "and swap up again")
        harness.shot(app, str(Path(shots) / "solo_3_loft"))
        # the feed-sack lookout by the silo: the ground cow climbs it and Chuck shows through the walls
        g.input("x")
        steps(3)
        lx0, lz0, _ = coop.L2_LOOK[0]
        run(bot.walk(lx0 + 1.4, lz0, tol=0.5))
        run(bot.climb_to(lx0, lz0, 0.9))
        run(bot.climb_to(coop.L2_LOOK[-1][0], coop.L2_LOOK[-1][1], 1.8))
        check(until(lambda: c().gs.get("lk"), 120) and getattr(c(), "xray_on", False),
              "up on the feed sacks by the silo: Chuck's name shows through walls")
        harness.shot(app, str(Path(shots) / "solo_3b_silo_lookout"))
    if "3" in parts:
        # the plank (level 3): both cows to it, the other one following, carry it to the grid
        c()._host_level(2)
        check(until(lambda: c().gs.get("lv") == 2 and c().gs.get("ph") == "play", 300), "level 3 starts")
        chuck_off()
        steps(10)
        # out of the pen: the cow you're in braces by the water butt, the other walks into her and climbs over the
        # fence; then (as her) lift the bar off the pasture gate, and walk the braced cow out
        bx, bz = coop.L3_BOOST
        run(bot.walk(bx, bz, tol=0.4, direct=True))
        g.input("x")
        steps(3)
        run(bot.walk(bx - 1.3, bz, tol=0.4, direct=True))
        held_keys["w"] = 1
        g.player.yaw = 90.0
        ok = until(lambda: (c().gs.get("bo3") or [0, -1])[0] >= 1, 120)
        held_keys["w"] = 0
        steps(40)
        check(ok and g.player.x > coop.PASTURE[1], f"a leg up by the water butt: over the pasture fence ({g.player.x:.1f})")
        run(bot.walk(*coop.L3_BAR, tol=0.6, direct=True))
        g.input("e")
        check(until(lambda: c().gs.get("br"), 60), "the cow outside lifted the bar off the pasture gate")
        harness.shot(app, str(Path(shots) / "solo_4a_pen_gate_open"))
        g.input("x")
        steps(3)
        run(bot.walk(-22.0, -36.0, tol=0.8, direct=True))
        run(bot.walk(-14.0, -35.0, tol=0.8, direct=True))
        check(g.player.x > coop.PASTURE[1], "the braced cow walked out through the pasture gate")
        x0, z0 = coop.L3_PLANK[0], coop.L3_PLANK[1]
        run(bot.walk(x0 + 1.0, z0 + 1.0, tol=0.6))
        g.input("x")
        steps(3)
        run(bot.walk(x0 - 1.0, z0 - 1.0, tol=0.6))
        g.input("f")
        steps(2)
        gx, gz = coop.L3_GRID
        seen = []                       # the plank as it's drawn while it's carried: x, z, which way it lies, and you

        def carried(walk):
            for _ in walk:
                yield
                if c().gs["pk"][3] == 1 and c().plank_t > 0.8:
                    e = c().plank_ent
                    seen.append((e.x, e.z, e.rotation_y, g.player.x, g.player.z))
                else:
                    seen.append(None)

        run(carried(bot.walk(gx - 1.0, gz, route=[(-22.0, 77.0), (-10.0, 78.0)], tol=0.6, timeout=90)))
        check(until(lambda: c().st.get("laid"), 300), "carried the plank to the grid with the other cow following")
        pairs = [(a, b) for a, b in zip(seen, seen[1:]) if a and b]
        # (she walks up to 0.13 m a frame, and the cows' line swings as they go round a corner)
        jerk = max((math.hypot((b[0] - b[3]) - (a[0] - a[3]), (b[1] - b[4]) - (a[1] - a[4])) for a, b in pairs), default=9.0)
        turn = max((abs((b[2] - a[2] + 180) % 360 - 180) for a, b in pairs), default=99.0)
        check(len(pairs) > 100 and jerk < 0.12 and turn < 8.0,
              f"the plank goes along with you, steadily ({len(pairs)} frames: {jerk * 100:.0f} cm and {turn:.0f} degrees at most)")
        harness.shot(app, str(Path(shots) / "solo_4_plank"))
        # the farmhouse fuse box: hold it and the yard light over the lever goes out
        check(bool(c().gs.get("fl")), "the yard light over the lever starts on")
        run(bot.walk(*coop.L3_FUSE, tol=0.5, timeout=120))
        check(until(lambda: not c().gs.get("fl"), 150), "held the fuse box: the yard light goes out")
    if "4" in parts and len(coop.LEVELS) > 3:
        # the truck (the last level): out of the plant by way of an incident (linecheck.py has the ins and outs)
        c()._host_level(3)
        check(until(lambda: c().gs.get("lv") == 3 and c().gs.get("ph") == "play", 300), "level 4 starts")
        chuck_off()
        steps(10)
        two = Solo(app, g)
        check(two.incident(), "one on the pedal and one on the hook: an incident, and the back door's open")
        chuck_off()
        harness.shot(app, str(Path(shots) / "solo_5_incident"))
        check(two.out(), "out through the back door, both of them")
        # a lantern each: Moogenes hands his over once he's heard what it's for, and there's one on Chuck's porch
        T = coop.cooptruck
        g.input("x")
        steps(3)
        run(bot.walk(78.0, -20.0, tol=0.7, direct=True))
        run(bot.walk(T.PORCH[0] - 1.2, T.PORCH[1], tol=0.8, timeout=120))
        g.input("e")
        check(until(lambda: c().gs["lm"][1][2] == c().my_id(), 30), "took the lantern off Chuck's porch")
        run(bot.walk(*T.STAND[1], tol=0.3, timeout=120))
        p.yaw = 0.0
        steps(5)
        g.input("x")
        steps(3)
        run(bot.walk(78.0, -52.0, tol=0.7, direct=True))
        run(bot.walk(T.MOOGENES[0] + 1.6, T.MOOGENES[1] - 1.6, tol=0.8, timeout=150))
        for _ in range(30):
            if c().gs["lm"][0][2] == c().my_id():
                break
            g.input("e")
            steps(18)
        check(c().gs["lm"][0][2] == c().my_id(), "Moogenes hands his over")
        run(bot.walk(*T.STAND[0], tol=0.3, timeout=150))
        p.yaw = 0.0
        check(until(lambda: c().gs.get("ln"), 60), "side by side at the gate, they're a pair of headlights")
        harness.shot(app, str(Path(shots) / "solo_6_headlights"))
        c().chuck.start_patrol(T.L4_ROUTE, night=True, torch=True)
        c().chuck.place(20.0, 48.0, 0.0)
        steps(5)
        g.input("m")
        steps(6)
        g.input("n")
        check(until(lambda: c().gs.get("ea") == 1, 30), "and that's the horn: he comes to let the truck in")
        check(until(lambda: c().gs.get("gt"), 1200), "he opens the main gate")
        run(bot.walk(-0.6, 94.0, run=True, direct=True))
        g.input("x")
        steps(3)
        run(bot.walk(0.8, 94.0, run=True, direct=True), stop=lambda: c().gs.get("ph") != "play")
        check(until(lambda: c().phase != "play" or c().gs.get("ph") != "play", 300), "both through the gate: level 4 done")
    print("SOLOCHECK " + ("OK" if not fails else "FAILED: " + "; ".join(fails)), flush=True)
    os._exit(0 if not fails else 1)


if __name__ == "__main__":
    main()
