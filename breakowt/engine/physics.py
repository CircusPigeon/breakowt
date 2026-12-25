"""2.5D collision: axis-aligned boxes, vertical cylinders and doors standing open on an XZ grid,
walkable floor regions (flat or ramps), named zones and line-of-sight tests.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

CELL = 8.0


@dataclass(eq=False)
class Box:
    x0: float
    x1: float
    z0: float
    z1: float
    y0: float = 0.0
    y1: float = 3.0
    enabled: bool = True
    sight: bool = True      # blocks line of sight
    solid: bool = True      # blocks movement
    tag: str = ""


@dataclass(eq=False)
class Circle:
    x: float
    z: float
    r: float
    y0: float = 0.0
    y1: float = 2.0
    enabled: bool = True
    sight: bool = True
    solid: bool = True
    tag: str = ""
    owner: object = None


# A house door on the move nudges you out of its way. A gate longer than this doesn't: the pasture's is 6 m, and it took
# whoever opened it 9 m round with it and left them in the corner behind it. It swings by, and is solid once it's stopped.
LONG_GATE = 2.5


@dataclass(eq=False)
class Leaf:
    """A door standing open, or on its way: an upright panel at any angle, from its hinge (x, z) along (dx, dz). Not
    given x0 or r, since what looks through the shapes for a box or a cylinder tells them apart by those."""
    x: float
    z: float
    length: float
    dx: float = 1.0
    dz: float = 0.0
    half: float = 0.08      # half its thickness
    y0: float = 0.0
    y1: float = 3.0
    enabled: bool = False
    sight: bool = True
    solid: bool = True
    tag: str = ""
    swinging: bool = False

    def swing(self, dx, dz, moving=False):
        d = math.hypot(dx, dz)
        self.dx, self.dz, self.swinging = dx / d, dz / d, moving

    def turn(self, deg, sign=1, moving=False):
        """The same for a model lying along x (sign: which way) with this rotation_y. Ajar doesn't count as open."""
        a = math.radians(deg)
        self.swing(math.cos(a) * sign, -math.sin(a) * sign, moving)
        self.enabled = abs(deg) > 5.0

    def off(self, x, z):
        """From the nearest point of the panel's middle line to (x, z)."""
        t = min(self.length, max(0.0, (x - self.x) * self.dx + (z - self.z) * self.dz))
        return x - self.x - self.dx * t, z - self.z - self.dz * t


@dataclass(eq=False)
class Floor:
    x0: float
    x1: float
    z0: float
    z1: float
    h0: float
    h1: float = None      # ramp end height (None = flat)
    axis: str = "z"       # ramp rises along +axis
    surface: str = "wood"
    enabled: bool = True

    def height(self, x, z):
        if self.h1 is None:
            return self.h0
        if self.axis == "z":
            t = (z - self.z0) / (self.z1 - self.z0)
        elif self.axis == "-z":
            t = (self.z1 - z) / (self.z1 - self.z0)
        elif self.axis == "x":
            t = (x - self.x0) / (self.x1 - self.x0)
        else:
            t = (self.x1 - x) / (self.x1 - self.x0)
        t = min(1.0, max(0.0, t))
        return self.h0 + (self.h1 - self.h0) * t


@dataclass(eq=False)
class Zone:
    name: str
    x0: float
    x1: float
    z0: float
    z1: float
    y0: float = -10
    y1: float = 100
    enabled: bool = True
    data: dict = field(default_factory=dict)

    def contains(self, x, z, y=0.0):
        return self.enabled and self.x0 <= x <= self.x1 and self.z0 <= z <= self.z1 and self.y0 <= y <= self.y1


class Physics:
    def __init__(self):
        self.grid: dict[tuple[int, int], list] = {}
        self.shapes: list = []
        self.dynamic: list[Circle] = []
        self.floors: list[Floor] = []
        self.zones: list[Zone] = []
        self._zone_key = None       # (list, length) the name index below was built from
        self._zone_idx: dict[str, list] = {}

    # ------------------------------------------------------------------
    def _cells(self, x0, x1, z0, z1):
        for i in range(int(math.floor(x0 / CELL)), int(math.floor(x1 / CELL)) + 1):
            for j in range(int(math.floor(z0 / CELL)), int(math.floor(z1 / CELL)) + 1):
                yield (i, j)

    def _insert(self, s, x0, x1, z0, z1):
        self.rev = getattr(self, "rev", 0) + 1     # the static set changed (World's nav leg cache goes by this)
        for c in self._cells(x0, x1, z0, z1):
            self.grid.setdefault(c, []).append(s)
        self.shapes.append(s)
        return s

    def add_box(self, x0, x1, z0, z1, y0=0.0, y1=3.0, **kw) -> Box:
        if x0 > x1:
            x0, x1 = x1, x0
        if z0 > z1:
            z0, z1 = z1, z0
        b = Box(x0, x1, z0, z1, y0, y1, **kw)
        return self._insert(b, x0, x1, z0, z1)

    def add_box_c(self, cx, cz, w, d, y0=0.0, y1=3.0, **kw) -> Box:
        return self.add_box(cx - w / 2, cx + w / 2, cz - d / 2, cz + d / 2, y0, y1, **kw)

    def add_circle(self, x, z, r, y0=0.0, y1=2.0, **kw) -> Circle:
        c = Circle(x, z, r, y0, y1, **kw)
        return self._insert(c, x - r, x + r, z - r, z + r)

    def add_leaf(self, x, z, length, y0=0.0, y1=3.0, **kw) -> Leaf:
        s = Leaf(x, z, length, y0=y0, y1=y1, **kw)
        return self._insert(s, x - length, x + length, z - length, z + length)     # wherever it swings to

    def add_dynamic(self, x, z, r, y0=0.0, y1=1.6, **kw) -> Circle:
        c = Circle(x, z, r, y0, y1, **kw)
        self.dynamic.append(c)
        return c

    def remove(self, s):
        if s in self.dynamic:
            self.dynamic.remove(s)
            return
        self.rev = getattr(self, "rev", 0) + 1
        for lst in self.grid.values():
            if s in lst:
                lst.remove(s)
        if s in self.shapes:
            self.shapes.remove(s)

    def add_floor(self, *a, **kw) -> Floor:
        f = Floor(*a, **kw)
        self.floors.append(f)
        return f

    def add_zone(self, name, x0, x1, z0, z1, **kw) -> Zone:
        z = Zone(name, min(x0, x1), max(x0, x1), min(z0, z1), max(z0, z1), **kw)
        self.zones.append(z)
        return z

    # ------------------------------------------------------------------
    def nearby(self, x0, x1, z0, z1):
        seen = set()
        for c in self._cells(x0, x1, z0, z1):
            for s in self.grid.get(c, ()):
                if id(s) not in seen:
                    seen.add(id(s))
                    yield s

    def ground(self, x, z, y_now=0.0, step=0.55):
        """Walkable height under (x,z) reachable from y_now; returns (height, surface)."""
        best, surf = 0.0, None
        for f in self.floors:
            if f.enabled and f.x0 <= x <= f.x1 and f.z0 <= z <= f.z1:
                h = f.height(x, z)
                if h <= y_now + step and h >= best:
                    best, surf = h, f.surface
        return best, surf

    def zones_at(self, x, z, y=0.0):
        return [zn.name for zn in self.zones if zn.contains(x, z, y)]

    def zones_named(self, name):
        """The zones called `name`, in the order they were added. There are hundreds of zones (every shrub and
        patch of long grass is a "hide" zone), and the interaction and hiding checks ask by name several times a
        frame, so they're indexed by name; the index is rebuilt whenever the list grows or is replaced."""
        zs = self.zones
        key = (id(zs), len(zs))
        if key != self._zone_key:
            idx = {}
            for zn in zs:
                idx.setdefault(zn.name, []).append(zn)
            self._zone_idx, self._zone_key = idx, key
        return self._zone_idx.get(name, ())

    def in_zone(self, name, x, z, y=0.0):
        for zn in self.zones_named(name):
            if zn.contains(x, z, y):
                return True
        return False

    def zone(self, name):
        zs = self.zones_named(name)
        return zs[0] if zs else None

    # ------------------------------------------------------------------
    def resolve(self, x, z, r, y=0.0, h=1.6, ignore=None, iterations=3, include_dynamic=True, climb=0.0, swept=True):
        """Push a circle (x,z,r) spanning [y, y+h] out of solid shapes. climb: shapes tagged "climb" (crates,
        bales: things with a floor on top) stop blocking once their top is within this much of y, so a walker
        can step or hop up onto them. swept: whether a door on the move takes her along with it."""
        for _ in range(iterations):
            moved = False
            for s in self.nearby(x - r, x + r, z - r, z + r):
                if not s.enabled or not s.solid or s is ignore:
                    continue
                if s.y1 <= y + 0.05 or s.y0 >= y + h:
                    continue
                if climb and s.tag == "climb" and s.y1 <= y + climb:
                    continue
                if isinstance(s, Box):
                    px = min(max(x, s.x0), s.x1)
                    pz = min(max(z, s.z0), s.z1)
                    dx, dz = x - px, z - pz
                    d2 = dx * dx + dz * dz
                    if d2 < r * r:
                        if d2 > 1e-10:
                            d = math.sqrt(d2)
                            push = r - d
                            x += dx / d * push
                            z += dz / d * push
                        else:
                            # center inside box: push out through nearest side
                            opts = [(x - s.x0 + r, -1, 0), (s.x1 - x + r, 1, 0), (z - s.z0 + r, 0, -1), (s.z1 - z + r, 0, 1)]
                            dist, sx, sz = min(opts)
                            x += sx * dist
                            z += sz * dist
                        moved = True
                elif isinstance(s, Leaf):
                    if s.swinging and (not swept or s.length > LONG_GATE):
                        continue
                    dx, dz = s.off(x, z)
                    d = math.hypot(dx, dz)
                    if d < r + s.half:
                        if d < 1e-6:            # right on its line: out to one side
                            dx, dz, d = -s.dz, s.dx, 1.0
                            push = r + s.half
                        else:
                            push = r + s.half - d
                        x += dx / d * push
                        z += dz / d * push
                        moved = True
                else:
                    dx, dz = x - s.x, z - s.z
                    d2 = dx * dx + dz * dz
                    rr = r + s.r
                    if d2 < rr * rr:
                        d = math.hypot(dx, dz)
                        if d > 0:
                            dx, dz = dx / d, dz / d
                        else:
                            # Coincident centers have no direction: use a unit vector, not a tiny divisor.
                            dx, dz = 1.0, 0.0
                        push = rr - d
                        x += dx * push
                        z += dz * push
                        moved = True
            if include_dynamic:
                for s in self.dynamic:
                    if not s.enabled or not s.solid or s is ignore or (ignore is not None and s.owner is ignore):
                        continue
                    if s.y1 <= y + 0.05 or s.y0 >= y + h:
                        continue
                    dx, dz = x - s.x, z - s.z
                    d2 = dx * dx + dz * dz
                    rr = r + s.r
                    if d2 < rr * rr:
                        d = math.hypot(dx, dz)
                        if d > 0:
                            dx, dz = dx / d, dz / d
                        else:
                            dx, dz = 1.0, 0.0
                        push = (rr - d) * 0.6
                        x += dx * push
                        z += dz * push
                        moved = True
            if not moved:
                break
        return x, z

    def move(self, x, z, dx, dz, r, y=0.0, h=1.6, ignore=None, include_dynamic=True, climb=0.0, swept=True):
        dist = math.hypot(dx, dz)
        steps = max(1, int(dist / (r * 0.5)) + 1)
        sx, sz = dx / steps, dz / steps
        for _ in range(steps):
            x, z = self.resolve(x + sx, z + sz, r, y, h, ignore, include_dynamic=include_dynamic, climb=climb,
                                swept=swept)
        return x, z

    def blocked_at(self, x, z, r, y=0.0, h=1.6):
        for s in self.nearby(x - r, x + r, z - r, z + r):
            if not s.enabled or not s.solid or s.y1 <= y + 0.05 or s.y0 >= y + h:
                continue
            if isinstance(s, Box):
                px = min(max(x, s.x0), s.x1)
                pz = min(max(z, s.z0), s.z1)
                if (x - px) ** 2 + (z - pz) ** 2 < r * r:
                    return True
            elif isinstance(s, Leaf):
                if math.hypot(*s.off(x, z)) < r + s.half:
                    return True
            else:
                if (x - s.x) ** 2 + (z - s.z) ** 2 < (r + s.r) ** 2:
                    return True
        return False

    # ------------------------------------------------------------------
    @staticmethod
    def _seg_box(p0, p1, b: Box):
        """Slab test: does segment p0->p1 (3D) hit box b? returns t or None."""
        tmin, tmax = 0.0, 1.0
        for a, lo, hi in ((0, b.x0, b.x1), (1, b.y0, b.y1), (2, b.z0, b.z1)):
            d = p1[a] - p0[a]
            if abs(d) < 1e-9:
                if p0[a] < lo or p0[a] > hi:
                    return None
            else:
                t1 = (lo - p0[a]) / d
                t2 = (hi - p0[a]) / d
                if t1 > t2:
                    t1, t2 = t2, t1
                tmin = max(tmin, t1)
                tmax = min(tmax, t2)
                if tmin > tmax:
                    return None
        return tmin

    @classmethod
    def _seg_leaf(cls, p0, p1, s: Leaf):
        """The same against a door panel: turned to lie along the first axis, it's a box."""
        def turn(p):
            x, z = p[0] - s.x, p[2] - s.z
            return x * s.dx + z * s.dz, p[1], z * s.dx - x * s.dz
        return cls._seg_box(turn(p0), turn(p1), Box(0.0, s.length, -s.half, s.half, s.y0, s.y1))

    @staticmethod
    def _seg_circle(p0, p1, c: Circle):
        x0, z0 = p0[0] - c.x, p0[2] - c.z
        dx, dz = p1[0] - p0[0], p1[2] - p0[2]
        a = dx * dx + dz * dz
        if a < 1e-12:
            return None
        b = 2 * (x0 * dx + z0 * dz)
        cc = x0 * x0 + z0 * z0 - c.r * c.r
        disc = b * b - 4 * a * cc
        if disc < 0:
            return None
        sq = math.sqrt(disc)
        t = (-b - sq) / (2 * a)
        if t < 0:
            t = (-b + sq) / (2 * a)
            if cc < 0:
                t = 0.0
        if t < 0 or t > 1:
            return None
        y = p0[1] + (p1[1] - p0[1]) * t
        if c.y0 <= y <= c.y1:
            return t
        return None

    def raycast(self, p0, p1, ignore=(), sight_only=True, include_dynamic=False, walls=False):
        """First hit t in [0,1] along p0->p1, or None. walls: only what's solid and can't be seen through (not a bush, nor a
        wire fence)."""
        x0, x1 = min(p0[0], p1[0]), max(p0[0], p1[0])
        z0, z1 = min(p0[2], p1[2]), max(p0[2], p1[2])
        best = None
        for s in self.nearby(x0, x1, z0, z1):
            if not s.enabled or s in ignore or walls and not (s.sight and s.solid):
                continue
            if sight_only and not s.sight:
                continue
            if not sight_only and not s.solid:
                continue
            t = (self._seg_box if isinstance(s, Box) else self._seg_leaf if isinstance(s, Leaf) else
                 self._seg_circle)(p0, p1, s)
            if t is not None and (best is None or t < best):
                best = t
        if include_dynamic:
            for s in self.dynamic:
                if not s.enabled or s in ignore or s.owner in ignore or not s.sight:
                    continue
                t = self._seg_circle(p0, p1, s)
                if t is not None and (best is None or t < best):
                    best = t
        return best

    def line_of_sight(self, p0, p1, ignore=(), include_dynamic=True):
        return self.raycast(p0, p1, ignore, sight_only=True, include_dynamic=include_dynamic) is None
