"""stepcheck.py -- walk the four older co-op levels (the ones in coop.py) step by step (practising alone: both cows), checking at each step that
  * the objective list moves on: the step just done is ticked, the next one shows, the goal stays as the header;
  * H's rings are exactly that step's (none for a step that's done or still to come);
and on every level:
  * a catch (once, then twice; the cow you're in and the other one) sends only the caught cow back, leaves the
    other where she was, keeps what's been opened, and X after it keeps both where they are;
  * the sent-back cow can still get out of the start: alone where one cow can, or with the outside cow's help
    (level 4's lanterns), walking with the keys, not teleporting;
  * Restart level puts everything back: the step, the bales, the catches on it, the clock and both cows.
The two with a file of their own have a check each: haycheck.py and coatcheck.py. Numbers here are places in
coop.LEVELS, not the numbers a player sees.
Exit status 1 on any failure.   usage: stepcheck.py [OUT_DIR] [1,2,3,4,r]   (screenshots of each step's H go in OUT_DIR;
which levels, r for the restarts: all of them if you don't say. Two halves side by side: "1,2" and "3,4,r")"""
import math
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, ROOT)
os.environ.setdefault("BREAKOWT_SAVE_DIR", tempfile.mkdtemp())
import harness  # noqa: E402
from plantline import Solo  # noqa: E402

OUT = sys.argv[1] if len(sys.argv) > 1 else None
PARTS = (sys.argv[2] if len(sys.argv) > 2 else "1,2,3,4,r").split(",")
FAILS = []


def check(ok, what):
    print(("  ok   " if ok else "  FAIL ") + what, flush=True)
    if not ok:
        FAILS.append(what)
    return ok


def main():
    app, g = harness.boot(size=(1280, 720), fps=30)
    from breakowt import coop, marker, netproto
    # every game block the host would send a guest, measured as it'd go on the wire: it has to fit in its packet
    # (a block that's too big isn't sent at all, so the guest's game would freeze) and no text may be cut short
    wire = {"max": 0, "at": "", "big": 0, "cut": set(), "tmax": 0, "tbig": 0}

    corner = set()          # every line there's been in the corner of the screen

    def strings(v):
        if isinstance(v, str):
            yield v
        elif isinstance(v, list):
            for x in v:
                yield from strings(x)
        elif isinstance(v, dict):
            for x in v.values():
                yield from strings(x)

    def measure(self, d, at=None):
        self.game = d
        corner.update(t.text for t in g.ui.obj_texts if t.enabled and t.text)
        n = len(netproto.encode(netproto.clean_game(d)))
        if n > wire["max"]:
            wire["max"], wire["at"] = n, f"level {d.get('lv', 0) + 1}, step {d.get('sg')}"
        if n > netproto.MAX_GAME_BYTES:
            wire["big"] += 1
        for s in strings(d):
            if len(s) > netproto.MAX_GAME_STR:
                wire["cut"].add(s)

    def measure_text(self, d):
        self.text = d
        x = netproto.clean_text(d)
        n = len(netproto.encode(x))
        wire["tmax"] = max(wire["tmax"], n)
        if n > netproto.MAX_TEXT_BYTES:
            wire["tbig"] += 1
        cut = [s for s in strings(d) if len(s) > netproto.MAX_TEXT_STR]
        wire["cut"].update(cut)
        if not cut and x != {k: v for k, v in d.items() if k in netproto.TEXT_KEYS}:
            wire["cut"].add("(a row dropped) " + str(d)[:120])
    coop.SoloCore.set_game = measure
    coop.SoloCore.set_text = measure_text
    from ursina import held_keys
    g.story.start(0)
    harness.step(app, 20)
    coop.begin(g, "solo", level=0)

    def run(s):
        for _ in range(max(1, int(s * 30))):
            app.step()

    def wait_play():
        for _ in range(4000):
            app.step()
            if g.coop is not None and g.coop.phase == "play" and g.ui.card_alpha < 0.01:
                return True
        return False

    wait_play()
    c = g.coop
    p = g.player
    # Moocrates and his yellow rings only when asked: H, or E next to him (the level's opening line is the one
    # thing he says unasked). Watched every frame for the whole run.
    unasked = {"says": [], "rings": 0, "asked_t": -99.0}
    real_input, real_says, real_update = c.input, c._friend_says, c.update

    def watch_input(key):
        if key in ("h", "e"):
            unasked["asked_t"] = c.t
        return real_input(key)

    def watch_says(text, far=False):
        lines = [text] if isinstance(text, str) else list(text)
        opening = lines == list(coop.LEVELS[c.level]["line"]) if isinstance(coop.LEVELS[c.level]["line"], (list, tuple)) \
            else lines == [coop.LEVELS[c.level]["line"]]
        if c.t - unasked["asked_t"] > 0.2 and not opening:
            unasked["says"].append(lines[0][:60])
        return real_says(text, far)

    def watch_update(dt):
        real_update(dt)
        if c.rings_t <= 0 and any(e.ring.enabled for e in getattr(c, "spot_ents", [])):
            unasked["rings"] += 1
        pt = g.ui.popup.text if g.ui.popup_bg.enabled else ""
        if "Stuck?" in pt or "Stand by Moocrates" in pt:
            unasked["says"].append("STUCK LINE: " + pt[:60])
    c.input, c._friend_says, c.update = watch_input, watch_says, watch_update
    st = lambda: c.st          # noqa: E731
    o = lambda: c.core.other   # noqa: E731

    def obj():
        return [(t, d) for t, d in ((x["text"], x["done"]) for x in g.objectives)]

    def steps():
        return [(t, d) for t, d in obj() if d is not None]

    def place(who, x, z, y=0.0, yaw=None):
        if who == "me":
            p.teleport(x, y, z, p.yaw if yaw is None else yaw)
        else:
            oo = o()
            oo["x"], oo["z"], oo["y"] = x, z, y
            if yaw is not None:
                oo["yaw"] = yaw

    def walk_to(x, z, secs=20.0, hop=False):
        """The cow you're in walks there with W, turned toward it each frame."""
        for k in range(int(secs * 30)):
            if p.stay_put or p.tether:
                break               # out of the level: the cow waits there
            dx, dz = x - p.x, z - p.z
            if math.hypot(dx, dz) < 0.8:
                held_keys["w"] = 0
                return True
            p.yaw = math.degrees(math.atan2(dx, dz))
            held_keys["w"] = 1
            if hop and k % 12 == 0:
                c.input("space")
            app.step()
        held_keys["w"] = 0
        return math.hypot(x - p.x, z - p.z) < 0.8

    def shot(name):
        if OUT:
            os.makedirs(OUT, exist_ok=True)
            from panda3d.core import Filename
            from ursina import application
            application.base.win.getScreenshot().write(Filename.fromOsSpecific(os.path.join(OUT, name + ".png")))

    HINTED = [False]

    def step_done(before, label, lv, sg_want=None):
        """After a step: the objectives moved on, the step just done is ticked, the goal's still the header."""
        run(0.6)
        after = steps()
        hdr = obj()[0] if obj() else ("", None)
        check(hdr[1] is None and hdr[0].startswith("Goal: "), f"L{lv + 1} {label}: goal header kept ({hdr[0][:50]})" +
              ("" if obj() else f" [ph {c.gs.get('ph')}, tm {c.gs.get('tm')}, {[(k, v) for k, v in st().items() if k in ('out4', 'early', 'truck', 'gate')]}]"))
        check(after != before, f"L{lv + 1} {label}: the objectives moved on")
        ticked = [t for t, d in after if d]
        newly = [t for t, d in before if not d and any(t2 == t or t2.split(' (')[0] == t.split(' (')[0] or
                                                       t2 == t.split(':')[0] for t2 in ticked)]
        # (the list keeps only the last one ticked: two done at once, and it's the second of them that shows)
        check(bool(newly) or any(t not in [q for q, d in before if d] for t in ticked),
              f"L{lv + 1} {label}: the step just done is ticked")
        # what's to do and where, in the corner, and short: the plan and the how-to are on Tab's page
        up = [t for t in g.ui.obj_texts if t.text]
        long = [t.text for t in up if t.text.count("\n") > 3]
        right, bottom = g.ui.obj_box
        check(not long and right < g.ui.L + 0.03 + g.ui.OBJ_W + 0.02 and bottom > -0.12,
              f"L{lv + 1} {label}: the list keeps to its corner ({right - g.ui.L:.2f} wide, down to {bottom:.2f}) {long}")
        rows = sum(t.text.count("\n") + 1 for t in up)
        check(rows <= 7 and not any(t.text.count("\n") > 1 for t in up), f"L{lv + 1} {label}: and it's short ({rows} lines)")
        left = [t for t, d in after if not d]
        said = " ".join(" ".join(t.text for t in up).split())
        check(not left or left[0].split(": ")[0] in said, f"L{lv + 1} {label}: what's next is on the screen")
        if HINTED[0]:
            # one hint is one step (Ethan): H's rings for the step just done don't carry on to the next one
            HINTED[0] = False
            check(c.rings_t == 0 and not any(e.ring.enabled for e in getattr(c, "spot_ents", [])),
                  f"L{lv + 1} {label}: the hint's rings went with the step (rings_t {c.rings_t:.1f})")
        if sg_want is not None:
            check(c.gs.get("sg") == sg_want, f"L{lv + 1} {label}: on step {sg_want} now (sg {c.gs.get('sg')})")

    def rings(lv, label, want_labels):
        """H shows just this step's rings."""
        c.say_q = []
        g.input("h")
        run(0.5)
        got = sorted(s[4] for s in c._spots(c.gs))
        check(got == sorted(want_labels), f"L{lv + 1} {label}: H shows only {sorted(want_labels)} (got {got})")
        tints = {tuple(round(v, 2) for v in tuple(e.ring.color)[:3]) for e in c.spot_ents}
        check(tints == {marker.YELLOW}, f"L{lv + 1} {label}: they're the marker's yellow {tints}")
        line = getattr(g.ui, "popup", None)
        check(line is not None and "Moocrates" in (line.text or ""), f"L{lv + 1} {label}: Moocrates' line shows")
        shot(f"L{lv + 1}_{label}")
        HINTED[0] = True        # (left on: step_done checks they go with the step)

    def catch(pid, lv, label):
        n0 = c.caught.get(pid, 0)
        keep = (p.x, p.z) if pid != c.my_id() else (o()["x"], o()["z"])
        c._catch(pid)
        run(1.0)
        check(c.caught.get(pid, 0) == n0 + 1, f"L{lv + 1} {label}: catch counted")
        now = (p.x, p.z) if pid != c.my_id() else (o()["x"], o()["z"])
        check(math.hypot(now[0] - keep[0], now[1] - keep[1]) < 0.5, f"L{lv + 1} {label}: the other cow stayed put")
        cur = (p.x, p.z) if pid == c.my_id() else (o()["x"], o()["z"])
        near = min(math.hypot(cur[0] - s[0], cur[1] - s[2]) for s in (c._spawn(lv, k) for k in range(3)))
        check(near < 0.5, f"L{lv + 1} {label}: caught cow back at the start")
        check(math.hypot(p.x - o()["x"], p.z - o()["z"]) > 1.5, f"L{lv + 1} {label}: the two cows aren't on top of each other")

    def tab_keeps(lv, label):
        a, b = (p.x, p.z), (o()["x"], o()["z"])
        g.input("x")
        run(1.5)
        check(math.hypot(p.x - b[0], p.z - b[1]) < 0.6 and math.hypot(o()["x"] - a[0], o()["z"] - a[1]) < 0.6,
              f"L{lv + 1} {label}: X swapped cows and both stayed where they were")

    def restart(lv):
        t0 = c.gs.get("tm", 0)
        caught_before = dict(getattr(c, "caught_at_level", {}))
        c._restart_level()
        wait_play()
        run(0.5)
        check(c.gs.get("sg") == 0 and c.gs.get("lv") == lv, f"L{lv + 1} restart: back on step 0 of the same level")
        check(c.caught == caught_before, f"L{lv + 1} restart: catches on this level undone")
        check(c.gs.get("tm", 99) <= 3 or c.gs.get("tm", 0) < t0, f"L{lv + 1} restart: the clock started over")
        sx, _, sz, _ = c._spawn(lv, c.my_id())
        check(math.hypot(p.x - sx, p.z - sz) < 3.0, f"L{lv + 1} restart: you're back at the start")
        if lv == 1:
            check(all(b == -1 for b in st()["bales"]) and not st()["order"], "L2 restart: bales back in the loft")
        if lv == 2:
            check(not st()["bar"] and not g.world.doors["pasture_gate"].is_open,
                  "L3 restart: the bar's back on the pasture gate and it's shut")

    def apart(lv, label):
        check(math.hypot(p.x - o()["x"], p.z - o()["z"]) > 1.5,
              f"L{lv + 1} {label}: the two cows start apart ({math.hypot(p.x - o()['x'], p.z - o()['z']):.1f} m)")

    def level_clear(lv):
        for _ in range(int(12 * 30)):
            app.step()
            if c.gs.get("lv") != lv or c.phase in ("clear", "end"):
                return True
        return False

    c.chuck.set_on(False)
    # ------------------------------------------------------------------ level 1
    def level1():
        lv = 0
        print("LEVEL 1", flush=True)
        c._host_level(lv, "intro")
        wait_play()
        c.chuck.set_on(False)
        rings(lv, "cowshed", ["Lift the bar", "Slide the bolt"])
        b = steps()
        place("me", *coop.CS_BAR[:1], z=coop.CS_BAR[1] - 0.9)          # roughly there: the area's wider than the ring
        place("other", coop.CS_BOLT[0] + 0.8, coop.CS_BOLT[1] - 0.6)
        run(2.5)
        step_done(b, "cowshed", lv, 1)
        rings(lv, "gate", ["Gate hook", "Gate hook"])
        b = steps()
        (ax, az), (bx, bz) = coop.L1_LATCHES
        place("me", ax + 0.9, az + 1.0)
        place("other", bx - 1.0, bz + 0.8)
        run(2.5)
        step_done(b, "gate", lv, 2)
        # the sent-back cow, behind the gate Chuck shut: one out, the other caught
        place("me", -10.0, -35.0)
        c.chuck.set_on(True)
        st()["shutting"] = 1
        c._chuck_arrives(("shut_gate", -16.0, -35.0))
        c.chuck.set_on(False)
        run(1.0)
        check(bool(st()["shut"]), "L1 Chuck shut the pasture gate")
        catch(1 - c.my_id(), lv, "other cow caught behind the shut gate")
        check(c.gs.get("sg") == 1 and any(t.startswith("Open the pasture gate again") for t, d in steps() if not d),
              "L1 the shut gate shows as the step again")
        rings(lv, "gate_again", ["Lean on the gate"])
        g.input("x")
        run(1.0)
        ok = walk_to(-20.6, -37.4, 15) and walk_to(-12.0, -37.0, 15)
        check(ok and p.x > -16.5, f"L1 sent-back cow got out alone, leaning on the gate off its middle (x {p.x:.1f})")
        g.input("x")
        run(1.0)
        rings(lv, "shed", ["Hold the door", "In here for the cutters"])
        b = steps()
        ce = c.cutters_ent
        wx, wy, wz = coop.L1_CUTTERS_WALL
        check(ce.enabled and abs(ce.x - wx) < 0.2 and abs(ce.z - wz) < 0.2 and abs(ce.y - wy) < 0.1,
              f"L1 the wire cutters hang on the shed's back wall ({ce.x:.2f}, {ce.y:.2f}, {ce.z:.2f})")
        place("me", coop.L1_SHED_PLATE[0] + 0.7, coop.L1_SHED_PLATE[1] + 0.5)
        run(1.0)
        place("other", coop.L1_CUTTERS[0] + 0.5, coop.L1_CUTTERS[1], yaw=-90.0)
        g.input("x")          # into the cow by the cutters; the one on the plate keeps the door open
        run(1.5)
        check(st()["cut_by"] == -1, "L1 walking up to the cutters doesn't take them: E does")
        check(g.ui.prompt.text == "[E] Take the wire cutters", f"L1 the prompt says E takes them ({g.ui.prompt.text!r})")
        shot("L1_cutters_on_the_wall")
        g.input("e")
        run(1.0)
        check(st()["cut_by"] == c.my_id(), "L1 E took the cutters")
        check(c.cutters_fp is not None and c.cutters_fp.enabled and not ce.enabled,
              "L1 the cow carrying the cutters sees them low in her view")
        shot("L1_cutters_carried")
        # G puts them down for the other cow to take (Ethan: "can you drop items so your players can take them?")
        g.input("g")
        run(0.8)
        ca = st()["cut_at"]
        check(st()["cut_by"] == -1 and ce.enabled and math.hypot(ca[0] - p.x, ca[1] - p.z) < 2.6,
              f"L1 G puts the cutters down in front of her ({ca[0]:.1f}, {ca[1]:.1f}; she's at {p.x:.1f}, {p.z:.1f})")
        shot("L1_cutters_put_down")
        place("me", ca[0], ca[1] - 0.6)
        run(0.4)
        g.input("e")
        run(0.8)
        check(st()["cut_by"] == c.my_id(), "L1 and E takes them up again")
        g.input("x")
        run(0.5)
        oo = o()
        check(ce.enabled and not c.cutters_fp.enabled and math.hypot(ce.x - oo["x"], ce.z - oo["z"]) < 2.1 and ce.y > 0.6,
              f"L1 the other cow carries them in her mouth ({math.hypot(ce.x - oo['x'], ce.z - oo['z']):.2f} m from her)")
        step_done(b, "cutters", lv, 3)
        catch(c.my_id(), lv, "the cow you're in caught once")
        catch(c.my_id(), lv, "the cow you're in caught twice")
        tab_keeps(lv, "after two catches")
        rings(lv, "cut", ["Cut here", "Stand on the breaker button"])
        b = steps()
        # the cow with the cutters is the one you're in now (you tabbed into her); the other leans on the breaker
        holder = st()["cut_by"]
        check(holder == c.my_id(), "L1 the cutters stayed with the cow that had them")
        place("other", coop.L1_BREAKER[0] + 0.6, coop.L1_BREAKER[1] + 1.4 + 0.6)
        place("me", coop.L1_CUT[0] + 0.8, coop.L1_CUT[1] + 0.5)
        run(coop.L1_CUT_SECS + 2.0)
        step_done(b, "cut", lv, 4)
        wp = g.world.wire_patch
        check(wp["cut"].enabled and not wp["whole"].enabled, "L1 the wire patch in the south fence shows cut through")
        shot("L1_wire_cut")
        rings(lv, "out", ["Out through the hole"])
        place("me", coop.L1_CUT[0], coop.L1_CUT[1] - 4.0)
        place("other", coop.L1_CUT[0] + 1, coop.L1_CUT[1] - 4.0)
        check(level_clear(lv), "L1 everyone out: level cleared")
        wait_play()

    # ------------------------------------------------------------------ level 2
    def level2():
        lv = 1
        print("LEVEL 2", flush=True)
        c._host_level(lv, "intro")
        wait_play()
        c.chuck.set_on(False)
        apart(lv, "start")
        c.chuck.set_on(False)
        rings(lv, "trough", ["Shove the trough", "Shove the trough"])
        b = steps()
        px, pz = coop.L2_PUSH
        place("me", px - 0.5, pz - 0.9)
        place("other", px - 0.4, pz + 0.9)
        for _ in range(40):
            run(0.5)
            if st()["tr"] >= coop.L2_TROUGH_OUT:
                break
        step_done(b, "trough", lv, 1)
        # the sent-back cow: the gap stays open; she walks back out through it alone
        place("me", -12.0, -66.1)
        catch(1 - c.my_id(), lv, "other cow caught after the trough")
        g.input("x")
        run(1.0)
        ok = walk_to(-20.5, -66.1, 20) and walk_to(-12.5, -66.1, 15)
        check(ok, f"L2 sent-back cow walked out through the trough's gap alone (at {p.x:.1f}, {p.z:.1f})")
        g.input("x")
        run(1.0)
        rings(lv, "brace", ["Brace", "Walk into her"])
        b = steps()
        place("other", coop.L2_BRACE[0] + 0.5, coop.L2_BRACE[1] + 0.4)
        place("me", coop.L2_BRACE[0] + 1.6, coop.L2_BRACE[1])
        run(2.0)
        step_done(b, "leg up", lv, 2)
        check(p.y > coop.LOFT_Y - 0.3, f"L2 the cow you're in went up into the loft (y {p.y:.1f})")
        rings(lv, "loft", ["Push from here", "Push from here", "Catch it here", "Catch it here"])
        b = steps()
        # walk into the west row from behind, with the keys
        place("me", 19.75, 10.6, coop.LOFT_Y, 180.0)
        run(0.3)
        held_keys["w"] = 1
        for _ in range(9 * 30):
            app.step()
            if sum(1 for v in st()["bales"] if v in (-2, -5)) >= 2:
                break
        held_keys["w"] = 0
        run(1.5)
        check(sum(1 for v in st()["bales"] if v == -2) >= 2, f"L2 pushing slid the west row off the edge: {st()['bales']}")
        for _ in range(5 * 30):                 # and the east row, as a pushing cow drives it
            if st()["bales"][1] == -1:
                c._slide_bales(3, 1, -coop.L2_SLIDE / 30)
            app.step()
        run(1.0)
        step_done(b, "bales down", lv, 3)
        # carry: E picks up, E puts down anywhere, E at the broken fence lays a step; a catch drops it where she was
        place("me", 18.4, coop.L2_LAND_Z + 0.4, 0.0, 90.0)
        run(0.6)
        check(g.ui.prompt.text == "[E] Pick up the hay bale", f"L2 prompt by a bale: {g.ui.prompt.text!r}")
        g.input("e")
        run(0.5)
        mine = [i for i, v in enumerate(st()["bales"]) if v == c.my_id()]
        check(len(mine) == 1, "L2 E picked a bale up")
        check(g.ui.prompt.text == "[E] Put the bale down", f"L2 prompt while carrying: {g.ui.prompt.text!r}")
        place("me", 30.0, -14.0, 0.0, 90.0)
        run(0.5)
        g.input("e")
        run(0.5)
        i = mine[0]
        check(st()["bales"][i] == -2 and math.hypot(st()["bp"][i][0] - p.x, st()["bp"][i][1] - p.z) < 2.0,
              "L2 E put it down in front of her, out in the yard")
        g.input("e")
        run(0.5)
        check(st()["bales"][i] == c.my_id(), "L2 and picked it up again")
        catch(c.my_id(), lv, "caught while carrying")
        check(st()["bales"][i] == -2, "L2 the bale dropped where she was caught")
        catch(c.my_id(), lv, "caught twice")
        tab_keeps(lv, "after the catches")
        g.input("x")
        run(1.0)
        laid_before = len(st()["order"])
        for k in range(3):
            lying = [j for j, v in enumerate(st()["bales"]) if v == -2]
            if not lying:
                break
            j = lying[0]
            place("me", st()["bp"][j][0] - 1.4, st()["bp"][j][1], 0.0, 90.0)
            run(0.5)
            g.input("e")
            run(0.4)
            place("me", coop.L2_STAIR[0] - 2.0, coop.L2_STAIR[1], 0.0, 90.0)
            run(0.5)
            if k == 0:
                check(g.ui.prompt.text == "[E] Put the bale on the steps", f"L2 prompt at the broken fence: {g.ui.prompt.text!r}")
                rings(lv, "carry", ["E: pick it up"] * len([v for v in st()["bales"] if v == -2]) + ["Broken fence"])
            if k == coop.L2_NEED - 1:
                # the last one goes on top of the others, and it takes somebody up there to have it handed to her
                g.input("e")
                run(0.6)
                check(len(st()["order"]) == laid_before + k and st()["bales"][j] == c.my_id(), "L2 nobody up there: she's still got the last bale")
                x, z, _ = coop.L2_STEPS[1]
                place("other", x, z, 0.9)
                run(0.5)
            g.input("e")
            run(0.6)
            check(len(st()["order"]) == laid_before + k + 1, f"L2 bale {k + 1} laid as a step")
        check(len(st()["order"]) >= coop.L2_NEED, "L2 three steps laid")
        run(0.6)
        check(any(d for t, d in steps() if t.startswith("Carry the bales")), "L2 the carry step is ticked")
        check(any(t.startswith("Get everyone over the broken fence") for t, d in steps()), "L2 the climb step shows")
        rings(lv, "steps", ["Up and over"])
        # both cows climb over, with the keys: the one who's up there first (she's in the other one's way)
        g.input("x")
        run(1.0)
        check(p.y > 1.7, f"L2 the cow it was handed to is standing on it (y {p.y:.1f})")
        walk_to(84.0, coop.L2_STAIR[1], 12, hop=True)
        check(p.x > coop.L2_OUT_X, f"L2 the cow you're in climbed over (x {p.x:.1f})")
        run(0.5)
        check(any("(1/2)" in t for t, d in steps()), "L2 one over: the climb step counts 1/2")
        g.input("x")
        run(1.0)
        place("me", 75.0, coop.L2_STAIR[1] + 0.5, 0.0, 90.0)
        walk_to(84.0, coop.L2_STAIR[1] + 0.5, 12, hop=True)
        check(level_clear(lv), "L2 both over: level cleared")
        wait_play()
        check(c.gs.get("lv") == coop.ORDER[coop.ORDER.index(1) + 1], "and on to the next one in the order they're played in")

    # ------------------------------------------------------------------ level 3
    def level3():
        lv = 2
        print("LEVEL 3", flush=True)
        c._host_level(lv, "intro")
        wait_play()
        c.chuck.set_on(False)
        apart(lv, "start")
        c.chuck.set_on(False)
        sx, sz, _ = coop.LEVELS[2]["spawn"]
        check(coop.PASTURE[0] < p.x < coop.PASTURE[1] and coop.PASTURE[2] < p.z < coop.PASTURE[3]
              and coop.PASTURE[0] < o()["x"] < coop.PASTURE[1], f"L3 both cows start penned in the pasture ({p.x:.1f}, {p.z:.1f})")
        rings(lv, "boost", ["Brace here", "Walk into her"])
        b = steps()
        # a leg up: the cow you're in braces by the water butt; the other walks into her and goes over the fence
        bx, bz = coop.L3_BOOST
        place("me", bx, bz, yaw=90.0)
        place("other", bx - 3.0, bz, yaw=90.0)
        run(0.5)
        check(not st()["boost"], "L3 nobody goes over without walking into the braced cow")
        g.input("x")                      # into the climber; the braced cow stays put
        run(0.5)
        climber = c.my_id()
        walk_to(bx - 1.2, bz, 8)
        for _ in range(30):
            held_keys["w"] = 1
            p.yaw = 90.0
            run(0.1)
            if st()["boost"]:
                break
        held_keys["w"] = 0
        run(1.5)                            # the climb over, animated on her own copy
        check(st()["boost"] == 1 and st().get("boost_last") == climber, "L3 walking into the braced cow: up on her back")
        check(p.x > coop.PASTURE[1] and abs(p.y) < 0.3 and not g.player.frozen,
              f"L3 ...and over the east fence, landed outside ({p.x:.1f}, {p.y:.1f}, {p.z:.1f})")
        shot("L3_boost_over")
        step_done(b, "boost", lv, 1)
        rings(lv, "bar", ["E: lift the bar"])
        b = steps()
        check(not g.world.doors["pasture_gate"].is_open, "L3 the pasture gate's barred shut")
        walk_to(coop.L3_BAR[0], coop.L3_BAR[1], 25)
        run(0.3)
        check(g.ui.prompt.text == "[E] Lift the bar off the gate", f"L3 at the gate, E lifts the bar ({g.ui.prompt.text!r})")
        g.input("e")
        run(1.5)
        check(st()["bar"] == 1 and g.world.doors["pasture_gate"].is_open, "L3 the bar's off and the pasture gate swings open")
        shot("L3_bar_lifted")
        step_done(b, "bar", lv, 2)
        # the braced cow walks out through the open gate (keys, not teleporting)
        g.input("x")
        run(0.5)
        ok = walk_to(-22.0, -36.0, 25) and walk_to(-14.0, -35.0, 15)
        check(ok and p.x > coop.PASTURE[1], f"L3 the cow still in walked out through the gate ({p.x:.1f}, {p.z:.1f})")
        # the sent-back cow: the gate stays open; she walks out alone
        catch(c.my_id(), lv, "caught after the gate opened")
        ok = walk_to(-22.0, -36.0, 30) and walk_to(-14.0, -35.0, 15)
        check(ok, f"L3 sent-back cow walked out through the open pasture gate alone ({p.x:.1f}, {p.z:.1f})")
        rings(lv, "plank", ["Lift an end", "Lift an end", "Lay it here"])
        b = steps()
        pk = st()["plank"]
        place("me", pk[0] - 1.0, pk[1] + 0.5)
        place("other", pk[0] + 1.0, pk[1] - 0.5)
        for k in range(40):                      # both cows walk it over to the grid, a little at a time
            tx, tz = coop.L3_GRID
            for who in ("me", "other"):
                x, z = (p.x, p.z) if who == "me" else (o()["x"], o()["z"])
                d = math.hypot(tx - x, tz - z)
                if d > 0.5:
                    place(who, x + (tx - x) / d * 0.9, z + (tz - z) / d * 0.9)
            run(0.25)
            if st()["laid"]:
                break
        step_done(b, "plank", lv, 3)
        catch(c.my_id(), lv, "caught once")
        catch(c.my_id(), lv, "caught twice")
        check(bool(st()["laid"]), "L3 the plank stays on the grid after the catches")
        rings(lv, "fuse", ["Hold the fuse box"])
        b = steps()
        place("me", coop.L3_FUSE[0] - 0.8, coop.L3_FUSE[1] + 0.6)
        run(coop.L3_FUSE_SECS + 1.5)
        step_done(b, "fuse", lv, 4)
        rings(lv, "lever", ["Hold the lever", "Then through here"])
        b = steps()
        place("me", coop.L3_LEVER[0] - 1.6 + 0.9, coop.L3_LEVER[1] + 0.6)
        run(coop.L3_LEVER_SECS + 1.0)
        check(bool(st()["gate"]), "L3 holding the lever opened the gate")
        run(0.5)
        check(any(t.startswith("Open the main gate") and d for t, d in steps()), "L3 the lever step is ticked while it's open")
        place("other", 0.0, coop.L3_OUT_Z + 2.0)
        place("me", 0.5, coop.L3_OUT_Z + 2.0)
        check(level_clear(lv), "L3 everyone out: level cleared")
        wait_play()

    # ------------------------------------------------------------------ level 4
    def level4():
        lv = 3
        print("LEVEL 4", flush=True)
        c._host_level(lv, "intro")
        wait_play()
        c.chuck.set_on(False)
        apart(lv, "start")
        c.chuck.set_on(False)
        # (the ins and outs of the plant are linecheck.py's)
        rings(lv, "trolley", ["Push the trolley here"])
        bot = Solo(app, g)
        b = steps()
        check(bot.incident(), "L4 an incident: the trolley, the pedal, the hook and the cord")
        c.chuck.set_on(False)
        run(0.5)
        step_done(b, "an incident", lv, 1)
        rings(lv, "door", ["Out"])
        catch(1 - c.my_id(), lv, "the other cow caught")
        b = steps()
        check(bot.out(), f"L4 out of the back door ({p.x:.1f}, {p.z:.1f})")
        run(0.5)
        step_done(b, "out of the plant", lv, 2)
        # two lanterns: Moogenes gives his to whoever tells him what it's for, the other hangs on Chuck's porch
        T = coop.cooptruck
        rings(lv, "lanterns", ["Lantern", "Lantern"])
        place("me", T.MOOGENES[0] + 1.6, T.MOOGENES[1] - 1.8)
        run(0.3)
        check(c._bale_action(c.gs) is None and c._near_crew() == "sirloin", "L4 Moogenes wants to know what it's for first")
        g.input("e")
        run(0.5)
        c.say_q = []
        run(0.3)
        b = steps()
        g.input("e")
        run(0.6)
        check(st()["lamps"][0][2] == c.my_id(), "L4 E takes his lantern")
        moog = g.cows["sirloin"].model.lantern
        check(not moog.enabled, "L4 and he isn't wearing it any more")
        place("me", 10.0, 25.0)
        run(0.4)
        check(len(c.chuck.lit) == 1, "L4 a lit lantern shows a cow up")
        p.crouch_toggle = True
        run(0.6)
        check(not c.chuck.lit, "L4 not while she sneaks with it under her chin")
        p.crouch_toggle = False
        run(0.6)
        catch(c.my_id(), lv, "a cow with a lantern caught")
        lamp = st()["lamps"][0]
        run(4.0)            # (for a moment after he's caught her she can't pick anything up)
        check(lamp[2] == -1 and math.hypot(lamp[0] - 10.0, lamp[1] - 25.0) < 1.5, f"L4 the lantern's where she was caught {lamp}")
        place("me", 10.0, 24.0)
        run(0.3)
        g.input("e")
        run(0.4)
        check(st()["lamps"][0][2] == c.my_id(), "L4 and she can pick it up again")
        place("me", T.STAND[0][0], T.STAND[0][1], yaw=0.0)
        g.input("x")
        run(0.5)
        place("me", T.PORCH[0] - 1.2, T.PORCH[1], y=0.8)
        run(0.5)
        g.input("e")
        run(0.6)
        check(st()["lamps"][1][2] == c.my_id(), "L4 E takes the one on the porch")
        step_done(b, "both lanterns", lv, 3)
        # headlights: both up, level, a little apart and still; and a horn: two moos at once
        rings(lv, "headlights", ["Headlight", "Headlight"])
        place("me", T.STAND[1][0], T.STAND[1][1] - 3.0, yaw=0.0)
        run(0.5)
        check(not c.gs["ln"], "L4 one behind the other isn't a pair of headlights")
        place("me", T.STAND[1][0], T.STAND[1][1], yaw=0.0)
        run(0.5)
        check(c.gs["ln"] == 1, "L4 side by side, they are")
        c.chuck.start_patrol(T.L4_ROUTE, night=True, torch=True)
        c.chuck.place(25.0, 48.0, 300.0)
        run(1.5)
        check(max(c.chuck.susp.values(), default=0.0) < 0.05, "L4 he can't make a cow out behind the lights")
        g.input("m")
        run(1.6)
        g.input("n")
        run(0.5)
        check(not c.gs["ea"], "L4 two moos a second and a half apart aren't a horn")
        run(1.0)
        b = steps()
        g.input("m")
        run(0.3)
        g.input("n")
        run(0.3)
        check(c.gs["ea"] == 1 and c.chuck.mode == "errand", "L4 together they are, and he comes to let the truck in")
        step_done(b, "the truck", lv, 4)
        place("me", 6.0, 70.0)
        run(1.6)
        check(not c.gs["ea"] and c.chuck.mode != "errand", "L4 the lights go out: he isn't so sure any more")
        place("me", T.STAND[1][0], T.STAND[1][1], yaw=0.0)
        run(1.0)
        b = steps()
        g.input("m")
        run(0.2)
        g.input("n")
        for _ in range(80):
            run(0.5)
            if c.gs["gt"]:
                break
        check(c.gs["gt"] == 1 and st()["early"] == 2, "L4 he opens the main gate himself")
        c.chuck.set_on(False)
        step_done(b, "the gate", lv, 5)
        rings(lv, "gate", ["Out through the gate"])
        check(walk_to(0.5, 91.0, 12), f"L4 out over the plank and through the gate ({p.x:.1f}, {p.z:.1f})")
        place("other", -1.0, 91.5)
        check(level_clear(lv), "L4 both out: level cleared")
        c._host_level(lv, "intro")
        wait_play()
        c.chuck.set_on(False)
        check(moog.enabled and st()["lamps"][0][:2] == [T.MOOGENES[0], T.MOOGENES[1]] and not c.gs["gt"],
              "L4 played again: the lanterns are back where they were and the gate's shut")
        restart(lv)

    # Restart level on every level, part way in, after a catch (and on level 2, carrying a bale)
    def restarts():
        print("RESTARTS", flush=True)
        for lv in range(4):
            c._host_level(lv, "intro")
            wait_play()
            c.chuck.set_on(False)
            c.caught_at_level = dict(c.caught)
            if lv == 0:
                place("me", coop.CS_BAR[0], coop.CS_BAR[1])
                place("other", coop.CS_BOLT[0], coop.CS_BOLT[1])
                run(2.5)
            elif lv == 1:
                st()["tr"] = coop.L2_TROUGH_OUT
                st()["lift"] = 1
                st()["bales"][0] = -2
                st()["bp"][0] = [19.75, coop.L2_LAND_Z, 0.0, 0.0]
                place("me", 18.4, coop.L2_LAND_Z + 0.4, 0.0, 90.0)
                run(0.5)
                g.input("e")
                run(0.5)
                check(st()["bales"][0] == c.my_id(), "L2 (carrying a bale before the restart)")
            elif lv == 2:
                st()["bar"] = 1                 # part way: the gate's open
                run(1.0)
            else:
                c._own().line._incident(st())       # part way: one of them's out of the plant
                place("other", *coop.L4_OUT)
                run(1.0)
            check(c.gs.get("sg", 0) > 0 or lv in (1, 2), f"L{lv + 1} (part way in before the restart)")
            catch(1 - c.my_id(), lv, "caught before the restart")
            restart(lv)
            if lv == 1:
                check(not any(v >= 0 for v in st()["bales"]), "L2 restart: nobody's carrying a bale")
                check(not c._bale_action(c.gs) or c._bale_action(c.gs)[0] != "down", "L2 restart: no put-down prompt left")
            place("me", *c._spawn(lv, c.my_id())[0:1], z=c._spawn(lv, c.my_id())[2])
            run(0.3)

    for k, f in (("1", level1), ("2", level2), ("3", level3), ("4", level4), ("r", restarts)):
        if k in PARTS:
            f()
    check(not unasked["says"], "Moocrates only talks when asked (H, or E by him), apart from each level's opening line"
          + "".join(f"\n         unasked: {s}" for s in unasked["says"][:5]))
    check(unasked["rings"] == 0, f"no ring without H ({unasked['rings']} frames with one)")
    print(f"  (largest game block: {wire['max']} bytes, at {wire['at']}; the limit is {netproto.MAX_GAME_BYTES})")
    print(f"  (largest text block: {wire['tmax']} bytes; the limit is {netproto.MAX_TEXT_BYTES})")
    check(corner and not any("\n" in t for t in corner), f"the corner of the screen: a step's one line, as the story's are "
          f"(longest: {max(corner, key=len)!r})" + "".join(f"\n         two lines: {t!r}" for t in corner if "\n" in t))
    check(wire["big"] == 0, f"every game block fits in its packet ({wire['big']} too big)")
    check(wire["tbig"] == 0, f"every text block fits in its packet ({wire['tbig']} too big)")
    check(not wire["cut"], "no text in the game block is cut short on the way to a guest" +
          "".join(f"\n         cut: {s}" for s in sorted(wire["cut"])[:6]))
    print("FAILS:", len(FAILS), flush=True)
    for f in FAILS:
        print("  -", f)
    os._exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
