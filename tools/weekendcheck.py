"""The weekend's own scenes, played by the walkthrough bot, with a picture of each to look at.

    python tools/weekendcheck.py wrong OUT      Saturday's telephone: where they stand, what they say, and every way it
                                                goes wrong
    python tools/weekendcheck.py right OUT      a save with the message half way along, and the way it goes right
    python tools/weekendcheck.py argue OUT      Sunday, having answered Dale's email: the whole argument, two Dales
    python tools/weekendcheck.py angry OUT      the same Sunday: the tractor, the gate, the salad
    python tools/weekendcheck.py hungry OUT     Sunday, having left it: his truck across the gate, a slow nudge, being
                                                pulled off the tractor there, and ramming it out of the way

Exits 1 if anything goes wrong. Run one at a time or two side by side (give each its own BREAKOWT_SAVE_DIR).
"""
from __future__ import annotations

import copy
import math
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness  # noqa: E402
from walkthrough import DT, FPS, Bot, Stuck  # noqa: E402


class Args:
    render = verbose = shots = resume = False
    caught = ""
    ending = "spare"
    dale = "leave"
    day = 7


class Check:
    def __init__(self, out, dale):
        self.out = Path(out)
        self.out.mkdir(parents=True, exist_ok=True)
        os.environ.setdefault("BREAKOWT_SAVE_DIR", str(self.out / "saves"))
        self.app, self.g = harness.boot(size=(960, 540))
        from breakowt.playtest import Log
        self.g.log = Log(self.out / "playtests")        # the --playtest notes, on a real run
        a = Args()
        a.dale = dale
        self.bot = Bot(self.app, self.g, a)
        self.n = 0
        self.seen = set()
        self.last_line = None

    def noted(self, *what):
        self.g.log.write()
        text = self.g.log.path.read_text(encoding="utf-8")
        for w in what:
            if w not in text:
                raise Stuck(f"the playtest notes don't say {w!r}: {self.g.log.path}")

    def picture(self, name):
        from breakowt.engine.boot import screenshot
        self.bot.set_rendering(True)
        self.app.step()
        self.app.step()
        screenshot(str(self.out / f"{self.n:02d}_{name}.png"))
        self.n += 1
        self.bot.set_rendering(False)

    def tick(self, line_shots=False):
        """One frame; with line_shots, a picture of every line of dialogue as it finishes."""
        g = self.g
        if line_shots and g.in_dialogue and g.ui.dlg_page_revealed():
            key = (g.ui.dlg_name.text, g.ui.dlg_text.text)
            if key != self.last_line:
                self.last_line = key
                self.picture("line")
        self.bot.tick()
        if self.bot.errors:
            raise Stuck(f"script error: {self.bot.errors[-1][0]}")

    def drive(self, plan, line_shots=False, limit=240, stop=None):
        t = 0
        for _ in plan:
            self.tick(line_shots)
            t += 1
            if stop and stop():
                return
            if t > limit * FPS:
                raise Stuck("took too long")

    def until(self, cond, limit=60, what="condition", line_shots=False):
        t = 0
        while not cond():
            self.tick(line_shots)
            t += 1
            if t > limit * FPS:
                raise Stuck(f"timed out waiting for {what}")

    def day(self, day, step):
        g = self.g
        g.story.new_game(day)
        self.bot.run_to = None
        g.farmer.detect = False
        self.bot.plan = None
        self.play_to(step)

    def play_to(self, step):
        g, bot = self.g, self.bot
        last, plan = None, None
        t = 0
        while g.story.cur != step:
            if g.story.cur != last:
                last = g.story.cur
                plan = bot.plan_for(last) if last else None
            if plan is not None:
                try:
                    next(plan)
                except StopIteration:
                    plan = None
            self.tick()
            t += 1
            if t > 600 * FPS:
                raise Stuck(f"never got to {step} (at {g.story.cur})")


def saturday(c):
    c.day(6, "d6_prep")
    c.until(c.bot.ready, 60, "Saturday morning")
    return c.g, c.bot, c.g.story.phone, c.g.story.phone.herd


def wrong(c):
    from breakowt import telephone as tel
    g, bot, ph, herd = saturday(c)
    # each of them where they should be, and asked about it before the message has reached them
    for name, (x, z, _) in tel.SPOTS.items():
        h = herd[name]
        if math.hypot(h.x - x, h.z - z) > 1.0:
            raise Stuck(f"{name} isn't on her spot")
        x2, z2 = x - 3.2, z + 1.6
        bot.place(x2, z2)
        bot.face((x, 1.0, z))
        c.drive(bot.wait(0.3))
        c.picture(f"spot_{name}")
    for name in ("Echo", "Io", "Cassandra", "Sisyphus", "Narcissus", "Zeno"):
        c.drive(bot.interact(f"herd_{herd[name].idx}"), line_shots=True)
        c.until(bot.ready, 30, name, line_shots=True)
    for route, what in ((("Cassandra",), "wait"), ((), "fence"), (("Sisyphus",), "chuck"),
                        (("Cassandra", "Narcissus", "Sisyphus"), "me")):
        heard = []
        orig = getattr(ph, "_" + what)

        def spy(*a, _orig=orig, _what=what, **k):
            heard.append(_what)
            return _orig(*a, **k)
        setattr(ph, "_" + what, spy)
        c.drive(bot.telephone(route), line_shots=True)
        delattr(ph, "_" + what)
        if heard != [what] or ph.done or ph.at != tel.FIRST:
            raise Stuck(f"{route}: wanted {what}, got {heard}, done={ph.done}, at={ph.at}")
        print(f"  Hermes, {', '.join(route) or 'straight to'} Zeno: {what}, and back to Hermes", flush=True)
        for h in g.herd:
            if h.name in tel.SPOTS and h.name != tel.LAST and h.lie:
                raise Stuck(f"{h.name} was left lying down")
    for n in range(4):
        g.show_hint()
        c.drive(bot.wait(0.3))
        c.picture(f"hint{n + 1}")
    c.noted("starts d6_prep", "telephone: Hermes, Cassandra, Zeno: wait", "telephone: Hermes, Zeno: fence",
            "hint (1): What's the tractor", "hint (2): The spark plug", "hint (4): Hermes lies", "4 hints")


def right(c):
    g, bot, ph, herd = saturday(c)
    bot.choice_texts = ["Tell Cassandra"]
    c.drive(bot.interact(f"herd_{herd['Hermes'].idx}"))
    c.until(lambda: ph.at == "Cassandra" and ph.walk is None and bot.ready(), 30, "Cassandra to hear it")
    saved = copy.deepcopy(g.load_save())
    g.story.load_from_save(saved)
    c.until(lambda: g.story.cur == "d6_prep" and bot.ready() and g.story.phone is not ph, 60, "the save to load")
    ph = g.story.phone
    if ph.at != "Cassandra" or not ph.st["msg"]["lie"]:
        raise Stuck(f"the save lost the message: {ph.st}")
    c.drive(bot.telephone(("Cassandra", "Sisyphus")), line_shots=True)
    if not ph.done or not g.is_done("herd"):
        raise Stuck("the right route didn't get through")
    c.drive(bot.interact(f"herd_{ph.herd['Io'].idx}"), line_shots=True)
    c.until(bot.ready, 30, "Io", line_shots=True)
    c.drive(bot.wait(6))
    if any(h.free for h in g.herd):
        raise Stuck("some of the herd never went back to wandering")
    print("  a save half way, then Cassandra, Sisyphus, Zeno: right", flush=True)


def sunday(c, angry):
    """Sunday as far as Dale: his arrival, and control again."""
    g, bot = c.g, c.bot
    c.day(7, "d7_tractor")
    c.until(lambda: g.story.dale is not None and g.cutscene, 30, "Dale")
    c.until(lambda: g.story.dale_truck.ent.z < 101, 10, "his truck", line_shots=True)
    c.picture("truck_coming")
    c.until(bot.ready, 90, "the end of Dale's scene", line_shots=True)
    if g.story.dale_truck.blocking == angry:
        raise Stuck("wrong Dale")
    return g, bot, g.farmer, g.story.dale, g.story.dale_truck


def argue(c):
    """The two of them in the yard: right up close he only tells you off, and every line gets said."""
    from breakowt.dale import ARGUMENT
    g, bot, f, d, truck = sunday(c, True)
    bot.place(37.0, 14.0)
    bot.face((41, 1.4, 18))
    said = []

    def listen(secs):
        for _ in range(int(secs * FPS)):
            c.tick()
            t = " ".join(g.ui.bark.text.split())
            if t and (not said or said[-1] != t):
                said.append(t)
                if len(said) in (2, 4, 10, 23):
                    c.picture("argue")
    listen(30)
    bot.place(38.0, 16.0)
    bot.face((41, 1.4, 18))
    listen(6)
    c.picture("up_close")
    g.player.set_disguise(True)
    listen(70)
    print("  " + "\n  ".join(said), flush=True)
    words = " | ".join(said)
    for want in [t for _, t in ARGUMENT] + ["Not NOW, forty-seven!", "who am I TALKIN' to?", "You look at ME."]:
        if want not in words:
            raise Stuck(f"never said: {want}")
    if f.state != "scripted" or g.runner.running("caught"):
        raise Stuck("Chuck left the argument for a cow")


def showdown(c, angry):
    g, bot, f = c.g, c.bot, c.g.farmer
    c.until(lambda: g.story.cur == "d7_boss", 90, "the showdown", line_shots=True)
    c.until(bot.ready, 30, "the fight")
    boss, d = g.story.enemy, g.story.dale
    bot.face((d.x, 1.4, d.z))
    c.drive(bot.wait(0.2))
    c.picture("watching")
    boss.hp, boss.phase = 4, 2          # past halfway: he starts throwing things (and so does Dale)
    salad = {"in": False, "hit": False}
    for _ in range(int((26 if angry else 14) * FPS)):
        p = g.player
        p.health = p.max_health
        ang = math.atan2(p.x - f.x, p.z - f.z)
        if math.hypot(p.x - f.x, p.z - f.z) < 5:      # keep out of his way and watch
            p.x += math.sin(ang) * 5 * DT
            p.z += math.cos(ang) * 5 * DT
        bot.face((f.x, 1.3, f.z))
        c.tick()
        bowl = next((e for e in g.story.fx if type(e).__name__ == "Salad"), None)
        if bowl and not salad["in"] and bowl.t > 0.4:
            salad["in"] = True
            c.picture("salad_in_the_air")
        if boss.state == "stunned" and boss.stun_reason == "salad" and not salad["hit"]:
            salad["hit"] = True
            c.drive(bot.wait(0.5))
            c.picture("salad_landed")
            break
    if salad["hit"] != angry:
        raise Stuck(f"salad: {salad}, angry={angry}")
    boss.hp = 5                         # (one shot takes 2.7, and the others may get a hit in first)
    c.drive(bot.p_d7_boss())
    c.until(lambda: g.story.dale is None, 20, "Dale to go")
    c.picture("dale_leaves")
    c.until(lambda: g.story.done("chuck_done"), 90, "the end of the fight")
    c.until(lambda: g.story.dale_truck is None, 30, "his truck to go")
    print("  the showdown, and Dale's gone home", flush=True)


def angry(c):
    g, bot, f, d, truck = sunday(c, True)
    plan = bot.p_d7_tractor()
    c.drive(plan, stop=lambda: g.vehicle is not None and g.vehicle.z > 20)
    c.picture("left_behind")
    c.drive(plan)
    showdown(c, True)


def hungry(c):
    from ursina import held_keys
    g, bot, f, d, truck = sunday(c, False)
    c.drive(bot.wait(1))
    bot.place(-2.5, 74)
    bot.face((0, 1.4, 90))
    c.drive(bot.wait(0.5))
    c.picture("parked")
    c.drive(bot.p_d7_tractor(), stop=lambda: g.vehicle is not None)
    tr = g.vehicle
    c.until(g.controls_enabled, 5)
    tr.x, tr.z, tr.yaw, tr.speed = 0.5, 70.0, 0.0, 9.0
    f.teleport((20, 0, 0))
    held_keys["w"] = 1
    c.until(lambda: truck.stage == 1, 15, "the first ram")
    c.drive(bot.wait(0.3))
    c.picture("rammed_once")
    # a gentle nudge does nothing but annoy him
    held_keys["w"], held_keys["s"] = 0, 1
    c.until(lambda: tr.z < 81, 10, "backing up")
    held_keys["s"] = 0
    for _ in range(6 * FPS):
        held_keys["w"] = 1 if tr.speed < 2.0 else 0
        c.tick()
        if truck.cd > 0:
            break
    c.picture("nudged")
    if truck.stage != 1 or truck.cd <= 0:
        raise Stuck(f"the nudge: stage {truck.stage}, tractor at z {tr.z:.1f}")
    # sitting there, Chuck gets you: back to the pasture, and the truck stays where you left it
    held_keys["w"] = 0
    f.teleport((2.4, 0, tr.z - 3))
    c.until(lambda: g.vehicle is None, 30, "Chuck to pull us off")
    c.until(bot.ready, 30, "control again")
    if truck.stage != 1 or g.world.doors["main_left"].is_open:
        raise Stuck(f"after being caught: truck {truck.stage}, gate open {g.world.doors['main_left'].is_open}")
    print("  a nudge, a catch at the gate, and back again: fine", flush=True)
    plan = bot.p_d7_tractor()
    c.drive(plan, stop=lambda: g.vehicle is not None and truck.stage == 2)
    for k in ("w", "a", "s", "d"):
        held_keys[k] = 0
    c.drive(bot.wait(0.3))
    c.picture("ditch")
    if g.story.cur != "d7_tractor" or g.vehicle is None:
        raise Stuck("shoving the truck out of the way isn't getting away: you still have to drive out")
    c.drive(plan)
    showdown(c, False)
    c.noted("caught by Chuck on the tractor", "finishes d7_tractor after", "1 x caught")


def main():
    what, out = sys.argv[1], sys.argv[2]
    c = Check(out, "reply" if what in ("argue", "angry") else "leave")
    t0 = time.time()
    try:
        dict(wrong=wrong, right=right, argue=argue, angry=angry, hungry=hungry)[what](c)
    except Stuck as e:
        print(f"FAILED: {e}", flush=True)
        c.picture("failed")
        return 1
    print(f"OK {what} in {time.time() - t0:.0f}s: {c.n} pictures in {out}", flush=True)
    return 0


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    os._exit(code)
