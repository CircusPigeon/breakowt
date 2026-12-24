"""uitour.py -- screenshots of every screen and mode, for looking over the UI by eye.

    xvfb-run -a -s "-screen 0 1280x720x24" python -B tools/uitour.py OUT_DIR [WIDTH HEIGHT] [--only NAME,...]

Title menu and each submenu, Settings, the story's day card, HUD, journal and pause menu, then co-op practice
(both cows) on every level: the level's title card, the HUD once it's gone, the Esc menu, a toast, and level 1's
"Level cleared!" card. Only screenshots: uicheck.py does the checking."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("BREAKOWT_SAVE_DIR", tempfile.mkdtemp(prefix="uitour_"))
import harness  # noqa: E402


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    out = Path(args[0] if args else "/tmp/uitour")
    size = (int(args[1]), int(args[2])) if len(args) >= 3 else (1280, 720)
    only = None
    for a in sys.argv[1:]:
        if a.startswith("--only="):
            only = set(a[7:].split(","))
    out.mkdir(parents=True, exist_ok=True)
    os.environ["BREAKOWT_TEST_SHOTS"] = str(out)
    harness.SHOTS = out
    app, g = harness.boot(size=size, fps=30)
    g.apply_quality("low")
    tag = f"{size[0]}x{size[1]}"

    def shot(name):
        harness.shot(app, f"{name}_{tag}")

    def want(name):
        return only is None or name in only

    from breakowt import coop
    s = g.story
    s.start(0)
    harness.step(app, 30)
    if want("title"):
        for mode in ("main", "story", "coop", "coop_levels"):
            s.open_title(mode)
            harness.step(app, 3)
            shot(f"title_{mode}")
        s.coop_level, s.coop_back = 1, "coop_levels"
        s.open_title("coop_how")
        harness.step(app, 3)
        shot("title_coop_how")
        s.open_title("coop_join")
        harness.step(app, 3)
        shot("title_coop_join")
        s.open_title("main")
        harness.step(app, 2)
        s._title_settings()
        harness.step(app, 3)
        shot("title_settings")
        g.ui.open_settings(g.ui._modal_state["close_cb"], "comfort")
        harness.step(app, 3)
        shot("title_settings_comfort")
        g.ui._modal_state["back_cb"]()
        harness.step(app, 3)
    if want("story"):
        s.new_game(2)
        best = 0.0
        for _ in range(400):
            harness.step(app, 1)
            if g.ui.card_alpha > 0.99:
                best += 1
                if best > 15:
                    shot("story_day_card")
                    break
        free = 0
        for _ in range(4000):
            if g.in_dialogue and g.ui.dlg_page_revealed():
                g.input("space")
            app.step()
            free = free + 1 if (g.controls_enabled() and not g.in_dialogue and not g.busy) else 0
            if free > 30:
                break
        g.inv.add("rock", 3, silent=True)
        harness.step(app, 3)
        shot("story_hud")
        g.ui.toast("A toast in the corner, to see where it sits.")
        harness.step(app, 10)
        shot("story_hud_toast")
        g.ui.open_journal(g)
        harness.step(app, 2)
        shot("story_journal")
        g.ui.close_modal()
        g.set_mouse(True)
        g.open_pause()
        harness.step(app, 2)
        shot("story_pause")
        g.close_pause()
        harness.step(app, 2)
        s.to_title()
        harness.step(app, 40)
    if want("coop"):
        for lv in range(len(coop.LEVELS)):
            coop.begin(g, "solo", level=lv)
            got_card = False
            c = None
            for _ in range(600):
                harness.step(app, 1)
                c = g.coop
                if c is None:
                    continue
                if not got_card and g.ui.card_alpha > 0.99:
                    harness.step(app, 10)
                    shot(f"coop_l{lv + 1}_card")
                    got_card = True
                if c.gs.get("ph") == "play" and g.ui.card_alpha < 0.01 and g.ui.fade_alpha < 0.01:
                    break
            harness.step(app, 60)
            shot(f"coop_l{lv + 1}_hud")
            if lv == 0:
                g.player.yaw += 90
                harness.step(app, 3)
                shot("coop_l1_hud_turned")
                g.ui.toast("A toast in the corner, to see where it sits.")
                harness.step(app, 10)
                shot("coop_l1_toast")
                c.input("escape")
                harness.step(app, 3)
                shot("coop_pause")
                c.close_menu()
                harness.step(app, 3)
                c._set_phase("clear")
                for _ in range(60):
                    harness.step(app, 1)
                    if g.ui.card_alpha > 0.99:
                        break
                harness.step(app, 5)
                shot("coop_l1_cleared")
            c.leave()
            harness.step(app, 40)
    print("shots in", out, flush=True)
    os._exit(0)


if __name__ == "__main__":
    main()
