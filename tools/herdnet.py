"""herdnet.py -- the open farm (The Whole Herd) between two real copies of the game, over the network on this computer:

    python -B tools/herdnet.py

The guest sees the herd where the host has it, moos and they follow her, and on her screen they walk rather than jump about.
She butts the gate and it opens for both. Chuck catches her and she's towed along behind him on both screens, and the host's
headbutt frees her. And the packets stay small enough to send. Exit status 1 on any failure."""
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
PORT = 47631


def play(role, tmp):
    from coopjoin import put, until, wait_file          # (gives each copy a save folder of its own first)
    import harness
    tmp = Path(tmp)
    app, g = harness.boot(size=(320, 180), fps=30)
    from breakowt import coop, coopherd, herdmind as hm, netproto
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
    lv = next(i for i, L in enumerate(coop.LEVELS) if L["key"] == "herd")
    if role == "host":
        coop.begin(g, "host", level=lv, port=PORT)
        put(tmp / "hosting", "1")
    else:
        wait_file(tmp / "hosting", 60, app)
        coop.begin(g, "join", addr=f"127.0.0.1:{PORT}")
    until(app, lambda: g.coop is not None, 20)          # (once the title screen's faded out)
    c, p, me = g.coop, g.player, None
    gs = lambda: (c.gs if c.host else c.core.game) or {}           # noqa: E731
    if not until(app, lambda: gs().get("ph") == "play" and g.ui.card_alpha < 0.01, 60):
        check("the level starts", False, gs().get("ph"))
        finish()
    me, own = c.my_id(), c._own()
    check("it's The Whole Herd on this screen", c.level == lv and own is not None)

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


def main():
    tmp = tempfile.mkdtemp(prefix="herdnet_")
    both = [subprocess.Popen([sys.executable, "-B", __file__, r, tmp], cwd=str(HERE.parent)) for r in ("host", "join")]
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
    print("HERDNET", "OK" if not bad else f"FAILED {bad}", flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    if len(sys.argv) > 2:
        play(sys.argv[1], sys.argv[2])
    else:
        sys.exit(main())
