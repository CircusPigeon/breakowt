"""Co-op menu check: every way into a co-op level from the title screen opens the level it names.

    xvfb-run -a python tools/coopmenu.py [solo|host]          (only the one of them)

Single player (both cows) and Host: Everybody Out, and every level, both ways in (The six levels for level 1, and Level select): clicks
through the title pages with the buttons' own handlers, as a click runs them, waits for the level to start and checks that the host state, the level that got built, the
big title card and the HUD title all name the level that was picked. Also checks that practising alone never
shows the "waiting for another cow" lobby, that Esc can't open the menu over the level-start title, and that the
level's music is playing.
Exit code 0 when all pass. (Joining is checked by coopjoin.py, which runs a real host and guest.)
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

PORT = 47611


def click(g, label):
    """Run the title button whose label starts with label, as a click would. Fails if there isn't one."""
    for b in g.story.title_buttons:
        if b.text.strip().startswith(label):
            b._cb()
            return
    raise AssertionError(f"no button {label!r} in {[b.text for b in g.story.title_buttons]}")


def main():
    import harness
    from coopjoin import chuck_drawn, rouse          # (first: it finds a save folder of its own for the game to use)
    from breakowt import coop
    app, g = harness.boot(size=(960, 540), fps=30)
    g.apply_quality("low")
    g.story.start(0)
    harness.step(app, 20)
    fails = []
    n = 0
    # (i is its place in LEVELS; no, the number the player sees, is its place in the order they're played)
    runs = [(m, lab, i, way) for m, lab in (("solo", "Single player"), ("host", "Host a game")) if m in (sys.argv[1:] or ("solo", "host"))
            for i in [coop.HERD_LV, *coop.ORDER]
            for way in (("open",) if i == coop.HERD_LV else ("new", "select") if i == 0 else ("select",))]
    for mode, label, i, way in runs:
            L, no = coop.LEVELS[i], 0 if way == "open" else coop.level_no(i)
            n += 1
            g.story.open_title("coop")
            harness.step(app, 2)
            if way == "open":
                click(g, L["name"])
            elif way == "new":
                click(g, "The six levels")
            else:
                click(g, "Level select")
                harness.step(app, 2)
                click(g, f"Level {no}:")
            harness.step(app, 2)
            if g.story.title_mode != "coop_how":
                fails.append(f"{mode}: picking level {no} went to {g.story.title_mode}, not how-to-play")
                continue
            # the Join page is reachable from here and its Back comes back here
            click(g, "Join a game")
            harness.step(app, 2)
            if g.story.title_mode != "coop_join":
                fails.append(f"{mode} level {no}: Join a game went to {g.story.title_mode}")
            click(g, "Back")
            harness.step(app, 2)
            click(g, label)
            saw_wait = False
            menu_over_card = False
            for _ in range(240):
                harness.step(app, 1)
                c = g.coop
                if c is None:
                    continue
                gs = c.gs if c.host else {}
                if gs.get("ph") == "wait":
                    saw_wait = True
                    if mode == "host":
                        break               # nobody's coming: the lobby is right for a host
                if g.ui.card_alpha > 0.5 and not menu_over_card:
                    c.input("escape")
                    if g.ui.modal is not None:
                        menu_over_card = True
                        c.close_menu()
                if gs.get("ph") == "play" and g.ui.card_alpha < 0.01:
                    break
            c = g.coop
            if c is None:
                fails.append(f"{mode} level {no}: co-op never started")
                continue
            gs = c.gs
            want = coop.titled(i)
            got = []
            if gs.get("lv") != i:
                got.append(f"host state lv={gs.get('lv')}")
            if c.level != i:
                got.append(f"built level {c.level}")
            if mode == "solo":
                if saw_wait:
                    got.append("showed the waiting lobby")
                if menu_over_card:
                    got.append("Esc opened the menu over the level title")
                if g.ui.day_text.text != L["name"] or (no and not g.ui.day_sub.text.startswith(f"Level {no}: ")):
                    got.append(f"HUD title {g.ui.day_text.text!r} / {g.ui.day_sub.text!r}")
                if c.last_card != want:
                    got.append(f"title card {c.last_card!r}")
                rouse(app, g.coop)
                drawn, why = chuck_drawn(app, g, harness)
                if not drawn:
                    got.append(f"Chuck not drawn ({why})")
                mus = coop.LEVEL_MUSIC.get(L["key"], "music_pasture")
                if g.audio.music_name not in (mus, "music_stealth"):
                    got.append(f"music {g.audio.music_name!r}, not {mus!r}")
            print(f"{mode:5s} level {no} ({way}): " + ("OK" if not got else "FAIL " + "; ".join(got)), flush=True)
            if got:
                fails.append(f"{mode} level {no} ({way}): " + "; ".join(got))
            c.leave()
            harness.step(app, 30)
    print("COOPMENU", "OK" if not fails else "FAILED", f"({n - len(fails)}/{n})", flush=True)
    for f in fails:
        print("  ", f)
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
