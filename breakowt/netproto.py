"""Multiplayer prototype, the network half: who is in the game and where they are. No engine imports,
so it can be tested on its own (tools/test_net.py).

Shape: one player hosts, up to three join. Everyone sends their own cow's state to the host about 20
times a second over UDP; the host keeps the table of players and sends each one everybody else's
latest state. A state is tiny (position, facing, speed, a few flags, which day they're on), so this
is a few KB/s. UDP because a late position is worthless: we only ever want the newest one, and a lost
packet is replaced 50 ms later.

The story mode is never shared. Co-op (coop.py) is its own mode: the host runs the level, Chuck and
the score, and sends that along with the positions as a small "game" block (set_game / game).
"""
from __future__ import annotations

import json
import math
import socket
import time

PROTOCOL = 5            # 2: the co-op's words (objectives, notes) come in their own "text" packet; 3: The Hay Run and
                        # Tall, Dark and Bovine; 4: the rubber chicken squeaks, and the cowshed's bolt has moved;
                        # 5: the open farm, and its herd in a packet of its own
DEFAULT_PORT = 47474
MAX_PLAYERS = 4
SEND_HZ = 20.0
TIMEOUT = 5.0          # a player we haven't heard from in this long has left
MAX_PACKET = 1400

# what each player's state carries; anything else in a packet is ignored
STATE_KEYS = ("x", "y", "z", "yaw", "spd", "crouch", "gallop", "bell", "disguise", "day", "name", "moo", "nz", "kn", "bq", "tc",
              "cl", "at", "pt", "iq", "hb", "on", "sk")
NOISE_KINDS = ("thrown", "crash", "hen", "splat", "glass", "pickup", "bell", "squeak")    # co-op: noises a cow made that the host's Chuck should hear
MAX_NOISE = 200.0      # metres: right across the farm (at 100 a guest's rubber chicken was cut short)
MAX_GAME_BYTES = 900   # the host's co-op block has to fit in one packet next to the positions
MAX_GAME_STR = 80      # and no one string in it may be longer
# the co-op's words -- the objective list and the notes under it -- are too long for the game block, and change
# far less often, so they go in a packet of their own a few times a second, as whole lines
TEXT_KEYS = ("ob", "rn", "it", "ig")     # (and what's been put down, and who picked what up: coopshare.py)
MAX_TEXT_BYTES = 1200
MAX_TEXT_STR = 240
MAX_TEXT_ROWS = 16
TEXT_HZ = 4.0
# the open farm's herd: where all of them are, packed small (herdmind.pack), in a packet of its own. Half as often as the
# players: Glide fills in between, and a cow in a crowd isn't watched the way the one beside you is
HERD_HZ = 10.0
MAX_HERD = 700


def ms(now):
    """A clock's time as whole milliseconds, for a packet (round again after a day or so)."""
    return int(now * 1000) % 100_000_000


def clean_ms(v):
    return v if isinstance(v, int) and not isinstance(v, bool) and 0 <= v < 100_000_000 else None


class Glide:
    """Something moving on somebody else's computer, drawn smoothly on this one.

    Places come 20 times a second at best, not evenly, and sliding towards the newest one goes in lurches: fast when it
    comes, slower till the next. So each comes with the time it was sent, and what's drawn is where the thing was LATE
    seconds ago, part way between the two places either side of then. Late by a steady amount doesn't show.
    Both ends go by the game's own time (the dt it moves everything else by), not the time on the wall: that's read at
    a slightly different point in every frame, which is enough to make a cow walking beside you shiver.
    What's fed in is (x, z, anything else...); angles: which of them are in degrees and go the short way round."""
    LATE = 0.1
    JUMP = 15.0         # metres a second: faster than that and it was put there (sent back to the start), so no sliding

    def __init__(self, angles=()):
        self.angles = angles
        self.track, self.off = [], None
        self.t = 0.0                        # this end's time

    def follow(self, at, vals, dt):
        """Once a frame, with the newest there is: where to draw it."""
        self.t += dt
        self.feed(at, vals, self.t)
        return self.at(self.t)

    def feed(self, at, vals, now):
        t = at / 1000.0
        if self.track:
            last = self.track[-1][0]
            if last - 2.0 < t <= last:
                return                      # the same one again, or an older one that took the long way
            if not last < t < last + 5.0:
                self.track, self.off = [], None
        self.track.append((t, tuple(vals)))
        del self.track[:-8]
        # their clock against ours, by the packets that came quickest (one held up on the way isn't a slower clock)
        off = now - t
        self.off = off if self.off is None else self.off + (off - self.off) * (0.08 if off < self.off else 0.01)

    def at(self, now):
        """Where to draw it now, or None if nothing's come yet."""
        tr = self.track
        if not tr:
            return None
        # (never far from the newest, whatever the clocks do: a long hitch, or one computer that can't keep up)
        t = min(max(now - self.off - self.LATE, tr[-1][0] - 0.3), tr[-1][0] + self.LATE)
        self.off = now - self.LATE - t
        if len(tr) == 1 or t <= tr[0][0]:
            return list(tr[0][1])
        i = 1
        while i < len(tr) - 1 and tr[i][0] < t:
            i += 1
        (ta, a), (tb, b) = tr[i - 1], tr[i]
        if math.hypot(b[0] - a[0], b[1] - a[1]) > self.JUMP * (tb - ta):
            return list(b if t > ta else a)
        k = (t - ta) / (tb - ta)            # (past 1 if there's nothing newer: on the way it was going, for a moment)
        out = [p + (q - p) * k for p, q in zip(a, b)]
        for j in self.angles:
            out[j] = a[j] + ((b[j] - a[j] + 180.0) % 360.0 - 180.0) * k
        return out


def _numbers(vs, most):
    return all(isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) < most for v in vs)


def clean_state(d):
    """Keep only known keys with sane types, so a bad packet can't put junk into the game."""
    out = {}
    if not isinstance(d, dict):
        return out
    for k in ("x", "y", "z", "yaw", "spd"):
        v = d.get(k)
        if isinstance(v, (int, float)) and v == v and abs(v) < 1e5:
            out[k] = float(v)
    if not ("x" in out and "z" in out):     # half a place is no place: the game takes "x" to mean it has them all
        for k in ("x", "y", "z"):
            out.pop(k, None)
    for k in ("crouch", "gallop", "bell", "disguise"):
        if k in d:
            out[k] = bool(d[k])
    for k in ("day", "moo", "sk"):          # (sk: the opening she's seen enough of, by the number of the phase)
        if isinstance(d.get(k), int) and not isinstance(d.get(k), bool) and abs(d[k]) < 1 << 30:
            out[k] = d[k]
    if clean_ms(d.get("at")) is not None:   # when this was, by the sender's own clock (see Glide)
        out["at"] = d["at"]
    if isinstance(d.get("name"), str):
        out["name"] = d["name"][:24]
    # co-op: the cow's last E on something the host decides (a hay bale, the wire cutters): [seq, id, x, z, yaw]
    q = d.get("bq")
    if isinstance(q, list) and len(q) == 5 and all(isinstance(v, int) and not isinstance(v, bool) for v in q[:2]) \
            and all(isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) < 1e5 for v in q[2:]):
        out["bq"] = [q[0], q[1], float(q[2]), float(q[3]), float(q[4])]
    # the driver's word for where the tractor is: [x, z, facing, speed, bumps, what it's gone through]
    q = d.get("tc")
    if isinstance(q, list) and len(q) == 6 and all(isinstance(v, (int, float)) and not isinstance(v, bool) and v == v
                                                   and abs(v) < 1e5 for v in q):
        out["tc"] = [float(v) for v in q[:4]] + [int(v) for v in q[4:]]
    # a stamp of the hoof: [how many she's made, which: left, right, go, whoa]
    q = d.get("cl")
    if isinstance(q, list) and len(q) == 2 and all(isinstance(v, int) and not isinstance(v, bool) and 0 <= v < 1 << 30
                                                   for v in q):
        out["cl"] = list(q)
    # her last headbutt: [how many she's given, x, z, facing, whether she was at a gallop]
    q = d.get("hb")
    if isinstance(q, list) and len(q) == 5 and _numbers(q, 1e6) and isinstance(q[0], int) and q[0] > 0:
        out["hb"] = [q[0], float(q[1]), float(q[2]), float(q[3]), int(bool(q[4]))]
    # whose back she's standing on, and whereabouts: [which cow, how far to the right, how far forward] (coopride.py)
    q = d.get("on")
    if isinstance(q, list) and len(q) == 3 and _numbers(q, 200) and isinstance(q[0], int) and q[0] >= 0 \
            and abs(q[1]) < 2.0 and abs(q[2]) < 2.0:
        out["on"] = [q[0], float(q[1]), float(q[2])]
    # the last few noises this cow made (a rock landing, a can knocked over, a hen hit): [seq, x, z, reach, kind]
    if isinstance(d.get("nz"), list):
        nz = []
        for e in d["nz"][:6]:
            if isinstance(e, list) and len(e) == 5 and isinstance(e[0], int) and not isinstance(e[0], bool) \
                    and all(isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) < 1e4
                            for v in e[1:4]) and e[4] in NOISE_KINDS:
                nz.append([e[0], float(e[1]), float(e[2]), min(MAX_NOISE, max(0.0, float(e[3]))), e[4]])
        out["nz"] = nz
    # what she last pointed at: [how many times she's pointed, x, y, z]
    q = d.get("pt")
    if isinstance(q, list) and len(q) == 4 and isinstance(q[0], int) and _numbers(q, 1e4) and q[0] > 0:
        out["pt"] = [q[0]] + [float(v) for v in q[1:]]
    # the last few things she's asked to put down or pick up: [seq, which of the two, what, x, y, z] (coopshare.py)
    if isinstance(d.get("iq"), list):
        out["iq"] = [[int(e[0]), int(e[1]), int(e[2])] + [float(v) for v in e[3:]] for e in d["iq"][:4]
                     if isinstance(e, list) and len(e) == 6 and _numbers(e, 1e5)]
    # ... and the last few things it knocked over: [seq, which]
    if isinstance(d.get("kn"), list):
        out["kn"] = [[e[0], e[1][:16]] for e in d["kn"][:6]
                     if isinstance(e, list) and len(e) == 2 and isinstance(e[0], int) and not isinstance(e[0], bool)
                     and isinstance(e[1], str)]
    return out


def clean_game(d, depth=0):
    """The host's co-op block: plain numbers, bools, short strings, and lists/dicts of them, a few levels
    deep. Anything else is dropped, so a bad packet can only ever give the game wrong numbers."""
    if depth > 4:
        return None
    if isinstance(d, bool):
        return d
    if isinstance(d, (int, float)):
        return d if d == d and abs(d) < 1e7 else None
    if isinstance(d, str):
        return d[:MAX_GAME_STR]
    if isinstance(d, list):
        out = [clean_game(v, depth + 1) for v in d[:16]]
        return [v for v in out if v is not None]
    if isinstance(d, dict):
        out = {}
        for k, v in list(d.items())[:48]:
            if isinstance(k, str) and len(k) <= 12:
                cv = clean_game(v, depth + 1)
                if cv is not None:
                    out[k] = cv
        return out
    return None


def clean_text(d):
    """The host's text block: the objective rows ([text, done]: done a bool, or -1 for the goal and the notes)
    and the retry note. Anything else is dropped."""
    out = {}
    if not isinstance(d, dict):
        return out
    if isinstance(d.get("ob"), list):
        out["ob"] = [[r[0][:MAX_TEXT_STR], r[1]] for r in d["ob"][:MAX_TEXT_ROWS]
                     if isinstance(r, list) and len(r) == 2 and isinstance(r[0], str)
                     and (isinstance(r[1], bool) or r[1] == -1)]
    if isinstance(d.get("rn"), str):
        out["rn"] = d["rn"][:MAX_TEXT_STR]
    for k, n, most in (("it", 5, 10), ("ig", 2, 6)):
        if isinstance(d.get(k), list):
            out[k] = [[int(v) for v in r] for r in d[k][:most] if isinstance(r, list) and len(r) == n and _numbers(r, 1e6)]
    return out


def clean_herd(s):
    """The herd's packet is one short string of plain letters; herdmind.unpack reads it, and is as wary."""
    return s if isinstance(s, str) and 0 < len(s) <= MAX_HERD and s.isascii() else None


def encode(msg):
    return json.dumps(msg, separators=(",", ":")).encode("utf-8")


def decode(data):
    try:
        msg = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):      # (RecursionError: brackets nested very deep)
        return None
    if not isinstance(msg, dict) or msg.get("v") != PROTOCOL or not isinstance(msg.get("t"), str):
        return None
    return msg


def parse_join(s):
    """'192.168.1.20' or '192.168.1.20:47474' -> (host, port)."""
    host, _, port = s.rpartition(":") if s.count(":") == 1 else (s, "", "")
    if not host:
        host, port = s, ""
    return host, int(port) if port else DEFAULT_PORT


class NetCore:
    """One end of the connection. role is "host" or "join". Call poll() every frame and
    set_local() with your own state; peers() gives everyone else's latest state.

    clock is injectable for tests. sock: something else to talk over in place of a UDP socket of its own (a guest's Line to a
    friend on Steam: steamlink.py); addr is then whatever that calls the host."""

    def __init__(self, role, addr=("0.0.0.0", DEFAULT_PORT), name="cow", clock=time.monotonic, sock=None):
        if role not in ("host", "join"):
            raise ValueError(role)
        self.role = role
        self.name = name
        self.clock = clock
        self.sock = sock or socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        if sock is None:
            self.sock.setblocking(False)
        if sock is not None:
            self.server, self.my_id = addr, None
        elif role == "host":
            self.sock.bind(addr)
            self.server = None
            self.my_id = 0
        else:
            self.sock.bind(("0.0.0.0", 0))
            self.server = (socket.gethostbyname(addr[0]), addr[1])
            self.my_id = None              # the host gives us one
        self.local = {}
        self.seq = 0
        self._send_t = 0.0
        self._hello_t = -1e9
        # host: id -> {"addr", "state", "seen", "seq"}; join: id -> {"state", "seen"}
        self.players = {}
        self.names = {}                    # id -> what they're called, for whoever's only just come or has gone
        if role == "host":
            self.players[0] = {"addr": None, "seen": clock(), "seq": 0, "state": None}
        self.events = []                   # ("joined"/"left"/"full", id) for the game to show
        self.last_heard = None
        self.game_at = None                # (and when it was so, by the host's clock)
        self.game = None                   # co-op: the host's game block (host: what we send; join: what came)
        self.text = None                   # co-op: the host's words (host: what we send; join: the last that came)
        self._text_t = -1e9
        self._text_seq = 0
        self.herd = self.herd_at = None    # the open farm's herd, and when they were there (host: what we send)
        self._herd_t = -1e9
        self._herd_seq = 0

    # ---------------------------------------------------------------- public
    @property
    def connected(self):
        return self.role == "host" or self.my_id is not None

    def set_local(self, state):
        self.local = clean_state(state)
        self.local["name"] = self.name
        self.local.setdefault("at", ms(self.clock()))

    def set_game(self, d, at=None):
        """Host only: the co-op game block to send with every world update (at: when it was so, as in a state)."""
        g = clean_game(d) if isinstance(d, dict) else None
        if g is not None and len(encode(g)) > MAX_GAME_BYTES:
            g = None                       # never let it push the packet over; the next one will be smaller
        self.game, self.game_at = g, ms(self.clock()) if at is None else at

    def set_text(self, d):
        """Host only: the co-op's words (objective rows, the retry note), sent on their own a few times a second
        and straight away when they change."""
        x = clean_text(d)
        if len(encode(x)) > MAX_TEXT_BYTES:
            return                         # keep sending the last that fitted
        if x != self.text:
            self._text_t = -1e9            # changed: out with the next send
        self.text = x

    def set_herd(self, s, at=None):
        """Host only: the herd, packed (None: there isn't one to send)."""
        self.herd, self.herd_at = clean_herd(s), ms(self.clock()) if at is None else at

    def peers(self):
        """id -> state for everyone but me."""
        return {pid: p["state"] for pid, p in self.players.items() if pid != self.my_id and p.get("state")}

    def poll(self):
        now = self.clock()
        for _ in range(64):
            try:
                # (room for any datagram: Windows raises an error for one bigger than the buffer, and nobody had to
                # have joined to send one)
                data, addr = self.sock.recvfrom(65535)
            except (BlockingIOError, InterruptedError):
                break
            except ConnectionResetError:     # Windows: the other end went away
                continue
            msg = decode(data) if len(data) <= MAX_PACKET else None      # we never send one that big
            if msg is not None:
                self._handle(msg, addr, now)
        self._expire(now)
        if now - self._send_t >= 1.0 / SEND_HZ:
            self._send_t = now
            self._send(now)

    def close(self):
        if self.role == "join" and self.my_id is not None:
            self._to(self.server, {"t": "bye", "id": self.my_id})
        elif self.role == "host":
            for pid, p in self.players.items():
                if pid != 0:
                    self._to(p["addr"], {"t": "bye", "id": 0})
        self.sock.close()

    # ---------------------------------------------------------------- internals
    def _to(self, addr, msg):
        msg["v"] = PROTOCOL
        try:
            self.sock.sendto(encode(msg), addr)
        except OSError:
            pass

    def _send(self, now):
        self.seq += 1
        if self.role == "join":
            if self.my_id is None:
                if now - self._hello_t > 0.5:
                    self._hello_t = now
                    self._to(self.server, {"t": "hello", "name": self.name})
                return
            self._to(self.server, {"t": "state", "id": self.my_id, "seq": self.seq, "s": self.local})
            return
        # host: my own state lives in the table as player 0, then everyone gets the table minus themselves
        self.players[0].update(state=dict(self.local), seen=now)
        table = {str(pid): p["state"] for pid, p in self.players.items() if p.get("state")}
        for pid, p in self.players.items():
            if pid == 0:
                continue
            others = {k: v for k, v in table.items() if k != str(pid)}
            msg = {"t": "world", "seq": self.seq, "you": pid, "p": others}
            if self.game is not None:
                msg["g"], msg["at"] = self.game, self.game_at
            self._to(p["addr"], msg)
        if self.text is not None and now - self._text_t >= 1.0 / TEXT_HZ:
            self._text_t = now
            for pid, p in self.players.items():
                if pid:
                    self._to(p["addr"], {"t": "text", "seq": self.seq, "x": self.text})
        if self.herd is not None and now - self._herd_t >= 1.0 / HERD_HZ - 0.005:
            self._herd_t = now
            for pid, p in self.players.items():
                if pid:
                    self._to(p["addr"], {"t": "herd", "seq": self.seq, "at": self.herd_at, "h": self.herd})

    def _handle(self, msg, addr, now):
        t = msg["t"]
        if self.role == "host":
            if t == "hello":
                pid = self._id_for(addr)
                if pid is None:
                    if len(self.players) >= MAX_PLAYERS:
                        self._to(addr, {"t": "full"})
                        return
                    pid = max([0] + list(self.players)) + 1
                    self.players[pid] = {"addr": addr, "seen": now, "seq": 0, "state": None}
                    self.events.append(("joined", pid))
                if isinstance(msg.get("name"), str):
                    self.names[pid] = msg["name"][:24]
                # (somebody on Steam comes back with the address they had: they count from 1 again, and before we've missed
                # them, every place they sent would have looked older than the last)
                self.players[pid].update(seq=0, seen=now)
                self._to(addr, {"t": "welcome", "id": pid})
            elif t == "state":
                pid = self._id_for(addr)
                seq = msg.get("seq")
                if pid is None or pid != msg.get("id") or not isinstance(seq, int) or not isinstance(msg.get("s"), dict):
                    return
                p = self.players[pid]
                if seq <= p["seq"]:
                    return                   # out of order: an older position than we have
                p.update(seq=seq, seen=now, state=clean_state(msg["s"]))
            elif t == "bye":
                pid = self._id_for(addr)
                if pid:
                    del self.players[pid]
                    self.events.append(("left", pid))
            return
        # join side: only listen to the host
        if addr != self.server:
            return
        self.last_heard = now
        if t == "welcome" and isinstance(msg.get("id"), int):
            if self.my_id is None:
                self.events.append(("connected", msg["id"]))
            self.my_id = msg["id"]
        elif t == "full":
            self.events.append(("full", None))
        elif t == "text" and isinstance(msg.get("x"), dict) and isinstance(msg.get("seq"), int):
            if msg["seq"] <= self._text_seq:
                return                       # out of order: older words than we have
            self._text_seq = msg["seq"]
            self.text = clean_text(msg["x"])
            if self.game is not None:
                self.game.update(self.text)
        elif t == "herd" and isinstance(msg.get("seq"), int):
            h, at = clean_herd(msg.get("h")), clean_ms(msg.get("at"))
            if msg["seq"] > self._herd_seq and h is not None and at is not None:
                self._herd_seq, self.herd, self.herd_at = msg["seq"], h, at
        elif t == "world" and isinstance(msg.get("p"), dict):
            if isinstance(msg.get("g"), dict):
                self.game, self.game_at = clean_game(msg["g"]), clean_ms(msg.get("at"))
                if self.text:
                    self.game.update(self.text)
            seen = set()
            for k, st in msg["p"].items():
                try:
                    pid = int(k)
                except ValueError:
                    continue
                if pid == self.my_id or not isinstance(st, dict):
                    continue
                seen.add(pid)
                if pid not in self.players:
                    self.events.append(("joined", pid))
                self.players[pid] = {"state": clean_state(st), "seen": now}
                self.names[pid] = self.players[pid]["state"].get("name", "")
            for pid in [p for p in self.players if p not in seen]:
                del self.players[pid]
                self.events.append(("left", pid))
        elif t == "bye":
            self.events.append(("host_left", None))
            self.players.clear()
            self.my_id = None

    def _id_for(self, addr):
        for pid, p in self.players.items():
            if p.get("addr") == addr:
                return pid
        return None

    def _expire(self, now):
        if self.role == "host":
            for pid in [pid for pid, p in self.players.items() if pid != 0 and now - p["seen"] > TIMEOUT]:
                del self.players[pid]
                self.events.append(("left", pid))
        elif self.my_id is not None and self.last_heard is not None and now - self.last_heard > TIMEOUT:
            self.players.clear()
            self.my_id = None
            self.events.append(("host_lost", None))
