"""Frame-cost check: where each frame's time goes, per graphics preset, in co-op levels 1-4 and in story mode.

    xvfb-run -a -s "-screen 0 1280x720x24" python tools/perfcheck.py [options]

    --scenes coop1,coop2,coop3,coop4,story,herd   which scenes (default: all six; herd is Everybody Out, with them all following)
    --quality low,medium,high                which presets (default: all three)
    --frames 200 --warm 40                   frames measured / frames to settle first, per preset
    --profile                                also print cProfile's top functions for each scene and preset
    --budget                                 exit 1 if a scene goes over its budget (BUDGETS below)
    --worst                                  show what the slowest frames spent their time on
    --json PATH                              write every number to a file
    BREAKOWT_PERF_SIZE=1920x1080             a bigger window (and an Xvfb screen to fit it)

Each scene runs in a child process of its own (one at a time), boots the game at 1280x720 on the test clock
(fixed 30 fps steps) and walks the cow in a slow circle with the camera sweeping round, so the whole farm passes
through view. For every preset it reports:

    wall    wall-clock ms per frame (mean / 95th percentile). In the cloud this is mostly Mesa's software
            rasterizer and other jobs on the machine, so it's noisy and says little about a real GPU.
    cpu     process CPU ms per frame (includes the software rasterizer's worker threads).
    main    the main thread's CPU ms per frame: Python, Panda's cull and draw submission (no rasterizing).
    py      CPU ms per frame in the game's Python update (Ursina's update task), split by subsystem below.
    render  CPU ms per frame in Panda's render task on the main thread (cull + draw submission).
    draws   draw calls per frame: geoms the camera's view takes in, plus the UI's and the shadow pass's
            (counted ourselves by testing every geom's bounds against the view, the way Panda's cull does; a
            geom with TransparencyAttrib M_dual, Ursina's default, counts twice: Panda draws it in two passes).
    tris    triangles in view (thousands), nodes = scene graph nodes Panda walks each frame.
    states  render states Panda throws away per frame (state churn: each was made, and composed, for nothing).

The draw-call, node and Python numbers don't depend on how busy the machine is: compare those first.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

SCENES = ("coop1", "coop2", "coop3", "coop4", "story", "herd")
QUALITIES = ("low", "medium", "high")
# per frame, on the cloud's test machine (Python ms, draw calls). Generous: they catch a regression, not jitter.
BUDGETS = {"py": 9.0, "draws": 700}


def window_size():
    """1280x720, or BREAKOWT_PERF_SIZE=WxH (run Xvfb with a screen at least that big): a window bigger than the
    preset's scene height shows the cost of stretching the scene up to the screen."""
    w, h = os.environ.get("BREAKOWT_PERF_SIZE", "1280x720").lower().split("x")
    return int(w), int(h)


# ---------------------------------------------------------------------------------------------- counting draws
class SceneCounter:
    """Counts what each frame draws by testing geom bounds against the cameras' views, as Panda's cull does
    (a node outside the view is skipped with everything under it)."""

    def __init__(self, app):
        from panda3d.core import BitMask32
        self.app = app
        self.main_mask = BitMask32.bit(0)
        self._tris = {}
        self.dual_passes = True

    def _tri_count(self, geom):
        k = id(geom)
        n = self._tris.get(k)
        if n is None:
            n = 0
            for i in range(geom.getNumPrimitives()):
                n += geom.getPrimitive(i).getNumFaces() if hasattr(geom.getPrimitive(i), "getNumFaces") \
                    else geom.getPrimitive(i).getNumPrimitives()
            self._tris[k] = n
        return n

    def _walk(self, root, cam_np, lens, mask):
        """(draw calls, triangles, nodes visited) for one camera."""
        from panda3d.core import GeomNode
        if cam_np is None or lens is None:
            return 0, 0, 0
        frustum = lens.makeBounds()
        if frustum is None:
            return 0, 0, 0
        frustum.xform(cam_np.getMat(root))           # the view, in root's frame
        draws = tris = nodes = 0
        # a node's bounds are in its parent's frame (they include its own transform), so carry the parent's
        # (and the transparency mode they inherit: Panda draws an M_dual geom twice, an opaque and a blended pass)
        from panda3d.core import TransparencyAttrib
        dual = TransparencyAttrib.M_dual
        stack = [(root, root.getParent().getMat(root) if not root.getParent().isEmpty() else None, 0)]
        while stack:
            np, pmat, tmode = stack.pop()
            node = np.node()
            ta = node.getState().getAttrib(TransparencyAttrib)
            if ta is not None:
                tmode = ta.getMode()
            nodes += 1
            if node.isOverallHidden() or not ((node.getDrawControlMask() & ~node.getDrawShowMask()) & mask).isZero():
                continue
            b = node.getBounds()
            if b.isEmpty():
                continue
            if not b.isInfinite():
                wb = b.makeCopy()
                if pmat is not None:
                    wb.xform(pmat)
                if not frustum.contains(wb):
                    continue
            if isinstance(node, GeomNode):
                for i in range(node.getNumGeoms()):
                    g = node.getGeom(i)
                    ga = node.getGeomState(i).getAttrib(TransparencyAttrib)
                    passes = 2 if (ga.getMode() if ga is not None else tmode) == dual and self.dual_passes else 1
                    draws += passes
                    tris += self._tri_count(g) * passes
            if node.getNumChildren():
                mat = np.getMat(root)
                for i in range(node.getNumChildren()):
                    stack.append((np.getChild(i), mat, tmode))
        return draws, tris, nodes

    def count(self, game):
        from ursina import camera
        app = self.app
        d, t, n = self._walk(app.render, app.cam, app.camLens, self.main_mask)
        ui_d = ui_n = 0
        if getattr(camera, "ui_camera", None) is not None:
            ui_np = camera.ui_camera
            ui_root = ui_np.getTop()
            ui_d, _, ui_n = self._walk(ui_root, ui_np, ui_np.node().getLens(), ui_np.node().getCameraMask())
        env = game.env
        sd = st = 0
        if env.shadows and env.sun_np is not None:
            from breakowt.engine.shading import SHADOW_MASK
            self.dual_passes = False        # the sun camera's state turns transparency off: one pass each
            sd, st, _ = self._walk(app.render, env.sun_np, env.sun_lens, SHADOW_MASK)
            self.dual_passes = True
            sd /= max(1, env.shadow_every)          # redrawn every Nth frame
            st /= max(1, env.shadow_every)
        post = 1 if game.postfx is not None else 0
        return {"draws": d + ui_d + sd + post, "scene_draws": d, "ui_draws": ui_d, "shadow_draws": sd,
                "tris_k": (t + st) / 1000.0, "nodes": n + ui_n}


# ---------------------------------------------------------------------------------------------- timing
class Timers:
    """Inclusive ms spent in chosen methods, wrapped on the instance (the class is left alone)."""

    def __init__(self):
        self.acc = {}
        self.wrapped = []

    def wrap(self, obj, name, label=None):
        if obj is None:
            return
        f = getattr(obj, name, None)
        if f is None or not callable(f) or getattr(f, "_perf_wrapped", False):
            return
        label = label or name
        acc = self.acc
        pc = time.thread_time       # CPU time of this thread: other jobs on the machine don't count

        def w(*a, **k):
            t = pc()
            try:
                return f(*a, **k)
            finally:
                acc[label] = acc.get(label, 0.0) + (pc() - t)
        w._perf_wrapped = True
        setattr(obj, name, w)
        self.wrapped.append((obj, name))

    def unwrap(self):
        for obj, name in self.wrapped:
            try:
                delattr(obj, name)
            except AttributeError:
                pass
        self.wrapped = []

    def take(self):
        a = dict(self.acc)
        self.acc.clear()        # in place: the wrappers hold this very dict
        return a


def wrap_game(timers, g):
    w = timers.wrap
    w(g, "update", "game.update")
    for k in ("ui", "env", "world", "player", "audio", "runner", "story", "life", "moodals", "farmer", "ia"):
        o = getattr(g, k, None)
        if o is not None:
            w(o, "update", k)
    w(g.player, "sync_body", "player.sync_body")
    w(g.ia, "find_target", "ia.find_target")
    w(g, "_update_herd", "herd")
    w(g, "_update_knockables", "knockables")
    w(g, "_music_logic", "music_logic")
    w(g, "prune_entity_updates", "prune_entity_updates")
    for h in getattr(g, "hens", []):
        w(h, "update", "hens")
    for c in getattr(g, "cows", {}).values():
        w(c, "update", "friend cows")
    c = g.coop
    if c is not None:
        w(c, "update", "coop.update")
        for name in dir(type(c)):
            if name.startswith("_") and not name.startswith("__") and (
                    name.endswith("_update") or name.startswith("_show") or name.startswith("_level")
                    or name in ("_stand_cue", "_jingles", "_run_noise", "_host_cams", "_solo_after", "_spots")):
                w(c, name, "coop." + name)
        ch = getattr(c, "chuck", None)
        for name in ("host_update", "show", "state_block"):
            w(ch, name, "chuck." + name)
        for name in ("poll", "set_game", "set_text", "set_local"):
            w(c.core, name, "net." + name)


# ---------------------------------------------------------------------------------------------- scenes
def tick_story(app, g):
    """Get through dialogue and cutscenes the way the walkthrough bot does."""
    ui = g.ui
    if g.in_dialogue:
        if ui.choice_root.enabled and ui.choice_items and ui.choice_result is None:
            ui.choice_result = 0
        elif ui.dlg_page_revealed():
            g.input("space")
        else:
            ui.dlg_complete()
    if ui.modal in ("document", "mail"):
        g._modal_input("e")
    if g.cutscene and not g.in_dialogue:
        g._advance = True
    app.step()


def set_rendering(app, on):
    """Every output on or off (the walkthrough's trick): getting through the day's opening doesn't need pictures."""
    eng = app.graphicsEngine
    for i in range(eng.getNumWindows()):
        eng.getWindow(i).setActive(on)


def setup(app, g, scene):
    from breakowt import coop
    if scene == "story":
        g.story.new_game(1)
        set_rendering(app, False)
        for _ in range(30 * 120):
            # free to walk about, and the day's card and the fade from black are gone (they cover the farm)
            if g.controls_enabled() and not g.busy and not g.in_dialogue and not g.cutscene \
                    and g.ui.card_alpha < 0.01 and g.ui.fade_alpha < 0.01:
                break
            tick_story(app, g)
        set_rendering(app, True)
    else:
        g.story.start(0)
        for _ in range(20):
            app.step()
        coop.begin(g, "solo", level=coop.HERD_LV if scene == "herd" else int(scene[-1]) - 1)
        for _ in range(30 * 30):
            if g.coop is not None and g.coop.gs.get("ph") == "play":
                break
            app.step()


# where the cow is put down in turn (x, z); at each it walks a slow circle with the view sweeping round
ROUTES = {
    "coop1": [(-40.0, -20.0), (-25.0, -35.0), (-5.0, -34.0), (3.0, -15.0), (10.0, -70.0), (-10.0, -63.0)],
    "coop2": [(30.0, 19.0), (45.0, 30.0), (70.0, 40.0), (78.0, 10.0), (20.0, 8.0), (38.0, 55.0)],
    "coop3": [(-14.0, 62.0), (14.0, 62.0), (30.0, 74.0), (-28.0, 72.0), (0.0, 70.0), (0.0, 45.0)],
    "coop4": [(48.0, -28.0), (48.0, -60.0), (28.0, -71.0), (-6.0, -71.0), (70.0, -38.0), (20.0, -40.0)],
    "herd": [(-40.0, -30.0), (-30.0, -36.0), (-45.0, -45.0), (-28.0, -50.0), (-50.0, -28.0), (-36.0, -40.0)],
    "story": [(-30.0, -35.0), (10.0, 10.0), (40.0, 30.0), (0.0, 60.0), (-50.0, 0.0), (60.0, -40.0)],
}
SETTLE = 6          # frames after each put-down that aren't measured (the teleport itself isn't walking)


def walk_frame(g, i):
    """Walk forward, turning steadily (a ~8 m circle), the view bobbing up and down a little."""
    from ursina import held_keys
    p = g.player
    p.yaw = (p.yaw + 1.3) % 360
    p.pitch = 6.0 * math.sin(i * 0.05) - 4.0
    held_keys["w"] = 1
    held_keys["shift"] = 0
    if i % 90 == 0 and g.coop is not None and g.coop.level == HERD:
        g.coop.input("m")


HERD = 6            # coop.HERD_LV


def stop_walk():
    from ursina import held_keys
    held_keys["w"] = 0


class GcWatch:
    """Time the garbage collector's pauses (a full collection walks every object the game holds)."""

    def __init__(self):
        import gc
        self.gc = gc
        self.t0 = None
        self.pauses = []
        self.gen2 = 0
        gc.callbacks.append(self._cb)

    def _cb(self, phase, info):
        if phase == "start":
            self.t0 = time.perf_counter()
        elif self.t0 is not None:
            self.pauses.append((time.perf_counter() - self.t0) * 1000)
            if info.get("generation") == 2:
                self.gen2 += 1
            self.t0 = None

    def take(self):
        p, n = self.pauses, self.gen2
        self.pauses, self.gen2 = [], 0
        return p, n


def measure(app, g, scene, quality, frames, warm, profile=False, gcw=None):
    import cProfile
    import pstats
    from ursina import scene as uscene
    g.apply_quality(quality)
    route = ROUTES[scene]
    per = max(SETTLE + 4, frames // len(route))
    step = (lambda: tick_story(app, g)) if scene == "story" else app.step

    def put(k):
        x, z = route[k % len(route)]
        g.player.teleport(x, 0.0, z, (k * 77.0) % 360)

    if scene == "story":
        # a catch or the day's fade from black covers the farm: wait it out (unrendered) before measuring
        set_rendering(app, False)
        for _ in range(30 * 60):
            if g.ui.card_alpha < 0.01 and g.ui.fade_alpha < 0.01 and not g.cutscene and not g.in_dialogue:
                break
            tick_story(app, g)
        set_rendering(app, True)
        g.apply_quality(quality)
    put(0)
    for i in range(warm):
        walk_frame(g, i)
        step()
    timers = Timers()
    wrap_game(timers, g)
    counter = SceneCounter(app)
    task_cpu = {}

    def time_task(name):
        # the task's own function, timed in this thread's CPU time (the task manager's own timing is wall-clock)
        ts = app.taskMgr.getTasksNamed(name)
        if not ts:
            return None
        t = ts[0]
        f = t.getFunction()
        tt = time.thread_time

        def timed(*a):
            c = tt()
            try:
                return f(*a)
            finally:
                task_cpu[name] = task_cpu.get(name, 0.0) + (tt() - c)
        t.setFunction(timed)
        return (t, f)
    restore = [x for x in (time_task("update"), time_task("igLoop")) if x]
    # the render states Panda throws away each frame (made and dropped within a frame or two: churn)
    churn = []
    gct = app.taskMgr.getTasksNamed("garbageCollectStates")
    if gct:
        from panda3d.core import RenderState, TransformState
        gc_f = gct[0].getFunction()

        def counted(task):
            TransformState.garbageCollect()
            churn.append(RenderState.garbageCollect())
            return task.cont
        gct[0].setFunction(counted)
        restore.append((gct[0], gc_f))
    wall, cpu, main, py, ig, churn_n, dark = [], [], [], [], [], [], []
    sub = {}
    counts = []
    prof = None
    spikes = []             # (py ms, subsystem ms, profile) of the slowest frames
    if gcw:
        gcw.take()
    n = 0
    for k in range(len(route)):
        put(k)
        for i in range(per):
            walk_frame(g, i)
            if i < SETTLE:
                step()
                timers.take()
                task_cpu.clear()
                continue
            if (i - SETTLE) % max(1, (per - SETTLE) // 3) == 0:
                counts.append(counter.count(g))
            t0, c0, m0 = time.perf_counter(), time.process_time(), time.thread_time()
            fp = cProfile.Profile() if profile else None
            if fp:
                fp.enable()
            step()
            if fp:
                fp.disable()
            wall.append((time.perf_counter() - t0) * 1000)
            cpu.append((time.process_time() - c0) * 1000)
            main.append((time.thread_time() - m0) * 1000)
            py.append(task_cpu.pop("update", 0.0) * 1000)
            churn_n.append(churn[-1] if churn else 0)
            dark.append(1 if g.ui.fade_alpha > 0.5 or g.ui.card_alpha > 0.5 else 0)
            ig.append(task_cpu.pop("igLoop", 0.0) * 1000)
            fsub = {key: v * 1000 for key, v in timers.take().items()}
            for key, v in fsub.items():
                sub[key] = sub.get(key, 0.0) + v
            spikes.append((py[-1], fsub, fp))
            spikes.sort(key=lambda t: -t[0])
            del spikes[6:]
            if fp:
                if prof is None or prof is True:
                    prof = pstats.Stats(fp)
                else:
                    prof.add(fp)
            n += 1
    timers.unwrap()
    for t, f in restore:
        t.setFunction(f)
    stop_walk()
    pauses, gen2 = gcw.take() if gcw else ([], 0)

    def pct(a, q):
        a = sorted(a)
        return a[min(len(a) - 1, int(len(a) * q))]

    out = {
        "scene": scene, "quality": quality, "frames": n,
        "wall": statistics.mean(wall), "wall95": pct(wall, 0.95),
        "cpu": statistics.mean(cpu), "main": statistics.mean(main),
        "py": statistics.mean(py) if py else 0.0, "py95": pct(py, 0.95) if py else 0.0,
        "py99": pct(py, 0.99) if py else 0.0, "pymax": max(py) if py else 0.0,
        "render": statistics.mean(ig) if ig else 0.0,
        "states": statistics.mean(churn_n) if churn_n else 0.0,
        "covered": statistics.mean(dark) if dark else 0.0,      # share of frames under a fade or a title card
        "gc_ms": sum(pauses) / max(1, n), "gc_max": max(pauses) if pauses else 0.0, "gc_full": gen2,
        "entities": len(uscene.entities),
        "entities_live": sum(1 for e in uscene.entities if not e.ignore and e.enabled),
        "sub": {k: v / max(1, n) for k, v in sorted(sub.items(), key=lambda kv: -kv[1])},
        "worst": [[round(ms, 2), {k: round(v, 2) for k, v in sorted(f.items(), key=lambda kv: -kv[1])[:8]}]
                  for ms, f, _ in spikes],
    }
    for k in counts[0]:
        out[k] = statistics.mean(c[k] for c in counts)
    if prof:
        import io
        s = io.StringIO()
        prof.stream = s
        prof.sort_stats("tottime").print_stats(25)
        prof.sort_stats("cumulative").print_stats(45)
        sp = [f for _, _, f in spikes if f is not None]
        if sp:
            s.write("\n==== the %d slowest frames only ====\n" % len(sp))
            st = pstats.Stats(sp[0], stream=s)
            for f in sp[1:]:
                st.add(f)
            st.sort_stats("cumulative").print_stats(40)
        out["profile"] = s.getvalue()
    return out


def child(args):
    os.environ["BREAKOWT_SAVE_DIR"] = tempfile.mkdtemp(prefix="perf_save_")
    import harness
    app, g = harness.boot(size=window_size(), fps=30)
    setup(app, g, args.child)
    if args.child == "story":
        # one lap of the route first, not counted: the day's first minutes (a catch on the way round, its fade)
        # otherwise land in whichever preset is measured first
        measure(app, g, "story", args.quality.split(",")[0], len(ROUTES["story"]) * 30, 10)
    gcw = GcWatch()
    results = []
    for q in args.quality.split(","):
        for r in range(args.repeat):
            res = measure(app, g, args.child, q, args.frames, args.warm, profile=args.profile and r == 0, gcw=gcw)
            res["rep"] = r
            results.append(res)
            print("PERFRESULT " + json.dumps({k: v for k, v in res.items() if k != "profile"}), flush=True)
            if "profile" in res:
                print(f"---- profile {args.child} {q} ----\n" + res["profile"], flush=True)
    sys.stdout.flush()
    os._exit(0)


# ---------------------------------------------------------------------------------------------- report
def summary(results, top=8, verbose=False):
    lines = []
    hdr = f"{'scene':7} {'quality':7} {'wall':>6} {'wall95':>6} {'cpu':>6} {'main':>6} {'render':>6} {'py':>5} {'py95':>5} " \
          f"{'py99':>5} {'gc':>5} {'gcmax':>5} {'draws':>6} {'shadow':>6} {'tris k':>7} {'nodes':>6} {'states':>6} {'ents':>5}"
    lines.append(hdr)
    lines.append("-" * len(hdr))
    for r in results:
        lines.append(f"{r['scene']:7} {r['quality']:7} {r['wall']:6.1f} {r['wall95']:6.1f} {r['cpu']:6.1f} "
                     f"{r['main']:6.1f} {r['render']:6.1f} {r['py']:5.2f} {r['py95']:5.2f} {r['py99']:5.1f} {r['gc_ms']:5.2f} {r['gc_max']:5.1f} "
                     f"{r['draws']:6.0f} {r['shadow_draws']:6.0f} "
                     f"{r['tris_k']:7.0f} {r['nodes']:6.0f} {r.get('states', 0):6.0f} {r['entities_live']:5d}")
    lines.append("")
    lines.append("python ms/frame by subsystem (inclusive; nested names are inside their parents):")
    for r in results:
        if r.get("rep", 0):
            continue
        parts = ", ".join(f"{k} {v:.2f}" for k, v in list(r["sub"].items())[:top])
        lines.append(f"  {r['scene']:7} {r['quality']:7} {parts}")
        if verbose:
            for ms, f in r.get("worst", [])[:3]:
                lines.append(f"      slow frame {ms:6.2f} ms: " + ", ".join(f"{k} {v:.2f}" for k, v in list(f.items())[:6]))
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenes", default=",".join(SCENES))
    ap.add_argument("--quality", default=",".join(QUALITIES))
    ap.add_argument("--frames", type=int, default=200)
    ap.add_argument("--warm", type=int, default=40)
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--profile", action="store_true")
    ap.add_argument("--budget", action="store_true")
    ap.add_argument("--json")
    ap.add_argument("--top", type=int, default=8)
    ap.add_argument("--worst", action="store_true", help="show the slowest frames' breakdown")
    ap.add_argument("--child")
    args = ap.parse_args()
    if args.child:
        child(args)
        return
    results = []
    for sc in args.scenes.split(","):
        cmd = [sys.executable, "-B", str(Path(__file__).resolve()), "--child", sc, "--quality", args.quality,
               "--frames", str(args.frames), "--warm", str(args.warm), "--repeat", str(args.repeat)]
        if args.profile:
            cmd.append("--profile")
        for attempt in range(3):          # "could not open window" is a flake on the virtual display
            p = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True)
            got = [json.loads(l[len("PERFRESULT "):]) for l in p.stdout.splitlines() if l.startswith("PERFRESULT ")]
            if got:
                break
        if not got:
            print(f"{sc}: no result\n{p.stdout[-2000:]}\n{p.stderr[-2000:]}", flush=True)
            sys.exit(2)
        if args.profile:
            print(p.stdout[p.stdout.find("---- profile"):], flush=True)
        results.extend(got)
        print(f"[perfcheck] {sc} done", flush=True)
    print(summary(results, args.top, args.worst), flush=True)
    if args.json:
        Path(args.json).write_text(json.dumps(results, indent=1))
    if args.budget:
        over = [f"{r['scene']} {r['quality']}: {k} {r[k]:.1f} > {b}" for r in results for k, b in BUDGETS.items()
                if r[k] > b]
        for o in over:
            print("OVER BUDGET", o)
        print("PERFCHECK", "OK" if not over else f"FAILED {len(over)}", flush=True)
        sys.exit(1 if over else 0)
    print("PERFCHECK OK", flush=True)


if __name__ == "__main__":
    main()
