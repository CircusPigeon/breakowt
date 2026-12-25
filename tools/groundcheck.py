"""The ground: python tools/groundcheck.py

  * the dirt and mud painted on it are where your hooves sound like dirt (World.build_zones), and the grass is where
    they don't; the picture's the right way round;
  * no grass, no flowers standing in the middle of the drive, and none that comes up through level 2's trough;
  * the hills outside are solid: world.terrain_y is the height of the mesh that's drawn, and a cow walking up one
    stays on top of it, going up and coming down;
  * by day there's nothing white floating about in front of you (it looked like snow).
"""
import math
import os
import random
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("BREAKOWT_SAVE_DIR", tempfile.mkdtemp())
import harness  # noqa: E402

app, g = harness.boot(size=(960, 540), fps=30)
import numpy as np  # noqa: E402
from ursina import held_keys  # noqa: E402

from breakowt import coop, ground, world  # noqa: E402

fails = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        fails.append(what)


def steps(n):
    for _ in range(n):
        app.step()


coop.begin(g, "solo", level=0)
for _ in range(1200):
    steps(1)
    if g.coop is not None and g.coop.gs and g.coop.gs.get("ph") == "play" and g.ui.card_alpha < 0.01:
        break
g.coop.chuck.set_on(False)
W, P, p = g.world, g.phys, g.player

# --- what's painted, and what it sounds like
rng = random.Random(5)
agree = total = 0
for _ in range(6000):
    x, z = rng.uniform(-79, 79), rng.uniform(-76, 99)
    if world.in_pond(x, z, 3) or W._under_roof(x, z, 1.0):
        continue
    zones = [r for r in P.zones if r.name == "surf_dirt"]
    # (a couple of metres either side of an edge can go either way: the edges wander)
    inside = [r.x0 + 1.8 < x < r.x1 - 1.8 and r.z0 + 1.8 < z < r.z1 - 1.8 for r in zones]
    near = [r.x0 - 1.8 < x < r.x1 + 1.8 and r.z0 - 1.8 < z < r.z1 + 1.8 for r in zones]
    if any(near) and not any(inside):
        continue
    total += 1
    agree += (ground.worn(x, z) > 0.5) == any(inside)
check(agree / total > 0.97, f"the ground looks like what it sounds like ({agree} of {total} spots)")
for what, x, z, bare in (("the drive", 1.2, 60, True), ("the yard", 10, -30, True), ("the way to the house", 50, 22.0, True),
                         ("the mud by the gate", -24, -34, True), ("the pasture", -60, -60, False),
                         ("the lawn", 30, 60, False), ("the drive's far end", 1.2, 99, True)):
    check((ground.worn(x, z) > 0.5) == bare, f"{what} is {'bare' if bare else 'grass'} ({ground.worn(x, z):.2f})")
check(W.ground.shader.name == "ground_shader", "and the ground's drawn with it")

# --- nothing growing in the drive
tall = 0
for e in W.entities:
    if e.model and getattr(e, "texture", None) and e.texture.name == "white.png" and e.shader is not None:
        v = np.array(e.model.vertices, dtype=np.float32).reshape(-1, 3)
        up = v[(v[:, 1] > 0.05) & (v[:, 1] < 0.6) & (np.abs(v[:, 0]) < 1.6) & (v[:, 2] > 40) & (v[:, 2] < 80)]
        tall += sum(ground.worn(float(x), float(z)) > 0.6 for x, _y, z in up)
check(tall == 0, f"nothing's growing where the wheels go ({tall} corners)")
a, b, c, d = world.World.TROUGH_RUN
tx, tz = coop.L2_TROUGH
check(a < tx - 0.4 and b > tx + coop.L2_TROUGH_OUT + 0.4 and c < tz - 1.15 and d > tz + 1.15, "the trough's path is where it goes")
tall = low = 0
for e in W.entities:
    if e.model and getattr(e, "texture", None) and e.texture.name == "white.png" and e.shader is not None:
        v = np.array(e.model.vertices, dtype=np.float32).reshape(-1, 3)
        v = v[(v[:, 0] > a) & (v[:, 0] < b) & (v[:, 2] > c) & (v[:, 2] < d)]
        tall += int((v[:, 1] > 0.6).sum())
        low += int(((v[:, 1] > 0.05) & (v[:, 1] <= 0.6)).sum())
check(tall == 0 and low > 100, f"no grass comes up through the trough's water ({tall} blades' corners over it, {low} under)")

# --- the hills
v = np.array(W.ground.model.vertices, dtype=np.float32).reshape(-1, 3)
t = np.array(W.ground.model.triangles).reshape(-1, 3)
mid = v[t].mean(axis=1)
pick = [i for i in range(0, len(mid), 7) if abs(mid[i][0]) < 140 and abs(mid[i][2]) < 140]
off = max(abs(world.terrain_y(float(mid[i][0]), float(mid[i][2])) - float(mid[i][1])) for i in pick)
check(off < 0.01, f"the hills underfoot are the hills you see (out by {off * 100:.1f} cm at most, {len(pick)} spots)")
p.frozen = False
for heading, what in ((180.0, "up"), (0.0, "down")):
    if what == "up":
        p.teleport(20.0, world.terrain_y(20.0, -84.0), -84.0, heading)
    p.yaw = heading
    held_keys["w"] = 1
    worst, z0, y0 = 0.0, p.z, p.y
    for _ in range(75):
        steps(1)
        worst = max(worst, abs(p.y - world.terrain_y(p.x, p.z)))
    held_keys["w"] = 0
    check(abs(p.z - z0) > 5 and abs(p.y - y0) > 0.8 and worst < 0.12,
          f"walking {what} a hill, she's on it ({abs(p.z - z0):.0f} m, {p.y - y0:+.1f} m, {worst * 100:.0f} cm off at most)")

# --- no snow
sun = g.env.state["sun_vec"]
away = (-sun[0], -sun[2])
k = math.hypot(*away)
g.ui.hud.enabled = False
worst = 0
for turn in (0, 40, -40):
    a = math.atan2(away[0], away[1]) + math.radians(turn)
    g.cam_set((10.0, 1.6, -30.0), (10.0 + math.sin(a) * 10, 2.6, -30.0 + math.cos(a) * 10))
    steps(3)
    shots = []
    for on in (True, False):
        (g.env.motes.np.show if on else g.env.motes.np.hide)()
        app.graphicsEngine.renderFrame()
        app.graphicsEngine.renderFrame()
        im = app.win.getScreenshot()
        shots.append(np.frombuffer(bytes(im.getRamImageAs("RGB")), np.uint8).astype(int))
    g.env.motes.np.show()
    worst = max(worst, int((shots[0] - shots[1]).max()))
check(worst < 40, f"nothing white floats past by day (the brightest speck adds {worst} of 255)")

print("GROUNDCHECK " + (f"FAILED ({len(fails)})" if fails else "PASSED"), flush=True)
sys.stdout.flush()
os._exit(1 if fails else 0)
