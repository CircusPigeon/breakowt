"""Draw the farm's opaque things once instead of twice.

Ursina gives every entity's model TransparencyAttrib M_dual. Panda draws an M_dual object in two passes: once
alpha-tested for its opaque pixels, then again, blended and sorted back to front, for any pixels with alpha below 1.
On something with no see-through pixels the second pass draws nothing, but it still costs a whole draw: the
vertices are transformed again and, with the alpha test on (a shader discard on tile-based GPUs like the Adreno),
every covered pixel runs the farm shader again before the depth test throws it away. That was every building,
fence, tree and cow on the farm.

The sweep here looks at each new world entity once, a frame after it's made, and switches its model to plain
opaque (M_none) only when nothing about it can be see-through: its colour's alpha is 1, its vertex colours' alpha
is 1 everywhere, and every texture it uses either has no alpha channel or has alpha 1 in every texel. Anything else
(glass, rings, labels, fading things, anything the game set a transparency on itself, the UI) keeps what it had.
If the game later gives a swept entity a see-through colour or a new texture, it goes straight back to M_dual.
"""
from __future__ import annotations

from panda3d.core import Geom, GeomNode, TransparencyAttrib

_tex_ok: dict = {}      # texture -> no see-through texels
_vdata_ok: dict = {}    # vertex data -> every vertex colour opaque
_src = None
_seen = 0
_pending: list = []     # appended last frame: looked at this frame (their __init__ has finished by then)
stats = {"opaque": 0, "kept": 0}


def _texture_opaque(tex):
    key = tex
    ok = _tex_ok.get(key)
    if ok is not None:
        return ok
    ok = False
    try:
        if tex.getNumComponents() in (1, 3) and tex.getFormat() not in (tex.F_alpha, tex.F_luminance_alpha,
                                                                         tex.F_luminance_alphamask):
            ok = True
        elif tex.hasRamImage() or tex.mightHaveRamImage():
            a = tex.getRamImageAs("A")
            if a is not None and len(a) > 0:
                import numpy as np
                ok = bool(np.frombuffer(memoryview(a), dtype=np.uint8).min() == 255) \
                    if tex.getComponentWidth() == 1 else False
    except Exception:       # noqa: BLE001 - can't tell: leave it as it was
        ok = False
    _tex_ok[key] = ok
    return ok


def _vertex_colors_opaque(vdata):
    key = vdata
    ok = _vdata_ok.get(key)
    if ok is not None:
        return ok
    ok = True
    fmt = vdata.getFormat()
    for ai in range(fmt.getNumArrays()):
        af = fmt.getArray(ai)
        for ci in range(af.getNumColumns()):
            col = af.getColumn(ci)
            if col.getContents() != Geom.C_color:
                continue
            ok = False
            try:
                import numpy as np
                n = vdata.getNumRows()
                if n == 0:
                    ok = True
                    break
                raw = memoryview(vdata.getArray(ai)).cast("B")
                stride = af.getStride()
                if col.getNumericType() == Geom.NT_float32 and col.getNumComponents() == 4:
                    buf = np.frombuffer(raw, dtype=np.uint8, count=n * stride).reshape(n, stride)
                    a = buf[:, col.getStart() + 12:col.getStart() + 16].copy().view(np.float32)
                    ok = bool(a.min() >= 1.0 - 1e-6)
                elif col.getNumericType() in (Geom.NT_uint8, Geom.NT_packed_dabc) and col.getNumComponents() == 4:
                    buf = np.frombuffer(raw, dtype=np.uint8, count=n * stride).reshape(n, stride)
                    a = buf[:, col.getStart() + 3]
                    ok = bool(a.min() == 255)
            except Exception:   # noqa: BLE001
                ok = False
            break
        if not ok:
            break
    _vdata_ok[key] = ok
    return ok


def entity_opaque(e):
    """Could nothing about this entity's own model ever show see-through? (As it stands now.)"""
    m = getattr(e, "_model", None)
    if m is None or m.isEmpty():
        return False
    if m.getTransparency() != TransparencyAttrib.M_dual:     # someone chose something else: theirs
        return False
    if e.hasTransparency():
        return False
    c = getattr(e, "_color", None)
    if c is not None and len(c) > 3 and c[3] < 1.0:
        return False
    texs = m.findAllTextures()
    for i in range(texs.getNumTextures()):
        if not _texture_opaque(texs.getTexture(i)):
            return False
    geoms = m.findAllMatches("**/+GeomNode")
    if m.node().isGeomNode():
        geoms.addPath(m)
    for i in range(geoms.getNumPaths()):
        gn = geoms.getPath(i)
        node = gn.node()
        if gn != m and gn.hasTransparency() and gn.getTransparency() != TransparencyAttrib.M_dual:
            return False
        for k in range(node.getNumGeoms()):
            if not _vertex_colors_opaque(node.getGeom(k).getVertexData()):
                return False
            st = node.getGeomState(k)
            ta = st.getAttrib(TransparencyAttrib)
            if ta is not None and ta.getMode() != TransparencyAttrib.M_none:
                return False
    return True


def nodepath_opaque(np):
    """The same test for a plain NodePath built by hand (like the herd's merged far-off cows, which copy a part's
    whole render state, M_dual included): no see-through colour scale, vertex colour or texture under it."""
    from panda3d.core import ColorScaleAttrib
    if np.isEmpty():
        return False
    cs = np.getNetState().getAttrib(ColorScaleAttrib)
    if cs is not None and cs.hasScale() and cs.getScale()[3] < 1.0:
        return False
    texs = np.findAllTextures()
    for i in range(texs.getNumTextures()):
        if not _texture_opaque(texs.getTexture(i)):
            return False
    geoms = np.findAllMatches("**/+GeomNode")
    if np.node().isGeomNode():
        geoms.addPath(np)
    for i in range(geoms.getNumPaths()):
        node = geoms.getPath(i).node()
        for k in range(node.getNumGeoms()):
            if not _vertex_colors_opaque(node.getGeom(k).getVertexData()):
                return False
    return True


def _look_at(e, render):
    if not e or e.isEmpty() or getattr(e, "_bk_opaque", None) is not None:
        return
    if e.getTop() != render:            # the UI (and anything not in the 3D scene) keeps Ursina's setting
        e._bk_opaque = False
        return
    if entity_opaque(e):
        e._model.setTransparency(TransparencyAttrib.M_none)
        e._bk_opaque = e._model
        stats["opaque"] += 1
    else:
        e._bk_opaque = False
        stats["kept"] += 1


def sweep(task=None):
    """Look at the entities added since last time (a frame late, once they're built)."""
    global _src, _seen, _pending
    from ursina import application, scene
    render = application.base.render
    for e in _pending:
        try:
            _look_at(e, render)
        except Exception:       # noqa: BLE001 - never let a check break a frame
            e._bk_opaque = False
    ents = scene.entities
    if ents is not _src:
        # replaced (entities removed): carry on from the entities not yet looked at
        _src = ents
        _pending = [e for e in ents if getattr(e, "_bk_opaque", None) is None]
        _seen = len(ents)
    else:
        _pending = list(ents[_seen:])
        _seen = len(ents)
    if task is not None:
        return task.cont


def _undo(e):
    m = getattr(e, "_bk_opaque", None)
    if m and m is e._model and not m.isEmpty():
        m.setTransparency(TransparencyAttrib.M_dual)
    e._bk_opaque = False        # back to Ursina's M_dual for good: not looked at again


def install(app):
    """The sweep as a task, and the hooks that put an entity back to M_dual if it's given a see-through colour or a
    different texture or model."""
    from ursina import Entity
    if getattr(Entity, "_bk_opaque_hooks", False):
        return False
    for name in ("color", "texture", "model"):
        prop = Entity.__dict__.get(name)
        if prop is None:
            continue

        def make(prop, name):
            ursina_set = prop.fset

            def setter(self, value):
                if getattr(self, "_bk_opaque", None):
                    if name != "color":
                        _undo(self)
                ursina_set(self, value)
                if name == "color" and getattr(self, "_bk_opaque", None):
                    c = getattr(self, "_color", None)
                    if c is not None and len(c) > 3 and c[3] < 1.0:
                        _undo(self)
            return setter
        setattr(Entity, name, property(prop.fget, make(prop, name), prop.fdel))
    Entity._bk_opaque_hooks = True
    app.taskMgr.add(sweep, "opaque_sweep", sort=1)
    return True
