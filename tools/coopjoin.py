"""Co-op host + guest check, every level: two real copies of the game, both started from the title menus.

    xvfb-run -a python tools/coopjoin.py [--levels 1,3] [--shots DIR]

For each level the host goes Co-op > Level select > that level > Host a game, and the guest goes Co-op > Level
select > a DIFFERENT level > Join a game > address > Join (the guest's own pick must not matter: the host's level
is the one everyone plays). Once the level is playing, each copy checks, on its own screen:

- the level that got built, the HUD title and the level-start title card name the host's level;
- Esc can't open the menu while the level-start title is up;
- the guest's objective list is the host's, every row whole;
- the level's own music is playing (or the stealth tune, if Chuck has someone);
- Chuck is drawn: the camera is put 4 m in front of him and the frame is compared with one with him hidden;
- items work online: the guest picks up a thrown thing, throws it and knocks a bucket or can over; the host's
  Chuck has to hear the landing and the host's copy of the bucket has to fall over.

Prints one line per check and COOPJOIN OK / FAILED; exit code 0 when everything passed.
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

PORT = 47474            # the menus host on the default port, so the test does too


def no(lv):
    """The number a player sees for a level (lv is its place in coop.LEVELS)."""
    from breakowt.coop import level_no
    return level_no(lv)


def click(g, label):
    for b in g.story.title_buttons:
        if b.text.strip().startswith(label):
            b._cb()
            return
    raise AssertionError(f"no button {label!r} in {[b.text for b in g.story.title_buttons]}")


def gs_of(c):
    """The game block: the host's own, or the last one a guest got from the host."""
    return (c.gs if c.host else c.core.game) or {}


def put(path, text):
    """Write a file the other copy is waiting for: whole, or not there yet (it could read one still empty)."""
    part = path.with_name(path.name + ".part")
    part.write_text(text)
    os.replace(part, path)


def wait_file(p, limit, app=None):
    """Wait for the other copy's file. With app, keep the game running meanwhile: a copy that stops sending for
    five seconds counts as gone (netproto.TIMEOUT)."""
    t0 = time.monotonic()
    while time.monotonic() - t0 < limit:
        if Path(p).exists():
            return True
        if app is not None:
            app.step()
        else:
            time.sleep(0.2)
    return False


def rouse(app, c, secs=10.0):
    """On one level he starts in the bath: his coat's gone, so out he comes (the host's copy decides, a guest waits)."""
    own = c._own()
    if c.core.role != "join" and own is not None and hasattr(own, "_out"):
        c.st["coat"] = 1
        own._out(c.st, None)
    t0 = time.monotonic()
    while not c.chuck.model.enabled and time.monotonic() - t0 < secs:
        app.step()


def chuck_drawn(app, g, harness, save=None):
    """Put the camera 4 m in front of Chuck and compare a frame with him and one without: is he on screen?"""
    import numpy as np
    from panda3d.core import Filename
    from ursina import application, camera
    c = g.coop
    ch = c.chuck
    m = ch.model
    if not m.enabled or m.isHidden():
        return False, "Chuck's model is hidden or disabled"
    g.cutscene_start(letterbox=False)
    g.cam_detach()
    p = m.world_position
    yaw = math.radians(m.world_rotation_y)
    d, cy = 4.0, 1.6
    cx, cz = p.x + math.sin(yaw) * d, p.z + math.cos(yaw) * d
    camera.world_position = (cx, cy, cz)
    camera.world_rotation = (math.degrees(math.atan2(cy - 1.0, d)), math.degrees(math.atan2(p.x - cx, p.z - cz)), 0)
    base = application.base

    def grab():
        harness.step(app, 2)
        tex = base.win.getScreenshot()
        a = np.frombuffer(bytes(tex.getRamImageAs("RGB")), dtype=np.uint8)
        return a.reshape(tex.getYSize(), tex.getXSize(), 3).astype(np.int16)

    with_him = grab()
    if save:
        base.win.saveScreenshot(Filename.fromOsSpecific(save))
    m.hide()
    without = grab()
    m.show()
    diff = int((np.abs(with_him - without).sum(axis=2) > 24).sum())
    frac = diff / (with_him.shape[0] * with_him.shape[1])
    g.cutscene_end_now()
    harness.step(app, 2)
    return frac > 0.01, f"{frac * 100:.1f}% of the screen is Chuck"


os.environ["BREAKOWT_SAVE_DIR"] = tempfile.mkdtemp(prefix="coopjoin_")      # (each copy's own, before breakowt's imported)
from breakowt import coopshare  # noqa: E402


def until(app, cond, secs=8.0):
    t0 = time.monotonic()
    while time.monotonic() - t0 < secs:
        if cond():
            return True
        app.step()
    return bool(cond())


def hand_over(app, g, c, note):
    """Point at the ground ahead (T), then put a boot down (G); what was pointed at and where it lies goes in the note."""
    p = g.player
    if not g.inv.has("boot"):
        g.inv.add("boot", 1, silent=True)
    g.inv.select_key("boot")
    p.pitch = 20.0
    harness_steps(app, 3)
    c.input("t")
    c.input("g")
    until(app, lambda: c.share.here)
    put(note, json.dumps({"pt": c.share.pt[1:], "gone": not g.inv.has("boot"), "at": [p.x, p.z]}))


def take_it(app, g, c, said, pid, whose, check):
    """What the other one's pointed at shows here, and what she's put down can be picked up with E."""
    boots = lambda: [k for i, (k, _) in c.share.here.items() if coopshare.KINDS[k] == "boot"]      # noqa: E731
    until(app, lambda: pid in c.share.marks and boots())
    m = c.share.marks.get(pid)
    check(f"{whose} pointing shows here", m is not None and max(abs(a - b) for a, b in zip(m.at, said["pt"])) < 0.05,
          f"{m and m.at} / {said['pt']}")
    check(f"{whose} boot's out of her mouth and on the ground here", said["gone"] and len(boots()) == 1, str(c.share.here))
    if not boots():
        return
    key = next(key for k, key in c.share.here.values() if coopshare.KINDS[k] == "boot")
    for k in list(g.ia.items.values()):            # (what she threw earlier has landed about here too: only the boot's in reach)
        if k.key != key and k.key.startswith("put_"):
            k.enabled = False
    x, _, z = g.ia.get(key).pos
    g.player.teleport(x - 0.9, 0.0, z, 90.0)
    g.player.pitch = 50.0
    harness_steps(app, 5)
    said_e = g.ui.prompt.text
    c.input("e")
    got = until(app, lambda: g.inv.has("boot"))
    check(f"E picks {whose} boot up", got and said_e == "[E] Pick up Chuck's rubber boot", repr(said_e))


def harness_steps(app, n):
    for _ in range(n):
        app.step()


def player(role, lv, tmp, shots, size):
    import harness
    from breakowt import coop
    app, g = harness.boot(size=size, fps=30)
    g.apply_quality("low")
    g.story.start(0)
    harness.step(app, 20)
    L = coop.LEVELS[lv]
    res = {}
    tmp = Path(tmp)

    def check(name, ok, detail=""):
        res[name] = [bool(ok), detail]
        print(f"  {role:4s} level {no(lv)}: {name}: {'OK' if ok else 'FAIL'} {detail}", flush=True)

    g.story.open_title("coop")
    harness.step(app, 2)
    click(g, "Level select")
    harness.step(app, 2)
    pick = lv if role == "host" else coop.ORDER[coop.level_no(lv) % len(coop.ORDER)]       # (the guest picks the next one)
    click(g, f"Level {no(pick)}:")
    harness.step(app, 2)
    if role == "host":
        click(g, "Host a game")
    else:
        wait_file(tmp / "host_up", 120)
        time.sleep(1.0)
        click(g, "Join a game")
        harness.step(app, 2)
        if lv % 2:
            # half the levels join by the join code (as the host's screen shows it, typed loosely) instead
            from breakowt import netfind
            g.story.title_field.text = netfind.make_code("127.0.0.1", PORT).lower().replace("-", " ")
        else:
            g.story.title_field.text = f"127.0.0.1:{PORT}"
        click(g, "Join")
    # wait for the level to start; while the level-start title is up, try Esc
    menu_over_card = False
    t0 = time.monotonic()
    started = False
    lobby = ("", (), "")
    while time.monotonic() - t0 < 240:
        app.step()
        c = g.coop
        if role == "host" and c is not None and not (tmp / "host_up").exists():
            put(tmp / "host_up", "1")
        if c is None:
            continue
        if role == "host" and gs_of(c).get("ph") == "wait":
            lobby = getattr(g.ui, "_lobby", ("", (), ""))
        if g.ui.card_alpha > 0.5 and not menu_over_card:
            c.input("escape")
            if g.ui.modal is not None:
                menu_over_card = True
                c.close_menu()
        if gs_of(c).get("ph") == "play" and g.ui.card_alpha < 0.01 and c.t > 1.0:
            started = True
            break
    check("level starts", started)
    if role == "host":
        check("the lobby shows a join code", bool(lobby[0]) and [len(code) for code, _ in lobby[1]] in ([4], [8], [4, 8], [8, 4]),
              repr(lobby))
    if not started:
        put(tmp / f"{role}_res.json", json.dumps(res))
        os._exit(1)
    c = g.coop
    harness.step(app, 30)
    want = f"Level {no(lv)}: {L['name']}"
    check("host's level", gs_of(c).get("lv") == lv and c.level == lv, f"gs lv {gs_of(c).get('lv')}, built {c.level}")
    check("HUD title", g.ui.day_text.text == L["name"] and g.ui.day_sub.text.startswith(f"Level {no(lv)}: "),
          f"{g.ui.day_text.text!r} / {g.ui.day_sub.text!r}")
    check("title card", c.last_card == want, repr(c.last_card))
    check("no menu over the title card", not menu_over_card)
    # the objective list: the guest's is the host's, every row whole (long rows used to be cut at 80 characters)
    if role == "host":
        put(tmp / f"ob_L{no(lv)}.json", json.dumps(gs_of(c).get("ob") or []))
        wait_file(tmp / f"ob_seen_L{no(lv)}", 40, app)      # (rouse() takes the coat, and that's a row of the list)
    elif wait_file(tmp / f"ob_L{no(lv)}.json", 30, app):
        want_ob = json.loads((tmp / f"ob_L{no(lv)}.json").read_text())
        for _ in range(90):
            if gs_of(c).get("ob") == want_ob:
                break
            app.step()
        mine = gs_of(c).get("ob")
        check("the host's objective list, whole", bool(want_ob) and mine == want_ob,
              f"host {want_ob} / guest {mine}" if mine != want_ob else f"{len(mine)} rows, longest "
              f"{max(len(r[0]) for r in mine)} characters")
    else:
        check("the host's objective list, whole", False, "the host's list never came")
    if role == "join":
        put(tmp / f"ob_seen_L{no(lv)}", "1")
    mus = g.audio.music_name
    wanted = coop.LEVEL_MUSIC.get(L["key"], "music_pasture")
    have_file = any((ROOT / "assets").rglob(f"{wanted}.*")) if (ROOT / "assets").exists() else True
    check("music", mus in (wanted, "music_stealth") and have_file, f"{mus}")
    if shots:
        Path(shots).mkdir(parents=True, exist_ok=True)
    rouse(app, c)
    ok, why = chuck_drawn(app, g, harness, save=str(Path(shots) / f"L{no(lv)}_{role}_chuck.png") if shots else None)
    check("Chuck drawn", ok, why)
    if shots:
        harness.shot(app, str(Path(shots) / f"L{no(lv)}_{role}"))

    # items online
    if role == "host":
        heard, knocked = [], set()
        real_d, real_k = c._distract, c._set_knocked

        def spy_d(pos, radius, source):
            heard.append((round(pos[0], 1), round(pos[2], 1), source))
            return real_d(pos, radius, source)

        def spy_k(k, down):
            if down:
                knocked.add(k["key"])
            return real_k(k, down)
        c._distract, c._set_knocked = spy_d, spy_k
        put(tmp / "host_ready", "1")
        if not wait_file(tmp / "join_threw", 300, app):
            check("guest finished its part", False)
            put(tmp / "host_res.json", json.dumps(res))
            os._exit(1)
        info = json.loads((tmp / "join_threw").read_text())
        t1 = time.monotonic()
        while time.monotonic() - t1 < 8.0:
            app.step()
            if any(math.hypot(h[0] - info["at"][0], h[1] - info["at"][1]) < 25.0 for h in heard) \
                    and info.get("knocked") in knocked:
                break
        # what Chuck makes of it depends on what it was (a rock: "thrown"; his boot: "pickup"; a bottle: "glass")
        ax, az = info.get("at", [0.0, 0.0])
        near = [h for h in heard if math.hypot(h[0] - ax, h[1] - az) < 25.0]
        check("guest's throw heard by the host's Chuck", bool(near), str(heard[-3:]))
        if os.environ.get("COOPJOIN_DEBUG"):
            print("DEBUG host peers kn", {pid: st.get("kn") for pid, st in c.core.peers().items()},
                  "seen", c.kn_seen, "knocked", knocked, flush=True)
        k = next((k for k in g.knockables if k["key"] == info.get("knocked")), None)
        check("guest's knock-over shows on the host", k is not None and k["down"], str(info.get("knocked")))
        # catches online: the guest caught (once, twice) goes back to the start on its own screen and the host's
        # cow stays put; the host caught goes back and the guest stays put
        gid = next(iter(c.core.peers()), None)

        def guest_at():
            st_ = c.core.peers().get(gid) or {}
            return (st_.get("x", 0.0), st_.get("z", 0.0))

        def steps(s):
            t2 = time.monotonic()
            while time.monotonic() - t2 < s:
                app.step()
        if gid is not None:
            c.chuck.set_on(False)
            for n in (1, 2):
                c.g.player.teleport(c.g.player.x + 3.0, 0.0, c.g.player.z, 0.0)
                steps(0.5)
                hx, hz = c.g.player.x, c.g.player.z
                c._catch(gid)
                steps(2.5)
                gx, gz = guest_at()
                sx, _, sz, _ = c._spawn(lv, gid)
                check(f"guest caught ({n}): back at the start on its screen", math.hypot(gx - sx, gz - sz) < 2.5,
                      f"guest at ({gx:.1f}, {gz:.1f}), start ({sx:.1f}, {sz:.1f})")
                check(f"guest caught ({n}): the host's cow stayed put",
                      math.hypot(c.g.player.x - hx, c.g.player.z - hz) < 0.3)
            for n in (1, 2):
                before = guest_at()
                c._catch(0)
                steps(2.5)
                sx, _, sz, _ = c._spawn(lv, 0)
                check(f"host caught ({n}): back at the start", math.hypot(c.g.player.x - sx, c.g.player.z - sz) < 2.5)
                after = guest_at()
                check(f"host caught ({n}): the guest stayed put", math.hypot(after[0] - before[0], after[1] - before[1]) < 0.3)
            check("catches counted for each cow", c.caught.get(gid, 0) == 2 and c.caught.get(0, 0) == 2, str(c.caught))
            put(tmp / "share_go", "1")
            if wait_file(tmp / "share_put", 60, app):
                said = json.loads((tmp / "share_put").read_text())
                take_it(app, g, c, said, gid, "the guest's", check)
                hand_over(app, g, c, tmp / "share_back")
                check("the guest took it back", wait_file(tmp / "share_end", 60, app) and until(app, lambda: not any(k == coopshare.KINDS.index("boot") for k, _ in c.share.here.values())))
        put(tmp / "host_res.json", json.dumps(res))
        put(tmp / "host_done", "1")
    else:
        wait_file(tmp / "host_ready", 120, app)
        # pick up the nearest thing to throw (walk there: a teleport, then E as the game runs it)
        from breakowt.coop import COOP_ITEMS
        p = g.player
        keys = [k for k in g.world.items if k.startswith("coopitem_")]
        best = None
        for key in keys:
            ia = g.ia.get(key)
            if ia is not None and ia.enabled:
                d = math.hypot(ia.pos[0] - p.x, ia.pos[2] - p.z)
                if best is None or d < best[0]:
                    best = (d, key, ia)
        took = False
        if best is not None:
            _, key, ia = best
            p.teleport(ia.pos[0] + 1.2, 0.0, ia.pos[2], -90.0)
            harness.step(app, 3)
            c._take_item(key)
            kind = COOP_ITEMS[int(key.split("_")[1])][0]
            took = g.inv.has(kind)
        check("picked something up", took, best[1] if best else "no items on this level")
        thrown = False
        if took:
            p.teleport(p.x, 0.0, p.z, 0.0)
            harness.step(app, 3)
            c.input("q")
            harness.step(app, 90)        # in the air, lands, the noise goes to the host
            thrown = not g.inv.has(kind)
        check("threw it (Q)", thrown)
        ks = [k for k in g.knockables if not k["down"]]
        kk = None
        if ks:
            kk = min(ks, key=lambda k: math.hypot(k["x"] - p.x, k["z"] - p.z))
            c._knock(kk)
            harness.step(app, 10)
        check("knocked something over", kk is not None and kk["down"], kk["key"] if kk else "none")
        if os.environ.get("COOPJOIN_DEBUG"):
            print("DEBUG join kn_out", c.kn_out, "t", round(c.t, 2), flush=True)
        put(tmp / "join_threw", json.dumps({"knocked": kk["key"] if kk else None, "at": [p.x, p.z]}))
        t1 = time.monotonic()
        while time.monotonic() - t1 < 90 and not (tmp / "host_done").exists():
            app.step()              # keep sending: the host hears about it in this copy's updates
            if (tmp / "share_go").exists() and not (tmp / "share_put").exists():
                hand_over(app, g, c, tmp / "share_put")
                if wait_file(tmp / "share_back", 60, app):
                    take_it(app, g, c, json.loads((tmp / "share_back").read_text()), 0, "the host's", check)
                put(tmp / "share_end", "1")
        put(tmp / "join_res.json", json.dumps(res))
    ok = all(v[0] for v in res.values())
    os._exit(0 if ok else 1)


def main():
    import argparse
    from breakowt import coop
    ap = argparse.ArgumentParser()
    ap.add_argument("--levels", default="", help="by number, as a player sees them: 1,3 (all of them if not given)")
    ap.add_argument("--shots", default=None)
    ap.add_argument("--size", default="800x450")
    a = ap.parse_args()
    py = sys.executable
    fails = []
    total = 0
    for lv in [coop.ORDER[int(v) - 1] for v in a.levels.split(",")] if a.levels else coop.ORDER:
        tmp = tempfile.mkdtemp(prefix=f"coopjoin_L{no(lv)}_")
        print(f"level {no(lv)}:", flush=True)
        args = [str(lv), tmp, a.shots or "", a.size]
        h = subprocess.Popen([py, "-B", __file__, "host"] + args, cwd=str(ROOT))
        j = subprocess.Popen([py, "-B", __file__, "join"] + args, cwd=str(ROOT))
        try:
            h.wait(timeout=600)
            j.wait(timeout=120)
        except subprocess.TimeoutExpired:
            h.kill()
            j.kill()
        for role in ("host", "join"):
            f = Path(tmp) / f"{role}_res.json"
            r = json.loads(f.read_text()) if f.exists() else {"finished": [False, "no result"]}
            for name, (ok, detail) in r.items():
                total += 1
                if not ok:
                    fails.append(f"level {no(lv)} {role}: {name} {detail}")
    print("COOPJOIN", "OK" if not fails else "FAILED", f"({total - len(fails)}/{total})", flush=True)
    for f in fails:
        print("  ", f)
    return 0 if not fails else 1


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in ("host", "join"):
        w, h = (int(v) for v in sys.argv[5].split("x"))
        player(sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4] or None, (w, h))
    else:
        sys.exit(main())
