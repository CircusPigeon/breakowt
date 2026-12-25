"""Custom lighting: one sun, hemispheric ambient, fog, a flashlight and 4 lamps.

Global uniforms live on the render root and are inherited by every entity
using FARM_SHADER. Time-of-day presets are blended by Environment.
"""
from __future__ import annotations

import math

from panda3d.core import (BitMask32, Camera, DepthWriteAttrib, FrameBufferProperties, LMatrix4f,
                          OrthographicLens, PTA_float, PTA_LMatrix4f, PTA_LVecBase2f, PTA_LVecBase3f,
                          PTA_LVecBase4f, RenderState, SamplerState, ShaderAttrib, Texture,
                          TransparencyAttrib, Vec2 as PVec2, Vec3 as PVec3, Vec4 as PVec4)
from panda3d.core import Shader as PShader
from ursina import Entity, Shader, Vec3, application, camera, color

VERT = """
#version 140
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform mat4 p3d_ModelMatrix;
in vec4 p3d_Vertex;
in vec3 p3d_Normal;
in vec2 p3d_MultiTexCoord0;
in vec4 p3d_Color;
uniform vec2 texture_scale;
uniform vec2 texture_offset;
uniform float u_sway;
uniform float u_time;
#ifdef SHADOWS
uniform mat4 u_shadow_vp;
#endif
out vec2 uv;
out vec3 wpos;
out vec3 wnorm;
out vec4 vcol;
out vec4 shadow_coord;
void main() {
    vec4 v = p3d_Vertex;
    if (u_sway > 0.0) {
        // wind: displacement grows with height above the ground
        float h = max(v.y, 0.0);
        float ph = u_time * 1.6 + v.x * 0.31 + v.z * 0.23;
        v.x += (sin(ph) + 0.35 * sin(ph * 2.7)) * u_sway * h;
        v.z += cos(ph * 0.83) * u_sway * h * 0.6;
    }
    gl_Position = p3d_ModelViewProjectionMatrix * v;
    uv = p3d_MultiTexCoord0 * texture_scale + texture_offset;
    wpos = (p3d_ModelMatrix * v).xyz;
    wnorm = mat3(p3d_ModelMatrix) * p3d_Normal;
    vcol = p3d_Color;
#ifdef SHADOWS
    // look the shadow up from a point nudged along the normal to avoid self-shadowing acne
    vec4 vs = v + vec4(normalize(p3d_Normal) * 0.05, 0.0);
    shadow_coord = u_shadow_vp * (p3d_ModelMatrix * vs);
#else
    shadow_coord = vec4(0.0);
#endif
}
"""

FRAG = """
#version 140
uniform sampler2D p3d_Texture0;
uniform vec4 p3d_ColorScale;
in vec2 uv;
in vec3 wpos;
in vec3 wnorm;
in vec4 vcol;
uniform vec3 u_sun_dir;
uniform vec3 u_sun_col;
uniform vec3 u_amb_sky;
uniform vec3 u_amb_ground;
uniform vec3 u_fog_col;
uniform vec2 u_fog;
uniform vec3 u_cam;
uniform vec3 u_flash_pos;
uniform vec3 u_flash_dir;
uniform vec4 u_flash;
uniform vec4 u_lamp_pos[6];
uniform vec4 u_lamp_col[6];
uniform float u_unlit;
uniform float u_emissive;
uniform float u_water;
uniform float u_time;
uniform vec3 u_sky_top;
uniform vec3 u_sky_hor;
uniform vec3 u_sun_disc;
uniform float u_shadows;
uniform float u_shadow_texel;
in vec4 shadow_coord;
out vec4 frag;
#ifdef GROUND
uniform sampler2D u_wear;       // where the grass is worn away (ground.py says what's in it)
uniform sampler2D u_dirt;
#endif

// Low graphics draws no shadow map, and without one the sun lit the inside of every building as if it had no roof:
// half the barn's walls in full sun next to the other half in shade, the bathroom floor glaring white. The world
// hands over each building's inside, up to the middle of its roof sheets (World.indoor_boxes); with no map, a point
// in one gets no direct sun. r = x0, x1, z0, z1 of the inside. q = floor, eave height, roof rise, roof kind (0 flat
// at the eave, 1 ridge along x, 2 ridge along z, 3 a lean-to rising toward x0). b = where a gambrel's slope breaks:
// the fraction of the way from the ridge to the wall, and the height there (0, 0 for a plain slope).
uniform vec4 u_rooms[8];
uniform vec4 u_room_q[8];
uniform vec4 u_room_b[8];
float indoor_sun() {
    for (int i = 0; i < 8; i++) {
        vec4 r = u_rooms[i];
        vec4 q = u_room_q[i];
        if (wpos.x > r.x && wpos.x < r.y && wpos.z > r.z && wpos.z < r.w && wpos.y > q.x) {
            float top = q.y;
            if (q.w > 2.5) {
                top += q.z * (r.y - wpos.x) / (r.y - r.x);
            } else if (q.w > 0.5) {
                // 0 at the ridge, 1 at the wall
                float d = q.w < 1.5 ? abs(wpos.z - (r.z + r.w) * 0.5) / ((r.w - r.z) * 0.5)
                                    : abs(wpos.x - (r.x + r.y) * 0.5) / ((r.y - r.x) * 0.5);
                vec4 b = u_room_b[i];
                if (b.x > 0.0)
                    top += d > b.x ? b.y * (1.0 - d) / (1.0 - b.x) : b.y + (q.z - b.y) * (b.x - d) / b.x;
                else
                    top += q.z * (1.0 - d);
            }
            if (wpos.y < top) return 0.0;
        }
    }
    return 1.0;
}

#ifdef SHADOWS
// The sun's depth map is an ordinary RGBA8 texture with depth packed into three bytes, compared by
// hand. (Panda's own shadow path hands the shader a sampler2DShadow inside the light struct, and
// some drivers, e.g. Adreno on Windows on ARM, crash compiling that.)
uniform sampler2D u_shadow_map;
float occluder(vec2 p) {
    return dot(texture(u_shadow_map, p).rgb, vec3(1.0, 1.0 / 255.0, 1.0 / 65025.0));
}
float sun_visibility(float out_sun) {
    if (u_shadows < 0.5) return out_sun;
    if (shadow_coord.w <= 0.0) return 1.0;
    vec3 sc = shadow_coord.xyz / shadow_coord.w;
    float edge = min(min(sc.x, 1.0 - sc.x), min(sc.y, 1.0 - sc.y));
    if (edge <= 0.0 || sc.z >= 1.0) return 1.0;
    float z = sc.z - 0.0008;
#ifdef MAKEOVER
    // smooth filter over a 4x4 block of shadow texels (tent weights), so shadow edges blend
    // instead of showing the map's square texels as a sawtooth on grazing walls and signs
    vec2 tp = sc.xy / u_shadow_texel - 0.5;
    vec2 b0 = floor(tp);
    vec2 f = tp - b0;
    float s = 0.0;
    for (int j = 0; j < 4; j++) {
        float wy = j == 0 ? 1.0 - f.y : (j == 3 ? f.y : 1.0);
        for (int i = 0; i < 4; i++) {
            float wx = i == 0 ? 1.0 - f.x : (i == 3 ? f.x : 1.0);
            vec2 uv = (b0 + vec2(float(i) - 0.5, float(j) - 0.5)) * u_shadow_texel;
            s += wx * wy * step(z, occluder(uv));
        }
    }
    s *= 1.0 / 9.0;
#else
    float o = u_shadow_texel * 0.75;
    float s = step(z, occluder(sc.xy + vec2(-o, -o)));
    s += step(z, occluder(sc.xy + vec2(o, -o)));
    s += step(z, occluder(sc.xy + vec2(-o, o)));
    s += step(z, occluder(sc.xy + vec2(o, o)));
    s *= 0.25;
#endif
    // fade out towards the edge of the shadowed area so there's no hard line
    return mix(1.0, s, smoothstep(0.0, 0.06, edge));
}
#else
float sun_visibility(float out_sun) { return out_sun; }
#endif

// value-noise lattice hash in exact integer arithmetic (a permutation polynomial mod 289, every step exact in
// fp32). The usual fract(sin(dot(p, k)) * 43758.5) blows a one-ulp difference in its input up into a different
// value, and a GPU compiler that folds dot(i + vec2(1, 0), k) into dot(i, k) + k.x rounds the two neighbouring
// cells' shared corner differently, so the noise jumps at every cell edge: a grid of seams across the grass.
float perm289(float x) { return mod((34.0 * x + 1.0) * x, 289.0); }
float hash2(vec2 p) { p = mod(p, 289.0); return perm289(perm289(p.x) + p.y) / 289.0; }
float vnoise2(vec2 p) {
    vec2 i = floor(p); vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash2(i), hash2(i + vec2(1, 0)), f.x), mix(hash2(i + vec2(0, 1)), hash2(i + vec2(1, 1)), f.x), f.y);
}

vec3 tonemap(vec3 c) {
    // gentle filmic shoulder so bright sun and lamps roll off instead of clipping
    c = max(c, vec3(0.0));
    vec3 t = c * (1.0 + c / 5.0) / (1.0 + c);
    t = mix(c, t, 0.55);
    float l = dot(t, vec3(0.299, 0.587, 0.114));
    return mix(vec3(l), t, 1.08);
}

#ifdef GROUND
// Grass, dirt and mud at a point, from the picture of the farm in u_wear. wet: how much of a puddle it is.
// It covers half the screen, so it only looks up what shows: no dirt under the grass, no grass on the dirt.
vec3 ground_colour(vec3 tint, float dist, out float wet) {
    vec2 p = wpos.xz;
    vec4 w = texture(u_wear, p / 200.0 + 0.5);
    float close = 1.0 - smoothstep(14.0, 55.0, dist);
    float n1 = vnoise2(p * 1.7);
    float rag = (n1 - 0.5) * 0.13;
    float worn = max(w.r, w.g);
    if (close > 0.0 && worn > 0.3 && worn < 0.7) rag += (vnoise2(p * 6.3 + 11.0) - 0.5) * 0.11 * close;
    float e = w.r - 0.5 + rag, m = w.g - 0.5 + rag;
    float soft = clamp(fwidth(w.r + w.g + (n1 - 0.5) * 0.13) * 0.8, 0.012, 0.2);
    // each texture twice, the second time turned and shifted, swapped about in patches: no repeating squares
    vec2 q = vec2(0.8 * p.x + 0.6 * p.y, 0.8 * p.y - 0.6 * p.x) + 3.7;
    vec2 px = dFdx(p), py = dFdy(p), qx = dFdx(q), qy = dFdy(q);
    float swap = smoothstep(0.42, 0.58, vnoise2(p * 0.31));
    vec3 c = vec3(0.0);
    wet = 0.0;
    if (max(e, m) < soft) {
        c = mix(textureGrad(p3d_Texture0, p * 0.36, px * 0.36, py * 0.36).rgb,
                textureGrad(p3d_Texture0, q * 0.31, qx * 0.31, qy * 0.31).rgb, swap) * tint;
        // it's poorest where it's nearly worn through (and lush or dry in big patches: that's in the tint)
        c = mix(c, c * vec3(1.2, 1.02, 0.76), smoothstep(0.16, 0.5, worn + rag) * 0.8);
    }
    if (max(e, m) > -soft) {
        vec3 dirt = mix(textureGrad(u_dirt, p * 0.27, px * 0.27, py * 0.27).rgb,
                        textureGrad(u_dirt, q * 0.23, qx * 0.23, qy * 0.23).rgb, swap);
        // packed pale in the middle; the wheels' two grooves, lit along one side; and the turf stands a little
        // higher than the dirt, and shades its edge
        vec2 sunny = (p + normalize(u_sun_dir.xz + vec2(0.001)) * 0.24) / 200.0 + 0.5;
        dirt *= 0.8 + 0.2 * smoothstep(0.0, 0.4, e) + 0.12 * n1;
        dirt *= 1.0 - 0.17 * w.b + 0.3 * (w.b - textureLod(u_wear, sunny, 0.0).b) * close;
        dirt *= mix(0.72, 1.0, smoothstep(0.0, 0.055, e));
        c = mix(c, dirt, smoothstep(-soft, soft, e));
        if (m > -soft) {
            // mud: the same dirt, wet through
            c = mix(c, dirt * vec3(0.52, 0.47, 0.43) * mix(1.25, 0.9, smoothstep(0.0, 0.3, m)), smoothstep(-soft, soft, m));
            if (m > 0.24)
                wet = smoothstep(0.24, 0.36, m) * smoothstep(0.7, 0.84, vnoise2(p * 0.42 + 3.0) + 0.2 * n1);
        }
    }
    return c;
}
#endif

void main() {
    // no alpha test here: every world texture is opaque, and a discard anywhere in a shader turns off
    // early depth rejection for everything drawn with it (costly on tile-based mobile GPUs)
#ifdef GROUND
    float wet;
    vec4 base = vec4(ground_colour(p3d_ColorScale.rgb * vcol.rgb, length(wpos - u_cam), wet), 1.0);
#else
    vec4 base = texture(p3d_Texture0, uv) * p3d_ColorScale * vcol;
#endif
    vec3 n = normalize(wnorm);
    if (!gl_FrontFacing) n = -n;
    vec3 V = normalize(u_cam - wpos);
    if (u_water > 0.0) {
        // ripples: perturb the normal with two drifting layers of noise
        vec2 q = wpos.xz * 0.9;
        float e = 0.15;
        float h0 = vnoise2(q + vec2(u_time * 0.35, u_time * 0.2)) + 0.5 * vnoise2(q * 2.3 - vec2(u_time * 0.5, 0.0));
        float hx = vnoise2(q + vec2(e, 0) + vec2(u_time * 0.35, u_time * 0.2)) + 0.5 * vnoise2((q + vec2(e, 0)) * 2.3 - vec2(u_time * 0.5, 0.0));
        float hz = vnoise2(q + vec2(0, e) + vec2(u_time * 0.35, u_time * 0.2)) + 0.5 * vnoise2((q + vec2(0, e)) * 2.3 - vec2(u_time * 0.5, 0.0));
        n = normalize(vec3(-(hx - h0) / e * 0.08, 1.0, -(hz - h0) / e * 0.08));
    }
    float lit_k = 1.0 - u_unlit;
#ifdef MAKEOVER
    // ground detail: large soft patches plus fine speckle on upward faces, so fields and floors
    // don't read as one flat colour (world-space, so it costs no texture memory)
    if (u_water <= 0.0) {
        float up = smoothstep(0.55, 0.9, n.y) * lit_k;
#ifdef GROUND
        base.rgb *= mix(1.0, 0.82 + 0.34 * vnoise2(wpos.xz * 0.15), up);
#else
        float patchy = vnoise2(wpos.xz * 0.11) * 0.65 + vnoise2(wpos.xz * 0.37) * 0.35;
        float speck = vnoise2(wpos.xz * 3.1);
        base.rgb *= mix(1.0, 0.8 + 0.34 * patchy + 0.1 * (speck - 0.5), up);
#endif
    }
    float ndl_raw = dot(n, u_sun_dir);
    // wrapped diffuse: a softer terminator, the painterly look
    float ndl = max((ndl_raw + 0.3) / 1.3, 0.0);
    ndl = mix(max(ndl_raw, 0.0), ndl, lit_k);
#else
    float ndl = max(dot(n, u_sun_dir), 0.0);
#endif
    float hemi = n.y * 0.5 + 0.5;
    float out_sun = indoor_sun();
    float vis = ndl > 0.0 ? sun_visibility(out_sun) : 1.0;
    // indoors the light from below comes off a floor, not a field: the ground ambient's brightness without its
    // green, so ceilings and undersides inside aren't olive
    float inside = 1.0 - out_sun;
    vec3 amb_ground = mix(u_amb_ground, vec3(dot(u_amb_ground, vec3(0.3333))) * vec3(1.04, 1.0, 0.93), inside);
#ifdef MAKEOVER
    // warm sun, cool shade: shadows pick up the sky's blue, lit faces a little extra warmth
    vec3 sunc = u_sun_col * vec3(1.05, 1.0, 0.93);
    vec3 shade = mix(amb_ground * vec3(1.05, 1.0, 0.92), u_amb_sky * vec3(0.92, 1.0, 1.12), hemi);
    vec3 light = shade + sunc * ndl * vis;
    // bounce light from the ground onto the undersides of things
    light += amb_ground * mix(vec3(0.35, 0.4, 0.2), vec3(0.32, 0.31, 0.28), inside) * clamp(-n.y, 0.0, 1.0) * lit_k;
#else
    vec3 light = mix(amb_ground, u_amb_sky, hemi) + u_sun_col * ndl * vis;
#endif
    // contact shadow where upright surfaces meet the ground
    float ao = mix(0.62, 1.0, smoothstep(0.0, 0.85, wpos.y));
#ifdef MAKEOVER
    ao = mix(0.48, 1.0, smoothstep(0.0, 1.1, wpos.y));
#endif
    light *= mix(1.0, ao, (1.0 - abs(n.y)) * (1.0 - u_unlit));
    if (u_flash.w > 0.0) {
        vec3 fl = wpos - u_flash_pos;
        float fd = length(fl);
        if (fd < u_flash.z) {
            vec3 fdir = fl / max(fd, 0.001);
            float c = dot(fdir, u_flash_dir);
            float spot = smoothstep(u_flash.x, u_flash.y, c);
            float att = 1.0 - fd / u_flash.z;
            light += vec3(1.0, 0.93, 0.75) * spot * att * u_flash.w * max(dot(n, -fdir), 0.25);
        }
    }
    for (int i = 0; i < 6; i++) {
        float r = u_lamp_pos[i].w;
        if (r > 0.0) {
            vec3 lv = u_lamp_pos[i].xyz - wpos;
            float d = length(lv);
            if (d < r) {
                float att = 1.0 - d / r;
                att *= att;
                light += u_lamp_col[i].rgb * u_lamp_col[i].a * att * (0.35 + 0.65 * max(dot(n, lv / max(d, 0.001)), 0.0));
            }
        }
    }
    vec3 lit = base.rgb * light;
#ifdef MAKEOVER
    {
        // rim light: a sky-coloured edge that lifts characters and props off the background
        float fres = pow(1.0 - max(dot(n, V), 0.0), 4.0);
        vec3 rimc = mix(u_sky_hor, u_sun_col, 0.45) * (0.16 + 0.3 * vis * max(dot(-V, u_sun_dir) + 0.2, 0.0));
        lit += rimc * fres * lit_k * (0.4 + 0.6 * base.rgb);
        // a soft sheen where the sun catches a surface
        vec3 H = normalize(u_sun_dir + V);
        float spec = pow(max(dot(n, H), 0.0), 16.0) * max(ndl_raw, 0.0) * vis;
        lit += sunc * spec * 0.045 * lit_k;
    }
#endif
    vec3 col = mix(lit, base.rgb, u_unlit) + base.rgb * u_emissive;
    if (u_water > 0.0) {
        // sky reflection at grazing angles plus a sun glint
        float fres = pow(1.0 - max(dot(n, V), 0.0), 4.0);
        vec3 R = reflect(-V, n);
        vec3 sky = mix(u_sky_hor, u_sky_top, clamp(R.y * 1.6, 0.0, 1.0));
        col = mix(col, sky, 0.18 + 0.6 * fres);
        float spec = pow(max(dot(R, u_sun_dir), 0.0), 180.0);
        col += u_sun_disc * spec * 2.2 * u_water * sun_visibility(out_sun);
    }
#ifdef GROUND
    if (wet > 0.0) {
        // puddles: a bit of sky lying about
        float fr = pow(1.0 - max(V.y, 0.0), 3.0);
        vec3 up = mix(u_sky_hor, u_sky_top, clamp(V.y * 1.6, 0.0, 1.0));
        col = mix(col * (1.0 - 0.25 * wet), up * mix(0.6, 1.0, vis), wet * (0.1 + 0.5 * fr));
    }
#endif
    col = tonemap(col);
    float dist = length(wpos - u_cam);
    float f = clamp((dist - u_fog.x) / max(u_fog.y - u_fog.x, 0.01), 0.0, 1.0);
#ifdef MAKEOVER
    // aerial perspective: distant things fade toward the horizon colour, glowing where the sun is
    vec3 fogc = mix(u_fog_col, u_sky_hor, 0.35);
    fogc += u_sun_disc * pow(max(dot(-V, u_sun_dir), 0.0), 6.0) * 0.35;
    float fd = f * f * (3.0 - 2.0 * f);
    fd = max(fd, clamp((dist - 25.0) / 400.0, 0.0, 0.22));
    col = mix(col, fogc, fd);
#else
    col = mix(col, u_fog_col, f * f * (3.0 - 2.0 * f));
#endif
    frag = vec4(col, base.a);
}
"""

def makeover_on():
    """The visual makeover (lighting, sky, particles, grade). BREAKOWT_CLASSIC=1 shows the original look."""
    import os
    return os.environ.get("BREAKOWT_CLASSIC", "0") != "1"


def _with_makeover(src):
    return src.replace("#version 140\n", "#version 140\n#define MAKEOVER 1\n", 1) if makeover_on() else src


def _variant(src, shadows):
    """The shader source with or without the shadow-map code (a #define after the #version line)."""
    src = _with_makeover(src)
    return src.replace("#version 140\n", "#version 140\n#define SHADOWS 1\n", 1) if shadows else src


def _ground(src):
    return src.replace("#version 140\n", "#version 140\n#define GROUND 1\n", 1)


FARM_SHADER = Shader(name="farm_shader", language=Shader.GLSL, vertex=_variant(VERT, True),
                     fragment=_variant(FRAG, True),
                     default_input={"texture_scale": (1, 1), "texture_offset": (0, 0),
                                    "u_unlit": 0.0, "u_emissive": 0.0, "u_sway": 0.0, "u_water": 0.0})

# the farm's ground: the same lighting, with its colours painted from a picture (ground.py, World.build_ground)
GROUND_SHADER = Shader(name="ground_shader", language=Shader.GLSL, vertex=_variant(VERT, True),
                       fragment=_ground(_variant(FRAG, True)),
                       default_input={"texture_scale": (1, 1), "texture_offset": (0, 0),
                                      "u_unlit": 0.0, "u_emissive": 0.0, "u_sway": 0.0, "u_water": 0.0})

SHADOWS_SUPPORTED = True


def set_shadow_support(ok):
    """Call before any entity uses FARM_SHADER. Without support the shadow-free variant is used."""
    global SHADOWS_SUPPORTED
    SHADOWS_SUPPORTED = bool(ok)
    FARM_SHADER.vertex, FARM_SHADER.fragment = _variant(VERT, ok), _variant(FRAG, ok)
    FARM_SHADER.compiled = False
    GROUND_SHADER.vertex, GROUND_SHADER.fragment = _variant(VERT, ok), _ground(_variant(FRAG, ok))
    GROUND_SHADER.compiled = False


DEPTH_VERT = """
#version 140
uniform mat4 p3d_ModelViewProjectionMatrix;
in vec4 p3d_Vertex;
in vec2 p3d_MultiTexCoord0;
in vec4 p3d_Color;
uniform float u_sway;
uniform float u_time;
uniform vec2 texture_scale;
uniform vec2 texture_offset;
out vec2 uv;
out float valpha;
void main() {
    vec4 v = p3d_Vertex;
    if (u_sway > 0.0) {
        float h = max(v.y, 0.0);
        float ph = u_time * 1.6 + v.x * 0.31 + v.z * 0.23;
        v.x += (sin(ph) + 0.35 * sin(ph * 2.7)) * u_sway * h;
        v.z += cos(ph * 0.83) * u_sway * h * 0.6;
    }
    gl_Position = p3d_ModelViewProjectionMatrix * v;
    uv = p3d_MultiTexCoord0 * texture_scale + texture_offset;
    valpha = p3d_Color.a;
}
"""

DEPTH_DEFAULTS = {"u_sway": 0.0, "texture_scale": (1, 1), "texture_offset": (0, 0)}

DEPTH_FRAG = """
#version 140
uniform sampler2D p3d_Texture0;
uniform vec4 p3d_ColorScale;
in vec2 uv;
in float valpha;
out vec4 frag;
void main() {
    if (texture(p3d_Texture0, uv).a * p3d_ColorScale.a * valpha < 0.5) discard;
    // depth in [0, 1) packed into three bytes (see occluder() in the main shader)
    vec3 enc = fract(gl_FragCoord.z * vec3(1.0, 255.0, 65025.0));
    enc.xy -= enc.yz / 255.0;
    frag = vec4(enc, 1.0);
}
"""

SKY_VERT = """
#version 140
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform mat4 p3d_ModelMatrix;
in vec4 p3d_Vertex;
out vec3 wpos;
void main() {
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
    wpos = (p3d_ModelMatrix * p3d_Vertex).xyz;
}
"""

SKY_FRAG = """
#version 140
in vec3 wpos;
uniform vec3 u_cam;
uniform vec3 u_sun_dir;
uniform vec3 u_sky_top;
uniform vec3 u_sky_hor;
uniform vec3 u_sky_ground;
uniform vec3 u_sun_disc;
uniform float u_stars;
uniform float u_clouds;
uniform float u_time;
uniform float u_moon;
out vec4 frag;
// value-noise lattice hash in exact integer arithmetic (a permutation polynomial mod 289, every step exact in
// fp32). The usual fract(sin(dot(p, k)) * 43758.5) blows a one-ulp difference in its input up into a different
// value, and a GPU compiler that folds dot(i + vec2(1, 0), k) into dot(i, k) + k.x rounds the two neighbouring
// cells' shared corner differently, so the noise jumps at every cell edge: a grid of seams across the grass.
float perm289(float x) { return mod((34.0 * x + 1.0) * x, 289.0); }
float hash(vec2 p) { p = mod(p, 289.0); return perm289(perm289(p.x) + p.y) / 289.0; }
float vnoise(vec2 p) {
    vec2 i = floor(p); vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}
// three unrelated numbers in 0..1 from three whole ones (pcg3d; integers, so the same on every GPU)
vec3 rand3(uvec3 v) {
    v = v * 1664525u + 1013904223u;
    v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
    v ^= v >> 16u;
    v.x += v.y * v.z; v.y += v.z * v.x; v.z += v.x * v.y;
    return vec3(v) * (1.0 / 4294967296.0);
}
const vec3 BAND = vec3(0.48, 0.36, -0.80);     // the pole of the milky way's circle
// One layer of stars. The sky's cut into cells (the six faces of a cube, n x n each) only so that a pixel knows which
// star to look for: each cell has at most one, anywhere in it, with its own brightness, size, tint and twinkle. It's
// drawn round, by the angle from it. (They used to be whole lattice cells lit up: square, in rows and columns.)
vec3 star_layer(vec3 d, float n, float density, float bright, float px, uint salt) {
    vec3 a = abs(d);
    float top = max(a.x, max(a.y, a.z));
    int ax = a.y >= top ? 1 : (a.x >= top ? 0 : 2);
    float sgn = (ax == 1 ? d.y : (ax == 0 ? d.x : d.z)) < 0.0 ? -1.0 : 1.0;
    vec2 uv = (ax == 1 ? d.xz : (ax == 0 ? d.zy : d.xy)) / top;
    vec2 cell = clamp(floor((atan(uv) * 1.27323954 * 0.5 + 0.5) * n), 0.0, n - 1.0);     // (atan: even-sized cells)
    uint face = uint(ax * 2) + (sgn > 0.0 ? 1u : 0u) + salt;
    vec3 r = rand3(uvec3(uvec2(cell), face));
    vec3 q = rand3(uvec3(uvec2(cell) + 512u, face));
    vec2 sv = tan(((cell + 0.1 + 0.8 * r.xy) / n * 2.0 - 1.0) * 0.78539816);
    vec3 s = ax == 1 ? vec3(sv.x, sgn, sv.y) : (ax == 0 ? vec3(sgn, sv.y, sv.x) : vec3(sv.x, sv.y, sgn));
    s = normalize(s);
    // thicker along the milky way and in loose patches, thin between them
    float b = dot(s, BAND);
    float patchy = vnoise(s.xz * 4.0 + s.y * 3.0 + 17.0);
    if (r.z > density * (0.35 + 1.0 * patchy + 1.3 * exp(-b * b * 14.0))) return vec3(0.0);
    float mag = bright * (0.26 + 0.74 * q.x * q.x * q.x);                  // a few bright ones, a great many faint
    float size = 0.00095 + 0.0014 * mag;
    float w = max(size, px * 0.75);                                        // never thinner than the screen can show
    vec3 off = d - s;
    float spot = exp(-dot(off, off) / (w * w)) * min(1.0, (size * size) / (w * w) * 1.6);
    float tw = 1.0 - (0.12 + 0.3 * q.z) * (0.5 + 0.5 * sin(u_time * (1.1 + 2.6 * q.y) + q.z * 40.0));
    vec3 tint = mix(vec3(1.0, 0.86, 0.70), vec3(0.76, 0.87, 1.0), smoothstep(0.1, 0.75, q.y));
    return tint * (mag * spot * tw * 1.9);
}
void main() {
    vec3 d = normalize(wpos - u_cam);
    float px = max(length(dFdx(d)), length(dFdy(d)));       // how wide a pixel is, as an angle
    float h = d.y;
    vec3 col = mix(u_sky_hor, u_sky_top, pow(clamp(h, 0.0, 1.0), 0.55));
    float sd = max(dot(d, u_sun_dir), 0.0);
#ifdef MAKEOVER
    // deeper zenith, a bright haze band on the horizon, and a broad glow around the sun
    col = mix(u_sky_hor * 1.08 + vec3(0.03), u_sky_top * 0.92, pow(clamp(h, 0.0, 1.0), 0.42));
    col += u_sky_hor * 0.18 * exp(-abs(h) * 14.0);
    // (what there's room for, on top of the sky that's there: it added up to plain white across a third of the sky)
    vec3 room = clamp(1.0 - 0.85 * col, 0.12, 1.0);
    col += u_sun_disc * (pow(sd, 4.0) * 0.18 + pow(sd, 24.0) * 0.25) * (1.0 - u_moon * 0.7) * room;
#endif
    col = mix(col, u_sky_ground, clamp(-h * 5.0, 0.0, 1.0));
    float disc = u_moon > 0.5 ? smoothstep(0.9993, 0.9996, sd) : smoothstep(0.9990, 0.9994, sd);
#ifdef MAKEOVER
    col += u_sun_disc * (disc * 2.5 + (pow(sd, 10.0) * 0.3 + pow(sd, 90.0) * 0.4) * clamp(1.0 - 0.7 * col, 0.12, 1.0));
#else
    col += u_sun_disc * (disc * 2.5 + pow(sd, 10.0) * 0.3 + pow(sd, 90.0) * 0.4);
#endif
    if (u_stars > 0.0 && h > 0.0) {
        // the faint ones and the bright ones, each layer's cells turned away from the other's (and from upright)
        const mat3 T1 = mat3(0.7902, 0.3714, -0.4876, -0.2065, 0.9117, 0.3553, 0.5767, -0.1802, 0.7969);
        const mat3 T2 = mat3(0.3612, -0.5729, 0.7358, 0.9311, 0.2577, -0.2584, -0.0416, 0.7781, 0.6260);
        vec3 st = star_layer(normalize(T1 * d), 62.0, 0.42, 0.55, px, 0u)
                + star_layer(normalize(T2 * d), 21.0, 0.34, 1.15, px, 8u);
        float b = dot(normalize(T1 * d), BAND);             // the milky way itself: hardly there
        float glow = exp(-b * b * 22.0) * (0.35 + 0.65 * vnoise(d.xz * 5.0 + d.y * 4.0)) * 0.035;
        float moonlit = 1.0 - u_moon * smoothstep(0.985, 0.9990, sd);      // none through the moon or its glare
        col += (st + vec3(0.75, 0.85, 1.0) * glow) * u_stars * moonlit * clamp(h * 5.0, 0.0, 1.0);
    }
    if (u_clouds > 0.0 && h > 0.0) {
        vec2 cp = d.xz / (h + 0.12) * 1.6 + vec2(u_time * 0.012, u_time * 0.004);
        float c = vnoise(cp) * 0.55 + vnoise(cp * 2.1) * 0.3 + vnoise(cp * 4.3) * 0.15;
        c = smoothstep(1.0 - u_clouds, 1.05 - u_clouds * 0.6, c) * clamp(h * 6.0, 0.0, 1.0);
        vec3 ccol = mix(u_sky_hor * 1.05 + vec3(0.08), u_sun_disc * 0.25 + u_sky_top * 0.6, 0.35);
#ifdef MAKEOVER
        // puffier clouds: bright sunlit tops, shaded bellies, a silver lining toward the sun
        float c2 = vnoise(cp * 2.1 + vec2(0.07, 0.11)) * 0.6 + vnoise(cp * 4.3 + vec2(0.05)) * 0.4;
        float lit_c = clamp(0.55 + (c2 - 0.45) * 1.4, 0.0, 1.0);
        float hl = dot(u_sky_hor, vec3(0.3, 0.5, 0.2));
        vec3 belly = mix(u_sky_top, vec3(hl), 0.45) * 0.82;
        vec3 ctop = mix(u_sky_hor, vec3(hl * 1.2), 0.55) + u_sun_disc * 0.08;
        ccol = mix(belly, ctop, lit_c) + u_sun_disc * pow(sd, 12.0) * 0.12;
        c = smoothstep(0.0, 1.0, c);
#endif
        col = mix(col, ccol, c * 0.85);
    }
    frag = vec4(col, 1.0);
}
"""

SKY_SHADER = Shader(name="sky_shader", language=Shader.GLSL, vertex=SKY_VERT, fragment=_with_makeover(SKY_FRAG))


def _v(c):
    return PVec3(float(c[0]), float(c[1]), float(c[2]))


def sun_vector(elev_deg, azim_deg):
    e, a = math.radians(elev_deg), math.radians(azim_deg)
    return (math.cos(e) * math.sin(a), math.sin(e), math.cos(e) * math.cos(a))


def hexc(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


PRESETS = {
    "dawn": dict(sky_top=hexc("3b5a8f"), sky_hor=hexc("f2a36b"), sky_ground=hexc("5a4a45"),
                 sun=(6, 80), sun_col=(1.0, 0.62, 0.38), sun_disc=(1.0, 0.7, 0.45),
                 amb_sky=(0.42, 0.42, 0.55), amb_ground=(0.28, 0.24, 0.24), fog=hexc("d9a07c"),
                 fog_near=40, fog_far=230, stars=0.15, clouds=0.35, moon=0),
    "morning": dict(sky_top=hexc("4f8fd6"), sky_hor=hexc("cfe3f2"), sky_ground=hexc("7a8a70"),
                    sun=(28, 110), sun_col=(1.0, 0.93, 0.78), sun_disc=(1.0, 0.95, 0.8),
                    amb_sky=(0.50, 0.55, 0.65), amb_ground=(0.33, 0.32, 0.26), fog=hexc("c8dcea"),
                    fog_near=60, fog_far=280, stars=0.0, clouds=0.38, moon=0),
    "noon": dict(sky_top=hexc("3f86d8"), sky_hor=hexc("bcd9f0"), sky_ground=hexc("7a8a70"),
                 sun=(60, 170), sun_col=(1.0, 0.97, 0.9), sun_disc=(1.0, 1.0, 0.9),
                 amb_sky=(0.52, 0.56, 0.64), amb_ground=(0.34, 0.33, 0.27), fog=hexc("bcd6ea"),
                 fog_near=70, fog_far=300, stars=0.0, clouds=0.42, moon=0),
    "overcast": dict(sky_top=hexc("8a929c"), sky_hor=hexc("b9bec4"), sky_ground=hexc("6a6e68"),
                     sun=(45, 150), sun_col=(0.45, 0.46, 0.48), sun_disc=(0.25, 0.25, 0.25),
                     amb_sky=(0.62, 0.64, 0.68), amb_ground=(0.40, 0.40, 0.38), fog=hexc("aeb3b8"),
                     fog_near=30, fog_far=190, stars=0.0, clouds=0.9, moon=0),
    "rain": dict(sky_top=hexc("5d646e"), sky_hor=hexc("858b92"), sky_ground=hexc("4d524e"),
                 sun=(40, 150), sun_col=(0.3, 0.31, 0.34), sun_disc=(0.1, 0.1, 0.1),
                 amb_sky=(0.48, 0.5, 0.55), amb_ground=(0.30, 0.31, 0.30), fog=hexc("7d838a"),
                 fog_near=15, fog_far=140, stars=0.0, clouds=1.0, moon=0),
    "sunset": dict(sky_top=hexc("35477e"), sky_hor=hexc("f08a4b"), sky_ground=hexc("4a3a38"),
                   sun=(7, 250), sun_col=(1.0, 0.55, 0.3), sun_disc=(1.0, 0.6, 0.35),
                   amb_sky=(0.42, 0.38, 0.5), amb_ground=(0.30, 0.22, 0.2), fog=hexc("d98a64"),
                   fog_near=45, fog_far=240, stars=0.1, clouds=0.4, moon=0),
    "dusk": dict(sky_top=hexc("1e2748"), sky_hor=hexc("7a4a6a"), sky_ground=hexc("2a2430"),
                 sun=(-2, 260), sun_col=(0.35, 0.25, 0.3), sun_disc=(0.6, 0.3, 0.3),
                 amb_sky=(0.26, 0.26, 0.38), amb_ground=(0.14, 0.12, 0.16), fog=hexc("4a3a55"),
                 fog_near=30, fog_far=190, stars=0.5, clouds=0.3, moon=0),
    "night": dict(sky_top=hexc("070b1a"), sky_hor=hexc("1c2744"), sky_ground=hexc("0b0d14"),
                  sun=(35, 210), sun_col=(0.20, 0.24, 0.36), sun_disc=(0.85, 0.88, 1.0),
                  amb_sky=(0.13, 0.15, 0.25), amb_ground=(0.06, 0.06, 0.09), fog=hexc("111829"),
                  fog_near=20, fog_far=150, stars=1.0, clouds=0.2, moon=1),
    "predawn": dict(sky_top=hexc("0c1430"), sky_hor=hexc("3a3f6a"), sky_ground=hexc("12131c"),
                    sun=(25, 240), sun_col=(0.22, 0.25, 0.38), sun_disc=(0.8, 0.85, 1.0),
                    amb_sky=(0.17, 0.19, 0.30), amb_ground=(0.08, 0.08, 0.12), fog=hexc("1d2440"),
                    fog_near=25, fog_far=160, stars=0.8, clouds=0.25, moon=1),
    "sunrise": dict(sky_top=hexc("5a7fc0"), sky_hor=hexc("ffb37a"), sky_ground=hexc("6a5a50"),
                    sun=(9, 75), sun_col=(1.0, 0.72, 0.45), sun_disc=(1.0, 0.8, 0.5),
                    amb_sky=(0.50, 0.48, 0.58), amb_ground=(0.32, 0.27, 0.26), fog=hexc("f0b88c"),
                    fog_near=50, fog_far=320, stars=0.0, clouds=0.35, moon=0),
    "interior": dict(sky_top=hexc("4f8fd6"), sky_hor=hexc("cfe3f2"), sky_ground=hexc("7a8a70"),
                     sun=(28, 110), sun_col=(0.6, 0.55, 0.45), sun_disc=(1.0, 0.95, 0.8),
                     amb_sky=(0.5, 0.48, 0.45), amb_ground=(0.3, 0.28, 0.25), fog=hexc("c8dcea"),
                     fog_near=60, fog_far=280, stars=0.0, clouds=0.38, moon=0),
}

_KEYS_VEC = ["sky_top", "sky_hor", "sky_ground", "sun_col", "sun_disc", "amb_sky", "amb_ground", "fog"]
_KEYS_F = ["fog_near", "fog_far", "stars", "clouds", "moon"]


def _lerp(a, b, t):
    return a + (b - a) * t


SHADOW_MASK = BitMask32.bit(1)
SHADOW_SIZE = 2048
SHADOW_FILM = 110.0
LAMP_FADE = 4.0     # metres over which the 6th-nearest lamp fades out before the 7th takes its place


def no_shadow(np):
    """Keep a node out of the sun's shadow pass (glass, wire mesh, decals, text)."""
    np.hide(SHADOW_MASK)


class LiveInputs:
    """Scene-wide shader inputs that change every frame, set on a node once, as one-element arrays (PTAs) whose
    contents are overwritten in place.

    A set_shader_input() on render makes a new render state for the whole scene. Doing ~25 of them every frame
    (sun, sky, fog, camera, time, lamps...) meant Panda composed every node's state afresh each frame, then threw
    the ~300 old states away again (RenderState.garbageCollect alone was 1.5 ms a frame). Writing into an array the
    state already points at changes what the shader reads, but not the state, so all of that is skipped."""

    _KINDS = {"f": (PTA_float, float), "v2": (PTA_LVecBase2f, PVec2), "v3": (PTA_LVecBase3f, PVec3),
              "v4": (PTA_LVecBase4f, PVec4), "m4": (PTA_LMatrix4f, LMatrix4f)}

    def __init__(self, np):
        self.np = np
        self.arrays = {}

    def add(self, name, kind, value, n=1):
        pta_type, _ = self._KINDS[kind]
        a = pta_type.emptyArray(n)
        self.arrays[name] = a
        self.set(name, value)
        self.np.set_shader_input(name, a)
        return a

    def set(self, name, value, i=0):
        self.arrays[name].setElement(i, value)


class Environment:
    """Owns global lighting uniforms, the sky dome, the sun's shadow map and time-of-day blending."""

    def __init__(self, shadows=True):
        self.render = application.base.render
        # the main camera must not use the shadow bit, or hiding things from the sun would hide them from us
        application.base.cam.node().setCameraMask(BitMask32.bit(0))
        self.sun_np = None
        self.sun_buf = None
        self.sun_lens = None
        self.sun_dr = None
        self.shadow_size = SHADOW_SIZE
        self.shadow_every = 1       # redraw the shadow map every Nth frame
        self._shadow_n = 0
        self.indoors_at = None      # (x, y, z) -> under a roof? The game sets it once the world is built
        self.shadows = False
        # the sampler and matrix need something bound even while shadows are off
        self._blank = Texture("no_shadow")
        self._blank.setup2dTexture(1, 1, Texture.T_unsigned_byte, Texture.F_rgba8)
        self._blank.setRamImage(b"\xff\xff\xff\xff")
        self.render.set_shader_input("u_shadow_map", self._blank)
        # what the shadow pass wants from whatever it draws, for anything that hasn't got its own. (The farm's shader brings
        # these with it. The fireflies' didn't, and one missing input's a crash: on every computer that can draw shadows,
        # as soon as it was dark enough for fireflies.)
        for k, v in DEPTH_DEFAULTS.items():
            self.render.set_shader_input(k, v)
        # the inputs that change every frame (see LiveInputs); the rest change only with a setting
        live = self.live = LiveInputs(self.render)
        live.add("u_shadow_vp", "m4", LMatrix4f.identMat())
        for k in ("u_sun_dir", "u_sun_col", "u_amb_sky", "u_amb_ground", "u_fog_col", "u_cam", "u_sky_top",
                  "u_sky_hor", "u_sky_ground", "u_sun_disc", "u_flash_pos", "u_flash_dir"):
            live.add(k, "v3", PVec3(0, 0, 0))
        live.add("u_fog", "v2", PVec2(60, 280))
        for k in ("u_stars", "u_clouds", "u_moon", "u_time"):
            live.add(k, "f", 0.0)
        live.add("u_flash", "v4", PVec4(0.9, 0.95, 1.0, 0.0))
        live.add("u_lamp_pos", "v4", PVec4(0, 0, 0, 0), n=6)
        live.add("u_lamp_col", "v4", PVec4(0, 0, 0, 0), n=6)
        for i in range(6):
            live.set("u_lamp_pos", PVec4(0, 0, 0, 0), i)
            live.set("u_lamp_col", PVec4(0, 0, 0, 0), i)
        self.set_indoor_boxes([])
        self.state = dict(PRESETS["morning"])
        self.state["sun_vec"] = sun_vector(*self.state["sun"])
        self._from = None
        self._to = None
        self._t = 1.0
        self._dur = 1.0
        self.time = 0.0
        self.flash = None  # (pos, dir, cos_outer, cos_inner, range, intensity)
        self.lamps: dict[str, tuple] = {}
        self.brightness = 1.0
        self.sky = Entity(model="sphere", scale=900, double_sided=True, shader=SKY_SHADER,
                          eternal=False)
        self.sky.setBin("background", 0)
        self.sky.setDepthWrite(False)
        self.sky.setDepthTest(False)
        no_shadow(self.sky)
        self.motes = None
        if makeover_on():
            from .motes import Motes
            self.motes = Motes(self.render)
            no_shadow(self.motes.np)
        self.set_shadows(shadows)
        self._apply()

    def set_indoor_boxes(self, rooms):
        """Up to 8 building insides, each (x0, x1, z0, z1, floor, eave, rise, kind, break_d, break_h): the sun
        doesn't reach them when there's no shadow map, and their light from below is a floor's, not a field's (see
        indoor_sun in the fragment shader)."""
        r, q, bk = PTA_LVecBase4f(), PTA_LVecBase4f(), PTA_LVecBase4f()
        for i in range(8):
            b = tuple(rooms[i]) if i < len(rooms) else (0,) * 10
            b = b + (0,) * (10 - len(b))
            r.push_back(PVec4(*b[:4]))
            q.push_back(PVec4(*b[4:8]))
            bk.push_back(PVec4(b[8], b[9], 0, 0))
        self.render.set_shader_input("u_rooms", r)
        self.render.set_shader_input("u_room_q", q)
        self.render.set_shader_input("u_room_b", bk)

    def set_shadows(self, on, size=None, every=None):
        """Sun shadows on/off; size is the map's resolution, every how often (in frames) it's redrawn."""
        on = bool(on) and SHADOWS_SUPPORTED
        size = int(size or self.shadow_size)
        if every:
            self.shadow_every = max(1, int(every))
        if self.sun_buf is not None and (not on or size != self.shadow_size):
            self._drop_shadow_map()
        self.shadow_size = size
        if on and self.sun_buf is None:
            on = self._make_shadow_map(size)
        self.shadows = on
        r = self.render
        r.set_shader_input("u_shadows", 1.0 if on else 0.0)
        r.set_shader_input("u_shadow_texel", 1.0 / size)
        if not on:
            r.set_shader_input("u_shadow_map", self._blank)
        self._shadow_n = 0

    def _make_shadow_map(self, size):
        """An offscreen buffer the sun's orthographic camera draws packed depth into (see DEPTH_FRAG)."""
        base = application.base
        try:
            tex = Texture("sun_depth")
            tex.setMinfilter(SamplerState.FT_nearest)
            tex.setMagfilter(SamplerState.FT_nearest)
            tex.setWrapU(SamplerState.WM_clamp)
            tex.setWrapV(SamplerState.WM_clamp)
            fbp = FrameBufferProperties()
            fbp.setRgbColor(True)
            fbp.setRgbaBits(8, 8, 8, 8)
            fbp.setDepthBits(24)
            buf = base.win.makeTextureBuffer("sun_shadow", size, size, tex, False, fbp)
            if buf is None:
                raise RuntimeError("the driver refused the shadow buffer")
            buf.setSort(-3000)                    # before the scene (and its post buffer)
            buf.setClearColorActive(True)
            buf.setClearColor(PVec4(1, 1, 1, 1))  # "nothing in the way" everywhere
            buf.setClearDepthActive(True)
            lens = OrthographicLens()
            lens.setFilmSize(SHADOW_FILM, SHADOW_FILM)
            lens.setNearFar(1.0, 400.0)
            cam = Camera("sun_cam", lens)
            cam.setCameraMask(SHADOW_MASK)
            depth = PShader.make(PShader.SL_GLSL, DEPTH_VERT, DEPTH_FRAG)
            # shader priority (not a state override) so each object's own inputs (u_sway...) still reach it
            state = RenderState.make(ShaderAttrib.make(depth, 1000))
            state = state.addAttrib(TransparencyAttrib.make(TransparencyAttrib.M_none), 1000)
            state = state.addAttrib(DepthWriteAttrib.make(DepthWriteAttrib.M_on), 1000)
            cam.setInitialState(state)
            np = self.render.attachNewNode(cam)
            dr = buf.makeDisplayRegion()
            dr.setCamera(np)
            self.sun_buf, self.sun_np, self.sun_lens, self.sun_dr = buf, np, lens, dr
            self.render.set_shader_input("u_shadow_map", tex)
            return True
        except Exception as e:  # noqa: BLE001 - no shadow support: carry on without
            print("[breakowt] shadows unavailable:", e, flush=True)
            self._drop_shadow_map()
            return False

    def _drop_shadow_map(self):
        if self.sun_buf is not None:
            self.sun_buf.clearRenderTextures()
            application.base.graphicsEngine.removeWindow(self.sun_buf)
        if self.sun_np is not None:
            self.sun_np.removeNode()
        self.sun_buf = self.sun_np = self.sun_lens = self.sun_dr = None

    def _place_sun(self):
        """Keep the shadow frustum centred on the camera, snapped to whole texels so edges don't crawl.
        The map and the matrix that reads it change together, on the frames the map is redrawn."""
        if self.sun_np is None:
            return
        self._shadow_n += 1
        redraw = self._shadow_n % self.shadow_every == 0 or self._shadow_n == 1
        # switch the whole buffer off on the frames it isn't redrawn, not just its camera: an active buffer is
        # still cleared every frame, so on those frames the map came out blank (no shadows anywhere) and every
        # shadow on screen flickered on and off at half the frame rate. Medium (every other frame) showed it.
        self.sun_buf.setActive(redraw)
        self.sun_dr.setActive(redraw)
        if not redraw:
            return
        cam = camera.world_position
        sv = self.state["sun_vec"]
        # below the horizon at night: use the moon's direction as the preset gives it
        d = (float(sv[0]), float(sv[1]), float(sv[2]))
        if d[1] < 0.08:
            d = (d[0], 0.08, d[2])
        step = SHADOW_FILM / self.shadow_size * 4
        cx = round(cam.x / step) * step
        cz = round(cam.z / step) * step
        center = PVec3(cx, 0.0, cz)
        self.sun_np.setPos(center + PVec3(*d) * 200.0)
        self.sun_np.lookAt(center)
        # snapping in the world's x and z doesn't line the map up with its own texels (the sun looks down at a
        # slant), so edges still crawled as you walked: nudge the sun camera sideways in its own plane until
        # the world's origin lands exactly on a texel corner. Then every texel stays put from frame to frame.
        proj = self.sun_lens.getProjectionMat()
        half = self.shadow_size / 2.0
        o = (self.render.getMat(self.sun_np) * proj).xformPoint(PVec3(0, 0, 0))
        tx, ty = o[0] * half, o[1] * half
        texel = SHADOW_FILM / self.shadow_size
        # (the engine's frame is y-up: the sun camera looks down its own z, and its film is its x and y)
        self.sun_np.setPos(self.sun_np, (tx - round(tx)) * texel, (ty - round(ty)) * texel, 0)
        # world -> sun camera -> clip -> [0, 1] texture space
        m = self.render.getMat(self.sun_np) * proj
        m = m * LMatrix4f.scaleMat(0.5) * LMatrix4f.translateMat(0.5, 0.5, 0.5)
        self.live.set("u_shadow_vp", m)

    def set_preset(self, name, duration=0.0):
        target = dict(PRESETS[name])
        target["sun_vec"] = sun_vector(*target["sun"])
        if duration <= 0:
            self.state = target
            self._t = 1.0
            self._to = None
        else:
            self._from = dict(self.state)
            self._to = target
            self._t = 0.0
            self._dur = duration
        self.preset_name = name

    def set_lamp(self, key, pos=None, radius=0.0, col=(1, 0.8, 0.5), intensity=1.0):
        if pos is None or radius <= 0:
            self.lamps.pop(key, None)
        else:
            self.lamps[key] = (tuple(pos), radius, tuple(col), intensity)

    def update(self, dt):
        self.time += dt
        if self._to is not None:
            self._t = min(1.0, self._t + dt / self._dur)
            t = self._t * self._t * (3 - 2 * self._t)
            s = {}
            for k in _KEYS_VEC:
                s[k] = tuple(_lerp(a, b, t) for a, b in zip(self._from[k], self._to[k]))
            for k in _KEYS_F:
                s[k] = _lerp(self._from[k], self._to[k], t)
            sv = [_lerp(a, b, t) for a, b in zip(self._from["sun_vec"], self._to["sun_vec"])]
            m = math.sqrt(sum(x * x for x in sv)) or 1
            s["sun_vec"] = tuple(x / m for x in sv)
            s["sun"] = self._to["sun"]
            self.state = s
            if self._t >= 1.0:
                self.state = self._to
                self._to = None
        self._apply()

    def _apply(self):
        s = self.state
        r = self.render
        b = self.brightness
        L = self.live
        L.set("u_sun_dir", _v(s["sun_vec"]))
        L.set("u_sun_col", _v([c * b for c in s["sun_col"]]))
        L.set("u_amb_sky", _v([c * b for c in s["amb_sky"]]))
        L.set("u_amb_ground", _v([c * b for c in s["amb_ground"]]))
        L.set("u_fog_col", _v(s["fog"]))
        L.set("u_fog", PVec2(float(s["fog_near"]), float(s["fog_far"])))
        cam = camera.world_position
        L.set("u_cam", PVec3(cam.x, cam.y, cam.z))
        L.set("u_sky_top", _v(s["sky_top"]))
        L.set("u_sky_hor", _v(s["sky_hor"]))
        L.set("u_sky_ground", _v(s["sky_ground"]))
        L.set("u_sun_disc", _v(s["sun_disc"]))
        L.set("u_stars", float(s["stars"]))
        L.set("u_clouds", float(s["clouds"]))
        L.set("u_moon", float(s["moon"]))
        L.set("u_time", float(self.time))
        if self.flash:
            pos, d, co, ci, rng, inten = self.flash
            L.set("u_flash_pos", PVec3(*pos))
            L.set("u_flash_dir", PVec3(*d))
            L.set("u_flash", PVec4(co, ci, rng, inten))
        else:
            L.set("u_flash_pos", PVec3(0, -100, 0))
            L.set("u_flash_dir", PVec3(0, -1, 0))
            L.set("u_flash", PVec4(0.9, 0.95, 1.0, 0.0))
        # the 6 lamps whose light comes nearest the camera. A lamp about to give its place to the 7th fades out
        # first (over LAMP_FADE metres), so walking about never snaps a light off or on
        ranked = sorted(((math.hypot(L_[0][0] - cam.x, L_[0][2] - cam.z) - L_[1], L_) for L_ in self.lamps.values()),
                        key=lambda t: t[0])
        cut = ranked[6][0] if len(ranked) > 6 else None
        items = ranked[:6]
        for i in range(6):
            if i < len(items):
                d, ((x, y, z), rad, c, inten) = items[i]
                if cut is not None:
                    inten *= max(0.0, min(1.0, (cut - d) / LAMP_FADE))
                L.set("u_lamp_pos", PVec4(x, y, z, rad), i)
                L.set("u_lamp_col", PVec4(c[0], c[1], c[2], inten), i)
            else:
                L.set("u_lamp_pos", PVec4(0, 0, 0, 0), i)
                L.set("u_lamp_col", PVec4(0, 0, 0, 0), i)
        self.sky.position = cam
        if self.motes is not None:
            self.motes.update(cam, camera.right, camera.up, s,
                              indoors=bool(self.indoors_at and self.indoors_at(cam[0], cam[1], cam[2])))
        self._place_sun()

    @property
    def is_dark(self):
        s = self.state
        return (s["amb_sky"][0] + s["sun_col"][0]) < 0.6
