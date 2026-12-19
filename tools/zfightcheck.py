"""Z-fighting check: finds surfaces of the built farm that lie in the same plane (or so close to it the depth buffer
can't tell them apart) facing the same way, overlap, and look different. Those flicker as the camera moves: the
red wall "peeking through" white window trim, a red gable showing through the inside of a roof, and so on.

Every static triangle in the scene is grouped by plane (normal and offset); within a plane, pairs from different
materials (texture or vertex colour) whose outlines overlap by more than a few square centimetres are reported.
"Too close" is four depth-buffer steps at the distance the surface can be seen from (see buildcheck.flush_limit):
40 m outdoors, 15 m inside a building.

Only the buildings (barn, cowshed, tool shed, hen house, farmhouse, processing plant, silo; inside and out) count.

    xvfb-run -a python tools/zfightcheck.py [--everywhere]     # lists each spot, exits 1 if there are any
"""
from __future__ import annotations

import math
import os
import sys
from collections import defaultdict

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: E402
from buildcheck import flush_limit  # noqa: E402

MIN_AREA = 4e-4         # m^2 (2 x 2 cm): smaller overlaps don't show as flicker
VIEW = 40.0
VIEW_INSIDE = 15.0      # indoors (as buildcheck): the farthest a surface inside a building is seen from
# the lowest eye in the game is a crouching cow's (player.EYE_SNEAK, 0.95 m): a face looking down from lower than
# this, at the foot of a wall or the bottom of a board on the floor, is never seen from below
LOWEST_UNDERSIDE = 0.6             # metres: how far off a wall can be seen and still be big enough to notice flicker on it


def tri_data(root, skip=()):
    """(N,3,3) triangles in world space, an appearance key per triangle, and the node each came from."""
    from panda3d.core import GeomVertexReader
    tris, keys, owners = [], [], []
    for npath in root.findAllMatches("**/+GeomNode"):
        if npath.isHidden() or any(npath == s or s.isAncestorOf(npath) for s in skip):
            continue
        tx = npath.findTexture("*")
        if tx is None:
            p = npath.getParent()
            while not p.isEmpty() and tx is None:
                tx = p.getTexture()
                p = p.getParent()
        tname = tx.getName() if tx is not None else "-"
        mat = npath.getNetTransform().getMat()
        gn = npath.node()
        for gi in range(gn.getNumGeoms()):
            geom = gn.getGeom(gi)
            vd = geom.getVertexData()
            rd = GeomVertexReader(vd, "vertex")
            pts = []
            while not rd.isAtEnd():
                p = mat.xformPoint(rd.getData3())
                pts.append((p[0], p[1], p[2]))
            if not pts:
                continue
            pts = np.array(pts, dtype=np.float64)
            cols = np.ones((len(pts), 4))
            if vd.hasColumn("color"):
                cr = GeomVertexReader(vd, "color")
                cl = []
                while not cr.isAtEnd():
                    c = cr.getData4()
                    cl.append((c[0], c[1], c[2], c[3]))
                cols = np.array(cl)
            for pi in range(geom.getNumPrimitives()):
                prim = geom.getPrimitive(pi).decompose()
                idx = np.array([prim.getVertex(k) for k in range(prim.getNumVertices())], dtype=np.int64)
                if len(idx) < 3:
                    continue
                idx = idx[: len(idx) // 3 * 3].reshape(-1, 3)
                tris.append(pts[idx])
                cm = np.round(cols[idx].mean(axis=1) * 20).astype(int)
                for c in cm:
                    keys.append((tname, tuple(c)))
                owners += [npath] * len(idx)
    if not tris:
        return np.zeros((0, 3, 3)), [], []
    return np.concatenate(tris), keys, owners


def _clip(poly, a, b):
    """Sutherland-Hodgman: the part of convex polygon poly on the left of the edge a->b."""
    out = []
    if not poly:
        return out
    def side(p):
        return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])
    prev = poly[-1]
    sp = side(prev)
    for cur in poly:
        sc = side(cur)
        if sc >= 0:
            if sp < 0:
                t = sp / (sp - sc)
                out.append((prev[0] + (cur[0] - prev[0]) * t, prev[1] + (cur[1] - prev[1]) * t))
            out.append(cur)
        elif sp >= 0:
            t = sp / (sp - sc)
            out.append((prev[0] + (cur[0] - prev[0]) * t, prev[1] + (cur[1] - prev[1]) * t))
        prev, sp = cur, sc
    return out


def _area(poly):
    if len(poly) < 3:
        return 0.0
    s = 0.0
    for i in range(len(poly)):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % len(poly)]
        s += x0 * y1 - x1 * y0
    return s / 2


def overlap_area(t1, t2):
    """Area shared by two 2D triangles."""
    a = [tuple(p) for p in t1]
    if _area(a) < 0:
        a = a[::-1]
    b = [tuple(p) for p in t2]
    if _area(b) < 0:
        b = b[::-1]
    poly = a
    for i in range(3):
        poly = _clip(poly, b[i], b[(i + 1) % 3])
        if not poly:
            return 0.0
    return abs(_area(poly))


def find_fights(tris, keys, view=VIEW, min_area=MIN_AREA):
    """Pairs (i, j, area, gap) of overlapping, same-facing, near-coplanar triangles with different looks."""
    e1 = tris[:, 1] - tris[:, 0]
    e2 = tris[:, 2] - tris[:, 0]
    n = np.cross(e1, e2)
    ln = np.linalg.norm(n, axis=1)
    ok = ln > 1e-9
    n[ok] /= ln[ok, None]
    d = np.einsum("ij,ij->i", n, tris[:, 0])
    tol = flush_limit(view)
    # bucket by rounded normal and offset; check the neighbouring offset bucket too
    buckets = defaultdict(list)
    nq = np.round(n * 50).astype(int)
    dq = np.floor(d / max(tol, 0.002)).astype(int)
    for i in np.nonzero(ok & (ln / 2 > 1e-5))[0]:
        buckets[(tuple(nq[i]), dq[i])].append(i)
    fights = []
    seen = set()
    for (nk, dk), members in buckets.items():
        cand = members + buckets.get((nk, dk + 1), [])
        if len(cand) < 2:
            continue
        cand = np.array(cand)
        ks = [keys[i] for i in cand]
        if len(set(ks)) < 2:
            continue
        lo = tris[cand].min(axis=1)
        hi = tris[cand].max(axis=1)
        nn = n[cand[0]]
        ax = int(np.argmax(np.abs(nn)))
        keep = [k for k in range(3) if k != ax]
        order = np.argsort(lo[:, keep[0]])
        for oi in range(len(order)):
            i = order[oi]
            for oj in range(oi + 1, len(order)):
                j = order[oj]
                if lo[j, keep[0]] > hi[i, keep[0]]:
                    break
                if ks[i] == ks[j]:
                    continue
                if lo[j, keep[1]] > hi[i, keep[1]] or lo[i, keep[1]] > hi[j, keep[1]]:
                    continue
                if lo[j, ax] > hi[i, ax] + tol or lo[i, ax] > hi[j, ax] + tol:
                    continue
                a_, b_ = int(cand[i]), int(cand[j])
                gap = abs(d[a_] - d[b_])
                if gap > tol or np.dot(n[a_], n[b_]) < 0.999:
                    continue
                pair = (min(a_, b_), max(a_, b_))
                if pair in seen:
                    continue
                seen.add(pair)
                area = overlap_area(tris[a_][:, keep], tris[b_][:, keep])
                if area > min_area:
                    fights.append((a_, b_, area, gap))
    return fights


def first_hit(o, dvec, tris, normals):
    """(distance, index) of the nearest triangle a ray hits (inf, -1 if none)."""
    if len(tris) == 0:
        return np.inf, -1
    v0, e1, e2 = tris[:, 0], tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
    p = np.cross(dvec, e2)
    det = np.einsum("tk,tk->t", p, e1)
    ok = np.abs(det) > 1e-12
    inv = np.where(ok, 1.0 / np.where(ok, det, 1), 0)
    s = o - v0
    u = np.einsum("tk,tk->t", s, p) * inv
    q = np.cross(s, e1)
    v = (q @ dvec) * inv
    t = np.einsum("tk,tk->t", e2, q) * inv
    hit = ok & (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9) & (t > 1e-6)
    if not hit.any():
        return np.inf, -1
    tt = np.where(hit, t, np.inf)
    i = int(np.argmin(tt))
    return float(tt[i]), i


class Scene:
    """Triangles with their outward normals (the meshes wind their front faces clockwise seen from outside, so
    the outward normal is -(e1 x e2)), plane offsets and a coarse grid for finding the ones near a point."""
    CELL = 2.0

    def __init__(self, tris):
        self.tris = tris
        n = -np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
        ln = np.linalg.norm(n, axis=1)
        n[ln > 0] /= ln[ln > 0, None]
        self.normals = n
        self.d = np.einsum("ij,ij->i", n, tris[:, 0])
        self.lo, self.hi = tris.min(axis=1), tris.max(axis=1)
        self.grid = defaultdict(list)
        big = []
        for i in range(len(tris)):
            a = np.floor(self.lo[i] / self.CELL).astype(int)
            b = np.floor(self.hi[i] / self.CELL).astype(int)
            if np.prod(b - a + 1) > 64:
                big.append(i)
                continue
            for x in range(a[0], b[0] + 1):
                for y in range(a[1], b[1] + 1):
                    for z in range(a[2], b[2] + 1):
                        self.grid[(x, y, z)].append(i)
        self.big = np.array(big, dtype=np.int64)

    def near(self, lo, hi):
        a = np.floor(np.asarray(lo) / self.CELL).astype(int)
        b = np.floor(np.asarray(hi) / self.CELL).astype(int)
        out = set()
        for x in range(a[0], b[0] + 1):
            for y in range(a[1], b[1] + 1):
                for z in range(a[2], b[2] + 1):
                    out.update(self.grid.get((x, y, z), ()))
        return np.array(sorted(out) + list(self.big), dtype=np.int64)


def visible(S, a, b, keep, tol, reach=0.6):
    """Is any of the overlap of triangles a and b out in the open? A point is hidden when a ray from it out along
    the surface's normal first meets the back of another surface (it starts inside something solid: a board end
    buried in a wall, the underside of a post in the ground) or meets anything within 5 mm. Returns (bool, point)."""
    tris, normals = S.tris, S.normals
    n = normals[a]
    ta, tb = tris[a], tris[b]
    A = [tuple(p) for p in ta[:, keep]]
    B = [tuple(p) for p in tb[:, keep]]
    if _area(A) < 0:
        A = A[::-1]
    if _area(B) < 0:
        B = B[::-1]
    poly = A
    for i in range(3):
        poly = _clip(poly, B[i], B[(i + 1) % 3])
    if len(poly) < 3:
        return False, None
    P = np.array(poly)
    c2 = P.mean(axis=0)
    samples2 = [c2] + [c2 + (q - c2) * 0.8 for q in P]
    ax = [k for k in range(3) if k not in keep][0]
    d0 = S.d[a]
    lo = np.minimum(ta.min(0), tb.min(0)) - reach
    hi = np.maximum(ta.max(0), tb.max(0)) + reach
    idx = S.near(lo, hi)
    # leave out the surfaces in this same plane, either way round (they're the ones fighting, or their backs)
    same = (np.abs(np.abs(S.d[idx]) - abs(d0)) <= tol * 2) & (np.abs(normals[idx] @ n) > 0.999)
    # faces in this plane looking the other way: where one covers a point, our face is pressed against something
    # (a box standing on a shelf: their bottoms on its top) and can't be seen
    backs = idx[same & (normals[idx] @ n < -0.999)]
    back2 = [tris[k][:, keep] for k in backs]
    idx = idx[~same]
    T, N = tris[idx], normals[idx]

    def covered(q):
        for t in back2:
            d1 = (t[1, 0] - t[0, 0]) * (q[1] - t[0, 1]) - (t[1, 1] - t[0, 1]) * (q[0] - t[0, 0])
            d2 = (t[2, 0] - t[1, 0]) * (q[1] - t[1, 1]) - (t[2, 1] - t[1, 1]) * (q[0] - t[1, 0])
            d3 = (t[0, 0] - t[2, 0]) * (q[1] - t[2, 1]) - (t[0, 1] - t[2, 1]) * (q[0] - t[2, 0])
            if (d1 >= -1e-9 and d2 >= -1e-9 and d3 >= -1e-9) or (d1 <= 1e-9 and d2 <= 1e-9 and d3 <= 1e-9):
                return True
        return False
    for s2 in samples2:
        if covered(s2):
            continue
        p3 = np.zeros(3)
        p3[keep[0]], p3[keep[1]] = s2
        p3[ax] = (d0 - n[keep[0]] * s2[0] - n[keep[1]] * s2[1]) / n[ax]
        dist, h = first_hit(p3 + n * 1e-4, n, T, N)
        # open: nothing in front, or the front of something more than 2 cm off (a face looking into a slit narrower
        # than that, like the back of the bathroom tiles 1.3 cm off the wall, is out of sight)
        if h < 0 or dist > reach or (dist > 0.02 and N[h] @ n < 0):
            return True, p3
    return False, None


def buildings():
    """name -> (x0, x1, z0, z1) of each building, grown by a metre (their outsides count too)."""
    from breakowt import world as W
    b = {"barn": W.BARN, "cowshed": W.COWSHED, "tool shed": W.SHED, "hen house": W.COOP_HUT, "farmhouse": W.HOUSE,
         "processing plant": W.PROC}
    sx, sz = W.SILO
    b["silo"] = (sx - 3.5, sx + 3.5, sz - 3.5, sz + 3.5)
    return {k: (v[0] - 1, v[1] + 1, v[2] - 1, v[3] + 1) for k, v in b.items()}


def which_building(c, blds):
    for k, (x0, x1, z0, z1) in blds.items():
        if x0 <= c[0] <= x1 and z0 <= c[2] <= z1:
            return k
    return None


def main():
    app, g = harness.boot(size=(640, 360), fps=30)
    harness.step(app, 5)
    from ursina import scene, camera
    skip = [camera]
    for ob in [getattr(g, "player", None)]:
        if ob is not None and hasattr(ob, "root"):
            skip.append(ob.root)
    # moving things (cows, people) aren't part of the farm's build
    for attr in ("herd", "npcs"):
        for h in getattr(g, attr, []) or []:
            for a in ("root", "model", "entity"):
                e = getattr(h, a, None)
                if e is not None and hasattr(e, "isAncestorOf"):
                    skip.append(e)
    tris, keys, owners = tri_data(scene, skip=skip)
    print(f"{len(tris)} triangles", flush=True)
    fights = find_fights(tris, keys)
    S = Scene(tris)
    tol = flush_limit(VIEW)
    shown = []
    from breakowt import world as W
    rooms = [W.BARN, W.COWSHED, W.SHED, W.COOP_HUT, W.HOUSE, W.PROC]
    tol_in = flush_limit(VIEW_INSIDE)
    for a, b, area, gap in fights:
        n = S.normals[a]
        c = tris[a].mean(axis=0)
        inside = any(x0 + 0.05 < c[0] < x1 - 0.05 and z0 + 0.05 < c[2] < z1 - 0.05 for x0, x1, z0, z1 in rooms)
        if inside and gap > tol_in:
            continue                    # indoors nothing is seen from far enough off for this gap to fight
        if c[1] < -0.5 or (n[1] < -0.9 and c[1] < LOWEST_UNDERSIDE):
            continue                    # under the ground, or an underside nobody's eye gets beneath
        keep = [k for k in range(3) if k != int(np.argmax(np.abs(n)))]
        vis, p3 = visible(S, a, b, keep, tol)
        if vis:
            shown.append((a, b, area, gap))
    print(f"{len(fights)} coplanar pairs, {len(shown)} of them out in the open", flush=True)
    fights = shown
    # one line per distinct pair of looks and place (a box's two triangles count once)
    groups = defaultdict(list)
    blds = buildings()
    elsewhere = 0
    for a, b, area, gap in fights:
        c = (tris[a].mean(axis=0) + tris[b].mean(axis=0)) / 2
        bl = which_building(c, blds)
        if bl is None and "--everywhere" not in sys.argv:
            elsewhere += 1
            continue
        k = tuple(sorted((keys[a], keys[b]))) + (tuple(np.round(c / 1.0).astype(int)),)
        groups[k].append((area, gap, c, bl))
    for k, v in sorted(groups.items(), key=lambda kv: (kv[1][0][3] or "~", -sum(x[0] for x in kv[1]))):
        area = sum(x[0] for x in v)
        c = v[0][2]
        print(f"FIGHT [{v[0][3]}] {k[0][0]}{[int(x) for x in k[0][1]]} vs {k[1][0]}{[int(x) for x in k[1][1]]} at ({c[0]:.2f}, {c[1]:.2f}, {c[2]:.2f}): "
              f"{area * 1e4:.1f} cm^2, {max(x[1] for x in v) * 1000:.2f} mm apart", flush=True)
    print(f"{len(groups)} z-fighting spots in and on the buildings ({len(fights) - elsewhere} triangle pairs); "
          f"{elsewhere} pairs elsewhere on the farm not counted (--everywhere lists them)")
    sys.exit(1 if groups else 0)


if __name__ == "__main__":
    main()
