"""The game: owns every system and exposes the scripting API used by the story."""
from __future__ import annotations

import contextlib
import math
import random
import sys
import time as _time
import uuid

from ursina import Button, Entity, Text, application, camera, color, curve, destroy, mouse, scene, window
import time

from .engine.assets import SAVE_DIR, SHOT_DIR, tex, FONT_DIR
from .engine.audio import AudioManager
from .engine.physics import Physics
from .engine.persistence import read_json, write_json
from .engine.script import ScriptRunner
from .engine.shading import Environment, FARM_SHADER
from .engine.meshbuilder import MeshBuilder
from .interact import Handler, InteractionSystem, Interactable
from .items import ITEMS, SLOT_KEYS, Inventory, the
from .npc import FRIENDS, Bubble, HerdCow, Hen, NPCCow
from .pad import JOIN, MENU, PLAY, PLAY_COOP, PLAY_SOLO, TALK, WHEEL, Devices, Pad, spin
from .farmer import Farmer
from .player import Player, REUSABLE, THROWABLE
from .ui import UI, C, CREAM, BRASS, DIM
from .world import World, PASTURE, in_pond, coop_at
from . import itemmodels, models, npc
from .marker import YELLOW, StepMarker

# what the crew moo back at you: just moos, each in their own way
MOO_BUBBLES = {
    "sirloin": ["MOOOO.", "MOO!", "MOOO!"],
    "moomaw": ["Mooo-oo.", "Moo.", "Mooo..."],
    "mooriarty": ["psst. moo.", "moo.", "...moo."],
    "cowpernicus": ["Moo.", "Moo?", "Moo moo."],
    "moozart": ["Moo.", "Mm. Moo.", "Moo..."],
    "cowleen": ["Moo.", "Moo!", "Moo?"],
}

TALK_ROOM = 3.0         # how far you stand from the middle of a cow you're talking to: about a metre and a half off her nose

CAUGHT_LINES = [
    "HEY! How'd you get out here?!",
    "Well, well, well. A cow. Out here. Doin' cow crimes.",
    "Oh no you don't. Back to the pasture, missy.",
    "Now how in the heck did you get through the fence? Again?",
    "Forty-seven! You're supposed to be relaxing! Stress makes the meat tough!",
    "Don't make me get the good rope.",
    "What are you, a cat? Get back in there.",
    "You run around like that, you're burnin' off all my marbling!",
    "Where d'you think you're goin'? There's nothin' out there for a cow but traffic and vegans.",
]
CAUGHT_AFTER = [
    "Chuck marched you back to the pasture, and put 'fix fence' on his list again.",
    "Chuck walked you home and lectured you about boundaries the whole way.",
    "You're back in the pasture, and Chuck's out there counting the fence posts.",
    "Chuck put you back in the pasture and gave your rump a pat. Then he gave it a squeeze.",
    "Chuck walked you back and explained the difference between chuck and brisket.",
]


# Graphics presets. res_h caps the height the 3D scene is drawn at (the UI always draws at the
# window's full resolution); herd_lod is how far away a herd cow switches to its one-piece model. That model is
# the same cow built low-poly (a third of the triangles, one draw call), so it can take over close in.
QUALITY = {
    "low": dict(res_h=720, msaa=0, fxaa=True, shadows=False, shadow_size=1024, shadow_every=2,
                herd_lod=12, herd_shadows=False),
    # medium redraws the sun's shadow map every other frame: it was about a quarter of the frame, and at 60 fps a
    # cow's shadow trailing by one frame doesn't show
    "medium": dict(res_h=1080, msaa=0, fxaa=True, shadows=True, shadow_size=1024, shadow_every=2,
                   herd_lod=18, herd_shadows=False),
    "high": dict(res_h=0, msaa=4, fxaa=False, shadows=True, shadow_size=2048, shadow_every=1,
                 herd_lod=30, herd_shadows=True),
}
QUALITY_NAMES = {"low": "Low", "medium": "Medium", "high": "High"}

# Single player's controls, as the pause menu lists them: (key as shown, what it does, the keys Game.input takes for
# it; None for held keys and the mouse, which the player reads every frame). tools/uicheck.py presses each one and
# checks it does something, and that every key Game.input handles is on this list. README's table says the same.
CONTROLS = [
    ("WASD", "walk", None), ("Mouse", "look", None), ("Shift", "gallop", None), ("C", "crouch", ("c",)),
    ("Space", "hop", ("space",)), ("E", "use / talk", ("e",)), ("Left click", "headbutt", ("left mouse down",)),
    ("Right click", "back-kick", ("right mouse down",)), ("Q", "use what's in your mouth", ("q",)),
    ("R", "throw", ("r",)), ("M", "moo", ("m",)), ("1-0 / wheel", "pick an item", ("1", "scroll down")),
    ("Tab", "journal & map", ("tab", "j")), ("H", "hint", ("h",)),
]
KEYS_HINT = "[Tab] journal & map    [H] hint"       # the standing reminder, bottom left


def control_rows(rows):
    """(key, what it does) pairs for UI.controls_panel."""
    return [(k, a) for k, a, _ in rows]


def aim_camera(look):
    """Point the (scene-parented) camera at `look`, level, no roll. Ursina's look_at turns the shortest way
    from wherever the camera was pointing, so a cut that faces the other way flips it upside down."""
    cx, cy, cz = camera.world_position
    dx, dy, dz = look[0] - cx, look[1] - cy, look[2] - cz
    if abs(dx) + abs(dy) + abs(dz) < 1e-6:
        return
    camera.rotation = (-math.degrees(math.atan2(dy, math.hypot(dx, dz))), math.degrees(math.atan2(dx, dz)), 0)


class Game(Entity):
    def __init__(self, args, fonts):
        super().__init__()
        self.args = args
        self.debug = getattr(args, "debug", False)
        self.fonts = fonts
        self.env = Environment(shadows=False)     # apply_quality() turns them on
        self.quality = "medium"
        self.postfx = None
        self.auto_res = True          # tests turn it off: their clock runs at a fixed rate
        self.auto_scale = 1.0
        self._ar = [0.0, 0, 0]
        self.audio = AudioManager()
        self.phys = Physics()
        self.ia = InteractionSystem(self)
        self.runner = ScriptRunner()
        self.runner.on_error = self._script_error
        self.flags: dict = {}
        self.stats: dict = {}
        self.inv = Inventory(self)
        self.state = "loading"
        self.log = None             # --playtest: notes on where the player gets stuck (playtest.py)
        self.coop = None            # a co-op session (coop.py) while state is "coop"
        self.in_dialogue = False
        self.talker = None          # the cow you're talking to
        self.cutscene = False
        self.busy = False           # an interaction script is running
        self._advance = False
        self.noise_masks: list = []
        self.day = 0
        self.step_i = 0
        self.day_title = ""
        self.day_sub = ""
        self.objectives: list = []
        self.side_quests: dict = {}
        self.target = None
        self.cam_free = False
        self.enemies: list = []
        self.step_marker = None         # where to go next (marker.py): made the first time it's wanted
        self.knockables: list = []
        self.vehicle = None
        self.hint_text = ""
        self.restricted_fn = None
        self.carrying = None
        self.herd_t = 0.0
        self.herd_i = 0
        self.music_zone = None
        self.fullscreen = not getattr(args, "windowed", False)
        self.pad = Pad(Devices())
        self._pad_listed = False        # whether the controller was going through a list last frame
        self._from_pad = False
        self._shook = 0.0
        self.ui = UI(self, fonts)
        self.world = World(self)
        roofed = ("barn", "coop", "cowshed", "house", "processing", "shed")
        self.env.indoors_at = lambda x, y, z: any(n in roofed for n in self.phys.zones_at(x, z, y))
        self.player = Player(self)
        self.farmer = Farmer(self)
        self.cows = {k: NPCCow(self, k, (0, 0, 0)) for k in FRIENDS}
        self.herd: list[HerdCow] = []
        rnd = random.Random(47)
        for i in range(42):
            x0, x1, z0, z1 = PASTURE
            for _ in range(50):
                x, z = rnd.uniform(x0 + 3, x1 - 3), rnd.uniform(z0 + 3, z1 - 16)
                if not in_pond(x, z, 2) and not self.phys.blocked_at(x, z, 1.2) and math.hypot(x + 50, z + 35) > 4:
                    break
            self.herd.append(HerdCow(self, i, (x, z), rnd.uniform(0, 360)))
        self.hens = [Hen(self, coop_at(rnd.uniform(38, 46), rnd.uniform(-40, -34))) for _ in range(4)]
        self._build_knockables()
        from .story import Story
        self.story = Story(self)
        from .steamplay import SteamPlay
        self.steam = SteamPlay(self)
        from .moodals import Moodals
        from .life import Life
        self.moodals = Moodals(self)
        self.life = Life(self)
        self.load_settings()
        self._start_postfx()
        self.apply_quality()
        self.refresh_hotbar()
        self.set_mouse(True)

    # ------------------------------------------------------------------
    # errors
    # ------------------------------------------------------------------
    def _script_error(self, s):
        print("SCRIPT ERROR in", s.name, "\n", s.error, file=sys.stderr)
        if self.debug:
            self.ui.popup_sub("Script error: see console", 5)
        self.in_dialogue = False
        self.ui.dlg_hide()
        if s.name == "story":
            # never leave the player stuck: release controls
            self.cutscene_end_now()

    # ------------------------------------------------------------------
    # knockable props (distractions)
    # ------------------------------------------------------------------
    def _build_knockables(self):
        spots = [("buckets", (-2.6, -26.5), "Stack of buckets"), ("milkcans", (14.5, -12.5), "Milk cans"),
                 ("feedbin", coop_at(33, -24.5), "Feed bin"), ("trashcan", (63.2, 29.0), "Trash can"),
                 ("milkcans2", (-15.5, -40), "Milk cans"), ("buckets2", (36.5, 3), "Stack of buckets"),
                 ("trashcan2", (70.5, 43), "Trash can")]
        for key, (x, z), name in spots:
            ent = Entity(position=(x, 0, z))
            # each bucket and churn goes over by itself (the whole heap used to tip like one block, half of it in the air)
            bits = []
            for shape, stood, lies, turned in next(v for h, v in itemmodels.HEAPS.items() if h in key):
                mb = MeshBuilder()
                shape(mb)
                bits.append((Entity(parent=ent, model=mb.build(solid_rect=models.WHITE), texture=tex("atlas"), shader=FARM_SHADER,
                                    position=stood), stood, lies, turned))
            col = self.phys.add_circle(x, z, 0.45, 0, 1.0, sight=False)
            self.world.nav_avoid(x, z, 0.45)
            ia = self.ia.add(Interactable(f"knock_{key}", (x, 0.6, z), 0.6, name, None, "Knock over", 2.4))
            k = {"key": key, "ent": ent, "bits": bits, "col": col, "ia": ia, "down": False, "t": 0.0, "x": x, "z": z}
            ia.handlers.append(Handler("Knock over (noisy!)", lambda g, k=k: g.knock(k), lambda g, k=k: not k["down"],
                                       scope="global"))
            ia.on_headbutt = lambda g, k=k: g.knock(k)
            ia.on_rock = lambda g, p, k=k: g.knock(k)
            self.knockables.append(k)

    def knock(self, k):
        if k["down"]:
            return
        k["t"] = 45.0
        self.tip_over(k)
        self.audio.play("crash", vol=1.0, pos=(k["x"], 0.5, k["z"]), rng=60)
        self.noise((k["x"], 0.5, k["z"]), 40, source="crash")
        self.stats["knocked"] = self.stats.get("knocked", 0) + 1
        self.event("knock", key=k["key"])

    @staticmethod
    def tip_over(k):
        """Over it goes, each thing in it by itself."""
        k["down"] = True
        k["ent"].rotation_y = random.uniform(0, 360)
        for i, (e, stood, lies, turned) in enumerate(k["bits"]):
            e.rotation_y = turned[1]
            e.animate_rotation(turned, duration=0.32 + i * 0.07, curve=curve.in_quad)
            e.animate_position(lies, duration=0.32 + i * 0.07, curve=curve.out_quad)

    @staticmethod
    def stand_up(k, over=0.0):
        """Everything back as it was, at once or over this many seconds."""
        k["down"], k["t"] = False, 0.0
        for e, stood, _, _ in k["bits"]:
            for a in list(e.animations):           # (it may still be falling)
                a.kill()
            if over:
                e.animate_rotation((0, 0, 0), duration=over)
                e.animate_position(stood, duration=over)
            else:
                e.position, e.rotation = stood, (0, 0, 0)

    def _update_knockables(self, dt):
        p = self.player
        for k in self.knockables:
            if not k["down"] and p.walking_into(k["x"], k["z"], 0.45):
                # walked (or galloped) into it: sneak if you'd rather it stayed up
                self.knock(k)
            if k["down"]:
                k["t"] -= dt
                if k["t"] <= 0:
                    d = math.hypot(self.player.x - k["x"], self.player.z - k["z"])
                    if d > 12:
                        self.stand_up(k)

    # ------------------------------------------------------------------
    # mouse / window
    # ------------------------------------------------------------------
    def set_mouse(self, locked):
        mouse.locked = locked
        mouse.visible = not locked and not self.pad.active
        # Ursina ray-picks the scene under the cursor every frame (and walks every entity when it
        # misses). With the cursor locked for looking around nothing is clickable, so skip it.
        mouse.update_step = 10 ** 9 if locked or self.pad.active else 1

    # ------------------------------------------------------------------
    # graphics quality
    # ------------------------------------------------------------------
    def _start_postfx(self):
        from .engine import gpuprobe
        from .engine.postfx import PostFX
        if gpuprobe.POSTFX_OK:
            self.postfx = PostFX(application.base)
        from direct.showbase.DirectObject import DirectObject
        self._win_events = DirectObject()
        self._win_size = None
        self._win_events.accept("window-event", self._on_window_event)

    def _on_window_event(self, win):
        size = (win.getXSize(), win.getYSize())
        if win == application.base.win and size != self._win_size:
            self._win_size = size
            self.apply_quality(rescale_only=True)
            if getattr(self, "ui", None) is not None:
                self.ui.relayout()
            # the title menu is pinned to the left edge it was built for: rebuild it for the new shape, or a
            # narrower window cuts the logo and the buttons off
            story = getattr(self, "story", None)
            if self.state == "title" and story is not None and story.title_root is not None and story.title_buttons \
                    and self.ui.modal is None:
                sel, lit = story.title_sel, getattr(story, "title_lit", None)
                story.open_title(story.title_mode)
                if lit is not None and sel < len(story.title_buttons):
                    story._title_hl(sel)

    def apply_quality(self, name=None, rescale_only=False):
        if name in QUALITY:
            self.quality = name
            self.auto_scale = 1.0       # a quality picked by hand starts at full size again
        if self.quality not in QUALITY:
            self.quality = "medium"
        q = QUALITY[self.quality]
        if self.postfx is not None:
            h = max(1, application.base.win.getYSize())
            scale = min(1.0, q["res_h"] / h) if q["res_h"] else 1.0
            if self.quality != "high":
                scale *= self.auto_scale        # auto resolution (see _auto_res)
            if not self.postfx.apply(scale, msaa=q["msaa"], fxaa=q["fxaa"]):
                self.postfx = None
        if rescale_only:
            return
        self.env.set_shadows(q["shadows"], size=q["shadow_size"], every=q["shadow_every"])
        for h in self.herd:
            h.set_lod(q["herd_lod"], q["herd_shadows"])

    def cycle_quality(self):
        order = list(QUALITY)
        self.apply_quality(order[(order.index(self.quality) + 1) % len(order)])
        return self.quality

    def controls_enabled(self):
        return (self.state in ("play", "coop") and not self.in_dialogue and not self.cutscene and self.ui.modal is None
                and not self.cam_free)

    def toggle_fullscreen(self):
        from .engine.boot import screen_size
        from panda3d.core import WindowProperties
        self.fullscreen = not self.fullscreen
        sw, sh = screen_size()
        props = WindowProperties()
        if self.fullscreen:
            props.setUndecorated(True)
            props.setSize(sw, sh)
            props.setOrigin(0, 0)
        else:
            w, h = int(sw * 0.75), int(sh * 0.75)
            props.setUndecorated(False)
            props.setSize(w, h)
            props.setOrigin((sw - w) // 2, (sh - h) // 2)
        application.base.win.requestProperties(props)

    def screenshot(self):
        from .engine.boot import screenshot
        SHOT_DIR.mkdir(parents=True, exist_ok=True)
        p = SHOT_DIR / f"breakowt_{_time.strftime('%Y%m%d_%H%M%S')}.png"
        screenshot(str(p))
        self.ui.toast("Screenshot saved")

    # ------------------------------------------------------------------
    # settings / saves
    # ------------------------------------------------------------------
    def save_settings(self):
        try:
            d = {"volumes": self.audio.volumes, "sens": self.player.sensitivity, "invert": self.player.invert_y,
                 "quality": self.quality, "fov": self.player.fov_base,
                 "camera_bob": self.player.camera_bob, "camera_roll": self.player.camera_roll,
                 "camera_shake": self.player.camera_shake, "sprint_fov": self.player.sprint_fov,
                 "reading_scale": self.ui.reading_scale,
                 "pad_speed": self.pad.speed, "pad_invert": self.pad.invert, "pad_rumble": self.pad.rumble_on}
            write_json(SAVE_DIR / "settings.json", d)
            return True
        except OSError as error:
            self.save_failed("settings", error)
            return False

    def load_settings(self):
        try:
            d = read_json(SAVE_DIR / "settings.json") or {}
            self.audio.volumes.update(d.get("volumes", {}))
            self.player.sensitivity = d.get("sens", 1.0)
            self.player.invert_y = d.get("invert", False)
            self.player.fov_base = min(110.0, max(60.0, float(d.get("fov", 80.0))))
            for name in ("camera_bob", "camera_roll", "camera_shake"):
                setattr(self.player, name, min(1.0, max(0.0, float(d.get(name, 1.0)))))
            self.player.sprint_fov = bool(d.get("sprint_fov", True))
            self.ui.reading_scale = min(1.3, max(1.0, float(d.get("reading_scale", 1.0))))
            self.pad.speed = min(2.5, max(0.3, float(d.get("pad_speed", 1.0))))
            self.pad.invert, self.pad.rumble_on = bool(d.get("pad_invert", False)), bool(d.get("pad_rumble", True))
            q = d.get("quality")
            if q in QUALITY:
                self.quality = q
            elif d.get("shadows") is False:
                self.quality = "low"     # settings from before the presets: shadows were turned off
        except (OSError, ValueError, TypeError):
            pass

    def save_failed(self, label, error):
        """Surface a failed write once, rather than silently claiming progress was saved."""
        now = _time.monotonic()
        if now - getattr(self, "_save_error_at", -100.0) > 10:
            self._save_error_at = now
            print(f"Could not save {label}: {error}", file=sys.stderr)
            self.ui.toast(f"Couldn't save {label}. The disk might be full.")

    def checkpoint_inventory(self):
        """Recover temporary world items when a checkpoint rebuilds the day."""
        inventory = self.inv.to_dict()
        recover = {key for key in REUSABLE if f"dropped_{key}" in self.world.items}
        # (a bought one in the air is already used up: it won't land as a thing to pick up again)
        recover.update(p.kind for p in self.player.projectiles if p.alive and p.kind in REUSABLE
                       and not getattr(p, "bought", False))
        if self.story.radio_on:
            recover.add("radio")
        for key in sorted(recover):
            if not inventory["items"].get(key):
                inventory["items"][key] = 1
                if key not in inventory["order"]:
                    inventory["order"].append(key)
        return inventory

    def save_checkpoint(self):
        prev = self.load_save() or {}
        d = {"day": self.day, "step": self.step_i, "flags": self.flags, "stats": self.stats,
             "inv": self.checkpoint_inventory(), "bell": self.player.has_bell,
             "talk": self.story.talk_i,
             "max_day": max(self.day, prev.get("max_day", 1))}
        try:
            write_json(SAVE_DIR / "save.json", d)
        except OSError as error:
            self.save_failed("progress", error)
            return False
        # past a checkpoint: bought things used since the last one stay used (restarting gives back only what's
        # been used since this one)
        self.moodals.commit_attempt()
        return True

    def on_bought_used(self, key, n):
        """Inventory.remove used up n bought ones of key: they leave the profile's shared stock."""
        moodals = getattr(self, "moodals", None)
        if moodals is not None:
            moodals.use_bought(key, n)

    def load_save(self):
        return read_json(SAVE_DIR / "save.json")

    def apply_save(self, d):
        self.flags = dict(d.get("flags", {}))
        self.flags.setdefault("_run_id", uuid.uuid4().hex)
        if self.flags.get("coffee"):
            self.flags.setdefault("_coffee_day", d.get("day", 1))
        self.stats = dict(d.get("stats", {}))
        self.inv.from_dict(d.get("inv", {}))
        self.story.talk_i = dict(d.get("talk", {}))
        self.player.has_bell = d.get("bell", True)
        self.refresh_hotbar()

    # ------------------------------------------------------------------
    # queries used by AI
    # ------------------------------------------------------------------
    def player_restricted(self):
        p = self.player
        if self.restricted_fn is not None:
            r = self.restricted_fn(self)
            if r is not None:
                return r
        if self.phys.in_zone("pasture", p.x, p.z):
            return False
        return True

    def player_hidden(self):
        p = self.player
        if self.flags.get("_hiding"):
            return True
        grass = False
        for zn in self.phys.zones_named("hide"):
            if zn.contains(p.x, p.z, p.y):
                if zn.data.get("kind") in ("hay", "shrub"):
                    return True             # in the hay, or right inside a bush: hidden standing up
                grass = True
        return grass and p.crouching

    def player_lit(self):
        p = self.player
        for L in self.world.lamps.values():
            if L["on"]:
                lx, ly, lz = L["pos"]
                if math.dist((lx, lz), (p.x, p.z)) < L["radius"] * 0.6 and abs(ly - p.y) < 5:
                    return True
        return False

    def noise(self, pos, radius, source="misc", item=None):
        if self.state == "coop":
            if self.coop is not None:
                self.coop.on_noise(pos, radius, source, item)
            self.life.on_event("noise", pos=pos, radius=radius)     # a racket scatters the birds, as in the story
            return
        if self.farmer is not None:
            self.farmer.hear(pos, radius, source)
        self.story.on_noise(pos, radius, source)
        self.event("noise", pos=pos, radius=radius, source=source)

    def event(self, name, **kw):
        """Something happened that the Moo-dals or the farm's wildlife might care about.
        Decoration only: an error in there must never break the story."""
        for sub in (getattr(self, "moodals", None), getattr(self, "life", None)):
            if sub is None:
                continue
            try:
                sub.on_event(name, **kw)
            except Exception:
                import traceback
                traceback.print_exc()

    def mask_noise(self, key, pos, radius, until_fn):
        self.noise_masks = [m for m in self.noise_masks if m[0] != key]
        self.noise_masks.append((key, pos, radius, until_fn))

    def noise_masked(self, pos):
        for key, mp, r, fn in self.noise_masks:
            try:
                if fn() and math.dist((mp[0], mp[2]), (pos[0], pos[2])) < r:
                    return True
            except Exception:
                pass
        return False

    def carry_slow(self):
        if self.inv.selected() == "plank":
            return 0.8
        return 1.0

    # ------------------------------------------------------------------
    # inventory / HUD
    # ------------------------------------------------------------------
    def refresh_hotbar(self):
        keys = self.inv.hotbar_keys()
        entries = [(k, ITEMS[k][2], self.inv.count(k), ITEMS[k][0]) for k in keys]
        self.ui.set_hotbar(entries, self.inv.sel if keys else -1, self.clovers() if hasattr(self, "moodals") else 0)
        sel = self.inv.selected()
        self.player.hold(sel)

    def objective_lines(self):
        return [(o["text"], o["done"]) for o in self.objectives]

    def side_quest_lines(self):
        return [(q["text"], q["state"]) for q in self.side_quests.values() if q["state"] != "hidden"]

    def inventory_lines(self):
        return [(k, ITEMS[k][0], self.inv.count(k), ITEMS[k][1]) for k in self.inv.order if k in ITEMS]

    def _where_next(self, goals, others=()):
        """The yellow marker, over the next place on the way to the nearest of these, and its pip on the compass. goals: (x, y, z,
        name) each. others: more pips, (which way, colour) each."""
        if self.step_marker is None:
            self.step_marker = StepMarker(self)
        on = self.controls_enabled() and not self.busy and not self.cutscene and not self.in_dialogue and self.vehicle is None \
            and self.ui.modal is None
        way = self.step_marker.update(goals if on else [])
        self.ui.set_compass_heading(camera.world_rotation_y)       # the dial turns with the camera
        self.ui.set_compass_pips(([(way, YELLOW)] if way is not None else []) + list(others))

    @contextlib.contextmanager
    def herd_clear(self, x, z, r):
        """While this lasts the herd keeps out of a circle round here: whoever's in it is put somewhere else first."""
        spot = (x, z, r)
        npc.KEEP_CLEAR.append(spot)
        try:
            for c in self.herd:
                if math.hypot(c.x - x, c.z - z) < r:
                    a = math.atan2(c.x - x, c.z - z)
                    for turn in range(12):
                        w = a + (turn + 1) // 2 * (0.5 if turn % 2 else -0.5)
                        nx, nz = x + math.sin(w) * (r + 2.0), z + math.cos(w) * (r + 2.0)
                        if self.phys.in_zone("pasture", nx, nz) and not self.phys.blocked_at(nx, nz, 1.0):
                            c.x, c.z, c.path = nx, nz, []
                            c._apply()
                            break
            yield
        finally:
            npc.KEEP_CLEAR.remove(spot)

    def map_markers(self):
        if self.coop is not None:
            return self.coop.map_markers()
        out = list(self.story.markers())
        if self.flags.get("star_chart"):
            # Moothagoras, in his new glasses, charted every place a cow can hide
            for zn in self.phys.zones:
                if zn.name == "hide":
                    out.append(((zn.x0 + zn.x1) / 2, (zn.z0 + zn.z1) / 2, "hide"))
        return out

    def clovers(self):
        """Golden Clovers to spend: what your Moo-dals have paid out, less what Epicowrus' had off you."""
        return self.moodals.purse()

    def set_objectives(self, objs):
        self.objectives = [{"key": k, "text": t, "done": False} for k, t in objs]
        self.ui.set_objectives(self.objective_lines())

    def add_objective(self, key, text):
        self.objectives.append({"key": key, "text": text, "done": False})
        self.ui.set_objectives(self.objective_lines())

    def complete(self, key, sound=True):
        for o in self.objectives:
            if o["key"] == key and not o["done"]:
                o["done"] = True
                if sound:
                    self.audio.play("ding", vol=0.6)
        self.ui.set_objectives(self.objective_lines())

    def objective_keys(self):
        return [o["key"] for o in self.objectives]

    def is_done(self, key):
        return any(o["key"] == key and o["done"] for o in self.objectives)

    def side_quest(self, key, text=None, state=None):
        q = self.side_quests.setdefault(key, {"text": text or key, "state": "hidden"})
        if text:
            q["text"] = text
        if state:
            old = q["state"]
            q["state"] = state
            if state == "active" and old == "hidden":
                self.ui.toast("New favor: " + q["text"])
            if state == "done" and old != "done":
                self.ui.toast("Favor complete!", col=C(0.5, 0.9, 0.45, 1))
                self.audio.play("ding", vol=0.6)
        self.flags.setdefault("_sq", {})[key] = q

    def notify(self, text, icon=None):
        self.ui.toast(text, icon)

    def examine(self, text):
        self.ui.popup_sub(text)

    # ------------------------------------------------------------------
    # interaction handlers
    # ------------------------------------------------------------------
    def on(self, key, prompt, action, cond=None, scope="step"):
        ia = self.ia.get(key)
        if ia is None:
            print("WARN: no interactable", key, file=sys.stderr)
            return
        ia.handlers.append(Handler(prompt, action, cond, scope))

    def interact(self, ia):
        self.event("interact", key=ia.key)
        h = ia.active_handler(self)
        if h is not None:
            res = h.action(self)
            if hasattr(res, "__next__"):
                self.busy = True
                s = self.runner.start(self._wrap_busy(res), name="interact")
            return
        if ia.key.startswith("cow_"):
            self.busy = True
            self.runner.start(self._wrap_busy(self.story.default_talk(ia.key[4:])), name="interact")
            return
        if ia.key.startswith("herd_"):
            idx = int(ia.key.split("_")[1])
            self.busy = True
            self.runner.start(self._wrap_busy(self.story.herd_talk(self.herd[idx])), name="interact")
            return
        if ia.key.startswith("rockpile"):
            self.take_rock()
            return
        if ia.text:
            lines = ia.text if isinstance(ia.text, list) else [ia.text]
            self.examine(lines[ia.text_i % len(lines)])
            ia.text_i += 1
            return
        self.examine(f"It's {the(ia.name)}. You stare at it, as cows do.")

    def _wrap_busy(self, gen):
        try:
            result = yield from gen
        finally:
            self.busy = False
        return result

    def take_rock(self):
        cap = 6 if self.flags.get("rock_pouch") else 3
        if self.inv.count("rock") >= cap:
            self.examine(f"You can only carry {cap} rocks in your mouth.")
            return
        self.inv.add("rock", 1, silent=True)
        self.inv.select_key("rock")
        self.audio.play("rock_land", vol=0.5, pitch=1.3)
        self.ui.toast(f"Rock ({self.inv.count('rock')}/{cap}) - [Q] to throw", "rock")

    def drop_item_at(self, kind, p):
        if self.coop is not None:
            self.coop.share.put(kind, p)        # on the ground for all of them
            return
        key = f"dropped_{kind}"
        gh, _ = self.phys.ground(p[0], p[2], p[1] + 0.5)
        pos = (p[0], gh + 0.12, p[2])
        self.world.add_item(key, kind, pos)
        ia = self.ia.get(key)
        if ia is None:
            ia = self.ia.add(Interactable(key, pos, 0.5, ITEMS[kind][0], None, "Pick up", 2.5))
            ia.handlers.append(Handler(f"Pick up {ITEMS[kind][0]}", lambda g, k=kind: g._pickup_dropped(k), scope="global"))
        ia.pos = pos
        ia.enabled = True

    def _pickup_dropped(self, kind):
        key = f"dropped_{kind}"
        self.world.remove_item(key)
        ia = self.ia.get(key)
        if ia:
            ia.enabled = False
        self.inv.add(kind, 1, silent=True)
        self.audio.play("blip", vol=0.5)

    # ------------------------------------------------------------------
    # combat hooks
    # ------------------------------------------------------------------
    def on_headbutt(self, eye, fwd, charge):
        self.last_charge = charge
        if self.coop is not None:
            return self.coop.headbutt(eye, fwd)
        hit = False
        for e in list(self.enemies):
            if e.alive and e.in_front(eye, fwd, 2.4):
                e.take_hit(2 if charge else 1, "headbutt", self.player.pos)
                hit = True
        if hit:
            self.audio.play("bonk", vol=0.8, pitch=random.uniform(0.9, 1.1))
            return True
        t = self.ia.find_target(eye, fwd)
        if t is None or t.on_headbutt is None:
            t = self._headbutt_low(eye, fwd) or t
        if t is not None and t.on_headbutt is not None:
            t.on_headbutt(self)
            return True
        res = self.story.on_headbutt(eye, fwd)
        if res:
            return True
        # walls
        p1 = (eye[0] + fwd[0] * 1.6, eye[1] + fwd[1] * 1.6, eye[2] + fwd[2] * 1.6)
        if self.phys.raycast(eye, p1, sight_only=False) is not None:
            self.noise(self.player.pos, 6, "headbutt")
            return True
        return False

    def _headbutt_low(self, eye, fwd):
        """A headbutt lands wherever the head goes, not where you're looking: also catch something
        headbuttable low down right in front (the gnome, a bucket) without having to look at the ground."""
        p = self.player
        fl = math.hypot(fwd[0], fwd[2])
        if fl < 1e-3:
            return None
        fx, fz = fwd[0] / fl, fwd[2] / fl
        best, best_d = None, 1e9
        for ia in self.ia.items.values():
            if ia.on_headbutt is None or not ia.enabled:
                continue
            if ia.visible_cond is not None and not ia.visible_cond(self):
                continue
            px, py, pz = ia.world_pos()
            if not (p.y - 0.3 < py < eye[1] + 0.3):
                continue
            dx, dz = px - p.x, pz - p.z
            d = math.hypot(dx, dz)
            if d > 1.7 + ia.radius or d < 1e-3:
                continue
            if (dx * fx + dz * fz) / d < math.cos(math.radians(math.degrees(math.atan2(ia.radius, d)) + 20)):
                continue
            # stop short of the thing itself (it may have its own collider)
            k = max(0.0, d - ia.radius - 0.2) / d
            if k > 0.05 and not self.phys.line_of_sight((p.x, py + 0.2, p.z), (p.x + dx * k, py + 0.2, p.z + dz * k),
                                                        include_dynamic=False):
                continue
            if d < best_d:
                best, best_d = ia, d
        return best

    def fire_shotgun(self):
        """Q with Ol' Bessie: a big bang, a kick back, and whatever's in front of you gets knocked flat.
        Only in the fight on Sunday: before that, one shot brings Chuck and the whole plan down."""
        p = self.player
        if p.frozen:
            return
        if self.farmer.boss is None:
            self.examine(random.choice([
                "You line Ol' Bessie up, and think about it. A shot now would bring Chuck running, and the plan's "
                "for Sunday. You put her down.",
                "Not yet. He'd hear it from anywhere on the farm, and the plan's for Sunday.",
            ]))
            return
        shells = self.inv.count("shells")
        if shells <= 0:
            self.audio.play("blip_lo", vol=0.6)
            self.examine("Click. Ol' Bessie's empty. Chuck keeps the shells somewhere else.")
            return
        self.inv.remove("shells")
        self.audio.play("shotgun", vol=1.0)
        self.ui.flash((1.0, 0.95, 0.8), 0.15)
        p.shake = 0.8
        fwd = p.forward()
        fl = math.hypot(fwd[0], fwd[2]) or 1.0
        p.vx -= fwd[0] / fl * 6
        p.vz -= fwd[2] / fl * 6
        self.stats["shots"] = self.stats.get("shots", 0) + 1
        self.noise(p.pos, 60, "shotgun")
        hit = False
        eye = p.eye_pos
        for e in list(self.enemies):
            if e.alive and e.in_front(eye, fwd, 14) and self.phys.line_of_sight(eye, e.center(), include_dynamic=False):
                e.take_hit(3, "shotgun", p.pos)       # (Chuck takes a third of his health from it)
                hit = True
        left = shells - 1
        rest = "That was the last shell." if left == 0 else f"{left} shell left."
        if not hit:
            self.ui.popup_sub(f"BANG. Ol' Bessie kicks like a mule. {rest}", 3)
        else:
            self.ui.popup_sub(rest, 2.5)

    def on_kick(self, pos, yaw):
        hit = False
        for e in list(self.enemies):
            if e.alive and e.behind(pos, yaw, 2.8):
                e.take_hit(2, "kick", pos)
                hit = True
        return hit or self.story.on_kick(pos, yaw)

    def _hen_hit(self, p0, p1):
        """A thrown thing hitting a hen: she squawks and wobbles, and the farmer comes to see to her."""
        for h in self.hens:
            hx, hy, hz = h.x, h.y + 0.45, h.z
            dx, dy, dz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
            L2 = dx * dx + dy * dy + dz * dz
            if L2 < 1e-9:
                continue
            t = max(0, min(1, ((hx - p0[0]) * dx + (hy - p0[1]) * dy + (hz - p0[2]) * dz) / L2))
            cx, cy, cz = p0[0] + dx * t, p0[1] + dy * t, p0[2] + dz * t
            if (cx - hx) ** 2 + (cy - hy) ** 2 + (cz - hz) ** 2 < 0.45 ** 2:
                h.bonk()
                self.noise((hx, 0.5, hz), 60, source="hen")
                return True
        return False

    def on_projectile_move(self, proj, p0, p1):
        if self._hen_hit(p0, p1):
            return True
        if self.state == "coop":
            # co-op: only the cans, buckets and bins react to a rock (the story's targets sit out), and an egg
            # in Chuck's face blinds him for a bit
            ch = self.coop.chuck if self.coop is not None else None
            if proj.kind == "egg" and ch is not None and ch.mode != "off" and ch.model.enabled:
                dx, dz = p1[0] - p0[0], p1[2] - p0[2]
                L2 = dx * dx + dz * dz
                if L2 > 1e-9:
                    t = max(0.0, min(1.0, ((ch.x - p0[0]) * dx + (ch.z - p0[2]) * dz) / L2))
                    cy = p0[1] + (p1[1] - p0[1]) * t
                    if math.hypot(p0[0] + dx * t - ch.x, p0[2] + dz * t - ch.z) < 0.5 and 0.2 < cy < 2.0:
                        self.coop.egg_hit()
                        return True
            for k in self.knockables:
                if k["down"]:
                    continue
                kx, kz = k["x"], k["z"]
                for t in (0.0, 0.5, 1.0):
                    cx, cy, cz = (p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t,
                                  p0[2] + (p1[2] - p0[2]) * t)
                    if cy < 1.1 and (cx - kx) ** 2 + (cz - kz) ** 2 < 0.55 ** 2:
                        if self.coop is not None:
                            self.coop._knock(k)
                        return True
            return False
        for e in list(self.enemies):
            if e.alive and e.segment_hit(p0, p1):
                e.take_hit(1, "rock", p0)
                return True
        if self.life.check_chuck_hit(p0, p1):
            return True
        for ia in self.ia.items.values():
            if ia.on_rock is not None and ia.enabled:
                px, py, pz = ia.world_pos()
                # distance from segment to point
                dx, dy, dz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
                L2 = dx * dx + dy * dy + dz * dz
                if L2 < 1e-9:
                    continue
                t = max(0, min(1, ((px - p0[0]) * dx + (py - p0[1]) * dy + (pz - p0[2]) * dz) / L2))
                cx, cy, cz = p0[0] + dx * t, p0[1] + dy * t, p0[2] + dz * t
                if (cx - px) ** 2 + (cy - py) ** 2 + (cz - pz) ** 2 < (ia.radius + 0.15) ** 2:
                    ia.on_rock(self, (cx, cy, cz))
                    return True
        return False

    def on_projectile_land(self, proj, p):
        if self.state != "coop":
            self.story.on_projectile_land(proj, p)

    def on_player_moo(self):
        return self.story.on_player_moo()

    def on_player_defeated(self):
        self.story.on_player_defeated()

    def on_farmer_trip(self):
        pass

    # ------------------------------------------------------------------
    # caught
    # ------------------------------------------------------------------
    def on_caught(self, farmer):
        if self.runner.running("caught"):
            return
        if self.story.on_caught():
            return
        self.runner.start(self._caught_seq(farmer), name="caught")

    def _caught_seq(self, f):
        p = self.player
        if self.inv.has("horseshoe") and not self.flags.get("horseshoe_used"):
            self.flags["horseshoe_used"] = True
            self.inv.remove("horseshoe")
            self.audio.play("alert", vol=0.8)
            yield 0.5
            f.susp = 0.0
            f.set_marker("")
            f.state = "routine"
            f.trip()
            f.fall_timer = 5.0
            self.examine("Chuck lunges... and trips on Big Ajax's lucky horseshoe! RUN!")
            return
        # whatever was open (a keypad, a note, the journal) goes the way Esc would take it, so the script waiting on
        # it backs off here instead of finishing later from the pasture (a code typed after the walk of shame
        # used to open the door from across the farm)
        self.cancel_modal()
        self.stats["caught"] = self.stats.get("caught", 0) + 1
        self.event("caught")
        if self.log:
            self.log.caught(f"at x {p.x:.0f}, z {p.z:.0f}")
        self.cutscene = True
        p.frozen = True
        self.audio.play("alert", vol=1.0)
        self.ui.flash((1, 0.2, 0.1), 0.5)
        f.face_target = (p.x, p.z)
        f.pose = "point"
        yield 0.4
        p.look_at_point((f.x, f.y + 1.6, f.z))
        line = self.story.caught_line() or random.choice(CAUGHT_LINES)
        f.say(line, force=True)
        yield 2.2
        yield from self.fade_out(0.8)
        self.audio.play("sad_trombone", vol=0.9)
        # on a card like the days', with what he did about it (it was CAUGHT in thin red letters, then a box afterwards)
        yield from self.card("Caught", random.choice(CAUGHT_AFTER), dur=4.0, sting=False)
        self.story.after_caught()
        f.susp = 0.0
        f.set_marker("")
        self.in_dialogue = False
        self._look_goal = self.talker = None
        p.frozen = False
        self.cutscene = False
        yield from self.fade_in(0.8)

    # ------------------------------------------------------------------
    # scripting API (generators)
    # ------------------------------------------------------------------
    def wait(self, t):
        yield t

    def until(self, cond):
        yield cond

    def player_name(self):
        """Your name is Moodysseus. Once you're on Chuck's list the herd stops saying it (their custom), until
        they decide to stop that custom."""
        fl = self.flags
        listed = fl.get("on_list") or self.day >= 2
        return "Moodysseus" if fl.get("renamed") or not listed else "Forty-Seven"

    def speaker(self, who):
        if who in self.cows:
            c = self.cows[who]
            return c.name, who, c
        if isinstance(who, HerdCow):
            return who.name, None, who
        if who in ("you", "player"):
            return self.player_name(), "player", None
        if who == "chuck":
            return "Chuck", "chuck", self.farmer
        if who == "dale":
            return "Dale", "dale", self.story.dale
        if who == "cluck":
            return "Cluckydides", "cluck", None
        if who == "narrator":
            return "", None, None
        return str(who), None, None

    def _voice(self, key, ent, text):
        kind = "question" if text.rstrip().endswith("?") else "exclaim" if text.rstrip().endswith("!") else (
            "short" if len(text) < 30 else "medium" if len(text) < 80 else "long")
        if key in ("chuck", "dale"):
            fk = "question" if kind == "question" else ("angry" if kind == "exclaim" else
                                                        "short" if kind == "short" else "medium" if kind == "medium" else "long")
            self.audio.play(f"farmer_{fk}_{random.randrange(2)}", vol=1.0, group="voice",
                            pitch=random.uniform(0.96, 1.04) * (0.8 if key == "dale" else 1.0))
            return
        if key == "cluck":
            self.audio.play(random.choice(["cluck_0", "cluck_1", "squawk"]), vol=0.9, group="voice")
            return
        if key == "player":
            self.audio.play(f"moo_player_{kind}_{random.randrange(2)}", vol=0.85, group="voice",
                            pitch=random.uniform(0.95, 1.05))
            return
        if isinstance(ent, HerdCow):
            self.audio.play(ent.voice, vol=0.9, pitch=ent.pitch, group="voice")
            ent.bubble(random.choice(["Moo.", "Moo?", "Mooo."]) if kind != "exclaim" else "MOO!")
            return
        if key in FRIENDS:
            sad = "..." in text and kind != "exclaim"
            k2 = "sad" if (sad and key in ("moozart", "moomaw", "cowleen") and random.random() < 0.5) else kind
            self.audio.play(f"moo_{key}_{k2}_{random.randrange(2)}", vol=0.95, group="voice",
                            pitch=random.uniform(0.95, 1.05))
            b = random.choice(MOO_BUBBLES.get(key, ["Moo."]))
            if kind == "question":
                b = "Moo?"
            elif kind == "exclaim":
                b = "MOO!" if key != "sirloin" else "MOOOOO!"
            ent.bubble(b)

    def _look_at_speaker(self, ent, up):
        """Which way to look, (yaw, pitch), to look a speaker in the face: up is how high that is."""
        p = self.player
        hx, hy, hz = ent.x, getattr(ent, "y", 0) + up, ent.z
        if getattr(ent, "pose", None) == "fallen":
            hx, hy, hz = ent.model.head.world_position      # flat on the ground: down at his face, not over him
        dx, dz = hx - p.x, hz - p.z
        return (math.degrees(math.atan2(dx, dz)),
                -math.degrees(math.atan2(hy - (p.y + p.cam_y), max(0.5, math.hypot(dx, dz)))))

    def _stand_back(self, dt):
        """Room to talk: you take a step or two back from a cow you're nose to nose with, and she turns round to you
        (npc.Walker.turn_to_talk). They used to talk to you with their backs turned, or with one eye filling the screen."""
        c, p = self.talker, self.player
        dx, dz = p.x - c.x, p.z - c.z
        d = math.hypot(dx, dz)
        if 0.05 < d < TALK_ROOM and self.vehicle is None:
            k = min(TALK_ROOM - d, 2.4 * dt) / d
            nx, nz = self.phys.move(p.x, p.z, dx * k, dz * k, 0.55, p.y, 1.5, ignore=p.col)
            if abs(self.phys.ground(nx, nz, p.y)[0] - p.y) < 0.3:       # (not off the edge of the loft)
                p.x, p.z = nx, nz
        self._look_goal = self._look_at_speaker(c, 1.35)

    def say(self, who, text, choices=None, auto=None, look=True):
        """Show one line. Returns the chosen index if choices are given."""
        name, vkey, ent = self.speaker(who)
        self.in_dialogue = True
        self._advance = False
        p = self.player
        if ent is not None and look and not self.cam_free:
            self._look_goal = self._look_at_speaker(ent, 1.6 if who in ("chuck", "dale") else 1.35)
            self.talker = ent if isinstance(ent, (npc.NPCCow, HerdCow)) else None
        else:
            self._look_goal = None
            if self.cam_free:
                self.talker = None
        if ent is not None and hasattr(ent, "look"):
            ent.look = "player"
        self.ui.dlg_show(name, text)
        if vkey:
            self._voice(vkey, ent, text)
        if choices:
            yield lambda: self.ui.dlg_revealed()
            self.ui.show_choices(choices)
            self.set_mouse(False)
            yield lambda: self.ui.choice_result is not None
            res = self.ui.choice_result
            self.ui.clear_choices()
            self.set_mouse(True)
            self._advance = False
            return res
        if auto is not None:
            t0 = self.env.time
            yield lambda: self.ui.dlg_revealed() and (self._advance or self.env.time - t0 > auto + len(text) / 55)
        else:
            yield lambda: self._advance and self.ui.dlg_revealed()
        self._advance = False
        return None

    def talk(self, lines):
        """lines: list of (who, text) tuples. Returns the result of the last choice."""
        res = None
        for ln in lines:
            if ln is None:
                continue
            who, text = ln[0], ln[1]
            choices = ln[2] if len(ln) > 2 else None
            res = yield from self.say(who, text, choices)
        self.end_talk()
        return res

    def end_talk(self):
        self.in_dialogue = False
        self.ui.dlg_hide()
        self._look_goal = self.talker = None

    def fade_out(self, dur=1.0, col=(0, 0, 0)):
        a0 = self.ui.fade_alpha
        t = 0.0
        while t < dur:
            t += time.dt
            self.ui.set_fade(a0 + (1 - a0) * min(1, t / dur), col)
            yield None
        self.ui.set_fade(1.0, col)

    def fade_in(self, dur=1.0):
        a0 = self.ui.fade_alpha
        col = self.ui.fade_col
        t = 0.0
        while t < dur:
            t += time.dt
            self.ui.set_fade(a0 * (1 - min(1, t / dur)), col)
            yield None
        self.ui.set_fade(0.0, col)

    def card(self, big, small="", dur=3.0, sting=True):
        if sting:
            self.audio.play("dun_dun", vol=0.9)
        t = 0.0
        while t < dur:
            t += time.dt
            a = min(1.0, t / 0.4, (dur - t) / 0.5)
            self.ui.title_card(big, small, max(0.0, a))
            yield None
        self.ui.title_card("", "", 0)

    def cutscene_start(self, letterbox=True):
        self.cutscene = True
        self.player.frozen = True
        self.ui.letterbox(letterbox)
        self.ui.show_hud(False)
        self.ui.set_prompt(None)
        Bubble.clear()          # (they'd come along to wherever everybody's moved to, one on top of another)

    def cutscene_end(self):
        self.cutscene_end_now()
        yield None

    def cutscene_end_now(self):
        self.cam_attach()
        self.cutscene = False
        self.player.frozen = False
        self.ui.letterbox(False)
        self.ui.show_hud(True)
        self.in_dialogue = False
        self.ui.dlg_hide()
        self._look_goal = self.talker = None

    def cam_detach(self):
        if not self.cam_free:
            self.cam_free = True
            wp = camera.world_position
            wr = camera.world_rotation
            camera.parent = scene
            camera.position = wp
            camera.rotation = wr
            self.player.snout.enabled = False
            if self.player.held:
                self.player.held.enabled = False

    def cam_attach(self):
        if self.cam_free:
            self.cam_free = False
            camera.parent = self.player.head
            camera.position = (0, 0, 0)
            camera.rotation = (0, 0, 0)
            self.player.snout.enabled = True
            if self.player.held:
                self.player.held.enabled = True
            camera.fov = self.player.fov_base

    def cam_set(self, pos, look):
        self.cam_detach()
        camera.position = pos
        aim_camera(look)

    def cam_move(self, pos, look, dur=2.0, look_to=None, ease=True):
        self.cam_detach()
        p0 = camera.position
        la0 = look
        la1 = look_to or look
        t = 0.0
        while t < dur:
            t += time.dt
            k = min(1.0, t / dur)
            if ease:
                k = k * k * (3 - 2 * k)
            camera.position = (p0[0] + (pos[0] - p0[0]) * k, p0[1] + (pos[1] - p0[1]) * k, p0[2] + (pos[2] - p0[2]) * k)
            aim_camera((la0[0] + (la1[0] - la0[0]) * k, la0[1] + (la1[1] - la0[1]) * k, la0[2] + (la1[2] - la0[2]) * k))
            yield None

    def set_time(self, preset, dur=0.0):
        self.env.set_preset(preset, dur)
        # remembered in the checkpoint so a day restarted mid-way gets its light back
        self.flags["_time"] = [self.day, preset]

    def music(self, name, vol=1.0, fade=2.0):
        self.audio.music_play(name, vol, fade)

    def ambience(self, preset):
        a = self.audio
        self.amb_preset = preset
        # remembered like the light is (set_time)
        self.flags["_amb"] = [self.day, preset]
        if preset == "day":
            a.loop("amb", "loop_birds", 0.35)
            a.loop("wind", "loop_wind", 0.15)
            a.stop_loop("rain")
        elif preset == "night":
            a.loop("amb", "loop_crickets", 0.4)
            a.loop("wind", "loop_wind", 0.12)
            a.stop_loop("rain")
        elif preset == "dawn":          # the crickets give up one by one, and the birds start
            a.loop("amb", "loop_birds", 0.25, fade=6.0)
            a.loop("wind", "loop_wind", 0.12)
            a.stop_loop("rain")
        elif preset == "rain":
            a.loop("amb", "loop_wind", 0.3)
            a.loop("rain", "loop_rain", 0.5)
            a.stop_loop("wind")
        elif preset == "none":
            a.stop_loop("amb")
            a.stop_loop("wind")
            a.stop_loop("rain")
        self.farm_ambience(preset)

    # places on the farm that make their own noise (positional, so they also help you find your way)
    EMITTERS = {
        # key: (sound, position, audible range, volume by preset {day, night, rain})
        "env_frogs": ("loop_frogs", (-45, 0.3, -60), 28, {"day": 0.25, "night": 0.6, "rain": 0.5}),
        "env_windmill": ("loop_windmill", (6, 9, 32), 40, {"day": 0.5, "night": 0.35, "rain": 0.55}),
        "env_chickens": ("loop_chickens", (coop_at(42, -33)[0], 1, coop_at(42, -33)[1]), 30, {"day": 0.6, "rain": 0.35}),
        "env_flies": ("loop_flies", (-30, 1, -22), 8, {"day": 0.45}),
        "env_pigeons": ("loop_pigeons", (20, 5.5, 10), 16, {"day": 0.5, "rain": 0.4}),
        "env_owl": ("loop_owl", (-62, 9, 30), 110, {"night": 0.4}),
        "env_clock": ("loop_clock", (45.2, 2.2, 36), 9, {"day": 0.4, "night": 0.45, "rain": 0.4}),
        "env_fridge": ("loop_fridge", (67, 1.3, 38.6), 6, {"day": 0.35, "night": 0.35, "rain": 0.35}),
    }

    def farm_ambience(self, preset):
        a = self.audio
        for key, (snd, pos, rng, vols) in self.EMITTERS.items():
            v = vols.get("day" if preset == "dawn" else preset)
            if preset != "none" and v:
                a.loop(key, snd, v, pos=pos, rng=rng, group="ambient", fade=2.0)
            else:
                a.stop_loop(key, 1.5)

    def teleport_player(self, spawn):
        sp = self.world.spawns.get(spawn, spawn) if isinstance(spawn, str) else spawn
        self.player.teleport(sp)

    # ------------------------------------------------------------------
    # main loop
    # ------------------------------------------------------------------
    def prune_entity_updates(self):
        """Ursina visits every entity each frame looking for update()/input(). Most of ours are
        static meshes; flag those so the engine skips them."""
        for e in scene.entities:
            if e.ignore or isinstance(e, Button):
                continue
            if hasattr(e, "update") or hasattr(e, "input") or getattr(e, "scripts", None):
                continue
            e.ignore = True

    def update(self):
        if self._fps_text is not None:
            self._frame_readout(time.dt)
        if self.auto_res:
            self._auto_res(time.dt)
        dt = min(time.dt, 0.05)
        if self.state != "loading":
            self.steam.update(dt)
        self._prune_t = getattr(self, "_prune_t", 0.0) - dt
        if self._prune_t <= 0:
            self._prune_t = 1.5
            self.prune_entity_updates()
        if self.state == "loading":
            return
        self._pad_update(dt)
        self.ui.update(dt)
        self.audio.talk_duck_target = 0.55 if self.in_dialogue else 1.0
        if self.state == "title":
            self.story.title_update(dt)
            self.env.update(dt)
            self.world.update(dt)
            self._update_herd(dt)
            self.audio.update(dt, camera.world_position, camera.world_rotation_y)
            self.runner.update(dt)
            return
        if self.state == "paused":
            self.audio.update(0, (self.player.x, self.player.y + 1.4, self.player.z), self.player.yaw)
            return
        lit_from = camera.world_position
        if self.state == "coop":
            self._update_coop(dt)
            self._after_cut(lit_from)
            return
        self.env.update(dt)
        self.world.update(dt)
        # smooth look at speaker during dialogue
        if getattr(self, "_look_goal", None) and not self.cam_free:
            if self.talker is not None:
                self._stand_back(dt)
            wy, wp = self._look_goal
            p = self.player
            p.yaw += ((wy - p.yaw + 180) % 360 - 180) * min(1, dt * 5)
            p.pitch += (wp - p.pitch) * min(1, dt * 5)
        self.player.update(dt)
        self.player.sync_body(dt, self.cam_free and self.vehicle is None and not self.player.driving
                              and not getattr(self.story, "ending_active", False)
                              and not (self.coop is not None and self.coop.away))
        if self.vehicle is not None:
            self.vehicle.update(dt)
        self.farmer.update(dt)
        if not (self.farmer.flashlight and self.env.is_dark):
            self.env.flash = None
        for c in self.cows.values():
            c.update(dt)
        self._update_herd(dt)
        for h in self.hens:
            h.update(dt)
        for e in list(self.enemies):
            e.update(dt)
        self._update_knockables(dt)
        self.runner.update(dt)
        self.story.update(dt)
        self._where_next([(x, 0.0, z, name) for x, z, name in self.story.markers()])
        if self.log:
            self.log.tick(dt)
        for sub in (self.life, self.moodals):
            try:
                sub.update(dt)
            except Exception:
                import traceback
                traceback.print_exc()
        p = self.player
        lis = camera.world_position
        self.audio.update(dt, (lis.x, lis.y, lis.z), p.yaw if not self.cam_free else camera.world_rotation_y)
        # interaction target (none while driving: no "climb in" prompt from the seat you're sitting in)
        if self.controls_enabled() and not self.busy and self.vehicle is None and not p.driving:
            self.target = self.ia.find_target(p.eye_pos, p.forward())
            if self.target is not None:
                h = self.target.active_handler(self)
                if h is not None:
                    prompt = h.prompt(self) if callable(h.prompt) else h.prompt
                else:
                    prompt = self.target.prompt if not self.target.key.startswith(("cow_", "herd_")) else self.target.prompt
                    if not self.target.key.startswith(("cow_", "herd_", "rockpile")):
                        prompt = f"Examine {self.target.name}"
                self.ui.set_prompt(f"[E] {prompt}" if prompt else None)
            else:
                self.ui.set_prompt(None)
        else:
            # nothing to press E on mid-conversation either: "[E] Talk to Moocrates" used to stay up the whole talk
            self.target = None
            self.ui.set_prompt(None)
        # meters
        self.ui.set_stamina(p.stamina, self.controls_enabled(), p.stamina_lock > 0)
        f = self.farmer
        state = f.marker_state
        self.ui.set_suspicion(f.susp if f.visible else 0.0, state if f.visible else "")
        self._music_logic()
        self._after_cut(lit_from)

    def _after_cut(self, was):
        """The light's worked out from where the camera is as the frame starts. If a scene's cut to somewhere else since, it's
        worked out again from there: the first frame of every shot used to have the last one's lamps and shadows."""
        p = camera.world_position
        if abs(p.x - was.x) + abs(p.y - was.y) + abs(p.z - was.z) > 2.0:
            self.env.update(0.0)

    def _update_coop(self, dt):
        """A co-op frame (coop.py): the farm and your own cow as usual; the story, Chuck and the herd sit out."""
        self.env.update(dt)
        self.world.update(dt)
        p = self.player
        p.update(dt)
        p.sync_body(dt, False)
        for h in self.hens:
            h.update(dt)
        self.runner.update(dt)
        if self.coop is not None:
            self.coop.update(dt)
        try:
            # the farm's small life runs in co-op too: birds take off for any cow, fireflies come out at night
            self.life.update(dt)
        except Exception:
            import traceback
            traceback.print_exc()
        lis = camera.world_position
        self.audio.update(dt, (lis.x, lis.y, lis.z), p.yaw)
        if self.state == "coop":
            self.ui.set_stamina(p.stamina, self.controls_enabled(), p.stamina_lock > 0)

    def _update_herd(self, dt):
        cam = camera.world_position
        # update a third of the herd each frame (staggered), everyone moves
        for i, h in enumerate(self.herd):
            h.update(dt, cam.x, cam.z)

    def _music_logic(self):
        """Stealth music when Chuck is near and the player is somewhere they shouldn't be."""
        if self.story.music_locked or self.cutscene:
            return
        p = self.player
        f = self.farmer
        tense = f.visible and self.player_restricted() and math.hypot(f.x - p.x, f.z - p.z) < 40 and \
            f.state not in ("sleep", "disabled", "scripted")
        want = "music_stealth" if tense else self.story.base_music
        if want != self.audio.music_name:
            self.audio.music_play(want, 0.8 if want == "music_stealth" else 0.7, fade=2.5)

    # ------------------------------------------------------------------
    # the controller
    # ------------------------------------------------------------------
    def _pad_map(self):
        """What the controller's buttons are just now: (button -> key, whether there's a list or a page to go through)."""
        if self.ui.modal is not None or self.state == "title":
            return MENU, True
        if self.in_dialogue:
            return TALK, bool(self.ui.choice_root.enabled)
        if self.controls_enabled() or self.vehicle is not None:
            return (PLAY if self.coop is None else PLAY_SOLO if self.coop.solo else PLAY_COOP), False
        return TALK, False

    def _pad_update(self, dt):
        """Once a frame: what's been pressed goes to input() as the key it stands for. (The sticks are read by whatever
        they move: Player.update, Tractor.update.)"""
        pad = self.pad
        was, had = pad.active, pad.connected
        if was and abs(mouse.velocity[0]) + abs(mouse.velocity[1]) > 0.004:
            pad.active = False
        pressed = pad.update(dt)
        if pad.active != was:
            self._pad_switched()
        if was and had and not pad.connected and self.ui.modal is None and self.state in ("play", "coop"):
            self._pad_press("escape")           # unplugged, or its battery's gone, in the middle of something
        going = pad.held_direction(dt)
        for b in pressed:
            keys, listed = self._pad_map()
            if b == "l3" and keys in (PLAY, PLAY_COOP, PLAY_SOLO):
                pad.gallop = not pad.gallop
            elif b in ("up", "down", "left", "right") and listed:
                continue                        # (held_direction has it)
            elif b in keys and not (b in ("lt", "rt") and self.vehicle is not None):     # (they're its pedals)
                self._pad_press(keys[b])
        keys, listed = self._pad_map()
        if listed and not self._pad_listed:
            pad.hush()
        elif listed and going:
            self._pad_press(MENU[going])
        self._pad_listed = listed
        shake = max(self.player.shake, self.vehicle.shake if self.vehicle is not None else 0.0)
        if shake > self._shook + 0.01:
            pad.rumble(0.25 + shake, 0.1 + shake * 0.4)
        self._shook = shake

    def _pad_press(self, key):
        self._from_pad = True
        try:
            if self.ui.modal == "password" and key in ("left arrow", "right arrow"):
                key = "backspace" if key == "left arrow" else WHEEL[0].lower()
            self.input(key)
        finally:
            self._from_pad = False

    def _pad_switched(self):
        """From the keyboard and mouse to the controller, or back: the words on screen change with it, and the pointer
        goes away or returns."""
        self.set_mouse(mouse.locked)
        self.ui.keys_changed()
        if self.state == "title":
            self.story.title_pad()

    # ------------------------------------------------------------------
    # input
    # ------------------------------------------------------------------
    def input(self, key):
        if key.startswith("gamepad"):
            return              # Ursina's own idea of a controller, which only sees one that was there at the start
        if not self._from_pad and self.pad.active and not key.endswith((" up", " hold")):
            self.pad.active = False
            self._pad_switched()
        if key == "f11":
            self.toggle_fullscreen()
            return
        if key == "f12":
            self.screenshot()
            return
        if key == "f3":
            self.toggle_frame_readout()
            return
        if self.state == "title":
            self.story.title_input(key)
            return
        if self.state == "coop":
            if self.coop is not None:
                self.coop.input(key)
            return
        ui = self.ui
        if ui.modal is not None:
            self._modal_input(key)
            return
        if self.state != "play":
            return
        if self.in_dialogue:
            if ui.choice_root.enabled:
                if key == "escape":
                    self.open_pause()   # a choice waits for you like any other line
                    return
                ui.choice_input(key)
                return
            if key in ("space", "e", "left mouse down", "enter"):
                if not ui.dlg_page_revealed():
                    ui.dlg_complete()
                elif not ui.dlg_next_page():
                    self._advance = True
            if key == "escape":
                self.open_pause()
            return
        if key == "escape":
            self.open_pause()
            return
        if self.debug and self._debug_input(key):
            return
        if self.vehicle is not None and self.vehicle.input(key):
            return
        if not self.controls_enabled():
            if self.cutscene and key in ("space", "e", "left mouse down", "enter"):
                self._advance = True
            return
        p = self.player
        if key == "e":
            if self.target is not None and not self.busy:
                self.interact(self.target)
        elif key == "left mouse down":
            p.headbutt()
        elif key == "right mouse down":
            p.kick()
        elif key == "r":
            sel = self.inv.selected()
            if sel in THROWABLE:
                if p.throw(sel):
                    self.inv.remove(sel)
            elif self.inv.has("rock"):
                if p.throw("rock"):
                    self.inv.remove("rock")
            else:
                self.examine("Nothing to throw. Rock piles are dotted around the farm.")
        elif key == "m":
            p.moo()
        elif key == "space":
            p.hop()
        elif key == "c":
            p.crouch_toggle = not p.crouch_toggle
        elif key in ("tab", "j"):
            self.ui.open_journal(self)
        elif key == "h":
            self.show_hint()
        elif len(key) == 1 and key in SLOT_KEYS:
            self.inv.press_slot(SLOT_KEYS.index(key))
        elif key == "scroll up":
            self.inv.cycle(-1)
        elif key == "scroll down":
            self.inv.cycle(1)
        elif key == "q":
            self.use_selected()

    def use_selected(self):
        """Q: whatever's in your mouth. Throw it, fire it, set it down, put it on, or (keys and the like, which
        work by themselves) just look at it. With nothing in your mouth, Q throws a rock if you have one."""
        sel = self.inv.selected()
        p = self.player
        if not sel:
            if self.inv.has("rock") and p.throw("rock"):
                self.inv.remove("rock")
            return
        if self.story.use_item(sel):
            return
        if sel in THROWABLE:
            if p.throw(sel) and self.inv.remove(sel):
                p.projectiles[-1].bought = True     # a bought one is used up: it lands, but not to be picked up
            return
        self.examine(ITEMS[sel][1])

    def show_hint(self):
        h = self.story.hint()
        if h:
            if self.log:
                self.log.hint(getattr(self.story, "hint_level", 1), h)
            # (over the rest of the herd, who moo to themselves all day at half of this)
            self.audio.play(f"moo_cowleen_medium_{random.randrange(2)}", vol=1.0, group="voice")
            self.ui.popup_sub("Moocrates' voice in your head: " + h, max(7, 1.5 + len(h) * 0.055))

    def _modal_input(self, key):
        ui = self.ui
        m = ui.modal
        if m == "document":
            if ui.document_input(key):
                ui.close_modal()
                self.set_mouse(True)
                self._doc_closed = True
        elif m == "mail":
            ui.mail_input(key)
        elif m == "combo":
            ui.combo_input(key)
        elif m == "password":
            ui.password_input(key)
        elif m == "journal":
            if ui.journal_input(key):
                ui.close_modal()
                self.set_mouse(True)
        elif m in ("pause", "settings", "shop", "menu", "moodals"):
            if (ui.menu_input if m in ("pause", "menu") else ui.ring_input)(key):
                return
            if key == "escape":
                st = getattr(ui, "_modal_state", {}) or {}
                if st.get("back_cb"):
                    st["back_cb"]()
                elif m == "pause":
                    self.close_pause()

    def cancel_modal(self):
        """Back out of the open screen as Esc would, so a script waiting on it gets its 'gave up' answer."""
        ui = self.ui
        m = ui.modal
        if m is None:
            return
        st = ui._modal_state or {}
        if m in ("combo", "password"):
            if st.get("result") is None:
                st["result"] = False
        elif m == "mail":
            st["closed"] = True
        elif m == "document":
            ui.close_modal()
            self.set_mouse(True)
            self._doc_closed = True
        elif m == "journal":
            ui.close_modal()
            self.set_mouse(True)
        elif st.get("back_cb"):
            st["back_cb"]()

    def show_document(self, title, body, paper=True, style=None):
        """Generator: show a document and wait until it is closed."""
        self._doc_closed = False
        self.ui.show_document(title, body, paper=paper, style=style)
        yield lambda: self._doc_closed

    def show_mail(self, messages):
        """Generator: Chuck's inbox (list of (sender, subject, body)); returns when it's closed."""
        self.ui.open_mail(messages)
        yield lambda: (getattr(self.ui, "_modal_state", None) or {}).get("closed")
        self.ui.close_modal()
        self.set_mouse(True)

    # ------------------------------------------------------------------
    # pause
    # ------------------------------------------------------------------
    def open_pause(self):
        # no pausing a cutscene (or getting caught): scripts kept running underneath the menu and left the
        # fade, the freeze or the letterbox in a half-finished state
        if self.state != "play" or self.cutscene or self.runner.running("caught"):
            return
        self.state = "paused"
        application.paused = False
        self.audio.music_duck = 0.4
        # no Quit game here (quitting is the title screen's), and no Moo-dals (they're on the title screen);
        # the controls sit under the menu, as in co-op's
        self.ui.open_menu("PAUSED", [
            ("Resume", self.close_pause),
            ("Settings", lambda: self.ui.open_settings(self._back_to_pause)),
            ("Restart checkpoint", self._restart_checkpoint),
            ("Quit to title", self._quit_to_title),
        ], subtitle=f"{self.day_title}, {self.day_sub}", name="pause", controls=control_rows(CONTROLS))

    def _back_to_pause(self):
        self.ui.close_modal()
        self.state = "play"
        self.open_pause()

    def close_pause(self):
        self.ui.close_modal()
        self.state = "play"
        self.audio.music_duck = 1.0
        # back to a dialogue choice: keep the pointer free to click one
        self.set_mouse(not (self.in_dialogue and self.ui.choice_root.enabled))

    def _restart_checkpoint(self):
        self.close_pause()
        d = self.load_save()
        if d:
            self.story.load_from_save(d)

    def _quit_to_title(self):
        self.close_pause()
        self.story.to_title()

    def _quit_game(self):
        self.moodals.save()
        self.save_settings()
        application.quit()

    # ------------------------------------------------------------------
    # F3: frame rate readout
    # ------------------------------------------------------------------
    _fps_text = None

    def toggle_frame_readout(self):
        """F3, anywhere: the frame rate in the top right corner, with the preset and the size the 3D is drawn at,
        so "it's laggy" on a machine we can't test on comes back as a number."""
        if self._fps_text is not None:
            destroy(self._fps_text)
            self._fps_text = None
            return
        from .ui import txt
        self._fps_text = txt(camera.ui, "", window.aspect_ratio / 2 - 0.02, 0.485, scale=0.75, origin=(0.5, 0.5),
                             z=-0.9)
        self._fps_n, self._fps_t, self._fps_worst = 0, 0.0, 0.0

    def _auto_res(self, dt):
        """Low and medium: if the frame rate sags below about 40 for a couple of seconds, draw the 3D a step
        smaller (down to 60%); when it's back at the monitor's rate for a while, a step bigger again. The HUD
        and text stay sharp; only the 3D picture scales. High always draws full size."""
        if self.postfx is None or self.quality == "high" or not 0.0 < dt < 0.5:
            self._ar = [0.0, 0, 0]
            return
        ar = self._ar
        ar[0] += dt
        ar[1] += 1
        if ar[0] < 2.0:
            return
        avg = ar[0] / ar[1]
        ar[0], ar[1] = 0.0, 0
        if avg > 1 / 40 and self.auto_scale > 0.65:
            self.auto_scale = round(self.auto_scale - 0.1, 2)
            ar[2] = 0
            self.apply_quality(rescale_only=True)
        elif avg < 1 / 55 and self.auto_scale < 1.0:
            ar[2] += 1
            if ar[2] >= 3:              # six seconds of smooth running before it steps back up
                ar[2] = 0
                self.auto_scale = round(min(1.0, self.auto_scale + 0.1), 2)
                self.apply_quality(rescale_only=True)
        else:
            ar[2] = 0

    def _frame_readout(self, dt):
        self._fps_n += 1
        self._fps_t += dt
        self._fps_worst = max(self._fps_worst, dt)
        if self._fps_t < 0.5:
            return
        fps = self._fps_n / self._fps_t
        win = application.base.win
        w, h = win.getXSize(), win.getYSize()
        cap = QUALITY.get(self.quality, {}).get("res_h") or h
        s = min(1.0, cap / max(1, h)) if self.postfx is not None else 1.0
        auto = self.postfx is not None and self.quality != "high"
        if auto:
            s *= self.auto_scale
        self._fps_text.text = (f"{fps:.0f} fps  ({1000 / fps:.0f} ms, worst {self._fps_worst * 1000:.0f})\n"
                               f"{self.quality}, 3D at {int(w * s)}x{int(h * s)}"
                               + (f" (auto {int(self.auto_scale * 100)}%)" if auto else ""))
        self._fps_n, self._fps_t, self._fps_worst = 0, 0.0, 0.0

    # ------------------------------------------------------------------
    # debug
    # ------------------------------------------------------------------
    def _debug_input(self, key):
        if key == "f5":
            self.story.debug_skip_step()
            return True
        if key == "f6":
            self.story.debug_next_day()
            return True
        if key == "f7":
            m = list(self.story.markers())
            if m:
                x, z, _ = m[0]
                gh, _ = self.phys.ground(x, z, 5)
                self.player.teleport(x - 2, gh, z - 2)
            return True
        if key == "f8":
            self.farmer.detect = not self.farmer.detect
            self.examine(f"[debug] farmer detection {'on' if self.farmer.detect else 'off'}")
            return True
        if key == "f9":
            p = self.player
            print(f"pos=({p.x:.2f}, {p.y:.2f}, {p.z:.2f}) yaw={p.yaw:.1f} day={self.day} step={self.step_i}")
            self.examine(f"({p.x:.1f}, {p.y:.1f}, {p.z:.1f}) yaw {p.yaw:.0f}")
            return True
        return False
