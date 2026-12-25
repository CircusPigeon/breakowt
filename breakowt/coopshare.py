"""Between the cows, in co-op: pointing at something so the others see where, and putting a thing down so somebody else can
pick it up.

Pointing is each cow's own: what she last pointed at goes out with where she is (netproto.STATE_KEYS "pt"), and every
copy of the game draws the others'. What's lying about is the host's: a cow asks to put one down or pick one up ("iq",
the last few things she's asked, numbered), and the host says what's out ("it") and who got what ("ig"). They're in with
the words (netproto.TEXT_KEYS): they change about as often.
"""
from __future__ import annotations

import math

from .interact import Interactable
from .items import ITEMS
from .marker import ScreenMark
from .player import THROWABLE

KINDS = tuple(sorted(THROWABLE))        # what can be lying about, by number
PUT, TAKE, DOWN = 1, 2, 3               # what a cow asks for: put this kind down, pick that one up, put down what the level gave me
MAX_OUT = 10                            # more than this and the oldest goes
REACH = 3.6                             # how near she has to be to have picked it up, the host says (a bit over the prompt's)
POINT_SECS, POINT_FADE = 7.0, 1.0       # how long a mark stays
POINT_FAR = 110.0
TWO_AT_ONCE = ("egg", "bottle")         # what you can have two of in your mouth
# the coats the others see you in (net.REMOTE_HIDES), bright enough to read over grass
COAT_COLORS = [(0.93, 0.93, 0.96), (0.98, 0.5, 0.36), (0.66, 0.8, 0.98), (0.98, 0.85, 0.5)]


class Mark:
    """What one cow's pointing at: the same marker as the yellow one, with her name on it and in her colour."""

    def __init__(self, g, name, at, tint, mine):
        self.name, self.at, self.tint, self.t = name, at, tint, POINT_SECS
        self.mark = ScreenMark(g, tint)
        self.seen = self.update(0.0) and self.mark.root.enabled
        if not self.seen and not mine:
            g.ui.toast(f"{name}'s pointing at something. It's not in front of you: look for the dot on the compass.")

    def update(self, dt):
        self.t -= dt
        a = max(0.0, min(1.0, self.t / POINT_FADE))
        self.mark.show(self.at, self.name, a)
        return self.t > 0

    def remove(self):
        self.mark.remove()


class Share:
    def __init__(self, c):
        self.c, self.g = c, c.g
        # pointing: mine, as it's sent; how many I've seen from each of the others; what's showing
        self.pt = [0, 0.0, 0.0, 0.0]
        self.pt_seen: dict = {}
        self.marks: dict = {}
        # things put down: mine to ask for; the host's own list; what's drawn here
        self.asks, self.ask_n, self.sent = [], 0, 0.0
        self.out, self.given, self.next_id, self.seen = [], [], 1, {}
        self.here: dict = {}
        self.got: set | None = None

    # ---------------------------------------------------------------- pointing
    def look_at(self):
        """The spot you're looking at: the first solid thing in the way, or the ground."""
        g, p = self.g, self.g.player
        e, f = p.eye_pos, p.forward()
        far = POINT_FAR
        if f[1] < -1e-3:
            far = min(far, e[1] / -f[1])
        end = tuple(e[i] + f[i] * far for i in range(3))
        t = g.phys.raycast(e, end, ignore=(p.col,), sight_only=False, include_dynamic=True)
        if t is not None:
            far *= t
            far = max(0.0, far - 0.05)
        return [round(e[0] + f[0] * far, 2), round(max(0.0, e[1] + f[1] * far), 2), round(e[2] + f[2] * far, 2)]

    def point(self):
        self.pt = [self.pt[0] + 1] + self.look_at()
        self._mark(self.c.my_id(), "You", self.pt[1:], True)

    def _mark(self, pid, name, at, mine):
        old = self.marks.pop(pid, None)
        if old is not None:
            old.remove()
        self.marks[pid] = Mark(self.g, name, tuple(at), COAT_COLORS[(pid or 0) % len(COAT_COLORS)], mine)
        self.g.audio.play("blip", vol=0.4 if mine else 0.7, pitch=1.35 + 0.12 * ((pid or 0) % 4))

    def _marks_update(self, dt, peers, hide):
        for pid, st in peers.items():
            pt = st.get("pt")
            if not pt:                                      # (hasn't pointed yet, so her first one's news)
                self.pt_seen[pid] = 0
                continue
            if pid not in self.pt_seen or pt[0] < self.pt_seen[pid]:
                self.pt_seen[pid] = pt[0]                   # (what she pointed at before you came in is old news)
            elif pt[0] > self.pt_seen[pid]:
                self.pt_seen[pid] = pt[0]
                self._mark(pid, st.get("name") or f"Cow {pid}", pt[1:], False)
        for pid in list(self.marks):
            m = self.marks[pid]
            if hide or not m.update(dt):
                m.remove()
                del self.marks[pid]

    def pips(self):
        """For the compass: (which way, colour) of what everyone's pointing at."""
        return [(m.mark.bearing, m.tint) for m in self.marks.values() if m.mark.bearing is not None]

    # ---------------------------------------------------------------- a cow's side of putting down and picking up
    def _ask(self, op, a, x, y, z):
        self.ask_n += 1
        self.asks = (self.asks + [[self.ask_n, op, a, round(x, 2), round(y, 2), round(z, 2), self.c.t]])[-4:]

    def send(self):
        """What goes out with where she is."""
        out = {}
        if self.pt[0]:
            out["pt"] = self.pt
        asks = [a[:6] for a in self.asks if self.c.t - a[6] < 3.0]
        if asks:
            out["iq"] = asks
        return out

    def in_front(self):
        """Somewhere on the ground just in front of you, this side of any wall or fence."""
        g, p = self.g, self.g.player
        a = math.radians(p.yaw)
        for d in (1.6, 1.25, 0.9):
            x, z = p.x + math.sin(a) * d, p.z + math.cos(a) * d
            if g.phys.raycast((p.x, p.y + 0.5, p.z), (x, p.y + 0.5, z), ignore=(p.col,), sight_only=False) is None \
                    and not g.phys.blocked_at(x, z, 0.3, y=p.y + 0.1, h=0.7):
                return x, z
        return p.x, p.z

    def put_down(self):
        """G: what the level's given you to carry, or else what's in your mouth, down on the ground for anyone to take."""
        g, p = self.g, self.g.player
        x, z = self.in_front()
        if self.c.carrying(self.c.my_id()):
            self._ask(DOWN, 0, x, p.y, z)
            g.audio.play("thump", vol=0.4, pitch=1.4)
            return
        kind = g.inv.selected()
        if kind is None or kind not in KINDS or not g.inv.has(kind):
            g.ui.toast("There's nothing in your mouth to put down.")
            return
        g.inv.remove(kind)
        self.put(kind, (x, p.y, z))
        g.audio.play("thump", vol=0.35, pitch=1.6)

    def put(self, kind, at):
        """This kind of thing's on the ground there now (put down, or thrown and landed)."""
        if kind in KINDS:
            self._ask(PUT, KINDS.index(kind), at[0], at[1], at[2])

    def take(self, key):
        """E on one of them: the host says whether it's yours (somebody might have got there first)."""
        g = self.g
        i = int(key[4:])
        kind = KINDS[self.here[i][0]] if i in self.here else None
        if kind is None:
            return
        if g.inv.found(kind) >= (2 if kind in TWO_AT_ONCE else 1) and kind != "rock":
            g.ui.toast("Your mouth's full of those already.")
            return
        p = g.player
        self._ask(TAKE, i, p.x, p.y, p.z)

    def has(self, kind):
        """Whether there's one lying about."""
        return kind in KINDS and any(k == KINDS.index(kind) for k, _ in self.here.values())

    # ---------------------------------------------------------------- the host's side
    def host(self, players):
        for pid in [q for q in self.seen if q not in players]:
            del self.seen[pid]                      # (whoever has that number next counts from nothing)
        for pid, p in players.items():
            for n, op, a, x, y, z in (e[:6] for e in p.get("iq") or []):
                if n <= self.seen.get(pid, 0):
                    continue
                self.seen[pid] = n
                a = int(a)
                if op == PUT and 0 <= a < len(KINDS) and math.hypot(x - p["x"], z - p["z"]) < 60.0:
                    self.out = (self.out + [[self.next_id, a, x, y, z]])[-MAX_OUT:]
                    self.next_id += 1
                elif op == TAKE:
                    row = next((r for r in self.out if r[0] == a), None)
                    if row is not None and math.hypot(row[2] - p["x"], row[4] - p["z"]) < REACH:
                        self.out.remove(row)
                        self.given = (self.given + [[a, pid]])[-6:]
                elif op == DOWN:
                    near = math.hypot(x - p["x"], z - p["z"]) < 2.6
                    self.c.put_down_carried(pid, p, x if near else p["x"], z if near else p["z"])

    def host_block(self):
        """In whole tenths of a metre: they're only lying there."""
        return {"it": [[i, k, round(x * 10), round(y * 10), round(z * 10)] for i, k, x, y, z in self.out], "ig": self.given}

    def host_near(self, x, z, r):
        """Host: whoever's cleared up here (Chuck) has these now. The kinds."""
        mine = [row for row in self.out if math.hypot(row[2] - x, row[4] - z) < r]
        self.out = [row for row in self.out if row not in mine]
        return [KINDS[row[1]] for row in mine]

    # ---------------------------------------------------------------- everyone, every frame
    def update(self, dt, peers, gs, hide=False):
        self._marks_update(dt, peers, hide)
        g = self.g
        rows = {r[0]: r for r in (gs.get("it") or []) if isinstance(r, (list, tuple)) and len(r) == 5 and 0 <= r[1] < len(KINDS)}
        given = [tuple(r) for r in (gs.get("ig") or []) if isinstance(r, (list, tuple)) and len(r) == 2]
        if self.got is None and "it" in gs:
            self.got = {r[0] for r in given}
        for i, pid in given:
            if self.got is None or i in self.got:
                continue
            self.got.add(i)
            if pid == self.c.my_id() and i in self.here:
                kind = KINDS[self.here[i][0]]
                g.inv.add(kind, 1, silent=True)
                g.inv.select_key(kind)
                g.audio.play("blip", vol=0.5)
        for i in [i for i in self.here if i not in rows]:
            self._gone(i)
        for i, (_, k, x, y, z) in rows.items():
            if i not in self.here:
                kind, key = KINDS[k], f"put_{i}"
                gh, _ = g.phys.ground(x / 10, z / 10, y / 10 + 0.5)
                at = (x / 10, gh + 0.12, z / 10)
                g.world.add_item(key, kind, at, glow=0.25)
                ia = g.ia.get(key) or g.ia.add(Interactable(key, at, 0.55, ITEMS[kind][0], None, "Pick up", 2.6))
                ia.pos, ia.enabled = at, True
                self.here[i] = (k, key)

    def _gone(self, i):
        _, key = self.here.pop(i)
        self.g.world.remove_item(key)
        ia = self.g.ia.get(key)
        if ia is not None:
            ia.enabled = False

    def fresh(self):
        """A level's starting: nothing left lying about from the last one."""
        self.out = []

    def clear(self):
        for i in list(self.here):
            self._gone(i)
        for m in self.marks.values():
            m.remove()
        self.marks = {}
