"""Window check: the barn's (and every framed) window, looked at while the camera drifts slowly sideways, on each
graphics setting, drawn at the size each setting really draws the 3D at on a 1440-line screen (low 50%, and 40%
when auto resolution has stepped it all the way down; medium 75%; high full size).

Two things are measured over the window (its opening and trim, projected on screen):

  red     the share of the opening that shows barn red from outside. Through a window you should see the barn's
          brown inside; red there means a red surface inside (the doors' insides were red) or the red wall
          showing through the trim. Fails above RED_MAX.
  flicker the share of the window's pixels that flip back and forth (brighter, darker, brighter...) by a lot from
          frame to frame while the camera moves smoothly. An edge sweeping past changes a pixel once; z-fighting or
          a glazing bar thinner than a pixel breaking up flips it again and again. Counted over the trim and the
          glazing bars (not the view through the glass). Fails above FLICKER_MAX.

Each window also gets a picture: the first frame, and the largest frame-to-frame difference (white = changed).

    xvfb-run -a python tools/windowcheck.py [OUT_DIR] [--quality low,medium,high]
"""
from __future__ import annotations

import math
import os
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: E402

W, H = 1280, 720
SETTINGS = [("low", 0.5), ("low", 0.4), ("medium", 0.75), ("high", 1.0)]
RED_MAX = 0.02
FLICKER_MAX = 0.015
FRAMES = 14
STEP = 0.025            # metres the camera drifts sideways per frame (about walking pace at 30 fps, slowed)


def set_quality(g, q, scale):
    g.apply_quality(q)
    if g.postfx is not None and scale < 1.0:
        cap = {"low": 720, "medium": 1080}.get(q)
        base = min(1.0, cap / H) * 1.0 if cap else 1.0
        g.auto_scale = max(0.4, scale / base)
        g.apply_quality(rescale_only=True)


def project(pts):
    from panda3d.core import Point2, Point3
    from ursina import application
    b = application.base
    out = []
    for p in pts:
        q = b.cam.getRelativePoint(b.render, Point3(*p))
        p2 = Point2()
        if not b.camLens.project(q, p2):
            return None
        out.append(((p2[0] + 1) / 2 * W, (1 - p2[1]) / 2 * H))
    return np.array(out)


def poly_mask(poly):
    """Pixels inside a convex screen polygon."""
    yy, xx = np.mgrid[0:H, 0:W]
    m = np.ones((H, W), bool)
    c = poly.mean(axis=0)
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        s = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        side = (b[0] - a[0]) * (yy - a[1]) - (b[1] - a[1]) * (xx - a[0])
        m &= side * np.sign(s) >= 0
    return m


def corners(w, pad):
    """World corners of a window (opening grown by pad) on the wall's outer face."""
    a, b, ys, yt = w["a"] - pad, w["b"] + pad, w["ys"] - pad, w["yt"] + pad
    at = w["at"]
    if w["along_x"]:
        return [(a, ys, at), (b, ys, at), (b, yt, at), (a, yt, at)]
    return [(at, ys, a), (at, ys, b), (at, yt, b), (at, yt, a)]


def bar_corners(w, vertical, half=0.045):
    """World corners of a strip along one glazing bar (the middle of the window), on the wall's middle plane."""
    mid, ym = (w["a"] + w["b"]) / 2, (w["ys"] + w["yt"]) / 2
    if vertical:
        a, b, ys, yt = mid - half, mid + half, w["ys"], w["yt"]
    else:
        a, b, ys, yt = w["a"], w["b"], ym - half, ym + half
    at = w["at"]
    if w["along_x"]:
        return [(a, ys, at), (b, ys, at), (b, yt, at), (a, yt, at)]
    return [(at, ys, a), (at, ys, b), (at, yt, b), (at, yt, a)]


def outward(w):
    ix, iz = w["inside"]
    if w["along_x"]:
        return (0.0, 1.0 if w["at"] > iz else -1.0)
    return (1.0 if w["at"] > ix else -1.0, 0.0)


def grab(app, path):
    from PIL import Image
    from breakowt.engine.boot import screenshot
    app.step()
    screenshot(path)
    return np.asarray(Image.open(path).convert("RGB")).astype(np.int16)


def is_red(img):
    r, gg, b = img[..., 0], img[..., 1], img[..., 2]
    return (r > 55) & (r > gg * 1.7) & (r > b * 1.6)


def flicker_map(frames):
    """Pixels that swing by more than 25 levels in one direction and then back, at least twice."""
    L = np.stack([f.mean(axis=2) for f in frames])
    d = np.diff(L, axis=0)
    big = np.abs(d) > 25
    s = np.sign(d) * big
    flips = np.zeros(L.shape[1:], int)
    last = np.zeros(L.shape[1:])
    for k in range(len(s)):
        cur = s[k]
        flips += (cur != 0) & (last != 0) & (cur != last)
        last = np.where(cur != 0, cur, last)
    return flips >= 2, np.abs(d).max(axis=0)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    out = Path(args[0]) if args else Path(tempfile.mkdtemp(prefix="windows_"))
    out.mkdir(parents=True, exist_ok=True)
    qs = None
    for a in sys.argv[1:]:
        if a.startswith("--quality="):
            qs = a.split("=", 1)[1].split(",")
    from PIL import Image
    app, g = harness.boot(size=(W, H), fps=30)
    from ursina import camera
    g.story.start(1)
    harness.step(app, 40)
    g.runner.stop_all()
    g.busy = g.cutscene = g.in_dialogue = False
    g.state = "play"
    g.ui.set_fade(0.0)
    camera.ui.enabled = False
    g.set_time("noon")
    if g.env.motes is not None:
        g.env.motes.np.hide()           # drifting specks would count as flicker
    g.player.frozen = g.player.look_frozen = True
    wins = [w for w in g.world.window_list if w["framed"]]
    fails = []
    grab_path = str(out / "_grab.png")
    rows = []
    for q, scale in SETTINGS:
        if qs and q not in qs:
            continue
        set_quality(g, q, scale)
        harness.step(app, 4)
        for wi, w in enumerate(wins):
            ox, oz = outward(w)
            c = np.mean(corners(w, 0.0), axis=0)
            for view, dist, height in (("out", 11.0, 1.6), ("in", 5.5, None)):
                sgn = 1 if view == "out" else -1
                eye_y = height if height is not None else max(1.4, c[1])
                side = (-oz, ox)
                frames = []
                for k in range(FRAMES):
                    o = (k - FRAMES / 2) * STEP + 1.2
                    eye = (c[0] + sgn * ox * dist + side[0] * o, eye_y, c[2] + sgn * oz * dist + side[1] * o)
                    g.player.teleport(eye[0], 0, eye[2])
                    g.cam_set(eye, (c[0] + side[0] * o * 0.3, c[1], c[2] + side[1] * o * 0.3))
                    app.step()
                    frames.append(grab(app, grab_path))
                poly = project(corners(w, 0.14))
                inner = project(corners(w, -0.06))
                if poly is None or inner is None:
                    continue
                m = poly_mask(poly)
                mi = poly_mask(inner)
                bars = [project(bar_corners(w, v)) for v in (True, False)]
                if m.sum() < 50 or any(b_ is None for b_ in bars):
                    continue
                # the window itself: its trim and its glazing bars. What's seen through the glass (a fence across
                # the yard, the barn's far wall) aliases by itself and isn't the window's fault
                mw = (m & ~mi) | poly_mask(bars[0]) | poly_mask(bars[1])
                fl, dmax = flicker_map(frames)
                flick = float((fl & mw).sum()) / mw.sum()
                if os.environ.get("WINDOWCHECK_DUMP"):
                    np.savez_compressed(Path(os.environ["WINDOWCHECK_DUMP"]) / f"{q}{int(scale * 100)}_win{wi}_{view}.npz",
                                        frames=np.stack(frames).astype(np.uint8), mw=mw, mi=mi)
                red = float((is_red(frames[0]) & mi).sum()) / max(1, mi.sum()) if view == "out" else 0.0
                name = f"{q}{int(scale * 100)}_win{wi}_{view}"
                bad = []
                if flick > FLICKER_MAX:
                    bad.append(f"flicker {flick:.3f} > {FLICKER_MAX}")
                if red > RED_MAX:
                    bad.append(f"red {red:.3f} > {RED_MAX}")
                where = f"window {wi} ({'z' if w['along_x'] else 'x'}={w['at']}, {w['a']}..{w['b']}, y {w['ys']:.1f})"
                print(f"{'FAIL' if bad else 'ok  '} {q} {int(scale * 100)}% {where} {view}: flicker {flick:.4f}, "
                      f"red {red:.4f} {' '.join(bad)}", flush=True)
                if bad:
                    fails.append(f"{name}: {', '.join(bad)}")
                # picture: first frame | largest change (window outlined), cropped round the window
                x0, y0 = np.clip(poly.min(axis=0) - 60, 0, [W, H]).astype(int)
                x1, y1 = np.clip(poly.max(axis=0) + 60, 0, [W, H]).astype(int)
                if x1 - x0 > 20 and y1 - y0 > 20:
                    a = frames[0][y0:y1, x0:x1].astype(np.uint8)
                    dimg = np.clip(dmax[y0:y1, x0:x1] * 2, 0, 255).astype(np.uint8)
                    dimg = np.stack([dimg, dimg, dimg], axis=2)
                    dimg[fl[y0:y1, x0:x1]] = (255, 40, 40)          # the flickering pixels in red
                    pair = np.concatenate([a, dimg], axis=1)
                    im = Image.fromarray(pair)
                    k = max(1, int(360 / max(1, y1 - y0)))
                    if k > 1:
                        im = im.resize((im.width * k, im.height * k), Image.NEAREST)
                    im.save(out / f"{name}.png")
                rows.append((name, flick, red))
    try:
        os.remove(grab_path)
    except OSError:
        pass
    print(f"{len(rows)} window views, {len(fails)} failing; pictures in {out}")
    for f in fails:
        print("FAIL", f)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
