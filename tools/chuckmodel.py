"""chuckmodel.py -- Chuck's model (and Dale's, which is the same man in an apron), outfit by outfit and pose by pose:
  * every outfit builds, quickly enough to change in the middle of a scene (he gets out of the bath in co-op);
  * standing, walking, running and sitting, his lowest foot is on the ground: not through it, not floating over it;
  * his knees only bend back and his elbows only bend forward;
  * a tool stays in his hand, and out of the ground, whatever he's doing;
  * nothing of him is wider or taller than the man the game's doors, bed and bath were made for.
Exit status 1 on any failure.   usage: chuckmodel.py [OUT_DIR]   (a picture of the outfits goes in OUT_DIR)"""
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, ROOT)
os.environ.setdefault("BREAKOWT_SAVE_DIR", tempfile.mkdtemp())
import harness  # noqa: E402

FAILS = []


def check(ok, what):
    print("  ok  " if ok else "  FAIL", what, flush=True)
    if not ok:
        FAILS.append(what)


def main():
    app, g = harness.boot(size=(1280, 720), fps=30)
    import numpy as np
    from ursina import scene
    from breakowt import coop, models
    out = sys.argv[1] if len(sys.argv) > 1 else None

    def bounds(np):
        lo, hi = np.getTightBounds(scene)
        return lo, hi           # Panda's axes here are Ursina's: x across, y up, z forward

    outfits = ("day", "underwear", "pajamas", "dale")
    models.FarmerModel().animate(0.1)
    for o in outfits:
        t = time.perf_counter()
        m = models.FarmerModel(outfit=o)
        ms = (time.perf_counter() - t) * 1000
        check(ms < 110, f"{o}: built in {ms:.0f} ms")
        m.shadow.enabled = False
        m.animate(0.1)
        lo, hi = bounds(m)
        w, h, d = hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]
        check(w < 1.05 and 2.3 < h < 2.75 and d < 1.1, f"{o}: {w:.2f} m across the arms, {h:.2f} m tall in his hat, {d:.2f} m deep")
        # sitting down, nothing hangs below the seat behind him (his handkerchief did: it looked like a tail)
        if o != "dale":         # (his apron's meant to hang)
            v = np.asarray(m.hips.children[0].model.vertices, dtype=float).reshape(-1, 3)
            back = v[v[:, 1] < 0.05, 2].min()
            check(back > -0.235, f"{o}: sitting, nothing hangs down behind him (his seat goes back {-back:.2f} m)")
        for pose, speed in (("idle", 0), ("talk", 0), ("work", 0), ("look", 0), ("count", 0), ("shrug", 0), ("sit", 0), ("walk", 2.0),
                            ("walk", 2.9), ("run", 4.7)):
            low, knee, elbow = [], [], []
            for k in range(75):
                m.animate(1 / 30, speed, pose)
                if k >= 30:
                    low.append(min(bounds(n)[0][1] for n in m.knees))
                    knee += [n.rotation_x for n in m.knees]
                    elbow += [n.rotation_x for n in m.elbows]
            sink, lift = (0.09, 0.16) if speed else (0.03, 0.03)
            check(min(low) > -sink and max(low) < lift,
                  f"{o}, {pose}{f' at {speed}' if speed else ''}: lowest foot between {min(low):+.2f} and {max(low):+.2f} m")
            check(min(knee) > -0.5 and max(elbow) < 0.5, f"{o}, {pose}: joints bend the right way (knee {min(knee):.0f} to "
                  f"{max(knee):.0f}, elbow {min(elbow):.0f} to {max(elbow):.0f})")
        m.enabled = False
    m = models.FarmerModel()
    for tool in ("pitchfork", "clipboard", "flashlight", "wrench", "rope", "knife", "bowling_ball", "hammer", "bucket", "salad", "oilcan"):
        m.set_tool(tool)
        far, low = 0.0, 9.0
        for pose, speed in (("idle", 0), ("work", 0), ("walk", 2.0), ("run", 4.7), ("point", 0)):
            for k in range(40):
                m.animate(1 / 30, speed, pose)
                far = max(far, (m.tool.world_position - m.hand_r.world_position).length())
                low = min(low, bounds(m.tool)[0][1])
        check(far < 0.01 and low > -0.02, f"{tool}: in his hand, and never lower than {low:.2f} m")
    m.set_outfit("underwear")
    check(m.tool is not None and m.tool_name == "oilcan", "he keeps hold of what he's got when he changes his clothes")
    m.enabled = False
    if out:
        os.makedirs(out, exist_ok=True)
        coop.begin(g, "solo", level=1)
        for _ in range(900):
            app.step()
            if g.coop is not None and g.coop.gs and g.coop.gs.get("ph") == "play":
                break
        g.coop.chuck.set_on(False)
        g.ui.hud.enabled = False
        for i, o in enumerate(outfits):
            models.FarmerModel(outfit=o, position=(-6 + (i - 1.5) * 1.5, 0, 58), rotation_y=180).animate(0.1)
        g.cam_set((-6, 1.7, 53), (-6, 1.25, 58))
        for _ in range(4):
            app.step()
        harness.shot(app, os.path.join(out, "chuck_outfits.png"))
    print(f"CHUCKMODEL {'OK' if not FAILS else f'FAILED ({len(FAILS)} failed)'}", flush=True)
    sys.stdout.flush()
    os._exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
