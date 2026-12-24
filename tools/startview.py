"""Where each cow starts a co-op level, one to four of them: is there room for her, and can she see what she's looking
at? Used by shopspot.py."""
import math

EYE = 1.5


def _seg(px, pz, ax, az, bx, bz):
    """How far (px, pz) is from the line between two spots, and how far along it (0 to 1)."""
    dx, dz = bx - ax, bz - az
    t = max(0.0, min(1.0, ((px - ax) * dx + (pz - az) * dz) / (dx * dx + dz * dz)))
    return math.hypot(px - ax - dx * t, pz - az - dz * t), t


def herd(g, c):
    """Every cow standing about, by name, but the ones you play and the one who's talking."""
    out = [(k, cow.x, cow.z) for k, cow in g.cows.items() if cow.visible and cow is not c.friend]
    out += [(f"herd {i}", cow.x, cow.z) for i, cow in enumerate(c.herd_on)]
    return out


def troubles(g, c, x, z, face=None):
    """What's wrong with starting at (x, z), looking at face (a place in the plant) or else at Moocrates: a list of words."""
    w, f = g.world, c.friend
    bad = []
    if g.phys.blocked_at(x, z, 0.6):
        bad.append("something's in her way")
    cows = herd(g, c)
    for k, hx, hz in cows:
        if math.hypot(hx - x, hz - z) < 1.9:
            bad.append(f"on top of {k}")
    for sx, sz, r in w.shrubs:
        if math.hypot(sx - x, sz - z) < r + 1.0:
            bad.append("in a bush")
    if face is not None:
        return bad
    for sx, sz, r in w.shrubs:
        d, t = _seg(sx, sz, x, z, f.x, f.z)
        if d < r + 0.35 and 0.0 < t < 1.0:
            bad.append(f"a bush between her and Moocrates ({sx:.0f}, {sz:.0f})")
    for k, hx, hz in cows:
        d, t = _seg(hx, hz, x, z, f.x, f.z)
        if d < 0.9 and 0.05 < t < 0.97:
            bad.append(f"{k} between her and Moocrates")
    was, f.col.enabled = f.col.enabled, False
    near = 1.0 - 1.3 / max(1.4, math.hypot(f.x - x, f.z - z))       # (up to his nose: he's got his back to the oak)
    if not g.phys.line_of_sight((x, EYE, z), (x + (f.x - x) * near, 1.3, z + (f.z - z) * near)):
        bad.append("something between her and Moocrates")
    f.col.enabled = was
    return bad
