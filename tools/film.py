"""Video in and out for trailer.py and siteclips.py, through PyAV (pip install av), so it's the same on every machine:
the ffmpeg program isn't always there, or is years old.

Everything's tagged and converted as BT.709, which is what browsers take HD video for (untagged BT.601, as the first
trailers were, comes out with its reds a little off).
"""
from __future__ import annotations

from fractions import Fraction

import av
import numpy as np
from av.video.reformatter import Colorspace

FPS = 30
RATE = 44100


def _video(out, w, h, crf, preset, fps):
    s = out.add_stream("libx264", rate=fps, options={"crf": str(crf), "preset": preset})
    s.width, s.height, s.pix_fmt = w, h, "yuv420p"
    c = s.codec_context
    c.time_base = Fraction(1, fps)
    c.colorspace = c.color_primaries = c.color_trc = 1      # BT.709
    c.color_range = 1                                       # 16 to 235
    return s


class Writer:
    """A clip, a frame at a time: raw RGBA rows, bottom one first, as Panda hands them over."""

    def __init__(self, path, w, h, fps=FPS, crf=12, preset="veryfast"):
        self.w, self.h, self.n = w, h, 0
        self.out = av.open(str(path), "w")
        self.s = _video(self.out, w, h, crf, preset, fps)

    def add(self, rgba):
        a = np.frombuffer(rgba, np.uint8).reshape(self.h, self.w, 4)[::-1]
        f = av.VideoFrame.from_ndarray(np.ascontiguousarray(a), format="rgba")
        f = f.reformat(format="yuv420p", dst_colorspace=Colorspace.ITU709)
        f.pts = self.n
        self.n += 1
        self.out.mux(self.s.encode(f))

    def close(self):
        self.out.mux(self.s.encode(None))
        self.out.close()


def frames(path, start=0, n=None):
    """The clip's frames from number `start`, n of them."""
    with av.open(str(path)) as c:
        for i, f in enumerate(c.decode(c.streams.video[0])):
            if i < start:
                continue
            if n is not None and i >= start + n:
                return
            yield f


def _dim(yuv, h, k):
    """A yuv420p frame (as PyAV's array: the Y rows, then the U and V ones) at k of its brightness."""
    out = yuv.astype(np.float32)
    out[:h] = 16.0 + (out[:h] - 16.0) * k
    out[h:] = 128.0 + (out[h:] - 128.0) * k
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


def sound(path, seconds=None):
    """A sound file as float samples, (2, n) at 44.1 kHz."""
    got = []
    with av.open(str(path)) as c:
        rs = av.AudioResampler(format="fltp", layout="stereo", rate=RATE)
        for f in c.decode(c.streams.audio[0]):
            got += [r.to_ndarray() for r in rs.resample(f)]
        got += [r.to_ndarray() for r in rs.resample(None)]
    a = np.concatenate(got, axis=1)
    return a if seconds is None else fit(a, seconds)


def fit(a, seconds):
    """Cut to length, or filled up with silence."""
    n = round(seconds * RATE)
    return a[:, :n] if a.shape[1] >= n else np.pad(a, ((0, 0), (0, n - a.shape[1])))


def fade(a, into=0.0, out=0.0):
    a = a.copy()
    k = round(into * RATE)
    if k:
        a[:, :k] *= np.linspace(0, 1, k, dtype=np.float32)
    k = round(out * RATE)
    if k:
        a[:, -k:] *= np.linspace(1, 0, k, dtype=np.float32)
    return a


def splice(a, start, end, over=0.02):
    """The sound without the stretch from start to end (seconds), the two sides crossfaded over a moment."""
    i, j, k = round(start * RATE), round(end * RATE), round(over * RATE)
    up = np.sqrt(np.linspace(0, 1, k, dtype=np.float32))
    return np.concatenate([a[:, :i], a[:, i:i + k] * up[::-1] + a[:, j:j + k] * up, a[:, j + k:]], axis=1)


BLINK = 3.0


def blinks(path, start=0, n=None):
    """Frames that are unlike the one before and the one after, when the frames round them hardly change: [(frame, how
    many times more than those)]. One in a shot is a flicker to whoever's watching."""
    d, last = [], None
    for f in frames(path, start, n):
        g = f.reformat(320, 180, format="gray").to_ndarray().astype(np.int16)
        if last is not None:
            d.append(float(np.abs(g - last).mean()))
        last = g
    out = []
    for i in range(1, len(d)):
        near = d[max(0, i - 9):i - 1] + d[i + 1:i + 9]
        k = min(d[i - 1], d[i]) / max(0.3, float(np.median(near)))
        if k >= BLINK:
            out.append((start + i, round(k, 1)))
    return out


def cut(clips, audio, path, fade_n, crf=22, preset="slow", fps=FPS):
    """clips: [(file, first frame, frames)], each fading in from black and out to it over fade_n frames; audio: samples."""
    with av.open(str(path), "w", options={"movflags": "+faststart"}) as out:
        vs = au = None
        at = 0
        for src, first, n in clips:
            got = 0
            for i, f in enumerate(frames(src, first, n)):
                if vs is None:
                    vs = _video(out, f.width, f.height, crf, preset, fps)
                    au = out.add_stream("aac", rate=RATE, layout="stereo")
                    au.bit_rate = 160000
                k = min(1.0, i / fade_n, (n - 1 - i) / (fade_n - 1))
                a = f.to_ndarray()
                g = av.VideoFrame.from_ndarray(a if k >= 1.0 else _dim(a, f.height, k), format="yuv420p")
                g.pts, g.time_base = at, Fraction(1, fps)
                out.mux(vs.encode(g))
                at += 1
                got += 1
            assert got == n, f"{src}: {got} frames, wanted {n}"
        out.mux(vs.encode(None))
        audio = np.ascontiguousarray(np.clip(audio, -1.0, 1.0), dtype=np.float32)
        for i in range(0, audio.shape[1], 1024):
            a = av.AudioFrame.from_ndarray(np.ascontiguousarray(audio[:, i:i + 1024]), format="fltp", layout="stereo")
            a.sample_rate, a.pts, a.time_base = RATE, i, Fraction(1, RATE)
            out.mux(au.encode(a))
        out.mux(au.encode(None))
    return at


def small(src, path, start=0, n=None, size=(960, 540), crf=23, fps=FPS):
    """A web clip: those frames, that size, no sound. And its poster (the .jpg beside it), from the middle."""
    got = list(frames(src, start, n))
    with av.open(str(path), "w", options={"movflags": "+faststart"}) as out:
        s = _video(out, *size, crf, "slow", fps)
        for i, f in enumerate(got):
            g = f.reformat(*size, format="yuv420p", interpolation="LANCZOS")
            g = av.VideoFrame.from_ndarray(g.to_ndarray(), format="yuv420p")
            g.pts, g.time_base = i, Fraction(1, fps)
            out.mux(s.encode(g))
        out.mux(s.encode(None))
    picture(got[len(got) // 2], path.with_suffix(".jpg"), size)
    return len(got)


def picture(frame, path, size=(960, 540), quality=88):
    from PIL import Image
    im = frame.to_image() if hasattr(frame, "to_image") else frame
    im.convert("RGB").resize(size, Image.LANCZOS).save(path, quality=quality, optimize=True, progressive=True)
