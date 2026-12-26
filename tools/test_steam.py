"""Playing with friends on Steam (breakowt/steamlink.py), against a pretend Steam (tools/fakesteam.py): who can be asked
in, who's heard, and what happens when Steam says no. Two players' worth of the real network code on top of it.
No game engine, no Steam:  python -m unittest tools.test_steam"""
import contextlib
import io
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fakesteam  # noqa: E402
from breakowt import netproto, steamlink  # noqa: E402
from breakowt.netproto import NetCore  # noqa: E402

ALICE, BESS, CLEO, DOT, EVE = (76561190000000001 + i for i in range(5))
V = netproto.PROTOCOL


class Clock:
    t = 100.0

    def __call__(self):
        return self.t


class SteamTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.world = fakesteam.World()
        for who, name in ((ALICE, "Alice"), (BESS, "Bess"), (CLEO, "Cleo"), (DOT, "Dot"), (EVE, "Eve")):
            self.world.arrive(who, name)
        self.libs, self.steams, self.cores = [], {}, []

    def tearDown(self):
        for lib in self.libs:
            self.assertEqual(lib.wrong, [])
            self.assertEqual(lib.loose, {}, "packets never let go of")
        for c in self.cores:
            c.close()

    def steam(self, who):
        lib = fakesteam.Lib(self.world, who)
        self.libs.append(lib)
        fn = steamlink.bind(lib)
        self.assertEqual(fn["SteamAPI_InitFlat"](None), 0)
        s = self.steams[who] = steamlink.Steam(fn, self.clock)
        return s

    def go(self, secs=0.5):
        """Time passes for everybody; what happened, by who it happened to."""
        said = {who: [] for who in self.steams}
        for _ in range(max(1, round(secs / 0.05))):
            self.clock.t += 0.05
            for who, s in self.steams.items():
                s.update()
                said[who] += s.take()
            for c in self.cores:
                c.poll()
        return said

    def host(self, who=ALICE, v=V):
        """who's hosting, on Steam and on UDP both, as coop.begin does it."""
        s = self.steam(who)
        core = NetCore("host", ("127.0.0.1", 0), name=s.name, clock=self.clock)
        core.sock = steamlink.Both(core.sock, s.host(v=v))
        self.cores.append(core)
        self.assertEqual([e[0] for e in self.go()[who]], ["open"])
        return s, core

    def guest(self, who, lobby):
        s = self.steams.get(who) or self.steam(who)
        s.join(lobby, V)
        (what, line), = self.go()[who]
        self.assertEqual(what, "in")
        core = NetCore("join", line.host, name=s.name, clock=self.clock, sock=line)
        self.cores.append(core)
        self.go()
        return s, core

    def test_what_it_knows_about_you(self):
        s = self.steam(BESS)
        self.assertEqual((s.me, s.name, s.app), (BESS, "Bess", fakesteam.APP))

    def test_invited_and_in(self):
        a, host = self.host()
        b = self.steam(BESS)
        self.assertTrue(a.invite(BESS))
        said = self.go()
        self.assertEqual(said[BESS], [("asked", ALICE, a.line.lobby)])
        self.assertEqual(b.games(), [(a.line.lobby, ALICE)])
        b, guest = self.guest(BESS, a.line.lobby)
        self.assertEqual(b.invites, {})
        host.set_local({"x": 1.0, "z": 2.0})
        guest.set_local({"x": 5.0, "z": 6.0})
        self.go()
        self.assertEqual({(p["name"], p["x"]) for p in host.peers().values()}, {("Bess", 5.0)})
        self.assertEqual({(p["name"], p["x"]) for p in guest.peers().values()}, {("Alice", 1.0)})
        self.assertEqual(self.world.lobbies[a.line.lobby]["kind"], 1, "only friends can see it")

    def test_the_join_code_still_works_beside_it(self):
        a, host = self.host()
        self.guest(BESS, a.line.lobby)
        c = NetCore("join", ("127.0.0.1", host.sock.getsockname()[1]), name="Next door", clock=self.clock)
        self.cores.append(c)
        import time
        for _ in range(10):
            self.go(0.1)
            time.sleep(0.005)
        for core in self.cores:
            core.set_local({"x": 1.0, "z": 0.0})
        for _ in range(10):
            self.go(0.1)
            time.sleep(0.005)
        self.assertEqual({p["name"] for p in host.peers().values()}, {"Bess", "Next door"})
        self.assertEqual({p["name"] for p in c.peers().values()}, {"Bess", "Alice"})

    def test_strangers_arent_heard(self):
        a, host = self.host()
        e = self.steam(EVE)
        line = steamlink.Line(e, 0, ALICE)
        for _ in range(12):
            line.sendto(netproto.encode({"t": "hello", "name": "Eve", "v": V}), ("steam", ALICE))
        self.go(1.0)
        self.assertEqual(len(host.players), 1)
        self.assertNotIn((ALICE, EVE), self.world.met)
        # ... nor somebody who was let in once, and has gone since
        self.guest(BESS, a.line.lobby)
        self.assertEqual(len(host.players), 2)
        self.world.leave(BESS, a.line.lobby)
        self.go(netproto.TIMEOUT + 1.0)
        self.assertEqual(len(host.players), 1)

    def test_a_guest_only_hears_the_host(self):
        a, _ = self.host()
        b, guest = self.guest(BESS, a.line.lobby)
        c, _ = self.guest(CLEO, a.line.lobby)
        self.world.met.add((BESS, CLEO))
        c.line.sendto(netproto.encode({"t": "bye", "id": 0, "v": V}), ("steam", BESS))
        self.go()
        self.assertTrue(guest.connected)

    def test_five_dont_fit(self):
        a, _ = self.host()
        for who in (BESS, CLEO, DOT):
            self.guest(who, a.line.lobby)
        e = self.steam(EVE)
        e.join(a.line.lobby, V)
        self.assertEqual(self.go()[EVE], [("no", "That co-op game is full.")])
        self.assertIsNone(e.line)

    def test_gone_by_the_time_you_say_yes(self):
        a, host = self.host()
        lobby = a.line.lobby
        b = self.steam(BESS)
        a.invite(BESS)
        self.go()
        host.close()
        self.cores.remove(host)
        self.go(1.5)
        self.assertEqual(self.world.lobbies, {})
        b.join(lobby, V)
        self.assertEqual(self.go()[BESS], [("no", "That game's over.")])
        self.assertEqual(b.games(), [], "and it isn't offered again")

    def test_a_different_version(self):
        a, _ = self.host(v=V - 1)
        b = self.steam(BESS)
        b.join(a.line.lobby, V)
        (what, why), = self.go()[BESS]
        self.assertEqual(what, "no")
        self.assertIn("different version", why)
        self.assertEqual(self.world.lobbies[a.line.lobby]["in"], [ALICE], "they don't stay in the lobby")

    def test_leaving_and_coming_back(self):
        a, host = self.host()
        lobby = a.line.lobby
        self.cuts, hang_up = 0, self.world.hang_up

        def counted(who, other):
            self.cuts += bool(self.steams[BESS].line)
            return hang_up(who, other)
        self.world.hang_up = counted
        for _ in range(3):
            b, guest = self.guest(BESS, lobby)
            for x in range(40):
                guest.set_local({"x": float(x), "z": 0.0})
                self.go(0.05)
            self.go(0.2)
            self.assertEqual([p["x"] for p in host.peers().values()], [39.0])
            self.assertEqual(self.cuts, 0, "the last game's line was shut under this one")
            guest.close()
            self.cores.remove(guest)
            self.assertIsNone(b.line)
            self.go(0.3)
            self.assertEqual(len(host.players), 1, "the goodbye got there")
        # and somebody whose game crashed: no goodbye, and back before the host's missed them
        b, guest = self.guest(BESS, lobby)
        for x in range(40):
            guest.set_local({"x": float(x), "z": 0.0})
            self.go(0.05)
        self.cores.remove(guest)
        b.line = None
        self.world.leave(BESS, lobby)
        b, guest = self.guest(BESS, lobby)
        guest.set_local({"x": 7.0, "z": 0.0})
        self.go(0.3)
        self.assertEqual([p["x"] for p in host.peers().values()], [7.0])
        self.go(netproto.TIMEOUT + 2.0)
        self.assertTrue(guest.connected)

    def test_the_host_goes(self):
        a, host = self.host()
        b, guest = self.guest(BESS, a.line.lobby)
        host.close()
        self.cores.remove(host)
        self.go(0.5)
        self.assertIn(("host_left", None), guest.events)
        self.go(1.5)
        self.assertNotIn((ALICE, BESS), self.world.met, "and the line's hung up")

    def test_steam_says_no_or_nothing(self):
        for how, secs, said in (("down", 0.5, "reached"), ("no_answer", 13.0, "answer")):
            with self.subTest(how):
                self.world.set(down=False, no_answer=False)
                a, host = self.host(ALICE)
                lobby = a.line.lobby
                b, c = self.steam(BESS), self.steam(CLEO)
                self.world.set(**{how: True})
                b.join(lobby, V)
                line = c.host(v=V)
                got = self.go(secs)
                self.assertEqual(got[BESS][0][0], "no")
                self.assertIn(said, got[BESS][0][1])
                self.assertEqual(got[CLEO][0][0], "closed")
                self.assertFalse(c.invite(BESS))
                line.close()
                host.close()
                self.cores.remove(host)
                self.go(1.5)

    def test_stopped_hosting_before_it_was_ready(self):
        a = self.steam(ALICE)
        a.host(v=V).close()
        self.assertEqual(self.go()[ALICE], [])
        self.assertEqual(self.world.lobbies, {}, "nobody's left in an empty lobby")

    def test_friends_worth_asking_come_first(self):
        a = self.steam(ALICE)
        self.world.be(BESS, mood=3)
        self.world.be(CLEO, mood=0)
        self.world.be(DOT, mood=1, **{"in": False})
        self.world.be(EVE, mood=2)
        self.go()
        self.assertEqual([(n, m, g) for _, n, m, g in a.friends()],
                         [("Eve", "busy", True), ("Bess", "away", True), ("Dot", "online", False)])

    def test_a_friends_game_shows_without_an_invite(self):
        a, _ = self.host()
        b = self.steam(BESS)
        self.go()
        self.assertEqual(b.games(), [(a.line.lobby, ALICE)])

    def test_accepting_in_steam(self):
        a, _ = self.host()
        self.steam(BESS)
        self.world.accept(BESS, a.line.lobby, ALICE)
        self.assertEqual(self.go()[BESS], [("accept", a.line.lobby)])

    def test_started_by_an_invite(self):
        self.assertEqual(steamlink.lobby_in(["--windowed", "+connect_lobby", "109775", "--day", "2"]),
                         (109775, ["--windowed", "--day", "2"]))
        self.assertEqual(steamlink.lobby_in(["+connect_lobby"]), (None, []))
        self.assertEqual(steamlink.lobby_in(["+connect_lobby", "x"]), (None, []))
        self.assertEqual(steamlink.lobby_in([]), (None, []))

    def test_no_steam_no_harm(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertIsNone(os.environ.get("BREAKOWT_STEAM_LIB"))
            self.assertFalse(steamlink.start())             # an ordinary copy
            self.assertIsNone(steamlink.here())
            steamlink.start(fakesteam.Lib(self.world, ALICE, closed=True))      # Steam isn't running
            self.assertIsNone(steamlink.here())

            class Old:
                """(a library too old to have what we need)"""
            steamlink.start(Old())
            self.assertIsNone(steamlink.here())
        steamlink.update()
        steamlink.stop()

    def test_the_one_the_game_uses(self):
        lib = fakesteam.Lib(self.world, ALICE)
        with contextlib.redirect_stdout(io.StringIO()):
            steamlink.start(lib)
        s = steamlink.here()
        s.host(v=V)
        for _ in range(3):
            steamlink.update()
        self.assertEqual([e[0] for e in s.take()], ["open"])
        steamlink.stop()
        self.assertIsNone(steamlink.here())
        self.assertFalse(lib.up)
        self.assertEqual((lib.wrong, self.world.lobbies), ([], {}))


if __name__ == "__main__":
    unittest.main()
