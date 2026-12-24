"""Looking around with a Mac's mouse or trackpad.

Ursina puts the pointer back in the middle of the window every frame and calls how far it had got the movement. macOS holds the
mouse still for a moment after a program moves it, so on a real Mac the camera stuck and drifted. Panda can ask for the movement
itself (M_relative) and never touch the pointer: that's what this does while you're looking around. In menus the pointer is
Ursina's as usual. (Worked out and tried on an M1 by someone who plays there. tools/test_mouseinput.py.)
"""
from __future__ import annotations

import sys


class RelativeMotion:
    """Turn Panda's accumulated relative coordinates into one frame's movement."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.previous = None
        self.size = None

    def sample(self, position, size, active=True):
        if not active or min(size) <= 0:
            self.reset()
            return 0.0, 0.0
        previous = self.previous
        previous_size = self.size
        self.previous, self.size = position, size
        # Locking, regaining focus and resizing establish a fresh baseline.
        if previous is None or size != previous_size:
            return 0.0, 0.0
        return (position[0] - previous[0]) / size[1], -(position[1] - previous[1]) / size[1]


def release():
    """Restore normal cursor tracking even when app._leave uses os._exit."""
    if sys.platform != "darwin":
        return
    import ctypes
    core_graphics = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    associate = core_graphics.CGAssociateMouseAndMouseCursorPosition
    associate.argtypes = [ctypes.c_bool]
    associate.restype = ctypes.c_int32
    result = associate(True)
    if result:
        raise RuntimeError(f"Could not release native mouse capture: {result}")


def install():
    if sys.platform != "darwin":
        return
    from panda3d.core import WindowProperties
    from ursina import application, mouse, window, Vec3

    if hasattr(mouse, "_breakowt_relative_motion"):
        return
    motion = RelativeMotion()
    mouse._breakowt_relative_motion = motion
    original_locked = type(mouse).locked
    original_update = mouse.update

    def set_locked(self, locked):
        if self is not mouse:
            original_locked.fset(self, locked)
            return
        self._locked = bool(locked)
        self._locked_mouse_last_frame = True
        self.velocity = Vec3(0, 0, 0)
        self.moving = False
        motion.reset()
        # Update Ursina's reusable properties too: visible/fullscreen changes
        # request this same object and must not restore M_confined accidentally.
        window.setMouseMode(WindowProperties.MRelative if locked else WindowProperties.MAbsolute)
        window.setCursorHidden(bool(locked))
        if application.base and application.base.win:
            application.base.win.requestProperties(window)

    def update():
        if not mouse.locked:
            motion.reset()
            original_update()
            return
        mouse.velocity = Vec3(0, 0, 0)
        mouse.moving = False
        mouse._locked_mouse_last_frame = False
        base = application.base
        win = base.win if base else None
        if application.window_type != "onscreen" or not mouse.enabled or not win:
            motion.reset()
            return
        props = win.getProperties()
        pointer = win.getPointer(0)
        active = (win.isActive() and props.getForeground() and not props.getMinimized()
                  and props.getMouseMode() == WindowProperties.MRelative and pointer.getInWindow())
        vx, vy = motion.sample((pointer.getX(), pointer.getY()),
                               (win.getXSize(), win.getYSize()), active)
        mouse.velocity = Vec3(vx, vy, 0)
        mouse.moving = vx != 0 or vy != 0
        # Do not call Ursina's locked update or movePointer here: on Cocoa,
        # movePointer re-associates the physical cursor and defeats relative mode.

    type(mouse).locked = property(original_locked.fget, set_locked, original_locked.fdel)
    mouse.update = update
