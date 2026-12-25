"""The other philosophers in co-op (coop.COOP_TALK), and Moocrates' question for each level.

    python tools/philocheck.py [SHOT_DIR]        (Linux: xvfb-run -a python ...)

On every level, playing both cows: each one stands where she should, clear of props, plates, clovers, the other cows
and where you start; E by her is for talking to her; everything she says is hers, fits on the screen and comes once
(what's split in two halves gives each cow her own); then the prompt goes. Nobody speaks up unasked, and a level
restarted doesn't start them over. Moocrates gives the hint first, then his question, then the hint again. The lights
in the plant and Moogenes' lantern are on where they should be and off after. After leaving, the cows are as the story
left them, after the ending (with a player whose name looks like markup). Prints ok/FAIL per check and PHILOCHECK OK / FAILED; a screenshot of each in SHOT_DIR.
"""
from __future__ import annotations

import math
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))


def main():
    shots = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="philocheck_")
    Path(shots).mkdir(parents=True, exist_ok=True)
    os.environ["BREAKOWT_SAVE_DIR"] = tempfile.mkdtemp(prefix="philocheck_save_")
    import harness
    from breakowt import coop
    from breakowt.npc import FRIENDS
    from breakowt.ui import text_width
    app, g = harness.boot(size=(1280, 720), fps=30)
    fails = []

    def check(ok, what):
        print(("ok   " if ok else "FAIL ") + what, flush=True)
        if not ok:
            fails.append(what)

    def until(cond, limit=1500):
        for _ in range(limit):
            if cond():
                return True
            app.step()
        return cond()

    def box():
        return g.ui.popup.text.replace("\n", " ") if g.ui.popup_bg.enabled else ""

    def stand_by(cow, r=2.9):
        """In front of her (or as near to it as there's room), looking at her."""
        for turn in (0, 30, -30, 60, -60, 90, -90, 130, -130, 180):
            a = math.radians(cow.yaw + turn)
            x, z = cow.x + math.sin(a) * r, cow.z + math.cos(a) * r
            if not g.phys.blocked_at(x, z, 0.9):
                break
        g.player.teleport(x, 0.0, z, math.degrees(math.atan2(cow.x - x, cow.z - z)))
        g.player.pitch = 0.0
        harness.step(app, 25)               # (long enough for a grazing one to look up)

    def hear(name):
        """Press E, then Enter through the boxes; each one as it's shown."""
        g.input("e")
        out = []
        for _ in range(12):
            harness.step(app, 2)
            if not box():
                break
            t = box()
            out.append(t)
            lines = g.ui.popup.text.split("\n")
            wide = max(text_width(ln, 1.05) for ln in lines)
            if len(lines) > 3 or wide > g.ui.R - g.ui.L - 0.1:
                check(False, f"{name}: a box too big for the screen ({len(lines)} lines): {t[:50]}")
            if len(out) == 1:
                harness.shot(app, str(Path(shots) / f"L{c.level + 1}_{name}_{len(heard)}"))
            g.input("enter")
        return out

    from breakowt.story import Story
    homes = {k: (v[0], v[2]) for k, v in Story.FRIEND_SPOTS.items()}
    coop.begin(g, "solo", level=0)
    until(lambda: g.coop is not None and g.coop.gs.get("ph") == "play" and g.ui.card_alpha < 0.01)
    c = g.coop
    heard = []
    for lv, L in enumerate(coop.LEVELS):
        if lv:
            c._host_level(lv, "intro")
            until(lambda: c.gs.get("ph") == "play" and g.ui.card_alpha < 0.01 and c.level == lv)
        c.chuck.set_on(False)
        want = coop.COOP_TALK[L["key"]]
        print(f"LEVEL {lv + 1}: {', '.join(FRIENDS[k][0] for k in want)}", flush=True)
        check(set(c.crew) == set(want) and all(g.cows[k].visible == (k in want or k in (coop.FRIEND, coop.SHOP_COW))
                                               for k in g.cows), f"L{lv + 1}: those cows are out, and no others")
        # nobody says a word but Moocrates' opening line
        harness.step(app, 40)
        own = [box()]
        while c.say_q or box():
            g.input("enter")
            harness.step(app, 2)
            own.append(box())
        check(all(b.startswith("Moocrates") for b in own if b), f"L{lv + 1}: only Moocrates' opening line unasked")
        for i in range(2):
            for k, co in c.crew.items():
                name = co.name
                if i == 0:
                    co.col.enabled = False
                    free = not g.phys.blocked_at(co.x, co.z, 1.0)
                    co.col.enabled = True
                    start = min(math.hypot(co.x - c._spawn(lv, q)[0], co.z - c._spawn(lv, q)[2]) for q in range(4))
                    others = [(o.x, o.z) for o in list(c.crew.values()) + [c.friend, c.shop_cow] + c.herd_on if o is not co]
                    cow = min(math.hypot(co.x - x, co.z - z) for x, z in others)
                    spots = [(pl.x, pl.z) for pl in c.plates] + c._clover_spots(lv) + [xz for _, xz in coop.COOP_ITEMS]
                    spot = min(math.hypot(co.x - x, co.z - z) for x, z in spots)
                    check(free and start > 5.0 and cow > 2.5 and spot > 3.0,
                          f"L{lv + 1} {name}: stands clear (free {free}, {start:.1f} m from the start, {cow:.1f} from the "
                          f"next cow, {spot:.1f} from anything you use)")
                    check(not co.col.sight, f"L{lv + 1} {name}: doesn't hide you from Chuck")
                stand_by(co)
                t = want[k]
                if i == 0 or "half" in t:
                    check(g.ui.prompt.text == f"[E] Talk to {name}", f"L{lv + 1} {name}: the prompt ({g.ui.prompt.text!r})")
                    lines = hear(name)
                    src = t["half"][i] if "half" in t else t["say"]
                    check(len(lines) == len(src) and all(ln.startswith("You: " if isinstance(s, tuple) else f"{name}: ")
                                                         for ln, s in zip(lines, src)),
                          f"L{lv + 1} {name}: cow {i + 1} hears all {len(src)} of her lines")
                    heard += [ln for ln in lines]
                if i == 1 and L["key"] == "truck" and k == "sirloin":
                    # he's asked what it's for: now E is for his lantern (cooptruck.py)
                    check(g.ui.prompt.text == "[E] Take his lantern", f"L{lv + 1} {name}: then his lantern's yours "
                                                                      f"({g.ui.prompt.text!r})")
                elif i == 1:        # (after both halves)
                    lines = hear(name)
                    check(lines and lines[0].startswith(name), f"L{lv + 1} {name}: a last word if you ask again")
                    heard += lines
                    harness.step(app, 3)
                    check(g.ui.prompt.text == "" or not g.ui.prompt.enabled or "Talk" not in g.ui.prompt.text,
                          f"L{lv + 1} {name}: then she's done, and so's the prompt")
                    g.input("e")
                    harness.step(app, 3)
                    check(not box(), f"L{lv + 1} {name}: ... and E")
            g.input("x")        # (X swaps cows: Tab is the map now)
            harness.step(app, 5)
            back = c._spawn(lv, 1 - c.my_id())      # the cow you've left goes back out of the way
            c.core.other.update(x=back[0], z=back[2])
        # Moocrates: the step's hint, then his question, then the step again
        stand_by(c.friend)
        a, b, d = hear("Moocrates"), hear("Moocrates"), hear("Moocrates")
        check(a == d and a != b and len(b) == len(L["ask"]) and "?" in "".join(b),
              f"L{lv + 1} Moocrates: the hint, then his question, then the hint again")
        heard += b
        if lv == 0:
            # restart with somebody halfway through a talk: she doesn't finish it over the title card
            c._cow_says(g.cows["sirloin"], ["One.", "Two.", "Three."])
            harness.step(app, 3)
            talking = bool(box()) and len(c.say_q) == 2
            c._host_level(lv, "intro")
            over = []

            def playing():
                over.append(box())
                return len(over) > 5 and c.gs.get("ph") == "play" and g.ui.card_alpha < 0.01
            until(playing)
            check(talking and not any("Moogenes" in b for b in over[5:]),
                  "L1 restarted mid-talk: nobody goes on talking over the next title")
            c.chuck.set_on(False)
            check(all(c._crew_line(k) is None for k in c.crew), "L1 restarted: they don't start over")
        lamps = g.env.lamps
        check(("coop_exit" in lamps) == (lv == 3) and ("coop_lantern" in lamps) == (lv in (2, 3)) and
              ("truck_lamp1" in lamps) == (lv == 3),
              f"L{lv + 1}: the exit sign's light (the plant), Moogenes' lantern's (at night) and the porch one's: "
              f"{sorted(lamps)}")
        if lv == 3:
            # a cow standing up against the plant's wall: her nose doesn't come out of it (it's 75.8 to 76.2), and away
            # from any wall she's drawn right where she is
            r = next(iter(c.remotes.values()))
            c.core.other.update(x=74.7, z=-38.0, yaw=90.0)
            harness.step(app, 45)
            nose = r.model.getTightBounds(r.model.getParent())[1][0]
            c.core.other.update(x=66.0, z=-43.0, yaw=90.0)
            harness.step(app, 45)
            check(nose < 75.95 and abs(r.model.getX() - 66.0) < 0.05,
                  f"L4: a cow up against the wall keeps her nose inside it (it's at x {nose:.2f})")
    check(len(heard) == len(set(heard)), f"no line comes twice ({len(heard)} boxes, {len(set(heard))} different)")
    print(f"     {len(heard)} boxes in all", flush=True)
    # the ending puts everyone's name over her cow: a name is only ever a name (Ursina's Text took "<" for markup and
    # raised, on every player's screen)
    c.core.other["name"] = "<scale:x> <"
    c._set_phase("end")
    until(lambda: c.ending, 200)
    names = [t.text for e in c.end_ents for t in e.children if hasattr(t, "use_tags")]
    check("<scale:x> <" in names, f"the ending: any name at all goes over a cow {names}")
    check(not c.crew and not any(g.cows[k].visible for k in ("moozart", "sirloin", "cowpernicus", "moomaw")),
          "the ending: the philosophers aren't in it")
    until(lambda: g.coop is None, 2500)
    check(g.coop is None and g.state == "title", "the ending plays through to the title screen")
    harness.step(app, 10)
    off = [k for k, co in g.cows.items() if not (co.visible and co.col.enabled and co.col.sight and co.ia.enabled) or
           math.hypot(co.x - homes[k][0], co.z - homes[k][1]) > 0.5]
    check(not off, f"after leaving: every cow's back where the story has her {off or ''}")
    check(not {"coop_exit", "coop_lantern", "plant"} & set(g.env.lamps), "after leaving: co-op's lights are off")
    print("PHILOCHECK " + ("OK" if not fails else f"FAILED ({len(fails)})"), flush=True)
    os._exit(0 if not fails else 1)


if __name__ == "__main__":
    main()
