"""Record the short looping clips for the Breakowt page on Ethan's site (projects/breakowt/clips/), from the game
itself, with the trailer's machinery (tools/trailer.py's Director: the walkthrough bot plays with the screen off,
then every frame goes to ffmpeg).

    xvfb-run -a -s "-screen 0 1600x900x24" python -B tools/siteclips.py OUT_DIR [tractor ...]

Each clip comes out as OUT_DIR/NAME.mp4 (960x540, 30 fps, 4 s, muted, made to loop) and OUT_DIR/NAME.jpg, the
poster the page shows before it plays (a frame from the middle of the clip, so it shows what the clip is of).

Clips:
    tractor   Sunday before sunrise: the cow at the wheel of Chuck's tractor, up the drive past the barn toward
              the gate, from a camera following behind and to one side, so the tractor is in the picture. (The
              old clip was the driver's own view: on its poster you saw only the drive and the grass, and it was
              recorded on a build that flickered from frame to frame.)
"""
from __future__ import annotations

import math
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import harness  # noqa: E402
import trailer  # noqa: E402
import trailer_scenes as scenes  # noqa: E402

FPS = trailer.FPS
DT = 1.0 / FPS
N = 120             # 4 s


def c_tractor(d, clip):
    from breakowt.game import aim_camera
    from ursina import camera
    g = d.g
    scenes.on_day(d, 7, "d7_tractor")
    d.drive(lambda: g.story.cur == "d7_tractor" and d.ready(), 600, "the tractor step")
    # the bot climbs into the loft, drops into the tractor and drives out (one drive() call: a second one would
    # start the bot's plan for the step over). Chuck runs for the tractor, dives out of its way and hauls you off
    # if it stalls by him: the moment the cow's in the seat he's parked out of sight behind the farmhouse, lying
    # down (the tractor step leaves a fallen Chuck alone). Roll once it's on the drive heading north, at speed.
    f = g.farmer
    parked = []

    def on_drive():
        v = g.vehicle
        if v is not None and not parked:
            parked.append(1)
            f.teleport((70.0, 0.0, 48.0))
            f.path, f.path_saved = [], []
            f.state, f.fall_timer = "fallen", 1e9
            f.set_visible(False)
        return v is not None and v.z > -12.0 and abs(v.x - 1.5) < 2.5 and v.speed > 3.0
    d.drive(on_drive, 600, "the tractor on the drive")
    from breakowt import models
    from ursina import destroy
    from ursina import scene
    scenes.hide_ui(g)
    # the camera comes off the seat by hand: Game.cam_detach would also take the controls away from the bot
    camera.parent = scene
    g.player.snout.enabled = False
    if g.player.held:
        g.player.held.enabled = False
    tr = g.vehicle
    sm = {"p": None}
    # the game never shows the driver (you're in first person, the camera on the seat): a stand-in cow on the seat
    cow = models.CowModel(hide="hide_brown", tag="tag_47", bell=True, pupils=[(0, 0), (0, 0)])   # as Player.body

    def each(i):
        # no exhaust puffs: from just behind and above the stack they fill the top of the frame
        for pf in tr.puffs:
            pf.remove()
        tr.puffs = []
        sx, sy, sz = tr.seat.world_position
        cow.position = (sx, sy - 1.3, sz)
        cow.rotation_y = tr.yaw
        cow.animate(DT, 0.0, None)
        if i % 30 == 0:
            print(f"   [{i}] tractor ({tr.x:.1f},{tr.z:.1f}) yaw {tr.yaw:.0f} speed {tr.speed:.1f}", flush=True)
        yaw = math.radians(tr.yaw)
        fx, fz = math.sin(yaw), math.cos(yaw)
        rx, rz = fz, -fx                                    # to the tractor's right
        want = (tr.x - fx * 8.0 + rx * 2.2, 2.9, tr.z - fz * 8.0 + rz * 2.2)
        p = sm["p"]
        p = want if p is None else tuple(p[j] + (want[j] - p[j]) * 0.18 for j in range(3))
        sm["p"] = p
        camera.position = p
        aim_camera((tr.x + fx * 5.0, 1.3, tr.z + fz * 5.0))
    d.roll(clip, N, each, bot=True)
    destroy(cow)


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


CLIPS = {"tractor": c_tractor, "charge": c_charge}


def main():
    out = Path(sys.argv[1]).resolve()
    names = sys.argv[2:] or list(CLIPS)
    work = out / "work"
    work.mkdir(parents=True, exist_ok=True)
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
        print(f"clip {name}", flush=True)
        scenes.seed_all(100)
        CLIPS[name](d, name)
        src = work / f"{name}.mkv"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(src), "-vf", "scale=960:540:flags=lanczos",
                        "-an", "-c:v", "libx264", "-preset", "slow", "-crf", "23", "-pix_fmt", "yuv420p",
                        "-movflags", "+faststart", str(out / f"{name}.mp4")], check=True)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{N / 2 / FPS:.3f}", "-i", str(src),
                        "-frames:v", "1", "-vf", "scale=960:540:flags=lanczos", "-q:v", "3",
                        str(out / f"{name}.jpg")], check=True)
        print(f"   wrote {out / (name + '.mp4')}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
