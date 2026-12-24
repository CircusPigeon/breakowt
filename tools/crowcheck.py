"""Sunday's crow: the rooster on the hen house roof can be seen, all of him, standing on the shingles.

    xvfb-run -a python tools/crowcheck.py [shots_dir]

Every part of him has to touch another (his legs stopped short of his body, and his head came off it when he pecked).
Then it starts Sunday and, while he crows, draws him as he is, then on top of everything, then not at all: what's drawn on top but
not as he is, the roof is hiding. (He was put halfway along the ridge with his legs in it, and from the ground only his head
showed.) Exit code 0 when all pass.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))


def loose_parts(model, reach=0.004):
    """The middles of whatever parts of it don't touch the rest: a part is a run of triangles sharing corners, and touching is
    a corner of one inside the other (both being round-ish and shut)."""
    import numpy as np
    from panda3d.core import GeomVertexReader
    parts = []
    for np_ in model.rig.findAllMatches("**/+GeomNode"):
        mat = np_.getMat(model)
        for geom in np_.node().getGeoms():
            geom = geom.decompose()
            rd = GeomVertexReader(geom.getVertexData(), "vertex")
            pts = []
            while not rd.isAtEnd():
                pts.append(tuple(mat.xformPoint(rd.getData3())))
            up = {}

            def top(k):
                while up.setdefault(k, k) != k:
                    k = up[k]
                return k
            key = [tuple(round(c, 4) for c in p) for p in pts]
            tris = []
            for pr in geom.getPrimitives():
                v = pr.getVertexList()
                tris += [v[i:i + 3] for i in range(0, len(v), 3)]
            for t in tris:
                for q in t[1:]:
                    up[top(key[q])] = top(key[t[0]])
            by = {}
            for t in tris:
                by.setdefault(top(key[t[0]]), []).append([pts[i] for i in t])
            parts += [np.array(t) for t in by.values()]

    def inside(p, part):
        """Is p within this part, or on it? (Behind every one of its faces: they're all convex.)"""
        a, b, c = part[:, 0], part[:, 1], part[:, 2]
        n = np.cross(b - a, c - a)
        size = np.linalg.norm(n, axis=1)
        n, a = n[size > 1e-9] / size[size > 1e-9][:, None], a[size > 1e-9]
        mid = part.reshape(-1, 3).mean(axis=0)
        n *= np.sign(((a - mid) * n).sum(axis=1))[:, None]
        return (((p - a) * n).sum(axis=1) < reach).all()

    def touch(p, q):
        dense = lambda t: np.concatenate([t.reshape(-1, 3), t.mean(axis=1), (t[:, 0] + t[:, 1]) / 2, (t[:, 1] + t[:, 2]) / 2])
        return any(inside(v, q) for v in dense(p)) or any(inside(v, p) for v in dense(q))
    big = max(range(len(parts)), key=lambda i: np.ptp(parts[i].reshape(-1, 3), axis=0).prod())
    joined, edge = {big}, [big]
    while edge:
        i = edge.pop()
        for j in range(len(parts)):
            if j not in joined and touch(parts[i], parts[j]):
                joined.add(j)
                edge.append(j)
    return [tuple(round(float(c), 2) for c in parts[i].reshape(-1, 3).mean(axis=0)) for i in range(len(parts)) if i not in joined]


def main():
    shots = Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="crowcheck_"))
    shots.mkdir(parents=True, exist_ok=True)
    os.environ["BREAKOWT_SAVE_DIR"] = tempfile.mkdtemp(prefix="crowcheck_")
    import gc

    import harness
    import numpy as np
    from panda3d.core import Point3
    from PIL import Image

    from breakowt.engine.boot import screenshot
    from breakowt.models import RoosterModel
    app, g = harness.boot(size=(960, 640), fps=20)
    fails = []

    def check(ok, what):
        print("ok  " if ok else "FAIL", what, flush=True)
        if not ok:
            fails.append(what)

    him = RoosterModel(headband=True, position=(0, 50, 0))
    for what, nod in (("standing", 0), ("crowing", -40), ("pecking", 60)):
        him.head.rotation_x = nod
        loose = loose_parts(him)
        check(not loose, f"{what}, he's all in one piece" + (f": loose at {loose}" if loose else ""))
    him.disable()

    g.story.new_game(7)
    him = None
    for i in range(600):
        harness.step(app)
        if i % 10 == 0 and g.story.cur == "d7_crow":
            him = next((e for e in gc.get_objects() if type(e) is RoosterModel and e.y > 2.5 and e.enabled), None)
            if him:
                break
    if not him:
        print("FAIL he isn't on the roof")
        os._exit(1)
    harness.step(app, 70)           # faded in, and he's crowing
    base = app.base if hasattr(app, "base") else __import__("ursina").application.base

    def grab(name):
        harness.step(app, 2)
        path = str(shots / f"{name}.png")
        screenshot(path)
        return np.asarray(Image.open(path).convert("RGB")).astype(int)

    seen = grab("crow")
    him.setDepthTest(False)
    him.setBin("fixed", 90)
    on_top = grab("on_top")
    him.hide()
    without = grab("without")
    # where he is in the picture (fireflies and stars change by themselves outside it)
    lo, hi = him.getTightBounds(base.render)
    H, W = seen.shape[:2]
    xs, ys = [], []
    for x in (lo.x, hi.x):
        for y in (lo.y, hi.y):
            for z in (lo.z, hi.z):
                p = base.camLens.getProjectionMat().xform(
                    __import__("panda3d.core", fromlist=["Point4"]).Point4(base.cam.getRelativePoint(base.render, Point3(x, y, z)), 1))
                xs.append((p[0] / p[3] + 1) / 2 * W)
                ys.append((1 - p[1] / p[3]) / 2 * H)
    box = (slice(max(0, int(min(ys))), min(H, int(max(ys)) + 1)), slice(max(0, int(min(xs))), min(W, int(max(xs)) + 1)))
    diff = lambda a, b: (np.abs(a[box] - b[box]).sum(axis=2) > 24)
    whole, shown = diff(on_top, without), diff(seen, without)
    part = (whole & shown).sum() / max(1, whole.sum())
    check(whole.sum() / (W * H) > 0.012, f"he's big enough to see: {100 * whole.sum() / (W * H):.1f}% of the picture")
    check(part > 0.93, f"{100 * part:.0f}% of him shows (the roof hides the rest)")
    print("CROW:", "all good" if not fails else f"{len(fails)} FAILED", flush=True)
    os._exit(1 if fails else 0)


if __name__ == "__main__":
    main()
