"""Window creation. Must run before anything touches Panda3D.

This machine runs Windows at 200% display scaling: the process has to be
DPI-aware *before* the window exists, and the window must be opened at its
final size (resizing at startup leaves the GL drawable stuck small).
"""
from __future__ import annotations

import sys


def _dpi_aware():
    if sys.platform != "win32":
        return
    import ctypes
    for attempt in (
        lambda: ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)),
        lambda: ctypes.windll.shcore.SetProcessDpiAwareness(2),
        lambda: ctypes.windll.user32.SetProcessDPIAware(),
    ):
        try:
            attempt()
            return
        except Exception:
            continue


def screen_size():
    if sys.platform == "darwin":
        try:
            from screeninfo import get_monitors
            screens = get_monitors()
            main = next((m for m in screens if m.is_primary), screens[0])
            return main.width, main.height
        except Exception:
            pass
    if sys.platform == "win32":
        try:
            import ctypes
            u = ctypes.windll.user32
            return u.GetSystemMetrics(0), u.GetSystemMetrics(1)
        except Exception:
            pass
    return 1920, 1080


def core_profile_wanted():
    """macOS needs an OpenGL 3.2 core profile; BREAKOWT_GL_CORE=1 forces it elsewhere (to test on Linux)."""
    import os
    env = os.environ.get("BREAKOWT_GL_CORE")
    if env in ("0", "1"):
        return env == "1"
    return sys.platform == "darwin"


def window_icon():
    """The picture on the window and the taskbar (Windows and Mac), drawn once into the game's own folder."""
    if sys.platform not in ("win32", "darwin"):
        return "textures/ursina.ico"
    from panda3d.core import Filename
    from .assets import GEN
    path = GEN / ("sign.png" if sys.platform == "darwin" else "sign.ico")          # (a new name for a new picture: the old one's kept in players' folders)
    try:
        if not path.exists():
            from ..texgen import save_icon
            path.parent.mkdir(parents=True, exist_ok=True)
            save_icon(path)
        return Filename.fromOsSpecific(str(path)).getFullpath()
    except Exception:
        return "textures/ursina.ico"        # (a plain window is fine too)


def _shaders_for_core_profile():
    """Ursina's shaders for the interface and its writing ask for GLSL 1.30, which an M1's driver won't take in a core
    profile. They're the same in 1.50. (Ursina's camera has them on already, so they're put on again.)"""
    from ursina import camera, scene
    from ursina.shaders.text_shader import text_shader
    from ursina.shaders.unlit_shader import unlit_shader
    from ursina.shaders.unlit_with_fog_shader import unlit_with_fog_shader
    shaders = (unlit_shader, unlit_with_fog_shader, text_shader)
    for s in shaders:
        s.vertex = s.vertex.replace("#version 130", "#version 150")
        s.fragment = s.fragment.replace("#version 130", "#version 150").replace("#version 140", "#version 150")
        if s.compiled:
            s.compile()
    for e in [camera.ui, camera.overlay, *scene.entities]:
        if getattr(e, "shader", None) in shaders:
            e.shader = e.shader


def create_app(windowed=False, offscreen=False, size=None, msaa=True):
    """msaa: multisample the window itself. Off when the scene is drawn through the offscreen post
    buffer (engine/postfx.py), which does its own anti-aliasing; the window then only shows that
    buffer and the UI."""
    _dpi_aware()
    from panda3d.core import loadPrcFileData
    loadPrcFileData("", "dpi-aware #t")
    loadPrcFileData("", f"framebuffer-multisample {1 if msaa else 0}")
    loadPrcFileData("", f"multisamples {4 if msaa else 0}")
    loadPrcFileData("", "sync-video #t")
    loadPrcFileData("", "audio-library-name p3openal_audio")
    loadPrcFileData("", "notify-level-audio error")
    if core_profile_wanted():
        # macOS only gives a GLSL 1.40+ context when asked for a 3.2 core profile; without it every
        # #version 140 shader fails and the farm draws black (Windows/Linux drivers hand one out anyway)
        loadPrcFileData("", "gl-version 3 2")
    import os
    if os.environ.get("BREAKOWT_GL_SOFTWARE") == "1":
        # a computer with no graphics card (GitHub's Macs): the system's own software renderer, very slowly
        loadPrcFileData("", "framebuffer-hardware #f")
    from ursina import Ursina, application, window
    if core_profile_wanted():
        _shaders_for_core_profile()
    application.development_mode = False
    sw, sh = screen_size()
    icon = window_icon()
    if offscreen:
        app = Ursina(title="BREAKOWT", window_type="offscreen", size=size or (1280, 800),
                     borderless=False, fullscreen=False, development_mode=False, editor_ui_enabled=False)
    elif windowed:
        w, h = size or (int(sw * 0.75), int(sh * 0.75))
        app = Ursina(title="BREAKOWT", icon=icon, borderless=False, fullscreen=False, size=(w, h),
                     development_mode=False, editor_ui_enabled=False)
    else:
        app = Ursina(title="BREAKOWT", icon=icon, borderless=True, fullscreen=True, development_mode=False,
                     editor_ui_enabled=False)
    # Ursina sizes the interface's lens when Panda reports that the window has changed shape, and on an Intel Mac that
    # report didn't come: the menu and all the writing were 20 times too big, so nearly all of it was off the screen
    from ursina import camera
    if sys.platform == "darwin" and not offscreen:
        from .mouseinput import install
        install()
    camera.ui_lens.set_film_size(camera._ui_size * 0.5 * window.aspect_ratio, camera._ui_size * 0.5)
    if os.environ.get("BREAKOWT_FASTLOOP", "1") != "0":
        from . import fastloop
        fastloop.install(app)       # Ursina's update task without the walk over every static mesh
        fastloop.install_enabled()  # and `enabled = <what it already is>` without re-stashing the node
    if os.environ.get("BREAKOWT_OPAQUE", "1") != "0":
        from . import opaque
        opaque.install(app)         # opaque things drawn once, not in Ursina's two transparency passes
    for name in ("entity_counter", "fps_counter", "collider_counter", "exit_button", "cog_button"):
        ov = getattr(window, name, None)
        if ov is not None:
            ov.enabled = False
    ie = getattr(window, "input_entity", None)
    if ie is not None:
        ie.enabled = False
    if msaa:
        try:
            from panda3d.core import AntialiasAttrib
            application.base.render.setAntialias(AntialiasAttrib.MMultisample)
        except Exception:
            pass
    if core_profile_wanted():
        from . import coreprofile
        coreprofile.apply()
    window.color = (0, 0, 0, 1)
    application.base.setBackgroundColor(0, 0, 0, 1)
    return app


def screenshot(path: str):
    from panda3d.core import Filename
    from ursina import application
    application.base.graphicsEngine.renderFrame()
    img = application.base.win.getScreenshot()
    if img is not None:
        img.write(Filename.fromOsSpecific(path))
        return True
    return False
