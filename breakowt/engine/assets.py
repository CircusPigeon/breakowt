"""Asset paths, lazy generation and caching."""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from . import fontfiles, persistence

ROOT = Path(__file__).resolve().parents[2]


def _user_dir():
    if sys.platform == "darwin":
        # a Mac app that touches ~/Documents gets a permission prompt; Application Support is the usual home
        return Path.home() / "Library" / "Application Support" / "BREAKOWT"
    # Documents/My Games is the conventional home for game data on Windows and,
    # unlike AppData, is not virtualized for Microsoft Store Python.
    docs = Path.home() / "Documents"
    if docs.is_dir():
        return docs / "My Games" / "BREAKOWT"
    return Path.home() / ".breakowt"


# generated assets, saves and screenshots live outside the project folder
USER = _user_dir()
GEN = USER / "generated"
AUDIO_DIR = GEN / "audio"
TEX_DIR = GEN / "textures"
FONT_DIR = GEN / "fonts"
# tests point this elsewhere so they never overwrite the player's save
SAVE_DIR = Path(os.environ["BREAKOWT_SAVE_DIR"]) if os.environ.get("BREAKOWT_SAVE_DIR") else USER / "saves"
SHOT_DIR = USER / "screenshots"

_tex_cache: dict = {}

# The fonts come from the computer the game's on, the first one found in each list. One family for the words (warm,
# round, very readable), a fat friendly slab for titles, and handwriting you can actually read for Chuck's notes.
# A list per system: there used to be one for all of them, and a Mac, where impact.ttf finds Impact.ttf, stopped at
# the Windows names halfway down, so every title was in Impact and everything else in Arial.
# "File.ttc:Black" is that one face out of a collection (fontfiles.extract_face).
FONT_CHOICES = {
    "win32": {
        "ui": ["Candarab.ttf", "seguisb.ttf", "segoeuib.ttf", "arialbd.ttf"],                    # names, headers
        "body": ["Candara.ttf", "segoeui.ttf", "arial.ttf"],
        "title": ["COOPBL.TTF", "ROCKEB.TTF", "georgiab.ttf", "impact.ttf"],                     # barnyard
        "hand": ["segoepr.ttf", "Inkfree.ttf", "comic.ttf"],                                     # Chuck's notes
        "mono": ["consola.ttf", "lucon.ttf", "cour.ttf"],                                        # ChuckOS
        "serif": ["georgia.ttf", "pala.ttf", "times.ttf"],
        "serif_i": ["georgiai.ttf", "palai.ttf", "timesi.ttf"],
    },
    "darwin": {
        "ui": ["Seravek.ttc:Bold", "Trebuchet MS Bold.ttf", "Arial Bold.ttf"],
        "body": ["Seravek.ttc:Regular", "Trebuchet MS.ttf", "Arial.ttf"],
        "title": ["SuperClarendon.ttc:Black", "Rockwell.ttc:Bold", "Georgia Bold.ttf"],
        "hand": ["Bradley Hand Bold.ttf", "Comic Sans MS.ttf"],
        "mono": ["Menlo.ttc:Regular", "Courier New Bold.ttf", "Courier New.ttf"],
        "serif": ["Georgia.ttf", "Times New Roman.ttf"],
        "serif_i": ["Georgia Italic.ttf", "Times New Roman Italic.ttf"],
    },
    "linux": {
        "ui": ["DejaVuSans-Bold.ttf"], "body": ["DejaVuSans.ttf"],
        "title": ["DejaVuSerif-Bold.ttf", "DejaVuSans-Bold.ttf"],
        "hand": ["DejaVuSans.ttf"], "mono": ["DejaVuSansMono.ttf"], "serif": ["DejaVuSerif.ttf"],
        "serif_i": ["DejaVuSerif-Italic.ttf", "DejaVuSerif.ttf"],
    },
}
FONT_SEARCH = [r"C:\Windows\Fonts", os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Windows\Fonts"),
               "/usr/share/fonts/truetype/dejavu", "/Library/Fonts", "/System/Library/Fonts/Supplemental", "/System/Library/Fonts", os.path.expanduser("~/Library/Fonts")]


def _make(path, write):
    """Write a picture or a sound, and only then put it where it belongs. Two copies of the game started together just after
    an update both make them, and one read a picture the other had half written: no game."""
    part = path.with_name(f"part-{os.getpid()}-{path.name}")
    try:
        write(part)
        try:
            persistence._swap_in(part, path)
        except PermissionError:
            if not path.exists():       # (else the other copy has it open: it's made the same one)
                raise
    finally:
        if part.exists():
            part.unlink()


def generation_steps():
    """Yield (label, fraction) while generating whatever is missing."""
    from .. import synth, texgen

    done = {"n": 0}

    def need(dir_, ver):
        vp = dir_ / ".version"
        return not (vp.exists() and vp.read_text().strip() == ver)

    if need(TEX_DIR, texgen.TEX_VERSION):
        TEX_DIR.mkdir(parents=True, exist_ok=True)
        tex = texgen.all_textures()
        for i, (name, fn) in enumerate(tex.items()):
            _make(TEX_DIR / f"{name}.png", lambda q, im=fn(): im.save(q))
            yield f"Painting {name.replace('_', ' ')}", 0.1 * (i + 1) / len(tex)
        (TEX_DIR / ".version").write_text(texgen.TEX_VERSION)
    else:
        # same version, but textures added since: paint just those
        tex = texgen.all_textures()
        missing = [n for n in tex if not (TEX_DIR / f"{n}.png").exists()]
        for i, name in enumerate(missing):
            _make(TEX_DIR / f"{name}.png", lambda q, im=tex[name](): im.save(q))
            yield f"Painting {name.replace('_', ' ')}", 0.1 * (i + 1) / len(missing)
    if need(AUDIO_DIR, synth.AUDIO_VERSION):
        AUDIO_DIR.mkdir(parents=True, exist_ok=True)
        cat = synth.catalog()
        names = list(cat)
        for i, name in enumerate(names):
            _make(AUDIO_DIR / f"{name}.wav", lambda q, x=cat[name](): synth.write_wav(str(q), x, name=name))
            yield f"Teaching cows to {name.split('_')[0]}", 0.1 + 0.9 * (i + 1) / len(names)
        (AUDIO_DIR / ".version").write_text(synth.AUDIO_VERSION)
    else:
        # same version, but sounds added since: make just those
        cat = synth.catalog()
        missing = [n for n in cat if not (AUDIO_DIR / f"{n}.wav").exists()]
        for i, name in enumerate(missing):
            _make(AUDIO_DIR / f"{name}.wav", lambda q, x=cat[name](): synth.write_wav(str(q), x, name=name))
            yield f"Teaching cows to {name.split('_')[0]}", 0.1 + 0.9 * (i + 1) / len(missing)
    yield "Done", 1.0


def _bring_font(name):
    """Copy one font from the system to the game's own font folder. Returns the copy's file name, or None."""
    file, _, style = name.partition(":")
    src = fontfiles.find(file, FONT_SEARCH)
    if src is None:
        return None
    n = f"{Path(file).stem}-{style}.ttf" if style else file
    dst = FONT_DIR / n
    if dst.exists():
        return n
    try:
        if style:
            i = fontfiles.face_number(src, style)
            if i is None:
                return None
            fontfiles.extract_face(src, i, dst)
        else:
            shutil.copyfile(src, dst)
    except (OSError, ValueError, fontfiles.struct.error):
        return None
    return n


def setup_fonts() -> dict:
    FONT_DIR.mkdir(parents=True, exist_ok=True)
    out = {}
    for role, names in FONT_CHOICES.get(sys.platform, FONT_CHOICES["linux"]).items():
        for n in names:
            copied = _bring_font(n)
            if copied:
                out[role] = copied
                break
    try:
        # Ursina rasterises glyphs at 54 px per unit by default, which is soft on a tall (or high-DPI) window
        from ursina import Text, window
        Text.default_resolution = int(min(170, max(64, window.size[1] * Text.size * 3)))
    except Exception:
        pass
    return out


def tex(name: str):
    if name in _tex_cache:
        return _tex_cache[name]
    from ursina import Texture
    p = TEX_DIR / f"{name}.png"
    t = Texture(p) if p.exists() else None
    if t is not None:
        t.filtering = "mipmap"
    _tex_cache[name] = t
    return t
