"""Thursday's cattle truck drives like one. Plays the scene (d4_truck) and watches it every frame, there and back:

    python -B tools/truckcheck.py [folder for pictures]

It never slides sideways (its back axle only goes where it's pointing), never turns on the spot, never drives through
anything solid, stops with its tail to the pasture gate, and its wheels go round. (It used to do its 95 degrees to the
gate on the spot, sliding sideways as it went.) Exit code 1 on failure."""
from __future__ import annotations

import math
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
os.environ["BREAKOWT_SAVE_DIR"] = tempfile.mkdtemp()
W, NOSE, TAIL = 1.25, 4.35, 3.0


def main():
    import harness
    import trailer
    from ursina import camera
    from breakowt import lorry
    from breakowt.engine.physics import Box, Circle
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    app, g = harness.boot(size=(960, 540) if out else (320, 180), fps=30)
    d = trailer.Director(app, g, Path(tempfile.mkdtemp()))
    d.screen(False)
    fails = []

    def check(ok, what):
        print(("  ok   " if ok else "  FAIL ") + what, flush=True)
        if not ok:
            fails.append(what)

    d.start_day(4, "d4_truck")
    truck = lambda: g.story.props.get("truck")       # noqa: E731
    d.drive(lambda: truck() is not None, 60, "the truck")
    # it doesn't have to miss the ground, or what's over its roof; the gate it backs up to stands open or shut
    solid = [s for s in g.phys.shapes if getattr(s, "enabled", True) and s.y0 < 3.0 and s.y1 > 0.3 and
             isinstance(s, (Box, Circle))]

    def hits(t):
        r = math.radians(t.rotation_y)
        fx, fz = math.sin(r), math.cos(r)
        for s in solid:
            if isinstance(s, Circle):
                dx, dz = s.x - t.x, s.z - t.z
                a, b = dx * fx + dz * fz, dx * fz - dz * fx
                near = math.hypot(a - max(-TAIL, min(NOSE, a)), b - max(-W, min(W, b)))
                if near < s.r:
                    return s
                continue
            for i in range(17):             # (points down both its sides and its middle)
                a = -TAIL + (NOSE + TAIL) * i / 16
                for b in (-W, 0.0, W):
                    x, z = t.x + fx * a + fz * b, t.z + fz * a - fx * b
                    if s.x0 < x < s.x1 and s.z0 < z < s.z1:
                        return s
        return None

    gate = g.world.doors["pasture_gate"]

    def near(t, x, z):
        """How far the truck is from (x, z): 0 is touching."""
        r = math.radians(t.rotation_y)
        dx, dz = x - t.x, z - t.z
        a, b = dx * math.sin(r) + dz * math.cos(r), dx * math.cos(r) - dz * math.sin(r)
        return math.hypot(a - max(-TAIL, min(NOSE, a)), b - max(-W, min(W, b)))

    def beside(t):
        """How near it comes to Chuck, and to the gate, wherever that's swung to."""
        f = g.farmer
        a = math.radians(gate.angle)
        leaf = [(gate.hinge[0] + math.sin(a) * gate.length * i / 12, gate.hinge[1] + math.cos(a) * gate.length * i / 12)
                for i in range(13)]
        return near(t, f.x, f.z), min(near(t, x, z) for x, z in leaf)

    def leg(name, done, shots):
        """Watch it until it's done. shots: {name: when}."""
        slip = spin = 0.0
        crash, trail, spun = None, [], 0.0
        last = None
        shots = dict(shots)
        by_chuck = by_gate = 99.0
        gone, jump, was = 0, 0.0, None
        t0 = None
        frames = 0
        while not done():
            d.drive_frames(1)
            frames += 1
            if frames > 30 * 90:
                check(False, f"{name}: it gets there")
                break
            t = truck()
            if t is None:
                break
            if camera.x < 0:            # (till it cuts away to the plant)
                c, k = beside(t)
                by_chuck, by_gate = min(by_chuck, c), min(by_gate, k)
                f = g.farmer
                gone += not f.visible
                if was is not None:
                    jump = max(jump, math.hypot(f.x - was[0], f.z - was[1]))
                was = (f.x, f.z)
            r = math.radians(t.rotation_y)
            ax, az = t.x + math.sin(r) * lorry.AXLE, t.z + math.cos(r) * lorry.AXLE
            if last is not None:
                dx, dz = ax - last[0], az - last[1]
                m = math.hypot(dx, dz)
                mid = (r + last[2]) / 2
                turned = abs(math.degrees(r - last[2]) + 180) % 360 - 180
                if m > 1e-4 or abs(turned) > 1e-3:
                    t0 = frames if t0 is None else t0
                    slip = max(slip, abs(dx * math.cos(mid) - dz * math.sin(mid)))
                    spin = max(spin, abs(math.radians(turned)) - m / (lorry.TIGHTEST * 0.95))
                    spun += abs(t.wheels[0][1].rotation_x - last[3]) > 0.01
                    trail.append((t.x, t.z, t.rotation_y))
                    crash = crash or hits(t) and (hits(t), round(t.x, 1), round(t.z, 1))
            last = (ax, az, r, t.wheels[0][1].rotation_x)
            for k, when in list(shots.items()):
                if out and when(t):
                    del shots[k]
                    d.screen(True)
                    d.drive_frames(3)
                    harness_shot(k)
                    d.screen(False)
        check(len(trail) > 60, f"{name}: watched it drive ({len(trail) / 30:.1f} s)")
        check(slip < 0.02, f"{name}: it never slides sideways (at most {slip * 100:.1f} cm in a frame)")
        check(spin < 0.002, f"{name}: it never turns without going anywhere")
        check(crash is None, f"{name}: it doesn't drive through anything {crash or ''}")
        check(spun > len(trail) * 0.95, f"{name}: its wheels go round")
        # (he used to turn up out of nowhere when it stopped, and vanish when it left, and the gate opened through its tail)
        check(gone == 0 and jump < 0.3, f"{name}: Chuck's there the whole time, and never jumps ({gone} frames without him, {jump:.2f} m)")
        check(by_chuck > 0.6, f"{name}: it keeps clear of Chuck ({by_chuck:.2f} m)")
        check(by_gate > 0.3, f"{name}: and of the gate ({by_gate:.2f} m)")
        return trail

    def harness_shot(name):
        out.mkdir(parents=True, exist_ok=True)
        from panda3d.core import Filename
        from ursina import application
        application.base.win.getScreenshot().write(Filename.fromOsSpecific(str((out / (name + ".png")).resolve())))

    parked = lambda: g.in_dialogue        # noqa: E731
    way = leg("in", parked, {"1_drive": lambda t: t.z < -20, "2_swing": lambda t: t.rotation_y < 150,
                             "3_backing": lambda t: t.x < 1.0 and t.rotation_y < 105,
                             "4_there": lambda t: t.x < -11.4, "0_first": lambda t: g.ui.fade_alpha < 0.05})
    x, z, h = way[-1]
    check(math.hypot(x + 11.5, z + 35.0) < 0.05 and abs(h - 90) < 0.2, f"stopped with its tail to the gate ({x:.2f}, {z:.2f}, {h:.1f})")
    d.drive(lambda: truck().x > -11.3, 300, "the truck leaving")
    way = leg("out", lambda: truck() is None or truck().x > 48.45,
              {"5_off": lambda t: t.x > 2, "6_bend": lambda t: t.x > 24, "7_plant": lambda t: t.x > 48})
    print("TRUCKCHECK", "OK" if not fails else f"FAILED {len(fails)}", flush=True)
    os._exit(1 if fails else 0)


if __name__ == "__main__":
    main()
