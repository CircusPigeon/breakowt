# BREAKOWT on a Mac

This copy has the changes a Mac needs (see "What changed" below). They were checked on Linux by forcing
the same kind of graphics context a Mac uses; nobody has run it on a real Mac yet, so the first run is
the real test.

## Play from source (simplest)

1. Install Python 3.12 or newer from [python.org](https://www.python.org/downloads/macos/) (the macOS
   installer works on both Apple Silicon and Intel).
2. In Terminal, in this folder:
   ```
   python3 -m pip install -r requirements.txt
   python3 main.py --windowed
   ```
   The first launch takes a couple of minutes while it makes the sounds and textures.

## Make an app you can send to people (no Python needed to play)

On the Mac, in this folder:
```
python3 -m pip install pyinstaller
python3 tools/build_app.py
ditto -c -k --keepParent dist/BREAKOWT.app BREAKOWT-mac.zip
```
`dist/BREAKOWT.app` is the game. The zip is what you upload (GitHub Releases, your site).

- **It only runs on the kind of Mac that built it.** Built on Apple Silicon, it runs on Apple Silicon
  Macs. For Intel Macs, build it again on an Intel Mac.
- **It isn't signed.** The first time, players right-click the app and choose Open (or go to System
  Settings > Privacy & Security and press Open Anyway). Signing and notarizing so it opens with a
  double-click needs an Apple Developer account ($99 a year).
- The same script builds the Windows version when run on Windows (`dist/BREAKOWT/BREAKOWT.exe`; zip the
  `dist/BREAKOWT` folder). I built and ran it on Linux: it opened to the title screen with no Python
  installed, and its graphics check passed.

## Check these first on the Mac

- **Mouse look.** Ursina locks the mouse differently on macOS; if turning feels stuck or jumpy, that's
  the thing to fix.
- **Retina fullscreen**, and that the text is sharp.
- **F11 and F12** need the fn key on most Mac keyboards.
- If the screen is blank or white, run `BREAKOWT_GL_CORE=0 python3 main.py --windowed` and tell me
  what you see; that turns the Mac graphics mode off.

## What changed for the Mac

- `engine/boot.py`: asks macOS for an OpenGL 3.2 core profile. Without it, macOS only offers an old
  OpenGL that can't run the game's shaders. `BREAKOWT_GL_CORE=1` forces the same mode on Windows or Linux
  for testing.
- `engine/coreprofile.py` (new): four fixes for things Ursina draws wrong in that mode (untextured
  objects, text drawn as solid boxes, invisible fade cards covering the screen, Ursina's own overlay).
  Before these, the whole screen was white; after, it matches the normal build.
- `engine/assets.py`, `texgen.py`: also look in macOS's font folders, with Mac font names
  (Trebuchet MS, Georgia, Comic Sans MS, Courier New...). Saves and generated files go to
  `~/Library/Application Support/BREAKOWT` on a Mac, which avoids a Documents permission prompt.
- `engine/gpuprobe.py`, `main.py`: a packaged app has no `python -m`, so the GPU check runs the app
  itself with `--gpuprobe`.
- `tools/build_app.py` (new): the PyInstaller build above.
