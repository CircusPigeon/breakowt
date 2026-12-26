# Handoff notes (for a future Claude Code session)

`docs/DESIGN.md` is the original story/mechanics spec; the cast and many scenes have changed since (see the
rounds below, newest first). This file tracks what the game is now.

## Stack
- Python 3.13, Ursina 8.3 (Panda3D 1.10.16), numpy, scipy, Pillow (`requirements.txt`; Ursina 8.3 needs
  Python 3.12+). `README.md` is the player-facing download/install/controls guide. Keep its controls table
  in step with `Game.input` when keys change.
- All audio, textures and fonts are generated procedurally on first run (about a minute, with a
  progress bar) into `Documents/My Games/BREAKOWT/generated/` (falls back to `~/.breakowt/`).
  Saves (`saves/`) and F12 screenshots (`screenshots/`) live next to it. Bump `TEX_VERSION` in
  `texgen.py` or `AUDIO_VERSION` in `synth.py` to force a regenerate.
- Windows at 200% display scaling: the process is made DPI-aware *before* `Ursina()` is created, and the
  window is opened at its final size (`breakowt/engine/boot.py`). Not testable in the Linux cloud
  container, so check it on the real machine.
- The player's machine: Windows 11 on a Snapdragon X (ARM64) laptop with a Qualcomm Adreno X1-85 GPU,
  2880x1920 panel at 200%. `python` is the Microsoft Store build (x64, runs under emulation). Graphics
  driver quirks here don't show up in the cloud's software renderer, so rendering changes need a run on
  this machine (see Testing).
- Repo: github.com/CircusPigeon/breakowt (public; renamed from cow_game, and GitHub redirects the
  old URL). The local checkout is Coding/Breakowt (it was Coding/Cow Game). Work has happened both in a
  cloud session (branch `claude/upbeat-allen-m6ufzp`) and locally on `main`; they're linear, and `main`
  was fast-forwarded to the branch. Run `git fetch --all` and compare branches before starting.

## Status
- [x] Audio synthesis (`breakowt/synth.py`)
- [x] Texture generation (`breakowt/texgen.py`)
- [x] Engine core: shader (wind sway, AO, water, shadow-mapped sun, tonemap), mesh builder, physics,
      audio manager, script runner
- [x] World + models
- [x] Player controller, interaction, inventory
- [x] Farmer AI (patrol, vision, noise, caught)
- [x] NPC cows (friends + herd, escort)
- [x] UI (HUD, dialogue, menus, documents, keypad, password, map, shop, settings)
- [x] Story days 1–7 (`days.py`), side quests, shop (`story.py`)
- [x] Combat (Cluckydides the rooster, Chuck boss), tractor driving (`combat.py`, `vehicle.py`)
- [x] Ending + epilogue cards (the player asked for no credits roll)
- [x] Automated walkthrough test: every day passes (`tools/walkthrough.py`)

### Steam invites, Dec 25 (merged to main on his yes, after 1.4 was built: they aren't in 1.4)
Ethan: "build the steam invites". [STEAM.md](STEAM.md) says how it's put together, what he has to do before it can go out, and how to try the real one.
- **It has never talked to the real Steam.** Valve's library isn't on this machine and it's his account and his agreement, so everything's been against
  `tools/fakesteam.py`, which hands `steamlink.py` real C function pointers and Valve's own layouts. Those came from compiling the SDK's headers with gcc for
  both packings (Windows 8, Mac 4: `LobbyCreated_t`, `LobbyEnter_t` and `CallbackMsg_t` differ), and all 32 functions were compared with its declarations.
- `steamlink.Line` is a UDP socket as far as `NetCore` can tell, its addresses ("steam", who); a host has `Both`. **An address on Steam comes back**: a UDP
  guest who rejoins has a new port, a Steam one has the same ID, so a second hello starts their count of packets again, and the last game's line to them
  isn't hung up under the new one. Taking either out fails test_steam.
- A host hears only people in the lobby, and a guest only the host. A lobby carries the protocol number ("v"), so a friend on another version is told so.
- `steamplay.plain` cuts a Steam name down to what the font can draw, and takes `<` and `>` out: buttons read tags.
- Not in it: anything needing the overlay, a public list of games, achievements.

### Round of Dec 25, evening (branch `open-farm`, merged to main: "merge it into main once the checks pass"): Everybody Out
Ethan: "I agree we need to lean into coop harder. How can it be better? More intuitive? Less scripted?" and then, to the plan he was given,
"Do all your ideas". The plan: rules that work everywhere, getting caught being funny, and one open level with one line of instructions, to be
the main co-op mode if it's any good. The six levels stay as they are. **COOP.md, "Everybody Out", says what's in it.**
- What's worth knowing: `herdmind.py` has no engine in it (test_herdmind runs a night in seconds). Ways out are `WAYS`/`THROUGH` and the ground
  the herd may walk on is `Ground`, which knows which of them are open; the farm's nav map doesn't. What one opens goes through `_added`/`_shut`,
  so that Chuck can mend it. Things that can be carried are `st["things"]`, by number: cutters, bales, hens.
- Who's on whose back is worked out by the one on top and sent as `on`; every screen puts her on that cow wherever it's drawing her. The herd
  don't step aside for anyone who's off the ground, or there'd be nobody to land on.
- PROTOCOL is 5 (everyone in a game needs this version). The herd's own best isn't a time: `times["herd_out"]`. `run6` is the six levels in one go (`cooptally.numbered`).
- **Hint circles are yellow**, like the markers ("Btw could we make the hint circles yellow to match the indicators?"), and **H's moo** is as loud as
  if Moocrates were beside you ("when moocrates gives a hint we should hear a moo!"): it was playing, at half of that, under the herd's own. Both are
  commits of their own, so they can go to main without the rest.
- **Every co-op level opens with a look at the farm** (`coopintro.py`): "should we add some kind of cutscene to the beginning of each coop level to explain the
  setup of roughly how we intend to escape (without boringly laying it out step by step)?" The goal and the catch, in what Moocrates used to say
  once you were in, over the real places. To change one, change its `SHOTS`, run introcheck with a folder and look at the pictures. Space skips it;
  `BREAKOWT_OPENINGS=0` leaves them all out (the checks do).
- **The first frame after a camera cut** was lit for the place it had just left, in the story too: a flash at every cut. `Game._after_cut` does the
  light over again when the camera's jumped.
- **The COWSHED sign** had its top edge behind the roof's edge again, in 1.3's downloads too: tidying the eaves (`2707ec1`) brought the board along
  them down 9 cm. buildcheck finds it. **Change a roof or a sign, run buildcheck.**
- **The herd's moos** hung over their heads for good in Everybody Out, one on top of another: `herd_draw` stood in for `HerdCow.update` and left them out
  (`HerdCow.speak` now). And everywhere, when two cows walk past each other the older moo goes. Found filming the trailer, before 1.4 went out.
- **On a Mac the co-op openings had no words** (Moocrates' lines and "[Space] Skip"), and the self-test said OK: only its pictures showed it. The red
  flash's pane is clear nearly always, but on a Mac (engine/coreprofile.py: one pass, back to front) a clear pane still hides whatever's at just its
  depth, and the words were at -0.6 with it. It's switched off while it's clear now, and the words are in front of it. `selftest.words_drawn` looks for
  words in the picture itself; the self-test and introcheck use it, and introcheck draws as a Mac does. **BREAKOWT_GL_CORE=1 draws like a Mac on this PC.**
- **Waiting for a friend, Esc and Tab opened under the join code** (and under "Joining the host..." for whoever's joining), and the co-op menu's second
  line ran beneath Resume. Whatever's in the middle of the screen goes while anything's open over it. Every check had practised alone, where nobody waits:
  uicheck's `waiting_check` does it from both sides.
- **"Why would you mention coop.md ?? This is supposed to be a polished game!"** (the waiting screen said "Your router won't let in anyone farther off.
  COOP.md has ways round it.") What the game says is for a player: what to do, never a file, a port or a router. `tools/test_plain_words.py` reads every line
  the game can show. Two others went ("the co-op port is already in use", "folder access"), and the commit after the version in the title screen's corner
  is only there when it's run from the source.
- **Ethan on the 1.4 trailer**: "chuck teleports in during the truck scene. The WARNING ELECTRIC sign looks bad, and the windmill has some gaps [...] And
  why is there a fence post inside the trough ??" All four were the game's own faults, so 1.4 waited for them:
  - **Chuck waits for the truck** (`days.TRUCK_GATE_CHUCK`): he's by the open gate from the first frame, and stays to see it off. tools/truckcheck.py.
  - **tools/popcheck.py** plays the whole story and watches every scene for anybody who turns up, goes or jumps with the camera on them. It found five more
    (Moozart twice on the truck day, Moogenes and Moothagoras sent home in front of you after the telephone game, Moogenes at the smashed gate). Move people
    while the screen's black, or before the camera's there.
  - **The windmill** is a tower with a deck and a wheel whose blades overlap (`world.windmill_tower`, `windmill_wheel`). **The sign** on the fuse box is a proper
    danger sign (`tex_sign_voltage`). **Level 2's trough** is a hay feeder standing between two end posts, with none through the middle (`make_trough`).
  - **Chuck's clipboard** lay across his wrist, half into him. It's in his hand now, and the pencil you're after is behind his ear till you've had it
    (`FarmerModel.set_tool("clipboard")`, `"clipboard_only"`; heldcheck).
- **The farm's band** (`band.py`; Ethan liked the trailer's hoedown and asked for the opening song and the game's music to match): banjo, bass, harmonica,
  fiddle and claps play the title screen (`music_polka`, the same polka), the farm by day (`music_farm`, the same tune) and co-op's victories
  (`music_hoedown`). The story's epilogue keeps its own music. In stereo, unlike the other sounds. **A sound that changes gets a new name in
  `synth.catalog`**, not a new AUDIO_VERSION: players then wait for that one (a few seconds) and not for all of them (over a minute). No joke endings:
  he found "shave and a haircut" cringe. tools/test_band.py.
  - **The Mac workflow's self-test has 40 minutes**, not 25: the Intel machine got to OK in 25 and was cut off.
- **"And you got rid of AI-isms right? Like "other cows can move, and so can chuck" is weird"**: every line outside the conversations was read again, and
  about ninety were rewritten. What had gone wrong: prompts and notes written like riddles ("Bar up, bolt back: the doors are giving...", "Gate hook up. It
  drops when you step off"), and descriptions with a flourish on the end ("It isn't deep. It doesn't need to be."). **A prompt says what's happening or what
  to do, in a sentence you'd say out loud; the jokes are the cows' and Chuck's.** `test_plain_words.py` has the worst of the patterns, but it can't read: you
  have to.
- **Notes never showed on the title screen**: a wrong join code did nothing you could see, and nor did the host leaving; they turned up in the next game
  instead. `ui.show_hud` leaves the notes on there now (uicheck's `title_notes_check`).
- Not tried: playing it with somebody. It's only had bots and one person's two cows.

### Round of Dec 25 (branch `items-and-words`, merged to main: "merge it into main once the checks pass"): items, words, co-op's list, and a sweep
Ethan sent about thirty notes while playing with a friend (one of them on an M1 Mac), and then: "Honestly I just need you to sweep the entire game for
shit like what Ive told you today." So every place, prop and story scene was photographed and gone through.
- **Items** are modelled properly now (`itemmodels.py`: all of them, their icons, and the heaps you knock over), and sit in her mouth on the screen.
- **The words**: every line of the game was read, and the ones that sounded written by a machine were done again: no three-beat fragments ("Fresh.
  Throwable. Splattery."), no "it isn't X, it's Y", no saying at the end of every caption, no "there's always a...". The narrator is plain and
  particular, with a joke now and then; the characters have the jokes. **Keep to that.** No middle dots between words either ("circle title breaks").
- **Co-op's list**: he found the slim one too bare, the old one too busy, and then the one with the whole plan in it "too much text ... move some of it to when you
  press tab"; and then "story and coop should have similar corner text amount". So the corner (`ui.in_short`) is the story's: a name, a line under it (the level's
  goal, which says where, as a **whole sentence**: "Level 1: Get out through the south fence"), and what's to do now, one short line each, with nothing that's done. The compass is up in the story too. The plan, what's done, and exactly
  where and how are on Tab's page (`ui.checklist`). The corner stops at a step's first colon, so **what's before it has to fit on one line** (stepcheck looks). The messages on the right that only read out the next step are gone. **Keep the corner short.**
- **The yellow marker** (`marker.py`) is drawn on the screen, so it can't go into a wall and is one size from anywhere. It goes to the way in (a building's door),
  not to the thing inside, and it's in the story as well. No arrows at the screen's edge: he found those confusing before. A dot on the compass instead.
- **Co-op keys**: Tab is the map again, X swaps cows, N has the other one moo, T points, G puts down what you're carrying for a friend to take (`coopshare.py`).
- **Join codes** are four letters on the same Wi-Fi, seven from anywhere (`netfind.py`). PROTOCOL is 4: everyone needs this version.
- **Levels**: 1 is quicker (the bar and the bolt side by side, a seven-second cut); 2 is a bit harder (the last bale has to be handed up to a cow on top) and
  nobody can be shoved out through the fence by a bale any more; the leg up into the loft is a climb you see. He'd said "level 1 is a little too hard and level 2 is a
  little too easy. In level 1, can we make it so theres an additional task to do?": the first half was taken as the rule, so the extra job went to level 2.
- **Doors**: the barn's big doors slide, the tool shed's and hen house's are real panels (the hatch has to be nudged open), and no cow pokes her head through one.
- **The trough**: pushing Archimoodes in was rebuilt. Chuck leaves you alone during the rooster fight. The rubber chicken squeaks, and he comes.
- **Talking**: a cow turns round to talk to you and stops walking to do it, and you step back so she's all in view (`Walker.turn_to_talk`, `_stand_back`).
- The sweep's own finds: a fence post in the pasture gateway, notices running off the right of the screen, moos cut off at the edge, the funeral filmed from behind,
  the truck's blank white tailgate, the sun bleaching a third of the sky, captions flashing over the dialogue box.
- Bugs the checks found at the end: swapping cows halfway up to the loft froze you for good; a friend's first point never showed; with a controller, "press X"
  (E's button) was changed a second time, as if it were the X key (`ui.Said` stops that); three of Chuck's paths ran through the buckets by the tool
  shed (`World.nav_avoid`); and the bigger fireflies were hard white balls when they glowed (soft green lights now, like the small ones).
- The grey slate on the hen house (his note, "might be a glitch on M1") was the chicken wire drawn as a flat sheet, on every machine. It's hexagons now.
- **A last look before 1.3** (branch `last-looks`), every day and level photographed as it's played:
  - **It crashed on any computer that draws real shadows**, at the first dark: the fireflies (now sprites with Ursina's own
    shader) went into the sun's shadow pass, whose shader reads `u_sway`, and Panda3D stops on a missing input. Only the Mac
    self-test saw it: the tests here ran without shadows (next line). The whole scene now has those inputs (`shading.DEPTH_DEFAULTS`),
    fireflies stay out of the pass, and `tools/shadowcheck.py` looks for the next one without needing shadows. **Never
    publish before the full Mac workflow has passed on the very commit.**
  - **This laptop does draw shadows and post effects.** The home folder the tests used had a stored "no" in its `gpu.json`, so
    two days of checks and pictures were of a plainer game than Ethan's. `harness.boot` prints which it is: look for
    `shadows True, post effects True`, and delete that `gpu.json` if not. Everything's been looked at again with them on.
  - `coopcheck` and `coopjoin` chose their save folder after the game was imported, so the bots' scores went into the player's
    own `moodals.json`. Fixed, and `harness.boot` stops a test that would save there.
  - The plank pile in the yard stands on the ground; the roofs' white trim no longer shows as a dotted line.
  - The pickups drive (`lorry.Ride`): Dale's and Chuck's used to slide and spin round. Chuck's is solid where he leaves it.
  - Birds: folded wings, legs and eyes (their wings were held out like planks), on the wire and the roofs, not in them.
  - A message stays off the answers to a question; a cow's new moo replaces her last, and none are left when a scene starts.
  - Level 5's open gate is said once, with the seconds left in the corner.
  - Tab in co-op listed the story's favours; it doesn't. The glow (Macs, and PCs with post effects) made eight ghosts of a
    "Moo?": it's a spiral of taps now, and moos aren't quite so white. The title's line is as long as the words under it.
  - `--selftest` fails if any words are off the screen, and tries co-op's Tab page and every level's card, so the Mac
    workflow checks its own fonts.
- `v1.4` is out (Dec 25, on Ethan's yes), built from `e2ecff7`, with all four Mac jobs passed on that commit. It can't play with 1.3 (PROTOCOL 5).
- `v1.3` is out (Dec 25, on Ethan's yes), built from `891a074`, with all four Mac jobs passed on that commit. It can't play with 1.2 (PROTOCOL 4).

### Filming 1.4, Dec 25 (merged to main on his yes; the page is live)
- **The trailer and the page's pictures filmed again on 1.4**, the same shots plus Everybody Out: its own card, a cow on a cow's back calling the herd out,
  the rope and the butt that ends it, the hen on the hat, and the herd coming over the hay. 87 seconds now. The dawn isn't in it: that's the level's ending.
- `trailer_scenes.herd_level` opens the level with the herd awake in the pasture; `Coop.walk` and `Coop.hush` move you and quiet Moocrates.
- Ethan on the first cut: "At the beginning the same shot is used twice [...] I also think the music at the end can be better." The shot after the title is
  Chuck counting cows now (`s_headcount`; `s_aerial` is only for the page's big picture), and from the co-op card on it's a hoedown on the pasture's own tune
  (`trailer_music.py`, 120 beats a minute, so 15 frames a beat). **Every shot in that half is a whole number of beats long**: `soundtrack` stops if the tune's turns
  and the pictures' don't match. The shots' own noises (`noises`) go over it by frame. It's only been measured, never listened to by whoever wrote it.
- Then: "the very ending "trim and a haircut, two cents" or whatever is cringe, but the ending song is great, can you similarly revamp the intro song just
  slightly?" The hoedown ends on the tune's last chord now.
- Then, on the finished one: "Why are the beginning and ending music of the trailer like the same? And I hear fireflies when there shouldnt be? And the
  transitions need a little bit more smoothing audio wise. The music is too grandious tone it down JIST a tad" (merged to main on his yes, after 1.4 was built; the page is live):
  - **The story half is the first trailer's own recording again** (tools/trailer_audio.m4a), a little softer, with some room round it and gentler joins
    (`trailer_scenes.softened`). Four openings were written from scratch in between (the hoedown's band, a whistle, a train beat, the fight's riff on a
    guitar) and he liked none: "less childish / AI", "Why did you make it sound medieval?", "Maybe just start from the original and tweak it slightly.... this
    is getting bad". So: when he asks for a small change to music, change the recording that's there. Don't write a new one.
  - The hoedown has half the tuba and a third of the cymbals, and the herd's part of it, the last 20 seconds, is no louder than the levels before it ("almost
    perfect I just think the music at the very end is a little too much [...] I meant like the last 20 seconds"): no kazoo, cowbell, snare roll or cymbal there, a
    quieter fiddle and a smaller last chord. The game's own hoedown (band.jig) still has them.
  - The "fireflies" were crickets, and **that was the game**: on Sunday they went on right through sunrise and the fight. `d7_crow` puts on the `dawn` ambience
    now, and a day restarted from a checkpoint gets its background sound back as well as its light (`_amb`; walkthrough --resume looks).
- For the camera only: in the hay shot only cows already over it show their moos, since the others' were half hidden behind the ones on top.
- `PAGE_ONLY` shots (the breaker and the cut fence) are filmed for the page's pictures and left out of the trailer.
- On the page, Everybody Out has four tiles at the top of the co-op pictures (`coop-over`, `coop-rope`, `coop-ride`, `coop-hen`) and one sentence.

### Filming 1.3, Dec 25 (branch `trailer-1.3`, merged to main on his yes; the page is live)
- **The trailer and the page's pictures filmed again on 1.3**: same shots, cuts and music. Looking at every shot full size turned up two faults in
  the game itself, both fixed here and so not in 1.3's downloads:
  - Grass came up through level 2's trough: `world.tall_grass` keeps it short along the trough's path (`World.TROUGH_RUN`; groundcheck looks).
  - Moogenes' lantern floated loose under his jaw. It's `models.make_lantern` now, the same one he gives you on level 6, lit, on a cord round his
    neck (heldcheck looks that it's all joined on).
- For the camera only: the hens keep out from behind the rooster's text box, and in the boss shot Chuck always throws the radio and she doesn't run out
  of health. `trailer_scenes.FLIES_PAST` names the frames where the radio comes at the camera, which `film.blinks` would take for a flicker.
- `shots/plant.jpg` is filmed by siteclips.py as well now (`siteclips.py OUT plant`), like the rest.

### Round of Dec 23 (branch `coop-moodals-pad`, merged to main: "Push and merge everything when you are done"): two new co-op levels, a controller, Mac fonts
Ethan: "Add the coop moo-dals to the same moodals page including best times ... and you can add controller support. Also,
we had reports of a font issue on mac. Once all that is done you can add whatever new levels you want!" Then: was the car model ever
improved (it had only been made bigger), Moo-dals belong on the home screen, and "Can you improve chucks model while you are at it?"
- **Moo-dals** are on the title screen now (just the word: Ethan didn't want the count in brackets), and no longer in Settings. The page has a tab for the story and one
  for co-op, with your best time on every level (`cooptally.py`: each copy counts for its own player; solo times are kept apart).
- **Controller** (`pad.py`): plug one in any time. Text on screen that names a key goes through `pad.PHRASES`, so new text must
  use one of the forms in there (`[E]`, `(E)`, "with WASD"...); tools/test_pad.py finds any that don't. **Never tried with a real
  controller**, only with a made-up one (tools/padcheck.py).
- **Mac fonts** (`engine/assets.py`, `engine/fontfiles.py`): a Mac doesn't have the Windows fonts, and most of its own are several
  faces in one .ttc, of which Panda opens the first. Titles are Superclarendon there and words Seravek.
- **A real Mac at last** (an M1; a player got v1.1 going there with ChatGPT and sent Ethan the changes, which were read, checked and brought
  over). It crashed on the loading screen every time, the M1 turned down Ursina's GLSL 1.30, and mouse look stuck: see "What changed for the
  Mac" in MAC.md. The self-test had said OK because it made the sounds and pictures without the loading screen; it goes through it now.
- **The Hay Run** and **Tall, Dark and Bovine** (`coophay.py`, `coopcoat.py`; what happens in them is in COOP.md). They're levels 3 and 4
  of six: `coop.ORDER` is the order they're played in, and everywhere in the code `lv` is a level's place in `LEVELS`, which never
  changes (so "level 3" in an old comment in coop.py is Lights Out). `cooplevel.OwnLevel` is what a level with its own file can answer.
- Things that were wrong and are easy to do again: a cow's first stamp of a game never reached the others (nobody had a count for her
  yet); Chuck gave up on his coat because he walked slower than he had to and the rule check had them standing still (test with them
  moving); a cow in a pile isn't where she says she is, so draw her after `RemoteCow.update` (`place_others`).
- **The pickups and the cattle truck** (`models.pickup_model`, `cattle_truck_model`) are proper models, the same size as before. Chuck's
  sticker is the one the game always said was there; Dale's has a grill in the back.
- **Chuck** (`models.FarmerModel`; Dale is him in an apron) is rebuilt: a face, hands, boots, knees and elbows (`self.knees`,
  `self.elbows`; `animate` sets how far each bends in `kn` and `eb`). Same height, width and hand position, so doors, bed, bath and
  tools still fit. His straps and Dale's apron are `_cloth`, laid over the body. Anything behind his hips has to sit flat on them:
  the handkerchief hung down and was a tail when he sat ("Why does chuck have like a tail"). tools/chuckmodel.py checks him.
- **Text at the top**: Chuck's line drops under the goals if it's too long to go beside them, and messages move under his line
  (`ui._place_bark`, `_under_bark`). uicheck tries both; run it at 1200 800 as well (Ethan's screen is 3:2).
- **The ground** (Ethan: "the dirt paths and grass could use some work"): `ground.py` paints one picture of the farm from above (dirt,
  mud, wheel ruts), texgen keeps it with the textures, and `GROUND_SHADER` (the farm's shader with `GROUND` defined) reads it. So a
  path is a line in `ground.DIRT`, not a brown rectangle; what it sounds like is still `World.build_zones`, and tools/groundcheck.py
  says if the two disagree. The ground isn't in the sun's shadow map: all it shaded was itself, in stripes, when the sun was low.
- **"Snow also looks bad"**: there's no snow. What looked like it was the daytime motes, white and all over the sky. They're gold, low
  and only against the light now (`motes.py`).
- **The hills are solid** (`world.terrain_y`, the height of the mesh as it's drawn): you used to sink into them.
- **Out of breath** (Ethan asked what happens): she puffs, the bar goes red, and she can't gallop
  again for 1.2 seconds. The timing's the same as it was; it just used to happen without a word.
- **Cows don't walk through each other** in co-op (`Coop._shoulder`): the one walking is eased round, slowly enough to be in the way and
  never enough to be shut in; a cow who's standing still is never moved (she may be on a button).
- **The plank jerked about** (Ethan: "moving the wooden beam together looked really choppy"). Two things. The host named its ends by which
  cow was nearest the middle, and side by side online that changes with every step, so it swapped ends and spun half round, a time or two
  a second: whoever has it keeps her end now. (It never happened practising alone or on a test's fake clock: try movement with two real
  clocks.) And it slid after the host's block, where now it's fixed to the two cows (`Coop._draw_plank`). The other cows,
  Chuck and the tractor lurched as well on a friend's screen: `netproto.Glide` (tools/test_glide.py). It was at eye level as well ("cutting
  thru eye level"): it rests on top of their heads now, `PLANK_UP`. solocheck watches it.
- **Open doors are solid** (Ethan: "you can clip thru the barn doors in the level where they are open"). Every door dropped its box when
  it opened and had nothing in its place. Now it has a `physics.Leaf`, a panel that swings with it (`Door._swing`; the cowshed's and the
  bathroom's do it for themselves), shoves whoever's in the way, and can't be seen through; Chuck's paths go round one that's open
  (`World.edge_leaves`). The bathroom door opens inwards: solid, it filled the hall. Run tools/doorcheck.py after adding or moving a
  door, or anything near one (tools/test_leaf.py for the panel itself).
- **Nor does a door sweep up whoever's opening it** (`Physics.move(swept=False)` for walkers): once doors were solid, the pasture gate
  carried Chuck round behind it on Tuesday and he never got in. He stands by the bolt now (`days.BY_THE_BOLT`). It did the same to the
  player, 9 m round into the corner behind it: a gate longer than `physics.LONG_GATE` swings past her and is solid once it stops.
- **Round the barn's corners with its doors open** was 60 m for Chuck, by way of the yard: solid doors had cut the only short edges in
  his graph. Three more points in `World.nav_points`, and doorcheck measures it. (coopcheck's slow level 2 is what gave it away.)
- **Sunday's rooster** (Ethan: "kind of hiding on sunday when he roosts") had his legs in the hen house roof, and from the ground the
  roof hid all of him but his head. He's out on the end of the ridge, side on. tools/crowcheck.py: 93% of him has to show.
  "His legs arent fully attached to his body": they stopped 2 cm short. He's got thighs and a neck now (the hens too, it's the same
  model), and crowcheck wants every part of him touching the rest. (Ethan called off the last re-runs here, "its clear the game
  works": not run since the new nav points and the rooster are solocheck, the walkthroughs, standcues and Chuck's own checks.)
- **Signs are sharp close up** (Ethan: "some of the old signs are blurry like cowshed the highway sign etc"). The small ones are laid out at
  their old size and drawn 2-4 times bigger (`texgen._fine`); the cowshed's is by the same painter as the gate's and the plant's
  (`_Painted`), and the highway one is a proper road sign. tools/signcheck.py wants 650 dots a metre on every sign you can walk up to, and
  checks the big ones against the same sign with ordinary mipmaps. The main gate's was hanging low: beam 7.62, board centred on 5.94.
- **Two copies started together** after an update used to read each other's half-written pictures and sounds: `engine/assets._make` writes
  under another name and swaps the file in (tools/test_assets.py).
- **The Truck is a whole level** (`cooptruck.py`; Ethan: "way too easy?? ... The levels should require traversing a decent portion of the
  map"). Getting out of the plant is only the start of it; what happens is in COOP.md. `CoopChuck.errand` is him doing something whatever
  he hears; `chuck.lit` is who's carrying a light.
- **The way out of the plant is an incident** (`coopline.py`; Ethan: "escaping the slaughter house is way too easy"): trolley, pedal, hook,
  fence, press, cord. It took the place of the red push bar and the wedge lever, which are gone. Once the cord's pulled, the pen and the back
  door stay open for good, so nobody can be stuck. tools/linecheck.py plays it and every way it goes wrong; tools/plantline.py is
  the bot. Solo, the cow you've left hanging has nobody to tuck her legs up.
- **Every co-op level starts in with the herd** (he'd asked before), but for the last, which gives its reason. Moocrates is by the oak
  (`cooplevel.BY_OAK`) and Epicowrus in the hideout on all six, and you can walk to both. You start out looking at whoever's
  talking to you (`LEVELS[..]["face"]`, else Moocrates), not at the first thing to do. All four players' places count, not only the
  first two (his words): tools/startview.py says what's wrong with one (a bush in the way, another cow, a post) and shopspot.py asks it
  about every player on every level.
- **"Out" only counts while the level's being played.** When a level started, the cows were still standing past the last one's gate for a
  moment, and were counted as out already: The Truck ended as soon as its gate opened.
- **Both Happy Acres signs are one sign painter's** (`texgen._Painted`, `happy_cow`: a bell on the farm's cow, a napkin on the plant's), each on a
  real board: the farm's was two pictures with nothing between. The plant's a building now, not a box (`build_plant_outside`).
- **The bar of keys, bottom left, is only what you wouldn't guess** (Ethan: "WASD is trivial and can be in the controls on escape"): Tab and H,
  or, while you're doing something odd, only the keys for that. And it's "Level 3", not "Level 3 of 6".
- **The plant** has tiled and painted walls, beams, and three lamps instead of one (`world.PLANT_LAMPS`, in the story too). A cow on a hook has her
  shadow on the floor under her. Signs get a board of their own: the cord ran down through the EMERGENCY STOP one.
- **A hint's ring stands still**: one that rolled along with the trolley looked broken.
- **You can see through the other cow** when she's right in front of your eyes (`thincow.py`), solid from 3.4 m.
- **Top left is only what there is to do now** (`ui.to_do`; Ethan: "mixing too many colors, starts (-, [X], nothing), and indents"): plain
  lines, one colour, nothing that's done. The whole list, ticked, is `g.objectives` and in the journal. In co-op the level's name and
  goal are over it for ten seconds and while a hint's up (`Coop.HUD_FULL`, `ui.slim_header`). tools/viewcheck.py, tools/test_todo.py.
- **What she's carrying is in her mouth**: in the middle, at her lips, showing over her nose (`player.IN_MOUTH`, `at_the_lips`). It hung off
  to the right, and half the things (keys, pencil, egg, coffee) were hidden behind the nose. Another cow's lantern or cutters hang from the
  mouth on her model (`Coop._mouth_of`). tools/heldcheck.py measures every item, and that each is one piece.
- **`Entity(parent=None)` is never drawn**: it's in no scene. The lanterns, Chuck's boots and the light under his bathroom door were built
  that way and nobody ever saw them. `models.part(None, ...)` means the scene now.
- **The icon is the yellow sign** off the trailer page (`texgen.app_icon`, redrawn from the site's sign.svg), nothing behind it.
- **The cattle truck drives** (`lorry.py`; Ethan: "super goofily via rotating"): a Route is where its back axle goes, so it can't slide or
  spin; it backs up to the gate, beeping. tools/truckcheck.py plays the scene.
- **Sounds** (audio 14): the engines have cylinders that don't match (`synth.engine`), the tractor's an old two-cylinder, and the truck has
  air brakes. Everything's still made by code: nobody has compared them with a recording.
- **Grass, hay and smoke** (textures 23): blades and straws are drawn with a shadow each (`texgen._strands`), bales have straw and twine
  everywhere, and smoke is soft sprites (`smoke.py`), not grey balls.
- **The title screen**: Story opens a page of its own (Resume, New game, Chapter select), as Co-op does. Epicowrus' shop is explained once
  ever, not once a game.
- **How they leave**: the first cow out can wander a few metres (`Player.tether`) while she waits, where she used to stand frozen. When
  the last is out you watch them gallop off over the hills (`Coop._getaway`), with Chuck running out of puff behind them on the two levels
  he's awake and chasing. It turns to miss the trees, and at night there's a light on them. tools/bumpcheck.py checks all of these.
- `gpuprobe`: running out of time, or never getting started, isn't a "no" until it's happened twice (it was saved for good).
- `MeshBuilder.sphere` does its sums all at once: the same points exactly, ten times quicker.
- Checks: tools/haycheck.py and tools/coatcheck.py go rule by rule; coopcheck takes COOPCHECK_LEVEL and COOPCHECK_UNTIL (places in
  LEVELS). Run the unit tests **without** BREAKOWT_NET_LOCAL (three netfind tests are about the network) and the game checks with it.
- PROTOCOL is 3: everyone in a co-op game needs this version.

### Round of Dec 22, later (branch `mac-build`, merged to main): it runs on a Mac
Ethan: "if you can test it for mac thatd be great". `.github/workflows/mac.yml` builds the app on GitHub's Macs (Apple
Silicon and Intel) and runs the self-test there, from the code and from the zipped app. It publishes nothing; no Mac
download is up, and one needs his yes.
- **The menu was missing** on the Intel Mac (macOS 15; Apple Silicon on macOS 26 was fine): Ursina only sizes the
  interface's lens on Panda's "aspectRatioChanged", which never came, so it was all 20 times too big. boot.py sizes it. To see it here: BREAKOWT_GL_CORE=1 with
  Ursina's `window.update_aspect_ratio` replaced by nothing.
- **The self-test said OK to that.** It checks the title's buttons now (same frame with and without the interface). Still
  look at its pictures.
- Those Macs have no graphics card: BREAKOWT_GL_SOFTWARE=1 lets the window open, and the self-test then draws one frame
  a second. Use `macos-26` for Apple Silicon: `macos-15` never got a machine.
- **The hole in the cowshed roof in the Apple Silicon pictures isn't ours.** Apple's software renderer there drops big
  triangles that go past the camera: one plain sheet, no game, lost some or all of itself in 8 views of 24. Cutting
  every triangle in the world to 10, 6 and 3 m only made the holes smaller, for 10% more triangles at 6 m, so it was
  left out. Intel's pictures are whole.
- Not known: sound, Retina full screen, online co-op, and anything on a real Intel Mac.

### Round of Dec 22 (branch `trailer-less-ending`, merged to main): the trailer stops before the ending, signs with backs
- **Trailer** (Ethan: it gave away a little too much of the ending): the story half ends on Chuck's "I LOST, but I
  WRESTLED!" and the bucket. His last charge and the herd on the road (old shots 18 and 19) are gone; the boss shot is
  recorded whole and used in part (`trailer_scenes.PART`), with two bars of the old audio skipped to match, so the beat
  goes straight on. "Free on GitHub" is on the end card only. The page's `dive` and `pickup` clips gave away the same
  ending: `telephone` and `wake` instead (siteclips.py).
- **The flicker at 0:33** was one frame half way through the wall, between the hall and the bedroom. Two camera keys at
  the same time are a cut now, and `trailer.py` won't cut a trailer with a frame unlike both its neighbours
  (`film.blinks`). It also found a cow's nod running one frame past its end, and a Moo-dal's banner showing in place for
  a frame before it dropped in: both fixed in the game (`models.talk_nod`, `ui.banner_y`; tools/test_blink.py).
- **Signs** (Ethan: a post through the middle of one). They were bare pictures with nothing behind them. A sign that
  stands by itself is a `World.sign_board` now: the road sign, Cardboard Chuck, stall 47, the deer stand's, the
  cowshed's (its top was behind the roof's edge). buildcheck says so if anything's in front of a sign or there's
  nothing behind it; its docstring had always claimed the first and never did it.
- **Cardboard Chuck** went round the whole farm when he was headbutted, and stayed 95 m from his stake. He spins on it
  now, and stops facing the pasture.

### Round of Dec 21, late (branch `dale-telephone-download`, merged to main): Saturday's telephone, Dale, playtest notes, a Windows build
Ethan asked what I'd change, then "Do all of it", then "You can merge once its done, just check to make sure no bugs".
- **Saturday: telephone** (`telephone.py`; it was "talk to five cows"). Nobody believes you, so the plan goes from
  Hermes to Zeno through whichever cows you pick. Hermes tells the opposite; the herd believes the opposite of
  Cassandra; Sisyphus says it all twice; Narcissus puts himself where the tractor was; Zeno only passes on the first
  half. Two of the 16 routes work (Cassandra and Sisyphus, either order). Every wrong one has its own scene, then
  back to Hermes. State: `flags["phone"]`; old saves with five cows told count as done. The rules are pure functions.
- **Dale's email** (Friday, `dale_cancelled`) now decides Sunday (`dale.py`). Answered: Dale turns up at six, furious
  about the raisins, and has Chuck pinned in the yard until the tractor starts; he throws the potato salad in the
  fight. Left alone: he's early, hungry, and parked across the gate: ram the truck flat out, back up, ram it again
  (a slow nudge only dents it; how far it's moved survives Chuck pulling you off). The epilogue's line about him
  follows. trailer.py and siteclips.py play Sunday with the email answered.
- **`--playtest`** (`playtest.py`): notes on where a player gets stuck, a text file in `playtests/` next to `saves/`.
  Off unless asked for, and local only. `g.log` is None otherwise.
- **Windows build**: `tools/build_app.py --out DIR` (PyInstaller, a folder, unsigned) with an icon and the commit in
  `build_id.txt`. `--selftest DIR` (`selftest.py`) proves a copy works: run it with a new home folder and nothing but
  Windows on the PATH. The first launch took about 90 s here making the sounds. With no console, what the game prints
  goes to `log.txt` next to `saves/`. Not on a Mac yet.
- Fixed on the way: Chuck could stop just short of a parked tractor he'd run at head on and stand there for good
  (`TRACTOR_REACH`; chuckchase checks every side now); an effect a script had removed got one more update and could
  crash the day (`Story.update`); the graphics check goes by an exit code, not printed text (`gpuprobe.PASSED`).
- Tests: tools/weekendcheck.py (wrong, right, argue, angry, hungry: pictures of every new scene), test_telephone.py,
  test_playtest.py; `walkthrough.py --dale reply|leave`. All passed on this round's code: the week with Chuck's eyes
  on, both Dales with all three endings, Saturday resumed from every checkpoint, weekendcheck, persistencecheck,
  narrativecheck, uicheck (both sizes), stepcheck, philocheck, solocheck, coopmenu, coopjoin, coopshopnet, coopcheck,
  lifecheck, chuckchase, the unit tests, and the packaged game's self-test.
- coopcheck's two copies now keep their clocks together (`Pace`): with the guest running at twice the host's speed they
  never got level 3's plank down, on the old code as well as the new.
- Published Dec 22, on Ethan's yes: releases `v1.0` (built from `28d11d9`) and `v1.1` (from `8f8bdf2`), and a Download button on the site's page, which
  now says the Mac is untested. The button and README link to `releases/latest/download/BREAKOWT-windows.zip`, so a new
  release must keep that file name. Ask before publishing one. (Dec 23, Ethan: "You could make a separate mac and windows download and link
  the github?" From `v1.2` a release has three files: `BREAKOWT-windows.zip`, `BREAKOWT-mac.zip` (Apple Silicon) and `BREAKOWT-mac-intel.zip`.
  The Mac ones are the "Mac build" workflow's, from the very commit that's released.) `v1.2` went out Dec 23, tagged at `1e3c084`,
  and the site's page has Windows, Mac and GitHub buttons ("Do we need intel mac?": not on the page, it's on the release).
  `gh workflow run mac.yml -f quick=true` only builds the apps and sees that they open.
- **The trailer and the page's pictures filmed again** after 1.2 (branch `trailer-new-signs`): same shots, cuts and music, with the new signs, Chuck,
  trucks, plant and grass. Filming turns the see-through cow off (she came solid over the first frames of a shot), Dale's pickup out of
  the gate shot, and keeps Chuck's lines low. Two halves of the shot list film at once in about 3 minutes (`--only`, a `--work` each).
- **The hook goes over the fence** (Ethan saw her go through the rail in the trailer: the shot had the catch turned off and her legs
  weren't up). Online, too, her legs came down with the back of her still over it. Now she has a pose for it (`CowModel.tucked`: legs
  out in front, the hook in her teeth), stays up till all of her's over (`coopline.REAR`), and is caught when her hooves reach it, not
  after (`FRONT`). `tools/hookcheck.py` cuts her model along the fence every frame. After 1.2, so not in its downloads.
- **The trailer's half as loud** (`trailer.VOLUME`, -19.4 LUFS; it was -13.4, he found it loud). It's in the file: phones ignore a page's volume.
- **Fireflies** near your eyes were white balls 35 px across: one never looks bigger than it does from 12 m, and right in front
  of you it goes (`life.FIREFLY_FULL`, lifecheck). After 1.2, so not in its downloads.

### Final round, December 19 (branch `l1-cutters-compass`, NOT merged to main)
Ethan's rules: ask him before merging to `main`; fix causes intentionally, never find-and-replace; every
change gets an automated check; look at your own screenshots for visual errors before reporting (bots alone
aren't enough); where single player and co-op differ, co-op follows single player. Commit as CircusPigeon
with no co-author line. Never touch his resume. Leave the little tool shed where it is.

Done on this branch (see the commits and the subsections below):
- Level 1: Chuck's round walks toward the pasture gate and stops to look (he never faced it before, so he never
  saw it standing open). The wire cutters were inside the generator; they hang on a pegboard on the shed's back
  wall, E takes them, the carrier sees them in her mouth. The cut step says the fence is electric and one cow
  stands on the breaker button while the other cuts.
- Moocrates talks and the yellow rings show only when asked (H, or E next to him); a 60 s "stuck" timer used
  to do both unasked. Level-start lines stay. The "Stuck? Stand by Moocrates" text was removed last round;
  stepcheck fails if it ever shows.
- Online: a guest's E (bales, cutters, the level 3 bar) used to be dropped by netproto.clean_state; fixed.
  Objectives and notes go in their own "text" packet (PROTOCOL 2) so long lines reach a guest whole.
- Level 3 starts penned in the pasture: a leg up over the east fence by the water butt (cow on cow), then the
  cow outside lifts the drop bar off the pasture gate (E). Each level's pen escape differs: L1 cowshed bar+bolt
  then gate hooks, L2 trough shove, L3 leg-up + bar, L4 (then) push bar + wedge, now an incident.
- Items: bought things (Epicowrus' shop) live in each player's own profile stock (stock.py); used up when used;
  a level restart gives back what was used in that attempt; clearing the level keeps them used. Practising
  co-op alone, bought things are cow 1's. Online, each player uses their own save. Shop (Epicowrus at each co-op
  level's start) and Golden Clovers (3 per level, host decides who got which) are in co-op.
- Helpers' work merged: performance (fastloop, opaque sweep, LiveInputs, post-pass split, nearest_node,
  text caching), visuals (barn windows, gables, interiors, crisp signs, Chuck's pickup 1.3x, indoor light on low,
  z-fight sweep), life (co-op birds fly off, no fireflies indoors, bush view with HIDDEN cue), UI (co-op-only
  compass, co-op key hints, pause menus with controls and no Quit Game, Moo-dals under Settings, black title
  cards in co-op; headings in the title's face, yellow kept).
- Chuck no longer gets stuck on co-op props. The nav graph is built for the story farm, and some edges ran
  through things a co-op level adds (level 1's hay by the shed): Chuck walked into the hay, dropped the
  waypoint, was sent the same way again and stood there for good (the two-bot playthrough caught it, 300 s
  stuck). World.find_path(check_legs=True) walks each leg for colliders and searches again without a blocked
  edge; CoopChuck sets check_legs. Clear and blocked legs are cached until phys.rev changes (a collider added
  or removed), so blocked edges are skipped from the start of the next search. tools/chuckpaths.py checks
  every path from a grid of spots to every point of his rounds on all 4 levels, and walks him out of the hay's
  corner (CHUCKPATHS_OLD=1 runs it without the fix, to see it fail).
- Level 1 shed hay: with Chuck's new look at the pasture gate he could see the cow on the tool shed button from
  the west (walking back from the gate) and when turning at (3, -34). Two more stacks south-west of the button
  and one more at the south end of the east wall; standcues' 2-minute test stays at 0 suspicion.
- coopcheck bots taught the new route: hide in the hay's corner after the shed (the old spot west of the shed is
  where Chuck now stops to look at the gate), the breaker cow slips into a bush near the button, and the cutter
  starts only when Chuck's out of earshot of the snips (26 m).

Status (Dec 21): Ethan's Dec 20 playtest notes are all in (below) and merged to main. Every check passes: stepcheck,
coopcheck (two bots clear all 4 levels), coopjoin 120/120, walkthrough days 1-7, uicheck, lifecheck, coopshop,
coopshopnet, coopmenu, standcues, chuckgate, chuckchase, bumpcheck, solocheck and the unit tests. The site
(ethan-mader.com/breakowt.html, personal_website main) has the co-op section, the re-cut trailer and the new
tractor and charge clips.

What's left:
- Ethan's own playtest of the Dec 20 round.
- The shed: Ethan wants the little tool shed moved onto the grass across from the barn, but said to leave it for
  now and come back to it ("leave the shed for now. We'll touch back on this later"). Nothing built yet.
- Online co-op is tested on one machine (real host and guest over loopback, coopjoin, coopshopnet); joining
  across the internet (join codes, the router port forward in netfind.py) is tested only against a fake router.

Round of Dec 21, night (branch trailer-real-fonts, merged to main Dec 21 on his yes): the trailer and the page's pictures redone
- **Record on Windows or a Mac, not in the cloud**: the last trailer was made on Linux, so every word was in DejaVu
  (Chuck's handwriting too). tools/film.py does the video through PyAV (`pip install av`; no ffmpeg program needed).
- Trailer: one text box at a time (his ask; the fuse box had two); the cow seen at the wheel and going through the gate
  (his ask in October, lost since: shots `tractor` and `gate`, a stand-in on the seat); Moogenes and his lamp instead
  of the drop bar; the plant's door from inside, under the EXIT sign; co-op nights under the real night sky. Cut points
  of the story half are unchanged, so tools/trailer_audio.m4a still fits.
- tools/siteclips.py makes the page's clips, stills and posters from the trailer's own shots.
- Recording it showed four things wrong in the game, all fixed:
  - Each day's card had an empty box in it on Windows: Cooper Black has no "·". ui.drawable swaps any character the
    font hasn't got (STAND_INS). tools/test_text.py goes through every character in the source.
  - Sunday's last charge: Chuck fell into the cow, and she stood inside him, her head out of the picture, for the talk
    after. He has room now (days.CHARGE_RUN, CHARGE_FALL), and the talk looks up past him at her, under the sign.
  - His lines from the ground had her looking out over the farm, at where his face would be if he stood (Game.say).
  - He yelled "Have a feed bin!" and threw the radio. BOSS_THROW goes by the thing now. walkthrough checks the last
    charge and where she looks (it fails on the old scene).

Round of Dec 21, evening (branch coop-net-and-philosophers, merged to main Dec 21 on his "merge it into main once the checks pass"): network fixes, level 4's light, philosophers in co-op, stars
- **The router's port** (netfind.PortOpener) could be left open: quitting the game while hosting never closed it
  (app._leave ends the process), nor did leaving while the router was still answering, nor a router whose answer got
  lost. Now close() always ends with it shut, `app._leave` calls `Coop.hang_up` and `PortOpener.close_all(wait=3)`,
  a new game's "open" waits for the last one's "close", and a plain refusal is left alone (it may be another
  computer's forward).
- **Junk packets** could stop the host's game: a state that isn't a dict (AttributeError in poll), an x with no z
  (KeyError in the level), a datagram over the buffer from anyone at all (WinError 10040), deeply nested brackets.
  All ignored now; clean_state gives all of a place or none of it. A name with "<" in it broke the ending for
  everyone (Ursina's Text took it for markup).
- **BREAKOWT_NET_LOCAL=1** (harness.boot sets it): tests host on 127.0.0.1 and never touch the router.
- **Level 4**: the plant was all but black inside, and the push bar was only a green ring by a bare wall. There's an
  EXIT sign over the door, a red bar that goes in while you lean on it, and the plant's own lamp on low
  (`_plant_lights`, PLANT_LAMP). The cow on the bar had her nose out through the wall, in front of the one at the
  wedge: `_nose_in` draws her back from the plant's walls. (The bar and the wedge went on Dec 23: coopline.py.)
- **Philosophers in co-op** (`COOP_TALK`, `_crew_*`): Archimoodes, Moogenes, Moothagoras and Heifercleitus at their
  story spots by day; Moogenes (lantern lit) and Moothagoras at night; Archimoodes and Heifercleitus in the plant. Only
  on E, two talks each per level, never the same line twice in a game, then no prompt. They're about the level you're
  on: one holds, one goes. `half` gives each player a different half (Moothagoras' 220 and 284). Moocrates beside you:
  the hint, then `ask`, his question for the level, then the hint again. H is unchanged. Boxes still to come are
  dropped when a level is cleared (a restart mid-talk used to leave them running over the next title).
- **Stars**: they were whole lattice cells lit up (rows and columns; Ethan spotted it). Each now has its own place,
  size, brightness, tint and twinkle (shading.star_layer, two layers turned against each other, a faint milky way).
- Tests: philocheck.py (new), skycheck.py (new; fails on the old sky), test_net and test_netfind (9 new tests);
  coopjoin.py's hand-off files are written whole (the host could read one still empty and crash the test).

Round of Dec 21 (branch coop-trailer-2, merged to main Dec 22 on his "Merge and post it"; every check passed: stepcheck, coopcheck, coopjoin, solocheck, walkthrough 1-7, uicheck, lifecheck, coopshop(net), coopmenu, standcues, chuckchase, shopspot, bumpcheck, unit tests):
- Epicowrus in co-op stands in his hay bale hideout at the west end of the pasture, where he is in the story, on
  every level (coop.SHOP_SPOT). He was at each level's start, behind where you begin, and Ethan couldn't find him.
- Moocrates waits by the Old Oak (levels 1-3) or at the plant's far end (level 4), not beside the starting cows.
  tools/shopspot.py checks both, with screenshots.
- The first cow out waits outside (Player.stay_put: she can look round but not walk or hop) until the level's
  done; she used to run off into the hills. Same hold once the level's cleared. tools/bumpcheck.py.
- Objectives: compass words only for the way out (the goal line and the exit step).
- Player.teleport zeroes speed (a teleport isn't walking).
- Trailer: the story half, then black (trailer_scenes.COOP_GAP), a "Co-op mode" card, the co-op shots to the
  game's stealth music, the end card. The trough shot's legs ran at a stale 21 m/s: the stand-in's legs now go
  by how far she moves each frame (Coop.sync_me), and the other cow's by how far she's slid.

Playtest round (Dec 20, Ethan's notes):
- Yellow text: the yellow (brass) stays yellow everywhere it was (title subtitle, day and level cards, headings),
  but always in the title's face, never the sans. The loading screen's "SEVEN DAYS TO STEAK" was still in the sans.
  uicheck now fails any yellow text on screen that isn't in the title font (and checks the loading screen).
- Hints (co-op): H or a word with Moocrates gives the step you're on only: its yellow rings (the marker's yellow) go when that step's
  done (they used to carry on to the next steps). Moocrates' opening line is the first step only. The yellow
  marker over the step stays; the yellow arrows at the screen's edges are gone. stepcheck checks the rings go.
- Top-left list (co-op): short lines with compass directions ("Cut the south fence by the red ribbon (3/10 s)");
  only the last ticked step stays above the one you're on.
- No moving once a co-op level's cleared, till the next one starts.
- Shop: buying worked, but with too few clovers the reason went up as a toast behind the shop panel, so nothing
  seemed to happen. Too-dear items say "Need N", greyed, and the reason shows on the panel (both modes).
- Walking into buckets, trash cans, milk cans or the feed bin knocks them over (both modes); sneaking doesn't.
  The old test went by the speed you actually moved, which is nothing once the collider stops you
  (Player.walking_into goes by the speed you're trying to move at). tools/bumpcheck.py.
- Bush view: a few blurred leaves in the very corners only (tools/test_bushframe.py).
- Chuck's tractor chase (day 7): he aimed at the middle of the tractor and re-planned every half second between
  two ways round the bales, running back and forth; now he picks a clear spot beside it and keeps it, and grabs
  from any side once it stops. tools/chuckchase.py (fails on the old code). The site's charge clip is re-recorded
  (tools/siteclips.py charge).

Tests for this round: tools/stepcheck.py (every co-op step, rings, catches, restart, packet sizes, unasked
Moocrates), chuckpaths.py, chuckchase.py, bumpcheck.py, shopspot.py, philocheck.py, skycheck.py, uicheck.py, coopshop.py, coopshopnet.py, lifecheck.py, perfcheck.py/perfunits.py, windowcheck.py,
signcheck.py, indoorcheck.py, zfightcheck.py, shadowcheck.py, plus the older solocheck, coopjoin, coopmenu, coopcheck, standcues,
chuckgate, buildcheck, navcheck, movecheck, overlapcheck, walkthrough (--day 1 --to 7) and the unit tests
(run `python -m unittest discover -p "test_*.py"` from inside tools/).

### Final round: UI consistency (helper-ui)
- **Headings** (HUD level/day name, title cards, menu and screen titles, the goal line, the title's subtitle) use
  `ui.HEAD` / `ui.HEAD_SUB` with a drop shadow (`ui.HText`, `txt(..., heading=True)`): a second copy of the text
  just behind it. Panda's own TextNode shadow drew over the glyphs in the UI's depth setup. The player didn't like
  the brass-yellow headings; brass stays on frames, highlights and values.
- **Top-right stack** (`UI._tr_layout`): the co-op compass (`set_compass`, `set_compass_heading`, letters placed
  by bearing minus camera heading; +z is north), then the counter line (`set_counter`, the old `clover_text`,
  reusable: in co-op it's co-op's to set, `set_hotbar` leaves it alone), then toasts (`toast_top`).
- **Key hints** bottom left in both modes (`set_keys_hint`; `game.KEYS_HINT`, `coop.COOP_HINT` / `SOLO_HINT`).
  **Controls** under both pause menus from one list per mode (`game.CONTROLS`, `coop.COOP_CONTROLS` /
  `SOLO_CONTROLS`, each row with the raw keys the handler takes) via `UI.open_menu(..., controls=...)`.
  No Quit game and no Moo-dals on the pause menus; Moo-dals is on the title screen.
- **Co-op level intro** is single player's black card (`Coop._intro_card`: fade to black, card, fade in), and the
  host's intro phase lasts `INTRO_SECS` to match; "Level cleared!" dims the farm (`CLEARED_DIM`).
- The journal's counts line is top right; its paging keys show only with more than one page.
- Checks: `tools/uicheck.py [W H]` (run at 1280 720 and 960 540); screenshots: `tools/uitour.py OUT [W H]`.

### After the ChatGPT rounds (`main`)
- **Quitting** goes through `app._leave`: stop all audio, then `os._exit`. A player reported music still playing
  after quitting. It didn't reproduce here (every route exits in about 0.6 s), but during that teardown nothing
  stopped the sound, so a stall on another machine would keep it playing.
- **A day's music starts with the day**: `_run_day` fades out what was playing and starts `base_music` when the
  card ends. The title theme (and, between days, last night's music) used to run through the opening cutscene.
- 010a033 (character menus, the counterweight store and maintenance cabinet sheds, the peg bridge, the
  gate rig and boss assist) was reverted in b34a573 at the player's request: the sheds stood in open yard
  with no tie to the farm or story. f967d87 is kept, including its two story changes (Monday's pencil
  theft comes first; a loaded Ol' Bessie offers spare or shoot at the end).
- Monday: reaching for the pencil standing up is a real catch (`caught_line` / `after_caught` hooks in
  `d1_pencil`: CAUGHT, back ten metres, Chuck restarts the count). Crouched from behind takes it. Being
  spotted on the way in is still only a shoo. Told friends get `Story.ordinary_talk`, so Epicowrus' second
  talk on Monday opens the shop.

### Reliability and comfort round (`main`)
- **Monday**: the pencil theft follows the planner, before the five introductions and sunset meeting.
  Moocrates introduces the stealth trick; Chuck returns to his daytime routine afterwards. Old saves
  with the meeting already done still resume correctly. Each introduction saves its reward and flag.
- **Final choice**: a loaded Ol' Bessie offers "Lower Ol' Bessie and leave" or "Shoot Chuck" after the
  boss. Mercy keeps ammunition; shooting consumes one shell and sets `chuck_shot`. An empty gun goes
  straight to the survival dialogue. `chuck_verdict` is the shared ending branch in `days.py`.
- **Persistence**: `engine/persistence.py` writes JSON through a flushed temporary file and atomic
  replacement, keeping the previous valid file as `.json.bak`. Progress, settings and Moo-dals use it;
  failed writes show a notice. Consumable purchases atomically store a debit and a receipt in the
  profile; `_run_id` and checkpoint `_purchases` prevent duplicate delivery while recovering purchases
  after rewinding. Coffee also records `_coffee_day` and lasts through same-day reloads. Permanent
  equipment retains the existing profile ownership. Checkpoints now include `Story.talk_i`.
  A placed radio and dropped/airborne reusable items return to inventory in a checkpoint; teardown clears
  their old entities so reload cannot duplicate or lose them. Natural day transitions recover them too.
- **Partial objectives**: Friday's clue chain and pickups, Saturday's spark plug, planks, herd rally,
  cabinet key and gun, plus completed favours save through `Story.save_progress`. Only reconstructable
  steps with `save=True` can save a milestone; Sunday's escape still replays as a sequence.
- **Comfort & reading**: Settings has two tabs. FOV 60–110, bob/roll/shake Off/Reduced/Full, optional
  sprint FOV and reading size 100/115/130% persist. Motion controls also apply while driving. Dialogue,
  documents, mail and the journal page at the selected size instead of shrinking or dropping text.
  Reading pages use arrows/Page Up/Page Down (wheel for documents/journal); dialogue uses Space.
  Measured wrapping uses Panda3D TextNode so literal `<` in story clues is not parsed as markup.
- **Physics**: coincident circle contacts use a unit separation direction instead of dividing by an
  epsilon; near-zero contacts preserve direction without huge displacement. Unowned dynamic circles
  participate in collisions when no owner is ignored.
- New checks: `python -B -m unittest discover -s tools -p 'test_*.py'` (persistence and physics),
  `tools/narrativecheck.py` (story branches), `tools/persistencecheck.py` (real purchase/reload APIs),
  `tools/comfortcheck.py [width height]` (layout and settings). Walkthrough supports
  `--ending spare|shoot|empty`, and `--resume` exercises partial checkpoints as well as step boundaries.
- Verified on Windows with offscreen rendering and isolated saves: 22 persistence/physics tests and
  5 narrative checks; seven-day walkthrough with detection and armed mercy; Sunday shoot and empty
  endings; Monday, Friday and Saturday checkpoint replay; purchase, item-recovery and failed-save
  integration checks; enlarged UI/settings/tractor checks at 1200x800, 1024x768 and 1280x720.

### Philosophers round (branch `wip/philosophers`, merged to `main`)
The player's long playtest list, all addressed. The design taste behind it is in the notes below and in
the player's own words: as humorous as it is a thought piece, puzzles you have to think about, no
hand-holding, no sentimentality.
- **Cast = ancient Greek philosophers** (display names only; internal keys unchanged): Moocrates
  (`cowleen`, Socratic questions), Archimoodes (`moozart`; was Moobius: Archimedes, who proves things in the
  sand by the pond: "don't step on my circles", the grains of sand vs Chuck losing count at forty), Moogenes
  (`sirloin`, Diogenes the Cynic: lives like a dog, wants a bucket to live in, "out of my sunlight"),
  Moothagoras (`cowpernicus`, Pythagoras: everything is number, refuses beans, the glasses), Epicowrus
  (`mooriarty`, Epicurus: "death is nothing to us", runs the shop, now called THE GARDEN), Heifercleitus
  (`moomaw`, Heraclitus: the river; widow of Ajax, the bull Chuck called "Big Ajax" after the floor cleaner),
  Cluckydides (the rooster, Thucydides: "the strong do what
  they can"). Display names live in `npc.FRIENDS`, `ui.SPEAKER_COLORS` and the dialogue.
- **The arc**: the herd starts out treating the truck as weather ("you don't argue with weather"), and
  wakes up over the week: Moocrates' question on Monday, the market report (Lemma Two), the first funeral
  ever held on the farm (Thursday), the "sold in bulk" emails (Friday), and optionally the ledger inside the
  plant. Archimoodes works out the trolley problem himself and walks onto the truck (no "moo to accept the
  axiom" any more; the loft scene is all dialogue). The funeral talks about mortality (Epicurus,
  transmigration, "you can't grieve the weather") with no "it's what he'd have wanted". Nobody does
  anything "for" him. The epilogue cards end on a short, dry thought piece (serif font) and branch on
  whether Chuck was shot, the side quests, and the ledger. Keep this register for new lines.
- **Less hand-holding**: objectives say what, not how ("Get into the tool shed", "Make the cattle grid
  safe for hooves", "Find the cabinet key"); far fewer map markers; clues live in the world (the tractor's
  taped notes and a feather on the fuel cap, the cattle grid's examine, chatter). Hints are tiered: a step's
  `hint=` can be a tuple, and each H press goes one level further (`Story.hint`, `hint_level`); the first
  level is a Socratic question. The toolbox rejects 300 with a joke (a perfect game isn't Chuck's perfect).
  The gnome is back to subtle (no rattle, no explicit popup; the headbutt prompt only once the note
  points at him).
- **Deer stand** (`World.build_deer_stand`, `DayScripts._deer_stand`) in the empty yard corner by the main
  gate (`DEER_STAND`): an ammo tin on the platform, a sign saying DO NOT SHAKE. Headbutting a leg sways the
  stand (noise 12) and slides the tin (a charge counts twice: `Game.last_charge`); it falls and opens to two
  shells. Rocks don't shift it. Moo-dal "Do Not Shake".
- **Shells are an item** (`shells`, stackable). Ol' Bessie comes out of the cabinet empty; Q with no shells
  clicks. Shells come from the deer stand or the shop (6 clovers for two). Before the boss, Q says "not
  yet". In the boss intro Chuck notices the cow has his shotgun and whether it's loaded. The finale needs
  a shell left to offer the shot ending (`chuck_shot` flag). The final choice and empty-gun dialogue were
  revised in the reliability and comfort round above.
- **Happy Acres** (`build_plant_inside`, `DayScripts._plant`): a staff door at the back (`plant_back`,
  `PLANT_BACK`) with a keypad and Chuck's sticky note ("the year of the best day of my life"). 2009 (Big
  Ajax's Best in Show: the photo, and Heifercleitus says it in chatter); 1998 (the bowling trophy) gets a
  joke. Inside: the hook rail, tables, drains, a safety board ("4,212 days without an incident"), and the
  intake ledger (`LEDGER`, shown with the new "ledger" document style). Reading it gives a Moo-dal, a
  conversation with Moocrates (`side_quest_talk`), and an epilogue line. `processing` is a room in
  `InteractionSystem.ROOMS`.
- **Golden Clovers on the map**: five in the strip of grass behind the plant (`_clover_patch`), found once
  per profile. The purse is now profile-level (`Moodals.purse/spend/find_clover/owned`, in moodals.json):
  Moo-dal rewards + found clovers - spent. **Purchases carry over** to later playthroughs
  (`Story.apply_owned` on new game and load); coffee and shells are consumables.
- **Sunday**: pulling the fuse kills the house power too, so Chuck gets up for his freezer
  (`chuck_sunday`, `SUNDAY_PATROL`: underwear, flashlight, dawn sight 26 m) and patrols the shed and yard
  while you get to the barn. Once you're driving he runs at the tractor with the pitchfork: at speed he
  dives out of the way and falls; stop next to him for a second and he drags you off (back to the pasture,
  tractor back in the barn, try again). No "climb in" prompt while driving.
- **Chuck**: sees and hears further (`SIGHT_*`, `HEARING` in `farmer.py`), roams more (extra yard legs and
  shorter waits in every day's routine). Dale is never caught; Chuck greets him, finds him odd up close, and
  a noise traced to Dale is "Oh. Just you, Dale."
- **UI**: dialogue box sizes to its text and popups move above it; journal in three measured columns;
  "[Tab] journal & map  [H] hint" on the HUD; documents in note/paper/screen/ledger styles; ChuckOS mail
  is an inbox (`open_mail`); fonts picked per role in `assets.FONT_CHOICES`; the keypad takes typed digits;
  cutscenes and the caught sequence can't be paused; Esc works in the title's Moo-dals screen.
- **World**: house windows are real openings with tinted glass; a barn window by the side door; the
  player's body is drawn in cutscenes (`Player.sync_body`); herd tags 1-50 (no #96); Archimoodes gets up the
  loft ramp (`World.ramp_ends`) and opens the side door himself.
- **No repeated conversations (latest)**: a friend's chatter for the day plays once per conversation
  (`Story.idle_talk` / `_next_chat`, counted per day in `talk_i["<day>:<key>"]`), then a short brush-off from
  `BRUSH_OFF` (days.py). On Monday a friend you've already told about the page gets their chatter, not the
  whole introduction again. Epicowrus' daily chatter now opens the shop (it was unreachable once you'd met
  him). Herd cows draw from one shuffled deck (`talk_i["herd_deck"]`, a separate one from Thursday on), skip
  lines that name themselves, and shrug (`HERD_SHRUGS`) once it's empty.
- **Look-before-you-smash, softlocks**: Friday has three gnomes in the flowerbed (`World.gnome_ents`
  fish / empty / lantern, `gnome_spots`, ias `gnome_0..2`), shuffled per playthrough (`flags.gnome_order`, set
  in `apply_world_flags`). Chuck's flowerpot note says the key is in Gary, "the fisherman who's never caught a
  thing": the bare hook. E offers a headbutt only after you've looked at that gnome (`gnome_seen`); a wrong one
  cracks open empty (`flags.gnomes_broken`, a list of kinds). Saturday's lumber pile has only two long planks
  (`flags.pile_taken`); the third is the shed board you knocked in on Tuesday, still on the shed floor (ia
  `shed_plank`, `flags.shed_plank_taken` removes the `board_fallen` prop). Monday's meeting lost a third; the
  cut lines (Moogenes on Chuck's face, Moothagoras' nice problem, Big Ajax's one-step plan) are Tuesday and
  Wednesday chatter. Radio: Q never sets it down through a fence or wall (raycast, plus a pasture-zone check),
  and on Tuesday you only count as back in the pasture with the radio in your mouth or set down inside, so
  the gate stays open (and Chuck's feed runs keep going) until you've fetched it.
- **Tuesday, Chuck, music**: the radio gets only static until it's set down against the electric
  fence (`near_fence`; the fence is the aerial), then Archimoodes comes to hear the farm report. Chuck can open
  the pasture gate himself (`OWN_DOORS`): without that, shutting it behind you while he was inside left him
  scraping along the fence (find_path falls back to a straight line when there's no route). Chuck's eyes are
  off during cutscenes and dialogue (a catch during the rooster's intro froze the fight). Archimoodes counting
  primes out loud on Thursday brings Chuck running, sure of himself. The fuse box's wall conduit moved to the
  far end (it sat by the FENCE fuse and the generator's fence cable, so the FENCE label looked right); the
  wiring can never match a label (asserted). The truck scene's lament (`sad_theme`, audio 11) is the ending's
  road tune slowed into B minor, from the moment Archimoodes walks out of the barn. The boss intro is a side-on
  two-shot (the camera was at your ear, hiding you), Moocrates stands beside you on the hill, and the epilogue is
  four cards. Tests are silent (`harness.boot` mutes; `BREAKOWT_TEST_SOUND=1` to hear them).
- **The schedule and the story (audit)**. The truck to Happy Acres comes every other Thursday (#12 this
  week); Sunday is different: Chuck is killing #47 himself for Dale's barbecue (the planner says so, and so does
  Moocrates on Monday), which is why he sharpens knives on Saturday. Everyone but Archimoodes and you treats the
  truck as routine at first, each for a real reason: Moocrates is Socrates in the *Crito* ("you can't take the
  grass for years and refuse the truck"), Epicowrus "death is nothing to us", Moothagoras "souls go round",
  Heifercleitus "the river runs one way", Moogenes "throw me over the fence for the crows". Archimoodes
  (Archimedes) is an engineer, not a theorem prover: "give me a lever and a place to stand" (the tractor is the
  lever); maths is only his hobby (trapping the circle between 96-gons, primes when he's nervous). No lemmas,
  proofs or QED anywhere. He hid his #12 under mud on Monday because he'd made his peace and didn't want the
  week to be about him; Moocrates' curiosity about the mud is the trough scene's hook. Only he calls you
  Moodysseus after the page; at the truck it's the trolley problem, and he's the one at the lever. The
  awakening starts at the funeral and is complete on Friday ("there isn't a bargain, there's a price list").
  The plan item (key `score`) is "Archimoodes' Plan". The epilogue: India, jobs, then the short serious note.
  Cast models: Moogenes wears Diogenes' lantern (not the old knight's cape), Epicowrus a Golden Clover behind
  the ear (not the fedora), Heifercleitus just the shawl (the bonnet read as a grey wig).
- **Mechanics in that round**: every item is on the hotbar and Q does everything (throw, fire, set down, put
  on; R still throws as a quiet alias); Ol' Bessie takes a third of Chuck's health; sight 60 m by day (rain 34,
  dawn 36, dark 18, torch 42) and Chuck makes up his mind faster at range; running into a bin knocks it over
  (noise 40); the fuse box can be solved with no pulls (the shed-light fuse's cable runs up to the ceiling
  lamp); the computer's sticky note is readable; the tractor is looked at, not climbed into; herd cows no longer
  buzz in place when blocked (a one-off sidestep waypoint, and a waypoint with no progress for two seconds is
  dropped); HUD objectives wrap and stack by measured height; the house windows' frames were solid plates
  covering the real openings; the paper texture lost its coffee ring and its own ruled lines; fonts are
  Candara / Candara Bold / Cooper Black / Segoe Print; the ending music is a new folk piece (`ending_theme`,
  audio version 10) instead of the composer-era symphony with the cow choir.
- **Polish pass after the crates** (player's notes): the letterbox bars were 0.12 tall and covered the
  bottom of the dialogue box (`UI.LB_H` 0.075, `DLG_BOTTOM` -0.405). Text that has to fit a box is now
  measured glyph by glyph (`ui.text_width`, `ui.wrap_to`; the old character-count guess was off by a third
  for capitals): toasts size to their text and wrap (a long "New favor" ran out of its box), and the
  journal wraps every column for real. Its inventory measures itself first: full descriptions if they fit,
  smaller text if that fits, else a two-column list with one-line descriptions, so it can't run off the
  screen; the HUD is hidden behind the journal. `MeshBuilder.cylinder` caps were wound inside-out (every
  cylinder and cone in the game): upright you couldn't tell, but a trash can knocked on its side looked open
  at the end; knocked props also tipped about their base and sank half into the ground (now lifted by
  `lie`). The tractor's steering wheel is a rim with spokes on a column (it was a solid disc blocking the
  driver's view); Moogenes' bucket sits upside down on his head between the horns (the old knight's-helm
  model had his horns through it, plus a plume); the held bucket has a handle and hangs below the snout.
  **Carry-over**: favour rewards are profile perks now too (`Moodals.add_perk/perks`): the hiding-spot map
  and the lucky horseshoe come with you into later playthroughs, like everything bought from Epicowrus.
- **Crates and hops** (the player's idea: nudging boxes and simple parkour). `world.Pushable`: a crate you
  headbutt (or E) one step along whichever of the four directions you're pushing it; blocked by walls, other
  crates, cows and Chuck; it can't leave its zone, falls off ledges, and goes back home if you leave its zone
  for two seconds (so a wedged crate never strands a puzzle). It has a floor on top. Physics: boxes tagged
  `"climb"` stop blocking a walker once their top is within `climb` of its feet (`Physics.resolve`), and the
  player passes `STEP_UP` (0.55); a hop (`HOP_VEL` 4.6, about half a metre) gets you onto a 0.85 m crate but
  not onto the 1.7 m tractor or over a fence. The three puzzles, in teaching order:
  Tuesday, Chuck's radio is on top of a tall cabinet in the shed (`RADIO_SPOT`): push the shed crate over and
  stand on it. Wednesday, the tractor key is tied to the hayloft rafter (`KEY_SPOT`, rocks just bounce off):
  push the loft crate under it, hop on, and hop again; at the top of the hop your head's by the key and you
  bite it off (`_rafter_grab`). Sunday, you can't climb into the tractor: break the rickety stretch of loft
  railing above it (`_loft_rail`, two headbutts or one at a gallop, loud: noise 22) and step off onto it
  (`on_tractor`, the tractor's top is a floor at `TRACTOR_TOP`). Landing on the tractor any other time slides
  you off the hood. The loft posts moved to clear the drop (16, 18.6, 25.4, 28).
- **The argument** (the player asked for real positions, not philosopher catchphrases). Monday, Moocrates
  asks why Chuck is allowed to do it, and each friend answers from their own philosophy; at the meeting she
  takes every answer apart: Heifercleitus' "the river only runs one way" (but everything flows), Epicowrus'
  "death is nothing to us" (then it's nothing to Chuck, so we could eat him), Moogenes' "natural" (a habit
  that forgot it was a choice), and the humans' old rule that nothing without reason is owed justice (the
  cows are reasoning, so by their own rule they're owed it). No argument moves a man who isn't listening,
  so they escape instead. The thread then runs through the week: a motive isn't a reason (Tue);
  Cluckydides' "the strong do what they can", and the weak can change what they can do (Wed); Moocrates
  asks whether a cow is the kind of thing that adds, and Archimoodes answers that he's only using Chuck's
  arithmetic (Wed, then the truck); Epicowrus notices his consolation works best for whoever holds the rope
  (funeral); custom did everyone's thinking (Fri); Chuck states the rule himself in the finale ("cows don't
  THINK, that's why it's okay") and you answer with it. Moothagoras has held the Pythagorean view (one soul,
  so eating any of us is eating family) all along. The herd's chatter switches from "it's like weather"
  (`HERD_LINES`) to the waking-up lines (`HERD_LINES_LATE`) after Thursday.
- **Your name is Moodysseus.** The herd stops saying a cow's name once she's on Chuck's list ("it makes
  Thursdays easier"), so from the planner page on you're Forty-Seven, and Moocrates catches herself doing
  the same to Archimoodes. At the funeral they notice they've said his name all night; on the hill at the
  end Moocrates says yours. The nameplate follows (`Game.player_name`, flags `on_list` / `renamed`).
  Archimoodes points out that Odysseus escaped the Cyclops as "Nobody".
- **All cow names are Greek** (the player's call): Moobius became Archimoodes, Big Earl became Big Ajax
  (password BIGAJAX), Clarabelle became Echo (who repeats whatever she heard last), and the whole herd
  (`npc.HERD_NAMES`, 42 names). A named herd cow's first line is her own (`story.HERD_SAYS`): Xenophanes on
  gods drawn by whoever holds the brush, Chrysippus on the "no reason, no justice" rule, Aristotle (the cow
  who's bought in), Plutarch, Porphyry, Homer's cattle of the Sun, and so on. Chuck only ever uses numbers.
- **Fuse box puzzle (Sunday)**: three fuses on the shed wall labelled FENCE, HOUSE and SHED LIGHT, and
  Chuck's note: "the electrician says every label is wrong". The true wiring is one of the two derangements
  (`flags["fuse_map"]`, picked once per run). The fuse marked HOUSE is always safe to pull first (fence or
  shed light), and what happens tells you the rest. Pulling the real house fuse kills the porch light and
  the freezer: Chuck gets up and walks into the shed (he has the shed key on Sunday: `door_keys`) to put it
  back (`_chuck_fixes_house`), then patrols. The fence fuse sets off the fence alarm, which also gets him up.
- **Not reproduced**: "headbutting in the shed opened the menu". 96 scripted headbutts in every direction
  inside the shed opened nothing; the likely culprit is the Moo-dal banner (knocking things over in there).
- Textures added since the last version bump are painted on launch (like sounds).

### Bed, doors and boss round
- HUD: the stamina bar sits bottom-left (it used to collide with the hotbar on 3:2 / 16:10 screens), and
  `UI.relayout()` re-anchors edge-pinned HUD pieces when the window changes shape (fullscreen toggle).
- Chuck in bed: `BED_SLEEP` / `BED_GETUP` in `days.py`. The "sleep" pose lays him out along +z from his
  feet, 0.8 m up; boots to nightcap he's 2.7 m long lying down, so his feet go at z 45.1 to keep the cap
  off the headboard. The quilt over him (`World.fit_bed_covers`) is built the first time he lies down:
  a height field over the mattress lifted over each of his parts' bounding boxes with a soft fall-off,
  ending below the shoulders with a turned-down sheet. `Farmer.update` shows it while he's asleep in bed. Stirring uses the `sleep_look` pose (head turns
  on the pillow) instead of standing him up in the bed.
- Light sleeper (`farmer.py`: `_hear_asleep`, `_disturbance`, `get_up`, `back_to_bed`): noises inside the
  house add to `drowse`; a thrown item, a moo, the radio, the toilet or a gunshot wakes him outright,
  about three galloping strides do too, a door or the nightstand drawer just makes him stir (the drawer
  is silent if you're sneaking). Stirring, his eyes open after half a second. Fully awake he gets up at
  `BED_GETUP` with the flashlight and the bedroom/hall lights on, investigates, then walks back to bed
  (`tobed` state) and the lights go off. Only in bed with a `getup` spot; the porch nap only stirs.
- Doors left open (`Farmer._check_doors`): a door the player opened (`Door.player_opened`, set in
  `DayScripts._toggle_door`) that Chuck then sees while awake makes him suspicious (a line, the "?" and
  the meter at 0.45), and he walks over and shuts it. Doors opened by story scripts don't count.
- Cows glowing at night: the herd's merged far-LOD mesh (`_merged_copy` in `npc.py`) copied the part's
  whole net ShaderAttrib, which snapshots every scene-wide input (sun, ambient, fog, lamps). A copy made by
  day kept daylight after dark. It now takes just the shader plus the per-entity inputs.
- Boss fight (`ChuckBoss` in `combat.py`, `d7_boss` in `days.py`): Chuck has 6 HP and the bar empties
  exactly when he goes down (it used to hand over to the finale at 4 of 12, so the bar sat at a third);
  longer openings (windup 0.95 s, stuck 3.2 s, winded every 2 throws for 3.5 s). Still 3 hearts (the
  player asked to keep it at 3). Losing resets the whole fight (Chuck to full, your shells back).
- Ol' Bessie fires: Q with the shotgun selected (`Game.fire_shotgun`), one `shells` item per shot (see the
  philosophers round for where shells come from). 3 damage and knocks Chuck flat whatever state he's in.
- Earlier this round: farmhouse furnished room by room; TV and ChuckOS screens; the moo-hole wire sags
  and is held up by the boot; grass/flowers no longer grow through floors; porch roof no longer pokes
  into the living room; hotbar deselect (press the selected number again); the held item follows removals.

### Windows-machine round (local session, after the cloud round above)
- Black screen after loading: Continue resumed past a day's opening step, and that step owns the fade-in,
  so the screen stayed black. Fixed in b4ddd90 (see its message); verified on the real machine: New game
  and Continue both fade in, and `--resume` passes for days 1-2.
- `gpuprobe` (signature `probe3`) now also fails a feature if the probe frame comes out black, not only if
  the child process crashes: a driver can break the offscreen path without crashing. This machine reads
  ~134/255, the cutoff is 2.
- `main.py` and the test harness set `sys.dont_write_bytecode`: the user doesn't want `__pycache__` in the
  project. Test screenshots go to `Documents/My Games/BREAKOWT/test_screenshots/` (override with
  `BREAKOWT_TEST_SHOTS`), not the repo. Tests save to a temp folder (`BREAKOWT_SAVE_DIR`), never over the
  player's save.
- Earlier on this machine: the title menu's click areas fill the gaps and the highlight follows the
  cursor (measured live in fullscreen); Continue only appears once a story step is done; the sound pass
  (mastered loudness per category, 36-100 s music, positional farm ambience, slide whistle/bonk) is
  waiting on the player's ears.

### Freeplay round: Moo-dals and a farm that answers back
- `moodals.py`: 23 achievements for freeplay (moo 50 times, make Chuck trip, knock over every prop, get the
  herd to moo back, a day without being caught, find the bathroom mirror, ...). They are the only source of
  Golden Clovers (Mooriarty's shop currency): `Game.clovers()` = total Moo-dal payout minus
  `flags["clovers_spent"]`. (The player asked for no collectibles, so the 20 hidden clovers are gone.)
  Progress is a profile, `saves/moodals.json`, separate from the
  checkpoint save, so it carries across playthroughs and survives reloads. UI: banner on unlock
  (`UI.moodal_banner`, queued), list screen `UI.open_moodals` from the title screen's Settings (not the pause menu),
  and a count in the journal.
- `Game.event(name, **kw)` is the hook: the player (moo, hop, step), farmer (chuck_trip, dale), game
  (interact, knock, caught, noise) and story (day_start, herd_talk) call it; `Moodals.on_event` and
  `Life.on_event` listen. It swallows exceptions from those two: decoration never breaks the story. To add
  a Moo-dal: a row in `MOODALS`, a `GOALS`/`SET_GOALS` entry or an `unlock()` in `on_event`.
- `life.py`: birds (8 spots, ground and perched; scatter when you come close, gallop or make a noise; only
  near the player and by day), butterflies by day, fireflies at night, water rings ahead of you when you
  wade (and around herd cows in the pond), dust when Chuck runs, hoofprints in the mud (fade after a
  minute). Moo and the herd moos back; after dark the frogs (near the pond) and the owl (north of the
  cowshed) answer; the frogs hush when you walk up. A thrown thing that hits Chuck makes him yelp and
  come looking (`Life.check_chuck_hit`, outside the boss fight); he rights knocked-over props he walks up
  to. Headbutting Cardboard Chuck spins him. Cost measured on this laptop: ~0.8 ms/frame by day,
  ~0.3 ms at night (fireflies and butterflies use Panda's `setPos`/`setH` directly; Ursina's property
  setters were the expensive part).
- Herd cows you lean on step sideways out of your path (`HerdCow.update`, `_shoved`). Two cows standing
  shoulder to shoulder used to wall off the escort route for the bot, and are annoying for a player too.
- Audio v9 adds `moodal`, `bird_flutter`, `frog_chorus`, `owl_hoot`.

### Player feedback round (playtest notes, all addressed)
- **Every item has a use.** Holdable = on the hotbar (Q use / R throw); the rest live in the journal and
  work by themselves (keys). Pencil: Moobius writes his proof with it. Pliers: needed to pull the live
  fuse on Sunday. Radio: [Q] sets it down playing, Chuck comes to switch it off (also the way to get him out
  of bed on Saturday night). Proof (item key still `score`): [Q] reads it out, the herd argues about it and
  Chuck stomps to the pasture gate to shush them (`score_use`, 45 s cooldown, sound `moo_herd_argue`, noise
  source `herd_hum`). Boot and tin can are throwables.
  The spare key stays in the front door once used; the tractor key is used on Sunday; no fuse item.
- **Hotbar has no cap** (it was silently 9, which hid late items like the spark plug): keys 1-9 and 0, scroll
  for the rest, the bar shrinks past ten slots.
- **Chuck handles doors** (`Farmer._doors_tick`, `OWN_DOORS`): pathfinding goes through his own doors
  (`find_path(through=...)`), he opens them when he reaches them and shuts them behind him. A door the
  player left open on his route gets a remark and he walks through it, instead of shutting it and opening
  it again (that was the Friday "open/close glitch"). Friday's routines no longer script the front door.
- **Sight** 30 m by day (was 24), 23 in rain, 9.5 in the dark, 27 in the torch beam; same 110° cone.
- **Asleep, walking wakes him** (`footfall` noise, only while he sleeps, only if not sneaking), faster up
  close and in the house; galloping is loud at any distance under 9 m.
- **Cameras** aim with `game.aim_camera` (yaw/pitch, zero roll). Ursina 8's `look_at` rotates the shortest
  way from the current orientation, so a cut facing the other way flipped the boss intro upside down.
- **Boss takes 8 hits**, one per landed blow whatever it was (shotgun included).
- **Truck tailgate** drops to a ramp, Moobius walks in over a temporary floor, a stand-in rides away.
- **Barn windows** (`wall_gaps` takes an optional sill: invisible pane, see-through both ways, trim via
  `_window_frame`): north at cow height, east south of the silo, east gable in the loft north of it.
- **Moozart is now Moobius**, a logician. Only the display name changed: the key is still `moozart`
  everywhere in code, sounds, flags and saves. He wears a bow tie and builds the Escape Theorem across the
  week: Lemma 1 (Chuck can't count past forty, Mon), Lemma 2 (the market report: a cow is worth more to
  Chuck stopped than walking, Tue), Lemma 3 (the rooster is on time, Wed); the ear tag shows he's #12. The
  cast was later recast as Greek philosophers (see the philosophers round).
- **Dialogue** rewritten for more jokes and less sentiment (the player's words: funnier, edgier, the puns
  are good but it was a bit innocent). Keep that register for new lines. The soft scenes were then rebuilt
  as comedy (the player's pick, plot unchanged, Moobius still goes on the truck): Thursday's vigil is
  Moobius's funeral going off the rails (Sir Loin's eulogy, a sad trombone, Mooriarty selling "signed"
  hoofprints); Saturday's stargazing is a dress rehearsal at the oak (Cluck's "quiet" practice crow, Chuck's
  light flicks on, you charge the oak); the ending is one exchange on the hill cut off mid-word by a hard cut
  to black, then short epilogue cards and straight back to the title. No credits roll.
- New sounds are generated on launch without a version bump (assets fill in missing files).

### Verified
- Crates and hops: `--day 1 --to 7 --caught all --detect`, `--day 2 --to 3 --resume` and `--day 7 --to 7
  --resume` pass. The bot does each puzzle for real (headbutt pushes from behind the crate, a real hop with W
  held, the hop-grab, two headbutts on the railing, walking off the loft edge). A drop onto the tractor on a
  weekday slides you off; navcheck is clean.
- Greek names + fuse box: `--day 1 --to 7 --detect` passes; the bot pulls the fuse marked HOUSE first and
  reasons from what happens. A scratch test pulled the real house fuse: Chuck got up, walked into the shed,
  put it back, carried on patrolling, and the fence fuse then ended the step.
- Philosophers round, on the Windows machine: `--day 1 --to 7 --detect` passes (the bot now also shakes the
  deer stand, opens the plant, reads the ledger, picks the clovers, fires one shell and keeps one for the
  shot ending). A scratch test stalled the tractor next to Chuck on Sunday: he drags you off, you're back
  in the pasture, he patrols again, and the tractor starts again. `tools/uishots.py` covers the new
  note/mail/ledger documents and the Moo-dals screen.
- Freeplay round, on the Windows machine: `--day 1 --to 7 --detect` passes; a scratch test mooed at the
  herd (answers), scattered a flock, hit Chuck with a rock (yelp, investigate, Moo-dal), watched him tidy a
  knocked prop, waded (rings), got the frogs to answer at night, and opened the Moo-dals screen.
- On the Windows machine (build 1a72578 + this round): `--day 1 --to 7 --detect` (passed, including a
  real catch and the shotgun hit), `--day 1 --to 2 --resume`, fullscreen title at 2880x1920, New game and
  Continue from the title.
- `--day 1 --to 7` (the boss plan fires the shotgun once and checks it lands), `--resume` for days 5-7,
  `--day 6 --to 6 --caught all --detect`. The bot sneaks for the nightstand drawer, and if it's caught for
  real (not on purpose) it waits for the catch to play out and restarts the step's plan.
- Boss: a scratch test shot him (6 -> 3 HP, knocked flat, 1 shell left), lost the fight, and got Chuck
  back at 6/6, phase 1, full hearts and 2 shells; the bar hits 0 exactly when he goes down.
- Chuck: rock in the living room -> gets up, investigates, back to bed under the quilt; galloping in the
  house wakes him after a few strides; a front door left open gets noticed and shut.
- Full `--day 1 --to 7 --caught all --detect` passed after the drawer fix.

## Run
```
python main.py            # fullscreen
python main.py --windowed # dev window
python main.py --day 3    # start on Wednesday (with the flags a normal run would have)
python main.py --debug    # F5 skip step, F6 next day, F7 teleport to objective, F8 toggle Chuck's eyes, F9 print position
```

Controls: WASD walk, mouse look, Shift gallop, C/Ctrl sneak, Space hop, E interact, left click headbutt,
right click kick, R throw, Q use selected item (fires Ol' Bessie), M moo, 1-9 / scroll wheel pick item (press its number again to put it away), Tab/J journal + map,
H hint, Esc pause, F11 fullscreen, F12 screenshot. In the tractor: W/S throttle, A/D steer.

Settings (title screen or pause menu) has volume sliders, mouse sensitivity, invert Y, fullscreen and
Graphics: Low / Medium (default) / High, plus the Comfort & reading controls described above.

## Rendering and performance
- The 3D scene is drawn into an offscreen buffer (`engine/postfx.py`) and put on screen by one pass that
  does FXAA, plus a light sharpen when upscaling. The UI draws on top at full resolution. The Graphics
  preset (`QUALITY` in `game.py`) caps the scene's height: Low 720 px, Medium 1080 px, High native with
  4x MSAA. On a high-DPI laptop panel this is the biggest saving.
- Sun shadows: our own depth map (packed into an RGBA8 texture, compared by hand in the shader). No
  `sampler2DShadow` / `p3d_LightSource`, which crashed the Adreno driver on Windows on ARM. Low has none;
  Medium uses a 1024 map redrawn every other frame; High 2048, every frame.
- The main shader has no `discard` (alpha test): all world textures are opaque, and a discard turns off
  early depth rejection for everything using the shader, which costs a lot on tile-based mobile GPUs.
- Herd cows beyond `herd_lod` metres switch to a merged one-piece copy of their model (1 draw call instead
  of 8). Ursina's per-frame mouse picking is skipped while the cursor is locked.
- Performance pass (measure with `tools/perfcheck.py`, check pictures with `tools/perfshots.py`, behaviour with
  `tools/perfunits.py`):
  - `engine/fastloop.py`: Ursina's update task visits only entities that aren't `ignore` (it walked all ~2,700
    every frame), and `entity.enabled = <what it already is>` no longer re-stashes the node.
  - `engine/opaque.py`: Ursina gives every model TransparencyAttrib M_dual, which Panda draws in two passes. A
    sweep switches world entities with nothing see-through (colour, vertex colours, texture alpha) to M_none;
    a later see-through colour or new texture/model puts it back. Set a transparency yourself if you need one.
  - `engine/shading.py` `LiveInputs`: the per-frame scene uniforms are PTAs written in place, so render's state
    doesn't change every frame (that made Panda recompose every node's state: ~300 dead RenderStates a frame).
  - `engine/postfx.py`: when the scene is drawn well below the window size, FXAA/grade/glow run once per scene
    pixel and only a stretch-and-sharpen runs per window pixel.
  - `ui.WText`: setting the same words again doesn't rebuild the text. `Physics.zones_named` indexes zones.
  - Env switches for A/B runs: `BREAKOWT_FASTLOOP=0`, `BREAKOWT_OPAQUE=0`.
- `engine/gpuprobe.py` checks once, in child processes, that shadows and the offscreen buffer render
  without crashing and without coming out black, and caches the answer in `gpu.json`
  (`Documents/My Games/BREAKOWT/gpu.json`; delete it to re-check). `BREAKOWT_SHADOWS=0/1` and
  `BREAKOWT_POSTFX=0/1` override the check. The probe opens a tiny real window for a second: offscreen
  buffers never reach the failing driver path, so an offscreen probe passes when the real game wouldn't.

## Code map
- `main.py` → `breakowt/app.py` (window, fonts, loading screen) → `game.py` (`Game`: state, input, update loop).
- `story.py`: title screen, day runner, step/hook system, checkpoints, conversations, shop, epilogue cards.
  Every story step is idempotent and records a flag; a checkpoint is the day plus flags plus inventory,
  and world state (doors, props, who's where) is rebuilt from flags at the start of each day
  (`apply_world_flags` in `days.py`).
- `days.py`: the seven days as generators, plus the in-game documents and idle chatter.
- `world.py`: terrain, buildings, props, colliders, zones, nav graph (`build_nav`, `find_path`).
  The farmhouse (`build_house`) is furnished room by room with small helpers (`_fbox`/`_fcyl` place parts
  in a piece of furniture's own frame, plus `_picture`, `_curtains`, `_baseboard`, `_chair`). MeshBuilder
  `rot=(a, 0, 0)` with a positive `a` tips the top of an upright part towards +z. Grass and flowers skip
  the footprints in `World.ROOFED`. The moo-hole's bottom wire is its own entity (`set_moohole_wire`).
  `Door.center()` / `Door.player_opened` feed Chuck's open-door check.
- `player.py`, `farmer.py`, `npc.py`, `combat.py`, `vehicle.py`, `models.py`, `ui.py`, `items.py`.
- `moodals.py` (achievements) and `life.py` (wildlife and reactions), both fed by `Game.event`.
- `steamlink.py` (Valve's library, no engine in it) and `steamplay.py` (what the player sees of it): STEAM.md.
- Any node that copies a render state (like the herd LOD) must not copy the net ShaderAttrib: scene-wide
  inputs live on `render` and are updated every frame, and a copied attrib freezes them.
- `engine/`: `shading.py` (GLSL, shadows, time of day), `postfx.py`, `gpuprobe.py`, `meshbuilder.py`, `physics.py`, `audio.py`, `script.py`, `assets.py`, `boot.py`.

## Testing
The tools run the real game at a fixed 30 fps clock. On Linux wrap them in Xvfb as below; on the Windows
machine run them directly (`python -B tools/walkthrough.py --day 1 --to 7 --detect`), which opens a small
game window. A full `--day 1 --to 7` takes about 2 minutes there.

Real fullscreen checks on Windows: a tool call's child processes are killed when the call returns, so
launch, capture and close inside one command. Find the game window by enumerating the process's windows
(`FindWindow(null, "BREAKOWT")` missed it), bring it forward before `CopyFromScreen`, and make the capture
process DPI-aware. Don't move the player's mouse or inject keys without asking first.
```
xvfb-run -a -s "-screen 0 1280x720x24" python tools/walkthrough.py --day 1 --to 7   # full playthrough bot
xvfb-run -a -s "-screen 0 1280x720x24" python tools/walkthrough.py --day 5 --to 5 --shots   # one day, screenshot per step
xvfb-run -a -s "-screen 0 1280x720x24" python tools/walkthrough.py --day 2 --to 2 --detect  # with Chuck's eyes on
xvfb-run -a -s "-screen 0 1280x720x24" python tools/walkthrough.py --day 1 --to 7 --caught all  # get caught once in every step
xvfb-run -a -s "-screen 0 1280x720x24" python tools/walkthrough.py --day 1 --to 7 --resume     # Continue from every checkpoint
xvfb-run -a -s "-screen 0 1280x720x24" python tools/uishots.py   # every UI screen
xvfb-run -a -s "-screen 0 1280x720x24" python tools/smoke.py     # boot + title + a few seconds of day 1
python tools/navcheck.py                                           # nav graph connectivity
```
Screenshots go to `Documents/My Games/BREAKOWT/test_screenshots/`. The walkthrough bot has one plan per story
step (`p_<step key>` in `tools/walkthrough.py`); a new step needs a new plan or the run fails with a
state dump when the step's time limit runs out.
