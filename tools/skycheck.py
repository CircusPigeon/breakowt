"""The night sky's stars are scattered, not laid out in rows (Ethan: "the stars look like a perfect grid").

    python tools/skycheck.py [SHOT_DIR]        (Linux: xvfb-run -a python ...)
    python tools/skycheck.py --picture FILE    (just measure a picture of the sky)

Looks straight up at night, picks the stars out of the picture and slides the star map over itself. Scattered stars
line up with themselves only when they haven't been moved; stars on a grid line up again at every step of it (looking
straight up, the old sky scored 0.35 of a perfect match; these score 0.07 to 0.10). Also: enough stars, some much
brighter than others, none blown up into blobs. Prints ok/FAIL per check and SKYCHECK OK / FAILED.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))


def measure(path):
    """(how many stars, how well the map lines up with itself moved, brightest tenth / faintest tenth, widest star)"""
    import numpy as np
    from PIL import Image
    from scipy import ndimage
    im = np.asarray(Image.open(path).convert("RGB"), dtype=float).max(axis=2)
    h, w = im.shape
    im = im[int(h * 0.04):int(h * 0.62), int(w * 0.18):int(w * 0.78)]       # above the snout, inside the vignette
    over = im - ndimage.median_filter(im, size=15)
    lab, n = ndimage.label(over > 7.0, structure=np.ones((3, 3)))
    if n < 20:
        return n, 1.0, 0.0, 0
    ids = np.arange(1, n + 1)
    peak = np.array(ndimage.maximum(over, lab, ids))
    order = np.argsort(-peak)
    # the brightest 90, each a soft dot, and the map of them slid over itself (only near moves: a grid seen in
    # perspective drifts out of step with itself over a long one)
    at = np.array(ndimage.center_of_mass(over, lab, ids[order[:90]]))
    m = np.zeros(im.shape)
    m[at[:, 0].astype(int), at[:, 1].astype(int)] = 1.0
    m = ndimage.gaussian_filter(m, 3.5)
    H, W = m.shape
    f = np.fft.rfft2(m, (2 * H, 2 * W))
    ac = np.fft.fftshift(np.fft.irfft2(f * np.conj(f), (2 * H, 2 * W)))
    r = 200
    near = ac[H - r:H + r + 1, W - r:W + r + 1] / ac[H, W]
    y, x = np.ogrid[-r:r + 1, -r:r + 1]
    d = np.hypot(x, y)
    # how wide the brightest are, across the part that's over half their peak
    wide = 0
    for k in order[:10]:
        cy, cx = (int(v) for v in ndimage.maximum_position(over, lab, k + 1))
        bit = over[max(0, cy - 12):cy + 13, max(0, cx - 12):cx + 13] > peak[k] / 2
        lb, _ = ndimage.label(bit)
        blob = lb == lb[min(cy, 12), min(cx, 12)]
        wide = max(wide, int(blob.any(axis=0).sum()), int(blob.any(axis=1).sum()))
    p, k = np.sort(peak), max(2, n // 10)
    return n, float(near[(d > 24) & (d < r)].max()), float(p[-k:].mean() / p[:k].mean()), wide


def main():
    if "--picture" in sys.argv:
        print("stars %d, lines up %.2f, bright/faint %.1f, widest %d px" % measure(sys.argv[-1]))
        return
    out = Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="skycheck_"))
    os.environ["BREAKOWT_SAVE_DIR"] = tempfile.mkdtemp(prefix="skycheck_save_")
    import harness
    harness.SHOTS = out
    app, g = harness.boot(size=(1440, 900), fps=30)
    fails = []

    def check(ok, what):
        print(("ok   " if ok else "FAIL ") + what, flush=True)
        if not ok:
            fails.append(what)
    from ursina import camera
    g.story.close_title_ui()
    g.ui.show_hud(False)
    g.state = "skycheck"                # nothing else moves the camera
    for preset in ("night", "predawn"):
        g.env.set_preset(preset)
        for yaw in (0.0, 65.0):
            for _ in range(8):
                camera.world_position = (-60.0, 9.0, -45.0)
                camera.world_rotation = (-75.0, yaw, 0.0)
                app.step()
            n, grid, spread, wide = measure(harness.shot(app, f"sky_{preset}_{int(yaw)}"))
            check(n >= 60 and grid < 0.2 and spread > 2.5 and wide <= 8,
                  f"{preset}, facing {yaw:.0f}: {n} stars, scattered ({grid:.2f} lined up with itself), the brightest "
                  f"{spread:.1f}x the faintest, none wider than {wide} px")
    print("SKYCHECK " + ("OK" if not fails else f"FAILED ({len(fails)})"), flush=True)
    os._exit(0 if not fails else 1)


if __name__ == "__main__":
    main()
