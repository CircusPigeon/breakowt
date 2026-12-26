"""herdcheck.py -- play the open farm (coopherd.py, Everybody Out) practising alone, with the keys:

butt the pasture gate open, butt the tool shed's door, fetch the cutters, cut the south fence, then moo and lead the herd
out through the hole. It checks that each headbutt does what it should, that most of the herd comes along and gets out, that
none of them walks through a wall or stands inside another, and what a frame of it costs.

    python -B tools/herdcheck.py [ways|hay|gate|tractor|lead|rope|end|back|hens] [folder for pictures]

ways: the gate, the shed, the cutters and the fence. hay: three bales to the broken fence, a dozen of them over it, and Chuck taking his hay back.
gate: two bales on the cattle grid, the other cow on the lever, a dozen out by the main gate, and Chuck shutting it.
tractor: out through the barn doors and the main gate, with the herd in the way.
end: the night's over when you've all left, or when the truck comes; the score's kept, and it's another night.
back: up on another cow's back, over the fence from there, across the herd, and back in by the ramp.
hens: carried, thrown, butted, and what Chuck makes of it.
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
    from breakowt import coopherd
    p, st, ch = g.player, c.st, c.chuck
    at = [st["things"][i][:2] for i in coopherd.BALES]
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
    check(not p.driving and st["driver"] == -1 and math.hypot(p.x - tr.x, p.z - tr.z) < 3.4, "E, and she's down beside it")
    check(bool(st["main"]), "the gate stays open: it's off its hinges")
    c._host_level(c.level)
    for _ in range(4000):
        app.step()
        if c.phase == "play" and g.ui.card_alpha < 0.01:
            break
    tr = own.tractor.tr
    check(abs(tr.x - 22.0) < 0.1 and abs(tr.z - 1.0) < 0.1 and not w.doors["main_left"].is_open and not w.doors["barn_left"].is_open,
          "and starting over puts all of it back")


def end(app, c, g, own, run, go, walk, shot):
    p, md = g.player, g.moodals
    herd = own.herd

    def out(n):
        for cow in herd.cows[:n]:
            cow.x, cow.z, cow.lie = 10.0 + cow.i % 5, -100.0 - cow.i // 5 * 2.0, False
            cow.state, cow.way = 4, []

    out(23)
    p.teleport(10.0, 0.0, -92.0, 180.0)
    c.core.other.update(x=12.0, z=-92.0)
    c.follow = False
    run(3.0)
    check(c.phase == "play" and "left the farm" in (own.cue(c.gs) or ""), f"you've both left: {own.cue(c.gs)}")
    run(7.6)
    check(c.phase == "clear", "and the night's over", True)
    night = own.night
    run(3.6)
    shot("end_1")
    card = g.ui.card_big.text if hasattr(g.ui, "card_big") else ""
    away = [h for h in g.herd if h.model.enabled and h.z > 90.0]
    check(len(away) == 23, f"23 of them off up the road ({len(away)}), {card!r}")
    near = min(math.hypot(a.x - b.x, a.z - b.z) for i, a in enumerate(away) for b in away[:i])
    check(near > 1.0, f"none of them in another ({near:.2f} m)")
    run(4.0)
    shot("end_2")
    check(md.most_out(True) == 23 and md.unlocked("coop_half") and not md.unlocked("coop_run"), f"23's the most so far ({md.most_out(True)})")
    for _ in range(3000):
        app.step()
        if c.phase == "play" and g.ui.card_alpha < 0.01:
            break
    run(0.5)
    check(c.phase == "play" and c.level == c.gs["lv"] and own.herd.out() == 0 and own.dawn is None, "then it's another night", True)
    check(g.env.is_dark and own.herd is not herd, "in the dark again, with a new herd")
    check(own.next is not None or own.night is not night, "and things aren't where they were")
    herd = own.herd
    out(42)
    run(0.5)
    check(c.phase == "clear", "all of them out, and it's over at once")
    run(3.6)
    shot("end_3")
    check(md.most_out(True) == 42 and md.unlocked("coop_all"), "that's the most there are")


def back(app, c, g, own, run, go, walk, shot):
    from ursina import held_keys
    from breakowt import coopride
    p, st, o = g.player, c.st, c.core.other
    c.follow = False

    def aside(name, x, z):
        """A picture of the two of them from over there."""
        g.cam_set((x, 2.6, z), (p.x, 1.6, p.z))
        app.step()
        shot(name)
        g.cam_attach()

    # ---- up onto her friend
    p.teleport(20.0, 0.0, 70.0, 0.0)
    o.update(x=20.4, y=0.0, z=71.9, yaw=90.0, spd=0.0)
    run(0.2)
    c.input("space")
    ys = []
    for _ in range(18):
        run(1 / 30)
        ys.append(p.y)
    jump = max(b - a for a, b in zip(ys, ys[1:]))
    check(abs(p.y - coopride.BACK) < 0.05 and own.rides.on, f"Space, and she's up on her friend's back ({p.y:.2f} m)", True)
    check(jump < 0.45, f"and it's a jump, not a jump cut ({jump:.2f} m at most in a frame)")
    p.yaw, p.pitch = 90.0, 12.0
    shot("back_1_hers")
    aside("back_2_theirs", 23.0, 66.0)
    for _ in range(45):                         # her friend walks off, round to the north
        a = math.radians(o["yaw"])
        o.update(x=o["x"] + math.sin(a) * 0.12, z=o["z"] + math.cos(a) * 0.12, yaw=o["yaw"] - 2.0, spd=3.6)
        run(1 / 30)
    o["spd"] = 0.0
    run(0.1)
    check(math.hypot(p.x - o["x"], p.z - o["z"]) < 0.3 and abs(p.y - coopride.BACK) < 0.05,
          f"her friend walks off with her, {math.hypot(p.x - 20.4, p.z - 71.9):.1f} m")
    # ---- X: now you're the one underneath
    c.input("x")
    run(0.4)
    check(p.y < 0.1 and o["y"] > 1.3 and math.hypot(p.x - o["x"], p.z - o["z"]) < 0.4, "X, and she's the one underneath", True)
    p.yaw, p.pitch = 0.0, 0.0
    shot("back_3_underneath")
    check(walk(p.x, 84.0), "she carries her to the fence")
    p.yaw = 0.0
    run(0.3)
    aside("back_4_at_the_fence", p.x + 6.0, 80.0)
    check(o["y"] > 1.3 and math.hypot(p.x - o["x"], p.z - o["z"]) < 0.5, "still on her back")
    c.input("x")
    run(0.4)
    check(own.rides.on is not None and p.y > 1.3, "X, and she's on top", True)
    p.yaw, held_keys["w"], top = 0.0, 1, 0.0
    run(0.1)
    c.input("space")
    for _ in range(60):
        run(1 / 30)
        top = max(top, p.y)
        if p.y < 0.05:
            break
    held_keys["w"] = 0
    check(p.z > 86.5 and p.y < 0.3, f"Space, and she's over the fence ({p.x:.1f}, {p.z:.1f}; {top:.1f} m up)", True)
    check(o["y"] < 0.1, "and her friend isn't")
    # ---- and back in
    walk(p.x, 94.0)
    walk(12.85, 94.0)
    p.yaw = 180.0
    run(0.2)
    shot("back_5_ramp")
    g.cam_set((19.0, 2.6, 95.0), (12.85, 1.2, 89.0))
    app.step()
    shot("back_5b_ramp")
    g.cam_attach()
    check(walk(12.85, 83.0), f"up the ramp and in again ({p.x:.1f}, {p.y:.1f}, {p.z:.1f})", True)
    run(0.5)
    check(p.y < 0.1 and p.z < 85.0, "on her feet")
    walk(12.85, 85.0, 1.5)
    run(0.3)
    check(p.z < 85.6, f"there's no going out that way ({p.z:.1f})")
    # ---- across the herd
    herd = own.herd.cows
    for i, cow in enumerate(herd[:4]):
        cow.x, cow.z, cow.yaw, cow.lie, cow.state, cow.t, cow.way = 10.0, 60.0 + 2.6 * i, 0.0, False, 0, 99.0, []
    p.teleport(10.0, 0.0, 53.0, 0.0)
    run(1.5)                                    # (any of them who was lying down gets up)
    for _ in range(180):                        # (she steps out of the way of a cow walking up to her)
        p.yaw = math.degrees(math.atan2(herd[0].x - p.x, herd[0].z - p.z))
        if math.hypot(herd[0].x - p.x, herd[0].z - p.z) < 2.5:
            break
        held_keys["w"] = 1
        run(1 / 30)
    held_keys["w"] = 0
    c.input("space")
    run(0.6)
    check(own.rides.on is not None and own.rides.on[0] >= coopride.HERD,
          f"up on one of the herd ({math.hypot(herd[0].x - p.x, herd[0].z - p.z):.1f} m from her)", True)
    on = {own.rides.on[0]}
    for i, cow in enumerate(herd[:4]):          # (and three more in a row in front of her)
        if i != own.rides.on[0] - coopride.HERD:
            cow.x, cow.z, cow.yaw = p.x, p.z + 2.6 * i, 0.0
    p.pitch = 25.0
    shot("back_6_herd")
    held_keys["w"] = 1
    for n in range(3):
        c.input("space")
        for _ in range(40):
            p.yaw = 0.0
            held_keys["w"] = 1 if own.rides.on is None else 0
            run(1 / 30)
            if own.rides.on is not None:
                on.add(own.rides.on[0])
                break
        run(0.4)
    held_keys["w"] = 0
    check(len(on) >= 2, f"from one back to the next: {len(on)} of them")
    p.pitch = 0.0
    o["on"] = [coopride.HERD + 5, 0.0, 0.0]
    five = herd[5]
    five.x, five.z, five.yaw, five.lie, five.state, five.t, five.way = 15.0, 62.0, 30.0, False, 0, 99.0, []
    run(1.0)
    g.cam_set((18.5, 2.4, 58.0), (15.0, 1.6, 62.0))
    app.step()
    shot("back_7_stack")
    g.cam_attach()
    check(abs(o["y"] - coopride.BACK) < 0.05 and math.hypot(o["x"] - five.x, o["z"] - five.z) < 0.1, "and her friend's up on another")
    o.pop("on")
    held_keys["d"] = 1
    run(1.0)
    held_keys["d"] = 0
    run(0.6)
    check(own.rides.on is None and p.y < 0.05, "and off the side again")
    # ---- a doorway's too low for two
    st["doors"] |= 2
    p.teleport(0.6, 0.0, -22.0, 270.0)
    o.update(x=-1.4, y=0.0, z=-22.0, yaw=270.0)
    run(0.2)
    c.input("space")
    run(0.6)
    check(own.rides.on is not None, "up again", True)
    for x in range(30):
        o.update(x=-1.4 - x * 0.2)
        run(1 / 30)
        if own.rides.on is not None:
            far = p.x
    check(own.rides.on is None and -5.5 < far < -3.0 and p.x > -5.5, f"in at the shed door goes her friend, and off she comes ({p.x:.1f})")


def hens(app, c, g, own, run, go, walk, shot):
    from breakowt import coopherd
    p, st, ch = g.player, c.st, c.chuck
    k = coopherd.HENS[0]
    t = lambda: st["things"][k]
    check(all(not g.phys.blocked_at(q[0], q[1], 0.4) for q in st["things"][k:]), "four hens in the yard, none of them in anything")
    x, z = t()[:2]
    p.teleport(x, 0.0, z - 1.4, 0.0)
    p.pitch = 25.0
    run(0.3)
    shot("hens_1")
    c.input("e")
    run(0.3)
    check(t()[2] == c.my_id(), "E, and she's got one", True)
    p.pitch = 0.0
    shot("hens_2_mouth")
    c.input("x")
    run(0.2)
    o = c.core.other
    p.teleport(o["x"] + 2.4, 0.0, o["z"] + 2.6, 0.0)
    p.yaw = math.degrees(math.atan2(o["x"] - p.x, o["z"] - p.z))
    run(0.2)
    shot("hens_3_hers")
    c.input("x")
    run(0.2)
    p.teleport(-10.0, 0.0, -40.0, 90.0)
    ch.start_patrol(coopherd.ROUTE, night=True, torch=True)
    ch.place(-10.0, -20.0, 0.0)
    ch.steady = 0.0
    c.invuln[0] = c.invuln[1] = 9.0
    run(0.3)
    c.input("q")
    run(0.2)
    shot("hens_4_thrown")
    run(1.0)
    check(t()[2] == -1 and math.hypot(t()[0] + 10.0, t()[1] + 40.0) > 5.0, f"Q, and she's {math.hypot(t()[0] + 10.0, t()[1] + 40.0):.0f} m off", True)
    run(1.0)
    check(ch.mode == "investigate", f"and Chuck's off to see what's the matter ({ch.mode})")
    x, z = t()[:2]
    p.teleport(x - 1.5, 0.0, z, 90.0)
    c.invuln[0] = c.invuln[1] = 9.0
    c.input("left mouse down")
    run(0.8)
    check(math.hypot(t()[0] - x, t()[1] - z) > 1.5, "a headbutt sends her on a bit further")
    x, z = t()[:2]
    p.teleport(x - 1.3, 0.0, z, 90.0)
    run(0.2)
    c.input("e")
    run(0.3)
    check(t()[2] == c.my_id(), "she's got her again", True)
    ch.start_patrol(coopherd.ROUTE, night=True, torch=True)
    ch.place(p.x + 5.0, p.z, 90.0)
    c.input("q")
    run(0.4)
    check(ch.wipe > 0, "and he gets this one in the face")
    run(0.4)
    shot("hens_5_face")
    run(4.2)
    check(own.hens[0].model.y < 0.1 and math.hypot(own.hens[0].x - t()[0], own.hens[0].z - t()[1]) < 0.1, "she gets down again")
    import json
    from breakowt import netproto
    gs = {k_: v for k_, v in c.gs.items() if k_ not in netproto.TEXT_KEYS}
    check(len(json.dumps(gs, separators=(",", ":"))) < netproto.MAX_GAME_BYTES, f"all of that still fits in a packet ({len(json.dumps(gs, separators=(',', ':')))} bytes)")
    c._host_level(c.level)
    for _ in range(600):
        app.step()
    check(len(own.hens) == 4 and all(h.led for h in own.hens), "and they're all there when it starts over")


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
    check(c.level == lv and len(own.herd.cows) == len(g.herd), f"Everybody Out starts, with {len(own.herd.cows)} of them")
    own.next = 0                    # (where things start changes from night to night)
    c._host_level(lv)               # (Restart level: everything's rebuilt under the herd)
    for _ in range(4000):
        app.step()
        if c.phase == "play" and g.ui.card_alpha < 0.01:
            break
    check(len(own.herd.cows) == len(g.herd) and c.phase == "play", "and starts over", True)
    c.chuck.set_on(False)
    seen = {"wall": 0, "near": 9.0, "ms": [], "moos": 0}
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
            seen["moos"] = max(seen["moos"], sum(len(h.bubbles) for h in g.herd))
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
    if PART in ("gate", "tractor", "end", "back", "hens"):
        {"gate": gate, "tractor": tractor, "end": end, "back": back, "hens": hens}[PART](app, c, g, own, run, go, walk, shot)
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
    moo_t[0] = None
    run(5.0)
    left = sum(len(h.bubbles) for h in g.herd)
    check(seen["moos"] > 0 and left == 0, f"their moos over their heads go away again ({seen['moos']} at once, then {left})")
    moo_t[0] = 0.0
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
