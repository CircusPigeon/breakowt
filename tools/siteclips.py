"""The clips and stills on the Breakowt page of Ethan's site (projects/breakowt/clips and shots), from the game itself.

    python -B tools/trailer.py OUT.mp4 --work WORK          first: most of them are cut from the trailer's shots
    python -B tools/siteclips.py OUT_DIR --trailer WORK     clips/NAME.mp4 and .jpg, shots/NAME.jpg, the posters
    python -B tools/siteclips.py OUT_DIR tractor note       just these (they're recorded here, not cut)

Clips are 960x540 at 30 fps (the hero's 1280x720), silent, made to loop; the .jpg is the poster the page shows before
one plays, a frame from its middle. Record on a machine with the game's own fonts (Windows or a Mac): in the cloud the
words come out in DejaVu, and Chuck's handwriting isn't handwriting.

Recorded here:
    tractor   Sunday before sunrise: the cow at the wheel of Chuck's tractor, up the drive past the barn
    charge    Chuck running at the stopped tractor with his pitchfork
    telephone the herd lying down to wait for a rooster
    note      Chuck's planner; planner: COWS.XLS on his computer; email: the reply to Dale (documents, close up)
    plant     a still: the herd in the pasture on Thursday, under a grey sky
"""
from __future__ import annotations

import math
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import film  # noqa: E402
import harness  # noqa: E402
import trailer  # noqa: E402
import trailer_scenes as scenes  # noqa: E402

FPS = trailer.FPS
DT = 1.0 / FPS
N = 120             # 4 s

# name: (the trailer's shot, first frame, frames); a few frames in from the shot's ends, clear of its cuts
CUTS = {"aerial": ("aerial", 3, 111), "rooster": ("cluckydides", 3, 111), "herd": ("archimoodes", 3, 111),
        "grass": ("moohole", 2, 54), "chuck": ("boss", 66, 44), "wake": ("moocrates", 3, 111),
        "truck": ("dusk_truck", 3, 111),
        "coop-over": ("herd_over", 2, 96), "coop-rope": ("herd_rope", 24, 84)}
BIG = {"aerial": (1280, 720)}
# name: (the trailer's shot, the frame)
STILLS = {"coop-trough": ("coop_trough", 40), "coop-breaker": ("coop_button", 25), "coop-cut": ("coop_cut", 6),
          "coop-legup": ("coop_legup", 58), "coop-lamp": ("coop_lamp", 60), "coop-door": ("coop_door", 60),
          "coop-ride": ("herd_moo", 60), "coop-hen": ("herd_hen", 62),
          "fight": ("boss", 153)}


def c_tractor(d, clip):
    scenes.s_tractor(d, clip, N)


def c_charge(d, clip):
    """Sunday: you've stopped the tractor on the drive and Chuck comes running at it with his pitchfork, seen from
    the seat. (The old clip had him running back and forth in front of it: tools/chuckchase.py.)"""
    from ursina import held_keys
    g = d.g
    scenes.on_day(d, 7, "d7_tractor")
    d.drive(lambda: g.story.cur == "d7_tractor" and d.ready(), 600, "the tractor step")
    # stopped halfway up the drive, facing the gate: he comes down the drive at you
    d.drive(lambda: g.vehicle is not None and g.vehicle.z > 4.0 and abs(g.vehicle.x - 1.5) < 2.5, 600,
            "the tractor halfway up the drive")
    d.plan = None
    for k in ("w", "a", "s", "d"):
        held_keys[k] = 0
    tr, f = g.vehicle, g.farmer
    held_keys["s"] = 1                  # brake
    d.idle(lambda: abs(tr.speed) < 0.3, 10, "the tractor stopped")
    held_keys["s"] = 0
    tr.speed = 0.0
    d.idle(lambda: math.hypot(f.x - tr.x, f.z - tr.z) < 15.0, 60, "Chuck on his way")
    from breakowt import models
    from breakowt.game import aim_camera
    from ursina import camera, destroy, scene
    scenes.hide_ui(g)
    # from off the tractor's flank, low, looking down Chuck's run at it: the tractor and the cow on the seat at one
    # side of the frame, Chuck coming in (he comes up the yard behind it, out of the driver's own view)
    camera.parent = scene
    g.player.snout.enabled = False
    if g.player.held:
        g.player.held.enabled = False
    cow = models.CowModel(hide="hide_brown", tag="tag_47", bell=True, pupils=[(0, 0), (0, 0)])   # as Player.body
    sx, sy, sz = tr.seat.world_position
    cow.position = (sx, sy - 1.3, sz)
    cow.rotation_y = tr.yaw
    dx, dz = f.x - tr.x, f.z - tr.z
    dl = math.hypot(dx, dz) or 1.0
    ux, uz = dx / dl, dz / dl
    px, pz = -uz, ux
    cam = (tr.x - ux * 3.5 + px * 6.5, 2.1, tr.z - uz * 3.5 + pz * 6.5)
    sm = {"look": None}

    def each(i):
        for pf in tr.puffs:
            pf.remove()
        tr.puffs = []
        cow.animate(DT, 0.0, None)
        want = (tr.x + (f.x - tr.x) * 0.6, 1.3, tr.z + (f.z - tr.z) * 0.6)
        lk = sm["look"]
        lk = want if lk is None else tuple(lk[j] + (want[j] - lk[j]) * 0.12 for j in range(3))
        sm["look"] = lk
        camera.position = cam
        aim_camera(lk)
    d.roll(clip, N, each)
    destroy(cow)


def c_telephone(d, clip):
    """Saturday: the herd's heard half a message ("Sunday, at dawn. Wait for the rooster."), and lies down to wait."""
    g = d.g
    scenes.on_day(d, 6, "d6_prep")
    d.drive(lambda: g.story.cur == "d6_prep" and d.ready(), 300, "Saturday morning")
    d.plan = None
    for _ in d.telephone(("Cassandra",)):
        d.tick()
        if scenes.says(d, "we've waited for the rooster"):
            break
    scenes.hide_ui(g)
    d.adv_after = 0.9
    d.idle_frames(30)       # the last moos over their heads have faded
    d.roll(clip, 105)
    d.adv_after = None


def snap(d, out):
    """What's on the screen, once it's settled: as a picture (and at its full size in the work folder)."""
    d.screen(True)
    for _ in range(12):
        d.rec_tick()
    import numpy as np
    from PIL import Image
    tex = d.app.win.getScreenshot()
    a = np.frombuffer(bytes(tex.getRamImageAs("RGB")), np.uint8).reshape(tex.getYSize(), tex.getXSize(), 3)[::-1]
    im = Image.fromarray(a)
    im.save(d.out_dir / f"{Path(out).stem}.png")
    d.screen(False)
    return im


# (which of the herd, x, z, which way she faces, lying down)
HERD_AT = ((0, -44.7, -40.2, 104.0, True), (1, -39.9, -39.8, 280.0, False), (2, -49.5, -32.5, 80.0, False),
           (3, -42.0, -30.5, 250.0, False), (4, -36.5, -30.5, 120.0, True), (5, -52.0, -34.5, 100.0, False))


def s_plant(d, out):
    """Thursday, before anything's happened: cows in the pasture under a grey sky, one of them lying down."""
    g = d.g
    d.start_day(4)
    scenes.freeze_story(d)
    g.set_time("overcast")
    g.farmer.set_visible(False)
    g.player.snout.enabled = False
    g.player.hold(None)

    def place():
        for i, x, z, yaw, lie in HERD_AT:
            h = g.herd[i]
            h.x, h.z, h.yaw, h.lie, h.state, h.timer = x, z, yaw, lie, "graze", 99.0
            h.model.lying_target = 1.0 if lie else 0.0
    place()
    # nobody else between the camera and them, or right behind them
    posed = [g.herd[i] for i, *_ in HERD_AT]
    away = [c for c in list(g.herd) + list(g.cows.values()) if c not in posed and -60 < c.x < -26 and -54 < c.z < -14]
    for c in away:
        c.model.enabled = False
    g.player.teleport(-43.0, 0.0, -52.0, 0.0)
    each = scenes.free_cam(d, [(0.0, (-42.6, 1.3, -46.4), (-42.3, 1.1, -38.0))])
    for _ in range(90):
        place()
        d.rec_tick()
    each(0)
    film.picture(snap(d, out), out)
    for c in away:
        c.model.enabled = True
    g.cam_attach()


def document(d, day, title, out, crop=None):
    """One of the game's documents, open on screen. crop: (x, y, width, height, the picture's size), of the window."""
    g = d.g
    got = []
    orig = g.ui.show_document

    def show(t, *a, **k):
        got.append(t)
        return orig(t, *a, **k)
    g.ui.show_document = show
    d.start_day(day)
    d.drive(lambda: g.ui.modal == "document" and got and title in got[-1], 1200, title)
    scenes.hide_ui(g)
    im = snap(d, out)
    g.ui.show_document = orig
    size = (960, 540)
    if crop:
        x, y, w, h, size = crop
        im = im.crop((x, y, x + w, y + h))
    film.picture(im, out, size)


CLIPS = {"tractor": c_tractor, "charge": c_charge, "telephone": c_telephone}
SCENES = {"plant": s_plant}
# Chuck's screen: the window's whole width, down to a little past its words
SCREEN = (306, 44, 988, 556, (960, 540))
DOCS = {"note": (1, "Chuck's planner", (372, 66, 650, 772, (630, 748))), "planner": (5, "COWS.XLS", SCREEN),
        "email": (5, "Mail - Reply", SCREEN)}


def from_trailer(work, out):
    num = {name: f"{n:02d}_{name}.mkv" for n, name, _ in scenes.ALL}
    for name, (shot, at, n) in CUTS.items():
        film.small(work / num[shot], out / "clips" / f"{name}.mp4", at, n, BIG.get(name, (960, 540)))
        print(f"   clips/{name}.mp4", flush=True)
    # the trailer's poster (nothing in the middle, where the play button goes), and the picture links to the page show
    film.picture(next(film.frames(work / num["gate"], 82, 1)), out / "trailer.jpg", (1600, 900))
    im = next(film.frames(work / num["tractor"], 62, 1)).to_image()
    film.picture(im.crop((0, 30, im.width, 30 + im.width * 630 // 1200)), out / "og.jpg", (1200, 630))
    print("   trailer.jpg, og.jpg", flush=True)
    for name, (shot, at) in STILLS.items():
        film.picture(next(film.frames(work / num[shot], at, 1)), out / "shots" / f"{name}.jpg")
        print(f"   shots/{name}.jpg", flush=True)


def main():
    args = sys.argv[1:]
    cutting = None
    if "--trailer" in args:
        i = args.index("--trailer")
        cutting = Path(args[i + 1]).resolve()
        del args[i:i + 2]
    out = Path(args[0]).resolve()
    names = args[1:] or ([] if cutting else list(CLIPS) + list(DOCS) + list(SCENES))
    for sub in ("clips", "shots", "work"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    if cutting:
        from_trailer(cutting, out)
    if not names:
        return 0
    work = out / "work"
    saves = work / "saves"
    shutil.rmtree(saves, ignore_errors=True)
    import os
    os.environ["BREAKOWT_SAVE_DIR"] = str(saves)
    app, g = harness.boot(size=(trailer.W, trailer.H), fps=FPS)
    d = trailer.Director(app, g, work)
    d.screen(False)
    orig = g.story.apply_world_flags

    def no_eyes():
        orig()
        g.farmer.detect = False         # Chuck doesn't pull the cow off the tractor mid-take
    g.story.apply_world_flags = no_eyes
    g.farmer.detect = False
    for name in names:
        print(f"{name}", flush=True)
        scenes.seed_all(100)
        if name in DOCS:
            day, title, crop = DOCS[name]
            document(d, day, title, out / "shots" / f"{name}.jpg", crop)
            continue
        if name in SCENES:
            SCENES[name](d, out / "shots" / f"{name}.jpg")
            continue
        CLIPS[name](d, name)
        film.small(work / f"{name}.mkv", out / "clips" / f"{name}.mp4")
    print("done", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
