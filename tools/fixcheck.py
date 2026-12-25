"""Things Ethan found wrong while playing (October 2026 on), each one checked so that it stays fixed:

- the rooster can't be knocked through the hen house, and he isn't left in its wall when he goes down
- Chuck's got no part in that fight: standing right behind you he doesn't catch you
- the diesel's in the hen house, and you have to nudge that open to get at it (E, or your head)
- the barn's side door opens away from you, gathers way and slows down again
- Archimoodes can be nudged into the trough three ways, and comes up with a tag that says 12 and nothing left bent
- the yellow marker takes you a doorway at a time, and it's a flat thing on the screen

    python -B tools/fixcheck.py [fight|doors|trough]     (half a minute each)
"""
from __future__ import annotations

import math
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ["BREAKOWT_SAVE_DIR"] = tempfile.mkdtemp()
import harness  # noqa: E402

app, g = harness.boot(size=(640, 420), fps=30)
from breakowt import world as W  # noqa: E402

BAD = []
PART = sys.argv[1] if len(sys.argv) > 1 else ""
WED = ("d3_lock", "d3_moohole", "d3_barn", "moohole_open", "rubber_used", "boot_taken")


def ok(what, good, more=""):
    print(("ok   " if good else "BAD  ") + what + (f"  ({more})" if more else ""), flush=True)
    if not good:
        BAD.append(what)


def steps(n):
    for _ in range(n):
        app.step()


def until(f, n=900, skip=True):
    for k in range(n):
        if f():
            return True
        app.step()
        if skip and g.in_dialogue and k % 3 == 0:
            g.input("space")
    return False


def wednesday(*flags):
    g.flags.clear()
    g.flags.update({k: True for k in WED + flags})
    g.flags["moohole_item"] = "boot"
    g.story.start_day(3)
    until(lambda: g.cutscene or g.story.cur is None, 60)        # (the last one's put away)
    until(lambda: g.controls_enabled() and not g.busy and not g.cutscene and g.story.cur is not None, 2500)


p = g.player
hut, run = W.COOP_HUT, W.COOP_RUN


def fight():
    # ---------------------------------------------------------------- the rooster
    wednesday()
    f = g.farmer
    p.teleport(run[0] + 2.0, 0, run[2] + 3.0, 60)
    until(lambda: g.story.enemy is not None and g.story.enemy.active, 2500)
    boss = g.story.enemy
    ok("the rooster fight starts when you walk into the run", boss is not None and boss.active)
    inside = lambda b, r: hut[0] - r < b.x < hut[1] + r and hut[2] - r < b.z < hut[3] + r      # noqa: E731
    worst = 0
    cx, cz = (hut[0] + hut[1]) / 2, (hut[2] + hut[3]) / 2
    for x, z in ((hut[0] - 0.9, cz), (hut[0] - 0.9, hut[2] + 0.4), (hut[1] + 0.9, cz), (cx, hut[2] - 0.9), (cx, hut[3] + 0.9)):
        for hit in range(3):
            boss.hp, boss.state, boss.alive, boss.y = 6, "idle", True, 0.0
            boss.x, boss.z, boss.was = x, z, (x, z)
            dx, dz = x - cx, z - cz
            d = math.hypot(dx, dz)
            p.teleport(x + dx / d * 1.6, 0, z + dz / d * 1.6, 0)
            p.health = p.max_health
            boss.take_hit(1, "headbutt", p.pos)             # straight at the wall
            for _ in range(16):
                app.step()
                p.health = p.max_health
                worst += inside(boss, 0.4)
    ok("knocked at the hen house from every side, he never gets into it", worst == 0, f"{worst} frames inside")
    # Chuck, two steps behind you with his eyes open
    p.teleport(run[0] + 2.0, 0, run[2] + 3.0, 60)
    f.teleport((p.x - 2.0, 0, p.z - 1.0), 60) if hasattr(f, "teleport") else None
    caught = g.stats.get("caught", 0)
    for _ in range(150):
        app.step()
        p.health = p.max_health
    ok("Chuck standing behind you doesn't catch you in the middle of it",
       g.stats.get("caught", 0) == caught and not g.runner.running("caught") and f.susp < 0.05, f"suspicion {f.susp:.2f}")
    f.teleport((40, 0, -20), 0)
    boss.x, boss.z, boss.was, boss.state, boss.alive = hut[0] - 0.9, cz, (hut[0] - 0.9, cz), "idle", True
    p.teleport(hut[0] - 2.6, 0, cz, 90)
    boss.hp = 1
    boss.take_hit(1, "headbutt", p.pos)
    until(lambda: g.cutscene, 200, skip=False)
    ok("down for the count he's clear of the wall", not inside(boss, 1.0), f"x {boss.x:.2f}, the wall's at {hut[0]:.2f}")
    until(lambda: g.flags.get("cluck_beaten") and not g.cutscene, 3000)
    ok("and afterwards Chuck's himself again", f.detect)


def doors():
    # ---------------------------------------------------------------- the hen house and the barn
    wednesday("cluck_beaten")
    hen, can = g.world.doors["hen_door"], g.ia.get("st_jerrycan")
    ok("the hen house is shut, and you can't take the diesel through the door", not hen.is_open and can.active_handler(g) is None)
    g.ia.get("hen_door").on_headbutt(g)
    steps(40)
    ok("put your head to it and it opens, and there's the diesel", hen.is_open and can.active_handler(g) is not None)
    side = g.world.doors["barn_side"]
    for x, way in ((W.BARN[0] - 3.0, 1), (W.BARN[0] + 3.0, -1)):
        p.teleport(x, 0, 0.7, 90 * way)
        g.story._toggle_door("barn_side")
        seen = [side.angle]
        while abs(side.angle - side.target) > 0.01 and len(seen) < 200:
            app.step()
            seen.append(side.angle)
        v = [abs(b - a) for a, b in zip(seen, seen[1:])]
        ok(f"the barn's side door opens away from you ({'outside' if way > 0 else 'inside'})", side.target * way > 0, f"{side.target:.0f} degrees")
        ok("... starting and stopping gently", max(v) > 3 * v[0] and max(v) > 3 * v[-1], f"{v[0]:.1f}, {max(v):.1f}, {v[-1]:.1f} a frame")
        g.story._toggle_door("barn_side")
        steps(50)

    # ---------------------------------------------------------------- the marker
    from breakowt.marker import Ways
    ways = Ways(g)
    loft = (17.0, 0.0, 11.0, "Hayloft")
    ok("from the pasture, the hayloft is the gap in the fence first", ways.next(-40, -40, loft)[3] == "Gap in the fence")
    ok("from the yard, the barn's side door", ways.next(-5, 0, loft)[3] == "Side door")
    ok("in the barn, the loft itself", ways.next(20, 0, loft) == loft)
    ok("in the barn, the pasture's the way out first", ways.next(20, 0, (-40, 0, -40, "Pasture"))[3] == "Side door")
    hens = (-29.25, 0.0, 34.5, "Hen house")
    ok("the hen house is the coop's gate, then itself", ways.next(0, 30, hens)[3] == "Coop gate" and ways.next(run[0] + 1, 33, hens) == hens,
       str(ways.next(run[0] + 1, 33, hens)))
    p.teleport(-40, 0, -40, 0)
    steps(4)
    m = g.step_marker
    ok("behind you it's a dot on the compass and nothing on the screen", m.goal is not None and m.mark.bearing is not None and
       (m.mark.root.enabled or g.ui.compass_pips[0].enabled))


def trough():
    # ---------------------------------------------------------------- the trough
    for how in ("E", "head", "trough"):
        wednesday("d3_parts", "tractor_key_taken", "tractor_fueled", "cluck_beaten", "jerrycan_taken")
        mz = g.cows["moozart"]
        p.teleport(-32, 0, -20, 180)
        until(lambda: "wash" in g.objective_keys() and not g.cutscene, 2500)
        near = [c for c in g.herd if math.hypot(c.x + 31.5, c.z + 21.0) < 4.0]
        p.teleport(-34.3, 0, -21.4, 90)
        p.pitch = 4
        steps(6)
        was = g.target and g.target.key
        if how == "E":
            g.input("e")
        elif how == "head":
            g.on_headbutt(p.eye_pos, p.forward(), False)
        else:
            g.ia.get("trough").active_handler(g).action(g)
        steps(3)
        went = g.cutscene or how == "E" and until(lambda: g.cutscene, 20, skip=False)
        until(lambda: g.flags.get("moozart_tag_clean"), 400, skip=False)
        rig = mz.model.rig.rotation_x, mz.model.head.y, mz.model.head_pitch_extra
        ok(f"Archimoodes goes in the trough ({how})", went and mz.model.tag == "tag_12" and not near and
           abs(rig[0]) < 0.01 and abs(rig[1] - 1.4) < 0.01 and rig[2] == 0.0, f"{len(near)} cows in the way, went {went}, {mz.model.tag}, looking at {was}")


for name, part in (("fight", fight), ("doors", doors), ("trough", trough)):
    if PART in ("", name):
        part()
print("all good" if not BAD else f"{len(BAD)} BAD", flush=True)
os._exit(bool(BAD))
