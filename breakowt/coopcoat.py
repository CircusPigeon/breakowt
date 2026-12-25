"""Co-op: Tall, Dark and Bovine. Out of the main gate as Chuck: one cow on another's back, in his coat.

He's in the bath, singing. While he sings he can't hear a thing, so that's when you move; when he stops, you stop.
His boots are outside the bathroom door (hooves go through a cattle grid and boots don't). His coat and his good hat are
on a peg too high for a cow, though not for a cow standing on a cow. From then on the one underneath does the walking
and can't see out, and the one on top can see and can't walk. She stamps: left, right, go, whoa.

Twice they have to pass for him. Chuck gets out of the bath, comes looking for his coat, and finds somebody in it: so
they're his reflection, and whatever he does the reflection does, on the same side. And Dale has the gate, and he'd
open it for Chuck, who'd know the answers. The one on top can hear Dale; the ones inside can read Chuck's own note about him, pinned
to the lining. Neither half is any use alone.

The pile (st["pile"]) is who's standing on whom, from the ground up.
"""
from __future__ import annotations

import math
import random

from ursina import Entity, camera, color, destroy

from . import models
from .cooplevel import BY_OAK, CALL_KEYS, GO, LEFT, OUT_OF_SIGHT, RIGHT, WHOA, OwnLevel
from .engine.meshbuilder import MeshBuilder
from .npc import ang_diff
from .world import GATE_Z, HOUSE, HOUSE_Y, KX

BACK_DOOR = (68.0, 41.0)
FRONT_DOOR = (56.0, 30.0)
BATH_DOOR = (64.6, 42.0)
BATH_OPEN = -100.0          # it opens into the bathroom: out in the hall it would fill it from wall to wall
TUB = (63.3, 1.0, 47.3)
BOOTS_AT = (63.6, 41.45)
PEG = (KX - 0.24, 31.42)
PEG_R = 2.2
CLIMB_R = 2.6
FEET = {2: 1.4, 3: 0.95, 4: 0.75}       # how much further up each cow in the pile stands: more of them squash down more
EYE_OUT, HEAD_IN = 1.15, 2.1            # the top one's eye over her own feet; and how high she keeps her head indoors
# ---- the bath
SING_SECS = 2.9                         # a line of the song
QUIET = (3.2, 4.6)                      # how long he stops for, and listens
GRACE = 0.9                             # a moment to notice he has
MOVING = 0.45
STRIKES = 3
STUN = 1.4                              # how long he stands there when it dawns on him
MISSED_IT = 10.0                        # he gets out of the bath this long after his coat's left the house
AFTER_IT, RUN_UP = 3.6, 4.4             # and he goes after it a good deal quicker than two cows in a coat can walk
ROUND = [(56.0, 26.5), (40.0, 22.0, 2.5, 270.0), (14.0, 25.0), (3.0, 40.0, 2.5, 0.0), (3.0, 62.0, 2.5, 180.0),
         (20.0, 48.0), (38.0, 24.0)]
# ---- the mirror
MEET_R, FACE_R = 15.0, 3.6              # how far off he spots his own coat, and how close he comes to look at it
MOVES, SLIPS = 4, 3                    # how many steps to copy, and how many you can miss before he's had enough
STEP_SECS, STEP_SECS_SOLO = 4.0, 25.0   # how long you have to copy him (practising alone you have to swap cows for it)
STEP = 0.85                             # how far he steps
# ---- Dale
DALE_AT = (2.7, 88.3, 190.0)
ASK_Z, LEAVE_Z = 83.6, 79.0             # over the grid and up to the gate; and wandered off again
OUT_Z = 89.5
ASKED = 3
# what he asks about, where it is on Chuck's note, and what the note calls it
UP_, DOWN_ = GO, WHOA
TOPICS = [(UP_, "HEAD FOR THURSDAY"), (LEFT, "HE OWES ME $"), (RIGHT, "KIDS HE HAS"), (DOWN_, "HELPINGS OF HIS SALAD")]
MOST = 6                                # no answer's bigger than this

CLIMB, OFF, COAT, BOOTS, KICK, SAY, STEPPED = 11, 12, 13, 14, 15, 16, 20    # what a cow can ask for (STEPPED + a call)

COAT_LEVEL = dict(
    key="coat", name="Tall, Dark and Bovine", sub="One of you is the legs. The other one is Chuck",
    sky="sunset", spawn=(-31.0, -37.0, 90.0), friend=BY_OAK,
    plan="Dale's minding the main gate, and he'd only open it for Chuck. Chuck's in the bath. So borrow his boots, his coat "
         "and his hat, all get inside, and go and ask Dale to open it.",
    places=[(69.5, 41.0, "Back door"), (56.0, 29.0, "Front door"), (0.0, 84.0, "Dale")],
    line=["Dale's on the main gate, and he'd only open it for Chuck. So one of you had better be Chuck.",
          "His boots, his coat and his good hat are all in the house, and he's in the bath. He's left the back door open, and our "
          "gate.",
          "While he's singing he can't hear a thing. When he stops, he can."],
    ask=["Dale knows Chuck by his hat, his coat, his boots and his answers. By the gate you'll have all four. So what "
         "will Chuck have that you haven't?",
         "If you work it out, don't tell him. He's only just got clean."],
    hints=[["His back door's round the far side of the house, and it's open. His boots are outside the bathroom door, "
            "down the hall. A hoof goes through a cattle grid, "
            "and a boot doesn't.",
            "Walk while he sings. When he stops, stop."],
           ["The coat's on the high peg by his front door, with his good hat. No cow can reach it.",
            "Two can. One of you gets on the other one's back (E)."],
           ["All of you into the coat. The one underneath walks and can't see. The one on top sees and can't walk.",
            "So whoever's on top stamps for her with WASD: left, right, go, whoa. His front door's right behind you."],
           ["Along to the drive, then north to the main gate. Don't hurry. Nobody's ever seen Chuck hurry.",
            "If he comes to look at you, be his reflection. He steps, and you step to the same side."],
           ["Dale will ask what only Chuck would know, and it's all on the note inside the coat. The top one can hear "
            "him, and the others can read.",
            "Stamp where on the note he means. She kicks out the number, and you say it."],
           "Out past Dale, all of you. Don't wave."])

SONG = ["I got a barn, I got a truck,", "I got a farm, and my name's Chuck.",
        "I got some cows, they got no clue,", "and Thursday they'll be barbecue."]

COAT_LINES = {
    "bath1": "Somebody out there?",
    "bath2": "Dale? I'm in the BATH, Dale!",
    "bath3": "That's it. I'm gettin' out.",
    "bath_out": "Where's my COAT?",
    "mirror_go": "Hey! You! That's MY coat!",
    "mirror_see": "...Hang on. Is that me?",
    "mirror1": "Huh.",
    "mirror2": "I been workin' too hard.",
    "mirror3": "Strong jaw, though.",
    "mirror_odd": "...That ain't what I did.",
    "mirror_ok": "Well. You keep at it, fella.",
    "mirror_no": "That ain't a mirror! That's MY COAT!",
}
DALE_SAYS = ["Evenin', Chuck! You been growin'?",
             "How many head am I takin' off you Thursday?", "What is it I owe you, again?",
             "You remember how many kids I got?", "How many helpin's of my potato salad you want Sunday?",
             "That's what I got wrote down.", "Good man. I'll have it Friday.", "You NEVER get that right!",
             "I'll bring the big spoon.",
             "...You feelin' all right, Chuck?", "You ain't Chuck. CHUCK!", "Go on through. Nice hat.",
             "Chuck! You got a cow loose up here!"]
D_HI, D_ASK, D_RIGHT, D_ODD, D_NO, D_OPEN, D_LOOSE = 0, 1, 5, 9, 10, 11, 12
MUFFLED = "Mmf mmf mmf, mmf mmf?"

COATC, LINING, PLAID = (0.34, 0.24, 0.15, 1), (0.2, 0.13, 0.09), (0.45, 0.16, 0.12)


def in_house(x, z, pad=0.0):
    return HOUSE[0] - pad < x < HOUSE[1] + pad and HOUSE[2] - pad < z < HOUSE[3] + pad


def _coat_shape(mb, h, wide=0.0):
    """His long waxed coat, h tall, hanging from y = h down to the hem at 0. wide: with somebody in it."""
    W = models.WHITE
    dark = (0.27, 0.19, 0.12, 1)
    if wide:
        mb.cylinder((0, 0, 0), 0.5 + wide, h * 0.55, color=COATC, segs=16, radius_top=0.44 + wide)
        mb.cylinder((0, h * 0.55, 0), 0.44 + wide, h * 0.38, color=COATC, segs=16, radius_top=0.34)
        mb.cylinder((0, h * 0.93, 0), 0.34, h * 0.07, color=dark, segs=16, radius_top=0.25)
        front = lambda y: 0.5 + wide - 0.06 * y / h - (0.0 if y < h * 0.55 else (y - h * 0.55) * 0.12)
        for i in range(5):
            y = h * (0.14 + 0.17 * i)
            mb.sphere((0.02, y, front(y) - 0.005), 0.045, color=(0.75, 0.62, 0.3, 1), segs=8, rings=5, scale=(1, 1, 0.5))
        mb.box((0.0, h * 0.46, 0.44 + wide), (0.05, h * 0.9, 0.05), color=dark, uv_rect=W, rot=(-3, 0, 0))
    else:
        mb.soft_box((0, h / 2, 0), (0.16, h, 0.52), radius=0.06, color=COATC, uv_rect=W)
        for sz in (-1, 1):
            mb.soft_box((-0.05, h * 0.62, sz * 0.27), (0.13, h * 0.62, 0.13), radius=0.05, color=dark, uv_rect=W)
        mb.box((-0.09, h * 0.5, 0), (0.02, h * 0.92, 0.04), color=dark, uv_rect=W)


def _hat_shape(mb, y, r=0.42):
    mb.cylinder((0, y, 0), r, 0.03, color=(0.86, 0.75, 0.45, 1), segs=16)
    mb.cylinder((0, y + 0.02, 0), r * 0.58, 0.2, color=(0.9, 0.78, 0.48, 1), segs=14, radius_top=r * 0.5)
    mb.cylinder((0, y + 0.03, 0), r * 0.6, 0.05, color=(0.5, 0.16, 0.12, 1), segs=14)


def _boot_shape(mb, x, z, y=0.0):
    W = models.WHITE
    mb.soft_box((x, y + 0.2, z), (0.2, 0.4, 0.22), radius=0.06, color=(0.3, 0.2, 0.12, 1), uv_rect=W)
    mb.soft_box((x, y + 0.07, z + 0.12), (0.21, 0.14, 0.4), radius=0.05, color=(0.26, 0.17, 0.1, 1), uv_rect=W)


class Coated(Entity):
    """The thing Chuck and Dale see: his coat and hat with a cow's face in between, and a tail nobody's thought about."""

    def __init__(self, n, hide, boots):
        super().__init__()
        self.kind = (n, hide, boots)
        self.phase = 0.0
        self.rig = Entity(parent=self)
        h = 1.95 + FEET[n] * (n - 1) - 1.4          # the collar
        mb = MeshBuilder()
        _coat_shape(mb, h, wide=0.02)
        W = models.WHITE
        for sx in (-1, 1):                          # the sleeves, with nothing much in them
            mb.soft_box((sx * 0.5, h - 0.52, 0.06), (0.2, 0.8, 0.22), radius=0.07, color=COATC, uv_rect=W,
                        rot=(-8, 0, sx * 9))
            mb.soft_box((sx * 0.57, h - 0.95, 0.12), (0.12, 0.12, 0.13), radius=0.04, color=(0.2, 0.17, 0.15, 1), uv_rect=W)
        for sx in (-0.16, 0.16):
            if boots:
                _boot_shape(mb, sx, 0.02, -0.26)
            else:
                mb.soft_box((sx, -0.12, 0.05), (0.2, 0.26, 0.22), radius=0.06, color=(0.16, 0.13, 0.11, 1), uv_rect=W)
        mb.soft_box((0.03, h * 0.28, -0.56), (0.06, 0.5, 0.06), radius=0.028, color=(0.92, 0.9, 0.86, 1), uv_rect=W,
                    rot=(16, 0, 0))                 # the tail
        mb.sphere((0.03, h * 0.28 - 0.28, -0.64), 0.09, color=(0.16, 0.13, 0.11, 1), segs=7, rings=5, scale=(1, 1.5, 1))
        body = models.part(self.rig, mb)
        body.y = 0.3
        cow = models.CowModel(hide=hide, acc=("chuckhat",))
        cow.head.parent = self.rig
        cow.head.position = (0, h + 0.42, -0.02)
        self.head = cow.head
        destroy(cow)
        self.shadow = models.blob_shadow(self, 1.2, 1.2, 0.6)

    def pose(self, dt, x, y, z, yaw, spd):
        self.position = (x, y, z)
        self.rotation_y = yaw
        self.phase += dt * min(9.0, 2.0 + spd * 3.2)
        k = min(1.0, spd / 1.2)
        self.rig.rotation_z = math.sin(self.phase) * (1.2 + 4.0 * k)      # nobody up there is in step
        self.rig.y = abs(math.sin(self.phase)) * 0.05 * k
        self.head.rotation_z = -math.sin(self.phase - 0.7) * (1.0 + 5.0 * k)


class Inside:
    """What a cow in the coat sees of the world: the lining, a gap between two buttons, and Chuck's note."""

    def __init__(self, g):
        from .ui import CREAM, HText, txt       # noqa: F401
        self.g = g
        ui = g.ui
        self.root = Entity(parent=ui.hud, enabled=False)
        R, z = ui.R, 0.6
        gap, top = 0.15, 0.06
        wide = R + 0.1 - gap
        lin, dark = color.rgba(*LINING, 1), color.rgba(LINING[0] * 0.55, LINING[1] * 0.55, LINING[2] * 0.55, 1)
        q = lambda x, y, w, h, col, dz=0.0, **kw: Entity(parent=self.root, model="quad", position=(x, y, z + dz),
                                                        scale=(w, h), color=col, **kw)
        for s in (-1, 1):
            q(s * (gap + wide / 2), 0, wide, 1.1, lin)
            for i in range(5):              # a flannel lining
                q(s * (gap + 0.07 + i * wide / 5), 0, 0.012, 1.1, color.rgba(*PLAID, 0.5), -0.01)
            q(s * gap, 0, 0.022, 1.1, dark, -0.02)
        for i in range(7):
            y = -0.45 + i * 0.15
            for s in (-1, 1):
                q(s * (gap + wide / 2), y, wide, 0.01, color.rgba(*PLAID, 0.4), -0.01)
        q(0, 0.5 + top / 2, gap * 2.1, 1.0 - top, lin, 0.0)
        q(0, top, gap * 2.1, 0.02, dark, -0.02)
        for y in (0.13, 0.34):              # the buttons, from behind
            q(0, y, 0.05, 0.05, dark, -0.03).model = "circle"
        # the note
        self.nw = min(0.64, R - gap - 0.05)
        self.nx, self.ny = R - 0.03 - self.nw / 2, -0.045
        nw, nh = self.nw, 0.58
        q(self.nx + 0.008, self.ny - 0.01, nw, nh, color.rgba(0, 0, 0, 0.45), -0.03, rotation_z=1.2)
        q(self.nx, self.ny, nw, nh, color.rgba(0.95, 0.92, 0.8, 1), -0.04, rotation_z=1.2)
        q(self.nx, self.ny + 0.275, 0.02, 0.05, color.rgba(0.7, 0.7, 0.74, 1), -0.05)
        ink = color.rgba(0.12, 0.2, 0.5, 1)
        hand = ui.fonts.get("hand")
        t = lambda s, x, y, sc, col=ink, **kw: txt(self.root, s, x, y, sc, col, origin=(0, 0), z=z - 0.06, font=hand, **kw)
        t("DALE. DON'T FORGET", self.nx, self.ny + 0.235, 1.05)
        spots = {UP_: (0, 0.135), LEFT: (-nw / 4, -0.015), RIGHT: (nw / 4, -0.015), DOWN_: (0, -0.165)}
        self.marks, self.nums = {}, []
        for code, what in TOPICS:
            x, y = self.nx + spots[code][0], self.ny + spots[code][1]
            self.marks[code] = q(x, y - 0.008, nw / 2 - 0.02, 0.138, color.rgba(1.0, 0.8, 0.2, 0.55), -0.05, enabled=False)
            t(what, x, y + 0.036, 0.85)
            self.nums.append(t("", x, y - 0.028, 2.3))
        self.lit = 0.0
        self.code = None

    def show(self, dt, on, facts, asking):
        self.root.enabled = on
        if not on:
            return
        for n, v in zip(self.nums, facts):
            if n.text != str(v):
                n.text = str(v)
        self.lit = max(0.0, self.lit - dt)
        for code, m in self.marks.items():
            m.enabled = asking and code == self.code and self.lit > 0

    def light(self, code):
        """She's stamped for that corner of the note."""
        self.code, self.lit = code, 12.0

    def destroy(self):
        destroy(self.root)


class CoatLevel(OwnLevel):
    DATA = COAT_LEVEL
    MUSIC = "music_pasture"
    RUN_REACH = 22.0
    LINES = COAT_LINES
    BOOST = PEG
    # in the far corner of his living room; behind the house; and by the drive, half way up
    CLOVERS = [(46.0, 33.25), (52.0, 53.0), (-3.2, 52.0)]
    TALK = {
        # under the bathroom window
        "moomaw": dict(at=(66.4, 51.0, 95.0), say=[
            "He gets in that bath every evening, dear, and it's never the same bath twice.",
            ("you", "Moo. (Is it the same Chuck?)"),
            "Oh, no. There's a new one every night. He hasn't noticed. So I don't see why it shouldn't be you two."],
            more=["Ajax sang as well. Same song all his life. I must have heard forty different bulls sing it."]),
        "sirloin": dict(at=(76.8, 30.5, 320.0), say=[
            "A man, they'll tell you, is an animal on two legs with no feathers. I took them a plucked hen. 'Here's "
            "your man,' I said.",
            "So they added 'with a hat'. They were joking, I think. Dale isn't."],
            more=["I've no coat myself. I had a cup once. Then I saw a calf drink from a puddle, and I've not been so "
                  "embarrassed since."]),
    }

    def __init__(self, c, lv):
        super().__init__(c, lv)
        self.place_i = None         # where you are in the pile: 0 underneath, or None
        self.ents = []
        self.built = False
        self.gone = False

    # ---------------------------------------------------------------- the host's rules
    def host_start(self):
        ch = self.c.chuck
        ch.start_patrol(ROUND, night=False)
        ch.set_on(False)
        self.c.st.update(pile=[], ups=[0, -1], coat=0, boots=0, bath=0, song=[1, 0], song_t=SING_SECS, song_n=3,
                         quiet_t=0.0, strikes=0, left=0.0, fd=0, mi=None, mi_cd=0.0, met=0, seek=2.5, stun=None, answers=[], dale=0,
                         facts=random.sample(range(1, MOST + 1), len(TOPICS)), order=random.sample(range(len(TOPICS)), ASKED),
                         qi=0, kicks=0, wrong=0, pause=0.0, dn=[0, 0], loose=0.0, outs=[], sung=0)

    @staticmethod
    def _dressed(st):
        return bool(st["coat"]) and len(st["pile"]) >= 2

    def senses(self, players):
        st = self.c.st
        st["pile"] = [p for p in st["pile"] if p in players]
        if len(st["pile"]) < 2:
            st["pile"] = []
        dressed = self._dressed(st)
        for pid in st["pile"]:
            players[pid]["y"] = 0.0             # (up on somebody's back isn't out of his reach)
            if dressed:
                players[pid]["hid"] = OUT_OF_SIGHT

    def asked(self, pid, code, p):
        c, st = self.c, self.c.st
        pile = st["pile"]
        if code == CLIMB:
            on = self._under(pid, p, pile, c._last_players)
            if on is not None and pid not in pile and len(pile) < 4:
                if not pile:
                    pile.append(on)
                pile.append(pid)
                st["ups"] = [st["ups"][0] + 1, pid]
        elif code == OFF and pid in pile:
            del pile[pile.index(pid):]
            if len(pile) < 2:
                pile.clear()
        elif code == COAT:
            if len(pile) >= 2 and pid == pile[-1] and not st["coat"] and self._near(p, PEG, PEG_R):
                st["coat"] = 1
        elif code == BOOTS:
            if not st["boots"] and self._near(p, BOOTS_AT, 1.9):
                st["boots"] = 1
        elif code == KICK:
            if st["dale"] == 1 and pid in pile[:-1]:
                st["kicks"] = (st["kicks"] + 1) % (MOST + 1)
        elif code == SAY:
            if st["dale"] == 1 and pile and pid == pile[-1] and st["pause"] <= 0:
                self._answer(st)
        elif code > STEPPED and pile and pid == pile[0]:
            st["answers"].append(code - STEPPED)

    @staticmethod
    def _near(p, xz, r):
        return math.hypot(p["x"] - xz[0], p["z"] - xz[1]) < r

    @staticmethod
    def _under(pid, p, pile, players):
        """Whose back she'd get up on from there: the pile's, if there is one."""
        best, bd = None, CLIMB_R
        for q, o in players.items():
            if q == pid or "x" not in o or (pile and q != pile[0]):
                continue
            d = math.hypot(o["x"] - p["x"], o["z"] - p["z"])
            if d < bd:
                best, bd = q, d
        return best

    def caught(self, pid, p):
        """He's got one of you. If she was in his coat he takes it home and hangs it up, and it's all to do again."""
        c, st = self.c, self.c.st
        if pid not in st["pile"]:
            return
        others = [q for q in st["pile"] if q != pid]
        st["pile"] = []
        st.update(coat=0, boots=0, mi=None, qi=0, kicks=0, wrong=0, strikes=0)
        if st["dale"] == 1:
            st["dale"] = 0
        for q in others:
            c._catch(q)

    def _blown(self, by_dale=False):
        """Somebody's worked it out. The coat's off, and everyone who was in it is just a cow in front of Chuck."""
        c, st, ch = self.c, self.c.st, self.c.chuck
        pile = list(st["pile"])
        st.update(pile=[], coat=0, mi=None, mi_cd=20.0, qi=0, kicks=0, wrong=0, left=0.0)
        if st["dale"] == 1:
            st["dale"] = 0
        if not pile:
            return
        if by_dale:
            self._out(st, None)
            ch.hear((0.0, 0.0, GATE_Z - 6.0), 400.0, linger=6.0)
        else:
            self._stunned(pile[-1])

    def _stunned(self, pid):
        """That was a cow. It takes him a moment, and then he's after her."""
        ch = self.c.chuck
        ch.mode, ch.look_t, ch.path, ch.marker = "look", 99.0, [], "!"
        self.c.st["stun"] = [pid, STUN]

    def _reeling(self, dt, st, players):
        if not st["stun"]:
            return
        ch, (pid, t) = self.c.chuck, st["stun"]
        ch.susp.clear()
        st["stun"][1] = t = t - dt
        if t <= 0 or pid not in players or ch.mode != "look":
            st["stun"] = None
            if pid in players and ch.mode == "look":
                self._after(pid)

    def _after(self, pid):
        """Chuck's seen her, and he's coming."""
        ch = self.c.chuck
        ch.mode, ch.target, ch.lost_t, ch.repath_t, ch.marker = "chase", pid, 0.0, 0.0, "!"
        ch.susp[pid] = 1.0

    def _line(self, key):
        ch = self.c.chuck
        self.c._chuck_line(key, (ch.x, 0.0, ch.z))

    def _dale(self, i):
        st = self.c.st
        st["dn"] = [st["dn"][0] + 1, i]

    def _out(self, st, at):
        """Out of the bath, in what he stood up in. at: where he turns up (None: on his front step)."""
        if st["bath"]:
            return
        st["bath"] = 1
        ch = self.c.chuck
        ch.start_patrol(ROUND, night=False)
        x, z, yaw = at or (56.0, 28.6, 180.0)
        ch.y = HOUSE_Y
        ch.place(x, z, yaw)

    def host(self, dt, players, n, need):
        c, st = self.c, self.c.st
        play = c.phase == "play"
        if play:
            if not st["bath"]:
                self._bath(dt, st, players)
            else:
                self._up_and_about(dt, st)
            self._reeling(dt, st, players)
            self._mirror(dt, st, players)
            self._gate(dt, st, players, n)
            if self._dressed(st) and self._near(players[st["pile"][0]], (FRONT_DOOR[0], FRONT_DOOR[1] + 0.6), 2.4):
                st["fd"] = 1
        if play and st["dale"] == 2:    # (as it starts they're all still where the last level left them)
            for pid, p in players.items():
                if p["z"] > OUT_Z and pid not in st["outs"]:
                    st["outs"].append(pid)
        outn = sum(1 for pid in players if pid in st["outs"])
        dressed = self._dressed(st) and len(st["pile"]) == n
        away = dressed and not in_house(players[st["pile"][0]]["x"], players[st["pile"][0]]["z"])
        opened = st["dale"] == 2
        steps = [("Get Chuck's boots from his house, northeast: in by the back door, on the east side, and they're outside the "
                  "bathroom. Walk while he sings, and stop when he stops", bool(st["boots"]) or opened),
                 ("Get his coat and hat off the high peg: it's by the front door. One of you gets on the other's back (E)",
                  bool(st["coat"]) or opened),
                 ("Get everyone into the coat and out the front: the one underneath walks, and the one on top stamps which way",
                  away or opened),
                 ("Go and see Dale at the main gate, north: west to the drive and then up it. Nobody's ever seen Chuck hurry", st["dale"] > 0),
                 (f"Answer Dale's questions ({st['qi']}/{ASKED}): the answers are on the note in the coat. Only the top one can hear him, and only "
                  "the others can read", opened),
                 (f"Get everyone out through the main gate ({outn}/{n})", False)]
        return c._objective("Get out the main gate dressed as Chuck", steps), opened and outn == n

    # ---- in the bath: he sings, and then he listens
    def _bath(self, dt, st, players):
        c = self.c
        st["song_t"] -= dt
        house = [p for p in players.values() if in_house(p["x"], p["z"])]
        if st["song"][0]:
            if st["song_t"] <= 0:
                st["song_n"] -= 1
                if st["song_n"] <= 0:
                    st["song"] = [0, st["song"][1]]
                    st["song_t"], st["quiet_t"] = random.uniform(*QUIET), 0.0
                else:
                    self._next_line(st)
        else:
            st["quiet_t"] += dt
            # who's that? (Up on another cow's back you go where she goes, so only the one walking counts.)
            loud = any(p.get("spd", 0.0) > MOVING for pid, p in players.items()
                       if in_house(p["x"], p["z"]) and pid not in st["pile"][1:])
            if st["quiet_t"] > GRACE and loud:
                st["strikes"] += 1
                self.c._chuck_line(f"bath{min(st['strikes'], STRIKES)}", (TUB[0], 0.0, TUB[2]))
                if st["strikes"] >= STRIKES:
                    self._out(st, (BATH_DOOR[0], BATH_DOOR[1] - 0.9, 180.0))
                    near = min(house, key=lambda p: math.hypot(p["x"] - BATH_DOOR[0], p["z"] - BATH_DOOR[1]))
                    pid = next(q for q, p in players.items() if p is near)
                    if pid in st["pile"]:
                        st["pile"], st["coat"] = [], 0
                    self._stunned(pid)
                    return
                st["song_t"], st["quiet_t"] = QUIET[1], -1.2        # and he listens a bit longer
            elif st["song_t"] <= 0:
                st["song"] = [1, st["song"][1]]
                self._next_line(st)
                st["song_n"] = random.randint(3, 5)
        # he does want his coat in the end
        st["left"] = st["left"] + dt if st["coat"] and not house else 0.0
        if st["left"] > MISSED_IT:
            self._out(st, None)
            self._line("bath_out")

    @staticmethod
    def _next_line(st):
        st["sung"] += 1
        st["song"] = [1, st["sung"] % len(SONG)]
        st["song_t"] = SING_SECS

    def _up_and_about(self, dt, st):
        """Out and looking for it. Once it's back on its peg he goes back to his bath."""
        ch = self.c.chuck
        if st["coat"] or ch.mode not in ("patrol", "return"):
            st["left"] = 0.0
            return
        st["left"] += dt
        if st["left"] < 1.5:
            return
        door = (FRONT_DOOR[0], FRONT_DOOR[1] - 1.6)
        if len(ch.route) != 1:
            ch.set_route([door])
        if math.hypot(ch.x - door[0], ch.z - door[1]) < 2.0 or in_house(ch.x, ch.z):
            ch.set_on(False)
            st.update(bath=0, song=[1, 0], song_t=SING_SECS, song_n=4, strikes=0, left=0.0, fd=0)

    # ---- face to face with himself
    def _mirror(self, dt, st, players):
        c, ch, m = self.c, self.c.chuck, st["mi"]
        st["mi_cd"] = max(0.0, st["mi_cd"] - dt)
        if not self._dressed(st) or st["dale"] == 1:
            if m is not None:
                st["mi"] = None
                ch._go_home()
            st["answers"].clear()
            return
        p = players[st["pile"][0]]
        dx, dz = ch.x - p["x"], ch.z - p["z"]
        d = math.hypot(dx, dz)
        if m is None:
            st["answers"].clear()
            self._seek(dt, st, p)
            if st["met"] or st["mi_cd"] > 0 or ch.mode not in ("patrol", "return", "look", "investigate") or d > MEET_R \
                    or in_house(p["x"], p["z"]) or p["z"] > ASK_Z - 5.0 \
                    or abs(ang_diff(math.degrees(math.atan2(-dx, -dz)), ch.yaw)) > 70 \
                    or not self.g.phys.line_of_sight((ch.x, 1.65, ch.z), (p["x"], 1.6, p["z"]), (ch.col, self.g.player.col)):
                return
            st["mi"] = m = dict(s=1, t=0.0, code=0, n=0, odd=0, base=(ch.x, ch.z), yaw=0.0, re=0.0)
            self._line("mirror_go")
        m["t"] += dt
        m["re"] -= dt
        if m["s"] == 1:                         # over he comes
            m["yaw"] = math.degrees(math.atan2(dx, dz))
            if d < FACE_R + 0.5 or (d < FACE_R + 2.0 and not ch.path and m["t"] > 1.0):
                m.update(s=2, t=0.0, base=(ch.x, ch.z))
                self._line("mirror_see")
            elif m["t"] > 20.0:                 # can't get at them
                st["mi"], st["mi_cd"] = None, 8.0
                ch._go_home()
                return
            else:
                if m["re"] <= 0:
                    m["re"] = 0.5
                    ch.goto((p["x"] + dx / max(d, 0.1) * FACE_R, 0.0, p["z"] + dz / max(d, 0.1) * FACE_R), speed=RUN_UP)
                ch.mode, ch.linger, ch.notice_pid, ch.react = "investigate", 99.0, None, None
                return
        # toe to toe: he steps, and waits for his reflection
        ch.mode, ch.look_t, ch.path, ch.marker = "look", 99.0, [], "?"
        ch.susp.clear()
        r = math.radians(m["yaw"])              # (the way the pair of you are facing: at him)
        fx, fz = math.sin(r), math.cos(r)
        way = {LEFT: (-fz, fx), RIGHT: (fz, -fx), GO: (-fx, -fz), WHOA: (fx, fz)}.get(m["code"], (0.0, 0.0))
        out = 0.0
        if m["s"] == 2:                         # looking
            st["answers"].clear()
            if m["t"] > (2.2 if m["n"] == 0 and not m["odd"] else 1.3):
                m.update(s=3, t=0.0, code=random.choice([k for k in (LEFT, RIGHT, GO, WHOA) if k != m["code"]]))
        elif m["s"] == 3:                       # he's stepped
            out = min(1.0, m["t"] / 0.3)
            did = st["answers"].pop(0) if st["answers"] else None
            if did == m["code"]:
                m["n"] += 1
                if m["n"] >= MOVES:
                    st["mi"], st["met"] = None, 1
                    self._line("mirror_ok")
                    ch.marker = ""
                    ch._go_home()
                    return
                self._line(f"mirror{m['n']}")
                m.update(s=4, t=0.0)
            elif did is not None or m["t"] > (STEP_SECS_SOLO if c.solo else STEP_SECS):
                m["odd"] += 1
                if m["odd"] >= SLIPS:
                    self._line("mirror_no")
                    self._blown()
                    return
                self._line("mirror_odd")
                m.update(s=4, t=0.0)
        else:                                   # and back
            out = 1.0 - min(1.0, m["t"] / 0.3)
            if m["t"] > 0.35:
                m.update(s=2, t=0.0)
        ch.x, ch.z = m["base"][0] + way[0] * STEP * out, m["base"][1] + way[1] * STEP * out
        ch.yaw = m["yaw"] + 180.0
        ch._apply()

    def _seek(self, dt, st, p):
        """There it goes, up the drive: he's after his coat, wherever they've got to with it."""
        ch = self.c.chuck
        if not st["bath"] or st["met"] or st["mi_cd"] > 0 or ch.mode not in ("patrol", "return", "look", "investigate") \
                or in_house(p["x"], p["z"]) or p["z"] > ASK_Z - 5.0:
            return
        st["seek"] -= dt
        if st["seek"] > 0:
            return
        st["seek"] = 1.0
        ch.goto((p["x"], 0.0, p["z"]), speed=AFTER_IT)
        ch.mode, ch.linger, ch.react, ch.marker = "investigate", 2.0, None, "?"

    # ---- Dale
    def _gate(self, dt, st, players, n):
        ch = self.c.chuck
        st["pause"] = max(0.0, st["pause"] - dt)
        st["loose"] = max(0.0, st["loose"] - dt)
        pile = st["pile"]
        if st["dale"] == 2:
            return
        here = self._dressed(st) and len(pile) == n and players[pile[0]]["z"] > (LEAVE_Z if st["dale"] else ASK_Z)
        if st["dale"] == 0:
            if here:
                st.update(dale=1, qi=0, kicks=0, wrong=0, pause=2.6)
                self._dale(D_HI)
                return
            # a cow on her own at the gate is somebody's cow
            cow = any(p["z"] > 70.0 and abs(p["x"]) < 12.0 for pid, p in players.items()
                      if not (self._dressed(st) and pid in pile))
            if cow and st["loose"] <= 0:
                st["loose"] = 25.0
                self._dale(D_LOOSE)
                if st["bath"]:
                    ch.hear((0.0, 0.0, 78.0), 400.0, linger=6.0)
            return
        if not here:                            # they've wandered off, or come apart
            st["dale"] = 0
            return
        if st["pause"] <= 0 and not st.get("put"):
            st["put"] = 1
            self._dale(D_ASK + st["order"][st["qi"]])

    def _answer(self, st):
        q = st["order"][st["qi"]]
        if not st.get("put"):
            return
        st["put"] = 0
        if st["kicks"] == st["facts"][q]:
            st["qi"] += 1
            st["pause"] = 2.4
            if st["qi"] >= ASKED:
                st["dale"] = 2
                self._dale(D_OPEN)
            else:
                self._dale(D_RIGHT + q)
        else:
            st["wrong"] += 1
            if st["wrong"] >= 2:
                self._dale(D_NO)
                self._blown(by_dale=True)
                return
            self._dale(D_ODD)
            st["pause"] = 2.4
        st["kicks"] = 0

    def block(self):
        st = self.c.st
        m = st["mi"]
        q = st["order"][st["qi"]] if st["dale"] == 1 and st.get("put") else -1
        return {"pi": list(st["pile"]), "sk": list(st["ups"]), "co": st["coat"], "bo": st["boots"], "ba": st["bath"],
                "so": [st["song"][0], st["song"][1], st["sung"]], "fd": st["fd"],
                "mi": [m["s"], m["n"], round(m["yaw"] % 360, 1)] if m else [],
                "dl": [st["dale"], q, st["kicks"], st["qi"]], "dn": list(st["dn"]), "fa": list(st["facts"]),
                "bd": st["met"]}

    # ---------------------------------------------------------------- everyone: the props
    def build(self):
        from .dale import Dale, DaleTruck
        c, g, w = self.c, self.g, self.g.world
        W = models.WHITE
        self.place_i, self.pid = None, None
        w.doors["back_door"].set_open(True)
        w.doors["front_door"].set_open(False)
        # the coat, on the middle peg
        mb = MeshBuilder()
        _coat_shape(mb, 1.5)
        self.peg = Entity(position=(PEG[0], HOUSE_Y + 0.32, PEG[1]))
        models.part(self.peg, mb)
        mb = MeshBuilder()
        _hat_shape(mb, 0.0, 0.3)
        hat = models.part(self.peg, mb)
        hat.position, hat.rotation_z = (-0.13, 1.6, 0.0), 62
        mb = MeshBuilder()
        for x in (-0.14, 0.14):
            _boot_shape(mb, x, 0.0)
        self.boots = models.part(None, mb)
        self.boots.position, self.boots.rotation_y = (BOOTS_AT[0], HOUSE_Y + 0.02, BOOTS_AT[1]), 172
        # the bathroom door, shut, with the light on behind it
        self.bdoor = Entity(position=(BATH_DOOR[0] - 0.72, HOUSE_Y, BATH_DOOR[1]))
        mb = MeshBuilder()
        mb.box((1.0, 1.15, 0), (2.04, 2.3, 0.07), color=(0.93, 0.9, 0.82, 1), uv_rect=W)
        for x in (0.55, 1.45):
            for y, h in ((0.62, 0.8), (1.66, 0.94)):
                mb.box((x, y, -0.04), (0.62, h, 0.02), color=(0.84, 0.8, 0.7, 1), uv_rect=W)
        mb.sphere((1.85, 1.05, -0.09), 0.055, color=(0.75, 0.62, 0.3, 1), segs=8, rings=6)
        models.part(self.bdoor, mb)
        self.bdoor.x = 63.9
        mb = MeshBuilder()
        mb.box((64.9, HOUSE_Y + 0.016, BATH_DOOR[1] - 0.09), (1.9, 0.012, 0.1), color=(1.0, 0.86, 0.5, 1), uv_rect=W)
        self.glow = models.part(None, mb)
        self.glow.set_shader_input("u_unlit", 1.0)
        self.bcol = g.phys.add_box(63.9, 65.9, BATH_DOOR[1] - 0.12, BATH_DOOR[1] + 0.12, HOUSE_Y, HOUSE_Y + 2.3)
        self.bleaf = g.phys.add_leaf(63.9, BATH_DOOR[1], 2.02, HOUSE_Y, HOUSE_Y + 2.3)       # ...and standing open
        c.cols += [self.bcol, self.bleaf]
        c.ents += [self.peg, self.boots, self.bdoor, self.glow]
        # Dale, leaning on the wrong side of the gate, and what he came in
        self.dale = Dale(g, (DALE_AT[0], 0.0, DALE_AT[1]), DALE_AT[2])
        self.dale.model.set_tool(None)
        self.truck = DaleTruck(g, (-9.6, 0.0, 93.5), 205)
        self.truck._collide()
        self.coated = None
        self.inside = Inside(g)
        self.brim = self._brim()
        self.sleeves = self._sleeves()
        self.eye = 0.75
        self.heading = None
        self.step = None                # copying him: (which way, how far through it)
        self.was = {"sung": -1, "sing": 1, "dn": 0, "ba": 0, "fd": 0, "co": 0, "bo": 0, "dl": 0, "met": 0}
        self.quiet = 0.0
        self.hint = None
        self.built = True

    def _brim(self):
        """The edge of his hat, over your eyes."""
        root = Entity(parent=self.g.ui.hud, enabled=False)
        R = self.g.ui.R
        Entity(parent=root, model="circle", position=(0, 0.64, 0.6), scale=(R * 2.9, 0.46), color=color.rgba(0.36, 0.28, 0.13, 1))
        Entity(parent=root, model="circle", position=(0, 0.655, 0.59), scale=(R * 2.9, 0.46), color=color.rgba(0.62, 0.5, 0.26, 1))
        return root

    @staticmethod
    def _sleeves():
        """What the one on top sees of herself: two sleeves, out in front, with a hoof at the end of each."""
        root = Entity(enabled=False)
        mb = MeshBuilder()
        W = models.WHITE
        for sx in (-1, 1):
            mb.soft_box((sx * 0.46, -0.5, 0.72), (0.22, 0.2, 0.9), radius=0.08, color=COATC, uv_rect=W, rot=(0, -sx * 5, 0))
            mb.soft_box((sx * 0.415, -0.5, 1.2), (0.14, 0.13, 0.16), radius=0.04, color=(0.2, 0.17, 0.15, 1), uv_rect=W)
        mb.soft_box((0, -0.74, 0.16), (0.8, 0.16, 0.42), radius=0.07, color=COATC, uv_rect=W)
        models.part(root, mb)
        return root

    def clear(self):
        super().clear()
        if not self.built:
            return
        self.built = False
        g, w = self.g, self.g.world
        self._join(None)
        for k in ("back_door", "front_door"):
            w.doors[k].set_open(False)
        w.colliders["cattle_grid"].enabled = True
        self.dale.remove()
        self.truck.remove()
        for e in (self.coated, self.brim, self.sleeves):
            if e is not None:
                destroy(e)
        self.coated = None
        self.inside.destroy()
        self.c.chuck.model.set_outfit("day")
        self._hint(None)

    # ---------------------------------------------------------------- everyone: in the pile
    def _pile(self, gs):
        return (gs.get("pi") or []) if gs.get("lv") == self.lv else []

    def _dressed_now(self, gs):
        return bool(gs.get("co")) and len(self._pile(gs)) >= 2

    def _join(self, i):
        """You're i up in the pile now (None: out of it, on your own four feet)."""
        p = self.g.player
        was, self.place_i = self.place_i, i
        self.heading, self.step = None, None
        self.up_t = 0.0
        if i is None and was:
            r = math.radians(p.yaw)
            x, z = self.g.phys.resolve(p.x + math.cos(r) * 1.6, p.z - math.sin(r) * 1.6, 0.55, include_dynamic=False)[:2]
            p.teleport(x, HOUSE_Y if in_house(x, z) else 0.0, z, p.yaw)
            self.g.audio.play("thump", vol=0.6)
        p.stay_put = False

    def _base(self, gs):
        """(x, z, facing, speed) of the cow underneath, as this copy draws her."""
        pile = self._pile(gs)
        if not pile:
            return None
        if pile[0] == self.c.my_id():
            p = self.g.player
            return p.x, p.z, p.yaw, p.speed
        r = self.c.remotes.get(pile[0])
        return (r.x, r.z, r.yaw, r.spd) if r is not None else None

    def _lift(self, i, n, x, z):
        """How high the i-th cow's feet are in a pile of n, standing there."""
        return i * FEET.get(n, 0.75) + (HOUSE_Y if in_house(x, z, 0.1) else 0.0)

    def local(self, dt, gs):
        c, g, p = self.c, self.g, self.g.player
        if not self.built:
            return
        me, pile = c.my_id(), self._pile(gs)
        i = pile.index(me) if me in pile else None
        if self.pid != me:                      # practising alone: you're in the other cow now
            self.pid, self.place_i = me, i
            self.heading, self.step, self.up_t = None, None, 0.0
        elif i != self.place_i:
            self._join(i)
        dressed = self._dressed_now(gs)
        grid = g.world.colliders["cattle_grid"]
        grid.enabled = not (gs.get("dl") or [0])[0] == 2 and not (i == 0 and gs.get("bo"))
        if i is None:
            self._hint(None)
            return
        self.up_t += dt
        mi = gs.get("mi") or []
        if i == 0:
            if len(mi) > 2 and mi[0] >= 2:
                p.yaw += ang_diff(mi[2], p.yaw) * min(1.0, dt * 6)      # face to face: she can hear where he is
            if dressed:
                p.pitch = max(16.0, min(58.0, p.pitch))
            p.crouch_toggle = False
            p.galloping = False
            way = self.stick_push()
            if way and self._copying(gs) and g.controls_enabled():
                self._copy(way)
            self._step_along(dt)
            self._hint("[Space] kick    [E] get out" if dressed else "[E] shake her off")
            return
        b = self._base(gs)
        if b is None:
            return
        x, z, yaw, _ = b
        if c.solo and c.core.other and len(mi) > 2 and mi[0] >= 2:
            c.core.other["yaw"] = mi[2]             # (alone, there's nobody underneath to turn round for you)
        if self.heading is not None:
            p.yaw += ang_diff(yaw, self.heading)
        self.heading = yaw
        top = i == len(pile) - 1
        y = self._lift(i, len(pile), x, z)
        if top:
            want = min(EYE_OUT, HEAD_IN - i * FEET.get(len(pile), 0.75)) if in_house(x, z, 1.2) else EYE_OUT
        else:
            want = 0.5
        self.eye += (want - self.eye) * min(1.0, dt * 6)
        p.x, p.y, p.z, p.y_vel, p.speed = x, y, z, 0.0, 0.0
        p.vx = p.vz = 0.0
        p.eye = p.cam_y = self.eye
        p.col.x, p.col.z = x, z
        p.crouch_toggle = False
        p._apply()
        if top:
            self._hint("[E] get down")
            if g.controls_enabled():
                self.stick_calls()
        else:
            self._hint("[Space] kick    [E] get down")

    def _step_along(self, dt):
        """The one underneath, copying him: a step out and back again."""
        if self.step is None:
            return
        p = self.g.player
        code, t, x0, z0 = self.step
        t += dt / 0.7
        r = math.radians(p.yaw)
        fx, fz = math.sin(r), math.cos(r)
        wx, wz = {LEFT: (-fz, fx), RIGHT: (fz, -fx), GO: (fx, fz), WHOA: (-fx, -fz)}[code]
        k = math.sin(min(1.0, t) * math.pi) * STEP * 0.8
        p.x, p.z = x0 + wx * k, z0 + wz * k
        p.col.x, p.col.z = p.x, p.z
        p._apply()
        self.step = (code, t, x0, z0) if t < 1.0 else None

    def _copying(self, gs):
        mi = gs.get("mi") or []
        return bool(mi) and mi[0] >= 2

    def holding(self, gs):
        if self.place_i is None:
            return False
        return self.place_i > 0 or self._copying(gs) or (gs.get("dl") or [0])[0] == 1

    def slow(self, gs):
        return self.place_i == 0

    def busy(self, pid, gs):
        return pid in self._pile(gs)

    def place_others(self, dt, gs):
        if not self.built:
            return
        c, g = self.c, self.g
        pile = self._pile(gs)
        me = c.my_id()
        b = self._base(gs)
        dressed = self._dressed_now(gs)
        n = len(pile)
        for i, pid in enumerate(pile):
            r = c.remotes.get(pid)
            if r is None or b is None:
                continue
            if i > 0:
                x, z, yaw, spd = b
                r.x, r.y, r.z = x, self._lift(i, n, x, z), z
                yaw += max(-50.0, min(50.0, ang_diff(r.yaw, yaw)))
                r.model.setPos(r.x, r.y, r.z)
                r.model.setH(-yaw)
            if dressed:
                r.model.enabled = False
        if c.solo and c.core.other and b is not None and (1 - me) in pile[1:]:
            c.core.other.update(x=b[0], y=self._lift(1, n, b[0], b[1]), z=b[1], spd=0.0)
        self._draw_coated(dt, gs, b, dressed and (me not in pile or g.cam_free))

    def _draw_coated(self, dt, gs, b, on):
        if not on or b is None:
            if self.coated is not None:
                self.coated.enabled = False
            return
        from .net import REMOTE_HIDES
        pile = self._pile(gs)
        kind = (len(pile), REMOTE_HIDES[pile[-1] % len(REMOTE_HIDES)], int(bool(gs.get("bo"))))
        if self.coated is None or self.coated.kind != kind:
            if self.coated is not None:
                destroy(self.coated)
            self.coated = Coated(*kind)
        self.coated.enabled = True
        self.coated.pose(dt, b[0], HOUSE_Y if in_house(b[0], b[1], 0.1) else 0.0, b[1], b[2], b[3])

    # ---------------------------------------------------------------- everyone: keys and words
    def _players_now(self):
        """Every cow, as this copy knows them: {number: {"x", "z"}}."""
        c, p = self.c, self.g.player
        out = {pid: st for pid, st in c.core.peers().items() if "x" in st}
        out[c.my_id()] = {"x": p.x, "z": p.z}
        return out

    def action(self, gs):
        if not self.built or gs.get("ph") != "play" or self.place_i is not None:
            return None
        p = self.g.player
        at = {"x": p.x, "z": p.z}
        if not gs.get("bo") and self._near(at, BOOTS_AT, 1.9):
            return BOOTS, "[E] Take his boots"
        if gs.get("co") or self._near(at, PEG, 6.0):
            # (looking straight at something on the ground, you mean that: she puts it down right by her, for you to take)
            t = self.c.target
            if (t is None or not t.key.startswith(("put_", "coopitem_"))) and \
                    self._under(self.c.my_id(), at, self._pile(gs), self._players_now()) is not None:
                return CLIMB, "[E] Climb on her back"
        return None

    def key(self, key, gs):
        i = self.place_i
        if i is None or gs.get("ph") != "play" or not self.built:
            return False
        top = i == len(self._pile(gs)) - 1
        dl = gs.get("dl") or [0, -1, 0, 0]
        if key == "e":
            if top and not gs.get("co") and self._near({"x": self.g.player.x, "z": self.g.player.z}, PEG, PEG_R):
                self.ask(COAT)
            elif top and dl[0] == 1:
                if dl[1] >= 0:
                    self.ask(SAY)
            else:
                self.ask(OFF)
            return True
        if key == "space":
            if dl[0] == 1 and not top:
                self.ask(KICK)
                self.g.audio.play("thump", vol=0.7, pitch=1.3)
            return True
        if key in CALL_KEYS:
            if top:
                self.call(CALL_KEYS[key])
                return True
            if i == 0 and self._copying(gs):
                self._copy(CALL_KEYS[key])
                return True
        return key in ("c", "q", "r")

    def _copy(self, code):
        if self.step is None:
            p = self.g.player
            self.step = (code, 0.0, p.x, p.z)
            self.ask(STEPPED + code)

    def word(self, code):
        if (self.c.gs.get("dl") or [0])[0] == 1:
            return {UP_: "TOP", DOWN_: "BOTTOM"}.get(code) or super().word(code)
        if self._copying(self.c.gs):
            return {GO: "FORWARD", WHOA: "BACK"}.get(code) or super().word(code)
        return super().word(code)

    def word_at(self, side):
        # on the lining over the gap: the note's on the right, and she might be pointing at it
        return (-0.2 + side * 0.22, 0.23) if self.inside.root.enabled else super().word_at(side)

    def call(self, code):
        super().call(code)
        if self.c.solo:
            self.inside.light(code)         # practising alone, it's you she's telling

    def felt(self, code):
        self.inside.light(code)

    def cue(self, gs):
        if gs.get("ph") != "play" or not self.built:
            return None
        g, p, i = self.g, self.g.player, self.place_i
        if self._listening(gs) and in_house(p.x, p.z):
            return "He's stopped singing. Don't move."
        pile = self._pile(gs)
        dl = gs.get("dl") or [0, -1, 0, 0]
        mi = gs.get("mi") or []
        if i is None:
            if not gs.get("co") and self._near({"x": p.x, "z": p.z}, PEG, 3.0):
                return "His coat's up there. You'd have to be twice as tall."
            if gs.get("co") and pile:
                return "There's room for one more in there."
            return None
        top = i == len(pile) - 1
        if not self._dressed_now(gs):
            if top and self._near({"x": p.x, "z": p.z}, PEG, PEG_R):
                return "His coat and his good hat (E)."
            return "She has to be right under the peg." if top else "You're the legs. Get her under the peg by the door."
        if dl[0] == 1:
            if top:
                if dl[1] < 0:
                    return None
                where = {UP_: "the top", LEFT: "the left", RIGHT: "the right", DOWN_: "the bottom"}[TOPICS[dl[1]][0]]
                return f"She's kicked {dl[2]}. Say it (E), or wait for more." if dl[2] else \
                    f"It's at {where} of Chuck's note. Stamp that way (WASD), so she knows which to read."
            return f"You can't hear him in here. Kick out the number (Space): {dl[2]}"
        if self._copying(gs):
            return "He thinks you're a mirror. When he steps, stamp the same side." if top else \
                "Stand still. When she stamps, step that way (WASD)."
        if mi:
            return "Here comes Chuck. Stand up straight." if top else None
        if not gs.get("bo") and p.z > 76.0 and i == 0:
            return "It's the cattle grid. You'd need his boots."
        if self.up_t < 9.0:
            return ("Straight on, and don't wave." if dl[0] == 2 else
                    "You're Chuck. Stamp for her with WASD: left, right, go, whoa.") if top else \
                "You're the legs. She'll stamp: left, right, go, whoa."
        return None

    def _listening(self, gs):
        so = gs.get("so") or [1, 0, 0]
        return not gs.get("ba") and not so[0]

    def spots(self, gs):
        sg = gs.get("sg", 0)
        if sg == 0:
            boots = (BOOTS_AT[0], HOUSE_Y, BOOTS_AT[1] - 0.5, 0.8, "His boots")
            p = self.g.player
            return [boots] if in_house(p.x, p.z) else [(BACK_DOOR[0] + 1.6, 0, BACK_DOOR[1], 1.1, "His back door"), boots]
        if sg == 1:
            return [(PEG[0] - 1.1, HOUSE_Y, PEG[1], 1.0, "One on the other, here")]
        if sg == 2:
            return [(FRONT_DOOR[0], HOUSE_Y, FRONT_DOOR[1] + 1.0, 1.0, "Out of the front door")]
        if sg == 3:
            return [(0.0, 0, 78.0, 1.5, "The main gate")]
        return [(0.0, 0, GATE_Z, 1.5, "Dale")] if sg == 4 else [(0.0, 0, GATE_Z + 3.0, 1.6, "Out")]

    def dress_for_the_road(self, cow, i):
        if i == 0:                      # it's a very good hat
            cow.acc.add("chuckhat")
            cow.build()

    def past_exit(self, x, z):
        return self.place_i in (None, 0) and z > OUT_Z + 1.5

    # ---------------------------------------------------------------- everyone: draw what the host says
    def show(self, dt, gs):
        if not self.built:
            return
        c, g, w, p = self.c, self.g, self.g.world, self.g.player
        was = self.was
        pile, i = self._pile(gs), self.place_i
        dressed = self._dressed_now(gs)
        top = i is not None and i == len(pile) - 1
        co, bo, ba = int(bool(gs.get("co"))), int(bool(gs.get("bo"))), int(bool(gs.get("ba")))
        self.peg.enabled = not co
        self.boots.enabled = not bo
        if co and not was["co"]:
            g.audio.play("thump", vol=0.5, pitch=1.6)
            g.ui.toast("His coat, and his good hat. It's a very good hat.")
        elif was["co"] and not co:
            g.ui.toast("He's taken his coat home and hung it back up.")
        if bo and not was["bo"]:
            g.ui.toast("His boots. Whoever's underneath can wear them.")
        # the song, through the door
        so = gs.get("so") or [1, 0, 0]
        d = math.hypot(p.x - TUB[0], p.z - TUB[2])
        if not ba:
            if so[0] and so[2] != was["sung"]:
                was["sung"] = so[2]
                g.audio.play(f"bath_song_{so[1] % len(SONG)}", vol=0.95, pos=TUB, rng=42, group="voice")
                if d < 24 and gs.get("ph") == "play":
                    g.ui.bark_line(f"~ {SONG[so[1] % len(SONG)]} ~", dur=SING_SECS - 0.25)
            if not so[0] and was["sing"]:
                self.quiet = 0.0
                if in_house(p.x, p.z, 2.0):
                    g.audio.play("question", vol=0.35)
            was["sing"] = so[0]
        # out of the bath: the door, and what he's wearing
        self.bdoor.rotation_y += ((BATH_OPEN if ba else 0.0) - self.bdoor.rotation_y) * min(1.0, dt * 5)
        self.bcol.enabled = not ba
        self.bleaf.turn(self.bdoor.rotation_y)
        self.glow.enabled = not ba
        c.chuck.model.set_outfit("underwear" if ba else "day")
        fd = int(bool(gs.get("fd") or ba))
        if fd != was["fd"]:
            w.doors["front_door"].set_open(bool(fd))
            g.audio.play("door_creak", vol=0.6, pos=(FRONT_DOOR[0], 1.2, FRONT_DOOR[1]), rng=30)
        # Dale
        self.dale.update(dt)
        self.dale.pose = "idle"
        dn = gs.get("dn") or [0, 0]
        if dn[0] != was["dn"] and 0 <= dn[1] < len(DALE_SAYS):
            line = DALE_SAYS[dn[1]]
            if dressed and i is not None and not top and dn[1] != D_NO:
                line = MUFFLED                  # it's a thick coat
            if not D_ASK <= dn[1] < D_RIGHT or not top:         # (the one on top has the question in front of her)
                self.dale.say(line)
            else:
                g.audio.play(f"farmer_question_{random.randrange(2)}", vol=1.0, pitch=0.8, pos=(self.dale.x, 1.7, self.dale.z),
                             rng=60, group="voice")
        dl = gs.get("dl") or [0, -1, 0, 0]
        if dl[0] == 2 and was["dl"] != 2:
            for k in ("main_left", "main_right"):
                w.doors[k].set_open(True)
            w.chain.enabled = False
            g.audio.play("chain", vol=0.8, pos=(0.0, 1.5, GATE_Z), rng=60)
        if top and dl[0] == 1 and dl[1] >= 0:       # his question stays up till it's answered
            g.ui.bark_line(DALE_SAYS[D_ASK + dl[1]], "Dale", dur=0.5)
        if gs.get("bd") and not was["met"]:
            g.ui.toast("He's met himself, and he was very polite about it.")
        self.was = {**was, "dn": dn[0], "ba": ba, "fd": fd, "co": co, "bo": bo, "dl": dl[0], "met": int(bool(gs.get("bd")))}
        # what being in the coat looks like
        mine = dressed and i is not None and not g.cam_free
        self.inside.show(dt, mine and not top, gs.get("fa") or [], dl[0] == 1)
        self.brim.enabled = mine and top
        self.sleeves.enabled = mine and top
        if mine and top:
            b = self._base(gs)
            if b is not None:
                e = camera.world_position
                self.sleeves.position = (e.x, e.y, e.z)
                self.sleeves.rotation_y = b[2]
        self.hear_calls(dt, i is not None and not top, gs)
