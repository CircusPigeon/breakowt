"""shadowcheck.py -- nothing goes into the sun's shadow pass that it can't draw, on every day and every co-op level.

    python -B tools/shadowcheck.py

The shadow pass draws everything with one little shader (DEPTH_VERT), and Panda3D stops the game if a thing it's drawing hasn't
got one of the inputs that names. The farm's own shader brings them; anything else has to be kept out of it (no_shadow). The
machine this was written on can't draw shadows, so the fireflies crashed every other computer and nobody here saw it: this
looks at the scene itself, and needs no shadows to do it. Exit status 1 on any failure."""
from __future__ import annotations

import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, ROOT)
os.environ.setdefault("BREAKOWT_SAVE_DIR", tempfile.mkdtemp(prefix="shadowcheck_"))
import harness  # noqa: E402

FAILS = []


def check(ok, what):
    print(("  ok   " if ok else "  FAIL ") + what, flush=True)
    if not ok:
        FAILS.append(what)


def casters(render, mask):
    """Everything the sun's camera would draw, by name, that doesn't bring the farm shader's inputs along itself."""
    from panda3d.core import ShaderAttrib
    out, n = {}, 0
    for node in render.findAllMatches("**/+GeomNode"):
        q, hidden, own = node, False, False
        while q != render:
            if q.isHidden(mask):
                hidden = True
                break
            sa = q.getState().getAttrib(ShaderAttrib)
            own = own or (sa is not None and sa.hasShaderInput("u_sway"))
            q = q.getParent()
        if hidden:
            continue
        n += 1
        if not own:
            out[str(node)[-80:]] = out.get(str(node)[-80:], 0) + 1
    return n, out


def main():
    app, g = harness.boot(size=(400, 300), fps=30)
    from panda3d.core import ShaderAttrib
    from ursina import application
    from breakowt import coop
    from breakowt.engine import shading
    render = application.base.render

    names = [u for u in re.findall(r"^uniform \w+ (\w+)", shading.DEPTH_VERT + shading.DEPTH_FRAG, re.M) if not u.startswith("p3d_")]
    sa = render.getState().getAttrib(ShaderAttrib)
    missing = [u for u in names if not sa.hasShaderInput(u)]
    check(names and not missing, f"the whole scene has something for each thing the shadow shader reads: {names} (missing {missing})")

    def look(where):
        n, bad = casters(render, shading.SHADOW_MASK)
        check(n > 50 and not bad, f"{where}: {n} things cast a shadow, all of them made to{f' but {bad}' if bad else ''}")

    for day in range(1, 8):
        g.story.start_day(day)
        for when in ("noon", "night"):          # (the fireflies only come out after dark)
            g.set_time(when, 0)
            harness.step(app, 12)
            look(f"day {day}, {when}")
    for lv in range(len(coop.LEVELS)):
        if g.coop is None:
            coop.begin(g, "solo", level=lv)
        else:
            g.coop._host_level(lv, "intro")
        for _ in range(900):
            app.step()
            gs = g.coop.gs if g.coop else None
            if gs and gs.get("lv") == lv and gs.get("ph") == "play":
                break
        harness.step(app, 5)
        look(f"co-op level {lv + 1}")
    print(f"\n{len(FAILS)} failure(s)", flush=True)
    os._exit(1 if FAILS else 0)


main()
