"""Batching mesh builder.

Collects many primitives (boxes, cylinders, spheres...) into one numpy-backed
Ursina Mesh so the whole farm renders in a handful of draw calls.

Conventions (match Ursina/Panda 'y-up-left'): x right, y up, z forward.
Yaw rotates +z toward +x: forward(yaw) = (sin yaw, 0, cos yaw).
"""
from __future__ import annotations

import math

import numpy as np
from ursina import Mesh


def rot_matrix(rx=0.0, ry=0.0, rz=0.0) -> np.ndarray:
    """Rotation matrix for Ursina-style Euler angles (degrees).

    Applied as: roll (z), then pitch (x), then yaw (y). Only yaw is used for
    gameplay-critical geometry; pitch/roll are for decoration.
    """
    ax, ay, az = math.radians(rx), math.radians(ry), math.radians(rz)
    cy, sy = math.cos(ay), math.sin(ay)
    # yaw: (0,0,1) -> (sin, 0, cos)
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    cx, sx = math.cos(ax), math.sin(ax)
    # pitch: positive tips +z downward (-y), like looking down
    Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    cz, sz = math.cos(az), math.sin(az)
    Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return Ry @ Rx @ Rz


# unit cube faces: (normal, corner order) — corners given CCW when seen from outside
_FACES = [
    ((0, 0, 1), [(-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]),      # front (+z)
    ((0, 0, -1), [(1, -1, -1), (-1, -1, -1), (-1, 1, -1), (1, 1, -1)]),  # back (-z)
    ((1, 0, 0), [(1, -1, 1), (1, -1, -1), (1, 1, -1), (1, 1, 1)]),       # right (+x)
    ((-1, 0, 0), [(-1, -1, -1), (-1, -1, 1), (-1, 1, 1), (-1, 1, -1)]),  # left (-x)
    ((0, 1, 0), [(-1, 1, 1), (1, 1, 1), (1, 1, -1), (-1, 1, -1)]),       # top (+y)
    ((0, -1, 0), [(-1, -1, -1), (1, -1, -1), (1, -1, 1), (-1, -1, 1)]),  # bottom (-y)
]


_SOFT_CACHE: dict = {}


def _lowpoly():
    """BREAKOWT_LOWPOLY=1 while building a far-off copy of a model: one facet per rounded edge, half the
    sphere segments."""
    import os
    return os.environ.get("BREAKOWT_LOWPOLY") == "1"


def _soft_shape(h, r, faces, low=False):
    """The unrotated rounded box with half-size h: vertices, normals, flat face coords, triangles, and per
    vertex the (min, span) of its face's flat coords for uv_rect mapping.
    Each face's grid only has rows where the edges curve. (It used to add two more rows across the flat middle
    of every face, which change nothing you can see on a flat face but nearly doubled every rounded box's
    triangles: a cow was 15,000.)"""
    inner = h - r

    def samples(hh, ii):
        if low:
            return np.array([-hh, -ii, ii, hh])
        return np.array([-hh, -ii - r * 0.414, -ii, ii, ii + r * 0.414, hh])

    V, N, F, T, S = [], [], [], [], []
    k = 0
    for fi, (nrm, corners) in enumerate(_FACES):
        if faces is not None and fi not in faces:
            continue
        nrm_a = np.array(nrm, dtype=np.float64)
        ax = int(np.argmax(np.abs(nrm_a)))
        c = np.array(corners, dtype=np.float64)
        e_u, e_v = (c[1] - c[0]) / 2, (c[3] - c[0]) / 2
        iu, iv = int(np.argmax(np.abs(e_u))), int(np.argmax(np.abs(e_v)))
        su, sv = np.sign(e_u[iu]), np.sign(e_v[iv])
        us, vs = samples(h[iu], inner[iu]), samples(h[iv], inner[iv])
        nu, nv = len(us), len(vs)
        A, B = np.meshgrid(us, vs)            # rows: v, columns: u
        p = np.zeros((nu * nv, 3))
        p[:, ax] = nrm_a[ax] * h[ax]
        p[:, iu] = su * A.ravel()
        p[:, iv] = sv * B.ravel()
        q = np.clip(p, -inner, inner)
        d = p - q
        dn = np.linalg.norm(d, axis=1, keepdims=True)
        n_ = np.where(dn > 1e-9, d / np.maximum(dn, 1e-12), nrm_a)
        V.append(q + n_ * r)
        N.append(n_)
        if abs(nrm[1]) > 0.5:
            uu, vv = p[:, 0], p[:, 2]
        elif abs(nrm[0]) > 0.5:
            uu, vv = p[:, 2] * (-nrm[0]), p[:, 1]
        else:
            uu, vv = p[:, 0] * nrm[2], p[:, 1]
        F.append(np.stack([uu, vv], axis=1))
        su_ = (uu.max() - uu.min()) or 1.0
        sv_ = (vv.max() - vv.min()) or 1.0
        S.append(np.tile([uu.min(), su_, vv.min(), sv_], (nu * nv, 1)))
        jj, ii = np.meshgrid(np.arange(nv - 1), np.arange(nu - 1), indexing="ij")
        a0 = (k + jj * nu + ii).ravel()
        T.append(np.stack([a0, a0 + 1, a0 + nu + 1], axis=1))
        T.append(np.stack([a0, a0 + nu + 1, a0 + nu], axis=1))
        k += nu * nv
    return np.concatenate(V), np.concatenate(N), np.concatenate(F), np.concatenate(T), np.concatenate(S)


class MeshBuilder:
    def __init__(self):
        self.v: list[np.ndarray] = []
        self.n: list[np.ndarray] = []
        self.uv: list[np.ndarray] = []
        self.c: list[np.ndarray] = []
        self.t: list[np.ndarray] = []
        self.mapped: list[bool] = []   # False: UVs are generic 0..1 and may be remapped at build
        self.count = 0
        # a mirrored winding flag: Panda's y-up-left system flips handedness
        self.flip = True

    # ------------------------------------------------------------------
    def _push(self, verts, norms, uvs, color, tris, mapped=True):
        verts = np.asarray(verts, dtype=np.float32).reshape(-1, 3)
        norms = np.asarray(norms, dtype=np.float32).reshape(-1, 3)
        uvs = np.asarray(uvs, dtype=np.float32).reshape(-1, 2)
        n = len(verts)
        if isinstance(color, np.ndarray) and color.ndim == 2:
            cols = color.astype(np.float32)
        else:
            c = tuple(color) if color is not None else (1, 1, 1, 1)
            if len(c) == 3:
                c = (*c, 1.0)
            cols = np.tile(np.array(c, dtype=np.float32), (n, 1))
        tris = np.asarray(tris, dtype=np.uint32).reshape(-1, 3)
        if self.flip:
            tris = tris[:, ::-1]
        self.v.append(verts)
        self.n.append(norms)
        self.uv.append(uvs)
        self.c.append(cols)
        self.t.append(tris + self.count)
        self.mapped.append(mapped)
        self.count += n

    @staticmethod
    def _xf(points, pos, R, scale=None):
        p = np.asarray(points, dtype=np.float64)
        if scale is not None:
            p = p * np.asarray(scale)
        return p @ R.T + np.asarray(pos)

    # ------------------------------------------------------------------
    def box(self, pos, size, color=(1, 1, 1, 1), rot=(0, 0, 0), uv_density=0.5, faces=None,
            uv_mode="local", uv_rect=None):
        """Axis box centered at pos with full size (w,h,d), rotated by rot (rx,ry,rz).

        uv_density: texture repeats per meter. uv_rect: map the whole texture onto
        each face instead (e.g., for signs)."""
        R = rot_matrix(*rot) if isinstance(rot, (tuple, list)) else rot_matrix(0, rot, 0)
        hw, hh, hd = size[0] / 2, size[1] / 2, size[2] / 2
        verts, norms, uvs, tris = [], [], [], []
        k = 0
        for fi, (nrm, corners) in enumerate(_FACES):
            if faces is not None and fi not in faces:
                continue
            cs = np.array(corners, dtype=np.float64) * np.array([hw, hh, hd])
            wv = self._xf(cs, pos, R)
            nv = (R @ np.array(nrm, dtype=np.float64))
            # face-local 2D coordinates
            if abs(nrm[1]) > 0.5:  # top/bottom: use x,z
                uu, vv = cs[:, 0], cs[:, 2]
            elif abs(nrm[0]) > 0.5:  # left/right: z,y
                uu, vv = cs[:, 2] * (-nrm[0]), cs[:, 1]
            else:  # front/back: x,y
                uu, vv = cs[:, 0] * nrm[2], cs[:, 1]
            if uv_rect is not None:
                u0, v0, u1, v1 = uv_rect
                span_u = (uu.max() - uu.min()) or 1
                span_v = (vv.max() - vv.min()) or 1
                fu = (uu - uu.min()) / span_u
                fv = (vv - vv.min()) / span_v
                uvf = np.stack([u0 + fu * (u1 - u0), v0 + fv * (v1 - v0)], axis=1)
            else:
                if uv_mode == "world" and abs(nrm[1]) > 0.5:
                    uu, vv = wv[:, 0], wv[:, 2]
                elif uv_mode == "world":
                    # the same world position gets the same u on every box facing the same way, so the boards of
                    # wall pieces side by side (round a window, under a gable) line up. (The face's own mirroring
                    # was applied to the box's local offset only, so faces looking +x or -z restarted the
                    # pattern, mirrored, at every piece.)
                    base = np.array(pos, dtype=np.float64)
                    if abs(nrm[2]) > 0.5:
                        uu = uu + base[0] * nrm[2]
                    else:
                        uu = uu + base[2] * (-nrm[0])
                    vv = vv + base[1]
                uvf = np.stack([uu * uv_density, vv * uv_density], axis=1)
            verts.append(wv)
            norms.append(np.tile(nv, (4, 1)))
            uvs.append(uvf)
            tris += [(k, k + 1, k + 2), (k, k + 2, k + 3)]
            k += 4
        if k:
            self._push(np.concatenate(verts), np.concatenate(norms), np.concatenate(uvs), color, tris,
                       mapped=uv_rect is not None)
        return self

    def soft_box(self, pos, size, color=(1, 1, 1, 1), rot=(0, 0, 0), radius=0.08, uv_rect=None,
                 uv_density=0.5, faces=None):
        """Like box(), but with rounded edges and corners and smooth normals (visual only).

        Each face is a small grid; points near an edge are pushed onto a quarter-round of the given
        radius, so light rolls over the edges instead of snapping. UVs follow the flat face, so a
        uv_rect maps exactly as it does on box(). The unrotated shape is cached by size and radius."""
        h = tuple(float(s) / 2 for s in size)
        r = min(radius, min(h) * 0.95)
        if r <= 1e-4:
            return MeshBuilder.box(self, pos, size, color=color, rot=rot, uv_rect=uv_rect, uv_density=uv_density,
                                   faces=faces)
        low = _lowpoly()
        key = (tuple(round(x, 5) for x in h), round(r, 5), tuple(faces) if faces is not None else None, low)
        shape = _SOFT_CACHE.get(key)
        if shape is None:
            shape = _SOFT_CACHE[key] = _soft_shape(np.array(h), r, faces, low)
        verts, norms, flat, tris, spans = shape
        R = rot_matrix(*rot) if isinstance(rot, (tuple, list)) else rot_matrix(0, rot, 0)
        wv = verts @ R.T + np.asarray(pos, dtype=np.float64)
        wn = norms @ R.T
        if uv_rect is not None:
            u0, v0, u1, v1 = uv_rect
            fu = (flat[:, 0] - spans[:, 0]) / spans[:, 1]
            fv = (flat[:, 1] - spans[:, 2]) / spans[:, 3]
            uv = np.stack([u0 + fu * (u1 - u0), v0 + fv * (v1 - v0)], axis=1)
        else:
            uv = flat * uv_density
        self._push(wv, wn, uv, color, tris, mapped=uv_rect is not None)
        return self

    def quad(self, pos, size, color=(1, 1, 1, 1), rot=(0, 0, 0), uv_rect=(0, 0, 1, 1), double=False):
        """A vertical quad facing -z before rotation (like a sign facing the viewer at -z)."""
        R = rot_matrix(*rot)
        hw, hh = size[0] / 2, size[1] / 2
        u0, v0, u1, v1 = uv_rect
        uvs = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
        cs = np.array([(-hw, -hh, 0), (hw, -hh, 0), (hw, hh, 0), (-hw, hh, 0)], dtype=np.float64)
        wv = self._xf(cs, pos, R)
        nv = R @ np.array([0, 0, -1.0])
        self._push(wv, np.tile(nv, (4, 1)), uvs, color, [(0, 2, 1), (0, 3, 2)])
        if double:
            self._push(wv, np.tile(-nv, (4, 1)), uvs, color, [(0, 1, 2), (0, 2, 3)])
        return self

    def ground(self, x0, z0, x1, z1, y=0.0, color=(1, 1, 1, 1), uv_density=0.25, segs=1):
        verts, norms, uvs, tris = [], [], [], []
        xs = np.linspace(x0, x1, segs + 1)
        zs = np.linspace(z0, z1, segs + 1)
        idx = {}
        k = 0
        for i, x in enumerate(xs):
            for j, z in enumerate(zs):
                verts.append((x, y, z))
                norms.append((0, 1, 0))
                uvs.append((x * uv_density, z * uv_density))
                idx[(i, j)] = k
                k += 1
        for i in range(segs):
            for j in range(segs):
                a, b, c, d = idx[(i, j)], idx[(i + 1, j)], idx[(i + 1, j + 1)], idx[(i, j + 1)]
                tris += [(a, d, c), (a, c, b)]
        self._push(verts, norms, uvs, color, tris)
        return self

    def heightfield(self, x0, z0, x1, z1, fn, res=64, color_fn=None, uv_density=0.1):
        xs = np.linspace(x0, x1, res + 1)
        zs = np.linspace(z0, z1, res + 1)
        X, Z = np.meshgrid(xs, zs, indexing="ij")
        Y = np.vectorize(fn)(X, Z)
        # normals via finite differences
        dx = (x1 - x0) / res
        dz = (z1 - z0) / res
        gx = np.gradient(Y, dx, axis=0)
        gz = np.gradient(Y, dz, axis=1)
        N = np.stack([-gx, np.ones_like(Y), -gz], axis=-1)
        N /= np.linalg.norm(N, axis=-1, keepdims=True)
        verts = np.stack([X, Y, Z], axis=-1).reshape(-1, 3)
        norms = N.reshape(-1, 3)
        uvs = np.stack([X.ravel() * uv_density, Z.ravel() * uv_density], axis=1)
        if color_fn is not None:
            cols = np.array([color_fn(x, y, z) for x, y, z in verts], dtype=np.float32)
        else:
            cols = np.ones((len(verts), 4), dtype=np.float32)
        tris = []
        n = res + 1
        for i in range(res):
            for j in range(res):
                a = i * n + j
                b = (i + 1) * n + j
                c = (i + 1) * n + j + 1
                d = i * n + j + 1
                tris += [(a, d, c), (a, c, b)]
        self._push(verts, norms, uvs, cols, tris)
        return self

    def cylinder(self, pos, radius, height, color=(1, 1, 1, 1), segs=10, rot=(0, 0, 0), caps=True,
                 radius_top=None, uv_density=0.5, smooth=True):
        """Cylinder standing on pos (pos is the bottom center before rotation)."""
        R = rot_matrix(*rot)
        rt = radius if radius_top is None else radius_top
        verts, norms, uvs, tris = [], [], [], []
        k = 0
        circ = 2 * math.pi * max(radius, rt)
        slope = (radius - rt) / max(height, 1e-6)
        for i in range(segs):
            a0 = 2 * math.pi * i / segs
            a1 = 2 * math.pi * (i + 1) / segs
            p = [
                (math.sin(a0) * radius, 0, math.cos(a0) * radius),
                (math.sin(a1) * radius, 0, math.cos(a1) * radius),
                (math.sin(a1) * rt, height, math.cos(a1) * rt),
                (math.sin(a0) * rt, height, math.cos(a0) * rt),
            ]
            if smooth:
                ns = [(math.sin(a0), slope, math.cos(a0)), (math.sin(a1), slope, math.cos(a1)),
                      (math.sin(a1), slope, math.cos(a1)), (math.sin(a0), slope, math.cos(a0))]
            else:
                am = (a0 + a1) / 2
                ns = [(math.sin(am), slope, math.cos(am))] * 4
            ns = [np.array(q) / np.linalg.norm(q) for q in ns]
            u0 = i / segs * circ * uv_density
            u1 = (i + 1) / segs * circ * uv_density
            verts += list(self._xf(p, pos, R))
            norms += [R @ q for q in ns]
            uvs += [(u0, 0), (u1, 0), (u1, height * uv_density), (u0, height * uv_density)]
            # outward-facing: CCW seen from outside
            tris += [(k, k + 1, k + 2), (k, k + 2, k + 3)]
            k += 4
        if caps:
            for y, r, ny in ((height, rt, 1), (0, radius, -1)):
                if r <= 0:
                    continue
                center = k
                verts.append(self._xf([(0, y, 0)], pos, R)[0])
                norms.append(R @ np.array([0, ny, 0.0]))
                uvs.append((0.5, 0.5))
                k += 1
                for i in range(segs + 1):
                    a = 2 * math.pi * i / segs
                    verts.append(self._xf([(math.sin(a) * r, y, math.cos(a) * r)], pos, R)[0])
                    norms.append(R @ np.array([0, ny, 0.0]))
                    uvs.append((0.5 + math.sin(a) * 0.5, 0.5 + math.cos(a) * 0.5))
                    k += 1
                for i in range(segs):
                    a, b = center + 1 + i, center + 2 + i
                    # same handedness as the sides (outward-facing): the top cap faces up, the bottom down.
                    # (These used to be the wrong way round, so you only ever saw a cap from inside: a
                    # trash can knocked on its side looked open at the end.)
                    tris.append((center, a, b) if ny > 0 else (center, b, a))
        self._push(verts, norms, uvs, color, tris, mapped=False)
        return self

    def sphere(self, pos, radius, color=(1, 1, 1, 1), segs=10, rings=7, scale=(1, 1, 1), rot=(0, 0, 0),
               uv_density=None, dome=False):
        """dome=True: only the top half, sitting on pos (for piles that rest on a floor)."""
        if _lowpoly():
            segs, rings = max(5, (segs + 1) // 2), max(3, (rings + 1) // 2)
        R = rot_matrix(*rot)
        sc = np.array(scale, dtype=np.float64) * radius
        verts, norms, uvs, tris = [], [], [], []
        for r in range(rings + 1):
            phi = (math.pi / 2 if dome else math.pi) * r / rings
            for s in range(segs + 1):
                th = 2 * math.pi * s / segs
                p = np.array([math.sin(phi) * math.sin(th), math.cos(phi), math.sin(phi) * math.cos(th)])
                verts.append(p * sc)
                nn = p / np.where(sc == 0, 1, sc)
                nn = nn / (np.linalg.norm(nn) + 1e-9)
                norms.append(R @ nn)
                if uv_density:
                    uvs.append((s / segs * 2 * math.pi * radius * uv_density, r / rings * math.pi * radius * uv_density))
                else:
                    uvs.append((s / segs, 1 - r / rings))
        verts = self._xf(verts, pos, R)
        w = segs + 1
        for r in range(rings):
            for s in range(segs):
                a = r * w + s
                b = (r + 1) * w + s
                tris += [(a, b, b + 1), (a, b + 1, a + 1)]
        self._push(verts, norms, uvs, color, tris, mapped=False)
        return self

    def poly(self, points, color=(1, 1, 1, 1), uv_density=0.5, double=True):
        """Convex planar polygon (list of 3D points), fan-triangulated."""
        p = np.asarray(points, dtype=np.float64)
        nrm = np.cross(p[1] - p[0], p[2] - p[0])
        nrm = nrm / (np.linalg.norm(nrm) + 1e-9)
        # uv: project on the two largest axes
        ax = np.argsort(np.abs(nrm))[:2]
        uvs = p[:, sorted(ax)] * uv_density
        tris = [(0, i + 1, i + 2) for i in range(len(p) - 2)]
        self._push(p, np.tile(nrm, (len(p), 1)), uvs, color, tris, mapped=False)
        if double:
            self._push(p, np.tile(-nrm, (len(p), 1)), uvs, color, [(0, i + 2, i + 1) for i in range(len(p) - 2)],
                       mapped=False)
        return self

    def disk(self, center, rx, rz, color=(1, 1, 1, 1), segs=24, uv_density=0.25, uv_rect=None):
        """Flat horizontal ellipse facing up."""
        cx, cy, cz = center
        verts = [(cx, cy, cz)]
        uvs = []
        for i in range(segs + 1):
            a = 2 * math.pi * i / segs
            verts.append((cx + math.sin(a) * rx, cy, cz + math.cos(a) * rz))
        for x, y, z in verts:
            if uv_rect:
                u0, v0, u1, v1 = uv_rect
                uvs.append((u0 + (x - cx + rx) / (2 * rx) * (u1 - u0), v0 + (z - cz + rz) / (2 * rz) * (v1 - v0)))
            else:
                uvs.append((x * uv_density, z * uv_density))
        tris = [(0, i + 1, i + 2) for i in range(segs)]
        self._push(verts, [(0, 1, 0)] * len(verts), uvs, color, tris, mapped=uv_rect is not None)
        return self

    def blade(self, base, height, width, yaw=0.0, lean=0.0, col_bottom=(0.3, 0.5, 0.2, 1), col_top=(0.6, 0.8, 0.35, 1),
              top_width=0.15):
        """A tapered grass blade, visible from both sides. Normals point up so both faces
        take the same soft lighting instead of one going dark."""
        yr = math.radians(yaw)
        rx, rz = math.cos(yr), -math.sin(yr)          # blade's width direction
        fx, fz = math.sin(yr), math.cos(yr)           # lean direction
        bx, by, bz = base
        hw = width / 2
        tw = hw * top_width
        lx, lz = fx * lean * height, fz * lean * height
        verts = [(bx - rx * hw, by, bz - rz * hw), (bx + rx * hw, by, bz + rz * hw),
                 (bx + rx * tw + lx, by + height, bz + rz * tw + lz), (bx - rx * tw + lx, by + height, bz - rz * tw + lz)]
        cb = tuple(col_bottom) if len(col_bottom) == 4 else (*col_bottom, 1)
        ct = tuple(col_top) if len(col_top) == 4 else (*col_top, 1)
        cols = np.array([cb, cb, ct, ct], dtype=np.float32)
        norms = [(0, 1, 0)] * 4
        uvs = [(0, 0), (1, 0), (1, 1), (0, 1)]
        self._push(verts, norms, uvs, cols, [(0, 1, 2), (0, 2, 3)])
        self._push(verts, norms, uvs, cols, [(0, 2, 1), (0, 3, 2)])
        return self

    def cone(self, pos, radius, height, color=(1, 1, 1, 1), segs=8, rot=(0, 0, 0)):
        return self.cylinder(pos, radius, height, color, segs, rot, caps=True, radius_top=0.0)

    def extend(self, other: "MeshBuilder"):
        ob = 0
        for v, n, uv, c, t, m in zip(other.v, other.n, other.uv, other.c, other.t, other.mapped):
            base = t - ob
            ob += len(v)
            self.mapped.append(m)
            self.v.append(v)
            self.n.append(n)
            self.uv.append(uv)
            self.c.append(c)
            self.t.append(base + self.count)
            self.count += len(v)
        return self

    # ------------------------------------------------------------------
    def tris(self) -> int:
        return sum(len(t) for t in self.t)

    def split_tiles(self, tile):
        """This builder's pieces sorted into square tiles of the ground (by each piece's middle), one builder per
        tile. A piece stays whole, so nothing is cut; it just goes in with its neighbours."""
        out = {}
        base = 0                        # where this piece's vertices start in the whole builder
        for v, n, uv, c, t, m in zip(self.v, self.n, self.uv, self.c, self.t, self.mapped):
            mid = v.mean(axis=0)
            key = (int(np.floor(mid[0] / tile)), int(np.floor(mid[2] / tile)))
            mb = out.get(key)
            if mb is None:
                mb = out[key] = MeshBuilder()
                mb.flip = self.flip
            mb.v.append(v)
            mb.n.append(n)
            mb.uv.append(uv)
            mb.c.append(c)
            mb.t.append(t - base + mb.count)
            mb.mapped.append(m)
            mb.count += len(v)
            base += len(v)
        return out

    def build(self, solid_rect=None) -> Mesh | None:
        """solid_rect: (u0, v0, u1, v1) of a plain region of the texture. Chunks built without
        explicit UVs (spheres, cylinders, untextured boxes) get pointed at its center, so a shared
        atlas doesn't smear across them."""
        if not self.v:
            return None
        uvs = self.uv
        if solid_rect is not None:
            cu = (solid_rect[0] + solid_rect[2]) / 2
            cv = (solid_rect[1] + solid_rect[3]) / 2
            uvs = [u if m else np.tile(np.array([cu, cv], dtype=np.float32), (len(u), 1))
                   for u, m in zip(self.uv, self.mapped)]
        v = np.ascontiguousarray(np.concatenate(self.v).astype(np.float32).ravel())
        n = np.ascontiguousarray(np.concatenate(self.n).astype(np.float32).ravel())
        uv = np.ascontiguousarray(np.concatenate(uvs).astype(np.float32).ravel())
        c = np.ascontiguousarray(np.concatenate(self.c).astype(np.float32).ravel())
        t = np.ascontiguousarray(np.concatenate(self.t).astype(np.uint32).ravel())
        return Mesh(vertices=v, triangles=t, uvs=uv, normals=n, colors=c, static=True)
