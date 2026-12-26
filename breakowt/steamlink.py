"""Steam, the half with no game in it: a co-op game your friends can be invited into, and the packets carried through
Steam's own servers instead of straight between two houses (so nobody's router has a say).

It talks to Valve's library (steam_api64.dll, libsteam_api.dylib) through its plain C functions. The library isn't in
this repository and isn't ours to put there: only a copy built for Steam has it (tools/build_app.py --steam), and
without it start() gives None and the game's exactly as it was. STEAM.md says how it's set up and tried.

A co-op game on Steam is a "lobby" of up to four that only friends can see. Everybody in it sends their packets to the
host by Steam ID; a Line does that while looking like the UDP socket netproto.NetCore is used to, and a Both is a host's
two at once, so that the join codes go on working beside it.

No engine imports: tools/test_steam.py runs all of it against a pretend Steam (tools/fakesteam.py).
"""
from __future__ import annotations

import ctypes as ct
import os
import sys
import time
import traceback
from collections import deque
from pathlib import Path

APP_ID = 0              # the game's own number on Steam, once it has a page there (Steam gives it out)

LIBRARY = {"win32": "steam_api64.dll", "darwin": "libsteam_api.dylib"}.get(sys.platform, "libsteam_api.so")
SEATS = 4
FRIENDS_ONLY = 1        # (a kind of lobby: friends can see it and join it, and so can anyone who's been asked)
FRIEND = 4              # (which people to list: the ones who've said yes to being friends)
AT_ONCE, RETRY = 1, 32  # how a packet's sent: don't wait to fill a bigger one, and pick up again after a break
CHANNEL = 0
MOST = 32               # packets taken in one go
WAIT = 12.0             # seconds Steam gets to answer before we stop waiting
INVITED = 600.0         # ... and how long an invite's offered for
HANG = 1.0              # a goodbye gets this long to leave before the line's really shut
HERE, BUSY, AWAY = "online", "busy", "away"
MOODS = {1: HERE, 2: BUSY, 3: AWAY, 4: AWAY, 5: HERE, 6: HERE}      # (0's offline, 7 never comes)

u64, i32, u32 = ct.c_uint64, ct.c_int32, ct.c_uint32
_PACK = 8 if sys.platform == "win32" else 4     # how tightly Valve's compiler packs what it hands over


def _shape(name, fields, pack=_PACK):
    return type(name, (ct.Structure,), {"_pack_": pack, "_layout_": "ms", "_fields_": fields})


Note = _shape("Note", [("user", i32), ("kind", i32), ("body", ct.c_void_p), ("size", i32)])
Answered = _shape("Answered", [("call", u64), ("kind", i32), ("size", u32)])
Created = _shape("Created", [("result", i32), ("lobby", u64)])
Entered = _shape("Entered", [("lobby", u64), ("may", u32), ("locked", ct.c_uint8), ("response", u32)])
Invite = _shape("Invite", [("who", u64), ("lobby", u64), ("game", u64)])
Wanted = _shape("Wanted", [("lobby", u64), ("who", u64)])
Playing = _shape("Playing", [("game", u64), ("ip", u32), ("port", ct.c_uint16), ("query", ct.c_uint16), ("lobby", u64)])
Who = _shape("Who", [("kind", i32), ("size", i32), ("id", u64), ("rest", ct.c_uint8 * 120)], 1)
Packet = _shape("Packet", [("data", ct.c_void_p), ("size", i32), ("conn", u32), ("who", Who), ("to_us", ct.c_int64)])
# what Steam tells us about, by number
ANSWERED, WANTED, INVITE, ENTERED, CREATED, KNOCK = 703, 333, 503, 504, 513, 1251
SHAPES = {ANSWERED: Answered, WANTED: Wanted, INVITE: Invite, ENTERED: Entered, CREATED: Created, KNOCK: Who}
STEAM_ID = 16           # (the kind of Who that's a Steam account)

_me, _str, _flag, _int = ct.c_void_p, ct.c_char_p, ct.c_bool, ct.c_int
_who = ct.POINTER(Who)
# every function we call: what comes back, what goes in
FUNCTIONS = {
    "SteamAPI_InitFlat": (_int, [ct.c_char_p]),
    "SteamAPI_Shutdown": (None, []),
    "SteamAPI_RestartAppIfNecessary": (_flag, [u32]),
    "SteamAPI_GetHSteamPipe": (i32, []),
    "SteamAPI_ManualDispatch_Init": (None, []),
    "SteamAPI_ManualDispatch_RunFrame": (None, [i32]),
    "SteamAPI_ManualDispatch_GetNextCallback": (_flag, [i32, ct.POINTER(Note)]),
    "SteamAPI_ManualDispatch_FreeLastCallback": (None, [i32]),
    "SteamAPI_ManualDispatch_GetAPICallResult": (_flag, [i32, u64, ct.c_void_p, _int, _int, ct.POINTER(_flag)]),
    "SteamAPI_ISteamUser_GetSteamID": (u64, [_me]),
    "SteamAPI_ISteamUtils_GetAppID": (u32, [_me]),
    "SteamAPI_ISteamFriends_GetPersonaName": (_str, [_me]),
    "SteamAPI_ISteamFriends_GetFriendCount": (_int, [_me, _int]),
    "SteamAPI_ISteamFriends_GetFriendByIndex": (u64, [_me, _int, _int]),
    "SteamAPI_ISteamFriends_GetFriendPersonaName": (_str, [_me, u64]),
    "SteamAPI_ISteamFriends_GetFriendPersonaState": (_int, [_me, u64]),
    "SteamAPI_ISteamFriends_GetFriendGamePlayed": (_flag, [_me, u64, ct.POINTER(Playing)]),
    "SteamAPI_ISteamMatchmaking_CreateLobby": (u64, [_me, _int, _int]),
    "SteamAPI_ISteamMatchmaking_JoinLobby": (u64, [_me, u64]),
    "SteamAPI_ISteamMatchmaking_LeaveLobby": (None, [_me, u64]),
    "SteamAPI_ISteamMatchmaking_InviteUserToLobby": (_flag, [_me, u64, u64]),
    "SteamAPI_ISteamMatchmaking_GetNumLobbyMembers": (_int, [_me, u64]),
    "SteamAPI_ISteamMatchmaking_GetLobbyMemberByIndex": (u64, [_me, u64, _int]),
    "SteamAPI_ISteamMatchmaking_GetLobbyOwner": (u64, [_me, u64]),
    "SteamAPI_ISteamMatchmaking_GetLobbyData": (_str, [_me, u64, _str]),
    "SteamAPI_ISteamMatchmaking_SetLobbyData": (_flag, [_me, u64, _str, _str]),
    "SteamAPI_ISteamNetworkingUtils_InitRelayNetworkAccess": (None, [_me]),
    "SteamAPI_ISteamNetworkingMessages_SendMessageToUser": (_int, [_me, _who, ct.c_char_p, u32, _int, _int]),
    "SteamAPI_ISteamNetworkingMessages_ReceiveMessagesOnChannel": (_int, [_me, _int, ct.POINTER(ct.POINTER(Packet)), _int]),
    "SteamAPI_ISteamNetworkingMessages_AcceptSessionWithUser": (_flag, [_me, _who]),
    "SteamAPI_ISteamNetworkingMessages_CloseSessionWithUser": (_flag, [_me, _who]),
    "SteamAPI_SteamNetworkingMessage_t_Release": (None, [ct.POINTER(Packet)]),
}
# the parts of Steam those belong to, each fetched by name and version. A library has the versions its SDK came with, so
# take the newest there is: the functions above have been the same through all of these
PARTS = {"ISteamUser": ("SteamAPI_SteamUser_v0{}", 20, 29), "ISteamUtils": ("SteamAPI_SteamUtils_v0{}", 10, 19),
         "ISteamFriends": ("SteamAPI_SteamFriends_v0{}", 17, 25),
         "ISteamMatchmaking": ("SteamAPI_SteamMatchmaking_v0{:02d}", 9, 15),
         "ISteamNetworkingUtils": ("SteamAPI_SteamNetworkingUtils_SteamAPI_v0{:02d}", 3, 9),
         "ISteamNetworkingMessages": ("SteamAPI_SteamNetworkingMessages_SteamAPI_v0{:02d}", 2, 6)}


def bind(lib):
    """The library's functions, told what they take. Raises AttributeError if it hasn't got one."""
    fn = {}
    for name, (back, args) in FUNCTIONS.items():
        f = getattr(lib, name)
        f.restype, f.argtypes = back, args
        fn[name] = f
    for part, (name, oldest, newest) in PARTS.items():
        for v in range(newest, oldest - 1, -1):
            f = getattr(lib, name.format(v), None)
            if f is not None:
                break
        else:
            raise AttributeError(f"no {part}")
        f.restype, f.argtypes = ct.c_void_p, []
        fn[part] = f
    return fn


def find_library():
    """Where Valve's library is, if this copy has one: beside a packaged game, or where BREAKOWT_STEAM_LIB says."""
    places = [os.environ.get("BREAKOWT_STEAM_LIB")]
    if getattr(sys, "frozen", False):
        places.append(str(Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)) / LIBRARY))
    return next((p for p in places if p and Path(p).is_file()), None)


def load():
    p = find_library()
    return ct.CDLL(p) if p else None


def lobby_in(argv):
    """The lobby in "+connect_lobby 109775...", which is how Steam starts the game when an invite's accepted with it shut,
    and the arguments without it."""
    out, lobby = [], None
    it = iter(argv)
    for a in it:
        if a == "+connect_lobby":
            n = next(it, "")
            lobby = int(n) if n.isdigit() else None
        else:
            out.append(a)
    return lobby, out


class Steam:
    """Steam while the game's running. update() every frame; what's happened comes out of take()."""

    def __init__(self, fn, clock=time.monotonic):
        self.fn = fn
        self.clock = clock
        self.pipe = fn["SteamAPI_GetHSteamPipe"]()
        fn["SteamAPI_ManualDispatch_Init"]()
        self.at = {part: fn[part]() for part in PARTS}
        if not all(self.at.values()):
            raise OSError("part of Steam is missing")
        self.me = self._call("ISteamUser", "GetSteamID")
        self.name = self._say(self._call("ISteamFriends", "GetPersonaName"))
        self.app = self._call("ISteamUtils", "GetAppID")
        self._call("ISteamNetworkingUtils", "InitRelayNetworkAccess")   # (takes a few seconds: do it before anyone's waiting)
        self.line = None        # the co-op game we're in, if it's on Steam
        self.wants = None       # (a lobby we've asked to get into, since when)
        self.opened = None      # (a line whose lobby's being made, since when)
        self.stray = []         # lobbies that turned up after we'd stopped wanting them: left as soon as they answer
        self.events = []
        self.invites = {}       # lobby -> (who asked, when)
        self.hanging = []       # (when, who): lines to shut once the goodbye's gone

    # ---------------------------------------------------------------- calling it
    def _call(self, part, name, *args):
        return self.fn[f"SteamAPI_{part}_{name}"](self.at[part], *args)

    @staticmethod
    def _say(b):
        return (b or b"").decode("utf-8", "replace")

    @staticmethod
    def _who(sid):
        w = Who()
        w.kind, w.size, w.id = STEAM_ID, 8, sid
        return ct.byref(w)

    # ---------------------------------------------------------------- every frame
    def update(self):
        self.fn["SteamAPI_ManualDispatch_RunFrame"](self.pipe)
        note = Note()
        for _ in range(200):
            if not self.fn["SteamAPI_ManualDispatch_GetNextCallback"](self.pipe, ct.byref(note)):
                break
            try:
                self._heard(note.kind, note.body, note.size)
            finally:
                self.fn["SteamAPI_ManualDispatch_FreeLastCallback"](self.pipe)
        now = self.clock()
        if self.opened is not None and now - self.opened[1] > WAIT:
            self.opened = None
            self.events.append(("closed", "Steam didn't answer"))
        if self.wants is not None and now - self.wants[1] > WAIT:
            self.stray.append(self.wants[0])
            self._no("Steam didn't answer. Try again in a minute.")
        for when, who in self.hanging[:]:
            if now >= when:
                self.hanging.remove((when, who))
                self._call("ISteamNetworkingMessages", "CloseSessionWithUser", self._who(who))
        for lobby in [k for k, (_, when) in self.invites.items() if now - when > INVITED]:
            del self.invites[lobby]

    def take(self):
        """What's happened since last time: ("asked", who, lobby) a friend's invited you; ("accept", lobby) you've said
        yes to one, in Steam; ("in", line) you're in a game you asked for; ("no", why) you're not; ("open", line) friends
        can be invited into yours; ("closed", why) they can't."""
        out, self.events = self.events, []
        return out

    def _heard(self, kind, body, size):
        shape = SHAPES.get(kind)
        if shape is None or not body or size < ct.sizeof(shape):
            return
        d = shape.from_buffer_copy(ct.string_at(body, ct.sizeof(shape)))
        if kind == ANSWERED:
            shape = SHAPES.get(d.kind) if d.kind in (ENTERED, CREATED) else None
            if shape is None:
                return
            got, failed = shape(), _flag(False)
            ok = self.fn["SteamAPI_ManualDispatch_GetAPICallResult"](self.pipe, d.call, ct.byref(got), ct.sizeof(got), d.kind,
                                                                     ct.byref(failed))
            if ok and not failed.value:
                self._news(d.kind, got)
            elif d.kind == CREATED and self.opened is not None:
                self.opened = None
                self.events.append(("closed", "Steam couldn't be reached"))
            elif d.kind == ENTERED and self.wants is not None:
                self._no("Steam couldn't be reached.")
        else:
            self._news(kind, d)

    def _news(self, kind, d):
        """(Getting into a lobby is told twice over, as an answer and as news: each of these is happy to hear it again.)"""
        if kind == CREATED:
            if self.opened is None:
                if d.result == 1 and (self.line is None or self.line.lobby != d.lobby):
                    self._leave(d.lobby)            # (they'd stopped hosting before it was ready)
                return
            line, self.opened = self.opened[0], None
            if d.result != 1:
                self.events.append(("closed", f"Steam said no ({d.result})"))
                return
            line.lobby = d.lobby
            for k, v in line.about.items():
                self._call("ISteamMatchmaking", "SetLobbyData", d.lobby, k.encode(), str(v).encode())
            self.events.append(("open", line))
        elif kind == ENTERED:
            if self.wants is None or self.wants[0] != d.lobby:
                if d.lobby in self.stray:
                    self.stray.remove(d.lobby)
                    self._leave(d.lobby)
                return
            if d.response != 1:
                self.invites.pop(d.lobby, None)
                self._no({2: "That game's over.", 4: "That co-op game is full."}.get(
                    d.response, "Steam wouldn't let you into that game."))
                return
            version, self.wants = self.wants[2], None
            self.invites.pop(d.lobby, None)
            theirs = self._say(self._call("ISteamMatchmaking", "GetLobbyData", d.lobby, b"v"))
            host = self._call("ISteamMatchmaking", "GetLobbyOwner", d.lobby)
            if theirs != str(version) or host in (0, self.me):
                self._leave(d.lobby)
                self._no("That game's over." if host in (0, self.me) else
                         "They've got a different version of BREAKOWT. You both need the newest.")
                return
            self._empty()
            self.line = Line(self, d.lobby, host)
            self.events.append(("in", self.line))
        elif kind == INVITE:
            if d.game & 0xFFFFFF == self.app and d.lobby:
                self.invites[d.lobby] = (d.who, self.clock())
                self.events.append(("asked", d.who, d.lobby))
        elif kind == WANTED:
            self.events.append(("accept", d.lobby))
        elif kind == KNOCK and d.kind == STEAM_ID:
            # somebody's first packet. Only for people who are in the game with us: anyone else isn't answered at all
            if self.line is not None and d.id in self.line.people(fresh=True):
                self._call("ISteamNetworkingMessages", "AcceptSessionWithUser", self._who(d.id))

    # ---------------------------------------------------------------- a game of ours, or getting into somebody's
    def host(self, **about):
        """Start a game friends can be asked into: a Line straight away, ("open", line) once Steam's ready for invites.
        about: what a friend's copy can read before it's in ("v": the protocol, which has to be there)."""
        if self.line is not None:
            self.line.close()
        self._empty()
        self.line = Line(self, 0, None, about)
        self.opened = (self.line, self.clock())
        self._call("ISteamMatchmaking", "CreateLobby", FRIENDS_ONLY, SEATS)
        return self.line

    def join(self, lobby, version):
        """Get into a friend's: ("in", line) or ("no", why) comes later. version: the protocol theirs has to be."""
        if self.line is not None:
            self.line.close()
        self.wants = (lobby, self.clock(), version)
        self._call("ISteamMatchmaking", "JoinLobby", lobby)

    def _no(self, why):
        self.wants = None
        self.events.append(("no", why))

    def _leave(self, lobby):
        if lobby:
            self._call("ISteamMatchmaking", "LeaveLobby", lobby)

    def _empty(self):
        """Packets still lying about from the last game."""
        while self.packets():
            pass

    def packets(self):
        """[(who from, what)]: what's come since last time."""
        got = (ct.POINTER(Packet) * MOST)()
        n = self._call("ISteamNetworkingMessages", "ReceiveMessagesOnChannel", CHANNEL, got, MOST)
        out = []
        for p in got[:max(0, n)]:
            m = p.contents
            if m.who.kind == STEAM_ID and m.data and 0 < m.size <= 65535:
                out.append((m.who.id, ct.string_at(m.data, m.size)))
            self.fn["SteamAPI_SteamNetworkingMessage_t_Release"](p)
        return out

    # ---------------------------------------------------------------- friends
    def friends(self):
        """[(who, name, "online" / "busy" / "away", in this game?)] of the ones who aren't offline: whoever's in the game
        first, then whoever's most likely to answer."""
        out = []
        for i in range(self._call("ISteamFriends", "GetFriendCount", FRIEND)):
            who = self._call("ISteamFriends", "GetFriendByIndex", i, FRIEND)
            mood = MOODS.get(self._call("ISteamFriends", "GetFriendPersonaState", who))
            if who and mood:
                out.append((who, self.name_of(who), mood, self._playing(who) is not None))
        return sorted(out, key=lambda f: (not f[3], (HERE, BUSY, AWAY).index(f[2]), f[1].casefold()))

    def name_of(self, who):
        return self._say(self._call("ISteamFriends", "GetFriendPersonaName", who))

    def _playing(self, who):
        """The lobby a friend's in (0: none) if they're playing this game, else None."""
        p = Playing()
        if self._call("ISteamFriends", "GetFriendGamePlayed", who, ct.byref(p)) and p.game & 0xFFFFFF == self.app:
            return p.lobby
        return None

    def games(self):
        """[(lobby, whose)]: friends' games you could walk into, the ones you've been asked to first."""
        out = {lobby: who for lobby, (who, _) in sorted(self.invites.items(), key=lambda kv: -kv[1][1])}
        for i in range(self._call("ISteamFriends", "GetFriendCount", FRIEND)):
            who = self._call("ISteamFriends", "GetFriendByIndex", i, FRIEND)
            lobby = self._playing(who)
            if lobby:
                out.setdefault(lobby, who)
        return list(out.items())

    def invite(self, who):
        """Ask a friend into the game we're in. False if Steam won't."""
        return bool(self.line is not None and self.line.lobby
                    and self._call("ISteamMatchmaking", "InviteUserToLobby", self.line.lobby, who))

    def stop(self):
        """The game's shutting. A goodbye that's only just been said gets a moment to go out."""
        if self.line is not None:
            self.line.close()
        if self.hanging:
            until = self.clock() + 0.15
            while self.clock() < until:
                self.fn["SteamAPI_ManualDispatch_RunFrame"](self.pipe)
                time.sleep(0.01)
        self.fn["SteamAPI_Shutdown"]()


class Line:
    """A co-op game's packets by way of Steam, in the shape of the UDP socket NetCore has. An address is ("steam", who).
    A guest only ever hears the host, and a host only the people who are in the lobby."""

    def __init__(self, steam, lobby, host, about=None):
        self.steam = steam
        self.lobby = lobby          # (a host's is 0 till Steam's made it)
        self.host = ("steam", host) if host else None
        self.about = about or {}
        self.came = deque()
        self.met = set()
        self._people, self._people_t = set(), -1e9
        self.shut = False

    def people(self, fresh=False):
        """Everyone in the game with us, by Steam ID."""
        s = self.steam
        now = s.clock()
        if self.lobby and (fresh or now - self._people_t > 0.5):
            self._people_t = now
            n = s._call("ISteamMatchmaking", "GetNumLobbyMembers", self.lobby)
            self._people = {s._call("ISteamMatchmaking", "GetLobbyMemberByIndex", self.lobby, i) for i in range(n)} - {0, s.me}
        return self._people

    def recvfrom(self, most=65535):
        if self.shut:
            raise BlockingIOError
        if not self.came:
            for who, data in self.steam.packets():
                if ("steam", who) == self.host if self.host else who in self.people():
                    self.came.append((data, ("steam", who)))
        if not self.came:
            raise BlockingIOError
        return self.came.popleft()

    def sendto(self, data, addr):
        if self.shut or addr[0] != "steam":
            return 0
        if addr[1] not in self.met:
            self.met.add(addr[1])       # (back already? Then the last game's line to them isn't to be shut under this one)
            self.steam.hanging = [h for h in self.steam.hanging if h[1] != addr[1]]
        self.steam._call("ISteamNetworkingMessages", "SendMessageToUser", self.steam._who(addr[1]), data, len(data),
                         AT_ONCE | RETRY, CHANNEL)
        return len(data)

    def close(self):
        if self.shut:
            return
        self.shut = True
        s = self.steam
        s.hanging += [(s.clock() + HANG, who) for who in self.met]
        s._leave(self.lobby)
        if s.line is self:
            s.line = None
        if s.opened is not None and s.opened[0] is self:
            s.opened = None         # (its lobby's left when it turns up: _news)


class Both:
    """A host's two ways in, as one socket: join codes on the UDP one, friends on Steam."""

    def __init__(self, sock, line):
        self.sock, self.line = sock, line

    def recvfrom(self, most):
        try:
            return self.line.recvfrom(most)
        except BlockingIOError:
            return self.sock.recvfrom(most)

    def sendto(self, data, addr):
        return (self.line if addr[0] == "steam" else self.sock).sendto(data, addr)

    def getsockname(self):
        return self.sock.getsockname()

    def close(self):
        self.line.close()
        self.sock.close()


# ------------------------------------------------------------------ the one the game's using
_steam = None


def here():
    """Steam, or None: not a Steam copy, or Steam isn't running."""
    return _steam


def start(lib=None):
    """Find Steam and say hello, before there's a window (Steam draws over the one it sees made). True: this isn't the copy
    Steam started, and it's starting that one now, so get out of its way."""
    global _steam
    try:
        lib = lib or load()
        if lib is None:
            return False
        fn = bind(lib)
        if APP_ID and getattr(sys, "frozen", False) and fn["SteamAPI_RestartAppIfNecessary"](APP_ID):
            return True
        why = ct.create_string_buffer(1024)
        if fn["SteamAPI_InitFlat"](why) != 0:
            print("[breakowt steam] not today:", why.value.decode("utf-8", "replace"), flush=True)
            return False
        _steam = Steam(fn)
        print(f"[breakowt steam] ready, app {_steam.app}", flush=True)
    except (OSError, AttributeError) as e:
        print("[breakowt steam] couldn't be used:", e, flush=True)
        _steam = None
    return False


def update():
    """Every frame. If Steam ever falls over, the game goes on without it."""
    global _steam
    if _steam is not None:
        try:
            _steam.update()
        except OSError:
            traceback.print_exc()
            _steam = None


def stop():
    global _steam
    s, _steam = _steam, None
    if s is not None:
        try:
            s.stop()
        except OSError:
            traceback.print_exc()
