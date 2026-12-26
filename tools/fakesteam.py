"""A pretend Steam, for trying the co-op invites without the real one (tools/test_steam.py, tools/steamcheck.py).

World is Steam's side: accounts who are all friends, lobbies, invites, and the post. Lib is Valve's library as one
account's copy of the game would load it: real C function pointers, called through ctypes like the real thing's, that
write into the caller's memory at the offsets Valve's compiler puts things at. (Those numbers came from compiling the
SDK's own headers, for both packings, and not from breakowt/steamlink.py, or they'd prove nothing.) It's fussier than
Steam where Steam only misbehaves: a note not put back, a packet not let go of or the wrong size asked for is written
down in Lib.wrong.

Two games on one computer share a World through serve() and Far, over loopback.
"""
from __future__ import annotations

import base64
import ctypes as ct
import json
import socket
import socketserver
import struct
import sys
import threading

SMALL = sys.platform != "win32"
CREATED = "<iQ" if SMALL else "<i4xQ"
ENTERED = "<QIB3xI" if SMALL else "<QIB3xI4x"
PACKET = 216
APP = 480


class World:
    def __init__(self, app=APP):
        self.app = app
        self.who = {}           # id -> {"name", "mood", "notes": [[kind, base64]], "mail": [[from, base64]], "lobby"}
        self.lobbies = {}
        self.met = set()        # (a, b): a's willing to hear b
        self.held = {}          # (to, from) -> packets waiting for that
        self.answers = {}
        self.n = 1000
        self.down = False       # Steam can't be reached
        self.no_answer = False  # ... or never says

    def arrive(self, who, name, mood=1):
        self.who[who] = {"name": name, "mood": mood, "notes": [], "mail": [], "lobby": 0, "in": True}

    def be(self, who, **kw):
        self.who[who].update(kw)

    def set(self, **kw):
        self.__dict__.update(kw)

    def _note(self, who, kind, body):
        self.who[who]["notes"].append([kind, base64.b64encode(body).decode()])

    def _answer(self, who, kind, body):
        self.n += 1
        self.answers[self.n] = [kind, base64.b64encode(body).decode(), self.down]
        if not self.no_answer:
            self._note(who, 703, struct.pack("<QiI", self.n, kind, len(body)))
        return self.n

    def create(self, who, kind, most):
        self.n += 1
        lobby = 109775240000000000 + self.n
        if self.down:
            return self._answer(who, 513, struct.pack(CREATED, 3, 0))
        if not self.no_answer:
            self.lobbies[lobby] = {"owner": who, "in": [who], "data": {}, "most": most, "kind": kind}
            self.who[who]["lobby"] = lobby
        call = self._answer(who, 513, struct.pack(CREATED, 1, lobby))
        if not self.no_answer:
            self._note(who, 504, struct.pack(ENTERED, lobby, 0, 0, 1))      # (you're in your own at once, and told so)
        return call

    def join(self, who, lobby):
        b = self.lobbies.get(lobby)
        how = 2 if b is None else 4 if len(b["in"]) >= b["most"] else 1
        if how == 1 and not self.down and not self.no_answer:
            b["in"].append(who)
            self.who[who]["lobby"] = lobby
        body = struct.pack(ENTERED, lobby, 0, 0, how)
        call = self._answer(who, 504, body)
        if not self.down and not self.no_answer:
            self._note(who, 504, body)          # (Steam says so twice)
        return call

    def leave(self, who, lobby):
        b = self.lobbies.get(lobby)
        if b is None or who not in b["in"]:
            return
        b["in"].remove(who)
        self.who[who]["lobby"] = 0
        if not b["in"]:
            del self.lobbies[lobby]
        elif b["owner"] == who:
            b["owner"] = b["in"][0]

    def ask(self, who, lobby, friend):
        if friend not in self.who or lobby not in self.lobbies or who not in self.lobbies[lobby]["in"]:
            return False
        self._note(friend, 503, struct.pack("<QQQ", who, lobby, self.app))
        return True

    def accept(self, who, lobby, friend=0):
        """They've pressed Join Game in Steam."""
        self._note(who, 333, struct.pack("<QQ", lobby, friend))

    def lobby(self, lobby):
        return self.lobbies.get(lobby) or {"owner": 0, "in": [], "data": {}, "most": 0}

    def write(self, who, lobby, k, v):
        b = self.lobbies.get(lobby)
        if b is None or b["owner"] != who:
            return False
        b["data"][k] = v
        return True

    def post(self, who, to, data):
        self.met.add((who, to))
        if to not in self.who:
            return 1
        if (to, who) in self.met:
            self.who[to]["mail"].append([who, data])
        else:
            q = self.held.setdefault((to, who), [])
            q.append(data)
            if len(q) % 10 == 1:                # (it asks again every so often)
                self._note(to, 1251, struct.pack("<iiQ120x", 16, 8, who))
        return 1

    def let_in(self, who, other):
        self.met.add((who, other))
        for data in self.held.pop((who, other), []):
            self.who[who]["mail"].append([other, data])
        return True

    def hang_up(self, who, other):
        self.met -= {(who, other), (other, who)}
        self.held.pop((who, other), None)
        return True

    def notes(self, who):
        out, self.who[who]["notes"] = self.who[who]["notes"], []
        return out

    def mail(self, who, most):
        q = self.who[who]["mail"]
        out, self.who[who]["mail"] = q[:most], q[most:]
        return out

    def answer(self, call):
        return self.answers.get(call)

    def people(self):
        return [[w, d["name"], d["mood"], d["lobby"], d["in"]] for w, d in self.who.items()]


def serve(world):
    """Let other programs on this computer at the world: gives the port."""
    lock = threading.Lock()

    class One(socketserver.StreamRequestHandler):
        def handle(self):
            try:
                for line in self.rfile:
                    name, args, kw = json.loads(line)
                    with lock:
                        out = getattr(world, name)(*args, **kw)
                    self.wfile.write(json.dumps(out).encode() + b"\n")
            except ConnectionError:
                pass            # (that copy's shut)

    class Many(socketserver.ThreadingTCPServer):
        daemon_threads = True
    srv = Many(("127.0.0.1", 0), One)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv.server_address[1]


class Far:
    """A World in another program."""

    def __init__(self, port):
        self._sock = socket.create_connection(("127.0.0.1", port))
        self._sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self._file = self._sock.makefile("rwb")

    def __getattr__(self, name):
        def ask(*args, **kw):
            self._file.write(json.dumps([name, args, kw]).encode() + b"\n")
            self._file.flush()
            return json.loads(self._file.readline())
        return ask


P, S, B, I, U32, U64 = ct.c_void_p, ct.c_char_p, ct.c_bool, ct.c_int, ct.c_uint32, ct.c_uint64
PARTS = {"SteamAPI_SteamUser_v023": 1, "SteamAPI_SteamFriends_v018": 2, "SteamAPI_SteamUtils_v011": 3,
         "SteamAPI_SteamMatchmaking_v009": 4, "SteamAPI_SteamNetworkingMessages_SteamAPI_v002": 5,
         "SteamAPI_SteamNetworkingUtils_SteamAPI_v004": 6}


class Lib:
    """The library, as `me`'s copy of the game loads it. closed: Steam isn't running."""

    def __init__(self, world, me, closed=False):
        self.world, self.me, self.closed = world, me, closed
        self.wrong = []             # things the real one would have punished
        self.up = False
        self.notes, self.out = [], None
        self.loose = {}             # packets handed over and not let go of yet
        self.words = {}
        self.sent = 0
        for name, part in PARTS.items():
            self._add(name, P, [], lambda part=part: part if self.up else None)
        add = self._add
        add("SteamAPI_InitFlat", I, [P], self._init)
        add("SteamAPI_Shutdown", None, [], self._stop)
        add("SteamAPI_RestartAppIfNecessary", B, [U32], lambda app: False)
        add("SteamAPI_GetHSteamPipe", ct.c_int32, [], lambda: 7)
        add("SteamAPI_ManualDispatch_Init", None, [], lambda: None)
        add("SteamAPI_ManualDispatch_RunFrame", None, [ct.c_int32], self._run)
        add("SteamAPI_ManualDispatch_GetNextCallback", B, [ct.c_int32, P], self._next)
        add("SteamAPI_ManualDispatch_FreeLastCallback", None, [ct.c_int32], self._free)
        add("SteamAPI_ManualDispatch_GetAPICallResult", B, [ct.c_int32, U64, P, I, I, P], self._result)
        a = "SteamAPI_ISteam"
        add(a + "User_GetSteamID", U64, [P], self._of(1, lambda: self.me))
        add(a + "Utils_GetAppID", U32, [P], self._of(3, lambda: APP))
        add(a + "Friends_GetPersonaName", P, [P], self._of(2, lambda: self._word(self._name(self.me))))
        add(a + "Friends_GetFriendCount", I, [P, I], self._of(2, lambda f: len(self._friends()) if f == 4 else -1))
        add(a + "Friends_GetFriendByIndex", U64, [P, I, I], self._of(2, lambda i, f: self._friends()[i][0]))
        add(a + "Friends_GetFriendPersonaName", P, [P, U64], self._of(2, lambda w: self._word(self._name(w))))
        add(a + "Friends_GetFriendPersonaState", I, [P, U64],
            self._of(2, lambda w: next((p[2] for p in self.people if p[0] == w), 0)))
        add(a + "Friends_GetFriendGamePlayed", B, [P, U64, P], self._of(2, self._playing))
        add(a + "Matchmaking_CreateLobby", U64, [P, I, I], self._of(4, lambda k, n: self.world.create(self.me, k, n)))
        add(a + "Matchmaking_JoinLobby", U64, [P, U64], self._of(4, lambda b: self.world.join(self.me, b)))
        add(a + "Matchmaking_LeaveLobby", None, [P, U64], self._of(4, lambda b: self.world.leave(self.me, b)))
        add(a + "Matchmaking_InviteUserToLobby", B, [P, U64, U64], self._of(4, lambda b, w: self.world.ask(self.me, b, w)))
        add(a + "Matchmaking_GetNumLobbyMembers", I, [P, U64], self._of(4, lambda b: len(self.world.lobby(b)["in"])))
        add(a + "Matchmaking_GetLobbyMemberByIndex", U64, [P, U64, I], self._of(4, self._member))
        add(a + "Matchmaking_GetLobbyOwner", U64, [P, U64], self._of(4, lambda b: self.world.lobby(b)["owner"]))
        add(a + "Matchmaking_GetLobbyData", P, [P, U64, S],
            self._of(4, lambda b, k: self._word(self.world.lobby(b)["data"].get(k.decode(), ""))))
        add(a + "Matchmaking_SetLobbyData", B, [P, U64, S, S],
            self._of(4, lambda b, k, v: self.world.write(self.me, b, k.decode(), v.decode())))
        add(a + "NetworkingUtils_InitRelayNetworkAccess", None, [P], self._of(6, lambda: None))
        add(a + "NetworkingMessages_SendMessageToUser", I, [P, P, P, U32, I, I], self._of(5, self._send))
        add(a + "NetworkingMessages_ReceiveMessagesOnChannel", I, [P, I, P, I], self._of(5, self._receive))
        add(a + "NetworkingMessages_AcceptSessionWithUser", B, [P, P],
            self._of(5, lambda w: self.world.let_in(self.me, self._id(w))))
        add(a + "NetworkingMessages_CloseSessionWithUser", B, [P, P],
            self._of(5, lambda w: self.world.hang_up(self.me, self._id(w))))
        add("SteamAPI_SteamNetworkingMessage_t_Release", None, [P], self._let_go)
        self.people = []

    def _add(self, name, back, args, fn):
        setattr(self, name, ct.CFUNCTYPE(back, *args)(fn))

    def _of(self, part, fn):
        """A function that has to be handed the part of Steam it belongs to."""
        def call(this, *args):
            if this != part or not self.up:
                self.wrong.append(f"called part {part} with {this}")
            return fn(*args)
        return call

    def _word(self, s):
        """(Steam's own copy of some text, which lasts)"""
        b = self.words.setdefault(s, ct.create_string_buffer(s.encode()))
        return ct.addressof(b)

    def _init(self, why):
        if self.closed:
            ct.memmove(why, b"Steam isn't running\0", 20)
            return 2
        self.up = True
        self.people = self.world.people()
        return 0

    def _stop(self):
        self.up = False

    def _run(self, pipe):
        self.people = self.world.people()
        self.notes += [(k, base64.b64decode(b)) for k, b in self.world.notes(self.me)]

    def _next(self, pipe, into):
        if self.out is not None:
            self.wrong.append("asked for a note before putting the last one back")
        if not self.notes:
            return False
        kind, body = self.notes.pop(0)
        self.out = ct.create_string_buffer(body, len(body))
        raw = struct.pack("<iiQi", 1, kind, ct.addressof(self.out), len(body))
        ct.memmove(into, raw, len(raw))
        return True

    def _free(self, pipe):
        if self.out is not None:
            ct.memset(self.out, 0xEE, len(self.out))        # (whoever's still reading it gets rubbish)
        self.out = None

    def _result(self, pipe, call, into, size, kind, failed):
        got = self.world.answer(call)
        body = base64.b64decode(got[1]) if got else b""
        if got is None or got[0] != kind or len(body) != size:
            self.wrong.append(f"answer {call} asked for as {kind}, {size} bytes")
            return False
        ct.memmove(into, body, size)
        ct.memmove(failed, b"\x01" if got[2] else b"\x00", 1)
        return True

    def _friends(self):
        return [p for p in self.people if p[0] != self.me]

    def _name(self, who):
        return next((p[1] for p in self.people if p[0] == who), "[unknown]")

    def _member(self, lobby, i):
        m = self.world.lobby(lobby)["in"]
        return m[i] if 0 <= i < len(m) else 0

    def _playing(self, who, into):
        p = next((p for p in self.people if p[0] == who), None)
        if p is None or not p[2] or not p[4]:
            return False
        ct.memmove(into, struct.pack("<QIHHQ", APP, 0, 0, 0, p[3]), 24)
        return True

    def _id(self, who):
        kind, size, sid = struct.unpack("<iiQ", ct.string_at(who, 16))
        if (kind, size) != (16, 8):
            self.wrong.append(f"somebody of kind {kind}, {size} bytes")
        return sid

    def _send(self, who, data, size, how, channel):
        if how != 33 or channel != 0:
            self.wrong.append(f"sent with {how} on {channel}")
        self.sent += 1
        return self.world.post(self.me, self._id(who), base64.b64encode(ct.string_at(data, size)).decode())

    def _receive(self, channel, into, most):
        got = self.world.mail(self.me, most)
        for i, (who, data) in enumerate(got):
            raw = base64.b64decode(data)
            body = ct.create_string_buffer(raw, len(raw))
            head = struct.pack("<Qii", ct.addressof(body), len(raw), 0) + struct.pack("<iiQ120x", 16, 8, who)
            packet = ct.create_string_buffer(head, PACKET)
            at = ct.addressof(packet)
            self.loose[at] = (packet, body)
            ct.memmove(into + 8 * i, struct.pack("<Q", at), 8)
        return len(got)

    def _let_go(self, packet):
        if self.loose.pop(packet, None) is None:
            self.wrong.append("let go of a packet that wasn't one")
