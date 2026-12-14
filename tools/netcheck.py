"""Multiplayer prototype check: the real game on one side, a scripted cow on the other, over UDP.

    xvfb-run -a python tools/netcheck.py host    the game hosts; a bot process joins and walks in front of you
    xvfb-run -a python tools/netcheck.py join    a bot process hosts; the game joins it

Takes screenshots (netcheck_*.png) and prints whether each side saw the other."""
import math
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

PORT = 47591


def bot(role, secs):
    """A cow with no game: walks a slow circle 6 m in front of wherever the game's player is."""
    from breakowt.netproto import NetCore
    core = NetCore(role, ("127.0.0.1", PORT) if role == "join" else ("127.0.0.1", PORT), name="Botsy")
    t0 = time.monotonic()
    saw = False
    while time.monotonic() - t0 < secs:
        core.poll()
        if any(ev in ("host_left", "left") for ev, _ in core.events) and not core.peers():
            break                       # the game closed
        core.events.clear()
        peers = core.peers()
        other = next((s for s in peers.values() if "x" in s), None)
        if other:
            saw = True
            a = (time.monotonic() - t0) * 0.6
            yaw = math.radians(other["yaw"])
            cx = other["x"] + math.sin(yaw) * 6
            cz = other["z"] + math.cos(yaw) * 6
            x, z = cx + math.cos(a) * 1.5, cz + math.sin(a) * 1.5
            core.set_local({"x": x, "y": other["y"], "z": z, "yaw": math.degrees(-a), "spd": 1.2,
                            "day": other.get("day", 1)})
        time.sleep(0.01)
    print("BOT saw the game's cow:", saw, flush=True)
    core.close()


def game(role):
    import harness
    from breakowt import net, netproto
    proc = subprocess.Popen([sys.executable, "-B", __file__, "bot", "join" if role == "host" else "host"],
                            cwd=str(ROOT))
    if role == "join":
        time.sleep(1.0)
    app, g = harness.boot()

    class A:
        host = role == "host"
        join = None if role == "host" else f"127.0.0.1:{PORT}"
        port = PORT
        name = "Ethan" if role == "host" else "Guest"

    netproto.SEND_HZ = 20.0
    nt = net.attach(g, A)
    g.story.start(0)
    harness.step(app, 10)
    g.story.new_game(1)
    seen = False
    for i in range(900):
        if g.in_dialogue and g.ui.dlg_page_revealed():
            g.input("space")
        if g.ui.choice_root.enabled:
            g.ui.choice_result = 0
        if g.ui.modal == "document":
            g.ui.close_modal()
        app.step()
        time.sleep(0.005)            # the clock is fixed-step; give the bot real time to answer
        if nt.remotes and any(r.model.enabled for r in nt.remotes.values()):
            if not seen:
                print("GAME sees the bot's cow at frame", i, flush=True)
            seen = True
        if i in (300, 600, 899):
            harness.shot(app, f"netcheck_{role}_{i:03d}")
    print("GAME saw the bot:", seen, "remotes", list(nt.remotes), flush=True)
    nt.close()
    try:
        proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        proc.kill()
    os._exit(0 if seen else 1)


if __name__ == "__main__":
    if sys.argv[1] == "bot":
        bot(sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 200)
    else:
        game(sys.argv[1])
