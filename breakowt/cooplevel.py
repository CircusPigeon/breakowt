"""A co-op level with a file of its own: coophay.py (The Hay Run) and coopcoat.py (Tall, Dark and Bovine).

coop.Coop runs the game (the network, the phases, Chuck, the words on the screen) and asks the level for the rest, at
the methods below. The host's copy decides everything: `host` and `asked` change the shared state (c.st), `block` says
what of it everyone is sent, and `show` draws it, on the host's machine too. The first four levels are older and live
in coop.py itself.
"""
from __future__ import annotations

import math

from ursina import camera, color

# ---- calling to each other without a voice: a stamp of the hoof, felt through whatever's between you
LEFT, RIGHT, GO, WHOA = 1, 2, 3, 4
CALL_WORDS = {LEFT: "LEFT", RIGHT: "RIGHT", GO: "GO", WHOA: "WHOA"}
CALL_KEYS = {"a": LEFT, "left arrow": LEFT, "d": RIGHT, "right arrow": RIGHT, "w": GO, "up arrow": GO, "s": WHOA,
             "down arrow": WHOA}
CALL_SECS = 1.3

BY_OAK = (-47.6, -36.6, 300.0)      # Moocrates, by the Old Oak in the pasture: the same on every level
OUT_OF_SIGHT = 2            # p["hid"]: he couldn't see her if he was standing next to her (1: not from any way off)


class CallSign:
    """The last call you felt, big, on the side it came from; and small, the one you just made."""

    def __init__(self, g):
        from .ui import txt
        self.g = g
        self.big = txt(g.ui.hud, "", 0, 0.16, 3.0, origin=(0, 0), font=g.ui.fonts.get("title"), heading=True)
        self.t = 0.0
        self.mine = False

    def show(self, word, x, y, mine=False):
        self.big.text = word
        self.big.x, self.big.y = x, y
        self.big.scale = 1.4 if mine else 3.0
        self.t, self.mine = CALL_SECS * (0.5 if mine else 1.0), mine

    def update(self, dt):
        self.t = max(0.0, self.t - dt)
        a = min(1.0, self.t / 0.35)
        self.big.enabled = a > 0.01
        self.big.color = color.rgba(0.98, 0.8, 0.28, a * (0.55 if self.mine else 1.0))

    def destroy(self):
        from ursina import destroy
        destroy(self.big)


class OwnLevel:
    DATA: dict = {}             # its entry in coop.LEVELS
    MUSIC = "music_pasture"
    RUN_REACH = 22.0            # how far a running cow's bell carries at its loudest (coop.RUN_REACH)
    CLOVERS: list = []          # coop.COOP_CLOVERS
    TALK: dict = {}             # coop.COOP_TALK
    # the herd's scenery: "graze" in the pasture, "stalls" for the night, or None. "whole": they're the level's own
    # (coopherd.py: herd_spots, herd_draw)
    HERD = "graze"
    LINES: dict = {}            # Chuck's lines on it (coop.CHUCK_LINES)
    AGAIN = 0.0                 # it ends with a scene of its own (finale) this many seconds long, and then it starts over
    ROPE = False                # caught, you're walked home on a rope (st["rope"] is who), not put back at the start
    BOOST = None                # where a leg up is given (coop.BOOST_SPOTS)

    def __init__(self, c, lv):
        self.c, self.g, self.lv = c, c.g, lv
        self.call_n, self.last_call = 0, None       # the last call this cow made, and when each other cow's came
        self.heard: dict = {}
        self.sign = None
        self.stick = 0                              # which way the controller's stick is pushed, as a call
        self.hint = None                            # the keys in the corner, while they're not the usual ones

    # ---------------------------------------------------------------- the host's rules
    def host_start(self):
        """The level's starting (or starting over): its own state into c.st, and Chuck on his round."""

    def senses(self, players):
        """Before Chuck looks round: what he can't make out (p["hid"]), or takes to be somewhere else."""

    def host(self, dt, players, n, need):
        """The rules, every frame. Returns (the objective rows, whether the level's done)."""
        return [], False

    def asked(self, pid, code, p):
        """Cow pid pressed E (or Space) on something the host decides: the code from `action` or `ask`."""

    def butted(self, pid, x, z, yaw, charge):
        """Host: she's butted whatever's in front of her. True if it was something of the level's."""
        return False

    def noise(self, x, z, kind):
        """Host: a bang there (netproto.NOISE_KINDS)."""

    def block(self):
        """What everyone's sent, on top of what every level sends."""
        return {}

    def caught(self, pid, p):
        """Chuck's got her."""

    # ---------------------------------------------------------------- everyone
    def build(self):
        """The props. Into c.ents, c.cols and c.floors, which are cleared away with the level."""

    def clear(self):
        """Put right anything `build` or `show` did to the farm itself."""
        if self.sign is not None:
            self.sign.destroy()
            self.sign = None
        self.heard = {}

    def local(self, dt, gs):
        """Your own cow, before the others are told where she is."""

    def send(self):
        """More for the others to know about your cow (netproto.STATE_KEYS)."""
        return {"cl": [self.call_n, self.last_call or 0]} if self.call_n else {}

    def place_others(self, dt, gs):
        """The other cows, once they've glided to where they say they are."""

    def show(self, dt, gs):
        """Draw what the host says."""

    def action(self, gs):
        """What E would do just now with something the host decides: (code, the prompt), or None."""
        return None

    def key(self, key, gs):
        """A key before co-op's own keys get it. True: it's been used."""
        return False

    def cue(self, gs):
        """The line under the crosshair, or None."""
        return None

    def stands(self):
        """The places a cow has to stand and what each is doing meanwhile (Coop._stand_specs says how)."""
        return []

    def holding(self, gs):
        """Whether something's carrying you: the walking keys don't walk."""
        return False

    def slow(self, gs):
        """Whether you've a load on that slows you down."""
        return False

    def carries(self, pid, gs):
        """Whether she's got something of the level's that she could put down (G)."""
        return False

    def put_down(self, pid, x, z):
        """Host: she's put it down there."""

    def busy(self, pid, gs):
        """Practising alone: whether that cow is in the middle of something and can't come along behind you."""
        return False

    def spots(self, gs):
        return []

    def past_exit(self, x, z):
        return False

    def way_out(self):
        """The middle of the way out, and which way is away from the farm: (x, z, dx, dz)."""
        return 0.0, 89.5, 0.0, 1.0

    def swapped(self, other):
        """Practising alone, you've just gone into the other cow. other: what's known of the one you left."""

    def finale(self, gs):
        """How it ends, if it has AGAIN: played on every machine from the same moment (Game.runner)."""
        yield None

    def dress_for_the_road(self, cow, i):
        """Anything the i'th cow is wearing as they gallop off."""

    def hint_lines(self, gs):
        return None

    def solo_after(self, gs):
        """Practising alone: the other cow goes where the rules send her."""

    # ---------------------------------------------------------------- for them all
    def _hint(self, text):
        """The keys in the bottom corner, while you've something else to press them for (None: the usual ones)."""
        if text and self.c.solo:
            text = "[X] swap cows    " + text
        if text == self.hint:
            return
        self.hint = text
        from . import coop
        self.g.ui.set_keys_hint(text or (coop.SOLO_HINT if self.c.solo else coop.COOP_HINT))

    def _carry_hint(self, gs):
        """The usual keys, and G while she's carrying something."""
        from . import coop
        usual = coop.SOLO_HINT if self.c.solo else coop.COOP_HINT
        self.g.ui.set_keys_hint(coop.CARRY_HINT + usual if self.carries(self.c.my_id(), gs) else usual)

    def ask(self, code):
        """Ask the host to do something: the same way E asks for a bale (coop.Coop.bq)."""
        c, p = self.c, self.g.player
        c.bq_n += 1
        c.bq = [c.bq_n, c.my_id(), round(p.x, 2), round(p.z, 2), float(code)]

    def word(self, code):
        """What a stamp means just now."""
        return CALL_WORDS[code]

    def word_at(self, side):
        """Where on the screen you feel one from that side (-1 left, 1 right, 0 either)."""
        return side * 0.52, 0.12 if side else -0.09

    def call(self, code):
        """Stamp: left, right, go or whoa."""
        self.call_n += 1
        self.last_call = code
        side = {LEFT: -1, RIGHT: 1}.get(code, 0)
        self._sign().show(self.word(code), side * 0.24, -0.12, mine=True)
        self.g.audio.play("thump", vol=0.35, pitch=1.5)

    def _sign(self):
        if self.sign is None:
            self.sign = CallSign(self.g)
        return self.sign

    def stick_push(self):
        """The way the left stick's just been pushed, as a call: once for each push, and otherwise 0."""
        x, y = self.g.pad.move
        way = 0
        if max(abs(x), abs(y)) > 0.6:
            way = (RIGHT if x > 0 else LEFT) if abs(x) > abs(y) else (GO if y > 0 else WHOA)
        new = way if way != self.stick else 0
        self.stick = way
        return new

    def stick_calls(self):
        """The left stick calls too."""
        way = self.stick_push()
        if way:
            self.call(way)

    def hear_calls(self, dt, ears, gs):
        """Everyone else's calls. ears: whether you're somewhere you'd feel them."""
        c, g = self.c, self.g
        for pid, st in c.core.peers().items():
            cl = st.get("cl")
            if not cl:
                self.heard.setdefault(pid, 0)       # she hasn't stamped yet, so her first one's news
                continue
            was = self.heard.get(pid)
            self.heard[pid] = cl[0]
            if was is None or cl[0] == was or not ears or cl[1] not in CALL_WORDS:
                continue
            side = {LEFT: -1, RIGHT: 1}.get(cl[1], 0)
            self._sign().show(self.word(cl[1]), *self.word_at(side))
            r = math.radians(camera.world_rotation_y)
            at = camera.world_position
            g.audio.play("thump", vol=0.9, pitch=1.15 if side else 0.9, rng=14,
                         pos=(at.x + math.cos(r) * 1.6 * side, at.y + 0.8, at.z - math.sin(r) * 1.6 * side))
            self.felt(cl[1])
        if self.sign is not None:
            self.sign.update(dt)

    def felt(self, code):
        """Another cow's call has just reached you."""
