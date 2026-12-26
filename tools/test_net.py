"""Tests for the multiplayer prototype's network layer (breakowt/netproto.py), over real UDP on localhost.
No game engine needed:  python -m unittest tools.test_net"""
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from breakowt import netproto  # noqa: E402
from breakowt.netproto import NetCore  # noqa: E402


class FakeClock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


def pump(cores, clock, rounds=12, dt=0.06):
    for _ in range(rounds):
        clock.t += dt
        for c in cores:
            c.poll()
        time.sleep(0.002)      # let the loopback deliver


class NetTests(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.host = NetCore("host", ("127.0.0.1", 0), name="Host", clock=self.clock)
        self.port = self.host.sock.getsockname()[1]
        self.cores = [self.host]

    def tearDown(self):
        for c in self.cores:
            c.sock.close()

    def join(self, name):
        c = NetCore("join", ("127.0.0.1", self.port), name=name, clock=self.clock)
        self.cores.append(c)
        return c

    def test_join_and_see_each_other(self):
        a = self.join("A")
        self.host.set_local({"x": 1.0, "y": 0.0, "z": 2.0, "yaw": 90.0, "spd": 0.0, "day": 1})
        a.set_local({"x": 5.0, "y": 0.0, "z": 6.0, "yaw": 10.0, "spd": 2.0, "day": 1})
        pump(self.cores, self.clock)
        self.assertEqual(a.my_id, 1)
        self.assertEqual(self.host.peers()[1]["x"], 5.0)
        self.assertEqual(a.peers()[0]["z"], 2.0)
        self.assertEqual(a.peers()[0]["name"], "Host")

    def test_three_players_relay(self):
        a, b = self.join("A"), self.join("B")
        for i, c in enumerate(self.cores):
            c.set_local({"x": float(i), "y": 0.0, "z": 0.0, "yaw": 0.0, "spd": 0.0, "day": 2})
        pump(self.cores, self.clock, rounds=20)
        self.assertEqual(sorted(a.peers()), [0, b.my_id])
        self.assertEqual(sorted(b.peers()), [0, a.my_id])
        self.assertEqual(b.peers()[a.my_id]["x"], 1.0)

    def test_full(self):
        joiners = [self.join(str(i)) for i in range(netproto.MAX_PLAYERS)]
        pump(self.cores, self.clock, rounds=20)
        ids = [j.my_id for j in joiners]
        self.assertEqual(sum(i is not None for i in ids), netproto.MAX_PLAYERS - 1)
        self.assertIn(("full", None), joiners[-1].events)

    def test_timeout_and_leave(self):
        a = self.join("A")
        pump(self.cores, self.clock)
        self.assertIn(1, self.host.players)
        self.cores.remove(a)
        a.sock.close()
        pump([self.host], self.clock, rounds=2)      # drain what A sent before it vanished
        self.clock.t += netproto.TIMEOUT + 1
        self.host.poll()
        self.assertNotIn(1, self.host.players)
        self.assertIn(("left", 1), self.host.events)
        self.assertEqual(self.host.names[1], "A", "still known by name, to say who's gone")

    def test_bye(self):
        a = self.join("A")
        pump(self.cores, self.clock)
        a.close()
        self.cores.remove(a)
        pump([self.host], self.clock, rounds=3)
        self.assertNotIn(1, self.host.players)

    def test_bad_packets_ignored(self):
        a = self.join("A")
        pump(self.cores, self.clock)
        raw = NetCore("join", ("127.0.0.1", self.port), clock=self.clock)
        self.cores.append(raw)
        v = netproto.PROTOCOL
        for junk in (b"\xff\xfe", b"[]", b'{"v":%d}' % v, b'{"v":99,"t":"hello"}',
                     b'{"v":%d,"t":"state","id":1,"seq":999,"s":{"x":1,"z":1}}' % v):
            raw.sock.sendto(junk, ("127.0.0.1", self.port))
        a.set_local({"x": 3.0, "y": 0.0, "z": 0.0, "yaw": 0.0, "spd": 0.0, "day": 1})
        pump(self.cores, self.clock)
        self.assertEqual(self.host.peers()[1]["x"], 3.0)     # the spoofed state from another address was dropped

    def test_junk_from_a_player_who_joined(self):
        """Nothing a joined player's copy sends may stop the host's game: a state that isn't one used to raise in
        poll(), and half a place (an x with no z) got as far as the level."""
        a = self.join("A")
        good = {"x": 3.0, "y": 0.0, "z": 4.0, "yaw": 0.0, "spd": 0.0}
        a.set_local(good)
        pump(self.cores, self.clock)
        self.assertEqual(self.host.peers()[1]["z"], 4.0)
        seq = 10_000
        for s in ([1, 2], "junk", 7, None, True, []):
            seq += 1
            a._to(a.server, {"t": "state", "id": 1, "seq": seq, "s": s})
            pump([self.host], self.clock, rounds=2)
            self.assertEqual(self.host.peers()[1]["x"], 3.0, s)      # ignored: her last good place stands
        for s in ({"x": 1.0}, {"x": 1.0, "z": 1e9}, {"z": 2.0, "y": 1.0}, {"x": "a", "z": 2.0}):
            seq += 1
            a._to(a.server, {"t": "state", "id": 1, "seq": seq, "s": dict(s, crouch=True)})
            pump([self.host], self.clock, rounds=2)
            self.assertFalse({"x", "y", "z"} & set(self.host.peers()[1]), s)     # all of a place or none of it

    def test_oversized_and_deeply_nested_packets(self):
        """From someone who hasn't joined: a datagram too big for the buffer (an error on Windows), and brackets
        nested deep enough to overflow the JSON reader. The packets behind them still get through."""
        a = self.join("A")
        pump(self.cores, self.clock)
        raw = NetCore("join", ("127.0.0.1", self.port), clock=self.clock)
        self.cores.append(raw)
        for junk in (b"x" * 1500, b"x" * 9000, b"[" * 1400, b'{"a":' * 280):
            raw.sock.sendto(junk, ("127.0.0.1", self.port))
        time.sleep(0.02)
        a.set_local({"x": 8.0, "y": 0.0, "z": 0.0, "yaw": 0.0, "spd": 0.0})
        a.clock.t += 1.0
        a.poll()
        time.sleep(0.02)
        self.host.poll()                        # one poll: the junk doesn't cost the packets queued behind it
        self.assertEqual(self.host.peers()[1]["x"], 8.0)

    def test_clean_state(self):
        s = netproto.clean_state({"x": float("nan"), "y": 1e9, "z": 2, "yaw": "a", "crouch": 1, "day": 3,
                                  "name": "x" * 99, "evil": "rm -rf"})
        self.assertEqual(s, {"crouch": True, "day": 3, "name": "x" * 24})      # (no x: so no z either)
        for junk in ([1], "x", None, 5):
            self.assertEqual(netproto.clean_state(junk), {})

    def test_clean_state_noises(self):
        s = netproto.clean_state({"nz": [[1, 2.5, -3, 15, "thrown"], [2, "a", 0, 1, "crash"], [3, 0, 0, 999, "hen"],
                                         [4, 0, 0, 5, "shotgun"], "junk"],
                                  "kn": [[1, "trashcan"], [True, "x"], [2, 5], [3, "y" * 40]]})
        self.assertEqual(s["nz"], [[1, 2.5, -3.0, 15.0, "thrown"], [3, 0.0, 0.0, 200.0, "hen"]])
        self.assertEqual(s["kn"], [[1, "trashcan"], [3, "y" * 16]])

    def test_clean_state_headbutts_and_backs(self):
        s = netproto.clean_state({"hb": [2, 1, -3.5, 90, 1], "on": [103, 0.25, -0.5]})
        self.assertEqual((s["hb"], s["on"]), ([2, 1.0, -3.5, 90.0, 1], [103, 0.25, -0.5]))
        for bad in ([0, 1, 1, 1, 1], [1, 1, 1, 1], [1, "x", 1, 1, 1], [1, float("inf"), 1, 1, 1], "hb"):
            self.assertNotIn("hb", netproto.clean_state({"hb": bad}))
        for bad in ([-1, 0, 0], [1.5, 0, 0], [1, 9, 0], [1, 0], [1, 0, float("nan")], [5000, 0, 0], None):
            self.assertNotIn("on", netproto.clean_state({"on": bad}))

    def test_clean_state_e_request(self):
        # a guest's E on a bale or the cutters reaches the host (it used to be dropped: guests couldn't pick up)
        s = netproto.clean_state({"bq": [3, 1, 19.5, 2.9, 90]})
        self.assertEqual(s["bq"], [3, 1, 19.5, 2.9, 90.0])
        for bad in ([3, 1, 19.5], [True, 1, 0, 0, 0], [3, 1, "x", 0, 0], [3, 1, float("nan"), 0, 0], "bq"):
            self.assertNotIn("bq", netproto.clean_state({"bq": bad}))

    def test_e_request_reaches_host(self):
        a = self.join("A")
        a.set_local({"x": 1.0, "y": 0.0, "z": 0.0, "yaw": 0.0, "spd": 0.0, "bq": [1, 1, 1.0, 0.0, 45.0]})
        pump(self.cores, self.clock)
        self.assertEqual(self.host.peers()[1]["bq"], [1, 1, 1.0, 0.0, 45.0])

    def test_game_block_reaches_guests(self):
        a = self.join("A")
        self.host.set_local({"x": 0.0, "y": 0.0, "z": 0.0, "yaw": 0.0, "spd": 0.0})
        a.set_local({"x": 1.0, "y": 0.0, "z": 0.0, "yaw": 0.0, "spd": 0.0, "moo": 3})
        self.host.set_game({"lvl": 1, "sc": 250, "ch": [1.5, -2.0, 90.0], "ob": [["Open the gate", True]]})
        pump(self.cores, self.clock)
        self.assertEqual(a.game["lvl"], 1)
        self.assertEqual(a.game["ob"][0], ["Open the gate", True])
        self.assertEqual(self.host.peers()[1]["moo"], 3)

    def test_clean_game(self):
        g = netproto.clean_game({"ok": 1, "nan": float("nan"), "s": "y" * 200, "deep": [[[[[[1]]]]]],
                                 "obj": object(), 5: "bad key", "b": True})
        self.assertEqual(g["ok"], 1)
        self.assertNotIn("nan", g)
        self.assertEqual(len(g["s"]), 80)
        self.assertNotIn("obj", g)
        self.assertIs(g["b"], True)
        self.host.set_game({"big": ["z" * 80] * 16})
        self.assertIsNone(self.host.game)       # too big for a packet: not sent at all

    def test_text_reaches_guests_whole(self):
        # the objective rows and notes are longer than a game-block string may be: they come in their own packet,
        # whole, and the guest sees them as part of the game block
        a = self.join("A")
        a.set_local({"x": 1.0, "y": 0.0, "z": 0.0, "yaw": 0.0, "spd": 0.0})
        long_row = "Hold the lever under the yard light, along the fence from the main gate, until it clunks (0/3 s)"
        self.assertGreater(len(long_row), netproto.MAX_GAME_STR)
        self.host.set_game({"lv": 2, "sg": 3})
        self.host.set_text({"ob": [["Goal: out through the main gate", -1], [long_row, False], ["Cut the power", True],
                                   ["bad row", "x"], "junk"], "rn": "Back to the start.", "evil": 1})
        pump(self.cores, self.clock)
        self.assertEqual(a.game["lv"], 2)
        self.assertEqual(a.game["ob"], [["Goal: out through the main gate", -1], [long_row, False],
                                        ["Cut the power", True]])
        self.assertEqual(a.game["rn"], "Back to the start.")
        self.assertNotIn("evil", a.game)
        # a change goes out with the next send, and later game blocks keep the words
        self.host.set_text({"ob": [["Goal: out through the main gate", -1], [long_row, True]]})
        self.host.set_game({"lv": 2, "sg": 4})
        pump(self.cores, self.clock, rounds=3)
        self.assertEqual(a.game["sg"], 4)
        self.assertEqual(a.game["ob"][1], [long_row, True])
        self.assertNotIn("rn", a.game)
        # words too long for their packet aren't sent: the last that fitted stays
        self.host.set_text({"ob": [["z" * 200, False]] * 16})
        self.assertEqual(self.host.text["ob"][1], [long_row, True])

    def test_the_herd_has_a_packet_of_its_own(self):
        from breakowt import herdmind
        a = self.join("A")
        pump(self.cores, self.clock)
        self.assertIsNone(a.herd)
        h = herdmind.Herd([(i * 1.5 - 70, 85.0 - i, i * 8.0, i % 3 == 0) for i in range(42)], None)
        s = herdmind.pack(h.cows, [(1.0, 2.0, 3.0, 4)] * 20)
        self.host.set_herd(s, at=1234)
        pump(self.cores, self.clock)
        self.assertEqual((a.herd, a.herd_at), (s, 1234))
        self.assertEqual(len(herdmind.unpack(a.herd)), 62)
        self.assertLess(len(netproto.encode({"t": "herd", "seq": 10 ** 7, "at": 10 ** 8, "h": "A" * netproto.MAX_HERD, "v": 5})),
                        netproto.MAX_PACKET)
        # an older one that took the long way round, and junk, change nothing
        for bad in ({"seq": 1, "at": 5, "h": "AAAA"}, {"seq": 10 ** 6, "at": 5, "h": "A" * 5000}, {"seq": 10 ** 6, "at": -5, "h": "AAAA"},
                    {"seq": 10 ** 6, "at": 5, "h": 7}, {"seq": 10 ** 6, "at": 5}, {"seq": "x", "at": 5, "h": "AAAA"}):
            a._handle({"t": "herd", **bad}, a.server, self.clock())
        self.assertEqual((a.herd, a.herd_at), (s, 1234))
        self.host.set_herd(None)
        self.assertIsNone(self.host.herd)

    def test_parse_join(self):
        self.assertEqual(netproto.parse_join("10.0.0.5"), ("10.0.0.5", netproto.DEFAULT_PORT))
        self.assertEqual(netproto.parse_join("10.0.0.5:5000"), ("10.0.0.5", 5000))


if __name__ == "__main__":
    unittest.main()
