"""uicheck.py -- the HUD, menus and title cards, in single player and co-op, checked the way a player would see them.

    xvfb-run -a -s "-screen 0 1280x720x24" python -B tools/uicheck.py [WIDTH HEIGHT]

  * the compass shows whenever you're playing, and the letter at the top of the dial is the way the camera faces (+z is north,
    world.py), with east to its right, as the camera turns;
  * the top-right counter line sits under the compass, and toasts under both, without overlapping;
  * the bottom-left key hints in each mode (single player, co-op practice) name keys that do what they say, the
    controls lists under the pause menus are the keys the input handlers take, every listed key does something
    when pressed, and every key the handlers take is listed (or is a global key: Esc, F3, F11, F12);
  * no "Quit game" on either pause menu, and no Moo-dals there: they're on the title screen;
  * co-op's level intro is single player's black title card: black behind the title, then the farm fades in, with
    the level starting for everyone as it does; "Level cleared!" dims the farm behind it;
  * no text off the screen, and no two texts overlapping, on the HUDs (both modes), the pause menus, the journal,
    Settings and the title menus, at this window size (run it at 1280x720 and at 960x540).
Exit status 1 on any failure."""
from __future__ import annotations

import ast
import inspect
import math
import os
import sys
import tempfile
import textwrap

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, ROOT)
os.environ.setdefault("BREAKOWT_SAVE_DIR", tempfile.mkdtemp(prefix="uicheck_"))
import harness  # noqa: E402

FAILS = []
QUIET = [False]         # the layout check's own self-test: its (expected) failures aren't printed
GLOBAL_KEYS = {"escape", "f3", "f11", "f12"}     # work everywhere; Esc is the menu, F11 is on the title screen


def check(ok, what):
    if not QUIET[0]:
        print(("  ok   " if ok else "  FAIL ") + what, flush=True)
    if not ok:
        FAILS.append(what)
    return ok


# ---------------------------------------------------------------- screen boxes
def ui_box(e):
    """An entity's box on screen, in camera.ui units (x across, y up), or None if it draws nothing."""
    from ursina import camera
    b = e.getTightBounds(camera.ui)
    if not b:
        return None
    lo, hi = b
    return (lo.x, lo.y, hi.x, hi.y)       # (Panda's z here is Ursina's z: the UI's depth)


def visible(e):
    from ursina import camera
    n = e
    while n is not None and n != camera.ui:
        if not getattr(n, "enabled", True):
            return False
        n = getattr(n, "parent", None)
    return n == camera.ui


def texts_under(root, skip=()):
    """Every Text that shows something under root (heading shadows left out: they sit under their own text; and
    anything under the entities in skip, which are checked as one box: the compass and its letters)."""
    from ursina import Text
    from breakowt.ui import HText
    out = []

    def walk(e):
        for c in e.children:
            if c in skip:
                continue
            if isinstance(c, Text):
                par = c.parent
                if isinstance(par, HText) and par._shadow is c:
                    continue
                col = c.color
                dark = col is not None and (col[0] + col[1] + col[2]) < 0.45      # a hand-made drop shadow
                if c.text and c.text.strip() and visible(c) and (col is None or col[3] > 0.05) and not dark:
                    out.append(c)
                continue        # a Text's children are its own shadow
            walk(c)
    walk(root)
    return out


YFONT = []


def font_sig(f):
    """A font by the widths of a few letters: the same face loaded twice is two objects (each Text and each
    quality change loads its own), so identity can't tell them apart, but the widths can."""
    return tuple(round(f.getGlyph(ord(ch)).getAdvance(), 4) for ch in "WimS")


def yellow_font_check(where, roots, skip=()):
    """Ethan: the yellow (brass) text stays yellow, but never in the sans fonts: every brass text on screen is in
    the title's face."""
    from breakowt import ui as U
    if U.YELLOW_FONT is None:
        return
    if not YFONT:
        from ursina import Text, destroy
        probe = Text("x", font=U.YELLOW_FONT, enabled=False)
        YFONT.append(font_sig(probe._font))
        destroy(probe)
    bad = []
    for r in roots:
        for t in texts_under(r, skip):
            if U.is_yellow(t.color) and font_sig(t._font) != YFONT[0]:
                bad.append(t.text.replace("\n", " / ")[:30])
    check(not bad, f"{where}: every yellow text is in the title font" + (f" (not: {bad})" if bad else ""))


def overlap(a, b, pad=0.002):
    return a[0] < b[2] - pad and b[0] < a[2] - pad and a[1] < b[3] - pad and b[1] < a[3] - pad


def layout_check(where, roots, extra=(), skip=()):
    """No text off the screen; no two texts (or a text and an extra box: the compass) overlapping."""
    from ursina import window
    A = window.aspect_ratio
    items = []
    yellow_font_check(where, roots, skip)
    for r in roots:
        for t in texts_under(r, skip):
            bx = ui_box(t)
            if bx:
                items.append((t.text.replace("\n", " / ")[:40], bx))
    items += list(extra)
    off = [n for n, b in items if b[0] < -A / 2 - 0.001 or b[2] > A / 2 + 0.001 or b[1] < -0.501 or b[3] > 0.501]
    check(not off, f"{where}: no text off the screen" + (f" ({off})" if off else ""))
    hits = []
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if overlap(items[i][1], items[j][1]):
                hits.append(f"{items[i][0]!r} x {items[j][0]!r}")
    check(not hits, f"{where}: no texts overlapping ({len(items)} boxes)" + (f": {hits[:6]}" if hits else ""))


# ---------------------------------------------------------------- the keys the handlers take
def handled_keys(*funcs):
    """String literals that a handler compares `key` with (key == "x", key in ("a", "b"))."""
    keys = set()
    for f in funcs:
        tree = ast.parse(textwrap.dedent(inspect.getsource(f)))
        for node in ast.walk(tree):
            if isinstance(node, ast.Compare) and isinstance(node.left, ast.Name) and node.left.id == "key":
                for op, comp in zip(node.ops, node.comparators):
                    if isinstance(op, (ast.Eq, ast.In)):
                        for c in ast.walk(comp):
                            if isinstance(c, ast.Constant) and isinstance(c.value, str) and len(c.value) > 0:
                                if isinstance(op, ast.In) and isinstance(comp, ast.Constant):
                                    continue     # key in "1234567890": the number keys, listed as 1-0
                                keys.add(c.value)
    return keys


def hint_keys(text):
    """'[Tab] journal & map    [H] hint' -> ['Tab', 'H']."""
    import re
    return re.findall(r"\[([^\]]+)\]", text)


def hint_moo(who, mode):
    """H: Moocrates moos, a good deal louder than the herd does to itself (vol 0.5 where you're standing)."""
    audio, played = getattr(who, "g", who).audio, []
    real = audio.play

    def play(name, vol=1.0, pitch=1.0, pos=None, rng=40.0, **kw):
        played.append((name, vol * audio._spatial(pos, rng)[0]))
        return real(name, vol=vol, pitch=pitch, pos=pos, rng=rng, **kw)
    audio.play = play
    try:
        who.input("h")
    finally:
        del audio.play
    loud = max([v for name, v in played if name.startswith("moo_cowleen")], default=0.0)
    check(loud > 0.8, f"{mode}: H, and you hear Moocrates moo ({loud:.2f} of full volume)")


def title_notes_check(app, g, steps):
    """What goes wrong on the way into co-op is said on the title screen, where you are, and not in the next game."""
    from breakowt import coop
    ui, st = g.ui, g.story

    def said(words):
        notes = [(t, t.text.replace("\n", " ")) for e, *_ in ui.toasts for t in texts_under(e)]
        return any(words in text and visible(t) for t, text in notes)

    def clear():
        while ui.toasts:
            steps(1)
    st.open_title("coop_join")
    clear()
    for typed, words in (("", "Type the host's join code first"), ("K7QZ", "has a typo in it"), ("NOT A CODE", "didn't work")):
        st.title_field.text = typed
        st._coop_join()
        steps(2)
        check(g.state == "title" and said(words), f"title screen: joining with {typed!r} says what's wrong")
    clear()
    for ev, words in (("host_left", "The host ended"), ("host_lost", "Lost the connection"), ("full", "game is full")):
        coop.begin(g, "join", "127.0.0.1:9")
        for _ in range(200):
            steps(1)
            if g.coop is not None:
                break
        g.coop.core.events.append((ev, None))
        for _ in range(200):
            steps(1)
            if g.state == "title" and ui.toasts:
                break
        check(said(words) and len(ui.toasts) == 1, f"title screen: back from a game after {ev!r}, and it says why, once")
        clear()


def waiting_check(app, g, steps):
    """Waiting for somebody, on both sides of it: the join code or "Joining the host..." is in the middle of the screen, and
    whatever's opened over it has to have the place to itself."""
    from breakowt import coop
    ui = g.ui

    def middle():
        return [e for e in (getattr(ui, "lobby", None), ui.center_text) if e is not None and (e is not ui.center_text or e.text)]
    for role, words, level in (("host", "Waiting for another cow", 6), ("join", "Joining the host...", 0)):
        coop.begin(g, role, "127.0.0.1:9", port=47999 if role == "host" else None, level=level)     # (nobody's home on port 9)
        for _ in range(200):
            steps(1)
            if g.coop is not None and middle():
                break
        c = g.coop
        steps(5)
        said = [t.text for e in middle() for t in ([e] if e is ui.center_text else texts_under(e))]
        check(words in said, f"co-op, {role}: {words!r} while they wait ({said})")
        layout_check(f"co-op {role}, waiting", [ui.hud] + middle(), skip=(ui.compass,))
        for key, what in (("escape", "menu"),) + ((("tab", "map & plan"),) if role == "host" else ()):
            c.input(key)
            steps(3)
            check(ui.modal is not None and not middle(), f"co-op {role}, waiting: the {what} has the middle of the screen to itself")
            layout_check(f"co-op {role}, waiting: the {what}", [ui.modal_root] + middle())
            if key == "escape":
                rows = [t for t in texts_under(ui.modal_root) if t.text.startswith("Co-op doesn't pause")]
                bx = ui_box(rows[0]) if rows else (1, 0, 1, 0)
                check(abs(bx[0] + bx[2]) < 0.01, f"co-op {role}, waiting: the menu's second line is in the middle too ({bx})")
            harness.shot(app, f"waiting_{role}_{key}")
            g._modal_input("escape")
            steps(3)
            check(ui.modal is None and middle(), f"co-op {role}, waiting: and it's back after")
        c.leave()
        steps(30)


def main():
    app, g = harness.boot(size=(int(sys.argv[1]), int(sys.argv[2])) if len(sys.argv) > 2 else (1280, 720), fps=30)
    g.apply_quality("low")
    from ursina import camera, window
    from breakowt import coop, game as G
    from breakowt.coop import Coop
    tag = f"{window.size[0]:.0f}x{window.size[1]:.0f}"
    print(f"window {tag}", flush=True)
    ui = g.ui
    s = g.story

    def steps(n):
        harness.step(app, n)

    # ------------------------------------------------------------ title screen
    s.start(0)
    steps(20)
    # the overlap check itself: two texts on top of each other, and one off the right edge, must be caught
    from breakowt.ui import txt as ui_txt
    from ursina import Entity, destroy
    probe = Entity(parent=camera.ui)
    ui_txt(probe, "Overlap probe one", 0, 0, 1.0)
    ui_txt(probe, "Overlap probe two", 0.02, 0.005, 1.0)
    ui_txt(probe, "Off the edge", window.aspect_ratio / 2 - 0.02, 0.2, 1.0)
    steps(1)
    before = len(FAILS)
    QUIET[0] = True
    layout_check("(self-test: these two must be caught)", [probe])
    QUIET[0] = False
    caught = len(FAILS) - before
    del FAILS[before:]
    check(caught == 2, f"the layout check catches overlapping and off-screen text ({caught} of 2)")
    destroy(probe)
    # the yellow-font check itself: a brass text in the sans must be caught
    from ursina import Text
    from breakowt.ui import BRASS
    probe = Entity(parent=camera.ui)
    Text("Yellow in the sans", parent=probe, color=BRASS, x=-0.3, y=-0.3)
    steps(1)
    before = len(FAILS)
    QUIET[0] = True
    yellow_font_check("(self-test: a yellow sans text must be caught)", [probe])
    QUIET[0] = False
    caught = len(FAILS) - before
    del FAILS[before:]
    check(caught == 1, f"the yellow-font check catches a yellow text in the sans ({caught} of 1)")
    destroy(probe)
    # the loading screen before the title ("SEVEN DAYS TO STEAK" under the name)
    from breakowt.app import Loader
    ld = Loader(ui.fonts, lambda: None)
    ld.finished = True                  # (just its screen: no asset steps, no handing over)
    steps(1)
    yellow_font_check("loading screen", [ld.root])
    check(any(t.text == "SEVEN DAYS TO STEAK" for t in texts_under(ld.root)), "loading screen: the yellow subtitle shows")
    harness.shot(app, f"loading_{tag}") if hasattr(harness, "shot") else None
    destroy(ld.root)
    steps(1)
    print("title screen", flush=True)
    for mode in ("main", "story", "chapters", "coop", "coop_levels"):
        s.open_title(mode)
        steps(2)
        layout_check(f"title {mode}", [s.title_root])
    # Story and Co-op each open onto their own page, and Esc goes back a page at a time
    s.open_title("main")
    steps(2)
    names = lambda: [b.text.strip().split("  ")[0] for b in s.title_buttons]        # noqa: E731
    check(names() == ["Story", "Co-op", "Moo-dals", "Settings", "Quit"], f"the title screen: {names()}")
    s.title_buttons[0]._cb()
    steps(2)
    check(names() == ["New game", "Chapter select", "Back"], f"Story, with nothing saved: {names()}")
    s.title_buttons[1]._cb()
    steps(2)
    check(s.title_mode == "chapters", "Chapter select opens the days")
    s.title_input("escape")
    steps(2)
    check(s.title_mode == "story", "Esc from the days goes back to Story")
    load, g.load_save = g.load_save, lambda *a, **k: {"day": 4, "done": ["d4_wake"], "flags": {}}
    import breakowt.story as story_mod
    real, story_mod.save_has_progress = story_mod.save_has_progress, lambda sv: sv is not None
    s.open_title("story")
    steps(2)
    check(names() == ["Resume", "New game", "Chapter select", "Back"] and "Thursday" in s.title_buttons[0].text,
          f"and with a game to go back to: {[b.text.strip() for b in s.title_buttons]}")
    layout_check("title story with a save", [s.title_root])
    s.title_buttons[1]._cb()
    steps(2)
    check(s.title_mode == "confirm", "New game over a saved one asks first")
    layout_check("title confirm", [s.title_root])
    s.title_input("escape")
    steps(2)
    check(s.title_mode == "story", "and Esc from there goes back to Story")
    g.load_save, story_mod.save_has_progress = load, real
    s.title_input("escape")
    steps(2)
    check(s.title_mode == "main", "and from there to the title")
    s.open_title("main")
    steps(2)
    labels = [b.text.strip() for b in s.title_buttons]
    md = [i for i, l in enumerate(labels) if l == "Moo-dals"]
    check(len(md) == 1, f"the title screen has Moo-dals on it, just the word ({labels})")
    if md:
        s.title_buttons[md[0]]._cb()
        steps(2)
        check(ui.modal == "moodals", f"which opens the Moo-dals screen ({ui.modal})")
        s.title_input("escape")
        steps(2)
        check(s.title_mode == "main" and ui.modal is None and len(s.title_buttons) == len(labels), "and Esc goes back to the title")
    s._title_settings()
    steps(2)
    layout_check("Settings (title)", [ui.modal_root])
    btns = [c for c in ui.modal_root.children if hasattr(c, "on_click") and getattr(c, "text", None)]
    check(not any(b.text.strip() == "Moo-dals" for b in btns), "and only there: Settings hasn't got a button for them")
    ui._modal_state["back_cb"]()
    steps(2)
    check(s.title_mode == "main" and ui.modal is None, "Settings' Back returns to the main menu")

    # ------------------------------------------------------------ single player
    print("single player", flush=True)
    s.new_game(2)
    free = 0
    for _ in range(5000):
        if g.in_dialogue and ui.dlg_page_revealed():
            g.input("space")
        app.step()
        free = free + 1 if (g.controls_enabled() and not g.in_dialogue and not g.busy) else 0
        if free > 30:
            break
    check(g.controls_enabled(), "single player: the day starts and the cow can move")
    check(ui.compass.enabled and visible(ui.compass), "single player: the compass shows")
    check(ui.keys_hint.enabled and ui.keys_hint.text == G.KEYS_HINT,
          f"single player: the bottom-left key hint is {G.KEYS_HINT!r} ({ui.keys_hint.text!r})")
    sp_rows = {k: raw for k, _, raw in G.CONTROLS}
    for k in hint_keys(G.KEYS_HINT):
        check(k in sp_rows, f"single player: hint key [{k}] is on the controls list")
    listed = set()
    for _, _, raw in G.CONTROLS:
        listed |= set(raw or ())
    taken = handled_keys(G.Game.input) - GLOBAL_KEYS
    # inside a conversation, Space / E / click / Enter move it on: that's the dialogue box's own hint ([Space])
    taken -= {"enter"}
    missing = sorted(k for k in taken if k not in listed and k not in ("scroll up",))
    check(not missing, f"single player: every key Game.input takes is on the controls list ({missing})")
    g.inv.add("rock", 3, silent=True)
    g.inv.add("radio", silent=True)
    steps(2)
    ui.set_counter("Golden Clovers: 12")
    ui.toast("A toast in the corner, long enough to need most of its box.")
    steps(15)
    layout_check("single player HUD", [ui.hud])
    # a message that's still up when somebody asks something: over the answers, not on them
    ui.popup_sub("A message that takes up two lines, since it goes on for rather longer than a message ought to, about a key and "
                 "the lock that it's still in.", 9)
    ui.dlg_show("Moocrates", "Well? Which is it going to be?")
    ui.dlg_complete()
    ui.show_choices(["The first answer", "The second answer, which is the one it used to be on top of"])
    app.step()
    boxes = [ui_box(b) for b in ui.choice_items] + [ui_box(ui.dlg_text)]
    check(not any(overlap(ui_box(ui.popup_bg), b) for b in boxes), "a message stays clear of the answers to a question")
    ui.clear_choices()
    ui.dlg_hide()
    ui.popup_sub("", 0.01)
    # the moos over their heads: one a cow, and none left over when a scene moves everybody
    from breakowt.npc import Bubble
    for _ in range(2):
        g.cows["sirloin"].bubble("MOO!")
        steps(3)
    mine = [b for b in Bubble.live if b.alive and b.parent is g.cows["sirloin"].model]
    check(len(mine) == 1, f"a cow's new moo takes the place of her last ({len(mine)})")
    g.cutscene_start()
    check(not any(b.alive for b in Bubble.live) and mine[0].ent.is_empty(), "and they're gone when a scene starts")
    g.cutscene_end_now()
    steps(5)
    # two of them apart, and then their cows walk past each other: never one moo on top of the other
    from ursina import Entity, Vec3, application, camera, destroy
    eye, ahead, side = Vec3(camera.world_position), Vec3(camera.forward), Vec3(camera.right)
    cows = [Entity(position=eye + ahead * (12 + i) - side * 3 * (1 - 2 * i) - Vec3(0, 2.35, 0)) for i in (0, 1)]
    moos = [Bubble(c, t, life=9.0) for c, t in zip(cows, ("Mooo.", "Moo?"))]
    over = both = 0
    for i in range(60):
        for k, c in enumerate(cows):
            c.position += side * 0.1 * (1 - 2 * k)
        for b in moos:
            b.update(1 / 30)
        boxes = []
        for b in moos:
            if b.alive:
                lo, hi = b.ent.getTightBounds(application.base.cam)
                boxes.append((lo[0] / lo[2], hi[0] / hi[2]))
        both += len(boxes) == 2
        over += len(boxes) == 2 and boxes[0][0] < boxes[1][1] and boxes[1][0] < boxes[0][1]
    check(both > 5 and over == 0 and [b.alive for b in moos].count(True) == 1,
          f"two cows walking past each other: one moo gives way ({both} frames of both, {over} of them on top of each other)")
    for b in moos:
        b.kill()
    for c in cows:
        destroy(c)

    def sp_state():
        p = g.player
        return (p.crouch_toggle, p.y_vel != 0 or p.hop_cd > 0, p.moo_cd > 0, p.headbutt_cd > 0, p.kick_cd > 0,
                p.throw_cd > 0, str(g.inv.to_dict()), g.inv.selected(), ui.modal, ui.popup.text, len(ui.toasts))

    def settle(n=45):
        if ui.modal is not None:
            g.cancel_modal()
        steps(n)

    def press_does_something(state, press, name, keys, prep=None):
        for k in keys:
            settle()
            if prep:
                prep(k)
            before = state()
            press(k)
            after = state()
            check(before != after, f"{name}: {k!r} does something")

    rockpile = next(ia for key, ia in g.ia.items.items() if key.startswith("rockpile"))

    def sp_prep(k):
        g.player.crouch_toggle = False
        if k == "e":
            g.target = rockpile
        if k in ("q", "r"):
            g.inv.select_key("rock")
        if k == "1":
            g.inv.select_key("radio")
    for label, action, raw in G.CONTROLS:
        if raw:
            press_does_something(sp_state, g.input, f"single player [{label}] {action}", raw, sp_prep)
    settle()
    hint_moo(g, "single player")
    # the journal: the counts line top right, the paging keys only when there are pages to turn
    ui.open_journal(g)
    steps(2)
    st = ui._modal_state
    foot = [t.text for t in texts_under(ui.modal_root) if t.text.startswith("[Tab] close")]
    check(bool(foot) and (("next page" in foot[0]) == (st["count"] > 1)),
          f"journal: paging keys shown only with more than one page ({st['count']} page(s), footer {foot})")
    sb = ui_box(ui.journal_stats)
    check(sb is not None and sb[2] > window.aspect_ratio / 2 - 0.1 and sb[3] > 0.4,
          f"journal: the Caught / Moos / Moo-dals line is in the top-right corner ({sb})")
    check("pause menu" not in ui.journal_stats.text, "journal: the counts line no longer points at the pause menu")
    layout_check("journal", [ui.modal_root])
    g.cancel_modal()
    steps(2)
    # the pause menu
    g.open_pause()
    steps(2)
    labels = [b.text.strip() for b in ui._modal_state.get("buttons", [])]
    check("Quit game" not in labels and not any("Moo-dal" in l for l in labels) and "Quit to title" in labels,
          f"single player pause menu: no Quit game, no Moo-dals, has Quit to title ({labels})")
    shown = [t.text for t in texts_under(ui.modal_root)]
    check("CONTROLS" in shown and all(k in shown for k, _, _ in G.CONTROLS),
          "single player pause menu: lists the controls")
    layout_check("single player pause menu", [ui.modal_root])
    ui._modal_state["buttons"][labels.index("Settings")].on_click()
    steps(2)
    btns = [c for c in ui.modal_root.children if getattr(c, "text", None) and hasattr(c, "on_click")]
    check(not any(b.text.strip() == "Moo-dals" for b in btns), "Settings from the pause menu has no Moo-dals button")
    layout_check("Settings (pause)", [ui.modal_root])
    ui._modal_state["back_cb"]()
    steps(2)
    g.close_pause()
    steps(2)
    s.to_title()
    steps(30)

    # ------------------------------------------------------------ co-op (practising alone: both cows)
    print("co-op", flush=True)
    coop.begin(g, "solo", level=0)
    saw_black_card, card_on_live, intro_frames = False, False, 0
    for _ in range(600):
        steps(1)
        c = g.coop
        if c is None:
            continue
        if c.gs.get("ph") == "intro":
            intro_frames += 1
            if ui.card_alpha > 0.9:
                if ui.fade_alpha >= 0.99:
                    saw_black_card = True
                else:
                    card_on_live = True
        if c.gs.get("ph") == "play":
            break
    c = g.coop
    check(saw_black_card and not card_on_live, "co-op: the level's title sits on a black screen, as in single player")
    check(abs(intro_frames / 30.0 - coop.INTRO_SECS) < 0.5,
          f"co-op: the host's intro lasts as long as the card and its fade ({intro_frames / 30:.1f}s vs "
          f"{coop.INTRO_SECS:.1f}s)")
    check(ui.fade_alpha < 0.05, f"co-op: the farm has faded back in when the level starts (fade {ui.fade_alpha:.2f})")
    steps(30)
    check(ui.compass.enabled and visible(ui.compass), "co-op: the compass shows")
    check(ui.keys_hint.enabled and ui.keys_hint.text == coop.SOLO_HINT,
          f"co-op practice: the key hint is {coop.SOLO_HINT!r} ({ui.keys_hint.text!r})")
    check(not any(f"[{k}]" in coop.COOP_HINT for k, _, _ in coop.SOLO_CONTROLS) and
          not any(f"[{k}]" in coop.SOLO_HINT for k, _, _ in coop.FRIEND_CONTROLS),
          "co-op: the key hint names no practice-only keys online, and no friends-only ones practising")
    rows = coop.COOP_CONTROLS + coop.FRIEND_CONTROLS + coop.SOLO_CONTROLS + coop.STEAM_CONTROLS
    co_rows = {k: raw for k, _, raw in rows}
    for hint in (coop.COOP_HINT, coop.SOLO_HINT):
        for k in hint_keys(hint):
            check(k in co_rows or k == "Esc", f"co-op: hint key [{k}] is on the controls list (or Esc, the menu)")
    listed = set()
    for _, _, raw in rows:
        listed |= set(raw or ())
    taken = handled_keys(Coop.input) - GLOBAL_KEYS
    missing = sorted(k for k in taken if k not in listed and k not in ("scroll up",))
    check(not missing, f"co-op: every key Coop.input takes is on the controls list ({missing})")
    # the compass turns with the camera
    for yaw, want in ((0, "N"), (90, "E"), (180, "S"), (270, "W"), (40, "N"), (-100, "W")):
        g.player.yaw = yaw
        steps(3)
        h = camera.world_rotation_y % 360
        top = ui.compass_top_letter()
        L = ui.compass_letters
        fx, fz = math.sin(math.radians(h)), math.cos(math.radians(h))
        world = "N" if fz > 0.7 else "S" if fz < -0.7 else "E" if fx > 0.7 else "W" if fx < -0.7 else want
        right_ok = True
        if want == "N" and yaw == 0:
            right_ok = L[90].x > 0 and abs(L[90].y) < 0.01 and L[270].x < 0 and L[180].y < 0
        check(top == want == world and right_ok,
              f"co-op compass at camera heading {h:.0f}: {top} on top (facing {world}{', E right, W left' if yaw == 0 else ''})")
    g.player.yaw = 180
    # the counter line under the compass, toasts under both
    ui.set_counter("Golden Clovers: 12")
    ui.toast("A toast in the corner, long enough to need most of its box.")
    steps(15)
    cb = ui_box(ui.compass)
    ctr = ui_box(ui.clover_text) if ui.clover_text.enabled else None
    if not ui.clover_text.enabled:
        ui.clover_text.enabled = True      # co-op hides single player's clovers; the shop's counter uses the line
        ui._tr_layout()
        steps(2)
        ctr = ui_box(ui.clover_text)
    check(cb is not None and ctr is not None and ctr[3] <= cb[1] + 0.002,
          f"co-op: the counter line sits under the compass (compass {cb}, counter {ctr})")
    layout_check("co-op HUD (level 1)", [ui.hud], extra=[("compass", cb)], skip=(ui.compass,))
    # Chuck singing in the bath, over the shop's first message: his line ran into it. A short one, and a long one
    for line, note in (("~ I got a farm, and my name's Chuck. ~", "a short line"),
                       ("Without my bucket I am naked before the world! I'm staying in here!", "a long line")):
        for first in ("the line", "the message"):
            for t in ui.toasts:
                t[1] = 0.0
            ui.bark_t = 0.01
            steps(20)
            say, tell = lambda: ui.bark_line(line), lambda: ui.toast(  # noqa: E731
                "Epicowrus has a shop in his hay bales. It takes Golden Clovers: walk into one to pick it up.", icon="clover")
            for f in ((say, tell) if first == "the line" else (tell, say)):
                f()
                steps(2)
            tell()
            steps(20)
            layout_check(f"co-op HUD, {note} from Chuck and two messages, {first} first", [ui.hud],
                         extra=[("compass", cb)], skip=(ui.compass,))
    # (and the map has the screen to itself: once, a message showed through behind it)
    ui.toast("A message, with the map about to be opened.")
    steps(2)
    notes = [t for e, *_ in ui.toasts for t in texts_under(e)]
    check(notes and all(visible(t) for t in notes), "co-op HUD: the messages show")
    g.coop.input("tab")
    steps(3)
    check(ui.modal == "journal" and not any(visible(t) for t in notes), "co-op: no message shows through behind the map")
    g._modal_input("escape")
    steps(3)
    while ui.toasts:
        steps(1)
    ui.clover_text.enabled = False
    ui.set_counter("")
    # Tab's page, with a favour still going in the story: that's nothing to do with co-op
    quest = next(iter(g.side_quests.values()))
    was, quest["state"] = quest["state"], "active"
    ui.open_journal(g)
    steps(2)
    page = [t.text for t in texts_under(ui.modal_root)]
    check(not any("FAVOURS" in t or quest["text"][:20] in t for t in page), "co-op: Tab's page leaves out the story's favours")
    layout_check("co-op Tab page", [ui.modal_root])
    ui.close_modal()
    quest["state"] = was
    steps(2)

    def co_state():
        p = g.player
        o = c.core.other or {}
        return (p.crouch_toggle, p.y_vel != 0 or p.hop_cd > 0, p.moo_cd > 0, p.throw_cd > 0,
                str(g.inv.to_dict()), g.inv.selected(), ui.modal, c.active, c.follow, o.get("moo"),
                c.rings_t > 0, len(c.say_q), c.box_t, c.bq, len(ui.toasts))

    def co_prep(k):
        g.player.crouch_toggle = False
        c.follow = False
        c.rings_t = 0.0
        if k == "e":
            c.target = rockpile
        if k in ("q", "r"):
            g.inv.add("rock", 2, silent=True)
            g.inv.select_key("rock")
        if k in ("1", "scroll down"):
            from breakowt.items import ITEMS
            g.inv.add("rock", 1, silent=True)
            g.inv.add(next(i for i in ("tincan", "boot", "egg") if i in ITEMS), 1, silent=True)
        if k in ("enter", "left mouse down"):
            c.input("h")            # Moocrates says the hint in boxes: Enter / click moves them on
            steps(2)
        if k == "f":
            o = c.core.other
            o["x"], o["z"], o["y"] = g.player.x + 1.5, g.player.z, g.player.y   # near enough to follow
    for label, action, raw in coop.COOP_CONTROLS + coop.SOLO_CONTROLS:
        if raw:
            for k in raw:
                steps(30)
                co_prep(k)
                before = co_state()
                c.input(k)
                after = co_state()
                check(before != after, f"co-op [{label}] {action}: {k!r} does something")
                if k == "x":
                    c.input("x")      # back into the first cow
    steps(30)
    hint_moo(c, "co-op")
    # the Esc menu: single player's layout, co-op's keys, no Quit game
    c.input("escape")
    steps(2)
    labels = [b.text.strip() for b in ui._modal_state.get("buttons", [])]
    check("Quit game" not in labels and not any("Moo-dal" in l for l in labels) and "Leave co-op" in labels
          and "Restart level" in labels, f"co-op menu: no Quit game, no Moo-dals; Restart level, Leave co-op ({labels})")
    shown = [t.text for t in texts_under(ui.modal_root)]
    check("CONTROLS" in shown and all(k in shown for k, _, _ in coop.COOP_CONTROLS + coop.SOLO_CONTROLS),
          "co-op menu: lists co-op's controls on the same panel")
    layout_check("co-op menu", [ui.modal_root])
    c.close_menu()
    steps(2)
    # Level cleared: dims the herd galloping off behind it, and the next level opens on black again
    c._set_phase("clear")
    steps(30)
    check(abs(ui.fade_alpha - coop.CLEARED_DIM) < 0.05 and ui.card_alpha > 0.9,
          f"co-op: 'Level cleared!' dims the farm behind it (fade {ui.fade_alpha:.2f})")
    black2 = False
    for _ in range(400):
        steps(1)
        if c.gs.get("lv") == 1 and c.gs.get("ph") == "intro" and ui.card_alpha > 0.9 and ui.fade_alpha >= 0.99:
            black2 = True
        if c.gs.get("lv") == 1 and c.gs.get("ph") == "play":
            break
    check(black2, "co-op: the next level's title is on black too")
    check("Level cleared" not in ui.card_big.text, "co-op: the cleared card is gone once level 2 starts")
    steps(60)
    layout_check("co-op HUD (level 2)", [ui.hud], extra=[("compass", ui_box(ui.compass))], skip=(ui.compass,))
    c.leave()
    steps(30)
    check(g.state != "title" or not visible(ui.compass), "back from co-op: no compass over the title")
    check(ui.keys_hint.text == G.KEYS_HINT, "back from co-op: single player's key hint is back")
    waiting_check(app, g, steps)
    title_notes_check(app, g, steps)
    print(f"\n{len(FAILS)} failure(s)" + "".join(f"\n  - {f}" for f in FAILS), flush=True)
    os._exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
