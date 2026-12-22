"""Build a double-clickable BREAKOWT that needs no Python install, for the machine you run it on.

    python -m pip install pyinstaller
    python tools/build_app.py                 # into dist/ here (dist/ and build/ are git-ignored)
    python tools/build_app.py --out D:/tmp    # or into a folder of your own, leaving nothing in the project

macOS:   dist/BREAKOWT.app        (zip it to share; see MAC.md for the first-launch Gatekeeper step)
Windows: dist/BREAKOWT/BREAKOWT.exe (zip the dist/BREAKOWT folder)
Linux:   dist/BREAKOWT/BREAKOWT

PyInstaller can only build for the system it runs on, so a Mac build has to be made on a Mac.
Sounds and textures are still generated on the player's first launch, into their own folder.

Then check it, on a computer or account without Python if you can:  BREAKOWT.exe --selftest some-folder
"""
import argparse
import subprocess
import sys
import sysconfig
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True


def main():
    ap = argparse.ArgumentParser(description="Build a double-clickable BREAKOWT")
    ap.add_argument("--out", default=str(ROOT), help="where dist/ and build/ go (default: the project folder)")
    out = Path(ap.parse_args().out).resolve()
    sep = ";" if sys.platform == "win32" else ":"
    (out / "build").mkdir(parents=True, exist_ok=True)
    from breakowt.engine.buildinfo import build_id
    from breakowt.texgen import save_icon
    which = out / "build" / "build_id.txt"      # a build has no .git to read its commit from
    which.write_text(build_id())
    # (PyInstaller turns a .png into a Mac .icns by itself)
    pic = out / "build" / ("icon.ico" if sys.platform == "win32" else "icon.png")
    save_icon(pic)
    cmd = [sys.executable, "-m", "PyInstaller", str(ROOT / "main.py"),
           "--name", "BREAKOWT", "--noconfirm", "--clean", "--windowed",
           "--distpath", str(out / "dist"), "--workpath", str(out / "build"), "--specpath", str(out / "build"),
           # Panda3D loads its renderer and audio as plugins by name, and Ursina reads its own fonts,
           # models and shaders from its package folder: bring both packages whole (pyinstaller/hook-panda3d.py)
           "--additional-hooks-dir", str(ROOT / "tools" / "pyinstaller"),
           "--collect-all", "ursina", "--collect-all", "direct",
           "--collect-submodules", "breakowt",
           "--icon", str(pic),
           "--add-data", f"{which}{sep}.", "--add-data", f"{ROOT / 'README.md'}{sep}."]
    # their licences ask to travel with every copy (numpy, Panda3D and Ursina bring theirs along already)
    cmd += ["--copy-metadata", "scipy", "--copy-metadata", "pillow"]
    for base in (Path(sys.base_prefix), Path(sysconfig.get_path("stdlib"))):
        if (base / "LICENSE.txt").exists():
            cmd += ["--add-data", f"{base / 'LICENSE.txt'}{sep}licenses/python"]
            break
    if sys.platform == "darwin":
        cmd += ["--osx-bundle-identifier", "com.ethanmader.breakowt"]
    print(" ".join(cmd), flush=True)
    return subprocess.call(cmd, cwd=str(ROOT))


if __name__ == "__main__":
    sys.exit(main())
