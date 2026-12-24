"""The way out of the plant, from outside: a cow riding a hook goes over the holding pen's fence, not through it.

    xvfb-run -a python tools/hookcheck.py [shots_dir]

It rides the other cow down the line past the fence, her legs up from as early to as late as the fence lets her have them,
and every frame cuts her model along the fence: no part of her may be in it below the top rail. (It only ever asked where her
mouth was, so she put her legs down with the back half of her still over it, and went through.) Exit code 0 when all pass.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))


def triangles(model):
    """Every triangle of it, in its own parts' space: [(part, corners (n, 3, 3))]."""
    import numpy as np
    from panda3d.core import GeomVertexReader
    out = []
    for part in model.findAllMatches("**/+GeomNode"):
        if model.shadow is not None and (part == model.shadow or model.shadow.isAncestorOf(part)) or part.isHidden():
            continue
        tris = []
        for geom in part.node().getGeoms():
            geom = geom.decompose()
            rd = GeomVertexReader(geom.getVertexData(), "vertex")
            pts = []
            while not rd.isAtEnd():
                pts.append(tuple(rd.getData3()))
            for pr in geom.getPrimitives():
                v = list(pr.getVertexList())
                tris += [[pts[i] for i in v[k:k + 3]] for k in range(0, len(v) - 2, 3)]
        if tris:
            out.append((part, np.array(tris)))
    return out


def lowest_at(parts, x, root):
    """How high the lowest bit of her in the plane at x is (None: none of her's there)."""
    import numpy as np
    low = None
    for part, t in parts:
        m = np.array([[part.getMat(root).getCell(r, c) for c in range(4)] for r in range(4)])
        w = t @ m[:3, :3] + m[3, :3]
        for a, b in ((0, 1), (1, 2), (2, 0)):
            p, q = w[:, a], w[:, b]
            over = (p[:, 0] - x) * (q[:, 0] - x) < 0
            if over.any():
                p, q = p[over], q[over]
                k = (x - p[:, 0]) / (q[:, 0] - p[:, 0])
                y = float((p[:, 1] + (q[:, 1] - p[:, 1]) * k).min())
                low = y if low is None else min(low, y)
    return low


def main():
    shots = Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="hookcheck_"))
    shots.mkdir(parents=True, exist_ok=True)
    os.environ["BREAKOWT_SAVE_DIR"] = tempfile.mkdtemp(prefix="hookcheck_")
    import harness
    from ursina import scene
    from breakowt import coop, coopline as L
    app, g = harness.boot(size=(960, 540), fps=30)
    fails = []

    def check(ok, what):
        print("ok  " if ok else "FAIL", what, flush=True)
        if not ok:
            fails.append(what)

    g.story.start(0)
    harness.step(app, 20)
    coop.begin(g, "solo", level=3)              # (its place in LEVELS, which never changes)
    for _ in range(4000):
        app.step()
        c = g.coop
        if c is not None and c.gs.get("ph") == "play" and g.ui.card_alpha < 0.01:
            break
    c.chuck.set_on(False)
    line, st = c._own().line, c.st
    g.player.teleport(L.PEDAL[0], 0.0, L.PEDAL[1], 125.0)       # you're on the pedal, looking on
    pid = 1 - c.my_id()
    legs = [False]
    rule, show = line.meets, line.place_others
    line.meets = lambda x, tucked, kp: None     # (this looks at her, not at the rule)

    def placed(dt, gs):         # your other cow's got nobody to put her legs up: here she has, as online
        c.core.other["crouch"] = legs[0]
        show(dt, gs)
    line.place_others = placed

    def ride(start, secs):
        """Her legs go up with her mouth at `start` and stay up `secs`. How deep in the fence any of her got, and where her mouth was."""
        legs[0] = False
        st["kg"] = [[pid, L.FENCE_X - 1.9, st["kl"]]]
        harness.step(app, 6)
        parts = triangles(c.remotes[pid].model)
        worst, t = (0.0, None), None
        while True:
            harness.step(app, 1)
            x = st["kg"][0][1] + line.kl - st["kg"][0][2]
            if t is None and x >= start:
                t = 0.0
            legs[0] = t is not None and t < secs
            t = t if t is None else t + 1 / 30
            low = lowest_at(parts, L.FENCE_X, scene)
            if low is not None and L.FENCE_H + 0.03 - low > worst[0]:
                worst = (L.FENCE_H + 0.03 - low, round(x - L.FENCE_X, 2))
            if x > L.FENCE_X + 3.6:
                break
        st["kg"] = []
        harness.step(app, 4)
        return worst

    # the earliest she can put them up and still have them up past the fence's reach, the latest, and between
    first, last = L.FENCE_X + L.BACK + 0.02 - L.TUCK * L.SPEED, L.FENCE_X - L.FRONT - 0.03
    for i in range(4):
        start = first + (last - first) * i / 3
        deep, where = ride(start, L.TUCK)
        check(deep < 0.02, f"legs up {L.FENCE_X - start:.2f} m before the fence: all of her goes over it"
              + (f" (she's {deep:.2f} m into it, her mouth {where} m past)" if deep >= 0.02 else ""))
    deep, _ = ride(99.0, 0.0)
    check(deep > 0.5, f"and with her legs down she'd go through it ({deep:.2f} m), so this would see it")
    line.meets, line.place_others = rule, show
    check(line.meets(L.FENCE_X - L.FRONT + 0.01, False, 0.0) == L.FENCE and line.meets(L.FENCE_X, True, 0.0) is None,
          "the fence still has her off the hook when they're down")
    print("HOOK:", "all good" if not fails else f"{len(fails)} FAILED", flush=True)
    os._exit(1 if fails else 0)


if __name__ == "__main__":
    main()
