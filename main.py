"""BREAKOWT: Seven Days to Steak.

    python main.py              fullscreen
    python main.py --windowed   windowed (75% of the screen)
    python main.py --day 3      start on Wednesday (debug)
    python main.py --host       multiplayer prototype: host (others: --join ADDRESS)
    python main.py --debug      debug keys: F5 skip step, F6 next day, F7 go to objective,
                                F8 toggle Chuck's eyes, F9 print position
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
    # multiplayer prototype: see MULTIPLAYER.md
    ap.add_argument("--host", action="store_true", help="multiplayer (prototype): host a game others can join")
    ap.add_argument("--join", default=None, metavar="ADDRESS", help="multiplayer (prototype): join a host, e.g. 192.168.1.20")
    ap.add_argument("--port", type=int, default=None, help="multiplayer port (default 47474)")
    ap.add_argument("--name", default=None, help="multiplayer: the name over your cow")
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
