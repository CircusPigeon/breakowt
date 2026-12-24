"""Epicowrus in co-op: in his hay bale hideout at the west end of the pasture, where he is in the story (Ethan:
"put him in the spot with the bales where he is in single player"), on every level; E opens his shop from the open
side of the hideout; no step marker left behind after leaving co-op.

And where each level starts (Ethan: "have every level start in the cow farm", "Epicowrus and moocrates should always
have the same locations (and need to be reachable in every level)", "face a logical direction ... rather than literally
facing the objective"): in with the herd, all but the last; those two in the same places, and a way to walk to them;
looking at whoever's talking to you; and nobody counted as out already.

    xvfb-run -a python tools/shopspot.py [SHOT_DIR]

Prints ok/FAIL per check and SHOPSPOT OK / FAILED; a screenshot per level from the hideout's open side.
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


def main():
    shots = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="shopspot_")
    Path(shots).mkdir(parents=True, exist_ok=True)
    os.environ["BREAKOWT_SAVE_DIR"] = tempfile.mkdtemp(prefix="shopspot_save_")
    import harness
    import startview
    from breakowt import coop
    app, g = harness.boot(size=(1280, 720), fps=30)
    fails, homes = [], []

    def check(ok, what):
        print(("ok   " if ok else "FAIL ") + what, flush=True)
        if not ok:
            fails.append(what)

    def until(cond, limit=1500):
        for _ in range(limit):
            if cond():
                return True
            app.step()
        return cond()

    coop.begin(g, "solo", level=0)
    until(lambda: g.coop is not None and g.coop.gs.get("ph") == "play" and g.ui.card_alpha < 0.01)
    c = g.coop
    for lv in range(len(coop.LEVELS)):
        L = coop.LEVELS[lv]
        if lv:
            c._host_level(lv, "intro")
            until(lambda: c.gs.get("ph") == "play" and g.ui.card_alpha < 0.01 and c.level == lv)
        c.chuck.set_on(False)
        tag = f"L{lv + 1} {L['name']}"
        # ---- the start
        harness.step(app, 40)
        check(c.phase == "play" and c.gs.get("sg") == 0 and not c.st.get("out"),
              f"{tag}: it starts at the start, with nobody out yet (step {c.gs.get('sg')}, out {c.st.get('out')})")
        p = g.player
        cows = [(p.x, p.z), (c.core.other["x"], c.core.other["z"])]
        herd = all(x < -18.5 and -62.0 < z < 12.0 for x, z in cows)
        check(herd != (L["key"] == "truck"), f"{tag}: starts {'in the plant' if not herd else 'in with the herd'}")
        gy = lambda x, z: math.degrees(math.atan2(x - p.x, z - p.z))
        off = lambda x, z: abs((gy(x, z) - p.yaw + 180.0) % 360.0 - 180.0)
        face = L.get("face") or coop._BY_OAK[:2]
        check(off(*face[:2]) < 8.0, f"{tag}: looking at {'Moocrates' if 'face' not in L else face} ({off(*face[:2]):.0f} degrees off)")
        # every one of them, not only the first two (Ethan: "you need to work out all 2-4 starting positions")
        for pid in range(4):
            x, _, z, yaw = c._spawn(lv, pid)
            bad = startview.troubles(g, c, x, z, L.get("face"))
            check(not bad, f"{tag}: player {pid + 1} has room at ({x:.1f}, {z:.1f}), and a clear view {bad or ''}")
            others = [c._spawn(lv, k) for k in range(4) if k != pid]
            check(all(math.hypot(q[0] - x, q[2] - z) > 2.0 for q in others), f"{tag}: and isn't in anybody else's place")
            ahead = [q for q in others if math.hypot(q[0] - x, q[2] - z) < 9.0 and
                     abs((math.degrees(math.atan2(q[0] - x, q[2] - z)) - yaw + 180.0) % 360.0 - 180.0) < 30.0]
            check(not ahead, f"{tag}: nor looking at the back of another player's head")
        if L["key"] == "cutters":       # caught once the shed's open, they start again out in the pasture
            was, c.cshed_open = getattr(c, "cshed_open", False), True
            for pid in range(4):
                x, _, z, yaw = c._spawn(lv, pid)
                bad = startview.troubles(g, c, x, z)
                check(not bad, f"{tag}: out of the shed, player {pid + 1}'s place ({x:.1f}, {z:.1f}) is good {bad or ''}")
            c.cshed_open = was
        rings = [q for q in (c._own().spots(c.gs) if c._own() else [])]
        if rings:
            check(off(rings[0][0], rings[0][2]) > 8.0, f"{tag}: not straight at the first thing to do "
                                                       f"({off(rings[0][0], rings[0][2]):.0f} degrees off it)")
        harness.shot(app, str(Path(shots) / f"start_L{lv + 1}"))
        homes.append(tuple(round(v, 1) for v in (c.friend.x, c.friend.z, c.shop_cow.x, c.shop_cow.z)))
        check(homes[-1] == homes[0], f"{tag}: Moocrates and Epicowrus are where they always are {homes[-1]}")
        # (from where you start: once the cowshed's doors are open, or you're out of the plant)
        a = {"cutters": coop.L1_LATCHES[0], "truck": (-15.0, -35.0)}.get(L["key"], cows[0])
        for who, x, z in (("Moocrates", c.friend.x, c.friend.z), ("Epicowrus", c.shop_cow.x + 2.4, c.shop_cow.z)):
            a3, b3 = (a[0], 0.0, a[1]), (x, 0.0, z)
            way = g.world.find_path(a3, b3, through=("cowshed", "pasture_gate"), check_legs=True)
            check(len(way) > 1 or g.world._segment_clear(a3, b3), f"{tag}: there's a way to walk to {who}")
        if L["key"] in ("truck", "tractor", "coat"):
            check(g.world.doors["pasture_gate"].is_open, f"{tag}: and the pasture gate's open")
        e = c.shop_cow
        from breakowt.story import Story
        hx, _, hz, hyaw = Story.FRIEND_SPOTS["mooriarty"]
        check(e.visible and math.hypot(e.x - hx, e.z - hz) < 0.3, f"{tag}: Epicowrus is at his story spot in the "
                                                                   f"hideout ({e.x:.1f}, {e.z:.1f})")
        bales = [b for b in getattr(g.world, "bale_boxes", []) if math.hypot((b[0] + b[1]) / 2 - hx, (b[4] + b[5]) / 2 - hz) < 6.5]
        check(len(bales) >= 5, f"{tag}: the hideout's bales are round him ({len(bales)})")
        g.player.teleport(hx + 2.6, 0.0, hz, -90.0)
        g.player.pitch = 0.0
        harness.step(app, 10)
        check(c._near_shop() and g.ui.prompt.text == f"[E] Buy from {e.name}",
              f"{tag}: from the hideout's open side, E is for his shop ({g.ui.prompt.text!r})")
        g.player.teleport(hx + 6.5, 0.0, hz, -90.0)
        harness.step(app, 10)
        harness.shot(app, str(Path(shots) / f"shop_L{lv + 1}"))
        # Moocrates: a little way off where you start (Ethan: not right by the players; by the tree)
        f = c.friend
        near = min(math.hypot(f.x - c._spawn(lv, pid)[0], f.z - c._spawn(lv, pid)[2]) for pid in (0, 1, 2, 3))
        f.col.enabled = False
        free = not g.phys.blocked_at(f.x, f.z, 0.7)
        f.col.enabled = True
        check(f.visible and near > 7.0 and free, f"{tag}: Moocrates stands a way off where you start "
                                                 f"({near:.1f} m from the nearest cow), clear of the tree and props")
        sx, _, sz, syaw = c._spawn(lv, 0)
        g.player.teleport(sx, 0.0, sz, math.degrees(math.atan2(f.x - sx, f.z - sz)))
        harness.step(app, 10)
        harness.shot(app, str(Path(shots) / f"moocrates_L{lv + 1}"))
    c.leave()
    harness.step(app, 10)
    check(getattr(c, "mark", None) is None, "after leaving co-op: no step marker left in the story's world")
    print("SHOPSPOT " + ("OK" if not fails else f"FAILED ({len(fails)})"), flush=True)
    os._exit(0 if not fails else 1)


if __name__ == "__main__":
    main()
