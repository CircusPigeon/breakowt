"""BREAKOWT: Seven Days to Steak.

    python main.py              fullscreen
    python main.py --windowed   windowed (75% of the screen)
    python main.py --day 3      start on Wednesday (debug)
    python main.py --debug      debug keys: F5 skip step, F6 next day, F7 go to objective,
                                F8 toggle Chuck's eyes, F9 print position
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
    ap.add_argument("--coop-host", action="store_true", help="host a co-op game")
    ap.add_argument("--coop-join", default=None, metavar="ADDRESS", help="join a co-op game at ADDRESS[:port]")
    ap.add_argument("--coop-solo", action="store_true", help="test the co-op levels alone: two cows, Tab swaps")
    ap.add_argument("--coop-level", type=int, default=1, help="co-op: the level to start on (1-4, with --coop-host or --coop-solo)")
    ap.add_argument("--name", default=None, help="your name in co-op")
    ap.add_argument("--port", type=int, default=None, help="co-op port (default 47474)")
    return ap.parse_args(argv)


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "--gpuprobe":
        # the packaged app checks the GPU by running itself in a child process (engine/gpuprobe.py)
        from breakowt.engine import gpuprobe
        gpuprobe._probe_main(sys.argv[2])
        return 0
    args = parse_args()
    from breakowt.app import run
    run(args)


if __name__ == "__main__":
    sys.exit(main())
