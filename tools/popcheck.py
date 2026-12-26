"""Nobody turns up, vanishes or jumps in plain sight in a scene. The walkthrough bot plays the story, and every frame of
every cutscene this looks at whoever's in the picture:

    python -B tools/popcheck.py [first day] [last day]

If the camera hasn't cut and the screen isn't black, then no one who's in view (and not behind something) may appear,
disappear, or move further in a frame than they could run. (In Thursday's truck scene Chuck used to come out of thin air
beside the truck, and Ethan saw it in the trailer.) Exit code 1 on failure."""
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
CUT, TURN = 0.8, 9.0            # the camera's cut away if it's moved this far (metres, degrees) in one frame
FAR, JUMP = 45.0, 0.6           # who's too far off to notice, and how far anyone can go in a frame
# not what it looks like: on the truck his place is taken by a stand-in who rides away with it, in the same spot that frame
SWAPS = {("d4_truck", "moozart", "vanishes")}


def main():
    import harness
    import trailer
    import walkthrough
    from panda3d.core import Point2, Point3
    from ursina import application, camera
    first, last = (int(a) for a in (sys.argv[1:] + ["1", "7"][len(sys.argv) - 1:])[:2])
    app, g = harness.boot(size=(320, 180), fps=30)
    bot = walkthrough.Bot(app, g, trailer.Args())
    base = application.base
    found, seen = [], {"was": None, "frames": 0}
    orig_flags = g.story.apply_world_flags

    def no_eyes():
        orig_flags()
        g.farmer.detect = False
    g.story.apply_world_flags = no_eyes

    def actors():
        out = {"Chuck": g.farmer, **g.cows}
        if getattr(g.story, "dale", None) is not None:
            out["Dale"] = g.story.dale
        return out

    def in_view(x, y, z):
        c = camera.world_position
        d = math.dist((x, y, z), (c.x, c.y, c.z))
        if d > FAR or d < 0.4:
            return False
        s = Point2()
        if not base.camLens.project(base.cam.getRelativePoint(base.render, Point3(x, y, z)), s) or abs(s.x) > 1.0 or abs(s.y) > 1.0:
            return False
        return g.phys.line_of_sight((c.x, c.y, c.z), (x, y, z), include_dynamic=False)

    def look():
        c, f = camera.world_position, camera.forward
        now = {}
        for k, a in actors().items():
            shown = bool(getattr(a, "visible", True))
            now[k] = (shown, a.x, getattr(a, "y", 0.0), a.z)
        was, seen["was"] = seen["was"], (tuple(c), tuple(f), now, g.cutscene)
        if was is None or not g.cutscene or not was[3] or g.ui.fade_alpha > 0.7:
            return
        seen["frames"] += 1
        if math.dist(was[0], tuple(c)) > CUT or sum(p * q for p, q in zip(was[1], tuple(f))) < math.cos(math.radians(TURN)):
            return
        for k, (shown, x, y, z) in now.items():
            if k not in was[2]:
                continue
            shown0, x0, y0, z0 = was[2][k]
            here, there = shown and in_view(x, y + 1.0, z), shown0 and in_view(x0, y0 + 1.0, z0)
            far = math.dist((x, y, z), (x0, y0, z0))
            what = None
            if here and not shown0:
                what = "appears"
            elif there and not shown:
                what = "vanishes"
            elif far > JUMP and (here or there):
                what = f"jumps {far:.1f} m"
            if what and (g.story.cur, k, what) not in SWAPS:
                said = " ".join(str(getattr(g.ui, "_dlg_source", "")).split())[:50] if g.in_dialogue else ""
                found.append((g.story.day, g.story.cur, k, what))
                print(f"  FAIL day {g.story.day}, {g.story.cur}: {k} {what} at ({x:.1f}, {y:.1f}, {z:.1f}), camera "
                      f"({c.x:.1f}, {c.y:.1f}, {c.z:.1f}) {said}", flush=True)
    step = app.step

    def stepped(*a, **kw):
        r = step(*a, **kw)
        look()
        return r
    app.step = stepped
    g.story.new_game(first)
    g.farmer.detect = False
    res = bot.run(last)
    print(f"days {first} to {last}: {res}; watched {seen['frames'] / 30:.0f} s of scenes", flush=True)
    print("POPCHECK", "OK" if not found else f"FAILED {len(found)}", flush=True)
    os._exit(1 if found else 0)


if __name__ == "__main__":
    main()
