"""Multiplayer prototype, the network half: who is in the game and where they are. No engine imports,
so it can be tested on its own (tools/test_net.py).

Shape: one player hosts, up to three join. Everyone sends their own cow's state to the host about 20
times a second over UDP; the host keeps the table of players and sends each one everybody else's
latest state. A state is tiny (position, facing, speed, a few flags, which day they're on), so this
is a few KB/s. UDP because a late position is worthless: we only ever want the newest one, and a lost
packet is replaced 50 ms later.

What this does NOT share: the story. Each player still plays their own Seven Days on their own
machine (their own farmer, herd, dialogue, saves). This layer only lets you see the other cows walking
around the same farm. That's the honest first step; see MULTIPLAYER.md for what real co-op would take.
"""
from __future__ import annotations

import json
import socket
import time

PROTOCOL = 1
DEFAULT_PORT = 47474
MAX_PLAYERS = 4
SEND_HZ = 20.0
TIMEOUT = 5.0          # a player we haven't heard from in this long has left
MAX_PACKET = 1400

# what each player's state carries; anything else in a packet is ignored
STATE_KEYS = ("x", "y", "z", "yaw", "spd", "crouch", "gallop", "bell", "disguise", "day", "name")


def clean_state(d):
    """Keep only known keys with sane types, so a bad packet can't put junk into the game."""
    out = {}
    for k in ("x", "y", "z", "yaw", "spd"):
        v = d.get(k)
        if isinstance(v, (int, float)) and v == v and abs(v) < 1e5:
            out[k] = float(v)
    for k in ("crouch", "gallop", "bell", "disguise"):
        if k in d:
            out[k] = bool(d[k])
    if isinstance(d.get("day"), int):
        out["day"] = d["day"]
    if isinstance(d.get("name"), str):
        out["name"] = d["name"][:24]
    return out


def encode(msg):
    return json.dumps(msg, separators=(",", ":")).encode("utf-8")


def decode(data):
    try:
        msg = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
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

    clock is injectable for tests."""

    def __init__(self, role, addr=("0.0.0.0", DEFAULT_PORT), name="cow", clock=time.monotonic):
        if role not in ("host", "join"):
            raise ValueError(role)
        self.role = role
        self.name = name
        self.clock = clock
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setblocking(False)
        if role == "host":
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
        if role == "host":
            self.players[0] = {"addr": None, "seen": clock(), "seq": 0, "state": None}
        self.events = []                   # ("joined"/"left"/"full", id) for the game to show
        self.last_heard = None

    # ---------------------------------------------------------------- public
    @property
    def connected(self):
        return self.role == "host" or self.my_id is not None

    def set_local(self, state):
        self.local = clean_state(state)
        self.local["name"] = self.name

    def peers(self):
        """id -> state for everyone but me."""
        return {pid: p["state"] for pid, p in self.players.items() if pid != self.my_id and p.get("state")}

    def poll(self):
        now = self.clock()
        for _ in range(64):
            try:
                data, addr = self.sock.recvfrom(MAX_PACKET)
            except (BlockingIOError, InterruptedError):
                break
            except ConnectionResetError:     # Windows: the other end went away
                continue
            msg = decode(data)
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
            self._to(p["addr"], {"t": "world", "seq": self.seq, "you": pid, "p": others})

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
                self._to(addr, {"t": "welcome", "id": pid})
            elif t == "state":
                pid = self._id_for(addr)
                seq = msg.get("seq")
                if pid is None or pid != msg.get("id") or not isinstance(seq, int):
                    return
                p = self.players[pid]
                if seq <= p["seq"]:
                    return                   # out of order: an older position than we have
                p.update(seq=seq, seen=now, state=clean_state(msg.get("s") or {}))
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
        elif t == "world" and isinstance(msg.get("p"), dict):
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
