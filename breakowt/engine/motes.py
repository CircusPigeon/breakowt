"""Floating motes around the camera (visual only): a little pollen low over the grass by day, fireflies after dark.
By day they only show against the light: pale specks all over the sky look like snow.

One draw call: a few hundred camera-facing quads in a single Geom. The vertex shader drifts each mote
through a box that wraps around the camera, so the field looks fixed in the world wherever you walk.
Seeds come from a private numpy generator, so this never touches the game's `random` state.
"""
from __future__ import annotations

import numpy as np
from panda3d.core import (ColorBlendAttrib, Geom, GeomNode, GeomTriangles, GeomVertexData, GeomVertexFormat,
                          GeomVertexWriter, OmniBoundingVolume, TransparencyAttrib, Vec3 as PVec3, Vec4 as PVec4)
from panda3d.core import Shader as PShader

N_MOTES = 320
MAX_ROOMS = 16      # roofed footprints the vertex shader keeps fireflies out of (set_rooms)
ROOM_PAD = 0.6      # a little past the walls, so none sits in a wall or a doorway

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
uniform vec3 u_sun;
uniform vec4 u_rooms[MAX_ROOMS];   // roofed footprints (x0, x1, z0, z1): no fireflies inside a building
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
    wp.y = mix(0.25, mix(1.9, 2.4, u_night), s.y) + wob.y * 0.4;
    float d = length(wp - u_cam);
    fade = (1.0 - smoothstep(BOX * 0.32, BOX * 0.5, length(rel.xz))) * smoothstep(0.5, 1.6, d);
    // a firefly right in front of your face is a big green blob, not a firefly: they keep a few metres off
    fade *= mix(1.0, smoothstep(1.8, 4.0, d), u_night);
    // only some of them are fireflies, or pollen
    fade *= step(seed, mix(0.5, 0.42, u_night));
    // pollen shines with the sun behind it, and hardly shows from the other side
    float against = max(dot((wp - u_cam) / max(d, 0.001), u_sun), 0.0);
    fade *= mix(0.06 + 0.94 * against * against * against, 1.0, u_night);
    // ...and only outdoors: none floating about inside the farmhouse, the cowshed or any other building,
    // whether you're in there or looking in through a door or a window (dust in a barn by day is fine)
    float inside = 0.0;
    for (int i = 0; i < MAX_ROOMS; i++) {
        vec4 r = u_rooms[i];
        inside = max(inside, step(r.x, wp.x) * step(wp.x, r.y) * step(r.z, wp.z) * step(wp.z, r.w));
    }
    fade *= 1.0 - inside * step(0.05, u_night);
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
    // day: gold pollen with the light behind it; night: green-gold fireflies that pulse on and off
    vec3 day = vec3(1.0, 0.8, 0.36) * 0.9 * u_day_light;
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
        vert = VERT.replace("#version 140\n", f"#version 140\n#define MAX_ROOMS {MAX_ROOMS}\n", 1)
        self.np.setShader(PShader.make(PShader.SL_GLSL, vert, FRAG), 50)
        self.rooms = []
        self.set_rooms([])
        self.np.setAttrib(ColorBlendAttrib.make(ColorBlendAttrib.MAdd, ColorBlendAttrib.OOne,
                                                ColorBlendAttrib.OOne))
        self.np.setTransparency(TransparencyAttrib.MNone)
        self.np.setDepthWrite(False)
        self.np.setBin("fixed", 40)
        self.np.setTwoSided(True)
        self.np.setLightOff(1)

    def set_rooms(self, rooms):
        """Roofed footprints (x0, x1, z0, z1), up to MAX_ROOMS. Set once, after the world is built."""
        from panda3d.core import PTA_LVecBase4f
        self.rooms = [tuple(r) for r in rooms][:MAX_ROOMS]
        arr = PTA_LVecBase4f()
        for i in range(MAX_ROOMS):
            if i < len(self.rooms):
                x0, x1, z0, z1 = self.rooms[i]
                arr.push_back(PVec4(x0 - ROOM_PAD, x1 + ROOM_PAD, z0 - ROOM_PAD, z1 + ROOM_PAD))
            else:
                arr.push_back(PVec4(1e6, -1e6, 1e6, -1e6))       # empty: contains nothing
        self.np.setShaderInput("u_rooms", arr)

    def update(self, cam_pos, right, up, state, indoors=False):
        sun = state["sun_col"]
        amb = state["amb_sky"]
        lum = sun[0] + amb[0]
        night = min(1.0, max(0.0, (0.9 - lum) / 0.45))
        # dust in a barn by day is fine; fireflies inside a shut cowshed at night aren't. Once the buildings are
        # known (set_rooms) the shader leaves out every firefly inside one, and those outside still show through
        # an open door; before that, hide them all whenever the camera is indoors at night
        if indoors and night > 0.5 and not self.rooms:
            self.np.hide()
            return
        self.np.show()
        self.np.setShaderInput("u_night", float(night))
        self.np.setShaderInput("u_sun", PVec3(*state["sun_vec"]))
        self.np.setShaderInput("u_day_light", float(min(1.0, max(0.0, sun[0] * 0.9))))
        self.np.setShaderInput("u_cam_right", PVec3(right[0], right[1], right[2]))
        self.np.setShaderInput("u_cam_up", PVec3(up[0], up[1], up[2]))
