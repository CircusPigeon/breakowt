"""Multiplayer prototype, the game half: draws the other players as cows and sends ours.

Start with  python main.py --host            (others join with your address)
            python main.py --join 192.168.1.20
Optional    --port 47474  --name Bessie

Everything is kept out of the game's own logic: this module only reads the player's position and adds
its own entities. The farmer can't see the other cows, they don't collide, and each player's story,
farmer and saves are their own (see netproto.py and MULTIPLAYER.md).
"""
from __future__ import annotations

from . import netproto

REMOTE_HIDES = ["hide_black", "hide_red", "hide_gray", "hide_dun"]


class RemoteCow:
    """One other player. Positions arrive ~20 times a second; we glide toward the newest one."""

    def __init__(self, pid, state):
        from ursina import Text, color
        from . import models
        from .engine.shading import SHADOW_MASK
        self.pid = pid
        self.model = models.CowModel(hide=REMOTE_HIDES[pid % len(REMOTE_HIDES)], tag="tag_blank", bell=True,
                                     horns=pid % 2 == 1)
        self.x, self.y, self.z = state.get("x", 0.0), state.get("y", 0.0), state.get("z", 0.0)
        self.yaw = state.get("yaw", 0.0)
        self.spd = 0.0
        self.state = state
        # the name floats over the cow the same way the herd's "Moo!" bubbles do (npc.Bubble)
        self.label = Text(state.get("name") or f"Cow {pid}", parent=self.model, position=(0, 2.45, 0), origin=(0, 0),
                          scale=16, billboard=True, color=color.rgba(1, 0.92, 0.55, 1))
        self.label.hide(SHADOW_MASK)
        self._look = None

    def update(self, dt, state, visible):
        self.state = state
        self.model.enabled = visible
        if not visible:
            return
        k = min(1.0, dt * 12)
        tx, ty, tz = state.get("x", self.x), state.get("y", self.y), state.get("z", self.z)
        if (tx - self.x) ** 2 + (tz - self.z) ** 2 > 25 * 25:      # a jump (new day, cutscene): snap
            self.x, self.y, self.z = tx, ty, tz
        self.x += (tx - self.x) * k
        self.y += (ty - self.y) * k
        self.z += (tz - self.z) * k
        dy = (state.get("yaw", self.yaw) - self.yaw + 180) % 360 - 180
        self.yaw += dy * k
        self.spd += (state.get("spd", 0.0) - self.spd) * k
        m = self.model
        m.setPos(self.x, self.y, self.z)
        m.setH(-self.yaw)
        # keep the name readable without it filling the screen up close
        from ursina import camera
        c = camera.world_position
        d = ((c[0] - self.x) ** 2 + (c[2] - self.z) ** 2) ** 0.5
        self.label.scale = max(5.0, min(16.0, d * 1.1))
        name = state.get("name")
        if name and self.label.text != name:
            self.label.text = name
        look = (state.get("bell", True), state.get("disguise", False))
        if look != self._look:
            self._look = look
            m.bell = look[0]
            for a in ("moustache", "chuckhat"):
                (m.acc.add if look[1] else m.acc.discard)(a)
            m.build()
        m.animate(dt, self.spd, None)

    def destroy(self):
        from ursina import destroy
        destroy(self.model)


class NetGame:
    def __init__(self, game, core):
        from ursina import Entity
        self.game = game
        self.core = core
        self.remotes = {}
        self.ticker = Entity()
        self.ticker.update = self.update
        if core.role == "host":
            self._say(f"Hosting on port {core.sock.getsockname()[1]}. Waiting for cows.")
        else:
            self._say("Joining...")

    def _say(self, text):
        print("[breakowt net]", text, flush=True)
        ui = getattr(self.game, "ui", None)
        if ui is not None and getattr(self.game, "state", None) == "play":
            try:
                ui.toast(text)
            except Exception:       # noqa: BLE001 - a notice is never worth a crash
                pass

    def _my_state(self):
        g = self.game
        p = g.player
        day = getattr(g.story, "day", 0)
        return {"x": p.x, "y": p.y, "z": p.z, "yaw": p.yaw, "spd": 0.0 if p.frozen else p.speed,
                "crouch": p.crouching, "gallop": p.galloping, "bell": p.has_bell, "disguise": p.disguised,
                "day": day if g.state != "title" else 0}

    def update(self):
        from ursina import time
        dt = min(time.dt, 0.05)
        core = self.core
        if self.game.state not in ("loading",):
            core.set_local(self._my_state())
        core.poll()
        for ev, pid in core.events:
            name = (core.peers().get(pid) or {}).get("name") or (f"Cow {pid}" if pid is not None else "")
            self._say({"joined": f"{name} joined.", "left": f"{name} left.", "connected": "Connected.",
                       "full": "That game is full.", "host_left": "The host ended the game.",
                       "host_lost": "Lost the host."}.get(ev, ev))
        core.events.clear()
        peers = core.peers()
        mine = self._my_state()["day"]
        for pid in [p for p in self.remotes if p not in peers]:
            self.remotes.pop(pid).destroy()
        for pid, st in peers.items():
            if "x" not in st:
                continue
            r = self.remotes.get(pid)
            if r is None:
                r = self.remotes[pid] = RemoteCow(pid, st)
            # you only see cows who are on the same day as you (the farm changes day to day)
            r.update(dt, st, visible=self.game.state == "play" and st.get("day") == mine)

    def close(self):
        self.core.close()


def attach(game, args):
    """Called once the Game exists, if --host or --join was given."""
    name = (getattr(args, "name", None) or ("Host" if args.host else "Cow"))[:24]
    port = getattr(args, "port", None) or netproto.DEFAULT_PORT
    if args.host:
        core = netproto.NetCore("host", ("0.0.0.0", port), name=name)
    else:
        host, jport = netproto.parse_join(args.join)
        core = netproto.NetCore("join", (host, getattr(args, "port", None) or jport), name=name)
    game.net = NetGame(game, core)
    return game.net
