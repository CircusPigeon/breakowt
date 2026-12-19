"""Same-spot screenshots for checking that a performance change doesn't change the picture.

    xvfb-run -a -s "-screen 0 1280x720x24" python tools/perfshots.py OUT_DIR          take the shots
    python tools/perfshots.py --compare DIR_A DIR_B                                     compare two sets

Takes the same views every run (fixed camera spots, fixed test clock): co-op level 1 and story mode, by day and at
night (with Chuck's torch and the lamps), on each graphics preset. --compare prints, per shot, the share of pixels
that differ by more than a few levels, and exits 1 if any shot differs in more than --tol of its pixels (default
0.5%: grass sway and the odd bird are allowed to wobble a pixel; a lighting or shading change is not).
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

# (name, scene, camera position, look-at point)
VIEWS = [
    ("coop1_pasture", "coop1", (-30.0, 2.2, -50.0), (-10.0, 1.0, -30.0)),
    ("coop1_yard", "coop1", (-2.0, 2.0, -40.0), (2.0, 1.5, -15.0)),
    ("coop1_shed", "coop1", (-46.0, 1.5, -2.0), (-48.0, 1.0, -8.0)),
    ("story_farm", "story", (10.0, 3.0, -10.0), (30.0, 2.0, 20.0)),
    ("story_house", "story", (-20.0, 2.0, -20.0), (-35.0, 2.0, -40.0)),
]
PRESETS = ("morning", "night")
QUALITIES = ("low", "medium", "high")


def take(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    os.environ["BREAKOWT_SAVE_DIR"] = tempfile.mkdtemp(prefix="perfshots_")
    import harness
    import perfcheck
    from perfcheck import window_size
    from ursina import camera
    from breakowt.game import aim_camera
    app, g = harness.boot(size=window_size(), fps=30)
    done = None
    for name, scene, pos, look in VIEWS:
        if scene != done:
            if done is not None:
                break           # one scene per process (see main)
            perfcheck.setup(app, g, scene)
            done = scene
            if g.coop is not None:
                g.coop.chuck.set_on(False)       # nobody walks into the picture
        for preset in PRESETS:
            g.env.set_preset(preset)
            for q in QUALITIES:
                g.apply_quality(q)
                if scene == "story":
                    # the day's script carries on (a fade, a card, a line): let it finish, unrendered
                    perfcheck.set_rendering(app, False)
                    for _ in range(30 * 60):
                        if g.ui.card_alpha < 0.01 and g.ui.fade_alpha < 0.01 and not g.cutscene \
                                and not g.in_dialogue:
                            break
                        perfcheck.tick_story(app, g)
                    perfcheck.set_rendering(app, True)
                    g.apply_quality(q)
                g.cam_detach()
                camera.position = pos
                aim_camera(look)
                for _ in range(4):
                    app.step()
                harness.shot(app, str(out / f"{name}_{preset}_{q}"))
                g.cam_attach()
    os._exit(0)


def compare(a, b, tol):
    import numpy as np
    from PIL import Image
    worst = 0.0
    names = sorted(p.name for p in Path(a).glob("*.png"))
    if not names:
        print("no shots in", a)
        return 1
    for n in names:
        pb = Path(b) / n
        if not pb.exists():
            print(f"{n}: missing in {b}")
            worst = 1.0
            continue
        x = np.asarray(Image.open(Path(a) / n).convert("RGB"), dtype=np.int16)
        y = np.asarray(Image.open(pb).convert("RGB"), dtype=np.int16)
        d = np.abs(x - y).max(axis=2)
        frac = float((d > 6).mean())
        worst = max(worst, frac)
        print(f"{n:34} {frac * 100:6.2f}% of pixels differ (max {int(d.max())})")
    ok = worst <= tol
    print("PERFSHOTS", "SAME" if ok else f"DIFFERENT (worst {worst * 100:.2f}%)")
    return 0 if ok else 1


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--compare":
        tol = 0.005
        if "--tol" in sys.argv:
            tol = float(sys.argv[sys.argv.index("--tol") + 1])
        sys.exit(compare(sys.argv[2], sys.argv[3], tol))
    if len(sys.argv) > 2 and sys.argv[2] == "--scene":
        global VIEWS
        VIEWS = [v for v in VIEWS if v[1] == sys.argv[3]]
        take(sys.argv[1])
        return
    import subprocess
    for scene in dict.fromkeys(v[1] for v in VIEWS):
        for _ in range(3):
            p = subprocess.run([sys.executable, "-B", __file__, sys.argv[1], "--scene", scene], cwd=str(ROOT))
            last = [v[0] for v in VIEWS if v[1] == scene][-1]
            if (Path(sys.argv[1]) / f"{last}_night_high.png").exists():
                break
    print("PERFSHOTS taken in", sys.argv[1])


if __name__ == "__main__":
    main()
