"""Two copies of the game and a pretend Steam (tools/fakesteam.py): can a friend be invited in, the ways there are?

    python tools/steamcheck.py [--shots DIR]

Alice hosts from the title screen, looks at who's about and asks Bess. Bess says yes three ways, coming and going each time:
off the Co-op page; in Steam itself, in the middle of the story; and in Steam with the game shut, so it's started with
the lobby on the command line. Then Alice asks from the menu, and stops hosting. Everything goes by way of the pretend Steam: Bess
never has a join code, and Alice's copy is on this computer only.

Prints a line a check and STEAMCHECK OK / FAILED.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True

import fakesteam  # noqa: E402

ALICE, BESS, CLEO, DOT = (76561190000000001 + i for i in range(4))
ODD = "\u2665\u2665 \U0001d4d2\U0001d4f5\U0001d4ee\U0001d4f8 <red>\u7530\u4e2d \u2665\u2665"         # hearts, a fancy alphabet, a tag, and kanji


def click(g, label):
    for b in g.story.title_buttons:
        if b.text.strip().startswith(label):
            b._cb()
            return
    raise AssertionError(f"no button {label!r} in {[b.text for b in g.story.title_buttons]}")


class Copy:
    def __init__(self, me, port, tmp, shots, argv=()):
        os.environ["BREAKOWT_SAVE_DIR"] = tempfile.mkdtemp(prefix="steamcheck_")
        import harness
        self.h, self.shots, self.tmp, self.who = harness, shots, Path(tmp), "alice" if me == ALICE else "bess"
        self.ok, self.t0 = True, time.monotonic()
        self.far = fakesteam.Far(port)
        from breakowt import steamlink
        self.lib = fakesteam.Lib(fakesteam.Far(port), me)
        steamlink.start(self.lib)
        self.steamlink = steamlink
        self.app, self.g = harness.boot(size=(1280, 720), fps=30)
        g = self.g
        self.notes, real = [], g.ui.toast
        g.ui.toast = lambda text, *a, **k: (self.notes.append(text), real(text, *a, **k))[1]
        g.apply_quality("low")
        g.story.start(0)
        g.steam.going = self.asked = steamlink.lobby_in(list(argv))[0]
        self.steps(5)

    def steps(self, n):
        for _ in range(n):
            self.app.step()

    def until(self, cond, secs=60.0):
        t0 = time.monotonic()
        while time.monotonic() - t0 < secs:
            if cond():
                return True
            self.app.step()
        return bool(cond())

    def check(self, name, ok, detail=""):
        self.ok = self.ok and bool(ok)
        print(f"  {time.monotonic() - self.t0:5.1f} s  {self.who:5s} {name}: {'OK' if ok else 'FAIL'} {detail}", flush=True)

    def shot(self, name):
        if self.shots:
            self.steps(3)
            self.h.shot(self.app, str(Path(self.shots) / f"{self.who}_{name}"))

    def say(self, word):
        (self.tmp / word).write_text("1")

    def wait(self, word, secs=150.0):
        return self.until(lambda: (self.tmp / word).exists(), secs)

    def end(self):
        self.check("used Steam as it wants to be used", not self.lib.wrong and not self.lib.loose, str(self.lib.wrong[:3]))
        if self.g.coop is not None:
            self.g.coop.hang_up()
        self.steamlink.stop()
        print(f"{self.who} {'fine' if self.ok else 'NOT fine'}", flush=True)
        os._exit(0 if self.ok else 1)


def modal_rows(g):
    return [b.text for b in (g.ui._modal_state or {}).get("buttons", [])]


def alice(c):
    g, far = c.g, c.far
    others = lambda: [p.get("name") for p in g.coop.core.peers().values() if "x" in p] if g.coop else []      # noqa: E731
    g.story.open_title("coop")
    c.steps(2)
    click(g, "Everybody Out")
    c.steps(2)
    click(g, "Host a game")
    c.until(lambda: g.coop is not None and g.steam.can_invite())
    c.steps(40)
    c.check("the waiting screen says how to invite", "[I]" in g.ui._lobby[3] and g.ui._lobby[1], str(g.ui._lobby))
    c.check("and not that friends farther off can't", "farther off can't" not in g.ui._lobby[2], str(g.ui._lobby))
    c.shot("waiting")
    c.wait("bess_up")
    g.coop.input("i")
    c.steps(2)
    rows = modal_rows(g)
    c.check("the friends who are about", rows[0] == "Bess  (playing this)" and rows[-1] == "Back" and "Dot  (away)" in rows
            and any(r.startswith("Cleo") for r in rows), str(rows))
    c.check("a name's only what can be drawn", "Cleo red" in rows, str(rows))
    c.shot("friends")
    g._modal_input("enter")
    g._modal_input("enter")
    c.steps(2)
    c.check("asked, and it says so", modal_rows(g)[0] == "Bess  (invited)" and g.ui._modal_state["sel"] == 0, str(modal_rows(g)))
    c.shot("asked")
    g._modal_input("escape")
    c.check("Esc puts it away", g.ui.modal is None)
    c.check("she's in", c.until(lambda: others() == ["Bess"], 150), str(others()))
    c.until(lambda: g.coop.phase == "play", 60)
    addr = [p["addr"] for k, p in g.coop.core.players.items() if k]
    c.check("by way of Steam", addr == [("steam", BESS)], str(addr))
    c.check("your Steam name's what you're called", g.coop.core.name == "Alice", g.coop.core.name)
    c.steps(60)
    c.shot("playing")
    c.check("told who's come", "Bess joined." in c.notes and not any("Cow 1" in n for n in c.notes), str(c.notes))
    c.say("seen_1")
    c.check("she goes", c.until(lambda: others() == [], 60))
    c.check("told who's gone", "Bess left." in c.notes, str(c.notes[-2:]))
    c.say("gone_1")
    # (she's off playing the story; the yes is pressed in Steam)
    c.wait("in_story")
    far.accept(BESS, g.coop.core.sock.line.lobby, ALICE)
    c.check("she's in from the story", c.until(lambda: others() == ["Bess"], 90), str(others()))
    c.say("seen_2")
    c.check("she goes again", c.until(lambda: others() == [], 60))
    # ... and with the game shut
    (c.tmp / "lobby").write_text(str(g.coop.core.sock.line.lobby))
    c.say("shut")
    c.check("she's in from outside", c.until(lambda: others() == ["Bess"], 150), str(others()))
    c.steps(30)
    g.coop.input("escape")
    c.steps(2)
    c.check("it's on the menu too", modal_rows(g)[:2] == ["Resume", "Invite friends"], str(modal_rows(g)))
    from uicheck import texts_under
    c.check("and on the list of controls", "invite friends" in [t.text for t in texts_under(g.ui.modal_root)])
    c.shot("menu")
    g.ui._modal_state["buttons"][1].on_click()
    c.steps(2)
    c.check("whoever's here isn't asked again", not any(r.startswith("Bess") for r in modal_rows(g)), str(modal_rows(g)))
    g._modal_input("escape")
    c.wait("bess_ready")
    g.coop.leave()
    c.steps(60)
    c.check("back at the title", g.state == "title" and g.coop is None)
    c.check("and nobody's left in a lobby", far.lobby(int((c.tmp / "lobby").read_text()))["in"] in ([], [BESS]))
    c.say("alice_done")
    c.end()


def bess(c):
    g = c.g
    playing = lambda: g.coop is not None and any(p.get("name") == "Alice" and "x" in p for p in g.coop.core.peers().values())  # noqa: E731
    if c.asked is not None:
        c.check("in, from the command line", c.until(playing, 60))
        c.steps(60)
        c.say("bess_ready")
        c.check("the host stops, and she's told", c.until(lambda: g.state == "title", 60))
        c.wait("alice_done", 60)
        c.end()
    toasts = c.notes
    g.story.open_title("coop")
    c.steps(3)
    n = len(g.story.title_buttons)
    c.say("bess_up")
    c.check("the invite says who", c.until(lambda: any("Alice wants you" in t for t in toasts)), str(toasts))
    c.check("their game's on the Co-op page", c.until(lambda: len(g.story.title_buttons) == n + 1 or
                                                      g.story.title_buttons[0].text == "Join Alice's game", 10),
            str([b.text for b in g.story.title_buttons]))
    from uicheck import texts_under, visible
    c.check("and it can be seen on the title screen",
            any("Alice wants you" in t.text.replace("\n", " ") and visible(t) for e, *_ in g.ui.toasts for t in texts_under(e)))
    c.shot("coop_page")
    click(g, "Join Alice's game")
    c.check("in, from the Co-op page", c.until(playing, 60))
    c.wait("seen_1")
    c.check("told once that she's in", [n for n in toasts if "Alice joined" in n or "so you are too" in n] == [] and
            "Connected." in toasts, str(toasts))
    c.shot("playing")
    g.coop.leave()
    c.wait("gone_1")
    g.story.new_game(1)
    n = [0]

    def getting_on():
        n[0] += 1
        if n[0] % 6 == 0 and (g.cutscene or g.in_dialogue):
            g.input("space")
        return g.state == "play" and not g.cutscene and not g.in_dialogue and g.controls_enabled()
    c.check("on with the story", c.until(getting_on, 60), g.state)
    c.say("in_story")
    c.check("in, out of the story", c.until(playing, 90), g.state)
    c.steps(30)
    c.check("nothing of the story's left over", not g.cutscene and not g.in_dialogue and g.ui.modal is None)
    c.shot("from_story")
    c.wait("seen_2")
    c.end()


def main():
    shots = sys.argv[sys.argv.index("--shots") + 1] if "--shots" in sys.argv else None
    if "--copy" in sys.argv:
        i = sys.argv.index("--copy")
        who, port, tmp = sys.argv[i + 1:i + 4]
        me = {"alice": ALICE, "bess": BESS}[who]
        lobby = sys.argv[i + 4:i + 6] if len(sys.argv) > i + 4 and sys.argv[i + 4] == "+connect_lobby" else []
        c = Copy(me, int(port), tmp, shots, lobby)
        try:
            (alice if me == ALICE else bess)(c)
        except Exception:
            import traceback
            traceback.print_exc()
            os._exit(1)
    if shots:
        Path(shots).mkdir(parents=True, exist_ok=True)
        shots = str(Path(shots).resolve())
    world = fakesteam.World()
    for who, name, mood in ((ALICE, "Alice", 1), (BESS, "Bess", 1), (CLEO, ODD, 1), (DOT, "Dot", 3)):
        world.arrive(who, name, mood)
    world.be(CLEO, **{"in": False})
    world.be(DOT, **{"in": False})
    port = fakesteam.serve(world)
    tmp = tempfile.mkdtemp(prefix="steamcheck_")

    def copy(who, *more):
        return subprocess.Popen([sys.executable, "-B", str(Path(__file__).resolve()), *(("--shots", shots) if shots else ()),
                                 "--copy", who, str(port), tmp, *more], cwd=str(ROOT))
    a, b = copy("alice"), copy("bess")
    until = time.monotonic() + 300
    codes = []
    try:
        codes.append(b.wait(timeout=max(1, until - time.monotonic())))
        world.leave(BESS, world.who[BESS]["lobby"])         # (Steam does that for a game that's shut)
        while not (Path(tmp) / "shut").exists() and a.poll() is None and time.monotonic() < until:
            time.sleep(0.2)
        if a.poll() is None:
            b = copy("bess", "+connect_lobby", (Path(tmp) / "lobby").read_text())
            codes.append(b.wait(timeout=max(1, until - time.monotonic())))
        codes.append(a.wait(timeout=max(1, until - time.monotonic())))
    except subprocess.TimeoutExpired:
        codes.append("out of time")
    for p in (a, b):
        if p.poll() is None:
            p.kill()
    ok = codes == [0, 0, 0] and not world.lobbies
    print("STEAMCHECK " + ("OK" if ok else f"FAILED {codes} {world.lobbies}"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
