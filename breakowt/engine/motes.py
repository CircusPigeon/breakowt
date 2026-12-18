"""Floating motes around the camera (visual only): dust and pollen in the daylight, fireflies after dark.

One draw call: a few hundred camera-facing quads in a single Geom. The vertex shader drifts each mote
through a box that wraps around the camera, so the field looks fixed in the world wherever you walk.
Seeds come from a private numpy generator, so this never touches the game's `random` state.
"""
from __future__ import annotations

import numpy as np
from panda3d.core import (ColorBlendAttrib, Geom, GeomNode, GeomTriangles, GeomVertexData, GeomVertexFormat,
                          GeomVertexWriter, OmniBoundingVolume, TransparencyAttrib, Vec3 as PVec3)
from panda3d.core import Shader as PShader

N_MOTES = 320

VERT = """
#version 140
uniform mat4 p3d_ModelViewProjectionMatrix;
in vec4 p3d_Vertex;
in vec2 p3d_MultiTexCoord0;
uniform vec3 u_cam;
uniform vec3 u_cam_right;
uniform vec3 u_cam_up;
uniform float u_time;
uniform float u_night;
out vec2 corner;
out float seed;
out float fade;
void main() {
    vec3 s = p3d_Vertex.xyz;
    seed = fract(s.x * 13.7 + s.y * 7.3 + s.z * 3.1);
    const float BOX = 22.0;
    vec3 drift = mix(vec3(0.22, 0.0, 0.1), vec3(0.05, 0.0, 0.04), u_night) * u_time;
    float wf = mix(0.5, 1.2, u_night);
    vec3 wob = vec3(sin(u_time * 0.53 * wf + s.x * 40.0), sin(u_time * 0.71 * wf + s.y * 30.0),
                    cos(u_time * 0.47 * wf + s.z * 35.0)) * mix(0.5, 0.9, u_night);
    vec3 base = s * BOX + drift + wob;
    vec3 rel = mod(base - u_cam + BOX * 0.5, BOX) - BOX * 0.5;
    vec3 wp = u_cam + rel;
    wp.y = mix(0.25, mix(5.5, 2.4, u_night), s.y) + wob.y * 0.4;
    float d = length(wp - u_cam);
    fade = (1.0 - smoothstep(BOX * 0.32, BOX * 0.5, length(rel.xz))) * smoothstep(0.5, 1.6, d);
    // a firefly right in front of your face is a big green blob, not a firefly: they keep a few metres off
    fade *= mix(1.0, smoothstep(1.8, 4.0, d), u_night);
    // at night only some of them are fireflies
    fade *= mix(1.0, step(seed, 0.42), u_night);
    float size = mix(0.022, 0.07, u_night) * (0.7 + seed * 0.6);
    corner = p3d_MultiTexCoord0;
    vec3 p = wp + (u_cam_right * corner.x + u_cam_up * corner.y) * size;
    gl_Position = p3d_ModelViewProjectionMatrix * vec4(p, 1.0);
}
"""

FRAG = """
#version 140
in vec2 corner;
in float seed;
in float fade;
uniform float u_time;
uniform float u_night;
uniform float u_day_light;
out vec4 frag;
void main() {
    float r = length(corner);
    if (r > 1.0) discard;
    float a = 1.0 - r;
    a *= a;
    // day: pale, warm dust catching the light; night: green-gold fireflies that pulse on and off
    vec3 day = vec3(1.0, 0.94, 0.78) * 0.85 * u_day_light;
    float pulse = pow(0.5 + 0.5 * sin(u_time * (1.1 + seed * 1.4) + seed * 40.0), 4.0);
    vec3 night = vec3(0.78, 1.0, 0.38) * (0.25 + 2.4 * pulse);
    vec3 c = mix(day, night, u_night) * a * fade;
    frag = vec4(c, 1.0);
}
"""


class Motes:
    def __init__(self, render):
        rng = np.random.default_rng(1234)
        seeds = rng.random((N_MOTES, 3))
        fmt = GeomVertexFormat.getV3t2()
        vd = GeomVertexData("motes", fmt, Geom.UHStatic)
        vd.setNumRows(N_MOTES * 4)
        vw = GeomVertexWriter(vd, "vertex")
        tw = GeomVertexWriter(vd, "texcoord")
        tris = GeomTriangles(Geom.UHStatic)
        for i, s in enumerate(seeds):
            for cx, cy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                vw.addData3(float(s[0]), float(s[1]), float(s[2]))
                tw.addData2(cx, cy)
            k = i * 4
            tris.addVertices(k, k + 1, k + 2)
            tris.addVertices(k, k + 2, k + 3)
        geom = Geom(vd)
        geom.addPrimitive(tris)
        gn = GeomNode("motes")
        gn.addGeom(geom)
        gn.setBounds(OmniBoundingVolume())
        gn.setFinal(True)
        self.np = render.attachNewNode(gn)
        self.np.setShader(PShader.make(PShader.SL_GLSL, VERT, FRAG), 50)
        self.np.setAttrib(ColorBlendAttrib.make(ColorBlendAttrib.MAdd, ColorBlendAttrib.OOne,
                                                ColorBlendAttrib.OOne))
        self.np.setTransparency(TransparencyAttrib.MNone)
        self.np.setDepthWrite(False)
        self.np.setBin("fixed", 40)
        self.np.setTwoSided(True)
        self.np.setLightOff(1)

    def update(self, cam_pos, right, up, state, indoors=False):
        sun = state["sun_col"]
        amb = state["amb_sky"]
        lum = sun[0] + amb[0]
        night = min(1.0, max(0.0, (0.9 - lum) / 0.45))
        # dust in a barn by day is fine; fireflies inside a shut cowshed at night aren't
        if indoors and night > 0.5:
            self.np.hide()
            return
        self.np.show()
        self.np.setShaderInput("u_night", float(night))
        self.np.setShaderInput("u_day_light", float(min(1.0, max(0.0, sun[0] * 0.9))))
        self.np.setShaderInput("u_cam_right", PVec3(right[0], right[1], right[2]))
        self.np.setShaderInput("u_cam_up", PVec3(up[0], up[1], up[2]))
