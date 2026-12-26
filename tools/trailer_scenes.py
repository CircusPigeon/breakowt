"""The trailer's shots, one function per shot (see trailer.py). Each s_<name>(d, clip, n) sets the scene up with the
game's own systems (story days and steps, cutscenes, dialogue, the boss fight, co-op practice) and records exactly
n frames with d.roll."""
from __future__ import annotations

import math

from ursina import Entity, camera, color, destroy, scene

import os
import random

FPS = 30
DT = 1.0 / FPS
DEBUG = bool(os.environ.get("TRAILER_DEBUG"))


# ---------------------------------------------------------------------- helpers
def hide_ui(g, keep=()):
    """Nothing but the picture (the dialogue box isn't part of the HUD, so it stays): no HUD, prompts, objectives or
    key hints. keep: HUD pieces to leave showing (moved onto the UI root while the HUD's off; see restore_ui)."""
    ui = g.ui
    for e in keep:
        e.world_parent = ui.root
    ui.show_hud(False)
    ui.set_prompt(None)
    return list(keep)


def restore_ui(g, kept):
    for e in kept:
        e.world_parent = g.ui.hud
    g.ui.show_hud(True)


def title_overlay(g):
    """BREAKOWT's title as the old hand-made trailer showed it, centred, without the menu: the big lettering (its
    size and place measured off the old trailer's frames) with a separate shadow copy drawn first, the brass rule
    under it, and the subtitle in brass. Ethan liked that title; only the subtitle's font changes, to the title's
    own face, as on the title screen. (A heading Text's own shadow child drew over the title font's glyphs here,
    hence the separate copies.)"""
    from ursina import Text
    from breakowt.ui import BRASS, C
    r = Entity(parent=camera.ui, z=-0.5)
    font = g.fonts.get("title")
    s, y = 7.25, 0.102          # (as wide as the rule)
    sh = Text("BREAKOWT", parent=r, x=0.008, y=y - 0.01, scale=s, color=C(0, 0, 0, 0.55), origin=(0, 0), z=0.1)
    t = Text("BREAKOWT", parent=r, x=0, y=y, scale=s, color=C(0.98, 0.95, 0.86, 1), origin=(0, 0))
    if font:
        sh.font = font
        t.font = font
    Entity(parent=r, model="quad", color=C(BRASS[0], BRASS[1], BRASS[2], 0.9), scale=(1.15, 0.0035), y=-0.004)
    ssh = Text("SEVEN DAYS TO STEAK", parent=r, x=0.003, y=-0.063 - 0.004, scale=1.85, color=C(0, 0, 0, 0.5),
               origin=(0, 0), z=0.1)
    sub = Text("SEVEN DAYS TO STEAK", parent=r, x=0, y=-0.063, scale=1.85, color=BRASS, origin=(0, 0))
    if font:
        ssh.font = sub.font = font
    return r


def card(d, clip, n, big, small):
    """One of the game's black title cards (UI.title_card on the black fader), held for n frames."""
    g = d.g
    g.runner.stop_all()
    d.frozen = True         # the day's scripts are stopped: the next shot that needs the day starts it again
    hide_ui(g)
    g.ui.letterbox(False)
    g.ui.set_fade(1.0, (0, 0, 0))
    g.ui.title_card(big, small, 1.0)
    d.roll(clip, n)
    g.ui.title_card("", "", 0)


# ---------------------------------------------------------------------- 1-3: title, Happy Acres, aerial
TITLE_T = 0.0


def s_title(d, clip, n):
    g = d.g
    if g.state != "title":
        g.story.to_title()
    g.story.close_title_ui()
    g.story.cam_t = TITLE_T
    d._title = title_overlay(g)
    d.roll(clip, n)
    from ursina import destroy
    destroy(d._title)


def s_card_acres(d, clip, n):
    # the title camera keeps turning behind the card, so the aerial picks up where the title left off
    g = d.g
    g.ui.set_fade(1.0)
    g.ui.title_card("Happy Acres", "Forty-nine cows and one farmer.", 1.0)
    d.roll(clip, n)
    g.ui.title_card("", "", 0)
    g.ui.set_fade(0.0)


def s_aerial(d, clip, n):
    """The same again without the words, for the page's big picture. (It came straight after the title in the trailer too, and
    Ethan saw the same shot twice.)"""
    d.roll(clip, n)


def s_headcount(d, clip, n):
    """Monday: forty-nine cows and one farmer, trying to count them (d1_pencil), and one of them strolling round behind him from the
    counted ones to the others. Gathered on the open grass by the cowshed, with the sun behind the camera."""
    from breakowt.days import COUNT_LINES
    g = d.g
    d.start_day(1, "d1_pencil")
    f = g.farmer
    d.drive(lambda: f.pose == "count" and math.hypot(f.x + 33, f.z + 32) < 0.6, 90, "Chuck counting")
    g.player.teleport(-70, 0, -60, 0)
    freeze_story(d)
    cx, cz = -51.0, -25.0
    f.teleport((cx, 0, cz), 135)
    f.scripted()
    f.set_tool("clipboard")
    f.pose = "count"
    for k in g.cows:
        g.cows[k].teleport((-70.0, 0, -8.0 - 4 * list(g.cows).index(k)), 90)
    rnd = random.Random(7)
    around = [(a + rnd.uniform(-5, 5), r + rnd.uniform(-0.3, 0.3)) for r, those in (
        (5.8, (-98, 98)), (7.6, (-150, 150)), (9.0, (-165, -138, -112, -86, -62, 62, 86, 112, 138, 165)),
        (12.0, (-172, -154, -136, -118, -100, 100, 118, 136, 154, 172))) for a in those]
    for h, (a, r) in zip(g.herd, around):
        a = math.radians(a + 135.0)                 # (from the way he's facing, which is at the camera)
        h.x, h.z, h.path, h.state, h.lie, h.free = cx + r * math.sin(a), cz + r * math.cos(a), [], "graze", False, True
        h.yaw = math.degrees(math.atan2(cx - h.x, cz - h.z)) + rnd.choice((-70, -25, 0, 20, 75))
        h.timer = 99.0
        h.model.lying_target = 0.0
        h._apply()
    sly = g.herd[len(around)]
    # (straight across behind him, from our left to our right: find_path would take her round the outside)
    left, right = [(cx - 0.707 * 2.9 + s * 0.707, cz + 0.707 * 2.9 + s * 0.707) for s in (-3.0, 3.4)]
    sly.x, sly.z, sly.path, sly.lie, sly.free, sly.yaw = *left, [], False, True, 45.0
    sly.model.lying_target = 0.0
    sly._apply()
    cam = free_cam(d, [(0.0, (cx + 4.5, 2.3, cz - 4.9), (cx - 0.3, 1.8, cz + 0.3)), (n * DT, (cx + 3.7, 2.1, cz - 4.1), (cx - 0.3, 1.8, cz + 0.3))])
    for _ in range(40):         # (the light in the shed settles for where it's seen from)
        cam(0)
        d.idle_frames(1)
    sly.path, sly.walk_speed = [(right[0], 0.0, right[1])], 1.5
    ui = g.ui
    keep = (ui.bark, ui.bark_bg)
    f.bark_cd = 99.0
    hide_ui(g, keep)

    def each(i):
        cam(i)
        if i == 6:
            ui.bark_line(COUNT_LINES[2])
    d.roll(clip, n, each)
    restore_ui(g, keep)


# ---------------------------------------------------------------------- walking shots
def ground_y(g, x, z):
    return g.phys.ground(x, z, 10.0)[0]


def lerp(a, b, k):
    return a + (b - a) * k


def ease(k):
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)


def path_at(keys, t):
    """keys: [(t, x, z, yaw, pitch)] sorted by t; the pose at time t, eased between keys. Two keys at the same t are a
    cut (a moment apart, and a frame can land between them: half way through the wall)."""
    if t <= keys[0][0]:
        return keys[0][1:]
    for a, b in zip(keys, keys[1:]):
        if t <= b[0]:
            k = (t - a[0]) / max(1e-6, b[0] - a[0])
            out = []
            for i, (u, v) in enumerate(zip(a[1:], b[1:])):
                if i == 2:      # yaw: the short way round
                    dv = (v - u + 180) % 360 - 180
                    out.append(u + dv * k)
                else:
                    out.append(lerp(u, v, k))
            return out
    return keys[-1][1:]


def walk_player(d, keys):
    """each(i) for d.roll: the player (first person, snout and held item in view) walks the keyed path."""
    g = d.g
    p = g.player
    p.frozen = True
    g.cam_attach()

    def each(i):
        x, z, yaw, pitch = path_at(keys, i * DT)
        p.teleport(x, ground_y(g, x, z), z, yaw)
        p.pitch = pitch
        p.head.rotation_x = pitch
    return each


def free_cam(d, keys, fov=None):
    """each(i): a free camera along keys [(t, (x, y, z), (lx, ly, lz))], eased between keys."""
    from breakowt.game import aim_camera
    g = d.g
    g.cam_detach()
    if fov:
        camera.fov = fov

    def each(i):
        t = i * DT
        if t <= keys[0][0]:
            a = b = keys[0]
            k = 0
        else:
            a, b, k = keys[-1], keys[-1], 0
            for u, v in zip(keys, keys[1:]):
                if t <= v[0]:
                    a, b, k = u, v, (t - u[0]) / max(1e-6, v[0] - u[0])
                    break
        pos = tuple(lerp(a[1][j], b[1][j], k) for j in range(3))
        look = tuple(lerp(a[2][j], b[2][j], k) for j in range(3))
        camera.position = pos
        aim_camera(look)
    return each


def seed_all(n):
    """The same random numbers every run from here on (Chuck's barks and moves, the herd)."""
    import random
    random.seed(4700 + n)
    try:
        import numpy as np
        np.random.seed(4700 + n)
    except ImportError:
        pass


def freeze_story(d):
    """Stop the day's scripts (cutscenes, Chuck's routine) so a staged shot holds still. The day can't go on
    after this, so the next shot that needs it starts the day again."""
    g = d.g
    d.frozen = True
    g.runner.stop_all()
    g.cutscene = False
    g.in_dialogue = False
    g.ui.dlg_hide()
    g.ui.letterbox(False)
    g.ui.set_fade(0.0)
    g.ui.title_card("", "", 0)
    g.ui.popup_sub("", 0.01)
    hide_ui(g)


def on_day(d, day, step):
    """Carry on in the day already running if `step` is still to come, else start the day again."""
    g = d.g
    if g.state == "title" or g.day != day or g.story.done(step) or getattr(d, "frozen", False):
        d.frozen = False
        d.start_day(day)


def says(d, text):
    return text in d.dialogue_text()


# ---------------------------------------------------------------------- 4-6: Monday
def s_moocrates(d, clip, n):
    """Monday's opening: Moocrates in the cowshed doorway wakes you (d1_wake), from the first word of his line."""
    g = d.g
    d.start_day(1, "d1_wake", "Moodysseus. Wake up")
    hide_ui(g)
    d.adv_after = None
    d.roll(clip, n)


OAK_DELAY = 0.9


def s_oak_herd(d, clip, n):
    """The page shaken out of the Old Oak, falling over the herd (d1_oak's cutscene)."""
    g = d.g
    on_day(d, 1, "d1_oak")
    d.drive(lambda: g.story.cur == "d1_oak" and g.cutscene, 300, "the oak cutscene")
    d.idle_frames(int(OAK_DELAY * FPS))
    hide_ui(g)
    d.roll(clip, n)


def s_archimoodes(d, clip, n):
    """The sunset meeting under the oak (d1_meeting): Epicowrus' line, then Archimoodes on Sunday."""
    g = d.g
    on_day(d, 1, "d1_meeting")
    d.drive(lambda: g.story.cur == "d1_meeting", 900, "the meeting")
    g.set_time("sunset")         # the step fades to sunset over 10 s; the bot gets there in one
    d.drive(lambda: says(d, "Death is nothing") and g.ui.dlg_page_revealed(), 120, "Epicowrus' line")
    hide_ui(g)
    d.adv_after = None

    def each(i):
        if i == 22 and says(d, "Death is nothing"):
            g.input("space")
    d.roll(clip, n, each)


# ---------------------------------------------------------------------- 7-13
def s_card_bbq(d, clip, n):
    card(d, clip, n, "Sunday is BBQ day.", "You're #47.")


def s_moohole(d, clip, n):
    """Tuesday: out through the loose board in the tool shed's wall into the long grass by the pasture fence,
    pencil in mouth, then round to the south along the fence."""
    g = d.g
    d.start_day(2, "d2_return")
    freeze_story(d)
    g.inv.select_key("pencil")
    g.refresh_hotbar()
    g.player.hold("pencil")
    print("   held:", g.player.held_name, g.inv.selected(), g.inv.has("pencil"))
    keys = [(0.0, -9.2, -22.1, 270, 2), (0.45, -10.6, -22.1, 270, 2), (1.05, -13.3, -22.2, 262, 0),
            (1.6, -14.4, -23.4, 205, 0), (1.94, -14.6, -24.6, 190, 0)]
    each = walk_player(d, keys)
    d.roll(clip, n, each)


def s_cluckydides(d, clip, n):
    """Wednesday at the coop: Cluckydides squares up (d3's rooster fight), from 'This is my coop'."""
    g = d.g
    d.start_day(3)
    d.drive(lambda: says(d, "This is my coop"), 1200, "Cluckydides")
    hide_ui(g)
    d.adv_after = None
    # a hen between him and the camera is a comb sticking up from behind the words: two of them stand by him and stay there, pecking,
    # and the rest sit this one out
    from breakowt.models import RoosterModel
    him = next(e for e in scene.entities if isinstance(e, RoosterModel) and e.scale_x > 1.2 and e.enabled)
    fx, fz = him.x - camera.world_x, him.z - camera.world_z
    fx, fz = fx / math.hypot(fx, fz), fz / math.hypot(fx, fz)
    with_him, near = g.hens[:2], g.hens[2:]
    for h, (side, back, yaw) in zip(with_him, ((-1.45, 0.5, 60.0), (2.0, 0.75, -100.0))):
        h.x, h.z, h.yaw, h.path = him.x + fz * side + fx * back, him.z - fx * side + fz * back, him.rotation_y + yaw, []
    for h in near:
        h.model.enabled = False

    def stay(i):
        for h in with_him:
            h.path = []
    stay(0)
    d.idle_frames(1)
    d.roll(clip, n, stay)
    for h in near:
        h.model.enabled = True


def s_mail(d, clip, n):
    """Friday on Chuck's computer: the reply to Dale (d5_inside)."""
    g = d.g
    orig = g.ui.show_document

    def show(title, *a, **k):
        g.ui._doc_title = title
        return orig(title, *a, **k)
    g.ui.show_document = show
    d.start_day(5)
    d.drive(lambda: g.ui.modal == "document" and "Reply" in str(getattr(g.ui, "_doc_title", "")), 1200,
            "the reply to Dale")
    hide_ui(g)
    d.roll(clip, n)
    g.ui.show_document = orig


def s_dusk_truck(d, clip, n):
    """Thursday at dusk: the cattle truck backing up to the pasture gate, and Chuck there waiting for it (d4_truck)."""
    g = d.g
    d.start_day(4, "d4_truck")
    st = g.story

    def nearly():
        t = st.props.get("truck")
        return t is not None and t.x < -8.6 and abs(t.z + 35) < 0.05
    d.drive(nearly, 300, "the truck backing up to the gate")
    hide_ui(g)
    d.roll(clip, n)


FARMHOUSE_LIGHT = 1.9      # the old trailer's moonlit blue: the night interior, lit up for a small screen


def s_farmhouse(d, clip, n):
    """Night in the farmhouse: down the hall to the back door, a turn left into Chuck's bedroom (window, bed,
    wardrobe), then the nightstand by the bed. The cuts inside the shot are the old trailer's."""
    g = d.g
    d.start_day(5)
    freeze_story(d)
    g.set_time("night")
    g.farmer.set_visible(False)
    g.story.house_lights(False)
    g.player.hold(None)
    keys = [(0.0, 45.4, 41.0, 90, 0), (2.12, 54.4, 41.0, 90, 0),          # the hall (the bedroom door's on the left)
            (2.12, 56.9, 41.2, 0, 1), (3.31, 56.9, 42.5, 4, 3),           # in the bedroom doorway
            (3.31, 60.45, 45.35, 12, 24), (3.87, 60.55, 45.6, 14, 25)]    # the nightstand
    g.env.brightness = FARMHOUSE_LIGHT
    d.roll(clip, n, walk_player(d, keys))
    g.env.brightness = 1.0


def s_fusebox(d, clip, n):
    """Sunday: the fence fuse pulled with the pliers, the spark, the fence going quiet (d7_fuse). The old trailer's
    wiring had the fence on the middle fuse (the one labelled HOUSE), so the bot faces the box square on. Only the
    narrator's box: the spark's own line sat right above it, and Ethan's asked twice for no doubled text boxes."""
    g = d.g
    d.start_day(7, "d7_fuse")
    # in place: the running step already holds this list
    g.flags["fuse_map"][:] = ["shed", "fence", "house"]
    g.story._fuse_cables()
    w = g.world
    d.drive(lambda: any(not f.enabled for f in w.fuses), 600, "the fuse pulled")
    hide_ui(g)
    d.adv_after = None
    g.env.brightness = 1.7      # the shed's light went out with the fuse, and the labels are the joke
    d.roll(clip, n)
    g.env.brightness = 1.0
    restore_ui(g, [])


def s_card_sunday(d, clip, n):
    card(d, clip, n, "SUNDAY", "Get out by Sunday.")


class Wheel:
    """Sunday: the cow at the wheel of Chuck's tractor, seen from outside. The bot climbs into the loft, drops into
    the seat and drives; a stand-in sits where she does, because the game never shows the driver (you're her)."""

    def __init__(self, d, until, what):
        from breakowt import models
        from ursina import scene
        g = d.g
        self.d, self.g = d, g
        on_day(d, 7, "d7_tractor")
        d.drive(lambda: g.story.cur == "d7_tractor" and d.ready(), 600, "the tractor step")
        # one drive() call from here (a second would start the bot's plan for the step over). Chuck runs for the
        # tractor, dives out of its way and hauls you off if it stalls by him: the moment the cow's in the seat he's
        # parked behind the farmhouse, lying down (the tractor step leaves a fallen Chuck alone)
        f = g.farmer
        parked = []

        def ready():
            v = g.vehicle
            if v is not None and not parked:
                parked.append(1)
                f.teleport((70.0, 0.0, 48.0))
                f.path, f.path_saved = [], []
                f.state, f.fall_timer = "fallen", 1e9
                f.set_visible(False)
            return v is not None and until(v)
        d.drive(ready, 600, what)
        hide_ui(g)
        g.ui.popup_sub("", 0.01)
        # the camera comes off the seat by hand: Game.cam_detach would also take the controls away from the bot
        camera.parent = scene
        g.player.snout.enabled = False
        if g.player.held:
            g.player.held.enabled = False
        g.env.brightness = 1.25     # it's not quite light yet, and this is for a small screen
        self.tr = g.vehicle
        self.cow = models.CowModel(hide="hide_brown", tag="tag_47", bell=True, pupils=[(0, 0), (0, 0)])  # Player.body

    def sit(self):
        """Every frame: the cow on the seat, and no exhaust puffs (they fill a camera that's close behind)."""
        tr = self.tr
        for pf in tr.puffs:
            pf.remove()
        tr.puffs = []
        sx, sy, sz = tr.seat.world_position
        self.cow.position = (sx, sy - 1.3, sz)
        self.cow.rotation_y = tr.yaw
        self.cow.animate(DT, 0.0, None)

    def ahead(self, forward, right):
        """A spot on the ground so far ahead of the tractor and to its right."""
        r = math.radians(self.tr.yaw)
        fx, fz = math.sin(r), math.cos(r)
        return self.tr.x + fx * forward + fz * right, self.tr.z + fz * forward - fx * right

    def done(self):
        destroy(self.cow)
        self.g.env.brightness = 1.0
        self.d.frozen = True        # the next shot that needs the day starts it again
        self.g.cam_attach()


def on_the_drive(v):
    return v.z > -12.0 and abs(v.x - 1.5) < 2.5 and v.speed > 3.0


def s_tractor(d, clip, n):
    """Sunday before sunrise: Moodysseus at the wheel, up the drive past the barn, from just in front of him."""
    from breakowt.game import aim_camera
    w = Wheel(d, on_the_drive, "the tractor on the drive")
    sm = {}

    def each(i):
        w.sit()
        k = i / max(1, n - 1)
        # (well off to the side: from nearer the front the exhaust stack's across his face)
        x, z = w.ahead(lerp(4.4, 3.4, k), lerp(6.0, 5.2, k))
        p = sm.get("p") or (x, z)
        sm["p"] = p = (p[0] + (x - p[0]) * 0.8, p[1] + (z - p[1]) * 0.8)
        camera.position = (p[0], 1.7, p[1])
        tx, tz = w.ahead(0.5, 0.0)
        aim_camera((tx, 2.0, tz))
    d.roll(clip, n, each, bot=True)
    w.done()


GATE_BEFORE = 49        # frames before the tractor's at the gate that the shot starts (it goes through on a beat)


def s_gate(d, clip, n):
    """The Happy Acres gate from the road, chained; then the tractor comes through it."""
    from breakowt.game import aim_camera
    from breakowt.world import GATE_Z
    g = d.g
    w = Wheel(d, lambda v: v.z > GATE_Z - 3.9 - v.speed * GATE_BEFORE * DT, "the tractor nearly at the gate")
    hit = []

    def each(i):
        w.sit()
        if g.world.doors["main_left"].target != 0:
            if not hit:
                hit.append(i)
                print(f"   through the gate at frame {i}", flush=True)
                g.runner.stop_all()         # the day's script would cut to its own scene here
        k = ease(i / max(1, n - 1))
        camera.position = (lerp(-7.4, -6.6, k), lerp(1.5, 1.7, k), GATE_Z + lerp(12.5, 13.5, k))
        aim_camera((lerp(0.2, 0.0, k), lerp(2.3, 1.9, k), GATE_Z + lerp(0.0, 3.0, k)))
    dale = getattr(g.story, "dale_truck", None)     # his pickup's parked where the camera is
    if dale is not None:
        dale.ent.enabled = False
    d.roll(clip, n, each, bot=True)
    if dale is not None:
        dale.ent.enabled = True
    w.done()


BOSS_SKIP = 4.9       # seconds into the fight the shot starts (the fight is the same every run)


def s_boss(d, clip, n):
    """Sunday at the gate: Chuck and his pitchfork (d7_boss), the bot fighting, his lines and the red hit flash.
    The old trailer fought him with the gate and its sign behind him the whole time, so the cow starts on the farm
    side and keeps to it: when a lunge would carry Chuck past her, she backs off south ahead of him instead."""
    g = d.g
    on_day(d, 7, "d7_boss")
    d.drive(lambda: g.story.cur == "d7_boss", 900, "the boss")
    seed_all(17)
    d.drive_frames(int(BOSS_SKIP * FPS))
    f, p = g.farmer, g.player
    f.teleport((0.6, 0, BOSS_CHUCK_Z), 180)
    p.teleport(0.0, 0, BOSS_COW_Z, 0)
    p.col.x, p.col.z = p.x, p.z
    # he throws the radio: what he throws is picked at random, and the page's caption goes with it
    from breakowt import combat
    throws, combat.BOSS_THROW = combat.BOSS_THROW, {"radio": ["Want some MUSIC with that?"]}

    def keep_south(i=0):
        p.health = p.max_health         # (he lands three in the shot, and the losing scene closed in on the end of it)
        if f.z - p.z < BOSS_GAP:
            p.z = max(55.5, f.z - BOSS_GAP)
        f.z = max(f.z, BOSS_CHUCK_MIN_Z)    # and he stays up by the gate, so the gate stays behind him
        dx, dz = p.x - f.x, p.z - f.z
        dist = math.hypot(dx, dz)
        if dist < BOSS_NEAR:            # never so close the camera's inside him
            p.x = f.x + dx / max(dist, 1e-3) * BOSS_NEAR
            p.z = max(55.5, f.z + dz / max(dist, 1e-3) * BOSS_NEAR)
        p.col.x, p.col.z = p.x, p.z
        # the bot only headbutts from 1.6 m, nearer than the camera can be; a headbutt reaches 2.4 m (Game's
        # in_front), so she butts him from here
        boss = g.story.enemy
        if boss is not None and boss.vulnerable() and p.headbutt_cd <= 0 and g.controls_enabled() and \
                math.hypot(p.x - f.x, p.z - f.z) <= BOSS_NEAR + 0.25:
            g.input("left mouse down")
    for _ in range(int(BOSS_SETTLE * FPS)):
        keep_south()
        if d.plan is not None:
            try:
                next(d.plan)
            except StopIteration:
                d.plan = None
        d.tick()
    g.ui.popup_sub("", 0.01)
    # the old trailer's fight showed only Chuck's bar and what he shouts: the rest of the HUD sits this one out
    ui = g.ui
    kept = hide_ui(g, keep=(ui.boss_name, ui.boss_bg, ui.boss_bar, ui.bark_bg, ui.bark))
    # what he shouts goes low in the picture: at the top, where the game has it, it's across his face this close up
    def low():
        ui.bark.y = ui.bark_bg.y = -0.34
    low()
    ui._place_bark = low        # (it's placed again with every line)
    d.roll(clip, n, keep_south, bot=True)
    del ui._place_bark
    combat.BOSS_THROW = throws
    restore_ui(g, kept)


BOSS_CHUCK_Z = 75.0     # Chuck put back in front of the gate (z 86), the cow on the farm side of him
BOSS_COW_Z = 64.0
BOSS_SETTLE = 2.3       # then the fight runs on to just before "Okay. OKAY...", where the old shot started
BOSS_GAP = 1.6          # how close to level with her he can get before she backs off
BOSS_NEAR = 2.2         # and how close at all: nearer, his belly and arms swing through the camera
BOSS_CHUCK_MIN_Z = 66.0


# ---------------------------------------------------------------------- the co-op ad
class Coop:
    """Co-op practice (both cows yours, Tab switches), staged level by level with the screen off: the cows are put
    where stepcheck puts them, then the camera rolls on the moment itself."""

    def __init__(self, d):
        self.d = d
        self.g = d.g

    def level(self, lv):
        from breakowt import coop
        g, d = self.g, self.d
        if g.coop is None:
            g.runner.stop_all()
            if g.in_dialogue:
                g.end_talk()
            g.cam_attach()
            g.story.to_title()
            d.idle_frames(10)
            coop.begin(g, "solo", level=lv)
        else:
            g.coop._host_level(lv, "intro")
        d.idle(lambda: g.coop is not None and g.coop.phase == "play" and g.ui.card_alpha < 0.01
               and g.coop.gs.get("lv") == lv, 200, f"co-op level {lv + 1}")
        self.c = g.coop
        self.c.chuck.set_on(False)      # Chuck's off: these shots are about the two cows
        self.run(0.5)
        return self.c

    @property
    def st(self):
        return self.c.st

    def other(self):
        return self.c.core.other

    def place(self, who, x, z, y=0.0, yaw=None):
        p = self.g.player
        if who == "me":
            p.teleport(x, y, z, p.yaw if yaw is None else yaw)
        else:
            o = self.other()
            step = math.hypot(x - o.get("x", x), z - o.get("z", z))
            o["spd"] = step / DT if step < 0.3 else 0.0      # her legs go as fast as she's slid along (a jump: none)
            o["x"], o["z"], o["y"] = x, z, y
            if yaw is not None:
                o["yaw"] = yaw

    def run(self, secs):
        self.d.idle_frames(max(1, int(secs * FPS)))

    def tab(self):
        self.g.input("x")
        self.run(0.6)

    def hush(self):
        """Moocrates has nothing more to say."""
        self.c.say_q = []
        self.c._next_box()

    def walk(self, way, speed, moo=0.0):
        """The cow you're in, along those points, off camera, mooing every so many seconds."""
        p, i = self.g.player, 0
        for x, z in way:
            while math.hypot(x - p.x, z - p.z) > speed * DT:
                yaw = math.degrees(math.atan2(x - p.x, z - p.z))
                a, s = math.radians(yaw), speed * DT
                nx, nz = p.x + math.sin(a) * s, p.z + math.cos(a) * s
                self.place("me", nx, nz, ground_y(self.g, nx, nz), yaw=yaw)
                if moo and i % int(moo * FPS) == 0:
                    self.c.input("m")
                self.d.idle_frames(1)
                i += 1

    def cinematic(self, light=None, bright=1.0):
        """Third person, no HUD: the free camera does the looking. Co-op never shows your own cow from outside
        (Game._update_coop), so a stand-in in her co-op coat (the one the other player sees) follows the cow
        you're in. light: a brighter sky for the night levels, so the moment reads on a small screen."""
        from breakowt import models
        from breakowt.net import REMOTE_HIDES
        from breakowt import coop
        g = self.g
        hide_ui(g)
        g.cam_detach()
        # the level's own sky at once when no light is asked for: a level start blends the sky over a few seconds,
        # and the day levels' shots, coming straight after the night levels' ones, were still dusk-dark
        g.env.set_preset(light or coop.SKY[coop.LEVELS[self.c.level]["sky"]], 0.0)
        g.env.brightness = bright
        me = self.c.my_id()
        self.stand_in = models.CowModel(hide=REMOTE_HIDES[me % len(REMOTE_HIDES)], tag="tag_blank", bell=True,
                                        horns=me % 2 == 1)
        self._last_xz, self._spd = None, 0.0
        self.sync_me()

    def sync_me(self):
        """The stand-in where the cow is, her legs going at the speed she actually moves on screen. (p.speed is
        the game's last walking speed, and the cow doesn't walk while the free camera has the controls: a shot
        that slides her along, like the trough push, left her legs going at whatever it last was, 21 m/s.)"""
        p = self.g.player
        m = self.stand_in
        last = getattr(self, "_last_xz", None)
        moved = math.hypot(p.x - last[0], p.z - last[1]) / DT if last is not None else 0.0
        self._last_xz = (p.x, p.z)
        if moved > 9.0:
            moved = 0.0             # a cut to a new spot, not a step
        self._spd = getattr(self, "_spd", 0.0) + (moved - getattr(self, "_spd", 0.0)) * 0.35
        m.position = (p.x, p.y, p.z)
        m.rotation_y = p.yaw
        m.animate(DT, self._spd if not p.frozen else 0.0, None)

    def cut(self):
        """End of a cinematic: the stand-in goes, the camera's the cow's again."""
        from ursina import destroy
        if getattr(self, "stand_in", None) is not None:
            destroy(self.stand_in)
            self.stand_in = None
        self.g.env.brightness = 1.0
        self.g.cam_attach()

    def rolling(self, cam, extra=None):
        """each(i) for d.roll: the camera, the stand-in, and whatever else the shot does."""
        def each(i):
            cam(i)
            if extra is not None:
                extra(i)
            self.sync_me()
            if DEBUG and i % 10 == 0:
                st = self.st
                p = self.g.player
                print(f"   [{i:3d}] me ({p.x:.1f},{p.y:.2f},{p.z:.1f}) yaw {p.yaw:.0f} other "
                      f"({self.other().get('x', 0):.1f},{self.other().get('z', 0):.1f}) sg {self.c.gs.get('sg')} " +
                      " ".join(f"{k}={st.get(k)}" for k in ("tr", "cut", "live", "cut_by", "boost", "bar", "back", "wedged")
                               if k in st), flush=True)
        return each


def press(g, key):
    """A key press while the free camera holds the view (the game takes no controls then: Game.controls_enabled)."""
    g.cam_free = False
    try:
        g.input(key)
    finally:
        g.cam_free = True


def facing(x, z, tx, tz):
    return math.degrees(math.atan2(tx - x, tz - z))


TROUGH_PRE = 0.8      # seconds of shoving before the shot, so the trough's already moving


def s_coop_trough(d, clip, n):
    """Level 2: both cows shove the trough out of the gap in the pasture fence, seen from the yard side."""
    from breakowt import coop
    k = Coop(d)
    k.level(1)
    pz = coop.L2_PUSH[1]

    def lean(i=0):
        # noses against the trough as it goes, as far as the shove spot reaches
        x = min(coop.L2_PUSH[0] + coop.ACT_R["push"] - 0.1, coop.L2_TROUGH[0] + k.st["tr"] - 1.55)
        k.place("me", x, pz - 0.75, yaw=90.0)
        k.place("other", x, pz + 0.75, yaw=90.0)
    lean()
    for _ in range(int(TROUGH_PRE * FPS)):
        lean()
        k.run(DT)
    k.cinematic()
    tx = coop.L2_TROUGH[0]
    cam = free_cam(d, [(0.0, (tx + 3.1, 3.3, pz + 2.3), (tx - 0.45, 0.4, pz - 0.2)),
                       (n * DT, (tx + 2.7, 3.0, pz + 1.9), (tx - 0.2, 0.4, pz - 0.2))])
    d.roll(clip, n, k.rolling(cam, lean))
    k.cut()


def s_coop_button(d, clip, n):
    """Level 1: one cow on the breaker button in the dirt yard (the fence's power off while she's on it)..."""
    from breakowt import coop
    k = Coop(d)
    k.level(0)
    st = k.st
    # out of the cowshed, out of the pasture, the cutters off the shed wall: as stepcheck does it
    k.place("me", coop.CS_BAR[0], coop.CS_BAR[1] - 0.9)
    k.place("other", coop.CS_BOLT[0] + 0.8, coop.CS_BOLT[1] - 0.6)
    k.run(2.5)
    (ax, az), (bx, bz) = coop.L1_LATCHES
    k.place("me", ax + 0.9, az + 1.0)
    k.place("other", bx - 1.0, bz + 0.8)
    k.run(2.5)
    k.place("me", coop.L1_SHED_PLATE[0] + 0.7, coop.L1_SHED_PLATE[1] + 0.5)
    k.run(1.0)
    k.place("other", coop.L1_CUTTERS[0] + 0.5, coop.L1_CUTTERS[1], yaw=-90.0)
    k.tab()
    d.g.input("e")
    k.run(1.0)
    assert st["cut_by"] == k.c.my_id(), "the cutters weren't taken"
    bx, bz = coop.L1_BREAKER[0], coop.L1_BREAKER[1] + 1.4      # the button plate
    k.place("other", bx + 0.3, bz + 0.25, yaw=180.0)       # on the plate, facing the breaker box
    cx, cz = coop.L1_CUT
    k.place("me", cx + 0.9, cz + 0.7, yaw=210.0)
    k.run(0.8)
    k.cinematic()
    k.c.rings_t = 99.0      # the yellow rings (H): the button she's standing on, and where the other one cuts
    brk_x, brk_z = coop.L1_BREAKER
    cam = free_cam(d, [(0.0, (brk_x - 2.9, 1.7, brk_z + 3.5), (brk_x + 0.1, 0.9, brk_z + 0.4)),
                       (n * DT, (brk_x - 2.6, 1.65, brk_z + 3.2), (brk_x + 0.1, 0.9, brk_z + 0.4))])
    d.roll(clip, n, k.rolling(cam))
    d._coop = k


CUT_LEFT = -1.2    # seconds of cutting still to go when the shot ends (negative: it's through that long before)


def s_coop_cut(d, clip, n):
    """...while the other, the wire cutters crosswise in her mouth, snips at the south fence by the red ribbon."""
    from breakowt import coop
    k = d._coop
    st = k.st
    cx, cz = coop.L1_CUT
    k.place("me", cx - 0.1, cz + 1.15, yaw=180.0)
    # the cut finishes a second before the shot ends: the wire patch parts (the snipped ends spring back off the
    # posts) and she drops the cutters by the fence
    left = coop.L1_CUT_SECS - st["cut"] - (n * DT + CUT_LEFT)
    if left > 0:
        k.run(left)
    k.c.rings_t = 0.0
    # from outside the fence, face on: the cutters crosswise in her mouth, the red ribbon on the post beside her
    # (back from the wire patch, square on, so both its posts are in the shot and the strands part in front of
    # her rather than sweeping across the lens)
    cam = free_cam(d, [(0.0, (cx + 0.5, 1.15, cz - 4.4), (cx - 0.1, 0.95, cz + 0.6)),
                       (n * DT, (cx + 0.4, 1.1, cz - 3.9), (cx - 0.1, 0.95, cz + 0.6))])

    def hold(i):
        k.place("me", cx - 0.1, cz + 1.15, yaw=180.0)
    d.roll(clip, n, k.rolling(cam, hold))
    k.cut()


def s_coop_legup(d, clip, n):
    """Level 3, penned in: one cow braces by the water butt, the other climbs over the fence on her back."""
    from breakowt import coop
    from ursina import held_keys
    k = Coop(d)
    k.level(2)
    bx, bz = coop.L3_BOOST
    k.place("me", bx, bz, yaw=90.0)
    k.place("other", bx - 2.6, bz, yaw=90.0)
    k.run(0.4)
    k.tab()                     # into the climber; the braced cow stays put
    k.place("me", bx - 2.4, bz, yaw=90.0)
    k.run(0.2)
    g = d.g
    k.cinematic("night", NIGHT_LIGHT)
    cam = free_cam(d, [(0.0, (bx + 7.0, 1.9, bz - 4.8), (bx + 0.6, 1.0, bz)),
                       (n * DT, (bx + 6.5, 2.0, bz - 4.4), (bx + 1.2, 1.1, bz))])

    def walk(i):
        # she walks up into the braced cow (the camera has the controls, so she's moved for it) and stays
        # against her until the game puts her up and over
        if not k.st["boost"]:
            x = min(bx - 1.35, bx - 2.4 + i * DT * 1.8)
            k.place("me", x, bz, yaw=90.0)
    d.roll(clip, n, k.rolling(cam, walk))
    k.cut()
    d._coop = k


LAMP_LINE_AT = 5        # frames in before Moogenes speaks


def s_coop_lamp(d, clip, n):
    """...past Moogenes, who goes round at night with a lamp, looking for one honest cow (coop.COOP_TALK)."""
    k = Coop(d)
    k.level(2)
    g = d.g
    if k.c.my_id() % 2:
        k.tab()                 # the black and white cow: Moogenes is red as well
    m = k.c.crew["sirloin"]
    r = math.radians(m.yaw)
    fx, fz = math.sin(r), math.cos(r)
    ox, oz = k.c._spawn(2, 1)[0], k.c._spawn(2, 1)[2]
    k.place("other", ox, oz)
    k.place("me", m.x + fx * 4.1, m.z + fz * 4.1, yaw=m.yaw + 180.0)
    k.run(0.8)
    k.c.say_q = []              # Moocrates' opening line for the level
    k.c._next_box()
    k.run(0.1)
    keep = (g.ui.popup, g.ui.popup_bg)
    k.cinematic("night", NIGHT_LIGHT)
    for e in keep:
        e.world_parent = g.ui.root
    # from the side, so it's the two of them and the lamp between
    mx, mz = m.x + fx * 2.0, m.z + fz * 2.0
    sx, sz = fz, -fx
    cam = free_cam(d, [(0.0, (mx + sx * 5.0 + fx * 1.6, 1.75, mz + sz * 5.0 + fz * 1.6), (mx, 1.25, mz)),
                       (n * DT, (mx + sx * 4.5 + fx * 1.2, 1.7, mz + sz * 4.5 + fz * 1.2), (mx, 1.25, mz))])

    def talk(i):
        if i == LAMP_LINE_AT:
            k.c._crew_talk("sirloin")
    d.roll(clip, n, k.rolling(cam, talk))
    k.cut()
    restore_ui(g, keep)


def s_coop_door(d, clip, n):
    """The last level, inside the plant: one cow on the pedal, and the other going down the line by her teeth, getting
    her legs up and going over the fence."""
    from breakowt import coopline as L
    k = Coop(d)
    k.level(3)
    k.st["kt"] = L.RAIL_Z
    k.place("me", *L.PEDAL, yaw=125.0)
    k.st["kg"] = [[1 - k.c.my_id(), 62.6, k.st["kl"]]]
    line = k.c._own().line
    line.meets = lambda *a: None                     # (nothing has her off it: playing both cows, she can't get her legs up)
    show = line.place_others

    def legs(dt, gs):                                # so they're put up for her, every frame: the game puts them down again
        x = k.st["kg"][0][1] + line.kl - k.st["kg"][0][2]
        k.other()["crouch"] = -1.05 < x - L.FENCE_X < 0.9
        show(dt, gs)
    line.place_others = legs
    k.run(0.5)
    k.st["kg"] = [[1 - k.c.my_id(), 63.7, k.st["kl"]]]
    k.cinematic("night", PLANT_LIGHT)
    cam = free_cam(d, [(0.0, (69.4, 1.7, -45.6), (63.6, 1.9, -40.4)),
                       (n * DT, (69.9, 1.7, -45.4), (65.6, 1.9, -40.4))])
    d.roll(clip, n, k.rolling(cam, lambda i: k.place("me", *L.PEDAL, yaw=125.0)))
    del line.meets, line.place_others
    k.other()["crouch"] = False
    k.cut()


# ---------------------------------------------------------------------- Everybody Out
def herd_level(d):
    """The open farm, things where they are on the first of its nights, with the herd up and about."""
    from breakowt import coop, coopherd
    k = getattr(d, "_herd", None)
    if k is not None and d.g.coop is k.c and k.c.phase == "play" and k.c.level == coop.HERD_LV:
        return k, k.c._own()
    k = Coop(d)
    k.level(coop.HERD_LV)
    own = k.c._own()
    if own.night is not coopherd.NIGHTS[0]:
        own.next = 0
        k.level(coop.HERD_LV)
        own = k.c._own()
    k.c.follow = False
    k.hush()
    d._herd = k
    return k, own


def s_card_herd(d, clip, n):
    card(d, clip, n, "Everybody Out", "You have one night to get all 42 cows off the farm.")


def s_herd_moo(d, clip, n):
    """Out through the pasture gate: one cow, her friend stood on her back, and most of the herd coming along behind."""
    k, own = herd_level(d)
    k.st["doors"] |= 1
    me = k.c.my_id()
    k.place("me", -50.0, -24.0, yaw=180.0)
    k.other().update(on=[me, 0.0, 0.0], yaw=92.0)
    k.walk([(-44.0, -44.0), (-30.0, -36.0), (-20.0, -35.0)], 3.0, moo=4.0)
    assert own.herd.following(me) >= 15, f"only {own.herd.following(me)} of the herd came"
    k.cinematic("night", NIGHT_LIGHT)
    x0, z0 = d.g.player.x, d.g.player.z
    cam = free_cam(d, [(0.0, (-12.4, 1.35, -33.4), (-20.5, 1.8, -35.3)), (n * DT, (-6.4, 1.8, -32.8), (-15.0, 1.6, -35.5))])

    def on(i):
        k.place("me", x0 + 2.4 * i * DT, z0 - 0.1 * i * DT, yaw=92.0)
        if i == 8:                          # (over the two of them, as her friends see it)
            moos.append(Bubble(k.stand_in, "Moo!", y=4.1, life=1.9))
            k.c.moo_n += 1
        for m in moos:
            m.update(DT)
        for at, h in answers:
            if i == at:
                d.g.life._herd_moo(h)
    from breakowt.npc import Bubble
    moos = []
    # and the nearest of them answer, on the side where the two of them aren't in front of it
    near = sorted((h for h in d.g.herd if h.z > z0 + 3.2), key=lambda h: math.hypot(h.x - x0, h.z - z0))
    answers = list(zip((44, 64), near[:5:4]))
    d.roll(clip, n, k.rolling(cam, on))
    k.cut()
    k.other().pop("on")


def s_herd_rope(d, clip, n):
    """Chuck's got one of them on a rope and he's walking her home. Here comes the other one."""
    from breakowt import coopherd
    k, own = herd_level(d)
    c, ch = k.c, k.c.chuck
    k.st["doors"] |= 1
    for cow, (x, z, yaw, lie) in zip(own.herd.cows, own.herd_spots()):      # back in the pasture, all of them
        cow.x, cow.z, cow.yaw, cow.lie, cow.state, cow.way = x, z, yaw, lie, 0, []
    k.place("me", 20.0, -20.0, yaw=200.0)
    k.place("other", 14.5, -44.0, yaw=270.0)
    ch.start_patrol(coopherd.ROUTE, night=True, torch=True)
    ch.steady = 0.0
    ch.place(11.5, -44.0, 270.0)
    own.caught(1 - c.my_id(), None)
    k.run(3.0)
    k.cinematic("night", NIGHT_LIGHT)
    hit = 62
    x1, z1 = ch.x - 2.3 * hit * DT, ch.z
    cam = free_cam(d, [(0.0, (x1 + 1.0, 1.7, z1 - 7.4), (x1 + 2.6, 1.1, z1)), (n * DT, (x1 + 0.2, 1.5, z1 - 6.2), (x1 + 0.6, 0.9, z1))])
    sm = {"down": False}

    def charge(i):
        # in past the camera and round the end of the rope, head down, and no further than his back
        s = max(1.35, 7.4 * (hit - i) * DT + 1.35)
        ux, uz = 0.76, -0.65
        if not sm["down"]:
            tx, tz = ch.x, ch.z
            k.place("me", tx + ux * s, tz + uz * s, yaw=math.degrees(math.atan2(-ux, -uz)))
            k.stand_in.graze = 0.75 * max(0.0, min(1.0, 1.0 - (hit - 12 - i) / 10.0))
        if i == hit:
            p = d.g.player
            c._butted(c.my_id(), p.x, p.z, p.yaw, True)
            d.g.audio.play("headbutt", vol=0.8)
            sm["down"] = True
            assert ch.mode == "down", ch.mode
    d.roll(clip, n, k.rolling(cam, charge))
    k.cut()
    ch.set_on(False)


def s_herd_hen(d, clip, n):
    """He's seen her. She's got a hen."""
    from breakowt import coopherd
    k, own = herd_level(d)
    c, ch = k.c, k.c.chuck
    me, hen = c.my_id(), coopherd.HENS[0]
    k.place("other", -40.0, -50.0)
    k.place("me", 3.0, -30.0, yaw=0.0)
    k.st["things"][hen] = [3.0, -30.0, me, 0.0]
    ch.start_patrol([(3.0, -28.0), (3.0, -18.0)], night=True, torch=True)
    ch.steady = 0.0
    ch.place(3.0, -22.5, 180.0)
    c.invuln[0] = c.invuln[1] = 99.0
    k.run(0.2)
    k.cinematic("night", NIGHT_LIGHT)
    cam = free_cam(d, [(0.0, (11.0, 1.7, -27.6), (3.0, 1.5, -26.6)), (22 * DT, (10.6, 1.7, -27.4), (3.0, 1.5, -26.4)),
                       (48 * DT, (7.4, 1.8, -26.6), (3.0, 1.75, -24.0)), (n * DT, (6.8, 1.85, -26.4), (3.0, 1.8, -23.8))])

    def throw(i):
        k.place("me", 3.0, -30.0, yaw=0.0)
        if i == 22:
            own._send_hen(hen, 3.0, -29.0, math.degrees(math.atan2(ch.x - 3.0, ch.z + 29.0)), 14.0)
        if i > 22:              # (he'd turn his back on us, feeling about)
            ch.yaw = 180.0 - 48.0 * ease((i - 40) / 16.0) + 7.0 * math.sin(i * 0.35) * ease((i - 40) / 16.0)
            ch._apply()
    d.roll(clip, n, k.rolling(cam, throw))
    k.cut()
    ch.set_on(False)


def s_herd_over(d, clip, n):
    """Three bales against the broken bit of the east fence, and they come over it one after another."""
    from breakowt import coopherd
    k, own = herd_level(d)
    g, c = d.g, k.c
    for b in coopherd.BALES[:3]:
        own._lay(b, 77.0, 6.0)
    k.run(0.5)
    assert k.st["ways"] & 2, "no way over the hay"
    for i, cow in enumerate(own.herd.cows[:26]):
        cow.x, cow.z, cow.way, cow.lie, cow.state = 62.0 + i % 5 * 2.2, 1.0 + i // 5 * 2.2, [], False, 0
    k.place("other", 90.0, 11.0, yaw=250.0)
    k.place("me", 74.0, 6.0, yaw=90.0)
    k.run(0.3)
    c.input("m")
    k.run(0.5)
    # up the hay and over, as you would
    from ursina import held_keys
    p = g.player
    held_keys["w"] = 1
    for i in range(300):
        p.yaw = 90.0
        if i % 10 == 0 and p.x < 80.5:
            c.input("space")
        d.idle_frames(1)
        if p.x > 87.0:
            break
    held_keys["w"] = 0
    assert p.x > 85.0, f"she didn't get over ({p.x:.1f}, {p.z:.1f})"
    c.input("m")
    k.run(0.2)
    g.life.choir_cd = 99.0
    for cow in g.herd:              # only the ones already over answer: the rest's moos would be behind the ones on the hay
        for b in cow.bubbles:
            b.kill()
        cow.bubble = lambda text, life=2.2, cow=cow: type(cow).bubble(cow, text, life) if cow.x > 84.5 else None
    k.cinematic("night", NIGHT_LIGHT)
    x0, z0 = p.x, p.z

    def lead(i):
        """You, off up the hill, not so fast that they lose you."""
        s = min(16.0, 3.4 * i * DT)
        k.place("me", x0 + 0.62 * s, z0 + 0.785 * s, ground_y(g, x0 + 0.62 * s, z0 + 0.785 * s), yaw=38.0)
        if i == 40:
            c.moo_n += 1
    cam = free_cam(d, [(0.0, (84.6, 1.2, -1.6), (80.2, 1.8, 6.0)), (n * DT, (86.0, 1.4, -2.2), (81.2, 1.7, 6.0))])
    d.roll(clip, n, k.rolling(cam, lead))
    k.cut()


NIGHT_LIGHT = 2.3    # level 3 is at night: its own sky and stars, brighter, so the moment reads on a small screen
PLANT_LIGHT = 1.7    # and level 4's inside, by the EXIT sign's light and the one lamp


COOP_GAP = 40       # frames of plain black after the story's last shot, before the co-op card (Ethan: "all black and
                    # then a few seconds before the co-op stuff")


def s_card_coop(d, clip, n):
    """Black for a moment, then the co-op card fades up on the black: the trailer's second half starts here, with
    its own music."""
    g = d.g
    g.runner.stop_all()
    d.frozen = True
    hide_ui(g)
    g.ui.letterbox(False)
    g.ui.set_fade(1.0, (0, 0, 0))
    g.ui.title_card("", "", 0)

    def each(i):
        a = ease(min(1.0, max(0.0, (i - COOP_GAP) / 12.0)))
        g.ui.title_card("Co-op mode" if a > 0 else "", "Escape with your friends." if a > 0 else "", a)
    d.roll(clip, n, each)
    g.ui.title_card("", "", 0)


def s_card_coop_how(d, clip, n):
    card(d, clip, n, "Bring a friend.", "Co-op for two to four cows online, or play both cows yourself.")


def s_end_card(d, clip, n):
    card(d, clip, n, "BREAKOWT", "Seven Days to Steak\nFree on GitHub")


ALL = [
    (1, "title", 58), (2, "card_acres", 58), (3, "aerial", 116), (18, "headcount", 116), (4, "moocrates", 116), (5, "oak_herd", 58),
    (6, "archimoodes", 117), (7, "card_bbq", 58), (8, "moohole", 58), (9, "cluckydides", 116),
    (10, "mail", 58), (11, "dusk_truck", 116), (12, "farmhouse", 116), (13, "fusebox", 116),
    (14, "card_sunday", 87), (15, "tractor", 85), (16, "gate", 85), (17, "boss", 172),
    # (after it came Chuck's last charge and the herd on the open road. Ethan: it gave away too much of the ending)
    # the co-op half: black, its card, then a leg up over the fence and the levels' other escapes, to its own music
    (20, "card_coop", 100), (21, "coop_legup", 80), (22, "coop_lamp", 100), (23, "coop_trough", 75),
    (24, "coop_button", 45), (25, "coop_cut", 66), (26, "coop_door", 80),
    # and Everybody Out
    (27, "card_herd", 90), (28, "herd_moo", 100), (29, "herd_rope", 110), (30, "herd_hen", 85), (31, "herd_over", 100),
    (32, "card_coop_how", 90), (33, "end_card", 150),
]
PAGE_ONLY = ("aerial", "coop_button", "coop_cut")       # filmed for the page (siteclips.py); the trailer goes without them
COOP_FIRST = 20
# shots the trailer uses only part of: (first frame, frames). The boss: just his "I LOST, but I WRESTLED!" and the bucket
# From the co-op card on, everything's a number of beats long (15 frames each): the cuts are on the music
PART = {"boss": (86, 86), "coop_legup": (15, 60), "coop_lamp": (0, 90), "coop_door": (0, 75), "herd_moo": (0, 90),
        "herd_rope": (0, 105), "herd_hen": (0, 75), "herd_over": (0, 90)}
# (looked at frame by frame: the radio coming at the camera, bigger in each, which film.blinks takes for a flicker)
FLIES_PAST = {"boss": range(155, 160)}


def noises():
    """What you hear in the co-op half besides its music, by shot: [(frame, sound, how loud, left or right)]. The frames are the
    shot's own, counted from where it's filmed."""
    from breakowt import synth as sy

    def moo(who, kind):
        return sy.moo(kind=kind, **sy.VOICES[who])
    return {
        "card_coop": [(COOP_GAP + 16, moo("cowleen", "question"), 0.2, 0.5), (COOP_GAP + 36, moo("player", "short"), 0.2, -0.5)],
        "coop_legup": [(46, sy.sfx_boing(), 0.16, 0.0), (68, sy.sfx_thump(0.4, 55), 0.3, 0.2)],
        "coop_lamp": [(6, moo("sirloin", "medium"), 0.3, -0.3)],
        "coop_trough": [(k, sy.metal_hit(0.6, 170), 0.1, -0.2) for k in (6, 20, 34)],
        "coop_door": [(4, sy.sfx_chain_rattle(), 0.14, 0.0), (10, sy.sfx_whoosh(0.5), 0.12, 0.2)],
        "herd_moo": [(8, moo("player", "exclaim"), 0.36, 0.0), (44, moo("moomaw", "short"), 0.2, 0.6), (64, moo("cowpernicus", "medium"), 0.18, 0.4)],
        "herd_rope": [(52, sy.sfx_whoosh(0.35), 0.14, 0.4), (62, sy.sfx_bonk(), 0.4, 0.0), (68, sy.sfx_thump(0.5, 48), 0.4, -0.2)],
        "herd_hen": [(22, sy.sfx_whoosh(0.35), 0.16, -0.4), (25, sy.squawk(), 0.24, 0.0), (52, sy.chicken_cluck(3), 0.2, 0.0)],
        "herd_over": [(40, moo("cowleen", "exclaim"), 0.24, 0.3)],
    }


OPENING, FIGHT, TUNE = 0.7, 1.0, 0.82       # how loud the band is, the game's Sunday fight, and the band again: it comes out level


def used():
    """The trailer's cut: [(number, name, first frame, frames)]."""
    return [(num, name) + PART.get(name, (0, n)) for num, name, n in ALL if name not in PAGE_ONLY]


def heard(work, num, name, first, n, x, at):
    """What the game played in this shot (trailer.Director wrote it down while filming), into x from second `at`."""
    import json
    import numpy as np
    import film
    import trailer_music as tm
    from breakowt.engine.assets import AUDIO_DIR
    log = json.loads((work / f"{num:02d}_{name}.json").read_text())

    def wav(sound):
        return film.sound(AUDIO_DIR / f"{sound}.wav").mean(0)
    for i, sound, vol, pan, rate in log["once"]:
        if first <= i < first + n and not sound.startswith("type"):         # (not the text ticking out: there's a tune on)
            s = wav(sound)
            if rate != 1.0:
                s = np.interp(np.arange(0, len(s) - 1, rate), np.arange(len(s)), s)
            tm.lay(x, at + (i - first) / FPS, s, vol, pan)
    size = round(n / FPS * film.RATE)
    t = np.arange(size) / film.RATE * FPS + first
    for sound, on in log["loops"].items():
        k, vol, pan, rate = np.array(on, float).T
        s = wav(sound)
        turn = np.cumsum(np.interp(t, k, rate)) + round(at * film.RATE)     # (birds don't start again at every cut)
        s = np.interp(turn % len(s), np.arange(len(s)), s) * np.interp(t, k, vol, left=0.0, right=0.0)
        edge = np.minimum(1.0, np.minimum(np.arange(size), np.arange(size)[::-1]) / (0.03 * film.RATE))
        a = (np.interp(t, k, pan) + 1) * math.pi / 4
        i = round(at * film.RATE)
        x[:, i:i + size] += (np.stack([np.cos(a), np.sin(a)]) * 1.414 * s * edge)[:, :max(0, x.shape[1] - i)]


def soundtrack(work, total):
    """The trailer's sound. The story half: the farm's band (trailer_music.opening), the game's own Sunday fight from the tractor on, and
    under them whatever the game played in each shot, fading out into the black. Quiet through the black. Then from the co-op card to
    the end, the hoedown (trailer_music.tune) with those shots' noises over it.
    (The story half had the first trailer's own audio under it until Ethan, who liked the hoedown, asked for the opening to match.)"""
    import numpy as np
    import film
    import trailer_music as tm
    from breakowt.engine.assets import AUDIO_DIR
    at, starts = 0, {}
    for _, name, _, n in used():
        starts[name] = at
        at += n
    assert at == total
    zero = starts["card_coop"] + COOP_GAP
    # the tunes' own turns have to be where the pictures' are
    for name, beat in (("card_acres", tm.CARD), ("headcount", tm.COUNT), ("oak_herd", tm.OAK), ("card_bbq", tm.BBQ), ("moohole", tm.HOLE),
                       ("dusk_truck", tm.DUSK), ("farmhouse", tm.HOUSE), ("fusebox", tm.FUSES), ("card_sunday", tm.SUNDAY), ("tractor", tm.FIGHT)):
        assert starts[name] == round(beat * tm.STORY_FRAMES), (name, starts[name] / tm.STORY_FRAMES, beat)
    for name, beat in (("coop_legup", tm.LEVELS), ("card_herd", tm.STOP), ("herd_moo", tm.HERD), ("card_coop_how", tm.RISE), ("end_card", tm.END)):
        assert starts[name] - zero == beat * tm.BEAT_FRAMES, (name, (starts[name] - zero) / tm.BEAT_FRAMES, beat)
    assert total - zero == tm.LAST * tm.BEAT_FRAMES, (total - zero) / tm.BEAT_FRAMES
    assert film.RATE == tm.SR
    # the story
    x = np.zeros((2, round(starts["card_coop"] / FPS * film.RATE)))
    band = tm.opening() * OPENING
    x[:, :band.shape[1]] += band
    i = round(starts["tractor"] / FPS * film.RATE)
    fight = film.sound(AUDIO_DIR / "music_boss.wav") * FIGHT
    x[:, i:] += fight[:, :x.shape[1] - i]
    for num, name, first, n in used():
        if starts[name] < starts["card_coop"]:
            heard(work, num, name, first, n, x, starts[name] / FPS)
    x = np.tanh(x * 0.8) / 0.8                      # (his shotgun, on top of a band)
    # and the co-op half
    noise = [((starts[name] - PART.get(name, (0, 0))[0] + i - zero) / FPS, s, gain, pan)
             for name, those in noises().items() for i, s, gain, pan in those]
    return np.concatenate([
        film.fade(x.astype(np.float32), out=1.2),
        np.zeros((2, round(COOP_GAP / FPS * film.RATE)), np.float32),
        film.fit(tm.tune(noise) * TUNE, (total - zero) / FPS)], axis=1)
