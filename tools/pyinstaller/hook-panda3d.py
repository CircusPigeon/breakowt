"""PyInstaller: the whole of Panda3D (it loads its renderer and audio by name), but on a Mac only what runs on this kind
of Mac. The Apple Silicon Panda3D brings a couple of Intel-only libraries along, which BREAKOWT never uses, and
PyInstaller won't build with them. Used by tools/build_app.py."""
import importlib.util
import platform
import subprocess
import sys

from PyInstaller.utils.hooks import collect_all

datas, binaries, hiddenimports = collect_all("panda3d")


def runs_here(path):
    if sys.platform != "darwin" or not path or not path.endswith((".so", ".dylib")):
        return True
    said = subprocess.run(["lipo", "-archs", path], capture_output=True, text=True)
    return said.returncode != 0 or platform.machine() in said.stdout.split()


def origin(module):
    spec = importlib.util.find_spec(module)
    return spec.origin if spec else None


excludedimports = [m for m in hiddenimports if not runs_here(origin(m))]
hiddenimports = [m for m in hiddenimports if m not in excludedimports]
for name, found in (("datas", datas), ("binaries", binaries)):
    left_out = [src for src, _ in found if not runs_here(src)]
    if left_out:
        print(f"hook-panda3d: not for this Mac, left out of {name}:", *left_out)
    found[:] = [f for f in found if f[0] not in left_out]
if excludedimports:
    print("hook-panda3d: not for this Mac, left out:", *excludedimports)
