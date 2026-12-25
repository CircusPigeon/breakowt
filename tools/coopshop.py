"""Bought things, Epicowrus' shop and Golden Clovers, in single player and co-op (one copy, solo co-op).

    xvfb-run -a python tools/coopshop.py [SHOT_DIR]

Single player: buy a rubber chicken from Epicowrus (the real shop's Buy callback), throw it (used up: it lands but
isn't there to pick up, and it's gone from the shared stock), Restart checkpoint gives it back, throw it and save
the next checkpoint and it stays gone; rocks never touch the stock; a new game still has the tin can you bought.
The moustache: caught wearing it, Chuck keeps it.
Co-op (solo test mode): the tin can bought in single player is in your mouth; Epicowrus stands at the level's start
and sells into the same stock (clovers come off); a thrown bought chicken is used up, the host's Restart level
gives it back, clearing the level keeps it used; walking into a Golden Clover pays it into the save and the HUD
counter (single player's element) shows it; a picked clover stays gone through a restart; leaving co-op mid-level
gives back what that level used. Screenshots: the co-op shop, a clover in a level, the HUD count.
Prints ok/FAIL per check and COOPSHOP OK / FAILED.
"""
from __future__ import annotations

import math
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))


def main():
    shots = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="coopshop_")
    Path(shots).mkdir(parents=True, exist_ok=True)
    os.environ["BREAKOWT_SAVE_DIR"] = tempfile.mkdtemp(prefix="coopshop_save_")
    os.environ["BREAKOWT_TEST_SHOTS"] = shots
    import harness
    from breakowt import coop
    app, g = harness.boot(size=(960, 540), fps=30)
    fails = []

    def check(ok, what):
        print(("ok   " if ok else "FAIL ") + what, flush=True)
        if not ok:
            fails.append(what)

    def steps(n):
        for _ in range(n):
            app.step()

    import time as _time
    t_start = _time.monotonic()

    def until(cond, limit=900, what=""):
        for i in range(limit):
            if cond():
                return True
            app.step()
        print(f"  (gave up waiting{': ' + what if what else ''} after {limit} frames, "
              f"{_time.monotonic() - t_start:.0f}s in)", flush=True)
        return cond()

    # where the clovers and Epicowrus stand: on open ground on the farm, clear of every stand-here spot, ring,
    # thing to pick up and level start, and off Chuck's rounds (his routes' segments)
    C = coop
    marks = [C.CS_BAR, C.CS_BOLT, *C.L1_LATCHES, C.L1_SHED_PLATE, C.L1_CUTTERS, C.L1_CUT, C.L1_BREAKER, C.L1_HENS,
             C.L2_BRACE, C.L2_STAIR, C.L2_PUSH, C.L2_TROUGH, C.L2_LOOK[0][:2], C.L3_LOOK[0][:2], C.L3_LEVER,
             C.L3_PLANK, C.L3_GRID, C.L3_FUSE, C.L3_BOOST, C.L3_BAR, C.L4_IN, C.L4_OUT, C.cooptruck.PEDAL] + [xz for _, xz in C.COOP_ITEMS]
    routes = {"cutters": [C.L1_ROUTE_SHED, C.L1_ROUTE_SOUTH], "loft": [C.L2_ROUTE], "dark": [C.L3_ROUTE],
              "truck": [C.cooptruck.L4_ROUTE], "tractor": [C.coophay.ROUTE], "coat": [C.coopcoat.ROUND],
              "herd": [C.coopherd.ROUTE]}
    from breakowt.world import in_pond
    for L in C.LEVELS:
        key = L["key"]
        pts = [(x, z, "clover") for x, z in C.COOP_CLOVERS[key]] + [(*C.SHOP_SPOT[key][:2], "Epicowrus")]
        check(len(C.COOP_CLOVERS[key]) == 3, f"{key}: three clovers")
        for x, z, what in pts:
            gh, _ = g.phys.ground(x, z, 0.5)
            floor = C.coopcoat.HOUSE_Y if C.coopcoat.in_house(x, z) else 0.0        # (one's in his living room)
            mark = min(math.hypot(x - mx, z - mz) for mx, mz in marks + [L["spawn"][:2], L["friend"][:2]])
            rd = min(C._seg_dist(x, z, r[i][:2], r[(i + 1) % len(r)][:2]) for r in routes[key] for i in range(len(r)))
            ok = (not g.phys.blocked_at(x, z, 0.9) and abs(gh - floor) < 0.05 and C.on_farm(x, z) and not in_pond(x, z)
                  and mark > (2.5 if what == "Epicowrus" else 4.0) and rd > 4.0)
            check(ok, f"{key}: {what} at ({x}, {z}) on open ground, {mark:.1f} m from the nearest spot, "
                      f"{rd:.1f} m off Chuck's round")
    m = g.moodals
    m.data["purse"]["found"] = 40
    m.save()

    # ------------------------------------------------------------------ single player
    # the walkthrough's bot gets through Monday's opening talk to the first step you play (see persistencecheck)
    from persistencecheck import PersistenceCheck
    pc = PersistenceCheck(app, g)
    pc.reach_step(1, "d1_oak")
    print(f"  story running at {g.story.cur} ({_time.monotonic() - t_start:.0f}s)", flush=True)

    def story_buy(key):
        cb = {}
        real = g.ui.open_shop

        def capture(title, entries, clovers, on_buy, on_close):
            cb.update(buy=on_buy, close=on_close, entries=entries)
            return real(title, entries, clovers, on_buy, on_close)
        with patch.object(g.ui, "open_shop", side_effect=capture):
            g.runner.start(g.story.shop(intro=[]), name="testshop")
            for _ in range(60):
                if "buy" in cb:
                    break
                pc.tick()
            cb["buy"](key)
            entries = list(cb["entries"])
            cb["close"]()
        steps(3)
        return entries

    before = g.clovers()
    story_buy("rubber_chicken")
    check(g.clovers() == before - 3, f"story: chicken costs 3 clovers ({before} -> {g.clovers()})")
    check(g.inv.count("rubber_chicken") == 1 and g.inv.bought.get("rubber_chicken") == 1,
          "story: the chicken is in your mouth, marked bought")
    check(m.stock_count("rubber_chicken") == 1, "story: and in the shared stock")
    check(g.save_checkpoint(), "story: checkpoint saved")
    snap = g.load_save()

    def throw(key):
        g.inv.select_key(key)
        g.player.throw_cd = 0
        g.use_selected()
        steps(75)

    throw("rubber_chicken")
    check(not g.inv.has("rubber_chicken") and m.stock_count("rubber_chicken") == 0,
          "story: thrown, the bought chicken's gone from mouth and stock")
    check("dropped_rubber_chicken" not in g.world.items, "story: and it isn't lying there to pick up again")
    pc.reload(snap, "d1_oak")
    check(g.inv.count("rubber_chicken") == 1 and m.stock_count("rubber_chicken") == 1,
          "story: Restart checkpoint gives the used chicken back")
    throw("rubber_chicken")
    check(g.save_checkpoint(), "story: next checkpoint saved after using it")
    pc.reload(g.load_save(), "d1_oak")
    check(not g.inv.has("rubber_chicken") and m.stock_count("rubber_chicken") == 0,
          "story: used before the next checkpoint, it stays used")
    g.inv.add("rock", 2, silent=True)
    st0 = m.stock()
    throw("rock")
    check(m.stock() == st0 and g.inv.count("rock") == 1, "story: throwing a rock leaves the stock alone")
    story_buy("tincan")
    story_buy("moustache")
    entries = story_buy("shells")
    check(any("you have 2" in e[1] for e in entries if e[0] == "shells") or m.stock_count("shells") == 2,
          "story: shells go in the stock, two a purchase")
    g.inv.add("hat", 1, silent=True)
    g.player.set_disguise(True)
    g.story.after_caught()
    check(not g.inv.has("moustache") and m.stock_count("moustache") == 0, "story: caught in the disguise, Chuck keeps the moustache")
    pc.reach_step(1, "d1_oak")
    check(g.inv.count("tincan") == 1 and g.inv.count("shells") == 2, "story: a new playthrough still has the tin can and shells")

    # ------------------------------------------------------------------ co-op
    pc.bot.set_rendering(True)      # the walkthrough bot draws nothing; the co-op screenshots need the picture
    g.runner.stop_all()
    g.story.to_title()
    steps(5)
    coop.begin(g, "solo", level=0)
    until(lambda: g.coop is not None and g.coop.gs.get("ph") == "play" and g.ui.card_alpha < 0.01, 900)
    c = g.coop
    c.chuck.set_on(False)

    def restart():
        """The host's Restart level, then wait for the level to be playing again."""
        c._restart_level()
        until(lambda: c.gs.get("ph") == "intro", 60, "restart")
        until(lambda: c.gs.get("ph") == "play" and g.ui.card_alpha < 0.01, 600, "level start")
        c.chuck.set_on(False)
    steps(10)
    check(g.inv.count("tincan") == 1 and g.inv.bought.get("tincan") == 1, "co-op: the tin can bought in single player is in your mouth")
    check(not g.inv.has("shells"), "co-op: shells (story only) stay in the stock")
    check(g.ui.clover_text.enabled and g.ui.clover_text.text == f"Golden Clovers: {g.clovers()}",
          f"co-op: the clover counter shows ({g.ui.clover_text.text!r})")
    # Epicowrus
    sx, sz, _ = coop.SHOP_SPOT["cutters"]
    e = c.shop_cow
    check(e is not None and e.visible and math.hypot(e.x - sx, e.z - sz) < 0.3, "co-op: Epicowrus stands at the level's start")
    g.player.teleport(sx + 2.8, 0.0, sz, -90.0)
    steps(5)
    check(c._near_shop() and g.ui.prompt.text == "[E] Buy from Epicowrus" and g.ui.prompt_bg.enabled,
          f"co-op: next to him, E is for his shop ({g.ui.prompt.text!r})")
    cb = {}
    real = g.ui.open_shop

    def capture(title, entries, clovers, on_buy, on_close):
        cb.update(buy=on_buy, close=on_close, entries=entries)
        return real(title, entries, clovers, on_buy, on_close)
    with patch.object(g.ui, "open_shop", side_effect=capture):
        c.input("e")
        steps(3)
        check(g.ui.modal == "shop" and "buy" in cb, "co-op: E opens the shop")
        check(not g.ui.prompt_bg.enabled, "co-op: no E prompt showing through the shop")
        keys = [en[0] for en in cb.get("entries", [])]
        check(keys == ["rock", "rubber_chicken", "coffee", "tincan"], f"co-op: his shelf is what works in co-op {keys}")
        before = g.clovers()
        cb["buy"]("rubber_chicken")
        steps(2)
        harness.shot(app, "coop_shop")
        check(g.clovers() == before - 3, f"co-op: buying deducts clovers ({before} -> {g.clovers()})")
        check(m.stock_count("rubber_chicken") == 1 and g.inv.bought.get("rubber_chicken") == 1,
              "co-op: bought into the shared stock and your mouth")
        cb["buy"]("coffee")
        check(g.flags.get("coffee"), "co-op: coffee works for this level")
        cb["close"]()
    steps(3)
    check(g.ui.modal is None, "co-op: Leave closes the shop")
    # practising alone, bought things are cow 1's: cow 2 has none, and what she buys (or gets back) goes to cow 1
    d0 = g.inv.to_dict()
    c.input("x")
    steps(3)
    check(c.active == 1 and not g.inv.bought, f"co-op practice: cow 2 carries no bought things ({g.inv.bought})")
    mine = c._give_bought("rubber_chicken", 1)
    check(not mine and not g.inv.bought, "co-op practice: a bought thing handed out while in cow 2 goes to cow 1")
    c.input("x")
    steps(3)
    check(c.active == 0 and g.inv.bought.get("rubber_chicken") == d0["bought"].get("rubber_chicken", 0) + 1,
          "co-op practice: ... and cow 1 has it")
    g.inv.from_dict(d0)
    g.refresh_hotbar()
    # use it, restart: back
    g.player.teleport(-50.0, 0.0, -6.0, 0.0)
    steps(3)
    g.inv.select_key("rubber_chicken")
    g.player.throw_cd = 0
    c.input("q")
    steps(60)
    check(not g.inv.has("rubber_chicken") and m.stock_count("rubber_chicken") == 0, "co-op: thrown, the bought chicken's used up")
    check("dropped_rubber_chicken" not in g.world.items, "co-op: and not lying there to pick up")
    restart()
    steps(5)
    check(g.inv.count("rubber_chicken") == 1 and m.stock_count("rubber_chicken") == 1,
          "co-op: Restart level gives it back")
    check(g.flags.get("coffee"), "co-op: the coffee lasts through a restart")
    # clover: screenshot it, walk into it
    cx, cz = coop.COOP_CLOVERS["cutters"][0]
    key = "coopclover_0"
    check(key in g.world.items, "co-op: clover 0 is lying in level 1")
    g.player.teleport(cx, 0.0, cz + 4.5, 180.0)
    g.player.pitch = -18.0
    steps(10)
    harness.shot(app, "coop_clover_in_level")
    found0 = m.data["purse"].get("found", 0)
    have0 = g.clovers()
    g.player.teleport(cx, 0.0, cz, 180.0)
    steps(10)
    check(c.gs.get("cv") == [[0, c.my_id()]], f"co-op: the host gave clover 0 to this cow {c.gs.get('cv')}")
    check(key not in g.world.items, "co-op: the clover's gone from the field")
    check(m.data["purse"].get("found", 0) == found0 + 1 and g.clovers() == have0 + 1, "co-op: and paid into the save")
    from breakowt.engine.persistence import read_json
    disk = read_json(m.path) or {}
    check(disk.get("purse", {}).get("found") == found0 + 1, "co-op: the clover is saved to disk")
    check(g.ui.clover_text.text == f"Golden Clovers: {have0 + 1}", f"co-op: HUD counter {g.ui.clover_text.text!r}")
    steps(5)
    harness.shot(app, "coop_hud_clover_count")
    restart()
    steps(5)
    check(key not in g.world.items and "coopclover_1" in g.world.items, "co-op: a picked clover stays gone through a restart")
    # rocks don't touch the stock
    st0 = m.stock()
    g.inv.add("rock", 1, silent=True)
    g.inv.select_key("rock")
    g.player.throw_cd = 0
    c.input("q")
    steps(30)
    check(m.stock() == st0, "co-op: throwing a rock leaves the stock alone")
    # use it, clear the level: stays used, and a restart on the next level doesn't bring it back
    g.inv.select_key("rubber_chicken")
    g.player.throw_cd = 0
    c.input("q")
    steps(30)
    c.total_t += c.lt
    c._set_phase("clear")
    until(lambda: c.gs.get("lv") == 1 and c.gs.get("ph") == "play" and g.ui.card_alpha < 0.01, 900, "level 2")
    c.chuck.set_on(False)
    steps(5)
    check(m.stock_count("rubber_chicken") == 0 and not g.inv.has("rubber_chicken"), "co-op: used, then the level cleared: gone")
    check(not g.flags.get("coffee"), "co-op: the coffee's worn off on the next level")
    restart()
    steps(5)
    check(m.stock_count("rubber_chicken") == 0, "co-op: restarting the next level doesn't bring it back")
    sx, sz, _ = coop.SHOP_SPOT["loft"]
    check(math.hypot(c.shop_cow.x - sx, c.shop_cow.z - sz) < 0.3, "co-op: Epicowrus moved to level 2's start")
    # use the tin can, leave mid-level: it comes back
    g.inv.select_key("tincan")
    g.player.throw_cd = 0
    c.input("q")
    steps(30)
    check(m.stock_count("tincan") == 0, "co-op: tin can thrown on level 2")
    c.leave()
    steps(10)
    check(m.stock_count("tincan") == 1, "co-op: left before the level was done: the tin can's back")
    print("COOPSHOP", "OK" if not fails else "FAILED", f"({len(fails)} failed)", flush=True)
    for f in fails:
        print("   ", f)
    os._exit(0 if not fails else 1)


if __name__ == "__main__":
    main()
