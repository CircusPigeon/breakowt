"""herdnet.py -- the open farm (Everybody Out) between two real copies of the game, over the network on this computer:

    python -B tools/herdnet.py [herd|things|opening]          (two at a time, side by side)

herd: The guest sees the herd where the host has it, moos and they follow her, and on her screen they walk rather than jump about.
She butts the gate and it opens for both. Chuck catches her and she's towed along behind him on both screens, and the host's
headbutt frees her. And the packets stay small enough to send.
things: the guest gets up on the host's back and is carried about, and the host on one of the herd's; the guest carries a hen, throws
her, picks up a bale, and drives the tractor. Each of them where the other one's screen says.
opening: (level 1) both are shown round the farm at once, and the guest's had enough, so that's that for both.
Exit status 1 on any failure."""
import json
import math
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
PART = next((a for a in sys.argv[1:] if a in ("herd", "things", "opening")), "herd")
PORT = {"herd": 47631, "things": 47633, "opening": 47635}[PART]
if PART == "opening":
    os.environ["BREAKOWT_OPENINGS"] = "1"


def play(role, tmp):
    from coopjoin import put, until, wait_file          # (gives each copy a save folder of its own first)
    import harness
    tmp = Path(tmp)
    app, g = harness.boot(size=(320, 180), fps=30)
    from breakowt import coop, coopherd, netproto
    res = {}

    def check(name, ok, detail=""):
        res[name] = [bool(ok), str(detail)]
        print(f"  {'ok  ' if ok else 'FAIL'} {role}: {name} {detail}", flush=True)

    def finish():
        put(tmp / f"{role}_res.json", json.dumps(res))
        if role == "host":
            wait_file(tmp / "join_res.json", 20, app)
        os._exit(0 if all(v[0] for v in res.values()) else 1)

    big = {}
    real = netproto.encode

    def encode(msg):
        b = real(msg)
        big[msg.get("t")] = max(big.get(msg.get("t"), 0), len(b))
        return b
    netproto.encode = encode
    g.story.start(0)
    harness.step(app, 10)
    lv = next(i for i, L in enumerate(coop.LEVELS) if L["key"] == ("cutters" if PART == "opening" else "herd"))
    if role == "host":
        coop.begin(g, "host", level=lv, port=PORT)
        put(tmp / "hosting", "1")
    else:
        wait_file(tmp / "hosting", 60, app)
        coop.begin(g, "join", addr=f"127.0.0.1:{PORT}")
    until(app, lambda: g.coop is not None, 20)          # (once the title screen's faded out)
    c, p, me = g.coop, g.player, None
    gs = lambda: (c.gs if c.host else c.core.game) or {}           # noqa: E731
    if PART == "opening":
        opening(role, tmp, app, g, c, gs, check, put, until, wait_file)
        check("every packet fits", max(big.values()) <= netproto.MAX_PACKET, big)
        finish()
    if not until(app, lambda: gs().get("ph") == "play" and g.ui.card_alpha < 0.01, 60):
        check("the level starts", False, gs().get("ph"))
        finish()
    me, own = c.my_id(), c._own()
    check("it's Everybody Out on this screen", c.level == lv and own is not None)
    if PART == "things":
        things(role, tmp, app, g, c, own, gs, check, put, until, wait_file)
        check("every packet fits", max(big.values()) <= netproto.MAX_PACKET, big)
        finish()

    if role == "host":
        c.chuck.set_on(False)
        p.teleport(-60.0, 0.0, -70.0, 0.0)              # well out of the way
        for k in own.herd.cows:
            k.t, k.way = 60.0, []                        # (nobody wanders off while they're being compared)
        harness.step(app, 20)
        put(tmp / "where", json.dumps([[k.x, k.z] for k in own.herd.cows]))
        wait_file(tmp / "compared", 40, app)
        until(app, lambda: own.herd.following(1) >= 6, 20)
        n = own.herd.following(1)
        check("the guest moos, and they follow her", n >= 6, f"({n} of them)")
        ok = until(app, lambda: c.st["doors"] & 1, 40)
        check("her headbutt opens the gate", ok and g.world.doors["pasture_gate"].is_open)
        wait_file(tmp / "in_yard", 40, app)
        him, her = c.chuck, c.core.peers()[1]
        him.start_patrol(coopherd.ROUTE, night=True, torch=True)
        him.place(her["x"] + 5.0, her["z"], 270.0)
        c.invuln.clear()
        him.susp[1] = 1.0
        check("Chuck catches her", until(app, lambda: c.st["rope"] == 1, 15))
        wait_file(tmp / "towed", 40, app)
        p.teleport(him.x, 0.0, him.z - 1.8, 0.0)
        app.step()
        c.input("left mouse down")
        harness.step(app, 3)
        check("the host butts him off her", him.mode == "down" and c.st["rope"] < 0, him.mode)
        check("every packet fits", max(big.values()) <= netproto.MAX_PACKET, big)
        wait_file(tmp / "join_res.json", 30, app)
        finish()

    wait_file(tmp / "where", 60, app)
    harness.step(app, 15)
    at = json.loads((tmp / "where").read_text())
    off = sorted(math.hypot(h.x - x, h.z - z) for h, (x, z) in zip(g.herd, at))
    check("the herd's where the host has it", len(own.rows) == len(g.herd) and off[-1] < 0.6, f"(the furthest out is {off[-1]:.2f} m)")
    put(tmp / "compared", "1")
    p.teleport(-34.0, 0.0, -35.0, 90.0)
    harness.step(app, 6)
    c.input("m")
    last, jumps, moved = {}, 0, 0
    from ursina import held_keys
    for k in range(240):
        dx, dz = -20.6 - p.x, -35.0 - p.z
        p.yaw = math.degrees(math.atan2(dx, dz))
        held_keys["w"] = 1 if math.hypot(dx, dz) > 0.7 else 0
        app.step()
        for i, h in enumerate(g.herd):
            if i in last:
                v = math.hypot(h.x - last[i][0], h.z - last[i][1]) * 30
                moved += v > 0.5
                jumps += v > 12.0
            last[i] = h.x, h.z
    held_keys["w"] = 0
    check("on her screen they walk, and don't jump about", moved > 200 and jumps < moved * 0.01, f"({jumps} jumps in {moved} steps)")
    p.yaw = 90.0
    c.input("left mouse down")
    ok = until(app, lambda: g.world.doors["pasture_gate"].is_open, 10)
    check("she butts the gate open", ok)
    p.teleport(0.0, 0.0, -36.0, 90.0)
    harness.step(app, 10)
    put(tmp / "in_yard", "1")
    ok = until(app, lambda: gs().get("rp") == me, 25)
    x, z = p.x, p.z
    until(app, lambda: math.hypot(p.x - x, p.z - z) > 4.0, 12)      # (the two copies don't run at the same speed)
    d = math.hypot(c.chuck.x - p.x, c.chuck.z - p.z)
    check("roped, she's towed along behind him", ok and math.hypot(p.x - x, p.z - z) > 4.0 and d < 4.0,
          f"({math.hypot(p.x - x, p.z - z):.1f} m, {d:.1f} m behind)")
    put(tmp / "towed", "1")
    check("and then she's loose", until(app, lambda: gs().get("rp") == -1, 20))
    ok = until(app, lambda: c.chuck.pose == "fallen", 3)
    check("with Chuck on his face", ok, c.chuck.pose)
    finish()


def things(role, tmp, app, g, c, own, gs, check, put, until, wait_file):
    """Each step's a file: whoever's turn it is says when she's done it."""
    from ursina import held_keys
    from breakowt import coopherd, coopride
    import harness
    p, hen = g.player, coopherd.HENS[0]
    host = role == "host"

    def there(name, what=1):
        put(tmp / name, json.dumps(what))

    def wait(name, secs=30):
        return json.loads((tmp / name).read_text()) if wait_file(tmp / name, secs, app) is not False and (tmp / name).exists() else None

    def face(x, z):
        p.yaw = math.degrees(math.atan2(x - p.x, z - p.z))

    if host:
        c.chuck.set_on(False)
        c.st["doors"] |= 1
        for k in own.herd.cows:
            k.t, k.way, k.lie = 90.0, [], False
        # ---- somebody on your back
        p.teleport(20.0, 0.0, 66.0, 0.0)
        harness.step(app, 20)
        there("stand")
        r = c.remotes[1]
        check("she gets up on your back", until(app, lambda: own.rides.load == 1, 20))
        harness.step(app, 12)
        x, z, worst, held_keys["w"] = p.x, p.z, 0.0, 1
        for k in range(60):
            p.yaw = 90.0 - k
            app.step()
            worst = max(worst, math.hypot(r.x - p.x, r.z - p.z))
        held_keys["w"] = 0
        check("you walk off with her on it", math.hypot(p.x - x, p.z - z) > 4.0 and worst < 0.5 and abs(r.y - coopride.BACK) < 0.05,
              f"({math.hypot(p.x - x, p.z - z):.1f} m; she's never more than {worst:.2f} m off the middle of you)")
        there("carried", [p.x, p.z])
        wait("off")
        # ---- you on one of the herd
        k = own.herd.cows[3]
        k.x, k.z, k.yaw = 40.0, 66.0, 90.0
        p.teleport(40.0, 0.0, 64.2, 0.0)
        harness.step(app, 5)
        face(k.x, k.z)
        c.input("space")
        check("up on one of the herd", until(app, lambda: own.rides.on and own.rides.on[0] == coopride.HERD + 3, 5), own.rides.on)
        k.state, k.who, k.t = 0, -1, 90.0
        there("riding")
        for _ in range(60):
            k.x += 0.1                          # (she goes for a walk)
            app.step()
        there("rode", [k.x, k.z])
        wait("seen")
        # ---- a hen
        a = c.st["things"][hen][:2]
        there("hen", a)
        check("she's got a hen", until(app, lambda: c.st["things"][hen][2] == 1, 20))
        check("and throws her", until(app, lambda: c.st["things"][hen][2] == -1, 20) and math.dist(a, c.st["things"][hen][:2]) > 3.0)
        harness.step(app, 45)
        there("thrown", [own.hens[0].x, own.hens[0].z])
        # ---- a bale, and the tractor
        there("bale", c.st["things"][1][:2])
        check("she's got a bale", until(app, lambda: c.st["things"][1][2] == 1, 20))
        there("tractor")
        check("she's at the wheel", until(app, lambda: c.gs.get("wh") == 1, 20))
        t0 = own.tractor.tr.x, own.tractor.tr.z
        until(app, lambda: math.hypot(own.tractor.tr.x - t0[0], own.tractor.tr.z - t0[1]) > 8.0, 20)
        check("and drives off", math.hypot(own.tractor.tr.x - t0[0], own.tractor.tr.z - t0[1]) > 8.0)
        there("drove")
        wait_file(tmp / "join_res.json", 30, app)
        return

    wait("stand")
    harness.step(app, 10)
    r = c.remotes[0]
    p.teleport(r.x + 1.6, 0.0, r.z - 0.6, 0.0)
    harness.step(app, 3)
    face(r.x, r.z)
    c.input("space")
    check("up on the host's back", until(app, lambda: own.rides.on and own.rides.on[0] == 0, 5) and abs(p.y - coopride.BACK) < 0.05, f"{p.y:.2f}")
    worst, seen = 0.0, 0
    while not (tmp / "carried").exists() and seen < 900:
        app.step()
        seen += 1
        worst = max(worst, math.hypot(r.x - p.x, r.z - p.z))
    check("and you go where she goes", own.rides.on is not None and worst < 0.7, f"({worst:.2f} m at most)")
    held_keys["d"] = 1
    ok = until(app, lambda: own.rides.on is None and p.y < 0.05, 6)
    held_keys["d"] = 0
    check("then you walk off the side of her", ok, f"{p.y:.2f}")
    there("off")
    wait("riding")
    worst, seen, h = 0.0, 0, g.herd[3]
    p.teleport(40.0, 0.0, 58.0, 0.0)
    harness.step(app, 12)
    while not (tmp / "rode").exists() and seen < 900:
        app.step()
        seen += 1
        worst = max(worst, math.hypot(r.x - h.x, r.z - h.z), abs(r.y - h.y - coopride.BACK))
    check("she's up on one of the herd, wherever that one goes", worst < 0.3, f"({worst:.2f} m at most)")
    there("seen")
    x, z = wait("hen")
    p.teleport(x - 1.2, 0.0, z, 90.0)
    harness.step(app, 5)
    c.input("e")
    check("E, and you've a hen", until(app, lambda: own._mine(1, gs()) == hen, 5) and own.hen_fp.enabled)
    p.teleport(20.0, 0.0, 60.0, 90.0)
    harness.step(app, 12)
    c.input("q")
    at = wait("thrown")
    check("thrown, she's in the same place on both", until(app, lambda: math.hypot(own.hens[0].x - at[0], own.hens[0].z - at[1]) < 0.2, 5), at)
    x, z = wait("bale")
    p.teleport(x - 1.4, 0.0, z, 90.0)
    harness.step(app, 5)
    c.input("e")
    check("E, and you've a bale", until(app, lambda: own._mine(1, gs()) == 1, 5) and own.bale_fp.enabled)
    wait("tractor")
    c.input("g")
    until(app, lambda: own._mine(1, gs()) is None, 5)
    tr = own.tractor.tr
    a = math.radians(tr.yaw)
    p.teleport(tr.x + math.cos(a) * 2.4, 0.0, tr.z - math.sin(a) * 2.4, 0.0)
    harness.step(app, 5)
    c.input("e")
    check("E, and you're at the wheel", until(app, lambda: own.tractor.mine, 5))
    held_keys["w"] = 1
    wait("drove", 25)
    held_keys["w"] = 0


def opening(role, tmp, app, g, c, gs, check, put, until, wait_file):
    from breakowt import coop
    o, other = c.opening, "join" if role == "host" else "host"
    check("it opens", until(app, lambda: o.on, 60), gs().get("ph"))
    put(tmp / f"{role}_on", "1")
    check("on the other one's screen too, at the same time", wait_file(tmp / f"{other}_on", 2.0, app) is not False)
    check("and neither of them's in it", not any(r.model.enabled for r in c.remotes.values()) and not c.chuck.model.enabled)
    first = o.words.text
    check("on to the next shot", until(app, lambda: o.on and o.words.text != first, 12), first)
    put(tmp / f"{role}_next", "1")
    wait_file(tmp / f"{other}_next", 5, app)
    if role == "join":
        c.input("space")
    check("the guest's seen enough, and it's over", until(app, lambda: not o.on and gs().get("ph") == "play", 2.5), gs().get("ph"))
    check("behind your own eyes", until(app, lambda: g.ui.fade_alpha < 0.02 and g.ui.hud.enabled and not g.cam_free, 3))
    check("the other cow's there", until(app, lambda: any(r.model.enabled for r in c.remotes.values()), 3))
    last = coop.LEVELS[0]["line"][-1].split(".")[0]
    check("and Moocrates has the rest to say", until(app, lambda: last in g.ui.popup.text.replace("\n", " "), 4), g.ui.popup.text)


def main():
    tmp = tempfile.mkdtemp(prefix="herdnet_")
    both = [subprocess.Popen([sys.executable, "-B", __file__, r, tmp, PART], cwd=str(HERE.parent)) for r in ("host", "join")]
    t0 = time.monotonic()
    while any(b.poll() is None for b in both) and time.monotonic() - t0 < 105:
        time.sleep(0.2)
        if any(b.poll() is not None and not (Path(tmp) / f"{r}_res.json").exists() for b, r in zip(both, ("host", "join"))):
            break                       # one of them's fallen over: no use the other one waiting for it
    for b in both:
        if b.poll() is None:
            b.kill()
    bad = []
    for r in ("host", "join"):
        f = Path(tmp) / f"{r}_res.json"
        got = json.loads(f.read_text()) if f.exists() else {"finished": [False, "no result"]}
        bad += [f"{r}: {k} {d}" for k, (ok, d) in got.items() if not ok]
    print("HERDNET", PART, "OK" if not bad else f"FAILED {bad}", flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    if len(sys.argv) > 3:
        play(sys.argv[1], sys.argv[2])
    else:
        sys.exit(main())
