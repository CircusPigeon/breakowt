"""Online co-op: clovers and bought things with a host and a guest, each with their own save (two real copies).

    xvfb-run -a python tools/coopshopnet.py

The guest starts with a rubber chicken bought earlier (in its own save) and 10 clovers; the host with 5 clovers
and nothing bought. Then:
- the guest walks into a clover: the host gives it to the guest; it's gone on both screens; only the guest's
  save gets it;
- the host walks into another: only the host's save gets it, and it's gone on the guest's screen too;
- the guest buys a tin can from Epicowrus with its own clovers (the host's save doesn't change) and throws its
  bought chicken (gone from the guest's stock);
- the host restarts the level: the guest's chicken comes back (in its stock and its mouth), and the two picked
  clovers stay gone on both screens.
Prints ok/FAIL per check and COOPSHOPNET OK / FAILED; exit code 0 when everything passed.
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

PORT = 47611


def wait_file(app, p, limit=240):
    t0 = time.monotonic()
    while time.monotonic() - t0 < limit:
        if Path(p).exists():
            return True
        app.step()          # keep sending: a copy that goes quiet for 5 s counts as gone
    return False


def player(role, tmp):
    tmp = Path(tmp)
    os.environ["BREAKOWT_SAVE_DIR"] = tempfile.mkdtemp(prefix=f"coopshopnet_{role}_")
    import harness
    from breakowt import coop
    app, g = harness.boot(size=(480, 270), fps=30)
    g.apply_quality("low")
    m = g.moodals
    if role == "host":
        m.data["purse"]["found"] = 5
    else:
        m.data["purse"]["found"] = 10
        m.data["purse"]["stock"] = {"rubber_chicken": 1}       # bought in single player, some time before
    m.save()
    g.story.start(0)
    harness.step(app, 10)
    res = {}

    def check(name, ok, detail=""):
        res[name] = [bool(ok), detail]
        print(f"  {role:5s} {name}: {'OK' if ok else 'FAIL'} {detail}", flush=True)

    def until(cond, secs=60):
        t0 = time.monotonic()
        while time.monotonic() - t0 < secs:
            if cond():
                return True
            app.step()
        return cond()

    def done(code=None):
        (tmp / f"{role}_res.json").write_text(json.dumps(res))
        os._exit(0 if all(v[0] for v in res.values()) else 1)

    if role == "host":
        coop.begin(g, "host", name="Host", port=PORT, level=0)
        until(lambda: g.coop is not None, 30)
        (tmp / "host_up").write_text("1")
    else:
        if not wait_file(app, tmp / "host_up", 180):
            check("host came up", False)
            done()
        time.sleep(0.5)
        coop.begin(g, "join", f"127.0.0.1:{PORT}", name="Guest")

    def gs():
        c = g.coop
        return ((c.gs if c.host else c.core.game) or {}) if c is not None else {}

    started = until(lambda: g.coop is not None and gs().get("ph") == "play" and g.coop.level == 0, 240)
    check("level 1 playing", started)
    if not started:
        done()
    c = g.coop
    spots = coop.COOP_CLOVERS["cutters"]

    if role == "host":
        c.chuck.set_on(False)
        (tmp / "host_ready").write_text("1")
        if not wait_file(app, tmp / "guest_clover", 240):
            check("guest's clover step", False)
            done()
        gid = json.loads((tmp / "guest_clover").read_text())["id"]
        until(lambda: [1, gid] in (gs().get("cv") or []), 10)
        check("the host gave clover 2 to the guest", [1, gid] in (gs().get("cv") or []), str(gs().get("cv")))
        until(lambda: "coopclover_1" not in g.world.items, 5)
        check("the guest's clover is gone on the host's screen", "coopclover_1" not in g.world.items)
        check("the host's save didn't get the guest's clover", m.data["purse"].get("found") == 5,
              str(m.data["purse"].get("found")))
        x, z = spots[2]
        g.player.teleport(x, 0.0, z, 0.0)
        until(lambda: [2, 0] in (gs().get("cv") or []), 5)
        harness.step(app, 5)
        check("the host picks up clover 3 and its save gets it", m.data["purse"].get("found") == 6,
              f"cv {gs().get('cv')}, found {m.data['purse'].get('found')}")
        g.player.teleport(*c._spawn(0, 0))
        (tmp / "host_clover").write_text("1")
        if not wait_file(app, tmp / "guest_used", 240):
            check("guest's shop step", False)
            done()
        harness.step(app, 10)
        check("the guest's purchase didn't touch the host's save",
              m.stock() == {} and int(m.data["purse"].get("spent", 0)) == 0, f"stock {m.stock()}")
        c._restart_level()
        until(lambda: gs().get("ph") == "play" and g.ui.card_alpha < 0.01, 30)
        harness.step(app, 10)
        check("after the restart, the picked clovers stay gone (host)",
              "coopclover_1" not in g.world.items and "coopclover_2" not in g.world.items
              and "coopclover_0" in g.world.items)
        (tmp / "host_restarted").write_text("1")
        wait_file(app, tmp / "guest_done", 120)
        done()
    else:
        if not wait_file(app, tmp / "host_ready", 120):
            check("host ready", False)
            done()
        me = c.my_id()
        check("the guest's bought chicken (its own save) is in its mouth",
              g.inv.count("rubber_chicken") == 1 and g.inv.bought.get("rubber_chicken") == 1)
        check("the guest's HUD shows its own clovers", g.ui.clover_text.text == "Golden Clovers: 10",
              repr(g.ui.clover_text.text))
        x, z = spots[1]
        g.player.teleport(x, 0.0, z, 0.0)
        got = until(lambda: [1, me] in (gs().get("cv") or []), 10)
        harness.step(app, 3)
        check("the host gives the guest the clover it walked into", got, str(gs().get("cv")))
        check("it's gone on the guest's screen", "coopclover_1" not in g.world.items)
        check("the guest's own save gets it", m.data["purse"].get("found") == 11, str(m.data["purse"].get("found")))
        check("the guest's HUD counter goes up", g.ui.clover_text.text == "Golden Clovers: 11", repr(g.ui.clover_text.text))
        g.player.teleport(*c._spawn(0, me))
        (tmp / "guest_clover").write_text(json.dumps({"id": me}))
        if not wait_file(app, tmp / "host_clover", 240):
            check("host's clover step", False)
            done()
        until(lambda: "coopclover_2" not in g.world.items, 5)
        check("the host's clover is gone on the guest's screen too", "coopclover_2" not in g.world.items)
        check("and the guest's save didn't get it", m.data["purse"].get("found") == 11)
        # shop: Epicowrus, with the guest's own clovers
        sx, sz, _ = coop.SHOP_SPOT["cutters"]
        g.player.teleport(sx + 2.8, 0.0, sz, -90.0)
        harness.step(app, 5)
        cb = {}
        real = g.ui.open_shop

        def capture(title, entries, clovers, on_buy, on_close):
            cb.update(buy=on_buy, close=on_close)
            return real(title, entries, clovers, on_buy, on_close)
        with patch.object(g.ui, "open_shop", side_effect=capture):
            c.input("e")
            harness.step(app, 2)
            check("the guest opens Epicowrus' shop", g.ui.modal == "shop" and "buy" in cb)
            if "buy" in cb:
                cb["buy"]("tincan")
                cb["close"]()
        harness.step(app, 2)
        check("the guest buys a tin can with its own clovers",
              g.clovers() == 6 and m.stock_count("tincan") == 1 and g.inv.count("tincan") == 1,
              f"clovers {g.clovers()}, stock {m.stock()}")
        g.player.teleport(-50.0, 0.0, -6.0, 0.0)
        harness.step(app, 3)
        g.inv.select_key("rubber_chicken")
        g.player.throw_cd = 0
        c.input("q")
        harness.step(app, 30)
        check("the guest throws its bought chicken: used up", m.stock_count("rubber_chicken") == 0
              and not g.inv.has("rubber_chicken"))
        rs0 = gs().get("rs", 0)
        (tmp / "guest_used").write_text("1")
        if not wait_file(app, tmp / "host_restarted", 240):
            check("host's restart", False)
            done()
        until(lambda: gs().get("rs", 0) != rs0 and gs().get("ph") == "play", 20)
        harness.step(app, 10)
        check("the host's restart gives the guest its chicken back",
              m.stock_count("rubber_chicken") == 1 and g.inv.count("rubber_chicken") == 1,
              f"stock {m.stock()}, inv {g.inv.items}")
        check("the tin can (bought, not used) is still there", m.stock_count("tincan") == 1 and g.inv.count("tincan") == 1)
        check("after the restart, the picked clovers stay gone (guest)",
              "coopclover_1" not in g.world.items and "coopclover_2" not in g.world.items
              and "coopclover_0" in g.world.items)
        (tmp / "guest_done").write_text("1")
        done()


def main():
    tmp = tempfile.mkdtemp(prefix="coopshopnet_")
    py = sys.executable
    h = subprocess.Popen([py, "-u", "-B", __file__, "host", tmp], cwd=str(ROOT))
    j = subprocess.Popen([py, "-u", "-B", __file__, "join", tmp], cwd=str(ROOT))
    try:
        h.wait(timeout=1200)
        j.wait(timeout=120)
    except subprocess.TimeoutExpired:
        h.kill()
        j.kill()
    fails, total = [], 0
    for role in ("host", "join"):
        f = Path(tmp) / f"{role}_res.json"
        r = json.loads(f.read_text()) if f.exists() else {"finished": [False, "no result"]}
        for name, (ok, detail) in r.items():
            total += 1
            if not ok:
                fails.append(f"{role}: {name} {detail}")
    print("COOPSHOPNET", "OK" if not fails else "FAILED", f"({total - len(fails)}/{total})", flush=True)
    for f in fails:
        print("  ", f)
    return 0 if not fails else 1


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] in ("host", "join"):
        player(sys.argv[1], sys.argv[2])
    else:
        sys.exit(main())
