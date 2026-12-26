"""Start-up: window, first-run asset generation (with a progress screen), then the game."""
from __future__ import annotations

import os
import sys
import traceback


def _size_arg(args):
    s = getattr(args, "size", None)
    if not s:
        return None
    try:
        w, h = s.lower().split("x")
        return int(w), int(h)
    except ValueError:
        return None


class Loader:
    """Runs asset generation one step per frame so the window stays responsive."""

    def __init__(self, fonts, on_done):
        from ursina import Entity, Text, camera, color, window
        from .engine import assets
        self.on_done = on_done
        self.gen = assets.generation_steps()
        self.root = Entity(parent=camera.ui)
        A = window.aspect_ratio
        Entity(parent=self.root, model="quad", color=color.rgba(0.07, 0.06, 0.05, 1), scale=(A + 0.2, 1.2), z=1)
        t = Text("BREAKOWT", parent=self.root, origin=(0, 0), y=0.12, scale=5, color=color.rgba(0.98, 0.95, 0.86, 1))
        if fonts.get("title"):
            t.font = fonts["title"]
        # the yellow line in the title's face, as on the title screen (not the default sans)
        sub = Text("SEVEN DAYS TO STEAK", parent=self.root, origin=(0, 0), y=0.03, scale=1.5,
                   color=color.rgba(0.98, 0.78, 0.25, 1))
        if fonts.get("title"):
            sub.font = fonts["title"]
        self.bar_bg = Entity(parent=self.root, model="quad", color=color.rgba(1, 1, 1, 0.12), scale=(0.6, 0.012), y=-0.1)
        self.bar = Entity(parent=self.root, model="quad", color=color.rgba(0.98, 0.78, 0.25, 1), scale=(0, 0.012),
                          x=-0.3, y=-0.1, origin=(-0.5, 0))
        self.label = Text("", parent=self.root, origin=(0, 0), y=-0.15, scale=1.0, color=color.rgba(0.75, 0.72, 0.65, 1))
        self.note = Text("First launch: making the sounds and pictures. This only happens once.", parent=self.root,
                         origin=(0, 0), y=-0.22, scale=0.85, color=color.rgba(0.55, 0.52, 0.47, 1), enabled=False)
        self.frames = 0
        self.finished = False
        self.upd = Entity(parent=self.root)
        self.upd.update = self.update

    def update(self):
        if self.finished:
            return
        self.frames += 1
        if self.frames < 3:
            return
        try:
            label, frac = next(self.gen)
        except StopIteration:
            label, frac = "Done", 1.0
        if frac < 1.0:
            self.note.enabled = True
        self.bar.scale_x = 0.6 * frac
        self.label.text = label + "..." if frac < 1.0 else "Building the farm..."
        if label == "Done" or frac >= 1.0:
            self.finished = True
            # let one frame render "Building the farm..." before the heavy world build
            from ursina import invoke
            invoke(self._finish, delay=0.05)

    def _finish(self):
        from ursina import destroy
        destroy(self.root)
        self.on_done()


def _leave(game, code):
    """Silence, then end the process. A plain sys.exit left the music, ambience and every loop playing until the
    window and audio device had been torn down: over half a second here, and for as long as it takes if a driver
    stalls on the way out. Every way out comes through here (both Quit buttons, the close box, Alt+F4, a crash).
    Saves are already safe: each one is written atomically when it happens."""
    try:
        if getattr(game, "log", None):
            game.log.note("leaves the game" if code == 0 else "the game crashed")
        if game is not None:
            game.audio.stop_everything()
        from ursina import application
        application.base.disableAllAudio()
    except Exception:
        traceback.print_exc()
    try:
        # co-op: tell the others, and shut the port the router opened for them. That's usually a fraction of a
        # second; the wait is the most a router that's slow to answer can hold the game open
        if getattr(game, "coop", None) is not None:
            game.coop.hang_up()
        if __package__ + ".netfind" in sys.modules:     # only there if you've hosted or joined
            from .netfind import PortOpener
            PortOpener.close_all(wait=3.0)
        from . import steamlink
        steamlink.stop()
    except Exception:
        traceback.print_exc()
    if sys.platform == "darwin":
        try:
            from .engine.mouseinput import release      # the pointer's the player's again (os._exit skips Panda's own tidying)
            release()
        except Exception:
            traceback.print_exc()
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.flush()
        except Exception:
            pass    # no console (pythonw)
    os._exit(code)


def run(args):
    from . import steamlink
    if steamlink.start():
        return              # (Steam's starting its own copy of the game instead)
    from .engine import gpuprobe
    from .engine.boot import create_app
    # the scene's post pass does the anti-aliasing when this machine is known to support it
    app = create_app(windowed=args.windowed, size=_size_arg(args), msaa=gpuprobe.cached("postfx") is not True)
    gpuprobe.configure()
    from .engine.buildinfo import build_id
    print(f"[breakowt] build {build_id() or 'unknown (not a git checkout)'}", flush=True)
    from ursina import Text, application
    from .engine import assets
    application.fonts_folder = assets.FONT_DIR
    fonts = assets.setup_fonts()
    if fonts.get("body"):
        Text.default_font = fonts["body"]
    holder = {}

    def start():
        try:
            from .game import Game
            g = Game(args, fonts)
            holder["game"] = g
            if getattr(args, "playtest", False):
                from .playtest import Log
                g.log = Log()
                print(f"[breakowt] playtest notes: {g.log.path}", flush=True)
            g.story.start(args.day)
            g.steam.going = getattr(args, "lobby", None)        # (an invite accepted in Steam with the game shut)
            if g.state == "title":
                print(f"[breakowt] title ready, {len(g.story.title_buttons)} buttons", flush=True)
            if getattr(args, "coop_solo", False):
                from . import coop
                coop.begin(g, "solo", level=coop.by_number(getattr(args, "coop_level", 1)))
            elif getattr(args, "coop_host", False) or getattr(args, "coop_join", None):
                from . import coop
                coop.begin(g, "host" if args.coop_host else "join", getattr(args, "coop_join", None),
                           name=getattr(args, "name", None), port=getattr(args, "port", None),
                           level=coop.by_number(getattr(args, "coop_level", 1)))
        except Exception:
            traceback.print_exc()
            sys.exit(1)

    Loader(fonts, start)
    code = 0
    try:
        app.run(info=False)
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
    except BaseException:
        traceback.print_exc()
        code = 1
    _leave(holder.get("game"), code)
