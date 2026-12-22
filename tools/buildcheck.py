"""Building check: looks at the built farm's actual triangles for the small visual faults a person spots at once
and a bot never does.

  1. gaps between a wall's top and the roof above it (daylight through the eaves): horizontal rays across every
     building's walls, between the wall top and the roof's underside; one that passes straight through is a gap
  2. holes in a roof: rays straight up from inside, which should all hit something
  3. signs flush with another surface (they z-fight, so they flicker at a distance): rays along each sign's
     normal; another surface within a depth-buffer step or so of the sign's plane, over the sign, is a fault
  4. signs with something in front of them (the road sign's own post went up through its words), and bare ones you can
     get behind: no board, so from there they're back to front or not there

    xvfb-run -a python tools/buildcheck.py            # prints the faults, exits 1 if there are any
"""
from __future__ import annotations

import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: E402

NEAR = 0.15             # the camera's near plane (player.py)
DEPTH_BITS = 24


def flush_limit(view_dist):
    """How far another surface must sit from a sign so the two never swap in the depth buffer, from as far as
    the sign can be seen: the buffer's step there is about d^2 / (near * 2^bits); allow four steps."""
    return max(0.0015, 4 * view_dist ** 2 / (NEAR * 2 ** DEPTH_BITS))


VIEW_INSIDE, VIEW_OUTSIDE = 15.0, 80.0
IN_FRONT = 0.6          # metres: how near a sign a post, a beam or a board counts as being in its way
GAP_MIN = 0.03          # metres: a see-through gap at least this tall between a wall and its roof is a fault


def triangles(root, skip=()):
    """Every visible triangle under root, in world space, as an (N, 3, 3) array, plus which node each came from."""
    from panda3d.core import GeomVertexReader
    tris, owner = [], []
    for npath in root.findAllMatches("**/+GeomNode"):
        if npath.isHidden() or any(npath == s or s.isAncestorOf(npath) for s in skip):
            continue
        mat = npath.getNetTransform().getMat()
        gn = npath.node()
        for gi in range(gn.getNumGeoms()):
            geom = gn.getGeom(gi)
            vd = geom.getVertexData()
            rd = GeomVertexReader(vd, "vertex")
            pts = []
            while not rd.isAtEnd():
                v = rd.getData3()
                p = mat.xformPoint(v)
                pts.append((p[0], p[1], p[2]))
            pts = np.array(pts, dtype=np.float64)
            for pi in range(geom.getNumPrimitives()):
                prim = geom.getPrimitive(pi).decompose()
                idx = np.array([prim.getVertex(k) for k in range(prim.getNumVertices())], dtype=np.int64)
                if len(idx) < 3:
                    continue
                t = pts[idx.reshape(-1, 3)]
                tris.append(t)
                owner += [npath] * len(t)
    if not tris:
        return np.zeros((0, 3, 3)), []
    return np.concatenate(tris), owner


def ray_cast(orig, dirs, tris, tmax=np.inf):
    """Nearest hit distance per ray (inf if none), Moller-Trumbore, both faces count."""
    orig = np.asarray(orig, float).reshape(-1, 3)
    dirs = np.asarray(dirs, float).reshape(-1, 3)
    out = np.full(len(orig), np.inf)
    if len(tris) == 0:
        return out
    v0, e1, e2 = tris[:, 0], tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
    step = max(1, 2_000_000 // max(1, len(tris)))
    for a in range(0, len(orig), step):
        o, d = orig[a:a + step, None, :], dirs[a:a + step, None, :]
        p = np.cross(d, e2[None])
        det = np.einsum("rtk,tk->rt", p, e1)
        ok = np.abs(det) > 1e-12
        inv = np.where(ok, 1.0 / np.where(ok, det, 1), 0)
        s = o - v0[None]
        u = np.einsum("rtk,rtk->rt", s, p) * inv
        q = np.cross(s, e1[None])
        v = np.einsum("rtk,rtk->rt", d, q) * inv
        t = np.einsum("tk,rtk->rt", e2, q) * inv
        hit = ok & (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9) & (t > 1e-6) & (t < tmax)
        tt = np.where(hit, t, np.inf)
        out[a:a + step] = tt.min(axis=1)
    return out


def near(tris, x0, x1, y0, y1, z0, z1):
    lo, hi = tris.min(axis=1), tris.max(axis=1)
    m = (hi[:, 0] >= x0) & (lo[:, 0] <= x1) & (hi[:, 1] >= y0) & (lo[:, 1] <= y1) & (hi[:, 2] >= z0) & (lo[:, 2] <= z1)
    return tris[m]


def check_building(name, foot, H, tris, faults, notes, open_sides=()):
    """foot = (x0, x1, z0, z1) of the walls' centre lines; H = wall height."""
    x0, x1, z0, z1 = foot
    T = near(tris, x0 - 3, x1 + 3, 0, H + 12, z0 - 3, z1 + 3)
    sides = [("south", (x0, z0), (x1, z0), (0, -1)), ("north", (x0, z1), (x1, z1), (0, 1)),
             ("west", (x0, z0), (x0, z1), (-1, 0)), ("east", (x1, z0), (x1, z1), (1, 0))]
    gaps = 0
    checked = 0
    for side, a, b, (nx, nz) in sides:
        if side in open_sides:
            continue
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        n = max(2, int(L / 0.25))
        for k in range(1, n):
            f = k / n
            px, pz = a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f
            # the roof's underside just inside this wall
            ix, iz = px - nx * 0.35, pz - nz * 0.35
            up = ray_cast((ix, H - 0.3, iz), (0, 1, 0), T, tmax=12)[0]
            if not np.isfinite(up):
                continue
            top = H - 0.3 + up
            ys = np.arange(H - 0.25, top - 0.005, 0.02)
            if len(ys) == 0:
                continue
            o = np.stack([np.full_like(ys, px + nx * 1.2), ys, np.full_like(ys, pz + nz * 1.2)], 1)
            d = np.tile((-nx, 0.0, -nz), (len(ys), 1))
            hit = ray_cast(o, d, T, tmax=2.4)
            checked += len(ys)
            through = ~np.isfinite(hit)
            if through.any():
                run = ys[through]
                if run.max() - run.min() + 0.02 >= GAP_MIN:
                    gaps += 1
                    faults.append(f"{name}: gap under the roof on the {side} wall at ({px:.2f}, {pz:.2f}), "
                                  f"y {run.min():.2f}-{run.max() + 0.02:.2f}")
    # holes in the roof: straight up from a grid inside
    holes = 0
    for gx in np.linspace(x0 + 0.5, x1 - 0.5, max(2, int((x1 - x0) / 1.0))):
        for gz in np.linspace(z0 + 0.5, z1 - 0.5, max(2, int((z1 - z0) / 1.0))):
            if not np.isfinite(ray_cast((gx, H - 0.5, gz), (0, 1, 0), T, tmax=14)[0]):
                holes += 1
                faults.append(f"{name}: hole in the roof above ({gx:.1f}, {gz:.1f})")
    notes.append(f"{name}: {checked} eave rays, {gaps} gaps; roof grid holes {holes}")


def check_signs(world, tris, owner, faults, warns, notes, rooms):
    stuck = [e for texname, e in world.sign_list if texname.startswith("sticky")]
    notes_on = np.array([any(o == e or e.isAncestorOf(o) for e in stuck) for o in owner])
    for texname, e in world.sign_list:
        if e.isHidden() or not e.enabled:
            continue
        mine = np.array([o == e or e.isAncestorOf(o) for o in owner]) if owner else np.zeros(0, bool)
        st = tris[mine]
        if len(st) == 0:
            continue
        others = tris[~mine]
        c = st.reshape(-1, 3).mean(axis=0)
        nrm = np.cross(st[0, 1] - st[0, 0], st[0, 2] - st[0, 0])
        nrm /= np.linalg.norm(nrm)
        lo, hi = st.reshape(-1, 3).min(0), st.reshape(-1, 3).max(0)
        O = near(others, *(lo[0] - 1, hi[0] + 1), *(lo[1] - 1, hi[1] + 1), *(lo[2] - 1, hi[2] + 1))
        # sample points over the sign, inset 5%
        pts = []
        for fu in (0.08, 0.5, 0.92):
            for fv in (0.08, 0.5, 0.92):
                pts.append(lo + (hi - lo) * np.array([fu, fv, fu if abs(nrm[0]) > 0.5 else fv]))
        pts = np.array(pts)
        # project each sample onto the sign's plane
        pts = pts - np.outer((pts - c) @ nrm, nrm)
        front = ray_cast(pts - nrm * 0.5, np.tile(nrm, (len(pts), 1)), O, tmax=1.0) - 0.5
        back = ray_cast(pts + nrm * 0.5, np.tile(-nrm, (len(pts), 1)), O, tmax=1.0) - 0.5
        # front/back here: distance from the sign's plane to the nearest other surface, either way along the normal
        both = np.minimum(np.abs(front), np.abs(back))
        inside = any(x0 + 0.05 < c[0] < x1 - 0.05 and z0 + 0.05 < c[2] < z1 - 0.05 for x0, x1, z0, z1 in rooms)
        lim = flush_limit(VIEW_INSIDE if inside else VIEW_OUTSIDE)
        flush = both < lim
        where = f"({c[0]:.2f}, {c[1]:.2f}, {c[2]:.2f})"
        if flush.any():
            faults.append(f"sign '{texname}' at {where}: another surface {both.min() * 100:.2f} cm from it at "
                          f"{int(flush.sum())}/{len(pts)} points; seen from up to "
                          f"{VIEW_INSIDE if inside else VIEW_OUTSIDE:.0f} m it needs {lim * 100:.2f} cm (it will flicker)")
        # 4: from in front of it, over the whole of it
        v = st[0]
        out = np.cross(v[2] - v[0], v[1] - v[0])        # (the way it faces)
        out /= np.linalg.norm(out)
        side = np.cross((0.0, 1.0, 0.0), out)
        half = np.abs((st.reshape(-1, 3) - c) @ side).max()
        tall = (hi[1] - lo[1]) / 2
        grid = np.array([c + side * half * a + np.array((0.0, tall * b, 0.0))
                         for a in np.linspace(-0.96, 0.96, 25) for b in np.linspace(-0.96, 0.96, 13)])
        # (a note stuck on something is meant to be in front of it)
        F = near(tris[~mine & ~notes_on], *(lo[0] - 1, hi[0] + 1), *(lo[1] - 1, hi[1] + 1), *(lo[2] - 1, hi[2] + 1))
        hit = ray_cast(grid + out * 0.004, np.tile(out, (len(grid), 1)), F, tmax=IN_FRONT)
        if np.isfinite(hit).any():
            faults.append(f"sign '{texname}' at {where}: something {hit.min() * 100:.0f} cm in front of it, over "
                          f"{np.isfinite(hit).mean() * 100:.0f}% of it")
        behind = ray_cast(grid - out * 0.004, np.tile(-out, (len(grid), 1)), O, tmax=IN_FRONT)
        if np.isinf(behind).any():
            faults.append(f"sign '{texname}' at {where}: nothing behind {np.isinf(behind).mean() * 100:.0f}% of it")
        notes.append(f"sign {texname} {where} ({'inside' if inside else 'outside'}): nearest other surface "
                     f"{both.min() * 100:.2f} cm, needs {lim * 100:.2f}")


def check_cardboard_chuck(g, faults, notes):
    """6. Headbutt Cardboard Chuck and he spins on his stake, and ends up as he was. (He used to go round the whole
    farm, and stay wherever he'd got to.)"""
    from ursina import scene
    sc = g.world.props["scarecrow"]

    def middle():
        lo, hi = sc.getTightBounds(scene)
        return np.array([(lo[i] + hi[i]) / 2 for i in range(3)])
    was, far, turned = middle(), 0.0, 0.0
    for again in (20, 75):              # once more while he's still spinning, then let him stop
        g.life._bonk_scarecrow(g)
        for _ in range(again):
            g.life.spin_scarecrow(1 / 30)
            far = max(far, float(np.linalg.norm(middle() - was)))
            turned = max(turned, sc.rotation_y)
    notes.append(f"Cardboard Chuck: turned {turned:.0f} degrees, moved {far:.2f} m, ended {sc.rotation_y % 360:.0f} round")
    if far > 0.1 or turned < 360 or abs((sc.rotation_y + 180) % 360 - 180) > 1:
        faults.append(f"Cardboard Chuck moved {far:.1f} m when he was headbutted, turned {turned:.0f} degrees and "
                      f"stopped at {sc.rotation_y % 360:.0f}")


def check_pickup(g, faults, notes):
    """5. Chuck's pickup is big enough for Chuck: its cab roof at least as high as he stands (he sits in it, hat on),
    and as wide as two of him. It was built at real-truck size and came up to his chin."""
    from ursina import scene
    pk = g.world.pickup
    lo, hi = pk.getTightBounds(scene)
    flo, fhi = g.farmer.model.getTightBounds(scene)
    chuck_h = fhi[1] - flo[1]
    chuck_w = min(fhi[0] - flo[0], fhi[2] - flo[2])
    cab_h = hi[1] - lo[1]
    width = min(hi[0] - lo[0], hi[2] - lo[2])
    notes.append(f"pickup: {cab_h:.2f} m tall, {width:.2f} m wide; Chuck {chuck_h:.2f} m tall, {chuck_w:.2f} m across")
    if cab_h < chuck_h * 0.98 or width < 1.8 * chuck_w:
        faults.append(f"Chuck's pickup is too small for him: {cab_h:.2f} m tall and {width:.2f} m wide, he's "
                      f"{chuck_h:.2f} m tall and {chuck_w:.2f} m across")


def main():
    app, g = harness.boot(size=(640, 360), fps=30)
    harness.step(app, 5)
    from ursina import scene, camera
    from breakowt import world as W
    w = g.world
    # only the farm's own static geometry: no cows, people, the player or the camera's things
    skip = [camera]
    for attr in ("player",):
        ob = getattr(g, attr, None)
        if ob is not None and hasattr(ob, "root"):
            skip.append(ob.root)
    tris, owner = triangles(scene, skip=skip)
    print(f"{len(tris)} triangles", flush=True)
    faults, warns, notes = [], [], []
    B = [("cowshed", W.COWSHED[:4], 4.2, ()), ("shed", W.SHED, 3.0, ()), ("barn", W.BARN, 7.0, ()),
         ("hen house", W.COOP_HUT, 2.2, ()), ("processing plant", W.PROC, 6.0, ()),
         ("farmhouse", W.HOUSE, 3.0 + W.HOUSE_Y, ())]
    for name, foot, H, open_sides in B:
        x0, x1, z0, z1 = foot
        if H is None:
            H = getattr(w, "house_wall_top", None) or 3.0 + getattr(W, "HOUSE_Y", 0.6)
        check_building(name, (x0, x1, z0, z1), H, tris, faults, notes, open_sides)
    check_signs(w, tris, owner, faults, warns, notes, [b[1] for b in B])
    check_pickup(g, faults, notes)
    check_cardboard_chuck(g, faults, notes)
    for n in notes:
        print("  ", n)
    for wv in warns:
        print("WARN", wv)
    for f in faults:
        print("FAULT", f)
    print(f"BUILDCHECK {'OK' if not faults else 'FAIL'}: {len(faults)} faults, {len(warns)} warnings", flush=True)
    os._exit(1 if faults else 0)


if __name__ == "__main__":
    main()
