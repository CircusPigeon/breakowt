"""Moving-parts check: nothing that sits on a door or gate is left floating when it swings open.

    xvfb-run -a python tools/movecheck.py

For every door and gate in the story world, and the co-op levels' own doors, it closes the leaf, finds every
small part whose middle sits on the closed leaf but isn't a child of it (a handle, hinge, latch, bolt, padlock,
sign), opens the leaf, and fails if any of those parts is no longer on the leaf. A part on the frame or the wall
next to the leaf is fine; a part in mid-air where the leaf used to be isn't.

Limit: parts baked into one big mesh with other things (bigger than the leaf itself) aren't looked at one by one.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))


def main():
    os.environ["BREAKOWT_SAVE_DIR"] = tempfile.mkdtemp(prefix="move_save_")
    import harness
    from ursina import scene
    app, g = harness.boot(size=(960, 540), fps=30)
    g.story.start(0)
    harness.step(app, 20)
    problems = []

    def small_parts(skip, size):
        out = []
        paths = scene.findAllMatches("**/+GeomNode")
        for i in range(paths.getNumPaths()):
            p = paths[i]
            if p.isHidden() or any(p == s or s.isAncestorOf(p) for s in skip):
                continue
            b = p.getTightBounds(scene)
            if not b:
                continue
            lo, hi = b
            if max(hi.x - lo.x, hi.y - lo.y, hi.z - lo.z) <= size * 0.8:
                out.append(p)
        return out

    def middle(p):
        lo, hi = p.getTightBounds(scene)
        return (lo + hi) * 0.5

    def on(c, box, pad=0.12):
        lo, hi = box
        return all(lo[k] - pad <= c[k] <= hi[k] + pad for k in range(3))

    def check(name, leaf, close, open_):
        close()
        harness.step(app, 3)
        box = leaf.getTightBounds(scene)
        size = max(box[1][k] - box[0][k] for k in range(3))
        near = [p for p in small_parts([leaf], size) if on(middle(p), box)]
        open_()
        harness.step(app, 40)
        box2 = leaf.getTightBounds(scene)
        shown = scene.findAllMatches("**/+GeomNode")      # a part taken away when it opens isn't left behind
        shown = {shown[i] for i in range(shown.getNumPaths()) if not shown[i].isHidden()}
        left = [p for p in near if p in shown and not on(middle(p), box2)]
        close()
        harness.step(app, 40)
        if left:
            problems.append(name)
            where = "; ".join(f"({middle(p).x:.1f}, {middle(p).y:.1f}, {middle(p).z:.1f})" for p in left)
            print(f"FAIL {name}: {len(left)} part(s) stay put when it opens: {where}", flush=True)
        else:
            print(f"ok   {name} ({len(near)} part(s) on the closed leaf)", flush=True)

    w = g.world

    def door(d, chain=False):
        def close():
            d.set_open(False, instant=True)
            d.pivot.rotation_y = 0
            if chain:
                w.chain.enabled = True      # the story chains the main gate whenever it's shut
        def open_():
            d.set_open(True, instant=True)
            if chain:
                w.chain.enabled = False     # ... and takes the chain off whenever it opens
        return close, open_

    for key, d in w.doors.items():
        check("door " + key, d.pivot, *door(d, chain=key.startswith("main_")))

    from breakowt import coop
    coop.begin(g, "solo")
    harness.step(app, 120)
    c = g.coop
    for lv in range(len(coop.LEVELS)):
        c._host_level(lv, "intro")
        harness.step(app, 60)
        if lv == 0:
            for i, leaf in enumerate(c.cshed["leaves"]):
                a = (100.0, -100.0)[i]

                def cl(leaf=leaf):
                    c.cshed_open = False
                    leaf.rotation_y = 0

                def op(leaf=leaf, a=a):
                    leaf.rotation_y = a
                check(f"co-op level 1 cowshed door {i + 1}", leaf, cl, op)
        # the doors and gates this level opens (the co-op game never chains or unchains the main gate)
        keys = {0: ["pasture_gate", "shed_door"], 1: ["barn_left", "barn_right"], 2: ["main_left", "main_right"],
                3: ["plant_back"]}.get(lv, [])
        for key in keys:
            check(f"co-op level {lv + 1} {key}", w.doors[key].pivot, *door(w.doors[key]))
    print("MOVECHECK " + ("FAIL: " + ", ".join(problems) if problems else "OK"), flush=True)
    os._exit(1 if problems else 0)


if __name__ == "__main__":
    main()
