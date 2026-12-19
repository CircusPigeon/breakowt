"""overlapcheck.py -- no hay bale overlaps another, or a wall, fence or other solid prop, on any co-op level.

Bales come from World.hay_bale (the farm's own) and Coop.bale_boxes() (each level's: the shed hay, the lookouts,
level 2's loft bales and the steps they make). Each pair is tested for overlap (more than 2 cm in all three
directions), and each bale against the solid physics boxes that aren't bales (walls, fences, buildings, props).
Exit status 1 if anything overlaps."""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, ROOT)
os.environ.setdefault("BREAKOWT_SAVE_DIR", tempfile.mkdtemp())
import harness  # noqa: E402

TOL = 0.02


def overlap(a, b, tol=TOL):
    return (min(a[1], b[1]) - max(a[0], b[0]) > tol and min(a[3], b[3]) - max(a[2], b[2]) > tol and
            min(a[5], b[5]) - max(a[4], b[4]) > tol)


def same(a, b):
    """A collider over the same footprint as a bale (a stack's collider runs the whole stack's height)."""
    return all(abs(a[k] - b[k]) < 0.06 for k in (0, 1, 4, 5))


def main():
    app, g = harness.boot(size=(640, 360), fps=30)
    from breakowt import coop
    g.story.start(0)
    harness.step(app, 20)
    coop.begin(g, "solo", level=0)

    def wait_play():
        for _ in range(4000):
            app.step()
            if g.coop is not None and g.coop.phase == "play" and g.ui.card_alpha < 0.01:
                return
    wait_play()
    c = g.coop
    world = list(getattr(g.world, "bale_boxes", []))
    bad = 0
    for lv in range(4):
        if lv:
            c._host_level(lv, "intro")
            wait_play()
        bales = [("farm", b) for b in world] + [(f"level {lv + 1}", b) for b in c.bale_boxes()]
        for i in range(len(bales)):
            for j in range(i + 1, len(bales)):
                if overlap(bales[i][1], bales[j][1]):
                    bad += 1
                    print(f"L{lv + 1} OVERLAP bale/bale: {bales[i][0]} {tuple(round(v, 2) for v in bales[i][1])} "
                          f"x {bales[j][0]} {tuple(round(v, 2) for v in bales[j][1])}")
        solids = []
        for s in g.phys.shapes:
            if not hasattr(s, "x0") or not s.enabled or not s.solid:
                continue
            bb = (s.x0, s.x1, s.y0, s.y1, s.z0, s.z1)
            if any(same(bb, b) for _, b in bales):
                continue
            if bb[1] - bb[0] > 150 or bb[5] - bb[4] > 150:
                continue                    # the ground and the farm-wide bounds
            solids.append(bb)
        for name, b in bales:
            for s in solids:
                if overlap(b, s, 0.06) and not (s[3] - s[2] < 0.35 and s[2] < b[2] + 0.01):
                    bad += 1
                    print(f"L{lv + 1} OVERLAP bale/prop: {name} {tuple(round(v, 2) for v in b)} x "
                          f"{tuple(round(v, 2) for v in s)}")
        print(f"L{lv + 1}: {len(bales)} bales checked", flush=True)
    print("OVERLAPS:", bad, flush=True)
    os._exit(1 if bad else 0)


if __name__ == "__main__":
    main()
