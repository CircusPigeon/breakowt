"""Checks for the performance pass: each speed-up still does exactly what the code it replaced did.

    xvfb-run -a -s "-screen 0 1280x720x24" python tools/perfunits.py [SHOT_DIR]

- fastloop (engine/fastloop.py): the update task is ours; entities with update() run every frame, once; ignored,
  disabled, disabled-parent and destroyed ones don't; one made during another's update runs that same frame.
- enabled: a no-change `enabled = x` doesn't touch the node (no re-stash); real changes stash and unstash as
  before, on_enable/on_disable still fire; a disabled entity someone reparented (unstashing it) is put back away.
- live shader inputs (engine/shading.py): the scene-wide inputs change every frame without changing render's state,
  RenderState churn stays low, and what the shader reads follows the time of day.
- zones by name (engine/physics.py): in_zone/zone/zones_named agree with a plain scan, and see zones added later.
- postfx split (engine/postfx.py): drawn below the window's size the pass splits in two, the picture matches the
  one-pass picture of the same frame, and at full size there's one pass as before.
"""
from __future__ import annotations

import os
import random
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

fails = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        fails.append(what)


def main():
    shots = Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="perfunits_"))
    shots.mkdir(parents=True, exist_ok=True)
    os.environ["BREAKOWT_SAVE_DIR"] = tempfile.mkdtemp(prefix="perfunits_save_")
    import harness
    from ursina import Entity, destroy, scene
    from breakowt.engine import fastloop
    import perfcheck
    app, g = harness.boot(size=(1280, 720), fps=30)
    perfcheck.setup(app, g, "coop1")        # a co-op level, Chuck about: a real frame's worth of entities
    g.apply_quality("low")
    harness.step(app, 50)                   # past the game's first sweep that flags the static meshes

    # ------------------------------------------------------------------ fastloop
    t = app.taskMgr.getTasksNamed("update")
    check(len(t) == 1 and t[0].getFunction() is fastloop._update, "Ursina's update task is the fast one")
    log = []

    class Ticker(Entity):
        def __init__(self, tag, **kw):
            super().__init__(**kw)
            self.tag = tag

        def update(self):
            log.append(self.tag)

    a = Ticker("a")
    b = Ticker("b")
    off = Ticker("off")
    off.enabled = False
    ign = Ticker("ign")
    ign.ignore = True
    holder = Entity()
    kid = Ticker("kid", parent=holder)
    holder.enabled = False
    gone = Ticker("gone")
    destroy(gone)
    made = []

    class Maker(Entity):
        def update(self):
            if not made:
                made.append(Ticker("new"))
    mk = Maker()
    log.clear()
    app.step()
    check(log.count("a") == 1 and log.count("b") == 1, f"entities with update() run once a frame ({log})")
    check("off" not in log and "ign" not in log and "kid" not in log and "gone" not in log,
          "disabled, ignored, under-a-disabled-parent and destroyed entities don't run")
    check("new" in log, "an entity made during another's update runs that same frame, as in Ursina")
    holder.enabled = True
    log.clear()
    app.step()
    check("kid" in log and log.count("new") == 1, "re-enabled parent: its child runs again; the new one once")
    a.ignore = True
    log.clear()
    harness.step(app, 3)
    check("a" not in log and log.count("b") == 3, "an entity flagged ignore later stops running")
    n_live = len(fastloop.live_entities())
    check(n_live < len(scene.entities) / 4,
          f"the loop visits {n_live} of {len(scene.entities)} entities (the static meshes are skipped)")
    for e in (a, b, off, ign, holder, mk, *made):
        destroy(e)
    harness.step(app, 2)

    # ------------------------------------------------------------------ enabled
    parent = Entity()
    e1, e2, e3 = Entity(parent=parent, model="cube"), Entity(parent=parent, model="cube"), Entity(parent=parent)
    order = lambda: [parent.node().getChild(i) for i in range(parent.node().getNumChildren())]
    before = order()
    e1.enabled = True           # nothing changes: e1 stays first (Ursina's unstash used to move it to the end)
    check(order() == before, "a no-change `enabled = True` leaves the node where it is")
    e2.enabled = False
    check(e2.isStashed() and not e2.enabled, "disabling stashes the node")
    e2.enabled = False
    check(e2.isStashed(), "disabling again: still stashed")
    e2.enabled = True
    check(not e2.isStashed() and e2.enabled, "enabling unstashes it")
    fired = []
    e3.on_disable = lambda: fired.append("off")
    e3.on_enable = lambda: fired.append("on")
    e3.enabled = False
    e3.enabled = False
    e3.enabled = True
    e3.enabled = True
    check(fired == ["off", "on"], f"on_disable / on_enable fire once per real change ({fired})")
    e1.enabled = False
    e1.reparent_to(parent)      # Panda unstashes a node it reparents: Ursina's next `enabled = False` re-stashed it
    e1.enabled = False
    check(e1.isStashed(), "a disabled entity that got unstashed behind Ursina's back is stashed again")
    destroy(parent)

    # ------------------------------------------------------------------ opaque things drawn once
    from panda3d.core import TransparencyAttrib
    from breakowt.engine import opaque
    from ursina import camera, color as ucolor
    M_DUAL, M_NONE = TransparencyAttrib.M_dual, TransparencyAttrib.M_none
    world = [e for e in scene.entities if e.getTop() == app.render and getattr(e, "_model", None) is not None
             and not e._model.isEmpty()]
    n_opq = sum(1 for e in world if e._model.getTransparency() == M_NONE)
    check(n_opq > 300, f"the farm's opaque meshes are drawn in one pass: {n_opq} of {len(world)} world models")
    glassy = [e for e in world if getattr(e, "_color", None) is not None and e._color[3] < 1.0]
    check(glassy and all(e._model.getTransparency() != M_NONE for e in glassy),
          f"everything with a see-through colour keeps its blending ({len(glassy)})")

    def tex(alpha):
        from PIL import Image as PImage
        from ursina import Texture as UTexture
        return UTexture(PImage.new("RGBA", (4, 4), (128, 150, 180, int(round(alpha * 255)))))
    solid = Entity(model="cube", texture=tex(1.0))
    cutout = Entity(model="cube", texture=tex(0.5))
    faded = Entity(model="cube", color=ucolor.rgba(1, 1, 1, 0.5))
    chosen = Entity(model="cube")
    chosen.setTransparency(TransparencyAttrib.M_alpha)
    hud = Entity(parent=camera.ui, model="quad")
    harness.step(app, 3)
    check(solid._model.getTransparency() == M_NONE, "a new opaque entity goes to one pass")
    check(cutout._model.getTransparency() == M_DUAL, "a texture with see-through texels keeps M_dual")
    check(faded._model.getTransparency() == M_DUAL, "a see-through colour keeps M_dual")
    check(chosen._model.getTransparency() == M_DUAL, "an entity the game set a transparency on is left alone")
    check(hud._model.getTransparency() == M_DUAL, "the UI is left alone")
    solid.color = ucolor.rgba(1, 1, 1, 0.4)
    check(solid._model.getTransparency() == M_DUAL, "given a see-through colour later: back to M_dual (it fades)")
    solid2 = Entity(model="cube")
    harness.step(app, 2)
    solid2.texture = tex(0.5)
    check(solid2._model.getTransparency() == M_DUAL, "given a new texture later: back to M_dual")
    for e in (solid, cutout, faded, chosen, hud, solid2):
        destroy(e)
    fars = [h.far_np for h in g.herd if getattr(h, "far_np", None) is not None]
    for h in g.herd[:3]:
        if getattr(h, "far_np", None) is None:
            from breakowt.npc import _merged_copy
            h.far_np = _merged_copy(h.model)
            h.far_np.hide()
            fars.append(h.far_np)
    check(fars and all(f.getTransparency() == M_NONE for f in fars), "far-off herd cows: one pass too")

    # ------------------------------------------------------------------ HUD text
    from breakowt import ui as ui_mod
    t = ui_mod.txt(g.ui.root, "Level 1 of 4  0:02", 0, 0)
    nodes = list(t.text_nodes)
    t.text = "Level 1 of 4  0:02"
    check(t.text_nodes == nodes and len(nodes) > 0, "setting a HUD text to what it already says rebuilds nothing")
    t.text = "Level 1 of 4  0:03"
    check(t.text_nodes != nodes and t.text == "Level 1 of 4  0:03", "new words are drawn")
    nodes = list(t.text_nodes)
    t.origin = (0, 0)           # Ursina re-renders the text itself after a change like this one
    check(t.text_nodes != nodes and t.text == "Level 1 of 4  0:03", "Ursina's own re-render after an origin change")
    nodes = list(t.text_nodes)
    t.text = "Level 1 of 4  0:03"
    check(t.text_nodes == nodes, "and after that, the same words again are free again")
    w = ui_mod.txt(g.ui.root, "", 0, 0, wrap=10)
    w.text = "one two three four five six"
    nodes = list(w.text_nodes)
    w.text = "one two three four five six"
    check(w.text_nodes == nodes and "\n" in w.text, "a wrapped text set to the same words: still wrapped, not rebuilt")
    w._wrap_chars = 40
    w.text = "one two three four five six"
    check("\n" not in w.text, "a new wrap width re-wraps the same words")
    t.text = ""
    check(not t.text_nodes, "emptied")
    destroy(t)
    destroy(w)

    # ------------------------------------------------------------------ live shader inputs
    from panda3d.core import RenderState
    env = g.env
    harness.step(app, 3)
    st0 = app.render.getState()
    t0 = env.live.arrays["u_time"][0]
    harness.step(app, 5)
    check(app.render.getState() == st0, "render's state stays the same from frame to frame")
    check(abs(env.live.arrays["u_time"][0] - env.time) < 1e-4 and env.live.arrays["u_time"][0] > t0,
          "u_time follows the clock without a new state")
    RenderState.garbageCollect()
    freed = 0
    for _ in range(10):
        app.step()
        freed += RenderState.garbageCollect()
    check(freed / 10 < 120, f"render states thrown away per frame: {freed / 10:.0f} (was ~300)")
    env.set_preset("night")
    app.step()
    sky = env.live.arrays["u_sky_top"][0]
    from breakowt.engine.shading import PRESETS
    want = PRESETS["night"]["sky_top"]
    check(all(abs(sky[i] - want[i]) < 1e-4 for i in range(3)), "the shader's sky colour follows the preset")
    env.set_preset("morning")
    app.step()

    # ------------------------------------------------------------------ zones by name
    from breakowt.engine.physics import Physics
    ph = Physics()
    rnd = random.Random(4)
    for i in range(300):
        x, z = rnd.uniform(-80, 80), rnd.uniform(-80, 80)
        ph.add_zone(rnd.choice(("hide", "house", "shed", "pasture")), x, x + rnd.uniform(1, 9), z, z + rnd.uniform(1, 9))
    plain = lambda name, x, z: any(zn.name == name and zn.contains(x, z) for zn in ph.zones)
    same = all(ph.in_zone(n, x, z) == plain(n, x, z) for n in ("hide", "house", "nope")
               for x, z in ((rnd.uniform(-80, 90), rnd.uniform(-80, 90)) for _ in range(300)))
    check(same, "in_zone agrees with a scan of every zone")
    ph.add_zone("later", 0, 1, 0, 1)
    check(ph.in_zone("later", 0.5, 0.5) and ph.zone("later") is ph.zones[-1], "a zone added later is found")
    check([zn for zn in ph.zones if zn.name == "hide"] == list(ph.zones_named("hide")), "zones_named keeps the order")
    ph.zones[-1].enabled = False
    check(not ph.in_zone("later", 0.5, 0.5), "a switched-off zone isn't counted")
    def plain_hidden():
        q = g.player
        grass = False
        for zn in g.phys.zones:
            if zn.name == "hide" and zn.contains(q.x, q.z, q.y):
                if zn.data.get("kind") in ("hay", "shrub"):
                    return True
                grass = True
        return grass and q.crouching
    hides = g.phys.zones_named("hide")
    agree = []
    for zn in list(hides)[:: max(1, len(hides) // 12)] + [None]:
        if zn is None:
            g.player.teleport(-70.0, 0.0, 70.0, 0.0)
        else:
            g.player.teleport((zn.x0 + zn.x1) / 2, 0.0, (zn.z0 + zn.z1) / 2, 0.0)
        agree.append(g.player_hidden() == plain_hidden())
    check(len(hides) > 10 and all(agree), f"the game's hiding check agrees with a scan ({len(hides)} hide zones)")

    # ------------------------------------------------------------------ path finding: nearest nav node
    import math as _m
    import time as _t
    w = g.world

    def old_nearest(p, y_hint=None):        # the scan it replaced, kept here as the reference
        best, bd = None, 1e9
        for i, nd in enumerate(w.nav_nodes):
            if y_hint is not None and abs(nd[1] - y_hint) > 1.5:
                continue
            d = _m.dist((p[0], p[2]), (nd[0], nd[2]))
            if d < bd and (d < 3 or w._segment_clear((p[0], nd[1], p[2]), nd)):
                best, bd = i, d
        if best is None:
            for i, nd in enumerate(w.nav_nodes):
                d = _m.dist((p[0], p[2]), (nd[0], nd[2])) + abs(nd[1] - (y_hint or 0)) * 10
                if d < bd:
                    best, bd = i, d
        return best
    rnd = random.Random(11)
    pts = [(rnd.uniform(-75, 80), rnd.choice((0.0, 0.0, 0.0, 3.2)), rnd.uniform(-75, 80)) for _ in range(150)]
    t0 = _t.perf_counter()
    want = [old_nearest(q, q[1]) for q in pts]
    t1 = _t.perf_counter()
    got = [w.nearest_node(q, q[1]) for q in pts]
    t2 = _t.perf_counter()
    check(got == want, f"nearest_node gives the same node as the old scan at {len(pts)} spots")
    check((t2 - t1) < (t1 - t0) * 0.5,
          f"and faster: {(t2 - t1) / len(pts) * 1000:.2f} ms a call, was {(t1 - t0) / len(pts) * 1000:.2f} ms")

    # ------------------------------------------------------------------ postfx split
    pf = g.postfx
    if pf is None:
        print("no post-processing on this machine: postfx checks skipped", flush=True)
    else:
        import numpy as np
        from PIL import Image
        from breakowt.engine.boot import screenshot
        from breakowt.engine.postfx import PostFX
        harness.step(app, 2)
        g.apply_quality("high")
        check(not pf.split, "full size (High): one pass, as before")
        g.apply_quality("low")
        check(not pf.split, "Low in a 720-line window: full size, one pass")
        from ursina import camera
        from breakowt.game import aim_camera
        g.cam_detach()
        camera.position = (10.0, 3.0, -10.0)
        aim_camera((30.0, 2.0, 20.0))
        pics = {}
        for name, split_below in (("split", PostFX.SPLIT_BELOW), ("onepass", 0.0)):
            PostFX.SPLIT_BELOW = split_below
            pf.apply(0.5, msaa=0, fxaa=True)
            check(pf.split == (name == "split"), f"drawn at half size, SPLIT_BELOW={split_below}: split={pf.split}")
            # no app.step(): the world stands still, only the picture is drawn again (twice: a new buffer
            # starts drawing on the frame after it's made)
            screenshot(str(shots / f"postfx_{name}.png"))
            screenshot(str(shots / f"postfx_{name}.png"))
            pics[name] = np.asarray(Image.open(shots / f"postfx_{name}.png").convert("RGB"), dtype=np.int16)
        PostFX.SPLIT_BELOW = 0.8
        d = np.abs(pics["split"] - pics["onepass"]).max(axis=2)
        frac = float((d > 24).mean())
        mean = float(np.abs(pics["split"] - pics["onepass"]).mean())
        check(frac < 0.02 and mean < 2.0,
              f"split picture matches the one-pass picture ({frac * 100:.2f}% of pixels off by >24, mean {mean:.2f})")
        g.cam_attach()
        g.apply_quality("low")

    print("PERFUNITS", "OK" if not fails else f"FAILED {len(fails)}", flush=True)
    os._exit(1 if fails else 0)


if __name__ == "__main__":
    main()
