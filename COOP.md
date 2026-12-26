# Co-op mode

A separate mode for two to four players, on the same Wi-Fi or from different places (see Playing from different
places). Single-player is untouched: none of this runs
unless you pick **Co-op** on the title screen (or start with `--coop-host` / `--coop-join`).

## Starting

Title screen → Co-op → **Everybody Out** (the whole farm, one night), **The six levels** (from level 1) or **Level select** (any of
them), then how to play it:

- **Host a game:** a join code shows on screen while you wait: four letters for somebody on the same Wi-Fi (`K7QM`), seven for
  anybody else (`7K2-Q9XM`).
- **Join a game:** type the host's join code (or their address), Enter. You play whichever level the host picked.
- **On Steam:** host, then press I (or Esc, Invite friends) and pick who to ask. Whoever's asked finds "Join your-name's game" at the top
  of the Co-op page, or says yes in Steam. No code, and routers don't come into it. Only in a copy from Steam: STEAM.md.
- **Single player (play both cows):** see Testing alone below.
- Or from a terminal: `python main.py --coop-host` and `python main.py --coop-join 192.168.1.20`
  (`--port 47474` and `--name Bessie` are optional).

The game starts once a second cow has joined. Each level opens on a black title card, as single player's days do.
The bottom-left corner reminds you of the main keys; Esc opens the menu (Settings, Restart level for the host,
Leave co-op) with the full controls under it, laid out as in single player's pause menu.

## Playing from different places

Co-op is one UDP port on the host (47474). When you host, the game asks your router to forward that port to
you, the way game consoles do: UPnP first, then NAT-PMP/PCP. Nothing goes through any server on the internet.

- **"Join code from anywhere else":** the router agreed. The join code holds your public address; send it to your friend.
  (On the same Wi-Fi, use the second code shown: many routers won't loop the public address back inside.)
  The forward is taken off the router again when you leave co-op or quit the game.
- **"Friends farther off can't get in here":** the router has UPnP and NAT-PMP switched off, or your internet provider shares one public
  address between customers (then no router setting helps). Either forward UDP port 47474 to the host computer
  by hand in the router's settings, or both install Tailscale and join the host's Tailscale address.
- Everybody needs the same version of the game. Most typos in a code are caught, and one that isn't finds nobody at home. A port of your own
  (`--port`) makes the code longer, twelve letters.

## Testing alone

`python main.py --coop-solo --windowed` (or title screen → Co-op → pick the level → Single player) plays the co-op levels on
one computer with two cows, both yours. Add `--coop-level 3` to start on a later level from
the terminal, or `--coop-level 0` for Everybody Out; the host's choice is where everyone starts:

- **X** swaps which cow you're in. The other one stays exactly where it is, so it keeps holding a plate,
  the breaker or the lever, and stays up in the loft or on the lookout.
- **F** makes the other cow follow a couple of metres behind you, along the way you walked (for carrying the
  plank together); F again and it stays put. It has to be within 8 m when you press F.
- **N** makes the other cow moo where it stands (to lure Chuck from there).

Chuck sees and catches the other cow too, so leave it somewhere safe.

## Everybody Out

The whole farm, one night, and all forty-two of the herd in the pasture. The truck comes in twelve minutes, and how many of them are out by
then is the score (your most is kept, for co-op and for practising alone). There's no order to do anything in, and nobody says what to do
beyond that. If all of you walk off and stay off for ten seconds, the night's over there and then. Afterwards it's another night, with
the tools and Chuck's round somewhere else (`NIGHTS`).

- **The herd follows whoever's mooing** (`herdmind.py`): everyone in earshot of a moo comes along behind her, the way she went, for about
  twenty-five seconds after her last one. They keep out of each other, step aside for a cow walking at them, and bolt from a headbutt, a crash, the
  tractor, or Chuck at a run. One he finds out in the yard he sends home.
- **Three ways off the farm**, and any of them will do: cut the south fence (four snips, with the cutters), lay three bales by the broken fence
  in the east, or go out of the main gate. That needs two bales on the cattle grid, and a cow on the lever; or somebody drives the tractor through
  it. There are four bales. The tractor goes out through the barn doors, open or not.
- **Chuck mends whatever they last went out by**, when it's been quiet for a bit.
- **Caught**, you're not put back at the start: he ropes you and walks you home, telling you about it. Until he gets there anyone can butt him off his
  feet, butt you loose, or make a noise he has to go and look at.
- **A headbutt** (left click) works on the pasture gate, the shed door, the barn's side door, the herd, hens, buckets, Chuck and each other.
- **Space beside a cow** gets you up on her back, a friend's or one of the herd's, and you go where she goes (`coopride.py`). Hop from up there
  and you clear a fence, or land on the next one. A doorway has you off. If you're out and on your own, the loading ramp by the main gate goes up
  and over the fence and back in.
- **Hens**: E picks one up, Q throws her, and Chuck can't leave a squawking hen alone. Thrown at him, she sits on his hat till he gets her off.

Everything about it is in `coopherd.py`, with the tractor in `cooptractor.py`. The host runs the herd and sends where they all are in a packet of
its own (six bytes a cow, `herdmind.pack`).

## How a level opens

After its title, a few shots of the farm (`coopintro.py`), ten to eighteen seconds of them: where the way out is and what's in the way of it,
with Moocrates talking. What to do first he tells you once you're standing there. Space, Enter or Esc skips it, for everybody. You get it once a
game: restarting the level goes straight in.

## The levels

Same farm, same Chuck. Every level starts in with the herd, all but the last, and you start out looking at Moocrates,
who opens each one with a line or two about what to do. He's always by the oak, and Epicowrus is always in his hay bale
hideout at the west end of the pasture. The other philosophers are about too, where they stand in the story (two are up
at night): go up to one and press E if you'd like an argument. None of it is needed to get out, though Moothagoras has a different half of his
for each of you. Part of the herd grazes the pasture by day and lies in the cowshed stalls at
night, as scenery. There's no score: just the level timer. If Chuck catches someone, that cow goes back to the
start.

Each one gets out a different way: level 1 is timing, level 2 is weight, level 3 is steering what you can't see, level 4
is passing for Chuck, level 5 is noise, level 6 is passing for a truck.

1. **Wire Cutters** (morning). You start shut in the cowshed: the doors are barred inside, with the bar and
   the bolt side by side where they meet, so one cow lifts the bar while the other slides the bolt. The
   pasture gate is barred at two posts far apart; each bar lifts while a cow leans her head on it, and both
   have to be up at the same moment. The bolt cutters are in the tool shed, whose door only stays open while
   someone stands on the plate outside it, in sight of Chuck's round. The cutters hang on a pegboard on the shed's
   back wall, their outline painted round them; E takes them, and the cow carrying them sees them in her mouth.
   Chuck's round takes him toward the pasture gate, where he stops and looks: if it's standing open he walks
   over and shuts it, and cows coming out of it while he's there are in plain view. The south fence (past the far end of the
   dirt yard, where a red rag is tied to a post) is electric: it's only
   off while one cow stands on the breaker button in the middle of the dirt yard, and it comes back on a second and a half after she steps off.
   Cutting a live wire zaps you (lost progress, and Chuck hears it). So one cow holds the breaker and moos
   Chuck away when he heads for the cutter; the cutter snips only while the breaker is held (seven seconds of it). Out through the hole.
2. **Hay Loft** (noon). You start in the pasture. Chuck padlocked the gate after level 1, but only shoved his
   old hay feeder into the gap under the wire. It's too heavy for one cow: both shove it out into the yard
   (it scrapes, and Chuck hears it). Then the barn: the loft ramp is boarded up, so one cow braces on the plate
   under the loft and gives the other a leg up. The loft's four bales sit in two rows facing the gap in the
   railing, one each side of the tractor below: walk into a row from behind and it slides; past the edge a bale
   tips over and falls to the floor, with a thump that brings Chuck to look. A bale he finds lying around he
   takes back (four bales, three needed: lose two and the level starts over). E picks a bale up off the ground
   and puts it down again in front of you, anywhere; she carries it low on her back, out of her own view.
   Past the silo one stretch of the farm's outer fence has given way (snapped top rail, sagging middle rail,
   a leaning post): see-through bales against it show where the steps go, and E there lays the next one.
   Three make steps, and the last one goes on top: a cow has to be up there for the other to hand it to (an extra job for
   level 2, which was the easy one). Then up and over. Chuck's round takes him round the farmhouse and then over to the
   barn's back wall, where he stops a while; from the house's front corner he can see the broken fence. A cow up on the feed sacks by the silo makes Chuck's name tag show through the house
   and the barn (just the name, not him), for everyone.
3. **The Hay Run** (a grey afternoon). The pasture gate's been left open, and so has the barn's side door. In the barn is
   Chuck's tractor, loaded for Dale and stacked so high that whoever drives it can't see out. One cow takes the wheel; the other lies on top of the load, where she can see
   everything and touch nothing. It won't start: she shoves from behind while the driver drops the clutch at the right
   moment. Then through the barn doors, up the drive between the milk churns and out of the main gate at a run. The
   lookout stamps (WASD: left, right, go, whoa) and the driver feels it through the hay, on the side it came from. When Chuck looks
   up she lies flat (C) and it's only his tractor; standing, she's a cow on his hay. A bump throws her off if she's
   up. Nothing hit at all is a Moo-dal.
4. **Tall, Dark and Bovine** (sunset). Out of the pasture, round to Chuck's back door, and out of the main gate as Chuck. He's in the bath, singing, and while he sings
   he can't hear a thing; when he stops, stop. His boots are outside the bathroom door (hooves go through a cattle grid,
   boots don't). His coat and good hat are on a peg no cow can reach, so one stands on the other. In the coat, the one
   underneath walks and sees only the lining, and the one on top sees and can't walk: she stamps. Ten seconds after
   the coat leaves the house Chuck comes after it in his underwear, catches it up and takes it for a mirror: whatever
   way he steps, step to the same side, four times (a third mistake and he wants his coat back). At the gate Dale asks three
   things Chuck would know. Only the top cow can hear him, and only the ones inside can read Chuck's note about him: she
   stamps which corner of the note, they kick out the number (Space), and she says it (E). Two wrong and he
   shouts for Chuck. With three or four cows, they all go in the one coat.
5. **Lights Out** (night). Penned in the pasture, the gate barred on the yard side where no cow inside can
   reach. By the water butt on the east fence one cow braces and the other walks into her and climbs over on
   her back (a leg up over the fence: no other level gets out of its pen this way). The cow outside goes round
   to the pasture gate and lifts the drop bar out of its brackets (E); it drops in the grass and the gate swings
   open for the other. Practising alone: brace with one cow, X, walk the other into her. Then two cows carry a plank together to bridge the cattle
   grid. One cow climbs the hay stack lookout by the grid, which shows Chuck to everyone, while the other
   sneaks round to the gate lever, under the yard light along the fence from the gate. The lever takes four seconds to clunk, and the gate
   springs shut 15 seconds later. The yard light over the lever is on, and Chuck sees anyone under it from
   across the yard; holding the fuse box on the farmhouse wall facing the silo for two seconds pops it, but the bang
   brings Chuck over to look.
6. **The Truck** (night). You two have got out five times today, so tonight he's shut you in the processing plant, in the
   pen by the big door, and the truck comes at dawn (nine minutes). The back door (under the EXIT sign) only unlocks in
   the event of an incident, and the board on the wall says there hasn't been one for 4,212 days. So have one. The
   emergency cord hangs at the far end of the line of hooks, too high for a cow, unless she's hanging up. Push the
   trolley along its groove till it clicks in under the hooks and one cow can hop up on it and take a hook in her teeth
   (E). The other stands on the pedal, and the line runs while she's on it. The one on the hook gets her legs up (C) to
   clear the pen's fence, but can't hold them there long. Next comes the GRADE A press: she can't see its light from
   there, the one on the pedal can, and steps off to stop her short of it and back on once it's gone in. Then she pulls
   the cord as she goes by (E). The bell rings, the board goes back to 0, and the pen's gate and the back door both open
   and stay open, so the cow on the pedal just walks out. If the fence, the press or the end of the line has her off,
   she's not hurt: the pen's gate undoes from the outside, and she can go round again.
   Chuck heard the bell, and comes running from wherever he is. And that's only the way out of the plant: he's
   mended the hole in the south fence, and he opens the main gate for nobody but the truck. So be the truck. There are
   two lanterns, one on Chuck's porch in the northeast and one Moogenes has in the northwest, and he'll want to know
   what it's for. A lit lantern shows a cow up from right across the yard, unless she sneaks with it under her
   chin; caught, she drops it there. Then at the main gate the two stand side by side facing it, a little apart and still:
   headlights. Moo at the same moment: a horn. Chuck comes to let the truck in, and can't make anybody out behind the
   lights as long as they stay up and level (let them wander for a second and he isn't so sure any more). The gate
   opens, he walks up to say hello, and by then you should be going. If the truck comes first, you're back in the plant.

After the last level there's an ending: dawn, the truck rolls in through the main gate for an empty farm, Chuck
looks round and works it out, and your cows walk out of the gate and off up the road past the Freedom sign.

## Cameras

More than one thing to stay unseen from. A security camera on a post sweeps slowly side to side with its own
cone on the ground (the same look as Chuck's, pale blue), narrower (50 degrees) and shorter (22 m) than him, and
blocked by walls the same way. A cow in view for about a second (two seconds crouched) trips it: a siren,
and Chuck hears it from anywhere on the farm and comes to look where that cow was. It doesn't catch you
itself, and it rests for ten seconds after.

- Level 5: one camera on the main gate's west post, watching the cattle grid (a narrow sweep, so nobody
  crosses unseen). It runs off the farmhouse fuse box like the yard light, so it has to be shut off: one cow
  pops the fuse box (and Chuck comes to see why) while the other waits by the plank. If it does go off, the
  alarm slams the gate shut as well.
- Level 6: one on the plant's south-east corner and one on a pole by the track, sweeping out of step.
- A moo within 32 m turns a camera to the sound for five seconds. Its reach is 22 m, so a cow can moo from
  just outside it and pull the camera off the other cow.
- The host runs the sweeps and trips (`CAMS`, `_host_cams`) and sends each camera's angle and state as `cm`
  in the game block; every copy draws them (`_show_cams`).

## Help in the game

- Each level opens with its title alone, then Moocrates' two short lines, one after the other; each clears by
  itself. E next to him gives the step you're on, as H does; ask again and he has a question for you instead.
- Top left is short: the level's name and goal, the last thing done, ticked, and what there is to do now. One font, two
  colours. Every step says where it is, by what you can see (the little tool shed, the red ribbon)
  and by the compass in the top-right corner, whose letters turn with the camera; the notch on top is the way you're facing.
  A step you're back on (the pasture gate Chuck shut behind you) shows again.
- Tab (or J) has the rest: the plan from start to finish, how to do the step you're on, everything done so far, and the map,
  with the level's places named on it. In a step's text, what comes after the first colon is the how, and only shows there.
- A small yellow marker sits over where the current step happens once you're a few steps from it, on a building's way in
  rather than on what's inside. It's drawn on the screen, so it's the same size from anywhere and never goes into a wall; when
  it's behind you, a yellow dot on the compass says which way to turn (`marker.py`).
- **T** points at whatever you're looking at: everybody gets a marker there in your coat's colour with your name on it, for seven
  seconds. **G** puts down what you're carrying (the wire cutters, a bale, or whatever's in your mouth) for somebody else to pick
  up with E. (`coopshare.py`: what's lying about is the host's.)
- The spots to stand on are trampled patches; what they work moves when someone's there (a gate bar lifts,
  the shed door opens, the breaker's lamp goes green, the lever swings). A spot counts from a little farther
  out than its ring (the rings mark where to go; you don't have to line up on them). H lights the current
  step's rings only, one per cow where it takes two, for 25 seconds; standing in one lights it, hint or not. Standing on one, a line under the crosshair says what it's doing right now ("The shed door's
  open while you stand here"); stepping off one that only works while held says what that undid ("The shed
  door swung shut"), unless the other cow is still holding it.
- Crouch (C) belongs to each cow: in single player, a cow you crouched stays down when you swap to the other.
- Level 1's shed button has hay stacked two high round it (a wall to the east, a row across the north end and a
  row to the south-west), so a cow holding the door is out of Chuck's sight on his round past the shed and when he
  checks the pasture gate; the cows get in from the south or the west, and she can still be seen from the south,
  where he comes up from the fence.
- Chuck: by day he sees anything in his line of sight up to 55 m (barns, hay, sheds and walls block him); the
  farther off you are, the longer he takes to make you out. The wedge on the ground is bright out to 20 m, where
  he spots you fast, and fades out to his full range. At night he sees 8.5 m (16 m with a torch).
  He hears moos up to 42 m, wire snips 26 m, a zap 32 m, a falling bale 60 m, and the hens
  80 m; through a wall a sound carries half as far. Crouched (C) and keeping still, you are much harder to make out
  from far off. He walks over to look. Edges of the screen go red while he's
  making you out, and throb in a chase.
- Walking is quiet. Gallop for more than 1.6 seconds and your bell starts ringing, which Chuck hears from 28 m
  on level 1, 22 m on levels 2 to 4, 36 m on level 5 (the night is quiet) and 18 m on level 6.
- Bushes and hay bales are cover: a cow inside a bush is hidden from Chuck and the cameras.
- E picks things up (rocks and a few things from the story lying about) and Q throws them. Chuck goes to
  look where they land, and runs if it's more than 35 m off. How far he hears each one: the squeaky rubber
  chicken 150 m (right across the farm), the tin can 70, the cowbell 60, a bottle 50, his boot or shoes 35, a
  rock 16, an egg 9, and some get a reaction of their own: a bottle smashes and he sweeps up the glass,
  his boot or bowling shoes he takes home, a cowbell sends him hunting for a loose cow, an egg that hits him
  blinds him for a few seconds. Hitting a hen gets him running to her for longer. E on a bucket or trash can
  knocks it over. If he sees the pasture gate standing open, he walks over and shuts it; after that one cow at the gate,
  on either side, lifts it again. He never follows a cow off the farm, and the main gate's spring waits while
  anyone stands in the gateway.
- Level 1 also has the hen house (between the cowshed and the main gate): kick its door and the hens keep Chuck busy for a while.
- H: Moocrates moos the current step at you from across the farm (a line at the bottom of the screen) and that
  step's rings light up. You don't have to walk over to him. If nobody makes progress for a minute, or Chuck
  catches cows twice, he offers it by himself.
- Esc, Restart level: back to the start of the level (the cows, the catches on it, the bales, the gates,
  Chuck and the clock). Online only the host has it, and it restarts the level for everyone.
- A cow Chuck catches goes back to the start alone; what you've opened stays open, level 6's pen and back door too, so
  she can always walk out again.

## How it works

The host runs everything that matters (the level, Chuck, the plank, the timer) and sends one small block
of game state about 20 times a second; every copy of the game, the host's included, draws the farm from
that block. The words (the checklist and the notes under it) are too long for that block, so they go in a
packet of their own four times a second, and straight away when they change; a guest sees them whole. Guests
only send their cow's position and how many times they've mooed.

Places that come 20 times a second look jerky if you slide towards the newest, so everything that moves on somebody else's
computer (the other cows, Chuck for a guest, a tractor you aren't driving) goes through `netproto.Glide`: it's drawn where it
was a tenth of a second ago, between the two places either side of then. Something two cows hold, like the plank, is drawn
from where those two are on your screen, not from the host's block.

- `breakowt/coop.py`: the game itself, co-op Chuck, Moocrates, and levels 1, 2, 5 and 6. `ORDER` is the order they're
  played in; a level keeps its place in `LEVELS` for good, since best times and the tools go by it.
- `breakowt/cooplevel.py`: what a level with a file of its own can answer (`OwnLevel`), and stamping. `coophay.py` and
  `coopcoat.py` are levels 3 and 4. To add one: write the class, put it in the `OWN` loop in coop.py and its number in `ORDER`.
- `breakowt/coopherd.py`: Everybody Out (above); `herdmind.py` is how a herd thinks and has no game code in it, `coopride.py` is standing on each
  other, and `cooptractor.py` the tractor, which level 3 uses too. It's in `LEVELS`, but not in `ORDER`.
- `breakowt/coopintro.py`: how each level opens. The words are the first boxes of the level's own `line`, so nothing's said twice (`SAID` is how many).
- `breakowt/cooptally.py`: the co-op Moo-dals and best times, counted by each copy for its own player.
- `breakowt/netproto.py`: the UDP protocol (no game code; tested in `tools/test_net.py`).
- `breakowt/net.py`: draws the other players' cows. `breakowt/coopshare.py`: pointing, and putting things down for each other.
- `tools/leakcheck.py [levels]`: nobody gets off the farm except by the way out, on foot, by hopping, or by having a bale laid on her.
- `tools/coopcheck.py`: two real copies of the game, a host and a guest, play every level with bots
  and take screenshots: `xvfb-run -a python tools/coopcheck.py SHOT_DIR`. `COOPCHECK_LEVEL` starts at a level and
  `COOPCHECK_UNTIL` stops when another begins (both by place in `LEVELS`, not the number a player sees).
- `tools/herdcheck.py PART`: Everybody Out with the keys, a part at a time (each way out, the rope, the ending, standing on each other, the hens).
  `tools/herdnet.py [herd|things|opening]`: the same between two real copies, and a level's opening. `tools/test_herdmind.py`: the herd by itself.
- `tools/introcheck.py [DIR] [LEVELS]`: the openings, with a picture of every shot. The other checks go without them (`BREAKOWT_OPENINGS=0`, set in
  `harness.boot`).
- `tools/haycheck.py`, `tools/coatcheck.py`: levels 3 and 4 rule by rule, about a minute each.
- `breakowt/netfind.py`: join codes and asking the router to forward the port (tested against a fake router
  in `tools/test_netfind.py`).
- `tools/standcues.py`: crouch per cow, the line for every stand-here spot, the shed hay, how far he hears.
- `tools/chuckpaths.py`: Chuck's paths on every level steer round the level's own props (hay, fences) that the
  farm's nav graph doesn't know about, and he walks back to his round from the hay's corner.
- `tools/bumpcheck.py`: walking into buckets and trash cans knocks them over (sneaking doesn't), both modes; walking into
  the other cow; the first cow out's bit of hill to wait on; out of breath; the herd galloping off once a level's cleared.
- `tools/groundcheck.py`: the painted paths are where they sound like dirt, the hills outside are solid, no snow.
- `tools/stepcheck.py [OUT] [1,2,3,4,r]`: every level step by step: the checklist, H's rings, catches, the sent-back cow, X,
  Restart level, and that every block the host sends fits its packet with no words cut short.
- `tools/coopjoin.py [--levels 1]`: a real host and guest on every level, from the menus: the level, music, Chuck, items,
  catches, the guest's checklist, and pointing and handing a boot over both ways.
- `tools/solocheck.py`: the solo test mode (swap, follow, the leg up, the plank):
  `xvfb-run -a python tools/solocheck.py SHOT_DIR`.
- `tools/uicheck.py [W H]`: the HUD, menus and title cards in both modes: the compass (turning with
  the camera), the top-right counter and toasts under it, key hints and controls lists against the input
  handlers (each listed key pressed), no Quit game / Moo-dals on the pause menus, the black level card, and no
  text off screen or overlapping. Run at 1280 720 and 960 540. `tools/uitour.py OUT [W H]` takes screenshots of
  every screen for looking over by eye.
