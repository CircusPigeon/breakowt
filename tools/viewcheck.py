"""What's in the way of seeing: the words in the corner, and the other cow. About a minute.

    python -B tools/viewcheck.py [folder for pictures]

Top left there's only what there is to do now, in plain lines: no ticks, dashes or indents, all one colour. A co-op
level's name and goal are over it for the first ten seconds and while a hint's up. The other player's cow is solid from a few steps off, see-through right in front of your eyes, and solid
for good when she's on your back. Exit code 1 on failure."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
os.environ["BREAKOWT_SAVE_DIR"] = tempfile.mkdtemp()


def main():
    import harness
    out = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else None
    app, g = harness.boot(size=(960, 540) if out else (320, 180), fps=30)
    from breakowt import coop
    fails = []

    def check(ok, what):
        print(("  ok   " if ok else "  FAIL ") + what, flush=True)
        if not ok:
            fails.append(what)

    def steps(n):
        for _ in range(n):
            app.step()

    def until(f, n=1200):
        for _ in range(n):
            if f():
                return True
            app.step()
        return False

    def shot(name):
        if out:
            out.mkdir(parents=True, exist_ok=True)
            harness.shot(app, str(out / name))

    told, real = [], g.ui.toast

    def toast(text, *a, **k):
        told.append(text)
        return real(text, *a, **k)
    g.ui.toast = toast
    coop.begin(g, "solo", level=3)
    until(lambda: g.coop is not None and g.coop.gs and g.coop.gs.get("ph") == "play" and g.ui.card_alpha < 0.01)
    c, p, ui = g.coop, g.player, g.ui
    c.chuck.set_on(False)
    shown = lambda: [t.text for t in ui.obj_texts if t.enabled and t.text]      # noqa: E731
    steps(5)
    full = shown()
    check(ui.day_text.enabled and ui.day_text.text == "The Truck" and ui.day_sub.text ==
          "Level 6: out the main gate before the truck", f"as it starts: the name and the goal ({ui.day_sub.text})")

    def tidy(what):
        """What's done and what's to do, each with its box: one font, one edge, cream for what's still to do and grey for
        the rest, and not a lot of it (the plan's on Tab's page)."""
        ts = [t for t in ui.obj_texts if t.enabled and t.text]
        check(sum(t.text.count("\n") + 1 for t in ts) <= 5, f"{what}: it's short {[t.text for t in ts]}")
        todo = [t for t in ts if t.text.startswith("[ ] ")]
        done = [t for t in ts if t.text.startswith("[x] ")]
        check(todo and len(done) <= 1, f"{what}: what's to do, and only the last thing done ({len(todo)}, {len(done)})")
        check(len({round(t.x, 4) for t in ts}) == 1 and len({str(t.font) for t in ts}) == 1 and
              len({round(t.scale_x, 3) for t in ts}) == 1, f"{what}: one font, one size, one edge")
        check(len({str(t.color) for t in ts}) <= 2 and len({str(t.color) for t in todo}) == 1,
              f"{what}: cream for what's to do, grey for the rest")
        check(ui.obj_box[0] < ui.L + 0.03 + ui.OBJ_W + 0.02 and ui.obj_box[1] > -0.12, f"{what}: it keeps to its corner {ui.obj_box}")
    tidy("as it starts")
    wide = max(t.width * t.scale_x for t in (ui.day_text, ui.day_sub))
    left = ui.header_rule.x - ui.header_rule.scale_x / 2
    check(abs(ui.header_rule.scale_x - wide) < 0.01 and abs(left - ui.day_text.x) < 0.005,
          f"the line under them is as long as they are ({ui.header_rule.scale_x:.2f}, {wide:.2f})")
    shot("1_full")
    until(lambda: c.gs["tm"] > 14)
    steps(25)
    check(ui.day_text.enabled and ui.day_sub.enabled, "the name and the goal stay up (Ethan: \"It should still say the level name etc\")")
    tidy("after that")
    later = shown()
    check(later[0] == full[0] and any("till the truck comes" in t for t in later), f"with the step, and how long there is {later}")
    shot("2_later")
    # Tab: the plan from start to finish, and how to do the step you're on
    from uicheck import texts_under
    g.input("tab")
    steps(4)
    words = " ".join(" ".join(t.text for t in texts_under(ui.modal_root)).split())
    check(" ".join(coop.LEVELS[3]["plan"].split()) in words, "Tab: the whole plan")
    shot("2b_tab")
    g.input("tab")
    steps(4)

    r = next(iter(c.remotes.values()))
    o = c.core.other

    def there(d, y=0.0):
        p.teleport(62.0, 0.0, -41.0, 90.0)
        p.pitch = 0.0
        o.update(x=62.0 + d, z=-41.0, yaw=90.0, y=y)
        steps(45)
        return r.thin.k
    ks = []
    for d in (6.0, 3.8, 3.0, 2.0):
        ks.append(there(d))
        shot(f"3_cow_{d:.0f}m")
    check(ks[0] == 0.0 and not r.thin.on or ks[0] < 0.01, f"the other cow's solid from a few steps off ({ks[0]:.2f})")
    check(ks == sorted(ks) and ks[-1] > 0.6, f"the nearer she is the more you see past her ({', '.join(f'{k:.2f}' for k in ks)})")
    check(ks[-1] < 0.9, "but you can always tell she's there")
    check(there(0.3, y=1.6) < 0.01, "up on your back she's solid")
    there(6.0)
    check(not r.thin.on, "and she's drawn the ordinary way again afterwards")
    c.leave()
    steps(40)
    check(not ui.hud.enabled or not any(t.startswith(("[ ] ", "[x] ")) for t in shown()), "leaving co-op, its list isn't left up")
    shop = lambda: sum("Epicowrus sells" in t for t in told)        # noqa: E731
    first = shop()
    coop.begin(g, "solo", level=0)
    until(lambda: g.coop is not None and g.coop.gs and g.coop.gs.get("ph") == "play" and g.ui.card_alpha < 0.01)
    steps(30)
    check(first == 1 and shop() == 1, f"where Epicowrus' shop is gets said once, not every game ({first}, then {shop()})")
    g.coop.leave()
    steps(5)
    print("VIEWCHECK", "OK" if not fails else f"FAILED {len(fails)}", flush=True)
    os._exit(1 if fails else 0)


if __name__ == "__main__":
    main()
