"""herdcheck.py -- play the open farm (coopherd.py, The Whole Herd) practising alone, with the keys:

butt the pasture gate open, butt the tool shed's door, fetch the cutters, cut the south fence, then moo and lead the herd
out through the hole. It checks that each headbutt does what it should, that most of the herd comes along and gets out, that
none of them walks through a wall or stands inside another, and what a frame of it costs.

    python -B tools/herdcheck.py [ways|hay|gate|tractor|lead|rope] [folder for pictures]

ways: the gate, the shed, the cutters and the fence. hay: three bales to the broken fence, a dozen of them over it, and Chuck taking his hay back.
gate: two bales on the cattle grid, the other cow on the lever, a dozen out by the main gate, and Chuck shutting it.
tractor: out through the barn doors and the main gate, with the herd in the way.
lead: the herd, with all that done already.
rope: Chuck catches her and walks her home, and every way of getting her off him. Two at a time, side by side.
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


def hay(c, g, own, run, go, walk, shot):
    from breakowt import coopherd, herdmind as hm
    p, st, ch = g.player, c.st, c.chuck
    at = [t[:2] for t in st["things"][1:]]
    check(len(at) == 4, f"four bales behind the barn: {at}", True)
    p.teleport(44.0, 0.0, -4.0, 270.0)
    run(0.2)
    shot("hay_1")
    for n in range(3):
        k = min((i for i in coopherd.BALES if st["things"][i][2] == -1),
                key=lambda i: math.hypot(st["things"][i][0] - p.x, st["things"][i][1] - p.z))
        x, z = st["things"][k][:2]
        d = math.hypot(x - p.x, z - p.z)
        go(x + (p.x - x) / d * 1.5, z + (p.z - z) / d * 1.5)
        c.input("e")
        run(0.2)
        check(st["things"][k][2] == c.my_id(), f"she picks up bale {n + 1} (from {p.x:.1f}, {p.z:.1f}; it's at {x}, {z})", True)
        if n == 2:              # put down on the way, and picked up again
            c.input("g")
            run(0.3)
            check(st["things"][k][2] == -1, "G puts it down anywhere")
            c.input("e")
            run(0.2)
            check(st["things"][k][2] == c.my_id(), "and E has it back", True)
        p.teleport(70.0, 0.0, 6.0, 90.0)
        check(walk(75.6, 6.0), "over to the broken fence")
        c.input("e")
        run(0.3)
        check(len(st["laid"][1]) == n + 1, f"and on the steps ({len(st['laid'][1])})", True)
        if n < 2:
            p.teleport(44.0, 0.0, -4.0, 270.0)
    check(bool(st["ways"] & 2), "three of them make a way over")
    for i, cow in enumerate(own.herd.cows[:12]):
        cow.x, cow.z, cow.way, cow.lie = 60.0 + i % 4 * 2.2, 3.0 + i // 4 * 2.4, [], False
    p.teleport(72.0, 0.0, 6.0, 90.0)
    c.input("m")
    run(1.5)
    n = own.herd.following(c.my_id())
    check(n >= 10, f"{n} of them come")
    held = __import__("ursina").held_keys
    for k in range(240):
        p.yaw, held["w"] = 90.0, 1
        if k % 10 == 0 and p.x < 80.5:
            c.input("space")
        run(1 / 30)
        if p.x > 86.0:
            break
    held["w"] = 0
    check(p.x > 85.0, f"she hops up the hay and over ({p.x:.1f}, {p.z:.1f})", True)
    c.input("m")
    p.yaw = 270.0
    run(1.5)
    shot("hay_2_over")
    high = 0.0
    for _ in range(180):
        run(0.1)
        high = max(high, max(h.y for h in g.herd if 77.0 < h.x < 80.5) if any(77.0 < h.x < 80.5 for h in g.herd) else 0.0)
        if own.herd.out() >= n:
            break
    check(own.herd.out() >= n - 1, f"{own.herd.out()} of the {n} got over behind her")
    check(high > 1.4, f"up on top of the hay, not through it ({high:.2f} m)")
    ch.start_patrol(coopherd.ROUTE, night=True, torch=True)
    ch.place(62.0, -4.0, 0.0)
    p.teleport(-60.0, 0.0, -60.0, 0.0)
    st["quiet"] = 99.0
    for _ in range(26):
        run(1.0)
        if not st["ways"] & 2:
            break
    check(not st["ways"] & 2 and all(t[2] == -1 for t in st["things"]), "Chuck comes and takes his hay back")
    run(0.2)
    check(g.phys.blocked_at(80.0, 6.0, 0.5) and not g.phys.blocked_at(78.0, 6.0, 0.5), "so there's a fence there again, and no steps")


def gate(app, c, g, own, run, go, walk, shot):
    from breakowt import coopherd
    p, st, ch, ph = g.player, c.st, c.chuck, g.phys
    for n in range(2):
        k = min((i for i in coopherd.BALES if st["things"][i][2] == -1),
                key=lambda i: math.hypot(st["things"][i][0] - 44.0, st["things"][i][1] + 4.0))
        x, z = st["things"][k][:2]
        p.teleport(44.0, 0.0, -4.0, 270.0)
        d = math.hypot(x - 44.0, z + 4.0)
        go(x + (44.0 - x) / d * 1.5, z + (-4.0 - z) / d * 1.5)
        c.input("e")
        run(0.2)
        check(st["things"][k][2] == c.my_id(), f"she has bale {n + 1}", True)
        p.teleport(0.0, 0.0, 72.0, 0.0)
        check(walk(0.0, 78.4), "up to the cattle grid with it")
        c.input("e")
        run(0.3)
        check(len(st["laid"][2]) == n + 1, "and it goes on the grid", True)
    check(ph.blocked_at(2.6, 82.5, 0.45) and ph.blocked_at(-2.6, 82.5, 0.45), "you still can't walk over the grid beside it")
    check(not st["ways"] & 4, "the gate's shut yet")
    shot("gate_1")
    o = c.core.other
    c.follow = False
    o.update(x=32.4, y=0.0, z=76.0, yaw=90.0, spd=0.0)
    run(2.5)
    w = g.world
    check(w.doors["main_left"].is_open and st["ways"] & 4, "the other cow leans on the lever, and it's open", True)
    for i, cow in enumerate(own.herd.cows[:12]):
        cow.x, cow.z, cow.way, cow.lie = -4.0 + i % 4 * 2.2, 62.0 + i // 4 * 2.4, [], False
    p.teleport(0.0, 0.0, 74.0, 0.0)
    c.input("m")
    run(1.0)
    n = own.herd.following(c.my_id())
    held = __import__("ursina").held_keys
    top = 0.0
    for k in range(300):
        p.yaw, held["w"] = 0.0, 1
        if k % 10 == 0 and p.z < 84.0:
            c.input("space")
        run(1 / 30)
        top = max(top, p.y)
        if p.z > 93.0:
            break
    held["w"] = 0
    check(p.z > 92.0 and top > 0.8, f"over the hay and out of the gate ({p.x:.1f}, {p.z:.1f}; {top:.1f} m up)", True)
    c.input("m")
    p.yaw = 180.0
    for k in range(48):
        run(0.5)
        if k == 0:
            shot("gate_2_through")
        if own.herd.out() >= n:
            break
    check(own.herd.out() >= n - 1, f"{own.herd.out()} of the {n} behind her got out")
    o.update(x=20.0, z=70.0)
    run(8.0)
    check(not w.doors["main_left"].is_open and not st["ways"] & 4, "she lets go of the lever, and it shuts")
    ch.start_patrol(coopherd.ROUTE, night=True, torch=True)
    ch.place(3.0, 62.0, 0.0)
    p.teleport(-60.0, 0.0, -60.0, 0.0)
    o.update(x=-58.0, z=-60.0)
    st["quiet"] = 99.0
    for _ in range(22):
        run(1.0)
        if not st["laid"][2]:
            break
    run(0.2)
    check(not st["laid"][2] and ph.blocked_at(0.0, 82.5, 0.45), "Chuck comes and has his hay off the grid")


def tractor(app, c, g, own, run, go, walk, shot):
    from breakowt import cooptractor
    p, st, w = g.player, c.st, g.world
    held = __import__("ursina").held_keys
    p.teleport(8.4, 0.0, 0.7, 90.0)
    run(0.2)
    c.input("left mouse down")
    run(1.0)
    check(w.doors["barn_side"].is_open, "a headbutt opens the barn's side door", True)
    check(go(19.4, 1.0), "in, and over to the tractor", True)
    act = own.action(c.gs)
    check(act is not None and act[0] == cooptractor.WHEEL, f"E gets her up on it: {act}", True)
    c.input("e")
    run(0.4)
    tr = own.tractor.tr
    check(own.tractor.mine and p.driving, "and she's at the wheel", True)
    shot("tractor_1")
    held["w"] = 1
    run(2.6)
    held["w"] = 0
    check(w.doors["barn_left"].is_open and tr.z < -11.0, f"out through the barn doors ({tr.x:.1f}, {tr.z:.1f})", True)
    shot("tractor_2")
    cows = own.herd.cows[:14]
    for i, cow in enumerate(cows):
        cow.x, cow.z, cow.way, cow.lie = -2.4 + i % 3 * 2.4, 52.0 + i // 3 * 2.6, [], False
    tr.place(0.0, 34.0, 0.0)
    tr.speed = 0.0
    held["w"] = 1
    inside, bolted = 0, 0
    for _ in range(300):
        run(1 / 30)
        for cow in cows:
            lx, lz = tr.inside(cow.x, cow.z)
            inside += abs(lx) < 1.1 and -1.8 < lz < 2.0
        bolted = max(bolted, sum(cow.state == 2 for cow in cows))
        if 48.0 < tr.z < 48.5:
            shot("tractor_3")
        if tr.z > 96.0:
            break
    held["w"] = 0
    check(bolted >= 4, f"the herd gets out of its way ({bolted} of them at once)")
    check(inside == 0, f"and it never goes through one of them ({inside} times)")
    check(st["broke"] & 2 and w.doors["main_left"].is_open and tr.z > 89.0, f"through the main gate ({tr.x:.1f}, {tr.z:.1f})", True)
    held["s"] = 1
    for _ in range(90):
        run(1 / 30)
        if abs(tr.speed) < 0.6:
            break
    held["s"] = 0
    run(0.6)
    c.input("e")
    run(0.5)
    check(not p.driving and st["wheel"] == -1 and math.hypot(p.x - tr.x, p.z - tr.z) < 3.4, "E, and she's down beside it")
    check(bool(st["main"]), "the gate stays open: it's off its hinges")
    c._host_level(c.level)
    for _ in range(4000):
        app.step()
        if c.phase == "play" and g.ui.card_alpha < 0.01:
            break
    tr = own.tractor.tr
    check(abs(tr.x - 22.0) < 0.1 and abs(tr.z - 1.0) < 0.1 and not w.doors["main_left"].is_open and not w.doors["barn_left"].is_open,
          "and starting over puts all of it back")


def rope(c, g, own, run, shot):
    p, ch, st = g.player, c.chuck, c.st

    def caught(x=0.0, z=-36.0):
        """The cow you're in, out in the yard with Chuck right there and after her."""
        from breakowt import coopherd
        st["doors"], st["shut"] = 1, 0
        c.invuln.clear()
        c.follow = False
        ch.start_patrol(coopherd.ROUTE, night=True, torch=True)
        ch.steady = 0.0
        ch.place(x + 5.0, z, 270.0)
        p.teleport(x, 0.0, z, 90.0)
        c.core.other.update(x=x - 1.0, y=0.0, z=z - 14.0, yaw=0.0)
        c.invuln[1 - c.active] = 3.0
        ch.susp[c.my_id()] = 1.0
        for _ in range(90):
            run(1 / 30)
            if st["rope"] >= 0:
                return True
        return False

    def beside(what, side):
        """Into the other cow, who's standing at that side of him (or her), with her head down."""
        me = c.my_id()
        c.input("x")
        run(0.1)
        x, z = what()
        p.teleport(x + side[0], 0.0, z + side[1], math.degrees(math.atan2(-side[0], -side[1])))
        check(c.my_id() != me and st["rope"] == me, "into the other cow, and it's still the first one he's got")
        c.input("left mouse down")
        run(0.15)

    check(caught(), "he catches her", True)
    run(0.1)
    check(math.hypot(p.x, p.z + 36.0) < 4.0, f"she's not whisked off anywhere ({p.x:.1f}, {p.z:.1f})")
    x0, z0 = ch.x, ch.z
    run(3.0)
    gone, near = math.hypot(ch.x - x0, ch.z - z0), math.hypot(ch.x - p.x, ch.z - p.z)
    check(gone > 4.0 and near < 3.6, f"he walks her home: {gone:.1f} m on, and she's {near:.1f} m behind him")
    check(ch.model.tool_name == "rope" and own.bits[0].enabled, "with a rope")
    p.yaw = math.degrees(math.atan2(ch.x - p.x, ch.z - p.z))
    shot("rope_1_hers")
    c.input("x")
    p.teleport(ch.x + 1.0, 0.0, ch.z - 7.0, 350.0)
    run(0.2)
    shot("rope_2_theirs")
    c.input("x")
    run(0.1)
    beside(lambda: (ch.x, ch.z), (0.0, -1.8))
    check(ch.mode == "down" and st["rope"] < 0, "a headbutt puts him on his face, and she's loose")
    run(0.7)
    p.teleport(ch.x, 0.0, ch.z - 5.0, 0.0)
    run(0.1)
    shot("rope_3_down")
    run(3.0)
    check(ch.mode != "down" and ch.model.tool_name == "flashlight", f"he gets up again, torch in hand ({ch.mode})")

    check(caught(), "caught again", True)
    held = c.my_id()
    beside(lambda: (c.core.other["x"], c.core.other["z"]), (0.0, -1.8))
    check(st["rope"] < 0 and ch.mode != "down", "butt her instead, and she's off the rope")
    check(caught(), "caught again", True)
    c._distract((ch.x + 12.0, 0.0, ch.z - 6.0), 60.0, "crash")
    run(0.2)
    check(st["rope"] < 0 and ch.mode == "investigate", "a crash, and he drops the rope to go and look")

    check(caught(-9.0, -35.0), "caught again", True)
    for _ in range(20):
        run(1.0)
        if st["rope"] < 0:
            break
    check(-40.0 < p.x < -20.0, f"nobody helps, so she ends up in the pasture ({p.x:.1f}, {p.z:.1f})")
    for _ in range(12):
        run(1.0)
        if not st["doors"] & 1:
            break
    check(not st["doors"] & 1 and ch.x > -17.0 and p.x < -18.5, f"and he shuts the gate behind him ({ch.x:.1f}, {ch.z:.1f})")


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
    own.next = 0                    # (where things start changes from night to night)
    c._host_level(lv)               # (Restart level: everything's rebuilt under the herd)
    for _ in range(4000):
        app.step()
        if c.phase == "play" and g.ui.card_alpha < 0.01:
            break
    check(len(own.herd.cows) == len(g.herd) and c.phase == "play", "and starts over", True)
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
        check(c.st["things"][0][2] == c.my_id(), "E takes them", True)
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
    if PART == "hay":
        hay(c, g, own, run, go, walk, shot)
        finish()
    if PART in ("gate", "tractor"):
        (gate if PART == "gate" else tractor)(app, c, g, own, run, go, walk, shot)
        finish()
    if PART == "rope":
        rope(c, g, own, run, shot)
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
