"""Record BREAKOWT's trailer from the game itself, then cut it into an mp4.

    xvfb-run -a -s "-screen 0 1600x900x24" python -B tools/trailer.py OUT.mp4

The first part recreates the old hand-made trailer shot for shot (same scenes, same order, same cut points, so its
audio track, tools/trailer_audio.m4a, still lines up); a co-op ad follows, then the end card.

How it works: the game runs on its fixed test clock (harness.boot: 30 frames a second, not wall time), so every
run is the same. For each shot the walkthrough bot plays the story up to the scene with rendering switched off
(fast), then rendering comes on and every frame goes straight into ffmpeg as raw pixels. Shots are cut together
with the old trailer's fades (8 frames to and from black). Title cards are the game's own (UI.title_card).

    --only 4,5      record just these shots (by number, see trailer_scenes.ALL) into the work folder, no final cut
    --preview       with --only: a few PNGs per shot instead of video (fast; for lining up cameras;
                    TRAILER_PREVIEW_FRAMES=n for more than 5)
    --work DIR      where shot clips go (default: a folder next to OUT)
    --cut           skip recording; cut OUT from the clips already in the work folder
"""
from __future__ import annotations

import argparse
import math
import os
import shutil
import subprocess
import sys
import time as _time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import harness  # noqa: E402
import walkthrough  # noqa: E402

W, H = 1600, 900
FPS = 30
DT = 1.0 / FPS
FADE = 8                       # frames to and from black at each cut, as in the old trailer
AUDIO = HERE / "trailer_audio.m4a"
OLD_LEN = 1933                 # the old trailer's last frame before its end card (64.43 s)
END_CARD = 125                 # the end card's frames (4.17 s), as long as the old one


class Args:
    render = False
    shots = False
    caught = ""
    ending = "auto"
    verbose = False
    detect = False
    resume = False


class Director(walkthrough.Bot):
    """The walkthrough bot, plus a camera operator: fast-forward with the screen off, then roll with it on."""

    def __init__(self, app, g, out_dir: Path, preview=False):
        super().__init__(app, g, Args())
        self.out_dir = out_dir
        self.preview = preview
        self.enc = None
        self.nframes = 0
        self.rendering = False
        self.adv_after = None       # seconds a revealed dialogue page stays up before it's turned
        self._rev_t = 0.0
        self.hold_modal = True

    # ------------------------------------------------------------------ rendering
    def screen(self, on):
        self.args.render = on
        self.set_rendering(on)
        self.rendering = on

    def start_clip(self, name, n):
        self.screen(True)
        self.clip_name = name
        self.nframes = 0
        self.clip_len = n
        if self.preview:
            k = max(2, int(os.environ.get("TRAILER_PREVIEW_FRAMES", "5")))
            self.prev_at = {round(j * (n - 1) / (k - 1)) for j in range(k)}
            return
        path = self.out_dir / f"{name}.mkv"
        self.enc = subprocess.Popen(
            ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}",
             "-r", str(FPS), "-i", "-", "-vf", "vflip", "-c:v", "libx264", "-preset", "veryfast", "-crf", "12",
             "-pix_fmt", "yuv420p", str(path)], stdin=subprocess.PIPE)

    def end_clip(self):
        if self.enc is not None:
            self.enc.stdin.close()
            self.enc.wait()
            self.enc = None
        assert self.nframes == self.clip_len, (self.clip_name, self.nframes, self.clip_len)
        self.screen(False)

    def capture(self):
        from ursina import application
        base = application.base
        if self.preview and self.nframes not in self.prev_at:
            self.nframes += 1
            return
        tex = base.win.getScreenshot()
        if self.preview:
            from panda3d.core import Filename
            tex.write(Filename.fromOsSpecific(str(self.out_dir / f"{self.clip_name}_{self.nframes:03d}.png")))
        else:
            data = tex.getRamImageAs("RGBA")
            assert tex.getXSize() == W and tex.getYSize() == H, (tex.getXSize(), tex.getYSize())
            self.enc.stdin.write(bytes(data))
        self.nframes += 1

    # ------------------------------------------------------------------ ticking
    def rec_tick(self):
        """One frame while the camera rolls: dialogue turns only after adv_after seconds fully shown, and modals
        (Chuck's mail) stay open."""
        g, ui = self.g, self.g.ui
        if g.in_dialogue and self.adv_after is not None:
            if ui.choice_root.enabled and ui.choice_items and ui.choice_result is None:
                ui.choice_result = 0
            elif ui.dlg_page_revealed():
                self._rev_t += DT
                if self._rev_t >= self.adv_after:
                    g.input("space")
                    self._rev_t = 0.0
            else:
                self._rev_t = 0.0
        if g.cutscene and not g.in_dialogue:
            g._advance = True
        self.app.step()
        self.frame += 1

    def roll(self, name, n, each=None, bot=False):
        """Record n frames. each(i) runs before frame i (move a camera, place an actor). bot: the walkthrough
        bot keeps playing (the boss fight) instead of the camera holding every dialogue line."""
        self.start_clip(name, n)
        for i in range(n):
            if self.preview:
                on = i in self.prev_at
                if on != self.rendering:
                    self.set_rendering(on)
                    self.rendering = on
            if each is not None:
                each(i)
            if bot:
                if self.plan is not None:
                    try:
                        next(self.plan)
                    except StopIteration:
                        self.plan = None
                self.tick()
            else:
                self.rec_tick()
            self.capture()
        self.end_clip()

    def drive(self, cond, timeout=600, what="the scene", plans=True):
        """Play the story with the bot (screen off) until cond() is true."""
        g = self.g
        last_key = object()
        n = 0
        while not cond():
            key = g.story.cur if plans else None
            if key != last_key:
                last_key = key
                self.plan = self.plan_for(key) if key else None
            if self.plan is not None:
                try:
                    next(self.plan)
                except StopIteration:
                    self.plan = None
            self.tick()
            n += 1
            if self.errors:
                raise walkthrough.Stuck(f"script error: {self.errors[-1][0]}")
            if n > timeout * FPS:
                raise walkthrough.Stuck(f"never reached {what} (step {g.story.cur})")

    def idle(self, cond, timeout=60, what="the moment"):
        """Let the game run on its own (no bot plans, no dialogue turning) until cond()."""
        n = 0
        while not cond():
            self.rec_tick() if self.adv_after is not None else self.app.step()
            n += 1
            if n > timeout * FPS:
                raise walkthrough.Stuck(f"never reached {what}")

    def drive_frames(self, n):
        k = {"n": 0}

        def cond():
            k["n"] += 1
            return k["n"] > n
        self.drive(cond, n / FPS + 5, "frames")

    def idle_frames(self, n):
        for _ in range(n):
            self.rec_tick()

    def start_day(self, day, step=None, line=None, timeout=900):
        """A fresh game on day `day`, played by the bot to story step `step` (and, if given, until a dialogue
        line containing `line` is on screen)."""
        g = self.g
        self.plan = None
        self.adv_after = None
        if g.in_dialogue:
            g.end_talk()
        self.frozen = False
        g.story.new_game(day)
        # the day itself starts a moment later (Story._run_day fades out first), and until then story.cur is still
        # the last run's step: forget it, so the bot doesn't play the old step with the new run's flags
        g.story.cur = None
        self.drive(lambda: g.day == day and g.state != "title" and g.story.cur is not None, 60, f"day {day}",
                   plans=False)
        if step:
            self.drive(lambda: g.story.cur == step, timeout, step)
        if line:
            self.drive(lambda: g.in_dialogue and line in g.ui._dlg_source, timeout, repr(line))

    def dialogue_text(self):
        return getattr(self.g.ui, "_dlg_source", "") if self.g.in_dialogue else ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--only", default="")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--work", default="")
    ap.add_argument("--cut", action="store_true")
    a = ap.parse_args()
    out = Path(a.out).resolve()
    work = Path(a.work).resolve() if a.work else out.parent / (out.stem + "_shots")
    work.mkdir(parents=True, exist_ok=True)
    only = {int(x) for x in a.only.split(",") if x.strip()}
    if not a.cut:
        record(work, only, a.preview)
    if not only and not a.preview:
        cut(work, out)
    return 0


def record(work, only, preview):
    import trailer_scenes as scenes
    old = sum(n for num, _, n in scenes.ALL if num < scenes.COOP_FIRST)
    assert old == OLD_LEN and scenes.ALL[-1][2] == END_CARD, "the recreated part must keep the old cut points"
    t0 = _time.time()
    # a save folder of its own, empty every run: the same Moo-dals, clovers and stock each time
    saves = work / "saves"
    shutil.rmtree(saves, ignore_errors=True)
    os.environ["BREAKOWT_SAVE_DIR"] = str(saves)
    app, g = harness.boot(size=(W, H), fps=FPS)
    d = Director(app, g, work, preview)
    d.screen(False)
    # Chuck's eyes off: a run is the same every time and the bot is never caught mid-take
    orig = g.story.apply_world_flags

    def no_eyes():
        orig()
        g.farmer.detect = False
    g.story.apply_world_flags = no_eyes
    g.farmer.detect = False
    for num, name, n in scenes.ALL:
        if only and num not in only:
            continue
        print(f"shot {num:2d} {name:<14} {n:4d} frames", flush=True)
        t = _time.time()
        scenes.seed_all(num)
        getattr(scenes, "s_" + name)(d, f"{num:02d}_{name}", n)
        print(f"   done in {_time.time() - t:.0f}s", flush=True)
    print(f"recorded in {_time.time() - t0:.0f}s", flush=True)


def cut(work, out):
    import trailer_scenes as scenes
    clips = [work / f"{num:02d}_{name}.mkv" for num, name, _ in scenes.ALL]
    lens = [n for _, _, n in scenes.ALL]
    nums = [num for num, _, _ in scenes.ALL]
    k = nums.index(scenes.COOP_FIRST)       # the co-op ad's first shot: the story's last one dissolves into it
    xf = scenes.COOP_XFADE
    inputs, filt = [], []
    for i, (c, n) in enumerate(zip(clips, lens)):
        inputs += ["-i", str(c)]
        fin = "" if i == k else f",fade=t=in:s=0:n={FADE}"
        fout = "" if i == k - 1 else f",fade=t=out:s={n - FADE + 1}:n={FADE - 1}"
        filt.append(f"[{i}:v]trim=end_frame={n},setpts=PTS-STARTPTS,settb=1/{FPS}{fin}{fout}[v{i}]")
    filt.append("".join(f"[v{i}]" for i in range(k)) + f"concat=n={k}:v=1:a=0,settb=1/{FPS}[va]")
    filt.append("".join(f"[v{i}]" for i in range(k, len(clips))) +
                f"concat=n={len(clips) - k}:v=1:a=0,settb=1/{FPS}[vb]")
    old = sum(lens[:k])
    filt.append(f"[va][vb]xfade=transition=fade:duration={xf / FPS:.4f}:offset={(old - xf) / FPS:.4f}[v]")
    total = sum(lens) - xf
    audio = scenes.audio_filter(AUDIO, len(clips), total)
    filt.append(audio["filter"])
    cmd = ["ffmpeg", "-loglevel", "error", "-y", *inputs, *audio["inputs"], "-filter_complex", ";".join(filt),
           "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "slow", "-crf", "22", "-pix_fmt", "yuv420p",
           "-r", str(FPS), "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out)]
    subprocess.run(cmd, check=True)
    print(f"wrote {out} ({total / FPS:.2f} s)", flush=True)


if __name__ == "__main__":
    sys.exit(main())
