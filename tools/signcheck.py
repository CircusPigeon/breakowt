"""Sign check: are the farm's signs crisp, close up and from across the yard, on every graphics setting?

  1. every sign's texture has its own sharpened mipmap chain (all levels), anisotropic filtering and a slight
     negative LOD bias (crisp_sign_texture in world.py); without them the driver's box-filtered mips under plain
     trilinear filtering turned lettering to mush well before it was too small to read
  2. the big signs (over 1.5 m wide) carry at least MIN_PX_PER_M texels per metre, so they're sharp up close
  3. each big sign drawn from MID_DIST and FAR_DIST on low (3D at 50%), medium (75%) and high: the fine detail left in
     the lettering (the image minus a blurred copy of itself, RMS over the sign) must beat the ordinary mipmaps' by BETTER

    xvfb-run -a python tools/signcheck.py [OUT_DIR]       # exits 1 on any failure; OUT_DIR gets the crops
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
import windowcheck as WC  # noqa: E402

MIN_PX_PER_M, MIN_PX_CLOSE = 280, 650
OVERHEAD = ("sign_farm", "sign_processing")
PICTURES = ("tv", "monitor", "painting_barn", "photo_earl", "john_steer")      # (not lettering)
MID_DIST, FAR_DIST = 16.0, 30.0
# the fine detail (RMS of image minus blur) each big sign shows from MID_DIST and FAR_DIST must beat the same sign drawn the
# ordinary way (the driver's own mipmaps) by this much, whatever's painted on it. (This was a number per sign, measured on
# one design: when both Happy Acres signs were painted again it failed them for having less small print.)
BETTER = 1.12
BIG = ("sign_farm", "sign_processing", "sign_cowshed")


def sign_geom(e):
    """Centre, outward normal (the side its face shows on), width and height of a sign quad, in world space."""
    from panda3d.core import GeomVertexReader
    from ursina import scene
    gn = e.find("**/+GeomNode")
    mat = gn.getNetTransform().getMat()
    vd = gn.node().getGeom(0).getVertexData()
    rd, nr = GeomVertexReader(vd, "vertex"), GeomVertexReader(vd, "normal")
    pts = []
    while not rd.isAtEnd():
        p = mat.xformPoint(rd.getData3())
        pts.append((p[0], p[1], p[2]))
    n = nr.getData3()
    n = mat.xformVec(n)
    pts = np.array(pts[:4])
    c = pts.mean(axis=0)
    nn = np.array((n[0], n[1], n[2]))
    nn /= np.linalg.norm(nn)
    w = np.linalg.norm(pts[1] - pts[0])
    h = np.linalg.norm(pts[3] - pts[0])
    return c, nn, w, h, pts


def detail(img, mask):
    from PIL import Image, ImageFilter
    L = Image.fromarray(img.astype(np.uint8)).convert("L")
    b = np.asarray(L.filter(ImageFilter.GaussianBlur(2.0))).astype(float)
    a = np.asarray(L).astype(float)
    hp = a - b
    return float(np.sqrt((hp[mask] ** 2).mean())) if mask.any() else 0.0


PLAIN = {}


def plain(t):
    """The same picture with the driver's own mipmaps, sampled the ordinary way."""
    from panda3d.core import Filename, PNMImage, SamplerState, Texture
    if t.path not in PLAIN:
        im = PNMImage(Filename.fromOsSpecific(str(t.path)))
        p = Texture("plain")
        p.load(im)
        p.setMinfilter(SamplerState.FT_linear_mipmap_linear)
        p.setMagfilter(SamplerState.FT_linear)
        PLAIN[t.path] = p
    return PLAIN[t.path]


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="signs_"))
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
    fails = []

    def check(ok, what):
        print(("ok   " if ok else "FAIL ") + what, flush=True)
        if not ok:
            fails.append(what)

    seen = {}
    for name, e in g.world.sign_list:
        if name in seen:
            continue
        seen[name] = e
        pt = e.texture._texture if getattr(e, "texture", None) is not None else e.findTexture("*")
        if pt is None:
            check(False, f"{name}: no texture")
            continue
        sm = pt.getDefaultSampler()
        full = int(math.floor(math.log2(max(pt.getXSize(), pt.getYSize())))) + 1
        check(pt.getNumRamMipmapImages() >= full and sm.getAnisotropicDegree() >= 4 and sm.getLodBias() < 0,
              f"{name}: own mipmaps {pt.getNumRamMipmapImages()}/{full}, anisotropy {sm.getAnisotropicDegree()}, "
              f"LOD bias {sm.getLodBias():.2f}")
        c, n, w, h, pts = sign_geom(e)
        # (the big ones are over your head; the rest you can walk right up to)
        least = MIN_PX_PER_M if name in OVERHEAD else MIN_PX_CLOSE
        if name not in PICTURES:
            check(pt.getXSize() / w >= least, f"{name}: {pt.getXSize() / w:.0f} texels per metre (at least {least})")
    grab = str(out / "_grab.png")
    for q, scale in (("low", 0.5), ("medium", 0.75), ("high", 1.0)):
        WC.set_quality(g, q, scale)
        harness.step(app, 4)
        for name in BIG:
            e = seen.get(name)
            if e is None:
                continue
            c, n, w, h, pts = sign_geom(e)
            for dist in (MID_DIST, FAR_DIST):
                eye = c + n * dist
                eye[1] = 1.6
                g.player.teleport(eye[0], 0, eye[2])
                g.cam_set(tuple(eye), tuple(c))
                app.step()
                app.step()
                img = WC.grab(app, grab)
                poly = WC.project([tuple(p) for p in pts])
                if poly is None:
                    check(False, f"{name} not on screen from {dist:.0f} m")
                    continue
                m = WC.poly_mask(poly)
                # inset a little: the board's own edge isn't lettering
                ys, xs = np.nonzero(m)
                if len(xs) == 0:
                    continue
                d = detail(img, m)
                was = e.texture
                e.model.setTexture(plain(was), 10)
                app.step()
                app.step()
                p = detail(WC.grab(app, grab), m)
                e.model.clearTexture()
                e.texture = was
                check(d >= p * BETTER, f"{q} {int(scale * 100)}% {name} from {dist:.0f} m: detail {d:.1f}, {d / max(p, 0.1):.2f} "
                                       f"times the ordinary way's {p:.1f} (at least {BETTER})")
                x0, x1, y0, y1 = xs.min() - 12, xs.max() + 12, ys.min() - 12, ys.max() + 12
                crop = Image.fromarray(img[max(0, y0):y1, max(0, x0):x1].astype(np.uint8))
                k = max(1, int(240 / max(1, crop.height)))
                crop.resize((crop.width * k, crop.height * k), Image.NEAREST).save(
                    out / f"{q}{int(scale * 100)}_{name}_{int(dist)}m.png")
    try:
        os.remove(grab)
    except OSError:
        pass
    print(f"{len(fails)} failing; crops in {out}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
