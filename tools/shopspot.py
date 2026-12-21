"""Epicowrus in co-op: in his hay bale hideout at the west end of the pasture, where he is in the story (Ethan:
"put him in the spot with the bales where he is in single player"), on every level; E opens his shop from the open
side of the hideout; no step marker left behind after leaving co-op.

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
    from breakowt import coop
    app, g = harness.boot(size=(1280, 720), fps=30)
    fails = []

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
