"""herdcheck.py -- play the open farm (coopherd.py, The Whole Herd) practising alone, with the keys:

butt the pasture gate open, butt the tool shed's door, fetch the cutters, cut the south fence, then moo and lead the herd
out through the hole. It checks that each headbutt does what it should, that most of the herd comes along and gets out, that
none of them walks through a wall or stands inside another, and what a frame of it costs.

    python -B tools/herdcheck.py [ways|lead] [folder for pictures]

ways: the gate, the shed, the cutters and the fence. lead: the herd, with all that done already. Run the two side by side.
It stops at the first step that doesn't work, since the rest needs it. Exit status 1 on any failure."""
import math
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, ROOT)
os.environ["BREAKOWT_SAVE_DIR"] = tempfile.mkdtemp()
import harness  # noqa: E402

PART = sys.argv[1] if len(sys.argv) > 1 else "ways"
OUT = sys.argv[2] if len(sys.argv) > 2 else None
if OUT:
    os.environ["BREAKOWT_TEST_SHOTS"] = OUT
    harness.SHOTS = harness.Path(OUT)
FAILS = []


def check(ok, what, needed=False):
    print(("  ok   " if ok else "  FAIL ") + what, flush=True)
    if not ok:
        FAILS.append(what)
        if needed:
            finish()


def finish():
    print("PASS" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}", flush=True)
    os._exit(1 if FAILS else 0)


def main():
    app, g = harness.boot(size=(960, 540) if OUT else (320, 180), fps=30)
    from ursina import held_keys
    from breakowt import coop, coopherd, herdmind as hm
    g.story.start(0)
    harness.step(app, 20)
    lv = next(i for i, L in enumerate(coop.LEVELS) if L["key"] == "herd")
    coop.begin(g, "solo", level=lv)
    for _ in range(4000):
        app.step()
        if g.coop is not None and g.coop.phase == "play" and g.ui.card_alpha < 0.01:
            break
    c, p, w = g.coop, g.player, g.world
    own = c._own()
    check(c.level == lv and len(own.herd.cows) == len(g.herd), f"The Whole Herd starts, with {len(own.herd.cows)} of them")
    c.chuck.set_on(False)
    seen = {"wall": 0, "near": 9.0, "ms": []}
    moo_t = [None]

    def frame():
        if moo_t[0] is not None:
            moo_t[0] -= 1 / 30
            if moo_t[0] <= 0:
                moo_t[0] = 5.0
                c.input("m")
        t = time.perf_counter()
        app.step()
        seen["ms"].append(time.perf_counter() - t)
        if len(seen["ms"]) % 10 == 0:
            cows = own.herd.cows
            seen["wall"] += sum(g.phys.blocked_at(k.x, k.z, 0.3) for k in cows if k.state != hm.OUT)
            seen["near"] = min(seen["near"], min(math.hypot(a.x - b.x, a.z - b.z) for a in cows for b in cows if a.i < b.i))

    def run(s):
        for _ in range(int(s * 30)):
            frame()

    def walk(x, z, secs=14.0):
        for _ in range(int(secs * 30)):
            dx, dz = x - p.x, z - p.z
            if math.hypot(dx, dz) < 0.7:
                break
            p.yaw = math.degrees(math.atan2(dx, dz))
            held_keys["w"] = 1
            frame()
        held_keys["w"] = 0
        return math.hypot(x - p.x, z - p.z) < 0.9

    def go(x, z):
        """There by the way round, as somebody who knows the farm would."""
        way = [(q[0], q[2]) for q in w.find_path((p.x, 0, p.z), (x, 0, z), check_legs=True)] or [(x, z)]
        ok = all([walk(*q) for q in way])
        if not ok:
            print(f"    (stuck at {p.x:.1f}, {p.z:.1f} on the way to {x}, {z}: {way})", flush=True)
        return ok

    def butt(yaw):
        p.yaw = yaw
        c.input("left mouse down")
        run(1.0)

    def shot(name):
        if OUT:
            harness.shot(app, name)

    if PART == "ways":
        shot("1_start")
        check(go(-20.6, -35.0), "to the pasture gate", True)
        butt(90.0)
        check(w.doors["pasture_gate"].is_open, "a headbutt opens it", True)
        check(go(-1.7, -22.0), "out, and over to the tool shed", True)
        butt(270.0)
        check(w.doors["shed_door"].is_open, "a headbutt opens the shed", True)
        check(go(-6.5, -22.0) and go(coop.L1_CUTTERS[0] + 0.8, coop.L1_CUTTERS[1]), "in to the cutters", True)
        c.input("e")
        run(0.3)
        check(c.st["tool"][2] == c.my_id(), "E takes them", True)
        check(go(-6.5, -22.0) and go(-1.7, -22.0) and go(10.0, -75.8), "to the south fence with them", True)
        for _ in range(coopherd.SNIPS):
            c.input("e")
            run(0.3)
        check(bool(c.st["ways"] & 1), "four snips cut it")
        p.yaw = 180.0
        run(0.5)
        shot("2_cut")
        check(walk(10.0, -82.0), "and there's a way through")
        finish()
    c.st["doors"], c.st["ways"] = 1, 1
    p.teleport(-50.0, 0.0, -24.0, 180.0)
    moo_t[0] = 0.0
    run(1.0)
    check(own.herd.following(c.my_id()) >= 10, f"one moo in the pasture and {own.herd.following(c.my_id())} of them come")
    go(-44.0, -44.0)
    run(2.0)
    came = own.herd.following(c.my_id())
    check(came >= 18, f"a few more on the way past the others: {came}", True)
    shot("3_moo")
    go(-30.0, -36.0)
    n0 = len(seen["ms"])
    for q in ((-20.6, -35.0), (-8.0, -38.0), (-20.6, -35.0), (-8.0, -38.0), (4.0, -56.0), (10.0, -72.0)):
        t = len(seen["ms"])
        check(walk(*q), f"leading them, to {q[0]:.0f}, {q[1]:.0f} ({(len(seen['ms']) - t) / 30:.1f} s)", True)
        if q[0] == 4.0:
            p.yaw = 330.0
            run(0.2)
            shot("4_behind_you")
    lead = sorted(seen["ms"][n0:])
    check(walk(10.0, -84.0), "out through the hole")
    p.yaw = 0.0
    run(6.0)
    shot("5_coming_out")
    run(8.0)
    out = own.herd.out()
    check(out >= came * 0.7, f"{out} of the {came} got out behind her")
    check(seen["wall"] == 0, f"none of them was ever inside a wall ({seen['wall']})")
    check(seen["near"] > 0.8, f"the nearest two of them ever came was {seen['near']:.2f} m")
    print(f"  a frame with them following: {1000 * sum(lead) / len(lead):.1f} ms, {1000 * lead[int(len(lead) * .95)]:.1f} at worst (95%)")
    finish()


main()
