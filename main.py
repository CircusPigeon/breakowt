"""BREAKOWT: Seven Days to Steak.

    python main.py              fullscreen
    python main.py --windowed   windowed (75% of the screen)
    python main.py --day 3      start on Wednesday (debug)
    python main.py --debug      debug keys: F5 skip step, F6 next day, F7 go to objective,
                                F8 toggle Chuck's eyes, F9 print position
    python main.py --playtest   keep notes on where the player gets stuck (a text file, on this computer only)
    python main.py --coop-host              host a co-op game (or pick Co-op on the title screen)
    python main.py --coop-join 192.168.1.20 join one
"""
import argparse
import sys

sys.dont_write_bytecode = True  # no __pycache__ folders in the project


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description="BREAKOWT: Seven Days to Steak")
    ap.add_argument("--windowed", action="store_true", help="run in a window instead of fullscreen")
    ap.add_argument("--day", type=int, default=0, help="debug: jump straight to day 1-7")
    ap.add_argument("--debug", action="store_true", help="enable debug keys")
    ap.add_argument("--size", default=None, help="window size, e.g. 1600x900 (with --windowed)")
    ap.add_argument("--playtest", action="store_true",
                    help="write down where the player gets stuck, in the game's own folder (nothing is sent anywhere)")
    ap.add_argument("--selftest", default=None, metavar="FOLDER",
                    help="check that this copy of the game works on this computer, and write what happened to FOLDER")
    ap.add_argument("--coop-host", action="store_true", help="host a co-op game")
    ap.add_argument("--coop-join", default=None, metavar="ADDRESS", help="join a co-op game at ADDRESS[:port]")
    ap.add_argument("--coop-solo", action="store_true", help="test the co-op levels alone: two cows, Tab swaps")
    ap.add_argument("--coop-level", type=int, default=1, help="co-op: the level to start on (1-6, or 0 for Everybody Out; with --coop-host or --coop-solo)")
    ap.add_argument("--name", default=None, help="your name in co-op")
    ap.add_argument("--port", type=int, default=None, help="co-op port (default 47474)")
    from breakowt.steamlink import lobby_in
    lobby, rest = lobby_in(sys.argv[1:] if argv is None else argv)
    args = ap.parse_args(rest)
    args.lobby, args.plain = lobby, not rest
    return args


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "--gpuprobe":
        # the packaged app checks the GPU by running itself in a child process (engine/gpuprobe.py)
        from breakowt.engine import gpuprobe
        gpuprobe._probe_main(sys.argv[2])
        return 0
    args = parse_args()
    if sys.platform == "darwin" and args.plain:
        args.windowed = True        # how it's been tried on a real Mac; F11 makes it fullscreen
    if args.selftest:
        from breakowt import selftest
        selftest.run(args.selftest)
    if sys.stderr is None:
        # a packaged Windows app has no console: what would have been printed goes in a file, or a crash says nothing
        from breakowt.engine.assets import USER
        try:
            USER.mkdir(parents=True, exist_ok=True)
            sys.stdout = sys.stderr = open(USER / "log.txt", "w", encoding="utf-8", buffering=1)
        except OSError:
            pass
    from breakowt.app import run
    run(args)


if __name__ == "__main__":
    sys.exit(main())
