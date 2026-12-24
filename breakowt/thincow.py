"""Seeing past the cow in front of you.

Walking close behind another player's cow, or carrying something with her, she filled the whole screen. Now, the
closer she is to your eyes, the more of her dissolves (every other speck of her, the same specks all the way through,
so it's the farm you see and not her insides). From a few steps off she's solid, and so is everyone else's view of her.

Like the shrubs (bushview.py) it's the ordinary shader with a cut at the top, on only while she needs it.
"""
from __future__ import annotations

import math

from panda3d.core import Shader as PShader
from ursina import camera

NEAR, FAR = 1.5, 3.4        # metres from your eyes to her nearest side: thinnest, and solid again
THIN = 0.74                 # how much of her goes at the thinnest
LENGTH = 1.0                # her body reaches about this far ahead of and behind her middle
RATE = 4.0

SNIPPET = """uniform float u_thin;
void main() {
    if (fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715)))) < u_thin) discard;
"""
_shaders: dict = {}


def _thin_shader(fragment, vertex):
    if fragment not in _shaders:
        i = fragment.find("void main() {")
        _shaders[fragment] = PShader.make(PShader.SL_GLSL, vertex,
                                          fragment[:i] + SNIPPET + fragment[i + len("void main() {"):])
    return _shaders[fragment]


def how_thin(x, y, z, yaw):
    """How much of a cow standing there should be cut away, from where the camera is."""
    at = camera.world_position
    if abs(at.y - y - 1.3) > 1.1:
        return 0.0                          # you're up on her back, or she's up on yours
    s, c = math.sin(math.radians(yaw)), math.cos(math.radians(yaw))
    dx, dz = at.x - x, at.z - z
    along = max(-LENGTH, min(LENGTH, dx * s + dz * c))
    d = math.hypot(dx - s * along, dz - c * along)
    k = max(0.0, min(1.0, (FAR - d) / (FAR - NEAR)))
    return THIN * k * k * (3 - 2 * k)


class ThinCow:
    """One cow's skin, thinned by how near she is."""

    def __init__(self, model):
        self.model, self.k, self.on = model, 0.0, False

    def update(self, dt, want):
        from .engine.shading import FARM_SHADER
        self.k += max(-RATE * dt, min(RATE * dt, want - self.k))
        if self.k > 0.004:
            if not self.on:
                self.on = True
                # over the top of what her parts are drawn with, but under the shadow map's own way of drawing her
                self.model.setShader(_thin_shader(FARM_SHADER.fragment, FARM_SHADER.vertex), 1)
            self.model.setShaderInput("u_thin", self.k)
        elif self.on:
            self.on = False
            self.model.clearShader()
