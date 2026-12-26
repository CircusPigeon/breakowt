"""Happy Acres Family Farm: geometry, collisions, zones, doors, props, nav graph."""
from __future__ import annotations

import heapq
import math
import random
from collections import defaultdict

import numpy as np

from ursina import Entity, destroy
from panda3d.core import TransparencyAttrib

from .engine.assets import tex
from .engine.meshbuilder import MeshBuilder, rot_matrix
from .engine.shading import FARM_SHADER, GROUND_SHADER, no_shadow
from .engine.physics import Box
from .interact import Handler, Interactable
from . import ground, itemmodels as im, lorry, models

# ---------------------------------------------------------------------------
# layout constants (meters; x east, z north)
# ---------------------------------------------------------------------------
PASTURE = (-78, -18, -75, 5)
COWSHED = (-66, -38, -12, 3)
SHED = (-12, -4, -26, -18)
BARN = (10, 34, -10, 14)
LOFT_Y = 3.2
# the chicken coop and its run stand in the northwest yard, between the cowshed and the main gate (they used to be
# right beside the processing plant). Every spot that belongs to the coop is written where it was and moved here by
# COOP_DX / COOP_DZ (coop_at), so its door, gate, hens and rooster all keep their places relative to it.
COOP_DX, COOP_DZ = -68.0, 64.0
COOP_HUT = (38 + COOP_DX, 44 + COOP_DX, -32 + COOP_DZ, -27 + COOP_DZ)
COOP_RUN = (34 + COOP_DX, 48 + COOP_DX, -42 + COOP_DZ, -24 + COOP_DZ)


TROUGH_WATER = 0.56                 # how high the water in the pasture's trough is
HEN_SILL = 0.44                     # how far up the hens' hatch is
WIRE_TILE = 0.7                     # how much chicken wire there is on one tile of the picture of it


def coop_at(x, z):
    """A spot given where it was beside the old coop, at the coop's place now."""
    return (x + COOP_DX, z + COOP_DZ)

SILO = (42, 8)
HOUSE = (44, 68, 30, 48)
HOUSE_Y = 0.3
KX = 57.6          # x of the wall between the living room and the kitchen
PROC = (56, 76, -50, -32)
PLANT_BACK = -35.9          # z of the middle of the plant's back door (east wall)
PLANT_LAMPS = ("plant", "plant_pen", "plant_far")
SOUTH_PATCH = (8.6, 11.4)    # x span of the south fence's weak bit: Chuck patched it with electric wire, not
                             # rails (co-op level 1 cuts through it; the hole stays for level 4)
EAST_BREAK = (3.6, 8.4)     # z span of the broken, sagging stretch of the east fence (co-op level 2 climbs it)
DEER_STAND = (-66.0, 77.0)  # the far corner of the yard, by the main gate
GATE_Z = 86
FARM = (-80, 80, -78, 86)
POND = (-45, -60, 9, 7)
OAK = (-50, -35)
GATE_PASTURE = (-18, -38, -32)      # x, z0, z1
MOOHOLE = (-18, -67, -65.2)         # x, z0, z1
COWSHED_BOARDS = (-53.4, -51.6)       # x span of the soft boards in the cowshed's back wall, behind stall 5

C_WHITE = (1, 1, 1, 1)


def terrain_h(x, z):
    dx = max(0.0, abs(x) - 84)
    dz = max(0.0, z - 92, -82 - z)
    d = math.hypot(dx, dz)
    if z > 84:
        k = max(0.0, min(1.0, (abs(x) - 6) / 45))
        d *= k * k * (3 - 2 * k)
    n = 0.55 + 0.25 * math.sin(x * 0.031 + 1.7) * math.cos(z * 0.027) + 0.2 * math.sin((x + z) * 0.05)
    return (1 - math.exp(-d / 45)) * (8 + 26 * n) + (1 - math.exp(-d / 12)) * 1.5 * math.sin(x * 0.2) * math.sin(z * 0.17)


TERRAIN, TERRAIN_RES = 300.0, 120       # the ground's mesh: this far each way, in this many squares


def terrain_y(x, z):
    """How high the ground is under your feet: flat on the farm, hills all round it. (On the mesh as it's drawn, which
    cuts the corners off terrain_h.)"""
    if -80 < x < 80 and -80 < z < 90:       # (whole squares: one with a corner on a hill slopes all the way in)
        return 0.0
    s = 2 * TERRAIN / TERRAIN_RES
    i, j = math.floor((x + TERRAIN) / s), math.floor((z + TERRAIN) / s)
    x0, z0 = i * s - TERRAIN, j * s - TERRAIN
    u, v = (x - x0) / s, (z - z0) / s
    a, c = terrain_h(x0, z0), terrain_h(x0 + s, z0 + s)
    if v >= u:
        d = terrain_h(x0, z0 + s)
        return a + v * (d - a) + u * (c - d)
    b = terrain_h(x0 + s, z0)
    return a + u * (b - a) + v * (c - b)


def in_pond(x, z, pad=0.0):
    cx, cz, rx, rz = POND
    return ((x - cx) / (rx + pad)) ** 2 + ((z - cz) / (rz + pad)) ** 2 <= 1.0


DEFAULT_TEXT = {
    "oak": ["The Old Oak. Every calf on the farm has tried to climb it.",
            "Somebody's carved 'A + H' in the bark, with a horn by the look of it. Ajax and Heifercleitus."],
    "trough": ["The trough. There's a leaf in the water today, and a sock.",
               "You drink. It tastes of sock."],
    "saltlick": ["The salt lick. There's usually a queue."],
    "scarecrow": ["'Cardboard Chuck.' He's a life-size cutout, put up here so you'll think you're being watched.",
                  "The new calves salute him."],
    "hay_bed": ["Somebody else's bed. It smells of her."],
    "cowshed_sign": ["COWSHED. Chuck painted the sign himself."],
    "stall_sign": ["Stall 47. Chuck painted the number himself and got the 4 backwards the first time."],
    "shed_door": ["The tool shed. The padlock's newer than the door."],
    "generator": ["The generator. The fence, the house and the light in here all run off it."],
    "fuse_box": ["Three fat fuses, three of Chuck's masking-tape labels, and a note. Cables come off the top: two of "
                 "them go sideways into the wall together, and one climbs the wall and runs off across the ceiling."],
    "fuse_note": ["A sticky note on the fuse box, in Chuck's capitals: 'ELECTRICIAN SAYS EVERY LABEL ON HERE IS "
                  "WRONG. NOT PAYING HIM $80 TO SWAP THREE STICKERS. -C'"],
    "fuse_0": ["A fat ceramic fuse. Chuck's masking tape under it says FENCE."],
    "fuse_1": ["A fat ceramic fuse. Chuck's masking tape under it says HOUSE."],
    "fuse_2": ["A fat ceramic fuse. Chuck's masking tape under it says SHED LIGHT."],
    "workbench": ["Chuck's workbench. He's written MINE on every tool, and he lives alone."],
    "poster": ["EMPLOYEE OF THE MONTH: CHUCK. He's won it every month since 1987. Nobody else works here."],
    "trophy": ["A bowling trophy. The plaque reads: 'CHUCK. 1998. HIGH SCORE: 117'."],
    "tractor": ["A JOHN STEER. Chuck polishes it on Sundays."],
    "windmill": ["The windmill. It squeaks once every turn. Chuck's been meaning to oil it."],
    "silo": ["The silo. Chuck climbed it in 2004 and the fire brigade had to talk him down."],
    "processing_door": ["The big door's locked. You can smell the bleach from here."],
    "deer_stand": ["A deer stand. Chuck's been up it twice and never seen a deer. There's a green tin on the "
                   "platform, well out of reach, and a sign nailed to the leg: 'DO NOT SHAKE. -C'."],
    "plant_board": ["'THIS PLANT HAS GONE 4,212 DAYS WITHOUT AN INCIDENT.' You start working out how many cows "
                    "that is, and stop."],
    "plant_hooks": ["Steel hooks on a rail, the whole length of the room. Somebody's washed them all."],
    "plant_note": ["A sticky note under the keypad, in Chuck's handwriting: 'BACK DOOR CODE: the year of the best "
                   "day of my life! -C'"],
    "ammo_tin": ["A green ammo tin, right at the edge of the platform. You can't reach it from down here."],
    "plant_drain": ["There's a drain in the middle, and the whole floor slopes down to it."],
    "processing_sign": ["'Happy Cows Come From Happy Acres!' It doesn't say where they go."],
    "pickup": ["Chuck's pickup. There's a bumper sticker: 'I BRAKE FOR BARBECUE'."],
    "mailbox": ["There's a catalog in the mailbox, 'GRILLS & MORE'. Chuck's circled all of it."],
    "road_sign": ["'FREEDOM 12'. That's the next town, twelve miles up the road."],
    "doghouse": ["A tiny doghouse with BISCUIT painted over the door. The food bowl's been empty a long time."],
    "main_gate": ["The main gate, with a chain and a padlock on it. The road starts on the other side."],
    "cattle_grid": ["A cattle grid: metal bars over a pit. A hoof goes straight through.",
                    "It isn't deep, but you'd never get your leg back out."],
    "tv": ["The TV's on: 'BEEF TONIGHT with Cooking Carl'. You change the channel with your nose, and it's more "
           "beef."],
    "couch": ["There's a Chuck-shaped dent in the couch, and a TV dinner tray down the side of it."],
    "rug": ["A cowhide rug, black and white. It's about the size of a bull.", "You walk round it."],
    "fireplace": ["There's one stocking hanging from the fireplace. It says CHUCK."],
    "fridge": ["Milk, cheese, butter and yogurt. You may know who some of it came from.",
               "There's a steak in the freezer. You shut the door quietly."],
    "stove": ["The stove, with a cast-iron pan on it the size of a manhole cover."],
    "cookbook": ["'101 WAYS TO COOK A COW'. The corner of the page is turned down at number 47."],
    "calendar": ["A calendar. Sunday's circled in red, 'BBQ!!!', and he's drawn a cow next to it, smiling."],
    "dentures": ["Chuck's spare teeth, in a glass."],
    "desk": ["Chuck's desk: bills, a cold coffee, and a stapler shaped like a cow."],
    "filing": ["Three drawers: BILLS, TAXES, and COWS I HAVE KNOWN. The last one's locked."],
    "bed_farmer": ["Chuck's bed. The sheets have tractors on them."],
    "wardrobe": ["Seven plaid shirts, all the same. One has a label on it that says SUNDAY BEST."],
    "toilet": ["A human toilet. You understand it in principle."],
    "mirror": ["There's a cow in the mirror with hay in her ear. You shake your head, and she's still got it."],
    "duck": ["A rubber duck. It squeaks."],
    "bathtub": ["There's a ring round the bath. It's a wide one."],
    "chimes": ["Wind chimes made of seashells. Chuck has never been to the sea."],
    "flowerpot": ["Petunias, not doing well. Chuck waters them with cold coffee."],
    "doormat": ["It says WELCOME."],
    "front_door": ["Chuck's front door. It's locked."],
    "back_door": ["The back door. It's locked. There's a dog flap in it, much too small for you."],
    "woodpile": ["A pile of lumber. Offcuts, mostly, and a couple of good long planks."],
    "coop": ["The hen house. Twelve hens live here, and one rooster, and it's his."],
    "hens": ["A hen. She stares at you without blinking."],
    "barn_door": ["The big barn doors. They're shut."],
    "lamp": ["A bare bulb on a wire, with moths round it."],
    "rockpile": ["A pile of good throwing rocks."],
    "gun_cabinet": ["Chuck's gun cabinet, locked. His shotgun's in it. He calls her Ol' Bessie. You know three "
                    "Bessies."],
    "computer": ["Chuck's computer. It runs ChuckOS 95, and the fan sounds like the tractor."],
    "alarm_clock": ["An alarm clock shaped like a rooster. Nobody's told Cluckydides."],
    "nightstand": ["A nightstand. The drawer is shut."],
    "grinder": ["A grinding wheel on a stand. The dirt around it is full of little burn marks."],
    "truck": ["The truck. 'PROCESSING TRANSPORT'. Its engine is still warm."],
    "loft_hay": ["Soft hay, piled high. You could hide a whole cow in here."],
    "fence": ["The electric fence. It ticks once a second. Everybody touches it once."],
}


_CRISP_DONE: set = set()


def crisp_sign_texture(t, aniso=8, lod_bias=-0.35):
    """Sampling for lettering: the texture's mipmap levels made here (each shrunk from the full image with a Lanczos
    filter and given a light unsharp mask) instead of the driver's box-filtered ones, anisotropic filtering for signs
    seen at an angle, and a small negative LOD bias so a level is picked a little later. With the driver's mips,
    plain trilinear filtering and no anisotropy, sign text went to mush well before it was too small to read."""
    if t is None:
        return t
    pt = t._texture
    if pt.getName() in _CRISP_DONE:
        return t
    _CRISP_DONE.add(pt.getName())
    try:
        import io
        from PIL import Image, ImageFilter
        from panda3d.core import LoaderOptions, PNMImage, SamplerState, StringStream
        path = getattr(t, "path", None)
        if path is None:
            return t
        src = Image.open(path)
        src = src.convert("RGBA" if pt.getNumComponents() == 4 else "RGB")
        w, h = src.size
        if (pt.getXSize(), pt.getYSize()) != (w, h):
            return t                        # resized on load (power-of-two rules): leave it to the driver
        def pnm_of(im):
            buf = io.BytesIO()
            im.save(buf, "PNG")
            pnm = PNMImage()
            pnm.read(StringStream(buf.getvalue()), "level.png")
            return pnm
        # level 0 again from the file (Panda may already have let go of the RAM copy after uploading it), then the
        # rest; kept in RAM so they survive the texture being re-uploaded (a new window, a resize)
        pt.load(pnm_of(src), 0, 0, LoaderOptions())
        pt.setKeepRamImage(True)
        n, lw, lh = 0, w, h
        while True:
            n += 1
            lw, lh = max(1, lw // 2), max(1, lh // 2)
            im = src.resize((lw, lh), Image.LANCZOS)
            if min(lw, lh) >= 8:
                im = im.filter(ImageFilter.UnsharpMask(radius=0.8, percent=45, threshold=0))
            pt.load(pnm_of(im), 0, n, LoaderOptions())
            if lw == 1 and lh == 1:
                break
        sm = SamplerState(pt.getDefaultSampler())
        sm.setMinfilter(SamplerState.FT_linear_mipmap_linear)
        sm.setMagfilter(SamplerState.FT_linear)
        sm.setAnisotropicDegree(aniso)
        sm.setLodBias(lod_bias)
        pt.setDefaultSampler(sm)
    except Exception as e:  # noqa: BLE001 - purely visual: keep the plain texture
        print("[breakowt] sign mipmaps skipped:", e, flush=True)
    return t


WINDMILL = (6, 32)
WINDMILL_HUB, WINDMILL_REACH = 10.3, 0.85       # how high the middle of the wheel is, and how far out in front of the tower
FEEDER_END = 1.12                               # co-op level 2's hay feeder: from its middle to the posts at its ends


def strut(mb, p, q, thick, color):
    """A square bar from p to q."""
    d = [q[i] - p[i] for i in range(3)]
    n = math.sqrt(sum(v * v for v in d))
    mb.box([(p[i] + q[i]) / 2 for i in range(3)], (thick, thick, n + thick * 0.5), color=color,
           rot=(-math.degrees(math.asin(max(-1.0, min(1.0, d[1] / n)))), math.degrees(math.atan2(d[0], d[2])), 0))


def windmill_tower(mb, wx, wz):
    """Four legs that lean in to meet under the gearbox, girts and cross-braces between them, a ladder, a deck to stand on
    while you don't oil it, and a tail. (It was four poles leaning apart, with the wheel hung in the air between them.)"""
    steel, dark, red = (0.63, 0.65, 0.68, 1), (0.42, 0.44, 0.47, 1), (0.66, 0.16, 0.13, 1)
    top, foot, neck = 9.5, 0.95, 0.15

    def leg(sx, sz, y):
        r = foot + (neck - foot) * y / top
        return wx + sx * r, y, wz + sz * r
    corners = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    for sx, sz in corners:
        strut(mb, leg(sx, sz, -0.05), leg(sx, sz, top), 0.11, steel)
    levels = [0.5, 2.6, 4.7, 6.6, 8.2]
    for y in levels:
        for (ax, az), (bx, bz) in zip(corners, corners[1:] + corners[:1]):
            strut(mb, leg(ax, az, y), leg(bx, bz, y), 0.07, steel)
    for y0, y1 in zip(levels, levels[1:]):
        for (ax, az), (bx, bz) in zip(corners, corners[1:] + corners[:1]):
            strut(mb, leg(ax, az, y0), leg(bx, bz, y1), 0.03, dark)
            strut(mb, leg(bx, bz, y0), leg(ax, az, y1), 0.03, dark)
    # the ladder up the back of it, and the deck
    deck = 8.45

    def rail(sx, y):
        r = foot + (neck - foot) * y / top
        return wx + sx * 0.17, y, wz + r + 0.11
    for sx in (-1, 1):
        strut(mb, rail(sx, 0.0), rail(sx, deck), 0.045, dark)
    for k in range(1, 27):
        strut(mb, rail(-1, k * 0.315), rail(1, k * 0.315), 0.03, dark)
    for k in range(5):
        mb.box((wx - 0.48 + k * 0.24, deck, wz), (0.22, 0.05, 1.2), color=(0.5, 0.38, 0.26, 1))
    # the mast out of the top of the legs, the gearbox on it, the shaft out to the wheel, and the tail out behind
    mb.box((wx, top, wz), (0.46, 0.1, 0.46), color=dark)
    mb.cylinder((wx, top, wz), 0.09, WINDMILL_HUB - top, color=dark, segs=10)
    mb.box((wx, WINDMILL_HUB, wz), (0.36, 0.42, 0.62), color=dark)
    mb.cylinder((wx, WINDMILL_HUB, wz - WINDMILL_REACH), 0.06, WINDMILL_REACH, color=steel, segs=8, rot=(90, 0, 0))
    strut(mb, (wx, WINDMILL_HUB + 0.1, wz + 0.25), (wx, WINDMILL_HUB + 0.1, wz + 1.95), 0.07, steel)
    strut(mb, (wx, WINDMILL_HUB - 0.15, wz + 0.25), (wx, WINDMILL_HUB + 0.02, wz + 1.7), 0.045, steel)
    vane = [(1.5, -0.22), (2.75, -0.55), (2.95, 0.1), (2.75, 0.75), (1.5, 0.42)]
    for side in (-0.02, 0.02):
        mb.poly([(wx + side, WINDMILL_HUB + 0.1 + y, wz + z) for z, y in vane], color=red)
    for (za, ya), (zb, yb) in zip(vane, vane[1:] + vane[:1]):
        strut(mb, (wx, WINDMILL_HUB + 0.1 + ya, wz + za), (wx, WINDMILL_HUB + 0.1 + yb, wz + zb), 0.045, red)


def windmill_wheel(mb, blades=18):
    """The wheel, about its own middle: a hub, six spokes, two hoops, and tin blades set at a slant and bolted to both hoops,
    each one starting where the last leaves off."""
    tin, tin2, steel = (0.9, 0.91, 0.93, 1), (0.8, 0.82, 0.85, 1), (0.5, 0.52, 0.56, 1)
    r0, r1, inner, outer = 0.62, 2.15, 0.78, 1.8

    def at(a, r, z=0.0):
        return math.sin(a) * r, math.cos(a) * r, z
    mb.cylinder((0, 0, -0.14), 0.2, 0.3, color=steel, segs=12, rot=(90, 0, 0))
    mb.sphere((0, 0, -0.14), 0.2, color=steel, segs=12, rings=8, scale=(1, 1, 0.55))
    for k in range(6):
        a = math.tau * k / 6
        strut(mb, at(a, 0.1, 0.05), at(a, outer, 0.05), 0.05, steel)
    for r in (inner, outer):
        for k in range(blades * 2):
            strut(mb, at(math.tau * k / blades / 2, r, 0.05), at(math.tau * (k + 1) / blades / 2, r, 0.05), 0.045, steel)
    step = math.tau / blades
    for k in range(blades):
        a = step * k
        w = step * 0.59
        # (each a bit wider than its share, one edge forward and the other back, so they tuck behind one another: edge to edge,
        # there was sky between them from the side)
        pts = [at(a - w, r0, -0.03), at(a + w, r0, 0.03), at(a + w, r1, 0.03), at(a - w, r1, -0.06)]
        mb.poly(pts, color=tin if k % 2 else tin2)


class Door:
    """A hinged door/gate: a box across the doorway while it's shut, and a panel that swings with it while it isn't."""

    SPEED, PUSH = 190.0, 420.0      # degrees a second at most, and how fast it gets there and stops again

    def __init__(self, world, key, hinge, length, along="x", sign=1, height=2.2, thick=0.12, y0=0.0,
                 texture="wood", color=C_WHITE, open_angle=100, locked=False, model_fn=None, tex_in=None, in_dir=1,
                 trim=None):
        """tex_in: a door painted on the outside only (the barn's): its inner half, on the in_dir side (+1/-1 along
        the axis the door faces), is a separate slab in that texture, like the walls round it. model_fn then draws
        only the outer half.
        trim: which way the outside faces (+1/-1 along the axis the door faces): white boards round the edge of that side
        and a cross on it, and a handle, so that it's a door and not some more of the wall. Or "house": panels and a knob, both sides."""
        self.world = world
        self.speed = 0.0
        self.key = key
        self.hinge = hinge
        self.length = length
        self.along = along
        self.sign = sign
        self.open_angle = open_angle
        self.angle = 0.0
        self.target = 0.0
        self.locked = locked
        self.player_opened = False      # opened by the player and not shut since (Chuck notices those)
        self.height = height
        self.pivot = Entity(position=(hinge[0], y0, hinge[1]))
        mb = MeshBuilder()
        if model_fn:
            model_fn(mb, length, height)
        else:
            if along == "x":
                mb.box((sign * length / 2, height / 2, 0), (length, height, thick), color=color, uv_density=0.6)
            else:
                mb.box((0, height / 2, sign * length / 2), (thick, height, length), color=color, uv_density=0.6)
        self.ent = Entity(parent=self.pivot, model=mb.build(), texture=tex(texture), shader=FARM_SHADER)
        if tex_in:
            # the inside: plain boards (the same brown as the barn's inner walls) with two ledger battens across
            im = MeshBuilder()
            h = thick / 2
            for y_, hh, d, col in ((height / 2, height, h, color), (height * 0.22, 0.18, h + 0.05, (0.8, 0.74, 0.68, 1)),
                                   (height * 0.78, 0.18, h + 0.05, (0.8, 0.74, 0.68, 1))):
                run = length if hh == height else length - 0.16
                c = in_dir * d / 2
                if along == "x":
                    im.box((sign * length / 2, y_, c), (run, hh, d), color=col, uv_density=0.6)
                else:
                    im.box((c, y_, sign * length / 2), (d, hh, run), color=col, uv_density=0.6)
            self.ent_in = Entity(parent=self.pivot, model=im.build(), texture=tex(tex_in), shader=FARM_SHADER)
        if trim == "house":
            Entity(parent=self.pivot, model=door_panels(along, sign, length, height, thick / 2, color).build(), texture=tex("white"),
                   shader=FARM_SHADER)
        elif trim:
            for side, col in ((1, WHITE_TRIM), (-1, (0.6, 0.42, 0.26, 1))) if not tex_in else ((1, WHITE_TRIM),):
                Entity(parent=self.pivot, model=door_trim(along, sign, length, height, side * trim * (thick / 2 + 0.02), col).build(),
                       texture=tex("white"), shader=FARM_SHADER)
        x, z = hinge
        if along == "x":
            x0, x1 = sorted((x, x + sign * length))
            self.col = world.phys.add_box(x0, x1, z - 0.15, z + 0.15, y0, y0 + height, tag=key)
        else:
            z0, z1 = sorted((z, z + sign * length))
            self.col = world.phys.add_box(x - 0.15, x + 0.15, z0, z1, y0, y0 + height, tag=key)
        # open, it's still a door: you can't walk through it. (Shut again, the box takes over at once.)
        self.leaf = world.phys.add_leaf(x, z, length, y0, y0 + height, tag=key + "_open")

    @property
    def is_open(self):
        return self.target != 0

    def center(self):
        """(x, z) of the middle of the doorway."""
        x, z = self.hinge
        if self.along == "x":
            return x + self.sign * self.length / 2, z
        return x, z + self.sign * self.length / 2

    def set_open(self, open_=True, instant=False, direction=1):
        if not open_:
            self.player_opened = False
        self.target = self.open_angle * direction if open_ else 0.0
        if instant:
            self.angle = self.target
        self.col.enabled = not open_
        self._swing()

    def _swing(self):
        # (a door along z is one along x turned -90 degrees)
        self.leaf.turn(self.angle - (0.0 if self.along == "x" else 90.0), self.sign,
                       moving=abs(self.angle - self.target) > 0.01)
        self.leaf.enabled = self.is_open and abs(self.angle) > 5.0

    def update(self, dt):
        if abs(self.angle - self.target) > 0.01:
            # it gathers way, and slows down again to come to rest (it used to go round at one speed and stop dead)
            d = self.target - self.angle
            want = math.copysign(min(self.SPEED, math.sqrt(2 * self.PUSH * abs(d))), d)
            self.speed += max(-dt * self.PUSH * 2, min(dt * self.PUSH * 2, want - self.speed))
            step = self.speed * dt
            if abs(d) < 0.3 or (step * d > 0 and abs(step) >= abs(d)):
                step, self.speed = d, 0.0
            self.angle += step
            self._swing()
        self.pivot.rotation_y = self.angle


def _loop(c, u, v, a, b, n=14):
    """Points round an oval at c, a along u and b along v."""
    c, u, v = (np.asarray(q, float) for q in (c, u, v))
    return [c + u * a * math.cos(math.tau * i / n) + v * b * math.sin(math.tau * i / n) for i in range(n + 1)]


def cattail(mb, x, z, h):
    """A bulrush as tall as h: a stem, a brown head with a spike on it, and a few long leaves."""
    rnd = random.Random(int(x * 1000) * 7919 + int(z * 1000))
    lean, way = rnd.uniform(0.0, 0.1) * h, rnd.uniform(0, math.tau)
    dx, dz = math.sin(way) * lean, math.cos(way) * lean
    stem, leaf = (0.42, 0.55, 0.24, 1), (0.36, 0.56, 0.22, 1)
    im.wire(mb, [(x + dx * t * t, h * t, z + dz * t * t) for t in (0, 0.35, 0.7, 1.0)], [0.013, 0.012, 0.01, 0.004], stem, segs=6)
    top = (x + dx * 0.72, h * 0.85 - 0.13, z + dz * 0.72)
    im.turned(mb, [(0.008, 0.0), (0.026, 0.012), (0.033, 0.045), (0.033, 0.205), (0.026, 0.24), (0.007, 0.252)], (0.36, 0.21, 0.11, 1), pos=top,
              rot=(math.degrees(math.atan2(dz, h)) * 1.5, 0, -math.degrees(math.atan2(dx, h)) * 1.5), segs=10)
    for k in range(rnd.randint(3, 5)):
        a, long, out = rnd.uniform(0, math.tau), h * rnd.uniform(0.6, 1.0), rnd.uniform(0.12, 0.35)
        s, c = math.sin(a), math.cos(a)
        line = [(x + s * (0.02 + out * t * t), long * (t - 0.25 * t ** 3 * out * 2), z + c * (0.02 + out * t * t)) for t in (0, 0.25, 0.5, 0.75, 1.0)]
        im.wire(mb, line, [1.0, 1.0, 0.85, 0.55, 0.06], tuple(q * rnd.uniform(0.85, 1.15) for q in leaf[:3]) + (1,), square=(0.034, 0.005))


def generator(mb, x, z):
    """A diesel set in its frame: tank on top, engine and alternator under it, the panel facing the room."""
    yellow, dark, iron, steel = (0.93, 0.72, 0.1, 1), (0.13, 0.13, 0.14, 1), (0.3, 0.31, 0.33, 1), (0.6, 0.62, 0.64, 1)
    X, Z, H = 0.66, 0.46, 1.1

    def tube(pts, r=0.026, col=dark, segs=8):
        im.wire(mb, [(x + a, b, z + c) for a, b, c in pts], r, col, segs=segs)
    for sz in (-1, 1):                          # two hoops, joined along the floor and the top
        hoop = [(-X, 0.05, sz * Z), (X, 0.05, sz * Z), (X, H - 0.08, sz * Z), (X - 0.08, H, sz * Z), (-X + 0.08, H, sz * Z), (-X, H - 0.08, sz * Z), (-X, 0.05, sz * Z)]
        for a, b in zip(hoop, hoop[1:]):
            tube([a, b])
        for p in hoop[:-1]:
            mb.sphere((x + p[0], p[1], z + p[2]), 0.026, color=dark, segs=8, rings=6)
    for sx in (-1, 1):
        for y in (0.05, H):
            tube([(sx * (X if y < 1 else X - 0.08), y, -Z), (sx * (X if y < 1 else X - 0.08), y, Z)])
        for sz in (-1, 1):                      # rubber feet
            mb.cylinder((x + sx * 0.52, 0.0, z + sz * Z), 0.05, 0.06, color=(0.06, 0.06, 0.06, 1), segs=10)
    mb.soft_box((x, 0.95, z), (1.12, 0.24, 0.78), color=yellow, radius=0.06)                                  # the tank
    mb.box((x, 0.95, z), (1.128, 0.018, 0.788), color=(0.7, 0.52, 0.06, 1))
    im.turned(mb, [(0.06, 0.0), (0.06, 0.035), (0.052, 0.045), (0.0, 0.046)], dark, pos=(x - 0.3, 1.065, z + 0.08), segs=14)
    mb.box((x, 0.13, z), (1.2, 0.05, 0.7), color=iron)
    mb.soft_box((x - 0.27, 0.4, z), (0.46, 0.5, 0.52), color=iron, radius=0.03)                             # the engine, and its fins
    for k in range(7):
        mb.box((x - 0.27, 0.42 + k * 0.045, z), (0.52, 0.016, 0.58), color=(0.42, 0.43, 0.45, 1))
    im.turned(mb, [(0.0, 0.0), (0.2, 0.0), (0.225, 0.03), (0.225, 0.42), (0.2, 0.47), (0.0, 0.47)], (0.78, 0.36, 0.1, 1), pos=(x - 0.04, 0.4, z),
              rot=(0, 0, -90), segs=22)                                                                     # the alternator
    for k in range(5):
        im.wire(mb, [(x + 0.06 + k * 0.07, 0.4 + 0.226 * math.sin(a), z + 0.226 * math.cos(a)) for a in np.linspace(0, math.tau, 23)], 0.008, dark, segs=5)
    for sz in (1,):                             # the panel: a dial, a switch and two sockets
        f = z + 0.4
        mb.soft_box((x + 0.27, 0.62, f), (0.52, 0.34, 0.1), color=(0.2, 0.21, 0.23, 1), radius=0.02)
        im.turned(mb, [(0.075, 0.0), (0.075, 0.012), (0.062, 0.016)], steel, pos=(x + 0.12, 0.66, f + 0.05), rot=(90, 0, 0), segs=20)
        im.turned(mb, [(0.062, 0.012), (0.0, 0.0125)], (0.95, 0.94, 0.88, 1), pos=(x + 0.12, 0.66, f + 0.05), rot=(90, 0, 0), segs=20)
        mb.box((x + 0.105, 0.675, f + 0.066), (0.008, 0.055, 0.004), color=(0.8, 0.1, 0.08, 1), rot=(0, 0, 38))
        for k in range(2):
            mb.box((x + 0.28 + k * 0.12, 0.67, f + 0.055), (0.085, 0.1, 0.02), color=(0.93, 0.92, 0.88, 1))
            for s in (-1, 1):
                mb.box((x + 0.28 + k * 0.12 + s * 0.017, 0.675, f + 0.066), (0.008, 0.032, 0.004), color=dark)
        mb.box((x + 0.12, 0.53, f + 0.055), (0.07, 0.045, 0.02), color=(0.12, 0.6, 0.2, 1))
        mb.box((x + 0.28, 0.53, f + 0.055), (0.07, 0.045, 0.02), color=(0.75, 0.1, 0.08, 1))
    tube([(-0.44, 0.6, -0.2), (-0.56, 0.72, -0.24), (-0.6, 0.9, -0.26), (-0.6, 1.2, -0.26)], 0.032, (0.45, 0.33, 0.26, 1), 10)       # the exhaust
    im.turned(mb, [(0.032, 0.0), (0.062, 0.03), (0.062, 0.26), (0.032, 0.29), (0.032, 0.42), (0.024, 0.42), (0.0, 0.36)], (0.38, 0.34, 0.31, 1),
              pos=(x - 0.6, 1.18, z - 0.26), segs=14)


def toolbox(mb, x, y, z):
    """A red steel toolbox, its three dials facing the room (-z)."""
    red, steel, dark = (0.74, 0.1, 0.09, 1), (0.78, 0.8, 0.83, 1), (0.12, 0.12, 0.13, 1)
    mb.soft_box((x, y + 0.12, z), (0.7, 0.24, 0.32), color=red, radius=0.015)
    mb.soft_box((x, y + 0.285, z), (0.71, 0.1, 0.33), color=(0.82, 0.13, 0.11, 1), radius=0.03)
    mb.box((x, y + 0.24, z), (0.715, 0.012, 0.335), color=(0.4, 0.05, 0.04, 1))
    im.wire(mb, im.curve([(x - 0.15, y + 0.33, z), (x - 0.14, y + 0.395, z), (x - 0.09, y + 0.41, z), (x + 0.09, y + 0.41, z), (x + 0.14, y + 0.395, z), (x + 0.15, y + 0.33, z)], 3),
            0.013, dark, segs=8)
    for s in (-1, 1):
        mb.soft_box((x + s * 0.24, y + 0.235, z - 0.172), (0.07, 0.09, 0.02), color=steel, radius=0.006)
        mb.box((x + s * 0.24, y + 0.25, z - 0.185), (0.045, 0.02, 0.012), color=(0.55, 0.57, 0.6, 1))
    mb.soft_box((x, y + 0.225, z - 0.172), (0.17, 0.085, 0.024), color=steel, radius=0.006)
    for k in range(3):
        im.turned(mb, [(0.0, -0.013), (0.025, -0.013), (0.025, 0.013), (0.0, 0.013)], dark, pos=(x + (k - 1) * 0.045, y + 0.225, z - 0.17), rot=(0, 0, 90), segs=14)
        mb.box((x + (k - 1) * 0.045, y + 0.225, z - 0.1955), (0.008, 0.02, 0.002), color=(0.95, 0.95, 0.9, 1))


def trophy(mb, x, y, z):
    """First place: a gold pin with a ball at its foot, on a wooden block."""
    gold, wood = (0.92, 0.74, 0.24, 1), (0.3, 0.17, 0.09, 1)
    mb.soft_box((x, y + 0.045, z), (0.24, 0.09, 0.17), color=wood, radius=0.012)
    im.turned(mb, [(0.0, 0.0), (0.028, 0.0), (0.034, 0.03), (0.056, 0.1), (0.056, 0.14), (0.04, 0.21), (0.025, 0.255), (0.024, 0.28), (0.033, 0.315), (0.03, 0.35), (0.014, 0.372), (0.0, 0.376)],
              gold, pos=(x + 0.02, y + 0.09, z), segs=18)
    im.turned(mb, [(0.0275, 0.248), (0.0265, 0.256)], (0.75, 0.14, 0.1, 1), pos=(x + 0.02, y + 0.09, z), segs=18)
    mb.sphere((x - 0.065, y + 0.13, z - 0.03), 0.042, color=(0.98, 0.82, 0.34, 1), segs=16, rings=10)


def gate_chain(mb, x, y, z):
    """A chain round where the two leaves meet, and a brass padlock hanging on it."""
    iron, brass, steel = (0.36, 0.37, 0.4, 1), (0.84, 0.66, 0.24, 1), (0.72, 0.74, 0.78, 1)
    front = [np.array([x + u, y - 0.13 * (1 - (u / 0.19) ** 2), z - 0.1 - 0.015 * (1 - (u / 0.19) ** 2)]) for u in np.linspace(-0.19, 0.19, 9)]
    back = [np.array([x + u, y, z + 0.1]) for u in np.linspace(0.19, -0.19, 8)]
    side = [np.array([x + s * 0.19, y, z + q]) for s, q in ((1, -0.03), (1, 0.04))], [np.array([x - 0.19, y, z + q]) for q in (0.04, -0.03)]
    ring = front + side[0] + back + side[1]
    for k, c in enumerate(ring):
        t = ring[(k + 1) % len(ring)] - ring[k - 1]
        t /= np.linalg.norm(t)
        up = np.array([0.0, 1.0, 0.0]) - t * t[1]
        up /= np.linalg.norm(up)
        im.wire(mb, _loop(c, t, up if k % 2 else np.cross(t, up), 0.036, 0.021), 0.0085, iron, segs=6)
    c = front[4]
    hook = [(c[0] + 0.036 * math.cos(a), c[1] - 0.035 + 0.05 * math.sin(a), c[2] - 0.012) for a in np.linspace(0, math.pi, 13)]
    im.wire(mb, [(hook[0][0], c[1] - 0.09, hook[0][2])] + hook + [(hook[-1][0], c[1] - 0.09, hook[0][2])], 0.0095, steel, segs=8)
    mb.soft_box((c[0], c[1] - 0.14, c[2] - 0.012), (0.125, 0.115, 0.05), color=brass, radius=0.014)
    mb.cylinder((c[0], c[1] - 0.14, c[2] - 0.0425), 0.014, 0.008, color=(0.2, 0.16, 0.08, 1), segs=10, rot=(90, 0, 0))
    mb.box((c[0], c[1] - 0.16, c[2] - 0.0385), (0.008, 0.03, 0.004), color=(0.2, 0.16, 0.08, 1))


HOUSE_DOOR = (0.2, 0.34, 0.29, 1)


def door_panels(along, sign, length, height, face, color):
    """A house door's: six raised panels each side, a letter box, and a brass knob on the side away from the hinge."""
    mb = MeshBuilder()
    brass = (0.86, 0.68, 0.3, 1)

    def put(u, y, run, tall, out, deep, col, r=0.0):
        size = (run, tall, deep) if along == "x" else (deep, tall, run)
        at = (sign * u, y, out) if along == "x" else (out, y, sign * u)
        (mb.soft_box(at, size, color=col, radius=r) if r else mb.box(at, size, color=col))
    edge, gap = length * 0.1, length * 0.07
    w = (length - 2 * edge - gap) / 2
    light, groove = tuple(min(1, q * 1.18) for q in color[:3]) + (1,), tuple(q * 0.6 for q in color[:3]) + (1,)
    for s in (-1, 1):
        for i in (0, 1):
            u = edge + w / 2 + i * (w + gap)
            for y0, y1 in ((0.09, 0.4), (0.46, 0.76), (0.81, 0.94)):
                tall, y = (y1 - y0) * height, (y0 + y1) / 2 * height
                put(u, y, w, tall, s * (face + 0.002), 0.006, groove)
                put(u, y, w - 0.07, tall - 0.07, s * (face + 0.008), 0.024, light, 0.008)
        at = (length - edge * 0.5, height * 0.43)
        put(*at, 0.05, 0.13, s * (face + 0.006), 0.014, brass)
        c = (sign * at[0], at[1] + 0.02, s * (face + 0.06)) if along == "x" else (s * (face + 0.06), at[1] + 0.02, sign * at[0])
        mb.sphere(c, 0.034, color=brass, segs=14, rings=9)
        put(at[0], at[1] + 0.02, 0.022, 0.022, s * (face + 0.03), 0.05, brass)
    put(length / 2, height * 0.43, 0.26, 0.06, -(face + 0.008) if along == "x" else face + 0.008, 0.014, brass)
    return mb


WHITE_TRIM = (0.95, 0.95, 0.92, 1)


def door_trim(along, sign, length, height, face, white=WHITE_TRIM):
    """White boards round the edge of a door, one across the middle, a cross on the bottom half, and an iron handle on the
    side away from the hinge. face: how far out from the middle of the door they are, and which way."""
    mb = MeshBuilder()
    iron = (0.13, 0.13, 0.14, 1)
    w = min(0.2, length * 0.075)

    def board(u, y, run, tall, lean=0.0, out=0.0, col=white, deep=0.035):
        f = face + math.copysign(out, face)
        if along == "x":
            mb.box((sign * u, y, f), (run, tall, deep), color=col, rot=(0, 0, lean))
        else:
            mb.box((f, y, sign * u), (deep, tall, run), color=col, rot=(lean, 0, 0))
    mid = height * 0.5
    for y in (w / 2, mid, height - w / 2):
        board(length / 2, y, length, w)
    for u in (w / 2, length - w / 2):
        board(u, height / 2, w, height, out=0.002)
    run, tall = length - 2 * w, mid - 1.5 * w
    lean = math.degrees(math.atan2(tall, run))
    for k in (-1, 1):
        board(length / 2, w + tall / 2, math.hypot(run, tall) - w * 0.4, w * 0.8, lean * k, out=-0.004 if k > 0 else -0.008)
    y = min(1.25, mid + 0.45)
    board(length - w * 1.9, y, 0.05, 0.34, out=0.07, col=iron)
    for k in (-1, 1):
        board(length - w * 1.9, y + k * 0.15, 0.05, 0.04, out=0.03, col=iron, deep=0.09)
    return mb


class WorldItem:
    """A visible pickup on the ground (bobbing optional)."""

    def __init__(self, world, key, model, pos, rot=0.0, scale=1.0, bob=False, spin=False, glow=0.0):
        self.key = key
        self.base = pos
        self.bob = bob
        self.spin = spin
        self.t = random.uniform(0, 6)
        self.ent = models.item_model(model, position=pos, rotation_y=rot, scale=scale)
        if glow:
            for c in self.ent.children:
                c.set_shader_input("u_emissive", glow)

    def update(self, dt):
        self.t += dt
        if self.bob:
            self.ent.y = self.base[1] + math.sin(self.t * 2.5) * 0.06
        if self.spin:
            self.ent.rotation_y += dt * 90

    def remove(self):
        destroy(self.ent)


TRACTOR_TOP = 1.7          # the hood and the big wheels: what you land on, dropping in from the loft
LOFT_CRATE = (18.0, 6.0)   # where the loft crate starts (Wednesday: nudge it under the tractor key)
SHED_CRATE = (-6.5, -20.6)
RADIO_SPOT = (-4.6, 2.13, -25.42)   # on top of the shed's tall cabinet


class Pushable:
    """A crate a cow can nudge with her head: one step per nudge, in whichever of the four directions she's
    pushing it. It has a floor on top (hop up onto it), it blocks Chuck's view like any crate, and pushed off a
    ledge it falls. It can't leave its zone, and if you leave the zone for a couple of seconds it goes back
    where it started, so a crate wedged in a corner can never strand a puzzle."""

    def __init__(self, world, key, pos, size=(1.0, 0.85, 1.0), texture="wood", name="Crate", zone=None, step=1.0):
        self.world = world
        self.key = key
        self.home = tuple(pos)
        self.w, self.h, self.d = size
        self.step = step
        self.zone = zone
        w, h, d = size
        mb = MeshBuilder()
        mb.box((0, h / 2, 0), (w, h, d), uv_density=0.8)
        dark = (0.6, 0.47, 0.34, 1)
        for sy in (0.06, h - 0.06):
            mb.box((0, sy, 0), (w + 0.02, 0.1, d + 0.02), color=dark, uv_density=0.8)
        for sx in (-1, 1):
            for sz in (-1, 1):
                # a hair taller than the crate: flush, their tops flickered against its lid
                mb.box((sx * (w / 2 - 0.04), (h + 0.012) / 2, sz * (d / 2 - 0.04)), (0.1, h + 0.012, 0.1), color=dark,
                       uv_density=0.8)
        self.ent = Entity(model=mb.build(), texture=tex(texture), shader=FARM_SHADER)
        self.col = None
        self.floor = world.phys.add_floor(0, 0, 0, 0, 0.0, surface="wood")
        self.anim = None
        self.away_t = 0.0
        self.x = self.y = self.z = 0.0
        self.ia = world.add_ia(key, pos, max(w, d) * 0.55, name, text_key=None,
                               follow=lambda: (self.x, self.y + self.h * 0.6, self.z))
        self.ia.text = [f"A {name.lower()}. A good headbutt would shift it. You could hop up onto it (Space), too."]
        self.ia.on_headbutt = self.nudge_by_player
        self.ia.handlers.append(Handler("Nudge it", lambda gg: self.nudge_by_player(gg), None, "global"))
        self.set_pos(*pos)

    def set_pos(self, x, y, z):
        self.x, self.y, self.z = x, y, z
        self.ent.position = (x, y, z)
        self.ent.rotation = (0, 0, 0)
        ph = self.world.phys
        if self.col is not None:
            ph.remove(self.col)
        self.col = ph.add_box_c(x, z, self.w, self.d, y, y + self.h, tag="climb")
        f = self.floor
        f.x0, f.x1, f.z0, f.z1, f.h0 = x - self.w / 2, x + self.w / 2, z - self.d / 2, z + self.d / 2, y + self.h

    def reset(self):
        self.anim = None
        self.away_t = 0.0
        self.set_pos(*self.home)

    def nudge_by_player(self, g):
        p = g.player
        if self.anim is not None or p.y > self.y + self.h - 0.3 or p.y < self.y - 0.6:
            return True     # standing on it (or underneath it): nothing to push against
        dx, dz = self.x - p.x, self.z - p.z
        if abs(dx) > abs(dz):
            dirx, dirz = (1 if dx > 0 else -1), 0
        else:
            dirx, dirz = 0, (1 if dz > 0 else -1)
        if not self.nudge(dirx, dirz):
            g.audio.play("thump", vol=0.4, pitch=0.7, pos=(self.x, self.y + 0.5, self.z), rng=15)
            g.ui.popup_sub(random.choice(["It won't go that way.", "Something's in the way.", "Stuck."]), 1.5)
        return True

    def nudge(self, dirx, dirz):
        g = self.world.g
        ph = self.world.phys
        tx, tz = self.x + dirx * self.step, self.z + dirz * self.step
        hw, hd = self.w / 2 - 0.04, self.d / 2 - 0.04
        y = self.y
        if self.zone and not ph.in_zone(self.zone, tx, tz, y + 0.1):
            return False
        self.col.enabled = False
        self.floor.enabled = False
        try:
            # anything in the way at the new spot: walls, other crates, cows, Chuck
            for s in list(ph.nearby(tx - hw, tx + hw, tz - hd, tz + hd)) + list(ph.dynamic):
                if not s.enabled or not s.solid or s.y1 <= y + 0.05 or s.y0 >= y + self.h - 0.05:
                    continue
                if isinstance(s, Box):
                    if s.x1 > tx - hw and s.x0 < tx + hw and s.z1 > tz - hd and s.z0 < tz + hd:
                        return False
                else:
                    cx, cz = min(max(s.x, tx - hw), tx + hw), min(max(s.z, tz - hd), tz + hd)
                    if (s.x - cx) ** 2 + (s.z - cz) ** 2 < s.r * s.r:
                        return False
            # what's under the new spot: the same floor, or nothing (it goes over the edge)
            gh, _ = ph.ground(tx, tz, y + 0.1, step=0.0)
        finally:
            self.col.enabled = True
            self.floor.enabled = True
        if gh > y + 0.05:
            return False
        self.anim = {"t": 0.0, "from": (self.x, self.z), "to": (tx, tz), "fall_to": gh, "vy": 0.0, "fy": y}
        g.audio.play("wood_crack", vol=0.45, pitch=0.55, pos=(self.x, y + 0.4, self.z), rng=25)
        g.noise((self.x, y, self.z), 6.0, "push")
        g.event("push", key=self.key)
        return True

    def update(self, dt):
        g = self.world.g
        a = self.anim
        if a is not None:
            if a["t"] < 0.28:
                a["t"] += dt
                k = min(1.0, a["t"] / 0.28)
                e = k * k * (3 - 2 * k)
                self.ent.x = a["from"][0] + (a["to"][0] - a["from"][0]) * e
                self.ent.z = a["from"][1] + (a["to"][1] - a["from"][1]) * e
                if k >= 1.0:
                    self.set_pos(a["to"][0], self.y, a["to"][1])
                    if a["fall_to"] >= self.y - 0.05:
                        self.anim = None
                return
            # over the edge: drop, tumbling a little
            a["vy"] -= 20.0 * dt
            a["fy"] += a["vy"] * dt
            self.ent.y = max(a["fall_to"], a["fy"])
            self.ent.rotation_x += dt * 140
            if a["fy"] <= a["fall_to"]:
                self.anim = None
                self.set_pos(self.x, a["fall_to"], self.z)
                g.audio.play("crash", vol=0.9, pos=(self.x, self.y + 0.5, self.z), rng=60)
                g.noise((self.x, self.y, self.z), 18.0, "crash")
            return
        if self.zone and (self.x, self.y, self.z) != self.home:
            p = g.player
            if g.phys.in_zone(self.zone, p.x, p.z, p.y):
                self.away_t = 0.0
            else:
                self.away_t += dt
                if self.away_t > 2.0:
                    self.reset()


class World:
    def __init__(self, game):
        self.g = game
        self.phys = game.phys
        self.ia = game.ia
        self.batches: dict[str, MeshBuilder] = defaultdict(MeshBuilder)
        self.entities: list[Entity] = []
        self.sign_list: list = []
        # every window opening (wall_gaps with a sill), for tools/windowcheck.py
        self.window_list: list = []
        self.doors: dict[str, Door] = {}
        self.items: dict[str, WorldItem] = {}
        self.pushables: dict[str, Pushable] = {}
        self.props: dict[str, Entity] = {}
        self.colliders: dict[str, object] = {}
        self.nav_nodes: list[tuple] = []
        self.nav_edges: dict[int, list[int]] = {}
        self.spawns: dict[str, tuple] = {}
        self.lamps: dict[str, dict] = {}
        self.animated: list = []
        self.t = 0.0
        random.seed(1987)
        self.build()

    # ------------------------------------------------------------------
    # low-level helpers
    # ------------------------------------------------------------------
    def mb(self, texname) -> MeshBuilder:
        return self.batches[texname]

    def box(self, texname, pos, size, color=C_WHITE, rot=(0, 0, 0), collide=False, uv=0.5, sight=True,
            y0=None, tag="", **kw):
        self.mb(texname).box(pos, size, color=color, rot=rot, uv_density=uv, **kw)
        if collide:
            yb = pos[1] - size[1] / 2 if y0 is None else y0
            return self.phys.add_box_c(pos[0], pos[2], size[0], size[2], yb, pos[1] + size[1] / 2, sight=sight, tag=tag)
        return None

    def wall(self, x0, z0, x1, z1, h, t=0.2, texname="wood", y0=0.0, tex_in=None, inside=None, color=C_WHITE,
             uv=0.5, collide=True):
        """Axis-aligned wall segment."""
        if abs(x1 - x0) < 1e-6 and abs(z1 - z0) < 1e-6:
            return
        cy = y0 + h / 2
        if abs(z1 - z0) < 1e-6:  # along x
            xa, xb = sorted((x0, x1))
            L = xb - xa
            cx = (xa + xb) / 2
            if tex_in and inside is not None:
                s = 1 if inside[1] > z0 else -1
                self.mb(texname).box((cx, cy, z0 - s * t / 4), (L, h, t / 2), color=color, uv_density=uv, uv_mode="world")
                self.mb(tex_in).box((cx, cy, z0 + s * t / 4), (L, h, t / 2), color=color, uv_density=uv, uv_mode="world")
            else:
                self.mb(texname).box((cx, cy, z0), (L, h, t), color=color, uv_density=uv, uv_mode="world")
            if collide:
                self.phys.add_box(xa, xb, z0 - t / 2, z0 + t / 2, y0, y0 + h)
        else:
            za, zb = sorted((z0, z1))
            L = zb - za
            cz = (za + zb) / 2
            if tex_in and inside is not None:
                s = 1 if inside[0] > x0 else -1
                self.mb(texname).box((x0 - s * t / 4, cy, cz), (t / 2, h, L), color=color, uv_density=uv, uv_mode="world")
                self.mb(tex_in).box((x0 + s * t / 4, cy, cz), (t / 2, h, L), color=color, uv_density=uv, uv_mode="world")
            else:
                self.mb(texname).box((x0, cy, cz), (t, h, L), color=color, uv_density=uv, uv_mode="world")
            if collide:
                self.phys.add_box(x0 - t / 2, x0 + t / 2, za, zb, y0, y0 + h)

    def wall_gaps(self, x0, z0, x1, z1, h, gaps, t=0.2, texname="wood", y0=0.0, tex_in=None, inside=None,
                  color=C_WHITE, uv=0.5, frame=True):
        """Wall with openings. gaps: list of (a, b, top) in the running coordinate, or (a, b, top, sill) for a
        window: wall below the sill too, and an invisible pane you can see through but not climb through.
        frame=False leaves the trim to the caller (the farmhouse has its own)."""
        along_x = abs(z1 - z0) < 1e-6
        a0, a1 = (min(x0, x1), max(x0, x1)) if along_x else (min(z0, z1), max(z0, z1))
        cur = a0
        for gap in sorted(gaps):
            ga, gb, top = gap[:3]
            sill = gap[3] if len(gap) > 3 else 0.0
            if ga > cur:
                if along_x:
                    self.wall(cur, z0, ga, z0, h, t, texname, y0, tex_in, inside, color, uv)
                else:
                    self.wall(x0, cur, x0, ga, h, t, texname, y0, tex_in, inside, color, uv)
            if top < h:
                if along_x:
                    self.wall(ga, z0, gb, z0, h - top, t, texname, y0 + top, tex_in, inside, color, uv)
                else:
                    self.wall(x0, ga, x0, gb, h - top, t, texname, y0 + top, tex_in, inside, color, uv)
            if sill > 0:
                if along_x:
                    self.wall(ga, z0, gb, z0, sill, t, texname, y0, tex_in, inside, color, uv)
                    self.phys.add_box(ga, gb, z0 - t / 2, z0 + t / 2, y0 + sill, y0 + top, sight=False)
                else:
                    self.wall(x0, ga, x0, gb, sill, t, texname, y0, tex_in, inside, color, uv)
                    self.phys.add_box(x0 - t / 2, x0 + t / 2, ga, gb, y0 + sill, y0 + top, sight=False)
                self.window_list.append(dict(along_x=along_x, at=z0 if along_x else x0, a=ga, b=gb, ys=y0 + sill,
                                             yt=y0 + top, t=t, inside=inside, framed=frame))
                if frame:
                    self._window_frame(along_x, z0 if along_x else x0, ga, gb, y0 + sill, y0 + top, t)
            cur = gb
        if cur < a1:
            if along_x:
                self.wall(cur, z0, a1, z0, h, t, texname, y0, tex_in, inside, color, uv)
            else:
                self.wall(x0, cur, x0, a1, h, t, texname, y0, tex_in, inside, color, uv)

    def _window_frame(self, along_x, at, a, b, ys, yt, t, col=(0.93, 0.92, 0.88, 1)):
        """Trim round a window opening on both faces of the wall, and a cross of glazing bars."""
        mb = self.mb("white")
        fw = 0.09                       # trim width
        d = t + 0.06                    # proud of both faces
        mid, w, hgt = (a + b) / 2, b - a, yt - ys

        def box(run, y, size_run, size_y, depth):
            if along_x:
                mb.box((run, y, at), (size_run, size_y, depth), color=col)
            else:
                mb.box((at, y, run), (depth, size_y, size_run), color=col)
        # Each piece reaches 1.5 cm into the opening. Flush with it, the trim's inner faces sat exactly on the wall's
        # cut ends (the red board ends at the sides, the wall above and below), two colours in one plane, and that
        # flickers as you move: the barn's windows did.
        e = 0.015
        box(mid, ys - fw / 2 + e / 2, w + 2 * fw, fw + e, d + 0.04)     # sill, sticking out a little further
        box(mid, yt + fw / 2 - e / 2, w + 2 * fw, fw + e, d)            # head
        box(a - fw / 2 + e / 2, (ys + yt) / 2, fw + e, hgt, d)          # jambs
        box(b + fw / 2 - e / 2, (ys + yt) / 2, fw + e, hgt, d)
        # the glass and its cross of glazing bars: one see-through, mipmapped quad in the middle of the wall. The bars
        # were 5 cm boxes, thinner than a pixel from across the yard when the 3D is drawn small (low graphics, or
        # auto resolution stepping down), and they broke up into a crawl of white and red as you moved
        rot = (0, 0, 0) if along_x else (0, 90, 0)
        pos = (mid, (ys + yt) / 2, at) if along_x else (at, (ys + yt) / 2, mid)
        self.mb("window_bars").quad(pos, (w, hgt), rot=rot, double=True)

    def gable_roof(self, x0, x1, z0, z1, y, rise, texname="shingles", overhang=0.6, thick=0.2, along="x",
                   end_tex=None, color=C_WHITE, trim="wood_dark", trim_color=C_WHITE, cap=None, cap_color=None,
                   end_in=None, inner=None):
        """trim: boards along the sloped ends and the eaves that cover the sheets' raw edges; cap: a strip
        over the ridge where the two sheets meet (both left off with None).
        The gable ends face outward only. end_in: what they look like from inside, as a second gable on the inner
        faces of the end walls; inner = (x0, x1, z0, z1) of those inner faces. (The ends used to be one two-sided
        triangle in end_tex, so the cowshed was barn red up under its roof inside, against brown walls.)"""
        if along == "x":
            half = (z1 - z0) / 2
            cz = (z0 + z1) / 2
            ang = math.degrees(math.atan2(rise, half))
            L = math.hypot(half, rise) + overhang
            w = x1 - x0 + overhang * 2
            for s in (-1, 1):
                mid_z = cz + s * (half / 2 + overhang / 4)
                mid_y = y + rise / 2 - overhang * math.sin(math.radians(ang)) / 4
                C = np.array(((x0 + x1) / 2, mid_y + thick / 2, mid_z))
                self.mb(texname).box(tuple(C), (w, thick, L), color=color, rot=(s * ang, 0, 0), uv_density=0.4)
                R = rot_matrix(s * ang, 0, 0)
                # which end of the sheet is the ridge (the other is the eave)
                ends = [C + R @ np.array((0.0, 0.0, e * L / 2)) for e in (-1, 1)]
                er = -1 if abs(ends[0][2] - cz) < abs(ends[1][2] - cz) else 1
                if trim:
                    for ex in (-1, 1):           # barge boards up the two sloped ends
                        p = C + R @ np.array((ex * (w / 2 + 0.03), 0.05, 0.0))
                        self.mb(trim).box(tuple(p), (0.06, thick + 0.2, L + 0.04), color=trim_color,
                                          rot=(s * ang, 0, 0), uv_density=0.6)
                    # the fascia along the eave, its top edge under a strip of the roof itself (it stood up past the
                    # sheet: a white line in the sun too thin to draw, so it came out as dots)
                    p = C + R @ np.array((0.0, -0.08, -er * (L / 2 + 0.03)))
                    self.mb(trim).box(tuple(p), (w + 0.12, thick + 0.12, 0.06), color=trim_color,
                                      rot=(s * ang, 0, 0), uv_density=0.6)
                    p = C + R @ np.array((0.0, thick / 2 + 0.01, -er * (L / 2 - 0.02)))
                    self.mb(texname).box(tuple(p), (w - 0.01, 0.05, 0.22), color=color, rot=(s * ang, 0, 0), uv_density=0.4)
                if cap:
                    # lies on the sheet (1 cm proud, never flush) and meets the other side's strip at the ridge
                    p = C + R @ np.array((0.0, thick / 2 + 0.035, er * (L / 2 - 0.2)))
                    self.mb(cap).box(tuple(p), (w + 0.02, 0.05, 0.42), color=cap_color or C_WHITE,
                                     rot=(s * ang, 0, 0), uv_density=0.4)
            et = end_tex or "wood"
            for xx, out in ((x0, -1), (x1, 1)):
                self.wall_poly(et, [(xx, y, z0), (xx, y, z1), (xx, y + rise, cz)], (out, 0))
            if end_in and inner is not None:
                ix0, ix1, iz0, iz1 = inner

                def under(zz):          # the roof's underside over the inner face at zz, a little into the sheet
                    e = z0 if zz < cz else z1
                    return y + rise * (1 - abs(zz - cz) / abs(cz - e)) + 0.08
                for xx, nrm in ((ix0, 1), (ix1, -1)):
                    self.wall_poly(end_in, [(xx, y, iz0), (xx, y, iz1), (xx, under(iz1), iz1), (xx, y + rise + 0.08, cz),
                                            (xx, under(iz0), iz0)], (nrm, 0))
        else:
            half = (x1 - x0) / 2
            cx = (x0 + x1) / 2
            ang = math.degrees(math.atan2(rise, half))
            L = math.hypot(half, rise) + overhang
            w = z1 - z0 + overhang * 2
            for s in (-1, 1):
                mid_x = cx + s * (half / 2 + overhang / 4)
                mid_y = y + rise / 2 - overhang * math.sin(math.radians(ang)) / 4
                self.mb(texname).box((mid_x, mid_y + thick / 2, (z0 + z1) / 2), (L, thick, w), color=color,
                                     rot=(0, 0, -s * ang), uv_density=0.4)
            et = end_tex or "wood"
            for zz, out in ((z0, -1), (z1, 1)):
                self.wall_poly(et, [(x0, y, zz), (x1, y, zz), (cx, y + rise, zz)], (0, out))

    def sign(self, texname, pos, size, rot_y=0.0, emissive=0.0):
        """A picture, to go on something: there's nothing to see from behind. One that stands by itself is a
        sign_board."""
        mb = MeshBuilder().quad(pos, size, rot=(0, rot_y, 0))
        e = Entity(model=mb.build(), texture=crisp_sign_texture(tex(texname)), shader=FARM_SHADER)
        if emissive:
            e.set_shader_input("u_emissive", emissive)
        self.entities.append(e)
        # kept for tools/buildcheck.py, which looks for a surface flush with each sign (it flickers)
        self.sign_list.append((texname, e))
        return e

    def sign_board(self, texname, pos, size, rot_y=0.0, both=False, thick=0.04, wood="wood", color=C_WHITE, parent=None):
        """A sign on a board of its own, so it has a back (bare, it was back to front from behind, with its post up
        through the words). both: the same on the back. Whatever it stands on goes under it or behind it. Returns the
        board, which turns about its own middle."""
        b = Entity(position=(pos[0], 0, pos[2]), **({"parent": parent} if parent is not None else {}))
        mb = MeshBuilder().box((0, pos[1], 0), (size[0] + 0.03, size[1] + 0.03, thick), rot=(0, rot_y, 0), color=color,
                               uv_density=1)
        Entity(parent=b, model=mb.build(), texture=tex(wood), shader=FARM_SHADER)
        self.entities.append(b)
        off = thick / 2 + 0.012         # clear of the board by enough not to flicker from across the farm
        for turn in (0, 180) if both else (0,):
            r = math.radians(rot_y + turn)
            e = self.sign(texname, (-math.sin(r) * off, pos[1], -math.cos(r) * off), size, rot_y=rot_y + turn)
            e.parent = b
        return b

    def wall_poly(self, texname, pts, normal, uv=0.5, color=C_WHITE):
        """A flat, one-sided polygon on an axis-aligned wall facing `normal` ((+-1, 0) or (0, +-1) in x, z), with the
        same world-space board mapping as wall() boxes facing that way, so it carries on their boards seamlessly
        (a gable end above a wall)."""
        p = np.asarray(pts, dtype=np.float64)
        nx, nz = normal
        if abs(nx) > 0.5:
            uvs = np.stack([p[:, 2] * (-nx), p[:, 1]], 1) * uv
        else:
            uvs = np.stack([p[:, 0] * nz, p[:, 1]], 1) * uv
        tris = [(0, i + 1, i + 2) for i in range(len(p) - 2)]
        n3 = np.array((nx, 0.0, nz))
        if np.cross(p[1] - p[0], p[2] - p[0]) @ n3 < 0:
            tris = [(a, c, b) for a, b, c in tris]
        self.mb(texname)._push(p, np.tile(n3, (len(p), 1)), uvs, color, tris, mapped=False)

    def add_ia(self, key, pos, radius=0.7, name="", text_key=None, prompt="Examine", reach=2.6, **kw):
        text = DEFAULT_TEXT.get(text_key or key)
        return self.ia.add(Interactable(key, pos, radius, name, text, prompt, reach, **kw))

    def tree(self, x, z, s=1.0, collide=True, kind="round"):
        h = 3.2 * s
        self.mb("bark").cylinder((x, 0, z), 0.28 * s, h, segs=7, radius_top=0.2 * s, uv_density=1.0)
        if kind == "round":
            for (ox, oy, oz, r) in [(0, h + 1.2 * s, 0, 1.9 * s), (0.9 * s, h + 0.6 * s, 0.3 * s, 1.3 * s),
                                    (-0.8 * s, h + 0.7 * s, -0.4 * s, 1.35 * s), (0.2 * s, h + 2.2 * s, -0.2 * s, 1.2 * s)]:
                self.mb("leaves").sphere((x + ox, oy, z + oz), r, segs=8, rings=6, uv_density=0.6,
                                         color=(0.9 + random.random() * 0.2, 1, 0.9, 1))
        else:
            for i in range(3):
                self.mb("leaves").cone((x, h * 0.6 + i * 1.3 * s, z), (2.0 - i * 0.55) * s, 2.2 * s, segs=8,
                                       color=(0.7, 0.85, 0.75, 1))
        if collide:
            self.phys.add_circle(x, z, 0.35 * s, 0, h)

    def hay_bale(self, x, y, z, rot=0, size=(1.2, 0.9, 2.2), collide=True, sight=True):
        self.mb("hay").box((x, y + size[1] / 2, z), size, rot=(0, rot, 0), uv_density=0.8)
        r = math.radians(rot)
        for at in (-size[2] / 4, size[2] / 4):          # its two strings
            self.mb("hay").box((x + math.sin(r) * at, y + size[1] / 2, z + math.cos(r) * at),
                               (size[0] + 0.02, size[1] + 0.02, 0.035), rot=(0, rot, 0), color=(0.5, 0.42, 0.36, 1), uv_density=0.8)
        w, d = (size[0], size[2]) if abs(rot % 180) < 45 else (size[2], size[0])
        if not hasattr(self, "bale_boxes"):
            self.bale_boxes = []
        self.bale_boxes.append((x - w / 2, x + w / 2, y, y + size[1], z - d / 2, z + d / 2))  # for tools/overlapcheck
        if collide:
            return self.phys.add_box_c(x, z, w, d, y, y + size[1], sight=sight)

    def shrub(self, x, z, r=1.2, rng=None):
        """A bush a cow can push into: nothing stops you walking in, but it blocks Chuck's view, and a cow
        standing in it is hidden (like the hay: no need to crouch)."""
        rng = rng or random.Random(int(x * 1000 + z * 7))
        k = rng.uniform(0.9, 1.08)
        mb = self.mb("leaves")
        mb.sphere((x, r * 0.62, z), r, segs=8, rings=6, uv_density=0.6, scale=(1.2, 0.85, 1.2),
                  color=(0.85 * k, 0.95 * k, 0.8 * k, 1))
        for _ in range(2):
            a = rng.uniform(0, 6.28)
            rr = r * rng.uniform(0.55, 0.75)
            mb.sphere((x + math.sin(a) * r * 0.7, rr * 0.75, z + math.cos(a) * r * 0.7), rr, segs=7, rings=5,
                      uv_density=0.6, scale=(1.15, 0.9, 1.15), color=(0.78 * k, 0.9 * k, 0.72 * k, 1))
        top = r * 0.62 + r * 0.85
        self.phys.add_circle(x, z, r * 1.05, 0, max(1.7, top), solid=False, sight=True, tag="shrub")
        h = r * 1.0
        self.phys.add_zone("hide", x - h, x + h, z - h, z + h, data={"kind": "shrub"})
        self.shrubs.append((x, z, r))

    def build_cover(self):
        """More places to hide across the open grass: shrubs (walk in and you're hidden) and stacks of hay bales
        (solid; hide behind them). Seeded on their own, so nothing else on the farm moves. Kept off the roads,
        the buildings, the fences, Chuck's co-op rounds and the spots the levels need clear."""
        from . import coop as C
        rng = random.Random(4471)
        roads = [(-3.5, 3.5, -12, 300), (3.5, 58, 20, 26), (58, 78, 20, 26), (68, 78, 26, 44), (-16, 40, -46, -12),
                 (40, 56, -46, -30), (-30, -18, -40, -28), (-60, -44, -18, -12), (38, 44, 21, 27)]
        keep_out = [(-12, 12, 70, 92), (-36, -22, 66, 84), (26, 40, 70, 86),     # main gate, lookout, lever
                    (-24, -12, -42, -28)]                                          # the pasture gate
        segs = []
        lane = [(48.0, -28.0), (48.0, -60.0), (28.0, -71.0), (-6.0, -71.0), (28.0, -63.0), (48.0, -56.0)]   # by the south fence
        for route in (C.L1_ROUTE_SHED, C.L1_ROUTE_SOUTH, C.L2_ROUTE, C.L3_ROUTE, lane):
            pts = [p[:2] for p in route]
            segs += list(zip(pts, pts[1:] + pts[:1]))
        spots = list(C.L1_LATCHES) + [C.L1_SHED_PLATE, C.L1_CUTTERS, C.L1_CUT, C.L1_BREAKER, C.L1_HENS, C.CS_BAR,
                                      C.CS_BOLT, C.L2_BRACE, C.L2_STAIR, C.L3_LEVER, C.L3_PLANK, C.L3_GRID,
                                      C.L3_FUSE, C.L3_FLOOD, C.L4_IN, C.L4_OUT] + \
            [(b[0], b[1]) for b in C.L2_BALES] + [(x, C.L2_LAND_Z) for x in C.L2_LANES] + \
            [(DEER_STAND[0], DEER_STAND[1] - 0.9)] + [(c["x"], c["z"]) for cs in C.CAMS.values() for c in cs]
        # (the deer stand is built after this: its front stays clear, so you can still headbutt it)
        spots += [(ia.pos[0], ia.pos[2]) for ia in self.ia.items.values()]
        spots += [(q[0], q[2]) for q in self.nav_points() if q[1] == 0]      # Chuck's and the cows' waypoints

        def seg_d(p, a, b):
            ax, az = a
            bx, bz = b
            dx, dz = bx - ax, bz - az
            L2 = dx * dx + dz * dz or 1e-9
            t = max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - az) * dz) / L2))
            return math.hypot(p[0] - ax - dx * t, p[1] - az - dz * t)

        placed = []

        def clear(x, z, r, route_gap):
            if not (-76 < x < 76 and -76 < z < 82) or in_pond(x, z, 3 + r):
                return False
            if any(a - 2 - r <= x <= b + 2 + r and c - 2 - r <= z <= d + 2 + r for (a, b, c, d) in self.ROOFED):
                return False
            if any(a - 1 - r <= x <= b + 1 + r and c - 1 - r <= z <= d + 1 + r for (a, b, c, d) in roads + keep_out):
                return False
            if any(math.hypot(x - sx, z - sz) < 4.5 + r for sx, sz in spots):
                return False
            if any(seg_d((x, z), a, b) < route_gap + r for a, b in segs):
                return False
            if any(math.hypot(x - px, z - pz) < pr + r + 3.0 for px, pz, pr in placed):
                return False
            for s in self.phys.shapes:
                if not s.enabled or s.tag == "shrub":
                    continue
                if hasattr(s, "r"):
                    if math.hypot(x - s.x, z - s.z) < s.r + r + 1.8:
                        return False
                elif s.x0 - r - 1.8 <= x <= s.x1 + r + 1.8 and s.z0 - r - 1.8 <= z <= s.z1 + r + 1.8:
                    return False
            return True

        # hay: a dozen little stacks in the big open stretches (two bales side by side, one on top)
        n_hay = 0
        for _ in range(400):
            if n_hay >= 14:
                break
            x, z = rng.uniform(-74, 74), rng.uniform(-74, 80)
            if not clear(x, z, 2.0, 4.5):
                continue
            rot = rng.choice((0, 90))
            dx, dz = (1.25, 0) if rot == 0 else (0, 1.25)
            self.hay_bale(x - dx / 2, 0, z - dz / 2, rot)
            self.hay_bale(x + dx / 2, 0, z + dz / 2, rot)
            if rng.random() < 0.7:
                self.hay_bale(x + rng.choice((-1, 1)) * dx / 2, 0.9, z + rng.choice((-1, 1)) * dz / 2, rot)
            placed.append((x, z, 2.0))
            n_hay += 1
        # shrubs: lots, in ones and little clumps
        n = 0
        for _ in range(3000):
            if n >= 120:
                break
            x, z = rng.uniform(-74, 74), rng.uniform(-74, 80)
            r = rng.uniform(1.0, 1.35)
            if not clear(x, z, r, 2.2):
                continue
            self.shrub(x, z, r, rng)
            placed.append((x, z, r))
            n += 1
        self.cover_counts = (n_hay, n)

    # where co-op's level 2 has two cows shove the water trough through the tall grass (coop.L2_TROUGH, and as far as it goes;
    # x0, x1, z0, z1). It stands on what's there: any grass taller than its sides came up through the water in it
    TROUGH_RUN = (-17.7, -13.8, -67.35, -64.85)

    def tall_grass(self, x0, x1, z0, z1, density=2.5, height=1.25, name="grass"):
        a, b, c, d = self.TROUGH_RUN
        n = int((x1 - x0) * (z1 - z0) * density)
        mb = self.mb("blades")
        for _ in range(n):
            x = random.uniform(x0, x1)
            z = random.uniform(z0, z1)
            g = random.uniform(0.85, 1.1)
            for _k in range(6):
                h = height * random.uniform(0.6, 1.15)
                bx, bz = x + random.uniform(-0.25, 0.25), z + random.uniform(-0.25, 0.25)
                wd, yaw, lean = random.uniform(0.07, 0.12), random.uniform(0, 360), random.uniform(0.05, 0.3)
                tx, tz = bx + math.sin(math.radians(yaw)) * lean * h, bz + math.cos(math.radians(yaw)) * lean * h
                if (a < bx < b and c < bz < d) or (a < tx < b and c < tz < d):
                    h = min(h, 0.5)
                mb.blade((bx, 0, bz), h, wd, yaw=yaw, lean=lean,
                         col_bottom=(0.16 * g, 0.28 * g, 0.1 * g, 1),
                         col_top=(0.52 * g, 0.68 * g, 0.3 * g, 1))
        self.phys.add_zone("hide", x0, x1, z0, z1, data={"kind": name})

    # footprints (x0, x1, z0, z1) that have a floor and a roof: no grass or flowers growing through them
    ROOFED = [HOUSE, (49.7, 62.3, 25.7, 30.3), BARN, COWSHED, SHED, PROC, COOP_HUT, (39.2, 40.8, 32.1, 33.9)]

    def _under_roof(self, x, z, pad=0.35):
        return any(a - pad <= x <= b + pad and c - pad <= z <= d + pad for (a, b, c, d) in self.ROOFED)

    def grass_tufts(self, x0, x1, z0, z1, n):
        mb = self.mb("blades")
        for _ in range(n):
            x = random.uniform(x0, x1)
            z = random.uniform(z0, z1)
            if in_pond(x, z, 1):
                continue
            g = random.uniform(0.85, 1.12)
            skip = self._under_roof(x, z) or ground.worn(x, z) > 0.45
            for _k in range(5):
                # draw the numbers even for a skipped tuft, so everything seeded after this stays put
                h = random.uniform(0.18, 0.42)
                base = (x + random.uniform(-0.12, 0.12), 0, z + random.uniform(-0.12, 0.12))
                wd, yaw, lean = random.uniform(0.05, 0.08), random.uniform(0, 360), random.uniform(0.1, 0.45)
                if not skip:
                    mb.blade(base, h, wd, yaw=yaw, lean=lean,
                             col_bottom=(0.22 * g, 0.36 * g, 0.12 * g, 1), col_top=(0.55 * g, 0.74 * g, 0.3 * g, 1))

    def flowers(self, x0, x1, z0, z1, n, y=0.0, bed=False):
        mb = self.mb("blades")
        for _ in range(n):
            x = random.uniform(x0, x1)
            z = random.uniform(z0, z1)
            col = random.choice([(1, 0.35, 0.4, 1), (1, 0.85, 0.25, 1), (0.97, 0.97, 1, 1), (0.72, 0.5, 0.95, 1)])
            h = random.uniform(0.28, 0.42)
            yaw = random.uniform(0, 180)
            if self._under_roof(x, z) or (not bed and ground.worn(x, z) > 0.45):
                for _k in range(5):
                    random.uniform(-10, 10)     # keep the seeded sequence identical
                continue
            mb.blade((x, y, z), h, 0.025, yaw=yaw, lean=0.05,
                     col_bottom=(0.25, 0.42, 0.18, 1), col_top=(0.35, 0.6, 0.25, 1), top_width=0.6)
            for k in range(5):
                a = k / 5 * 360 + random.uniform(-10, 10)
                ar = math.radians(a)
                px, pz = x + math.sin(ar) * 0.045, z + math.cos(ar) * 0.045
                mb.box((px, y + h, pz), (0.05, 0.012, 0.075), color=col, rot=(0, a, 0))
            mb.box((x, y + h + 0.008, z), (0.035, 0.014, 0.035), color=(1, 0.8, 0.2, 1))

    def elec_fence(self, x0, z0, x1, z1, skip=(), sag=None):
        """Electric fence along an axis-aligned line; skip: list of (a,b) running-coordinate gaps (no wire).
        sag: an (a, b) span between two posts where the wires are left for set_moohole_wire to hang."""
        along_x = abs(z1 - z0) < 1e-6
        a0, a1 = (min(x0, x1), max(x0, x1)) if along_x else (min(z0, z1), max(z0, z1))
        n = max(1, int((a1 - a0) / 4))
        post_positions = [a0 + (a1 - a0) * i / n for i in range(n + 1)]
        for (ga, gb) in skip:       # (none in the gap: one stood in the middle of the pasture gate, and the cows walked through it)
            post_positions = [a for a in post_positions if not ga < a < gb] + [ga, gb]
        if sag:
            post_positions = [a for a in post_positions if not sag[0] < a < sag[1]] + list(sag)
        for a in post_positions:
            px, pz = (a, z0) if along_x else (x0, a)
            self.mb("wood_dark").box((px, 0.68, pz), (0.14, 1.36, 0.14), uv_density=1.0)
            for hy in (0.45, 0.8, 1.15):
                self.mb("white").box((px, hy, pz), (0.18, 0.06, 0.18), color=(1, 0.85, 0.2, 1))
        cur = a0
        segs = []
        for (ga, gb) in sorted(skip):
            segs.append((cur, ga))
            cur = gb
        segs.append((cur, a1))
        for (sa, sb) in segs:
            if sb - sa < 0.05:
                continue
            for hy in (0.45, 0.8, 1.15):
                runs = [(sa, sb)]
                if sag and sa <= sag[0] and sag[1] <= sb:
                    runs = [(sa, sag[0]), (sag[1], sb)]
                for (ra, rb) in runs:
                    mid = (ra + rb) / 2
                    if along_x:
                        self.mb("white").box((mid, hy, z0), (rb - ra, 0.025, 0.025), color=(0.75, 0.75, 0.8, 1))
                    else:
                        self.mb("white").box((x0, hy, mid), (0.025, 0.025, rb - ra), color=(0.75, 0.75, 0.8, 1))

    def set_moohole_wire(self, top=None, at=None):
        """The wires at the moo-hole. The bottom one sags between its posts, or (top = height of whatever's propping it) is
        lifted into a tent over the prop. In co-op level 2 all three of them are gone from between the posts: Chuck's twisted
        them round the ends of his hay feeder, at x = at (top = "rack"), and once that's been shoved off they trail in the
        grass ("down")."""
        if self.moohole_wire is not None:
            destroy(self.moohole_wire)
        x = PASTURE[1]
        a, b = self.moohole_span
        c, half = (a + b) / 2, (b - a) / 2
        if top is None:
            pts = [(a + (b - a) * k / 8, 0.45 - 0.27 * (1 - ((a + (b - a) * k / 8 - c) / half) ** 2)) for k in range(9)]
        elif top in ("rack", "down"):
            self._loose_wires(x, a, b, None if top == "down" else at)
            return
        else:
            pts = [(a, 0.45), (c - 0.5, top - 0.06), (c - 0.12, top), (c + 0.12, top), (c + 0.5, top - 0.06), (b, 0.45)]
        mb = MeshBuilder()
        for hy in (0.8, 1.15):
            mb.box((x, hy, c), (0.025, 0.025, b - a), color=(0.75, 0.75, 0.8, 1))
        for (za, ya), (zb, yb) in zip(pts, pts[1:]):
            L = math.hypot(zb - za, yb - ya)
            ang = -math.degrees(math.atan2(yb - ya, zb - za))
            mb.box((x, (ya + yb) / 2, (za + zb) / 2), (0.025, 0.025, L + 0.012), color=(0.75, 0.75, 0.8, 1),
                   rot=(ang, 0, 0))
        self.moohole_wire = Entity(model=mb.build(), texture=tex("white"), shader=FARM_SHADER)

    def _loose_wires(self, x, a, b, at):
        """The three wires off each of the gap's posts, to the near end of the feeder at x = at; or, with that gone, down in the
        grass the way it went."""
        mb = MeshBuilder()
        c = (a + b) / 2
        for z, way in ((a, 1), (b, -1)):
            for k, hy in enumerate((0.45, 0.8, 1.15)):
                if at is not None:
                    pts = [(x, hy, z), (at, hy, c - way * FEEDER_END)]
                else:
                    out = 0.35 + 0.3 * k
                    pts = [(x, hy, z), (x + out * 0.35, hy * 0.45, z + way * 0.12), (x + out, 0.05, z + way * 0.22),
                           (x + out + 0.7, 0.03, z + way * (0.3 + 0.12 * k)), (x + out + 1.3, 0.035, z + way * (0.15 + 0.2 * k))]
                for p, q in zip(pts, pts[1:]):
                    strut(mb, p, q, 0.025, (0.75, 0.75, 0.8, 1))
        self.moohole_wire = Entity(model=mb.build(), texture=tex("white"), shader=FARM_SHADER)

    def wood_fence(self, x0, z0, x1, z1, h=1.6, collide=True):
        along_x = abs(z1 - z0) < 1e-6
        a0, a1 = (min(x0, x1), max(x0, x1)) if along_x else (min(z0, z1), max(z0, z1))
        n = max(1, int((a1 - a0) / 3))
        for i in range(n + 1):
            a = a0 + (a1 - a0) * i / n
            px, pz = (a, z0) if along_x else (x0, a)
            self.mb("fence_wood").box((px, h / 2, pz), (0.2, h, 0.2), uv_density=1)
        mid = (a0 + a1) / 2
        for hy in (0.45, 0.95, h - 0.15):
            if along_x:
                self.mb("fence_wood").box((mid, hy, z0), (a1 - a0, 0.16, 0.08), uv_density=0.5)
            else:
                self.mb("fence_wood").box((x0, hy, mid), (0.08, 0.16, a1 - a0), uv_density=0.5)
        if collide:
            if along_x:
                return self.phys.add_box(a0, a1, z0 - 0.2, z0 + 0.2, 0, h + 0.4, sight=False)
            return self.phys.add_box(x0 - 0.2, x0 + 0.2, a0, a1, 0, h + 0.4, sight=False)

    def door_case(self, along, face, a, b, y0, height, w=0.16):
        """White boards on the wall round a doorway from a to b: along "x" it's in a wall running along x, at z = face."""
        col, mb = (0.95, 0.95, 0.92, 1), MeshBuilder()       # (its own thing: the doors go in after the walls are put away)
        for u, y, run, tall in ((a - w / 2, y0 + height / 2, w, height), (b + w / 2, y0 + height / 2, w, height),
                                ((a + b) / 2, y0 + height + w / 2, b - a + 2 * w + 0.06, w)):
            mb.box((u, y, face) if along == "x" else (face, y, u), (run, tall, 0.05) if along == "x" else (0.05, tall, run), color=col)
        Entity(model=mb.build(), texture=tex("white"), shader=FARM_SHADER)

    def lamp(self, key, pos, radius=10.0, col=(1.0, 0.82, 0.55), intensity=1.2, on=True, bulb=True, hang_to=None,
             arm_to=None, shade=False):
        """A bare bulb. hang_to: height of the beam/ceiling its cord runs up to. arm_to: (x, z) of a wall it's
        bracketed to instead (a short drop, then an arm straight to the wall; axis-aligned). shade: a glass
        ceiling bowl instead of a bulb on a cord."""
        e = None
        if bulb:
            mb = MeshBuilder()
            dark = (0.1, 0.1, 0.1, 1)
            if shade:
                # a frosted glass bowl on a short brass stem from a ceiling rose (hang_to is the ceiling)
                top = (hang_to if hang_to is not None else pos[1] + 0.3) - pos[1]
                mb.sphere((0, 0, 0), 0.24, color=(1, 0.95, 0.8, 1), segs=14, rings=8, scale=(1, 0.42, 1))
                mb.cylinder((0, 0.08, 0), 0.02, max(0.02, top - 0.11), color=(0.7, 0.55, 0.3, 1), segs=6)
                mb.cylinder((0, top - 0.035, 0), 0.11, 0.035, color=(0.7, 0.55, 0.3, 1), segs=12)
            elif arm_to is not None:
                mb.sphere((0, 0, 0), 0.13, color=(1, 0.95, 0.7, 1), segs=16, rings=10)
                ax, az = arm_to[0] - pos[0], arm_to[1] - pos[2]
                mb.cylinder((0, 0.1, 0), 0.02, 0.2, color=dark, segs=4)
                mb.box((ax / 2, 0.3, az / 2), (max(abs(ax), 0.05), 0.05, max(abs(az), 0.05)), color=dark)
            else:
                mb.sphere((0, 0, 0), 0.13, color=(1, 0.95, 0.7, 1), segs=16, rings=10)
                mb.cylinder((0, 0.1, 0), 0.05, 0.09, color=dark, segs=10, radius_top=0.035)
                cord = (hang_to - pos[1] - 0.1) if hang_to is not None else 0.6
                mb.cylinder((0, 0.1, 0), 0.02, max(0.05, cord), color=dark, segs=4)
            e = Entity(model=mb.build(), texture=tex("white"), shader=FARM_SHADER, position=pos)
            self.entities.append(e)
        self.lamps[key] = dict(pos=pos, radius=radius, col=col, intensity=intensity, on=False, ent=e)
        self.set_lamp(key, on)

    def set_lamp(self, key, on=True):
        L = self.lamps.get(key)
        if not L:
            return
        L["on"] = on
        if on:
            self.g.env.set_lamp(key, L["pos"], L["radius"], L["col"], L["intensity"])
        else:
            self.g.env.set_lamp(key, None)
        if L["ent"] is not None:
            L["ent"].set_shader_input("u_emissive", 1.6 if on else 0.0)

    def add_item(self, key, model, pos, rot=0.0, scale=1.0, bob=False, spin=False, glow=0.0):
        if key in self.items:
            self.items[key].remove()
        it = WorldItem(self, key, model, pos, rot, scale, bob, spin, glow)
        self.items[key] = it
        return it

    def remove_item(self, key):
        it = self.items.pop(key, None)
        if it:
            it.remove()

    # batches that share a texture but need their own draw settings
    BATCH_TEX = {"blades": "white"}
    # see-through batches: blended, not written to the depth buffer, kept out of the sun's shadow map
    BATCH_ALPHA = {"window_bars"}
    BATCH_SWAY = {"blades": 0.07, "leaves": 0.012}

    # A batch with more than TILE_SPLIT triangles is cut into TILE m squares of the farm, one mesh each. One mesh
    # for the whole farm can't be culled, so every bush and fence post was drawn every frame, behind you or not,
    # twice with shadows. Big tiles and only for the big batches, so the number of draw calls stays small (each
    # one costs time on a Mac).
    TILE, TILE_SPLIT = 48.0, 6000

    def finalize(self):
        for texname, mb in self.batches.items():
            parts = mb.split_tiles(self.TILE) if mb.tris() > self.TILE_SPLIT else {None: mb}
            for part in parts.values():
                m = part.build()
                if m is None:
                    continue
                e = Entity(model=m, texture=tex(self.BATCH_TEX.get(texname, texname)), shader=FARM_SHADER)
                if texname in self.BATCH_SWAY:
                    e.set_shader_input("u_sway", self.BATCH_SWAY[texname])
                if texname in self.BATCH_ALPHA:
                    e.setTransparency(TransparencyAttrib.M_alpha)
                    e.setDepthWrite(False)
                    e.setTwoSided(True)
                    no_shadow(e)
                self.entities.append(e)
        self.batches.clear()

    # ------------------------------------------------------------------
    # build
    # ------------------------------------------------------------------
    def build(self):
        self.shrubs = []
        self.build_ground()
        self.build_pasture()
        self.build_cowshed()
        self.build_shed()
        self.build_barn()
        self.build_coop()
        self.build_house()
        self.build_processing()
        self.build_gate_and_boundary()
        self.build_yard_props()
        self.build_scenery()
        self.build_zones()
        self.build_cover()
        self.finalize()
        self.build_dynamic()
        self.build_nav()
        self.set_indoor_boxes()

    def indoor_boxes(self):
        """Each building's inside, just in from the walls' inner faces (their outer faces stay out) and up to the
        middle of the roof sheets (their undersides in, their tops out): (x0, x1, z0, z1, floor, eave, rise, kind,
        break_d, break_h). See Environment.set_indoor_boxes."""
        out = []
        # kind: 0 flat, 1 ridge along x, 3 lean-to rising to the west; the barn's gambrel breaks 3.4 m in from the
        # walls (of 12 to the ridge), 3.6 m up
        for (x0, x1, z0, z1), t, y0, eave, rise, kind, brk in (
                (BARN, 0.3, 0.0, 7.1, 5.2, 1, ((12 - 3.4) / 12, 3.6)),
                (COWSHED, 0.25, 0.0, 4.2 + 0.2, 2.5, 1, (0, 0)),
                (SHED, 0.2, 0.0, 3.0 + 0.07, (SHED[1] - SHED[0]) * math.tan(math.radians(3.0)), 3, (0, 0)),
                (COOP_HUT, 0.15, 0.0, 2.2 + 0.15, 1.1, 1, (0, 0)),
                (HOUSE, 0.25, HOUSE_Y, HOUSE_Y + 3.07, 0.0, 0, (0, 0)),     # up to just into the ceiling
                (PROC, 0.4, 0.0, 6.0 + 0.05, 0.0, 0, (0, 0))):                # the flat slab's underside is at 5.95
            k = t / 2 - 0.02
            out.append((x0 + k, x1 - k, z0 + k, z1 - k, y0 - 0.5, eave, rise, kind) + tuple(brk))
        return out

    def set_indoor_boxes(self):
        env = getattr(self.g, "env", None)
        if env is not None and hasattr(env, "set_indoor_boxes"):
            env.set_indoor_boxes(self.indoor_boxes())

    def build_ground(self):
        def col(x, y, z):
            k = 0.92 + 0.08 * math.sin(x * 0.07) * math.cos(z * 0.05)
            if y > 3:
                k *= 0.95
            # some of it's lush, some of it's dry
            dry = 0.5 + 0.5 * math.sin(x * 0.11 + 2.0 * math.sin(z * 0.047)) * math.cos(z * 0.083 + math.sin(x * 0.061))
            return (k * (0.86 + 0.24 * dry), k * (1.0 + 0.02 * dry), k * (0.9 - 0.14 * dry), 1)
        # one sheet: the drive, the yard, the mud and the paths are painted on it by its shader (ground.py)
        mesh = MeshBuilder().heightfield(-TERRAIN, -TERRAIN, TERRAIN, TERRAIN, terrain_h, res=TERRAIN_RES,
                                         color_fn=col, uv_density=0.22).build()
        self.ground = Entity(model=mesh, texture=ground.smooth("grass"), shader=GROUND_SHADER)
        self.ground.set_shader_input("u_wear", ground.smooth("ground_wear", wrap=False))
        self.ground.set_shader_input("u_dirt", ground.smooth("dirt"))
        no_shadow(self.ground)          # (flat, with a low sun: all it shaded was itself, in stripes)
        self.entities.append(self.ground)
        # short grass along the edges of the bare ground (its own dice, so nothing else on the farm moves)
        rng = random.Random(4747)
        mb = self.mb("blades")
        for x, z, tall in ground.tufts(self, rng, 5200):
            g = rng.uniform(0.85, 1.1)
            for _ in range(4):
                mb.blade((x + rng.uniform(-0.13, 0.13), 0, z + rng.uniform(-0.13, 0.13)), tall * rng.uniform(0.7, 1.3),
                         rng.uniform(0.035, 0.06), yaw=rng.uniform(0, 360), lean=rng.uniform(0.1, 0.6),
                         col_bottom=(0.24 * g, 0.4 * g, 0.13 * g, 1), col_top=(0.5 * g, 0.7 * g, 0.27 * g, 1))

    def build_pasture(self):
        x0, x1, z0, z1 = PASTURE
        gx, gz0, gz1 = GATE_PASTURE
        mx, mz0, mz1 = MOOHOLE
        # electric fence: south, west, north, east (with gate gap)
        self.elec_fence(x0, z0, x1, z0)
        self.elec_fence(x0, z0, x0, z1)
        # north: the cowshed's back wall is the fence where they meet (short wired runs close the ends)
        sx0, sx1, _, sz1 = COWSHED
        self.elec_fence(x0, z1, x1, z1, skip=[(sx0, sx1)])
        self.elec_fence(sx0, sz1, sx0, z1)
        self.elec_fence(sx1, sz1, sx1, z1)
        mc = (mz0 + mz1) / 2
        self.moohole_span = (mc - 2.1, mc + 2.1)
        self.elec_fence(x1, z0, x1, z1, skip=[(gz0, gz1)], sag=self.moohole_span)
        self.moohole_wire = None
        self.set_moohole_wire(None)
        H = 1.5
        self.phys.add_box(x0, x1, z0 - 0.15, z0 + 0.15, 0, H, sight=False, tag="fence")
        self.phys.add_box(x0 - 0.15, x0 + 0.15, z0, z1, 0, H, sight=False, tag="fence")
        self.phys.add_box(x0, sx0, z1 - 0.15, z1 + 0.15, 0, H, sight=False, tag="fence")
        self.phys.add_box(sx1, x1, z1 - 0.15, z1 + 0.15, 0, H, sight=False, tag="fence")
        for sx in (sx0, sx1):
            self.phys.add_box(sx - 0.15, sx + 0.15, sz1, z1 + 0.15, 0, H, sight=False, tag="fence")
        self.phys.add_box(x1 - 0.15, x1 + 0.15, z0, mz0, 0, H, sight=False, tag="fence")
        self.colliders["moohole"] = self.phys.add_box(x1 - 0.15, x1 + 0.15, mz0, mz1, 0, H, sight=False, tag="fence")
        self.phys.add_box(x1 - 0.15, x1 + 0.15, mz1, gz0, 0, H, sight=False, tag="fence")
        self.phys.add_box(x1 - 0.15, x1 + 0.15, gz1, z1, 0, H, sight=False, tag="fence")
        for (fx, fz) in [(x0 + 10, z0), (x1, -10), (-72, z1), (x0, -40)]:
            self.add_ia(f"fence_{fx}_{fz}", (fx, 0.8, fz), 0.6, "Electric fence", text_key="fence")
        # sagging wire at the moo-hole (the story decides if it's usable)
        self.add_ia("moohole", (mx, 0.5, (mz0 + mz1) / 2), 0.8, "Sagging wire", prompt="Examine")
        # oak
        ox, oz = OAK
        self.mb("bark").cylinder((ox, 0, oz), 1.0, 6.0, segs=10, radius_top=0.7, uv_density=0.7)
        for (bx, by, bz, rx, rz, L) in [(0.5, 4.5, 0, 0, -50, 3.5), (-0.5, 4.8, 0.3, 0, 45, 3.2),
                                        (0, 5.0, 0.6, -45, 0, 3.0), (0, 4.4, -0.6, 50, 0, 3.2)]:
            self.mb("bark").cylinder((ox + bx, by, oz + bz), 0.3, L, segs=6, rot=(rx, 0, rz), radius_top=0.15, uv_density=0.7)
        for (lx, ly, lz, r) in [(0, 9.0, 0, 4.6), (3.2, 7.8, 1.0, 3.2), (-3.0, 8.0, -1.0, 3.3), (0.8, 7.6, -3.1, 3.0),
                                (-1.0, 7.9, 3.0, 3.0), (0, 11.0, 0.5, 3.0)]:
            self.mb("leaves").sphere((ox + lx, ly, oz + lz), r, segs=10, rings=7, uv_density=0.35)
        self.phys.add_circle(ox, oz, 1.1, 0, 6)
        self.add_ia("oak", (ox, 1.6, oz), 1.2, "The Old Oak")
        # hollow in the oak with carving
        # pond
        cx, cz, rx, rz = POND
        self.pond = Entity(model=MeshBuilder().disk((cx, 0.06, cz), rx, rz, segs=40, uv_density=0.15).build(),
                           texture=tex("water"), shader=FARM_SHADER)
        self.pond.set_shader_input("u_water", 1.0)
        self.entities.append(self.pond)
        for _ in range(9):
            a = random.uniform(0, 6.28)
            rr = random.uniform(0.2, 0.8)
            self.mb("white").cylinder((cx + math.sin(a) * rx * rr, 0.07, cz + math.cos(a) * rz * rr), 0.45, 0.02,
                                      segs=10, color=(0.3, 0.6, 0.25, 1))
        for _ in range(26):
            a = random.uniform(0, 6.28)
            px, pz = cx + math.sin(a) * (rx + 0.3), cz + math.cos(a) * (rz + 0.3)
            h = random.uniform(1.0, 1.6)
            cattail(self.mb("white"), px, pz, h)
        self.add_ia("pond", (cx, 0.3, cz), 3.0, "The pond", text_key=None, reach=4.0).text = [
            "The pond. There's a frog in there somewhere.",
            "You can see yourself in the water, a bit wobbly."]
        # trough
        tx, tz = -30, -22
        # a real one, with an inside: four sides, a rail round the top, and the water a hand's breadth down. (It was a solid
        # block with its water under the lid)
        for sx in (-1, 1):
            self.mb("wood").box((tx + sx * 0.51, 0.35, tz), (0.08, 0.7, 3.4), uv_density=0.7)
            self.mb("wood_dark").box((tx + sx * 0.52, 0.71, tz), (0.13, 0.06, 3.46), uv_density=0.7)
            self.mb("wood").box((tx, 0.35, tz + sx * 1.66), (0.96, 0.7, 0.08), uv_density=0.7)
            self.mb("wood_dark").box((tx, 0.71, tz + sx * 1.67), (0.94, 0.06, 0.13), uv_density=0.7)
            for zz in (-1.1, 0.0, 1.1):         # battens down the sides
                self.mb("wood_dark").box((tx + sx * 0.565, 0.34, tz + zz), (0.05, 0.68, 0.12), uv_density=0.7)
        self.phys.add_box(tx - 0.55, tx + 0.55, tz - 1.7, tz + 1.7, 0, 0.7)
        tw = Entity(model=MeshBuilder().box((tx, TROUGH_WATER - 0.025, tz), (0.96, 0.05, 3.26), uv_density=0.3, faces=[4]).build(),
                    texture=tex("water"), shader=FARM_SHADER)
        tw.set_shader_input("u_water", 0.6)
        self.entities.append(tw)
        self.add_ia("trough", (tx, 0.8, tz), 1.2, "Trough")
        self.spawns["trough"] = (tx + 1.6, 0, tz)
        # salt lick
        self.box("wood_dark", (-34, 0.4, -48), (0.2, 0.8, 0.2), collide=True)
        self.mb("white").box((-34, 0.95, -48), (0.5, 0.35, 0.5), color=(0.95, 0.85, 0.85, 1))
        self.add_ia("saltlick", (-34, 1.0, -48), 0.6, "Salt lick")
        # mooriarty's hideout: U of hay bales
        for (hx, hz, r, y) in [(-74, -24, 90, 0), (-74, -31, 90, 0), (-70.5, -21.5, 0, 0), (-70.5, -33.5, 0, 0),
                               (-74, -24, 90, 0.9), (-76.3, -27.5, 0, 0)]:
            self.hay_bale(hx, y, hz, r)
        self.add_ia("hideout_bales", (-73, 1.0, -27.5), 1.2, "Hay bales", text_key=None).text = [
            "Epicowrus' 'office'. A sign scratched into the hay: 'NO REFUNDS'."]
        # Cardboard Chuck
        scx, scz = -28, -66
        self.box("wood_dark", (scx, 0.345, scz), (0.08, 0.69, 0.08))
        # facing the pasture (he had his back to it), on top of his stake, so he can spin on it (Life)
        self.props["scarecrow"] = self.sign_board("poster_employee", (scx, 1.4, scz), (1.0, 1.4), rot_y=180,
                                                  wood="white", color=(0.66, 0.5, 0.32, 1))
        self.add_ia("scarecrow", (scx, 1.4, scz), 0.7, "Cardboard Chuck")
        # rock piles
        for i, (rx_, rz_) in enumerate([(-27, -27), (-40, -44), (-14, -31), (8, -13), (40, 22), (31, -31), (-8, 18)]):
            for k in range(6):
                self.mb("white").sphere((rx_ + random.uniform(-0.4, 0.4), 0.06, rz_ + random.uniform(-0.4, 0.4)),
                                        random.uniform(0.1, 0.16), color=(0.55, 0.54, 0.5, 1), segs=6, rings=4,
                                        scale=(1.2, 0.7, 1))
            self.add_ia(f"rockpile_{i}", (rx_, 0.2, rz_), 0.6, "Rocks", text_key="rockpile", prompt="Take a rock")
        # tall grass hiding spots
        self.tall_grass(-25, -20, -52, -44)
        self.tall_grass(-60, -55, -73, -68)
        self.grass_tufts(x0 + 1, x1 - 1, z0 + 1, z1 - 14, 260)
        self.flowers(-70, -30, -70, -15, 60)

    def build_cowshed(self):
        x0, x1, z0, z1 = COWSHED
        H = 4.2
        inside = ((x0 + x1) / 2, (z0 + z1) / 2)
        # the back (north) wall is the pasture's edge here; behind stall 5 a patch of old boards has gone soft
        # (only co-op's night level kicks it out: CowshedBoards)
        bx0, bx1 = COWSHED_BOARDS
        self.wall_gaps(x0, z1, x1, z1, H, [(bx0, bx1, 2.2)], 0.25, "barn_red", tex_in="wood_dark", inside=inside)
        self.wall(x0, z0, x0, z1, H, 0.25, "barn_red", tex_in="wood_dark", inside=inside)
        self.wall(x1, z0, x1, z1, H, 0.25, "barn_red", tex_in="wood_dark", inside=inside)
        self.cowshed_boards = []
        for k in range(4):
            w = (bx1 - bx0) / 4
            mb = MeshBuilder()
            # each board hinges at its foot on the outside face, so kicked out it falls flat into the yard
            # a touch wider than its share, every other one proud of its neighbours, so no daylight between them
            mb.box((0, 1.1, 0.012 * (k % 2)), (w + 0.03, 2.2, 0.1), color=(0.62 - k % 2 * 0.06, 0.4, 0.33, 1),
                   uv_density=0.6, rot=(0, 0, (k - 1.5) * 0.8))
            mb.box((0, 0.55, 0.06), (w - 0.06, 0.12, 0.03), color=(0.42, 0.3, 0.22, 1), uv_density=0.6)
            e = Entity(model=mb.build(), texture=tex("wood"), shader=FARM_SHADER,
                       position=(bx0 + w * (k + 0.5), 0, z1 + 0.06))
            # (its back: dark, like the wall it's in)
            mb = MeshBuilder()
            mb.box((0, 1.1, -0.185), (w + 0.03, 2.2, 0.05 + 0.012 * (k % 2)), color=(0.86 - k % 2 * 0.1, 0.84, 0.84, 1), uv_density=0.6,
                   rot=(0, 0, (k - 1.5) * 0.8))
            Entity(parent=e, model=mb.build(), texture=tex("wood_dark"), shader=FARM_SHADER)
            self.cowshed_boards.append(e)
        self.colliders["cowshed_back"] = self.phys.add_box(bx0, bx1, z1 - 0.13, z1 + 0.13, 0, 2.2)
        self.wall_gaps(x0, z0, x1, z0, H, [(-58, -46, 3.4)], 0.25, "barn_red", tex_in="wood_dark", inside=inside)
        # corrugated tin, white trim on the ends and eaves, a ridge cap: the old roof was two bare sheets with
        # their raw edges showing and loud orange rust blotches all over
        self.gable_roof(x0 - 0.2, x1 + 0.2, z0 - 0.2, z1 + 0.2, H, 2.6, "metal_rust", along="x", end_tex="barn_red",
                        trim="white", trim_color=(0.9, 0.88, 0.82, 1), cap="metal", cap_color=(0.8, 0.8, 0.82, 1),
                        end_in="wood_dark", inner=(x0 + 0.125, x1 - 0.125, z0 + 0.125, z1 - 0.125))
        self.mb("hay").ground(x0 + 0.1, z0 + 0.1, x1 - 0.1, z1 - 0.1, y=0.025, uv_density=0.35)
        # in front of the doors' faces, and low enough to clear the edge of the roof: any higher and the trim cuts the
        # tops off the letters, seen from the pasture. (So its foot hangs a hand's width over the open doorway. The board
        # along the eave comes down to 3.91.)
        self.sign_board("sign_cowshed", (-52, 3.51, z0 - 0.15), (2.4, 0.74), wood="wood_dark")
        # stalls along the back wall
        for i in range(9):
            sx = x0 + 3 * i
            if 0 < i < 9:
                self.box("wood", (sx, 0.6, z1 - 2.0), (0.15, 1.2, 4.0), collide=True)
        for i in range(8):
            cx = x0 + 1.5 + 3 * i
            self.mb("hay").box((cx, 0.12, z1 - 2.3), (2.4, 0.25, 3.0), uv_density=0.8)
            if cx != -43.5:
                self.add_ia(f"bed_{i}", (cx, 0.4, z1 - 2.3), 0.9, "Hay bed", text_key="hay_bed")
        # stall 47 is the last one (x -45..-42)
        self.sign_board("sign_47", (-42.0, 1.5, -1.0), (0.6, 0.6), rot_y=-90, both=True)
        self.add_ia("bed47", (-43.5, 0.4, 0.7), 1.0, "Your bed (stall 47)", text_key="stall_sign")
        self.spawns["bed47"] = (-43.5, 0.0, -1.2, 180)
        self.spawns["cowshed_front"] = (-52, 0, -16, 180)
        # tie beams across at wall-top height; the bulb hangs from the middle one
        for bx in (-60, -52, -44):
            self.mb("wood_dark").box((bx, H - 0.15, (z0 + z1) / 2), (0.25, 0.25, z1 - z0))
        self.lamp("cowshed", (-52, 3.7, -5), radius=13, intensity=1.1, on=False, hang_to=H - 0.27)
        self.add_ia("cowshed_bulb", (-52, 3.7, -5), 0.4, "Light bulb", text_key="lamp", reach=4.0)

    def build_shed(self):
        x0, x1, z0, z1 = SHED
        H = 3.0
        inside = ((x0 + x1) / 2, (z0 + z1) / 2)
        self.wall(x0, z0, x1, z0, H, 0.2, "wood", tex_in="wood_dark", inside=inside)
        self.wall(x0, z1, x1, z1, H, 0.2, "wood", tex_in="wood_dark", inside=inside)
        # east wall with door gap z -22.8..-21.2
        self.wall_gaps(x1, z0, x1, z1, H, [(-22.8, -21.2, 2.3)], 0.2, "wood", tex_in="wood_dark", inside=inside)
        # west (back) wall with the loose board gap z -23..-21.4 (board is dynamic)
        self.wall_gaps(x0, z0, x0, z1, H, [(-23.0, -21.4, 2.0)], 0.2, "wood", tex_in="wood_dark", inside=inside)
        # a lean-to roof, high at the back (west) wall. It used to be a flat sheet tipped 3 degrees and laid on
        # level walls, which left a wedge of daylight up to 20 cm tall along both long walls. Now the long walls
        # step up under it as triangles and the back wall is raised to meet it, so the sheet sits on wood all round.
        a = math.radians(3.0)
        tn = math.tan(a)
        rise = (x1 - x0) * tn
        cx_r = (x0 + x1) / 2
        under_c = H + (x1 - cx_r) * tn          # the sheet's underside over the middle of the shed
        self.mb("metal_rust").box((cx_r + 0.07 * math.sin(a), under_c + 0.07 * math.cos(a), (z0 + z1) / 2),
                                  (x1 - x0 + 1.0, 0.14, z1 - z0 + 1.0), rot=(0, 0, -3), uv_density=0.4)
        for zz, out in ((z0, -1), (z1, 1)):
            for face, tx in ((out, "wood"), (-out, "wood_dark")):
                zf = zz + face * 0.1
                self.mb(tx).poly([(x1 + 0.1, H, zf), (x0 - 0.1, H, zf), (x0 - 0.1, H + rise + 0.1 * tn, zf)],
                                 uv_density=0.5)
        # the raised strip of back wall under the high side: boards outside, the inside's dark boards in (it was
        # light boards right through, a pale band along the top of the dark back wall inside)
        self.mb("wood").box((x0 - 0.05, H + rise / 2, (z0 + z1) / 2), (0.1, rise, z1 - z0 + 0.2), uv_density=0.5)
        self.mb("wood_dark").box((x0 + 0.05, H + rise / 2, (z0 + z1) / 2), (0.1, rise, z1 - z0 - 0.2), uv_density=0.5)
        self.mb("floorboards").ground(x0 + 0.1, z0 + 0.1, x1 - 0.1, z1 - 0.1, y=0.03, uv_density=0.5)
        # generator
        gx, gz = -10.4, -24.6
        generator(self.mb("white"), gx, gz)
        self.phys.add_box_c(gx, gz, 1.4, 1.0, 0, 1.2)
        # (near enough to the fuse box that you see all of it when you're at the fuses)
        self.sign("sign_voltage", (-9.92, 1.93, z0 + 0.12), (0.96, 0.6), rot_y=180)
        self.add_ia("generator", (gx, 0.9, gz), 0.8, "Generator")
        # the fuse box on the wall beside it: three fuses, three of Chuck's labels, one note
        fz = z0 + 0.14
        self.mb("white").box((-8.7, 1.42, fz), (1.32, 0.8, 0.08), color=(0.42, 0.44, 0.46, 1))
        im.wire(self.mb("white"), im.curve([(-9.35, 1.2, fz), (-9.9, 1.2, fz), (-10.15, 1.12, fz + 0.03), (-10.2, 0.7, fz + 0.2), (-10.2, 0.45, gz - 0.2)], 4), 0.024,
                (0.1, 0.1, 0.1, 1), segs=7)
        self.fuses = []
        for i, (fx_, label) in enumerate([(-9.15, "label_fence"), (-8.7, "label_house"), (-8.25, "label_shed")]):
            self.mb("white").box((fx_, 1.33, fz + 0.06), (0.2, 0.3, 0.05), color=(0.15, 0.15, 0.16, 1))
            fm = MeshBuilder()
            # the body between the brass caps (the caps start where the body does, so their end discs were flush)
            fm.cylinder((0, -0.105, 0), 0.05, 0.21, color=(0.92, 0.9, 0.84, 1), segs=10)
            for cy in (-0.11, 0.09):
                fm.cylinder((0, cy, 0), 0.055, 0.025, color=(0.72, 0.6, 0.35, 1), segs=10)
            self.fuses.append(Entity(model=fm.build(), texture=tex("white"), shader=FARM_SHADER,
                                     position=(fx_, 1.34, fz + 0.11)))
            # labels above the fuses, so the prompt under the crosshair doesn't cover them
            self.sign(label, (fx_, 1.65, fz + 0.045), (0.4, 0.12), rot_y=180)
            self.add_ia(f"fuse_{i}", (fx_, 1.3, fz + 0.12), 0.14, f"Fuse marked {('FENCE', 'HOUSE', 'SHED LIGHT')[i]}",
                        reach=2.4)
        self.sign("sticky_fuses", (-7.78, 1.55, fz + 0.045), (0.34, 0.34), rot_y=180)
        self.add_ia("fuse_box", (-8.7, 1.75, fz + 0.06), 0.25, "Fuse box", reach=2.6)
        self.add_ia("fuse_note", (-7.78, 1.55, fz + 0.06), 0.17, "Sticky note", prompt="Read the note", reach=2.4)
        # cable from the generator, out through the back wall, along the ground and up a fence post
        # to the wires (fence line x = -18, wires at 0.45 / 0.8 / 1.15)
        cable = (0.1, 0.1, 0.1, 1)
        cz = gz - 0.2
        # through the wall and out to the drop outside (its cut end sat flush with the wall's outer face)
        im.wire(self.mb("white"), im.curve([(x0 - 0.15, 0.9, cz), (x0 + 0.2, 0.9, cz), (x0 + 0.5, 0.78, cz), (gx - 0.62, 0.5, cz + 0.05), (gx - 0.3, 0.4, cz + 0.1)], 4),
                0.026, cable, segs=7)
        self.mb("white").box((x0 - 0.13, 0.49, cz), (0.05, 0.86, 0.05), color=cable)
        fx = -17.905                    # east face of a fence post
        self.mb("white").box(((x0 - 0.13 + fx) / 2, 0.05, cz), ((x0 - 0.13) - fx + 0.05, 0.05, 0.05), color=cable)
        self.mb("wood_dark").box((-18, 0.68, cz), (0.14, 1.36, 0.14), uv_density=1.0)
        for hy in (0.45, 0.8, 1.15):
            self.mb("white").box((-18, hy, cz), (0.18, 0.06, 0.18), color=(1, 0.85, 0.2, 1))
        self.mb("white").box((fx, 0.6, cz), (0.05, 1.12, 0.05), color=cable)
        # workbench along north wall
        self.box("wood", (-8.5, 0.9, z1 - 0.55), (5.0, 0.1, 0.9), collide=False)
        for lx in (-10.8, -6.2):
            self.box("wood", (lx, 0.45, z1 - 0.55), (0.1, 0.9, 0.8))
        self.phys.add_box(-11, -6, z1 - 1.0, z1 - 0.1, 0, 1.0)
        self.add_ia("workbench", (-8.5, 1.0, z1 - 0.6), 1.0, "Workbench")
        # toolbox (combination lock)
        toolbox(self.mb("white"), -9.3, 0.95, z1 - 0.55)
        self.add_ia("toolbox", (-9.3, 1.15, z1 - 0.55), 0.45, "Toolbox", text_key=None).text = [
            "A red toolbox with a three-digit combination lock."]
        self.sign("sticky_combo", (-8.2, 1.45, z1 - 0.12), (0.4, 0.4), rot_y=0)
        self.add_ia("sticky_combo", (-8.2, 1.45, z1 - 0.15), 0.3, "Sticky note", text_key=None).text = [
            "The sticky note says: 'TOOLBOX COMBO = my PERFECT bowling score!!! (don't forget)'."]
        # shelf with trophy
        self.box("wood", (-5.3, 1.8, z1 - 0.3), (1.2, 0.06, 0.4))
        trophy(self.mb("white"), -5.3, 1.83, z1 - 0.3)
        self.sign("trophy_plaque", (-5.3, 1.84, z1 - 0.52), (0.32, 0.16), rot_y=0)
        self.add_ia("trophy", (-5.3, 2.0, z1 - 0.3), 0.35, "Bowling trophy")
        # poster
        self.sign("poster_employee", (-6.5, 1.6, z0 + 0.12), (0.7, 1.0), rot_y=180)
        self.add_ia("poster", (-6.5, 1.6, z0 + 0.15), 0.5, "Poster")
        # shelves on south wall
        self.box("wood", (-6.4, 1.0, z0 + 0.35), (2.2, 0.06, 0.5))
        # a tall metal cabinet in the corner: what's on top of it is out of a cow's reach, from the floor
        cx_, cy_, cz_ = RADIO_SPOT
        self.box("white", (cx_, 1.0, cz_), (0.85, 2.0, 0.85), color=(0.45, 0.48, 0.5, 1), collide=True)
        for s in (-1, 1):                       # two doors, with slots at the top, and a handle
            self.mb("white").box((cx_ + s * 0.205, 1.0, cz_ + 0.43), (0.385, 1.88, 0.03), color=(0.4, 0.43, 0.45, 1))
            for k in range(4):
                self.mb("white").box((cx_ + s * 0.205, 1.62 + k * 0.05, cz_ + 0.446), (0.2, 0.014, 0.01), color=(0.2, 0.21, 0.22, 1))
        self.mb("white").box((cx_ + 0.05, 1.05, cz_ + 0.47), (0.03, 0.2, 0.035), color=(0.72, 0.74, 0.76, 1))
        self.add_ia("cabinet", (cx_, 1.2, cz_ + 0.3), 0.5, "Tall cabinet", text_key=None).text = [
            "A tall metal cabinet. Chuck keeps something on top of it, where you can't "
            "reach."]
        self.lamp("shed", (-8, 2.7, -22), radius=7, intensity=1.0, on=True, hang_to=3.0)
        self.spawns["shed_in"] = (-7.5, 0, -22, 90)
        self.spawns["shed_back"] = (-14.5, 0, -22.2, 90)

    def build_barn(self):
        x0, x1, z0, z1 = BARN
        H = 7.0
        inside = ((x0 + x1) / 2, (z0 + z1) / 2)
        # windows to keep an eye out for Chuck: north (in a stall) looks up the drive; east, either side of the
        # silo (which stands right outside, z 4.5..11.5): at cow height south of it over the yard, the coop and
        # the plant, and up in the hayloft gable north of it, toward the house
        self.wall_gaps(x0, z1, x1, z1, H, [(19.2, 20.8, 2.0, 1.0)], 0.3, "barn_red", tex_in="wood_dark",
                       inside=inside)
        self.wall_gaps(x1, z0, x1, z1, H, [(-9.2, -7.6, 2.0, 1.0), (12.0, 13.6, LOFT_Y + 2.0, LOFT_Y + 0.9)], 0.3,
                       "barn_red", tex_in="wood_dark", inside=inside)
        self.wall_gaps(x0, z0, x1, z0, H, [(18, 26, 5.0)], 0.3, "barn_red", tex_in="wood_dark", inside=inside)
        # west wall: the side door, and a window just south of it to check the yard before you step out
        self.wall_gaps(x0, z0, x0, z1, H, [(-0.4, 1.8, 2.4), (-3.9, -2.3, 2.0, 1.0)], 0.3, "barn_red",
                       tex_in="wood_dark", inside=inside)
        # white trim X on the big doors' header
        self.mb("white").box((22, 5.3, z0 - 0.2), (8.6, 0.25, 0.1), color=(0.95, 0.95, 0.92, 1))
        # gambrel roof
        cz = (z0 + z1) / 2
        half = (z1 - z0) / 2
        pts = [(z0, H), (z0 + 3.4, H + 3.6), (cz, H + 5.2), (z1 - 3.4, H + 3.6), (z1, H)]
        for i in range(4):
            (za, ya), (zb, yb) = pts[i], pts[i + 1]
            L = math.hypot(zb - za, yb - ya)
            ang = math.degrees(math.atan2(yb - ya, zb - za))
            self.mb("shingles").box(((x0 + x1) / 2, (ya + yb) / 2 + 0.1, (za + zb) / 2), (x1 - x0 + 1.2, 0.2, L + 0.3),
                                    rot=(-ang, 0, 0), uv_density=0.4)
        # the gable ends: red boards outside; inside, the walls' own brown boards carried on up to the roof (the
        # same world-space mapping, so the boards run on from the wall below without a seam). They were red inside
        # once, then shingled, which read as a roof standing on end.
        for xx, s in ((x0, 1), (x1, -1)):
            def gable(x):
                return [(x, H, z0), (x, H, z1), (x, H + 3.6, z1 - 3.4), (x, H + 5.2, cz), (x, H + 3.6, z0 + 3.4)]
            self.wall_poly("barn_red", gable(xx), (-s, 0), uv=0.5)
            # on the wall's inner face (it's 0.3 thick), with its top edge tucked into the roof's underside
            inn = gable(xx + s * 0.15)
            inn = [(p[0], p[1] + (0.1 if p[1] > H else 0.0), p[2]) for p in inn]
            self.wall_poly("wood_dark", inn, (s, 0), uv=0.5)
        self.mb("dirt").ground(x0 + 0.2, z0 + 0.2, x1 - 0.2, z1 - 0.2, y=0.03, uv_density=0.3)
        # hayloft floor
        self.mb("floorboards").box(((x0 + x1) / 2, LOFT_Y - 0.15, (4 + z1) / 2), (x1 - x0 - 0.3, 0.3, z1 - 4),
                                   uv_density=0.5)
        self.phys.add_floor(x0, x1, 4, z1, LOFT_Y, surface="hay")
        for px in (16, 18.6, 25.4, 28):
            # up to the loft floor's underside: they used to run up through it, their dark tops flush with the
            # boards (two textures in one plane, flickering), half of each square showing on the loft floor
            self.box("wood_dark", (px, (LOFT_Y - 0.3) / 2, 4.1), (0.3, LOFT_Y - 0.3, 0.3))
            self.phys.add_box_c(px, 4.1, 0.3, 0.3, 0, LOFT_Y)
        # railing along the loft edge (gap at the ramp top). The stretch over the tractor (x 19-25) is
        # Chuck's repair job, held with baling twine: headbutt it and it gives (see DayScripts._loft_rail)
        for ra, rb in ((x0, 19.0), (25.0, 29.3)):
            self.box("wood", ((ra + rb) / 2, LOFT_Y + 0.9, 4.1), (rb - ra, 0.1, 0.1))
            self.phys.add_box(ra, rb, 3.95, 4.25, LOFT_Y - 0.1, LOFT_Y + 1.2, sight=False)
        for px in [11, 13, 15, 17, 26, 28]:
            self.box("wood", (px, LOFT_Y + 0.45, 4.1), (0.08, 0.9, 0.08))
        rm = MeshBuilder()
        rm.box((0, 0.9, 0), (6.0, 0.1, 0.1), color=(0.85, 0.78, 0.66, 1), rot=(0, 0, 1.5))
        # (a little deeper than the posts it's nailed across: at the same 8 cm their faces were flush and flickered)
        rm.box((0, 0.5, 0), (6.0, 0.08, 0.095), color=(0.8, 0.72, 0.6, 1), rot=(0, 0, -1))
        for k, px in enumerate((-2.2, -0.8, 0.6, 2.0)):
            rm.box((px, 0.45, 0), (0.08, 0.9, 0.08), color=(0.85, 0.78, 0.66, 1), rot=(0, 0, (-4, 3, -2, 5)[k]))
        for px in (-1.5, 1.3):
            rm.box((px, 0.9, 0), (0.14, 0.16, 0.14), color=(0.92, 0.85, 0.45, 1))
        self.loft_rail = Entity(model=rm.build(), texture=tex("wood"), shader=FARM_SHADER, position=(22, LOFT_Y, 4.1))
        self.colliders["loft_rail"] = self.phys.add_box(19.0, 25.0, 3.95, 4.25, LOFT_Y - 0.1, LOFT_Y + 1.2, sight=False)
        self.add_ia("loft_rail", (22, LOFT_Y + 0.6, 4.1), 1.2, "Railing", text_key=None).text = [
            "This bit of railing's rotten, and Chuck's tied it up with baling twine. The tractor's right "
            "below it."]
        # ramp up the east side
        rx0, rx1, rz0, rz1 = 29.5, 33.4, -6.0, 4.0
        L = math.hypot(rz1 - rz0, LOFT_Y)
        ang = math.degrees(math.atan2(LOFT_Y, rz1 - rz0))
        self.mb("floorboards").box(((rx0 + rx1) / 2, LOFT_Y / 2 - 0.1, (rz0 + rz1) / 2), (rx1 - rx0, 0.2, L),
                                   rot=(-ang, 0, 0), uv_density=0.5)
        self.phys.add_floor(rx0, rx1, rz0, rz1, 0.0, LOFT_Y, axis="z", surface="wood")
        # keep things from walking underneath the ramp. Each blocker's top sits below the ramp surface
        # one body-radius before it starts, so someone walking up the slope never bumps into it.
        for k in range(1, 4):
            za = rz0 + (rz1 - rz0) * k / 4
            zb = rz0 + (rz1 - rz0) * (k + 1) / 4
            top = LOFT_Y * (za - 0.9 - rz0) / (rz1 - rz0) - 0.1
            self.phys.add_box(rx0 + 0.05, rx1 - 0.05, za, zb, 0, top, sight=False)
        self.mb("wood_dark").box((rx0, LOFT_Y / 2, (rz0 + rz1) / 2), (0.12, 0.12, L), rot=(-ang, 0, 0))
        # rafters
        for rzz in (6.0, 10.0):
            self.mb("wood_dark").box(((x0 + x1) / 2, 6.3, rzz), (x1 - x0, 0.25, 0.25))
        # loft hay
        # (against the north wall, not into it: the wall's inside face is at z 13.85)
        for (hx, hz, r, y) in [(12, 12.5, 90, LOFT_Y), (12, 12.5, 90, LOFT_Y + 0.9), (14.5, 12.65, 0, LOFT_Y),
                               (26, 12.65, 0, LOFT_Y), (24, 12.65, 0, LOFT_Y), (25, 12.65, 0, LOFT_Y + 0.9),
                               (28.4, 12.65, 0, LOFT_Y)]:
            self.hay_bale(hx, y, hz, r)
        # loose piles: domes resting on the loft floor (a whole sphere poked through the barn ceiling)
        self.mb("hay").sphere((17, LOFT_Y - 0.02, 10.5), 1.6, segs=12, rings=4, scale=(1.4, 0.7, 1.2), uv_density=0.8,
                               dome=True)
        self.mb("hay").sphere((19, LOFT_Y - 0.02, 12.5), 1.4, segs=12, rings=4, scale=(1.3, 0.6, 1.0), uv_density=0.8,
                               dome=True)
        self.phys.add_zone("hide", 15, 21, 9, 13.5, y0=LOFT_Y - 0.5, data={"kind": "hay"})
        self.add_ia("loft_hay", (17, LOFT_Y + 0.7, 10.5), 1.2, "Hay pile")
        self.spawns["loft_hide"] = (14.8, LOFT_Y, 10.8, 200)
        # ground floor props: workbench, stalls under the loft
        self.box("wood", (11.2, 0.9, 8), (1.0, 0.1, 4.0), collide=False)
        self.phys.add_box(10.2, 11.8, 6, 10, 0, 1.0)
        for i, sx_ in enumerate((17, 23)):
            self.box("wood", (sx_, 0.6, 9), (0.15, 1.2, 9.5), collide=True)
        self.hay_bale(14, 0, 11.5, 90)
        self.hay_bale(31.5, 0, 11.5, 0)
        self.hay_bale(31.5, 0.9, 11.5, 0)
        # a tie beam over the main floor for the big lamp; the loft lamp hangs from the rafter at z = 10
        self.mb("wood_dark").box(((x0 + x1) / 2, 6.3, 0.0), (x1 - x0, 0.25, 0.25))
        self.lamp("barn", (22, 5.5, 0), radius=14, intensity=0.9, on=False, hang_to=6.18)
        self.lamp("loft", (17.5, 5.6, 10), radius=9, intensity=0.8, on=False, hang_to=6.18)
        self.spawns["barn_in"] = (22, 0, -6, 0)
        self.spawns["ramp_top"] = (31.4, LOFT_Y, 5.2, 270)

    def build_coop(self):
        x0, x1, z0, z1 = COOP_HUT
        H = 2.2
        inside = ((x0 + x1) / 2, (z0 + z1) / 2)
        self.wall(x0, z0, x1, z0, H, 0.15, "wood", inside=inside)
        self.wall(x0, z1, x1, z1, H, 0.15, "wood", inside=inside)
        self.wall(x1, z0, x1, z1, H, 0.15, "wood", inside=inside)
        a, b = -30.2 + COOP_DZ, -28.8 + COOP_DZ         # the hens' hatch, at the top of their ramp, with a door on it
        self.wall_gaps(x0, z0, x0, z1, H, [(a, b, HEN_SILL + 1.05)], 0.15, "wood", inside=inside)
        self.wall(x0, a, x0, b, HEN_SILL, 0.15, "wood", inside=inside)
        for y_, z_, tall, run in ((HEN_SILL + 0.52, a - 0.06, 1.2, 0.13), (HEN_SILL + 0.52, b + 0.06, 1.2, 0.13),
                                  (HEN_SILL + 1.12, (a + b) / 2, 0.14, 1.66)):
            self.mb("white").box((x0 - 0.1, y_, z_), (0.05, tall, run), color=(0.95, 0.95, 0.92, 1))
        self.doors["hen_door"] = Door(self, "hen_door", (x0 - 0.06, a), b - a, along="z", sign=1, height=1.03, thick=0.07,
                                      y0=HEN_SILL, texture="wood_dark", open_angle=-118, trim=-1)
        self.add_ia("hen_door", (x0 - 0.15, HEN_SILL + 0.55, (a + b) / 2), 0.6, "Hen house", text_key=None, reach=3.0).text = [
            "The hens' front door. It's only on a latch, but the hens have never worked that out."]
        # what you see in there with it open: the floor's up level with the hatch, and it's all straw and two nests
        self.mb("hay").box(((x0 + x1) / 2, HEN_SILL / 2, (z0 + z1) / 2), (x1 - x0 - 0.2, HEN_SILL, z1 - z0 - 0.2), uv_density=0.7)
        for nx, nz in ((x0 + 1.9, a - 0.2), (x0 + 2.3, b + 0.3)):
            self.mb("hay").cylinder((nx, HEN_SILL, nz), 0.42, 0.16, segs=12, radius_top=0.34, uv_density=1.0)
            for ex, ez in ((0.1, 0.05), (-0.09, 0.1), (0.0, -0.12)):
                self.mb("white").sphere((nx + ex, HEN_SILL + 0.19, nz + ez), 0.07, segs=8, rings=6, scale=(0.85, 1.1, 0.85),
                                        color=(0.96, 0.9, 0.8, 1))
        self.gable_roof(x0 - 0.2, x1 + 0.2, z0 - 0.2, z1 + 0.2, H, 1.2, "shingles", along="x", end_tex="wood",
                        end_in="wood", inner=(x0 + 0.075, x1 - 0.075, z0 + 0.075, z1 - 0.075))
        self.mb("wood").box((x0 - 0.92, HEN_SILL / 2 - 0.05, -29.5 + COOP_DZ), (1.8, 0.07, 1.1), rot=(0, 0, 14))
        for k in range(5):          # slats, for hens' feet
            u = -0.7 + k * 0.34
            self.mb("wood_dark").box((x0 - 0.92 + u * 0.97, HEN_SILL / 2 + u * 0.242, -29.5 + COOP_DZ), (0.05, 0.05, 1.14),
                                     rot=(0, 0, 14))
        # run fence (wood posts + translucent chicken wire)
        rx0, rx1, rz0, rz1 = COOP_RUN
        self.wood_fence(rx0, rz0, rx1, rz0, h=1.4)
        self.wood_fence(rx0, rz1, rx1, rz1, h=1.4)
        self.wood_fence(rx1, rz0, rx1, rz1, h=1.4)
        self.wood_fence(rx0, rz0, rx0, -36.2 + COOP_DZ, h=1.4)
        self.wood_fence(rx0, -33.8 + COOP_DZ, rx0, rz1, h=1.4)
        # chicken wire, all the way round. (It was one flat see-through grey sheet: Ethan, "is the grey slate on the coop
        # intended?")
        wire = MeshBuilder()
        for (a, b, c, d) in [(rx0, rz0, rx1, rz0), (rx0, rz1, rx1, rz1), (rx1, rz0, rx1, rz1), (rx0, rz0, rx0, -36.2 + COOP_DZ),
                             (rx0, -33.8 + COOP_DZ, rx0, rz1)]:
            run = (c - a) + (d - b)
            wire.quad(((a + c) / 2, 0.68, (b + d) / 2), (run, 1.32), rot=(0, 0 if b == d else 90, 0),
                      uv_rect=(0, 0, run / WIRE_TILE, 1.32 / WIRE_TILE), double=True)
        we = Entity(model=wire.build(), texture=tex("chicken_wire"), shader=FARM_SHADER)
        we.setTransparency(TransparencyAttrib.MAlpha)
        no_shadow(we)
        self.entities.append(we)
        cx, cz = coop_at(41, -29.5)
        self.add_ia("coop", (cx, 1.2, cz), 1.5, "Chicken coop")
        gx_, gz_ = coop_at(32, -35)
        self.spawns["coop_gate_out"] = (gx_, 0, gz_, 90)

    # ------------------------------------------------------------------
    # furniture helpers (the farmhouse)
    # ------------------------------------------------------------------
    @staticmethod
    def _xf(x, z, facing, lx, lz):
        """A piece of furniture's own frame -> world. Its front is local -z; `facing` is where the front points
        ("s" = -z, "n" = +z, "e" = +x, "w" = -x)."""
        if facing == "s":
            return x + lx, z + lz
        if facing == "n":
            return x - lx, z - lz
        if facing == "e":
            return x - lz, z + lx
        return x + lz, z - lx

    def _fbox(self, tex_name, x, z, y0, facing, lx, ly, lz, sx, sy, sz, color=C_WHITE, uv=0.8):
        """Box in furniture space: (lx, lz) its centre, ly its bottom, (sx, sy, sz) its size."""
        wx, wz = self._xf(x, z, facing, lx, lz)
        if facing in ("e", "w"):
            sx, sz = sz, sx
        self.mb(tex_name).box((wx, y0 + ly + sy / 2, wz), (sx, sy, sz), color=color, uv_density=uv)

    def _fcyl(self, tex_name, x, z, y0, facing, lx, ly, lz, r, h, color=C_WHITE, rt=None, segs=10):
        wx, wz = self._xf(x, z, facing, lx, lz)
        self.mb(tex_name).cylinder((wx, y0 + ly, wz), r, h, color=color, segs=segs, radius_top=rt)

    FACE_ROT = {"s": 0, "n": 180, "w": 90, "e": -90}
    FACE_N = {"s": (0, -1), "n": (0, 1), "w": (-1, 0), "e": (1, 0)}

    def _picture(self, pos, size, facing, canvas="painting_barn", frame=(0.3, 0.2, 0.12, 1), color=None):
        """A framed picture hung flat on a wall, looking out along `facing`."""
        x, y, z = pos
        w, h = size
        nx, nz = self.FACE_N[facing]
        fs = (w + 0.1, h + 0.1, 0.04) if nz else (0.04, h + 0.1, w + 0.1)
        self.mb("white").box((x, y, z), fs, color=frame)
        if color is not None:
            cs = (w, h, 0.01) if nz else (0.01, h, w)
            self.mb("white").box((x + nx * 0.02, y, z + nz * 0.02), cs, color=color)
        else:
            self.sign(canvas, (x + nx * 0.025, y, z + nz * 0.025), (w, h), rot_y=self.FACE_ROT[facing])

    def _curtains(self, wx, wz, nx, nz, y, col, rod=(0.3, 0.22, 0.14, 1)):
        """A rod and two gathered panels either side of a window, on the inside wall face.
        (nx, nz) is the wall's outward normal, so the room is at -normal."""
        ix, iz = wx - nx * 0.2, wz - nz * 0.2
        along_x = nz != 0
        rs = (2.3, 0.04, 0.04) if along_x else (0.04, 0.04, 2.3)
        self.mb("white").box((ix, y + 2.35, iz), rs, color=rod)
        for s in (-1, 1):
            px, pz = (ix + s * 1.0, iz) if along_x else (ix, iz + s * 1.0)
            ps = (0.36, 1.85, 0.07) if along_x else (0.07, 1.85, 0.36)
            self.mb("white").box((px, y + 1.4, pz), ps, color=col)
            # a few folds catch the light
            for k in (-1, 1):
                fx, fz = (px + k * 0.1, pz - nz * 0.03) if along_x else (px - nx * 0.03, pz + k * 0.1)
                # 2 cm short of the panel at each end (the same height, their tops and bottoms were flush)
                fsz = (0.05, 1.81, 0.04) if along_x else (0.04, 1.81, 0.05)
                self.mb("white").box((fx, y + 1.4, fz), fsz, color=tuple(c * 0.85 for c in col[:3]) + (1,))

    def _baseboard(self, a0, a1, at, along, gaps=(), y=0.0, col=(0.38, 0.26, 0.17, 1)):
        """Skirting along a wall face: from a0 to a1 on the running axis, `at` on the other, skipping gaps."""
        cur = a0
        for ga, gb in sorted(gaps) + [(a1, a1)]:
            if ga - cur > 0.05:
                mid = (cur + ga) / 2
                if along == "x":
                    self.mb("white").box((mid, y + 0.06, at), (ga - cur, 0.12, 0.025), color=col)
                else:
                    self.mb("white").box((at, y + 0.06, mid), (0.025, 0.12, ga - cur), color=col)
            cur = max(cur, gb)

    def _chair(self, x, z, y, facing, wood="wood"):
        """Kitchen chair: seat, four legs, two back posts and three slats."""
        f = self._fbox
        f(wood, x, z, y, facing, 0, 0.44, 0, 0.46, 0.05, 0.44)
        for lx in (-0.19, 0.19):
            for lz in (-0.18, 0.18):
                f(wood, x, z, y, facing, lx, 0, lz, 0.045, 0.44, 0.045)
        for lx in (-0.19, 0.19):
            f(wood, x, z, y, facing, lx, 0.49, 0.2, 0.05, 0.52, 0.05)
        for k in range(3):
            f(wood, x, z, y, facing, 0, 0.56 + k * 0.15, 0.2, 0.34, 0.06, 0.03)

    def build_house(self):
        x0, x1, z0, z1 = HOUSE
        y = HOUSE_Y
        H = 3.0
        inside = ((x0 + x1) / 2, (z0 + z1) / 2)
        # foundation + floor
        self.box("stone", ((x0 + x1) / 2, y / 2, (z0 + z1) / 2), (x1 - x0 + 0.3, y, z1 - z0 + 0.3))
        # floors: boards in the living room, hall and den, warm tiles in the kitchen, carpet in the bedroom
        self.mb("floorboards").ground(x0, z0, KX, 40, y=y + 0.01, uv_density=0.5)
        self.mb("tiles_kitchen").ground(KX, z0, x1, 40, y=y + 0.01, uv_density=0.45)
        self.mb("floorboards").ground(x0, 40, x1, 42, y=y + 0.01, uv_density=0.5)
        self.mb("floorboards").ground(x0, 42, 52, z1, y=y + 0.01, uv_density=0.5)
        self.mb("carpet_house").ground(52, 42, 62, z1, y=y + 0.01, uv_density=0.5)
        self.mb("tiles_bath").ground(62, 42, x1, z1, y=y + 0.01, uv_density=0.9)
        self.phys.add_floor(x0, x1, z0, z1, y, surface="wood")
        # every room has its own walls: one run of exterior wall per room, and interior walls with a
        # different finish on each face
        LIV, KIT, HALL, OFF, BED, BATH = ("wall_living", "wall_kitchen", "wall_living", "wall_office",
                                          "wall_bedroom", "wall_bath")
        T = 0.25
        # real window openings (see-through both ways, so Chuck can look out and you can look in), 1.4 x 1.1 m
        # centred 1.6 m up: (centre, sill 1.05, top 2.15). The glass and trim are added further down.

        def win(c):
            return (c - 0.7, c + 0.7, 2.15, 1.05)
        self.wall_gaps(x0, z0, KX, z0, H, [(55.2, 56.8, 2.3), win(47), win(52)], T, "siding", y0=y, tex_in=LIV,
                       inside=inside, frame=False)
        self.wall_gaps(KX, z0, x1, z0, H, [win(61), win(65)], T, "siding", y0=y, tex_in=KIT, inside=inside,
                       frame=False)
        self.wall_gaps(x0, z1, 52, z1, H, [win(48)], T, "siding", y0=y, tex_in=OFF, inside=inside, frame=False)
        self.wall_gaps(52, z1, 62, z1, H, [win(55.6)], T, "siding", y0=y, tex_in=BED, inside=inside, frame=False)
        self.wall_gaps(62, z1, x1, z1, H, [win(65)], T, "siding", y0=y, tex_in=BATH, inside=inside, frame=False)
        self.wall(x0, z0, x0, 40, H, T, "siding", y0=y, tex_in=LIV, inside=inside)
        self.wall(x0, 40, x0, 42, H, T, "siding", y0=y, tex_in=HALL, inside=inside)
        self.wall_gaps(x0, 42, x0, z1, H, [win(45)], T, "siding", y0=y, tex_in=OFF, inside=inside, frame=False)
        self.wall_gaps(x1, z0, x1, 40, H, [win(35)], T, "siding", y0=y, tex_in=KIT, inside=inside, frame=False)
        self.wall_gaps(x1, 40, x1, 42, H, [(40.2, 41.8, 2.3)], T, "siding", y0=y, tex_in=HALL, inside=inside)
        self.wall(x1, 42, x1, z1, H, T, "siding", y0=y, tex_in=BATH, inside=inside)
        # interior walls (texname: the face away from `inside`; tex_in: the face toward it)
        self.wall_gaps(KX, z0, KX, 40, H, [(33.9, 35.9, 2.3)], 0.15, LIV, y0=y, tex_in=KIT, inside=(60, 35))
        self.wall_gaps(x0, 40, KX, 40, H, [(47.9, 49.9, 2.3)], 0.15, LIV, y0=y, tex_in=HALL, inside=(50, 41))
        self.wall_gaps(KX, 40, x1, 40, H, [(61.9, 63.9, 2.3)], 0.15, KIT, y0=y, tex_in=HALL, inside=(60, 41))
        self.wall_gaps(x0, 42, 52, 42, H, [(46.9, 48.9, 2.3)], 0.15, HALL, y0=y, tex_in=OFF, inside=(48, 45))
        self.wall_gaps(52, 42, 62, 42, H, [(55.9, 57.9, 2.3)], 0.15, HALL, y0=y, tex_in=BED, inside=(57, 45))
        self.wall_gaps(62, 42, x1, 42, H, [(63.9, 65.9, 2.3)], 0.15, HALL, y0=y, tex_in=BATH, inside=(65, 45))
        self.wall(52, 42, 52, z1, H, 0.15, OFF, y0=y, tex_in=BED, inside=(57, 45))
        self.wall(62, 42, 62, z1, H, 0.15, BED, y0=y, tex_in=BATH, inside=(65, 45))
        # skirting boards (dark wood; painted white in the kitchen)
        ei, ii = T / 2 + 0.013, 0.075 + 0.013          # exterior / interior wall inner faces
        bb = self._baseboard
        bb(x0, KX, z0 + ei, "x", [(55.2, 56.8)], y)
        bb(x0, KX, 40 - ii, "x", [(47.9, 49.9)], y)
        bb(z0, 40, x0 + ei, "z", (), y)
        bb(z0, 40, KX - ii, "z", [(33.9, 35.9)], y)
        kcol = (0.9, 0.88, 0.82, 1)
        bb(KX, x1, z0 + ei, "x", (), y, kcol)
        bb(KX, x1, 40 - ii, "x", [(61.9, 63.9)], y, kcol)
        bb(z0, 40, KX + ii, "z", [(33.9, 35.9)], y, kcol)
        bb(x0, x1, 40 + ii, "x", [(47.9, 49.9), (61.9, 63.9)], y)
        bb(x0, x1, 42 - ii, "x", [(46.9, 48.9), (55.9, 57.9), (63.9, 65.9)], y)
        bb(40, 42, x0 + ei, "z", (), y)
        bb(x0, 52, 42 + ii, "x", [(46.9, 48.9)], y)
        bb(x0, 52, z1 - ei, "x", (), y)
        bb(42, z1, x0 + ei, "z", (), y)
        bb(42, z1, 52 - ii, "z", (), y)
        bb(52, 62, 42 + ii, "x", [(55.9, 57.9)], y)
        bb(52, 62, z1 - ei, "x", (), y)
        bb(42, z1, 52 + ii, "z", (), y)
        bb(42, z1, 62 - ii, "z", (), y)
        # bathroom: tiles to just under the window sill, with a capping rail
        wt, cap = 0.97, (0.92, 0.94, 0.93, 1)
        for (a, b, at, along) in ((62 + ii, x1 - ei, 42 + ii, "x"), (62 + ii, x1 - ei, z1 - ei, "x"),
                                  (42 + ii, z1 - ei, 62 + ii, "z"), (42 + ii, z1 - ei, x1 - ei, "z")):
            gaps = [(63.9, 65.9)] if at == 42 + ii else []
            cur = a
            for ga, gb in gaps + [(b, b)]:
                if ga - cur > 0.05:
                    m, L = (cur + ga) / 2, ga - cur
                    if along == "x":
                        s_ = 1 if at < 45 else -1
                        self.mb("tiles_bath").box((m, y + wt / 2, at + s_ * 0.01), (L, wt, 0.02), uv_density=0.9,
                                                  uv_mode="world")
                        self.mb("white").box((m, y + wt, at + s_ * 0.025), (L, 0.04, 0.05), color=cap)
                    else:
                        s_ = 1 if at < 65 else -1
                        self.mb("tiles_bath").box((at + s_ * 0.01, y + wt / 2, m), (0.02, wt, L), uv_density=0.9,
                                                  uv_mode="world")
                        self.mb("white").box((at + s_ * 0.025, y + wt, m), (0.05, 0.04, L), color=cap)
                cur = max(cur, gb)
        # ceiling (seen from inside) + roof
        self.mb("white").box(((x0 + x1) / 2, y + H + 0.05, (z0 + z1) / 2), (x1 - x0, 0.1, z1 - z0), color=(0.93, 0.9, 0.85, 1))
        self.gable_roof(x0 - 0.3, x1 + 0.3, z0 - 0.3, z1 + 0.3, y + H + 0.1, 2.8, "shingles", along="x", end_tex="siding")
        # windows (frames + glass that glows at night)
        glass = MeshBuilder()
        # (x, z, yaw of the outward-facing quad, outward normal)
        wins = [(47, z0, 0, (0, -1)), (52, z0, 0, (0, -1)), (61, z0, 0, (0, -1)), (65, z0, 0, (0, -1)),
                (48, z1, 180, (0, 1)), (55.6, z1, 180, (0, 1)), (65, z1, 180, (0, 1)),
                (x0, 45, 90, (-1, 0)), (x1, 35, -90, (1, 0))]
        # curtains by room (the bathroom has none; the kitchen window over the sink gets a valance)
        curtain = {(47, z0): (0.6, 0.2, 0.17, 1), (52, z0): (0.6, 0.2, 0.17, 1),
                   (61, z0): (0.93, 0.8, 0.42, 1), (65, z0): (0.93, 0.8, 0.42, 1),
                   (48, z1): (0.3, 0.42, 0.3, 1), (x0, 45): (0.3, 0.42, 0.3, 1),
                   (55.6, z1): (0.45, 0.52, 0.7, 1)}
        for (wx, wz, ry, (nx, nz)) in wins:
            # a white frame proud of the siding (a border and a cross bar: it used to be one solid plate, which
            # was fine for a painted-on window and covered up the real opening), glass just inside it, and
            # glass on the inside wall face
            # (No two pieces share a face: the sides stop where the top and bottom start, and the cross bar's a
            # little thinner than the upright where they cross. Overlapping same-depth pieces flickered.)
            fx, fz = wx + nx * 0.16, wz + nz * 0.16
            for (a, b, w_, h_, d_) in ((0, 0.6, 1.6, 0.1, 0.06), (0, -0.6, 1.6, 0.1, 0.06), (-0.75, 0, 0.1, 1.1, 0.06),
                                       (0.75, 0, 0.1, 1.1, 0.06), (0, 0, 1.4, 0.05, 0.05), (0, 0, 0.05, 1.1, 0.06)):
                c = (fx + (a if nz else 0), y + 1.6 + b, fz + (0 if nz else a))
                self.mb("white").box(c, (w_, h_, d_) if nz else (d_, h_, w_), color=(0.95, 0.95, 0.95, 1))
            glass.quad((wx + nx * 0.195, y + 1.6, wz + nz * 0.195), (1.4, 1.1), rot=(0, ry, 0))
            glass.quad((wx - nx * 0.135, y + 1.6, wz - nz * 0.135), (1.4, 1.1), rot=(0, ry + 180, 0))
            # inside: trim round the opening, a sill, and a cross bar splitting the panes
            ix, iz = wx - nx * 0.14, wz - nz * 0.14
            trim = (0.96, 0.95, 0.92, 1)
            for (a, b, w_, h_, d_) in ((0, 0.6, 1.6, 0.08, 0.03), (0, -0.6, 1.6, 0.08, 0.03), (-0.76, 0, 0.08, 1.12, 0.03),
                                       (0.76, 0, 0.08, 1.12, 0.03), (0, 0, 1.4, 0.04, 0.024), (0, 0, 0.04, 1.1, 0.03)):
                c = (ix + (a if nz else 0), y + 1.6 + b, iz + (0 if nz else a))
                self.mb("white").box(c, (w_, h_, d_) if nz else (d_, h_, w_), color=trim)
            sx_, sz_ = wx - nx * 0.19, wz - nz * 0.19
            self.mb("white").box((sx_, y + 0.99, sz_), (1.7, 0.04, 0.14) if nz else (0.14, 0.04, 1.7), color=trim)
            col = curtain.get((wx, wz))
            if col is not None:
                self._curtains(wx, wz, nx, nz, y, col)
        # a gingham valance over the sink window
        self.mb("plaid").box((x1 - 0.2, y + 2.28, 35), (0.05, 0.22, 1.7), uv_density=1.6)
        # the chimney: up the outside of the west wall from the living-room fireplace, through the eaves
        self.mb("stone").box((43.5, 0.95, 35), (0.75, 1.9, 1.8), uv_density=0.8)
        self.mb("stone").box((43.5, 1.95, 35), (0.66, 0.2, 1.6), uv_density=0.8)
        self.mb("stone").box((43.55, 4.25, 35), (0.6, 4.6, 1.2), uv_density=0.8)
        self.mb("stone").box((43.55, 6.6, 35), (0.72, 0.12, 1.34), uv_density=0.8)
        self.mb("white").box((43.55, 6.67, 35), (0.36, 0.02, 0.8), color=(0.06, 0.05, 0.05, 1))
        self.phys.add_box(43.12, 43.88, 34.1, 35.9, 0, 6.66)
        # glass you can see through (the walls behind it are open now): faintly blue by day, warm when the
        # lights are on inside (see DayScripts.house_lights)
        self.house_glass = Entity(model=glass.build(), texture=tex("white"), shader=FARM_SHADER,
                                  color=(0.78, 0.9, 1.0, 0.16))
        self.house_glass.setTransparency(TransparencyAttrib.MAlpha)
        self.house_glass.setDepthWrite(False)
        no_shadow(self.house_glass)
        self.entities.append(self.house_glass)
        # porch
        px0, px1, pz0, pz1 = 50, 62, 26, 30
        # the deck stops at the foundation's edge (it ran 15 cm over it, the two tops flush: boards and stone flickering)
        dz1 = pz1 - 0.15
        self.mb("floorboards").box(((px0 + px1) / 2, y / 2, (pz0 + dz1) / 2), (px1 - px0, y, dz1 - pz0), uv_density=0.5)
        self.phys.add_floor(px0, px1, pz0, pz1, y, surface="wood")
        for ppx in (50.2, 61.8):
            self.box("white", (ppx, y + 1.195, 26.2), (0.18, 2.39, 0.18), color=(0.95, 0.95, 0.92, 1), collide=True)
        # porch roof: a shallow lean-to, high against the wall (tucked under the eaves) and low over the posts
        # (it used to tilt the wrong way and poke through into the living room)
        hi, lo, zw, zf = y + 2.85, y + 2.45, z0 - 0.13, 25.6
        ang = math.degrees(math.atan2(hi - lo, zw - zf))
        self.mb("shingles").box((56, (hi + lo) / 2 - 0.06, (zw + zf) / 2), (13, 0.12, math.hypot(zw - zf, hi - lo)),
                                rot=(-ang, 0, 0), uv_density=0.4)
        self.mb("white").box((56, lo - 0.05, zf - 0.01), (13.04, 0.14, 0.03), color=(0.95, 0.95, 0.92, 1))
        self.mb("white").box((56, lo - 0.16, 26.2), (12.0, 0.12, 0.14), color=(0.95, 0.95, 0.92, 1))
        # porch props
        mat = MeshBuilder().box((56, y + 0.02, 29.1), (1.4, 0.03, 0.7), uv_rect=(0, 0, 1, 1), faces=[4])
        self.props["doormat"] = Entity(model=mat.build(), texture=tex("welcome_mat"), shader=FARM_SHADER)
        self.add_ia("doormat", (56, y + 0.1, 29.1), 0.5, "Doormat", reach=3.0)
        # terracotta pot: tapered body, a rim, soil, leaves and petunias sitting in it
        fx, fz = 60.6, 28.6
        pot = (0.72, 0.38, 0.22, 1)
        self.mb("white").cylinder((fx, y, fz), 0.24, 0.4, color=pot, segs=14, radius_top=0.31)
        self.mb("white").cylinder((fx, y + 0.36, fz), 0.34, 0.08, color=(0.66, 0.34, 0.2, 1), segs=14)
        self.mb("white").cylinder((fx, y + 0.38, fz), 0.3, 0.04, color=(0.25, 0.17, 0.1, 1), segs=14)
        rnd = random.Random(60)
        for k in range(6):
            a = k / 6 * math.tau
            self.mb("white").sphere((fx + math.cos(a) * 0.16, y + 0.47, fz + math.sin(a) * 0.16), 0.11,
                                    color=(0.22, 0.45, 0.2, 1), segs=6, rings=4, scale=(1.2, 0.6, 1.2))
        for k in range(5):
            a = k / 5 * math.tau + 0.4
            r = 0.12 if k else 0.0
            self.mb("white").sphere((fx + math.cos(a) * r + rnd.uniform(-0.03, 0.03), y + 0.58,
                                     fz + math.sin(a) * r + rnd.uniform(-0.03, 0.03)), 0.075,
                                    color=(0.72, 0.3, 0.55, 1), segs=6, rings=4, scale=(1, 0.7, 1))
        self.phys.add_circle(fx, fz, 0.32, y, y + 0.45)
        for _ in range(10):
            random.random()     # the old pot drew these from the seeded world sequence; keep the rest in place
        self.add_ia("flowerpot", (60.6, y + 0.5, 28.6), 0.5, "Flowerpot")
        # Chuck's rocking chair, looking out over the yard
        rcx, rcz, rw = 52.5, 28.5, (0.45, 0.3, 0.18, 1)
        for sx_ in (-0.25, 0.25):
            for (dz, dy, a) in ((-0.3, 0.05, 14), (0.0, 0.02, 0), (0.3, 0.05, -14)):
                self.mb("white").box((rcx + sx_, y + dy, rcz + dz), (0.05, 0.04, 0.34), color=rw, rot=(a, 0, 0))
            for dz in (-0.2, 0.2):
                self.mb("white").box((rcx + sx_, y + 0.25, rcz + dz), (0.045, 0.42, 0.045), color=rw)
            self.mb("white").box((rcx + sx_, y + 0.85, rcz + 0.27), (0.05, 0.84, 0.05), color=rw, rot=(10, 0, 0))
            self.mb("white").box((rcx + sx_, y + 0.68, rcz - 0.02), (0.06, 0.03, 0.5), color=rw)
            self.mb("white").box((rcx + sx_, y + 0.57, rcz - 0.2), (0.035, 0.22, 0.035), color=rw)
        self.mb("white").box((rcx, y + 0.47, rcz), (0.52, 0.05, 0.46), color=rw)
        self.mb("plaid").box((rcx, y + 0.51, rcz - 0.01), (0.44, 0.04, 0.4), uv_density=1.4)
        for k in range(5):
            self.mb("white").box((rcx - 0.18 + k * 0.09, y + 0.85, rcz + 0.25), (0.035, 0.66, 0.03), color=rw,
                                 rot=(10, 0, 0))
        self.mb("white").box((rcx, y + 1.22, rcz + 0.33), (0.56, 0.08, 0.05), color=rw, rot=(10, 0, 0))
        self.phys.add_box_c(rcx, rcz, 0.6, 0.8, y, y + 1.2)
        # doghouse (RIP Biscuit)
        self.box("wood", (40, 0.6, 33), (1.3, 1.2, 1.5), collide=True)
        self.mb("shingles").box((40, 1.35, 33), (1.5, 0.1, 1.7), rot=(0, 0, 0))
        self.add_ia("doghouse", (40, 0.8, 32.2), 0.8, "Doghouse")
        # ================= living room =================
        f, fc = self._fbox, self._fcyl
        DARK = (0.12, 0.1, 0.09, 1)
        BRASS_C = (0.78, 0.62, 0.3, 1)
        # sofa (facing the TV corner): frame, three seat and three back cushions, rolled arms, feet, a plaid
        # throw over one arm and a pillow
        sx, sz = 48.0, 37.2
        f("upholstery", sx, sz, y, "s", 0, 0.12, 0.05, 3.8, 0.3, 1.0, uv=1.6)
        f("upholstery", sx, sz, y, "s", 0, 0.12, 0.45, 3.8, 0.93, 0.18, uv=1.6)
        for k in (-1, 0, 1):
            f("upholstery", sx, sz, y, "s", k * 1.2, 0.42, -0.08, 1.16, 0.16, 0.74, uv=1.6)
            f("upholstery", sx, sz, y, "s", k * 1.2, 0.58, 0.28, 1.14, 0.44, 0.22, uv=1.6)
        for s in (-1, 1):
            f("upholstery", sx, sz, y, "s", s * 1.85, 0.12, 0.0, 0.3, 0.58, 1.1, uv=1.6)
            wx, wz = self._xf(sx, sz, "s", s * 1.85, 0.0)
            self.mb("upholstery").cylinder((wx, y + 0.7, wz - 0.55), 0.16, 1.1, segs=10, rot=(90, 0, 0), uv_density=1.6)
            for lz in (-0.45, 0.45):
                f("wood_dark", sx, sz, y, "s", s * 1.8, 0, lz, 0.1, 0.12, 0.1)
        f("plaid", sx, sz, y, "s", 1.85, 0.75, 0.0, 0.34, 0.04, 0.8, uv=1.2)
        f("plaid", sx, sz, y, "s", 2.02, 0.35, 0.0, 0.04, 0.42, 0.8, uv=1.2)
        self.mb("white").box((sx - 1.5, y + 0.72, sz + 0.15), (0.42, 0.36, 0.14), color=(0.62, 0.2, 0.18, 1),
                             rot=(15, 20, 0))
        self.phys.add_box_c(sx, sz, 4.0, 1.1, y, y + 1.05)
        self.add_ia("couch", (48, y + 0.8, 37.2), 1.0, "Couch")
        # coffee table: top, legs, a shelf of magazines, a mug and the remote
        tx, tz = 48.0, 34.5
        f("wood", tx, tz, y, "s", 0, 0.42, 0, 1.6, 0.06, 0.9)
        for lx in (-0.72, 0.72):
            for lz in (-0.37, 0.37):
                f("wood", tx, tz, y, "s", lx, 0, lz, 0.07, 0.42, 0.07)
        f("wood", tx, tz, y, "s", 0, 0.1, 0, 1.46, 0.03, 0.76)
        for k, c in enumerate([(0.8, 0.25, 0.2, 1), (0.25, 0.4, 0.7, 1), (0.9, 0.85, 0.3, 1)]):
            self.mb("white").box((tx - 0.3 + k * 0.05, y + 0.14 + k * 0.012, tz), (0.3, 0.012, 0.4), color=c,
                                 rot=(0, k * 12, 0))
        self.mb("white").cylinder((tx + 0.45, y + 0.48, tz - 0.15), 0.05, 0.1, color=(0.93, 0.92, 0.88, 1), segs=10)
        self.mb("white").box((tx + 0.51, y + 0.53, tz - 0.15), (0.025, 0.06, 0.02), color=(0.93, 0.92, 0.88, 1))
        self.mb("white").box((tx - 0.3, y + 0.49, tz + 0.1), (0.18, 0.025, 0.06), color=DARK, rot=(0, 25, 0))
        self.phys.add_box_c(tx, tz, 1.6, 0.9, y, y + 0.5)
        # CRT television on a low cabinet, rabbit ears, a VCR blinking 12:00
        vx, vz = 53.8, 31.0
        f("wood_dark", vx, vz, y, "n", 0, 0.06, 0, 1.6, 0.5, 0.5)
        f("white", vx, vz, y, "n", 0, 0.0, 0, 1.5, 0.06, 0.45, color=DARK)
        for k in (-1, 1):
            f("wood", vx, vz, y, "n", k * 0.38, 0.12, -0.255, 0.7, 0.38, 0.02)
            f("white", vx, vz, y, "n", k * 0.08, 0.28, -0.27, 0.04, 0.06, 0.02, color=BRASS_C)
        f("white", vx, vz, y, "n", -0.45, 0.56, 0.02, 0.5, 0.09, 0.36, color=(0.16, 0.16, 0.17, 1))
        f("white", vx, vz, y, "n", -0.52, 0.6, -0.165, 0.12, 0.03, 0.01, color=(0.1, 0.9, 0.3, 1))
        f("wood_dark", vx, vz, y, "n", 0.2, 0.56, 0.02, 0.98, 0.74, 0.56)                 # the set: woodgrain box
        f("white", vx, vz, y, "n", 0.2, 0.6, -0.265, 0.9, 0.66, 0.04, color=(0.18, 0.17, 0.16, 1))   # bezel
        f("white", vx, vz, y, "n", 0.57, 0.66, -0.29, 0.14, 0.34, 0.01, color=(0.08, 0.08, 0.08, 1))  # grille
        for k in range(2):
            fc("white", vx, vz, y, "n", 0.57, 1.02 + k * 0.1, -0.29, 0.035, 0.03, color=(0.75, 0.73, 0.7, 1))
        wx, wz = self._xf(vx, vz, "n", 0.2, 0.02)
        for s in (-1, 1):
            self.mb("white").cylinder((wx, y + 1.3, wz), 0.008, 0.6, color=(0.7, 0.7, 0.72, 1), segs=4,
                                      rot=(0, 0, s * 28))
        self.mb("white").box((wx, y + 1.32, wz), (0.14, 0.05, 0.1), color=(0.2, 0.2, 0.2, 1))
        self.sign("tv", (wx + 0.07, y + 0.93, vz + 0.318), (0.6, 0.45), rot_y=180, emissive=0.85)
        self.phys.add_box_c(vx, vz, 1.6, 0.6, y, y + 1.3)
        self.add_ia("tv", (53.8, y + 0.95, 31.1), 0.6, "TV")
        # fireplace: a stone chimney breast to the ceiling, a dark firebox with logs, a hearth and a mantel
        # with a clock and two photos on it (the window that used to sit over it is gone)
        fz_ = 35.0
        self.mb("stone").box((44.45, y + H / 2, fz_), (0.65, H, 2.2), uv_density=0.8)
        self.mb("white").box((44.79, y + 0.45, fz_), (0.04, 0.9, 1.0), color=(0.07, 0.06, 0.05, 1))
        for k in range(3):
            self.mb("wood_dark").cylinder((44.7, y + 0.12 + k * 0.08, fz_ - 0.3 + (k % 2) * 0.1), 0.06, 0.6,
                                          segs=6, rot=(90, 0, 0))
        self.mb("stone").box((45.1, y + 0.04, fz_), (0.7, 0.08, 2.4), uv_density=1.0)
        self.mb("wood_dark").box((44.93, y + 1.3, fz_), (0.32, 0.08, 2.5))
        self.mb("white").box((44.95, y + 1.47, fz_), (0.12, 0.26, 0.22), color=(0.4, 0.26, 0.14, 1))
        self.mb("white").box((44.99, y + 1.5, fz_), (0.01, 0.14, 0.14), color=(0.95, 0.93, 0.85, 1))
        for dz, c in ((-0.8, (0.3, 0.3, 0.32, 1)), (0.75, (0.55, 0.4, 0.2, 1))):
            self.mb("white").box((44.93, y + 1.45, fz_ + dz), (0.03, 0.22, 0.17), color=c, rot=(0, 0, -8))
        self.phys.add_box(44.1, 45.0, fz_ - 1.1, fz_ + 1.1, y, y + H)
        self.add_ia("fireplace", (44.9, y + 0.8, 35), 0.8, "Fireplace")
        # the cowhide rug (a hide shape, not a rectangle)
        pts = [(50.5, y + 0.025, 33.5)]
        for k in range(17):
            a = -k / 16 * math.tau
            r = 1.0 + 0.25 * math.cos(a * 4) + 0.12 * math.sin(a * 3)
            pts.append((50.5 + math.cos(a) * r * 1.35, y + 0.025, 33.5 + math.sin(a) * r * 0.9))
        self.mb("cowhide_black").poly(pts, uv_density=0.45, double=False)
        self.add_ia("rug", (50.5, y + 0.1, 33.5), 1.0, "Rug", reach=3.0)
        # reading chair in the front corner, with a side table and a lamp
        ax_, az_ = 45.5, 31.35
        f("upholstery", ax_, az_, y, "n", 0, 0.1, 0.0, 0.85, 0.34, 0.8, uv=1.6)
        f("upholstery", ax_, az_, y, "n", 0, 0.44, -0.05, 0.62, 0.12, 0.62, uv=1.6)
        f("upholstery", ax_, az_, y, "n", 0, 0.44, 0.32, 0.85, 0.6, 0.18, uv=1.6)
        for s in (-1, 1):
            f("upholstery", ax_, az_, y, "n", s * 0.36, 0.44, 0.0, 0.14, 0.22, 0.8, uv=1.6)
        f("wood", 46.6, 30.6, y, "n", 0, 0, 0, 0.4, 0.55, 0.4)
        fc("white", 46.6, 30.6, y, "n", 0, 0.55, 0, 0.07, 0.3, color=BRASS_C)
        fc("white", 46.6, 30.6, y, "n", 0, 0.82, 0, 0.2, 0.2, color=(0.93, 0.86, 0.66, 1), rt=0.12, segs=12)
        self.phys.add_box_c(ax_, az_, 0.95, 0.9, y, y + 1.0)
        self.phys.add_box_c(46.6, 30.6, 0.4, 0.4, y, y + 0.6)
        # bookshelf on the west wall
        bx_, bz_ = 44.33, 38.7
        self.mb("wood_dark").box((bx_, y + 0.95, bz_), (0.36, 1.9, 1.5))
        for k in range(4):
            self.mb("books").quad((bx_ + 0.185, y + 0.28 + k * 0.44, bz_), (1.36, 0.36), rot=(0, -90, 0))
            self.mb("wood_dark").box((bx_ + 0.02, y + 0.08 + k * 0.44, bz_), (0.34, 0.03, 1.4))
        self.phys.add_box(44.1, 44.55, bz_ - 0.75, bz_ + 0.75, y, y + 1.9)
        # floor lamp by the sofa
        fc("white", 50.55, 37.9, y, "s", 0, 0, 0, 0.16, 0.03, color=DARK, segs=12)
        fc("white", 50.55, 37.9, y, "s", 0, 0.03, 0, 0.018, 1.45, color=BRASS_C, segs=6)
        fc("white", 50.55, 37.9, y, "s", 0, 1.4, 0, 0.24, 0.3, color=(0.93, 0.86, 0.66, 1), rt=0.15, segs=14)
        self.phys.add_circle(50.55, 37.9, 0.18, y, y + 1.7)
        # on the walls: a barn painting over the sofa's left end (the hall doorway, x 47.9..49.9, is behind
        # the middle of it), a clock over the TV, family photos
        self._picture((46.0, y + 1.85, 39.92 - 0.02), (1.1, 0.8), "s")
        self.mb("white").cylinder((vx, y + 2.25, 30.16), 0.2, 0.05, color=(0.35, 0.22, 0.12, 1), segs=16,
                                  rot=(90, 0, 0))
        self.mb("white").cylinder((vx, y + 2.25, 30.2), 0.17, 0.02, color=(0.96, 0.94, 0.88, 1), segs=16,
                                  rot=(90, 0, 0))
        self.mb("white").box((vx, y + 2.3, 30.215), (0.02, 0.12, 0.005), color=DARK)
        self.mb("white").box((vx + 0.04, y + 2.25, 30.215), (0.09, 0.015, 0.005), color=DARK)
        for k, c in enumerate([(0.55, 0.48, 0.4, 1), (0.42, 0.5, 0.58, 1), (0.6, 0.52, 0.36, 1)]):
            self._picture((KX - 0.1, y + 1.6 + (k % 2) * 0.35, 36.9 + k * 0.6), (0.35, 0.28), "w", color=c)
        # coat pegs by the front door with Chuck's jacket and a spare straw hat
        self.mb("wood_dark").box((KX - 0.1, y + 1.75, 31.4), (0.04, 0.1, 1.0))
        for k in range(3):
            self.mb("wood_dark").cylinder((KX - 0.12, y + 1.73, 31.05 + k * 0.35), 0.02, 0.12, segs=5,
                                          rot=(0, 0, 90))
        self.mb("denim").box((KX - 0.2, y + 1.3, 31.05), (0.12, 0.8, 0.45), uv_density=1.2)
        self.mb("white").cylinder((KX - 0.25, y + 1.56, 31.75), 0.22, 0.03, color=(0.88, 0.76, 0.46, 1),
                                  segs=14, rot=(0, 0, 80))
        self.mb("white").box((56.0, y + 0.02, 30.75), (1.2, 0.02, 0.6), color=(0.45, 0.3, 0.2, 1))

        # ================= kitchen =================
        # base cabinets along the east wall (doors, knobs, a toe kick) with a laminate top; the sink sits
        # under the window, the stove in the run, the fridge at the end
        cx0 = 66.55
        wood_c = (0.93, 0.9, 0.82, 1)
        for za, zb in ((30.2, 31.95), (33.25, 37.95)):
            self.mb("wood").box(((cx0 + 67.85) / 2, y + 0.49, (za + zb) / 2), (67.85 - cx0, 0.78, zb - za))
            self.mb("white").box(((cx0 + 67.85) / 2 + 0.05, y + 0.05, (za + zb) / 2), (67.85 - cx0 - 0.1, 0.1, zb - za),
                                 color=DARK)
            n = max(1, int(round((zb - za) / 0.6)))
            for k in range(n):
                dz = za + (k + 0.5) * (zb - za) / n
                self.mb("white").box((cx0 - 0.01, y + 0.5, dz), (0.02, 0.68, (zb - za) / n - 0.06), color=wood_c)
                self.mb("white").box((cx0 - 0.03, y + 0.72, dz + ((zb - za) / n) * 0.3), (0.03, 0.03, 0.08),
                                     color=BRASS_C)
            self.mb("white").box(((cx0 + 67.85) / 2 - 0.02, y + 0.905, (za + zb) / 2), (67.85 - cx0 + 0.05, 0.05, zb - za),
                                 color=(0.88, 0.86, 0.8, 1))
        self.mb("white").box((cx0 - 0.03, y + 0.905, 34.9 - 2.4), (0.02, 0.05, 0.01), color=(0.6, 0.6, 0.6, 1))
        # tiled splashback, broken by the window over the sink
        for za, zb in ((30.2, 34.1), (35.9, 37.95)):
            self.mb("tiles_bath").box((67.855, y + 1.2, (za + zb) / 2), (0.02, 0.55, zb - za), uv_density=1.2)
        # under the window: from the worktop up to the window's sill trim (it ran up behind the trim, flush with it)
        self.mb("tiles_bath").box((67.855, y + 0.945, 35.0), (0.02, 0.03, 1.8), uv_density=1.2)
        # sink + faucet
        self.mb("white").box((67.15, y + 0.935, 34.9), (0.62, 0.02, 0.8), color=(0.72, 0.74, 0.76, 1))
        self.mb("white").box((67.15, y + 0.94, 34.9), (0.5, 0.02, 0.66), color=(0.32, 0.34, 0.36, 1))
        self.mb("white").cylinder((67.62, y + 0.93, 34.9), 0.025, 0.28, color=(0.78, 0.8, 0.82, 1), segs=8)
        self.mb("white").box((67.5, y + 1.2, 34.9), (0.24, 0.03, 0.03), color=(0.78, 0.8, 0.82, 1))
        for dz in (-0.12, 0.12):
            self.mb("white").cylinder((67.62, y + 0.93, 34.9 + dz), 0.03, 0.06, color=(0.78, 0.8, 0.82, 1), segs=8)
        # wall cabinets either side of the window
        for za, zb in ((30.2, 33.95), (35.95, 37.95)):
            self.mb("wood").box((67.65, y + 2.05, (za + zb) / 2), (0.4, 0.8, zb - za))
            n = max(1, int(round((zb - za) / 0.6)))
            for k in range(n):
                dz = za + (k + 0.5) * (zb - za) / n
                self.mb("white").box((67.44, y + 2.05, dz), (0.02, 0.72, (zb - za) / n - 0.06), color=wood_c)
                self.mb("white").box((67.42, y + 1.75, dz + ((zb - za) / n) * 0.3), (0.03, 0.03, 0.08), color=BRASS_C)
        # the stove: white enamel, four burners, knobs on the back panel, an oven door with a window
        stz = 32.6
        self.mb("white").box((67.2, y + 0.46, stz), (1.3, 0.92, 1.28), color=(0.94, 0.93, 0.9, 1))
        # (stops at the backguard: it ran through it, their back faces flush)
        self.mb("white").box((67.17, y + 0.93, stz), (1.2, 0.03, 1.24), color=(0.12, 0.12, 0.13, 1))
        for dx in (-0.25, 0.25):
            for dz in (-0.3, 0.3):
                self.mb("white").cylinder((67.1 + dx, y + 0.945, stz + dz), 0.14, 0.015, color=(0.25, 0.25, 0.27, 1),
                                          segs=14)
                self.mb("white").cylinder((67.1 + dx, y + 0.955, stz + dz), 0.08, 0.01, color=(0.08, 0.08, 0.08, 1),
                                          segs=12)
        self.mb("white").box((67.78, y + 1.08, stz), (0.1, 0.3, 1.26), color=(0.94, 0.93, 0.9, 1))
        for k in range(4):
            self.mb("white").cylinder((67.72, y + 1.08, stz - 0.45 + k * 0.3), 0.04, 0.04,
                                      color=(0.15, 0.15, 0.15, 1), segs=8, rot=(0, 0, 90))
        self.mb("white").box((cx0 - 0.01, y + 0.45, stz), (0.02, 0.6, 1.1), color=(0.88, 0.87, 0.84, 1))
        self.mb("white").box((cx0 - 0.02, y + 0.48, stz), (0.02, 0.3, 0.7), color=(0.1, 0.1, 0.12, 1))
        self.mb("white").box((cx0 - 0.06, y + 0.8, stz), (0.03, 0.03, 0.9), color=(0.78, 0.8, 0.82, 1))
        self.phys.add_box(cx0, 67.85, 30.2, 39.8, y, y + 0.95)
        self.add_ia("stove", (66.8, y + 1.0, 32.6), 0.6, "Stove")
        # cookbook standing on the counter, cover facing the room
        self.mb("white").box((66.68, y + 1.08, 35.9), (0.06, 0.3, 0.22), color=(0.85, 0.3, 0.25, 1))
        self.sign("cookbook", (66.645, y + 1.08, 35.9), (0.2, 0.28), rot_y=90)
        self.add_ia("cookbook", (66.7, y + 1.1, 35.8), 0.35, "Cookbook")
        # fridge: two doors, chrome handles, magnets and a drawing
        frx, frz = 67.2, 38.6
        cream = (0.94, 0.93, 0.87, 1)
        self.mb("white").box((frx, y + 1.0, frz), (1.2, 2.0, 1.1), color=cream)
        self.mb("white").box((frx - 0.61, y + 1.33, frz), (0.02, 0.02, 1.08), color=(0.55, 0.55, 0.52, 1))
        for (hy, hh) in ((1.55, 0.32), (0.85, 0.55)):
            self.mb("white").box((frx - 0.64, y + hy, frz + 0.42), (0.04, hh, 0.04), color=(0.8, 0.82, 0.84, 1))
        for k, c in enumerate([(0.9, 0.2, 0.2, 1), (0.2, 0.5, 0.9, 1), (0.95, 0.8, 0.2, 1), (0.3, 0.7, 0.3, 1)]):
            self.mb("white").box((frx - 0.615, y + 1.05 + (k % 2) * 0.25, frz - 0.3 + k * 0.12), (0.02, 0.06, 0.06),
                                 color=c)
        self.mb("white").box((frx - 0.612, y + 1.1, frz - 0.1), (0.005, 0.28, 0.22), color=(0.98, 0.97, 0.94, 1))
        self.mb("white").box((frx - 0.616, y + 1.08, frz - 0.1), (0.005, 0.1, 0.14), color=(0.9, 0.4, 0.3, 1))
        self.phys.add_box_c(frx, frz, 1.2, 1.1, y, y + 2.0)
        self.add_ia("fridge", (66.6, y + 1.2, 38.6), 0.7, "Fridge")
        self.sign("calendar", (60, y + 1.7, 39.9), (0.55, 0.7), rot_y=0)
        self.add_ia("calendar", (60, y + 1.7, 39.8), 0.4, "Calendar")
        # table with a checked cloth, fruit bowl, salt and pepper; chairs either end
        self.mb("wood").box((61, y + 0.73, 34), (1.8, 0.05, 1.2))
        for lx in (60.2, 61.8):
            for lz in (33.5, 34.5):
                self.mb("wood").box((lx, y + 0.355, lz), (0.07, 0.71, 0.07))
        self.mb("plaid").box((61, y + 0.77, 34), (1.9, 0.02, 1.3), uv_density=1.4)
        for s in (-1, 1):
            self.mb("plaid").box((61, y + 0.66, 34 + s * 0.655), (1.9, 0.2, 0.01), uv_density=1.4)
            self.mb("plaid").box((61 + s * 0.955, y + 0.66, 34), (0.01, 0.2, 1.3), uv_density=1.4)
        self.phys.add_box_c(61, 34, 1.8, 1.2, y, y + 0.8)
        self.mb("white").cylinder((61.55, y + 0.78, 33.75), 0.16, 0.08, color=(0.3, 0.45, 0.6, 1), segs=12,
                                  radius_top=0.2)
        for k, c in enumerate([(0.8, 0.12, 0.1, 1), (0.85, 0.18, 0.12, 1), (0.95, 0.85, 0.25, 1)]):
            self.mb("white").sphere((61.5 + k * 0.07, y + 0.88, 33.72 + (k % 2) * 0.07), 0.055, color=c, segs=8,
                                    rings=6)
        for k, c in enumerate([(0.95, 0.95, 0.95, 1), (0.2, 0.2, 0.2, 1)]):
            self.mb("white").cylinder((61.15 + k * 0.08, y + 0.78, 34.35), 0.025, 0.08, color=c, segs=8)
        self._chair(59.6, 34, y, "e")
        self._chair(62.4, 34, y, "w")
        self.phys.add_box_c(59.6, 34, 0.5, 0.5, y, y + 0.9)
        self.phys.add_box_c(62.4, 34, 0.5, 0.5, y, y + 0.9)
        self.mb("white").cylinder((60.7, y + 0.79, 34.2), 0.06, 0.15, color=(0.8, 0.9, 0.95, 1), segs=8)
        self.mb("white").box((60.7, y + 0.83, 34.2), (0.07, 0.03, 0.05), color=(0.95, 0.9, 0.85, 1))
        self.add_ia("dentures", (60.7, y + 0.95, 34.2), 0.25, "Glass of dentures")
        # key hooks by the door to the hall, rooster clock, a bin
        self.mb("wood_dark").box((58, y + 1.5, 39.9), (0.5, 0.12, 0.05))
        for k in range(3):
            self.mb("white").cylinder((57.84 + k * 0.16, y + 1.48, 39.86), 0.012, 0.06, color=BRASS_C, segs=5,
                                      rot=(90, 0, 0))
        self.mb("white").cylinder((63.5, y + 2.2, 30.14), 0.18, 0.04, color=(0.8, 0.2, 0.15, 1), segs=16,
                                  rot=(90, 0, 0))
        self.mb("white").cylinder((63.5, y + 2.2, 30.17), 0.15, 0.02, color=(0.97, 0.95, 0.88, 1), segs=16,
                                  rot=(90, 0, 0))
        self.mb("white").box((63.5, y + 2.24, 30.185), (0.015, 0.1, 0.005), color=DARK)
        self.mb("white").box((63.54, y + 2.2, 30.185), (0.08, 0.012, 0.005), color=DARK)
        self.mb("white").cylinder((65.95, y, 39.45), 0.2, 0.55, color=(0.55, 0.57, 0.58, 1), segs=12, radius_top=0.22)
        self.phys.add_circle(65.95, 39.45, 0.24, y, y + 0.6)

        # ================= hall =================
        self.mb("white").box((56, y + 0.018, 41.0), (21.0, 0.012, 1.0), color=(0.45, 0.14, 0.12, 1))
        self.mb("white").box((56, y + 0.022, 41.0), (20.6, 0.012, 0.8), color=(0.62, 0.24, 0.18, 1))
        self.mb("wood").box((44.45, y + 0.4, 41.0), (0.4, 0.05, 0.8))
        for lz in (40.7, 41.3):
            self.mb("wood").box((44.45, y + 0.19, lz), (0.05, 0.38, 0.05))
        self.mb("white").box((44.45, y + 0.46, 41.0), (0.22, 0.08, 0.18), color=(0.1, 0.1, 0.1, 1))
        self.mb("white").box((44.45, y + 0.53, 41.0), (0.05, 0.05, 0.22), color=(0.1, 0.1, 0.1, 1))
        self.phys.add_box(44.1, 44.7, 40.55, 41.45, y, y + 0.6)
        for (px, pz, face, c) in [(53.5, 40.09, "n", (0.5, 0.45, 0.4, 1)), (59.5, 40.09, "n", (0.4, 0.5, 0.45, 1)),
                                  (51.5, 41.91, "s", (0.55, 0.45, 0.35, 1)), (60.5, 41.91, "s", (0.45, 0.42, 0.5, 1))]:
            self._picture((px, y + 1.6, pz), (0.45, 0.35), face, color=c)

        # ================= office (Chuck's den) =================
        # pedestal desk: top, two stacks of drawers, a modesty panel
        dx_, dz_ = 47.5, 46.6
        f("wood", dx_, dz_, y, "s", 0, 0.74, 0, 2.4, 0.06, 1.0)
        for s in (-1, 1):
            f("wood", dx_, dz_, y, "s", s * 0.85, 0, 0, 0.62, 0.74, 0.92)
            for k in range(3):
                f("white", dx_, dz_, y, "s", s * 0.85, 0.06 + k * 0.23, -0.465, 0.56, 0.2, 0.02,
                  color=(0.62, 0.44, 0.28, 1))
                f("white", dx_, dz_, y, "s", s * 0.85, 0.14 + k * 0.23, -0.48, 0.14, 0.025, 0.02, color=BRASS_C)
        f("wood", dx_, dz_, y, "s", 0, 0.25, 0.42, 1.1, 0.49, 0.03)
        self.phys.add_box_c(dx_, dz_, 2.4, 1.0, y, y + 0.8)
        DT = y + 0.8
        # a beige CRT: bezel, tapered tube housing, a base; the ChuckOS screen glows
        beige = (0.86, 0.83, 0.74, 1)
        self.mb("white").box((dx_, DT + 0.03, 46.8), (0.34, 0.06, 0.3), color=beige)
        self.mb("white").box((dx_, DT + 0.33, 46.74), (0.62, 0.52, 0.1), color=beige)
        self.mb("white").box((dx_, DT + 0.32, 46.97), (0.46, 0.4, 0.36), color=(0.82, 0.79, 0.7, 1))
        self.mb("white").box((dx_, DT + 0.3, 47.2), (0.3, 0.26, 0.14), color=(0.8, 0.77, 0.68, 1))
        self.mb("white").box((dx_ + 0.24, DT + 0.1, 46.685), (0.04, 0.02, 0.01), color=(0.1, 0.9, 0.3, 1))
        scr = self.sign("monitor", (dx_, DT + 0.35, 46.684), (0.5, 0.375), rot_y=0, emissive=0.9)
        self.props["monitor_screen"] = scr
        self.sign("sticky_password", (dx_ + 0.25, DT + 0.52, 46.679), (0.12, 0.12), rot_y=0)
        self.add_ia("computer", (47.5, y + 1.1, 46.7), 0.4, "Computer")
        self.add_ia("password_note", (dx_ + 0.25, DT + 0.52, 46.66), 0.09, "Sticky note", text_key=None,
                    prompt="Read the note", reach=2.4).text = [
            "A sticky note on the corner of the monitor: 'PASSWORD HINT: my best friend (NOT Dale)'."]
        # keyboard (keys drawn on top), mouse on a mat, a mug, a banker's lamp, a stack of bills
        self.mb("white").box((dx_ - 0.02, DT + 0.015, 46.34), (0.48, 0.03, 0.17), color=beige)
        self.mb("keyboard").quad((dx_ - 0.02, DT + 0.032, 46.34), (0.46, 0.15), rot=(90, 0, 0))
        self.mb("white").box((dx_ + 0.42, DT + 0.004, 46.36), (0.22, 0.008, 0.2), color=(0.15, 0.2, 0.35, 1))
        self.mb("white").box((dx_ + 0.42, DT + 0.02, 46.36), (0.06, 0.03, 0.1), color=beige)
        self.mb("white").cylinder((dx_ + 0.78, DT, 46.45), 0.045, 0.1, color=(0.92, 0.92, 0.9, 1), segs=10)
        self.mb("white").cylinder((dx_ + 0.78, DT + 0.09, 46.45), 0.04, 0.005, color=(0.2, 0.12, 0.08, 1), segs=10)
        self.mb("white").cylinder((dx_ + 0.85, DT, 46.95), 0.08, 0.03, color=BRASS_C, segs=12)
        self.mb("white").cylinder((dx_ + 0.85, DT + 0.03, 46.95), 0.012, 0.3, color=BRASS_C, segs=6)
        self.mb("white").cylinder((dx_ + 0.85, DT + 0.36, 46.8), 0.08, 0.34, color=(0.1, 0.45, 0.25, 1), segs=12,
                                  rot=(90, 0, 0))
        for k in range(4):
            self.mb("white").box((dx_ - 0.75, DT + 0.005 + k * 0.004, 46.4), (0.22, 0.004, 0.28),
                                 color=(0.97, 0.96, 0.92, 1), rot=(0, k * 7 - 10, 0))
        # beige tower on the floor beside the desk (floppy slot, power light)
        self.mb("white").box((48.95, y + 0.22, 46.75), (0.2, 0.44, 0.46), color=beige)
        self.mb("white").box((48.95, y + 0.34, 46.515), (0.12, 0.012, 0.01), color=(0.2, 0.2, 0.2, 1))
        self.mb("white").box((48.99, y + 0.12, 46.515), (0.02, 0.02, 0.01), color=(0.1, 0.9, 0.3, 1))
        self.phys.add_box_c(48.95, 46.75, 0.22, 0.48, y, y + 0.45)
        # swivel chair pulled out from the desk
        ch_x, ch_z = 46.75, 45.55
        for k in range(5):
            a = k / 5 * 360
            self.mb("white").box((ch_x + math.sin(math.radians(a)) * 0.2, y + 0.05, ch_z + math.cos(math.radians(a)) * 0.2),
                                 (0.05, 0.04, 0.4), color=(0.15, 0.15, 0.15, 1), rot=(0, a, 0))
        self.mb("white").cylinder((ch_x, y + 0.05, ch_z), 0.03, 0.4, color=(0.3, 0.3, 0.32, 1), segs=6)
        self.mb("white").box((ch_x, y + 0.47, ch_z), (0.48, 0.08, 0.46), color=(0.35, 0.18, 0.12, 1))
        self.mb("white").box((ch_x, y + 0.82, ch_z - 0.24), (0.44, 0.6, 0.08), color=(0.35, 0.18, 0.12, 1))
        self.phys.add_circle(ch_x, ch_z, 0.28, y, y + 1.1)
        self.add_ia("desk", (46.5, y + 0.85, 46.3), 0.4, "Desk")
        # filing cabinet: three drawers with handles and card slots
        f("white", 44.8, 43.2, y, "e", 0, 0, 0, 0.8, 1.4, 0.8, color=(0.5, 0.52, 0.52, 1))
        for k in range(3):
            f("white", 44.8, 43.2, y, "e", 0, 0.08 + k * 0.44, -0.405, 0.72, 0.4, 0.015, color=(0.56, 0.58, 0.58, 1))
            f("white", 44.8, 43.2, y, "e", 0, 0.3 + k * 0.44, -0.42, 0.22, 0.03, 0.02, color=(0.8, 0.8, 0.82, 1))
            f("white", 44.8, 43.2, y, "e", 0, 0.37 + k * 0.44, -0.415, 0.12, 0.05, 0.01, color=(0.95, 0.93, 0.85, 1))
        self.phys.add_box_c(44.8, 43.2, 0.8, 0.8, y, y + 1.4)
        self.add_ia("filing", (45.1, y + 0.9, 43.2), 0.5, "Filing cabinet")
        # gun cabinet: a wooden case with a glass door; Ol' Bessie stands in the rack until you take her
        gx_, gz_ = 51.4, 46.5
        self.mb("wood_dark").box((gx_ + 0.05, y + 1.1, gz_), (0.8, 2.2, 1.6))
        self.mb("white").box((gx_ - 0.36, y + 1.2, gz_), (0.02, 1.8, 1.4), color=(0.18, 0.3, 0.2, 1))
        self.mb("wood_dark").box((gx_ - 0.4, y + 2.25, gz_), (0.12, 0.1, 1.7))
        self.mb("white").box((gx_ - 0.47, y + 1.2, gz_ + 0.55), (0.03, 0.18, 0.04), color=BRASS_C)
        bessie = MeshBuilder()
        bessie.box((gx_ - 0.25, y + 0.62, gz_ - 0.1), (0.06, 0.5, 0.12), color=(0.42, 0.24, 0.12, 1))
        bessie.cylinder((gx_ - 0.25, y + 0.85, gz_ - 0.1), 0.022, 1.1, color=(0.12, 0.12, 0.13, 1), segs=6)
        bessie.cylinder((gx_ - 0.25, y + 0.85, gz_ - 0.06), 0.022, 1.1, color=(0.12, 0.12, 0.13, 1), segs=6)
        self.props["bessie"] = Entity(model=bessie.build(), texture=tex("white"), shader=FARM_SHADER)
        self.entities.append(self.props["bessie"])
        pane = MeshBuilder().box((gx_ - 0.4, y + 1.2, gz_), (0.02, 1.75, 1.35), color=(0.75, 0.88, 0.95, 0.22))
        pane_e = Entity(model=pane.build(), texture=tex("white"), shader=FARM_SHADER)
        pane_e.setTransparency(TransparencyAttrib.MAlpha)
        pane_e.setDepthWrite(False)
        no_shadow(pane_e)
        self.entities.append(pane_e)
        self.phys.add_box_c(gx_, gz_, 0.9, 1.6, y, y + 2.2)
        self.add_ia("gun_cabinet", (50.9, y + 1.2, 46.5), 0.7, "Gun cabinet")
        # den walls: a corkboard of notes, a framed ribbon, and an oval braided rug
        self.mb("white").box((51.9, y + 1.6, 43.4), (0.03, 0.7, 1.0), color=(0.66, 0.5, 0.32, 1))
        for k, c in enumerate([(1, 0.95, 0.5, 1), (0.95, 0.95, 0.95, 1), (0.6, 0.85, 1, 1), (1, 0.7, 0.75, 1)]):
            self.mb("white").box((51.88, y + 1.45 + (k % 2) * 0.28, 43.05 + k * 0.22), (0.01, 0.16, 0.14), color=c,
                                 rot=(k * 6 - 8, 0, 0))
        self._picture((44.14, y + 1.7, 44.9 - 1.6), (0.4, 0.3), "e", color=(0.2, 0.35, 0.7, 1))
        self.mb("white").sphere((48.2, y + 0.012, 44.6), 1.0, segs=20, rings=2, scale=(1.3, 0.004, 0.8),
                                color=(0.55, 0.3, 0.2, 1), dome=True)
        self.mb("white").sphere((48.2, y + 0.016, 44.6), 0.8, segs=20, rings=2, scale=(1.3, 0.004, 0.8),
                                color=(0.7, 0.55, 0.3, 1), dome=True)

        # ================= bedroom =================
        # bed: posts and panels, mattress, a patchwork quilt hanging over the sides, two pillows
        bx2, bz2 = 58.5, 46.2
        for (lx, lz, hgt) in ((-1.05, 1.65, 1.35), (1.05, 1.65, 1.35), (-1.05, -1.65, 0.9), (1.05, -1.65, 0.9)):
            self.mb("wood_dark").box((bx2 + lx, y + hgt / 2, bz2 + lz), (0.1, hgt, 0.1))
        self.mb("wood_dark").box((bx2, y + 0.85, bz2 + 1.65), (2.0, 0.7, 0.05))
        self.mb("wood_dark").box((bx2, y + 0.55, bz2 - 1.65), (2.0, 0.4, 0.05))
        for s in (-1, 1):
            self.mb("wood_dark").box((bx2 + s * 1.05, y + 0.3, bz2), (0.06, 0.18, 3.2))
        self.mb("white").box((bx2, y + 0.5, bz2), (2.0, 0.22, 3.2), color=(0.93, 0.92, 0.88, 1))
        self.mb("quilt").box((bx2, y + 0.63, bz2 - 0.3), (2.06, 0.05, 2.6), uv_density=1.0)
        for s in (-1, 1):
            self.mb("quilt").box((bx2 + s * 1.035, y + 0.45, bz2 - 0.3), (0.02, 0.36, 2.6), uv_density=1.0)
        self.mb("quilt").box((bx2, y + 0.45, bz2 - 1.605), (2.06, 0.36, 0.02), uv_density=1.0)
        self.mb("white").box((bx2, y + 0.66, bz2 + 0.98), (2.0, 0.05, 0.25), color=(0.96, 0.95, 0.92, 1))
        for s in (-1, 1):
            self.mb("white").sphere((bx2 + s * 0.48, y + 0.72, bz2 + 1.25), 0.4, segs=10, rings=6,
                                    scale=(1.0, 0.28, 0.55), color=(0.97, 0.97, 0.95, 1))
        self.phys.add_box_c(bx2, bz2, 2.2, 3.4, y, y + 0.7)
        self.add_ia("bed_farmer", (58.5, y + 0.8, 46), 1.0, "Chuck's bed")
        # the quilt pulled up over Chuck when he's in bed: shaped to him the first time he lies down
        # (fit_bed_covers), then the farmer shows and hides it
        self.bed_covers = None
        # nightstand with a drawer, a lamp and the alarm clock
        f("wood", 60.9, 47.4, y, "s", 0, 0, 0, 0.6, 0.66, 0.55)
        f("white", 60.9, 47.4, y, "s", 0, 0.42, -0.285, 0.5, 0.18, 0.02, color=(0.62, 0.44, 0.28, 1))
        f("white", 60.9, 47.4, y, "s", 0, 0.5, -0.3, 0.1, 0.025, 0.02, color=BRASS_C)
        fc("white", 61.05, 47.55, y, "s", 0, 0.66, 0, 0.07, 0.25, color=(0.85, 0.75, 0.55, 1), segs=10)
        fc("white", 61.05, 47.55, y, "s", 0, 0.88, 0, 0.16, 0.18, color=(0.95, 0.9, 0.78, 1), rt=0.1, segs=12)
        self.mb("white").box((60.82, y + 0.76, 47.35), (0.2, 0.18, 0.1), color=(0.9, 0.3, 0.2, 1))
        self.mb("white").box((60.82, y + 0.77, 47.295), (0.14, 0.12, 0.005), color=(0.97, 0.96, 0.9, 1))
        for s in (-1, 1):
            self.mb("white").sphere((60.82 + s * 0.07, y + 0.87, 47.35), 0.035, color=(0.8, 0.8, 0.82, 1),
                                    segs=8, rings=5)
        self.phys.add_box_c(60.9, 47.4, 0.6, 0.6, y, y + 0.7)
        self.add_ia("nightstand", (60.9, y + 0.6, 47.1), 0.4, "Nightstand")
        self.add_ia("alarm_clock", (60.9, y + 0.85, 47.4), 0.2, "Alarm clock")
        # wardrobe: two doors with handles, a cornice, feet
        wdx, wdz = 52.7, 46.4
        f("wood_dark", wdx, wdz, y, "e", 0, 0.08, 0, 2.2, 2.05, 1.2)
        for s in (-1, 1):
            f("white", wdx, wdz, y, "e", s * 0.53, 0.2, -0.605, 1.0, 1.8, 0.02, color=(0.36, 0.22, 0.13, 1))
            f("white", wdx, wdz, y, "e", s * 0.08, 1.05, -0.63, 0.03, 0.22, 0.03, color=BRASS_C)
        f("wood_dark", wdx, wdz, y, "e", 0, 2.13, 0.0, 2.3, 0.1, 1.28)
        for lx in (-1.0, 1.0):
            f("wood_dark", wdx, wdz, y, "e", lx, 0, -0.5, 0.1, 0.08, 0.1)
        self.phys.add_box_c(wdx, wdz, 1.2, 2.2, y, y + 2.2)
        self.add_ia("wardrobe", (53.35, y + 1.1, 46.4), 0.8, "Wardrobe")
        self.spawns["wardrobe_hide"] = (53.9, y, 45.4, 90)
        # dresser with a mirror, a rag rug by the bed, slippers
        drx, drz = 55.6, 47.6
        f("wood", drx, drz, y, "s", 0, 0, 0, 1.2, 0.85, 0.48)
        for k in range(3):
            f("white", drx, drz, y, "s", 0, 0.08 + k * 0.25, -0.245, 1.08, 0.2, 0.02, color=(0.62, 0.44, 0.28, 1))
            for s in (-1, 1):
                f("white", drx, drz, y, "s", s * 0.3, 0.17 + k * 0.25, -0.26, 0.1, 0.025, 0.02, color=BRASS_C)
        DRT = y + 0.85
        self.mb("white").cylinder((drx - 0.35, DRT, drz), 0.07, 0.22, color=(0.35, 0.5, 0.7, 1), segs=10,
                                  radius_top=0.05)
        for k, c in enumerate([(0.95, 0.85, 0.3, 1), (0.95, 0.95, 0.95, 1), (0.85, 0.35, 0.4, 1)]):
            self.mb("white").sphere((drx - 0.35 + (k - 1) * 0.04, DRT + 0.27, drz + (k % 2) * 0.03), 0.04, color=c,
                                    segs=6, rings=4)
        self.mb("white").box((drx + 0.3, DRT + 0.1, drz + 0.12), (0.18, 0.2, 0.03), color=(0.3, 0.2, 0.12, 1),
                             rot=(10, 0, 0))
        self._picture((58.5, y + 1.95, 47.84), (0.8, 0.55), "s", frame=(0.4, 0.28, 0.16, 1),
                      color=(0.9, 0.86, 0.74, 1))
        for k in range(6):
            self.mb("white").box((58.2 + (k % 3) * 0.3, y + 1.85 + (k // 3) * 0.22, 47.812), (0.14, 0.1, 0.005),
                                 color=[(0.75, 0.25, 0.25, 1), (0.3, 0.5, 0.3, 1), (0.3, 0.4, 0.7, 1)][k % 3])
        self.phys.add_box_c(drx, drz, 1.2, 0.5, y, y + 0.9)
        self.mb("white").box((56.7, y + 0.016, 45.5), (0.9, 0.012, 1.8), color=(0.45, 0.5, 0.62, 1))
        for s in (-1, 1):
            self.mb("white").box((57.1 + s * 0.12, y + 0.04, 44.25), (0.1, 0.05, 0.26), color=(0.55, 0.35, 0.3, 1))

        # ================= bathroom =================
        # toilet: pedestal, an oval bowl with its seat, the lid up against the tank, a flush lever, the paper
        tlx, tlz = 66.8, 47.1
        porc, seat = (0.97, 0.97, 0.96, 1), (0.95, 0.94, 0.9, 1)
        self.mb("white").cylinder((tlx, y, tlz + 0.12), 0.13, 0.26, color=porc, segs=14, radius_top=0.15)
        self.mb("white").sphere((tlx, y + 0.3, tlz + 0.05), 0.22, color=porc, segs=16, rings=8, scale=(0.95, 0.62, 1.3))
        self.mb("white").sphere((tlx, y + 0.425, tlz + 0.05), 0.23, color=seat, segs=16, rings=6,
                                scale=(1.0, 0.1, 1.28))
        self.mb("white").sphere((tlx, y + 0.433, tlz + 0.05), 0.15, color=(0.55, 0.66, 0.72, 1), segs=14, rings=5,
                                scale=(1.0, 0.1, 1.28))
        self.mb("white").box((tlx, y + 0.58, tlz + 0.45), (0.5, 0.56, 0.2), color=porc)
        self.mb("white").box((tlx, y + 0.875, tlz + 0.45), (0.54, 0.04, 0.24), color=seat)
        self.mb("white").box((tlx, y + 0.44, tlz + 0.3), (0.26, 0.24, 0.12), color=porc)
        self.mb("white").box((tlx, y + 0.7, tlz + 0.33), (0.42, 0.5, 0.03), color=seat, rot=(6, 0, 0))
        self.mb("white").box((tlx - 0.2, y + 0.8, tlz + 0.34), (0.09, 0.02, 0.02), color=(0.8, 0.8, 0.82, 1))
        self.phys.add_box_c(tlx, tlz + 0.25, 0.6, 1.0, y, y + 0.9)
        self.add_ia("toilet", (66.8, y + 0.5, 47.0), 0.5, "Toilet")
        self.mb("white").box((66.3, y + 0.7, 47.84), (0.16, 0.02, 0.06), color=(0.8, 0.8, 0.82, 1))
        self.mb("white").cylinder((66.24, y + 0.62, 47.78), 0.06, 0.12, color=(0.98, 0.98, 0.97, 1), segs=10,
                                  rot=(0, 0, 90))
        # clawfoot tub along the north wall: a round-ended tub on brass feet, a rolled rim, water with the duck
        # floating in it, a shower curtain gathered at one end
        tbx, tbz = 63.3, 47.3
        enamel, rim_c = (0.96, 0.96, 0.95, 1), (0.99, 0.99, 0.98, 1)

        def stadium(y0, h, half_len, r, col):
            self.mb("white").box((tbx, y0 + h / 2, tbz), (half_len * 2, h, r * 2), color=col)
            for sx_ in (-1, 1):
                self.mb("white").cylinder((tbx + sx_ * half_len, y0, tbz), r, h, color=col, segs=16)
        stadium(y + 0.13, 0.43, 0.55, 0.43, enamel)
        stadium(y + 0.53, 0.07, 0.55, 0.46, rim_c)
        stadium(y + 0.53, 0.075, 0.5, 0.38, (0.6, 0.78, 0.88, 1))
        for lx in (-0.72, 0.72):
            for lz in (-0.28, 0.28):
                self.mb("white").cylinder((tbx + lx, y + 0.02, tbz + lz), 0.035, 0.14, color=BRASS_C, segs=6)
                self.mb("white").sphere((tbx + lx, y + 0.035, tbz + lz), 0.055, color=BRASS_C, segs=8, rings=5)
        chrome = (0.8, 0.8, 0.82, 1)
        self.mb("white").cylinder((tbx - 1.0, y + 0.55, tbz), 0.025, 0.4, color=chrome, segs=8)
        self.mb("white").box((tbx - 0.91, y + 0.93, tbz), (0.18, 0.025, 0.025), color=chrome)
        for dz in (-0.1, 0.1):
            self.mb("white").box((tbx - 1.0, y + 0.8, tbz + dz), (0.03, 0.03, 0.12), color=chrome)
            self.mb("white").cylinder((tbx - 1.0, y + 0.8, tbz + dz * 1.6), 0.03, 0.06, color=chrome, segs=8)
        self.mb("white").box((tbx, y + 2.2, tbz - 0.47), (2.0, 0.03, 0.03), color=(0.8, 0.8, 0.82, 1))
        for k in range(7):
            self.mb("white").box((tbx + 0.45 + k * 0.08, y + 1.47, tbz - 0.47 + (0.025 if k % 2 else -0.025)),
                                 (0.1, 1.44, 0.02), color=(0.7, 0.85, 0.9, 1) if k % 2 else (0.62, 0.78, 0.85, 1))
        self.mb("white").sphere((63.7, y + 0.62, 47.25), 0.07, color=(1, 0.9, 0.1, 1), segs=8, rings=6,
                                scale=(1.2, 0.8, 1))
        self.mb("white").sphere((63.77, y + 0.7, 47.25), 0.045, color=(1, 0.9, 0.1, 1), segs=8, rings=5)
        self.mb("white").box((63.82, y + 0.695, 47.25), (0.04, 0.015, 0.03), color=(1, 0.55, 0.1, 1))
        self.phys.add_box_c(tbx, tbz, 2.05, 0.95, y, y + 0.62)
        self.add_ia("bathtub", (63.3, y + 0.6, 47.3), 0.9, "Bathtub")
        self.add_ia("duck", (63.7, y + 0.62, 47.25), 0.2, "Rubber duck")
        self.mb("white").box((63.4, y + 0.015, 46.5), (1.0, 0.012, 0.55), color=(0.4, 0.6, 0.8, 1))
        # pedestal sink under the mirror, a towel on a rail
        self.mb("white").cylinder((67.55, y, 43.5), 0.09, 0.72, color=(0.97, 0.97, 0.97, 1), segs=10, radius_top=0.07)
        self.mb("white").box((67.55, y + 0.8, 43.5), (0.5, 0.16, 0.6), color=(0.97, 0.97, 0.97, 1))
        self.mb("white").box((67.5, y + 0.885, 43.5), (0.36, 0.01, 0.44), color=(0.85, 0.88, 0.9, 1))
        self.mb("white").cylinder((67.8, y + 0.88, 43.5), 0.02, 0.18, color=(0.8, 0.8, 0.82, 1), segs=8)
        self.phys.add_box(67.25, 67.85, 43.2, 43.8, y, y + 0.9)
        self.mb("white").box((67.85, y + 1.65, 43.5), (0.04, 0.84, 0.64), color=(0.8, 0.68, 0.45, 1))
        self.mb("white").box((67.825, y + 1.65, 43.5), (0.02, 0.76, 0.56), color=(0.75, 0.85, 0.92, 1))
        self.mb("white").box((67.78, y + 1.18, 43.5), (0.12, 0.02, 0.6), color=(0.97, 0.97, 0.97, 1))
        self.mb("white").cylinder((67.78, y + 1.19, 43.35), 0.03, 0.1, color=(0.3, 0.6, 0.9, 1), segs=8)
        self.mb("white").cylinder((67.78, y + 1.19, 43.62), 0.025, 0.14, color=(0.95, 0.95, 0.95, 1), segs=8)
        self.add_ia("mirror", (67.8, y + 1.6, 43.5), 0.4, "Mirror")
        self.mb("white").box((66.3, y + 1.3, 42.16), (0.6, 0.03, 0.03), color=(0.8, 0.8, 0.82, 1))
        for dx in (-0.28, 0.28):
            self.mb("white").box((66.3 + dx, y + 1.3, 42.12), (0.03, 0.03, 0.08), color=(0.8, 0.8, 0.82, 1))
        self.mb("white").box((66.3, y + 1.08, 42.19), (0.45, 0.46, 0.04), color=(0.3, 0.5, 0.75, 1))
        self.mb("white").box((66.3, y + 0.9, 42.215), (0.45, 0.04, 0.005), color=(0.9, 0.9, 0.95, 1))

        # lamps inside (on when Chuck is home at night)
        ceil = dict(on=False, shade=True, hang_to=y + H)
        self.lamp("house_living", (50, y + 2.72, 35), radius=9, intensity=1.0, **ceil)
        self.lamp("house_kitchen", (62, y + 2.72, 35), radius=9, intensity=1.0, **ceil)
        self.lamp("house_hall", (56, y + 2.72, 41), radius=7, intensity=0.8, **ceil)
        self.lamp("house_office", (48, y + 2.72, 45), radius=6, intensity=0.9, **ceil)
        self.lamp("house_bed", (57, y + 2.72, 45), radius=6, intensity=0.9, **ceil)
        self.lamp("house_bath", (65, y + 2.72, 45), radius=5, intensity=0.9, **ceil)
        self.lamp("porch", (56, y + 2.35, 28.5), radius=9, intensity=1.1, on=False, hang_to=y + 2.6)
        self.spawns["house_front"] = (56, 0, 24, 0)
        self.spawns["house_in"] = (56, y, 32, 0)

    def show_bed_covers(self, on, model=None):
        if on and self.bed_covers is None and model is not None:
            self.fit_bed_covers(model)
        if self.bed_covers is not None and self.bed_covers.enabled != on:
            self.bed_covers.enabled = on

    def fit_bed_covers(self, model):
        """Drape the quilt over Chuck lying in bed: a height field over the mattress, lifted wherever a part of
        him is (so there are two legs and a belly under it), stopping below his shoulders with the sheet turned
        down over his chest."""
        import numpy as np
        from scipy.interpolate import RegularGridInterpolator
        from scipy.ndimage import gaussian_filter
        from ursina import scene
        y = HOUSE_Y
        x0, x1, z0 = 57.47, 59.53, 44.6
        base = y + 0.662                      # just over the made-up quilt
        boxes = []
        parts = model.findAllMatches("**/+GeomNode")
        for i in range(parts.getNumPaths()):
            a, b = parts[i].getTightBounds(scene)
            if b.y - a.y > 0.02 and a.y < y + 1.5:      # not the blob shadow under him
                boxes.append((a, b))
        if not boxes:
            return
        head = max(boxes, key=lambda ab: ab[1].z)
        edge = min(47.1, head[0].z - 0.3)     # a hand's width below the neck
        step = 0.03
        xs = np.arange(x0, x1 + 1e-6, step)
        zs = np.arange(z0, edge + 0.3, step)
        X, Z = np.meshgrid(xs, zs, indexing="ij")
        H = np.full(X.shape, base)
        for ab in boxes:
            if ab is head:
                continue
            a, b = ab
            # over each part the cloth sits on top of it; off to the side it falls away in a soft curve,
            # spreading further the taller the part is (like a quilt over a belly)
            top = b.y + 0.03 - base
            if top <= 0:
                continue
            dx = np.maximum(np.maximum(a.x - X, X - b.x), 0.0)
            dz = np.maximum(np.maximum(a.z - Z, Z - b.z), 0.0)
            t = np.clip(1.0 - np.hypot(dx, dz) / max(0.18, top * 0.95), 0.0, 1.0)
            H = np.maximum(H, base + top * t * t * (3 - 2 * t))
        H = np.maximum(gaussian_filter(H, 1.2), base)
        fn = RegularGridInterpolator((xs, zs), H, bounds_error=False, fill_value=None)
        mb = MeshBuilder()
        mb.heightfield(x0, z0, x1, edge, lambda x, z: float(fn((x, z))), res=48, uv_density=1.0)
        band = MeshBuilder()
        band.heightfield(x0, edge - 0.02, x1, edge + 0.16, lambda x, z: float(fn((x, z))) + 0.012, res=24,
                         color_fn=lambda *_: (0.96, 0.95, 0.9, 1))
        cov = Entity(model=mb.build(), texture=tex("quilt"), shader=FARM_SHADER, enabled=False)
        Entity(parent=cov, model=band.build(), texture=tex("white"), shader=FARM_SHADER)
        self.entities.append(cov)
        self.bed_covers = cov

    def build_processing(self):
        x0, x1, z0, z1 = PROC
        H = 6.0
        both = dict(tex_in="plant_block_in", inside=((x0 + x1) / 2, (z0 + z1) / 2))
        self.wall(x0, z0, x1, z0, H, 0.4, "plant_block", **both)
        self.wall(x0, z1, x1, z1, H, 0.4, "plant_block", **both)
        # east wall: a staff door at the back, onto the strip of grass between the plant and the fence
        bz0, bz1 = PLANT_BACK - 0.7, PLANT_BACK + 0.7
        self.wall(x1, z0, x1, bz0, H, 0.4, "plant_block", **both)
        self.wall(x1, bz1, x1, z1, H, 0.4, "plant_block", **both)
        self.wall(x1, bz0, x1, bz1, H - 2.3, 0.4, "plant_block", y0=2.3, **both)
        self.wall(x0, z0, x0, z1, H, 0.4, "plant_block", **both)
        # outside: a dark band along the foot of the walls, where it gets splashed (not across the chute or the door)
        foot = (0.33, 0.35, 0.36, 1)
        for a, b in ((z0 - 0.24, -43.6), (-38.4, z1 + 0.24)):
            self.mb("white").box((x0 - 0.22, 0.28, (a + b) / 2), (0.05, 0.56, b - a), color=foot)
        for a, b in ((z0 - 0.24, bz0 - 0.1), (bz1 + 0.1, z1 + 0.24)):
            self.mb("white").box((x1 + 0.22, 0.28, (a + b) / 2), (0.05, 0.56, b - a), color=foot)
        for z in (z0 - 0.22, z1 + 0.22):
            self.mb("white").box(((x0 + x1) / 2, 0.28, z), (x1 - x0 + 0.39, 0.56, 0.05), color=foot)
        self.build_plant_inside(x0, x1, z0, z1, H)
        self.mb("concrete").box(((x0 + x1) / 2, H + 0.1, (z0 + z1) / 2), (x1 - x0 + 0.6, 0.3, z1 - z0 + 0.6))
        self.mb("metal").box((x0 - 0.25, 2.2, -41), (0.1, 4.4, 5.0), uv_density=0.5)
        self.build_plant_outside(x0, x1, z0, z1, H)
        self.add_ia("processing_door", (x0 - 0.3, 1.5, -41), 2.0, "Big door", reach=3.5)
        self.add_ia("processing_sign", (x0 - 0.5, 6.05, -41), 2.5, "Sign", reach=8.0)
        # cattle chute (ominous)
        self.wood_fence(50.5, -44, 56, -44, h=1.5)
        self.wood_fence(50.5, -38, 56, -38, h=1.5)
        # a bracket light on the wall beside the sign, over the door side
        self.lamp("processing", (x0 - 1.0, 4.6, -36.6), radius=10, col=(0.9, 0.95, 1.0), intensity=1.0, on=False,
                  arm_to=(x0 - 0.2, -36.6))
        self.spawns["processing_front"] = (52, 0, -41, 90)

    def build_plant_outside(self, x0, x1, z0, z1, H):
        """What makes a box a building: pillars up the walls, windows, a red edge to the roof and things standing on it,
        and a front that goes up higher than the roof to put the sign on. (Nothing here is solid: it's all against the
        walls or over your head.)"""
        red, steel, pale = (0.56, 0.13, 0.11, 1), (0.36, 0.4, 0.42, 1), (0.84, 0.85, 0.82, 1)
        cx, cz = (x0 + x1) / 2, (z0 + z1) / 2
        plain = self.mb("white")
        # pillars, and glass blocks up high between them (you can see they're there from inside, and that's all)
        for z, s in ((z0 - 0.2, -1), (z1 + 0.2, 1)):
            for x in (x0 + 0.1, x0 + 5.0, cx, x1 - 5.0, x1 - 0.1):
                self.mb("plant_block").box((x, H / 2, z + s * 0.05), (0.6, H, 0.14), color=pale, uv_mode="world")
            for x in (x0 + 2.55, x0 + 7.5, x1 - 7.5, x1 - 2.55):
                self.mb("plant_glass").box((x, 3.7, z - s * 0.2), (2.2, 1.1, 0.46), uv_rect=(0, 0, 1, 1), faces=[0, 1])
                plain.box((x, 3.09, z + s * 0.06), (2.4, 0.1, 0.16), color=steel)
        for z in (z0 + 0.1, -44.6, -37.4, z1 - 0.1):
            self.mb("plant_block").box((x0 - 0.25, H / 2, z), (0.14, H, 0.6), color=pale, uv_mode="world")
        for z in (z0 + 0.1, cz, z1 - 0.1):
            self.mb("plant_block").box((x1 + 0.25, H / 2, z), (0.14, H, 0.6), color=pale, uv_mode="world")
        for z in (-47.25, -34.75):
            self.mb("plant_glass").box((x0, 3.2, z), (0.46, 1.1, 2.2), uv_rect=(0, 0, 1, 1), faces=[2, 3])
            plain.box((x0 - 0.26, 2.59, z), (0.16, 0.1, 2.4), color=steel)
        # the edge of the roof, a gutter down either side, and its pipes
        for z, s in ((z0 - 0.33, -1), (z1 + 0.33, 1)):
            plain.box((cx, H + 0.14, z), (x1 - x0 + 0.72, 0.46, 0.06), color=red)
            for x in (x0 + 0.65, x1 - 0.65):
                plain.cylinder((x, 0.0, z - s * 0.03), 0.07, H - 0.05, color=steel, segs=8)
        for x in (x0 - 0.33, x1 + 0.33):
            plain.box((x, H + 0.14, cz), (0.06, 0.46, z1 - z0 + 0.6), color=red)
        # the front, up past the roof, with a step at either end; and the sign on it, on a board of its own
        for half, top in ((5.1, 7.75), (6.1, 7.1)):
            self.mb("plant_block").box((x0 - 0.16 - (0.02 if half < 6 else 0.0), (4.72 + top) / 2, -41), (0.5, top - 4.72, half * 2),
                                       color=pale, uv_mode="world")
            plain.box((x0 - 0.16, top + 0.05, -41), (0.64, 0.12, half * 2 + 0.14), color=red)
        plain.box((x0 - 0.46, 6.05, -41), (0.1, 2.26, 8.56), color=(0.2, 0.17, 0.15, 1))
        self.sign("sign_processing", (x0 - 0.54, 6.05, -41), (8.4, 2.1), rot_y=90)
        for z in (-43.8, -41.0, -38.2):         # a lamp over it on a swan's neck, three times
            plain.cylinder((x0 - 0.2, 7.72, z), 0.03, 0.42, color=steel, segs=6)
            plain.box((x0 - 0.62, 8.12, z), (0.86, 0.05, 0.05), color=steel)
            plain.cylinder((x0 - 1.02, 7.9, z), 0.2, 0.2, color=red, segs=12, radius_top=0.06)
        # the big door's frame, and a canopy over it
        for z in (-43.62, -38.38):
            plain.box((x0 - 0.3, 2.25, z), (0.22, 4.5, 0.2), color=steel)
        plain.box((x0 - 0.7, 4.56, -41), (1.02, 0.12, 5.9), color=red)
        for z in (-43.62, -41.0, -38.38):
            plain.box((x0 - 0.7, 4.47, z), (0.96, 0.08, 0.08), color=steel)
        self.sign_board("sign_no_cows", (x0 - 0.26, 1.75, -36.3), (1.3, 0.65), rot_y=90, wood="white", color=steel)
        # round the back: a little roof over the staff door, and a grille beside it
        plain.box((x1 + 0.56, 2.62, PLANT_BACK), (0.72, 0.08, 1.9), color=red)
        for k in range(6):
            plain.box((x1 + 0.23, 3.2 + k * 0.16, -45.6), (0.1, 0.05, 1.6), color=steel, rot=(0, 0, 25))
        plain.box((x1 + 0.2, 3.6, -45.6), (0.04, 1.1, 1.7), color=(0.12, 0.13, 0.14, 1))
        # on the roof: the stack with its bands, a duct up the south wall, two vents and a cooler
        self.mb("metal").cylinder((73, H, -46), 0.7, 7.0, segs=14)
        for y in (H + 0.25, H + 2.4, H + 4.6, H + 6.7):
            plain.cylinder((73, y, -46), 0.76, 0.16, color=steel, segs=14)
        plain.cylinder((73, H + 6.0, -46), 0.73, 0.6, color=red, segs=14)
        self.mb("metal").box((63.5 - 1.15, 4.7, z0 - 0.52), (0.7, 3.2, 0.56), uv_density=0.5)
        self.mb("metal").box((63.5 - 1.15, 6.55, z0 + 0.45), (0.7, 0.6, 2.5), uv_density=0.5)
        for x, z in ((61.0, -36.5), (66.5, -44.0)):
            plain.cylinder((x, H + 0.2, z), 0.32, 0.6, color=steel, segs=12)
            plain.cylinder((x, H + 0.8, z), 0.52, 0.3, color=(0.5, 0.54, 0.56, 1), segs=12, radius_top=0.14)
        plain.box((69.5, H + 0.75, -36.5), (2.6, 1.1, 1.7), color=(0.68, 0.71, 0.7, 1))
        for k in range(5):
            plain.box((69.5, H + 0.42 + k * 0.17, -37.37), (2.2, 0.06, 0.05), color=steel)

    def build_plant_inside(self, x0, x1, z0, z1, H):
        """The inside of Happy Acres: clean, quiet, and much too well organised."""
        self.mb("concrete").ground(x0 + 0.2, z0 + 0.2, x1 - 0.2, z1 - 0.2, y=0.03, uv_density=0.3)
        # white tiles as high as it splashes, with a steel rail along the top of them
        T, th = 2.2, 0.03
        ix0, ix1, iz0, iz1 = x0 + 0.2, x1 - 0.2, z0 + 0.2, z1 - 0.2
        bz0, bz1 = PLANT_BACK - 0.7, PLANT_BACK + 0.7
        for x, s, a, b in ((ix0, 1, iz0, -43.6), (ix0, 1, -38.4, iz1), (ix1, -1, iz0, bz0), (ix1, -1, bz1, iz1)):
            self.mb("plant_tile").box((x + s * th / 2, T / 2, (a + b) / 2), (th, T, b - a), uv_density=0.5, uv_mode="world")
            self.mb("white").box((x + s * 0.03, T + 0.03, (a + b) / 2), (0.06, 0.06, b - a), color=(0.62, 0.65, 0.68, 1))
        for z, s in ((iz0, 1), (iz1, -1)):
            self.mb("plant_tile").box(((ix0 + ix1) / 2, T / 2, z + s * th / 2), (ix1 - ix0, T, th), uv_density=0.5, uv_mode="world")
            self.mb("white").box(((ix0 + ix1) / 2, T + 0.03, z + s * 0.03), (ix1 - ix0, 0.06, 0.06), color=(0.62, 0.65, 0.68, 1))
        # the big door from this side, shut, in its frame
        self.mb("metal").box((ix0 + 0.03, 2.2, -41), (0.06, 4.4, 5.0), uv_density=0.5)
        for z in (-43.55, -38.45):
            self.mb("white").box((ix0 + 0.06, 2.25, z), (0.12, 4.5, 0.14), color=(0.95, 0.76, 0.16, 1))
        self.mb("white").box((ix0 + 0.06, 4.48, -41), (0.12, 0.16, 5.24), color=(0.95, 0.76, 0.16, 1))
        # steel beams under the roof, and the rail hangs off them
        for bx in (58.4, 63.0, 68.0, 73.4):
            self.mb("white").box((bx, H - 0.19, (iz0 + iz1) / 2), (0.16, 0.26, iz1 - iz0), color=(0.4, 0.44, 0.46, 1))
            self.mb("white").box((bx, (3.76 + H - 0.32) / 2, -41), (0.05, H - 0.32 - 3.76, 0.05), color=(0.4, 0.44, 0.46, 1))
        # the rail of hooks down the middle, from the big door to the far wall
        self.mb("metal").box(((x0 + x1) / 2, 3.7, -41), (x1 - x0 - 1.0, 0.12, 0.12))
        hooks = MeshBuilder()
        for k in range(10):
            hx = x0 + 1.6 + k * 1.75
            hooks.cylinder((hx, 3.0, -41), 0.025, 0.65, segs=5)
            hooks.box((hx, 2.98, -40.92), (0.03, 0.03, 0.18))
            hooks.box((hx, 3.05, -40.84), (0.03, 0.14, 0.03))
        # (theirs to move: in co-op's last level the line runs. They go in and out of a box at either end)
        self.plant_hooks = Entity(model=hooks.build(), texture=tex("metal"), shader=FARM_SHADER)
        self.entities.append(self.plant_hooks)
        for a, b in ((x0 + 0.2, x0 + 2.0), (x1 - 1.5, x1 - 0.2)):
            self.mb("white").box(((a + b) / 2, 3.42, -41), (b - a, 1.14, 0.8), color=(0.36, 0.4, 0.42, 1))
        self.add_ia("plant_hooks", (66, 3.0, -41), 1.2, "Hooks", reach=6.0)
        # stainless tables and the floor drains
        for (tx, tz) in [(62, -36.0), (68, -36.0), (62, -46.0), (68, -46.0)]:
            self.mb("metal").box((tx, 0.9, tz), (2.4, 0.06, 1.0))
            for sx in (-1.1, 1.1):
                for sz in (-0.42, 0.42):
                    self.mb("metal").box((tx + sx, 0.45, tz + sz), (0.06, 0.9, 0.06))
            self.phys.add_box_c(tx, tz, 2.4, 1.0, 0, 0.95)
        for dx in (60, 66, 72):
            self.mb("white").box((dx, 0.04, -41), (0.6, 0.02, 0.6), color=(0.12, 0.12, 0.13, 1))
        self.add_ia("plant_drain", (66, 0.1, -41), 0.5, "Drain", reach=2.4)
        # the board over the big door, and the office corner by the back door: desk, chair, the ledger
        self.sign("plant_board", (x0 + 0.25, 3.0, -37.0), (2.4, 1.0), rot_y=-90)
        self.add_ia("plant_board", (x0 + 0.3, 3.0, -37.0), 1.0, "Safety board", reach=6.0)
        dx_, dz_ = 73.6, -33.6
        self.mb("wood").box((dx_, 0.75, dz_), (1.6, 0.06, 0.8))
        for sx in (-0.72, 0.72):
            for sz in (-0.34, 0.34):
                self.mb("wood").box((dx_ + sx, 0.37, dz_ + sz), (0.06, 0.74, 0.06))
        self.phys.add_box_c(dx_, dz_, 1.6, 0.8, 0, 0.8)
        self.mb("white").box((dx_ - 0.2, 0.8, dz_), (0.5, 0.05, 0.36), color=(0.2, 0.25, 0.45, 1))
        self.mb("white").box((dx_ - 0.2, 0.83, dz_), (0.46, 0.01, 0.32), color=(0.93, 0.9, 0.82, 1))
        self.add_ia("ledger", (dx_ - 0.2, 0.9, dz_), 0.35, "Ledger", reach=2.4)
        # one lamp in the middle left both ends of the room in the dark
        for key, lx, lz in (("plant", 66, -41), ("plant_pen", 60, -38.6), ("plant_far", 71.6, -44.8)):
            self.lamp(key, (lx, H - 0.9, lz), radius=16, col=(0.82, 0.92, 1.0),
                      intensity=1.1 if key == "plant" else 0.95, on=False, hang_to=H)
        # the back door's keypad, and the note under it
        self.mb("metal").box((x1 + 0.24, 1.35, PLANT_BACK - 1.05), (0.06, 0.26, 0.18))
        self.keypad_light = Entity(model=MeshBuilder().box((0, 0, 0), (0.01, 0.1, 0.1)).build(), texture=tex("white"),
                                   shader=FARM_SHADER, position=(x1 + 0.28, 1.36, PLANT_BACK - 1.05))
        self.keypad_light.set_shader_input("u_emissive", 0.8)
        self.sign("sticky_keypad", (x1 + 0.26, 1.0, PLANT_BACK - 1.05), (0.28, 0.28), rot_y=-90)
        self.add_ia("plant_keypad", (x1 + 0.3, 1.38, PLANT_BACK - 1.05), 0.2, "Keypad", reach=2.4)
        self.add_ia("plant_note", (x1 + 0.3, 1.0, PLANT_BACK - 1.05), 0.17, "Sticky note", prompt="Read the note",
                    reach=2.4)

    @staticmethod
    def _gnome_mesh(kind):
        gm = MeshBuilder()
        coat = {"fish": (0.2, 0.4, 0.8, 1), "empty": (0.25, 0.6, 0.3, 1), "lantern": (0.6, 0.3, 0.6, 1)}[kind]
        dark, skin, beard = (0.12, 0.12, 0.12, 1), (0.95, 0.76, 0.63, 1), (0.97, 0.97, 0.95, 1)
        for s in (-1, 1):                               # boots, trousers, a belted coat
            gm.sphere((s * 0.08, 0.035, 0.05), 0.07, color=(0.3, 0.19, 0.11, 1), segs=12, rings=8, scale=(0.9, 0.72, 1.45))
        im.turned(gm, [(0.0, 0.05), (0.15, 0.05), (0.165, 0.1)], (0.33, 0.27, 0.22, 1), segs=18)
        im.turned(gm, [(0.19, 0.095), (0.185, 0.15), (0.172, 0.2), (0.15, 0.3), (0.115, 0.37), (0.0, 0.4)], coat, segs=18)
        im.turned(gm, [(0.184, 0.165), (0.187, 0.17), (0.18, 0.205), (0.174, 0.208)], dark, segs=18)
        gm.box((0, 0.188, 0.186), (0.055, 0.042, 0.012), color=(0.9, 0.72, 0.25, 1), rot=(-8, 0, 0))
        gm.sphere((0, 0.45, 0), 0.115, color=skin, segs=16, rings=10)
        for s in (-1, 1):
            gm.sphere((s * 0.042, 0.475, 0.1), 0.014, color=dark, segs=8, rings=6)
            gm.sphere((s * 0.075, 0.445, 0.075), 0.026, color=(0.95, 0.62, 0.54, 1), segs=10, rings=7)       # cheeks
            im.wire(gm, im.curve([(s * 0.005, 0.428, 0.122), (s * 0.045, 0.424, 0.118), (s * 0.085, 0.405, 0.095)], 3), [0.019, 0.02, 0.019, 0.017, 0.014, 0.01, 0.004], beard, segs=8)
        gm.sphere((0, 0.452, 0.122), 0.03, color=(0.95, 0.64, 0.54, 1), segs=12, rings=8)
        im.skin(gm, [im.oval((0, y, z), a, b, 14, axis="y") for y, z, a, b in ((0.45, 0.045, 0.108, 0.07), (0.4, 0.07, 0.105, 0.075), (0.33, 0.1, 0.085, 0.066),
                                                                              (0.26, 0.125, 0.05, 0.042), (0.2, 0.145, 0.008, 0.008))], beard)
        im.turned(gm, [(0.128, 0.5), (0.136, 0.508), (0.13, 0.535), (0.1, 0.62), (0.055, 0.75), (0.018, 0.86), (0.0, 0.885)], (0.82, 0.13, 0.11, 1), segs=18)
        # his arms, and what he's holding in them
        hold = (0.15, 0.24, 0.14)
        im.wire(gm, im.curve([(0.12, 0.335, 0.0), (0.19, 0.27, 0.06), hold], 4), 0.04, coat, segs=10)
        im.wire(gm, im.curve([(-0.12, 0.335, 0.0), (-0.2, 0.26, 0.03), (-0.17, 0.19, 0.12)], 4), 0.04, coat, segs=10)
        for c in (hold, (-0.165, 0.185, 0.13)):
            gm.sphere(c, 0.036, color=skin, segs=10, rings=7)
        if kind in ("fish", "empty"):
            # a rod held out in front, its line hanging from the tip (at about (0.15, 0.5, 0.55))
            gm.box((0.15, 0.3, 0.2), (0.025, 0.025, 0.8), color=(0.4, 0.3, 0.2, 1), rot=(-30, 0, 0))
            gm.box((0.15, 0.31, 0.55), (0.008, 0.38, 0.008), color=(0.85, 0.85, 0.85, 1))
            if kind == "fish":
                gm.box((0.15, 0.08, 0.55), (0.04, 0.16, 0.09), color=(1.0, 0.55, 0.1, 1))
                gm.box((0.15, -0.02, 0.55), (0.03, 0.06, 0.12), color=(1.0, 0.45, 0.05, 1), rot=(45, 0, 0))
            else:
                gm.box((0.15, 0.11, 0.55), (0.012, 0.05, 0.012), color=dark)
                gm.box((0.15, 0.09, 0.57), (0.012, 0.012, 0.04), color=dark)
        else:
            # Diogenes' lamp: still looking
            gm.box((0.17, 0.33, 0.16), (0.02, 0.18, 0.02), color=dark)
            gm.box((0.17, 0.22, 0.16), (0.1, 0.12, 0.1), color=(1.0, 0.85, 0.4, 1))
            gm.box((0.17, 0.29, 0.16), (0.12, 0.02, 0.12), color=dark)
            gm.box((0.17, 0.15, 0.16), (0.12, 0.02, 0.12), color=dark)
        return gm

    def build_deer_stand(self):
        """Chuck's deer stand, in the empty corner by the gate. Its own entity, so it can sway."""
        x, z = DEER_STAND
        self.deer_stand = Entity(position=(x, 0, z))
        mb = MeshBuilder()
        wd = (0.42, 0.33, 0.22, 1)
        for sx in (-0.8, 0.8):
            for sz in (-0.8, 0.8):
                mb.box((sx, 1.75, sz), (0.13, 3.5, 0.13), color=wd)
                mb.box((sx, 4.35, sz), (0.08, 1.7, 0.08), color=wd)
        mb.box((0, 1.5, -0.8), (1.6, 0.1, 0.06), color=wd)
        mb.box((0, 1.5, 0.8), (1.6, 0.1, 0.06), color=wd)
        mb.box((0, 3.48, 0), (1.8, 0.1, 1.8), color=(0.5, 0.4, 0.27, 1))
        # rails and camouflage panels on three sides; the south side, toward the yard, is open
        for (px, pz, lx, lz) in [(0, 0.86, 1.7, 0.05), (-0.86, 0, 0.05, 1.7), (0.86, 0, 0.05, 1.7)]:
            # the rail a little thicker than the panel under it (as thick, their faces were flush where they meet)
            mb.box((px, 4.0, pz), (max(lx, 0.07), 0.07, max(lz, 0.07)), color=wd)
            mb.box((px, 3.75, pz), (lx, 0.45, lz), color=(0.33, 0.4, 0.22, 1))
        mb.box((0, 5.25, 0), (2.0, 0.08, 2.0), color=(0.3, 0.36, 0.2, 1))
        # a ladder up the east side
        for sz in (-0.28, 0.28):
            mb.box((1.0, 1.85, sz), (0.07, 3.7, 0.07), color=wd)
        for k in range(9):
            mb.box((1.0, 0.35 + k * 0.38, 0), (0.05, 0.05, 0.6), color=wd)
        Entity(parent=self.deer_stand, model=mb.build(), texture=tex("wood_dark"), shader=FARM_SHADER)
        # nailed to the leg, and swaying with it (it hung in the air between the legs)
        self.sign_board("sign_deerstand", (-0.8, 1.15, -0.882), (0.5, 0.36), thick=0.03, wood="wood_dark",
                        parent=self.deer_stand)
        for sx in (-0.8, 0.8):
            for sz in (-0.8, 0.8):
                self.phys.add_circle(x + sx, z + sz, 0.14, 0, 3.5)
        self.add_ia("deer_stand", (x, 1.2, z - 0.9), 1.1, "Deer stand", reach=2.8)
        # the ammo tin on the platform (days.py moves it, and drops it)
        self.ammo_tin = models.item_model("ammo_tin", parent=self.deer_stand, position=(-0.3, 3.62, -0.55))
        self.add_ia("ammo_tin", (x - 0.3, 3.62, z - 0.6), 0.35, "Ammo tin", reach=7.0)

    def _wire_patch(self, x0, x1, z):
        """The south fence's weak bit: where a rail stretch rotted out, Chuck strung four strands of electric wire
        between the two posts, on yellow insulators. Two models: whole, and cut (each strand snipped near the
        middle, the ends sprung back and hanging from the posts); set_wire_patch picks one."""
        steel = (0.72, 0.72, 0.76, 1)
        ys = (0.35, 0.75, 1.15, 1.55)
        whole, cut = MeshBuilder(), MeshBuilder()
        for m in (whole, cut):
            for px in (x0, x1):
                for hy in ys:
                    m.box((px, hy, z - 0.1), (0.1, 0.07, 0.1), color=(1, 0.85, 0.2, 1))
        span = x1 - x0
        for hy in ys:
            whole.box(((x0 + x1) / 2, hy, z - 0.13), (span, 0.025, 0.025), color=steel)
            # cut: two pieces per strand, each hanging off its own post, curling down from the snip
            for k, (px, s) in enumerate(((x0, 1), (x1, -1))):
                L = span * (0.42 if k == 0 else 0.36)
                drop = 25 + 9 * ys.index(hy)
                cx = px + s * math.cos(math.radians(drop)) * L / 2
                cy = hy - math.sin(math.radians(drop)) * L / 2
                cut.box((cx, cy, z - 0.13 - 0.04 * k), (L, 0.025, 0.025), color=steel, rot=(0, 0, -s * drop))
        mk = lambda m: Entity(model=m.build(), texture=tex("white"), shader=FARM_SHADER)
        self.wire_patch = {"whole": mk(whole), "cut": mk(cut)}
        self.wire_patch["cut"].enabled = False
        self.add_ia("wire_patch", ((x0 + x1) / 2, 1.0, z + 0.2), 1.1, "Patched fence", text_key=None).text = [
            "Where the rails rotted out, Chuck strung electric wire instead. It ticks."]

    def set_wire_patch(self, cut):
        """The south fence's wire patch: whole, or cut through (co-op level 1's hole, still there on level 4)."""
        wp = getattr(self, "wire_patch", None)
        if wp:
            wp["whole"].enabled = not cut
            wp["cut"].enabled = bool(cut)

    def _broken_fence(self, x, z0, z1):
        """The sagging stretch of the east fence (see build_gate_and_boundary)."""
        mb = self.mb("fence_wood")
        L = z1 - z0
        zm = (z0 + z1) / 2
        mb.box((x, 0.45, zm), (0.08, 0.16, L), uv_density=0.5)                         # bottom rail: still there
        for s in (-1, 1):                                                               # middle rail: sags in the middle
            ang = math.degrees(math.atan2(0.32, L / 2))
            mb.box((x, 0.95 - 0.16, zm + s * L / 4), (0.08, 0.16, L / 2 + 0.05), rot=(s * ang, 0, 0), uv_density=0.5)
        # top rail: snapped, one end of each half still nailed to its post, the broken ends hanging down
        mb.box((x + 0.02, 1.3, z0 + 0.9), (0.08, 0.16, 1.9), rot=(-24, 0, 0), uv_density=0.5)
        mb.box((x + 0.06, 0.72, z1 - 0.85), (0.08, 0.16, 1.9), rot=(52, 0, 0), uv_density=0.5)
        # the post between them, leaning out of the farm
        mb.box((x + 0.25, 0.75, zm + 0.3), (0.2, 1.5, 0.2), rot=(0, 0, -14), uv_density=1)
        self.add_ia("east_break", (x, 0.9, zm), 1.2, "Broken fence", text_key=None).text = [
            "The top rail's snapped here, and the rest sags. It's still too high to hop, though."]

    def build_gate_and_boundary(self):
        fx0, fx1, fz0, fz1 = FARM
        # the south side: rails all along but one patched stretch of electric wire (see _wire_patch); the collider
        # still runs the whole way (co-op swaps it for two when the patch is cut)
        px0, px1 = SOUTH_PATCH
        self.wood_fence(fx0, fz0, px0, fz0, h=1.8, collide=False)
        self.wood_fence(px1, fz0, fx1, fz0, h=1.8, collide=False)
        self.phys.add_box(fx0, fx1, fz0 - 0.2, fz0 + 0.2, 0, 1.8 + 0.4, sight=False)
        self._wire_patch(px0, px1, fz0)
        self.wood_fence(fx0, fz0, fx0, fz1, h=1.8)
        # the east side, past the silo, has a stretch that's given way: the top rail's snapped and hangs down,
        # the middle one sags, the post between leans out. It's still too high to hop, but it's the one low bit
        # of the whole fence: with a few bales stacked against it a cow could climb over (co-op level 2)
        bz0, bz1 = EAST_BREAK
        self.wood_fence(fx1, fz0, fx1, bz0, h=1.8, collide=False)
        self.wood_fence(fx1, bz1, fx1, fz1, h=1.8, collide=False)
        self.phys.add_box(fx1 - 0.2, fx1 + 0.2, fz0, bz0, 0, 2.2, sight=False)
        self.phys.add_box(fx1 - 0.2, fx1 + 0.2, bz1, fz1, 0, 2.2, sight=False)
        self.colliders["east_break"] = self.phys.add_box(fx1 - 0.2, fx1 + 0.2, bz0, bz1, 0, 2.2, sight=False)
        self._broken_fence(fx1, bz0, bz1)
        self.wood_fence(fx0, fz1, -4.5, fz1, h=1.8)
        self.wood_fence(4.5, fz1, fx1, fz1, h=1.8)
        # the gate: two posts on stone feet, a beam across them, and the farm's sign hung off it on chains: one board,
        # painted both sides (there used to be two pictures half a metre apart with nothing between them)
        for gx in (-4.6, 4.6):
            self.box("wood_dark", (gx, 3.95, GATE_Z), (0.5, 7.9, 0.5), collide=True)
            self.mb("stone").box((gx, 0.35, GATE_Z), (0.78, 0.7, 0.78))
            self.mb("white").box((gx, 7.95, GATE_Z), (0.62, 0.1, 0.62), color=(0.2, 0.17, 0.15, 1))
            s = 1 if gx < 0 else -1
            self.mb("wood_dark").box((gx + s * 0.75, 6.95, GATE_Z), (0.2, 1.75, 0.2), rot=(0, 0, -s * 45))      # a brace
        self.box("wood_dark", (0, 7.62, GATE_Z), (10.2, 0.4, 0.36))
        self.mb("wood_dark").box((0, 5.94, GATE_Z), (6.66, 2.56, 0.2))
        for gx in (-2.6, 2.6):
            self.mb("metal").cylinder((gx, 7.3, GATE_Z), 0.035, 0.26, color=(0.4, 0.4, 0.42, 1), segs=6)
        self.sign("sign_farm", (0, 5.94, GATE_Z - 0.13), (6.5, 2.4), rot_y=0)
        self.sign("sign_farm", (0, 5.94, GATE_Z + 0.13), (6.5, 2.4), rot_y=180)
        # cattle grid
        # the pit under the bars: its top 1.5 cm above the ground (flush with it, under the gate sign, the grass and
        # the black flickered through each other)
        self.mb("white").box((0, -0.035, 82.5), (8.6, 0.1, 4.0), color=(0.08, 0.08, 0.08, 1))
        for k in range(14):
            self.mb("metal").box((-4.2 + k * 0.645, 0.04, 82.5), (0.12, 0.08, 4.0))
        self.colliders["cattle_grid"] = self.phys.add_box(-4.3, 4.3, 80.6, 84.4, 0, 1.6, sight=False, tag="grid")
        self.add_ia("cattle_grid", (0, 0.3, 82.5), 2.0, "Cattle grid", reach=3.5)
        self.spawns["grid_south"] = (0, 0, 78, 0)
        # outside: road sign + mailbox
        # (the post stops under the sign: it used to go up through the words, seen from the road)
        self.box("wood_dark", (7, 0.895, 100), (0.15, 1.79, 0.15))
        self.sign_board("road_sign", (7, 2.4, 100), (2.4, 1.2), both=True, wood="metal", color=(0.6, 0.63, 0.65, 1))
        self.add_ia("road_sign", (7, 2.3, 100), 1.2, "Road sign", reach=4)
        self.box("wood_dark", (6, 0.6, 88.5), (0.12, 1.2, 0.12))
        self.mb("white").box((6, 1.3, 88.5), (0.4, 0.35, 0.6), color=(0.3, 0.35, 0.4, 1))
        self.add_ia("mailbox", (6, 1.3, 88.5), 0.4, "Mailbox")

    def build_yard_props(self):
        # a pile of planks, three to a layer, on two bearers (it was five planks 6 cm off the ground: with shadows on, it hovered)
        for bx in (-8.8, -7.2):
            self.mb("wood_dark").box((bx, 0.02, -40), (0.1, 0.08, 0.78), uv_rect=(0.03, 0, 0.22, 1))
        for k in range(4):
            for j in range(3 if k < 3 else 2):
                n = k * 3 + j
                # (each in the grain of one board of the picture: a plank with seams across it looked like a row of bricks)
                self.mb("wood").box((-8 + (n * 37 % 11 - 5) * 0.018, 0.089 + k * 0.06, -40.25 + j * 0.25 + (n * 23 % 7 - 3) * 0.004),
                                    (0.22, 0.06, 2.4 - (n % 4) * 0.05), rot=(0, 90 + (n * 29 % 9 - 4) * 0.35, 0),
                                    color=(0.88 + n % 3 * 0.06,) * 3 + (1,), uv_rect=(n % 4 / 4 + 0.03, 0, n % 4 / 4 + 0.22, 1))
        self.phys.add_box_c(-8, -40, 2.6, 1.0, 0, 0.6)
        self.add_ia("woodpile", (-8, 0.5, -40), 1.2, "Lumber pile")
        # windmill
        wx, wz = WINDMILL
        self.phys.add_box_c(wx, wz, 2.0, 2.0, 0, 10)
        windmill_tower(self.mb("white"), wx, wz)
        self.windmill_rotor = Entity(position=(wx, WINDMILL_HUB, wz - WINDMILL_REACH))
        rm = MeshBuilder()
        windmill_wheel(rm)
        Entity(parent=self.windmill_rotor, model=rm.build(), texture=tex("white"), shader=FARM_SHADER)
        self.add_ia("windmill", (wx, 1.5, wz), 1.2, "Windmill")
        # silo
        sx, sz = SILO
        self.mb("metal").cylinder((sx, 0, sz), 3.5, 14, segs=20, uv_density=0.4)
        self.mb("metal").sphere((sx, 14, sz), 3.5, segs=20, rings=10, scale=(1, 0.5, 1))
        self.phys.add_circle(sx, sz, 3.6, 0, 16)
        self.add_ia("silo", (sx - 3.2, 1.5, sz), 1.5, "Silo")
        # garden gnome + flowerbed by the house corner
        self.flowers(38.2, 43.8, 21.2, 26.8, 40, bed=True)
        # three big gnomes (a cow looking straight ahead can see them): one fisherman with a fish on his line, one
        # with a bare hook, one with a lantern. Which stands where is decided per playthrough (DayScripts), and
        # Chuck's Friday note says which one has the key in him.
        self.gnome_spots = [(39.4, 23.2), (41.1, 25.4), (42.8, 23.0)]
        self.gnome_ents = {}
        for kind in ("fish", "empty", "lantern"):
            e = Entity(position=(0, -20, 0), rotation_y=200, scale=1.5)
            Entity(parent=e, model=self._gnome_mesh(kind).build(), texture=tex("white"), shader=FARM_SHADER)
            self.gnome_ents[kind] = e
        for i, (gx, gz) in enumerate(self.gnome_spots):
            self.phys.add_circle(gx, gz, 0.35, 0, 1.3)
            self.add_ia(f"gnome_{i}", (gx, 0.7, gz), 0.5, "Garden gnome", text_key=None)
        # pickup truck parked by the house
        self.pickup = models.pickup_model(position=(74, 0, 36), rotation_y=180)
        # (the model is PICKUP_SCALE times its drawn size: 2.5 m wide, 6 m long, 2.6 m tall)
        S = models.PICKUP_SCALE
        self.colliders["pickup"] = self.phys.add_box_c(74, 36 + 0.36 * S, 2.0 * S, 4.75 * S, 0, 2.0 * S)
        # (and the way he leaves it when he's come back for his shoes)
        x, z = lorry.NOSE_IN
        self.colliders["pickup_in"] = self.phys.add_box_c(x, z - 0.36 * S, 2.0 * S, 4.75 * S, 0, 2.0 * S)
        self.colliders["pickup_in"].enabled = False
        self.add_ia("pickup", (74, 1.2, 36), 1.8, "Pickup truck", reach=3.0)
        # power poles along the driveway
        for pz in (40, 60, 80):
            self.mb("wood_dark").cylinder((5.5, 0, pz), 0.15, 7.5, segs=6)
            self.mb("wood_dark").box((5.5, 7.2, pz), (1.6, 0.12, 0.12))
        # misc junk near the barn: barrels
        for (bx, bz) in [(8.5, -12.5), (9.2, -11.6), (35.5, -8)]:
            self.mb("metal_rust").cylinder((bx, 0, bz), 0.4, 1.0, segs=10)
            self.phys.add_circle(bx, bz, 0.42, 0, 1.0)
        self.hay_bale(-4, 0, -12, 90)
        self.hay_bale(-4, 0.9, -12, 90)
        self.hay_bale(-1.5, 0, -12, 90)
        self.hay_bale(36, 0, -16, 0)
        self.hay_bale(13, 0, 18, 90)
        # tall grass / bushes outside for hiding
        self.tall_grass(-17.5, -13.5, -28, -16)
        self.tall_grass(-17.4, -12, -70, -62)
        self.tall_grass(6.5, 9.4, 3, 12)
        self.tall_grass(28, 33, -30, -26)
        self.tall_grass(69, 72, 30, 34)
        self.tall_grass(44, 49.5, 27.6, 29.6)
        for (bx, bz, r) in [(-14, -63, 1.3), (-15.5, -70, 1.1), (7, 13, 1.0), (70.5, 29, 1.1), (45, 26.5, 1.0)]:
            self.shrub(bx, bz, r)

    def build_scenery(self):
        random.seed(12)
        self.outer_trees = []       # (x, z): nothing stops you walking through them, but the herd goes round
        # trees along the outer fence and scattered outside
        for i in range(70):
            side = random.randrange(4)
            if side == 0:
                x, z = random.uniform(-95, 95), random.uniform(-95, -84)
            elif side == 1:
                x, z = random.uniform(-100, -86), random.uniform(-90, 95)
            elif side == 2:
                x, z = random.uniform(86, 100), random.uniform(-90, 95)
            else:
                x, z = random.choice([random.uniform(-95, -12), random.uniform(12, 95)]), random.uniform(90, 100)
            self.tree(x, z + 0, random.uniform(0.9, 1.6), collide=False, kind=random.choice(["round", "round", "pine"]))
            self.outer_trees.append((x, z))
        for i in range(90):
            a = random.uniform(0, 6.28)
            r = random.uniform(120, 250)
            x, z = math.sin(a) * r, math.cos(a) * r
            if abs(x) < 10 and z > 80:
                continue
            self.outer_trees.append((x, z))
            h = terrain_h(x, z)
            s = random.uniform(1.2, 2.2)
            kind = random.choice(["round", "pine"])
            ht = 3.2 * s
            self.mb("bark").cylinder((x, h - 0.5, z), 0.3 * s, ht, segs=6)
            if kind == "round":
                self.mb("leaves").sphere((x, h + ht + 1.0 * s, z), 2.0 * s, segs=7, rings=5, uv_density=0.4)
            else:
                self.mb("leaves").cone((x, h + ht * 0.5, z), 2.0 * s, 4.5 * s, segs=7)
        # a few trees inside the farm
        for (x, z, s) in [(-4, 45, 1.3), (20, 40, 1.1), (35, 45, 1.4), (78, 60, 1.5), (-40, 30, 1.6), (-60, 40, 1.2),
                          (-30, 60, 1.4), (30, 70, 1.3), (60, 70, 1.2), (-70, 70, 1.5), (-20, 20, 1.2), (78, -10, 1.3),
                          (78, -60, 1.4), (20, -60, 1.3), (0, -70, 1.2), (-10, -55, 1.1)]:
            self.tree(x, z, s)
        self.grass_tufts(-80, 80, 10, 85, 220)
        self.grass_tufts(-16, 80, -78, -46, 120)
        self.flowers(-78, 80, 10, 85, 80)

    def build_zones(self):
        P = self.phys
        P.add_zone("pasture", *PASTURE)
        P.add_zone("cowshed", *COWSHED)
        P.add_zone("shed", *SHED)
        P.add_zone("barn", *BARN)
        P.add_zone("loft", BARN[0], BARN[1], 4, BARN[3], y0=2.5)
        P.add_zone("coop", *COOP_RUN)
        P.add_zone("house", *HOUSE)
        P.add_zone("porch", 50, 62, 26, 30)
        P.add_zone("processing", *PROC)
        P.add_zone("farm", *FARM)
        P.add_zone("gate_area", -8, 8, 70, 90)
        # footstep surfaces
        for r in [(-3.5, 3.5, 30, 300), (3.5, 58, 20, 26), (68, 78, 24, 44), (-16, 40, -46, -12), (-3.5, 3.5, -12, 30),
                  (40, 56, -46, -30), (-30, -18, -40, -28), (-60, -44, -18, -12), (BARN[0], BARN[1], BARN[2], BARN[3]),
                  COOP_RUN]:
            P.add_zone("surf_dirt", *r)
        P.add_zone("surf_hay", *COWSHED)
        P.add_zone("surf_wood", *SHED)

    def build_dynamic(self):
        g = self.g
        # pasture gate (hinge at the south end, swings east into the yard)
        gx, gz0, gz1 = GATE_PASTURE

        def gate_model(mb, length, height):
            for yy in (0.3, 0.75, 1.2):
                mb.box((0.0, yy, length / 2), (0.08, 0.1, length), color=(0.7, 0.72, 0.75, 1))
            for k in range(5):
                mb.box((0, 0.7, k * length / 4), (0.08, 1.3, 0.08), color=(0.7, 0.72, 0.75, 1))
            # diagonal brace, bottom rail to top rail, corner to corner
            rise = 1.2 - 0.3
            mb.box((0, 0.75, length / 2), (0.06, 0.08, math.hypot(length, rise)), color=(0.7, 0.72, 0.75, 1),
                   rot=(math.degrees(math.atan2(rise, length)), 0, 0))
        self.doors["pasture_gate"] = Door(self, "pasture_gate", (gx, gz0), gz1 - gz0, along="z", sign=1, height=1.45,
                                          texture="white", open_angle=100, model_fn=gate_model)
        self.add_ia("pasture_gate", (gx + 0.3, 1.0, gz1 - 0.6), 0.7, "Pasture gate", text_key=None).text = [
            "The pasture gate. The bolt's on the outside, where a cow can't reach it."]
        # shed door (east wall, hinge at south end)
        self.doors["shed_door"] = Door(self, "shed_door", (SHED[1], -22.8), 1.6, along="z", sign=1, height=2.3,
                                       texture="wood_dark", open_angle=100, trim=1)
        self.door_case("z", SHED[1] + 0.125, -22.8, -21.2, 0.0, 2.3)
        self.add_ia("shed_door", (SHED[1] + 0.2, 1.2, -22.0), 0.7, "Shed door")
        # loose board in the back wall
        self.shed_board = Entity()
        bm = MeshBuilder()
        for k in range(3):
            bm.box((SHED[0], 1.0, -22.95 + 0.25 + k * 0.53), (0.12, 2.0, 0.5), color=(0.95 - k * 0.05, 0.9, 0.85, 1),
                   rot=(0, 0, 3 - k * 2))
        Entity(parent=self.shed_board, model=bm.build(), texture=tex("wood"), shader=FARM_SHADER)
        # their backs, inside: dark like the wall round them (the one lot of boards had the sun on it in there)
        bm = MeshBuilder()
        for k in range(3):
            bm.box((SHED[0] + 0.12, 1.0, -22.95 + 0.25 + k * 0.53), (0.05, 2.0, 0.5), color=(1.0 - k * 0.06, 1, 1, 1),
                   rot=(0, 0, 1.6 - k))
        Entity(parent=self.shed_board, model=bm.build(), texture=tex("wood_dark"), shader=FARM_SHADER)
        self.colliders["shed_board"] = self.phys.add_box(SHED[0] - 0.12, SHED[0] + 0.12, -23.0, -21.4, 0, 2.0)
        self.add_ia("shed_board", (SHED[0] - 0.2, 1.0, -22.2), 0.7, "Loose board", text_key=None).text = [
            "One of the boards back here is loose. A good headbutt would do it... but it would be LOUD."]
        # ...and once it's knocked in, it lies on the shed floor (shown by DayScripts.fallen_board)
        self.add_ia("shed_plank", (SHED[0] + 1.1, 0.2, -22.2), 0.9, "Fallen shed board", text_key=None,
                    enabled=False).text = [
            "The board you knocked out of the back wall. It's long and flat, and Chuck hasn't been round "
            "the back since."]
        # barn doors
        bx0 = BARN[0]

        def slab(mb, length, height):
            # the outer (red) half; Door adds the brown inner half (they were red right through, and from inside the
            # barn that red showed through the windows)
            mb.box((length / 2, height / 2, -0.03), (length, height, 0.06), color=(1, 1, 1, 1), uv_density=0.4)
        self.doors["barn_left"] = Door(self, "barn_left", (18, BARN[2]), 4.0, along="x", sign=1, height=5.0,
                                       texture="barn_red", open_angle=105, model_fn=slab, tex_in="wood_dark", trim=-1)
        self.doors["barn_right"] = Door(self, "barn_right", (26, BARN[2]), 4.0, along="x", sign=-1, height=5.0,
                                        texture="barn_red", open_angle=-105,
                                        model_fn=_slab_neg, tex_in="wood_dark", trim=-1)
        self.add_ia("barn_door", (22, 1.6, BARN[2] - 0.3), 1.6, "Barn doors")
        def side_slab(mb, length, height):       # outer half, outside is -x
            mb.box((-0.03, height / 2, length / 2), (0.06, height, length), color=(1, 1, 1, 1), uv_density=0.6)
        self.doors["barn_side"] = Door(self, "barn_side", (bx0, -0.4), 2.2, along="z", sign=1, height=2.4,
                                       texture="barn_red", open_angle=-100, model_fn=side_slab, tex_in="wood_dark", trim=-1)
        # ... and a white frame round it on the wall (Ethan: "the barn door should be more obvious")
        self.door_case("z", bx0 - 0.175, -0.4, 1.8, 0.0, 2.4)
        self.add_ia("barn_side", (bx0 - 0.2, 1.2, 0.7), 0.7, "Side door", text_key=None).text = [
            "The barn's side door. Chuck's never once locked it."]
        # house doors
        self.doors["front_door"] = Door(self, "front_door", (55.2, HOUSE[2]), 1.6, along="x", sign=1, height=2.3,
                                        y0=HOUSE_Y, texture="white", color=HOUSE_DOOR, open_angle=-100, trim="house")
        self.door_case("x", HOUSE[2] - 0.15, 55.2, 56.8, HOUSE_Y, 2.3)
        self.add_ia("front_door", (56, HOUSE_Y + 1.2, HOUSE[2] - 0.2), 0.7, "Front door")
        self.doors["back_door"] = Door(self, "back_door", (HOUSE[1], 40.2), 1.6, along="z", sign=1, height=2.3,
                                       y0=HOUSE_Y, texture="white", color=HOUSE_DOOR, open_angle=100, trim="house")
        self.door_case("z", HOUSE[1] + 0.15, 40.2, 41.8, HOUSE_Y, 2.3)
        self.add_ia("back_door", (HOUSE[1] + 0.2, HOUSE_Y + 1.2, 41.0), 0.7, "Back door")
        # coop gate
        self.doors["coop_gate"] = Door(self, "coop_gate", (COOP_RUN[0], -36.2 + COOP_DZ), 2.4, along="z", sign=1, height=1.3,
                                       texture="fence_wood", open_angle=-95)
        self.add_ia("coop_gate", (COOP_RUN[0] - 0.2, 0.8, -35 + COOP_DZ), 0.7, "Coop gate", text_key=None).text = [
            "The gate to the chicken run. A sign: 'BEWARE OF ROOSTER'. Underneath, in smaller letters: 'SERIOUSLY'."]
        # main gate leaves (chained)

        def leaf(mb, length, height):
            for yy in (0.4, 1.0, 1.6):
                mb.box((length / 2, yy, 0), (abs(length), 0.12, 0.1), color=(0.75, 0.77, 0.8, 1))
            for k in range(5):
                mb.box((k * length / 4, 1.0, 0), (0.1, 1.9, 0.1), color=(0.75, 0.77, 0.8, 1))
        self.doors["main_left"] = Door(self, "main_left", (-4.35, GATE_Z), 4.3, along="x", sign=1, height=2.0,
                                       texture="white", open_angle=-100, model_fn=leaf)
        self.doors["main_right"] = Door(self, "main_right", (4.35, GATE_Z), 4.3, along="x", sign=-1, height=2.0,
                                        texture="white", open_angle=100, model_fn=lambda mb, L, h: leaf(mb, -L, h))
        self.chain = Entity()
        cm = MeshBuilder()
        gate_chain(cm, 0.0, 1.16, GATE_Z)
        Entity(parent=self.chain, model=cm.build(), texture=tex("white"), shader=FARM_SHADER)
        self.add_ia("main_gate", (0, 1.0, GATE_Z - 0.3), 1.5, "Main gate")
        # tractor (parked in the barn)
        self.tractor = models.tractor_model(position=(22, 0, 1), rotation_y=180)
        self.colliders["tractor"] = self.phys.add_box_c(22, 1.2, 2.4, 4.4, 0, TRACTOR_TOP, tag="climb")
        self.tractor_floor = self.phys.add_floor(20.8, 23.2, -1.0, 3.4, TRACTOR_TOP, surface="wood")
        self.add_ia("tractor", (22, 1.4, 1.5), 1.6, "Tractor", reach=3.0,
                    follow=lambda: (self.tractor.x, 1.4, self.tractor.z))
        # crates to nudge about: one in the shed, one in the hayloft
        self.pushables["shed_crate"] = Pushable(self, "shed_crate", (SHED_CRATE[0], 0.0, SHED_CRATE[1]),
                                                zone="shed")
        self.pushables["loft_crate"] = Pushable(self, "loft_crate", (LOFT_CRATE[0], LOFT_Y, LOFT_CRATE[1]),
                                                zone="loft")
        # the plant's back door (locked: a keypad)
        self.doors["plant_back"] = Door(self, "plant_back", (PROC[1] + 0.2, PLANT_BACK - 0.7), 1.4, along="z",
                                        sign=1, height=2.25, texture="metal", open_angle=100)
        self.add_ia("plant_back", (PROC[1] + 0.35, 1.2, PLANT_BACK), 0.6, "Staff door")
        self.build_deer_stand()
        # wind chimes on the porch
        self.chimes = models.item_model("chimes", position=(58.5, HOUSE_Y + 2.25, 27.2))
        # a string up to the underside of the porch roof (which is at about y + 2.48 here)
        cord = MeshBuilder().cylinder((0, 0.12, 0), 0.006, 0.13, color=(0.85, 0.82, 0.75, 1), segs=4)
        Entity(parent=self.chimes, model=cord.build(), texture=tex("white"), shader=FARM_SHADER)
        self.add_ia("chimes", (58.5, HOUSE_Y + 2.15, 27.2), 0.4, "Wind chimes", reach=3.2)

    def nav_points(self):
        """The nav graph's waypoints (the cover is kept off them, so no hay stack lands on one)."""
        Y = HOUSE_Y
        L = LOFT_Y
        return [
            # pasture
            (-22, 0, -35), (-30, 0, -30), (-40, 0, -40), (-50, 0, -25), (-52, 0, -15), (-52, 0, -6), (-30, 0, -55),
            (-60, 0, -45), (-35, 0, -20), (-45, 0, -68), (-65, 0, -20), (-70, 0, -60), (-30, 0, -70), (-35, 0, -10),
            # yard
            (-14, 0, -35), (-2, 0, -22), (-7, 0, -22), (0, 0, -30), (-8, 0, -44), (0, 0, -10), (14, 0, -14),
            (22, 0, -14), (22, 0, -7), (15, 0, 3), (29, 0, 5), (31.4, 0, -7.5), (5.5, 0, 0.7), (12.5, 0, 0.7),
            (30, 0, -20), *[(cx_, 0, cz_) for cx_, cz_ in (coop_at(32, -35), coop_at(38, -35), coop_at(45, -38),
                                                coop_at(46, -26))], (0, 0, 10), (0, 0, 30),
            (0, 0, 50), (0, 0, 75), (0, 0, 80), (20, 0, 23), (40, 0, 18), (56, 0, 23), (56, Y, 28),
            (56, Y, 32), (50, Y, 35), (KX, Y, 34.9), (63.5, Y, 37), (48.9, Y, 39.2), (51.2, Y, 38.9), (48.9, Y, 41),
            (57, Y, 41),
            (62.9, Y, 38.5), (64.9, Y, 41), (47.9, Y, 43.5), (48, Y, 45), (56.9, Y, 43.5), (56.5, Y, 44.8),
            (61.0, Y, 43.4), (64.9, Y, 43.5), (65.5, Y, 45.0), (70, 0, 41), (74, 0, 32), (70, 0, 25), (54, 0, -28), (49.5, 0, -47), (40, 0, -12), (-14, 0, -22), (-14, 0, -66), (-8, 0, -60), (8, 0, -40), (20, 0, -30),
            # round the barn's front corners, clear of its doors when they stand open (without these he went 60 m round by
            # the yard to get from the doorway to the barn's east side)
            (28.5, 0, -17), (15.5, 0, -17), (7, 0, -13),
            (-17, 0, 0), (-20, 0, 10), (60, 0, -20), (78, 0, 20), (40, 0, 55), (-40, 0, 20), (-10, 0, 60),
            # loft
            (31.4, L, 5.2), (25, L, 8), (18, L, 8), (13, L, 9),
            # either side of the moo-hole, the pasture gate, the shed's back wall and the cattle grid
            (-21, 0, -66.1), (-15, 0, -66.1), (-21, 0, -35), (-15, 0, -35), (-16, 0, -22.2),
            (-52.5, 0, 0.6), (-52.5, 0, 7.0),
            (0, 0, 88), (0, 0, 100), (0, 0, 130),
        ]

    def build_nav(self):
        L = LOFT_Y
        nodes = self.nav_points()
        self.nav_nodes = nodes
        n = len(nodes)
        edges = {i: [] for i in range(n)}
        # Openings (doors, gates, the moo-hole...) are built open so edges can pass through them;
        # find_path skips an edge while any opening it crosses is shut.
        gates = {k: d.col for k, d in self.doors.items()}
        for k in ("moohole", "shed_board", "cattle_grid", "cowshed_back"):
            if k in self.colliders:
                gates[k] = self.colliders[k]
        saved = {k: c.enabled for k, c in gates.items()}
        for c in gates.values():
            c.enabled = False
        self.edge_gates: dict[tuple, list] = {}
        self.edge_leaves: dict[tuple, list] = {}        # the open doors in an edge's way: skipped while they stand open
        doors = list(self.doors.values())
        for d in doors:
            d.leaf.turn(d.open_angle - (0.0 if d.along == "x" else 90.0), d.sign)
            d.leaf.enabled = False
        for i in range(n):
            for j in range(i + 1, n):
                a, b = nodes[i], nodes[j]
                if abs(a[1] - b[1]) > 0.5 and not (a[1] >= L - 0.1 and b[1] >= L - 0.1):
                    continue
                d = math.dist((a[0], a[2]), (b[0], b[2]))
                if d > 45:
                    continue
                if self._segment_clear(a, b):
                    edges[i].append(j)
                    edges[j].append(i)
                    crossed = [c for c in gates.values() if _seg_hits_box(a, b, c, 0.45)]
                    if crossed:
                        self.edge_gates[(i, j)] = crossed
                        self.edge_gates[(j, i)] = crossed
                    in_way = [d.leaf for d in doors if d.leaf.y0 < max(a[1], b[1]) + 1.7 and
                              _seg_near_leaf(a, b, d.leaf, 0.45)]
                    if in_way:
                        self.edge_leaves[(i, j)] = self.edge_leaves[(j, i)] = in_way
        for k, c in gates.items():
            c.enabled = saved[k]
        for d in doors:
            d._swing()
        # the ramp
        ib = nodes.index((31.4, 0, -7.5))
        it = nodes.index((31.4, L, 5.2))
        edges[ib].append(it)
        edges[it].append(ib)
        self.ramp_ends = (nodes[ib], nodes[it])
        self.nav_edges = edges

    def nav_avoid(self, x, z, r):
        """Something round that's been stood on the farm since the nav graph was built (a heap of buckets): no edge goes through
        it any more. Chuck used to walk into the buckets by the tool shed, and round them with his shoulder to them."""
        N = self.nav_nodes
        for i, js in self.nav_edges.items():
            for j in list(js):
                (ax, ay, az), (bx, by, bz) = N[i], N[j]
                dx, dz = bx - ax, bz - az
                k = max(0.0, min(1.0, ((x - ax) * dx + (z - az) * dz) / max(1e-6, dx * dx + dz * dz)))
                if min(ay, by) < 0.5 and math.hypot(ax + dx * k - x, az + dz * k - z) < r + 0.45:
                    js.remove(j)

    def _segment_clear(self, a, b, r=0.45):
        d = math.dist((a[0], a[2]), (b[0], b[2]))
        steps = max(1, int(d / 0.4))
        y = min(a[1], b[1])
        for k in range(steps + 1):
            t = k / steps
            x = a[0] + (b[0] - a[0]) * t
            z = a[2] + (b[2] - a[2]) * t
            yy = a[1] + (b[1] - a[1]) * t
            if self.phys.blocked_at(x, z, r, yy + 0.1, 1.7):
                return False
            if in_pond(x, z, 0.5):
                return False
        return True

    def nearest_node(self, p, y_hint=None):
        """The nearest nav node you can walk straight to (any within 3 m counts). Nodes are tried nearest first, so
        the line-of-sight test (a few hundred collision probes for a long line) runs on a handful of them, not on
        every node that happened to be nearer than the best so far in list order: that made one path search take
        tens of milliseconds, a visible hitch whenever Chuck or a cow re-planned. Same answer as before: the
        nearest node passing the test, the earlier one on a tie."""
        px, pz = p[0], p[2]
        cands = []
        for i, nd in enumerate(self.nav_nodes):
            if y_hint is not None and abs(nd[1] - y_hint) > 1.5:
                continue
            cands.append((math.dist((px, pz), (nd[0], nd[2])), i))
        cands.sort()
        for d, i in cands:
            nd = self.nav_nodes[i]
            if d < 3 or self._segment_clear((px, nd[1], pz), nd):
                return i
        best, bd = None, 1e9
        for i, nd in enumerate(self.nav_nodes):
            d = math.dist((px, pz), (nd[0], nd[2])) + abs(nd[1] - (y_hint or 0)) * 10
            if d < bd:
                best, bd = i, d
        return best

    def find_path(self, start, goal, through=(), check_legs=False):
        """A* on the nav graph; returns list of (x,y,z) waypoints ending at goal.
        through: door keys the walker opens for himself, so a shut one doesn't block the route.
        check_legs: the nav graph is built for the story farm, and a co-op level adds things of its own (level 1's
        hay stacked by the shed) that some of its edges now run through. A walker sent along one of those walked
        into the hay, gave up on the waypoint, was sent the same way again, and stood there for good (Chuck, in
        co-op). With this set, each leg between nodes is walked for collisions and a blocked edge is left out and
        the search run again; blocked and clear edges are remembered until a collider is added or removed."""
        if self._segment_clear(start, goal) and abs(start[1] - goal[1]) < 0.5:
            return [goal]
        s = self.nearest_node(start, start[1])
        t = self.nearest_node(goal, goal[1])
        if s is None or t is None:
            return [goal]
        banned = set()
        if check_legs:
            self._leg_cache()
            banned = set(self._legs_bad)        # edges already found blocked since the last collider change
        for _ in range(40 if check_legs else 1):
            path = self._astar(s, t, through, banned)
            if path is None:
                return [goal]
            if not check_legs:
                break
            bad = [(path[k], path[k + 1]) for k in range(len(path) - 1) if not self._leg_clear(path[k], path[k + 1])]
            if not bad:
                break
            banned.update(bad)
            banned.update((b, a) for a, b in bad)
        N = self.nav_nodes
        path = [N[i] for i in path]
        # already partway up (or down) the barn ramp: don't walk back to the ramp end behind you first. (Following
        # someone re-plans every couple of metres, and Archimoodes kept being sent back down to the bottom node.)
        if len(path) > 1 and 29.5 <= start[0] <= 33.4 and -6.0 <= start[2] <= 4.0 and \
                (path[0], path[1]) in (self.ramp_ends, self.ramp_ends[::-1]):
            path = path[1:]
        # smooth: skip the first node if we can see the second one
        if len(path) > 1 and self._segment_clear(start, path[1]) and abs(start[1] - path[1][1]) < 0.5:
            path = path[1:]
        if len(path) > 1 and self._segment_clear(path[-2], goal) and abs(path[-2][1] - goal[1]) < 0.5:
            path = path[:-1]
        path.append(goal)
        return path

    def _leg_clear(self, a, b):
        """One nav edge (node indices) walked for collisions. A leg that crosses a door or gate is left to the gate
        rule in _astar. A clear leg is remembered until a collider is added or removed (phys.rev), or
        clear_leg_cache (something moved in place)."""
        if (a, b) in self.edge_gates:
            return True
        self._leg_cache()
        if (a, b) in self._legs_ok:
            return True
        if (a, b) in self._legs_bad:
            return False
        N = self.nav_nodes
        ok = self._segment_clear(N[a], N[b], r=0.4)
        (self._legs_ok if ok else self._legs_bad).update(((a, b), (b, a)))
        return ok

    def _leg_cache(self):
        rev = getattr(self.phys, "rev", 0)
        if self.__dict__.get("_legs_rev") != rev:
            self.clear_leg_cache()
            self._legs_rev = rev

    def clear_leg_cache(self):
        self._legs_ok, self._legs_bad = set(), set()

    def _astar(self, s, t, through, banned):
        """Node indices from s to t, or None. Skips an edge while a shut opening on it isn't one of through, and any
        edge in banned."""
        N = self.nav_nodes
        openq = [(0, s)]
        came = {s: None}
        cost = {s: 0}
        while openq:
            _, cur = heapq.heappop(openq)
            if cur == t:
                break
            for nb in self.nav_edges[cur]:
                blockers = self.edge_gates.get((cur, nb))
                if blockers and any(b.enabled and b.tag not in through for b in blockers):
                    continue
                if any(lf.enabled for lf in self.edge_leaves.get((cur, nb), ())):
                    continue
                if (cur, nb) in banned:
                    continue
                c = cost[cur] + math.dist(N[cur], N[nb])
                if nb not in cost or c < cost[nb]:
                    cost[nb] = c
                    came[nb] = cur
                    heapq.heappush(openq, (c + math.dist(N[nb], N[t]), nb))
        if t not in came:
            return None
        out = []
        cur = t
        while cur is not None:
            out.append(cur)
            cur = came[cur]
        out.reverse()
        return out

    # ------------------------------------------------------------------
    def update(self, dt):
        self.t += dt
        for d in self.doors.values():
            d.update(dt)
        for it in self.items.values():
            it.update(dt)
        self.windmill_rotor.rotation_z += dt * 40
        self.pond.set_shader_input("texture_offset", (self.t * 0.01, self.t * 0.006))
        self.chimes.rotation_z = math.sin(self.t * 1.3) * 4
        for pb in self.pushables.values():
            pb.update(dt)


def _seg_near_leaf(a, b, leaf, r):
    """Does the XZ segment a->b pass within r of the open door?"""
    n = max(1, int(math.dist((a[0], a[2]), (b[0], b[2])) / 0.2))
    return any(math.hypot(*leaf.off(a[0] + (b[0] - a[0]) * k / n, a[2] + (b[2] - a[2]) * k / n)) < r + leaf.half
               for k in range(n + 1))


def _seg_hits_box(a, b, box, r=0.0):
    """Does the XZ segment a->b pass within r of the box?"""
    x0, x1, z0, z1 = box.x0 - r, box.x1 + r, box.z0 - r, box.z1 + r
    t0, t1 = 0.0, 1.0
    for p, d, lo, hi in ((a[0], b[0] - a[0], x0, x1), (a[2], b[2] - a[2], z0, z1)):
        if abs(d) < 1e-9:
            if p < lo or p > hi:
                return False
            continue
        ta, tb = (lo - p) / d, (hi - p) / d
        if ta > tb:
            ta, tb = tb, ta
        t0, t1 = max(t0, ta), min(t1, tb)
        if t0 > t1:
            return False
    return True


def _slab_neg(mb, length, height):
    mb.box((-length / 2, height / 2, -0.03), (length, height, 0.06), color=(1, 1, 1, 1), uv_density=0.4)
