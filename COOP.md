# Co-op mode

A separate mode for two to four players on the same network. Single-player is untouched: none of this runs
unless you pick **Co-op** on the title screen (or start with `--coop-host` / `--coop-join`).

## Starting

- **Host:** title screen → Co-op → Host a co-op game. Your address shows on screen while you wait.
- **Join:** title screen → Co-op → Join a co-op game, type the host's address, Enter.
- Or from a terminal: `python main.py --coop-host` and `python main.py --coop-join 192.168.1.20`
  (`--port 47474` and `--name Bessie` are optional).

The game starts once a second cow has joined. Press Esc twice to leave.

## The levels

Same farm, same Chuck. The story cows and the herd sit out, except Moocrates, who meets you at the start
of each level with a line about what to do. Everyone shares one score: points for each step, a time bonus
for each level, and 75 off each time Chuck catches someone (that cow goes back to the start).

1. **Two Keys** (morning). The pasture gate has two latches far apart, and both have to be held down at
   the same moment. Then everyone walks out past the flag.
2. **Decoy** (noon). Chuck guards three feed sacks. A moo makes him walk over to look, so one cow moos
   from far off while another steals the sacks, one at a time, to the cart. Get caught with a sack and it
   goes back on the pile.
3. **Over the Grid** (night). Chuck walks a loop with his torch. One cow holds the gate lever east of the
   yard, then two cows carry a plank together (it won't move for one) to bridge the cattle grid. Then
   everyone walks out.

## Help in the game

- Each level opens with a card and Moocrates' line; E next to him says it again.
- The checklist (top left) shows each step and its progress.
- The plates to stand on glow when someone's on them; Chuck shows ? and ! over his head, and the meter
  shows how close he is to spotting you.
- H shows a one-line hint. If nobody makes progress for a minute, or Chuck catches cows twice, Moocrates
  offers a hint by himself.

## How it works

The host runs everything that matters (the level, Chuck, the plank, the score) and sends one small block
of game state about 20 times a second; every copy of the game, the host's included, draws the farm from
that block. Guests only send their cow's position and how many times they've mooed.

- `breakowt/coop.py`: the levels, co-op Chuck, the props, Moocrates.
- `breakowt/netproto.py`: the UDP protocol (no game code; tested in `tools/test_net.py`).
- `breakowt/net.py`: draws the other players' cows.
- `tools/coopcheck.py`: two real copies of the game, a host and a guest, play all three levels with bots
  and take screenshots: `xvfb-run -a python tools/coopcheck.py SHOT_DIR`.
