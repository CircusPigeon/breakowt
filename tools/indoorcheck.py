"""Indoor lighting check: the inside of each building looks the same on low graphics as on high.

Low draws no sun shadow map. Without one the shader had nothing to say a room was roofed over, so the sun lit every
inside as if it were outdoors: walls facing the sun bright next to walls in shade, the bathroom floor white. Each
view below is drawn on low and on high at noon, and the mean brightness of the picture compared (the brightness
over the whole frame; a sunlit wall indoors moves it a lot). Fails when low is more than MAX_DIFF brighter or
darker than high. The same indoor boxes make the light from below indoors a floor's rather than the field's
green: the farmhouse's ceiling and the inside of the barn's roof are checked for an olive cast on both settings.

    xvfb-run -a python tools/indoorcheck.py [OUT_DIR]
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: E402
import windowcheck as WC  # noqa: E402

MAX_DIFF = 0.12
VIEWS = {
    "barn": ((22, 1.6, -6), (10, 6, -2)),
    "barn loft": ((24, 4.8, 6), (10, 9, 2)),
    "cowshed": ((-50, 1.6, -6), (-66, 5, -4)),
    "tool shed": ((-6, 1.6, -20), (-12, 3.3, -25)),
    "hen house": ((-27.5, 1.3, 35.5), (-29, 2, 33)),
    "farmhouse living room": ((55, 1.9, 37), (46, 2.3, 33)),
    "farmhouse kitchen": ((60, 1.9, 38), (67.5, 1.6, 32)),
    "farmhouse bathroom": ((63, 1.9, 43), (67.5, 1.4, 47.5)),
    "processing plant": ((60, 1.6, -36), (74, 3.5, -46)),
}
CEILINGS = {"farmhouse ceiling": ((56, 1.8, 36), (56.5, 4.0, 36.4)), "barn roof inside": ((22, 4.8, 2), (22, 12, 3))}


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="indoor_"))
    out.mkdir(parents=True, exist_ok=True)
    from PIL import Image
    app, g = harness.boot(size=(WC.W, WC.H), fps=30)
    from ursina import camera
    g.story.start(1)
    harness.step(app, 40)
    g.runner.stop_all()
    g.busy = g.cutscene = g.in_dialogue = False
    g.state = "play"
    g.ui.set_fade(0.0)
    camera.ui.enabled = False
    g.set_time("noon")
    g.player.frozen = g.player.look_frozen = True
    grab = str(out / "_grab.png")
    shots = {}
    for q, scale in (("low", 0.5), ("high", 1.0)):
        WC.set_quality(g, q, scale)
        harness.step(app, 4)
        for name, (eye, look) in list(VIEWS.items()) + list(CEILINGS.items()):
            g.player.teleport(eye[0], 0, eye[2])
            g.cam_set(eye, look)
            app.step()
            app.step()
            img = WC.grab(app, grab)
            shots[(q, name)] = img
            Image.fromarray(img.astype(np.uint8)).save(out / f"{q}_{name.replace(' ', '_')}.png")
    fails = []

    def check(ok, what):
        print(("ok   " if ok else "FAIL ") + what, flush=True)
        if not ok:
            fails.append(what)
    for name in VIEWS:
        lo, hi = shots[("low", name)].mean(), shots[("high", name)].mean()
        d = (lo - hi) / max(hi, 1.0)
        check(abs(d) <= MAX_DIFF, f"{name}: low {lo:.1f}, high {hi:.1f} ({d * 100:+.0f}%)")
    for name in CEILINGS:
        for q in ("low", "high"):
            img = shots[(q, name)]
            c = img[WC.H // 2 - 80:WC.H // 2 + 80, WC.W // 2 - 120:WC.W // 2 + 120].reshape(-1, 3).mean(axis=0)
            # red and green well over blue: the field's olive bounced onto a ceiling (it was (96, 90, 47) in the
            # farmhouse, 0.56 by this measure; neutral warm light gives about 0.2)
            cast = (min(c[0], c[1]) - c[2]) / max(1.0, c.mean())
            check(cast < 0.3, f"{name} ({q}): mean colour {tuple(int(v) for v in c)}, olive cast {cast:.2f} (under 0.3)")
    try:
        os.remove(grab)
    except OSError:
        pass
    print(f"{len(fails)} failing; pictures in {out}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
