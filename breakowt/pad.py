"""A game controller: plug one in and it works, any time, alongside the keyboard and mouse.

Every button does something a key already does, so a press goes to Game.input as that key (see PLAY and the rest).
The sticks aren't keys: Player and Tractor read `move` and `look` straight from here. While a controller is what's
being used (`active`), the words on screen say its buttons instead of keys (`words`); touch the keyboard or the
mouse and they go back. The engine is only needed by Devices, so tests drive a Pad with a pretend one
(tools/test_pad.py, tools/padcheck.py).
"""
from __future__ import annotations

import builtins
import math
import re

DEAD = 0.2              # how far a stick has to be pushed before it counts
TRIGGER = 0.4           # ... and a trigger
REPEAT_FIRST, REPEAT = 0.38, 0.13       # a direction held down in a menu goes again after this long, then this often
LOOK_X, LOOK_Y = 190.0, 125.0           # degrees a second with the stick right over, at look speed 1

# what each button is called: on an Xbox controller (and most others), and on a PlayStation one
NAMES = {
    "xbox": {"a": "A", "b": "B", "x": "X", "y": "Y", "lb": "LB", "rb": "RB", "lt": "LT", "rt": "RT", "back": "View",
             "start": "Menu", "l3": "Left stick click", "r3": "Right stick click"},
    "ps": {"a": "Cross", "b": "Circle", "x": "Square", "y": "Triangle", "lb": "L1", "rb": "R1", "lt": "L2", "rt": "R2",
           "back": "Share", "start": "Options", "l3": "L3", "r3": "R3"},
}
for _n in NAMES.values():
    _n.update(up="D-pad up", down="D-pad down", left="D-pad left", right="D-pad right")
SONY = 0x054C

# out on the farm: the key each button stands for
PLAY = {"a": "space", "x": "e", "b": "c", "y": "m", "rt": "left mouse down", "lt": "right mouse down", "rb": "q", "lb": "r",
        "left": "scroll up", "right": "scroll down", "up": "h", "down": "f", "r3": "g", "back": "tab", "start": "escape"}
# in co-op there's nothing to headbutt or kick, and somebody to point things out to; practising alone, the other cow
PLAY_COOP = {**PLAY, "lb": "t", "lt": "g", "r3": "t"}
PLAY_SOLO = {**PLAY, "lb": "n", "lt": "g", "r3": "x"}
# in a menu, a document or a list; the sticks and the D-pad are the arrows
MENU = {"a": "enter", "x": "enter", "b": "escape", "start": "escape", "back": "escape", "lb": "page up", "rb": "page down",
        "up": "up arrow", "down": "down arrow", "left": "left arrow", "right": "right arrow"}
# somebody's talking, or a scene's playing
TALK = {"a": "space", "x": "space", "start": "escape"}
WHEEL = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"      # the letters up and down go through when there's typing to do
JOIN = "0123456789ABCDEFGHJKMNPQRSTVWXYZ.:"         # ... for a join code (netfind.ALPHABET) or an address

# the controls lists (game.CONTROLS, coop.COOP_CONTROLS): what to call each row's key
ROWS = {"WASD": "Left stick", "Mouse": "Right stick", "Shift": "{l3}", "C": "{b}", "Space": "{a}", "E": "{x}",
        "Left click": "{rt}", "Right click": "{lt}", "Q": "{rb}", "R": "{lb}", "M": "{y}", "1-0 / wheel": "D-pad left / right",
        "Tab": "{back}", "H": "{up}", "Enter": "{rt}", "F": "{down}", "G": "{lt}", "T": "{lb}", "N": "{lb}", "X": "{r3}", "I": "{start}"}
KEYS = {"E": "{x}", "Q": "{rb}", "R": "{lb}", "M": "{y}", "H": "{up}", "C": "{b}", "F": "{down}", "G": "{lt}", "T": "{lb}", "N": "{lb}", "X": "{r3}", "Tab": "{back}",
        "Space": "{a}", "Enter": "{a}", "Esc": "{b}", "H again for more": "{up} again for more",
        "I": "{start}"}          # (inviting friends has no button of its own: it's on the menu that one opens)
# whole lines that are about typing, said another way
LINES = {
    "Type the digits (or A/D select, W/S change)   Enter open   Esc back":
        "Left and right pick a digit, up and down change it   [{a}] open   [{b}] back",
    "Enter to log in   Esc to give up": "Up and down: letter   Right: next   Left: rub out   [{a}] log in   [{b}] give up",
    "W/S: message   Left/Right: page   E / Space: close": "Up/Down: message   Left/Right: page   [{b}] close",
    "Type it, then press Enter.": "Up and down: letter   Right: next   Left: rub out",
}
_KEY = "E|Q|R|M|H|C|F|G|T|N|X"
# (pattern, what to put): the ways the game's words mention a key. tools/test_pad.py reads every string in the source
# for a mention these miss
PHRASES = [
    (r"\[Esc\] menu", "[{start}] menu"), (r"\[WASD\]", "[Left stick]"), (r"\bwith WASD\b", "with the left stick"),
    (r"\(WASD\)", "(left stick)"),
    (r"\bSpace lets\b", "{a} lets"),
    (r"\[(" + "|".join(sorted(KEYS, key=len, reverse=True)) + r")\]", lambda m: f"[{KEYS[m.group(1)]}]"),
    (r"\bC or Ctrl\b", "{b}"), (r"\(Space\)", "({a})"), (r": C,", ": {b},"), (r"\. Tab\.", ". {back}."),
    (rf"\(({_KEY})\)", lambda m: f"({KEYS[m.group(1)]})"),
    (r"\([Ll]eft click\)", "({rt})"),
    (r"\bWASD walk\b", "Left stick walk"), (r"\bMouse look\b", "Right stick look"), (r"\bShift gallop\b", "{l3} gallop"),
    (r"\bLeft click headbutt\b", "{rt} headbutt"), (r"\bRight click (back-kick|kick)\b", r"{lt} \1"),
    (r"\bC sneak\b", "{b} sneak"), (r"\bE interact\b", "{x} interact"), (r"\bTab journal\b", "{back} journal"),
    (r"\bH hint\b", "{up} hint"), (r"\bLeft/Right or mouse wheel\b", "D-pad left / right"),
    (rf"\b([Pp]ress|with) ({_KEY})\b", lambda m: f"{m.group(1)} {KEYS[m.group(2)]}"),
    (r"(?<![\w-])Q( to throw| throw\b| fire\b)", r"{rb}\1"), (r"(?<![\w-])E( picks up\b)", r"{x}\1"),
    (r": E\.", ": {x}."), (r"\bF again\b", "{down} again"), (r"\bX switches\b", "{r3} switches"),
    (r"\bX to go\b", "Press {r3} to go"), (r"\bX to (the|her)\b", r"Press {r3} for \1"),
    (r"\bF brings\b", "{down} brings"), (r"\b[Pp]ress Tab\b", "Press {back}"),
]
PHRASES = [(re.compile(p), r) for p, r in PHRASES]


class Devices:
    """Whatever controllers the engine can see. The first one touched is the one that's read."""
    AXES = ("left_x", "left_y", "right_x", "right_y", "left_trigger", "right_trigger")
    KEYS = {"a": "face_a", "b": "face_b", "x": "face_x", "y": "face_y", "lb": "lshoulder", "rb": "rshoulder", "back": "back",
            "start": "start", "l3": "lstick", "r3": "rstick", "up": "dpad_up", "down": "dpad_down", "left": "dpad_left",
            "right": "dpad_right", "lt": "ltrigger", "rt": "rtrigger"}

    def __init__(self):
        from panda3d.core import GamepadButton, InputDevice, InputDeviceManager
        self.kind = InputDevice.DeviceClass.gamepad
        self.mgr = InputDeviceManager.getGlobalPtr()
        self.axes = [(n, getattr(InputDevice.Axis, n)) for n in self.AXES]
        self.keys = {k: getattr(GamepadButton, v)() for k, v in self.KEYS.items()}
        self.rumbles = InputDevice.Feature.vibration
        self.dev = None

    @staticmethod
    def _in_front():
        """Whether the game's the window being used: a controller goes on talking to every program there is."""
        win = getattr(builtins.__dict__.get("base"), "win", None)
        return win is None or not hasattr(win, "getProperties") or win.getProperties().getForeground()

    def _state(self, d):
        d.poll()
        ax = {n: d.findAxis(a) for n, a in self.axes}
        axes = {n: (float(v.value) if v.known else 0.0) for n, v in ax.items()}
        down = {k for k, b in self.keys.items() if d.findButton(b).pressed}
        return axes, down

    def read(self):
        """(axes, buttons that are down) of the controller in use, or None with none plugged in."""
        found = [d for d in self.mgr.getDevices(self.kind) if d.connected]
        if self.dev is not None and self.dev not in found:
            self.dev = None
        first = None
        for d in found:
            s = self._state(d)
            if d == self.dev:
                first = s
            elif s[1]:                      # somebody's picked up another one
                self.dev, first = d, s
        if first is None and found:
            self.dev = found[0]
            first = self._state(self.dev)
        return first if first is None or self._in_front() else ({}, set())

    def style(self):
        return "ps" if self.dev is not None and self.dev.vendor_id == SONY else "xbox"

    def shake(self, strong, weak):
        if self.dev is not None and self.dev.hasFeature(self.rumbles):
            self.dev.setVibration(strong, weak)


def _stick(x, y):
    """A stick's two axes with the slack in the middle taken out, and the rest running smoothly from 0 to 1."""
    m = math.hypot(x, y)
    if m <= DEAD:
        return 0.0, 0.0
    k = min(1.0, (m - DEAD) / (0.95 - DEAD)) / m
    return x * k, y * k


class Pad:
    def __init__(self, source=None):
        self.source = source
        self.connected = False
        self.active = False             # it's what's being played with just now, rather than the keyboard
        self.move = (0.0, 0.0)          # right, forward: how far the left stick's pushed, 0 to 1
        self.stick = (0.0, 0.0)         # right, up: the right one
        self.triggers = (0.0, 0.0)
        self.gallop = False             # clicked into a gallop, till the stick's let go
        self.speed = 1.0                # settings: look speed, upside-down look, and whether it shakes
        self.invert = False
        self.rumble_on = True
        self.style = "xbox"
        self._down = set()
        self._held = None               # the direction being held in a menu, and when it goes again
        self._held_t = 0.0
        self._shake_t = 0.0

    # ------------------------------------------------------------------
    def update(self, dt):
        """Read the controller. Returns the buttons that went down this frame, in a fixed order."""
        if self._shake_t > 0:
            self._shake_t -= dt
            if self._shake_t <= 0 and self.source is not None:
                self.source.shake(0.0, 0.0)
        s = None
        if self.source is not None:
            s = self.source.read()
        if s is None:
            self.connected = self.active = self.gallop = False
            self.move = self.stick = self.triggers = (0.0, 0.0)
            self._down, self._held = set(), None
            return []
        self.connected = True
        axes, down = s
        down = set(down)
        self.move = _stick(axes.get("left_x", 0.0), axes.get("left_y", 0.0))
        self.stick = _stick(axes.get("right_x", 0.0), axes.get("right_y", 0.0))
        self.triggers = tuple(max(axes.get(a, 0.0), 1.0 if b in down else 0.0) for a, b in (("left_trigger", "lt"), ("right_trigger", "rt")))
        for b, v in zip(("lt", "rt"), self.triggers):       # (some send the triggers as axes, some as buttons)
            # let go well below where it was pulled, so a half-pulled one doesn't chatter
            if v > (TRIGGER * 0.6 if b in self._down else TRIGGER):
                down.add(b)
            else:
                down.discard(b)
        new = [b for b in NAMES["xbox"] if b in down and b not in self._down]
        self._down = down
        if new or self.move != (0.0, 0.0) or self.stick != (0.0, 0.0):
            self.active = True
            self.style = self.source.style()
        if self.move == (0.0, 0.0):
            self.gallop = False
        return new

    def held_direction(self, dt):
        """For menus: the way the D-pad or the left stick is being held, as a press: once, then again and again."""
        want = next((b for b in ("up", "down", "left", "right") if b in self._down), None)
        if want is None:
            x, y = self.move
            if max(abs(x), abs(y)) > 0.5:
                want = ("right" if x > 0 else "left") if abs(x) > abs(y) else ("up" if y > 0 else "down")
        if want != self._held:
            self._held, self._held_t = want, REPEAT_FIRST
            return want
        if want is None:
            return None
        self._held_t -= dt
        if self._held_t > 0:
            return None
        self._held_t = REPEAT
        return want

    def hush(self):
        """A menu's just opened: the way the stick's being held is where you were walking, not a pick from the list."""
        self._held_t = 1e9

    def look(self, dt, slow=1.0):
        """Degrees to turn right and up this frame. Gentle near the middle, and slower with something in reach."""
        x, y = self.stick
        m = math.hypot(x, y)
        k = m ** 0.7 * self.speed * slow * dt
        return x * k * LOOK_X, y * k * LOOK_Y * (-1 if self.invert else 1)

    def rumble(self, strength, secs):
        if self.rumble_on and self.active and self.source is not None:
            s = max(0.0, min(1.0, strength))
            self.source.shake(s, s * 0.6)
            self._shake_t = max(0.05, secs)

    # ------------------------------------------------------------------
    def named(self, s):
        return re.sub(r"\{(\w+)\}", lambda m: NAMES[self.style][m.group(1)], s)

    @staticmethod
    def names_key(s):
        """Whether these words mention a key at all (they'll need saying again if a controller's picked up)."""
        return isinstance(s, str) and (s in LINES or any(p.search(s) for p, _ in PHRASES))

    def words(self, s):
        """The game's words with its keys said as this controller's buttons, while it's the one in use."""
        if not self.active or not s:
            return s
        if s in LINES:
            return self.named(LINES[s])
        out = s
        for pat, to in PHRASES:
            out = pat.sub(to, out)
        return self.named(out) if out != s else s

    def rows(self, rows, always=False):
        """A controls list, [(key, what it does)], with the controller's names for the keys."""
        return [(self.named(ROWS.get(k, k)), a) for k, a in rows] if self.active or always else rows


def spin(text, step, letters=WHEEL):
    """Typing with a D-pad: turn the last letter to the next one along (an empty line starts with the first)."""
    if not text:
        return letters[0] if step > 0 else letters[-1]
    i = letters.find(text[-1].upper())
    return text[:-1] + letters[(i + step) % len(letters)]
