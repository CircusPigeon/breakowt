"""Build a double-clickable BREAKOWT that needs no Python install, for the machine you run it on.

    python -m pip install pyinstaller
    python tools/build_app.py

macOS:   dist/BREAKOWT.app        (zip it to share; see MAC.md for the first-launch Gatekeeper step)
Windows: dist/BREAKOWT/BREAKOWT.exe (zip the dist/BREAKOWT folder)
Linux:   dist/BREAKOWT/BREAKOWT

PyInstaller can only build for the system it runs on, so a Mac build has to be made on a Mac.
Sounds and textures are still generated on the player's first launch, into their own folder.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    sep = ";" if sys.platform == "win32" else ":"
    cmd = [sys.executable, "-m", "PyInstaller", str(ROOT / "main.py"),
           "--name", "BREAKOWT", "--noconfirm", "--clean", "--windowed",
           "--distpath", str(ROOT / "dist"), "--workpath", str(ROOT / "build"), "--specpath", str(ROOT / "build"),
           # Panda3D loads its renderer and audio as plugins by name, and Ursina reads its own fonts,
           # models and shaders from its package folder: bring both packages whole
           "--collect-all", "panda3d", "--collect-all", "ursina", "--collect-all", "direct",
           "--collect-submodules", "breakowt",
           "--add-data", f"{ROOT / 'README.md'}{sep}."]
    if sys.platform == "darwin":
        cmd += ["--osx-bundle-identifier", "com.ethanmader.breakowt"]
    print(" ".join(cmd), flush=True)
    return subprocess.call(cmd, cwd=str(ROOT))


if __name__ == "__main__":
    sys.exit(main())
