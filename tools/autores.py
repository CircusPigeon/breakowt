"""Auto resolution: low and medium draw the 3D smaller while the frame rate sags, and full size again once it's
back; high never changes. Feeds frame times straight in (the test clock can't be slow on purpose).

    xvfb-run -a python tools/autores.py
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))


def main():
    os.environ["BREAKOWT_SAVE_DIR"] = tempfile.mkdtemp(prefix="autores_")
    import harness
    from breakowt.game import QUALITY
    app, g = harness.boot(size=(1280, 720), fps=30)
    harness.step(app, 10)
    fails = []

    def check(ok, what):
        print(("ok   " if ok else "FAIL ") + what, flush=True)
        if not ok:
            fails.append(what)

    def feed(dt, secs):
        for _ in range(int(secs / dt)):
            g._auto_res(dt)

    if g.postfx is None:
        print("no post-processing on this machine: auto resolution doesn't apply", flush=True)
        os._exit(0)
    check(QUALITY["medium"]["shadow_every"] == 2, "medium redraws shadows every other frame")
    g.apply_quality("medium")
    s0 = g.postfx.scale
    feed(1 / 25, 2.1)
    check(g.auto_scale == 0.9 and g.postfx.scale < s0, f"25 fps for 2 s: a step smaller ({g.auto_scale})")
    feed(1 / 25, 12.0)
    check(g.auto_scale == 0.6, f"and no smaller than 60% ({g.auto_scale})")
    feed(1 / 45, 6.0)
    check(g.auto_scale == 0.6, f"45 fps: stays put, no flicking back and forth ({g.auto_scale})")
    feed(1 / 60, 6.5)
    check(g.auto_scale == 0.7, f"6 s at 60 fps: a step bigger ({g.auto_scale})")
    feed(1 / 60, 30.0)
    check(g.auto_scale == 1.0 and abs(g.postfx.scale - s0) < 1e-6, f"and back to full size ({g.auto_scale})")
    feed(1 / 25, 2.1)
    g.apply_quality("high")
    check(g.auto_scale == 1.0, "picking a quality by hand starts at full size")
    feed(1 / 20, 10.0)
    check(g.auto_scale == 1.0, "high never scales")
    print("AUTORES", "OK" if not fails else f"FAILED {len(fails)}", flush=True)
    os._exit(1 if fails else 0)


if __name__ == "__main__":
    main()
