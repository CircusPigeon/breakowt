"""What everything you can carry looks like: a mesh each, from bent wire, turned and cut-out shapes.

models.item_model puts these in the world and in your mouth, and texgen draws the hotbar's icons from the same meshes
(icon()), so a thing and its picture can't come to look different. Sizes are in metres. Flat things (keys, pliers, a
horseshoe) lie in x and z; long ones (the pencil, the plank, Bessie) run along z.
"""
from __future__ import annotations

import math
import random

import numpy as np

from .engine.meshbuilder import MeshBuilder, rot_matrix

BRASS, STEEL, DARK = (0.85, 0.68, 0.26, 1), (0.64, 0.66, 0.7, 1), (0.12, 0.12, 0.13, 1)
RED, CREAM, PAPER = (0.75, 0.12, 0.1, 1), (0.95, 0.91, 0.78, 1), (0.95, 0.92, 0.81, 1)
WHITE, WOOD, LEATHER = (0.95, 0.95, 0.94, 1), (0.62, 0.45, 0.27, 1), (0.36, 0.22, 0.12, 1)
STRAW, INK, LEAD = (0.88, 0.76, 0.46, 1), (0.16, 0.2, 0.42, 1), (0.26, 0.26, 0.29, 1)


def _dim(c, k):
    return (min(1.0, c[0] * k), min(1.0, c[1] * k), min(1.0, c[2] * k), 1)


# --------------------------------------------------------------------------
# shapes
# --------------------------------------------------------------------------

def _push(mb, v, n, color, tris):
    """Add it, every triangle turned to face the way its normals do."""
    v, n, tris = np.asarray(v, float), np.asarray(n, float), np.asarray(tris, int)
    n = n / np.maximum(np.linalg.norm(n, axis=1), 1e-9)[:, None]
    a, b, c = v[tris[:, 0]], v[tris[:, 1]], v[tris[:, 2]]
    back = (np.cross(b - a, c - a) * n[tris].sum(axis=1)).sum(axis=1) < 0
    tris[back] = tris[back][:, ::-1]
    mb._push(v, n, np.full((len(v), 2), 0.5), np.asarray(color, float) if isinstance(color, np.ndarray) else color,
             tris.tolist(), mapped=False)


def _at(v, pos, rot):
    return np.asarray(v, float) @ rot_matrix(*rot).T + np.asarray(pos, float)


def box(mb, pos, size, color, rot=(0, 0, 0), r=0.0):
    if r:
        mb.soft_box(pos, size, color=color, rot=rot, radius=r)
    else:
        mb.box(pos, size, color=color, rot=rot)


def ball(mb, pos, r, color, scale=(1, 1, 1), rot=(0, 0, 0), segs=14, rings=9):
    mb.sphere(pos, r, color=color, segs=segs, rings=rings, scale=scale, rot=rot)


def turned(mb, prof, color, pos=(0, 0, 0), rot=(0, 0, 0), segs=20, squash=(1, 1)):
    """A shape off a lathe. prof: (radius, height) from the bottom up; color: one, or one for each stretch of it."""
    prof = [(max(r, 0.0), y) for r, y in prof]
    k = len(prof) - 1
    colors = color if isinstance(color, list) else [color] * k
    dirs = []
    for (r0, y0), (r1, y1) in zip(prof, prof[1:]):
        d = math.hypot(r1 - r0, y1 - y0) or 1.0
        dirs.append(((y1 - y0) / d, (r0 - r1) / d))         # out and up
    soft = [i for i in range(1, k) if dirs[i - 1][0] * dirs[i][0] + dirs[i - 1][1] * dirs[i][1] > 0.7]
    ang = np.linspace(0, math.tau, segs + 1)
    s, c = np.sin(ang), np.cos(ang)
    for i in range(k):
        rows, norms = [], []
        for j, (r, y) in ((i, prof[i]), (i + 1, prof[i + 1])):
            o, u = dirs[i]
            if j in soft:
                o, u = dirs[j - 1][0] + dirs[j][0], dirs[j - 1][1] + dirs[j][1]
            rows.append(np.stack([s * r * squash[0], np.full_like(s, y), c * r * squash[1]], 1))
            norms.append(np.stack([s * o / squash[0], np.full_like(s, u), c * o / squash[1]], 1))
        m = segs + 1
        tris = [t for q in range(segs) for t in ((q, q + 1, m + q + 1), (q, m + q + 1, m + q))]
        v = np.concatenate(rows)
        keep = [t for t in tris if np.linalg.norm(np.cross(v[t[1]] - v[t[0]], v[t[2]] - v[t[0]])) > 1e-12]
        if keep:
            _push(mb, _at(v, pos, rot), np.concatenate(norms) @ rot_matrix(*rot).T, colors[i], keep)


def wire(mb, pts, r, color, segs=8, square=None):
    """A bent wire, or a tube, through these points. r: how thick, or a thickness for each point. square: (across, up) for a
    flat bar instead, its up the way y is."""
    p = np.asarray(pts, float)
    k = len(p)
    r = [r] * k if not hasattr(r, "__len__") else list(r)
    ring = np.allclose(p[0], p[-1])
    along = np.gradient(p, axis=0)
    if ring:
        along[0] = along[-1] = p[1] - p[-2]
    along /= np.maximum(np.linalg.norm(along, axis=1), 1e-9)[:, None]
    up = np.array([0.0, 1.0, 0.0]) if abs(along[0][1]) < 0.9 or square else np.array([0.0, 0.0, 1.0])
    v, n = [], []
    if square:
        corners = [(-1, -1), (1, -1), (1, -1), (1, 1), (1, 1), (-1, 1), (-1, 1), (-1, -1)]
        faces = [(0, -1), (0, -1), (1, 0), (1, 0), (0, 1), (0, 1), (-1, 0), (-1, 0)]
    m = 8 if square else segs + 1
    for i in range(k):
        up = up - along[i] * up.dot(along[i])
        up /= max(np.linalg.norm(up), 1e-9)
        side = np.cross(up, along[i])
        for j in range(m):
            if square:
                (a, b), (na, nb) = corners[j], faces[j]
                v.append(p[i] + side * a * square[0] / 2 * r[i] + up * b * square[1] / 2)
                n.append(side * na + up * nb)
            else:
                a = math.tau * j / segs
                d = side * math.cos(a) + up * math.sin(a)
                v.append(p[i] + d * r[i])
                n.append(d)
    pairs = [(0, 1), (2, 3), (4, 5), (6, 7)] if square else [(j, j + 1) for j in range(segs)]
    tris = [t for i in range(k - 1) for a, b in pairs
            for t in ((i * m + a, i * m + b, (i + 1) * m + b), (i * m + a, (i + 1) * m + b, (i + 1) * m + a))]
    _push(mb, v, n, color, tris)
    if not ring:
        for i, sgn in ((0, -1), (k - 1, 1)):
            if r[i] > 1e-4:
                e = v[i * m:(i + 1) * m]
                _push(mb, [p[i]] + e, [along[i] * sgn] * (m + 1), color, [(0, j + 1, (j + 1) % m + 1) for j in range(m)])


def _ears(pts):
    """A flat outline cut into triangles, dents and all."""
    idx, out = list(range(len(pts))), []
    area = sum(pts[i - 1][0] * pts[i][1] - pts[i][0] * pts[i - 1][1] for i in idx)
    if area < 0:
        idx.reverse()

    def turn(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    while len(idx) > 3:
        for q in range(len(idx)):
            i, j, k = idx[q - 1], idx[q], idx[(q + 1) % len(idx)]
            a, b, c = pts[i], pts[j], pts[k]
            if turn(a, b, c) <= 1e-12:
                continue
            if any(turn(a, b, pts[m]) >= 0 and turn(b, c, pts[m]) >= 0 and turn(c, a, pts[m]) >= 0
                   for m in idx if m not in (i, j, k)):
                continue
            out.append((i, j, k))
            del idx[q]
            break
        else:
            break
    out.append(tuple(idx[:3]))
    return out


def cut(mb, outline, thick, color, pos=(0, 0, 0), rot=(0, 0, 0), bevel=0.0, edge=None):
    """A shape cut out of a sheet lying flat: outline in x and z, `thick` up and down, its edges rounded off by `bevel`."""
    o = np.asarray(outline, float)
    if sum(o[i - 1][0] * o[i][1] - o[i][0] * o[i - 1][1] for i in range(len(o))) < 0:
        o = o[::-1]
    k = len(o)
    d = np.roll(o, -1, 0) - o
    d /= np.maximum(np.linalg.norm(d, axis=1), 1e-9)[:, None]
    out = np.stack([d[:, 1], -d[:, 0]], 1)                              # square to each side
    at = np.roll(out, 1, 0) + out
    at /= np.maximum(np.linalg.norm(at, axis=1), 1e-9)[:, None]         # and at each corner
    inner = o - at * bevel
    h = thick / 2
    R = rot_matrix(*rot).T
    tris = _ears(inner.tolist())
    for y in (h, -h):
        _push(mb, _at([(x, y, z) for x, z in inner], pos, rot), np.tile([0.0, math.copysign(1, y), 0.0], (k, 1)) @ R, color, tris)
    layers = [(inner, h, 0.8), (o, h - bevel, 0.35), (o, bevel - h, -0.35), (inner, -h, -0.8)] if bevel else [(o, h, 0), (o, -h, 0)]
    for (p0, y0, n0), (p1, y1, n1) in zip(layers, layers[1:]):
        v, n, t = [], [], []
        for i in range(k):
            j, b = (i + 1) % k, len(v)
            for q, py, ny in ((p0, y0, n0), (p1, y1, n1)):
                for m, other in ((i, i - 1), (j, j)):
                    near = out[i].dot(out[other]) > 0.75                # a curve's smooth, a corner's a corner
                    a = at[m] if near else out[i]
                    v.append((q[m][0], py, q[m][1]))
                    n.append((a[0], ny, a[1]))
            t += [(b, b + 1, b + 3), (b, b + 3, b + 2)]
        _push(mb, _at(v, pos, rot), np.asarray(n) @ R, edge or color, t)


def skin(mb, rings, color, caps=True):
    """A smooth skin over these rings of points, each with as many as the next. color: one, or one for each gap."""
    rings = [np.asarray(r, float) for r in rings]
    k, m = len(rings), len(rings[0])
    v = np.concatenate(rings)
    mid = np.repeat([r.mean(axis=0) for r in rings], m, axis=0)
    tris = [t for i in range(k - 1) for j in range(m) for t in
            ((i * m + j, i * m + (j + 1) % m, (i + 1) * m + (j + 1) % m), (i * m + j, (i + 1) * m + (j + 1) % m, (i + 1) * m + j))]
    a = np.asarray(tris)
    face = np.cross(v[a[:, 1]] - v[a[:, 0]], v[a[:, 2]] - v[a[:, 0]])
    if (face * (v[a].mean(axis=1) - mid[a].mean(axis=1))).sum() < 0:
        face = -face
    n = np.zeros_like(v)
    for q in range(3):
        np.add.at(n, a[:, q], face)
    if isinstance(color, list):
        for i in range(k - 1):
            _push(mb, v[i * m:(i + 2) * m], n[i * m:(i + 2) * m], color[i], a[i * 2 * m:(i + 1) * 2 * m] - i * m)
    else:
        _push(mb, v, n, color, tris)
    if caps:
        for i, o in ((0, 1), (k - 1, k - 2)):
            c = rings[i].mean(axis=0)
            _push(mb, np.concatenate([[c], rings[i]]), np.tile(c - rings[o].mean(axis=0), (m + 1, 1)),
                  color if not isinstance(color, list) else color[0 if i == 0 else -1], [(0, j + 1, (j + 1) % m + 1) for j in range(m)])


def oval(c, a, b, segs=16, power=2.0, axis="z", flat=None):
    """A ring for skin(): round c, a across and b up (axis z: standing up; y: lying down). power over 2 squares it off; flat
    cuts it off below that height."""
    out = []
    for j in range(segs):
        t = math.tau * (j + 0.5) / segs
        x, y = (math.copysign(abs(f(t)) ** (2 / power), f(t)) for f in (math.cos, math.sin))
        if axis == "z":
            y = c[1] + y * b
            out.append((c[0] + x * a, y if flat is None else max(flat, y), c[2]))
        else:
            out.append((c[0] + x * a, c[1], c[2] + y * b))
    return out


def arc(c, r, a0, a1, n=16, plane="xz", ry=None):
    ry = r if ry is None else ry
    out = []
    for i in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * i / n)
        u, w = math.cos(a) * r, math.sin(a) * ry
        out.append({"xz": (c[0] + u, c[1], c[2] + w), "xy": (c[0] + u, c[1] + w, c[2]), "zy": (c[0], c[1] + w, c[2] + u)}[plane])
    return out


def curve(pts, n=5):
    """A smooth line through these."""
    p = [np.asarray(q, float) for q in pts]
    p = [2 * p[0] - p[1]] + p + [2 * p[-1] - p[-2]]
    out = []
    for i in range(1, len(p) - 2):
        a, b, c, d = p[i - 1:i + 3]
        out += [tuple(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
                for t in (j / n for j in range(n))]
    return out + [tuple(p[-2])]


def sheet(mb, w, h, color, bend, thick=0.004, nx=8, ny=10):
    """A bit of paper standing up, bent: bend(x, y) is how far it comes forward there."""
    xs, ys = np.linspace(-w / 2, w / 2, nx + 1), np.linspace(-h / 2, h / 2, ny + 1)
    for s in (1, -1):
        v, n = [], []
        for y in ys:
            for x in xs:
                e = 1e-3
                v.append((x, y, bend(x, y) + s * thick / 2))
                n.append((-(bend(x + e, y) - bend(x - e, y)) / (2 * e) * s, -(bend(x, y + e) - bend(x, y - e)) / (2 * e) * s, s))
        m = nx + 1
        _push(mb, v, n, color, [t for i in range(ny) for j in range(nx) for t in
                                ((i * m + j, i * m + j + 1, (i + 1) * m + j + 1), (i * m + j, (i + 1) * m + j + 1, (i + 1) * m + j))])


def drawn(mb, pts, bend, color=INK, wide=0.003, sides=(1, -1), thick=0.004):
    """A pen line on the sheet through these (x, y), on both sides of it, the right way round on each."""
    for s in sides:
        v, n, t = [], [], []
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            d = math.hypot(x1 - x0, y1 - y0) or 1.0
            ox, oy = -(y1 - y0) / d * wide / 2, (x1 - x0) / d * wide / 2
            b = len(v)
            for x, y in ((x0 + ox, y0 + oy), (x0 - ox, y0 - oy), (x1 - ox, y1 - oy), (x1 + ox, y1 + oy)):
                x = -x * s
                v.append((x, y, bend(x, y) + s * (thick / 2 + 0.0012)))
                n.append((0, 0, s))
            t += [(b, b + 1, b + 2), (b, b + 2, b + 3)]
        _push(mb, v, n, color, t)


# --------------------------------------------------------------------------
# the things
# --------------------------------------------------------------------------

def page(mb):
    """Chuck's week. It's been rained on, so it's gone wavy, and one corner's turned over."""
    def bend(x, y):
        return 0.008 * math.sin(x * 26 + y * 9) + 0.007 * math.sin(y * 24 - 1) + max(0.0, x - y - 0.17) * 0.9
    sheet(mb, 0.22, 0.28, PAPER, bend)
    rnd = random.Random(7)
    drawn(mb, [(-0.05, 0.118), (0.05, 0.118)], bend, wide=0.006)
    for k in range(7):                                  # a day to a line: the day, then what's on
        y = 0.088 - k * 0.029
        for a, b in ((-0.095, -0.062), (-0.048, -0.048 + rnd.uniform(0.05, 0.075)), (0.034, 0.034 + rnd.uniform(0.01, 0.05))):
            n = max(2, int((b - a) / 0.011))
            drawn(mb, [(a + (b - a) * i / n, y + (0.0028 if i % 2 else -0.0028)) for i in range(n + 1)], bend, wide=0.0026)
    y = 0.088 - 6 * 0.029                               # Sunday's ringed
    drawn(mb, [(-0.008 + 0.1 * math.cos(a), y + 0.016 * math.sin(a)) for a in np.linspace(0.3, 6.9, 22)], bend, (0.75, 0.1, 0.1, 1), 0.0034)


def score(mb):
    """Archimoodes' plan, in pencil: fence, signal, tractor, gate, road."""
    def bend(x, y):
        return 0.01 * math.sin(y * 13 + 0.6) + 0.006 * math.cos(x * 20)
    sheet(mb, 0.22, 0.28, PAPER, bend)
    for y in (0.045, 0.06):                             # the fence, and where it's cut
        drawn(mb, [(-0.095, y), (-0.03, y)], bend, LEAD, 0.0026)
        drawn(mb, [(0.0, y), (0.095, y)], bend, LEAD, 0.0026)
    for x in (-0.09, -0.062, -0.034, 0.004, 0.034, 0.064, 0.092):
        drawn(mb, [(x, 0.034), (x, 0.072)], bend, LEAD, 0.003)
    for a, b in (((-0.085, -0.03), (-0.04, -0.03)), ((-0.04, -0.03), (-0.04, 0.004)), ((-0.04, 0.004), (-0.0625, 0.02)),
                 ((-0.0625, 0.02), (-0.085, 0.004)), ((-0.085, 0.004), (-0.085, -0.03))):       # the barn
        drawn(mb, [a, b], bend, LEAD, 0.0028)
    for r, x in ((0.017, 0.028), (0.01, 0.066)):        # the tractor
        drawn(mb, [(x + r * math.cos(a), -0.03 + r + r * math.sin(a)) for a in np.linspace(0, math.tau, 15)], bend, LEAD, 0.0028)
    drawn(mb, [(0.03, 0.006), (0.034, 0.018), (0.05, 0.016), (0.052, 0.002), (0.074, 0.0), (0.075, -0.01)], bend, LEAD, 0.0028)
    way = curve([(-0.06, 0.112), (-0.02, 0.09), (-0.014, 0.05), (0.0, 0.0), (-0.01, -0.05), (0.03, -0.075), (0.045, -0.105)], 6)
    for i in range(0, len(way) - 1, 2):                 # the way out, dotted, to a cross
        drawn(mb, [way[i][:2], way[i + 1][:2]], bend, (0.7, 0.12, 0.1, 1), 0.0034)
    for s in (1, -1):
        drawn(mb, [(0.036, -0.115 - 0.009 * s), (0.056, -0.115 + 0.009 * s)], bend, (0.7, 0.12, 0.1, 1), 0.004)
    drawn(mb, [(-0.085 + 0.008 * math.cos(a), 0.118 + 0.008 * math.sin(a)) for a in np.linspace(0, math.tau, 13)], bend, LEAD, 0.0024)
    for y in (-0.075, -0.09, -0.105):
        drawn(mb, [(-0.09 + i * 0.01, y + (0.0025 if i % 2 else -0.0025)) for i in range(7)], bend, LEAD, 0.0022)


def photo(mb):
    """Me & Big Ajax, Best in Show 2009, in a frame."""
    frame, gold = (0.4, 0.26, 0.15, 1), (0.8, 0.64, 0.3, 1)
    for s in (1, -1):
        box(mb, (0, s * 0.093, 0), (0.27, 0.026, 0.024), frame, r=0.007)
        box(mb, (s * 0.122, 0, 0), (0.026, 0.2, 0.024), frame, r=0.007)
        box(mb, (0, s * 0.077, 0), (0.222, 0.006, 0.018), gold)
        box(mb, (s * 0.106, 0, 0), (0.006, 0.156, 0.018), gold)
    box(mb, (0, 0.022, 0), (0.212, 0.106, 0.008), (0.62, 0.78, 0.9, 1))
    box(mb, (0, -0.052, 0), (0.212, 0.052, 0.0084), (0.42, 0.6, 0.3, 1))
    bull, dark = (0.33, 0.19, 0.12, 1), (0.2, 0.11, 0.07, 1)
    for s in (1, -1):                                   # (the same picture either side: x runs the other way on the back)
        def bit(x, y, w, h, c, lift=0.0, turn=0.0):
            box(mb, (-x * s, y, s * (0.0055 + lift)), (w, h, 0.002), c, rot=(0, 0, -turn * s))
        bit(0.028, -0.008, 0.094, 0.05, bull)           # Ajax: mostly shoulder
        bit(-0.008, 0.006, 0.04, 0.05, bull, 0.0006)
        for x in (-0.012, 0.004, 0.05, 0.066):
            bit(x, -0.043, 0.01, 0.03, dark)
        bit(-0.034, 0.012, 0.034, 0.034, dark, 0.0012)
        bit(-0.045, 0.004, 0.014, 0.016, (0.86, 0.62, 0.6, 1), 0.0018)
        for x, t in ((-0.044, 28), (-0.02, -28)):
            bit(x, 0.035, 0.007, 0.018, CREAM, 0.0014, t)
        bit(0.078, -0.012, 0.006, 0.042, dark, 0.0004)
        bit(-0.078, -0.036, 0.022, 0.044, (0.24, 0.36, 0.62, 1))      # me, in the overalls
        bit(-0.078, -0.004, 0.026, 0.026, RED)
        bit(-0.078, 0.018, 0.017, 0.02, (0.95, 0.76, 0.64, 1))
        bit(-0.078, 0.014, 0.013, 0.004, (0.45, 0.28, 0.14, 1), 0.0008)
        bit(-0.078, 0.029, 0.032, 0.005, STRAW, 0.0008)
        bit(-0.078, 0.035, 0.018, 0.01, STRAW, 0.0008)
        bit(0.004, 0.0, 0.016, 0.016, (0.2, 0.35, 0.85, 1), 0.0018)   # and the rosette
        bit(0.004, -0.013, 0.009, 0.014, (0.2, 0.35, 0.85, 1), 0.0014)
        bit(0.004, 0.0, 0.008, 0.008, (0.98, 0.9, 0.5, 1), 0.0024)


def pencil(mb):
    """Chewed at both ends."""
    y, tooth = (0.96, 0.74, 0.16, 1), (0.8, 0.62, 0.38, 1)
    side = dict(rot=(90, 0, 0), segs=6)
    turned(mb, [(0.0, -0.09), (0.0022, -0.084)], DARK, **side)
    turned(mb, [(0.0022, -0.084), (0.0088, -0.064)], (0.86, 0.7, 0.48, 1), **side)
    turned(mb, [(0.0088, -0.064), (0.0088, 0.062)], y, **side)
    turned(mb, [(0.0092, 0.06), (0.0096, 0.063), (0.0092, 0.066), (0.0096, 0.069), (0.0092, 0.074)], BRASS, rot=(90, 0, 0), segs=12)
    turned(mb, [(0.0084, 0.074), (0.0084, 0.084), (0.006, 0.09), (0.0, 0.0905)], (0.9, 0.5, 0.5, 1), rot=(90, 0, 0), segs=12)
    for z, a in ((-0.052, 20), (-0.043, 200), (-0.047, 110), (0.05, 60), (0.042, 240), (0.053, 160)):
        t = math.radians(a)
        ball(mb, (math.sin(t) * 0.0072, math.cos(t) * 0.0072, z), 0.0036, tooth, segs=7, rings=5, scale=(1, 1, 1.3))


def rock(mb):
    """A lump off the field, all knocked-off faces."""
    rnd = random.Random(5)
    base = []
    for i in range(1, 6):
        for j in range(9):
            a, b = math.tau * (j + 0.5 * (i % 2)) / 9, math.pi * i / 6
            base.append([math.sin(b) * math.sin(a), math.cos(b), math.sin(b) * math.cos(a)])
    p = np.array([[0, 1, 0]] + base + [[0, -1, 0]], float)
    chips = [(np.array(d, float) / np.linalg.norm(d), k) for d, k in
             (((1, 0.6, 0.3), 0.8), ((-0.7, 0.8, 0.4), 0.78), ((-0.3, 0.3, -1), 0.84), ((0.2, 1, -0.5), 0.8), ((-1, -0.3, -0.2), 0.86),
              ((0.4, -0.2, 1), 0.84), ((0.1, -1, 0), 0.8))]
    for i in range(len(p)):
        p[i] *= rnd.uniform(0.95, 1.05)
        for d, k in chips:                              # a flat side: nothing sticks out past it
            over = p[i].dot(d) - k
            if over > 0:
                p[i] -= d * over
    p *= np.array([1.2, 0.86, 1.0]) * 0.125
    t = [(0, 1 + j, 1 + (j + 1) % 9) for j in range(9)]
    for i in range(4):
        for j in range(9):
            a, b, c, d = 1 + i * 9 + j, 1 + i * 9 + (j + 1) % 9, 10 + i * 9 + j, 10 + i * 9 + (j + 1) % 9
            t += [(a, b, d if i % 2 else c), (a if i % 2 else b, d, c)]
    t += [(len(p) - 1, 37 + j, 37 + (j + 1) % 9) for j in range(9)]
    for q, tri in enumerate(t):
        v = p[list(tri)]
        k = 0.9 + 0.2 * random.Random(q).random()
        c = (0.56, 0.54, 0.5, 1) if v[:, 1].mean() > -0.02 else (0.46, 0.42, 0.36, 1)      # (muddy underneath)
        n = np.cross(v[1] - v[0], v[2] - v[0])
        _push(mb, v, np.tile(n if n.dot(v.mean(axis=0)) > 0 else -n, (3, 1)), _dim(c, k), [(0, 1, 2)])


def pliers(mb):
    """Two halves, crossed at the rivet."""
    for s in (1, -1):
        lift = 0.0035 * s
        jaw = [(s * -0.004, 0.0), (s * 0.017, 0.012), (s * 0.021, 0.035), (s * 0.014, 0.075), (s * 0.007, 0.108), (s * 0.0008, 0.11), (s * 0.0008, 0.0)]
        cut(mb, jaw, 0.016, STEEL, bevel=0.003)
        cut(mb, [(s * 0.017, 0.016), (s * 0.019, 0.002), (s * -0.004, -0.028), (s * -0.021, -0.03), (s * -0.012, 0.0)], 0.013, STEEL,
            pos=(0, lift, 0), bevel=0.002)
        grip = curve([(s * -0.012, lift, -0.022), (s * -0.03, lift, -0.055), (s * -0.037, 0, -0.1), (s * -0.03, 0, -0.145), (s * -0.034, 0, -0.18)], 5)
        k = len(grip)
        wire(mb, grip, [0.0082 + 0.0022 * math.sin(math.pi * i / (k - 1)) for i in range(k)], RED, segs=10)
        ball(mb, grip[-1], 0.0084, RED, segs=10, rings=7)
        ball(mb, grip[2], 0.0112, _dim(RED, 0.75), segs=10, rings=7, scale=(1, 1, 0.6))
        for z in np.linspace(0.05, 0.1, 6):             # its teeth
            box(mb, (s * 0.0016, 0, z), (0.003, 0.0165, 0.004), _dim(STEEL, 0.6))
    turned(mb, [(0.0, -0.0115), (0.0085, -0.0115), (0.0105, -0.009), (0.0105, 0.009), (0.0085, 0.0115), (0.0, 0.0115)], _dim(STEEL, 0.8), segs=14)


def cowbell(mb):
    """Folded out of sheet brass, on what's left of its strap."""
    rows = [(-0.08, 0.079, 0.052), (-0.074, 0.076, 0.05), (-0.03, 0.066, 0.043), (0.04, 0.054, 0.035), (0.066, 0.049, 0.031), (0.078, 0.04, 0.024)]
    skin(mb, [oval((0, y, 0), a, b, 24, 4.0, "y") for y, a, b in rows], BRASS)
    wire(mb, oval((0, -0.078, 0), 0.08, 0.053, 25, 4.0, "y") + oval((0, -0.078, 0), 0.08, 0.053, 25, 4.0, "y")[:1], 0.005, _dim(BRASS, 0.85), segs=7)
    skin(mb, [oval((0, -0.0835, 0), 0.07, 0.043, 24, 4.0, "y"), oval((0, -0.0838, 0), 0.02, 0.012, 24, 4.0, "y")], (0.1, 0.08, 0.05, 1))
    turned(mb, [(0.0, -0.108), (0.015, -0.103), (0.02, -0.092), (0.015, -0.081), (0.0, -0.076)], _dim(STEEL, 0.55), segs=12)
    for s in (1, -1):
        for y in (-0.05, 0.0, 0.05):                    # the rivets down its seams
            x = 0.0715 - (y + 0.05) * 0.17
            ball(mb, (s * x, y, 0), 0.0055, _dim(BRASS, 1.15), segs=8, rings=5)
    wire(mb, arc((0, 0.07, 0), 0.03, 0, 180, 14, "xy", 0.04), 1.0, LEATHER, square=(0.007, 0.022))


def radio(mb):
    """A little red transistor with a big speaker."""
    red, dark = (0.74, 0.2, 0.16, 1), (0.16, 0.13, 0.12, 1)
    box(mb, (0, 0, 0), (0.42, 0.26, 0.13), red, r=0.026)
    box(mb, (0, 0, 0.058), (0.382, 0.222, 0.018), CREAM, r=0.008)
    face = dict(rot=(90, 0, 0))
    turned(mb, [(0.0, 0.066), (0.083, 0.066), (0.088, 0.07), (0.092, 0.066)], [dark, STEEL, STEEL], pos=(-0.092, 0, 0), segs=26, **face)
    for k in range(-3, 4):                              # the grille
        x = k * 0.023
        box(mb, (-0.092 + x, 0, 0.069), (0.008, 2 * math.sqrt(0.084 ** 2 - x * x), 0.006), (0.86, 0.8, 0.66, 1))
    box(mb, (0.097, 0.056, 0.067), (0.146, 0.062, 0.008), dark, r=0.003)
    box(mb, (0.097, 0.056, 0.07), (0.134, 0.05, 0.006), (0.98, 0.93, 0.72, 1))
    for k in range(9):
        box(mb, (0.041 + k * 0.014, 0.064 + (0.004 if k % 4 else 0), 0.0735), (0.002, 0.012 if k % 4 else 0.02, 0.001), dark)
    box(mb, (0.116, 0.056, 0.0742), (0.004, 0.048, 0.0015), RED)
    for x in (0.056, 0.138):                            # louder, and the other station
        turned(mb, [(0.026, 0.064), (0.026, 0.07), (0.021, 0.084), (0.018, 0.086), (0.0, 0.086)], [STEEL, dark, dark, STEEL], pos=(x, -0.045, 0), segs=16, **face)
        box(mb, (x, -0.034, 0.0868), (0.004, 0.014, 0.002), CREAM)
    for s in (1, -1):
        turned(mb, [(0.016, 0.0), (0.016, 0.012), (0.0, 0.012)], STEEL, pos=(s * 0.205, 0.075, 0), rot=(0, 0, -90 * s), segs=12)
        box(mb, (s * 0.14, -0.132, 0), (0.05, 0.014, 0.1), dark, r=0.004)
    wire(mb, curve([(-0.212, 0.075, 0), (-0.212, 0.13, 0), (-0.17, 0.172, 0), (0, 0.18, 0), (0.17, 0.172, 0), (0.212, 0.13, 0), (0.212, 0.075, 0)], 5),
         1.0, dark, square=(0.012, 0.026))
    a = math.radians(24)
    way = lambda d: (0.17 + math.sin(a) * d, 0.12 + math.cos(a) * d, -0.04)
    for d0, d1, r in ((0.0, 0.14, 0.006), (0.13, 0.27, 0.0045), (0.26, 0.39, 0.003)):
        wire(mb, [way(d0), way(d1)], r, STEEL, segs=8)
    ball(mb, way(0.0), 0.012, dark, segs=10, rings=6)
    ball(mb, way(0.39), 0.0075, STEEL, segs=8, rings=6)


def glasses(mb):
    """+2.5, and mended with tape."""
    shell = (0.34, 0.19, 0.1, 1)
    for s in (1, -1):
        ring = [(s * 0.053 + 0.041 * math.cos(a), 0.034 * math.sin(a), 0) for a in np.linspace(0, math.tau, 25)]
        wire(mb, ring, 0.0058, shell, segs=8)
        turned(mb, [(0.0, -0.0012), (0.0385, -0.0012), (0.0385, 0.0012), (0.0, 0.0012)], (0.7, 0.82, 0.88, 1), pos=(s * 0.053, 0, 0), rot=(90, 0, 0),
               segs=22, squash=(1, 0.82))
        for x in (-0.012, 0.004):                       # a shine on the glass, on both faces
            for z in (0.0018, -0.0018):
                box(mb, (s * 0.053 + x, 0.004, z), (0.005, 0.034, 0.0006), WHITE, rot=(0, 0, 35))
        box(mb, (s * 0.096, 0.012, 0.002), (0.012, 0.013, 0.01), shell, r=0.002)
        wire(mb, curve([(s * 0.099, 0.012, 0.004), (s * 0.1, 0.013, 0.06), (s * 0.098, 0.012, 0.1), (s * 0.095, -0.006, 0.125), (s * 0.093, -0.02, 0.134)], 4),
             [0.0036] * 13 + [0.0044] * 4, shell, segs=7)
        wire(mb, [(s * 0.016, -0.006, 0.002), (s * 0.013, -0.018, 0.01)], 0.0026, CREAM, segs=6)
    wire(mb, curve([(-0.014, 0.008, 0), (0, 0.0135, 0), (0.014, 0.008, 0)], 5), 0.0055, shell, segs=8)
    turned(mb, [(0.0, -0.011), (0.0085, -0.01), (0.0095, -0.003), (0.0085, 0.004), (0.0092, 0.01), (0.0, 0.011)], WHITE, pos=(0, 0.0125, 0), rot=(0, 0, 90), segs=9)


def bucket(mb):
    zinc, rust = (0.62, 0.65, 0.68, 1), (0.56, 0.32, 0.17, 1)
    turned(mb, [(0.0, -0.142), (0.136, -0.142), (0.139, -0.15), (0.147, -0.15), (0.148, -0.132), (0.143, -0.128), (0.156, -0.02), (0.161, -0.014),
                (0.158, -0.008), (0.163, 0.034), (0.168, 0.04), (0.165, 0.046), (0.173, 0.138)],
           [_dim(zinc, 0.7), _dim(zinc, 0.7), rust, _dim(rust, 1.15), rust, zinc, zinc, zinc, zinc, zinc, zinc, zinc], segs=26)
    turned(mb, [(0.168, 0.138), (0.145, -0.11), (0.0, -0.112)], [(0.34, 0.34, 0.34, 1), (0.3, 0.2, 0.13, 1)], segs=26)
    wire(mb, arc((0, 0.139, 0), 0.172, 0, 360, 26), 0.0068, _dim(zinc, 1.1), segs=8)
    rnd = random.Random(3)
    for k in range(9):                                  # where the zinc's gone
        a, y, r = rnd.uniform(0, math.tau), rnd.uniform(-0.1, 0.02), rnd.uniform(0.01, 0.022)
        at = 0.1435 + (y + 0.128) * 0.12
        ball(mb, (math.sin(a) * at, y, math.cos(a) * at), r, _dim(rust, rnd.uniform(0.85, 1.15)), scale=(1, 0.8, 0.12), rot=(0, math.degrees(a), 0),
             segs=10, rings=6)
    for s in (1, -1):
        box(mb, (s * 0.176, 0.122, 0), (0.011, 0.046, 0.04), zinc, r=0.003)
    hoop = arc((0, 0.128, 0), 0.186, 0, 180, 24, "xy", 0.172)
    wire(mb, hoop, 0.0055, _dim(STEEL, 0.55), segs=7)
    wire(mb, hoop[9:16], 0.014, WOOD, segs=10)


def boot(mb):
    """A green welly, size 13."""
    green, sole = (0.18, 0.4, 0.2, 1), (0.1, 0.09, 0.08, 1)
    rows = [((0, 0.3, -0.004), 0.079, 0.092), ((0, 0.18, -0.006), 0.075, 0.088), ((0, 0.08, -0.004), 0.069, 0.082), ((0, 0.02, 0.0), 0.066, 0.083),
            ((0, -0.03, 0.006), 0.068, 0.09), ((0, -0.08, 0.008), 0.069, 0.093)]
    skin(mb, [oval(c, a, b, 20, 2.2, "y") for c, a, b in rows], green)
    foot = [(-0.02, 0.066, 0.1), (0.04, 0.069, 0.094), (0.09, 0.073, 0.073), (0.14, 0.076, 0.06), (0.19, 0.073, 0.054), (0.225, 0.06, 0.045), (0.245, 0.034, 0.03)]
    skin(mb, [oval((0, -0.082, z), a, b, 20, 2.3, flat=-0.084) for z, a, b in foot], green)
    out = curve([(-0.064, -0.05), (-0.03, -0.086), (0.03, -0.086), (0.064, -0.05), (0.064, 0.04), (0.08, 0.15), (0.066, 0.22), (0.03, 0.254), (-0.03, 0.254),
                 (-0.066, 0.22), (-0.08, 0.15), (-0.064, 0.04), (-0.064, -0.05)], 3)[:-1]
    cut(mb, [(p[0], p[1]) for p in out], 0.022, sole, pos=(0, -0.089, 0), bevel=0.004)
    cut(mb, [(x, z) for x, _, z in oval((0, 0, -0.02), 0.064, 0.064, 18, 2.6, "y")], 0.018, sole, pos=(0, -0.105, 0), bevel=0.003)
    cut(mb, [(x, z) for x, _, z in oval((0, 0, 0.165), 0.074, 0.078, 18, 2.4, "y")], 0.01, sole, pos=(0, -0.104, 0), bevel=0.003)
    lip = [(x, 0.296, z) for x, _, z in oval((0, 0, -0.004), 0.081, 0.094, 24, 2.2, "y")]
    wire(mb, lip + lip[:1], 0.0085, _dim(green, 1.45), segs=8)
    skin(mb, [oval((0, 0.3015, -0.004), 0.073, 0.086, 20, 2.2, "y"), oval((0, 0.302, -0.004), 0.02, 0.022, 20, 2.2, "y")], (0.05, 0.06, 0.05, 1))
    band = [(x, 0.235, z) for x, _, z in oval((0, 0, -0.005), 0.078, 0.091, 24, 2.2, "y")]
    wire(mb, band + band[:1], 0.0035, _dim(green, 1.3), segs=6)
    wire(mb, [(0, 0.29, -0.096), (0, 0.31, -0.112), (0, 0.27, -0.114), (0, 0.24, -0.097)], 1.0, _dim(green, 0.8), square=(0.03, 0.006))


def rubber_chicken(mb):
    """Plucked, boneless, and very pleased about something."""
    skin_, foot = (0.96, 0.82, 0.34, 1), (0.94, 0.5, 0.14, 1)
    body = [(-0.14, 0.018, 0.018, 0.0), (-0.12, 0.055, 0.05, 0.0), (-0.07, 0.085, 0.072, 0.0), (-0.01, 0.09, 0.078, 0.0), (0.05, 0.075, 0.068, 0.006),
            (0.095, 0.046, 0.045, 0.02), (0.12, 0.03, 0.03, 0.04)]
    skin(mb, [oval((0, y, z), a, b, 18) for z, a, b, y in body], skin_)
    neck = curve([(0, 0.02, 0.085), (0, 0.075, 0.135), (0, 0.14, 0.142), (0, 0.2, 0.16), (0, 0.235, 0.19)], 5)
    wire(mb, neck, [0.034 - 0.012 * min(1.0, i / 12) for i in range(len(neck))], skin_, segs=12)
    ball(mb, (0, 0.243, 0.2), 0.036, skin_, scale=(0.9, 0.95, 1.2))
    for up, y in ((14, 0.244), (-20, 0.23)):            # open, and shouting
        turned(mb, [(0.017, 0.0), (0.012, 0.022), (0.0, 0.046)], foot, pos=(0, y, 0.232), rot=(90 - up, 0, 0), segs=10, squash=(1, 0.5))
    for z, h in ((0.18, 0.018), (0.2, 0.023), (0.219, 0.017)):
        ball(mb, (0, 0.276 + h * 0.3, z), h, RED, scale=(0.4, 1, 0.75), segs=10, rings=7)
    for s in (1, -1):
        ball(mb, (s * 0.009, 0.204, 0.226), 0.012, RED, scale=(0.6, 1.4, 0.7), segs=8, rings=6)
        ball(mb, (s * 0.027, 0.253, 0.214), 0.0115, WHITE, segs=10, rings=7)
        ball(mb, (s * 0.0355, 0.254, 0.219), 0.0055, DARK, segs=8, rings=5)
        skin(mb, [oval((s * (0.08 + 0.004 * k), 0.016 - 0.012 * k, 0.045 - 0.036 * k), r * 0.45, r, 12) for k, r in enumerate((0.014, 0.032, 0.034, 0.024, 0.008))],
             _dim(skin_, 0.93))
        leg = curve([(s * 0.045, -0.02, -0.1), (s * 0.055, -0.03, -0.16), (s * 0.05, -0.045, -0.215), (s * 0.062, -0.058, -0.262)], 4)
        wire(mb, leg, [0.027 - 0.016 * i / (len(leg) - 1) for i in range(len(leg))], skin_, segs=10)
        for t in (-32, 0, 32):
            b = math.radians(t)
            wire(mb, [(s * 0.062, -0.058, -0.258), (s * 0.062 + math.sin(b) * 0.05, -0.064, -0.258 - math.cos(b) * 0.05)], [0.009, 0.004], foot, segs=7)


def _blade(n, a, z0, z1, deep):
    """A key's cut edge, along z."""
    rnd = random.Random(n)
    return [(a + rnd.choice((0.0, 0.3, 0.6, 0.9)) * deep * (1 if i % 2 else 0.4), z0 + (z1 - z0) * i / 9) for i in range(10)]


def _modern_key(mb, c, n, head):
    cut(mb, [(-0.0085, -0.03), (0.0095, -0.03), (0.0095, 0.012)] + _blade(n, 0.0045, 0.016, 0.096, 0.006) + [(0.0, 0.11), (-0.0085, 0.1)], 0.0085, c, bevel=0.0012)
    for s in (1, -1):
        box(mb, (-0.003, s * 0.0043, 0.035), (0.0035, 0.0008, 0.12), _dim(c, 0.62))
    head(mb)


def _ring_of(c, r, wide, tall, n=22):
    """A flat ring to hold it by."""
    return lambda mb: wire(mb, arc((0, 0, c), r, 0, 360, n), 1.0, _KEY[0], square=(wide, tall))


_KEY = [STEEL]


def house_key(mb):
    """An ordinary front door key."""
    c = (0.74, 0.76, 0.8, 1)

    def head(mb):
        cut(mb, [(x, z) for x, _, z in oval((0, 0, -0.056), 0.036, 0.034, 22, 3.4, "y")], 0.0085, c, bevel=0.002)
        for s in (1, -1):
            wire(mb, arc((0, s * 0.0043, -0.072), 0.0085, 0, 360, 14), 0.0018, _dim(c, 0.6), segs=5)
            turned(mb, [(0.0078, 0.0), (0.0, 0.0002)], DARK, pos=(0, s * 0.0044, -0.072), rot=(0 if s > 0 else 180, 0, 0), segs=14)
            for z, w in ((-0.05, 0.036), (-0.042, 0.026)):
                box(mb, (0, s * 0.0043, z), (w, 0.0008, 0.0032), _dim(c, 0.62))
    _modern_key(mb, c, 4, head)


def tractor_key(mb):
    """In a green plastic head, on a ring with the fob."""
    green = (0.16, 0.5, 0.2, 1)
    def head(mb):
        cut(mb, [(x, z) for x, _, z in oval((0, 0, -0.058), 0.034, 0.036, 22, 2.8, "y")], 0.017, green, bevel=0.004)
        for s in (1, -1):
            cut(mb, [(x, z) for x, _, z in oval((0, 0, -0.05), 0.02, 0.017, 18, 2.4, "y")], 0.002, (0.96, 0.82, 0.2, 1), pos=(0, s * 0.0088, 0))
    _modern_key(mb, STEEL, 9, head)
    wire(mb, arc((0, 0, -0.104), 0.02, 0, 360, 20), 0.0024, STEEL, segs=6)
    cut(mb, [(x, z) for x, _, z in oval((0.0, 0, -0.146), 0.029, 0.024, 20, 3.2, "y")], 0.007, (0.96, 0.82, 0.2, 1), bevel=0.0015)
    for s in (1, -1):                                   # WORLD'S OKAYEST FARMER, if you squint
        for z, w in ((-0.137, 0.03), (-0.146, 0.04), (-0.155, 0.032)):
            box(mb, (0, s * 0.0037, z), (w, 0.0008, 0.0042), (0.12, 0.3, 0.14, 1))


def cabinet_key(mb):
    """Small and brass, the old kind: a barrel, a bit and a clover to turn it by."""
    c = (0.72, 0.52, 0.24, 1)
    side = dict(rot=(90, 0, 0), segs=12)
    turned(mb, [(0.0, -0.03), (0.0105, -0.028), (0.0105, -0.022), (0.0066, -0.019), (0.0066, 0.1), (0.0085, 0.102), (0.0085, 0.108), (0.0, 0.11)], c, **side)
    turned(mb, [(0.0066, -0.008), (0.0095, -0.005), (0.0066, -0.002)], c, **side)
    for a in (180, 60, 300):
        t = math.radians(a)
        wire(mb, arc((math.sin(t) * 0.022, 0, -0.055 + math.cos(t) * 0.022), 0.0155, 0, 360, 16), 0.0046, c, segs=8)
    ball(mb, (0, 0, -0.055), 0.0125, c, scale=(1, 0.6, 1), segs=12, rings=7)
    ball(mb, (0, 0, -0.034), 0.0085, c, segs=10, rings=6)
    cut(mb, [(0.004, 0.066), (0.032, 0.066), (0.032, 0.077), (0.022, 0.077), (0.022, 0.082), (0.032, 0.082), (0.032, 0.098), (0.004, 0.098)], 0.0075, c, bevel=0.001)


def key(mb):
    _KEY[0] = BRASS
    _modern_key(mb, BRASS, 2, _ring_of(-0.058, 0.026, 0.024, 0.0085))


def jerrycan(mb):
    """The three-handled army kind, with an X pressed into each side."""
    red, dark = (0.72, 0.14, 0.1, 1), (0.5, 0.08, 0.06, 1)
    rows = [(-0.2, 0.078, 0.145, 0.0), (-0.19, 0.088, 0.158, 0.0), (0.1, 0.088, 0.158, 0.0), (0.135, 0.087, 0.152, -0.005), (0.165, 0.08, 0.125, -0.024),
            (0.172, 0.07, 0.112, -0.03)]
    skin(mb, [oval((0, y, z), a, b, 28, 7, "y") for y, a, b, z in rows], red)
    wire(mb, [(x, -0.03, z) for x, _, z in oval((0, 0, 0), 0.0895, 0.1595, 28, 7, "y") + oval((0, 0, 0), 0.0895, 0.1595, 28, 7, "y")[:1]], 0.0035, dark, segs=6)
    for s in (1, -1):
        for a, b in (((-0.11, 0.1), (0.11, -0.15)), ((0.11, 0.1), (-0.11, -0.15))):
            wire(mb, [(s * 0.088, a[1], a[0]), (s * 0.088, (a[1] + b[1]) / 2, 0), (s * 0.088, b[1], b[0])], 0.009, dark, segs=8)
    for x in (-0.045, 0, 0.045):
        wire(mb, curve([(x, 0.16, 0.055), (x, 0.205, 0.045), (x, 0.212, 0.0), (x, 0.212, -0.06), (x, 0.205, -0.105), (x, 0.16, -0.115)], 4), 0.0095, red, segs=9)
    turned(mb, [(0.034, 0.0), (0.034, 0.035), (0.04, 0.037), (0.04, 0.06), (0.032, 0.066), (0.0, 0.067)], [dark, dark, STEEL, STEEL, STEEL], pos=(0, 0.135, 0.108),
           rot=(28, 0, 0), segs=18)
    wire(mb, [(0.0, 0.178, 0.09), (0.0, 0.205, 0.128), (0.0, 0.19, 0.162)], 1.0, _dim(STEEL, 0.6), square=(0.02, 0.006))


def egg(mb):
    prof = [(0.05 * math.sin(t) * (1 + 0.13 * math.cos(t)), -0.064 * math.cos(t)) for t in np.linspace(0, math.pi, 15)]
    turned(mb, prof, (0.93, 0.78, 0.6, 1), segs=22)
    rnd = random.Random(5)
    for _ in range(16):                                 # freckles
        t, a = rnd.uniform(0.5, 2.6), rnd.uniform(0, math.tau)
        big = rnd.uniform(0.003, 0.0055)
        r, y = 0.05 * math.sin(t) * (1 + 0.13 * math.cos(t)) - big * 0.86, -0.064 * math.cos(t)
        ball(mb, (math.sin(a) * r, y, math.cos(a) * r), big, (0.76, 0.57, 0.4, 1), segs=8, rings=6)


def sparkplug(mb):
    steel, white = (0.7, 0.72, 0.75, 1), (0.96, 0.95, 0.92, 1)
    thread = []
    for k in range(9):
        thread += [(0.0135, -0.082 + k * 0.0045), (0.0155, -0.0798 + k * 0.0045)]
    turned(mb, [(0.0, -0.082)] + thread + [(0.0145, -0.041)], _dim(steel, 0.75), segs=16)
    turned(mb, [(0.0145, -0.042), (0.026, -0.04), (0.026, -0.034), (0.02, -0.033)], steel, segs=18)
    turned(mb, [(0.0, -0.033), (0.031, -0.033), (0.034, -0.03), (0.034, -0.01), (0.031, -0.007), (0.0, -0.007)], steel, segs=6)
    turned(mb, [(0.022, -0.007), (0.022, 0.003), (0.018, 0.008), (0.0165, 0.008)], steel, segs=18)
    ribs = [(0.0165, 0.006)]
    for k in range(5):
        ribs += [(0.0165, 0.012 + k * 0.0085), (0.0185, 0.0145 + k * 0.0085), (0.0165, 0.017 + k * 0.0085)]
    turned(mb, ribs + [(0.0145, 0.06), (0.013, 0.075), (0.009, 0.078)], white, segs=18)
    turned(mb, [(0.006, 0.076), (0.006, 0.08), (0.0095, 0.081), (0.0095, 0.089), (0.007, 0.094), (0.0, 0.095)], BRASS, segs=14)
    turned(mb, [(0.0, -0.09), (0.0035, -0.09), (0.0035, -0.08)], white, segs=8)
    wire(mb, [(0.0125, -0.08, 0), (0.0125, -0.092, 0), (0.009, -0.0965, 0), (-0.002, -0.0965, 0)], 1.0, _dim(steel, 0.7), square=(0.006, 0.003))


def horseshoe(mb):
    iron, hole = (0.5, 0.5, 0.53, 1), (0.1, 0.1, 0.11, 1)
    side = [(28 - k * 13, 0.086 if k < 10 else 0.088) for k in range(18)]           # from one heel round the toe
    outer = [(math.cos(math.radians(a)) * r * 0.92, math.sin(math.radians(a)) * r) for a, r in side]
    inner = [(math.cos(math.radians(a)) * 0.055 * 0.92, math.sin(math.radians(a)) * 0.056) for a, _ in side]
    z = -0.01
    cut(mb, [(x, w + z) for x, w in outer + inner[::-1]], 0.017, iron, bevel=0.003)
    for s in (1, -1):
        for y in (1, -1):
            groove = arc((0, y * 0.0085, z), 0.0715 * 0.92, -18 if s > 0 else 198, -78 if s > 0 else 258, 10, ry=0.0715)
            wire(mb, groove, 1.0, _dim(iron, 0.6), square=(0.0085, 0.0008))
            for q in (1, 4, 7, 9):
                x, _, w = groove[q]
                box(mb, (x, y * 0.0088, w), (0.0065, 0.0012, 0.0065), hole, rot=(0, 45, 0))


def moustache(mb):
    """A handlebar, on a strip of tape."""
    brown = (0.4, 0.24, 0.12, 1)
    for s in (1, -1):
        mid = curve([(0.0, 0.004, 0), (0.028, 0.0, 0.004), (0.058, -0.014, 0.003), (0.088, -0.012, 0.0), (0.106, 0.012, 0.0), (0.098, 0.03, 0.0), (0.088, 0.026, 0.0)], 5)
        fat = [0.014, 0.018, 0.021, 0.021, 0.02, 0.019, 0.0185, 0.018, 0.017, 0.0165, 0.016, 0.0155, 0.015, 0.014, 0.013, 0.012, 0.011]
        fat += list(np.linspace(0.0105, 0.0022, len(mid) - len(fat)))
        wire(mb, [(s * x, y, z) for x, y, z in mid], fat, brown, segs=12)
        for k, lift in enumerate((-0.6, -0.2, 0.2, 0.6)):                              # combed
            for f in (1, -1):
                line = [(s * (x + 0.002), y + r * lift, z + f * r * math.sqrt(1 - lift * lift) * 1.0) for (x, y, z), r in list(zip(mid, fat))[1:-5]]
                wire(mb, line, 0.0013, _dim(brown, 1.5 if k % 2 else 0.65), segs=5)
    box(mb, (0, 0.006, 0), (0.012, 0.024, 0.024), _dim(brown, 0.85), r=0.005)


def hat(mb):
    """Straw, with a red band, the brim rolled up at the sides and a bite out of it."""
    straw, band = (0.87, 0.74, 0.44, 1), (0.66, 0.13, 0.1, 1)
    segs, rings = 44, [(0.148, 0.012), (0.17, 0.004), (0.205, 0.002), (0.245, 0.003), (0.28, 0.007), (0.298, 0.012)]

    def rim(r, y, up):
        out = []
        for j in range(segs):
            a = math.tau * j / segs
            s, c = math.sin(a), math.cos(a)
            f = (r - 0.148) / 0.15
            bite = 0.035 * f * max(0.0, 1 - abs(math.atan2(math.sin(a - 2.5), math.cos(a - 2.5))) / 0.2)
            out.append((s * (r - bite) * (0.97 - 0.05 * f), y + up + 0.055 * f * f * s * s - 0.018 * f * f * c * c, c * (r - bite) * 1.02))
        return out
    top, under = [rim(r, y, 0.0) for r, y in rings], [rim(r, y, -0.007) for r, y in rings]
    weave = [_dim(straw, k) for k in (0.92, 1.04, 0.94, 1.05, 0.95)]
    for rows, sgn in ((top, 1), (under, -1)):
        for i in range(len(rows) - 1):
            v = np.asarray(rows[i] + rows[i + 1])
            t = [q for j in range(segs) for q in ((j, (j + 1) % segs, segs + (j + 1) % segs), (j, segs + (j + 1) % segs, segs + j))]
            n = np.tile([0.0, sgn, 0.0], (len(v), 1)) - v * [1.2 * sgn, 0, 0]
            _push(mb, v, n, weave[i], t)
    wire(mb, [(x, y - 0.0035, z) for x, y, z in top[-1] + top[-1][:1]], 0.006, _dim(straw, 0.86), segs=6)
    crown = [(0.152, -0.003), (0.151, 0.05), (0.146, 0.09), (0.136, 0.122), (0.112, 0.141), (0.07, 0.143), (0.0, 0.136)]
    turned(mb, crown, [_dim(straw, k) for k in (1.0, 1.06, 0.97, 1.05, 0.98, 1.03)], segs=32, squash=(0.94, 1.06))
    turned(mb, [(r - 0.004, y - 0.004) for r, y in crown[::-1]], _dim(straw, 0.7), segs=32, squash=(0.94, 1.06))
    turned(mb, [(0.1535, 0.008), (0.156, 0.012), (0.1545, 0.042), (0.151, 0.046)], band, segs=32, squash=(0.94, 1.06))
    box(mb, (0.148, 0.028, 0), (0.012, 0.03, 0.04), _dim(band, 0.8), r=0.004)


def coffee(mb):
    """A diner mug, filled to the brim. A spoon would stand up in it."""
    cup, brew = (0.94, 0.92, 0.87, 1), (0.13, 0.065, 0.035, 1)
    turned(mb, [(0.0, -0.058), (0.034, -0.058), (0.036, -0.062), (0.042, -0.062), (0.044, -0.054), (0.0505, -0.04), (0.052, -0.02), (0.052, 0.018)], cup, segs=26)
    turned(mb, [(0.0525, 0.018), (0.0525, 0.034)], (0.7, 0.14, 0.11, 1), segs=26)
    turned(mb, [(0.052, 0.034), (0.053, 0.056), (0.051, 0.06), (0.047, 0.058), (0.0455, 0.045)], cup, segs=26)
    turned(mb, [(0.0465, 0.0475), (0.04, 0.0465), (0.0, 0.0465)], brew, segs=26)
    turned(mb, [(0.034, 0.0468), (0.031, 0.0474), (0.028, 0.0468)], (0.42, 0.26, 0.14, 1), segs=20)
    wire(mb, curve([(0.049, 0.036, 0), (0.074, 0.038, 0), (0.088, 0.018, 0), (0.084, -0.012, 0), (0.066, -0.03, 0), (0.048, -0.034, 0)], 4), 1.0, cup, square=(0.017, 0.01))


def tincan(mb):
    """Beans, once. The lid's still on, by a bit."""
    tin, label = (0.74, 0.76, 0.79, 1), (0.13, 0.42, 0.44, 1)
    ribs = [(0.0, -0.062), (0.046, -0.062), (0.0485, -0.065), (0.0505, -0.062), (0.0485, -0.057)]
    turned(mb, ribs + [(0.0485, -0.044)], tin, segs=26)
    turned(mb, [(0.0492, -0.044), (0.0492, -0.026)], CREAM, segs=26)
    turned(mb, [(0.0492, -0.026), (0.0492, 0.03)], label, segs=26)
    turned(mb, [(0.0492, 0.03), (0.0492, 0.038)], CREAM, segs=26)
    turned(mb, [(0.0485, 0.038), (0.0485, 0.056), (0.0505, 0.059), (0.0485, 0.062), (0.046, 0.059), (0.0455, 0.02), (0.0455, -0.056), (0.0, -0.057)],
           [tin, tin, tin, tin, _dim(tin, 0.6), _dim(tin, 0.4), _dim(tin, 0.4)], segs=26)
    for a in (0, 180):                                  # a bean on the front, and on the back
        t = math.radians(a)
        at = [(math.sin(t + q) * 0.0495, 0.002 + 0.011 * math.sin((q + 0.33) / 0.66 * math.pi), math.cos(t + q) * 0.0495) for q in np.linspace(-0.33, 0.33, 9)]
        wire(mb, at, [0.006, 0.0095, 0.0108, 0.0108, 0.0104, 0.0108, 0.0108, 0.0095, 0.006], (0.86, 0.44, 0.2, 1), segs=8)
    lid = [(math.sin(a) * 0.046, math.cos(a) * 0.046) for a in np.linspace(0, math.tau, 21)[:-1]]
    cut(mb, lid, 0.0022, tin, pos=(0, 0.1, -0.065), rot=(68, 0, 0))
    for y in (0.0012, -0.0012):
        wire(mb, _at(arc((0, y, 0), 0.033, 0, 360, 20), (0, 0.1, -0.065), (68, 0, 0)), 0.0011, _dim(tin, 0.75), segs=5)


def _shoe(mb, s, main, other):
    sole, x0 = (0.93, 0.89, 0.78, 1), s * 0.06
    foot = [(-0.098, 0.022, 0.03), (-0.09, 0.03, 0.05), (-0.06, 0.034, 0.057), (-0.02, 0.032, 0.05), (0.02, 0.034, 0.036), (0.055, 0.037, 0.029), (0.085, 0.032, 0.025), (0.102, 0.016, 0.016)]
    k = [main, main, other, main, main, other, other]
    skin(mb, [oval((x0, -0.014, z), a, b, 20, 2.5, flat=-0.015) for z, a, b in foot], k)
    out = [(x0 + x, z) for x, _, z in oval((0, 0, 0.002), 0.039, 0.106, 24, 2.3, "y")]
    cut(mb, out, 0.012, sole, pos=(0, -0.021, 0), bevel=0.003)
    box(mb, (x0, -0.029, -0.066), (0.058, 0.012, 0.05), LEATHER, r=0.004)
    skin(mb, [oval((x0, 0.0405, -0.055), 0.024, 0.031, 18, 2.2, "y"), oval((x0, 0.043, -0.055), 0.006, 0.008, 18, 2.2, "y")], (0.09, 0.07, 0.07, 1))
    ankle = [(x, y, z) for x, y, z in oval((x0, 0.041, -0.055), 0.0265, 0.034, 20, 2.2, "y")]
    wire(mb, ankle + ankle[:1], 0.0048, _dim(main, 1.25), segs=7)
    for q, (z, y) in enumerate(((-0.014, 0.035), (0.004, 0.0275), (0.022, 0.021))):     # laces
        w = 0.013
        wire(mb, [(x0 - w, y - 0.004, z), (x0, y + 0.0035, z + 0.002), (x0 + w, y - 0.004, z)], 0.0028, WHITE, segs=6)
    for t in (-1, 1):
        wire(mb, curve([(x0, 0.041, -0.02), (x0 + t * 0.013, 0.051, -0.014), (x0 + t * 0.02, 0.043, -0.008), (x0 + t * 0.006, 0.0385, -0.014)], 4), 0.002, WHITE, segs=5)


def shoes(mb):
    """Bowling shoes, size 13. One half's red, the other half's blue."""
    red, blue = (0.72, 0.13, 0.12, 1), (0.13, 0.27, 0.6, 1)
    _shoe(mb, -1, red, blue)
    _shoe(mb, 1, blue, red)


def shotgun(mb):
    """Ol' Bessie: two barrels, side by side, and tape where the stock split."""
    steel, wood = (0.25, 0.26, 0.29, 1), (0.42, 0.24, 0.12, 1)
    side = dict(rot=(90, 0, 0), segs=16)
    for s in (1, -1):
        turned(mb, [(0.0155, -0.0), (0.0145, 0.4), (0.0142, 0.72), (0.0108, 0.72), (0.0108, 0.66), (0.0, 0.66)], [steel, steel, _dim(steel, 1.5), DARK, (0.02, 0.02, 0.02, 1)],
               pos=(s * 0.0155, 0.012, -0.02), **side)
        wire(mb, curve([(s * 0.012, 0.022, -0.082), (s * 0.014, 0.04, -0.092), (s * 0.016, 0.046, -0.106)], 3), [0.0065] * 6 + [0.005], _dim(steel, 1.3), segs=7)
    box(mb, (0, 0.0225, 0.33), (0.009, 0.007, 0.66), _dim(steel, 0.8))
    ball(mb, (0, 0.029, 0.69), 0.0045, BRASS, segs=8, rings=6)
    skin(mb, [oval((0, y, z), a, b, 18, 3.2) for z, y, a, b in ((-0.115, 0.0, 0.018, 0.024), (-0.1, 0.0, 0.022, 0.03), (-0.02, 0.002, 0.03, 0.034), (0.0, 0.004, 0.031, 0.03))], (0.5, 0.5, 0.52, 1))
    skin(mb, [oval((0, y, z), a, b, 18, 2.4) for z, y, a, b in ((0.02, -0.012, 0.024, 0.017), (0.05, -0.016, 0.029, 0.021), (0.16, -0.015, 0.029, 0.02), (0.25, -0.01, 0.022, 0.014), (0.27, -0.006, 0.01, 0.007))], wood)
    stock = [(-0.1, -0.002, 0.017, 0.025), (-0.14, -0.018, 0.0165, 0.021), (-0.18, -0.03, 0.018, 0.024), (-0.24, -0.042, 0.02, 0.036), (-0.32, -0.058, 0.022, 0.05), (-0.375, -0.068, 0.0225, 0.056)]
    skin(mb, [oval((0, y, z), a, b, 18, 2.5) for z, y, a, b in stock], wood)
    skin(mb, [oval((0, -0.068, -0.374), 0.023, 0.057, 18, 2.6), oval((0, -0.07, -0.392), 0.0225, 0.056, 18, 2.6)], (0.1, 0.09, 0.09, 1))
    for z, y, b in ((-0.2, -0.034, 0.031), (-0.218, -0.0375, 0.0345), (-0.236, -0.041, 0.038)):
        skin(mb, [oval((0, y, z), 0.0215, b, 18, 2.5), oval((0, y - 0.0025, z - 0.016), 0.0222, b + 0.0025, 18, 2.5)], (0.72, 0.73, 0.74, 1))
    wire(mb, curve([(0, -0.028, -0.03), (0, -0.056, -0.04), (0, -0.062, -0.075), (0, -0.052, -0.105), (0, -0.028, -0.118)], 4), 1.0, _dim(steel, 1.2), square=(0.011, 0.004))
    for z in (-0.062, -0.084):
        wire(mb, curve([(0, -0.028, z), (0, -0.042, z + 0.001), (0, -0.05, z + 0.007)], 3), 0.0028, BRASS, segs=6)


def _shell(mb, x, y, z, turn=0.0):
    red = (0.76, 0.12, 0.1, 1)
    q = dict(pos=(x, y, z), rot=(90, turn, 0), segs=18)
    turned(mb, [(0.0, -0.052), (0.019, -0.052), (0.0285, -0.0515), (0.0285, -0.0465), (0.026, -0.045), (0.026, -0.014)], BRASS, **q)
    turned(mb, [(0.0, -0.053), (0.007, -0.0528)], STEEL, **q)
    turned(mb, [(0.0252, -0.014), (0.0252, 0.062), (0.022, 0.067), (0.012, 0.062), (0.0, 0.059)], [red, red, _dim(red, 0.85), _dim(red, 0.7)], **q)
    for k in range(1, 4):
        turned(mb, [(0.0255, -0.014 + k * 0.02), (0.0262, -0.012 + k * 0.02), (0.0255, -0.01 + k * 0.02)], _dim(red, 1.2), **q)


def shells(mb):
    _shell(mb, -0.039, 0, -0.004, 4)
    _shell(mb, 0.039, 0, 0.008, -6)


def plank(mb):
    """Two metres of somebody's old floor."""
    wood, grain, end = (0.66, 0.5, 0.32, 1), (0.46, 0.33, 0.2, 1), (0.8, 0.66, 0.46, 1)
    rnd = random.Random(11)
    edge = lambda z: 0.122 + 0.0035 * math.sin(z * 5.1) + 0.002 * math.sin(z * 13)
    zs = np.linspace(-1.1, 1.1, 17)
    cut(mb, [(edge(z), z) for z in zs] + [(-edge(-z), z) for z in zs[::-1]], 0.05, wood, bevel=0.005, edge=_dim(wood, 0.85))
    for z in (1.1, -1.1):
        box(mb, (0, 0, z), (0.225, 0.036, 0.0035), end)
    for y in (1, -1):
        knots = [(rnd.uniform(-0.05, 0.05), z) for z in (-0.72, -0.08, 0.55)]
        for k in range(8):                              # the grain goes round the knots
            x0 = -0.1 + k * 0.0285
            line = []
            for z in np.linspace(-1.09, 1.09, 40):
                x = x0 + 0.004 * math.sin(z * 3 + k)
                for kx, kz in knots:
                    near = math.exp(-((z - kz) / 0.075) ** 2 - ((x0 - kx) / 0.05) ** 2)
                    x += math.copysign(0.02, x0 - kx) * near
                line.append((x, y * 0.0252, z))
            wire(mb, line, 1.0, _dim(grain, rnd.uniform(0.9, 1.35)), square=(rnd.uniform(0.0025, 0.0055), 0.0012))
        for kx, kz in knots:
            ball(mb, (kx, y * 0.0245, kz), 0.014, _dim(grain, 0.65), scale=(0.75, 0.12, 1.2), segs=12, rings=5)
        for z in (-1.02, 1.02):
            for x in (-0.07, 0.07):
                turned(mb, [(0.0075, 0.0), (0.0075, 0.002), (0.0, 0.0028)], (0.42, 0.27, 0.18, 1), pos=(x, y * 0.0245, z), rot=(0 if y > 0 else 180, 0, 0), segs=10)


def _seashell(mb, c, r, color, turn):
    """A scallop, hung by its hinge."""
    t = math.radians(turn)
    R = rot_matrix(0, math.degrees(t), 0)
    ribs = 9
    for sgn in (1, -1):
        v, n, tri = [], [], []
        for i in range(6):
            f = i / 5
            for j in range(ribs * 2 + 1):
                a = math.radians(-66 + 132 * j / (ribs * 2))
                out = r * f * (1.0 + (0.045 if j % 2 else -0.045) * f)
                bulge = 0.24 * r * math.sin(math.pi * min(1.0, f * 0.8 + 0.2)) * math.cos(a * 1.1) + (0.03 * r * f if j % 2 else 0.0)
                v.append((math.sin(a) * out * 1.05, -math.cos(a) * out, sgn * max(0.0, bulge * f ** 0.4)))
                n.append((math.sin(a) * 0.6 * f + (0.3 if j % 2 else -0.3) * 0.0, -math.cos(a) * 0.6 * f, sgn))
        m = ribs * 2 + 1
        for i in range(5):
            shade = _dim(color, (1.12, 0.9, 1.06, 0.86, 1.05)[i])
            tri = [q for j in range(m - 1) for q in ((i * m + j, i * m + j + 1, (i + 1) * m + j + 1), (i * m + j, (i + 1) * m + j + 1, (i + 1) * m + j))]
            _push(mb, np.asarray(v) @ R.T + np.asarray(c), np.asarray(n) @ R.T, shade, tri)
    box(mb, (c[0], c[1] - 0.003, c[2]), (r * 0.62, r * 0.2, r * 0.16), _dim(color, 0.88), rot=(0, turn, 0), r=0.002)


def chimes(mb):
    """Seashells on strings, off a bit of driftwood. Hundreds of miles from the sea."""
    cord = (0.84, 0.8, 0.68, 1)
    wood = curve([(-0.115, 0.098, 0.004), (-0.05, 0.106, -0.006), (0.02, 0.1, 0.005), (0.07, 0.108, 0.0), (0.118, 0.1, -0.006)], 5)
    wire(mb, wood, [0.006 + 0.007 * math.sin(math.pi * (0.12 + 0.76 * i / (len(wood) - 1))) + 0.0012 * math.sin(i * 2.1) for i in range(len(wood))], (0.6, 0.52, 0.43, 1), segs=9)
    wire(mb, curve([(-0.08, 0.108, 0.0), (0.0, 0.18, 0.0), (0.082, 0.11, 0.0)], 1), 0.0022, cord, segs=5)
    wire(mb, arc((0, 0.19, 0), 0.01, 0, 360, 12, "xy"), 0.0022, BRASS, segs=6)
    pink, tan, white = (0.92, 0.66, 0.58, 1), (0.85, 0.66, 0.46, 1), (0.94, 0.9, 0.84, 1)
    for k, (x, z, ends) in enumerate(((-0.088, 0.0, ((0.02, 0.026, white, 20), (-0.07, 0.03, pink, -35))), (-0.044, -0.004, ((-0.01, 0.024, tan, 70), (-0.115, 0.028, white, 10))),
                                      (0.002, 0.002, ((0.03, 0.026, pink, -15), (-0.05, 0.026, white, 50), (-0.145, 0.033, tan, 0))), (0.046, 0.0, ((-0.022, 0.026, white, -60), (-0.105, 0.027, pink, 25))),
                                      (0.09, -0.004, ((0.015, 0.024, tan, 35), (-0.075, 0.029, white, -20))))):
        wire(mb, [(x, 0.105, z), (x, ends[-1][0], z)], 0.0016, cord, segs=5)
        for y, r, c, turn in ends:
            _seashell(mb, (x, y, z), r, c, turn)


def bottle(mb):
    """A brown long-neck, the label mostly picked off."""
    glass, label = (0.4, 0.2, 0.07, 1), (0.9, 0.85, 0.7, 1)
    turned(mb, [(0.0, -0.1), (0.04, -0.1), (0.045, -0.094), (0.0455, -0.05), (0.0455, 0.028), (0.043, 0.045), (0.035, 0.062), (0.024, 0.078), (0.0185, 0.095), (0.016, 0.128)], glass, segs=24)
    turned(mb, [(0.016, 0.128), (0.0185, 0.13), (0.0185, 0.137), (0.0165, 0.139), (0.0165, 0.146), (0.0125, 0.147), (0.0115, 0.13), (0.0, 0.129)],
           [_dim(glass, 1.25)] * 5 + [_dim(glass, 0.4)] * 2, segs=20)
    v, n, t = [], [], []
    torn = (0.018, 0.014, 0.019, 0.01, 0.016, 0.004, 0.009, -0.004, 0.001, -0.012, -0.02)
    for i, top in enumerate(torn):                      # the label, torn along the top
        a = -1.25 + 2.5 * i / (len(torn) - 1)
        for y in (-0.064, top):
            v.append((math.sin(a) * 0.0462, y, math.cos(a) * 0.0462))
            n.append((math.sin(a), 0, math.cos(a)))
    for i in range(len(torn) - 1):
        t += [(2 * i, 2 * i + 2, 2 * i + 3), (2 * i, 2 * i + 3, 2 * i + 1)]
    _push(mb, v, n, label, t)
    for y, half, h in ((-0.052, 0.95, 0.006), (-0.026, 0.62, 0.019)):
        m = [(math.sin(a) * 0.0465, y, math.cos(a) * 0.0465) for a in np.linspace(-half, half, 12)]
        wire(mb, m, 1.0, (0.62, 0.14, 0.1, 1), square=(0.0012, h))
    turned(mb, [(0.0245, 0.0775), (0.0205, 0.0885)], (0.9, 0.85, 0.7, 1), segs=22)


def fuse(mb):
    """The cartridge kind."""
    turned(mb, [(0.0265, -0.036), (0.0265, 0.036)], (0.93, 0.9, 0.82, 1), segs=22)
    turned(mb, [(0.027, -0.012), (0.027, 0.012)], (0.72, 0.15, 0.1, 1), segs=22)
    for s in (1, -1):
        turned(mb, [(0.0265, s * 0.034), (0.03, s * 0.036), (0.03, s * 0.058), (0.0275, s * 0.0625), (0.0, s * 0.063)], BRASS, segs=22)
        turned(mb, [(0.03, s * 0.043), (0.0312, s * 0.0445), (0.03, s * 0.046)], _dim(BRASS, 0.8), segs=22)
        turned(mb, [(0.0095, s * 0.0625), (0.0085, s * 0.073), (0.0, s * 0.074)], _dim(BRASS, 1.1), segs=14)


def wrench(mb):
    steel = (0.66, 0.68, 0.72, 1)
    jaw = [(-0.0095, -0.075), (0.0095, -0.075), (0.008, 0.062), (0.021, 0.075), (0.0265, 0.094), (0.021, 0.119), (0.0115, 0.124), (0.0095, 0.1), (-0.0065, 0.0935), (-0.013, 0.108),
           (-0.014, 0.125), (-0.0225, 0.113), (-0.0255, 0.093), (-0.02, 0.075), (-0.008, 0.062)]
    cut(mb, jaw, 0.011, steel, bevel=0.002)
    wire(mb, arc((0, 0, -0.092), 0.0175, 0, 360, 24), 1.0, steel, square=(0.012, 0.014))
    for s in (1, -1):
        box(mb, (0, s * 0.0055, -0.006), (0.0085, 0.0014, 0.1), _dim(steel, 0.7))


def ammo_tin(mb):
    """An army-green tin, with a lid that clamps."""
    olive, dark, yellow = (0.31, 0.36, 0.19, 1), (0.22, 0.26, 0.13, 1), (0.92, 0.78, 0.24, 1)
    box(mb, (0, -0.01, 0), (0.42, 0.24, 0.2), olive, r=0.012)
    for y in (-0.1, 0.07):
        box(mb, (0, y, 0), (0.428, 0.012, 0.208), dark, r=0.004)
    box(mb, (0, 0.122, 0), (0.445, 0.036, 0.222), _dim(olive, 1.12), r=0.008)
    wire(mb, curve([(-0.085, 0.138, 0), (-0.08, 0.176, 0), (-0.055, 0.186, 0), (0.055, 0.186, 0), (0.08, 0.176, 0), (0.085, 0.138, 0)], 3), 0.0085, dark, segs=9)
    for s in (1, -1):
        box(mb, (s * 0.085, 0.142, 0), (0.03, 0.008, 0.03), dark)
        box(mb, (s * 0.218, 0.075, 0), (0.012, 0.09, 0.06), dark, r=0.003)
        wire(mb, [(s * 0.226, 0.118, -0.022), (s * 0.23, 0.06, -0.022), (s * 0.23, 0.06, 0.022), (s * 0.226, 0.118, 0.022)], 0.0035, STEEL, segs=6)
        for x in (-0.1, -0.06, -0.02):                  # three shells stencilled on
            box(mb, (s * x, 0.006, s * 0.1012), (0.022, 0.056, 0.002), yellow)
            box(mb, (s * x, -0.034, s * 0.1012), (0.028, 0.014, 0.002), yellow)
        for y, w in ((0.018, 0.12), (-0.014, 0.09)):
            box(mb, (s * (0.02 + w / 2), y, s * 0.1012), (w, 0.014, 0.002), yellow)


def clover(mb):
    """Three leaves: a Moo-dal's as lucky as it needs to be."""
    gold, vein = (0.98, 0.79, 0.16, 1), (0.82, 0.58, 0.08, 1)
    for k in range(3):
        a = k / 3 * math.tau + 0.5
        R = rot_matrix(0, math.degrees(a), 0)
        heart = [(0.0, 0.004), (0.026, 0.024), (0.05, 0.056), (0.058, 0.084), (0.05, 0.108), (0.031, 0.119), (0.012, 0.113), (0.0, 0.098),
                 (-0.012, 0.113), (-0.031, 0.119), (-0.05, 0.108), (-0.058, 0.084), (-0.05, 0.056), (-0.026, 0.024)]
        cut(mb, heart, 0.016, gold, pos=(0, 0.02, 0), rot=(-9, math.degrees(a), 0), bevel=0.005, edge=_dim(gold, 0.9))
        for s in (1, -1):
            pts = [np.array([0, 0.021 + s * 0.0085 + 0.0155 * z / 0.1, z]) @ R.T for z in (0.012, 0.05, 0.088)]
            wire(mb, pts, 0.0026, vein, segs=6)
    wire(mb, curve([(0, 0.018, 0), (-0.02, -0.01, -0.035), (-0.02, -0.05, -0.075), (0.0, -0.075, -0.11)], 5), 0.007, _dim(gold, 0.8), segs=8)


email = page
ITEMS = {f.__name__: f for f in (page, score, photo, pencil, rock, pliers, cowbell, radio, glasses, bucket, boot, rubber_chicken, house_key, tractor_key,
                                 cabinet_key, key, jerrycan, egg, sparkplug, horseshoe, moustache, hat, coffee, tincan, shoes, shotgun, shells, plank, chimes,
                                 bottle, fuse, wrench, ammo_tin, clover)}
ITEMS["email"] = page


# --------------------------------------------------------------------------
# what there is to knock over in the yard
# --------------------------------------------------------------------------

def churn(mb, h=1.05, zinc=(0.74, 0.76, 0.79, 1)):
    """A milk churn standing on the ground, h tall."""
    dark = _dim(zinc, 0.7)
    r = h * 0.29
    prof = [(0.0, 0.0), (0.9, 0.0), (0.97, 0.03), (0.97, 0.08), (1.03, 0.09), (1.03, 0.13), (0.97, 0.14), (0.97, 0.55), (1.03, 0.56), (1.03, 0.6), (0.97, 0.61),
            (0.95, 0.68), (0.78, 0.77), (0.6, 0.82), (0.58, 0.9)]
    cols = [dark, dark, zinc, dark, dark, dark, zinc, dark, dark, dark, zinc, zinc, zinc, zinc]
    turned(mb, [(q * r, y * h) for q, y in prof], cols, segs=24)
    turned(mb, [(q * r, y * h) for q, y in ((0.58, 0.89), (0.74, 0.9), (0.76, 0.93), (0.7, 0.955), (0.4, 0.985), (0.16, 0.99), (0.15, 1.0), (0.0, 1.0))], _dim(zinc, 0.86), segs=24)
    for s in (1, -1):
        wire(mb, curve([(s * r * 0.62, h * 0.85, 0), (s * r * 0.96, h * 0.86, 0), (s * r * 1.04, h * 0.78, 0), (s * r * 0.93, h * 0.7, 0)], 4), h * 0.018, dark, segs=7)


def pail(mb):
    """One of a stack: a bucket with its handle lying on the rim."""
    zinc = (0.64, 0.67, 0.7, 1)
    turned(mb, [(0.0, 0.0), (0.185, 0.0), (0.19, 0.012), (0.205, 0.1), (0.212, 0.106), (0.208, 0.112), (0.222, 0.21), (0.229, 0.216), (0.225, 0.222), (0.24, 0.3)], zinc, segs=22)
    turned(mb, [(0.234, 0.3), (0.186, 0.012), (0.0, 0.01)], _dim(zinc, 0.55), segs=22)
    wire(mb, arc((0, 0.3, 0), 0.238, 0, 360, 24), 0.008, _dim(zinc, 1.12), segs=7)
    wire(mb, [(x, 0.302 + 0.02 * math.sin(math.radians(a)), z) for a, (x, _, z) in zip(np.linspace(0, 180, 17), arc((0, 0, 0), 0.255, 0, 180, 16))], 0.007, (0.3, 0.3, 0.32, 1), segs=6)


def dustbin(mb):
    tin = (0.45, 0.51, 0.48, 1)
    prof = [(0.0, 0.0), (0.27, 0.0), (0.275, 0.02)]
    for k in range(5):
        y = 0.1 + k * 0.155
        prof += [(0.283 + k * 0.007, y), (0.293 + k * 0.007, y + 0.012), (0.284 + k * 0.007, y + 0.024)]
    turned(mb, prof + [(0.318, 0.86)], tin, segs=26)
    wire(mb, arc((0, 0.86, 0), 0.32, 0, 360, 26), 0.012, _dim(tin, 0.85), segs=7)
    for s in (1, -1):
        wire(mb, curve([(s * 0.3, 0.7, -0.07), (s * 0.35, 0.69, -0.06), (s * 0.35, 0.69, 0.06), (s * 0.3, 0.7, 0.07)], 4), 0.011, _dim(tin, 0.6), segs=7)


def dustbin_lid(mb):
    tin = (0.42, 0.48, 0.45, 1)
    turned(mb, [(0.335, -0.03), (0.345, -0.03), (0.345, 0.005), (0.32, 0.02), (0.22, 0.055), (0.21, 0.062), (0.2, 0.06), (0.08, 0.078), (0.0, 0.08)], tin, segs=26)
    turned(mb, [(0.33, 0.0), (0.0, 0.03)][::-1], _dim(tin, 0.6), segs=26)
    wire(mb, curve([(-0.075, 0.07, 0), (-0.07, 0.115, 0), (0.07, 0.115, 0), (0.075, 0.07, 0)], 4), 0.011, _dim(tin, 0.6), segs=7)


def feedbin(mb):
    """A slope-lidded wooden bin."""
    wood, iron = (0.56, 0.41, 0.25, 1), (0.16, 0.16, 0.17, 1)
    rnd = random.Random(4)
    for k in range(5):
        for z, run in ((0.34, 0.9), (-0.34, 0.9)):
            box(mb, (0, 0.09 + k * 0.155, z), (run, 0.148, 0.035), _dim(wood, rnd.uniform(0.88, 1.12)), r=0.008)
        for x in (-0.44, 0.44):
            box(mb, (x, 0.09 + k * 0.155, 0), (0.035, 0.148, 0.66), _dim(wood, rnd.uniform(0.88, 1.12)), r=0.008)
    for x in (-0.46, 0.46):
        for z in (-0.34, 0.34):
            box(mb, (x, 0.41, z), (0.06, 0.82, 0.07), _dim(wood, 0.72), r=0.008)
    box(mb, (0, 0.4, 0), (0.85, 0.74, 0.64), (0.13, 0.09, 0.06, 1))
    for k in range(3):
        box(mb, (-0.325 + k * 0.325, 0.865, 0), (0.32, 0.035, 0.84), _dim(wood, rnd.uniform(0.95, 1.2)), rot=(5, 0, 0), r=0.008)
    for x in (-0.28, 0.28):
        box(mb, (x, 0.888, -0.14), (0.05, 0.012, 0.5), iron, rot=(5, 0, 0))
    wire(mb, curve([(-0.08, 0.6, 0.362), (-0.07, 0.6, 0.41), (0.07, 0.6, 0.41), (0.08, 0.6, 0.362)], 4), 0.012, iron, segs=7)


# what's in each heap: (its shape, where it stands, where it ends up lying, how it's turned when it does)
HEAPS = {
    "bucket": [(pail, (0, k * 0.115, 0), at, (0, turn, 86)) for k, (at, turn) in enumerate((((0.3, 0.215, 0.25), 20), ((0.62, 0.215, -0.28), 118),
                                                                                          ((0.95, 0.215, 0.18), -35), ((0.15, 0.215, -0.55), 200)))],
    "milk": [(lambda mb: churn(mb, 0.86), at, to, (0, turn, 90)) for at, to, turn in (((0, 0, 0), (-0.05, 0.257, -0.12), 170), ((0.52, 0, 0.1), (0.7, 0.257, 0.0), 35),
                                                                                    ((0.2, 0, 0.5), (0.25, 0.257, 0.8), 100))],
    "trash": [(dustbin, (0, 0, 0), (0.05, 0.325, 0), (0, 25, 90)), (dustbin_lid, (0, 0.885, 0), (-1.05, 0.035, 0.55), (0, 70, 0))],
    "feed": [(feedbin, (0, 0, 0), (0.42, 0.46, 0), (0, 0, 90))],
}


# --------------------------------------------------------------------------
# their pictures
# --------------------------------------------------------------------------

# which way round each is drawn (turn, tip, roll); the rest are seen from a bit above, turned a little
_VIEW = {
    "page": (12, -6, -6), "score": (12, -6, -6), "photo": (10, -6, -4), "glasses": (22, -14, 0), "moustache": (0, 0, 0), "chimes": (14, 0, 0),
    "house_key": (0, -90, 45), "tractor_key": (0, -90, 45), "cabinet_key": (0, -90, 45), "key": (0, -90, 45), "pliers": (0, -90, 45),
    "horseshoe": (0, -90, 180), "wrench": (0, -90, 45), "clover": (0, -80, 28), "pencil": (0, -90, 45), "plank": (28, -48, 0), "shotgun": (84, -10, 38), "shells": (150, -48, 0),
    "hat": (30, -24, 0), "boot": (118, -14, 0), "rubber_chicken": (108, -12, 0), "shoes": (140, -34, 0), "jerrycan": (62, -18, 0), "coffee": (-28, -30, 0),
    "tincan": (205, -26, 0), "bottle": (0, -8, 16), "fuse": (0, -14, 40), "sparkplug": (0, -14, 40), "egg": (0, -10, 14), "cowbell": (28, -16, 0),
    "radio": (24, -14, 0), "ammo_tin": (28, -22, 0), "bucket": (24, -24, 0), "rock": (30, -24, 0),
}


def icon(name, size=128):
    """The hotbar's picture of it: the same mesh, lit from the upper left, with a dark line round it."""
    from PIL import Image, ImageFilter
    mb = MeshBuilder()
    ITEMS[name](mb)
    v, n, c = np.concatenate(mb.v), np.concatenate(mb.n), np.concatenate(mb.c)
    t = np.concatenate(mb.t).reshape(-1, 3)
    turn, tip, roll = _VIEW.get(name, (30, -20, 0))
    R = rot_matrix(0, 0, roll) @ rot_matrix(tip, 0, 0) @ rot_matrix(0, 180 + turn, 0)
    v, n = v @ R.T, n @ R.T                             # looking along +z
    S = size * 3
    lo, hi = v[:, :2].min(0), v[:, :2].max(0)
    k = S * 0.86 / max(hi - lo)
    p = np.stack([(v[:, 0] - (lo[0] + hi[0]) / 2) * k + S / 2, S / 2 - (v[:, 1] - (lo[1] + hi[1]) / 2) * k], 1)
    light = np.array([-0.45, 0.62, -0.64])
    light /= np.linalg.norm(light)
    # a z-buffer, a triangle at a time
    rgb, depth = np.zeros((S, S, 3)), np.full((S, S), 1e9)
    shade = np.clip(n @ light, 0, 1) * 0.72 + 0.42 + 0.1 * np.clip(n[:, 1], 0, 1)
    glint = np.clip((n @ ((light + [0, 0, -1]) / np.linalg.norm(light + [0, 0, -1]))), 0, 1) ** 26 * 0.3
    lit = np.clip(c[:, :3] * shade[:, None] + glint[:, None], 0, 1)
    for a, b, d in t:
        P = p[[a, b, d]]
        x0, y0 = np.maximum(np.floor(P.min(0)).astype(int), 0)
        x1, y1 = np.minimum(np.ceil(P.max(0)).astype(int) + 1, S)
        if x1 <= x0 or y1 <= y0:
            continue
        den = (P[1, 1] - P[2, 1]) * (P[0, 0] - P[2, 0]) + (P[2, 0] - P[1, 0]) * (P[0, 1] - P[2, 1])
        if abs(den) < 1e-9:
            continue
        X, Y = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
        u = ((P[1, 1] - P[2, 1]) * (X - P[2, 0]) + (P[2, 0] - P[1, 0]) * (Y - P[2, 1])) / den
        w = ((P[2, 1] - P[0, 1]) * (X - P[2, 0]) + (P[0, 0] - P[2, 0]) * (Y - P[2, 1])) / den
        q = 1 - u - w
        z = u * v[a, 2] + w * v[b, 2] + q * v[d, 2]
        on = (u >= -1e-3) & (w >= -1e-3) & (q >= -1e-3) & (z < depth[y0:y1, x0:x1])
        if on.any():
            depth[y0:y1, x0:x1][on] = z[on]
            rgb[y0:y1, x0:x1][on] = u[on, None] * lit[a] + w[on, None] * lit[b] + q[on, None] * lit[d]
    solid = Image.fromarray(((depth < 1e8) * 255).astype("uint8"))
    pic = Image.fromarray((rgb * 255).astype("uint8")).convert("RGBA")
    pic.putalpha(solid)
    line = solid.filter(ImageFilter.MaxFilter(13)).filter(ImageFilter.GaussianBlur(2))
    out = Image.new("RGBA", (S, S), (26, 20, 16, 0))
    out.putalpha(line)
    out.alpha_composite(pic)
    return out.resize((size, size), Image.LANCZOS)
