# Co-op mode

A separate mode for two to four players on the same network. Single-player is untouched: none of this runs
unless you pick **Co-op** on the title screen (or start with `--coop-host` / `--coop-join`).

## Starting

- **Host:** title screen → Co-op → Host a co-op game. Your address shows on screen while you wait.
- **Join:** title screen → Co-op → Join a co-op game, type the host's address, Enter.
- Or from a terminal: `python main.py --coop-host` and `python main.py --coop-join 192.168.1.20`
  (`--port 47474` and `--name Bessie` are optional).

The game starts once a second cow has joined. Esc opens the menu (the controls, Settings, Leave co-op).

## Testing alone

`python main.py --coop-solo --windowed` (or title screen → Co-op → Practice alone) plays the co-op levels on
one computer with two cows, both yours. Add `--coop-level 3` (or use Co-op → Level select) to start on a later
level; the host's choice is where everyone starts:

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

1. **Wire Cutters** (morning). You start shut in the cowshed: the doors are barred inside, with the bar at
   the west end and the bolt at the east end, so one cow lifts the bar while the other slides the bolt. The pasture gate is barred at two posts far apart; each bar lifts while a cow
   leans her head on it, and both have to be up at the same moment. The bolt cutters are in the tool shed, whose door only stays open while someone stands
   on the plate outside it, in sight of Chuck's round. The south fence is electric: it's only off while one
   cow stands on the breaker by the barn, and it comes back on a second and a half after she steps off.
   Cutting a live wire zaps you (lost progress, and Chuck hears it). So one cow holds the breaker and moos
   Chuck away when he heads for the cutter; the cutter snips only while the breaker is held, and both have
   to leave their posts when Chuck comes close. Out through the hole.
2. **Hay Loft** (noon). The loft ramp is boarded up, so one cow braces on the plate under the loft and
   gives the other a leg up. Up there are four bales; each one shoved over lands with a thump that brings
   Chuck to look, and a bale he finds lying around he takes back (lose two and the level starts over).
   Carry three of them one at a time (slowly) to the east fence while Chuck walks his round past the
   farmhouse, stack them into steps, and hop over. A cow up on the feed sacks by the silo makes Chuck's
   name tag show through the house and the barn (just the name, not him), for everyone.
3. **Lights Out** (night). Chuck has no torch and you can't see him in the dark unless he's close. First two
   cows carry a plank together (it won't move for one) to bridge the cattle grid. Then one cow climbs the
   hay stack lookout by the grid, which shows Chuck to everyone, while the other sneaks round to the gate
   lever east of the gate. The lever takes four seconds to clunk, and the gate springs shut 15 seconds
   later, so the lookout has to call it while Chuck is on the far side and start down before it opens.
   Everyone has to be through before it shuts. The yard light over the lever is on, and Chuck sees anyone
   under it from across the yard; holding the fuse box on the farmhouse's west wall for two seconds pops
   it, but the bang brings Chuck over to look.
4. **The Truck** (night). Shut in the processing plant, and the truck comes at dawn (seven minutes). The
   back door only opens while a cow leans on its push bar inside, so one holds it and the other slips out
   and holds the wedge lever beside the door for three seconds, which props it open for good (Chuck hears
   that). Chuck has his torch tonight: he sees a long way straight ahead and little to the sides. Wait
   behind the plant till it's pointed away, then everyone out through the hole cut in the south fence on
   level 1. If the truck comes first, you're back in the plant.

After level 4 there's an ending: dawn, the truck rolls in through the main gate for an empty farm, Chuck
looks round and works it out, and your cows walk out of the gate and off up the road past the Freedom sign.

## Cameras

More than one thing to stay unseen from. A security camera on a post sweeps slowly side to side with its own
cone on the ground (the same look as Chuck's, pale blue), narrower (50 degrees) and shorter (22 m) than him, and
blocked by walls the same way. A cow in view for about a second (two seconds crouched) trips it: a siren, -25,
and Chuck hears it from anywhere on the farm and comes to look where that cow was. It doesn't catch you
itself, and it rests for ten seconds after.

- Level 3: one camera on the main gate's west post, watching the cattle grid (a narrow sweep, so nobody
  crosses unseen). It runs off the farmhouse fuse box like the yard light, so it has to be shut off: one cow
  pops the fuse box (and Chuck comes to see why) while the other waits by the plank. If it does go off, the
  alarm slams the gate shut as well.
- Level 4: one on the plant's south-east corner and one on a pole by the track, sweeping out of step.
- A moo within 32 m turns a camera to the sound for five seconds. Its reach is 22 m, so a cow can moo from
  just outside it and pull the camera off the other cow.
- The host runs the sweeps and trips (`CAMS`, `_host_cams`) and sends each camera's angle and state as `cm`
  in the game block; every copy draws them (`_show_cams`).

## Help in the game

- Each level opens with a card and Moocrates' line; E next to him says it again.
- The checklist (top left) shows each step and its progress.
- The spots to stand on are trampled patches; what they work moves when someone's there (a gate bar lifts,
  the shed door opens, the breaker's lamp goes green, the lever swings).
- Chuck: by day he sees anything in his line of sight up to 55 m (barns, hay, sheds and walls block him); the
  farther off you are, the longer he takes to make you out. The wedge on the ground is bright out to 20 m, where
  he spots you fast, and fades out to his full range. At night he sees 8.5 m (16 m with a torch).
  He hears moos up to 42 m, a galloping cow 15 m, wire snips 26 m, a zap 32 m, a falling bale 60 m, and the hens
  80 m; through a wall a sound carries half as far. Crouched (C) and keeping still, you are much harder to make out
  from far off. He walks over to look. Edges of the screen go red while he's
  making you out, and throb in a chase.
- Level 1 also has the hen house (in the northwest yard, between the cowshed and the main gate): kick its door and the hens keep Chuck busy for a while.
- H shows a one-line hint. If nobody makes progress for a minute, or Chuck catches cows twice, Moocrates
  offers a hint by himself.

## How it works

The host runs everything that matters (the level, Chuck, the plank, the score) and sends one small block
of game state about 20 times a second; every copy of the game, the host's included, draws the farm from
that block. Guests only send their cow's position and how many times they've mooed.

- `breakowt/coop.py`: the levels, co-op Chuck, the props, Moocrates.
- `breakowt/netproto.py`: the UDP protocol (no game code; tested in `tools/test_net.py`).
- `breakowt/net.py`: draws the other players' cows.
- `tools/coopcheck.py`: two real copies of the game, a host and a guest, play all four levels with bots
  and take screenshots: `xvfb-run -a python tools/coopcheck.py SHOT_DIR`.
- `tools/solocheck.py`: the solo test mode (swap, follow, the leg up, the plank):
  `xvfb-run -a python tools/solocheck.py SHOT_DIR`.
