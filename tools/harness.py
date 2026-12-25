"""Headless test harness: boot the game with a fixed-step clock, step frames, take screenshots.

Run under a virtual display on Linux, e.g.:
    xvfb-run -s "-screen 0 1280x720x24" python tools/harness.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

sys.dont_write_bytecode = True
# test screenshots live with the game's other generated files, not in the repo
SHOTS = Path(os.environ.get("BREAKOWT_TEST_SHOTS", "")) if os.environ.get("BREAKOWT_TEST_SHOTS") else None


class Args:
    windowed = True
    day = 0
    debug = True
    size = None


def boot(size=(1280, 720), fps=30):
    # keep test runs away from the player's real save and settings
    import tempfile
    os.environ.setdefault("BREAKOWT_SAVE_DIR", str(Path(tempfile.gettempdir()) / "breakowt_test_saves"))
    os.environ.setdefault("BREAKOWT_OPENINGS", "0")        # straight into a level after its title (introcheck has them on)
    os.environ.setdefault("BREAKOWT_NET_LOCAL", "1")        # hosting in a test: this computer only, no router
    from breakowt.engine import gpuprobe
    from breakowt.engine.boot import create_app
    app = create_app(windowed=True, size=size, msaa=gpuprobe.cached("postfx") is not True)
    gpuprobe.configure()
    from panda3d.core import ClockObject
    from ursina import Text, application
    from breakowt.engine import assets
    # the folder's settled when the game's first imported: a test that chose its own after that played in the player's
    if assets.SAVE_DIR != Path(os.environ["BREAKOWT_SAVE_DIR"]):
        raise SystemExit(f"this test would save into {assets.SAVE_DIR}: set BREAKOWT_SAVE_DIR before importing breakowt")
    clock = ClockObject.getGlobalClock()
    clock.setMode(ClockObject.MNonRealTime)
    clock.setFrameRate(fps)
    application.fonts_folder = assets.FONT_DIR
    for _ in assets.generation_steps():
        pass
    fonts = assets.setup_fonts()
    if fonts.get("body"):
        Text.default_font = fonts["body"]
    from breakowt.game import Game
    g = Game(Args(), fonts)
    g.auto_res = False          # the test clock ticks at a fixed rate: auto resolution would read it as slow
    # tests are silent: nobody wants a farm playing at them while a bot runs it (BREAKOWT_TEST_SOUND=1 to hear it)
    if not os.environ.get("BREAKOWT_TEST_SOUND"):
        g.audio.volumes["master"] = 0.0
        application.base.disableAllAudio()
    # say it: a stored "no" once had every test here running without shadows for two days, and nobody noticed
    print(f"[harness] shadows {gpuprobe.cached('shadows')}, post effects {gpuprobe.cached('postfx')}", flush=True)
    return app, g


def step(app, n=1):
    for _ in range(n):
        app.step()


def shots_dir():
    global SHOTS
    if SHOTS is None:
        from breakowt.engine.assets import USER
        SHOTS = USER / "test_screenshots"
    return SHOTS


def shot(app, name):
    from breakowt.engine.boot import screenshot
    shots = shots_dir()
    shots.mkdir(parents=True, exist_ok=True)
    p = shots / f"{name}.png"
    app.step()
    screenshot(str(p))
    return p
