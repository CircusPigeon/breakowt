"""How each co-op level opens (coopintro.py): the shots, the words, skipping it, and not having it twice.

    python tools/introcheck.py [DIR] [LEVELS]      LEVELS: as a player sees them, 1,3 (0 is Everybody Out; all of them if not given)

With a DIR, a picture from the middle of every shot goes there. Exit code 0 when all's well.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("BREAKOWT_SAVE_DIR", tempfile.mkdtemp(prefix="introcheck_"))
os.environ["BREAKOWT_OPENINGS"] = "1"
os.environ.setdefault("BREAKOWT_GL_CORE", "1")      # drawn the way a Mac draws: the openings had no words there (engine/coreprofile.py)

import harness                                                                  # noqa: E402

OUT = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] != "-" else None
FPS = 30
fails = []


def check(ok, what):
    print(("  ok   " if ok else "  FAIL ") + what, flush=True)
    if not ok:
        fails.append(what)


def main():
    from breakowt import coop, coopintro, selftest, ui as uimod
    from breakowt.engine.boot import screenshot
    from ursina import camera, scene
    app, g = harness.boot(size=(1280, 720), fps=FPS)
    g.apply_quality("high" if OUT else "low")
    g.story.start(0)
    harness.step(app, 10)
    want = [coop.by_number(int(v)) for v in sys.argv[2].split(",")] if len(sys.argv) > 2 else [coop.HERD_LV, *coop.ORDER]
    for lv in want:
        L = coop.LEVELS[lv]
        shots = coopintro.SHOTS.get(L["key"])
        no = coop.level_no(lv) if lv in coop.ORDER else 0
        print(f"level {no}, {L['name']}", flush=True)
        if not shots:
            check(False, "it has an opening")
            continue
        line = [L["line"]] if isinstance(L["line"], str) else L["line"]
        said, rest = " ".join(line[:coopintro.SAID[L["key"]]]), line[coopintro.SAID[L["key"]]:]
        check(" ".join(s["say"] for s in shots) == said, "it says what he'd have said, all of it and in that order")
        check(len(rest) >= 1, "and leaves him what to do first")
        coop.begin(g, "solo", level=lv)
        c = None
        for _ in range(200):
            harness.step(app, 1)
            c = g.coop
            if c is not None and c.opening.on:
                break
        check(c is not None and c.opening.on, "it plays")
        secs = c.opening.secs(L["key"])
        check(8.0 <= secs <= 19.0, f"it's short ({secs:.1f} s)")
        o, chuck, words, frames, seen = c.opening, (c.chuck.x, c.chuck.z), [], 0, set()
        at, n = [], 0
        for s in shots:
            for i in range(len(s["cams"])):
                at.append(n + coopintro.read_secs(s["say"]) * (i + 0.5) / len(s["cams"]))
            n += coopintro.read_secs(s["say"])
        inside, off, drawn = [], [], None
        while o.on and frames < 40 * FPS:
            t = frames / FPS
            if o.words is not None and (not words or words[-1] != o.words.text):
                words.append(o.words.text)
                off += [ln for ln in o.words.text.split("\n") if uimod.text_width(ln, 1.05) > g.ui.aspect - 0.1]
            p = camera.world_position
            if g.phys.blocked_at(p.x, p.z, 0.12, y=p.y - 0.05, h=0.1):
                inside.append((round(t, 1), tuple(round(v, 1) for v in p)))
            if c.chuck.model.enabled:
                seen.add("Chuck")
            if g.ui.hud.enabled:
                seen.add("the HUD")
            if any(r.model.enabled for r in c.remotes.values()):
                seen.add("the other cow")
            for k, a in enumerate(at):
                if OUT and abs(t - a) < 0.5 / FPS:
                    screenshot(f"{OUT}/{L['key']}_{k + 1}.png")
            if frames == 2 * FPS:
                drawn = [selftest.words_drawn(app, w) for w in (o.words, o.skip)]
            harness.step(app, 1)
            frames += 1
        check(abs(frames / FPS - secs) < 0.5, f"it's as long as the host allows for it ({frames / FPS:.1f} s of {secs:.1f})")
        check(len(words) == len(shots) and not off, f"the words come up, and fit ({off})")
        check(drawn is not None and min(drawn) > 0.03, "and they're on the screen, drawn as a Mac draws them "
              f"({', '.join(f'{v:.0%}' for v in drawn or ())} of their boxes)")
        check(not inside, f"it's never filmed from inside anything ({inside[:3]})")
        check(not seen, f"nothing shows that shouldn't ({', '.join(sorted(seen))})")
        check(c.chuck.x == chuck[0] and c.chuck.z == chuck[1], "Chuck's waited")
        for _ in range(3 * FPS):
            harness.step(app, 1)
            if c.gs.get("ph") == "play" and c.box_t > 0:
                break
        check(c.gs.get("ph") == "play" and g.ui.fade_alpha < 0.02 and not g.cam_free and g.ui.lb < 0.02, "then you're behind your own eyes")
        check(g.ui.hud.enabled and c.chuck.model.enabled == bool(c.gs.get("ch")), "with the HUD back, and Chuck (if he's about)")
        boxes = [g.ui.popup.text.replace("\n", " ")] + list(c.say_q)
        check([b.split(": ", 1)[1] for b in boxes] == rest, f"and he says the rest of it: {boxes}")
        # started over: straight in
        c._restart_level()
        on = False
        for _ in range(int((coop.INTRO_SECS + 1.0) * FPS)):
            harness.step(app, 1)
            on = on or c.opening.on
        check(not on and c.gs.get("ph") == "play", "a restart goes straight in")
        # and somebody who's seen enough
        things = len(scene.children)
        c.opening.opened.clear()
        c.opening.shown = -1
        c._host_level(lv, "intro")
        for _ in range(int(6.0 * FPS)):
            harness.step(app, 1)
            if c.opening.on:
                break
        harness.step(app, FPS)
        c.input("space")
        harness.step(app, 3)
        check(not c.opening.on and c.gs.get("ph") == "play" and not g.cam_free, "Space skips it")
        harness.step(app, 2 * FPS)
        check(g.ui.fade_alpha < 0.02 and g.ui.hud.enabled and c.chuck.model.enabled == bool(c.gs.get("ch")), "and you're in")
        check(not c.opening.ents and len(scene.children) <= things + 2, f"with nothing left lying about ({len(scene.children)}, was {things})")
        c.leave()
        harness.step(app, 5)
    print("all good" if not fails else f"{len(fails)} FAILED: {fails}", flush=True)
    sys.stdout.flush()
    os._exit(1 if fails else 0)


if __name__ == "__main__":
    main()
