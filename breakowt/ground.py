"""The ground: where the grass is worn through to dirt and mud, painted into one picture of the farm from above.

The paths used to be brown rectangles laid on a green sheet. Now the ground is one mesh, and its shader (GROUND_SHADER)
looks each point up in the picture made here:
  red    how far into the dirt a point is (0.5 is the edge; it goes from 0 to 1 over RAMP metres)
  green  the same for mud
  blue   wheel ruts
The shader adds the last few centimetres of raggedness itself. World.build_scenery asks worn() where to put the tufts.
What the ground sounds like underfoot is still the plain rectangles in World.build_zones."""
from __future__ import annotations

import numpy as np

HALF, SIZE = 100.0, 1024        # the picture covers this far each way, in this many pixels (0.2 m each). Past it the edge
#                                 pixels carry on: that's how the drive goes on north to the horizon
RAMP = 4.0

# x0, x1, z0, z1, how round the corners are
DIRT = [
    (-3.3, 3.3, -14.0, 140.0, 0.5),         # the drive
    (0.0, 76.5, 20.3, 25.7, 1.5),           # ...to the house
    (68.3, 77.7, 22.0, 43.5, 2.0),          # ...and where the pickup stands
    (-15.5, 39.5, -45.5, -12.0, 5.0),       # the yard
    (36.0, 55.5, -45.5, -30.5, 3.0),        # ...as far as the plant
]
# the flowerbed by the house, dug over
BED = (38.0, 44.0, 21.0, 27.0, 0.8)
MUD = [(-29.5, -18.5, -39.5, -28.5, 5.0), (-59.5, -44.5, -17.8, -12.2, 2.6)]
# where cows walk: (from, to), bare in places
TRAILS = [((-20.0, -34.0), (-33.0, -27.0)), ((-33.0, -27.0), (-50.0, -16.0)), ((-33.0, -27.0), (-46.0, -39.0)),
          ((-50.0, -16.0), (-66.0, -30.0)), ((-20.0, -34.0), (-13.0, -34.0))]
# wheels: along z at x (from, to), or along x at z
RUTS_Z = [(0.0, 27.0, 140.0), (0.0, -14.0, 19.0)]
RUTS_X = [(23.0, 6.0, 66.0)]

_made = {}


def _soft_noise(rng, metres):
    """Smooth noise, about -1 to 1, with lumps this many metres across."""
    n = max(4, int(2 * HALF / metres))
    small = rng.uniform(-1, 1, (n + 2, n + 2))
    t = np.linspace(0, n, SIZE, endpoint=False)
    i, f = t.astype(int), t % 1.0
    f = f * f * (3 - 2 * f)
    rows = small[i] * (1 - f)[:, None] + small[i + 1] * f[:, None]
    return rows[:, i] * (1 - f) + rows[:, i + 1] * f


def _rect(X, Z, x0, x1, z0, z1, r):
    """How far outside a round-cornered rectangle each point is (less than 0: inside)."""
    qx, qz = np.abs(X - (x0 + x1) / 2) - (x1 - x0) / 2 + r, np.abs(Z - (z0 + z1) / 2) - (z1 - z0) / 2 + r
    return np.hypot(np.maximum(qx, 0), np.maximum(qz, 0)) + np.minimum(np.maximum(qx, qz), 0) - r


def _join(a, b, k=3.0):
    """The nearer of two shapes, run together where they meet: junctions flare out, as wheels cut the corner."""
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b * (1 - h) + a * h - k * h * (1 - h)


def paint():
    """The picture, north at the top. (It takes a few seconds: texgen makes it once and keeps it with the textures.)"""
    from PIL import Image
    from .world import COOP_RUN, POND
    rng = np.random.default_rng(47)
    at = (np.arange(SIZE) + 0.5) / SIZE * 2 * HALF - HALF
    X, Z = np.meshgrid(at.astype(np.float32), at.astype(np.float32))
    big, mid, small = _soft_noise(rng, 9.0), _soft_noise(rng, 3.2), _soft_noise(rng, 1.1)
    rough = 0.55 * big + 0.4 * mid + 0.15 * small
    d = _rect(X, Z, *DIRT[0])
    for r in DIRT[1:]:
        d = _join(d, _rect(X, Z, *r))
    d = np.minimum(d, _rect(X, Z, *COOP_RUN, 0.6))
    red = 0.5 - (d + rough) / RAMP
    # grass that's come up between the wheels, in patches
    ruts = np.zeros_like(red)
    for (c, a, b), across, along in [(r, X, Z) for r in RUTS_Z] + [(r, Z, X) for r in RUTS_X]:
        ends = np.clip((along - a) / 5.0, 0, 1) * np.clip((b - along) / 5.0, 0, 1)
        off = across - c - 0.28 * np.sin(along * 0.13) - 0.12 * mid
        ruts = np.maximum(ruts, ends * np.clip(0.6 + 0.35 * big + 0.3 * mid, 0, 1) * np.exp(-((np.abs(off) - 1.2) / 0.27) ** 2))
        strip = ends * np.exp(-((off + 0.25 * small) / (0.5 + 0.2 * mid)) ** 2) * np.clip(0.6 + 0.8 * mid + 0.6 * small, 0, 1)
        red = red - 0.95 * strip
    for (ax, az), (bx, bz) in TRAILS:
        t = np.clip(((X - ax) * (bx - ax) + (Z - az) * (bz - az)) / ((bx - ax) ** 2 + (bz - az) ** 2), 0, 1)
        off = np.hypot(X - ax - t * (bx - ax) + 0.9 * big, Z - az - t * (bz - az) + 0.9 * mid)
        red = np.maximum(red, np.clip(0.6 - off / 2.2, 0, 1) * (0.86 + 0.3 * mid))
    m = np.minimum(_rect(X, Z, *MUD[0]), _rect(X, Z, *MUD[1])) + 1.3 * big + 0.8 * mid + 0.2 * small
    cx, cz, rx, rz = POND
    pond = (np.hypot((X - cx) / (rx + 1.3), (Z - cz) / (rz + 1.3)) - 1.0) * min(rx, rz) + 0.5 * mid + 0.15 * small
    bed = _rect(X, Z, *BED) + 0.3 * mid + 0.15 * small
    green = 0.5 - np.minimum(np.minimum(m, pond), np.maximum(bed, -0.6)) / RAMP
    rgb = np.clip(np.stack([red, green, ruts], axis=2), 0, 1)[::-1]
    return Image.fromarray((rgb * 255 + 0.5).astype(np.uint8))


def wear():
    """The picture as numbers: [row along z, column along x, red green blue], 0 to 255."""
    if "wear" not in _made:
        from PIL import Image
        from .engine.assets import TEX_DIR
        with Image.open(TEX_DIR / "ground_wear.png") as im:
            _made["wear"] = np.asarray(im.convert("RGB"))[::-1]
    return _made["wear"]


def worn(x, z):
    """How bare the ground is at a point: under 0.5 there's grass, over it dirt or mud."""
    w = wear()
    i = min(SIZE - 1, max(0, int((z + HALF) / (2 * HALF) * SIZE)))
    j = min(SIZE - 1, max(0, int((x + HALF) / (2 * HALF) * SIZE)))
    return max(w[i, j, 0], w[i, j, 1]) / 255.0


def smooth(name, wrap=True):
    """A texture by name, smoothed close up too: you look down at the ground from a metre and a half."""
    from panda3d.core import SamplerState
    from .engine.assets import tex
    t = tex(name)
    if t is not None:
        t._texture.set_magfilter(SamplerState.FT_linear)
        t._texture.set_anisotropic_degree(4)
        if not wrap:
            t._texture.set_wrap_u(SamplerState.WM_clamp)
            t._texture.set_wrap_v(SamplerState.WM_clamp)
    return t


def tufts(world, rng, n):
    """Short grass along the edges of the bare ground, and thinner over the rest: [(x, z, how tall)]."""
    from .world import in_pond
    out = []
    while n > 0:
        n -= 1
        x, z = rng.uniform(-82, 82), rng.uniform(-78, 88)
        w = worn(x, z)
        if w > 0.5 or (w < 0.12 and rng.random() > 0.22) or in_pond(x, z, 0.6) or world._under_roof(x, z):
            continue
        out.append((x, z, 0.1 + 0.12 * rng.random() + (0.05 if w > 0.3 else 0.0)))
    return out
