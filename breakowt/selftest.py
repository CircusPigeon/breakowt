"""`BREAKOWT.exe --selftest FOLDER`: does this copy of the game work on this computer?

Mostly for a packaged build, which has to bring its own Python, renderer, fonts and models along. It opens the game in
a window, silent and with its own empty save folder, makes the sounds and pictures if they're missing, starts Monday
and Sunday, saves, loads, opens a co-op level, and writes what it saw to FOLDER (result.txt and a picture of each).
Exit code 0 if everything worked.
"""
from __future__ import annotations

import os
import sys
import time
import traceback
from pathlib import Path


def words_drawn(app, words):
    """How much of these words' own rectangle on the screen they fill: the same frame with and without them. 0: they
    aren't on the screen, whatever the game thinks. (On a Mac the co-op openings had no words, and this said OK.)"""
    import numpy as np
    from ursina import camera
    engine, win = app.graphicsEngine, app.win

    def grab():
        for _ in range(2):
            engine.renderFrame()
        t = win.getScreenshot()
        return np.frombuffer(bytes(t.getRamImageAs("RGB")), np.uint8).reshape(
            t.getYSize(), t.getXSize(), 3)[::-1].astype(int)
    lo, hi = words.getTightBounds(camera.ui)
    shown = grab()
    words.hide()
    without = grab()
    words.show()
    H, W = shown.shape[:2]
    A = W / H
    box = (slice(max(0, int((0.5 - hi.y) * H)), int((0.5 - lo.y) * H) + 1),
           slice(max(0, int((lo.x / A + 0.5) * W)), int((hi.x / A + 0.5) * W) + 1))
    return float((np.abs(shown - without).max(axis=2) > 40)[box].mean())


def run(folder):
    out = Path(folder).resolve()
    out.mkdir(parents=True, exist_ok=True)
    os.environ["BREAKOWT_SAVE_DIR"] = str(out / "saves")
    os.environ["BREAKOWT_NET_LOCAL"] = "1"
    lines = [f"python {sys.version.split()[0]}, {'packaged' if getattr(sys, 'frozen', False) else 'from source'}"]
    t0 = time.time()

    def say(text):
        lines.append(f"{time.time() - t0:6.1f}s  {text}")
        (out / "result.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    code = 1
    try:
        _steps(out, say)
        say("OK")
        code = 0
    except BaseException:
        say("FAILED\n" + traceback.format_exc())
    os._exit(code)


def _steps(out, say):
    from .engine import gpuprobe
    from .engine.boot import create_app, screenshot
    app = create_app(windowed=True, size=(960, 540), msaa=gpuprobe.cached("postfx") is not True)
    gpuprobe.configure()
    from panda3d.core import ClockObject
    from ursina import Text, application
    from .engine import assets
    from .engine.buildinfo import build_id
    say(f"window open, build {build_id() or 'unknown'}")
    clock = ClockObject.getGlobalClock()
    clock.setMode(ClockObject.MNonRealTime)
    clock.setFrameRate(30)
    application.fonts_folder = assets.FONT_DIR
    fonts = assets.setup_fonts()
    say("fonts: " + ", ".join(f"{role} {name}" for role, name in fonts.items()))
    if fonts.get("body"):
        Text.default_font = fonts["body"]
    # the loading screen, the way a launch has it: this used to make the sounds and pictures itself, and said OK while a
    # Mac crashed there every time
    from .app import Loader
    ready = []
    Loader(fonts, lambda: ready.append(True))
    while not ready:
        app.step()
    say("loading screen shown; sounds and pictures ready")

    class Args:
        windowed, day, debug, size = True, 0, False, None
    from .game import Game
    g = Game(Args(), fonts)
    g.auto_res = False
    g.audio.volumes["master"] = 0.0
    application.base.disableAllAudio()
    errors = []
    old = g.runner.on_error

    def on_error(*a, **k):
        errors.append(traceback.format_exc())
        return old(*a, **k) if old else None
    g.runner.on_error = on_error
    gsg = application.base.win.getGsg()
    say(f"farm built; {gsg.getDriverRenderer()}, OpenGL {gsg.getDriverVersion()}, "
        f"shadows {gpuprobe.cached('shadows')}, post effects {gpuprobe.cached('postfx')}")

    # with no graphics card a frame takes a good part of a second, and there are thousands: draw one a (game) second
    # and the pictures, and play the rest undrawn
    no_card = os.environ.get("BREAKOWT_GL_SOFTWARE") == "1" or "software" in gsg.getDriverRenderer().lower()
    engine, played = application.base.graphicsEngine, 0

    def frames(count, draw=False):
        nonlocal played
        for _ in range(count):
            played += 1
            if no_card:
                for i in range(engine.getNumWindows()):         # (the shadows' and the post effects' too)
                    engine.getWindow(i).setActive(draw or played % 30 == 0)
            if g.in_dialogue and not g.ui.choice_items:
                g.input("space") if g.ui.dlg_page_revealed() else g.ui.dlg_complete()
            if g.cutscene and not g.in_dialogue:
                g._advance = True
            app.step()
            if errors:
                raise RuntimeError(errors[0])

    def picture(name):
        frames(3, draw=True)
        screenshot(str(out / f"{name}.png"))
        say(name)
        words_fit(name)

    def words_fit(name):
        """No words off the edge of the screen, in the fonts this computer has. (On a Mac "Level cleared!" went off both.)"""
        from ursina import camera, window
        A, over = window.aspect_ratio, []

        def look(e):
            for c in e.children:
                if not getattr(c, "enabled", True):
                    continue
                if isinstance(c, Text) and c.text.strip() and c.color.a > 0.02:
                    b = c.getTightBounds(camera.ui)
                    if b and (b[0].x < -A / 2 - 0.002 or b[1].x > A / 2 + 0.002 or b[0].y < -0.502 or b[1].y > 0.502):
                        over.append(c.text)
                look(c)
        look(camera.ui)
        if over:
            raise RuntimeError(f"{name}: words off the edge of the screen: {over}")

    def menu_shows():
        """The title's buttons are where they should be, with words on them. (A Mac once drew the farm and no menu,
        and this said OK.) The same frame with and without the interface: what differs is the interface."""
        import numpy as np
        from ursina import camera

        def grab(ui):
            camera.ui_display_region.setActive(ui)
            for _ in range(2):
                engine.renderFrame()
            t = application.base.win.getScreenshot()
            return np.frombuffer(bytes(t.getRamImageAs("RGB")), np.uint8).reshape(
                t.getYSize(), t.getXSize(), 3)[::-1].astype(int)
        without, shown = grab(False), grab(True)
        H, W = shown.shape[:2]
        changed = np.abs(shown - without).max(axis=2) > 8
        bright = shown.min(axis=2) > 150
        A, wrong = W / H, []
        for b in g.story.title_buttons:
            x0, x1 = (int(((b.x + s * b.scale_x / 2) / A + 0.5) * W) for s in (-0.97, 0.97))
            y0, y1 = (int((0.5 - b.y + s * b.scale_y / 2) * H) for s in (-0.8, 0.8))
            there, words = changed[y0:y1, x0:x1].mean(), bright[y0:y1, x0:x1].mean()
            if there < 0.9 or not 0.003 < words < 0.3:
                wrong.append(f"'{b.text}' ({there:.0%} there, {words:.1%} words)")
        if wrong or not g.story.title_buttons:
            raise RuntimeError("the menu isn't on the screen as it should be: " + ", ".join(wrong or ["no buttons"]))
        say(f"the menu shows, {len(g.story.title_buttons)} buttons")

    def until(cond, limit, what):
        for _ in range(limit * 30):
            if cond():
                return
            frames(1)
        raise RuntimeError(f"waited {limit} s of game time for {what}")
    g.story.start(0)
    frames(40)
    picture("title")
    menu_shows()
    for day in (1, 7):
        g.story.new_game(day)
        until(lambda: g.day == day and g.controls_enabled() and not g.busy, 240, f"control on day {day}")
        frames(20)
        picture(f"day{day}")
    if not g.save_checkpoint():
        raise RuntimeError("the game wouldn't save")
    data = g.load_save()
    if not data or data.get("day") != 7:
        raise RuntimeError(f"the save reads back as {data and data.get('day')}")
    g.story.load_from_save(data)
    until(lambda: g.day == 7 and g.controls_enabled() and not g.busy, 240, "the save to load")
    say("saved and loaded")
    from . import coop
    g.story.to_title()
    frames(10)
    coop.begin(g, "solo", level=0)
    until(lambda: g.coop is not None and g.coop.opening.on, 20, "the level to open")
    frames(30)
    picture("coop_opening")
    for w in (g.coop.opening.words, g.coop.opening.skip):
        if words_drawn(app, w) < 0.03:
            raise RuntimeError(f"the opening's words aren't on the screen: {w.text!r}")
    from .coopintro import SHOTS
    for shots in SHOTS.values():
        for n, s in enumerate(shots):
            g.coop.opening._say(s["say"], n)
            words_fit(s["say"])
    g.coop.input("space")
    until(lambda: g.coop.gs.get("ph") == "play", 5, "the opening to be skipped")
    frames(75)
    picture("coop")
    # the screens with the most words on, and the biggest
    g.input("tab")
    frames(4)
    picture("coop_map")
    g.input("tab")
    frames(4)
    for big, small in [("Level cleared!", "Next: " + max((lv["name"] for lv in coop.LEVELS), key=len))] + \
            [(lv["name"], lv["sub"]) for lv in coop.LEVELS]:
        g.ui.title_card(big, small, 1.0)
        frames(1, draw=True)
        words_fit(big)
        if big == "Level cleared!":
            picture("cleared")
    g.ui.title_card("", "", 0.0)
