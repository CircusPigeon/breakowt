"""Co-op mode: two to four cows on one farm, three short levels that need everyone.

Separate from the story. Picked from the title screen (Co-op), or started with --coop-host /
--coop-join ADDRESS. Single-player never touches this file.

The host runs the level, Chuck and the score. Everyone (host included) sends their cow's position and
a moo counter; the host sends back one small block with everything else (netproto.set_game), and every
machine, the host too, draws the farm from that block. So what you see is always what the host decided.

Levels
  1 Two Keys       The pasture gate has two latches, far apart. Both have to be held down at the same
                   moment to open it. Then everyone out.
  2 Decoy          Chuck guards three feed sacks. One cow moos from far off to lure him away while
                   another steals the sacks, one at a time, to the cart. Get caught and you're sent back
                   (and the sack goes back too).
  3 Over the Grid  Night. A lever by the yard opens the main gate, but the cattle grid still stops
                   hooves: two cows have to carry a plank over to it together (it's too heavy for one),
                   all under Chuck's torch. Then everyone walks out.
"""
from __future__ import annotations

import getpass
import math
import random
import socket
import traceback

from ursina import Entity, Text, color, destroy

from . import models, netproto
from .engine.meshbuilder import MeshBuilder
from .engine.shading import SHADOW_MASK
from .npc import Walker, ang_diff

COOP_DAY = 100          # what "day" a co-op cow reports, so story-mode tools never mistake it for a day
CATCH_PENALTY = 75
FRIEND = "cowleen"      # Moocrates, the story's first friend, sees co-op cows off at each level
STUCK_HINT = 60.0       # seconds with no progress before Moocrates offers a hint
CATCH_HINT = 2          # ... or this many catches since the last hint
NEED = 2                # cows a two-cow task needs (fewer if fewer are playing)
MOO_REACH = 28.0        # how far off Chuck hears a moo in co-op (he sees about half that far by day)

LEVELS = [
    dict(key="keys", name="Two Keys", sub="Hold both latches at once to open the gate", sky="morning",
         spawn=(-31.0, -35.0, 90.0), par=90,
         hint="The two glowing latches have to be held at the same moment. One cow on each.",
         friend=(-27.5, -39.0, 300.0),
         line="Chuck built that gate with two latches, and he put them far apart on purpose. "
              "One of you on each latch, at the same moment.",
         hints=["Stand on the glowing latches, one cow on each. Both have to be lit at once. "
                "Then everyone walks out past the flag."]),
    dict(key="decoy", name="Decoy", sub="Lure Chuck away and steal the feed", sky="noon",
         spawn=(-10.0, -60.0, 0.0), par=180,
         hint="Press M to moo. Chuck walks over to see what the noise was. Moo from far off, then run.",
         friend=(-14.0, -57.0, 60.0),
         line="Chuck never leaves his feed sacks. Unless something moos at him. "
              "One of you makes the noise, the other one makes off with the sacks.",
         hints=["Moo from well away from Chuck (M), then run before he gets there. "
                "While he's off looking, the other cow grabs a sack and takes it to the cart.",
                "Don't gallop near him: he hears hooves. And if he's coming back, wait and moo again."]),
    dict(key="grid", name="Over the Grid", sub="Open the gate, bridge the grid, get out", sky="night",
         spawn=(-44.0, 50.0, 45.0), par=240,
         hint="The lever is east of the gate. The plank needs two cows next to it to move.",
         friend=(-40.0, 53.5, 120.0),
         line="The lever for the main gate is past the yard, and the cattle grid eats hooves. "
              "There's a plank by the hedge, but it takes two of you to carry it. Mind his torch.",
         hints=["One cow stands at the lever, east of the yard, to open the gate. Then both of you stand by "
                "the plank and walk it over to the cattle grid together.",
                "Chuck walks a loop. Wait until his torch is pointing away, then cross."]),
]

# level 1: the pasture gate's two latches (inside the pasture, either side of the gate) and the way out
L1_LATCHES = [(-21.5, -26.0), (-21.5, -44.0)]
L1_EXIT = (-7.0, -36.0)
# level 2: Chuck's post, the sacks round it, and the cart they go in
L2_POST = (8.0, -40.0, 225.0)
L2_SACKS = [(5.4, -37.6), (10.6, -37.8), (8.2, -43.6)]
L2_CART = (-10.0, -50.0)
# level 3: the gate lever, the plank's pile, the cattle grid, and Chuck's night round
L3_LEVER = (34.0, 76.0)
L3_PLANK = (-30.0, 71.0)
L3_GRID = (0.0, 78.0)
L3_OUT_Z = 89.5
L3_ROUTE = [(-14.0, 62.0), (14.0, 62.0), (16.0, 74.0), (-16.0, 74.0)]

SKY = {"morning": "morning", "noon": "noon", "night": "night"}
BURLAP = (0.72, 0.6, 0.4, 1)
WOODC = (0.55, 0.38, 0.22, 1)
DARKWOOD = (0.36, 0.25, 0.15, 1)
BRASSC = (0.95, 0.75, 0.3, 1)
PLATE_OFF = (0.62, 0.5, 0.25, 1)
PLATE_ON = (1.0, 0.85, 0.35, 1)


def local_address():
    """This computer's address on the local network, to tell the other player (no packet is sent)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def default_name():
    try:
        n = getpass.getuser()
    except Exception:       # noqa: BLE001 - no user name is fine
        n = ""
    return (n[:1].upper() + n[1:])[:24] if n and n.isprintable() else "Cow"


def _ent(mb, **kw):
    from ursina import scene
    return models.part(scene, mb, **kw)


def _label(parent, text, y, scale=14):
    t = Text(text, parent=parent, position=(0, y, 0), origin=(0, 0), scale=scale, billboard=True,
             color=color.rgba(1, 0.92, 0.55, 1))
    t.hide(SHADOW_MASK)
    return t


# ----------------------------------------------------------------------------------------------------
# Chuck, co-op edition: same farmer to look at, a much simpler mind, and he watches every cow
# ----------------------------------------------------------------------------------------------------
class CoopChuck(Walker):
    POSES = ("idle", "walk", "run", "look")

    def __init__(self, g):
        super().__init__(g, 0.0, 0.0, 0.0, 0.42)
        self.model = models.FarmerModel()
        self.col = g.phys.add_dynamic(0.0, 0.0, 0.42, 0, 1.9, owner=self)
        self.mark = _label(self.model, "", 2.5, scale=30)
        self.mode = "off"           # off / guard / patrol / investigate / look / chase / return
        self.post = None
        self.route = []
        self.ri = 0
        self.susp = {}
        self.target = None
        self.t = 0.0
        self.look_t = 0.0
        self.lost_t = 0.0
        self.repath_t = 0.0
        self.pose = "idle"
        self.torch = False
        self.marker = ""
        self.night = False
        self.set_on(False)

    def set_on(self, on):
        self.model.enabled = on
        self.col.enabled = on
        if not on:
            self.mode = "off"
            self.path = []
            self.susp = {}

    def place(self, x, z, yaw):
        self.x, self.z, self.yaw = x, z, yaw
        self.path = []
        self._apply()

    def _apply(self):
        self.model.position = (self.x, self.y, self.z)
        self.model.rotation_y = self.yaw
        self.col.x, self.col.z = self.x, self.z

    # ---- host side ------------------------------------------------------------------------------
    def start_guard(self, post):
        self.set_on(True)
        self.post = post
        self.route = []
        self.place(post[0], post[1], post[2])
        self.mode = "guard"
        self.torch = False

    def start_patrol(self, route, night):
        self.set_on(True)
        self.post = None
        self.route = list(route)
        self.ri = 0
        self.place(route[0][0], route[0][1], 90.0)
        self.mode = "patrol"
        self.night = night
        self.torch = night
        self.model.set_tool("flashlight" if night else None)

    def sees(self, p):
        """0..1 how clearly Chuck sees this cow (p: dict with x, z, crouch, gallop)."""
        dx, dz = p["x"] - self.x, p["z"] - self.z
        d = math.hypot(dx, dz)
        if d < 2.0:
            return 1.0, d
        ang = abs(ang_diff(math.degrees(math.atan2(dx, dz)), self.yaw))
        if self.night:
            rng = 16.0 if (self.torch and ang < 26) else 6.5
            fov = 100.0
        else:
            rng, fov = 14.0, 100.0
        if d > rng or ang > fov / 2:
            return 0.0, d
        eye = (self.x, 1.65, self.z)
        ignore = [self.col]
        if getattr(self.g.player, "col", None) is not None:
            ignore.append(self.g.player.col)
        if not self.g.phys.line_of_sight(eye, (p["x"], 1.0, p["z"]), tuple(ignore)):
            return 0.0, d
        v = 1.0
        if p.get("crouch"):
            v *= 0.5
        if p.get("gallop"):
            v *= 1.4
        return v, d

    def hear(self, pos, radius):
        if self.mode in ("off", "chase"):
            return False
        if math.hypot(pos[0] - self.x, pos[2] - self.z) > radius:
            return False
        self.goto((pos[0], 0.0, pos[2]), speed=2.9)
        self.mode = "investigate"
        self.marker = "?"
        return True

    def host_update(self, dt, players, invuln, on_catch):
        if self.mode == "off":
            return
        self.t += dt
        best, best_pid = 0.0, None
        sees_now = {}
        for pid, p in players.items():
            s = self.susp.get(pid, 0.0)
            if invuln.get(pid, 0.0) > 0:
                s = max(0.0, s - dt)
                v, d = 0.0, 99.0
            else:
                v, d = self.sees(p)
            sees_now[pid] = v > 0
            if v > 0:
                s += v * dt * (1.6 if d < 6 else 0.55)
            else:
                s -= 0.3 * dt
            s = max(0.0, min(1.0, s))
            self.susp[pid] = s
            if s > best:
                best, best_pid = s, pid
        for pid in [k for k in self.susp if k not in players]:
            del self.susp[pid]
        if self.mode != "chase" and best >= 1.0:
            self.mode = "chase"
            self.target = best_pid
            self.lost_t = 0.0
            self.repath_t = 0.0
            self.marker = "!"
        speed_pose = "walk"
        if self.mode == "chase":
            p = players.get(self.target)
            if p is None:
                self._go_home()
            else:
                d = math.hypot(p["x"] - self.x, p["z"] - self.z)
                self.repath_t -= dt
                if self.repath_t <= 0:
                    self.repath_t = 0.4
                    self.goto((p["x"], 0.0, p["z"]), speed=4.7)
                speed_pose = "run"
                self.lost_t = 0.0 if sees_now.get(self.target) else self.lost_t + dt
                if d < 1.5:
                    on_catch(self.target)
                    self.susp[self.target] = 0.0
                    self._go_home()
                    self.marker = ""
                elif self.lost_t > 2.5 or d > 24:
                    self.susp[self.target] = 0.5
                    self._go_home()
                    self.marker = "?"
        elif self.mode == "investigate":
            if not self.path:
                self.mode = "look"
                self.look_t = 4.0
        elif self.mode == "look":
            self.look_t -= dt
            self.yaw += math.sin(self.t * 1.3) * 80 * dt
            if self.look_t <= 0:
                self._go_home()
                self.marker = ""
        elif self.mode == "return":
            if not self.path:
                if self.post is not None:
                    self.mode = "guard"
                else:
                    self.mode = "patrol"
                self.marker = ""
        elif self.mode == "guard":
            base = self.post[2]
            want = base + 80 * math.sin(self.t * 0.5) + (180 if (self.t % 16) > 13 else 0)
            self.yaw += ang_diff(want, self.yaw) * min(1.0, dt * 2.5)
        elif self.mode == "patrol":
            if not self.path:
                self.ri = (self.ri + 1) % len(self.route)
                x, z = self.route[self.ri]
                self.goto((x, 0.0, z), speed=2.0)
        if self.path:
            self._step(dt, self.col)
            self.pose = speed_pose
        else:
            self.cur_speed = 0.0
            self.pose = "look" if self.mode == "look" else "idle"
        self._apply()

    def _go_home(self):
        self.target = None
        if self.post is not None:
            self.goto((self.post[0], 0.0, self.post[1]), speed=2.2)
        elif self.route:
            x, z = self.route[self.ri]
            self.goto((x, 0.0, z), speed=2.2)
        self.mode = "return"

    def state_block(self):
        if self.mode == "off":
            return []
        return [round(self.x, 2), round(self.z, 2), round(self.yaw % 360, 1), round(self.cur_speed, 1),
                self.POSES.index(self.pose) if self.pose in self.POSES else 0, self.marker, int(self.torch),
                self.target if self.mode == "chase" and self.target is not None else -1]

    # ---- both sides: draw from the block ----------------------------------------------------------
    def show(self, dt, blk, host):
        if not blk:
            if self.model.enabled:
                self.set_on(False)
            return
        if not self.model.enabled:
            self.model.enabled = True
            self.col.enabled = True
        x, z, yaw, spd, pose_i, mark, torch = blk[:7]
        if not host:
            k = min(1.0, dt * 10)
            if math.hypot(x - self.x, z - self.z) > 10:
                self.x, self.z = x, z
            self.x += (x - self.x) * k
            self.z += (z - self.z) * k
            self.yaw += ang_diff(yaw, self.yaw) * k
            self._apply()
        pose = self.POSES[pose_i] if 0 <= pose_i < len(self.POSES) else "idle"
        if bool(torch) != (self.model.tool_name == "flashlight"):
            self.model.set_tool("flashlight" if torch else None)
        self.torch = bool(torch)
        self.model.animate(dt, spd if pose in ("walk", "run") else 0.0, pose if pose != "run" else "walk")
        if self.mark.text != mark:
            self.mark.text = mark
            self.mark.color = color.rgba(1, 0.25, 0.2, 1) if mark == "!" else color.rgba(1, 0.85, 0.3, 1)

    def destroy(self):
        self.g.phys.remove(self.col)
        destroy(self.model)


# ----------------------------------------------------------------------------------------------------
# props
# ----------------------------------------------------------------------------------------------------
def make_plate(x, z, r=1.5, label=""):
    mb = MeshBuilder()
    mb.cylinder((0, 0.0, 0), r, 0.06, color=PLATE_OFF, segs=28, caps=True)
    mb.cylinder((0, 0.0, 0), r * 0.82, 0.08, color=(0.9, 0.78, 0.45, 1), segs=28, caps=True)
    e = _ent(mb, position=(x, 0.0, z))
    if label:
        _label(e, label, 1.3)
    return e


def make_post(x, z, yaw=0.0):
    """A fence post with a brass latch on it (the thing a latch plate works)."""
    mb = MeshBuilder()
    mb.box((0, 0.7, 0), (0.18, 1.4, 0.18), color=WOODC, uv_rect=models.WHITE)
    mb.box((0, 1.15, 0.13), (0.3, 0.08, 0.08), color=BRASSC, uv_rect=models.WHITE)
    return _ent(mb, position=(x, 0, z), rotation_y=yaw)


def make_lever(x, z):
    base = MeshBuilder()
    base.box((0, 0.5, 0), (0.5, 1.0, 0.35), color=DARKWOOD, uv_rect=models.WHITE)
    e = _ent(base, position=(x, 0, z))
    arm = MeshBuilder()
    arm.box((0, 0.5, 0), (0.07, 1.0, 0.07), color=(0.4, 0.4, 0.42, 1), uv_rect=models.WHITE)
    arm.sphere((0, 1.0, 0), 0.09, color=(0.75, 0.15, 0.12, 1), segs=8, rings=6)
    pivot = Entity(parent=e, position=(0, 1.0, 0))
    models.part(pivot, arm)
    pivot.rotation_x = -35
    e.arm = pivot
    return e


def make_sack():
    mb = MeshBuilder()
    mb.soft_box((0, 0.3, 0), (0.5, 0.6, 0.36), radius=0.12, color=BURLAP, uv_rect=models.WHITE)
    mb.box((0, 0.62, 0), (0.16, 0.08, 0.16), color=(0.5, 0.4, 0.25, 1), uv_rect=models.WHITE)
    mb.box((0, 0.36, 0.181), (0.3, 0.12, 0.01), color=(0.35, 0.5, 0.3, 1), uv_rect=models.WHITE)
    return _ent(mb)


def make_cart(x, z):
    mb = MeshBuilder()
    mb.box((0, 0.7, 0), (1.6, 0.12, 2.4), color=WOODC, uv_rect=models.WHITE)
    for sx in (-1, 1):
        mb.box((sx * 0.78, 0.98, 0), (0.06, 0.5, 2.4), color=DARKWOOD, uv_rect=models.WHITE)
        mb.cylinder((sx * 0.86, 0.45, 0), 0.45, 0.08, color=DARKWOOD, segs=14, rot=(0, 0, 90), caps=True)
    for sz in (-1, 1):
        mb.box((0, 0.98, sz * 1.18), (1.6, 0.5, 0.06), color=DARKWOOD, uv_rect=models.WHITE)
    mb.box((0, 0.6, 1.8), (0.08, 0.08, 1.4), color=DARKWOOD, uv_rect=models.WHITE)
    return _ent(mb, position=(x, 0, z), rotation_y=30)


def make_plank():
    mb = MeshBuilder()
    mb.soft_box((0, 0, 0), (0.55, 0.09, 4.8), radius=0.03, color=(0.66, 0.5, 0.32, 1), uv_rect=models.WHITE)
    for zz in (-1.8, 0, 1.8):
        mb.box((0, 0.05, zz), (0.57, 0.02, 0.06), color=DARKWOOD, uv_rect=models.WHITE)
    return _ent(mb)


def make_flag(x, z):
    mb = MeshBuilder()
    mb.box((0, 1.4, 0), (0.08, 2.8, 0.08), color=(0.85, 0.85, 0.85, 1), uv_rect=models.WHITE)
    mb.box((0.38, 2.5, 0), (0.7, 0.45, 0.03), color=(0.95, 0.75, 0.2, 1), uv_rect=models.WHITE)
    return _ent(mb, position=(x, 0, z))


# ----------------------------------------------------------------------------------------------------
# the session
# ----------------------------------------------------------------------------------------------------
class Coop:
    def __init__(self, g, core):
        from .net import RemoteCow
        self.RemoteCow = RemoteCow
        self.g = g
        self.core = core
        self.host = core.role == "host"
        self.remotes = {}
        self.chuck = CoopChuck(g)
        self.moo_n = 0
        self.level = -1
        self.ents = []
        self.plates = []
        self.sack_ents = []
        self.plank_ent = None
        self.lever = None
        self.last_pn = None
        self.last_caught = 0
        self.esc_t = 0.0
        self.t = 0.0
        self.no_host_t = 0.0
        self.leaving = False
        self.gs = {}
        # host state
        self.phase = "wait"
        self.pn = 0
        self.phase_t = 0.0
        self.score = 0
        self.level_start_score = 0
        self.gain = 0
        self.caught = {}
        self.invuln = {}
        self.moo_seen = {}
        self.gallop_t = {}
        self.lt = 0.0
        self.st = {}
        self.hn = 0                 # hints Moocrates has given; guests show one when it goes up
        self.hl = 0                 # ... of them on this level (which hint is next)
        self.stuck_t = 0.0
        self.hint_catches = 0
        self.prog_sig = None
        self.address = local_address() if self.host else ""

    # ---------------------------------------------------------------- set-up and tear-down
    def start(self):
        g = self.g
        g.state = "coop"
        g.farmer.set_visible(False)
        for c in g.cows.values():
            c.set_visible(False)
        self.friend = g.cows.get(FRIEND)
        self.last_hn = 0
        for h in g.herd:            # the pasture's herd would stand on the latches; they're out for the day
            h.model.enabled = False
            h.col.enabled = False
            h.path = []
        g.player.body.enabled = True
        g.player.frozen = False
        g.player.has_bell = False       # bells would give everyone away; co-op cows go without
        g.cam_attach()
        g.set_mouse(True)
        g.ui.show_hud(True)
        g.ui.set_health(0, 0, False)
        g.ui.keys_hint.text = "[M] moo    [H] hint    [Esc] twice to leave"
        g.ambience("day")
        g.audio.music_play("music_title", 0.5, fade=2.0)
        if self.host:
            self._host_level(0, "wait")
        else:
            g.ui.set_day("Co-op", "Joining...")
            g.set_objectives([])
        # a first spot to stand in while the first level loads
        g.player.teleport(*self._spawn(0, 1 if self.host else 2))
        g.runner.start(g.fade_in(0.8), name="coop_fade")

    def leave(self, note=None):
        if self.leaving:
            return
        self.leaving = True
        g = self.g
        try:
            self.core.close()
        except OSError:
            pass
        self._clear_level()
        for r in self.remotes.values():
            r.destroy()
        self.remotes = {}
        self.chuck.destroy()
        g.env.flash = None
        g.ui.set_center_text("")
        g.ui.set_suspicion(0.0, "")
        g.ui.set_prompt(None)
        g.ui.keys_hint.text = "[Tab] journal & map    [H] hint"
        g.coop = None
        g.state = "play"
        g.story.to_title()
        if note:
            g.ui.toast(note)

    def _clear_level(self):
        w = self.g.world
        for e in self.ents:
            destroy(e)
        self.ents = []
        self.plates = []
        self.sack_ents = []
        self.plank_ent = None
        self.lever = None
        w.doors["pasture_gate"].set_open(False, instant=True)
        w.doors["main_left"].set_open(False, instant=True)
        w.doors["main_right"].set_open(False, instant=True)
        w.colliders["cattle_grid"].enabled = True

    def _build_level(self, lv):
        """The props for level lv, on every machine."""
        g = self.g
        self._clear_level()
        L = LEVELS[lv]
        g.env.set_preset(SKY[L["sky"]])
        g.ambience("night" if L["sky"] == "night" else "day")
        if lv == 0:
            for (x, z), name in zip(L1_LATCHES, ("Latch A", "Latch B")):
                p = make_plate(x, z, 1.5, name)
                self.plates.append(p)
                self.ents += [p, make_post(-18.6, z, 90)]
            self.ents += [make_flag(L1_EXIT[0] + 2.5, L1_EXIT[1] + 2.5)]
        elif lv == 1:
            self.ents.append(make_cart(*L2_CART))
            for _ in L2_SACKS:
                s = make_sack()
                self.sack_ents.append(s)
                self.ents.append(s)
            # Chuck's feed pile: a couple of sacks that are his and stay put, round the post
            for k in range(2):
                s = make_sack()
                s.position = (L2_POST[0] + 0.7 * k - 0.3, 0, L2_POST[1] + 1.2)
                s.rotation_y = 30 * k
                self.ents.append(s)
        elif lv == 2:
            self.lever = make_lever(*L3_LEVER)
            p = make_plate(L3_LEVER[0] - 1.6, L3_LEVER[1], 1.3, "Gate lever")
            self.plates.append(p)
            self.ents += [self.lever, p]
            self.plank_ent = make_plank()
            self.ents.append(self.plank_ent)
            self.ents.append(make_flag(-3.0, L3_OUT_Z + 3))
        self.level = lv
        self._place_friend(lv)

    # ---------------------------------------------------------------- Moocrates
    def _place_friend(self, lv):
        f = self.friend
        if f is None:
            return
        x, z, yaw = LEVELS[lv]["friend"]
        f.set_visible(True)
        f.ia.enabled = False            # no story dialogue here; E near him repeats his line (see input)
        f.look = "player"
        f.graze = False
        f.teleport((x, 0.0, z), yaw)

    def _near_friend(self):
        f = self.friend
        p = self.g.player
        return f is not None and f.visible and math.hypot(f.x - p.x, f.z - p.z) < 3.2

    def _friend_says(self, text):
        f = self.friend
        g = self.g
        if f is None:
            return
        f.bubble("MOO.", life=2.5)
        g.audio.play(f"moo_{f.voice}_medium_{random.randrange(2)}", vol=0.8, pos=(f.x, 1.5, f.z), rng=60,
                     group="voice")
        g.ui.popup_sub(f"{f.name}: {text}", dur=max(6.0, 2.0 + len(text) * 0.05))

    def _spawn(self, lv, pid):
        sx, sz, yaw = LEVELS[lv]["spawn"]
        k = (pid % 4) - 1.5
        r = math.radians(yaw + 90)
        return (sx + math.sin(r) * k * 2.2, 0.0, sz + math.cos(r) * k * 2.2, yaw)

    def my_id(self):
        return 0 if self.host else self.core.my_id

    # ---------------------------------------------------------------- input and noise
    def input(self, key):
        g = self.g
        p = g.player
        if key == "escape":
            if self.esc_t > 0:
                self.leave()
            else:
                self.esc_t = 2.5
                g.ui.toast("Press Esc again to leave co-op")
            return
        if not g.controls_enabled():
            return
        if key == "m":
            p.moo()
        elif key == "space":
            p.hop()
        elif key == "c":
            p.crouch_toggle = not p.crouch_toggle
        elif key == "h":
            if 0 <= self.level < len(LEVELS):
                g.ui.toast(LEVELS[self.level]["hint"])
        elif key == "e":
            if self._near_friend() and 0 <= self.level < len(LEVELS):
                self._friend_says(LEVELS[self.level]["line"])

    def on_noise(self, pos, radius, source):
        if source == "moo":
            self.moo_n += 1
            if self.host:
                self.chuck.hear(pos, MOO_REACH)
        elif self.host and source == "steps":
            self.chuck.hear(pos, 10.0)          # only a gallop makes steps you can hear (no bells in co-op)
        elif self.host and source == "thrown":
            self.chuck.hear(pos, radius)

    # ---------------------------------------------------------------- per frame
    def update(self, dt):
        g = self.g
        self.t += dt
        self.esc_t = max(0.0, self.esc_t - dt)
        core = self.core
        p = g.player
        core.set_local({"x": p.x, "y": p.y, "z": p.z, "yaw": p.yaw, "spd": 0.0 if p.frozen else p.speed,
                        "crouch": p.crouching, "gallop": p.galloping, "bell": p.has_bell, "disguise": False,
                        "day": COOP_DAY, "moo": self.moo_n})
        try:
            core.poll()
        except OSError:
            traceback.print_exc()
        for ev, pid in core.events:
            name = (core.peers().get(pid) or {}).get("name") or (f"Cow {pid}" if pid is not None else "")
            if ev in ("host_left", "host_lost"):
                self.leave("The host ended the co-op game." if ev == "host_left" else "Lost the host.")
                return
            msg = {"joined": f"{name} joined.", "left": f"{name} left.", "connected": "Connected.",
                   "full": "That co-op game is full."}.get(ev)
            if msg:
                g.ui.toast(msg)
            if ev == "full":
                self.leave("That co-op game is full.")
                return
        core.events.clear()
        peers = core.peers()
        for pid in [k for k in self.remotes if k not in peers]:
            self.remotes.pop(pid).destroy()
        for pid, st in peers.items():
            if "x" not in st:
                continue
            r = self.remotes.get(pid)
            if r is None:
                r = self.remotes[pid] = self.RemoteCow(pid, st)
            r.update(dt, st, visible=True)
        if self.host:
            self._host_update(dt, peers)
            core.set_game(self.gs)
            gs = self.gs
        else:
            gs = core.game or {}
            if not gs:
                self.no_host_t += dt
                g.ui.set_center_text("Joining the host..." if self.no_host_t < 12 else
                                     "Can't reach the host. Check the address, and that they're hosting.")
                if self.no_host_t > 20:
                    self.leave("Couldn't reach the co-op host.")
                return
            self.no_host_t = 0.0
        self._show(dt, gs)

    # ---------------------------------------------------------------- host: the rules
    def _players(self, peers):
        g = self.g
        p = g.player
        out = {0: {"x": p.x, "z": p.z, "crouch": p.crouching, "gallop": p.galloping, "spd": p.speed}}
        for pid, st in peers.items():
            if "x" in st:
                out[pid] = {"x": st["x"], "z": st["z"], "crouch": st.get("crouch", False),
                            "gallop": st.get("gallop", False), "spd": st.get("spd", 0.0)}
        return out

    def _set_phase(self, ph):
        self.phase = ph
        self.pn += 1
        self.phase_t = 0.0

    def _host_level(self, lv, phase="intro"):
        self.lt = 0.0
        self.hl = 0
        self.stuck_t = 0.0
        self.hint_catches = 0
        self.prog_sig = None
        self.level_start_score = self.score
        self.st = {"gate": 0, "hold": 0.0, "sacks": [-1] * len(L2_SACKS),
                   "plank": [L3_PLANK[0], L3_PLANK[1], 90.0, 0], "lever_t": 0.0, "laid": 0, "plate": [0, 0]}
        self.invuln = {}
        self.gs_level = lv
        ch = self.chuck
        if lv == 1:
            ch.start_guard(L2_POST)
        elif lv == 2:
            ch.start_patrol(L3_ROUTE, night=True)
        else:
            ch.set_on(False)
        self._set_phase(phase)

    def _catch(self, pid):
        self.score -= CATCH_PENALTY
        self.caught[pid] = self.caught.get(pid, 0) + 1
        self.hint_catches += 1
        self.invuln[pid] = 3.0
        sk = self.st["sacks"]
        for i, c in enumerate(sk):
            if c == pid:
                sk[i] = -1          # the sack goes back on the pile

    def _host_update(self, dt, peers):
        lv = self.gs_level
        players = self._players(peers)
        n = len(players)
        need = min(NEED, n)
        self.phase_t += dt
        for pid in list(self.invuln):
            self.invuln[pid] -= dt
            if self.invuln[pid] <= 0:
                del self.invuln[pid]
        # the others' moos and gallops are noises Chuck hears where they are
        for pid, st in peers.items():
            m = st.get("moo", 0)
            if pid in self.moo_seen and m > self.moo_seen[pid] and "x" in st:
                self.chuck.hear((st["x"], 0.0, st["z"]), MOO_REACH)
            self.moo_seen[pid] = m
            if st.get("gallop") and st.get("spd", 0) > 5 and "x" in st:
                self.gallop_t[pid] = self.gallop_t.get(pid, 0.0) - dt
                if self.gallop_t[pid] <= 0:
                    self.gallop_t[pid] = 0.6
                    self.chuck.hear((st["x"], 0.0, st["z"]), 10.0)
        st = self.st
        ob = []
        if self.phase == "wait":
            if n >= 2 and self.phase_t > 1.0:
                self._host_level(0)
        elif self.phase == "intro":
            if self.phase_t > 3.0:
                self._set_phase("play")
        elif self.phase == "clear":
            if self.phase_t > 5.0:
                if lv + 1 < len(LEVELS):
                    self._host_level(lv + 1)
                    lv = self.gs_level
                else:
                    self._set_phase("end")
        if self.phase in ("play", "intro", "wait"):
            if self.phase == "play":
                self.lt += dt
            self.chuck.host_update(dt, players, self.invuln, self._catch)
            done = False
            if lv == 0:
                occ = [[pid for pid, p in players.items() if math.hypot(p["x"] - x, p["z"] - z) < 1.6]
                       for x, z in L1_LATCHES]
                st["plate"] = [int(bool(o)) for o in occ]
                both = any(a != b for a in occ[0] for b in occ[1]) or (need < 2 and occ[0] and occ[1])
                if not st["gate"] and self.phase == "play":
                    st["hold"] = st["hold"] + dt if both else 0.0
                    if st["hold"] > 1.0:
                        st["gate"] = 1
                        self.score += 100
                out = sum(1 for p in players.values() if math.hypot(p["x"] - L1_EXIT[0], p["z"] - L1_EXIT[1]) < 5)
                ob = [["Hold both latches at the same moment", bool(st["gate"])],
                      [f"Everyone out by the flag ({out}/{n})", False]]
                done = bool(st["gate"]) and out == n
            elif lv == 1:
                sk = st["sacks"]
                carrying = {c for c in sk if c >= 0}
                for pid, p in players.items():
                    if pid in self.invuln:
                        continue
                    if pid not in carrying:
                        for i, (x, z) in enumerate(L2_SACKS):
                            if sk[i] == -1 and math.hypot(p["x"] - x, p["z"] - z) < 1.5:
                                sk[i] = pid
                                carrying.add(pid)
                                break
                    elif math.hypot(p["x"] - L2_CART[0], p["z"] - L2_CART[1]) < 2.6:
                        for i, c in enumerate(sk):
                            if c == pid:
                                sk[i] = -2
                                self.score += 100
                got = sum(1 for c in sk if c == -2)
                ob = [["Moo far from Chuck to lure him off", False],
                      [f"Feed sacks in the cart: {got}/{len(sk)}", got == len(sk)]]
                done = got == len(sk)
            elif lv == 2:
                lever_on = any(math.hypot(p["x"] - (L3_LEVER[0] - 1.6), p["z"] - L3_LEVER[1]) < 1.4
                               for p in players.values())
                st["plate"] = [int(lever_on)]
                if not st["gate"] and self.phase == "play":
                    st["lever_t"] = st["lever_t"] + dt if lever_on else 0.0
                    if st["lever_t"] > 0.8:
                        st["gate"] = 1
                        self.score += 100
                pk = st["plank"]
                if not pk[3] == 2 and self.phase == "play":
                    near = sorted((math.hypot(p["x"] - pk[0], p["z"] - pk[1]), pid) for pid, p in players.items()
                                  if pid not in self.invuln)
                    near = [pid for d, pid in near if d < 3.0]
                    if len(near) >= need and need >= 1:
                        a = players[near[0]]
                        b = players[near[1]] if need >= 2 else a
                        mx, mz = (a["x"] + b["x"]) / 2, (a["z"] + b["z"]) / 2
                        dx, dz = mx - pk[0], mz - pk[1]
                        d = math.hypot(dx, dz)
                        step = min(d, 5.5 * dt)
                        if d > 1e-3:
                            pk[0] += dx / d * step
                            pk[1] += dz / d * step
                        if need >= 2:
                            pk[2] = math.degrees(math.atan2(b["x"] - a["x"], b["z"] - a["z"]))
                        pk[3] = 1
                    else:
                        pk[3] = 0
                    if math.hypot(pk[0] - L3_GRID[0], pk[1] - L3_GRID[1]) < 3.5:
                        pk[3] = 2
                        st["laid"] = 1
                        self.score += 150
                outn = sum(1 for p in players.values() if p["z"] > L3_OUT_Z)
                ob = [["Stand at the lever to open the gate", bool(st["gate"])],
                      ["Two cows carry the plank to the cattle grid", bool(st["laid"])],
                      [f"Everyone out the gate ({outn}/{n})", False]]
                done = bool(st["gate"]) and bool(st["laid"]) and outn == n
            if self.phase == "play" and not done:
                # stuck? anything that moves the level on counts as progress
                pk = st["plank"]
                sig = (st["gate"], st["laid"], tuple(st["sacks"]), pk[3], round(pk[0]), round(pk[1]),
                       tuple(st.get("plate", [])))
                if sig != self.prog_sig:
                    self.prog_sig = sig
                    self.stuck_t = 0.0
                else:
                    self.stuck_t += dt
                if self.stuck_t >= STUCK_HINT or self.hint_catches >= CATCH_HINT:
                    self.hn += 1
                    self.hl += 1
                    self.stuck_t = 0.0
                    self.hint_catches = 0
            if done and self.phase == "play":
                par = LEVELS[lv]["par"]
                self.score += 200 + max(0, int((par - self.lt) * 2))
                self.gain = self.score - self.level_start_score
                self.chuck.set_on(False)
                self._set_phase("clear")
        if self.phase == "wait":
            ob = [[f"Waiting for another cow to join. Your address: {self.address}", False]]
        self.gs = {
            "lv": lv, "ph": self.phase, "pn": self.pn, "sc": self.score, "gn": self.gain,
            "tm": int(self.lt), "n": n,
            "cg": {str(k): v for k, v in self.caught.items()},
            "ch": self.chuck.state_block(),
            "su": {str(k): round(v, 2) for k, v in self.chuck.susp.items() if v > 0.01},
            "pl": list(st.get("plate", [])),
            "gt": int(st["gate"]), "ld": int(st["laid"]),
            "sk": list(st["sacks"]) if lv == 1 else [],
            "pk": [round(v, 2) for v in st["plank"][:3]] + [st["plank"][3]] if lv == 2 else [],
            "ob": ob,
            "hn": self.hn, "hl": self.hl,
        }

    # ---------------------------------------------------------------- everyone: draw what the host says
    def _pos_of(self, pid):
        if pid == self.my_id():
            p = self.g.player
            return p.x, p.y, p.z, p.yaw
        r = self.remotes.get(pid)
        if r is None:
            return None
        return r.x, r.y, r.z, r.yaw

    def _show(self, dt, gs):
        g = self.g
        lv = gs.get("lv", 0)
        me = self.my_id()
        if lv != self.level and 0 <= lv < len(LEVELS):
            self._build_level(lv)
            g.player.teleport(*self._spawn(lv, me or 0))
            self.last_caught = gs.get("cg", {}).get(str(me), 0)
        pn = gs.get("pn")
        ph = gs.get("ph")
        if pn != self.last_pn:
            self.last_pn = pn
            L = LEVELS[lv]
            if ph in ("intro", "clear", "end"):
                g.runner.stop("coop_card")
                g.ui.title_card("", "", 0)
            if ph == "intro":
                g.runner.start(g.card(f"Level {lv + 1}: {L['name']}", L["sub"], 3.0), name="coop_card")
            elif ph == "play":
                self._friend_says(L["line"])
            elif ph == "clear":
                g.audio.play("ding", vol=0.7)
                g.runner.start(g.card("Level cleared!", f"+{gs.get('gn', 0)} points  ·  Score {gs.get('sc', 0)}",
                                      4.5, sting=False), name="coop_card")
            elif ph == "end":
                g.runner.start(self._ending(gs.get("sc", 0), sum(gs.get("cg", {}).values())), name="coop_card")
        hn = gs.get("hn", 0)
        if hn != self.last_hn:
            if hn > self.last_hn and ph == "play":
                hints = LEVELS[lv]["hints"]
                self._friend_says(hints[(max(1, gs.get("hl", 1)) - 1) % len(hints)])
            self.last_hn = hn
        f = self.friend
        if f is not None and f.visible:
            f.update(dt)
            g.ui.set_prompt(f"[E] Talk to {f.name}" if self._near_friend() else None)
        # caught: back to the start of the level
        mine = gs.get("cg", {}).get(str(me), 0)
        if mine > self.last_caught:
            self.last_caught = mine
            g.player.teleport(*self._spawn(lv, me or 0))
            g.audio.play("dun_dun", vol=0.6)
            g.ui.toast(f"Chuck caught you! Back to the start (-{CATCH_PENALTY}).")
        # Chuck
        self.chuck.show(dt, gs.get("ch", []), self.host)
        if self.chuck.model.enabled and self.chuck.torch and g.env.is_dark:
            f = math.radians(self.chuck.yaw)
            c = self.chuck
            g.env.flash = ((c.x + math.sin(f) * 0.4, 1.3, c.z + math.cos(f) * 0.4),
                           (math.sin(f) * 0.97, -0.24, math.cos(f) * 0.97), 0.9, 0.96, 24.0, 2.2)
        else:
            g.env.flash = None
        su = gs.get("su", {}).get(str(me), 0.0)
        chasing_me = len(gs.get("ch", [])) > 7 and gs["ch"][7] == me
        g.ui.set_suspicion(su, "!" if chasing_me else ("?" if su > 0 else ""))
        # plates, gates, sacks, plank
        for p, on in zip(self.plates, gs.get("pl", [])):
            for c in p.children:
                if hasattr(c, "set_shader_input"):
                    c.set_shader_input("u_emissive", 0.7 if on else 0.0)
            p.set_shader_input("u_emissive", 0.7 if on else 0.0)
        w = g.world
        if lv == 0 and gs.get("gt") and not w.doors["pasture_gate"].is_open:
            w.doors["pasture_gate"].set_open(True)
            g.audio.play("ding", vol=0.6)
            g.ui.toast("The gate's open!")
        if lv == 2:
            if gs.get("gt") and not w.doors["main_left"].is_open:
                w.doors["main_left"].set_open(True)
                w.doors["main_right"].set_open(True)
                g.audio.play("ding", vol=0.6)
                g.ui.toast("The main gate's open. Now the cattle grid.")
                if self.lever is not None:
                    self.lever.arm.rotation_x = 35
            pk = gs.get("pk", [])
            if self.plank_ent is not None and len(pk) == 4:
                x, z, yaw, s = pk
                if s == 2:
                    self.plank_ent.position = (0.0, 0.12, 82.5)
                    self.plank_ent.rotation_y = 0
                    if w.colliders["cattle_grid"].enabled:
                        w.colliders["cattle_grid"].enabled = False
                        g.audio.play("ding", vol=0.6)
                        g.ui.toast("Plank's down. Everyone out!")
                else:
                    tgt = (x, 1.35 if s == 1 else 0.06, z)
                    cur = self.plank_ent.position
                    k = min(1.0, dt * 12)
                    self.plank_ent.position = (cur[0] + (tgt[0] - cur[0]) * k, cur[1] + (tgt[1] - cur[1]) * k,
                                               cur[2] + (tgt[2] - cur[2]) * k)
                    self.plank_ent.rotation_y += ang_diff(yaw, self.plank_ent.rotation_y) * k
        if lv == 1:
            for i, (e, c) in enumerate(zip(self.sack_ents, gs.get("sk", []))):
                if c == -1:
                    hx, hz = L2_SACKS[i]
                    e.position = (hx, 0.0, hz)
                    e.rotation_y = 20 * i
                elif c == -2:
                    k = i - 1
                    e.position = (L2_CART[0] + k * 0.45, 0.76, L2_CART[1] + k * 0.3)
                else:
                    pos = self._pos_of(c)
                    if pos is not None:
                        x, y, z, yaw = pos
                        r = math.radians(yaw)
                        e.position = (x - math.sin(r) * 0.25, y + 1.62, z - math.cos(r) * 0.25)
                        e.rotation_y = yaw
        # HUD
        L = LEVELS[lv]
        sc = gs.get("sc", 0)
        tm = gs.get("tm", 0)
        g.ui.set_day(f"Co-op  ·  {L['name']}", f"Level {lv + 1} of {len(LEVELS)}  ·  Score {sc}  ·  {tm // 60}:{tm % 60:02d}")
        lines = [(str(t), bool(d)) for t, d in gs.get("ob", []) if isinstance(t, str)]
        if lines != getattr(self, "_lines", None):
            self._lines = lines
            g.objectives = [{"key": f"c{i}", "text": t, "done": d} for i, (t, d) in enumerate(lines)]
            g.ui.set_objectives(g.objective_lines())
        if ph == "wait":
            g.ui.set_center_text("Waiting for another cow..." if self.host else "Waiting for the host to start...",
                                 0.9)
        else:
            g.ui.set_center_text("")

    def _ending(self, score, caught):
        g = self.g
        g.audio.play("dun_dun", vol=0.9)
        yield from g.card("You broke out!", f"Final score {score}  ·  caught {caught} time{'s' if caught != 1 else ''}",
                          7.0, sting=False)
        if self.host:
            self.leave(f"Co-op: you broke out with {score} points.")
        else:
            yield from g.wait(1.0)
            if not self.leaving:
                self.leave(f"Co-op: you broke out with {score} points.")


def begin(g, role, addr=None, name=None, port=None):
    """Start a co-op session (from the title screen or the command line). Returns the NetCore or None."""
    name = (name or default_name())[:24]
    try:
        if role == "host":
            core = netproto.NetCore("host", ("0.0.0.0", port or netproto.DEFAULT_PORT), name=name)
        else:
            host, jport = netproto.parse_join(addr or "127.0.0.1")
            core = netproto.NetCore("join", (host, port or jport), name=name)
    except (OSError, ValueError) as e:
        print("[breakowt coop] couldn't start:", e, flush=True)
        g.ui.toast("Couldn't start co-op: " + ("that address didn't work." if role != "host" else
                                               "the co-op port is already in use."))
        return None
    print(f"[breakowt coop] {role} as {name!r}" + (f" on {local_address()}:{core.sock.getsockname()[1]}"
                                                     if role == "host" else f" -> {core.server}"), flush=True)
    st = g.story
    st.reset_run()

    def go():
        st.clear_day()
        g.runner.stop("story")
        c = Coop(g, core)
        g.coop = c
        c.start()

    if g.state == "title":
        st._leave_title(go)
    else:
        g.runner.stop_all()
        go()
    return core
