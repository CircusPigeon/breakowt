"""Tall, Dark and Bovine, rule by rule: one copy of the game practising alone, with the cows, Chuck and his bath put how
the rule under test needs them. (tools/coopcheck.py plays the level through, with two copies.)

    python -B tools/coatcheck.py [SHOT_DIR]
"""
from __future__ import annotations

import json
import math
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def main():
    os.environ["BREAKOWT_SAVE_DIR"] = tempfile.mkdtemp(prefix="coat_save_")
    import harness
    shots = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)
    app, g = harness.boot(size=(1280, 720), fps=30)
    from ursina import held_keys
    from breakowt import coop, coopcoat as cc
    from breakowt.cooplevel import CALL_KEYS, CALL_WORDS
    fails = []

    def check(ok, what):
        print(("ok   " if ok else "FAIL ") + what, flush=True)
        if not ok:
            fails.append(what)

    def step(n=1):
        for _ in range(n):
            app.step()

    def until(cond, secs=10.0):
        for _ in range(int(secs * 30)):
            if cond():
                return True
            app.step()
        return bool(cond())

    def press(*keys, after=3):
        for k in keys:
            g.input(k)
            step(after)

    def look(name):
        if shots:
            harness.shot(app, str(shots / name))

    g.story.start(0)
    step(10)
    lv = next(n for n, L in enumerate(coop.LEVELS) if L["key"] == "coat")
    w = g.world
    coop.begin(g, "solo", level=lv)
    until(lambda: g.coop is not None and g.coop.gs.get("ph") == "play", 40)
    c, p = g.coop, g.player
    own, ch, st, o = c._own(), c.chuck, c.st, c.core.other
    gs = lambda: c.gs
    said = []
    was_line = c._chuck_line
    c._chuck_line = lambda key, *a, **k: (said.append(key), was_line(key, *a, **k))[1]
    dale = []
    was_say = own.dale.say
    own.dale.say = lambda text: (dale.append(text), was_say(text))[1]
    keyfor = {v: k for k, v in CALL_KEYS.items() if len(k) == 1}
    floor = lambda x, z: 0.3 if cc.in_house(x, z) else 0.0
    prompt = lambda: (c._bale_action(gs()) or [0, 0, ""])[2]

    def put(x, z, yaw=0.0):
        p.teleport(x, floor(x, z), z, yaw)
        step(3)

    def other(x, z, yaw=0.0):
        o.update(x=x, y=floor(x, z), z=z, yaw=yaw, spd=0.0)

    def sing(on, secs=60.0):
        """Chuck in his bath, singing or listening, for as long as the rule under test needs."""
        st.update(song=[int(on), st["song"][1]], song_t=secs, song_n=9, quiet_t=0.0)
        step(2)

    def be(i):
        """The cow who's i up in the pile."""
        if own.place_i != i:
            press("tab", after=5)
        return own.place_i == i

    def dress(x, z, boots=1):
        """The two of them in his coat, there."""
        if not st["pile"]:
            put(x, z)
            other(x + 0.8, z)
            st["pile"] = [c.my_id(), 1 - c.my_id()]
        st.update(coat=1, boots=boots)
        step(4)
        be(0)
        put(x, z)

    # ---- the bath
    check(ch.mode == "off" and not gs()["ba"], "he's in the bath")
    check(w.doors["back_door"].is_open and not w.doors["front_door"].is_open, "the back door's open and the front one's shut")
    other(74.0, 47.0)
    sing(True)
    put(60.0, 41.0, 90.0)
    held_keys["w"] = 1
    step(45)
    check(p.x > 62.0 and st["strikes"] == 0, "while he sings you can walk about")
    held_keys["w"] = 0
    put(66.0, 41.0, 270.0)
    sing(False)
    check("Don't move" in (own.cue(gs()) or ""), "he stops, and it says so")
    step(60)
    check(st["strikes"] == 0, "standing still, he hears nothing")
    held_keys["w"] = 1
    check(until(lambda: st["strikes"] == 1, 2) and said[-1] == "bath1", "a step, and he does")
    held_keys["w"] = 0
    look("1_listening")
    n = st["strikes"]
    step(20)
    check(st["strikes"] == n, "one step's one step")
    put(74.0, 44.0, 0.0)
    sing(False)
    held_keys["w"] = 1
    step(45)
    held_keys["w"] = 0
    check(st["strikes"] == n, "out in the yard he can't hear you")
    # ---- his boots
    sing(True)
    put(64.4, 41.0, 270.0)
    check(prompt() == "[E] Take his boots", "his boots are there for the taking")
    press("e")
    check(until(lambda: gs()["bo"], 1) and not own.boots.enabled, "got them")
    # ---- the coat
    put(56.2, 32.4, 130.0)
    other(48.0, 36.0)
    step(3)
    check("twice as tall" in (own.cue(gs()) or "") and not prompt(), "one cow can't reach his coat")
    other(56.2, 32.4, 130.0)
    put(54.6, 33.4, 120.0)
    check(prompt() == "[E] Climb on her back", "two might")
    press("e")
    check(until(lambda: own.place_i == 1, 1) and gs()["pi"] == [1 - c.my_id(), c.my_id()], "up she goes")
    step(15)
    check(p.y > 1.4 and p.y + p.eye < 0.3 + 3.0, "on her back, with her head under the ceiling")
    press("e")
    check(until(lambda: gs()["co"], 1) and not own.peg.enabled, "and she's got the coat and the hat")
    check(gs()["sk"][0] == 1 and gs()["sk"][1] == c.my_id(), "that's a leg up, for the tally")
    look("2_top")
    # ---- walking about in it
    held_keys["w"] = 1
    x, z = p.x, p.z
    step(15)
    held_keys["w"] = 0
    check(math.hypot(p.x - x, p.z - z) < 0.05, "the one on top can't walk")
    press("d")
    check(own.last_call == 2, "she stamps")
    check(be(0), "Tab: you're the legs")
    step(4)
    check(own.inside.root.enabled and not own.brim.enabled, "and all you can see is the lining")
    look("3_legs")
    put(40.0, 20.0, 270.0)
    held_keys["w"] = 1
    step(20)
    slow = p.speed
    held_keys["w"] = 0
    check(0.5 < slow < 3.6, f"she walks slower with a cow on her back ({slow:.1f} m/s)")
    put(0.0, 50.0, 0.0)
    ch.set_on(True)
    ch.place(0.0, 58.0, 180.0)
    ch.mode, ch.look_t, ch.path = "look", 9.0, []
    st["met"] = 1

    def stare(n):
        for _ in range(n):
            ch.yaw = 180.0              # (he looks about while he's waiting)
            step(1)
    stare(30)
    check(max(ch.susp.values(), default=0.0) == 0.0, "to Chuck, it's a man in a coat")
    st["coat"] = 0
    stare(14)
    check(max(ch.susp.values(), default=0.0) > 0.1, "without the coat, it's two cows")
    ch.set_on(False)
    st.update(coat=1, met=0, left=0.0)
    step(3)
    # ---- the grid
    st["boots"] = 0
    put(0.0, 78.0, 0.0)
    held_keys["w"] = 1
    step(60)
    held_keys["w"] = 0
    check(p.z < 81.0 and "boots" in (own.cue(gs()) or ""), "no crossing the cattle grid on hooves")
    st["boots"] = 1
    # ---- he wants his coat
    said.clear()
    put(30.0, 21.0, 270.0)
    st["left"] = cc.MISSED_IT - 0.5
    check(until(lambda: gs()["ba"], 2) and "bath_out" in said, "he gets out of the bath and misses it")
    step(5)
    check(ch.model.outfit == "underwear", "in his underwear")
    check(w.doors["front_door"].is_open, "out of his front door")
    # off they go up the drive with it, and he has to catch them up
    legs = [(16.0, 22.5), (4.0, 30.0), (0.0, 42.0), (0.0, 72.0)]

    def walk_on(cond, secs):
        for _ in range(int(secs * 30)):
            if cond():
                break
            if legs and math.hypot(legs[0][0] - p.x, legs[0][1] - p.z) < 1.2:
                legs.pop(0)
            if legs:
                p.yaw = math.degrees(math.atan2(legs[0][0] - p.x, legs[0][1] - p.z))
            held_keys["w"] = int(bool(legs))
            app.step()
        held_keys["w"] = 0
        return bool(cond())
    check(walk_on(lambda: (gs()["mi"] or [0])[0] == 1, 25) and "mirror_go" in said, "and he comes after it")
    check(walk_on(lambda: (gs()["mi"] or [0])[0] == 2, 20) and "mirror_see" in said, "and catches them up: is that him?")
    check(p.z < 70.0, f"well short of the gate ({p.x:.0f}, {p.z:.0f})")
    step(30)
    d = math.hypot(ch.x - p.x, ch.z - p.z)
    away = abs(cc.ang_diff(math.degrees(math.atan2(ch.x - p.x, ch.z - p.z)), p.yaw))
    check(2.0 < d < 6.5 and away < 12, f"face to face ({d:.1f} m, {away:.0f} degrees off)")
    x, z = p.x, p.z
    held_keys["w"] = 1
    step(10)
    held_keys["w"] = 0
    check(math.hypot(p.x - x, p.z - z) < 0.05, "no walking off while he's looking")

    def his_step():
        until(lambda: (gs()["mi"] or [0])[0] == 3, 5)
        return st["mi"]["code"] if st["mi"] else None
    code = his_step()
    step(12)
    x, z = p.x, p.z
    side = (ch.x - st["mi"]["base"][0], ch.z - st["mi"]["base"][1])
    be(1)
    look("4_mirror")
    be(0)
    press(keyfor[code], after=8)
    mine = (p.x - x, p.z - z)
    dot = mine[0] * side[0] + mine[1] * side[1]
    toward = {cc.GO, cc.WHOA}
    check((dot < 0 if code in toward else dot > 0), f"her step's the reflection of his ({CALL_WORDS[code]})")
    check(until(lambda: st["mi"] and st["mi"]["n"] == 1, 1) and "mirror1" in said, "and he takes it for one")
    code = his_step()
    wrong = 1 + code % 4            # (and on a controller, with the stick)
    push = {cc.LEFT: (-1.0, 0.0), cc.RIGHT: (1.0, 0.0), cc.GO: (0.0, 1.0), cc.WHOA: (0.0, -1.0)}[wrong]
    Pad = type(g.pad)
    Pad.move = property(lambda self: push, lambda self, v: None)
    step(8)
    del Pad.move
    g.pad.move = (0.0, 0.0)
    check(until(lambda: st["mi"] and st["mi"]["odd"] == 1, 1) and "mirror_odd" in said, "the wrong way, and he frowns")
    for k in range(cc.MOVES - 1):
        code = his_step()
        step(3)
        press(keyfor[code], after=8)
        step(12)
    check(until(lambda: gs()["bd"], 2) and "mirror_ok" in said and not gs()["mi"], "four right, and he's satisfied")
    step(90)
    check(not gs()["mi"] and gs()["co"], "he leaves himself alone after that")
    # ---- three wrong, and it's a coat
    st.update(met=0, mi_cd=0.0)
    said.clear()
    until(lambda: (gs()["mi"] or [0])[0] == 2, 15)
    for k in range(cc.SLIPS):
        code = his_step()
        press(keyfor[1 + code % 4], after=8)
        step(20)
    check("mirror_no" in said and not gs()["pi"] and not gs()["co"], "three wrong, and he wants his coat back")
    check(ch.mode == "look" and ch.marker == "!", "it takes him a moment")
    check(until(lambda: ch.mode == "chase", 2), "and then he's after them")
    step(3)
    check(own.place_i is None and own.peg.enabled and not own.inside.root.enabled, "out of it, and it's back on the peg")
    ch.mode, ch.target = "patrol", None
    ch.susp.clear()
    put(74.0, 44.0)
    other(74.0, 48.0)
    ch.place(56.0, 25.0, 0.0)
    ch.mode = "patrol"
    check(until(lambda: not gs()["ba"], 20) and ch.mode == "off", "and back he goes to his bath")
    # ---- caught in it
    dress(20.0, 22.0)
    n = dict(gs().get("cg") or {})
    c._catch(c.my_id())
    step(6)
    cg = gs().get("cg") or {}
    check(all(cg.get(str(i), 0) > n.get(str(i), 0) for i in (0, 1)), "catch one of them and he's got the pair")
    check(not gs()["pi"] and not gs()["co"] and not gs()["bo"], "coat and boots back where they were")
    check(p.x < -25.0 and o["x"] < -25.0, "and both of them back where they started, in the pasture")
    # ---- Dale
    step(60)
    ch.set_on(False)
    st.update(bath=0, loose=0.0)
    sing(True, 500.0)
    dale.clear()
    other(1.0, 74.0)
    step(5)
    check(cc.DALE_SAYS[cc.D_LOOSE] in dale, "a cow by the gate's a cow by the gate")
    dress(0.0, 78.0)
    st["left"] = -500.0
    dale.clear()
    p.yaw = 0.0
    held_keys["w"] = 1
    check(until(lambda: gs()["dl"][0] == 1, 6), "over the grid in his boots, and Dale takes her for Chuck")
    held_keys["w"] = 0
    check(until(lambda: gs()["dl"][1] >= 0, 5), "he's got a question")
    check(dale and all(t == cc.MUFFLED for t in dale), "which the legs can't make out")
    be(1)
    step(4)
    q = gs()["dl"][1]
    check(own.dale is not None and cc.DALE_SAYS[cc.D_ASK + q] in g.ui.bark.text, "the one on top can")
    x, z = p.x, p.z
    press(keyfor[cc.TOPICS[q][0]])
    look("5_dale")
    be(0)
    step(3)
    check(own.inside.marks[cc.TOPICS[q][0]].enabled, "her stamp points at the right corner of the note")
    look("6_note")

    def answer(n):
        be(0)
        for _ in range((n - gs()["dl"][2]) % (cc.MOST + 1)):
            press("space", after=2)
        step(2)
        be(1)
        press("e", after=4)
    right = st["facts"][q]
    answer(right % cc.MOST + 1)
    check(gs()["dl"][3] == 0 and gs()["dl"][0] == 1 and cc.DALE_SAYS[cc.D_ODD] in dale, "a wrong number: is he all right?")
    until(lambda: gs()["dl"][1] >= 0, 5)
    answer(right)
    check(gs()["dl"][3] == 1, "the right one, and on to the next")
    until(lambda: gs()["dl"][1] >= 0, 5)
    answer(st["facts"][gs()["dl"][1]] % cc.MOST + 1)
    check(not gs()["co"] and not gs()["pi"] and cc.DALE_SAYS[cc.D_NO] in dale, "wrong again, and that isn't Chuck")
    check(gs()["ba"] and ch.mode == "investigate", "and Chuck's on his way")
    step(3)
    check(own.place_i is None, "they're out of the coat")
    ch.set_on(False)
    dress(0.0, 85.0)
    st.update(met=1)
    for k in range(cc.ASKED):
        until(lambda: gs()["dl"][1] >= 0, 6)
        answer(st["facts"][gs()["dl"][1]])
    check(until(lambda: gs()["dl"][0] == 2, 1) and w.doors["main_left"].is_open, "three right, and the gate's open")
    check(not w.colliders["cattle_grid"].enabled, "and the way's clear")
    check(len(json.dumps(gs())) < 900, f"the state fits in a packet ({len(json.dumps(gs()))} bytes)")
    # ---- and out
    be(0)
    p.yaw = 0.0
    held_keys["w"] = 1
    check(until(lambda: gs()["ph"] != "play", 12), "everyone out: the level's done")
    held_keys["w"] = 0
    look("7_clear")
    check(until(lambda: gs().get("lv") != lv, 20), "on to the next one")
    step(5)
    check(not w.doors["front_door"].is_open and not w.doors["back_door"].is_open, "his doors are shut again")
    check(w.colliders["cattle_grid"].enabled and ch.model.outfit == "day", "the grid's back, and he's got dressed")
    check(own.place_i is None and "stamp" not in g.ui.keys_hint.text, "and the keys walk again")
    print("COATCHECK " + ("OK" if not fails else "FAILED: " + "; ".join(fails)), flush=True)
    sys.stdout.flush()
    os._exit(0 if not fails else 1)


if __name__ == "__main__":
    main()
