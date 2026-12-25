"""padcheck.py -- the game played with a controller from the title screen on, by a pretend one (tools/test_pad.py).

    python -B tools/padcheck.py [title|farm|screens|coop] [WIDTH HEIGHT]        (all four without a name)

Everything goes in as sticks and buttons, never as keys: the title menu, a new game, talking, walking (slowly and at a
gallop), looking, the hint, the journal, the pause menu and every page of Settings, the shop, a note, ChuckOS' password,
the padlock, the tractor, and co-op on your own with both cows. Pictures go with the other test screenshots (pad_*).
Exit status 1 on any failure."""
from __future__ import annotations

import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, ROOT)
os.environ.setdefault("BREAKOWT_SAVE_DIR", tempfile.mkdtemp(prefix="padcheck_"))
import harness  # noqa: E402
import uicheck  # noqa: E402
from test_pad import KEYISH, NOT_KEYS, Pretend  # noqa: E402

check = uicheck.check


def main():
    args = sys.argv[1:]
    parts = [args.pop(0)] if args and not args[0].isdigit() else ["title", "farm", "screens", "coop"]
    size = (int(args[0]), int(args[1])) if len(args) > 1 else (1280, 720)
    app, g = harness.boot(size=size, fps=30)
    g.apply_quality("low")
    from ursina import Slider, mouse
    pad, p, ui = g.pad, g.player, g.ui
    dev = pad.source = Pretend()

    def steps(n=1):
        harness.step(app, n)

    def press(*buttons, after=4):
        for b in buttons:
            dev.down = {b}
            steps(2)
            dev.down = set()
            steps(after)

    def lean(secs, **axes):
        dev.axes = axes
        steps(int(secs * 30))
        dev.axes = {}
        steps(2)

    def look_at(name, roots=None):
        """A picture, the layout, and no keyboard left in the words."""
        steps(2)
        harness.shot(app, f"pad_{name}")
        roots = roots or [ui.root]
        uicheck.layout_check(name, roots)
        left = [t.text for r in roots for t in uicheck.texts_under(r)
                if t.text not in "NESW" and KEYISH.search(t.text) and not any(n in t.text for n in (*NOT_KEYS, "F11"))]
        # (the buttons' own names have letters in them)
        import re
        from breakowt.pad import NAMES
        names = "|".join(sorted(map(re.escape, NAMES[pad.style].values()), key=len, reverse=True))
        left = [t for t in left if KEYISH.search(re.sub(rf"\b(?:{names})\b", "", t))]
        check(not left, f"{name}: no keys named" + (f" ({left})" if left else ""))

    def clear_run():
        """Somewhere in the pasture with nothing for twenty metres north of it, cows included."""
        from breakowt.world import PASTURE, in_pond
        for x in range(int(PASTURE[0]) + 6, int(PASTURE[1]) - 6, 3):
            for z in range(int(PASTURE[2]) + 6, int(PASTURE[3]) - 26, 4):
                if not any(in_pond(x, z + d, 2) or g.phys.blocked_at(x, z + d, 1.5) for d in range(21)) and \
                        not any(abs(h.x - x) < 3 and -3 < h.z - z < 24 for h in g.herd):
                    return x, z
        raise RuntimeError("no room to run")

    def ready():
        """Through the title card and the talking, till the cow's been yours to walk for a second."""
        free = 0
        for _ in range(900):
            steps(2)
            if g.in_dialogue or g.cutscene:
                press("a", after=1)
            free = free + 1 if g.controls_enabled() and ui.card_alpha < 0.02 and not g.in_dialogue else 0
            if free > 15:
                break

    def new_game():
        """Day one, as far as being able to walk about."""
        g.story.new_game(1)
        ready()
        check(g.controls_enabled(), "a new game starts, and A gets through the talking")
        steps(20)

    def title():
        """The title screen's menus."""
        g.story.to_title()
        steps(5)
        check(g.story.title_lit is None and mouse.visible, "title: nothing's lit, and the pointer's there, before a button's pressed")
        press("down")
        check(pad.active and g.story.title_lit is not None and not mouse.visible, "title: the first press lights a button and puts the pointer away")
        labels = lambda: [b.text_entity.text for b in g.story.title_buttons]       # noqa: E731

        def choose(name):
            """Down the title's buttons to this one, and A."""
            for _ in range(12):
                if labels()[g.story.title_sel].startswith(name):
                    break
                press("down")
            press("a")

        choose("Settings")
        check(ui.modal == "settings", "title: Settings opens")
        look_at("settings_sound", [ui.modal_root])
        ui._ring_i = next(i for i, it in enumerate(ui._ringables()) if isinstance(it[0], Slider) and it[0].value > it[0].min)
        ui.ring_show()
        was = ui._ringables()[ui._ring_i][0].value
        press("left")
        check(ui._ringables()[ui._ring_i][0].value < was, "settings: left turns a slider down")
        g.audio.volumes["master"] = 0.0
        press("rb")
        look_at("settings_comfort", [ui.modal_root])
        press("rb")
        check(ui._modal_state["tab"] == "pad", "settings: RB turns the tabs")
        look_at("settings_pad", [ui.modal_root])
        pad.connected = False
        ui.open_settings(ui._modal_state["close_cb"], "pad")
        look_at("settings_nopad", [ui.modal_root])
        press("lb", "lb")
        seen = set()
        for _ in range(16):
            seen.add(ui._ring_i)
            press("down", after=2)
        check(len(seen) >= 6, f"settings: down goes through the page ({len(seen)} places)")
        press("b")
        check(ui.modal is None and g.story.title_mode == "main", "settings: B goes back")

        g.story.open_title("coop_join")
        steps(3)
        press("up", "up", "right", "up")
        check(g.story.title_field.text == "11", f"join: the D-pad types ({g.story.title_field.text!r})")
        press("left")
        check(g.story.title_field.text == "1", "join: left rubs out")
        look_at("join", [g.story.title_root])
        press("b")

    def farm():
        """Out on the farm."""
        new_game()
        look_at("play")
        x, z = clear_run()
        p.teleport(x, None, z, 0)
        steps(3)
        x, z = p.x, p.z
        dev.axes = {"left_y": 0.45}
        steps(30)
        slow = p.speed
        dev.axes = {"left_y": 1.0}
        steps(30)
        walk = p.speed
        dev.down = {"l3"}
        steps(1)
        dev.down = set()
        steps(25)
        run, galloping = p.speed, p.galloping
        dev.axes = {}
        steps(20)
        check(abs(p.x - x) + abs(p.z - z) > 1, "the left stick walks")
        check(slow < walk * 0.75, f"half way is a slower walk ({slow:.1f} against {walk:.1f} m/s)")
        check(galloping and run > walk, f"clicking the stick gallops ({run:.1f} m/s)")
        check(not p.galloping and not pad.gallop, "... until it's let go")
        yaw, pitch = p.yaw, p.pitch
        lean(0.4, right_x=1.0)
        check(p.yaw - yaw > 20, f"the right stick looks round ({p.yaw - yaw:.0f} degrees)")
        lean(0.3, right_y=1.0)
        check(p.pitch < pitch - 5, "... and up")
        lean(0.3, right_y=-1.0)
        press("b")
        check(p.crouch_toggle, "B crouches")
        press("b")
        hops = g.stats.get("hops", 0)
        press("a", after=25)
        check(g.stats.get("hops", 0) == hops + 1, "A hops")
        moos = g.stats.get("moos", 0)
        press("y", after=30)
        check(g.stats.get("moos", 0) == moos + 1, "Y moos")
        dev.shook.clear()
        dev.axes = {"right_trigger": 1.0}
        steps(3)
        dev.axes = {}
        steps(4)
        check(p.headbutt_cd > 0, "RT headbutts")
        steps(25)
        dev.axes = {"left_trigger": 1.0}
        steps(3)
        dev.axes = {}
        steps(30)
        check(any(a for a, _ in dev.shook) and dev.shook[-1] == (0.0, 0.0), "LT kicks, and the controller shakes, and stops")
        press("up")
        check(ui.popup.text.startswith("Moocrates"), "D-pad up is the hint")
        look_at("hint")
        ui.set_prompt("[E] Talk to Moocrates")
        check(ui.prompt.text == "[X] Talk to Moocrates", "prompts name the button")
        press("back")
        check(ui.modal == "journal", "View opens the journal")
        look_at("journal", [ui.modal_root])
        press("back")
        check(ui.modal is None, "... and shuts it")

        # ------------------------------------------------------------ menus while walking
        dev.axes = {"left_y": 1.0}
        steps(10)
        dev.down = {"start"}
        steps(1)
        dev.down = set()
        steps(40)
        check(ui.modal == "pause" and ui._modal_state["sel"] == 0, "Menu pauses, and the stick you were walking with picks nothing")
        look_at("pause", [ui.modal_root])
        dev.axes = {}
        steps(2)
        lean(0.1, left_y=-1.0)
        check(ui._modal_state["sel"] == 1, "the stick goes down a menu")
        press("b")
        check(ui.modal is None and g.state == "play", "B goes back to the game")

        # ------------------------------------------------------------ the tractor
        from breakowt.vehicle import Tractor
        tr = Tractor(g, g.world.tractor)
        tr.enter()
        steps(3)
        butts, yaw = p.headbutt_cd, tr.yaw
        dev.axes = {"right_trigger": 1.0, "left_x": 0.8}
        steps(40)
        check(tr.speed > 2 and abs(tr.yaw - yaw) > 5, f"the tractor: RT drives it and the left stick steers ({tr.speed:.1f} m/s)")
        check(p.headbutt_cd <= butts, "... without headbutting the wheel")
        dev.axes = {"left_trigger": 1.0}
        steps(70)
        check(tr.speed < -0.5, "... and LT backs it up")
        dev.axes = {}

    def screens():
        """The screens the story opens, and changing over from the keyboard."""
        new_game()
        bought = []
        ui.open_shop("EPICOWRUS'S", [("rock", "A rock", 1, "It is what it is.", False), ("egg", "An egg", 50, "Fresh.", False)], 9,
                     lambda key: bought.append(key), lambda: (ui.close_modal(), g.set_mouse(True)))
        steps(3)
        look_at("shop", [ui.modal_root])
        press("a")
        check(bought == ["rock"], f"shop: A buys what the ring's on ({bought})")
        press("b")
        check(ui.modal is None, "shop: B leaves")
        ui.show_document("A NOTE", "Potato salad Sunday.")
        steps(2)
        look_at("note", [ui.modal_root])
        press("b")
        check(ui.modal is None, "a note: B puts it down")
        ui.open_combo(3)
        steps(2)
        press("up", "right", "up", "up", "right", "down")
        check(ui._modal_state["vals"] == [1, 2, 9], f"the padlock turns ({ui._modal_state['vals']})")
        look_at("combo", [ui.modal_root])
        press("a")
        check(ui._modal_state["result"] == "129", "... and A tries it")
        ui.close_modal()
        ui.open_password()
        steps(2)
        press("up", "right", *["up"] * 9, "right", "right", "left")
        check(ui._modal_state["text"] == "AJA", f"ChuckOS: the D-pad types ({ui._modal_state['text']!r})")
        look_at("password", [ui.modal_root])
        ui.close_modal()
        g.set_mouse(True)
        steps(2)

        # ------------------------------------------------------------ back to the keyboard, and unplugged
        g.input("h")
        steps(2)
        check(not pad.active and "[Tab]" in ui.keys_hint.text, f"a key goes back to the keyboard's words ({ui.keys_hint.text!r})")
        press("y")
        check(pad.active and "[View]" in ui.keys_hint.text, f"... and a button to the controller's ({ui.keys_hint.text!r})")
        dev.there = False
        steps(3)
        check(ui.modal == "pause" and not pad.active, "unplugging it pauses")
        dev.there = True
        dev.name = "ps"
        press("a")
        steps(2)
        check(pad.style == "ps", "a PlayStation one says Cross and Square")
        if ui.modal == "pause":
            press("b")
        steps(3)
        look_at("playstation")
        dev.name = "xbox"

    def coop_alone():
        """Co-op on your own, with both cows."""
        from breakowt import coop
        g.story.to_title()
        steps(5)
        coop.begin(g, "solo", level=0)
        ready()
        c = g.coop
        press("y")
        look_at("coop")
        me = c.my_id()
        x = p.x
        press("r3", after=20)
        check(c.my_id() != me or abs(p.x - x) > 0.5, "co-op alone: the right stick, pressed, swaps cows")
        press("back")
        check(ui.modal == "journal", "co-op: View opens the map and the plan")
        look_at("coop_map", [ui.modal_root])
        press("back")
        check(ui.modal is None, "co-op: ... and shuts it")
        press("start")
        check(ui.modal == "menu", "co-op: Menu opens the menu")
        look_at("coop_menu", [ui.modal_root])
        press("b")
        check(ui.modal is None, "co-op: B shuts it")

    for part in parts:
        {"title": title, "farm": farm, "screens": screens, "coop": coop_alone}[part]()
    print(f"\n{len(uicheck.FAILS)} failure(s)" if uicheck.FAILS else "\nall good")
    for f in uicheck.FAILS:
        print("  " + f)
    sys.stdout.flush()
    os._exit(1 if uicheck.FAILS else 0)


if __name__ == "__main__":
    main()
