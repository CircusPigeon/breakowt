"""Procedural textures for BREAKOWT (Pillow + numpy).

Written to assets/generated/textures/*.png on first run.
"""
from __future__ import annotations

import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

TEX_VERSION = "31"
_rng = np.random.default_rng(1987)

FONT_DIRS = [r"C:\Windows\Fonts", "/usr/share/fonts/truetype/dejavu", "/Library/Fonts",
             "/System/Library/Fonts/Supplemental", "/System/Library/Fonts", os.path.expanduser("~/Library/Fonts")]


def font(names, size):
    if isinstance(names, str):
        names = [names]
    for n in names:
        for d in FONT_DIRS:
            p = os.path.join(d, n)
            if os.path.exists(p):
                try:
                    return ImageFont.truetype(p, size)
                except OSError:
                    pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


IMPACT = ["impact.ttf", "arialbd.ttf", "Impact.ttf", "Arial Bold.ttf", "DejaVuSans-Bold.ttf"]
BOLD = ["arialbd.ttf", "segoeuib.ttf", "Arial Bold.ttf", "DejaVuSans-Bold.ttf"]
HAND = ["segoepr.ttf", "comic.ttf", "Comic Sans MS.ttf", "DejaVuSans.ttf"]
HANDB = ["segoeprb.ttf", "comicbd.ttf", "Comic Sans MS Bold.ttf", "DejaVuSans-Bold.ttf"]
PAINTED = ["COOPBL.TTF", "Superclarendon.ttc", "ROCKEB.TTF", "georgiab.ttf", "Georgia Bold.ttf", "DejaVuSerif-Bold.ttf"]     # a sign-painter's letters
SLOGAN = ["georgiaz.ttf", "Georgia Bold Italic.ttf", "timesbi.ttf", "DejaVuSerif-Bold.ttf"]
SERIF = ["georgiab.ttf", "timesbd.ttf", "Georgia Bold.ttf", "Times New Roman Bold.ttf", "DejaVuSerif-Bold.ttf"]


# --------------------------------------------------------------------------
# noise helpers
# --------------------------------------------------------------------------

def tile_noise(size=256, beta=2.0, seed=None):
    r = np.random.default_rng(seed) if seed is not None else _rng
    w = r.standard_normal((size, size))
    F = np.fft.fft2(w)
    fx = np.fft.fftfreq(size)[:, None]
    fy = np.fft.fftfreq(size)[None, :]
    f = np.sqrt(fx ** 2 + fy ** 2)
    f[0, 0] = 1
    F = F / f ** (beta / 2)
    F[0, 0] = 0
    x = np.real(np.fft.ifft2(F))
    x = (x - x.min()) / (x.max() - x.min() + 1e-9)
    return x


def colorize(n, c0, c1):
    c0 = np.array(c0, dtype=float)
    c1 = np.array(c1, dtype=float)
    return (c0[None, None, :] * (1 - n[..., None]) + c1[None, None, :] * n[..., None])


def to_img(a):
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def wrap_draw(img: Image.Image, draw_fn):
    """Draw a shape at 9 offsets so it tiles seamlessly."""
    w, h = img.size
    d = ImageDraw.Draw(img)
    for ox in (-w, 0, w):
        for oy in (-h, 0, h):
            draw_fn(d, ox, oy)


# --------------------------------------------------------------------------
# tileable surfaces
# --------------------------------------------------------------------------

def _strands(d, size, strands):
    """Blades or straws, each with its shadow under it and a lighter end, wrapped round the picture's edges.
    strands: (x, y, angle, length, width, colour, how dark its shadow is), the undermost first."""
    for x, y, ang, ln, w, c, sh in strands:
        dx, dy = math.cos(ang) * ln, math.sin(ang) * ln
        dark = tuple(int(v * sh) for v in c)
        tip = tuple(min(255, int(v * 1.08 + 3)) for v in c)
        reach = ln + 4
        for ox in ((0,) if reach < x < size - reach else (-size, 0, size)):
            for oy in ((0,) if reach < y < size - reach else (-size, 0, size)):
                px, py = x + ox, y + oy
                d.line([(px + 2, py + 3), (px + dx + 2, py + dy + 3)], fill=dark, width=w)
                d.line([(px, py), (px + dx, py + dy)], fill=c, width=w)
                d.line([(px + dx * 0.6, py + dy * 0.6), (px + dx, py + dy)], fill=tip, width=max(1, w - 1))


def _toned(img, mean):
    """The same picture with this average colour (so new detail doesn't change how light the farm is)."""
    a = np.asarray(img).astype(float)
    return to_img(np.clip(a * (np.array(mean) / a.reshape(-1, 3).mean(0)), 0, 255))


def tex_grass():
    n = tile_noise(512, 1.2)
    # (drawn at twice the size and shrunk: thin blades come out smooth)
    img = to_img(colorize(n, (60, 96, 35), (80, 122, 46))).resize((1024, 1024), Image.BICUBIC)
    d = ImageDraw.Draw(img)
    shades = [(66, 105, 38), (76, 119, 43), (88, 133, 50), (99, 146, 55), (112, 157, 63)]
    for shade in shades:                    # the darkest first: the light ones lie on top
        blades = []
        for _ in range(1000 if shade is not shades[-1] else 420):       # tufts: a few blades out of one root
            x, y = _rng.uniform(0, 1024, 2)
            way = math.pi / 2 + _rng.normal(0, 0.5)     # mostly lying the way the mower went, near enough
            tone = _rng.uniform(0.93, 1.07)
            for _ in range(_rng.integers(3, 8)):
                c = tuple(int(v * tone * _rng.uniform(0.95, 1.05)) for v in shade)
                if _rng.random() < 0.02:
                    c = (134, 138, 74)                  # (a dry one)
                blades.append((x + _rng.normal(0, 8), y + _rng.normal(0, 8), way + _rng.normal(0, 0.42),
                               _rng.uniform(16, 38), int(_rng.integers(3, 6)), c, 0.74))
        _strands(d, 1024, blades)
    return _toned(img.resize((512, 512), Image.LANCZOS), GRASS_MEAN)


GRASS_MEAN = (88.0, 131.0, 50.0)


def tex_dirt():
    n = tile_noise(512, 1.6) * 0.55 + tile_noise(512, 0.4) * 0.45
    img = to_img(colorize(n, (112, 84, 56), (158, 124, 86)))
    d = ImageDraw.Draw(img)
    for k in range(2600):
        x, y = _rng.uniform(0, 512, 2)
        r = _rng.uniform(0.6, 1.4) if k > 70 else _rng.uniform(1.8, 4.2)      # grit, and a few stones
        flat, v = _rng.uniform(0.65, 1.0), _rng.uniform(100, 172)
        c, sh = (int(v), int(v * 0.86), int(v * 0.7)), (int(v * 0.55), int(v * 0.45), int(v * 0.35))
        for ox in ((0,) if 8 < x < 504 else (-512, 0, 512)):
            for oy in ((0,) if 8 < y < 504 else (-512, 0, 512)):
                px, py = x + ox, y + oy
                if r > 1.0:
                    d.ellipse([px - r + 0.7, py - r * flat + 1.0, px + r + 0.7, py + r * flat + 1.0], fill=sh)
                d.ellipse([px - r, py - r * flat, px + r, py + r * flat], fill=c)
    return img


def tex_ground_wear():
    from . import ground
    return ground.paint()


def tex_mud():
    n = tile_noise(256, 2.5)
    return to_img(colorize(n, (70, 50, 30), (105, 78, 48)))


def tex_gravel():
    n = tile_noise(256, 0.3)
    img = to_img(colorize(n, (120, 115, 105), (175, 168, 155)))
    d = ImageDraw.Draw(img)
    for _ in range(500):
        x, y = _rng.uniform(0, 256, 2)
        r = _rng.uniform(1, 3.5)
        g = int(_rng.uniform(90, 200))
        for ox in (-256, 0, 256):
            for oy in (-256, 0, 256):
                d.ellipse([x + ox - r, y + oy - r, x + ox + r, y + oy + r], fill=(g, g - 5, g - 12))
    return img


def _boards(size, n_boards, base, var, vertical=True, gap_color=None, knots=True, seed=None):
    r = np.random.default_rng(seed)
    grain = tile_noise(size, 2.8, seed=seed)
    # stretch grain along boards
    img = np.zeros((size, size, 3))
    bw = size / n_boards
    for i in range(n_boards):
        shade = r.uniform(1 - var, 1 + var)
        c = np.array(base) * shade
        a, b = int(i * bw), int((i + 1) * bw)
        g = grain[:, a:b] if vertical else grain[a:b, :]
        streak = (np.sin(np.linspace(0, r.uniform(20, 40), size))[:, None] * 0.5 + 0.5) if vertical else \
            (np.sin(np.linspace(0, r.uniform(20, 40), size))[None, :] * 0.5 + 0.5)
        tone = 0.82 + 0.18 * (0.6 * g + 0.4 * (streak if vertical else streak))
        if vertical:
            img[:, a:b] = c[None, None, :] * tone[..., None]
        else:
            img[a:b, :] = c[None, None, :] * tone[..., None]
    im = to_img(img)
    d = ImageDraw.Draw(im)
    gc = gap_color or tuple(int(v * 0.45) for v in base)
    for i in range(n_boards + 1):
        p = int(i * bw)
        if vertical:
            d.line([(p, 0), (p, size)], fill=gc, width=2)
        else:
            d.line([(0, p), (size, p)], fill=gc, width=2)
    if knots:
        for _ in range(n_boards):
            x, y = r.uniform(0, size, 2)
            rr = r.uniform(2, 5)
            kc = tuple(int(v * 0.6) for v in base)
            d.ellipse([x - rr, y - rr * 1.6, x + rr, y + rr * 1.6], outline=kc, width=2)
    return im


def tex_wood():
    return _boards(256, 4, (165, 125, 80), 0.1, seed=3)


def tex_wood_dark():
    return _boards(256, 4, (100, 72, 48), 0.12, seed=4)


def tex_barn_red():
    return _boards(256, 5, (160, 38, 30), 0.08, seed=5)


def tex_floorboards():
    return _boards(256, 6, (150, 105, 65), 0.12, vertical=False, seed=6)


def tex_siding():
    return _boards(256, 8, (228, 218, 190), 0.03, vertical=False, knots=False, seed=7,
                   gap_color=(150, 140, 120))


def tex_fence_wood():
    return _boards(128, 2, (140, 110, 80), 0.1, seed=8)


def tex_hay():
    n = tile_noise(512, 1.3)
    img = to_img(colorize(n, (164, 124, 48), (198, 156, 68))).resize((1024, 1024), Image.BICUBIC)    # (in between)
    d = ImageDraw.Draw(img)
    shades = [(180, 140, 56), (196, 157, 68), (210, 173, 80), (222, 189, 97), (233, 206, 119)]
    for shade in shades:
        straws = []
        for _ in range(900 if shade is not shades[-1] else 380):
            x, y = _rng.uniform(0, 1024, 2)
            c = tuple(int(v * _rng.uniform(0.92, 1.06)) for v in shade)
            if _rng.random() < 0.04:
                c = (170, 164, 82)                      # (cut a bit green)
            stray = 0.3 if _rng.random() < 0.8 else 1.1
            straws.append((x, y, _rng.normal(0, stray), _rng.uniform(34, 120), int(_rng.integers(4, 9)), c, 0.72))
        _strands(d, 1024, straws)
    return _toned(img.resize((512, 512), Image.LANCZOS), HAY_MEAN)


HAY_MEAN = (213.0, 176.0, 84.0)


def tex_cowhide(spot=(25, 22, 22), base=(245, 242, 235), n_spots=9, seed=None):
    size = 256
    r = np.random.default_rng(seed)
    img = Image.new("RGB", (size, size), base)
    for _ in range(n_spots):
        cx, cy = r.uniform(0, size, 2)
        blobs = [(cx + r.normal(0, 18), cy + r.normal(0, 18), r.uniform(14, 34)) for _ in range(5)]
        def fn(d, ox, oy, blobs=blobs):
            for bx, by, br in blobs:
                d.ellipse([bx + ox - br, by + oy - br * 0.85, bx + ox + br, by + oy + br * 0.85], fill=spot)
        wrap_draw(img, fn)
    img = img.filter(ImageFilter.GaussianBlur(1.2))
    # subtle fur noise
    a = np.asarray(img).astype(float)
    a *= (0.93 + 0.07 * tile_noise(size, 0.5, seed=seed))[..., None]
    return to_img(a)


def tex_concrete():
    n = tile_noise(256, 1.2) * 0.5 + tile_noise(256, 3.0) * 0.5
    img = to_img(colorize(n, (125, 125, 122), (170, 170, 165)))
    d = ImageDraw.Draw(img)
    for _ in range(6):
        x, y = _rng.uniform(0, 256, 2)
        pts = [(x, y)]
        for _ in range(6):
            x += _rng.uniform(-15, 15)
            y += _rng.uniform(5, 18)
            pts.append((x, y))
        d.line(pts, fill=(100, 100, 98), width=1)
    return img


def _courses(size, across, up, bond=0.5):
    """Which brick each pixel's in, and how far it is from that brick's edge in pixels: (row, column, distance)."""
    yy, xx = np.mgrid[0:size, 0:size]
    bw, bh = size / across, size / up
    row = (yy // bh).astype(int)
    sx = (xx + (row % 2) * bw * bond) % size
    col = (sx // bw).astype(int)
    fx, fy = sx % bw, yy % bh
    return row, col, np.minimum(np.minimum(fx, bw - 1 - fx), np.minimum(fy, bh - 1 - fy))


def _plant_blocks(paint, joint, wear, seed):
    """Painted concrete blocks, five across and ten up to the repeat. The paint's on thick, so the joints are soft."""
    size, rng = 512, np.random.default_rng(seed)
    row, col, off = _courses(size, 5, 10)
    tone = rng.normal(0.0, 0.022, (10, 5))[row, col]
    pits = tile_noise(size, 0.35, seed=seed)
    broad = tile_noise(size, 2.2, seed=seed + 1)
    v = 1.0 + tone + (pits - 0.5) * 0.10 + (broad - 0.5) * wear
    a = np.array(paint, float)[None, None] * v[..., None]
    k = np.clip(off / 5.0, 0.0, 1.0)[..., None]
    a = a * (0.35 * k + 0.65 * k ** 0.5) + np.array(joint, float)[None, None] * (1.0 - (0.35 * k + 0.65 * k ** 0.5))
    lit = np.clip(np.roll(off, 2, axis=0) - off, -1.0, 1.0)[..., None]      # the light catches each block's top edge
    return to_img(np.clip(a + lit * 5.0, 0, 255))


def tex_plant_block():
    """The outside of Happy Acres."""
    return _plant_blocks((176, 178, 172), (122, 124, 120), 0.26, 811)


def tex_plant_block_in():
    """And the inside, above the tiles."""
    return _plant_blocks((206, 214, 206), (160, 170, 162), 0.14, 823)


def tex_plant_tile():
    """White tiles, for hosing down: ten to the repeat each way. A few have yellowed, and one or two have gone."""
    size, rng = 640, np.random.default_rng(837)
    row, col, off = _courses(size, 10, 10, 0.0)
    tone = 1.0 + rng.normal(0.0, 0.018, (10, 10))
    old = rng.random((10, 10)) < 0.09
    base = np.where(old[..., None], np.array((226, 218, 192.0)), np.array((232, 238, 238.0))) * tone[..., None]
    a = base[row, col]
    yy = np.mgrid[0:size, 0:size][0] % (size // 10) / (size / 10)
    a = a * (1.03 - 0.07 * yy)[..., None]                                   # glazed: paler at the top of each
    a = a * (0.95 + 0.10 * tile_noise(size, 2.0, seed=838))[..., None]
    grout = np.array((148, 150, 144), float) * (0.9 + 0.2 * tile_noise(size, 1.2, seed=839))[..., None]
    k = np.clip((off - 1.5) / 1.5, 0.0, 1.0)[..., None]
    img = to_img(np.clip(a * k + grout * (1.0 - k), 0, 255))
    d = ImageDraw.Draw(img)
    for r, c, pts in ((3, 6, [(4, 40), (22, 26), (34, 30), (59, 8)]), (7, 1, [(10, 4), (26, 24), (20, 38), (40, 60)])):
        d.line([(c * 64 + x, r * 64 + y) for x, y in pts], fill=(120, 122, 118), width=2)
    return img


def tex_metal():
    size = 256
    x = np.arange(size)
    ridge = (np.sin(x / size * 2 * math.pi * 12) * 0.5 + 0.5)[None, :]
    n = tile_noise(size, 2.0)
    v = 0.65 * ridge + 0.35 * n
    return to_img(colorize(v, (120, 125, 130), (190, 195, 200)))


def tex_metal_rust():
    """Old corrugated tin: grey-green ribs, a darker overlap every fourth rib, and rust that runs down the
    ribs in thin streaks from the rows of nails (the ribs run down the slope on a roof). It used to be orange
    blotches scattered all over, which read as camouflage from a distance."""
    size = 256
    x = np.arange(size)
    y = np.arange(size)
    ribs = 12
    ph = x / size * ribs
    ridge = (np.sin(ph * 2 * math.pi) * 0.5 + 0.5)
    shade = 0.55 + 0.45 * ridge                                   # lit crests, dark troughs
    lap = (np.abs(((ph + 0.5) % 4) - 0.5) < 0.06).astype(float)    # the overlap where two sheets meet
    shade = shade * (1 - 0.35 * lap)
    grime = tile_noise(size, 2.6)
    base = colorize(np.clip(0.75 * shade[None, :] + 0.25 * grime, 0, 1), (88, 92, 90), (168, 172, 170))
    # rust: streaks under the two rows of nails, each rib its own length and strength
    rng = np.random.default_rng(41)
    strength = rng.uniform(0, 1, size // 4).repeat(4)[x] ** 2.2
    length = rng.uniform(0.08, 0.35, size // 4).repeat(4)[x] * size
    m = np.zeros((size, size))
    for row in (0.12, 0.62):
        r0 = row * size
        d = (y[:, None] - r0) % size
        m = np.maximum(m, strength[None, :] * np.exp(-d / length[None, :]) * (d >= 0))
    m = np.clip(m * (1.0 + 0.6 * grime) * ridge[None, :] ** 0.5, 0, 0.7)
    rustc = colorize(grime, (104, 66, 46), (138, 86, 56))
    img = base * (1 - m[..., None]) + rustc * m[..., None]
    # the nails
    for row in (0.12, 0.62):
        r0 = int(row * size)
        for k in range(ribs):
            cx = int((k + 0.25) / ribs * size)
            img[r0 - 1:r0 + 2, cx - 1:cx + 2] = (60, 58, 56)
    return to_img(img)


def tex_shingles():
    size = 256
    img = Image.new("RGB", (size, size), (70, 60, 58))
    d = ImageDraw.Draw(img)
    rows = 8
    rh = size / rows
    for r in range(rows):
        off = (r % 2) * 16
        for c in range(-1, 9):
            x0 = c * 32 + off
            shade = int(_rng.uniform(55, 95))
            d.rectangle([x0 + 1, r * rh + 1, x0 + 31, (r + 1) * rh - 1], fill=(shade + 15, shade, shade - 5))
            d.line([(x0 + 1, (r + 1) * rh - 2), (x0 + 31, (r + 1) * rh - 2)], fill=(40, 34, 32), width=2)
    return img


def tex_stone():
    size = 256
    img = Image.new("RGB", (size, size), (90, 88, 84))
    d = ImageDraw.Draw(img)
    for r in range(8):
        off = (r % 2) * 20
        for c in range(-1, 7):
            x0 = c * 40 + off
            g = int(_rng.uniform(120, 170))
            d.rounded_rectangle([x0 + 2, r * 32 + 2, x0 + 38, r * 32 + 30], radius=6, fill=(g, g - 3, g - 8))
    return img


def tex_wallpaper():
    """Floral wallpaper... with tiny cows on it. Chuck, why."""
    size = 256
    img = Image.new("RGB", (size, size), (222, 208, 170))
    d = ImageDraw.Draw(img)
    for i in range(0, size, 32):
        d.line([(i, 0), (i, size)], fill=(208, 190, 150), width=6)
    for gx in range(4):
        for gy in range(4):
            cx = gx * 64 + (32 if gy % 2 else 0)
            cy = gy * 64 + 32
            if (gx + gy) % 3 == 0:
                # a tiny cow
                d.ellipse([cx - 12, cy - 6, cx + 10, cy + 8], fill=(250, 250, 245), outline=(80, 60, 50))
                d.ellipse([cx - 6, cy - 3, cx, cy + 2], fill=(40, 40, 40))
                d.ellipse([cx + 7, cy - 9, cx + 16, cy + 1], fill=(250, 250, 245), outline=(80, 60, 50))
                for lx in (-8, -3, 3, 7):
                    d.line([(cx + lx, cy + 7), (cx + lx, cy + 13)], fill=(80, 60, 50), width=2)
            else:
                for k in range(5):
                    a = k / 5 * 2 * math.pi
                    px, py = cx + math.cos(a) * 7, cy + math.sin(a) * 7
                    d.ellipse([px - 5, py - 5, px + 5, py + 5], fill=(190, 90, 100))
                d.ellipse([cx - 4, cy - 4, cx + 4, cy + 4], fill=(240, 200, 90))
    return img


def tex_tiles():
    size = 256
    img = Image.new("RGB", (size, size), (240, 240, 235))
    d = ImageDraw.Draw(img)
    s = 32
    for x in range(8):
        for y in range(8):
            if (x + y) % 2:
                d.rectangle([x * s, y * s, x * s + s, y * s + s], fill=(60, 60, 70))
    for i in range(9):
        d.line([(i * s, 0), (i * s, size)], fill=(150, 150, 150), width=2)
        d.line([(0, i * s), (size, i * s)], fill=(150, 150, 150), width=2)
    return img


def tex_carpet():
    n = tile_noise(256, 0.2)
    return to_img(colorize(n, (95, 110, 60), (120, 140, 75)))


def tex_water():
    n = tile_noise(256, 3.0) * 0.6 + tile_noise(256, 1.4) * 0.4
    a = colorize(n, (40, 90, 120), (90, 160, 185))
    ridge = np.clip((n - 0.62) * 8, 0, 1)
    a = a * (1 - ridge[..., None] * 0.5) + np.array([220, 240, 245])[None, None, :] * ridge[..., None] * 0.5
    return to_img(a)


def tex_plaid():
    size = 128
    a = np.zeros((size, size, 3))
    a[:] = (170, 30, 35)
    x = np.arange(size)
    band = ((x % 32) < 10).astype(float)
    thin = ((x % 32) == 20).astype(float)
    a *= (1 - 0.45 * band[None, :, None]) * (1 - 0.45 * band[:, None, None])
    a += 60 * thin[None, :, None] + 60 * thin[:, None, None]
    a *= (0.92 + 0.08 * tile_noise(size, 0.2))[..., None]
    return to_img(a)


def tex_denim():
    n = tile_noise(128, 0.1)
    a = colorize(n, (45, 70, 120), (70, 100, 155))
    x = np.arange(128)
    diag = ((x[:, None] + x[None, :]) % 4 < 2).astype(float)
    a *= (0.9 + 0.1 * diag)[..., None]
    return to_img(a)


def tex_straw():
    size = 128
    img = Image.new("RGB", (size, size), (215, 185, 110))
    d = ImageDraw.Draw(img)
    for y in range(0, size, 8):
        for x in range(0, size, 8):
            c = (200, 165, 90) if ((x // 8 + y // 8) % 2) else (230, 200, 125)
            d.rectangle([x, y, x + 7, y + 7], fill=c)
    return img


def tex_white():
    return Image.new("RGB", (8, 8), (255, 255, 255))


def tex_paper():
    size = 512
    n = tile_noise(size, 1.0)
    # plain paper: the documents draw their own ruled lines and margin over it
    return to_img(colorize(n, (238, 230, 205), (250, 246, 230)))


def tex_blob_shadow():
    size = 64
    y, x = np.mgrid[0:size, 0:size]
    r = np.sqrt((x - size / 2 + 0.5) ** 2 + (y - size / 2 + 0.5) ** 2) / (size / 2)
    a = np.clip(1 - r ** 2.2, 0, 1) ** 1.3
    img = np.zeros((size, size, 4))
    img[..., 3] = a * 255
    return Image.fromarray(img.astype(np.uint8), "RGBA")


def tex_vignette():
    size = 256
    y, x = np.mgrid[0:size, 0:size]
    r = np.sqrt(((x - size / 2 + 0.5) / (size / 2)) ** 2 + ((y - size / 2 + 0.5) / (size / 2)) ** 2)
    t = np.clip((r - 0.62) / 0.75, 0, 1)
    a = t * t * (3 - 2 * t) * 0.5
    img = np.zeros((size, size, 4))
    img[..., 3] = a * 255
    return Image.fromarray(img.astype(np.uint8), "RGBA")


def tex_soft_circle():
    size = 64
    y, x = np.mgrid[0:size, 0:size]
    r = np.sqrt((x - size / 2 + 0.5) ** 2 + (y - size / 2 + 0.5) ** 2) / (size / 2)
    a = np.clip(1 - r, 0, 1) ** 2
    img = np.full((size, size, 4), 255.0)
    img[..., 3] = a * 255
    return Image.fromarray(img.astype(np.uint8), "RGBA")


def tex_smoke():
    """A puff of smoke: a round cloud with lumps in it, thin at the edge and darker underneath."""
    size = 128
    y, x = np.mgrid[0:size, 0:size]
    r = np.hypot(x - size / 2 + 0.5, y - size / 2 + 0.5) / (size / 2)
    lumps = 0.65 * tile_noise(size, 1.7, seed=31) + 0.35 * tile_noise(size, 0.9, seed=32)
    lumps = (lumps - lumps.min()) / (lumps.max() - lumps.min())
    a = np.clip(1.12 - r - 0.42 * lumps, 0, 1)
    a = np.clip(a / 0.62, 0, 1)
    a = a * a * (3 - 2 * a) * np.clip((1 - r) / 0.12, 0, 1)
    img = np.empty((size, size, 4))
    img[..., :3] = (255 * (0.78 + 0.22 * lumps))[..., None]
    img[..., 3] = 255 * a
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), "RGBA")


def tex_leaves():
    n = tile_noise(128, 1.0)
    img = to_img(colorize(n, (45, 95, 35), (95, 150, 55)))
    d = ImageDraw.Draw(img)
    for _ in range(120):
        x, y = _rng.uniform(0, 128, 2)
        c = tuple(int(v) for v in _rng.choice([(40, 85, 30), (110, 165, 60)]))
        d.ellipse([x - 3, y - 2, x + 3, y + 2], fill=c)
    return img


def tex_bark():
    size = 128
    n = tile_noise(size, 2.5)
    a = colorize(n, (70, 50, 35), (115, 85, 60))
    x = np.arange(size)
    grooves = np.sin(x / size * 2 * math.pi * 6) * 0.5 + 0.5
    a *= (0.75 + 0.25 * grooves)[None, :, None]
    return to_img(a)


# --------------------------------------------------------------------------
# signs & props
# --------------------------------------------------------------------------

class _Fine:
    """Draws on a picture k times bigger than it's told, letters and all. The farm's small signs were laid out at about 400
    dots to the metre, and went soft as soon as you walked up to one (Ethan: "some of the old signs are blurry")."""
    LENGTHS = ("width", "radius", "spacing", "stroke_width")

    def __init__(self, d, k):
        self.d, self.k = d, k

    def _up(self, v):
        if isinstance(v, (list, tuple)):
            return type(v)(self._up(q) for q in v)
        return v * self.k

    def __getattr__(self, name):
        do, k = getattr(self.d, name), self.k

        def call(where, *more, **how):
            how = {x: self._up(v) if x in self.LENGTHS else v for x, v in how.items()}
            if how.get("font") is not None and hasattr(how["font"], "font_variant"):
                how["font"] = how["font"].font_variant(size=int(how["font"].size * k))
            got = do(self._up(where), *more, **how)
            return tuple(v / k for v in got) if name.endswith("bbox") else got
        return call


def _fine(size, colour, k):
    """A picture k times this size, and something to draw on it with as if it were this size."""
    img = Image.new("RGB", (size[0] * k, size[1] * k), colour)
    return img, _Fine(ImageDraw.Draw(img), k)


def centered(d, box, text, fnt, fill, spacing=4, stroke=0):
    """stroke: thicken the letters by this many pixels all round (in their own colour): thin strokes are the first
    thing to blur away on a sign seen from across the farm."""
    x0, y0, x1, y1 = box
    bb = d.multiline_textbbox((0, 0), text, font=fnt, spacing=spacing, align="center", stroke_width=stroke)
    w, h = bb[2] - bb[0], bb[3] - bb[1]
    # shrink to fit: the fallback fonts (e.g. DejaVu Sans Bold where there's no Impact) run wider, and a
    # sign that ran off both edges read "OWSHE"
    bw, bh = (x1 - x0) * 0.92, (y1 - y0) * 0.96
    size = getattr(fnt, "size", None)
    while size and (w > bw or h > bh) and size > 8 and hasattr(fnt, "font_variant"):
        size = max(8, int(size * min(bw / max(w, 1), bh / max(h, 1), 0.95)))
        fnt = fnt.font_variant(size=size)
        bb = d.multiline_textbbox((0, 0), text, font=fnt, spacing=spacing, align="center", stroke_width=stroke)
        w, h = bb[2] - bb[0], bb[3] - bb[1]
    d.multiline_text(((x0 + x1 - w) / 2 - bb[0], (y0 + y1 - h) / 2 - bb[1]), text, font=fnt, fill=fill,
                     spacing=spacing, align="center", stroke_width=stroke, stroke_fill=fill)


def sign_board(w, h, bg, border, lines, fonts_sizes, colors, wood=True, weights=None, strokes=None):
    """weights: each line's share of the height (equal by default); strokes: per-line letter thickening."""
    img = _boards(max(w, h), 3, bg, 0.05, vertical=False, knots=False).resize((w, h)) if wood else Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(img)
    k = h / 384                     # border and margins in proportion (they were sized for a 384-tall board)
    bw = max(8, int(round(12 * k)))
    d.rectangle([int(4 * k), int(4 * k), w - 1 - int(4 * k), h - 1 - int(4 * k)], outline=border, width=bw)
    m = int(round(4 * k)) + bw + int(4 * k)
    weights = weights or [1] * len(lines)
    strokes = strokes or [0] * len(lines)
    tot = float(sum(weights))
    acc = 0.0
    for i, (txt, (fn, sz), col) in enumerate(zip(lines, fonts_sizes, colors)):
        top = m + (h - 2 * m) * acc / tot
        acc += weights[i]
        bot = m + (h - 2 * m) * acc / tot
        centered(d, (m, top, w - m, bot), txt, font(fn, sz), col, stroke=strokes[i])
    return img


def smiling_cow(d, cx, cy, s, wink=True):
    lw = max(1.0, s / 130)  # line widths were set for s = 130 (bigger cows get thicker lines)
    d.ellipse([cx - s, cy - s * 0.85, cx + s, cy + s * 0.85], fill=(250, 250, 250), outline=(30, 30, 30), width=max(1, int(6 * lw)))
    d.ellipse([cx - s * 0.7, cy - s * 0.8, cx - s * 0.1, cy - s * 0.2], fill=(30, 30, 30))
    d.ellipse([cx - s * 0.55, cy + s * 0.15, cx + s * 0.55, cy + s * 0.75], fill=(245, 170, 175), outline=(30, 30, 30), width=max(1, int(5 * lw)))
    d.ellipse([cx - s * 0.3, cy + s * 0.35, cx - s * 0.15, cy + s * 0.5], fill=(30, 30, 30))
    d.ellipse([cx + s * 0.15, cy + s * 0.35, cx + s * 0.3, cy + s * 0.5], fill=(30, 30, 30))
    # eyes
    d.ellipse([cx - s * 0.45, cy - s * 0.35, cx - s * 0.2, cy - s * 0.05], fill=(255, 255, 255), outline=(30, 30, 30), width=max(1, int(4 * lw)))
    d.ellipse([cx - s * 0.36, cy - s * 0.25, cx - s * 0.26, cy - s * 0.12], fill=(30, 30, 30))
    if wink:
        d.arc([cx + s * 0.18, cy - s * 0.3, cx + s * 0.45, cy - s * 0.05], 200, 340, fill=(30, 30, 30), width=max(1, int(6 * lw)))
    else:
        d.ellipse([cx + s * 0.2, cy - s * 0.35, cx + s * 0.45, cy - s * 0.05], fill=(255, 255, 255), outline=(30, 30, 30), width=max(1, int(4 * lw)))
    # horns & ears
    d.polygon([(cx - s * 0.6, cy - s * 0.75), (cx - s * 0.75, cy - s * 1.25), (cx - s * 0.4, cy - s * 0.8)], fill=(235, 220, 180), outline=(30, 30, 30))
    d.polygon([(cx + s * 0.6, cy - s * 0.75), (cx + s * 0.75, cy - s * 1.25), (cx + s * 0.4, cy - s * 0.8)], fill=(235, 220, 180), outline=(30, 30, 30))
    # grin
    d.arc([cx - s * 0.35, cy + s * 0.45, cx + s * 0.35, cy + s * 0.85], 20, 160, fill=(30, 30, 30), width=max(1, int(5 * lw)))


def app_icon(size=512):
    """The game's own icon: the yellow cow-crossing sign, nothing behind it. It's the trailer page's picture
    (projects/breakowt/sign.svg on the site) shape for shape, so change the two together."""
    ink, gold = (27, 26, 23, 255), (245, 195, 48, 255)
    up = max(4, 1024 // size)               # drawn this much too big, then shrunk: smooth edges
    # the sign fills the picture (in the svg it's 97 of its 100 across)
    k = size * up / 97.0
    im = Image.new("RGBA", (size * up, size * up), gold[:3] + (0,))
    d = ImageDraw.Draw(im)

    def turn(p, deg, about):
        a = math.radians(deg)
        x, y = p[0] - about[0], p[1] - about[1]
        return (about[0] + x * math.cos(a) - y * math.sin(a), about[1] + x * math.sin(a) + y * math.cos(a))

    def shape(pts, col, cow=False):
        if cow:                             # the whole cow leaps: up on her back legs, and a touch up and left
            pts = [turn(p, -12, (50, 44)) for p in pts]
            pts = [(x - 1, y - 1) for x, y in pts]
        d.polygon([((x - 1.5) * k, (y - 1.5) * k) for x, y in pts], fill=col)

    def box(x, y, w, h, r, col, deg=0, about=(0, 0), cow=False):
        pts = []
        for cx, cy, a0 in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0), (x + r, y + h - r, 90), (x + r, y + r, 180)):
            pts += [turn((cx + r * math.cos(math.radians(a0 + i * 9)), cy + r * math.sin(math.radians(a0 + i * 9))), deg, about)
                    for i in range(11)]
        shape(pts, col, cow)

    def oval(cx, cy, rx, ry, col, deg=0):
        shape([turn((cx + rx * math.cos(i * math.tau / 48), cy + ry * math.sin(i * math.tau / 48)), deg, (cx, cy))
               for i in range(48)], col, True)

    small = size <= 32                      # no room for the thin line round the inside, or for the cow's spots
    mid = (50, 50)
    box(14.4, 14.4, 71.2, 71.2, 8.6, ink, 45, mid)
    box(17.6, 17.6, 64.8, 64.8, 5.4, gold, 45, mid)
    if not small:
        box(19.4, 19.4, 61.2, 61.2, 5.7, ink, 45, mid)
        box(21.8, 21.8, 56.4, 56.4, 3.3, gold, 45, mid)
    for x, y, w, h in ((31.5, 69, 37, 3.6), (34.4, 64.5, 3.8, 12.5), (48.1, 64.5, 3.8, 13.5), (61.8, 64.5, 3.8, 12.5)):
        box(x, y, w, h, 1.2, ink)           # the fence
    for x, y, w, h, r, deg, about in (
            (27.5, 37, 33, 15, 2.6, 0, mid), (57.5, 30.5, 12, 12, 2, 0, mid), (64, 35.4, 10.4, 9.2, 2.4, 0, mid),
            (51.8, 31.6, 7.4, 3.6, 1.5, 14, (55.5, 33.4)), (36.5, 50, 7.5, 4.2, 2, 0, mid),
            (55, 48, 4.4, 12.5, 1.6, -50, (57.2, 50)), (49.4, 48, 4.4, 11.5, 1.6, -28, (51.6, 50)),
            (33.6, 48, 4.4, 12.5, 1.6, 48, (35.8, 50)), (29, 47, 4.4, 11.5, 1.6, 66, (31.2, 49))):
        box(x, y, w, h, r, ink, deg, about, True)

    def curve(a, b, c, e):
        return [tuple((1 - t) ** 3 * a[i] + 3 * (1 - t) ** 2 * t * b[i] + 3 * (1 - t) * t * t * c[i] + t ** 3 * e[i]
                      for i in (0, 1)) for t in (j / 16 for j in range(17))]
    for x in (0.0, 5.7):                    # horns
        shape(curve((59.2 + x, 31.2), (59 + x, 28.6), (59.8 + x, 26.6), (61.6 + x, 25.4)) +
              curve((61.6 + x, 25.4), (61.4 + x, 27.6), (61.9 + x, 29.6), (62.8 + x, 31.2)), ink, True)
    for x, y in curve((28.5, 40.5), (25, 39.8), (22.9, 37.4), (22.4, 34)):      # tail, and the tuft on it
        oval(x, y, 1.15, 1.15, ink)
    oval(22.2, 32.4, 2.2, 2.2, ink)
    for cx, cy, rx, ry, deg in ((35.6, 41.8, 4.4, 2.9, -8), (38.6, 44.2, 2.6, 2, 0), (49.4, 45.4, 3.4, 2.5, 10),
                                (51.6, 43.6, 2, 1.7, 0), (55.6, 39.4, 1.9, 1.5, 0), (62, 34.8, 1.5, 1.5, 0)):
        if not small:
            oval(cx, cy, rx, ry, gold, deg)
    return im.resize((size, size), Image.LANCZOS)


def save_icon(path):
    if path.suffix == ".ico":
        # each size drawn for itself: shrunk from the big one, the little ones lose the cow
        ims = [app_icon(n) for n in (256, 128, 64, 48, 40, 32, 24, 20, 16)]
        ims[0].save(path, sizes=[i.size for i in ims], append_images=ims[1:])
    else:
        app_icon().save(path)


def _curve(pts, n=14):
    """A smooth closed line through these points."""
    p = np.array(pts, float)
    out = []
    for i in range(len(p)):
        a, b, c, d = p[i - 1], p[i], p[(i + 1) % len(p)], p[(i + 2) % len(p)]
        for t in np.linspace(0, 1, n, endpoint=False):
            out.append(tuple(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t
                                    + (3 * b - a - 3 * c + d) * t ** 3)))
    return out


def happy_cow(size, wears="napkin"):
    """The cow on Happy Acres' signs: a proper cartoon one, winking, with a daisy in her mouth. On the farm's she wears a
    bell; on the plant's it's a napkin. (She hasn't asked what the napkin's for.) See-through round the edges."""
    up = 3
    W = size * up
    im = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    ink, cream, brown, pink, deep = (52, 30, 26, 255), (255, 250, 238, 255), (122, 62, 38, 255), (246, 176, 170, 255), \
        (214, 120, 118, 255)
    lw = W * 0.013
    P = lambda x, y: (W * (0.5 + x * 0.44), W * (0.52 + y * 0.44))

    def shape(pts, fill, line=lw, smooth=True, to=None):
        q = [P(x, y) for x, y in (_curve(pts) if smooth else pts)]
        dd = to or d
        dd.polygon(q, fill=fill)
        if line:
            dd.line(q + q[:2], fill=ink, width=int(line), joint="curve")

    def oval(x, y, rx, ry, fill, line=0.0, tilt=0.0):
        c, s = math.cos(math.radians(tilt)), math.sin(math.radians(tilt))
        shape([(x + rx * math.cos(t) * c - ry * math.sin(t) * s, y + rx * math.cos(t) * s + ry * math.sin(t) * c)
               for t in np.linspace(0, 2 * math.pi, 40, endpoint=False)], fill, line, smooth=False)

    def stroke(pts, width, col=ink):
        q = [P(x, y) for x, y in pts]
        d.line(q, fill=col, width=int(width), joint="curve")
        for x, y in (q[0], q[-1]):
            d.ellipse([x - width / 2, y - width / 2, x + width / 2, y + width / 2], fill=col)

    def arc(x, y, rx, ry, a0, a1):
        return [(x + rx * math.cos(math.radians(t)), y + ry * math.sin(math.radians(t))) for t in np.linspace(a0, a1, 24)]

    if wears == "napkin":       # tucked in under her chin
        shape([(-0.46, 0.66), (0, 0.80), (0.46, 0.66), (0.60, 1.02), (0, 1.10), (-0.60, 1.02)], (252, 252, 250, 255))
        for x in (-0.36, -0.12, 0.12, 0.36):
            stroke([(x, 0.80 + 0.06 * (1 - abs(x) * 2)), (x * 1.22, 1.03)], W * 0.018, (206, 58, 48, 255))
    else:                       # her neck, a red collar, and the bell
        shape([(-0.34, 0.50), (0.34, 0.50), (0.46, 0.84), (0.30, 1.00), (-0.30, 1.00), (-0.46, 0.84)], brown)
        shape([(-0.44, 0.72), (0, 0.82), (0.44, 0.72), (0.47, 0.84), (0, 0.95), (-0.47, 0.84)], (196, 44, 38, 255))
        shape([(-0.07, 0.86), (0.07, 0.86), (0.13, 1.02), (0.15, 1.07), (-0.15, 1.07), (-0.13, 1.02)], (246, 196, 50, 255))
    # ears, then horns
    for s in (-1, 1):
        shape([(s * 0.34, -0.42), (s * 0.62, -0.60), (s * 0.94, -0.46), (s * 0.98, -0.28), (s * 0.70, -0.16), (s * 0.40, -0.20)],
              brown if s < 0 else cream)
        shape([(s * 0.50, -0.39), (s * 0.68, -0.47), (s * 0.86, -0.37), (s * 0.70, -0.27), (s * 0.52, -0.28)], pink, 0)
        shape([(s * 0.14, -0.60), (s * 0.32, -0.66), (s * 0.47, -0.80), (s * 0.48, -1.02), (s * 0.39, -0.90),
               (s * 0.25, -0.82), (s * 0.12, -0.78)], (240, 220, 172, 255))
    # her face, with a patch over one eye that stops at the edge of it
    face = [(0, -0.70), (0.26, -0.66), (0.44, -0.44), (0.45, -0.12), (0.38, 0.16), (0.34, 0.44), (0, 0.58), (-0.34, 0.44),
            (-0.38, 0.16), (-0.45, -0.12), (-0.44, -0.44), (-0.26, -0.66)]
    shape(face, cream)
    patch, mask = Image.new("RGBA", (W, W), (0, 0, 0, 0)), Image.new("L", (W, W), 0)
    shape([(-0.10, -0.80), (-0.06, -0.50), (-0.12, -0.24), (-0.10, 0.02), (-0.24, 0.20), (-0.60, 0.24), (-0.62, -0.40),
           (-0.40, -0.80)], brown, 0, to=ImageDraw.Draw(patch))
    ImageDraw.Draw(mask).polygon([P(x, y) for x, y in _curve(face)], fill=255)
    im.paste(patch, (0, 0), Image.composite(patch.getchannel("A"), Image.new("L", (W, W), 0), mask))
    d.line([P(x, y) for x, y in _curve(face)] + [P(*face[0])], fill=ink, width=int(lw), joint="curve")
    shape([(-0.16, -0.72), (0.02, -0.84), (0.18, -0.72), (0.13, -0.56), (0.05, -0.62), (0.0, -0.50), (-0.06, -0.62), (-0.12, -0.55)],
          (150, 82, 50, 255), lw * 0.8)
    # eyes: one open, one winking
    oval(-0.23, -0.14, 0.115, 0.155, (255, 255, 255, 255), lw * 0.9)
    oval(-0.215, -0.115, 0.072, 0.105, ink)
    oval(-0.24, -0.165, 0.028, 0.036, (255, 255, 255, 255))
    for x0_, y0_, x1_, y1_ in ((-0.33, -0.22, -0.42, -0.29), (-0.29, -0.275, -0.35, -0.365)):
        stroke([(x0_, y0_), (x1_, y1_)], lw * 0.9)
    stroke(arc(0.23, -0.07, 0.125, 0.10, 195, 345), lw * 1.5)
    for x0_, y0_, x1_, y1_ in ((0.34, -0.11, 0.42, -0.15), (0.31, -0.15, 0.37, -0.22)):
        stroke([(x0_, y0_), (x1_, y1_)], lw * 0.9)
    stroke(arc(-0.24, -0.27, 0.15, 0.10, 215, 320), lw)
    stroke(arc(0.24, -0.24, 0.15, 0.10, 220, 325), lw)
    # muzzle, nostrils, the smile, and the daisy
    shape([(0, 0.18), (0.30, 0.20), (0.50, 0.38), (0.46, 0.62), (0.22, 0.76), (0, 0.78), (-0.22, 0.76), (-0.46, 0.62),
           (-0.50, 0.38), (-0.30, 0.20)], pink)
    for s in (-1, 1):
        oval(s * 0.19, 0.36, 0.06, 0.042, deep, 0, s * 24)
        oval(s * 0.19, 0.368, 0.042, 0.026, ink, 0, s * 24)
    stroke(arc(0, 0.34, 0.33, 0.29, 28, 152), lw * 1.3)
    stroke([(0.26, 0.54), (0.44, 0.60), (0.62, 0.53)], lw * 1.3, (74, 128, 62, 255))
    for k in range(9):
        a = math.radians(k * 40)
        oval(0.70 + 0.085 * math.cos(a), 0.47 + 0.085 * math.sin(a), 0.062, 0.032, (255, 255, 255, 255), lw * 0.35, k * 40)
    oval(0.70, 0.47, 0.05, 0.05, (246, 196, 50, 255), lw * 0.4)
    return im.resize((size, size), Image.LANCZOS)


class _Painted:
    """A sign painter's board: a red frame, cream inside, a cow in a ring, a ribbon. Happy Acres had both its signs done
    by the same man. Drawn twice the size and shrunk, so the edges are smooth."""
    CREAM, RED, DARK = (247, 238, 214), (178, 34, 30), (74, 22, 20)
    UP = 2

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.img = Image.new("RGB", (w * self.UP, h * self.UP), self.RED)
        self.d = ImageDraw.Draw(self.img)
        self.panel(26, 46, fill=self.CREAM)
        self.panel(44, 32, outline=self.RED, width=7 * self.UP)

    def panel(self, m, r, **how):
        self.d.rounded_rectangle([v * self.UP for v in (m, m, self.w - m, self.h - m)], r * self.UP, **how)

    def words(self, box, text, face, size, col, **how):
        centered(self.d, tuple(v * self.UP for v in box), text, font(face, size * self.UP), col, **how)

    def ring(self, cx, cy, r, cow):
        """The sunrise, and her in front of it."""
        at = lambda q: [(cx - q) * self.UP, (cy - q) * self.UP, (cx + q) * self.UP, (cy + q) * self.UP]
        self.d.ellipse(at(r * 1.06), fill=self.RED)
        self.d.ellipse(at(r), fill=(250, 214, 112))
        for k in range(0, 24, 2):
            self.d.pieslice(at(r), k * 15, k * 15 + 15, fill=(244, 186, 66))
        size = int(r * 2.06)
        cow = happy_cow(size * self.UP, cow)
        self.img.paste(cow, ((cx - size // 2) * self.UP, (cy - size // 2) * self.UP), cow)

    def ribbon(self, mid, y, half, h, text, size):
        U, d = self.UP, self.d
        for s in (-1, 1):
            d.polygon([(int((mid + s * x) * U), int((y + q) * U)) for x, q in
                       ((half - 40, 14), (half + 96, 14), (half + 52, 14 + h / 2), (half + 96, 14 + h), (half - 40, 14 + h))],
                      fill=(128, 22, 20))
        d.rectangle([(mid - half) * U, y * U, (mid + half) * U, (y + h) * U], fill=self.RED)
        self.words((mid - half, y, mid + half, y + h), text, SERIF, size, self.CREAM)

    def done(self, seed):
        """Weather: the paint's faded a little unevenly."""
        fade = Image.fromarray((tile_noise(512, 2.4, seed=seed) * 255).astype(np.uint8)).resize((self.w, self.h), Image.BICUBIC)
        a = np.asarray(self.img.resize((self.w, self.h), Image.LANCZOS), float)
        return to_img(np.clip(a * (0.95 + 0.07 * np.asarray(fade, float) / 255)[..., None], 0, 255))


def tex_sign_processing():
    """The long board over the big door of the plant."""
    b = _Painted(2560, 640)
    b.ring(372, 320, 262, "napkin")
    x0, x1 = 690, b.w - 96
    b.words((x0 + 9, 53, x1 + 9, 329), "HAPPY ACRES", PAINTED, 268, b.DARK)         # (its drop shade)
    b.words((x0, 44, x1, 320), "HAPPY ACRES", PAINTED, 268, b.RED)
    b.ribbon((x0 + x1) // 2, 338, 640, 100, " ".join("PROCESSING"), 78)
    b.words((x0, 462, x1, 580), "\u201cHappy Cows Come From Happy Acres!\u201d", SLOGAN, 86, b.DARK, stroke=1)
    return b.done(91)


def tex_sign_farm():
    """Over the main gate, both sides. The same cow: here she's got a bell on."""
    b = _Painted(2168, 800)
    b.words((90, 58, b.w - 62, 388), "HAPPY ACRES", PAINTED, 330, b.DARK)
    b.words((80, 48, b.w - 72, 378), "HAPPY ACRES", PAINTED, 330, b.RED)
    b.ring(330, 560, 184, "bell")
    mid = 1330
    b.ribbon(mid, 424, 590, 112, "FAMILY FARM  \u00b7  Est. 1987", 80)
    b.words((640, 566, 2040, 722), "\u201cWhere Every Cow Is Family\u201d", SLOGAN, 98, b.DARK, stroke=1)
    return b.done(87)


def tex_sign_no_cows():
    """On the wall by the door."""
    img, d = _fine((1024, 512), (246, 244, 236), 2)
    d.rounded_rectangle([12, 12, 1011, 499], 34, outline=(178, 34, 30), width=18)
    centered(d, (40, 40, 984, 330), "NO COWS BEYOND\nTHIS POINT", font(BOLD, 104), (178, 34, 30), spacing=10, stroke=1)
    centered(d, (40, 340, 984, 470), "(except today)", font(HANDB, 84), (40, 40, 44), stroke=1)
    return img


def tex_plant_glass():
    """A window of glass blocks: light gets in, and nobody sees."""
    w, h, nx, ny = 512, 256, 8, 4
    yy, xx = np.mgrid[0:h, 0:w]
    m = 16
    gx, gy = (xx - m) / (w - 2 * m) * nx, (yy - m) / (h - 2 * m) * ny
    fx, fy = np.abs(gx % 1 - 0.5) * 2, np.abs(gy % 1 - 0.5) * 2
    e = np.maximum(fx, fy)
    tone = np.random.default_rng(77).normal(0, 0.05, (ny + 2, nx + 2))[np.clip(gy.astype(int), 0, ny), np.clip(gx.astype(int), 0, nx)]
    bulge = 0.72 + 0.20 * (1 - e) + 0.16 * np.clip(0.5 - (gy % 1), 0, 1) + tone
    a = np.array((150, 182, 186.0))[None, None] * bulge[..., None]
    a = np.where((e > 0.86)[..., None], np.array((172, 174, 168.0)), a)
    edge = (xx < m) | (xx >= w - m) | (yy < m) | (yy >= h - m)
    a = np.where(edge[..., None], np.array((92, 98, 102.0)), a)
    return to_img(np.clip(a, 0, 255))


def tex_sign_cowshed():
    """Over the cowshed doors. The same sign painter as the big ones."""
    b = _Painted(2160, 666)
    b.words((70, 62, b.w - 54, 622), "COWSHED", PAINTED, 440, b.DARK)
    b.words((60, 52, b.w - 64, 612), "COWSHED", PAINTED, 440, b.RED)
    return b.done(83)


def tex_apron():
    """Dale's new apron. It says KISS THE COOK. Nobody has."""
    img = Image.new("RGB", (512, 512), (242, 240, 230))
    d = ImageDraw.Draw(img)
    centered(d, (30, 40, 482, 330), "KISS\nTHE COOK", font(HANDB, 116), (190, 40, 40), spacing=2, stroke=2)
    for (x, y, r) in [(120, 420, 26), (176, 452, 12), (392, 398, 16), (300, 470, 9)]:     # last summer's sauce
        d.ellipse([x - r, y - r * 0.8, x + r, y + r * 0.8], fill=(176, 92, 52))
    return img


def tex_sign_47():
    img, d = _fine((256, 256), (240, 200, 40), 4)
    d.rectangle([8, 8, 247, 247], outline=(40, 40, 40), width=10)
    centered(d, (0, 0, 256, 256), "47", font(IMPACT, 170), (30, 30, 30))
    return img


def tex_eartag(num):
    img = Image.new("RGB", (128, 128), (245, 205, 40))
    d = ImageDraw.Draw(img)
    centered(d, (0, 0, 128, 128), str(num), font(IMPACT, 80 if len(str(num)) < 3 else 60), (20, 20, 20))
    return img


def tex_eartag_mud():
    img = tex_eartag(12)
    a = np.asarray(img).astype(float)
    n = tile_noise(128, 2.0)
    m = np.clip((n - 0.2) * 3, 0, 1)[..., None]
    mud = np.array([95, 70, 40])[None, None, :]
    return to_img(a * (1 - m) + mud * m)


def tex_john_steer():
    img = Image.new("RGB", (512, 128), (40, 110, 45))
    d = ImageDraw.Draw(img)
    centered(d, (0, 0, 512, 128), "JOHN STEER", font(IMPACT, 90), (250, 215, 40))
    return img


def tex_do_not_touch():
    img, d = _fine((512, 256), (250, 220, 40), 3)
    for i in range(-10, 40):
        d.polygon([(i * 30, 0), (i * 30 + 15, 0), (i * 30 - 35, 256), (i * 30 - 50, 256)], fill=(30, 30, 30))
    d.rectangle([30, 40, 482, 216], fill=(250, 250, 245))
    centered(d, (30, 40, 482, 216), "DANGER\nDO NOT TOUCH\n(SERIOUSLY)", font(IMPACT, 50), (200, 30, 30), spacing=2)
    return img


def tex_sticky(text, color=(255, 240, 120), size=256, fsize=23):
    img, d = _fine((size, size), color, 3)
    d.rectangle([0, 0, size, 26], fill=tuple(int(c * 0.92) for c in color))
    centered(d, (10, 30, size - 10, size - 10), text, font(HANDB, fsize), (40, 40, 90))
    return img


def tex_tape(text):
    img, d = _fine((288, 88), (226, 212, 168), 4)
    d.rectangle([0, 0, 287, 6], fill=(214, 198, 150))
    d.rectangle([0, 81, 287, 87], fill=(214, 198, 150))
    centered(d, (6, 6, 282, 82), text, font(HANDB, 44 if len(text) < 7 else 32), (25, 25, 30))
    return img


def tex_trophy_plaque():
    img, d = _fine((256, 128), (60, 45, 30), 4)
    d.rectangle([10, 10, 246, 118], fill=(210, 175, 70), outline=(120, 90, 30), width=4)
    centered(d, (10, 10, 246, 118), "CHUCK \u00b7 1998\nHIGH SCORE: 117", font(BOLD, 26), (60, 40, 10))
    return img


def tex_chicken_wire():
    """Hexagonal wire netting, twisted where two wires meet, with nothing in the holes."""
    n, k = 256, 4
    img = Image.new("L", (n * k, n * k), 0)
    d = ImageDraw.Draw(img)
    cols, rows = 8, 4                   # (cells across and up; every other row's half a cell over, so rows of 2 repeat)
    w, h = n * k / cols, n * k / rows / 2
    for r in range(-1, rows * 2 + 1):
        for c in range(-1, cols + 1):
            x, y = (c + (r % 2) * 0.5) * w, r * h
            pts = [(x, y + h * 0.18), (x, y + h * 0.82)]
            d.line(pts, fill=255, width=int(2.4 * k))                                    # the twist
            for sx in (-1, 1):
                d.line([(x, y + h * 0.82), (x + sx * w / 2, y + h * 1.18)], fill=225, width=int(1.3 * k))
    a = img.resize((n, n), Image.LANCZOS)
    out = Image.new("RGBA", (n, n), (188, 190, 194, 0))
    out.putalpha(a)
    return out


def _chuck_portrait(d, x, y, s, m=1.0):
    """Chuck, head and shoulders, about his chin at (x, y), s across the head. m: the moustache's size (it's been bigger)."""
    P = lambda *pts: [(x + a * s, y + b * s) for a, b in pts]           # noqa: E731
    skin, shade, line = (232, 184, 150), (205, 150, 118), (60, 38, 28)
    shirt, dark = (168, 44, 38), (128, 30, 28)
    denim = (52, 84, 140)
    # shoulders in the red shirt, and the overalls' bib and straps
    d.polygon(P((-1.25, 1.35), (-1.12, 0.62), (-0.55, 0.36), (0.55, 0.36), (1.12, 0.62), (1.25, 1.35)), fill=shirt)
    for sx in (-1, 1):
        d.polygon(P((sx * 1.25, 1.35), (sx * 1.12, 0.62), (sx * 0.98, 0.62), (sx * 1.02, 1.35)), fill=dark)
        d.polygon(P((sx * 0.62, 0.4), (sx * 0.36, 0.4), (sx * 0.44, 1.0), (sx * 0.7, 1.0)), fill=denim)
    d.polygon(P((-0.72, 0.95), (0.72, 0.95), (0.78, 1.35), (-0.78, 1.35)), fill=denim)
    for sx in (-1, 1):
        d.ellipse(P((sx * 0.56 - 0.07, 0.94), (sx * 0.56 + 0.07, 1.08)), fill=(214, 178, 72))
    # neck, ears, head
    d.polygon(P((-0.28, 0.0), (0.28, 0.0), (0.34, 0.48), (0.0, 0.62), (-0.34, 0.48)), fill=shade)
    for sx in (-1, 1):
        d.ellipse(P((sx * 0.55 - 0.11, -0.62), (sx * 0.55 + 0.11, -0.3)), fill=shade)
    d.rounded_rectangle(P((-0.52, -1.0), (0.52, 0.12)), radius=0.36 * s, fill=skin)
    for sx in (-1, 1):
        d.ellipse(P((sx * 0.33 - 0.13, -0.42), (sx * 0.33 + 0.13, -0.2)), fill=(226, 150, 124))       # he's been out in it
    # eyes that have seen a lot of cows, and heavy brows
    for sx in (-1, 1):
        d.ellipse(P((sx * 0.22 - 0.1, -0.64), (sx * 0.22 + 0.1, -0.47)), fill=(250, 248, 240))
        d.ellipse(P((sx * 0.22 - 0.045, -0.6), (sx * 0.22 + 0.045, -0.49)), fill=(44, 30, 24))
        d.polygon(P((sx * 0.07, -0.7), (sx * 0.38, -0.76), (sx * 0.4, -0.67), (sx * 0.07, -0.62)), fill=(112, 74, 44))
    d.polygon(P((-0.07, -0.5), (0.07, -0.5), (0.13, -0.27), (0.0, -0.21), (-0.13, -0.27)), fill=shade)
    d.ellipse(P((-0.12, -0.36), (0.12, -0.2)), fill=(222, 160, 128))
    # the moustache
    for sx in (-1, 1):
        d.polygon(P((0, -0.2), (sx * 0.2 * m, -0.24), (sx * 0.42 * m, -0.12), (sx * 0.5 * m, 0.03), (sx * 0.3 * m, -0.01), (0, -0.05)),
                  fill=(120, 78, 44))
    d.arc(P((-0.14, -0.1), (0.14, 0.06)), 20, 160, fill=line, width=max(1, int(0.03 * s)))
    # the straw hat, band and all
    straw, straw2 = (226, 190, 112), (196, 156, 82)
    d.ellipse(P((-1.02, -1.16), (1.02, -0.74)), fill=straw2)
    d.ellipse(P((-1.02, -1.2), (1.02, -0.8)), fill=straw)
    d.polygon(P((-0.54, -0.98), (-0.44, -1.56), (0.44, -1.56), (0.54, -0.98)), fill=straw)
    d.ellipse(P((-0.44, -1.68), (0.44, -1.44)), fill=(234, 202, 128))
    d.polygon(P((-0.54, -0.98), (-0.515, -1.13), (0.515, -1.13), (0.54, -0.98)), fill=(150, 44, 36))


def tex_poster_employee():
    """The certificate on the shed wall. He's filled it in himself."""
    W, H = 256, 360
    img, d = _fine((W, H), (247, 242, 226), 4)
    blue, gold = (34, 58, 112), (196, 152, 58)
    d.rectangle([6, 6, W - 7, H - 7], outline=blue, width=4)
    d.rectangle([13, 13, W - 14, H - 14], outline=gold, width=2)
    centered(d, (16, 20, W - 16, 52), "EMPLOYEE", font(PAINTED, 33), blue, spacing=0)
    centered(d, (16, 52, W - 16, 78), "OF THE MONTH", font(PAINTED, 22), blue, spacing=0)
    # his picture, in a mount
    d.rectangle([54, 88, W - 55, 262], fill=(255, 253, 246), outline=(150, 140, 120), width=1)
    d.rectangle([61, 95, W - 62, 255], fill=(176, 204, 218))
    _chuck_portrait(d, W / 2, 193, 50.0)
    d.rectangle([54, 256, W - 55, 262], fill=(255, 253, 246))
    for a, b in (((54, 88), (61, 262)), ((W - 62, 88), (W - 55, 262))):
        d.rectangle([a[0], a[1], b[0], b[1]], fill=(255, 253, 246))
    # and the plate under it
    centered(d, (16, 268, W - 16, 300), "CHUCK", font(PAINTED, 29), (120, 34, 28), spacing=0)
    d.line([(70, 303), (W - 70, 303)], fill=gold, width=2)
    centered(d, (16, 306, W - 16, 342), "Every month since 1987", font(HAND, 17), (60, 56, 52), spacing=0)
    return img


def tex_photo_earl():
    img = Image.new("RGB", (320, 256), (90, 60, 40))
    d = ImageDraw.Draw(img)
    d.rectangle([14, 14, 306, 242], fill=(190, 215, 235))
    d.rectangle([14, 170, 306, 242], fill=(110, 160, 80))
    # Big Ajax the bull
    d.ellipse([60, 110, 200, 190], fill=(60, 45, 35))
    d.ellipse([170, 95, 230, 150], fill=(60, 45, 35))
    d.polygon([(175, 100), (160, 70), (185, 95)], fill=(235, 225, 190))
    d.polygon([(225, 100), (245, 70), (215, 95)], fill=(235, 225, 190))
    for lx in (75, 100, 150, 175):
        d.rectangle([lx, 180, lx + 12, 215], fill=(50, 38, 30))
    d.ellipse([200, 115, 208, 123], fill=(255, 255, 255))
    # Chuck (younger, thinner mustache)
    d.rectangle([240, 120, 280, 210], fill=(60, 90, 150))
    d.ellipse([242, 80, 278, 120], fill=(235, 190, 160))
    d.rectangle([236, 74, 284, 84], fill=(220, 190, 110))
    d.rectangle([252, 104, 268, 110], fill=(110, 70, 40))
    # ribbon
    d.ellipse([120, 60, 150, 90], fill=(40, 80, 200))
    d.polygon([(128, 88), (122, 110), (135, 100), (142, 110), (142, 88)], fill=(40, 80, 200))
    centered(d, (14, 214, 306, 242), "Me & Big Ajax, Best in Show 2009", font(HAND, 14), (30, 30, 30))
    return img


# ---------------------------------------------------------------------------
# Chuck's house: one finish per room, fabrics, screens
# ---------------------------------------------------------------------------

def _noise_img(c0, c1, beta=2.0, seed=None, size=256):
    return to_img(colorize(tile_noise(size, beta, seed=seed), c0, c1))


def tex_wall_living():
    """Warm cream with narrow tan pinstripes: the living room and hall."""
    img = _noise_img((226, 212, 180), (236, 224, 196), 1.6, seed=31)
    d = ImageDraw.Draw(img)
    for x in range(0, 256, 32):
        d.line([(x + 4, 0), (x + 4, 256)], fill=(196, 172, 128), width=2)
        d.line([(x + 9, 0), (x + 9, 256)], fill=(208, 188, 148), width=1)
    return img


def tex_wall_kitchen():
    """Buttery yellow paint over plaster."""
    return _noise_img((236, 214, 150), (246, 228, 170), 2.4, seed=32)


def tex_wall_bath():
    """Pale mint gloss paint (the tiles go halfway up)."""
    return _noise_img((200, 224, 212), (214, 236, 224), 2.4, seed=36)


def tex_wall_office():
    """Knotty pine panelling, the kind every den had."""
    n = tile_noise(256, 3.0, seed=33)
    img = to_img(colorize(n, (150, 104, 62), (178, 128, 80)))
    d = ImageDraw.Draw(img)
    for x in range(0, 256, 42):
        d.line([(x, 0), (x, 256)], fill=(96, 62, 36), width=3)
        d.line([(x + 3, 0), (x + 3, 256)], fill=(190, 140, 92), width=1)
    rng = np.random.default_rng(34)
    for _ in range(9):
        cx, cy = int(rng.uniform(0, 256)), int(rng.uniform(0, 256))
        d.ellipse([cx - 5, cy - 3, cx + 5, cy + 3], fill=(110, 70, 40))
    return img


def tex_wall_bedroom():
    """Dusty blue with a thin white stripe."""
    img = _noise_img((150, 170, 186), (162, 182, 198), 1.8, seed=35)
    d = ImageDraw.Draw(img)
    for x in range(0, 256, 64):
        d.line([(x + 20, 0), (x + 20, 256)], fill=(214, 222, 228), width=3)
    return img


def tex_tiles_kitchen():
    """Cream and terracotta squares with soft grout."""
    size = 256
    img = Image.new("RGB", (size, size), (220, 206, 186))
    d = ImageDraw.Draw(img)
    s = 64
    for x in range(4):
        for y in range(4):
            c = (184, 102, 70) if (x + y) % 2 else (232, 220, 196)
            d.rectangle([x * s + 2, y * s + 2, x * s + s - 2, y * s + s - 2], fill=c)
    return img.filter(ImageFilter.GaussianBlur(0.6))


def tex_tiles_bath():
    """Small white wall-and-floor tiles, a few pale blue ones."""
    size = 256
    img = Image.new("RGB", (size, size), (176, 180, 184))
    d = ImageDraw.Draw(img)
    s = 32
    rng = np.random.default_rng(36)
    for x in range(8):
        for y in range(8):
            c = (170, 205, 225) if rng.random() < 0.12 else (238, 240, 240)
            d.rectangle([x * s + 1, y * s + 1, x * s + s - 2, y * s + s - 2], fill=c)
    return img


def tex_carpet_house():
    """Oatmeal carpet (it used to be grass green, which looked like a lawn indoors)."""
    return _noise_img((168, 146, 116), (186, 164, 132), 0.6, seed=37)


def tex_quilt():
    """Patchwork quilt with stitched seams."""
    size = 256
    img = Image.new("RGB", (size, size), (230, 220, 200))
    d = ImageDraw.Draw(img)
    cols = [(170, 60, 55), (60, 90, 140), (228, 214, 186), (90, 120, 70), (200, 150, 70), (130, 70, 90)]
    rng = np.random.default_rng(38)
    s = 64
    for x in range(4):
        for y in range(4):
            c = cols[int(rng.integers(0, len(cols)))]
            d.rectangle([x * s, y * s, x * s + s, y * s + s], fill=c)
            if (x + y) % 2:
                d.polygon([(x * s, y * s), (x * s + s, y * s), (x * s, y * s + s)],
                          fill=tuple(min(255, v + 25) for v in c))
    for i in range(0, size, s):
        for k in range(0, size, 8):
            d.line([(i + 1, k), (i + 1, k + 4)], fill=(245, 240, 225), width=1)
            d.line([(k, i + 1), (k + 4, i + 1)], fill=(245, 240, 225), width=1)
    return img


def tex_upholstery():
    """A mustard corduroy for the sofa and armchair."""
    n = tile_noise(256, 1.2, seed=39)
    a = colorize(n, (150, 112, 40), (170, 130, 52))
    a[:, ::4, :] *= 0.86                      # the cords
    return to_img(a)


def tex_books():
    """Rows of book spines for the shelves."""
    img = Image.new("RGB", (256, 256), (60, 40, 25))
    d = ImageDraw.Draw(img)
    rng = np.random.default_rng(40)
    cols = [(120, 30, 30), (30, 60, 110), (40, 90, 50), (150, 120, 60), (90, 60, 100), (180, 160, 120), (60, 50, 40)]
    for row in range(4):
        y0, y1 = row * 64 + 6, row * 64 + 62
        x = 0
        while x < 256:
            w = int(rng.integers(8, 18))
            top = y0 + int(rng.integers(0, 12))
            c = cols[int(rng.integers(0, len(cols)))]
            d.rectangle([x, top, x + w - 1, y1], fill=c)
            d.line([(x + 2, top + 8), (x + w - 3, top + 8)], fill=(220, 200, 140), width=1)
            d.line([(x + 2, y1 - 10), (x + w - 3, y1 - 10)], fill=(220, 200, 140), width=1)
            x += w + 1
    return img


def tex_keyboard():
    """A beige keyboard seen from above."""
    img = Image.new("RGB", (512, 160), (206, 198, 176))
    d = ImageDraw.Draw(img)
    for r in range(5):
        y = 12 + r * 28
        x = 12 + (r % 2) * 8
        while x < 380:
            w = 26 if not (r == 4 and 120 < x < 260) else 150
            d.rounded_rectangle([x, y, x + w - 3, y + 24], radius=3, fill=(232, 226, 208), outline=(160, 152, 132))
            x += w
    for r in range(4):
        for c in range(4):
            x, y = 400 + c * 27, 12 + r * 28
            d.rounded_rectangle([x, y, x + 24, y + 24], radius=3, fill=(232, 226, 208), outline=(160, 152, 132))
    return img


def tex_painting_barn():
    """A little oil painting of a red barn under a big sky (Chuck's mother painted it)."""
    img = Image.new("RGB", (256, 192), (120, 170, 210))
    d = ImageDraw.Draw(img)
    for y in range(0, 110):
        k = y / 110
        d.line([(0, y), (256, y)], fill=(int(110 + 90 * k), int(160 + 60 * k), int(210 + 20 * k)))
    d.ellipse([190, 20, 226, 56], fill=(250, 230, 160))
    d.polygon([(0, 120), (60, 92), (130, 112), (200, 90), (256, 108), (256, 192), (0, 192)], fill=(92, 140, 70))
    d.polygon([(0, 150), (256, 132), (256, 192), (0, 192)], fill=(110, 158, 78))
    d.rectangle([70, 100, 130, 150], fill=(160, 40, 35))
    d.polygon([(64, 102), (100, 76), (136, 102)], fill=(90, 40, 35))
    d.rectangle([92, 122, 108, 150], fill=(230, 220, 200))
    d.rectangle([150, 112, 162, 150], fill=(200, 200, 205))
    d.ellipse([150, 104, 162, 116], fill=(200, 200, 205))
    return img.filter(ImageFilter.GaussianBlur(0.8))


def _crt(img):
    """Scanlines, a soft glow and a darker rim: an old tube screen."""
    a = np.asarray(img).astype(float)
    a[::3, :, :] *= 0.82
    h, w = a.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    r = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2)
    a *= np.clip(1.15 - 0.35 * r ** 2, 0.55, 1.0)[..., None]
    return to_img(a).filter(ImageFilter.GaussianBlur(0.7))


def tex_tv():
    """Channel 4's cooking show: Carl, a grill, a steak, and a caption nobody here wants to read."""
    img = Image.new("RGB", (512, 384), (70, 50, 40))
    d = ImageDraw.Draw(img)
    # studio: warm back wall with a window flat, a counter, a grill
    d.rectangle([0, 0, 512, 250], fill=(176, 120, 76))
    d.rectangle([40, 30, 190, 150], fill=(150, 200, 230), outline=(250, 240, 220), width=6)
    d.line([(115, 30), (115, 150)], fill=(250, 240, 220), width=5)
    d.line([(40, 90), (190, 90)], fill=(250, 240, 220), width=5)
    d.rectangle([0, 250, 512, 384], fill=(96, 70, 50))
    d.rectangle([0, 238, 512, 262], fill=(220, 214, 200))
    # Carl: chef's whites, a tall hat, a very big grin
    d.rectangle([300, 120, 400, 250], fill=(245, 245, 240))
    d.ellipse([318, 60, 382, 124], fill=(236, 190, 160))
    d.rectangle([322, 12, 378, 66], fill=(250, 250, 250))
    d.ellipse([314, 0, 386, 36], fill=(250, 250, 250))
    d.ellipse([332, 84, 342, 94], fill=(40, 30, 30))
    d.ellipse([358, 84, 368, 94], fill=(40, 30, 30))
    d.arc([334, 92, 366, 116], 10, 170, fill=(120, 40, 40), width=4)
    d.line([(400, 150), (450, 110)], fill=(245, 245, 240), width=16)
    d.line([(446, 112), (470, 70)], fill=(160, 160, 170), width=5)                 # the tongs
    # the grill and the steak
    d.rectangle([180, 196, 330, 244], fill=(40, 40, 42))
    for x in range(186, 326, 12):
        d.line([(x, 196), (x, 208)], fill=(90, 90, 95), width=3)
    d.ellipse([210, 176, 300, 212], fill=(120, 50, 36), outline=(70, 26, 20), width=3)
    for k in range(3):
        d.line([(222 + k * 22, 184), (238 + k * 22, 204)], fill=(60, 24, 18), width=3)
    # lower third caption and the channel bug
    d.rectangle([0, 292, 512, 356], fill=(180, 30, 30))
    d.rectangle([0, 292, 512, 298], fill=(250, 210, 80))
    centered(d, (0, 298, 512, 356), "BEEF TONIGHT!", font(IMPACT, 44), (255, 250, 230))
    d.ellipse([446, 16, 494, 64], fill=(250, 250, 250))
    centered(d, (446, 16, 494, 64), "4", font(IMPACT, 34), (180, 30, 30))
    centered(d, (0, 356, 512, 384), "Cooking with Carl, weeknights at 6", font(BOLD, 18), (240, 230, 210))
    return _crt(img)


def _os_frame(title):
    """A ChuckOS 95 desktop with one window open; returns (img, draw, window box)."""
    img = Image.new("RGB", (512, 384), (32, 120, 120))
    d = ImageDraw.Draw(img)
    # desktop icons
    for i, label in enumerate(["My Cows", "Taxes", "Solitaire"]):
        y = 16 + i * 64
        d.rectangle([18, y, 50, y + 30], fill=(240, 230, 150), outline=(20, 20, 20))
        centered(d, (0, y + 32, 70, y + 50), label, font(BOLD, 11), (255, 255, 255))
    # taskbar
    d.rectangle([0, 352, 512, 384], fill=(192, 192, 192))
    d.line([(0, 353), (512, 353)], fill=(255, 255, 255), width=2)
    d.rectangle([4, 357, 74, 380], fill=(200, 200, 200), outline=(40, 40, 40))
    centered(d, (4, 357, 74, 380), "Start", font(BOLD, 14), (10, 10, 10))
    d.rectangle([440, 357, 508, 380], fill=(200, 200, 200), outline=(128, 128, 128))
    centered(d, (440, 357, 508, 380), "4:52 PM", font(BOLD, 12), (10, 10, 10))
    # the window
    box = (96, 52, 480, 330)
    d.rectangle(box, fill=(212, 208, 200), outline=(20, 20, 20), width=2)
    d.rectangle([box[0] + 3, box[1] + 3, box[2] - 3, box[1] + 26], fill=(20, 40, 140))
    d.text((box[0] + 10, box[1] + 6), title, font=font(BOLD, 14), fill=(255, 255, 255))
    for i, c in enumerate("_□x"):
        x = box[2] - 70 + i * 22
        d.rectangle([x, box[1] + 6, x + 18, box[1] + 23], fill=(200, 200, 200), outline=(40, 40, 40))
    return img, d, box


def tex_monitor_login():
    img, d, (x0, y0, x1, y1) = _os_frame("Welcome to ChuckOS 95")
    smiling_cow(d, x0 + 64, y0 + 110, 34, wink=False)
    d.text((x0 + 120, y0 + 50), "Type your password to", font=font(BOLD, 15), fill=(20, 20, 20))
    d.text((x0 + 120, y0 + 70), "log on to ChuckOS.", font=font(BOLD, 15), fill=(20, 20, 20))
    d.text((x0 + 120, y0 + 112), "User name:", font=font(BOLD, 14), fill=(20, 20, 20))
    d.rectangle([x0 + 210, y0 + 108, x1 - 20, y0 + 130], fill=(255, 255, 255), outline=(60, 60, 60))
    d.text((x0 + 216, y0 + 111), "CHUCK", font=font(BOLD, 14), fill=(10, 10, 10))
    d.text((x0 + 120, y0 + 146), "Password:", font=font(BOLD, 14), fill=(20, 20, 20))
    d.rectangle([x0 + 210, y0 + 142, x1 - 20, y0 + 164], fill=(255, 255, 255), outline=(60, 60, 60))
    d.line([(x0 + 216, y0 + 146), (x0 + 216, y0 + 160)], fill=(10, 10, 10), width=2)
    for i, label in enumerate(["OK", "Cancel"]):
        bx = x0 + 150 + i * 100
        d.rectangle([bx, y0 + 200, bx + 84, y0 + 228], fill=(212, 208, 200), outline=(20, 20, 20), width=2)
        centered(d, (bx, y0 + 200, bx + 84, y0 + 228), label, font(BOLD, 14), (10, 10, 10))
    d.text((x0 + 20, y0 + 244), "Hint: my best friend (NOT Dale)", font=font(BOLD, 12), fill=(90, 20, 20))
    return _crt(img)


def tex_monitor_inbox():
    img, d, (x0, y0, x1, y1) = _os_frame("ChuckOS Mail - Inbox (3)")
    rows = [("Dale", "RE: sunday!!!"), ("Happy Acres Processing", "RE: Pickup confirmation"), ("Mom", "(no subject)")]
    d.rectangle([x0 + 8, y0 + 34, x1 - 8, y0 + 56], fill=(180, 176, 168))
    d.text((x0 + 14, y0 + 38), "From", font=font(BOLD, 13), fill=(10, 10, 10))
    d.text((x0 + 240, y0 + 38), "Subject", font=font(BOLD, 13), fill=(10, 10, 10))
    for i, (who, subj) in enumerate(rows):
        y = y0 + 60 + i * 30
        if i == 0:
            d.rectangle([x0 + 8, y - 2, x1 - 8, y + 24], fill=(20, 40, 140))
        col = (255, 255, 255) if i == 0 else (10, 10, 10)
        d.text((x0 + 14, y + 3), who, font=font(BOLD, 13), fill=col)
        f13 = font(BOLD, 13)
        room = x1 - 14 - (x0 + 240)
        while f13.getlength(subj) > room and len(subj) > 4:
            subj = subj[:-2].rstrip() + "…"
        d.text((x0 + 240, y + 3), subj, font=f13, fill=col)
    d.rectangle([x0 + 8, y0 + 160, x1 - 8, y1 - 10], fill=(255, 255, 255), outline=(90, 90, 90))
    for i, line in enumerate(["Chuck buddy. Can't wait for Sunday.", "I'm bringing the good potato salad.",
                              "Re: the other thing. We're agreed..."]):
        d.text((x0 + 16, y0 + 168 + i * 20), line, font=font(BOLD, 13), fill=(20, 20, 20))
    return _crt(img)


def tex_calendar():
    img, d = _fine((256, 320), (250, 250, 245), 3)
    d.rectangle([0, 0, 256, 120], fill=(120, 170, 90))
    smiling_cow(d, 128, 62, 42, wink=False)
    centered(d, (0, 122, 256, 150), "MOO-VEMBER", font(IMPACT, 26), (40, 40, 40))
    for r in range(5):
        for c in range(7):
            x, y = 12 + c * 33, 160 + r * 30
            d.rectangle([x, y, x + 30, y + 27], outline=(150, 150, 150))
            n = r * 7 + c + 1
            if n <= 30:
                d.text((x + 3, y + 2), str(n), font=font(BOLD, 12), fill=(60, 60, 60))
    d.line([(12 + 6 * 33, 160 + 2 * 30), (12 + 6 * 33 + 30, 160 + 2 * 30 + 27)], fill=(220, 30, 30), width=4)
    d.line([(12 + 6 * 33 + 30, 160 + 2 * 30), (12 + 6 * 33, 160 + 2 * 30 + 27)], fill=(220, 30, 30), width=4)
    return img


def tex_cookbook():
    img = Image.new("RGB", (200, 280), (170, 40, 35))
    d = ImageDraw.Draw(img)
    centered(d, (10, 20, 190, 260), "101\nWAYS\nTO COOK\nA COW", font(IMPACT, 40), (250, 230, 190), spacing=2)
    return img


def tex_window_bars():
    """The barn windows' glass and glazing bars: a cross of white bars on faintly sky-tinted, nearly clear glass.
    As a texture (not 5 cm boxes) the bars blend smoothly into the glass from far off instead of breaking up into
    a crawl of white and red pixels when the 3D is drawn small (low graphics). Sized for a 1.6 x 1.0 m window: the
    bars come out 5 cm wide. Where it's clear the colour is still the bar's white, so the mip levels don't darken
    the bars' edges."""
    w, h = 512, 320
    bar = np.array([238, 235, 225], dtype=float)
    glass = np.array([200, 222, 238], dtype=float)
    yy, xx = np.mgrid[0:h, 0:w].astype(float)
    half_v = 0.05 / 1.6 * w / 2
    half_h = 0.05 / 1.0 * h / 2
    # coverage of each bar with a one-pixel soft edge
    cv = np.clip(half_v + 0.5 - np.abs(xx + 0.5 - w / 2), 0, 1)
    ch = np.clip(half_h + 0.5 - np.abs(yy + 0.5 - h / 2), 0, 1)
    cov = np.maximum(cv, ch)
    # the glass: a soft diagonal sheen, barely there
    sheen = 0.5 + 0.5 * np.sin((xx * 0.8 + yy) / (w + h) * math.pi * 2.0)
    ga = 0.05 + 0.05 * sheen
    rgb = glass[None, None, :] * (1 - cov[..., None]) + bar[None, None, :] * cov[..., None]
    a = np.maximum(cov, ga)
    img = np.concatenate([rgb, a[..., None] * 255], axis=2)
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), "RGBA")


def tex_window():
    """Window glass: sky reflection, two highlight streaks and a white mullion cross."""
    w = h = 128
    y = np.linspace(0, 1, h)[:, None]
    top = np.array([150, 175, 200], dtype=float)
    bot = np.array([45, 60, 80], dtype=float)
    a = top[None, None, :] * (1 - y[..., None]) + bot[None, None, :] * y[..., None]
    a = np.repeat(a, w, axis=1)
    xx = np.arange(w)[None, :]
    yy = np.arange(h)[:, None]
    for off, wid, k in ((20, 14, 0.35), (58, 6, 0.25)):
        band = np.abs((xx + yy * 0.8) - (off + 40)) < wid
        a = np.where(band[..., None], a + (255 - a) * k, a)
    img = to_img(a)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w - 1, h - 1], outline=(245, 245, 240), width=7)
    d.rectangle([w // 2 - 3, 0, w // 2 + 3, h], fill=(245, 245, 240))
    d.rectangle([0, h // 2 - 3, w, h // 2 + 3], fill=(245, 245, 240))
    return img


def tex_welcome_mat():
    img = Image.new("RGB", (384, 192), (150, 110, 60))
    d = ImageDraw.Draw(img)
    d.rectangle([10, 10, 374, 182], outline=(90, 60, 30), width=6)
    centered(d, (10, 10, 374, 182), "WELCOME", font(IMPACT, 80), (90, 60, 30))
    return img


def tex_road_sign_steak():
    """The highway sign past the main gate: how far it is to anywhere."""
    k, (w, h), white = 2, (1200, 600), (248, 250, 248)
    img, d = _fine((w, h), (0, 96, 58), k)
    d.rounded_rectangle([14, 14, w - 15, h - 15], radius=44, outline=white, width=9)
    for y, up, name, miles in ((56, True, "FREEDOM", "12"), (312, False, "HAPPY ACRES", "0")):
        mid, s = y + 116, -1 if up else 1
        d.polygon([(118, mid + s * 88), (118 - 66, mid + s * 12), (118 - 22, mid + s * 12), (118 - 22, mid - s * 84),
                   (118 + 22, mid - s * 84), (118 + 22, mid + s * 12), (118 + 66, mid + s * 12)], fill=white)
        f = font(BOLD, 104)
        for text, x in ((name, 224), (miles, None)):
            bb = d.textbbox((0, 0), text, font=f)
            d.text((x - bb[0] if x else w - 72 - bb[2], mid - (bb[1] + bb[3]) / 2), text, font=f, fill=white)
    return img


# --------------------------------------------------------------------------
# item icons (64x64 RGBA, crude on purpose)
# --------------------------------------------------------------------------

def _icon():
    img = Image.new("RGBA", (96, 96), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img)


OUT = (30, 25, 20, 255)


def icon_rock():
    img, d = _icon()
    d.polygon([(18, 60), (26, 34), (50, 24), (74, 36), (80, 62), (58, 76), (30, 74)], fill=(140, 138, 132), outline=OUT, width=4)
    d.line([(40, 40), (56, 50)], fill=(100, 100, 95), width=3)
    return img


def icon_page():
    img, d = _icon()
    d.polygon([(22, 12), (70, 12), (78, 22), (76, 86), (20, 84)], fill=(235, 228, 200), outline=OUT, width=3)
    for y in range(28, 80, 10):
        d.line([(28, y), (68, y)], fill=(90, 110, 160), width=2)
    d.ellipse([48, 56, 76, 84], fill=(160, 130, 90, 180))
    return img


def icon_pliers():
    img, d = _icon()
    d.line([(20, 80), (50, 44)], fill=(200, 40, 40), width=10)
    d.line([(76, 80), (46, 44)], fill=(200, 40, 40), width=10)
    d.polygon([(44, 48), (40, 14), (50, 14), (52, 44)], fill=(150, 150, 160), outline=OUT)
    d.polygon([(52, 48), (56, 14), (46, 14), (44, 44)], fill=(170, 170, 180), outline=OUT)
    d.ellipse([42, 40, 54, 52], fill=(120, 120, 130), outline=OUT)
    return img


def icon_radio():
    img, d = _icon()
    d.rounded_rectangle([12, 30, 84, 80], radius=8, fill=(170, 60, 50), outline=OUT, width=4)
    d.ellipse([20, 40, 50, 70], fill=(60, 50, 45), outline=OUT, width=2)
    d.rectangle([56, 42, 78, 52], fill=(240, 230, 190))
    d.line([(70, 30), (84, 8)], fill=OUT, width=3)
    return img


def icon_cowbell():
    img, d = _icon()
    d.polygon([(30, 20), (66, 20), (80, 74), (16, 74)], fill=(200, 170, 70), outline=OUT, width=4)
    d.ellipse([40, 68, 56, 84], fill=(90, 80, 60), outline=OUT, width=2)
    d.rectangle([40, 8, 56, 22], fill=(120, 80, 50), outline=OUT, width=2)
    return img


def icon_key(color=(220, 190, 60)):
    img, d = _icon()
    d.ellipse([10, 30, 42, 62], fill=color, outline=OUT, width=4)
    d.ellipse([20, 40, 32, 52], fill=(0, 0, 0, 0))
    d.rectangle([40, 42, 86, 50], fill=color, outline=OUT, width=2)
    d.rectangle([70, 50, 76, 62], fill=color, outline=OUT, width=2)
    d.rectangle([80, 50, 86, 58], fill=color, outline=OUT, width=2)
    return img


def icon_jerrycan():
    img, d = _icon()
    d.rounded_rectangle([18, 22, 78, 86], radius=6, fill=(200, 40, 35), outline=OUT, width=4)
    d.line([(24, 30), (72, 78)], fill=(150, 25, 25), width=4)
    d.line([(72, 30), (24, 78)], fill=(150, 25, 25), width=4)
    d.rectangle([28, 10, 50, 22], fill=(60, 60, 60), outline=OUT, width=2)
    return img


def icon_sparkplug():
    img, d = _icon()
    d.rectangle([40, 8, 56, 40], fill=(240, 240, 240), outline=OUT, width=3)
    d.polygon([(34, 40), (62, 40), (62, 58), (34, 58)], fill=(150, 150, 160), outline=OUT)
    d.rectangle([42, 58, 54, 80], fill=(170, 170, 170), outline=OUT, width=2)
    d.line([(54, 82), (46, 88)], fill=OUT, width=3)
    return img


def icon_score():
    img, d = _icon()
    d.rectangle([14, 10, 82, 86], fill=(245, 240, 225), outline=OUT, width=3)
    for y in (26, 46, 66):
        for k in range(5):
            d.line([(20, y + k * 3), (76, y + k * 3)], fill=(60, 60, 60), width=1)
    for x, y in [(26, 30), (38, 27), (52, 33), (64, 29), (30, 52), (48, 49), (62, 55)]:
        d.ellipse([x - 4, y - 3, x + 4, y + 3], fill=(40, 30, 20))
        d.line([(x + 3, y), (x + 3, y - 12)], fill=(40, 30, 20), width=2)
    return img


def icon_photo():
    img, d = _icon()
    d.rectangle([10, 16, 86, 80], fill=(110, 75, 45), outline=OUT, width=3)
    d.rectangle([18, 24, 78, 72], fill=(190, 215, 235))
    d.ellipse([26, 44, 56, 66], fill=(60, 45, 35))
    d.ellipse([50, 38, 64, 52], fill=(60, 45, 35))
    return img


def icon_glasses():
    img, d = _icon()
    # pale lenses and brown rims: black wire on the bar's black square, it was an empty slot
    for x in (8, 52):
        d.ellipse([x, 32, x + 36, 66], fill=(206, 226, 236), outline=(168, 112, 62), width=6)
        d.line([(x + 11, 54), (x + 20, 41)], fill=(255, 255, 255), width=3)
    d.line([(43, 45), (53, 45)], fill=(168, 112, 62), width=6)
    return img


def icon_bucket():
    img, d = _icon()
    d.polygon([(18, 28), (78, 28), (70, 84), (26, 84)], fill=(150, 150, 155), outline=OUT, width=4)
    d.arc([18, 6, 78, 50], 180, 360, fill=OUT, width=4)
    d.ellipse([18, 22, 78, 34], fill=(120, 120, 125), outline=OUT, width=2)
    return img


def icon_boot():
    img, d = _icon()
    d.polygon([(30, 10), (54, 10), (56, 60), (82, 66), (82, 84), (26, 84)], fill=(40, 110, 50), outline=OUT, width=4)
    return img


def icon_rubber_chicken():
    img, d = _icon()
    d.ellipse([18, 36, 66, 70], fill=(250, 220, 60), outline=OUT, width=3)
    d.line([(62, 44), (80, 18)], fill=(250, 220, 60), width=10)
    d.ellipse([72, 8, 90, 26], fill=(250, 220, 60), outline=OUT, width=3)
    d.polygon([(88, 16), (96, 20), (88, 22)], fill=(240, 120, 30))
    d.polygon([(76, 6), (80, 0), (84, 8)], fill=(220, 30, 30))
    d.line([(30, 68), (26, 88)], fill=(240, 120, 30), width=4)
    d.line([(46, 68), (50, 88)], fill=(240, 120, 30), width=4)
    return img


def icon_moustache():
    img, d = _icon()
    d.chord([10, 30, 50, 70], 0, 180, fill=(80, 50, 30), outline=OUT, width=3)
    d.chord([46, 30, 86, 70], 0, 180, fill=(80, 50, 30), outline=OUT, width=3)
    return img


def icon_shotgun():
    img, d = _icon()
    d.polygon([(6, 60), (30, 50), (40, 60), (14, 76)], fill=(120, 75, 40), outline=OUT, width=3)
    d.rectangle([30, 48, 90, 56], fill=(70, 70, 75), outline=OUT, width=2)
    d.rectangle([30, 56, 80, 62], fill=(60, 60, 65), outline=OUT, width=2)
    return img


def icon_plank():
    img, d = _icon()
    d.polygon([(8, 70), (76, 12), (88, 24), (20, 82)], fill=(170, 130, 80), outline=OUT, width=3)
    return img


def icon_fuse():
    img, d = _icon()
    d.rectangle([26, 36, 70, 60], fill=(240, 240, 230), outline=OUT, width=3)
    d.rectangle([14, 40, 26, 56], fill=(200, 170, 70), outline=OUT, width=2)
    d.rectangle([70, 40, 82, 56], fill=(200, 170, 70), outline=OUT, width=2)
    d.line([(34, 48), (62, 48)], fill=(200, 40, 40), width=3)
    return img


def icon_clover():
    img, d = _icon()
    g = (240, 200, 40)
    for cx, cy in [(48, 26), (30, 48), (66, 48)]:
        d.ellipse([cx - 16, cy - 16, cx + 16, cy + 16], fill=g, outline=OUT, width=3)
    d.line([(48, 52), (56, 88)], fill=(150, 120, 20), width=5)
    return img


def icon_shells():
    img, d = _icon()
    for x0 in (22, 50):
        d.rectangle([x0, 22, x0 + 22, 64], fill=(190, 35, 30), outline=OUT, width=3)
        d.rectangle([x0, 62, x0 + 22, 80], fill=(215, 175, 70), outline=OUT, width=3)
    return img


def icon_ammo_tin():
    img, d = _icon()
    d.rectangle([12, 34, 84, 76], fill=(80, 95, 55), outline=OUT, width=4)
    d.rectangle([10, 28, 86, 38], fill=(65, 80, 45), outline=OUT, width=3)
    d.rectangle([38, 50, 58, 60], fill=(230, 215, 80))
    return img


def tex_sign_deerstand():
    img, d = _fine((256, 184), (150, 115, 70), 4)
    for y in range(0, 184, 46):
        d.line([(0, y), (256, y)], fill=(120, 90, 55), width=3)
    centered(d, (8, 8, 248, 176), "DEER STAND\nDO NOT SHAKE\n-C", font(IMPACT, 40), (250, 246, 232), spacing=6)
    return img


def tex_hay_tag():
    """The label on the bale across the tractor's bonnet, right in front of whoever's driving, and Chuck's answer."""
    img, d = _fine((640, 400), (246, 240, 222), 3)
    d.rectangle([10, 10, 629, 389], outline=(190, 40, 35), width=10)
    d.rectangle([20, 20, 619, 104], fill=(190, 40, 35))
    centered(d, (30, 22, 610, 102), "WARNING", font(IMPACT, 66), (250, 246, 232))
    centered(d, (34, 112, 606, 262), "DO NOT STACK ABOVE\nDRIVER'S EYE LEVEL", font(BOLD, 50), (40, 36, 32), spacing=8)
    centered(d, (40, 276, 600, 372), "Dale is tall.  -C", font(HANDB, 58), (40, 60, 150), stroke=1)
    return img


def _bumper(text, paper, ink):
    img = Image.new("RGB", (512, 120), paper)
    d = ImageDraw.Draw(img)
    d.rectangle([6, 6, 505, 113], outline=ink, width=5)
    centered(d, (16, 8, 496, 112), text, font(IMPACT, 46), ink)
    return img


def tex_bumper_chuck():
    """On the back of Chuck's pickup."""
    return _bumper("I BRAKE FOR BARBECUE", (246, 238, 214), (180, 36, 30))


def tex_bumper_dale():
    """And on Dale's, who doesn't."""
    return _bumper("HONK IF YOU'RE HUNGRY", (250, 214, 70), (30, 40, 90))


def tex_plant_board(days="4,212"):
    img, d = _fine((768, 320), (245, 245, 240), 3)
    d.rectangle([6, 6, 761, 313], outline=(30, 120, 60), width=10)
    centered(d, (20, 20, 748, 110), "THIS PLANT HAS GONE", font(BOLD, 46), (30, 30, 30), stroke=1)
    d.rectangle([254, 118, 514, 214], fill=(25, 25, 25))
    centered(d, (254, 118, 514, 214), days, font(IMPACT, 80), (240, 220, 60) if days != "0" else (250, 80, 60))
    centered(d, (20, 222, 748, 300), "DAYS WITHOUT AN INCIDENT", font(BOLD, 46), (30, 30, 30), stroke=1)
    return img


def tex_sign_incident():
    """By the plant's back door (co-op's last level): why it's locked."""
    img, d = _fine((768, 480), (246, 246, 240), 3)
    d.rectangle([8, 8, 759, 471], outline=(190, 30, 25), width=12)
    d.rectangle([20, 20, 747, 140], fill=(190, 30, 25))
    centered(d, (24, 24, 744, 136), "EMERGENCY EXIT", font(IMPACT, 88), (250, 246, 236))
    centered(d, (30, 150, 738, 330), "UNLOCKS ONLY IN THE EVENT\nOF AN INCIDENT", font(BOLD, 48), (35, 33, 32), spacing=12)
    centered(d, (40, 340, 728, 456), "Never needed it yet!  -C", font(HANDB, 56), (40, 60, 150), stroke=1)
    return img


def tex_sign_estop():
    img, d = _fine((520, 280), (200, 28, 24), 4)
    d.rectangle([10, 10, 509, 269], outline=(250, 246, 236), width=8)
    centered(d, (20, 24, 500, 142), "EMERGENCY", font(IMPACT, 88), (250, 246, 236))
    centered(d, (20, 140, 500, 258), "STOP", font(IMPACT, 100), (250, 246, 236))
    return img


def tex_sign_pedal():
    img, d = _fine((640, 384), (240, 196, 44), 3)
    d.rectangle([10, 10, 629, 373], outline=(30, 28, 26), width=10)
    centered(d, (24, 30, 616, 190), "LINE", font(IMPACT, 130), (30, 28, 26))
    centered(d, (24, 196, 616, 350), "RUNS WHILE YOU\nSTAND ON PEDAL", font(BOLD, 54), (30, 28, 26), spacing=10)
    return img


def tex_stamp_grade_a():
    """The face of the plant's press."""
    img, d = _fine((512, 512), (78, 82, 88), 2)
    d.ellipse([10, 10, 501, 501], fill=(214, 60, 70))
    d.ellipse([34, 34, 477, 477], outline=(250, 240, 236), width=12)
    centered(d, (60, 78, 452, 170), "GRADE", font(IMPACT, 88), (250, 240, 236))
    centered(d, (60, 160, 452, 440), "A", font(IMPACT, 280), (250, 240, 236))
    return img


def icon_heart(full=True):
    img, d = _icon()
    col = (220, 50, 50) if full else (60, 40, 40)
    d.ellipse([12, 18, 50, 56], fill=col, outline=OUT, width=4)
    d.ellipse([46, 18, 84, 56], fill=col, outline=OUT, width=4)
    d.polygon([(15, 46), (48, 84), (81, 46)], fill=col, outline=OUT)
    d.line([(15, 46), (48, 84), (81, 46)], fill=OUT, width=4)
    d.rectangle([22, 36, 74, 50], fill=col)
    if full:
        d.ellipse([22, 26, 34, 38], fill=(255, 160, 150))
    return img


def icon_egg():
    img, d = _icon()
    d.ellipse([26, 14, 70, 84], fill=(250, 245, 230), outline=OUT, width=4)
    return img


def icon_pencil():
    img, d = _icon()
    d.polygon([(14, 80), (22, 64), (74, 12), (84, 22), (32, 74)], fill=(250, 200, 50), outline=OUT, width=3)
    d.polygon([(14, 80), (22, 64), (32, 74)], fill=(230, 190, 150))
    return img


def icon_horseshoe():
    img, d = _icon()
    d.arc([16, 14, 80, 78], 150, 390, fill=(140, 140, 150), width=14)
    d.arc([16, 14, 80, 78], 150, 390, fill=OUT, width=2)
    return img


def icon_coffee():
    img, d = _icon()
    d.rectangle([22, 26, 64, 82], fill=(240, 240, 240), outline=OUT, width=4)
    d.arc([56, 38, 80, 64], 270, 90, fill=OUT, width=5)
    d.rectangle([26, 30, 60, 40], fill=(90, 50, 20))
    for x in (32, 44, 56):
        d.arc([x - 6, 4, x + 6, 24], 90, 270, fill=(180, 180, 180), width=2)
    return img


def icon_tincan():
    img, d = _icon()
    d.rectangle([26, 20, 70, 80], fill=(180, 180, 190), outline=OUT, width=4)
    d.ellipse([26, 12, 70, 28], fill=(200, 200, 210), outline=OUT, width=3)
    d.rectangle([28, 40, 68, 62], fill=(200, 60, 60))
    return img


def icon_shoes():
    img, d = _icon()
    d.polygon([(10, 60), (20, 44), (46, 44), (50, 60), (48, 70), (12, 70)], fill=(200, 40, 40), outline=OUT, width=3)
    d.polygon([(46, 70), (56, 54), (82, 54), (86, 70), (84, 80), (48, 80)], fill=(40, 120, 200), outline=OUT, width=3)
    return img


def icon_hat():
    img, d = _icon()
    d.ellipse([6, 52, 90, 74], fill=(220, 190, 110), outline=OUT, width=3)
    d.rounded_rectangle([26, 26, 70, 62], radius=10, fill=(230, 200, 120), outline=OUT, width=3)
    d.rectangle([26, 50, 70, 58], fill=(160, 40, 35))
    return img


def icon_generic(color=(200, 200, 200)):
    img, d = _icon()
    d.ellipse([16, 16, 80, 80], fill=color, outline=OUT, width=4)
    return img


def icon_wrench():
    img, d = _icon()
    d.line([(20, 78), (64, 34)], fill=(160, 160, 170), width=12)
    d.ellipse([56, 12, 88, 44], fill=(160, 160, 170), outline=OUT, width=3)
    d.rectangle([66, 14, 78, 30], fill=(0, 0, 0, 0))
    return img


def icon_chimes():
    img, d = _icon()
    d.ellipse([24, 6, 72, 18], fill=(120, 80, 50), outline=OUT, width=2)
    for i, x in enumerate([30, 40, 50, 60, 68]):
        d.line([(x, 14), (x, 30)], fill=(214, 200, 170), width=2)
        d.rectangle([x - 3, 30, x + 3, 60 + i * 5], fill=(200, 200, 210), outline=OUT, width=1)
    return img


def icon_gnome_key():
    return icon_key((200, 200, 210))


def icon_cabinet_key():
    return icon_key((150, 110, 60))


def icon_tractor_key():
    return icon_key((60, 150, 60))


ICONS = {
    "rock": icon_rock, "page": icon_page, "pliers": icon_pliers, "radio": icon_radio, "cowbell": icon_cowbell,
    "key": icon_key, "tractor_key": icon_tractor_key, "house_key": icon_gnome_key, "cabinet_key": icon_cabinet_key,
    "jerrycan": icon_jerrycan, "sparkplug": icon_sparkplug, "score": icon_score, "photo": icon_photo,
    "glasses": icon_glasses, "bucket": icon_bucket, "boot": icon_boot, "rubber_chicken": icon_rubber_chicken,
    "moustache": icon_moustache, "shotgun": icon_shotgun, "plank": icon_plank, "fuse": icon_fuse,
    "clover": icon_clover, "egg": icon_egg, "pencil": icon_pencil, "horseshoe": icon_horseshoe,
    "coffee": icon_coffee, "tincan": icon_tincan, "shoes": icon_shoes, "hat": icon_hat, "wrench": icon_wrench,
    "chimes": icon_chimes, "heart": icon_heart, "heart_empty": lambda: icon_heart(False),
    "shells": icon_shells, "ammo_tin": icon_ammo_tin,
}


# character atlas: (x0, y0, x1, y1) in pixels, y measured from the top
ATLAS_W, ATLAS_H = 1024, 512
ATLAS = {
    "hide_bw": (0, 0, 256, 256), "hide_brown": (256, 0, 512, 256), "hide_black": (512, 0, 768, 256),
    "hide_gray": (768, 0, 1024, 256), "hide_red": (0, 256, 256, 512), "hide_dun": (256, 256, 512, 512),
    "plaid": (512, 256, 640, 384), "denim": (640, 256, 768, 384), "straw": (768, 256, 896, 384),
    "white": (896, 256, 1024, 384), "tag_47": (512, 384, 576, 448), "tag_12": (576, 384, 640, 448),
    "tag_12_mud": (640, 384, 704, 448), "tag_blank": (704, 384, 768, 448), "bark": (768, 384, 896, 512),
    "hay": (896, 384, 1024, 512),
}


def tex_atlas():
    img = Image.new("RGB", (ATLAS_W, ATLAS_H), (255, 255, 255))
    parts = {
        "hide_bw": lambda: tex_cowhide(seed=21), "hide_brown": lambda: tex_cowhide(spot=(120, 70, 40), seed=22),
        "hide_black": lambda: tex_cowhide(spot=(245, 242, 235), base=(28, 25, 25), n_spots=3, seed=23),
        "hide_gray": lambda: tex_cowhide(spot=(90, 88, 88), base=(190, 188, 185), n_spots=7, seed=24),
        "hide_red": lambda: tex_cowhide(spot=(245, 242, 235), base=(130, 55, 35), n_spots=5, seed=25),
        "hide_dun": lambda: tex_cowhide(spot=(245, 240, 225), base=(185, 150, 100), n_spots=6, seed=26),
        "plaid": tex_plaid, "denim": tex_denim, "straw": tex_straw, "white": tex_white,
        "tag_47": lambda: tex_eartag(47), "tag_12": lambda: tex_eartag(12), "tag_12_mud": tex_eartag_mud,
        "tag_blank": lambda: tex_eartag(""), "bark": tex_bark, "hay": tex_hay,
    }
    for k, (x0, y0, x1, y1) in ATLAS.items():
        im = parts[k]().convert("RGB").resize((x1 - x0, y1 - y0))
        img.paste(im, (x0, y0))
    return img


def all_textures():
    t = {
        "ground_wear": tex_ground_wear, "grass": tex_grass, "dirt": tex_dirt, "mud": tex_mud, "gravel": tex_gravel, "wood": tex_wood,
        "wood_dark": tex_wood_dark, "barn_red": tex_barn_red, "floorboards": tex_floorboards, "siding": tex_siding,
        "fence_wood": tex_fence_wood, "hay": tex_hay, "concrete": tex_concrete, "metal": tex_metal,
        "plant_block": tex_plant_block, "plant_block_in": tex_plant_block_in, "plant_tile": tex_plant_tile,
        "metal_rust": tex_metal_rust, "shingles": tex_shingles, "stone": tex_stone, "wallpaper": tex_wallpaper,
        "tiles": tex_tiles, "carpet": tex_carpet, "water": tex_water, "plaid": tex_plaid, "denim": tex_denim,
        "straw": tex_straw, "white": tex_white, "paper": tex_paper, "blob_shadow": tex_blob_shadow, "vignette": tex_vignette,
        "soft_circle": tex_soft_circle, "smoke": tex_smoke, "leaves": tex_leaves, "bark": tex_bark,
        "cowhide": lambda: tex_cowhide(seed=11),
        "cowhide_brown": lambda: tex_cowhide(spot=(120, 70, 40), seed=12),
        "cowhide_black": lambda: tex_cowhide(spot=(245, 242, 235), base=(28, 25, 25), n_spots=4, seed=13),
        "cowhide_gray": lambda: tex_cowhide(spot=(90, 88, 88), base=(190, 188, 185), n_spots=7, seed=14),
        "cowhide_red": lambda: tex_cowhide(spot=(245, 242, 235), base=(130, 55, 35), n_spots=5, seed=15),
        "cowhide_dun": lambda: tex_cowhide(spot=(245, 240, 225), base=(185, 150, 100), n_spots=6, seed=16),
        "apron": tex_apron,
        "sign_farm": tex_sign_farm, "sign_processing": tex_sign_processing, "sign_no_cows": tex_sign_no_cows,
        "plant_glass": tex_plant_glass, "sign_cowshed": tex_sign_cowshed,
        "sign_47": tex_sign_47, "tag_47": lambda: tex_eartag(47), "tag_12_mud": tex_eartag_mud, "tag_12": lambda: tex_eartag(12),
        "tag_blank": lambda: tex_eartag(""),
        "john_steer": tex_john_steer, "do_not_touch": tex_do_not_touch,
        "sticky_combo": lambda: tex_sticky("TOOLBOX COMBO =\nmy PERFECT\nbowling score!!!\n(don't forget)"),
        "sticky_password": lambda: tex_sticky("PASSWORD HINT:\nmy best friend\n(NOT Dale)", (255, 200, 220)),
        "sticky_mat": lambda: tex_sticky("Spare key is\nunder the\nFLOWERPOT", (200, 240, 255)),
        "sticky_pot": lambda: tex_sticky("Moved it.\nSpare key is in\nthe GNOME.\n-Chuck", (200, 255, 200)),
        "sticky_keypad": lambda: tex_sticky("BACK DOOR CODE:\nthe year of the\nbest day of\nmy life! -C",
                                            (255, 225, 160)),
        "sign_deerstand": tex_sign_deerstand, "hay_tag": tex_hay_tag,
        "bumper_chuck": tex_bumper_chuck, "bumper_dale": tex_bumper_dale, "plant_board": tex_plant_board,
        "plant_board_zero": lambda: tex_plant_board("0"), "sign_incident": tex_sign_incident,
        "sign_estop": tex_sign_estop, "sign_pedal": tex_sign_pedal, "stamp_grade_a": tex_stamp_grade_a,
        "label_fence": lambda: tex_tape("FENCE"), "label_house": lambda: tex_tape("HOUSE"),
        "label_shed": lambda: tex_tape("SHED LIGHT"),
        "sticky_fuses": lambda: tex_sticky("ELECTRICIAN SAYS\nEVERY LABEL ON\nHERE IS WRONG.\nNot paying $80\n"
                                           "to swap 3 stickers\n-C", (255, 240, 120), fsize=21),
        "trophy_plaque": tex_trophy_plaque, "poster_employee": tex_poster_employee, "chicken_wire": tex_chicken_wire, "photo_earl": tex_photo_earl,
        "tv": tex_tv, "monitor": tex_monitor_login, "monitor_inbox": tex_monitor_inbox, "calendar": tex_calendar,
        "cookbook": tex_cookbook, "wall_living": tex_wall_living, "wall_kitchen": tex_wall_kitchen,
        "wall_office": tex_wall_office, "wall_bedroom": tex_wall_bedroom, "tiles_kitchen": tex_tiles_kitchen,
        "tiles_bath": tex_tiles_bath, "wall_bath": tex_wall_bath, "carpet_house": tex_carpet_house, "quilt": tex_quilt,
        "upholstery": tex_upholstery, "books": tex_books, "keyboard": tex_keyboard,
        "painting_barn": tex_painting_barn,
        "welcome_mat": tex_welcome_mat, "window": tex_window, "window_bars": tex_window_bars, "road_sign": tex_road_sign_steak, "atlas": tex_atlas,
    }
    for name, fn in ICONS.items():
        t["icon_" + name] = fn
    return t


def generate_all(out_dir: str, progress=None):
    os.makedirs(out_dir, exist_ok=True)
    ver_path = os.path.join(out_dir, ".version")
    if os.path.exists(ver_path):
        with open(ver_path) as f:
            if f.read().strip() == TEX_VERSION:
                return False
    tex = all_textures()
    for i, (name, fn) in enumerate(tex.items()):
        img = fn()
        img.save(os.path.join(out_dir, name + ".png"))
        if progress:
            progress(i + 1, len(tex), name)
    with open(ver_path, "w") as f:
        f.write(TEX_VERSION)
    return True


if __name__ == "__main__":
    import time
    import sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from breakowt.engine.assets import TEX_DIR
    out = str(TEX_DIR)
    vp = os.path.join(out, ".version")
    if os.path.exists(vp):
        os.remove(vp)
    t0 = time.time()
    generate_all(out)
    print(f"done in {time.time() - t0:.1f}s")
