"""Sunday's tractor chase: with the cow sitting still in the tractor on the drive, Chuck runs straight to it and
hauls her off, instead of running back and forth in front of it (the site's old "charge" clip showed him doing that
for as long as you sat there: he aimed at the tractor's middle, re-planned every half second, and flipped between
two ways round the bales by the tool shed).

    xvfb-run -a -s "-screen 0 1280x720x24" python -B tools/chuckchase.py

Checks: he gets the cow off the tractor within 40 s, and once he's within 15 m of it he never turns back on himself
(his heading never swings round by more than 120 degrees between half-second samples). Exit code 1 on failure."""
from __future__ import annotations

import math
import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
os.environ["BREAKOWT_SAVE_DIR"] = tempfile.mkdtemp()


def main():
    import harness
    import trailer
    import trailer_scenes as scenes
    from ursina import held_keys
    work = Path(tempfile.mkdtemp())
    app, g = harness.boot(size=(640, 360), fps=30)
    d = trailer.Director(app, g, work)
    d.screen(False)
    fails = []

    def check(ok, what):
        print(("  ok   " if ok else "  FAIL ") + what, flush=True)
        if not ok:
            fails.append(what)

    scenes.on_day(d, 7, "d7_tractor")
    d.drive(lambda: g.story.cur == "d7_tractor" and d.ready(), 600, "the tractor step")
    d.drive(lambda: g.vehicle is not None and g.vehicle.z < -10 and abs(g.vehicle.x - 1.5) < 3, 600,
            "the tractor out on the drive")
    d.plan = None
    for k in ("w", "a", "s", "d"):
        held_keys[k] = 0
    tr, f = g.vehicle, g.farmer
    print(f"tractor parked at ({tr.x:.1f}, {tr.z:.1f}); Chuck at ({f.x:.1f}, {f.z:.1f})", flush=True)
    # wherever he comes from, the spot he stops at is one he can reach you from (head on, he used to stop 1.1 m short
    # of a tractor he could reach 0.9 m to, and stand there for good)
    from types import SimpleNamespace
    from breakowt.days import TRACTOR_REACH
    short = []
    for k in range(48):
        a = math.radians(k * 7.5)
        who = SimpleNamespace(x=tr.x + math.sin(a) * 9.0, z=tr.z + math.cos(a) * 9.0)
        still = SimpleNamespace(x=tr.x, z=tr.z, yaw=tr.yaw, speed=0.0)
        ax, az = g.story._tractor_aim(still, who)
        n = math.hypot(ax - who.x, az - who.z)
        stop = SimpleNamespace(x=ax - (ax - who.x) / n * 0.5, z=az - (az - who.z) / n * 0.5)
        if not g.story._by_tractor(still, stop, TRACTOR_REACH):
            short.append(round(k * 7.5))
    check(not short, f"he can reach the seat from where he stops, from all round{': not from ' + str(short) if short else ''}")
    off_at, turns, last, prev_head = None, 0, (f.x, f.z), None
    for i in range(30 * 40):
        app.step()
        if g.vehicle is None or g.flags.get("_grab"):
            off_at = i / 30
            break
        if i % 15 == 0:
            dx, dz = f.x - last[0], f.z - last[1]
            if math.hypot(dx, dz) > 0.5 and math.hypot(f.x - tr.x, f.z - tr.z) < 15.0:
                head = math.degrees(math.atan2(dx, dz))
                if prev_head is not None and abs((head - prev_head + 180) % 360 - 180) > 120:
                    turns += 1
                    print(f"   turned back at ({f.x:.1f}, {f.z:.1f}), t {i / 30:.1f}", flush=True)
                prev_head = head
            last = (f.x, f.z)
    check(off_at is not None, "Chuck hauls the cow off the parked tractor" +
          (f" ({off_at:.0f} s)" if off_at is not None else f" (still at ({f.x:.1f}, {f.z:.1f}) after 40 s)"))
    check(turns == 0, f"he never turns back on himself near it ({turns} times)")
    shutil.rmtree(work, ignore_errors=True)
    print("FAILS:", len(fails))
    os._exit(1 if fails else 0)


if __name__ == "__main__":
    main()
