"""The farm's small life in co-op and indoors, and the view from inside a bush.

    xvfb-run -a -s "-screen 0 1280x720x24" python -B tools/lifecheck.py [shots_dir]

Birds (breakowt/life.py):
  - co-op solo: walk your cow at a flock and it takes off; the other cow (the one you're not in) does the same;
    and a cow that only exists as network positions (as the online guest's or host's cow does on the other
    machine) does it too. They come back and settle again later. A rock's racket scatters them in co-op too.
  - the story still works as before (your cow scatters them)
Fireflies:
  - no firefly of ours is ever inside a roofed building (farmhouse and porch, barn, cowshed, tool shed, plant, hen
    house, doghouse), sampled over time: story at night, co-op's night levels, and none at all by day
  - the camera's motes: a dense test field (thousands of them) inside the cowshed, the farmhouse and on the porch
    at night shows no firefly at all; with the buildings left out of the shader it shows plenty (so this check
    would catch the old way)
Bush view (breakowt/bushview.py):
  - every vertex of every size of shrub lies inside the region its leaves are cut from
  - in a bush (small and big, standing and crouched, day and night, story and co-op): that bush's leaves are cut
    away, the leaf frame and the HIDDEN cue are up; step out and the leaves, the shader and the HUD are as before
  - crouched in long grass: HIDDEN without the leaf frame; standing in the open: neither
  - what this costs a frame (bird/firefly update in co-op, bush view), printed and capped
Exit code 0 when all pass.
"""
from __future__ import annotations

import math
import os
import sys
import tempfile
import time as _time
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

FPS = 30


def main():
    shots = Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="lifecheck_"))
    shots.mkdir(parents=True, exist_ok=True)
    os.environ["BREAKOWT_SAVE_DIR"] = tempfile.mkdtemp(prefix="lifecheck_")
    import harness
    from ursina import held_keys
    from breakowt import coop, life as L
    from breakowt import bushview as BV
    app, g = harness.boot(size=(1280, 720), fps=FPS)
    fails = []

    def check(ok, what):
        print(("ok   " if ok else "FAIL ") + what, flush=True)
        if not ok:
            fails.append(what)

    def run(secs):
        for _ in range(max(1, int(secs * FPS))):
            app.step()

    def shot(name):
        harness.shot(app, str(shots / name))

    rooms = [tuple(r) for r in g.world.ROOFED]
    from panda3d.core import Shader as PShader

    def is_cut(e):          # is this leaf batch drawn with the bush-cut shader?
        sh = e.getShader()
        return sh is not None and "u_bush_k" in sh.getText(PShader.ST_fragment)

    def indoors(x, z, pad=0.3):
        return any(a + pad < x < b - pad and c + pad < z < d - pad for (a, b, c, d) in rooms)

    # ------------------------------------------------------------------ shrub geometry vs the cut region
    from breakowt.engine.meshbuilder import MeshBuilder
    import random
    worst = 0.0
    for i in range(40):
        r = 1.0 + 0.35 * i / 39
        mb = MeshBuilder()
        fake = SimpleNamespace(mb=lambda name, mb=mb: mb,
                               phys=SimpleNamespace(add_circle=lambda *a, **k: None, add_zone=lambda *a, **k: None),
                               shrubs=[])
        type(g.world).shrub(fake, 0.0, 0.0, r, random.Random(i))
        for v in mb.v:
            for x, y, z in v:
                worst = max(worst, math.hypot(x, z) / (r * BV.CUT_R), y / (r * BV.TOP_K + BV.CUT_TOP))
    check(worst < 1.0, f"every shrub vertex (r 1.0 to 1.35) is inside its cut region (worst {worst:.2f} of it)")

    # ------------------------------------------------------------------ co-op set-up
    g.story.start(0)
    run(0.7)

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
        run(0.5)
        return c

    def face(p, x, z):
        p.yaw = math.degrees(math.atan2(x - p.x, z - p.z))
        p.pitch = 0.0

    def ready_flock(fl, cows_at):
        """Spawn flock fl with the cows where they are (22-70 m off), as it would on its own."""
        if fl.state != "gone":
            fl.despawn()
        fl.timer = 0.0
        for _ in range(FPS):
            app.step()
            if fl.state == "ground":
                return True
        return False

    def flock_at(x, z):
        return min(g.life.flocks, key=lambda f: math.hypot(f.x - x, f.z - z))

    c = start(0)
    p = g.player
    check(g.state == "coop" and not g.env.is_dark, "co-op level 1 is a day level")
    events = []
    real_event = g.event

    def rec_event(name, **kw):
        events.append(name)
        return real_event(name, **kw)
    g.event = rec_event

    # a: walk your own cow at a flock
    fl = flock_at(19, -26)
    o = c.core.other
    o["x"], o["z"] = fl.x - 45.0, fl.z + 20.0        # the other cow well out of it
    p.teleport(fl.x + 27.0, 0.0, fl.z, 0.0)
    run(0.2)
    check(ready_flock(fl, None), f"a flock settles at ({fl.x:.0f}, {fl.z:.0f}) in co-op")
    face(p, fl.x, fl.z)
    took = None
    held_keys["w"] = 1
    for i in range(14 * FPS):
        face(p, fl.x, fl.z)
        app.step()
        if fl.state == "flying":
            took = math.hypot(p.x - fl.x, p.z - fl.z)
            break
    held_keys["w"] = 0
    check(took is not None and took < 5.0 + fl.spread + 0.5,
          f"co-op: walking your cow up to the birds, they take off (at {took if took is None else round(took, 1)} m)")
    y0 = [b.ent.y for b in fl.birds]
    run(1.0)
    rose = fl.birds and min(b.ent.y - y for b, y in zip(fl.birds, y0)) > 1.0
    check(bool(rose), "and they fly up and away (every bird higher after a second)")
    p.teleport(fl.x + 40.0, 0.0, fl.z, 0.0)
    run(5.5)
    check(fl.state == "gone", "they're gone once they've flown off")
    fl.timer = 0.0
    run(0.5)
    check(fl.state == "ground", "and later a flock settles there again")
    if fl.state == "ground":
        shot("coop_birds_settled")

    # b: the other cow (solo co-op), you far off
    p.teleport(fl.x + 40.0, 0.0, fl.z + 10.0, 0.0)
    o["x"], o["y"], o["z"] = fl.x - 24.0, 0.0, fl.z
    run(0.3)
    ready_flock(fl, None)
    took = None
    for i in range(12 * FPS):
        o["x"] += 3.0 / FPS                # she walks over (as if you'd left her following)
        o["spd"] = 3.0
        app.step()
        if fl.state == "flying":
            took = math.hypot(o["x"] - fl.x, o["z"] - fl.z)
            break
    o["spd"] = 0.0
    check(took is not None and took < 5.0 + fl.spread + 0.5,
          f"co-op: the other cow walking up to the birds sends them off too (at {took if took is None else round(took, 1)} m)")

    # c: a cow that's only network positions (the online guest's cow on the host, or the host's on the guest)
    real_peers = c.core.peers
    net = {"x": fl.x - 24.0, "y": 0.0, "z": fl.z - 2.0, "yaw": 90.0, "spd": 3.0, "crouch": False, "gallop": False,
           "bell": False, "disguise": False, "day": coop.COOP_DAY, "moo": 0, "name": "Guest"}
    c.core.peers = lambda: {**real_peers(), 7: net}
    o["x"], o["z"] = fl.x - 60.0, fl.z + 30.0
    run(5.5)
    fl.timer = 0.0
    ready_flock(fl, None)
    took = None
    for i in range(12 * FPS):
        net["x"] += 3.0 / FPS
        app.step()
        r = c.remotes.get(7)
        if fl.state == "flying":
            took = math.hypot(r.x - fl.x, r.z - fl.z) if r else None
            break
    check(7 in c.remotes and took is not None and took < 5.0 + fl.spread + 1.0,
          f"co-op: an online player's cow (network positions only) walking up sends them off too "
          f"(at {took if took is None else round(took, 1)} m)")
    c.core.peers = real_peers
    run(0.3)

    # d: a racket scatters them in co-op, as in the story
    run(5.5)
    fl.timer = 0.0
    ready_flock(fl, None)
    g.noise((fl.x + 3.0, 0.0, fl.z), 16, "thrown", "rock")
    app.step()
    check(fl.state == "flying", "co-op: a rock landing beside the birds scatters them")
    check("flock" not in events, "co-op flocks don't count toward the story's Bird Brain Moo-dal")
    g.event = real_event

    # ------------------------------------------------------------------ cost per frame
    def time_calls(obj, name, frames):
        # the middle one of the calls: a call that another program cut into doesn't count. (Not thread_time: Windows counts
        # that in steps of 16 ms, so over 150 frames it could only say 0, 104, 208... us)
        fn = getattr(obj, name)
        took = []

        def timed(*a, **k):
            t0 = _time.perf_counter()
            try:
                return fn(*a, **k)
            finally:
                took.append(_time.perf_counter() - t0)
        setattr(obj, name, timed)
        run(frames / FPS)
        setattr(obj, name, fn)
        check(len(took) >= frames // 2, f"{name} was timed over {len(took)} frames")
        return sorted(took)[len(took) // 2] * 1e6

    p.teleport(fl.x + 30.0, 0.0, fl.z, 0.0)
    life_us = time_calls(g.life, "update", 150)
    bv_us = time_calls(g.life.bushview.driver, "update", 150)
    print(f"     cost in co-op: life.update {life_us:.0f} us/frame, bush view {bv_us:.0f} us/frame", flush=True)
    check(life_us < 600 and bv_us < 150, "the birds, fireflies and bush view cost well under a millisecond a frame")

    # ------------------------------------------------------------------ fireflies: co-op by day, then night
    check(not g.life.fireflies, "co-op by day: no fireflies")
    check(all(not indoors(b.pos[0], b.pos[2]) for b in g.life.butterflies), "and no butterfly inside a building")

    def watch_fireflies(secs, label):
        from ursina import camera, scene
        bad, n, seen, biggest = 0, 0, 0, 0.0
        for _ in range(int(secs * 4)):
            run(0.25)
            eye = camera.getPos(scene)
            for ff in g.life.fireflies:
                biggest = max(biggest, 0.055 * ff.ent.getSx() / max(0.05, (ff.ent.getPos() - eye).length()))
            for ff in g.life.fireflies:
                x, y, z = ff.ent.getPos()
                n += 1
                if indoors(x, z, 0.0):
                    bad += 1
            seen = max(seen, len(g.life.fireflies))
        check(seen > 0 and bad == 0, f"{label}: {seen} fireflies out, none ever inside a building ({n} samples)")
        check(biggest < 0.0105, f"{label}: no firefly's a big white ball in front of your eyes ({biggest * 800:.0f} px across "
                                "the middle of a 1600 px window, at most)")

    c = start(2)
    check(g.env.is_dark, "co-op level 3 is a night level")
    watch_fireflies(12, "co-op at night")
    night_us = time_calls(g.life, "update", 150)
    print(f"     cost in co-op at night, {len(g.life.fireflies)} fireflies out: life.update {night_us:.0f} us/frame", flush=True)
    check(night_us < 600, "and by night, with the fireflies out, it's still well under a millisecond a frame")
    shot("after_coop_night_cowshed")

    # the bush view in co-op (day and night)
    def bush_cases(prefix, night):
        shrubs = sorted(g.world.shrubs, key=lambda s: s[2])
        cases = [("small", shrubs[0]), ("big", shrubs[-1])]
        for tag, s in cases:
            x, z, r = s
            for crouch in (False, True):
                p.crouch_toggle = crouch
                p.teleport(x + 0.15, 0.0, z + 0.1, 30.0)
                p.pitch = 0.0
                run(0.7)
                st = g.life.bushview.state()
                bv = g.life.bushview
                leaf_ok = bool(bv.leaf_ents) and all(is_cut(e) for e in bv.leaf_ents)
                check(st["cut"] == s and st["k"] > 0.99 and st["frame"] > 0.95 and st["cue"] > 0.95 and leaf_ok,
                      f"{prefix} in the {tag} bush ({'crouched' if crouch else 'standing'}, "
                      f"{'night' if night else 'day'}): its leaves cut away, leaf frame and HIDDEN up"
                      + ("" if leaf_ok and st["cut"] == s else f" {st} leaf_ok={leaf_ok}"))
                shot(f"after_{prefix}_bush_{tag}_{'crouch' if crouch else 'stand'}_{'night' if night else 'day'}")
            p.crouch_toggle = False
            p.teleport(x + r * 4.5, 0.0, z, 0.0)
            run(1.0)
            st = g.life.bushview.state()
            restored = all(not is_cut(e) and e.getShader() is not None for e in g.life.bushview.leaf_ents)
            check(st["cut"] is None and st["frame"] == 0 and restored and (st["cue"] == 0) == (not st["hidden"]),
                  f"{prefix} out of the {tag} bush: its leaves back, the leaf shader as it was, no frame")

    bush_cases("coop", True)
    c = start(0)
    bush_cases("coop", False)
    # long grass, crouched: hidden without the leaf frame; standing in the open: neither
    zn = next(zn for zn in g.phys.zones if zn.name == "hide" and zn.data.get("kind") == "grass")
    gx, gz = (zn.x0 + zn.x1) / 2, (zn.z0 + zn.z1) / 2
    p.crouch_toggle = True
    p.teleport(gx, 0.0, gz, 0.0)
    run(0.8)
    st = g.life.bushview.state()
    check(st["cue"] > 0.95 and st["frame"] == 0, "co-op: crouched in the long grass, HIDDEN shows (no leaf frame)")
    p.crouch_toggle = False
    run(0.8)
    st = g.life.bushview.state()
    check(st["cue"] == 0 and st["frame"] == 0, "standing up in it: no HIDDEN")
    c.leave()
    run(2.0)

    # ------------------------------------------------------------------ the story
    def story_ready(day=1, limit=5000):
        g.story.new_game(day)
        ui = g.ui
        for i in range(limit):
            if i > 90 and g.state == "play" and g.controls_enabled() and not g.busy and not g.in_dialogue \
                    and ui.card_alpha < 0.01:
                break
            if g.in_dialogue:
                if ui.choice_root.enabled and ui.choice_items and ui.choice_result is None:
                    ui.choice_result = 0
                elif ui.dlg_page_revealed():
                    g.input("space")
                else:
                    ui.dlg_complete()
            if g.cutscene and not g.in_dialogue:
                g._advance = True
            app.step()
        run(0.3)

    story_ready(1)
    check(g.state == "play", "story day 1 started")
    g.farmer.set_visible(False)
    g.farmer.state = "disabled"
    p = g.player
    fl = flock_at(-36, -42)
    p.teleport(fl.x, 0.0, fl.z + 26.0, 0.0)        # up the pasture from the cowshed end (no fence in the way)
    run(0.2)
    ready_flock(fl, None)
    took = None
    for i in range(12 * FPS):
        p.teleport(p.x, 0.0, p.z - 3.0 / FPS)
        app.step()
        if fl.state == "flying":
            took = math.hypot(p.x - fl.x, p.z - fl.z)
            break
    check(took is not None and took < 5.0 + fl.spread + 0.5, f"story: your cow still sends the birds off ({took})")
    bush_cases("story", False)
    g.env.set_preset("night")
    run(1.0)
    watch_fireflies(12, "story at night")
    bush_cases("story", True)

    # ------------------------------------------------------------------ the camera's motes, dense, indoors at night
    from breakowt.engine import motes as M
    from ursina import camera
    import numpy as np
    from PIL import Image
    real_n = M.N_MOTES
    M.N_MOTES = 24000
    dense = M.Motes(g.env.render)
    M.N_MOTES = real_n
    dense.np.hide()             # nothing to draw it with till its first update (as the game's own motes)
    from breakowt.engine.shading import no_shadow
    no_shadow(dense.np)         # ...and, like them, kept out of the sun's shadow pass
    if g.env.motes is not None:
        g.env.motes.np.hide()

    def firefly_px(pos, look, with_rooms):
        dense.set_rooms(rooms if with_rooms else [])
        p.teleport(pos[0], pos[1], pos[2], 0.0)
        p.look_at_point(look)
        run(0.3)
        cam = camera.getPos(g.env.render)
        total = 0
        for k in range(3):
            dense.np.hide()
            harness.step(app, 1)
            a = harness.shot(app, str(shots / "_dense_off"))
            dense.update(cam, camera.right, camera.up, g.env.state, indoors=False)
            harness.step(app, 1)
            b = harness.shot(app, str(shots / "_dense_on"))
            ia = np.asarray(Image.open(a).convert("RGB")).astype(int)
            ib = np.asarray(Image.open(b).convert("RGB")).astype(int)
            total += int(((ib[..., 1] - ia[..., 1]) > 18).sum())
            run(0.2)
        dense.np.hide()
        return total

    spots = [("cowshed", (-56.0, 0.0, -4.0), (-65.5, 1.2, -4.0)),
             ("farmhouse", (54.0, 0.3, 40.0), (44.5, 1.5, 40.0)),
             ("porch", (56.0, 0.3, 27.5), (56.0, 1.5, 31.0))]
    for name, pos, look in spots:
        n_in = firefly_px(pos, look, True)
        n_old = firefly_px(pos, look, False)
        check(n_in < 40 and n_old > 400, f"camera motes at night, {name}: {n_in} firefly pixels inside "
                                         f"(without the buildings in the shader: {n_old})")
    for f in ("_dense_off.png", "_dense_on.png"):
        try:
            (shots / f).unlink()
        except OSError:
            pass
    dense.np.removeNode()
    if g.env.motes is not None:
        g.env.motes.np.show()
    # screenshots inside at night, as you'd see them
    for name, pos, look in [("farmhouse", (54.0, 0.3, 40.0), (46.0, 1.4, 44.0)),
                            ("cowshed", (-50.0, 0.0, -4.0), (-62.0, 1.0, -8.0))]:
        p.teleport(*pos, 0.0)
        p.look_at_point(look)
        run(1.0)
        shot(f"after_story_night_{name}")

    print(f"\n{len(fails)} failed" if fails else "\nall passed", flush=True)
    for f in fails:
        print("  -", f)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
