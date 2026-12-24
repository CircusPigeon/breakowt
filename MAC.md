# BREAKOWT on a Mac

The game starts, plays, saves and loads on Apple Silicon and Intel Macs, from the code and as an app. That was
checked on GitHub's Macs (December 2026), which have no graphics card, no speakers and nobody at the mouse. Version 1.1
was then tried on a real one (an M1, macOS 27) and needed fixing: it crashed on the loading screen, the M1 turned down the menu's
shaders, and turning with the trackpad stuck. All three fixes are in. Co-op online and a real Intel Mac haven't been tried.

## Download it (simplest)

[Apple Silicon](https://github.com/CircusPigeon/breakowt/releases/latest/download/BREAKOWT-mac.zip) (M1 or later) or
[Intel](https://github.com/CircusPigeon/breakowt/releases/latest/download/BREAKOWT-mac-intel.zip). Unzip it and open BREAKOWT. It isn't signed,
so the first time macOS stops it: System Settings > Privacy & Security, then **Open Anyway**.

## Play from source

1. Install Python 3.12 or newer from [python.org](https://www.python.org/downloads/macos/) (the macOS
   installer works on both Apple Silicon and Intel).
2. In Terminal, in this folder:
   ```
   python3 -m pip install -r requirements.txt
   python3 main.py
   ```
   It opens in a window; F11 (fn+F11 on most Mac keyboards) makes it fullscreen.
   The first launch takes a couple of minutes while it makes the sounds and textures.

## Make an app you can send to people (no Python needed to play)

GitHub's Macs can do it for you: on the repo's page, Actions, **Mac build**, Run workflow. It builds both kinds, runs
the self-test on each, and leaves the zips and the test's pictures on the run's page (about 15 minutes).

Or on a Mac, in this folder:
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

- **The cowshed roof, on Apple Silicon.** In the self-test's pictures a big triangle of it is missing. That's the
  software renderer GitHub's Macs draw with, which an ordinary Mac doesn't use: it leaves the same holes in one
  plain white sheet with none of the game in it. Still, look up when the game starts.
- **Start it the ordinary way as well as with `--selftest`.** The self-test once said OK while every real launch crashed.
- **Mouse look** (`engine/mouseinput.py`). Look diagonally, lift your finger: the camera should stop dead. Pause: the pointer's
  back. Resume: looking works again.
- **Retina fullscreen**, and that the text is sharp.
- **F11 and F12** need the fn key on most Mac keyboards.
- If the screen is blank or white, run `BREAKOWT_GL_CORE=0 python3 main.py --windowed` and tell me
  what you see; that turns the Mac graphics mode off.

## What changed for the Mac

- `engine/boot.py`: asks macOS for an OpenGL 3.2 core profile. Without it, macOS only offers an old
  OpenGL that can't run the game's shaders. `BREAKOWT_GL_CORE=1` forces the same mode on Windows or Linux
  for testing.
- `engine/boot.py`: sizes the interface itself. Ursina waits for Panda to say the window changed shape, and on
  the Intel Mac (macOS 15) it didn't: the menu was 20 times too big, so nearly all of it was off the screen. (The Apple
  Silicon one, macOS 26, was fine.) The self-test looks for the menu now.
- `tools/pyinstaller/hook-panda3d.py`: leaves out Panda3D's few Intel-only libraries on Apple Silicon (they stop the
  build, and the game never uses them).
- `engine/coreprofile.py`: clears a font before changing its background. The loading screen's title gets its font after its
  words, and Panda stops the game if the font has already drawn a letter. The self-test goes through the loading screen now, and
  tools/test_corefont.py has the crash.
- `engine/boot.py`: Ursina's three shaders for the interface ask for GLSL 1.30, which an M1 turns down: they're 1.50 there. The
  window goes by the Mac's own screen size, and has the game's icon.
- `engine/mouseinput.py`: looking around uses the movement macOS reports, instead of putting the pointer back in the middle of the
  window every frame.
- `engine/coreprofile.py` (new): four fixes for things Ursina draws wrong in that mode (untextured
  objects, text drawn as solid boxes, invisible fade cards covering the screen, Ursina's own overlay).
  Before these, the whole screen was white; after, it matches the normal build.
- `engine/assets.py`, `engine/fontfiles.py`: each kind of lettering has a list of fonts per system. On a Mac the titles are
  Superclarendon and the words Seravek, both of which come with macOS; most Mac fonts are several faces in one `.ttc` file, which
  Panda can't pick from, so the one that's wanted is cut out into `generated/`. The self-test writes a "fonts:" line.
- `texgen.py`: looks in macOS's font folders too. Saves and generated files go to
  `~/Library/Application Support/BREAKOWT` on a Mac, which avoids a Documents permission prompt.
- `engine/gpuprobe.py`, `main.py`: a packaged app has no `python -m`, so the GPU check runs the app
  itself with `--gpuprobe`.
- `tools/build_app.py` (new): the PyInstaller build above.
