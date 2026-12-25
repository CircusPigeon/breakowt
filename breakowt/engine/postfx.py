"""The 3D scene drawn into an offscreen buffer and put on screen by one full-screen pass.

This lets the scene render below the window's resolution (a big saving on high-DPI laptop
screens, where the window is opened at the panel's full pixel count) while the UI stays sharp,
since the UI has its own display region on top. The pass smooths edges (FXAA) and, when the
scene is upscaled, sharpens a little to make up for the stretch. It also applies a light colour
grade and vignette (see `grade` in the shader); purely visual.
"""
from __future__ import annotations

from direct.filter.FilterManager import FilterManager
from panda3d.core import FrameBufferProperties, SamplerState, Texture
from panda3d.core import Shader as PShader

QUAD_VERT = """
#version 140
uniform mat4 p3d_ModelViewProjectionMatrix;
in vec4 p3d_Vertex;
in vec2 p3d_MultiTexCoord0;
out vec2 texcoord;
void main() {
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
    texcoord = p3d_MultiTexCoord0;
}
"""

QUAD_FRAG = """
#version 140
uniform sampler2D u_scene;
uniform float u_fxaa;
uniform float u_sharpen;
uniform float u_grade;
in vec2 texcoord;
out vec4 frag;
const vec3 LUMA = vec3(0.299, 0.587, 0.114);
// Colour grade + vignette (visual only). Kept gentle and kept off the darks, so nothing a player
// needs to spot at night gets harder to see: a touch more colour, a little more contrast in the
// mids and brights, cool shadows / warm highlights, and corners at most ~12% darker.
uniform float u_bloom;
vec3 bright(vec2 p) {
    vec3 s = texture(u_scene, p).rgb;
    return s * smoothstep(0.78, 1.0, dot(s, LUMA));
}
vec3 grade(vec3 c, vec2 uv) {
    if (u_grade <= 0.0) return c;
    if (u_bloom > 0.0) {
        // a soft glow around the brightest things (sky, sunlit hay, lamps): 16 taps on a spiral, fainter further out. (On two
        // rings of six, a "Moo?" in the air had copies of itself all round it: anything thin did.)
        vec2 px = 1.0 / vec2(textureSize(u_scene, 0));
        vec3 b = vec3(0.0);
        float w = 0.0;
        for (int i = 0; i < 16; i++) {
            float r2 = 12.25 * (float(i) + 0.5), a = float(i) * 2.39996, k = exp(-r2 / 81.0);
            b += bright(uv + vec2(cos(a), sin(a)) * sqrt(r2) * px) * k;
            w += k;
        }
        c += b / w * 0.4 * u_bloom;
    }
    float l = dot(c, LUMA);
    c = max(mix(vec3(l), c, 1.0 + 0.14 * u_grade), 0.0);
    float k = 0.22 * u_grade * smoothstep(0.15, 0.45, l);
    c = mix(c, c * c * (3.0 - 2.0 * c), k);
    c += u_grade * (vec3(-0.008, 0.0, 0.016) * (1.0 - l) + vec3(0.016, 0.008, -0.011) * l);
    vec2 d = (uv - 0.5) * vec2(1.0, 0.85);
    float v = pow(clamp(length(d) * 1.25, 0.0, 1.0), 2.5);
    c *= 1.0 - min(0.2 * u_grade, 0.26) * v;
    return clamp(c, 0.0, 1.0);
}
void main() {
    vec2 px = 1.0 / vec2(textureSize(u_scene, 0));
    vec3 m = texture(u_scene, texcoord).rgb;
    if (u_fxaa < 0.5 && u_sharpen <= 0.0) {
        frag = vec4(grade(m, texcoord), 1.0);
        return;
    }
    vec3 nw = texture(u_scene, texcoord + vec2(-1.0, -1.0) * px).rgb;
    vec3 ne = texture(u_scene, texcoord + vec2(1.0, -1.0) * px).rgb;
    vec3 sw = texture(u_scene, texcoord + vec2(-1.0, 1.0) * px).rgb;
    vec3 se = texture(u_scene, texcoord + vec2(1.0, 1.0) * px).rgb;
    vec3 col = m;
    if (u_fxaa > 0.5) {
        // FXAA (the small console variant): blur along the edge direction, only where there's an edge
        float lnw = dot(nw, LUMA), lne = dot(ne, LUMA), lsw = dot(sw, LUMA), lse = dot(se, LUMA);
        float lm = dot(m, LUMA);
        float lmin = min(lm, min(min(lnw, lne), min(lsw, lse)));
        float lmax = max(lm, max(max(lnw, lne), max(lsw, lse)));
        vec2 dir = vec2(-((lnw + lne) - (lsw + lse)), (lnw + lsw) - (lne + lse));
        float reduce = max((lnw + lne + lsw + lse) * (0.25 / 8.0), 1.0 / 128.0);
        float rcp = 1.0 / (min(abs(dir.x), abs(dir.y)) + reduce);
        dir = clamp(dir * rcp, vec2(-8.0), vec2(8.0)) * px;
        vec3 a = 0.5 * (texture(u_scene, texcoord + dir * (1.0 / 3.0 - 0.5)).rgb +
                        texture(u_scene, texcoord + dir * (2.0 / 3.0 - 0.5)).rgb);
        vec3 b = a * 0.5 + 0.25 * (texture(u_scene, texcoord - dir * 0.5).rgb +
                                   texture(u_scene, texcoord + dir * 0.5).rgb);
        float lb = dot(b, LUMA);
        col = (lb < lmin || lb > lmax) ? a : b;
    }
    if (u_sharpen > 0.0) {
        vec3 blur = (nw + ne + sw + se) * 0.25;
        col = clamp(col + (m - blur) * u_sharpen, 0.0, 1.0);
    }
    frag = vec4(grade(col, texcoord), 1.0);
}
"""


# Drawn at the window's own resolution when the scene is drawn smaller (see PostFX.SPLIT_BELOW): FXAA, the grade
# and the glow have already been done once per scene pixel, so per screen pixel all that's left is the stretch and
# a light sharpen (5 taps instead of the ~25 of the full pass).
UP_FRAG = """
#version 140
uniform sampler2D u_mid;
uniform float u_sharpen;
in vec2 texcoord;
out vec4 frag;
void main() {
    vec3 m = texture(u_mid, texcoord).rgb;
    if (u_sharpen <= 0.0) {
        frag = vec4(m, 1.0);
        return;
    }
    vec2 px = 1.0 / vec2(textureSize(u_mid, 0));
    vec3 blur = (texture(u_mid, texcoord + vec2(-1.0, -1.0) * px).rgb +
                 texture(u_mid, texcoord + vec2(1.0, -1.0) * px).rgb +
                 texture(u_mid, texcoord + vec2(-1.0, 1.0) * px).rgb +
                 texture(u_mid, texcoord + vec2(1.0, 1.0) * px).rgb) * 0.25;
    frag = vec4(clamp(m + (m - blur) * u_sharpen, 0.0, 1.0), 1.0);
}
"""


def grade_strength():
    """Colour grade + vignette strength. BREAKOWT_GRADE=0 turns it off (handy for before/after shots)."""
    import os
    from .shading import makeover_on
    default = "1.45" if makeover_on() else "1"
    try:
        return max(0.0, min(2.5, float(os.environ.get("BREAKOWT_GRADE", default))))
    except ValueError:
        return 1.0


def _target(name):
    tex = Texture(name)
    tex.setWrapU(SamplerState.WM_clamp)
    tex.setWrapV(SamplerState.WM_clamp)
    tex.setMinfilter(SamplerState.FT_linear)
    tex.setMagfilter(SamplerState.FT_linear)
    return tex


class _ScaledFilterManager(FilterManager):
    scale = 1.0

    def getScaledSize(self, mul, div, align):
        x, y = FilterManager.getScaledSize(self, mul, div, align)
        return max(16, int(round(x * self.scale))), max(16, int(round(y * self.scale)))


class PostFX:
    """Scene render target + final pass. `ok` is False if the driver refused the buffer; the scene
    then renders straight to the window as before.

    When the scene is drawn well below the window's size (Low and Medium on a high-DPI screen: Low draws 720 lines
    on a 1920-line laptop panel), the heavy part of the pass (FXAA, grade, glow: ~25 texture reads a pixel) runs
    once per *scene* pixel into a buffer of the scene's size, and only a cheap stretch-and-sharpen runs per window
    pixel. Done per window pixel, as it was, that pass cost more than drawing the whole farm on Low."""

    SPLIT_BELOW = 0.8       # scene/window scale under which the pass is split in two

    def __init__(self, base):
        self.base = base
        self.fm = None
        self.quad = None        # the quad drawn into the window
        self.mid = None         # the scene-sized pass, when split
        self.tex = None
        self.midtex = None
        self.ok = False
        self.scale = 1.0
        self.msaa = 0
        self.fxaa = True

    @property
    def split(self):
        return self.mid is not None

    def apply(self, scale=1.0, msaa=0, fxaa=True):
        scale = max(0.4, min(1.0, float(scale)))
        split = scale < self.SPLIT_BELOW
        if self.fm is not None and msaa == self.msaa and split == self.split:
            # same buffers: just resize and retune the pass
            self.scale = self.fm.scale = scale
            self.fm.resizeBuffers()
            self._set_inputs(fxaa)
            return self.ok
        self.disable()
        self.scale, self.msaa = scale, msaa
        for samples in ((msaa, 0) if msaa else (0,)):
            fm = _ScaledFilterManager(self.base.win, self.base.cam)
            fm.scale = scale
            tex = _target("scene")
            fbp = FrameBufferProperties()
            fbp.setRgbColor(True)
            fbp.setRgbaBits(8, 8, 8, 8)
            fbp.setDepthBits(24)
            if samples:
                fbp.setMultisamples(samples)
            mid = midtex = None
            try:
                quad = fm.renderSceneInto(colortex=tex, fbprops=fbp)
                if quad is not None and split:
                    midtex = _target("scene_graded")
                    mfb = FrameBufferProperties()
                    mfb.setRgbColor(True)
                    mfb.setRgbaBits(8, 8, 8, 8)
                    mid = fm.renderQuadInto("scene-graded", colortex=midtex, fbprops=mfb)
                    if mid is None:
                        raise RuntimeError("the driver refused the scene-sized pass")
            except Exception as e:      # noqa: BLE001 - any driver refusal means "no post pass"
                print("[breakowt] scene buffer failed:", e, flush=True)
                quad = None
            if quad is not None:
                self.fm, self.quad, self.tex, self.msaa = fm, quad, tex, samples
                full = PShader.make(PShader.SL_GLSL, QUAD_VERT, QUAD_FRAG)
                if mid is not None:
                    self.mid, self.midtex = mid, midtex
                    mid.setShader(full)
                    mid.setShaderInput("u_scene", tex)
                    quad.setShader(PShader.make(PShader.SL_GLSL, QUAD_VERT, UP_FRAG))
                    quad.setShaderInput("u_mid", midtex)
                else:
                    quad.setShader(full)
                    quad.setShaderInput("u_scene", tex)
                self._set_inputs(fxaa)
                self.ok = True
                return True
            fm.cleanup()
        self.ok = False
        return False

    def _set_inputs(self, fxaa):
        self.fxaa = fxaa
        if self.quad is None:
            return
        from .shading import makeover_on
        full = self.mid if self.mid is not None else self.quad
        full.setShaderInput("u_fxaa", 1.0 if fxaa else 0.0)
        full.setShaderInput("u_grade", grade_strength())
        full.setShaderInput("u_bloom", 1.0 if makeover_on() and grade_strength() > 0 else 0.0)
        # upscaled: sharpen a little, more the further below native the scene is drawn
        sharpen = 0.0 if self.scale >= 0.99 else min(0.6, (1.0 - self.scale) * 1.2)
        if self.mid is not None:
            self.mid.setShaderInput("u_sharpen", 0.0)      # the scene-sized pass doesn't stretch anything
        self.quad.setShaderInput("u_sharpen", sharpen)

    def disable(self):
        if self.fm is not None:
            self.fm.cleanup()
        self.fm = self.quad = self.tex = self.mid = self.midtex = None
        self.ok = False

    def internal_size(self):
        win = self.base.win
        if self.fm is None:
            return win.getXSize(), win.getYSize()
        return self.fm.getScaledSize(1, 1, 1)
