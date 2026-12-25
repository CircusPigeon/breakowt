"""doorcheck.py [OUT] -- every door and gate is solid when it's open, where you see it, and none of them traps anyone.

For each of the farm's doors, and the two the co-op levels make for themselves (the cowshed's, the bathroom's):
- the solid panel lies along the door as it's drawn, and is as long;
- a cow can't walk through it from either side, and nobody sees through it;
- the doorway is as easy to get through as it was, for a cow and for Chuck;
- it opens onto nobody for good: wherever a cow can stand while it's shut, she can walk away from when it's open;
- Chuck's way through the doorway goes round it.
OUT: a folder for pictures of the barn's from a cow's eyes. Exit status 1 if anything's wrong."""
import math
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, ROOT)
os.environ.setdefault("BREAKOWT_SAVE_DIR", tempfile.mkdtemp())
import harness  # noqa: E402

COW, CHUCK = 0.55, 0.42
STEP = 0.15


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else None
    if out:
        os.makedirs(out, exist_ok=True)
    app, g = harness.boot(size=(960, 600), fps=30)
    from breakowt import coop, coopcoat
    ph, w = g.phys, g.world
    bad = []

    def check(ok, what):
        print(("ok   " if ok else "FAIL ") + what, flush=True)
        if not ok:
            bad.append(what)

    def region(x0, x1, z0, z1, y, seeds):
        """Where a cow can get to inside that square, walking from any of seeds: grid points."""
        free = {}

        def ok(c):
            if c not in free:
                x, z = c[0] * STEP, c[1] * STEP
                free[c] = x0 <= x <= x1 and z0 <= z <= z1 and not ph.blocked_at(x, z, COW - 0.01, y, 1.5)
            return free[c]
        todo = [c for c in seeds if ok(c)]
        seen = set(todo)
        while todo:
            a, b = todo.pop()
            for c in ((a + 1, b), (a - 1, b), (a, b + 1), (a, b - 1)):
                if c not in seen and ok(c):
                    seen.add(c)
                    todo.append(c)
        return seen

    def walks_out(x, z, y, now, way):
        for _ in range(40):
            if any((round(x / STEP) + i, round(z / STEP) + j) in now for i in (-1, 0, 1) for j in (-1, 0, 1)):
                return True
            x, z = ph.move(x, z, math.cos(way) * 0.07, math.sin(way) * 0.07, COW, y, 1.5, include_dynamic=False)
        return False

    def seen_line(ent, leaf):
        """The drawn door in the panel's own directions: how far it runs along it, and how far to either side."""
        from panda3d.core import GeomVertexReader
        u, v = [], []
        for path in ent.findAllMatches("**/+GeomNode"):
            m = path.getMat(app.render)
            for geom in path.node().getGeoms():
                rd = GeomVertexReader(geom.getVertexData(), "vertex")
                while not rd.isAtEnd():
                    p = m.xformPoint(rd.getData3())
                    x, z = p[0] - leaf.x, p[2] - leaf.z
                    u.append(x * leaf.dx + z * leaf.dz)
                    v.append(z * leaf.dx - x * leaf.dz)
        return min(u), max(u), min(v), max(v)

    def look_at(name, ent, col, leaf, y, set_open):
        L = leaf.length
        reach = L + 2.5
        x0, x1, z0, z1 = leaf.x - reach, leaf.x + reach, leaf.z - reach, leaf.z + reach
        mx, mz = (col.x0 + col.x1) / 2, (col.z0 + col.z1) / 2
        nx, nz = (0, 1) if col.x1 - col.x0 > col.z1 - col.z0 else (1, 0)
        # shut: everywhere a cow can be, on either side of it
        set_open(False)
        ends = [(round((mx + s * nx * 1.2) / STEP), round((mz + s * nz * 1.2) / STEP)) for s in (-1, 1)]
        shut = [region(x0, x1, z0, z1, y, [e]) for e in ends]
        set_open(True)
        u0, u1, v0, v1 = seen_line(ent, leaf)
        check(leaf.enabled and abs(u1 - L) < 0.2 and u0 > -0.3 and max(-v0, v1) < 0.45,
              f"{name}: solid where it's drawn (it runs {u0:.2f} to {u1:.2f} m along the panel's {L:.2f}, "
              f"{v0:.2f} to {v1:.2f} across)")
        # at it from both sides, all along
        through = 0
        for k in range(1, 8):
            for s in (-1, 1):
                x, z = leaf.x + leaf.dx * L * k / 8, leaf.z + leaf.dz * L * k / 8
                px, pz = x - leaf.dz * s * 0.7, z + leaf.dx * s * 0.7
                if ph.blocked_at(px, pz, COW - 0.02, y, 1.5):
                    continue                                # (something else is there)
                for _ in range(40):
                    qx, qz = px, pz
                    px, pz = ph.move(px, pz, leaf.dz * s * 0.05, -leaf.dx * s * 0.05, COW, y, 1.5, include_dynamic=False)
                    ox, oz = leaf.off(px, pz)
                    t = (px - leaf.x) * leaf.dx + (pz - leaf.z) * leaf.dz
                    if 0 < t < L and math.hypot(ox, oz) < COW:
                        through += 1
                        break
                    if t <= 0 or t >= L or math.hypot(px - qx, pz - qz) < 1e-4:
                        break
        check(not through, f"{name}: can't be walked through ({through} places)")
        hx, hz = leaf.x + leaf.dx * L / 2, leaf.z + leaf.dz * L / 2
        a, b = [(hx - leaf.dz * s * 0.3, y + 1.0, hz + leaf.dx * s * 0.3) for s in (-1, 1)]
        check(not ph.line_of_sight(a, b, include_dynamic=False), f"{name}: can't be seen through")
        # the doorway
        for who, r in (("a cow", COW), ("Chuck", CHUCK)):
            x, z = mx - nx * 1.2, mz - nz * 1.2
            for _ in range(60):
                x, z = ph.move(x, z, nx * 0.05, nz * 0.05, r, y, 1.5, include_dynamic=False)
            check(x * nx + z * nz > mx * nx + mz * nz + 1.0 and abs((x - mx) * nz) + abs((z - mz) * nx) < 0.35,
                  f"{name}: {who} walks straight through the doorway")
        # nobody shut in behind it: anywhere she could be with it shut, once she's been shoved out of its way
        now = region(x0, x1, z0, z1, y, ends)
        lost = []
        for c in shut[0] | shut[1]:
            x, z = c[0] * STEP, c[1] * STEP
            if c in now:
                continue
            for _ in range(4):
                x, z = ph.resolve(x, z, COW, y, 1.5, include_dynamic=False)
            # (it can leave her in a tight spot, against a barrel: that's all right if she can walk out of it)
            if not any(walks_out(x, z, y, now, k * math.pi / 8) for k in range(16)):
                lost.append((round(x, 1), round(z, 1)))
        check(not lost, f"{name}: nowhere to get stuck behind it ({len(lost)} spots {lost[:4]})")

    g.story.start(0)
    harness.step(app, 20)
    for k, d in w.doors.items():
        if k == "hen_door":                 # (it's a hatch: hens only, and it's off the ground)
            continue
        look_at(k, d.pivot, d.col, d.leaf, d.leaf.y0, lambda o, d=d: (d.set_open(o, instant=True), d.update(0.0)))
        # Chuck's way from one side to the other
        cx, cz = d.center()
        nx, nz = (0, 1) if d.along == "x" else (1, 0)
        legs = [e for e, lv in w.edge_leaves.items() if d.leaf in lv and e[0] < e[1]]
        for s in (-1, 1):
            a = (cx - s * nx * 3, d.leaf.y0, cz - s * nz * 3)
            b = (cx + s * nx * 3, d.leaf.y0, cz + s * nz * 3)
            if ph.blocked_at(a[0], a[2], 0.45, a[1] + 0.1, 1.7) or ph.blocked_at(b[0], b[2], 0.45, b[1] + 0.1, 1.7):
                continue
            path = [a] + w.find_path(a, b, w.doors)
            hit = [i for i in range(len(path) - 1) if not w._segment_clear(path[i], path[i + 1], r=0.4)]
            check(not hit, f"{k}: Chuck's way {'in' if s > 0 else 'out'} goes round it ({len(path) - 1} legs; "
                  f"{len(legs)} of the farm's paths cross it)")
        d.set_open(False, instant=True)
        d.update(0.0)

    # every door open at once: Chuck can still get anywhere he could
    def reach():
        n = len(w.nav_nodes)
        return {(i, j) for i in range(n) for j in range(n) if w._astar(i, j, w.doors, set()) is not None}
    was = reach()
    for d in w.doors.values():
        d.set_open(True, instant=True)
    gone = was - reach()
    check(len(was) > 500 and not gone, f"every door open: Chuck can still get everywhere ({len(was)} ways, {len(gone)} lost "
          f"{[(w.nav_nodes[i], w.nav_nodes[j]) for i, j in sorted(gone)[:3]]})")
    # and by a sensible way: out of the barn and round either corner of it was 60 m once its doors had to be gone round
    for end in ((36.0, -9.0), (8.0, -9.0)):
        way = [(22.0, -14.0)] + [(q[0], q[2]) for q in w.find_path((22.0, 0.0, -14.0), (end[0], 0.0, end[1]))]
        m = sum(math.dist(a, b) for a, b in zip(way, way[1:]))
        check(m < 25.0, f"the barn's doors open: {m:.0f} m from the doorway to {end}")
    for d in w.doors.values():
        d.set_open(False, instant=True)

    def opened_by_her():
        """The pasture gate, opened by a cow standing at its bolt: she's still there after, not round the back of it."""
        d = g.world.doors["pasture_gate"]
        for x, z in ((-16.9, -32.6), (-16.9, -34.0), (-16.4, -35.5)):
            d.set_open(False, instant=True)
            g.player.teleport(x, 0, z, 270)
            harness.step(app, 5)
            d.set_open(True)
            harness.step(app, 45)
            gone = math.hypot(g.player.x - x, g.player.z - z)
            check(gone < 1.0, f"opening the pasture gate from ({x}, {z}) leaves her where she was ({gone:.1f} m)")
        d.set_open(False, instant=True)

    opened_by_her()

    def level(lv):
        if g.coop is None:
            coop.begin(g, "solo", level=lv)
        else:
            g.coop._host_level(lv, "intro")
        for _ in range(4000):
            app.step()
            if g.coop is not None and g.coop.phase == "play" and g.coop.gs.get("lv") == lv and g.ui.card_alpha < 0.01:
                g.coop.chuck.set_on(False)
                return g.coop
        raise TimeoutError(f"level {lv}")

    if out:
        c = level(1)                        # the one with the barn open
        g.env.set_preset("morning")
        for n, (x, z, yaw) in enumerate(((15.6, -12.6, 90.0), (28.4, -12.6, 270.0))):
            g.player.teleport(x, 0.0, z, yaw)
            from ursina import held_keys
            held_keys["w"] = 1
            for _ in range(60):
                app.step()
            held_keys["w"] = 0
            leaf = w.doors[("barn_left", "barn_right")[n]].leaf
            check(math.hypot(*leaf.off(g.player.x, g.player.z)) > COW, f"stopped by the barn door ({g.player.x:.2f}, {g.player.z:.2f})")
            harness.shot(app, os.path.join(out, f"door_{n}"))
    c = level(5)                            # the bathroom in his house
    own = c._own()

    def bathroom(o):
        own.bdoor.rotation_y, own.bcol.enabled = coopcoat.BATH_OPEN if o else 0.0, not o
        own.bleaf.turn(own.bdoor.rotation_y)
    look_at("bathroom", own.bdoor, own.bcol, own.bleaf, own.bleaf.y0, bathroom)
    if out:
        bathroom(True)
        g.env.set_preset("morning")
        g.cam_set((62.3, 1.9, 40.5), (65.2, 1.4, 42.6))
        for _ in range(2):
            app.step()
        bathroom(True)
        app.graphicsEngine.renderFrame()
        harness.shot(app, os.path.join(out, "door_bathroom"))
    c = level(0)

    def shed(o, i):
        lf = c.cshed["leaves"][i]
        lf.rotation_y = (100.0, -100.0)[i] if o else 0.0
        shed_leaves[i].turn(lf.rotation_y, 1 - 2 * i)
        cols[i].enabled = not o
    c.cshed["bolt"].x = coop.BOLT_DRAWN     # (they don't open till it's back)
    ph.remove(c.cshed_col)
    cols = [ph.add_box(-58.0, -52.0, -12.3, -11.9, 0.0, 3.4), ph.add_box(-52.0, -46.0, -12.3, -11.9, 0.0, 3.4)]
    shed_leaves = [ph.add_leaf(hx, -12.1, 5.95, 0.0, 3.4) for hx in (-58.0, -46.0)]
    for i in (0, 1):
        look_at(f"cowshed {i}", c.cshed["leaves"][i], cols[i], shed_leaves[i], 0.0, lambda o, i=i: shed(o, i))
    print("DOORS:", "all good" if not bad else f"{len(bad)} wrong", flush=True)
    for b in bad:
        print("FAIL " + b)
    os._exit(1 if bad else 0)


if __name__ == "__main__":
    main()
