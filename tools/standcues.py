"""Stand-here cues, crouch per cow, the hay by the shed button, and how far off Chuck hears things.

    xvfb-run -a python tools/standcues.py [shots_dir]

Single player (both cows), every level:
  - crouch: crouch one cow, Tab to the other: the one you left stays crouched (to Chuck too, and it's drawn
    crouched), the one you're in is however you left it; Tab back and you're crouched again
  - every spot a cow has to stand on shows a line saying what it's doing while you're on it (screenshot of each)
  - stepping off the shed button, the breaker and the level 4 push bar says what that undid, and only when it did
  - level 1: a cow on the shed button is out of sight from almost all of Chuck's round past the shed, and he walks
    that round for two minutes without noticing her
  - the squeaky chicken is heard from across the farm and he runs to it; a rock only close by
Exit code 0 when all pass.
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
    shots = Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="standcues_"))
    shots.mkdir(parents=True, exist_ok=True)
    os.environ["BREAKOWT_SAVE_DIR"] = tempfile.mkdtemp(prefix="standcues_")
    import harness
    from breakowt import coop
    app, g = harness.boot(size=(1280, 720), fps=30)
    g.story.start(0)
    harness.step(app, 20)
    fails = []
    toasts = []
    real_toast = g.ui.toast

    def toast(text, *a, **k):
        toasts.append(text)
        return real_toast(text, *a, **k)
    g.ui.toast = toast

    def check(ok, what):
        print(("ok   " if ok else "FAIL ") + what, flush=True)
        if not ok:
            fails.append(what)

    def run(secs):
        for _ in range(max(1, int(secs * 30))):
            app.step()

    def shot(name):
        harness.shot(app, str(shots / name))

    def start(lv):
        if g.coop is not None:
            g.coop.leave()
            run(2.0)
        coop.begin(g, "solo", level=lv)
        for _ in range(4000):
            app.step()
            c = g.coop
            if c is not None and c.gs.get("ph") == "play" and g.ui.card_alpha < 0.01:
                break
        c = g.coop
        c.chuck.set_on(False)
        run(1.0)
        return c

    def stand(c, x, z, look=None):
        p = g.player
        p.crouch_toggle = False
        p.teleport(x, 0.0, z, 0.0)
        if look is not None:
            p.look_at_point(look)
        run(0.8)
        return c.stand_text.text if c.stand_text is not None and c.stand_text.enabled else ""

    # ---- crouch stays with each cow
    c = start(0)
    p = g.player
    p.crouch_toggle = True
    run(0.5)
    g.input("tab")
    run(0.5)
    o = c.core.other
    check(not p.crouch_toggle and bool(o.get("crouch")), "Tab: the cow you left stays crouched, the one you're in isn't")
    r = next(iter(c.remotes.values()), None)
    run(1.0)
    check(r is not None and r.model.crouch > 0.9, "and the crouched cow you left is drawn crouched")
    players = c._players(c.core.peers())
    check(any(v.get("crouch") for k, v in players.items() if k != c.my_id()),
          "and Chuck sees her as crouched")
    if r is not None:
        rx, rz = r.x, r.z
        g.player.teleport(rx + 3.2, 0.0, rz + 0.6, 0.0)
        g.player.look_at_point((rx, 0.7, rz))
        run(0.5)
        shot("crouch_other_cow")
    g.input("tab")
    run(0.5)
    check(p.crouch_toggle and not c.core.other.get("crouch"), "Tab back: crouched again, the other one standing")
    p.crouch_toggle = False

    # ---- level 1 cues
    t = stand(c, *coop.CS_BAR)
    check("bar" in t and "bolt" in t, f"cowshed bar: {t!r}")
    shot("cue_L1_bar")
    c.st["cs"] = 1
    run(0.5)
    t = stand(c, *coop.L1_LATCHES[0])
    check("hook" in t.lower(), f"gate hook: {t!r}")
    shot("cue_L1_hook")
    c.st["gate"], c.st["stage"] = 1, 2
    run(0.5)
    sx, sz = coop.L1_SHED_PLATE
    door = (-4.0, 1.2, -22.0)
    t = stand(c, sx, sz, look=door)
    run(0.6)
    t = c.stand_text.text if c.stand_text.enabled else ""
    check(bool(c.gs.get("dr")) and "shed door" in t.lower(), f"shed button: door open, {t!r}")
    shot("cue_L1_shed_button")
    toasts.clear()
    g.player.teleport(sx + 2.6, 0.0, sz - 2.5, 0.0)
    g.player.look_at_point(door)
    run(1.5)
    check(not c.gs.get("dr") and "The shed door swung shut." in toasts, f"stepping off the button: {toasts}")
    shot("cue_L1_shed_button_off")
    t = stand(c, coop.L1_BREAKER[0], coop.L1_BREAKER[1] + 1.4)
    check("power" in t.lower(), f"breaker: {t!r}")
    shot("cue_L1_breaker")
    toasts.clear()
    g.player.teleport(coop.L1_BREAKER[0] + 3.0, 0.0, coop.L1_BREAKER[1] + 4.0, 0.0)
    run(coop.L1_LIVE_LAG + 1.0)
    check("The fence is live again." in toasts, f"stepping off the breaker: {toasts}")
    toasts.clear()
    g.player.teleport(-40.0, 0.0, -50.0, 0.0)
    run(1.5)
    check(not toasts, f"walking about elsewhere says nothing ({toasts})")
    t = stand(c, *coop.L1_CUT)
    check("live" in t.lower() or "cutting" in t.lower(), f"the cut: {t!r}")
    shot("cue_L1_cut")

    # ---- the hay by the shed button: out of sight from his shed round, and he doesn't notice her in 2 minutes
    ch = c.chuck
    pts = [q[:2] for q in coop.L1_ROUTE_SHED]
    seen = total = 0
    for a, b in zip(pts, pts[1:] + pts[:1]):
        n = max(1, int(math.dist(a, b) / 0.5))
        yaw = math.degrees(math.atan2(b[0] - a[0], b[1] - a[1]))
        for k in range(n):
            ch.place(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n, yaw)
            v, _ = ch.sees({"x": sx, "z": sz, "y": 0.0, "crouch": False})
            seen += v > 0
            total += 1
    check(seen <= total * 0.03,
          f"from his round past the shed, the button's out of sight ({seen}/{total} spots see it)")
    c.st["stage"] = 2
    ch.set_on(True)
    ch.start_patrol(coop.L1_ROUTE_SHED, False)
    g.player.teleport(sx, 0.0, sz, 90.0)
    caught0 = sum(c.caught.values()) if hasattr(c, "caught") else 0
    worst = 0.0
    for _ in range(30 * 120):
        app.step()
        worst = max(worst, ch.susp.get(c.my_id(), 0.0))
    caught1 = sum(c.caught.values()) if hasattr(c, "caught") else 0
    check(caught1 == caught0 and worst < coop.NOTICE_AT,
          f"two minutes on the button while he walks past the shed: not noticed (worst {worst:.2f})")
    g.player.teleport(4.0, 0.0, -31.0, 0.0)
    g.player.look_at_point((sx, 1.0, sz))
    run(0.3)
    shot("shed_hay_from_his_round")
    # where a cow on the button sees from
    g.player.teleport(sx, 0.0, sz, 60.0)
    run(0.3)
    shot("shed_hay_from_the_button")

    # ---- how far off he hears things
    ch.start_patrol(coop.L1_ROUTE_SHED, False)
    ch.place(3.0, -20.0, 0.0)
    run(0.3)
    far = (60.0, 0.0, -60.0)          # across the farm, past the hen house
    d = math.hypot(far[0] - ch.x, far[2] - ch.z)
    c.on_noise(far, 22, "thrown", item="rubber_chicken")
    run(0.1)
    check(ch.mode == "investigate" and ch.walk_speed > 3.5,
          f"the squeaky chicken {d:.0f} m off: he runs to it ({ch.mode}, {ch.walk_speed} m/s)")
    ch.start_patrol(coop.L1_ROUTE_SHED, False)
    ch.place(3.0, -20.0, 0.0)
    run(0.3)
    c.on_noise((3.0, 0.0, -50.0), 24, "thrown", item="rock")
    run(0.1)
    check(ch.mode != "investigate", f"a rock 30 m off: he doesn't hear it ({ch.mode})")
    c.on_noise((3.0, 0.0, -31.0), 24, "thrown", item="rock")
    run(0.1)
    check(ch.mode == "investigate" and ch.walk_speed < 3.5, f"a rock 11 m off: he walks over ({ch.mode})")

    # ---- level 2
    c = start(1)
    t = stand(c, *coop.L2_PUSH)
    check("both" in t, f"trough, alone: {t!r}")
    shot("cue_L2_trough")
    t = stand(c, *coop.L2_BRACE)
    check("brace" in t.lower(), f"brace: {t!r}")
    shot("cue_L2_brace")

    # ---- level 3
    c = start(2)
    t = stand(c, *coop.L3_BOOST)
    check("bracing" in t.lower(), f"the leg-up spot by the water butt: {t!r}")
    shot("cue_L3_boost")
    t = stand(c, *coop.L3_FUSE)
    check("fuse" in t.lower(), f"fuse box: {t!r}")
    shot("cue_L3_fuse")
    t = stand(c, coop.L3_LEVER[0] - 1.6, coop.L3_LEVER[1], look=(coop.L3_LEVER[0], 1.0, coop.L3_LEVER[1]))
    check("lever" in t.lower(), f"gate lever: {t!r}")
    shot("cue_L3_lever")

    # ---- level 4
    c = start(3)
    t = stand(c, *coop.L4_PUSH)
    check("back door" in t.lower() and bool(c.gs.get("bk")), f"push bar: {t!r}")
    shot("cue_L4_push_bar")
    toasts.clear()
    g.player.teleport(coop.L4_PUSH[0] - 3.0, 0.0, coop.L4_PUSH[1], 0.0)
    run(1.5)
    check("The back door swung shut." in toasts, f"stepping off the push bar: {toasts}")
    t = stand(c, *coop.L4_WEDGE)
    check("door" in t.lower(), f"wedge, door shut: {t!r}")
    shot("cue_L4_wedge")
    c.leave()
    run(1.0)
    check(getattr(c, "stand_text", None) is None, "leaving co-op takes the line away")
    print("STANDCUES", "OK" if not fails else f"FAILED {len(fails)}", "screenshots in", shots, flush=True)
    os._exit(1 if fails else 0)


if __name__ == "__main__":
    main()
