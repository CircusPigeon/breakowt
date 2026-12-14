# Co-op mode

A separate mode for two to four players on the same network. Single-player is untouched: none of this runs
unless you pick **Co-op** on the title screen (or start with `--coop-host` / `--coop-join`).

## Starting

- **Host:** title screen → Co-op → Host a co-op game. Your address shows on screen while you wait.
- **Join:** title screen → Co-op → Join a co-op game, type the host's address, Enter.
- Or from a terminal: `python main.py --coop-host` and `python main.py --coop-join 192.168.1.20`
  (`--port 47474` and `--name Bessie` are optional).

The game starts once a second cow has joined. Press Esc twice to leave.

## Testing alone

`python main.py --coop-solo --windowed` (or title screen → Co-op → Practice alone) plays the co-op levels on
one computer with two cows, both yours:

- **Tab** swaps which cow you're in. The other one stays exactly where it is, so it keeps holding a plate,
  the breaker or the lever, and stays up in the loft or on the lookout.
- **F** makes the other cow follow a couple of metres behind you, along the way you walked (for carrying the
  plank together); F again and it stays put. It has to be within 8 m when you press F.
- **G** makes the other cow moo where it stands (to lure Chuck from there).

Chuck sees and catches the other cow too, so leave it somewhere safe.

## The levels

Same farm, same Chuck. The story cows and the herd sit out, except Moocrates, who meets you at the start
of each level with a line about what to do. Everyone shares one score: points for each step, a time bonus
for each level, and 75 off each time Chuck catches someone (that cow goes back to the start).

1. **Wire Cutters** (morning). Two latches far apart open the pasture gate, but only if both are held at
   the same moment. The bolt cutters are in the tool shed, whose door only stays open while someone stands
   on the plate outside it, in sight of Chuck's round. The south fence is electric: it's only off while one
   cow stands on the breaker by the barn, and it comes back on a second and a half after she steps off.
   Cutting a live wire zaps you (lost progress, and Chuck hears it). So one cow holds the breaker and moos
   Chuck away when he heads for the cutter; the cutter snips only while the breaker is held, and both have
   to leave their posts when Chuck comes close. Out through the hole.
2. **Hay Loft** (noon). The loft ramp is boarded up, so one cow braces on the plate under the loft and
   gives the other a leg up. Up there are four bales; each one shoved over lands with a thump that brings
   Chuck to look, and a bale he finds lying around he takes back (lose two and the level starts over).
   Carry three of them one at a time (slowly) to the east fence while Chuck walks his round past the
   farmhouse, stack them into steps, and hop over.
3. **Lights Out** (night). Chuck has no torch and you can't see him in the dark unless he's close. First two
   cows carry a plank together (it won't move for one) to bridge the cattle grid. Then one cow climbs the
   hay stack lookout by the grid, which shows Chuck to everyone, while the other sneaks round to the gate
   lever east of the gate. The lever takes four seconds to clunk, and the gate springs shut 15 seconds
   later, so the lookout has to call it while Chuck is on the far side and start down before it opens.
   Everyone has to be through before it shuts.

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
- `tools/solocheck.py`: the solo test mode (swap, follow, the leg up, the plank):
  `xvfb-run -a python tools/solocheck.py SHOT_DIR`.
