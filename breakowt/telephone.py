"""Saturday: getting the plan to the herd through cows who each pass it on wrong.

Nobody in the herd takes a message from Sunday's barbecue except Hermes, and they'll only believe Zeno. In between,
you pick who tells whom. Every one of them has a way with the truth:

    Hermes      lies: whatever goes in comes out backwards
    Cassandra   says it exactly, and whoever hears it believes the opposite
    Sisyphus    gets to the end, finds herself back at the beginning, and says it all twice
    Narcissus   puts herself in it
    Zeno        only ever gets halfway

So a liar and a cow nobody believes cancel out, and so do a cow who can't stop and a cow who can't finish. The rules
are the plain functions at the top (tools/test_telephone.py walks every route); the class is the pasture's end of it.
"""
from __future__ import annotations

import math
import random

from .world import PASTURE

PLAN = ("Sunday, at dawn.", "Wait for the rooster.", "Then follow the tractor.", "Don't tell Chuck.")
LIES = ("Not on Sunday. Never at dawn.", "Don't wait for the rooster.", "Don't follow the tractor, whatever you do.",
        "Go and tell Chuck.")
FIRST, LAST = "Hermes", "Zeno"
MIDDLE = ("Cassandra", "Sisyphus", "Narcissus")

# where each of them stands: (x, z, yaw)
SPOTS = {
    "Hermes": (-33.0, -24.5, 160), "Cassandra": (-41.5, -30.5, 110), "Sisyphus": (-35.9, -48.0, 90),
    "Narcissus": (-44.5, -51.3, 180), "Zeno": (-27.0, -41.0, 270),
}
WHERE = {"Hermes": "by the trough", "Cassandra": "near the oak", "Sisyphus": "at the salt lick",
         "Narcissus": "at the pond", "Zeno": "lying halfway to the gate"}


# ----------------------------------------------------------------------
# the rules
# ----------------------------------------------------------------------
def fresh():
    return {"lie": False, "me": False, "twice": False}


def pass_on(msg, who):
    """What the next cow ends up believing, once `who` has told her."""
    m = dict(msg)
    if who in ("Hermes", "Cassandra"):
        m["lie"] = not m["lie"]
    elif who == "Sisyphus":
        m["twice"] = True
    elif who == "Narcissus":
        m["me"] = True
    return m


def recite(msg, half=False):
    parts = list(LIES if msg["lie"] else PLAN)
    if msg["me"]:
        parts[2] = parts[2].replace("the tractor", "me")
    return " ".join(parts[:2] if half else parts)


def told(msg):
    """What the herd hears: Zeno stops halfway through whatever Zeno was given."""
    return recite(msg, half=not msg["twice"])


def outcome(msg):
    """What the herd does about it: 'right', or which way it goes wrong."""
    if not msg["twice"]:
        return "fence" if msg["lie"] else "wait"
    if msg["lie"]:
        return "chuck"
    return "me" if msg["me"] else "right"


def run(route):
    """The message Zeno holds after it's gone from Hermes through `route` (the cows in between)."""
    m = pass_on(fresh(), FIRST)
    for who in route:
        m = pass_on(m, who)
    return m


# ----------------------------------------------------------------------
# what they say
# ----------------------------------------------------------------------
# before the message has got to them: twice each, then they're just cows again
IDLE = {
    "Cassandra": ["Moo. (Hermes lies about everything. I've told the whole herd. Now they all trust Hermes. That's how "
                  "it goes: whatever I say, they believe the opposite.)",
                  "Moo. (You believe me, don't you? No. You don't.)"],
    "Sisyphus": ["Moo. (Nearly finished this salt lick. Things don't end for me. I can't even tell a story once: I get "
                 "to the end and I'm back at the beginning.)",
                 "Moo. (Nearly finished this salt lick.)"],
    "Narcissus": ["Moo. (A message? For everyone? I'll put myself in it. They'll want to see a face they like.)",
                  "Moo. (You're in my light. Actually, stay there. It's a flattering shadow.)"],
    "Zeno": ["Moo. (I'd get up, but first I'd have to get halfway up. I've never got past the first half of anything. "
             "Not a field, not a sentence, not)",
             "Moo. (You're waiting for the second half. There isn't)"],
}
HOLDING = {
    "Cassandra": "I'll say that word for word, and they'll believe the opposite. They always do.",
    "Sisyphus": "I'll tell it to the end. Then I'll be back at the beginning, so I'll tell it again.",
    "Narcissus": "It's good. It's missing something. It's missing me.",
    "Zeno": "I'll tell the herd. I'll get as far as halfway.",
}
# the rest of the herd, if you try telling them yourself
NO_THANKS = [
    "Moo. (You're Sunday's barbecue, aren't you? Then you'd say anything. I would.)",
    "Moo. (Go somewhere? If Zeno says so. Zeno's never said so.)",
    "Moo. (A plan. From the one cow who needs one. I'll wait to hear it from somebody with nothing to gain.)",
]
# once they've been told: one each
RALLY_LINES = [
    "Moo! (Sunday at dawn? I'll be up. I haven't slept since the truck.)",
    "Moo. (Count me in. What are we doing? Doesn't matter. Anything is better than being an ingredient.)",
    "Moo! (The road! My whole family went down that road. In a truck. Facing backwards. I'll face forwards.)",
    "Moo. (Archimoodes once told me my circles were 'nearly round'. Best thing anyone's ever said to me. I'm "
    "coming.)",
    "Moo! (Tell Moogenes I'll follow him. Not too close. He swings his head about when he's being profound.)",
    "Moo. (I've told the others. Quietly. Not Echo. Echo has never had a thought she didn't hear first.)",
    "Moo! (The road. The actual road. Okay. Okay okay okay.)",
    "Moo. (Funny. Last week I'd have said the truck was just how things are.)",
    "Moo. (Dale can eat his own potato salad. Raisins and all.)",
]

CROWD = ("Echo", "Plato", "Achilles", "Homer", "Hera")


class Telephone:
    """The five of them in the pasture, and who's got the message. Progress lives in story.flags["phone"]."""

    def __init__(self, story, refresh):
        self.seats = {}             # where the philosophers were, till the screen's black and they can go back
        self.s = story
        self.g = story.g
        self.refresh = refresh          # redraws the objective and the map marks
        self.herd = {h.name: h for h in self.g.herd}
        self.walk = None                # (who's walking, who to, seconds left)
        st = story.flags.get("phone")
        if not st:
            st = {"at": FIRST, "msg": fresh(), "told": [], "met": {}, "tries": 0, "said": 0, "rallied": []}
            story.flags["phone"] = st
        self.st = st
        if not self.done:
            for name in SPOTS:
                self._stand(name)

    @property
    def done(self):
        return bool(self.s.done("herd_told"))

    @property
    def at(self):
        return self.st["at"]

    def holder_spot(self):
        x, z, _ = SPOTS[self.at]
        return (x, z, self.at)

    def _stand(self, name):
        x, z, yaw = SPOTS[name]
        # nobody else on the spot
        for h in self.g.herd:
            if h.name not in SPOTS and math.hypot(h.x - x, h.z - z) < 3.0:
                self._elsewhere(h)
        self._put(self.herd[name], x, z, yaw, lie=name == LAST)

    def _put(self, h, x, z, yaw, lie=False):
        h.x, h.z, h.yaw = x, z, yaw
        h.path, h.state, h.free, h.lie = [], "graze", True, lie
        h.cur_speed = 0.0
        h.model.lying_target = 1.0 if lie else 0.0
        h._apply()

    def _elsewhere(self, h):
        x0, x1, z0, z1 = PASTURE
        for _ in range(40):
            x, z = random.uniform(x0 + 4, x1 - 8), random.uniform(z0 + 4, z1 - 18)
            t = (x, z) if not self.g.phys.blocked_at(x, z, 1.2) and all(
                math.hypot(x - sx, z - sz) > 5 for sx, sz, _ in SPOTS.values()) else None
            if t:
                h.x, h.z, h.path, h.state = x, z, [], "graze"
                h._apply()
                return

    def release(self):
        """They're ordinary cows again."""
        self.walk = None
        for h in self.g.herd:
            if h.free:
                h.free, h.lie, h.path, h.state = False, False, [], "graze"
                h.timer = random.uniform(3, 12)
                h.model.lying_target = 0.0

    # ------------------------------------------------------------------
    def update(self, dt):
        if self.done or self.g.cutscene:
            return
        if self.walk:
            who, to, left = self.walk
            a, b = self.herd[who], self.herd[to]
            left -= dt
            self.walk = (who, to, left)
            if math.hypot(a.x - b.x, a.z - b.z) < 3.2 or left <= 0:
                self.walk = None
                a.bubble("Moo moo moo.")
                b.bubble("Moo?" if to != LAST else "Moo.")
                self.g.audio.play(a.voice, vol=0.9, pitch=a.pitch, pos=(a.x, 1.4, a.z), rng=45, group="voice")
                a.goto((SPOTS[who][0], 0, SPOTS[who][1]), 2.4)
                a.state = "walk"
                self.refresh()
        for name, (x, z, yaw) in SPOTS.items():
            h = self.herd[name]
            if h.path or (self.walk and self.walk[0] == name):
                continue
            if math.hypot(h.x - x, h.z - z) > 0.9:      # shoved off her spot (by you, by another cow): back to it
                h.goto((x, 0, z), 1.6)
                h.state = "walk"
            elif math.hypot(self.g.player.x - h.x, self.g.player.z - h.z) > 6:
                h.yaw += (((yaw - h.yaw + 180) % 360) - 180) * min(1, dt * 2)

    def _send(self, who, to):
        st = self.st
        st["msg"] = pass_on(st["msg"], who)
        st["told"] = st["told"] + [who]
        st["at"] = to
        a, b = self.herd[who], self.herd[to]
        a.lie, a.model.lying_target = False, 0.0
        a.goto((b.x, 0, b.z), 3.4)
        a.state = "walk"
        self.walk = (who, to, math.hypot(a.x - b.x, a.z - b.z) / 3.4 + 4.0)
        self.s.save_progress()

    def _again(self):
        self.st.update(at=FIRST, msg=fresh(), told=[])
        self.walk = None
        self.s.save_progress()
        self.refresh()

    # ------------------------------------------------------------------
    def talk(self, cow):
        """The herd_talk hook. True if there was something to say about this."""
        g, st = self.g, self.st
        name = cow.name
        g.ui.popup_t = min(g.ui.popup_t, 0.01)      # "back to Hermes" has done its job (it sat over the choices)
        if self.done:
            said = st["said"]
            if cow.idx in st["rallied"] or said >= len(RALLY_LINES):
                return False
            st["rallied"] = st["rallied"] + [cow.idx]
            st["said"] = said + 1
            yield from g.talk([(cow, RALLY_LINES[said])])
            return True
        if name not in SPOTS:
            return (yield from self._outsider(cow))
        if self.walk and name in self.walk[:2]:
            yield from g.talk([(cow, "Moo. (Hang on. Somebody's telling somebody something.)")])
            return True
        if name != self.at:
            if name == FIRST:
                r = yield from g.say(cow, "Moo. (Delivered. Word for word. Would I lie?)",
                                     choices=["Start again from the top", "Leave it where it is"])
                g.end_talk()
                if r == 0:
                    self._again()
                return True
            n = st["met"].get(name, 0)
            if n >= len(IDLE[name]):
                return False
            st["met"][name] = n + 1
            yield from g.talk([(cow, IDLE[name][n])])
            return True
        yield from self._holding(cow)
        return True

    def _outsider(self, cow):
        g, st = self.g, self.st
        if cow.name == "Echo" and not st["met"].get("Echo"):
            # why you can't just tell Echo: she only passes on the last thing she hears
            st["met"]["Echo"] = 1
            yield from g.talk([("you", f"Moo. ({recite(fresh())})"), (cow, "Moo. (Chuck? Chuck! CHUCK!)"),
                               ("you", "Moo. (No. Shh. Nothing.)"), (cow, "Moo. (Nothing! NOTHING!)")])
            return True
        n = st["met"].get("_", 0)
        if n >= len(NO_THANKS) or cow.name == "Echo":
            return False
        st["met"]["_"] = n + 1
        yield from g.talk([("you", "Moo. (Listen. Sunday, at dawn...)") if n == 0 else None, (cow, NO_THANKS[n])])
        return True

    def _holding(self, cow):
        g, st = self.g, self.st
        name = cow.name
        if name == FIRST:
            if st["tries"] == 0 and not st["met"].get(FIRST):
                st["met"][FIRST] = 1
                yield from g.talk([("you", f"Moo. ({recite(fresh())})"),
                                   (cow, "Moo. (Word for word. You can trust me. I've never told a lie in my life.)")])
            ask = "Moo. (Who do I take it to?)"
            ways = []
        else:
            again = " And then all of that again, from the top." if st["msg"]["twice"] else ""
            yield from g.talk([(cow, f"Moo. (\"{recite(st['msg'])}\"{again})")])
            ask = f"Moo. ({HOLDING[name]})"
            ways = ["Never mind. Start again"]
        if name == LAST:
            r = yield from g.say(cow, ask, choices=["Tell the herd"] + ways)
            g.end_talk()
            if r == 0:
                yield from self.tell_herd()
            else:
                self._again()
            return
        to = [n for n in MIDDLE if n != name and n not in st["told"]] + [LAST]
        r = yield from g.say(cow, ask, choices=[f"Tell {n}, {WHERE[n]}" for n in to] + ways)
        g.end_talk()
        if r < len(to):
            self._send(name, to[r])
            self.refresh()
        else:
            self._again()

    # ------------------------------------------------------------------
    # Zeno tells the herd
    # ------------------------------------------------------------------
    def tell_herd(self):
        g, s, st = self.g, self.s, self.st
        what = outcome(st["msg"])
        heard = told(st["msg"])
        if g.log:
            g.log.note(f"telephone: {', '.join(st['told'])}, {LAST}: {what}")
        zeno = self.herd[LAST]
        zx, zz, zyaw = SPOTS[LAST]
        g.cutscene_start(letterbox=True)
        yield from g.fade_out(0.4)
        was = {n: (self.herd[n].x, self.herd[n].z) for n in CROWD}
        for h in g.herd:                    # nobody between the camera and the crowd
            if h.name not in SPOTS and h.name not in CROWD and math.hypot(h.x - zx, h.z - zz) < 11:
                self._elsewhere(h)
        for n, a in zip(CROWD, (248, 270, 292, 314, 336)):
            r = math.radians(a)
            self._put(self.herd[n], zx + math.sin(r) * 5.4, zz + math.cos(r) * 5.4, a - 180)
        self._put(zeno, zx, zz, zyaw, lie=True)
        zeno.model.lying = 1.0
        for n in (*MIDDLE, FIRST):          # (one of them may still be on the way home, through the shot)
            self._put(self.herd[n], *SPOTS[n])
        g.player.teleport(zx + 0.6, 0, zz + 2.6, 270)
        wide = ((zx + 4.6, 2.5, zz - 3.6), (zx - 2.6, 0.9, zz + 0.4))
        faces = ((zx + 1.0, 2.0, zz - 3.4), (zx - 4.0, 0.9, zz + 1.7))
        g.cam_set(*wide)
        yield from g.fade_in(0.4)
        E, P, A, H, R = (self.herd[n] for n in CROWD)
        yield from g.talk([(zeno, f"MOO! (Everybody! \"{heard}\")")])
        if what == "right":
            yield from self._right(zeno, wide, faces, E, P, A, R)
        else:
            g.cam_set(*faces)
            yield from getattr(self, "_" + what)(zeno, wide, E, P, A, H)
            st["tries"] += 1
            yield from self._forget(E, P, H)
        yield from g.fade_out(0.4)
        for k, (x, y, z, yaw) in self.seats.items():
            g.cows[k].teleport((x, y, z), yaw)
        self.seats = {}
        for n in CROWD:
            self._put(self.herd[n], *was[n], random.uniform(0, 360))
            self.herd[n].free = False
        if what == "right":
            s.setf("herd_told")
            self.release()
        g.player.teleport(zx - 3.4, 0, zz + 1.0, 100)
        g.cutscene_end_now()
        yield from g.fade_in(0.4)
        if what == "right":
            g.audio.play("ding", vol=0.6)
            s.save_progress()
            self.refresh()
        else:
            self._again()

    def _wait(self, zeno, wide, E, P, A, H):
        g = self.g
        yield from g.talk([(P, "Moo. (And then what?)"),
                           (zeno, "Moo. (I wouldn't know. That's the second half.)"),
                           (H, "Moo. (So we wait for the rooster. And then we've waited for the rooster.)")])
        g.cam_set(*wide)
        for h in (H, E, P, A):
            h.lie, h.model.lying_target = True, 1.0
            yield 0.35
        yield 1.0

    def _fence(self, zeno, wide, E, P, A, H):
        g = self.g
        yield from g.talk([(P, "Moo. (Not Sunday, not at dawn, and don't wait. Then when? NOW?)"),
                           (E, "Moo. (Now? NOW! NOW!)")])
        # Achilles, at the electric fence, at a run
        self._put(A, -25.5, -52.0, 90)
        A.path, A.state, A.walk_speed = [(-19.6, 0, -52.0)], "walk", 6.0
        g.cam_set((-24.0, 2.2, -57.5), (-20.5, 1.0, -52.0))
        yield lambda: not A.path
        g.audio.play("zap", vol=1.0)
        g.ui.flash((1, 0.95, 0.5), 0.3)
        A.bubble("MOO!")
        A.path, A.state, A.walk_speed = [(-23.4, 0, -52.6)], "walk", 4.0
        yield 1.4
        yield from g.talk([(A, "Moo. (The fence is on.)"),
                           (H, "Moo. (The fence is always on. That must have been in the other half.)")])

    def _chuck(self, zeno, wide, E, P, A, H):
        g, f = self.g, self.g.farmer
        yield from g.talk([(E, "Moo! (CHUCK! TELL CHUCK!)")])
        for k, h in enumerate((E, P, A, H)):
            self._put(h, -20.6, -47.0 - k * 2.3, 90)
        g.cam_set((-14.6, 2.0, -45.6), (-20.6, 1.1, -51.0))
        g.audio.play("moo_herd_argue", vol=0.9)
        for h in (E, P, A, H):
            h.bubble("MOO!")
            yield 0.35
        yield 1.0
        f.say("Listen to 'em. That's good lungs, that is.", force=True)
        yield 2.6
        yield from g.talk([(H, "Moo. (We told him everything. He says we've got good lungs.)")])

    def _me(self, zeno, wide, E, P, A, H):
        g = self.g
        yield from g.talk([(P, "Moo. (Follow YOU? You haven't moved since spring.)"),
                           (zeno, "Moo. (It says 'me'. I'm the one saying it.)")])
        g.cam_set(*wide)
        yield 2.6
        yield from g.talk([(H, "Moo. (It's a good pace. I could keep this up all day.)")])

    def _forget(self, E, P, H):
        g, n = self.g, self.st["tries"]
        if n == 1:
            yield from g.talk([("you", "Moo. (Never mind, everybody.)"), (E, "Moo. (Everybody? EVERYBODY!)"),
                               (P, "Moo. (Everybody what?)")])
            g.ui.popup_sub("By the time they've finished asking each other, nobody remembers the question. Back to "
                           "Hermes.", 6)
        elif n == 2:
            yield from g.talk([("you", "Moo. (Forget it.)"), (H, "Moo. (Already have.)")])
        else:
            g.ui.popup_sub("The herd's forgotten already. Back to Hermes.", 4)

    def _right(self, zeno, wide, faces, E, P, A, R):
        g = self.g
        yield from g.talk([(zeno, "Moo. (Then it goes back to the beginning. So that's halfway, and I'll stop there.)")])
        g.cam_set(*faces)
        yield from g.talk([(E, "Moo. (Chuck? CHUCK!)"), (R, "MOO! (Somebody sit on Echo!)"),
                           (P, "Moo. (ZENO says we should go somewhere?)")])
        g.cam_set(*wide)
        yield 0.5
        zeno.lie, zeno.model.lying_target = False, 0.0
        g.audio.play("moo_herd_argue", vol=0.5)
        yield 2.0
        yield from g.talk([(A, "Moo. (Then it must be possible.)")])
        # the philosophers, who watched the whole thing
        zx, zz, _ = SPOTS[LAST]
        back = {}
        for k, x, z, yaw in (("cowpernicus", zx - 6.0, zz + 9.5, 150), ("sirloin", zx - 3.2, zz + 10.2, 190)):
            c = g.cows[k]
            back[k] = (c.x, c.y, c.z, c.yaw)
            for h in g.herd:
                if h.name not in SPOTS and h.name not in CROWD and math.hypot(h.x - x, h.z - z) < 5:
                    self._elsewhere(h)
            c.teleport((x, 0, z), yaw)
        g.cam_set((zx - 3.6, 1.7, zz + 4.6), (zx - 4.6, 1.25, zz + 9.8))
        yield from g.talk([
            ("cowpernicus", "A liar, a cow nobody believes, a cow who can't stop and a cow who can't finish. And out "
                            "came the truth. I've checked it twice. I don't like it."),
            ("sirloin", "Years I've carried this lantern about, looking for one honest cow. Turns out you can make one "
                        "out of four."),
        ])
        self.seats = back           # (once the screen's black: they used to go in front of you)
