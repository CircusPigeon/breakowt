"""What she's carrying, as she sees it. About a minute, or half that for either part of it.

    python -B tools/heldcheck.py [items|levels] [folder for pictures]

Everything there is to carry is whole (no bits floating loose of the rest), in the middle of her view, showing over the
top of her nose, and not in the way of what she's looking at. Moogenes' lantern hangs from its cord. And everything a co-op level puts out is hung from the
scene, so it's drawn (the lanterns weren't, and there was only their glow). Exit code 1 on failure."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
os.environ["BREAKOWT_SAVE_DIR"] = tempfile.mkdtemp()

PIECES = {"shoes": 2, "shells": 2}      # (a pair's a pair)
TOUCHING = 0.006                        # this near, at the size it's modelled, is joined on


def triangles(np_):
    """Every triangle drawn under this node, in its own space."""
    from panda3d.core import GeomVertexReader
    out = []
    for gn in np_.findAllMatches("**/+GeomNode"):
        mat = gn.getMat(np_)
        for geom in gn.node().getGeoms():
            rd = GeomVertexReader(geom.getVertexData(), "vertex")
            pts = []
            while not rd.isAtEnd():
                pts.append(tuple(mat.xformPoint(rd.getData3())))
            pts = np.array(pts)
            for i in range(geom.getNumPrimitives()):
                pr = geom.getPrimitive(i).decompose()
                idx = [pr.getVertex(k) for k in range(pr.getNumVertices())]
                out.append(pts[np.array(idx).reshape(-1, 3)])
    return np.concatenate(out)


def pieces(tris):
    """How many separate lumps these triangles make."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    from scipy.spatial import cKDTree
    pts = []
    for a, b, c in tris:
        # (from the corner between its two shortest sides, so a long thin one isn't a million points)
        a, b, c = min(((a, b, c), (b, c, a), (c, a, b)), key=lambda q: np.linalg.norm(q[1] - q[0]) * np.linalg.norm(q[2] - q[0]))
        n, m = (max(1, int(np.ceil(np.linalg.norm(q - a) / (TOUCHING * 0.7)))) for q in (b, c))
        i, j = np.mgrid[0:n + 1, 0:m + 1]
        i, j = i.reshape(-1, 1) / n, j.reshape(-1, 1) / m
        ok = (i + j <= 1 + 1e-9)[:, 0]
        i, j = i[ok], j[ok]
        pts.append(a + (b - a) * i + (c - a) * j)
    pts = np.unique(np.round(np.concatenate(pts) / 0.0006), axis=0) * 0.0006
    near = cKDTree(pts).query_pairs(TOUCHING, output_type="ndarray")
    m = coo_matrix((np.ones(len(near)), (near[:, 0], near[:, 1])), shape=(len(pts), len(pts)))
    return connected_components(m, directed=False)[0]


def chuck_check(check):
    """Monday's headcount: the clipboard's in Chuck's hand (it lay across his wrist, half into him) and he can see what's on it, and
    the pencil you're after is behind his ear, until you've had it."""
    from panda3d.core import Point3
    from ursina import destroy
    from breakowt import models
    m = models.FarmerModel()

    def there(node, of=m):
        mat = node.getMat(of)
        return np.array([tuple(mat.xformPoint(Point3(*q))) for q in triangles(node).reshape(-1, 3)])
    for speed, pose in ((0.0, "count"), (1.6, "walk")):
        m.set_tool("clipboard")
        near, tilt = [], []
        for i in range(60):
            m.animate(1 / 30, speed, pose)
            if i < 20:
                continue
            near.append(np.linalg.norm(there(m.tool) - np.array(tuple(m.hand_r.getPos(m))), axis=1).min())
            up = tuple(m.getRelativeVector(m.tool, (0, 0.62, 0.79)))        # square to the paper: up, and back at him
            tilt.append(up[1] - up[2])
        check(max(near) < 0.13 and min(tilt) > 0.5, f"Chuck's clipboard, {pose}: in his hand ({max(near) * 100:.0f} cm) and facing him ({min(tilt):.2f})")
    ear = there(m.pencil, m.head).mean(0)       # (wherever he's looking)
    check(abs(ear[0]) > 0.19 and 0.2 < ear[1] < 0.4, f"his pencil's behind his ear ({ear[0] * 100:.0f} cm out, {ear[1] * 100:.0f} up)")
    m.set_tool("clipboard_only")
    check(m.pencil is None and m.tool is not None, "and gone once you've had it, though he's still got the clipboard")
    destroy(m)


def main():
    import harness
    args = sys.argv[1:]
    part = args.pop(0) if args and args[0] in ("items", "levels") else ""
    out = Path(args[0]).resolve() if args else None
    app, g = harness.boot(size=(960, 600) if out else (320, 200), fps=30)
    from ursina import camera, destroy
    from breakowt import coop, models
    from breakowt.items import ITEMS
    from breakowt.player import NOSE
    fails = []

    def check(ok, what):
        print(("  ok   " if ok else "  FAIL ") + what, flush=True)
        if not ok:
            fails.append(what)

    def steps(n):
        for _ in range(n):
            app.step()

    g.story.start(1)
    steps(20)
    g.runner.stop_all()
    g.busy = g.cutscene = g.in_dialogue = False
    g.state = "play"
    g.ui.title_card("", "", 0)
    g.ui.set_fade(0.0)
    g.set_time("noon")
    g.cam_free = False
    g.cam_attach()
    p = g.player
    p.frozen = True
    p.teleport(-30, 0, 10, 40)
    steps(5)
    for name in ITEMS if part != "levels" else ():
        e = models.item_model(name)
        n = pieces(triangles(e))
        p.hold(name)
        h = p.held
        t = triangles(h) if h is not None else None
        # (into the camera's view: across, up and out)
        from panda3d.core import Point3
        mat = h.getMat(camera)
        v = np.array([tuple(mat.xformPoint(Point3(*q))) for q in t.reshape(-1, 3)])
        ahead = v[v[:, 2] > 0.3]
        up = (ahead[:, 1] / ahead[:, 2]).max() + NOSE              # how far it shows over her nose, down per metre out
        mid = (v[:, 0].min() + v[:, 0].max()) / 2
        high = (ahead[:, 1] / ahead[:, 2]).max()
        ok = n == PIECES.get(name, 1) and abs(mid) < 0.03 and up > 0.022 and high < 0.02
        check(ok, f"{name}: {n} piece{'s' * (n != 1)}, {mid * 100:+.0f} cm off the middle, shows {up:.2f} over her nose")
        if out:
            out.mkdir(parents=True, exist_ok=True)
            steps(2)
            harness.shot(app, str(out / f"held_{name}"))
    p.hold(None)
    p.frozen = False
    if part != "levels":
        cow = models.CowModel(hide="hide_red", bull=True, acc=("lantern",))
        n = pieces(triangles(cow.lantern))
        check(n == 1, f"Moogenes' lantern, its ring and the cord round his neck are all joined on ({n} piece{'s' * (n != 1)})")
        destroy(cow)
        chuck_check(check)
    g.story.to_title()
    steps(10)
    if part != "items":
        coop.begin(g, "solo", level=coop.ORDER[0])
    for lv in coop.ORDER if part != "items" else ():
        for _ in range(900):
            if g.coop is not None and g.coop.gs and g.coop.level == lv and g.coop.gs.get("ph") in ("intro", "play") and g.coop.ents:
                break
            if g.coop is not None and g.coop.gs and g.coop.gs.get("lv") != lv:
                g.coop._host_level(lv)
            app.step()
        steps(3)
        loose = [e for e in g.coop.ents if e and not render.isAncestorOf(e)]     # noqa: F821
        check(g.coop.level == lv and not loose, f"co-op level {coop.level_no(lv)}: all {len(g.coop.ents)} of its things are in the "
                                                f"scene" + (f" (not {loose})" if loose else ""))
    print("HELDCHECK", "OK" if not fails else f"FAILED {len(fails)}", flush=True)
    os._exit(1 if fails else 0)


if __name__ == "__main__":
    main()
