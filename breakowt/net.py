"""The other players' cows in co-op (coop.py): each one glides toward the newest position the network gave.

They have no collider and the story never sees them; co-op's own Chuck (coop.CoopChuck) watches them through
the positions the host gets (netproto.py).
"""
from __future__ import annotations

REMOTE_HIDES = ["hide_black", "hide_red", "hide_gray", "hide_dun"]


class RemoteCow:
    """One other player. Positions arrive ~20 times a second; we glide toward the newest one."""

    def __init__(self, pid, state):
        from . import models
        self.pid = pid
        self.model = models.CowModel(hide=REMOTE_HIDES[pid % len(REMOTE_HIDES)], tag="tag_blank", bell=True,
                                     horns=pid % 2 == 1)
        self.x, self.y, self.z = state.get("x", 0.0), state.get("y", 0.0), state.get("z", 0.0)
        self.yaw = state.get("yaw", 0.0)
        self.spd = 0.0
        self.state = state
        self._look = None
        self.back = 0.0         # how far behind her place she's drawn (co-op level 4's walls: Coop._nose_in)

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
        look = (state.get("bell", True), state.get("disguise", False))
        if look != self._look:
            self._look = look
            m.bell = look[0]
            for a in ("moustache", "chuckhat"):
                (m.acc.add if look[1] else m.acc.discard)(a)
            m.build()
        m.crouch_target = 1.0 if state.get("crouch") else 0.0
        m.animate(dt, self.spd, None)

    def destroy(self):
        from ursina import destroy
        destroy(self.model)
