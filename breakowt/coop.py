"""Co-op mode: two to four cows on one farm, three short levels that need everyone.

Separate from the story. Picked from the title screen (Co-op), or started with --coop-host /
--coop-join ADDRESS. Single-player never touches this file.

The host runs the level, Chuck and the clock. Everyone (host included) sends their cow's position and
a moo counter; the host sends back one small block with everything else (netproto.set_game), the words
(objectives, notes) in a packet of their own (set_text), and every machine, the host too, draws the farm from that block. So what you see is always what the host decided.

Levels (each one a few stages long, each with its own two-cow trick and its own way out)
  1 Wire Cutters   Two latches open the pasture gate. The shed door springs shut unless a cow stands on the
                   plate outside it, so one holds while the other fetches Chuck's wire cutters. Cutting through
                   the south fence is loud and Chuck walks that fence: one cuts, the other lures him away.
  2 Hay Loft       The loft ramp is boarded up. One cow braces under the loft edge and lifts the other up.
                   The loft cow shoves the bales over the edge (Chuck hears them land); they get carried, one
                   at a time and slowly, to the east fence, where three of them make steps up and over.
  3 Lights Out     Night, and Chuck's torch is dead: you only see him up close, unless a cow is up on the hay
                   stack keeping watch, which shows him to everyone. Hold the lever to open the main gate,
                   then two cows carry the plank over the cattle grid (so the lookout has to come down).
"""
from __future__ import annotations

import getpass
import os
import math
import random
import socket
import traceback

from ursina import Entity, Text, camera, color, destroy, scene

from . import coopcoat, coophay, coopherd, coopintro, coopshare, cooptruck, models, netproto, steamlink
from .cooplevel import OUT_OF_SIGHT
from .cooptruck import BY_OAK as _BY_OAK, L4_IN, L4_OUT, PLANT_BACK, PLANT_LAMP       # (the checks ask for them here)
from .interact import Interactable
from .items import ITEMS, the
from .marker import YELLOW as MARK_YELLOW
from .engine.meshbuilder import MeshBuilder
from .engine.shading import SHADOW_MASK
from .npc import Walker, ang_diff
from .player import EYE, EYE_SNEAK, RADIUS as PLAYER_R, STEP_UP
from .world import BARN, COWSHED, FARM, GATE_PASTURE, GATE_Z, LOFT_Y, PASTURE, PLANT_LAMPS, coop_at, in_pond, terrain_y

COOP_DAY = 100          # what "day" a co-op cow reports, so story-mode tools never mistake it for a day
FRIEND = "cowleen"      # Moocrates, the story's first friend, sees co-op cows off at each level
NEED = 2                # cows a two-cow task needs (fewer if fewer are playing)
MOO_REACH = 42.0        # how far off Chuck hears a moo in co-op (half that through a wall)
GALLOP_REACH = 15.0     # a galloping cow's hooves (single player's number; co-op uses the run meter below)
# Running rings your bell. RUN_RING: seconds of galloping before it starts (a quick dash across a gap is free).
# RUN_REACH: how far it carries at its loudest, by level: the open pasture in the morning; less at noon in the
# busy yard; furthest at night, when the farm's quiet; least in the plant, where the walls swallow it.
GATE_OUTSIDE = (-16.5, -35.0)    # where Chuck stands to shut the pasture gate (its yard side)
GATE_NOTICE = 30.0              # how far off he notices it standing open
RUN_RING = 1.6
RUN_REACH = [28.0, 22.0, 36.0]

# Moocrates (_BY_OAK) waits by the Old Oak in the pasture on every level, not right beside the cows at the start, and
# Epicowrus is always in his hideout (Ethan: "should always have the same locations, and need to be reachable in every
# level"). So every level starts in the pasture, or in the cowshed on it, with the way out of it open or the first thing
# to work out; the last one starts in the plant, where he's shut them for getting out five times, and then it's open too.
# "plan" is the gist of the level, start to finish, and it's up the whole time, over the step you're on (Ethan: "it needs to
# explain the gist of what you are supposed to do overall ... we dont ONLY know the immediate next instruction but the entire
# plan"). "line", what Moocrates says as it starts, is the same thing in his words. "places" are the names on Tab's map.
# Every step says where it is, by the compass: that's what the compass is for.
#
# A cow starts off looking at Moocrates (he's the one talking to her) or at the level's "face", not at the first thing to
# do (Ethan: "a logical direction rather than literally facing the objective").

LEVELS = [
    # These three start shut in, and how you get out is the first trick: two latches at once in the cowshed, then a
    # trough it takes two to shove, then a leg up over the fence.
    dict(key="cutters", name="Wire Cutters", sub="Chuck has the only wire cutters",
         sky="morning", spawn=(-52.0, -5.0, 180.0), face=(-45.0, 1.5),      # (the stalls, and her own number)
         friend=_BY_OAK,
         plan="The way out is the south fence. It's electric, so you'll need Chuck's wire cutters from the little tool shed, "
              "and a cow to keep the power off while the other one cuts.",
         places=[(-3.1, -22.0, "Wire cutters"), (14.0, -38.6, "Fence breaker"), (10.0, -76.4, "Red ribbon")],
         line=["Chuck never checks the south fence. It's electric, so he thinks he doesn't have to.",
               "He keeps wire cutters in the little tool shed. One of you could cut, if the other one was standing on the "
               "breaker.",
               "But you're in here, so doors first. One of you lifts the bar while the other slides the bolt."],
         # (his question, if you're standing with him and ask again: the hint first, then this)
         ask=["One of you holds and one of you goes. Did you decide which, or did it just happen?",
              "It usually just happens. I'd look into that."],
         hints=[["They're both where the doors meet: the bolt's on the left and the bar's on the right.",
                 "One of you on each, at the same time."],
                ["The big wooden gate out of the pasture has a hook at each post.", "Lean on both at once, one cow at each."],
                ["The tool shed's door stays open while someone stands on the spot outside it.",
                 "One holds, the other grabs the cutters off the back wall."],
                ["The fence is electric. The breaker button in the middle of the dirt yard turns it off, but only while "
                 "a cow stands on it: one stands on it, the other cuts.", "Cutting is loud. Moo (M) to pull Chuck away, or kick the hen house door to keep him busy."],
                "Through the hole you cut. Everyone out."],
         again={1: ["Chuck's shut the pasture gate on you. Lean on it, anywhere along it.",
                    "One cow's enough now it's been opened once."]}),
    dict(key="loft", name="Hay Loft", sub="One bit of fence past the silo has given way. With something to stand on...",
         sky="noon", spawn=(-30.0, -58.0, 124.0),
         friend=_BY_OAK,
         plan="A bit of the east fence has come down, out past the silo. It's still too high to hop, but Chuck's left the "
              "barn open, and there are loose hay bales up in the loft. Three would make steps.",
         places=[(-17.2, -66.1, "Trough"), (22.0, 5.0, "Hayloft"), (78.4, 6.0, "Broken fence")],
         line=["A bit of the east fence has come down, out past the silo. It's still too high for a cow. It wouldn't be if she "
               "had something to stand on.",
               "Chuck's left the barn open, and there's a loft full of loose hay bales. Three would do it.",
               "He padlocked our gate after this morning. But the gap in the southeast corner, he only shoved his old trough "
               "into. Push it out together."],
         ask=["She braces, and you climb up on her back. Which of you got into the hayloft?",
              "If you say both, I'll want to know what she was doing on the ground."],
         hints=[["The trough's heavy. Both of you lean on it from this side.", "It scrapes, and Chuck can hear it. Be quick."],
                ["In the barn, under the loft: one cow on the brace, the other walks into her.", "That's a leg up."],
                ["Walk into a bale from behind and it slides. Push it off where the railing's missing.",
                 "Chuck hears it land and takes away any he finds. Have someone below to grab it with E."],
                ["Carry them one at a time to the broken bit of fence, east past the silo. E picks up and puts down. The last "
                 "one goes on top, so one of you gets up there and the other one hands it to her.",
                 "Go while Chuck's round the back of the house. A cow on the feed sacks by the silo can watch him."],
                "Three bales make the steps. Up and over, everyone."]),
    dict(key="dark", name="Lights Out", sub="Penned in for the night. Chuck's out there, listening",
         sky="night", spawn=(-31.0, -37.0, 90.0),
         friend=_BY_OAK,
         plan="Out by the main gate, up north. A lever opens it, but the lever's under the yard light, where Chuck can see "
              "you. So put the light out first, and lay a plank over the cattle grid.",
         places=[(-19.5, -50.0, "Water butt"), (-30.0, 71.0, "Plank"), (42.8, 46.0, "Fuse box"), (34.0, 76.0, "Gate lever")],
         line=["The lever for the main gate is up north, under the yard light. He can see you anywhere in that light. So see to "
               "the light first.",
               "And there's a cattle grid in front of the gate. The plank by the hay stack would go over it.",
               "He's barred our gate tonight, from the yard side. One of you could get over the fence on the other's back, by the "
               "water butt on the east side, and let her out."],
         ask=["He's out there in the dark, listening for you. You're in here, listening for him. Which of you is "
              "penned in?",
              "You'll say he can go to bed whenever he likes. Has he?"],
         hints=[["By the water butt on the east fence: one of you braces against the fence, the other walks into her "
                 "and climbs over.", "The one outside can let the other out."],
                ["The pasture gate's barred on the yard side. The cow outside can lift the bar off it: E.",
                 "Then the gate swings open for the one still in."],
                ["Cows can't cross the cattle grid at the main gate.",
                 "The plank beside the hay stack near the gate bridges it. It takes two."],
                ["The fuse box on the farmhouse wall facing the silo runs the yard light and the gate camera.",
                 "Hold it till it pops. Chuck comes to look, so don't hang about."],
                ["The lever under the yard light, along the fence from the main gate, opens it, for a few seconds.",
                 "Someone up on the hay stack by the grid can see Chuck coming."],
                "Over the plank and out the main gate, everyone."]),
]

# the levels with a file of their own (cooplevel.OwnLevel), by the same number: what's in here asks them for the rest
OWN = {}
if os.environ.get("BREAKOWT_COOP_L4", "1") == "1":      # BREAKOWT_COOP_L4=0 plays the first three only
    for _own in (cooptruck.TruckLevel, coophay.HayRun, coopcoat.CoatLevel, coopherd.HerdLevel):
        OWN[len(LEVELS)] = _own
        LEVELS.append(_own.DATA)
# the order they're played in, one long day of it. A level's number everywhere else in here (lv) is its place in
# LEVELS, which never changes; its place in ORDER is the number a player sees
ORDER = [n for n in (0, 1, 4, 5, 2, 3) if n < len(LEVELS)]


HERD_LV = next((i for i, L in enumerate(LEVELS) if L["key"] == "herd"), 0)      # Everybody Out: the open farm


def by_number(n):
    """The place in LEVELS of what a player calls level n (--coop-level); 0 is the open farm."""
    if int(n) == 0:
        return HERD_LV
    return ORDER[max(1, min(len(ORDER), int(n))) - 1]


def level_no(lv):
    """The number a player sees, or 0 for the open farm (Everybody Out): it isn't one of the numbered ones."""
    return ORDER.index(lv) + 1 if lv in ORDER else 0


def titled(lv):
    """What a level's called on the screen: "Level 2: ...", or only its name."""
    return (f"Level {level_no(lv)}: " if lv in ORDER else "") + LEVELS[lv]["name"]

# level 2 starts in the pasture: after level 1 Chuck padlocked the gate, but he only shoved his old hay feeder into
# the gap under the sagging wire. It's too heavy for one cow; two shove it out into the yard, and the rotten bottom
# wire comes away with it. The scrape carries a little way, but at noon Chuck's up round the farmhouse.
L2_TROUGH = (-17.15, -66.1)     # jammed in the gap from the yard side
L2_TROUGH_OUT = 2.8             # how far out it has to go: clear of the gap and of the path round it
L2_TROUGH_SNAP = 0.9            # ... and how far before the wires he twisted round its ends come off
L2_PUSH = (-19.5, -66.1)        # where you shove from, inside
L2_PUSH_SPEED = 0.55
L2_SCRAPE = 26.0
# level 3 starts in the pasture for the night, the gate barred on the yard side. A way out no other level has: one
# cow braces against the east fence by the water butt and the other climbs onto her back and over (a leg up over
# the fence, cow on cow). Then the cow outside goes round to the pasture gate and lifts the drop bar out of its
# brackets (E), and the gate swings open for the other.
L3_BOOST = (-19.5, -50.0)       # the brace spot, inside the east fence
L3_BOOST_OUT = (-16.2, -50.0)   # where the climber comes down, outside
L3_BOOST_SECS = 1.0             # the climber has to stay against her that long
BOOST_SPOTS = {"loft": (13.0, 2.4), "dark": L3_BOOST}      # where one cow stands to be climbed on, by level
L3_BAR = (-16.7, -35.0)         # where the cow outside stands to lift the bar (yard side of the pasture gate)
# the herd, back as scenery: how many graze the pasture by day, and the stalls they lie in at night
HERD_DAY = 14
HERD_STALLS = [(-64.5, 0.4, 175.0), (-61.5, 0.6, 185.0), (-58.5, 0.4, 170.0), (-49.5, 0.5, 190.0),
               (-46.5, 0.4, 180.0), (-63.0, -8.0, 95.0)]

# level 1: the pasture gate's two latches, the shed's spring door, the cutters, and the weak spot in the south fence
L1_RESPAWN = (-31.0, -35.0, 90.0)
# inside the cowshed's front doors: one lifts the bar and the other slides the bolt, both at once. Side by side, where
# the doors meet (they were at either end, seven metres apart, and you couldn't see each other's from your own)
CS_BAR = (-53.6, -10.4)
CS_BOLT = (-50.5, -10.4)
L1_LATCHES = [(-21.5, -26.0), (-21.5, -44.0)]
L1_SHED_PLATE = (-1.9, -25.2)
# hay by the shed button: a wall of bales east of it (his round runs north-south 5 m east) and a stack across the
# north end (where he turns at the shed door). Since he also checks the pasture gate (walking west along z -34 to
# look at it, and over to it to shut it) the button needs cover from the west and south-west too: a row of two
# south-west of it, and the east wall one bale longer to the south (he turns to face west at (3, -34) and looked
# past its end). It's still open to the south and the west for the cows; x, z, rotation
# (kept far enough off his lane and the yard's paths that nobody walking past snags a corner)
SHED_HAY = [(1.1, -30.6, 0), (1.1, -28.4, 0), (1.1, -26.2, 0), (1.1, -24.0, 0), (1.1, -21.8, 0),
            (-2.1, -20.1, 90), (0.1, -20.1, 90), (-4.4, -29.2, 90), (-6.6, -29.2, 90)]
# Chuck's wire cutters hang on a pegboard on the tool shed's back wall, north of the loose board, with their outline
# painted round them. L1_CUTTERS is the floor spot in front of them (where E takes them from, and the ring);
# L1_CUTTERS_WALL is where they hang. (They used to sit at the generator's spot, inside the generator: invisible.)
L1_SHED_WAY_IN = (-3.1, 0, -22.0)       # x, y, z: in front of the tool shed's door
L1_CUTTERS = (-11.1, -19.7)
L1_CUTTERS_WALL = (-11.84, 1.3, -19.7)
L1_CUT = (10.0, -76.4)
L1_CUT_SECS = 7.0       # (ten was a long time to stand there for the first level: Ethan, "a little too hard")
L1_OUT_Z = -79.0
L1_BREAKER = (14.0, -40.0)     # the electric fence's breaker: off only while a cow leans on it
L1_HENS = coop_at(35.3, -29.5)  # the hen house door (northwest yard): kick it and the hens go off like an alarm
L1_HENS_SECS, L1_HENS_WAIT = 9.0, 30.0   # how long the racket lasts, and before they'll do it again
L1_HENS_3D = (coop_at(40.0, -29.5)[0], 1.2, coop_at(40.0, -29.5)[1])
L1_LIVE_LAG = 1.5               # seconds the fence takes to come back on after you let go
# his round: down the yard and along toward the pasture gate, where he stops and looks at it (the gate's in front of
# him, so he sees it if it's standing open), then back past the shed door and a look at the barn. Cows getting out
# of the gate while he's there are in plain view: wait for him to turn back, or pull him off with the hens.
L1_ROUTE_SHED = [(3.0, -34.0), (-8.5, -34.0, 3.5, -90.0), (3.0, -34.0), (3.0, -15.0), (-11.0, -15.0, 6.0, 0.0),
                 (3.0, -15.0)]
# the south fence, then up past the breaker to check the shed and back: he's near the cut about half the time
L1_ROUTE_SOUTH = [(28.0, -63.0), (28.0, -71.0), (-10.0, -71.0), (-10.0, -63.0), (3.0, -40.0), (3.0, -15.0),
                  (-11.0, -15.0, 6.0, 0.0), (3.0, -15.0), (3.0, -34.0)]
# level 2: the boarded-up ramp, the brace plate under the loft, the loft's bales, where they land, and the stairs
L2_BRACE = (13.0, 2.4)
L2_LIFT_TO = (13.0, 3.2, 6.6)
# The loft's bales sit in two rows facing the gap in the railing (x 19-25, the stretch Chuck never fixed), one
# row at each end of the gap so they come down either side of the tractor parked below it. Walk into one from
# behind and it slides; push it past the edge and it tips off and lands on the barn floor under the loft.
L2_LANES = (19.75, 24.25)
L2_BALES = [(19.75, 6.2), (24.25, 6.2), (19.75, 8.6), (24.25, 8.6)]
L2_GAP = (19.0, 25.0)    # where the railing's gone
L2_EDGE = 4.0            # the loft floor's edge
L2_LAND_Z = 2.9          # where a bale that tips off comes to rest (lying flat, just in front of the edge)
L2_FALL = 0.75           # seconds from tipping to landing
L2_SLIDE = 1.4           # m/s a pushed bale slides
BALE_HX, BALE_HZ = 0.6, 1.1
# what a loft bale can't slide through: the stacked bales against the north wall and the two loose hay piles
L2_LOFT_SOLID = [(10.9, 15.1, 11.7, 14.1), (23.4, 29.0, 11.7, 13.9), (15.3, 18.7, 9.0, 12.0), (17.6, 20.4, 11.4, 13.6)]
BALE_REACH = 1.2        # how near a bale's side (not its middle: it's 2.2 m long) a cow has to be to pick it up


def bale_dist(b, x, z):
    """From (x, z) to the nearest point of a bale lying at b = [x, z, y, yaw]."""
    r = math.radians(b[3] if len(b) > 3 else 0.0)
    dx, dz = x - b[0], z - b[1]
    lx = dx * math.cos(r) - dz * math.sin(r)        # across the bale
    lz = dx * math.sin(r) + dz * math.cos(r)        # along it
    return math.hypot(max(0.0, abs(lx) - BALE_HX), max(0.0, abs(lz) - BALE_HZ))


L2_NEED = 3              # bales the steps take; the fourth is a spare in case Chuck tidies one away
L2_STAIR = (78.4, 6.0)
L2_STEPS = [(78.0, 6.0, 0.0), (79.2, 6.0, 0.0), (79.2, 6.0, 0.9)]    # x, z, bottom of each bale, in the order laid
L2_OUT_X = 80.6
L2_LOOK = [(47.6, 8.0, 0.9), (46.4, 8.0, 1.8)]   # feed sacks against the silo's east side, two steps up
# round the farmhouse, then over to the barn's back wall, where he stops a while looking at it (listening for the
# cows inside), and back (he used to just circle the house, out of sight the whole level). The barn's between him and
# the yard there: the bales go out the front and along to the broken fence while he's at the back of the barn or
# round the back of the house; he sees the fence from the house's front corner.
L2_ROUTE = [(38.0, 24.0), (72.0, 24.0), (72.0, 58.0), (38.0, 58.0), (38.0, 24.0), (30.0, 19.0, 7.0, 200.0)]
# level 3: the lookout stack, the gate lever, the plank's pile, the cattle grid, and Chuck's dark round
L3_LOOK = [(-26.4, 80.0, 0.9), (-25.2, 80.0, 1.8)]                     # x, z, top of each step (west of the grid)
L3_LEVER = (34.0, 76.0)
L3_LEVER_SECS = 4.0
L3_GATE_SECS = 15.0     # the main gate's spring: how long it stays open after the lever clunks
L3_PLANK = (-30.0, 71.0)
L3_GRID = (0.0, 78.0)
L3_OUT_Z = 89.5
L3_ROUTE = [(-14.0, 62.0), (14.0, 62.0), (16.0, 74.0), (-16.0, 74.0)]
L3_FUSE = (42.8, 46.0)   # the farmhouse fuse box, on its west wall: hold it and the yard light over the lever pops
L3_FUSE_SECS = 2.0
L3_FLOOD = (31.0, 80.2)  # the floodlight pole by the gate lever
L3_LIT = (32.0, 76.5, 13.0)   # x, z, radius of the patch it lights (Chuck sees you in there from far off)
LIT_SIGHT = 30.0

# security cameras (levels 3 and 4): a slow left-right sweep, a narrow cone, walls block them like they block Chuck.
# A cow in view for about a second trips one: a siren, and Chuck comes running to look at that spot. A moo in front
# of one makes it stop and turn to the noise for a few seconds, so one cow can pull it off the other.
CAM_FOV, CAM_RANGE = 50.0, 22.0
CAM_TRIP = 1.0          # seconds in view (crouched counts half) before it goes off
CAM_ALARM = 6.0         # how long the siren goes
CAM_COOL = 10.0         # and before it can go off again
CAM_HEAR = 32.0         # a moo this close turns it (so moo from just past its reach, 22 m, and it won't see you)
CAM_TURNED = 5.0        # seconds it stays looking at the moo
CAMS = {
    # on the main gate's post, watching the cattle grid: it runs off the farmhouse fuse box like the yard light,
    # and while it's on, nobody crosses the grid unseen. Set it off and the alarm slams the gate shut.
    2: [dict(x=-5.0, z=85.4, h=5.4, yaw=150.0, sweep=18.0, period=9.0, phase=0.0, power="flood", shuts_gate=True, solid=False)],   # (its post is the gate post)
    3: [dict(x=76.4, z=-50.4, h=4.2, yaw=225.0, sweep=40.0, period=12.0, phase=0.0),    # the plant's south corner
        dict(x=33.0, z=-57.5, h=4.0, yaw=175.0, sweep=55.0, period=12.0, phase=math.pi)],   # a pole by the track
}

SKY = {"morning": "morning", "noon": "noon", "overcast": "overcast", "sunset": "sunset", "night": "night"}
BURLAP = (0.72, 0.6, 0.4, 1)
WOODC = (0.55, 0.38, 0.22, 1)
DARKWOOD = (0.36, 0.25, 0.15, 1)
BRASSC = (0.95, 0.75, 0.3, 1)
HAYC = (0.86, 0.72, 0.38, 1)
PLATE_OFF = (0.62, 0.5, 0.25, 1)
PLATE_ON = (1.0, 0.85, 0.35, 1)


def on_farm(x, z, m=0.6):
    """Inside the farm's outer fence. A cow past it (through the main gate, the cut wire) is out: Chuck doesn't
    follow her off his land, so he can never end up shut outside his own gate with no way back in."""
    return FARM[0] + m < x < FARM[1] - m and FARM[2] + m < z < FARM[3] - m


def hidden_at(g, p):
    """Is a cow at p (dict: x, z, y, crouch) hidden? Inside a bush or the hay, always; in long grass, crouched."""
    grass = False
    for zn in g.phys.zones_named("hide"):
        if zn.contains(p["x"], p["z"], p.get("y", 0.0)):
            if zn.data.get("kind") in ("hay", "shrub"):
                return True
            grass = True
    return grass and bool(p.get("crouch"))


def local_address():
    """This computer's address on the local network, to tell the other player (no packet is sent)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def default_name():
    try:
        n = getpass.getuser()
    except Exception:       # noqa: BLE001 - no user name is fine
        n = ""
    return (n[:1].upper() + n[1:])[:24] if n and n.isprintable() else "Cow"


def _ent(mb, **kw):
    from ursina import scene
    return models.part(scene, mb, **kw)


def _label(parent, text, y, scale=14):
    t = Text(text, parent=parent, position=(0, y, 0), origin=(0, 0), scale=scale, billboard=True,
             color=color.rgba(1, 0.92, 0.55, 1))
    t.hide(SHADOW_MASK)
    return t


# ----------------------------------------------------------------------------------------------------
# Chuck, co-op edition: same farmer to look at, a much simpler mind, and he watches every cow
# ----------------------------------------------------------------------------------------------------
SIGHT_DAY, FOV_DAY = 55.0, 120.0       # by day he sees anything in his line of sight across the yard...
SIGHT_NIGHT = 8.5                       # ... at night without a torch, only what's close
SUSP_NEAR, SUSP_FAR = 2.4, 1.0          # how fast he makes you out (per second, fully seen), within 8 m / to 20 m
FAR_FROM = 20.0                         # beyond this it takes him longer the farther you are
NOTICE_AT = 0.25                        # suspicion where he stops and stares
HID_NEAR = coophay.HID_NEAR             # hidden in something, but not from as close as this
MUFFLE = 0.5                            # a wall between Chuck and a noise: it carries this fraction as far


def susp_rate(d):
    """How fast Chuck makes out a cow he can see fully, d metres off."""
    if d < 8:
        return SUSP_NEAR
    if d < FAR_FROM:
        return SUSP_FAR
    return SUSP_FAR * (FAR_FROM / d) ** 2


class CoopChuck(Walker):
    POSES = ("idle", "walk", "run", "look", "lead", "fallen")

    def __init__(self, g):
        super().__init__(g, 0.0, 0.0, 0.0, 0.42)
        self.check_legs = True      # the levels add hay, fences and props the farm's nav graph doesn't know about
        self.model = models.FarmerModel()
        self.col = g.phys.add_dynamic(0.0, 0.0, 0.42, 0, 1.9, owner=self)
        self.mark = _label(self.model, "", 2.5, scale=30)
        self.tagr = Entity()        # the name tag hangs off its own root so it can show while his body is hidden
        self.tag = _label(self.tagr, "", 3.1, scale=34)
        self.tag.color = color.rgba(1, 0.3, 0.22, 1)
        self.mode = "off"           # off / guard / patrol / investigate / look / chase / return
        self.post = None
        self.route = []
        self.ri = 0
        self.susp = {}
        self.target = None
        self.t = 0.0
        self.look_t = 0.0
        self.lost_t = 0.0
        self.repath_t = 0.0
        self.pose = "idle"
        self.torch = False
        self.marker = ""
        self.night = False
        self.pause_t = 0.0
        self.pause_yaw = 0.0
        self.paused_here = False
        self.via = 0
        self.seen_at = None         # where he last saw the cow he's staring at
        self.notice_pid = None
        self.notice_t = 0.0
        self.calm_t = 0.0
        self.linger = 4.0           # how long he stands looking round where he heard something
        self.wipe = 0.0             # egg in the face: he can't see a thing until he's wiped it off
        self.react = None           # (what, x, z): what he'll do when he gets where he heard something
        self.arrive_cb = None
        self.step_t = 0.0
        self.cone = make_view_cone()
        self.glide = netproto.Glide(angles=(2,))    # (on a guest's screen: where the host says he is, smoothly)
        self.home = None            # (x0, x1, z0, z1): where a cow's allowed to be, so he pays her no mind
        self.lead_to = None         # he's got a cow on a rope, and this is where he's taking her
        self.down_t = 0.0           # a cow's knocked him flat: how long till he's up
        self.steady = 0.0           # ... and how long till another could
        self.unseen = None          # what of him was showing, while he isn't (seen)
        self.set_on(False)

    def sight(self):
        """(range, field of view) right now."""
        if self.night:
            return (16.0 if self.torch else SIGHT_NIGHT), FOV_DAY
        return SIGHT_DAY, FOV_DAY

    def set_on(self, on):
        self.model.enabled = on
        self.tagr.enabled = on
        self.col.enabled = on
        self.cone.enabled = on
        if not on:
            self.mode = "off"
            self.path = []
            self.susp = {}

    def seen(self, on):
        """Whether he's drawn. What he's up to is another matter (set_on)."""
        parts = (self.model, self.tagr, self.cone)
        if not on:
            if self.unseen is None:
                self.unseen = [e.enabled for e in parts]
            for e in parts:
                e.enabled = False
        elif self.unseen is not None:
            for e, was in zip(parts, self.unseen):
                e.enabled = was
            self.unseen = None

    def place(self, x, z, yaw):
        self.x, self.z, self.yaw = x, z, yaw
        self.path = []
        self._apply()

    def _apply(self):
        self.model.position = (self.x, self.y, self.z)
        self.model.rotation_y = self.yaw
        self.tagr.position = (self.x, self.y, self.z)
        self.col.x, self.col.z = self.x, self.z

    # ---- host side ------------------------------------------------------------------------------
    def start_guard(self, post):
        self.set_on(True)
        self.post = post
        self.route = []
        self.place(post[0], post[1], post[2])
        self.mode = "guard"
        self.torch = False
        self.marker = ""
        self.susp.clear()

    def start_patrol(self, route, night, torch=None):
        self.set_on(True)
        self.post = None
        self.route = list(route)
        self.ri = 0
        self.via = 0
        self.pause_t = 0.0
        self.paused_here = False
        self.place(route[0][0], route[0][1], 90.0)
        self.mode = "patrol"
        self.marker = ""            # a new level: whatever he was after on the last one is forgotten
        self.susp.clear()
        self.night = night
        self.torch = night if torch is None else torch
        self.model.set_tool("flashlight" if self.torch else None)

    def set_route(self, route, via=()):
        """Walk a different round from here on (he finishes a chase first), going by way of the via points."""
        self.post = None
        self.route = list(via) + list(route)
        self.via = len(via)
        self.ri = 0
        self.pause_t = 0.0
        self.paused_here = False
        if self.mode == "off":
            return                      # switched off (a cutscene, the ending): the new round waits till he's back
        if self.mode != "chase":
            self.goto((self.route[0][0], 0.0, self.route[0][1]), speed=2.2)
            self.mode = "return"

    def sees(self, p):
        """0..1 how clearly Chuck sees this cow (p: dict with x, z, crouch, gallop)."""
        dx, dz = p["x"] - self.x, p["z"] - self.z
        d = math.hypot(dx, dz)
        if self.wipe > 0 and d > 1.0:
            return 0.0, d
        if p.get("hid") and (d > HID_NEAR or p["hid"] == OUT_OF_SIGHT):
            return 0.0, d           # inside something he's no reason to look into (a load of hay)
        if d < 2.0:
            return 1.0, d
        ang = abs(ang_diff(math.degrees(math.atan2(dx, dz)), self.yaw))
        rng, fov = self.sight()
        if self.night and self.torch and ang >= 26:
            rng = SIGHT_NIGHT
        for (lx, lz, lr) in getattr(self, "lit", ()):
            if math.hypot(p["x"] - lx, p["z"] - lz) < lr:
                rng = max(rng, LIT_SIGHT)      # standing under a yard light: he sees you from across the yard
        if d > rng or ang > fov / 2:
            return 0.0, d
        eye = (self.x, 1.65, self.z)
        ignore = [self.col]
        if getattr(self.g.player, "col", None) is not None:
            ignore.append(self.g.player.col)
        if not self.g.phys.line_of_sight(eye, (p["x"], 1.0, p["z"]), tuple(ignore)):
            return 0.0, d
        if d > 2.5 and hidden_at(self.g, p):
            return 0.0, d               # in a bush (or crouched in the long grass): hidden, as in the story
        v = 1.0
        far = d > FAR_FROM
        if p.get("crouch"):
            v *= 0.3 if far else 0.5        # down in the grass you're hard to make out from across the yard
        if far and p.get("spd", 1.0) < 0.5:
            v *= 0.6                        # ... and a cow standing still is harder to pick out than one moving
        if p.get("gallop"):
            v *= 1.4
        return v, d

    def hear(self, pos, radius, linger=4.0, react=None, cow=False, piercing=False):
        """A noise at pos that carries radius metres in the open (MUFFLE of that through a wall or a building, unless it's
        piercing). react: what he does when he gets there (Coop._chuck_arrives), e.g. sweep up glass or take a boot home.
        cow: a noise a cow makes just by being one, a moo or her hooves."""
        if self.mode in ("off", "chase", "errand", "down") or (cow and self.mode == "lead"):
            return False
        h = self.home
        penned = bool(h) and h[0] <= pos[0] <= h[1] and h[2] <= pos[2] <= h[3]
        if penned and cow:
            return False                # cows mooing in their own pasture: he doesn't look up
        d = math.hypot(pos[0] - self.x, pos[2] - self.z)
        if d > radius:
            return False
        if penned:                      # anything else in there, he comes to the fence and looks over it
            pos, react = (h[1] + 1.5, pos[1], min(h[3] - 2.0, max(h[2] + 2.0, pos[2]))), None
        elif d > radius * MUFFLE and not piercing and not self.g.phys.line_of_sight((self.x, 1.65, self.z), (pos[0], 1.2, pos[2]),
                                                                 (self.col,), include_dynamic=False):
            return False
        # a rock that lands over the fence: he comes to the fence and looks, he doesn't go out after it
        fx = min(FARM[1] - 1.5, max(FARM[0] + 1.5, pos[0]))
        fz = min(FARM[3] - 1.5, max(FARM[2] + 1.5, pos[2]))
        self.goto((fx, 0.0, fz), speed=4.2 if d > RUN_TO_NOISE else 2.9)
        self.mode = "investigate"
        self.marker = "?"
        self.linger = linger
        self.react = (react, pos[0], pos[2]) if react else None
        return True

    def errand(self, pos, speed):
        """Something he's going to do whatever he hears on the way (the last level's gate). He still sees what he sees:
        a cow he makes out puts it out of his head."""
        self.mode, self.marker = "errand", ""
        self.notice_pid = None
        self.react = None
        self.goto(pos, speed=speed)

    def end_errand(self):
        self._go_home()

    def lead(self, pid, to):
        """He's got her on a rope, and he's walking her back there. (Coop._catch; the level says what comes of it.)"""
        self.mode, self.marker, self.target, self.lead_to = "lead", "", pid, to
        self.notice_pid = self.react = None
        self.repath_t = 0.0
        self.goto((to[0], 0.0, to[1]), speed=2.3)

    def knock_down(self, secs):
        """A cow's head in the small of the back. False if he's off, down already, or has only just got up."""
        if self.mode in ("off", "down") or self.steady > 0:
            return False
        self.mode, self.marker, self.pose = "down", "", "fallen"
        self.down_t, self.steady = secs, secs + 6.0
        self.path, self.cur_speed = [], 0.0
        self.target = self.notice_pid = self.react = None
        self.susp.clear()
        return True

    def _tied_up(self, dt):
        """Flat on his face, or walking a cow home: either way he's got his hands full, and isn't looking for anyone."""
        self.steady = max(0.0, self.steady - dt)
        if self.mode == "down":
            self.down_t -= dt
            self.pose, self.cur_speed = "fallen", 0.0
            if self.down_t <= 0:
                self.mode, self.look_t, self.marker, self.pose = "look", 2.0, "?", "look"
            self._apply()
            return
        self.repath_t -= dt
        if not self.path and self.repath_t <= 0 and \
                math.hypot(self.lead_to[0] - self.x, self.lead_to[1] - self.z) > 1.0:
            self.repath_t = 1.0
            self.goto((self.lead_to[0], 0.0, self.lead_to[1]), speed=2.3)
        if self.path:
            self._step(dt, self.col)
        else:
            self.cur_speed = 0.0
        self.pose = "lead"
        self._apply()

    def splat(self):
        """An egg in the face: he stops dead and wipes his eyes for a few seconds, seeing nothing."""
        if self.mode == "off":
            return
        self.wipe = EGG_WIPE
        self.path = []
        self.mode = "look"
        self.look_t = EGG_WIPE + 1.0
        self.marker = ""

    def host_update(self, dt, players, invuln, on_catch):
        if self.mode == "off":
            return
        self.t += dt
        self.wipe = max(0.0, self.wipe - dt)
        if self.mode in ("down", "lead"):
            self._tied_up(dt)
            return
        self.steady = max(0.0, self.steady - dt)
        best, best_pid = 0.0, None
        sees_now = {}
        for pid, p in players.items():
            s = self.susp.get(pid, 0.0)
            if invuln.get(pid, 0.0) > 0:
                s = max(0.0, s - dt)
                v, d = 0.0, 99.0
            elif self.home and self.home[0] <= p["x"] <= self.home[1] and self.home[2] <= p["z"] <= self.home[3]:
                v, d = 0.0, 99.0        # a cow in her own pasture is just a cow: nothing to see
            elif not on_farm(p["x"], p["z"]):
                v, d = 0.0, 99.0        # out past the fence: she's got away, and he stays on his own land
            else:
                v, d = self.sees(p)
            sees_now[pid] = v > 0
            if v > 0:
                s += v * dt * susp_rate(d)
                if pid == self.notice_pid or self.notice_pid is None:
                    self.seen_at = (p["x"], p["z"])
            else:
                s -= 0.25 * dt
            s = max(0.0, min(1.0, s))
            self.susp[pid] = s
            if s > best:
                best, best_pid = s, pid
        for pid in [k for k in self.susp if k not in players]:
            del self.susp[pid]
        # a glimpse: he stops, turns to stare, and either makes you out or goes to look where you were
        self.calm_t = max(0.0, self.calm_t - dt)
        if self.mode in ("patrol", "return", "guard", "look", "errand") and best >= NOTICE_AT \
                and sees_now.get(best_pid) and self.calm_t <= 0:
            self.mode = "notice"
            self.notice_t = 0.0
            self.notice_pid = best_pid
            self.path = []
            self.lost_t = 0.0
            self.marker = "?"
        if self.mode != "chase" and best >= 1.0:
            self.mode = "chase"
            self.target = best_pid
            self.lost_t = 0.0
            self.repath_t = 0.0
            self.marker = "!"
        speed_pose = "run" if self.walk_speed > 3.5 else "walk"     # running to a noise across the farm
        if self.mode == "chase":
            p = players.get(self.target)
            if p is None:
                self._go_home()
            else:
                d = math.hypot(p["x"] - self.x, p["z"] - self.z)
                self.repath_t -= dt
                if self.repath_t <= 0:
                    self.repath_t = 0.4
                    self.goto((p["x"], 0.0, p["z"]), speed=4.7)
                speed_pose = "run"
                self.lost_t = 0.0 if sees_now.get(self.target) else self.lost_t + dt
                if d < 1.5:
                    on_catch(self.target)
                    self.susp[self.target] = 0.0
                    if self.mode != "lead":
                        self._go_home()
                    self.marker = ""
                elif self.lost_t > 2.5 or d > SIGHT_DAY + 5 or p.get("y", 0.0) > 2.2 or not self.path \
                        or not on_farm(p["x"], p["z"]):
                    # out of sight, out of reach (up in the loft, on the bales): he gives up, grumbling
                    self.susp[self.target] = 0.5
                    self.calm_t = 10.0
                    self._go_home()
                    self.marker = "?"
        elif self.mode == "notice":
            sa = self.seen_at
            if sa is not None:
                want = math.degrees(math.atan2(sa[0] - self.x, sa[1] - self.z))
                self.yaw += ang_diff(want, self.yaw) * min(1.0, dt * 5.0)
            self.lost_t = 0.0 if sees_now.get(self.notice_pid) else self.lost_t + dt
            self.notice_t += dt
            if self.lost_t > 1.2 or self.notice_t > 2.5:     # lost sight of her, or can't make her out from here
                if self.lost_t > 1.2:
                    self.notice_pid = None
                if sa is not None:
                    self.goto((sa[0], 0.0, sa[1]), speed=2.9)       # where was that cow?
                    self.mode = "investigate"
                if not self.path:               # somewhere he can't walk to (up in the loft): back to his round
                    self.calm_t = 12.0
                    self.notice_pid = None
                    self._go_home()
                    self.marker = ""
        elif self.mode == "investigate":
            self.repath_t -= dt
            if self.notice_pid is not None and sees_now.get(self.notice_pid) and self.repath_t <= 0 \
                    and self.seen_at is not None:       # still has her in sight: keeps walking at her
                self.repath_t = 1.0
                self.goto((self.seen_at[0], 0.0, self.seen_at[1]), speed=2.9)
            if not self.path:
                self.mode = "look"
                if self.notice_pid is not None:
                    self.calm_t = 12.0      # went to look and found nothing: he won't stop for a glimpse for a bit
                self.notice_pid = None
                self.look_t = self.linger
                self.linger = 4.0
                if self.react is not None and self.arrive_cb is not None:
                    r, self.react = self.react, None
                    self.arrive_cb(r)
        elif self.mode == "look":
            self.look_t -= dt
            self.yaw += math.sin(self.t * 1.3) * 80 * dt
            if self.look_t <= 0:
                self._go_home()
                self.marker = ""
        elif self.mode == "return":
            if not self.path:
                if self.post is not None:
                    self.mode = "guard"
                else:
                    self.mode = "patrol"
                self.marker = ""
        elif self.mode == "guard":
            base = self.post[2]
            want = base + 80 * math.sin(self.t * 0.5) + (180 if (self.t % 16) > 13 else 0)
            self.yaw += ang_diff(want, self.yaw) * min(1.0, dt * 2.5)
        elif self.mode == "patrol":
            if self.pause_t > 0:
                # stopped on his round to look at something (route points can say how long, and where)
                self.pause_t -= dt
                want = self.pause_yaw + 35 * math.sin(self.t * 0.8)
                self.yaw += ang_diff(want, self.yaw) * min(1.0, dt * 2.0)
            elif not self.path:
                pt = self.route[self.ri]
                if math.hypot(pt[0] - self.x, pt[1] - self.z) > 1.5:
                    self.goto((pt[0], 0.0, pt[1]), speed=2.0)   # got pushed off his line (a cow in the way)
                elif len(pt) > 2 and not self.paused_here:
                    self.paused_here = True
                    self.pause_t, self.pause_yaw = pt[2], pt[3]
                else:
                    self.paused_here = False
                    if self.via and self.ri == 0:
                        self.route.pop(0)               # a one-off waypoint on the way to a new round
                        self.via -= 1
                        self.ri = -1
                    self.ri = (self.ri + 1) % len(self.route)
                    pt = self.route[self.ri]
                    self.goto((pt[0], 0.0, pt[1]), speed=2.0)
        if self.path:
            self._step(dt, self.col)
            self.pose = speed_pose
        else:
            self.cur_speed = 0.0
            self.pose = "look" if self.mode in ("look", "notice") else "idle"
        self._apply()

    def _go_home(self):
        self.target = None
        if self.post is not None:
            self.goto((self.post[0], 0.0, self.post[1]), speed=2.2)
        elif self.route:
            x, z = self.route[self.ri][:2]
            self.goto((x, 0.0, z), speed=2.2)
        self.mode = "return"

    def state_block(self):
        if self.mode == "off":
            return []
        rng, fov = self.sight()
        if self.night and self.torch:
            rng = SIGHT_NIGHT       # the cone shows what he sees all round; the torch beam shows itself
        return [round(self.x, 2), round(self.z, 2), round(self.yaw % 360, 1), round(self.cur_speed, 1),
                self.POSES.index(self.pose) if self.pose in self.POSES else 0, self.marker,
                int(self.torch and self.mode not in ("lead", "down")),
                self.target if self.mode == "chase" and self.target is not None else -1, rng, fov]

    # ---- both sides: draw from the block ----------------------------------------------------------
    def show(self, dt, blk, host):
        if not blk:
            if self.model.enabled:
                self.set_on(False)
            return
        if not self.model.enabled:
            self.model.enabled = True
            self.tagr.enabled = True
            self.col.enabled = True
        x, z, yaw, spd, pose_i, mark, torch = blk[:7]
        if not host:
            at = getattr(self.g.coop.core, "game_at", None)
            if at is not None:
                x, z, yaw = self.glide.follow(at, (x, z, yaw), dt)
            self.x, self.z, self.yaw = x, z, yaw
            self._apply()
        pose = self.POSES[pose_i] if 0 <= pose_i < len(self.POSES) else "idle"
        self.pose = pose
        if pose == "lead":
            if self.model.tool_name != "rope":
                self.model.set_tool("rope")
        elif bool(torch) != (self.model.tool_name == "flashlight") or self.model.tool_name == "rope":
            self.model.set_tool("flashlight" if torch else None)
        if not host:
            self.torch = bool(torch)
        self.model.animate(dt, spd if pose in ("walk", "run", "lead") else 0.0, pose if pose != "run" else "walk")
        c = self.cone
        c.position = (self.x, 0.07, self.z)
        c.rotation_y = self.yaw
        if len(blk) > 9:
            c.scale = (blk[8], 1, blk[8])
        a = 0.2 if mark == "!" else (0.17 if mark == "?" else 0.1)
        col = (1.0, 0.2, 0.15) if mark == "!" else ((1.0, 0.6, 0.15) if mark == "?" else (1.0, 0.92, 0.55))
        c.color = color.rgba(col[0], col[1], col[2], a)
        if spd > 0.4 and pose in ("walk", "run"):        # his boots on the dirt: you hear him before you see him
            self.step_t -= dt * spd
            if self.step_t <= 0:
                self.step_t = 1.45
                self.g.audio.play(f"step_dirt_{random.randrange(4)}", vol=0.55, pitch=0.8 + random.random() * 0.1,
                                  pos=(self.x, 0.2, self.z), rng=26)
        if self.mark.text != mark:
            if mark == "!" and self.mark.text != "!":
                self.g.audio.play("alert", vol=0.8)
                self.g.audio.play(f"farmer_angry_{random.randrange(2)}", vol=0.8, pos=(self.x, 1.6, self.z), rng=60)
            elif mark == "?" and not self.mark.text:
                self.g.audio.play("question", vol=0.5)
                self.g.audio.play(f"farmer_question_{random.randrange(2)}", vol=0.7, pos=(self.x, 1.6, self.z),
                                  rng=45)
            self.mark.text = mark
            self.mark.color = color.rgba(1, 0.25, 0.2, 1) if mark == "!" else color.rgba(1, 0.85, 0.3, 1)

    def destroy(self):
        self.g.phys.remove(self.col)
        destroy(self.model)
        destroy(self.cone)
        destroy(self.tagr)


# ----------------------------------------------------------------------------------------------------
# props
# ----------------------------------------------------------------------------------------------------
def make_camera(x, z, h, pole=True):
    """A security camera on a post (or on whatever's there already). Returns (root, head, led): turn the head."""
    root = Entity(position=(x, 0, z))
    if pole:
        mb = MeshBuilder()
        mb.box((0, h / 2, 0), (0.16, h, 0.16), color=(0.42, 0.43, 0.45, 1), uv_rect=models.WHITE)
        models.part(root, mb)
    head = Entity(parent=root, position=(0, h, 0), scale=1.4)
    mb = MeshBuilder()
    mb.box((0, 0.1, 0), (0.08, 0.2, 0.08), color=(0.3, 0.3, 0.32, 1), uv_rect=models.WHITE)
    mb.box((0, -0.05, 0.2), (0.26, 0.24, 0.5), color=(0.88, 0.88, 0.86, 1), uv_rect=models.WHITE)
    mb.box((0, 0.1, 0.24), (0.32, 0.04, 0.6), color=(0.88, 0.88, 0.86, 1), uv_rect=models.WHITE)
    mb.box((0, -0.05, 0.46), (0.16, 0.16, 0.04), color=(0.08, 0.08, 0.1, 1), uv_rect=models.WHITE)
    body = models.part(head, mb)
    body.rotation_x = 14                # tipped down at the yard
    mb = MeshBuilder()
    mb.box((0.09, 0.03, 0.47), (0.05, 0.05, 0.02), color=(1, 0.1, 0.08, 1), uv_rect=models.WHITE)
    led = models.part(body, mb)
    led.set_shader_input("u_unlit", 1.0)
    return root, head, led


def make_glass_shards(g, x, z):
    """A smashed bottle on the ground: a scatter of small green slivers, flat on whatever's there."""
    rnd = random.Random(int(x * 31 + z * 17))
    gh, _ = g.phys.ground(x, z, 2.0)
    mb = MeshBuilder()
    for _ in range(14):
        a, r = rnd.uniform(0, 6.283), rnd.uniform(0.0, 0.6) ** 0.8
        mb.box((math.cos(a) * r, 0.012, math.sin(a) * r), (rnd.uniform(0.03, 0.08), 0.012, rnd.uniform(0.02, 0.05)),
               color=(0.32, 0.62, 0.38, 1), uv_rect=models.WHITE, rot=(0, rnd.uniform(0, 180), 0))
    mb.cylinder((0.05, 0.0, -0.1), 0.045, 0.08, color=(0.25, 0.55, 0.3, 1), segs=8, rot=(90, 30, 0))
    return models.part(scene, mb, position=(x, gh, z))


def make_view_cone(fov=FOV_DAY, inner=FAR_FROM / SIGHT_DAY):
    """What Chuck can see: a faint wedge on the ground in front of him (unit radius, 120 degrees; scaled to his
    range). Yellow when he's calm, orange when something's caught his eye, red in a chase. Cameras use it too."""
    from panda3d.core import TransparencyAttrib
    import numpy as np
    half = math.radians(fov / 2)
    angs = [-half + 2 * half * k / 16 for k in range(17)]
    # bright out to inner (for Chuck: to where he still makes you out quickly)
    verts, cols = [(0.0, 0.0, 0.0)], [(1, 1, 1, 1)]
    for a in angs:
        verts.append((inner * math.sin(a), 0.0, inner * math.cos(a)))
        cols.append((1, 1, 1, 1))
    for a in angs:
        verts.append((math.sin(a), 0.0, math.cos(a)))
        cols.append((1, 1, 1, 0.0))
    n = len(angs)
    tris = [(0, 1 + k, 2 + k) for k in range(n - 1)]
    for k in range(n - 1):
        i0, i1, o0, o1 = 1 + k, 2 + k, 1 + n + k, 2 + n + k
        tris += [(i0, o0, o1), (i0, o1, i1)]
    tris += [(c, b, a) for a, b, c in tris]
    mb = MeshBuilder()
    mb._push(verts, [(0, 1, 0)] * len(verts), [(0, 0)] * len(verts), np.array(cols), tris, mapped=False)
    e = models.part(scene_root(), mb)
    e.set_shader_input("u_unlit", 1.0)
    e.setTransparency(TransparencyAttrib.MAlpha)
    e.setDepthWrite(False)
    e.setBin("transparent", 0)
    e.hide(SHADOW_MASK)
    e.enabled = False
    return e


def make_danger_edge():
    """A red glow round the screen's edges (white texture, alpha rises toward the corners; tinted by its color)."""
    import numpy as np
    from PIL import Image
    from ursina import Texture, camera, window
    size = 256
    y, x = np.mgrid[0:size, 0:size]
    r = np.sqrt(((x - size / 2 + 0.5) / (size / 2)) ** 2 + ((y - size / 2 + 0.5) / (size / 2)) ** 2)
    t = np.clip((r - 0.72) / 0.7, 0, 1)
    img = np.full((size, size, 4), 255.0)
    img[..., 3] = t * t * (3 - 2 * t) * 0.6 * 255
    tx = Texture(Image.fromarray(img.astype(np.uint8), "RGBA"))
    e = Entity(parent=camera.ui, model="quad", texture=tx, scale=(window.aspect_ratio + 0.02, 1.02), z=0.5,
               color=color.rgba(0.85, 0.06, 0.03, 0))
    e.enabled = False
    return e


def scene_root():
    from ursina import scene
    return scene


# each level's music: the story's tracks by time of day (morning and noon on the pasture, the two nights)
LEVEL_MUSIC = {"cutters": "music_farm", "loft": "music_farm", "dark": "music_night"}
EGG_WIPE = 5.0
# Things to pick up and throw besides rocks (the story's throwables, and a bottle), each with its own effect on
# Chuck. They lie about the farm all the time, but each is put where one level needs that kind of help:
COOP_ITEMS = [
    # level 1: outside the pasture gate, the first thing you find once you're out; Chuck takes it home, which
    # walks him off his south-fence round
    ("rubber_chicken", (-26.0, -21.5)),
    # level 1: by the fence breaker; lob it west and he sweeps glass for a good while, well clear of the cut
    ("bottle", (17.0, -44.0)),
    # level 2: at the barn door; his boot thrown out east keeps him off the bales while they're carried
    ("boot", (8.0, -12.5)),
    # level 2: between the barn and the silo, where the bale carrier walks
    ("shoes", (37.0, 15.5)),
    # level 3 (night): eggs by the hen house, quiet to throw; one in his face buys the plank carriers time
    ("egg", (-21.5, 33.0)), ("egg", (-21.5, 30.5)),
    # level 3: the tin can by the plank pile, loud enough to pull him off the grid from across the yard
    ("tincan", (-35.0, 66.0)),
    # level 3: a bottle by the fuse box, to cover the pop (he goes to sweep, not to check the fuses)
    ("bottle", (40.0, 52.5)),
    # the last level: the cowbell on the plant's floor, by the desk on the way out; outside it rings like a loose cow,
    # and he hunts about
    ("cowbell", (70.6, -33.2)),
]
# one line each: what it does that a rock doesn't
ITEM_TIPS = {"bottle": "Bottle: smashes, and Chuck stops to sweep up the glass. Q to throw.",
             "tincan": "Tin can: the loudest thing you can throw. Q to throw.",
             "rubber_chicken": "Rubber chicken: squeaks where it lands. Q to throw.",
             "cowbell": "Cowbell: Chuck thinks a cow got loose. Q to throw.",
             "boot": "Chuck's boot: he'll come and take it home. Q to throw.",
             "shoes": "Bowling shoes: he'll come and take them home. Q to throw.",
             "egg": "Egg: hit Chuck and he can't see for a few seconds. Q to throw."}
ITEM_RESPAWN = 40.0
# ---- Epicowrus' shop and Golden Clovers in co-op (see Coop._shop_* / _clover*)
# Golden Clovers lying about each level, off the way the level wants you to go: not on a stand-here spot, a ring,
# or the bits of Chuck's round he has to walk through. Walk into one to pick it up, as in the story. Online the
# host decides who got each one (whoever walked into it first); each copy of the game pays its own cow into its
# own save. A clover stays picked for the rest of that co-op game, restarts included; a new co-op game lays them
# all again.
COOP_CLOVERS = {
    # level 1: the pasture's far corner, the yard north of the shed (Chuck looks this way from the shed door), and
    # the far southeast corner past the breaker
    "cutters": [(-70.0, -66.0), (-14.0, 0.0), (45.0, -66.0)],
    # level 2: the south yard by the breaker, east of the plant, and the open ground north of the barn
    "loft": [(25.0, -50.0), (60.0, -12.0), (-10.0, 30.0)],
    # level 3 (night): two out in the dark northwest, one round the north side of the barn
    "dark": [(-70.0, 60.0), (-65.0, 30.0), (5.0, 25.0)],
}
# The other philosophers, when you go and ask them (E): nobody speaks up unasked, and none of it is needed to get out.
# By day they stand where they do in the story; at night only two or three are up. "say" is what a cow has to say on that level, "more" a last word if you ask again, and then she's done: the
# same line never comes twice in a game. "half" gives each player a different half, to be put together by talking to
# each other (practising alone, each of your cows gets hers). ("you", ...) is your own moo.
# at: x, z, facing (None: her place in the story). Moocrates' own question for each level is LEVELS[..]["ask"].
COOP_TALK = {
    "cutters": {
        "moozart": dict(at=None, say=[
            "Two hooks on that gate, as far apart as he could put them. One cow can't reach both.",
            "Two can. He built a gate to stop a cow, and he's never pictured more than one at a time."],
            more=["Every lock on this farm is a guess about who's coming. Work out the guess and you can leave the "
                  "lock alone."]),
        "sirloin": dict(at=None, say=[
            "Two of you, for one door. I've never needed help with a door. I've never wanted anything on the other "
            "side of one.",
            ("you", "Moo. (Not even out?)"),
            "Out of what? I'm already outside."],
            more=["They say a friend is one soul in two bodies. That's one soul to eight stomachs. I'd keep an eye on "
                  "which of you is eating."]),
        "cowpernicus": dict(at=None, half=[
            ["I've given you each a number. Yours is two hundred and twenty.",
             "Take every smaller number that goes into it, and add them all up. Then go and ask her what hers is."],
            ["A number each. The other one has hers. Yours is two hundred and eighty-four.",
             "Add up every smaller number that goes into it. Then go and see what she's got, and don't tell her first."]],
            more=["Each of you adds up to the other. They're called friendly numbers. It's the only definition of a "
                  "friend I've ever been able to check."]),
        "moomaw": dict(at=None, say=[
            "One of you holds the door and the other goes through it. You're pulling opposite ways, dear. That's why "
            "it works.",
            "Take a fiddle string. If both ends agreed, you'd have a bit of string."],
            more=["Ajax and I never settled which end of the trough was the front. Six years. We never once bumped "
                  "heads."]),
    },
    "loft": {
        "moozart": dict(at=None, say=[
            "One cow pushes that trough and nothing happens. Two push, and it goes. So what was the first cow doing "
            "before the second one turned up?",
            "Half of it. Exactly half. From the outside it looked like nothing at all."],
            more=["Chuck's never noticed half of anything. He sees a cow leaning on a trough and goes back to his "
                  "sandwich."]),
        "sirloin": dict(at=None, say=[
            "When I was sold, the man asked what I could do. I said I could run a farmer. I pointed at Chuck. 'Sell "
            "me to that one. He needs a master.'",
            ("you", "Moo. (I think he sees it the other way round.)"),
            "He's up at five, he brings us breakfast, he moves us to better grass. He can see it how he likes."],
            more=["I'll grant you it ends badly. I never said he was good staff."]),
        "cowpernicus": dict(at=None, say=[
            "One bale is a bale. Two is a wobble. Three is the first number with a beginning, a middle and an end.",
            "It's also how high the fence is. I try not to read too much into that."],
            more=["Friends hold everything in common. That's the first rule of my school. The second is no beans. "
                  "It's the second one people leave over."]),
        "moomaw": dict(at=None, say=[
            "The way up and the way down are the same way, dear. It only depends which of you is standing on the other.",
            "You can't climb the same cow twice, mind. The second time, she knows what you weigh."],
            more=["Ajax liked to stand on things, to see further. He saw a road, a truck and a man with a clipboard. "
                  "After that he mostly stood on the ground."]),
    },
    "dark": {
        "sirloin": dict(at=(-37.5, -41.5, 130.0), say=[
            "I go round at night with a lamp, looking for one honest cow.",
            ("you", "Moo. (Any luck?)"),
            "The other one says that once she's over that fence, she'll come back and let you out. I held the lamp up "
            "to her. I'm still holding it."],
            more=["It's a terrible lamp. But you'd be surprised what a cow will own up to if you lift something and "
                  "squint."]),
        "cowpernicus": dict(at=None, say=[
            "Listen. The stars make a sound as they go round. A chord. Nobody hears it, because nobody has ever heard "
            "it stop."],
            more=["I used to think that was about the stars. Then I noticed that none of us can hear the fence humming, "
                  "either."]),
    },
}
TALK_R = 3.2                # how close you stand to talk to one of them (Moocrates' too)
LAMP_COW = "sirloin"        # Moogenes: at night his lantern's lit
NOSE, RUMP = 1.85, 1.15     # how far a cow's nose is ahead of the middle of her, and her tail behind it

CLOVER_R = 1.1              # how close a cow walks to one to pick it up
# Epicowrus stands somewhere safe at each level's start (inside, where the level starts: Chuck doesn't come in),
# with his shelf of things the story sells that do something in co-op. Each player buys with their own clovers,
# into their own stock: the same stock single player uses (stock.py). x, z, facing.
# Epicowrus in his hay bale hideout at the west end of the pasture, where he is in the story (Ethan: co-op
# follows single player), on every level
_HIDEOUT = (-71.8, -27.5, 90.0)          # (Story.FRIEND_SPOTS["mooriarty"])
SHOP_SPOT = {"cutters": _HIDEOUT, "loft": _HIDEOUT, "dark": _HIDEOUT}
SHOP_COW = "mooriarty"      # Epicowrus
for _lv, _own in OWN.items():
    _key = _own.DATA["key"]
    RUN_REACH.append(_own.RUN_REACH)
    LEVEL_MUSIC[_key], COOP_CLOVERS[_key], COOP_TALK[_key] = _own.MUSIC, _own.CLOVERS, _own.TALK
    SHOP_SPOT[_key] = _HIDEOUT
    if _own.BOOST is not None:
        BOOST_SPOTS[_key] = _own.BOOST
COOP_SHOP = ("rock_pouch", "rubber_chicken", "tincan", "coffee")
COOP_SHOP_DESC = {"coffee": "Gallop twice as long for the rest of this level."}
COOP_BOUGHT = ("rubber_chicken", "tincan")      # bought things you carry into co-op (the moustache and shells only
                                                # work in the story: they stay in the stock for it)
# what Chuck does about each kind of noise: how long he stays where he heard it (the look), and what for
NOISE_LINGER = {"thrown": 9.0, "crash": 10.0, "hen": 18.0, "splat": 0.0, "glass": 16.0, "pickup": 5.0,
                "bell": 14.0, "squeak": 9.0}
# a thrown thing's noise, by what it was: a bottle smashes (he sweeps it up), his own stuff lying about (he takes
# it home), a cowbell (a loose cow? he hunts about longer), a rubber chicken; rocks, cans and eggs are just a noise to check
# co-op: how far off Chuck hears each thing land (the story keeps its own). The squeaky chicken carries right
# across the farm and he comes running; a rock is a thud he only hears close by.
HEN_REACH = 60.0        # ... and a hen that's been butted, or thrown
THROW_REACH = {"rubber_chicken": 150.0, "tincan": 70.0, "cowbell": 60.0, "bottle": 50.0, "boot": 35.0,
               "shoes": 35.0, "rock": 16.0, "egg": 9.0}
RUN_TO_NOISE = 35.0         # further off than this, he runs to see
ITEM_REACT = {"bottle": "glass", "boot": "pickup", "shoes": "pickup", "rubber_chicken": "squeak", "cowbell": "bell"}
PIERCING = ("squeak",)      # goes through walls as if they weren't there
CHUCK_LINES = {
    "butted": "Oof! Who puts a cow THERE?",
    "glass_go": "Was that glass?",
    "glass_at": "Who's smashing bottles? Now I gotta sweep all this up.",
    "pickup_go": "What's that doing out here?",
    "pickup_at": "Who keeps leaving my stuff lying around?",
    "squeak_go": "What in the heck is squeakin'?",
    "squeak_at": "A rubber chicken. I don't own a rubber chicken.",
    "bell_go": "Is that a bell? One of 'em loose?",
    "bell_at": "Here, cow cow cow... where'd you get to?",
    "hen_go": "What's wrong with the hens?",
    "hen_at": "Aw, who did this to you? C'mere, girl.",
    "crash_go": "Hey! What was that?",
    "gate_go": "Who left the gate open?",
    "gate_at": "Stays shut. Darn cows.",
    "kick_at": "My boards! Which one of you did this?",
}
for _own in OWN.values():
    CHUCK_LINES.update(_own.LINES)
CHUCK_LINE_KEYS = sorted(CHUCK_LINES)
THROWN = ("rock", "tincan", "rubber_chicken", "cowbell", "boot", "shoes", "egg", "bottle")    # how long Chuck looks about where each happened
RINGS_SECS, RINGS_FADE = 25.0, 3.0     # how long the standing-spot rings show after a hint, and their fade out
PLATE_TINT = MARK_YELLOW        # the circles H shows match the yellow marker over the place (Ethan)
# How close a cow has to be to a spot for it to count (host and the line under the crosshair alike). These are
# wider than the rings H shows, on purpose: the ring marks where to go, and a cow standing roughly there
# counts without having to line herself up on it.
ACT_R = {"doors": 1.7, "hook": 2.0, "shed": 1.7, "breaker": 1.7, "hens": 2.0, "cut": 2.0, "cutters": 1.7,
         "push": 2.1, "brace": 1.5, "boost": 1.5, "bar": 1.8, "fuse": 1.6, "lever": 1.9}
GATE_LIFT = [(-19.8, -35.0), (-16.5, -35.0)]   # the middle of the gate, inside and out (the tests stand here)
GATE_LEAN = 2.2         # level 1: a cow this close to the shut pasture gate, anywhere along it, either side, lifts it


def at_pasture_gate(x, z):
    gx, gz0, gz1 = GATE_PASTURE
    return abs(x - gx) < GATE_LEAN and gz0 - 0.4 < z < gz1 + 0.4


def make_plate(x, z, r=1.5, label=""):
    """Where a cow has to stand: a glowing yellow ring on the ground with a faint fill (a marker, not a thing in
    the world). It breathes gently while it's empty and burns steady while a cow's standing in it."""
    from panda3d.core import TransparencyAttrib
    import numpy as np
    n = 40
    verts, cols = [(0.0, 0.0, 0.0)], [(1, 1, 1, 0.16)]
    for rad, a in ((0.78, 0.22), (0.86, 0.95), (1.0, 0.95), (1.08, 0.0)):
        for k in range(n):
            t = 2 * math.pi * k / n
            verts.append((rad * math.cos(t), 0.0, rad * math.sin(t)))
            cols.append((1, 1, 1, a))
    tris = [(0, 1 + (k + 1) % n, 1 + k) for k in range(n)]
    for ring in range(3):
        a0, b0 = 1 + ring * n, 1 + (ring + 1) * n
        for k in range(n):
            k1 = (k + 1) % n
            tris += [(a0 + k, a0 + k1, b0 + k1), (a0 + k, b0 + k1, b0 + k)]
    mb = MeshBuilder()
    mb._push(verts, [(0, 1, 0)] * len(verts), [(0, 0)] * len(verts), np.array(cols), tris, mapped=False)
    e = Entity(position=(x, 0.06, z))
    ring = models.part(e, mb, scale=(r, 1, r))
    ring.set_shader_input("u_unlit", 1.0)
    ring.setTransparency(TransparencyAttrib.MAlpha)
    ring.setDepthWrite(False)
    ring.setBin("transparent", 0)
    ring.setTwoSided(True)
    ring.hide(SHADOW_MASK)
    ring.color = color.rgba(*PLATE_TINT, 0.7)
    e.ring = ring
    e.r = r
    e.label = _label(e, label, 1.4, scale=6) if label else None
    if e.label is not None:
        e.label.color = color.rgba(1.0, 0.94, 0.78, 0.9)
    e.no_glow = True
    return e


def make_hook_post(x, z, yaw=0.0):
    """A gate post with a wooden drop-bar a cow lifts with her head: the bar swings up while she's leaning on it."""
    mb = MeshBuilder()
    mb.box((0, 0.75, 0), (0.2, 1.5, 0.2), color=WOODC, uv_rect=models.WHITE)
    mb.box((0, 1.0, 0.13), (0.12, 0.22, 0.06), color=(0.3, 0.3, 0.32, 1), uv_rect=models.WHITE)
    e = _ent(mb, position=(x, 0, z), rotation_y=yaw)
    bar = MeshBuilder()
    bar.box((0, 0, 0.55), (0.12, 0.1, 1.1), color=DARKWOOD, uv_rect=models.WHITE)
    bar.box((0, -0.08, 1.05), (0.1, 0.18, 0.08), color=(0.35, 0.35, 0.38, 1), uv_rect=models.WHITE)
    pivot = Entity(parent=e, position=(0, 1.05, 0.12))
    models.part(pivot, bar)
    e.bar = pivot
    return e


def make_post(x, z, yaw=0.0):
    """A fence post with a brass latch on it (the thing a latch plate works)."""
    mb = MeshBuilder()
    mb.box((0, 0.7, 0), (0.18, 1.4, 0.18), color=WOODC, uv_rect=models.WHITE)
    mb.box((0, 1.15, 0.13), (0.3, 0.08, 0.08), color=BRASSC, uv_rect=models.WHITE)
    return _ent(mb, position=(x, 0, z), rotation_y=yaw)


def make_lever(x, z):
    base = MeshBuilder()
    base.box((0, 0.5, 0), (0.5, 1.0, 0.35), color=DARKWOOD, uv_rect=models.WHITE)
    e = _ent(base, position=(x, 0, z))
    arm = MeshBuilder()
    arm.box((0, 0.5, 0), (0.07, 1.0, 0.07), color=(0.4, 0.4, 0.42, 1), uv_rect=models.WHITE)
    arm.sphere((0, 1.0, 0), 0.09, color=(0.75, 0.15, 0.12, 1), segs=8, rings=6)
    pivot = Entity(parent=e, position=(0, 1.0, 0))
    models.part(pivot, arm)
    pivot.rotation_x = -35
    e.arm = pivot
    return e


def make_exit_sign():
    """Level 4: the lit EXIT box over the plant's back door, facing into the room. (Built facing local -z.)"""
    box, red = MeshBuilder(), MeshBuilder()
    box.box((0, 0, 0.03), (1.0, 0.4, 0.1), color=(0.2, 0.21, 0.23, 1), uv_rect=models.WHITE)
    lit = MeshBuilder()
    lit.box((0, 0, -0.025), (0.93, 0.33, 0.02), color=(0.93, 0.9, 0.82, 1), uv_rect=models.WHITE)
    H, W, T, z = 0.22, 0.13, 0.038, -0.04

    def stroke(x, y, w, h, tilt=0.0):
        red.box((x, y, z), (w, h, 0.012), color=(0.8, 0.07, 0.05, 1), uv_rect=models.WHITE, rot=(0, 0, tilt))
    x = -0.315                                                          # E
    stroke(x - W / 2 + T / 2, 0, T, H)
    for y in (H / 2 - T / 2, 0, -H / 2 + T / 2):
        stroke(x, y, W, T)
    lean = math.degrees(math.atan2(W - T, H))                           # X
    for k in (-1, 1):
        stroke(-0.1, 0, T, math.hypot(W - T, H) * 0.98, k * lean)
    stroke(0.1, 0, T, H)                                                # I
    stroke(0.3, H / 2 - T / 2, W + 0.02, T)                             # T
    stroke(0.3, 0, T, H)
    e = _ent(box, position=(75.74, 2.62, PLANT_BACK), rotation_y=90)
    for mb, glow in ((lit, 0.85), (red, 0.5)):
        models.part(e, mb).set_shader_input("u_emissive", glow)
    return e


def make_breaker(x, z):
    """The electric fence's breaker: a grey box on a post, a red lamp when the fence is live, green when off."""
    mb = MeshBuilder()
    mb.box((0, 0.75, 0), (0.16, 1.5, 0.16), color=WOODC, uv_rect=models.WHITE)
    mb.box((0, 1.2, 0.14), (0.5, 0.55, 0.14), color=(0.55, 0.57, 0.6, 1), uv_rect=models.WHITE)
    mb.box((0, 1.38, 0.22), (0.4, 0.1, 0.02), color=(0.95, 0.75, 0.2, 1), uv_rect=models.WHITE)
    e = _ent(mb, position=(x, 0, z))
    lamps = []
    for col in ((1.0, 0.15, 0.1, 1), (0.2, 1.0, 0.3, 1)):
        lm = MeshBuilder()
        lm.sphere((0, 0, 0), 0.09, color=col, segs=8, rings=6)
        le = models.part(e, lm)
        le.position = (0, 1.12, 0.23)
        le.set_shader_input("u_emissive", 1.0)
        lamps.append(le)
    lamps[1].enabled = False
    e.lamps = lamps
    return e


def make_sack():
    mb = MeshBuilder()
    mb.soft_box((0, 0.3, 0), (0.5, 0.6, 0.36), radius=0.12, color=BURLAP, uv_rect=models.WHITE)
    mb.box((0, 0.62, 0), (0.16, 0.08, 0.16), color=(0.5, 0.4, 0.25, 1), uv_rect=models.WHITE)
    mb.box((0, 0.36, 0.181), (0.3, 0.12, 0.01), color=(0.35, 0.5, 0.3, 1), uv_rect=models.WHITE)
    return _ent(mb)


def make_cart(x, z):
    mb = MeshBuilder()
    mb.box((0, 0.7, 0), (1.6, 0.12, 2.4), color=WOODC, uv_rect=models.WHITE)
    for sx in (-1, 1):
        mb.box((sx * 0.78, 0.98, 0), (0.06, 0.5, 2.4), color=DARKWOOD, uv_rect=models.WHITE)
        mb.cylinder((sx * 0.86, 0.45, 0), 0.45, 0.08, color=DARKWOOD, segs=14, rot=(0, 0, 90), caps=True)
    for sz in (-1, 1):
        mb.box((0, 0.98, sz * 1.18), (1.6, 0.5, 0.06), color=DARKWOOD, uv_rect=models.WHITE)
    mb.box((0, 0.6, 1.8), (0.08, 0.08, 1.4), color=DARKWOOD, uv_rect=models.WHITE)
    return _ent(mb, position=(x, 0, z), rotation_y=30)


def _seg_dist(x, z, a, b):
    """Distance from (x, z) to the segment a-b."""
    ax, az = a
    bx, bz = b
    dx, dz = bx - ax, bz - az
    L2 = dx * dx + dz * dz
    t = 0.0 if L2 < 1e-9 else max(0.0, min(1.0, ((x - ax) * dx + (z - az) * dz) / L2))
    return math.hypot(x - (ax + dx * t), z - (az + dz * t))


def make_trough(x, z_):
    """Chuck's old hay feeder, lying along the fence: a tin trough between two posts, and a slatted rack of hay over it, as
    high as the fence is. The fence's wires are twisted round its ends. (It was a water trough with a fence post stood in the
    middle of the water to hold them, which made no sense to anyone but Chuck.)"""
    from .world import FEEDER_END, strut
    mb, W = MeshBuilder(), models.WHITE
    rng = random.Random(4)
    zinc, rim, wood, slat = (0.6, 0.63, 0.64, 1), (0.5, 0.52, 0.53, 1), (0.42, 0.3, 0.2, 1), (0.56, 0.42, 0.28, 1)
    # the trough: four sides, a floor, a rolled rim, and what's fallen out of the rack
    for s in (-1, 1):
        mb.box((s * 0.36, 0.33, 0), (0.05, 0.42, 2.1), color=zinc, uv_rect=W)
        mb.box((0, 0.33, s * 1.03), (0.67, 0.42, 0.05), color=zinc, uv_rect=W)
        mb.box((s * 0.37, 0.545, 0), (0.08, 0.045, 2.16), color=rim, uv_rect=W)
        mb.box((0, 0.545, s * 1.04), (0.66, 0.045, 0.08), color=rim, uv_rect=W)
        for z in (-0.52, 0.0, 0.52):
            mb.box((s * 0.39, 0.33, z), (0.02, 0.38, 0.06), color=rim, uv_rect=W)
    mb.box((0, 0.14, 0), (0.7, 0.05, 2.1), color=rim, uv_rect=W)
    mb.box((0, 0.485, 0), (0.67, 0.03, 2.03), color=(0.62, 0.52, 0.27, 1), uv_rect=W)      # (over the grass it stands on)
    # the ends: a post each on a foot, a crosspiece, and the yellow knobs the wires go round
    for s in (-1, 1):
        z = s * FEEDER_END
        mb.box((0, 0.66, z), (0.12, 1.32, 0.12), color=wood, uv_rect=W)
        mb.box((0, 0.05, z), (0.82, 0.1, 0.14), color=wood, uv_rect=W)
        mb.box((0, 1.26, z), (0.72, 0.09, 0.09), color=wood, uv_rect=W)
        for hy in (0.45, 0.8, 1.15):
            mb.box((0, hy, z), (0.15, 0.06, 0.15), color=(1, 0.85, 0.2, 1), uv_rect=W)
    # the rack: a rail along the bottom, one along the top of each side, slats between, and hay coming through them
    end = FEEDER_END
    mb.box((0, 0.7, 0), (0.09, 0.09, end * 2), color=wood, uv_rect=W)
    for s in (-1, 1):
        mb.box((s * 0.33, 1.26, 0), (0.07, 0.07, end * 2), color=wood, uv_rect=W)
        for k in range(9):
            z = -0.92 + k * 0.23
            strut(mb, (s * 0.03, 0.72, z), (s * 0.33, 1.26, z), 0.045, slat)
    def straw():
        k = rng.uniform(-0.09, 0.07)
        return 0.85 + k, 0.73 + k, 0.38 + k * 0.6, 1
    for _ in range(170):            # sticking out between the slats
        s, z, y = rng.choice((-1, 1)), rng.uniform(-1.0, 1.0), rng.uniform(0.8, 1.24)
        x0 = s * (0.02 + (y - 0.72) * 0.5)
        strut(mb, (x0, y, z), (x0 + s * rng.uniform(0.05, 0.15), y - rng.uniform(-0.05, 0.13), z + rng.uniform(-0.12, 0.12)), 0.011, straw())
    for _ in range(170):            # and every which way over the top
        px, pz, a, n = rng.uniform(-0.22, 0.22), rng.uniform(-0.96, 0.96), rng.uniform(0, math.tau), rng.uniform(0.06, 0.13)
        y = 1.3 - abs(px) * 0.25
        strut(mb, (px - math.sin(a) * n, y + rng.uniform(-0.03, 0.07), pz - math.cos(a) * n),
              (px + math.sin(a) * n, y + rng.uniform(-0.03, 0.07), pz + math.cos(a) * n), 0.011, straw())
    e = _ent(mb, position=(x, 0, z_))
    hay = MeshBuilder()             # the lot of it, filling the rack
    for y, wide, tall in ((0.86, 0.2, 0.26), (1.03, 0.38, 0.28), (1.17, 0.52, 0.26)):
        hay.soft_box((0, y, 0), (wide, tall, 2.1), radius=0.08, uv_density=0.8)
    models.part(e, hay, texture="hay")
    return e


def make_door_chain():
    """A chain and padlock across the cowshed doors, on the outside where it meets in the middle."""
    mb = MeshBuilder()
    steel = (0.33, 0.33, 0.35, 1)
    for k in range(9):
        x = -52.0 + (k - 4) * 0.13
        mb.box((x, 1.25 + (0.03 if k % 2 else 0.0), -12.28), (0.12, 0.05 if k % 2 else 0.09, 0.05 if k % 2 else 0.02),
               color=steel, uv_rect=models.WHITE)
    mb.box((-52.0, 1.08, -12.3), (0.16, 0.2, 0.07), color=(0.7, 0.58, 0.25, 1), uv_rect=models.WHITE)
    return _ent(mb)


def make_drop_bar():
    """Level 3: the drop bar across the pasture gate on the yard side, sitting in two iron brackets on the gate
    posts. The entity is the bar itself (its origin the middle), so it can be lifted out and dropped."""
    from ursina import Entity as _E, scene as _scene
    steel = (0.25, 0.25, 0.27, 1)
    br = MeshBuilder()
    for z in (-37.55, -32.45):
        br.box((-17.72, 0.95, z), (0.08, 0.06, 0.12), color=steel, uv_rect=models.WHITE)
        br.box((-17.62, 1.03, z), (0.05, 0.22, 0.12), color=steel, uv_rect=models.WHITE)
        br.box((-17.62, 0.88, z), (0.05, 0.08, 0.12), color=steel, uv_rect=models.WHITE)
    brackets = _ent(br)
    mb = MeshBuilder()
    mb.soft_box((0, 0, 0), (0.12, 0.17, 5.6), radius=0.02, color=(0.8, 0.7, 0.52, 1), uv_rect=models.WHITE)   # fresh timber: you can make it out at night
    for z in (-2.2, 0.0, 2.2):     # iron straps
        mb.box((0, 0, z), (0.135, 0.185, 0.06), color=steel, uv_rect=models.WHITE)
    bar = _E(parent=_scene)
    models.part(bar, mb)
    bar.position = (-17.62, 1.0, -35.0)
    return bar, brackets


def make_water_butt(x, z):
    """Level 3: an old water butt by the east fence: where one cow braces and gives the other a leg up."""
    mb = MeshBuilder()
    mb.cylinder((0, 0, 0), 0.42, 0.95, color=(0.36, 0.26, 0.16, 1), segs=14, caps=True)
    for y in (0.12, 0.8):
        mb.cylinder((0, y, 0), 0.43, 0.05, color=(0.3, 0.3, 0.32, 1), segs=14, caps=False)
    mb.cylinder((0, 0.93, 0), 0.39, 0.02, color=(0.12, 0.16, 0.2, 1), segs=14, caps=True)     # the water
    return _ent(mb, position=(x, 0, z))


PLANK_UP = 1.92         # carried: just clear of the tallest pair of horns
PLANK_SLIDE = 3.0       # and how fast it slides over your head (m/s) and comes round (degrees a second), at most
PLANK_TURN = 180.0


def make_plank():
    mb = MeshBuilder()
    mb.soft_box((0, 0, 0), (0.55, 0.09, 4.8), radius=0.03, color=(0.66, 0.5, 0.32, 1), uv_rect=models.WHITE)
    for zz in (-1.8, 0, 1.8):
        mb.box((0, 0.05, zz), (0.57, 0.02, 0.06), color=DARKWOOD, uv_rect=models.WHITE)
    return _ent(mb)


def make_flag(x, z):
    mb = MeshBuilder()
    mb.box((0, 1.4, 0), (0.08, 2.8, 0.08), color=(0.85, 0.85, 0.85, 1), uv_rect=models.WHITE)
    mb.box((0.38, 2.5, 0), (0.7, 0.45, 0.03), color=(0.95, 0.75, 0.2, 1), uv_rect=models.WHITE)
    return _ent(mb, position=(x, 0, z))


def make_bale():
    """A hay bale (1.2 wide, 0.9 tall, 2.2 long) with its origin at the middle of its bottom."""
    mb = MeshBuilder()
    for zz in (-0.55, 0.55):
        mb.box((0, 0.45, zz), (1.22, 0.92, 0.035), color=(0.55, 0.4, 0.2, 1), uv_rect=models.WHITE)
    e = _ent(mb)
    hay = MeshBuilder()
    hay.soft_box((0, 0.45, 0), (1.2, 0.9, 2.2), radius=0.1, uv_density=0.8)
    models.part(e, hay, texture="hay")
    return e


def _cutter_shapes(mb, pad=0.0, depth=None, grip=(0.8, 0.12, 0.1, 1), steel=(0.16, 0.16, 0.18, 1)):
    """Long-handled wire cutters standing up in their own frame: handles from y 0 (red grips) to the pivot at
    y 0.6, jaws to y 0.86, everything flat in x-y (z is their thickness). pad widens every piece, for the
    outline painted on the pegboard behind them."""
    d = depth if depth is not None else 0.045
    for sx in (-1, 1):
        mb.box((sx * 0.052, 0.17, 0), (0.05 + pad, 0.34 + pad, d), color=grip, rot=(0, 0, sx * 6),
               uv_rect=models.WHITE)
        mb.box((sx * 0.03, 0.46, 0), (0.032 + pad, 0.28 + pad, d * 0.8), color=steel, rot=(0, 0, sx * 4),
               uv_rect=models.WHITE)
        mb.box((sx * 0.018, 0.74, 0), (0.03 + pad, 0.24 + pad, d * 0.8), color=steel, rot=(0, 0, -sx * 5),
               uv_rect=models.WHITE)
    mb.cylinder((0, 0.6, -d * 0.6), 0.04 + pad / 2, d * 1.2, color=(0.55, 0.56, 0.6, 1), segs=10, rot=(90, 0, 0),
                caps=True)


def make_cutters():
    """Chuck's wire cutters: 86 cm, red grips, black jaws. Big enough to make out across the shed, and from the
    cow carrying them."""
    from ursina import Entity as _E, scene as _scene
    mb = MeshBuilder()
    _cutter_shapes(mb)
    e = _E(parent=_scene)
    models.part(e, mb, y=-0.43)         # the entity's origin is the middle of them, at the pivot's height
    return e


def make_pegboard(x, y, z):
    """The pegboard on the tool shed's back wall (facing east, into the shed): the cutters hang on its hook,
    and their outline's painted on it, so once they're gone you can see what was there."""
    mb = MeshBuilder()
    mb.box((0, 0, 0), (0.03, 1.05, 0.7), color=(0.72, 0.58, 0.4, 1), uv_rect=models.WHITE)
    for k in range(6):          # a few rows of peg holes
        for m in range(4):
            mb.box((0.017, -0.45 + k * 0.18, -0.27 + m * 0.18), (0.004, 0.025, 0.025), color=(0.35, 0.27, 0.18, 1),
                   uv_rect=models.WHITE)
    e = _ent(mb, position=(x, y, z))
    o = MeshBuilder()           # the painted outline, a little bigger than the cutters, just proud of the board
    _cutter_shapes(o, pad=0.035, depth=0.004, grip=(0.96, 0.95, 0.9, 1), steel=(0.96, 0.95, 0.9, 1))
    models.part(e, o, position=(0.02, -0.43, 0), rotation=(0, 90, 0))
    h = MeshBuilder()
    h.box((0.06, 0.0, 0), (0.12, 0.025, 0.025), color=(0.5, 0.5, 0.52, 1), uv_rect=models.WHITE)
    models.part(e, h, position=(0, 0.16, 0))
    return e


def make_boards(x0, x1, z, y):
    """Planks nailed across the top of the loft ramp."""
    mb = MeshBuilder()
    for k, yy in enumerate((0.35, 0.95, 1.5)):
        mb.box(((x0 + x1) / 2, yy, 0), (x1 - x0 + 0.3, 0.22, 0.06), color=WOODC if k % 2 else DARKWOOD,
               uv_rect=models.WHITE, rot=(0, 0, (-4, 3, -2)[k]))
    return _ent(mb, position=(0, y, z))


def make_floodlight(x, z):
    """A pole with a floodlight on top, pointing down at the gate lever."""
    mb = MeshBuilder()
    mb.box((0, 2.9, 0), (0.18, 5.8, 0.18), color=WOODC, uv_rect=models.WHITE)
    mb.box((0, 5.7, -0.5), (0.1, 0.1, 1.0), color=(0.3, 0.3, 0.32, 1), uv_rect=models.WHITE)
    mb.box((0, 5.6, -1.0), (0.6, 0.35, 0.4), color=(0.25, 0.25, 0.27, 1), uv_rect=models.WHITE)
    e = _ent(mb, position=(x, 0, z))
    g = MeshBuilder()
    g.box((0, 5.42, -1.0), (0.5, 0.04, 0.3), color=(1.0, 0.97, 0.85, 1), uv_rect=models.WHITE)
    e.glass = _ent(g, position=(x, 0, z))
    return e


def make_fuse_box(x, z):
    """A grey fuse box on the farmhouse's west wall."""
    mb = MeshBuilder()
    mb.box((0, 1.45, 0), (0.12, 0.7, 0.55), color=(0.55, 0.57, 0.6, 1), uv_rect=models.WHITE)
    mb.box((0.0, 2.6, 0), (0.06, 1.6, 0.06), color=(0.15, 0.15, 0.15, 1), uv_rect=models.WHITE)
    mb.box((-0.07, 1.6, 0.0), (0.02, 0.12, 0.3), color=(0.95, 0.75, 0.2, 1), uv_rect=models.WHITE)
    return _ent(mb, position=(x, 0, z))


def make_cowshed_doors():
    """The cowshed's two front doors (closed across x -58..-46 at z -12), a bar across them inside and a bolt.
    Everything fixed to a door (its bar brackets, the bolt, the bolt's staple) is parented to that door, so it swings with
    it. The bolt's under the bar where the doors meet, on the east one, and shoots into a staple on the west."""
    from ursina import Entity
    leaves = []
    metal = (0.3, 0.3, 0.32, 1)
    for hx, sgn in ((-58.0, 1), (-46.0, -1)):
        mb = MeshBuilder()
        mb.box((sgn * 3.0, 1.7, 0), (5.9, 3.4, 0.12), color=(0.55, 0.17, 0.13, 1), uv_rect=models.WHITE)
        for y in (0.5, 2.9):
            mb.box((sgn * 3.0, y, 0.08), (5.8, 0.18, 0.05), color=WOODC, uv_rect=models.WHITE)
        mb.box((sgn * 3.0, 1.7, 0.09), (0.16, 2.6, 0.05), color=WOODC, uv_rect=models.WHITE, )
        # the bar's brackets, on the inside face: one near the hinge, one near the middle
        for bx in (1.0, 5.5):
            mb.box((sgn * bx, 1.5, 0.18), (0.1, 0.42, 0.2), color=metal, uv_rect=models.WHITE)
        if sgn > 0:                                             # the staple: a plate and a loop off it
            mb.box((5.72, 0.9, 0.075), (0.3, 0.3, 0.03), color=metal, uv_rect=models.WHITE)
            for y in (0.8, 1.0):
                mb.box((5.72, y, 0.15), (0.12, 0.06, 0.16), color=metal, uv_rect=models.WHITE)
            mb.box((5.72, 0.9, 0.23), (0.12, 0.26, 0.04), color=metal, uv_rect=models.WHITE)
        else:                                                   # and what the bolt slides in
            mb.box((-5.15, 0.9, 0.075), (1.1, 0.26, 0.03), color=metal, uv_rect=models.WHITE)
            for x in (-5.55, -4.75):
                mb.box((x, 0.9, 0.2), (0.07, 0.2, 0.06), color=metal, uv_rect=models.WHITE)
        leaves.append(_ent(mb, position=(hx, 0, -12.1)))
    bar = MeshBuilder()
    bar.box((0, 0, 0), (10.6, 0.22, 0.16), color=DARKWOOD, uv_rect=models.WHITE)
    bar_e = _ent(bar, position=(-52.0, 1.5, -11.85))
    bolt = MeshBuilder()
    bolt.box((0, 0, 0), (0.9, 0.09, 0.09), color=(0.62, 0.62, 0.66, 1), uv_rect=models.WHITE)
    bolt.box((0.3, 0.12, 0), (0.06, 0.24, 0.06), color=(0.62, 0.62, 0.66, 1), uv_rect=models.WHITE)
    bolt_e = Entity(parent=leaves[1], position=(BOLT_SHUT, 0.9, 0.15))
    models.part(bolt_e, bolt)
    return dict(leaves=leaves, bar=bar_e, bolt=bolt_e, ents=leaves + [bar_e])


# the bolt on the east cowshed door, in that door's own coordinates: shot into the staple on the other door, or drawn
BOLT_SHUT = -5.85
BOLT_DRAWN = -5.15


def make_ribbon_post(x, z, col=(0.9, 0.2, 0.15, 1)):
    """A post with a long red rag tied near the top: marks the weak bit of the south fence. It used to be a
    1.2 m stick with a scrap of ribbon you couldn't pick out from across the yard."""
    mb = MeshBuilder()
    mb.box((0, 1.1, 0), (0.12, 2.2, 0.12), color=WOODC, uv_rect=models.WHITE)
    mb.box((0.36, 1.85, 0), (0.7, 0.42, 0.03), color=col, uv_rect=models.WHITE, rot=(0, 0, -12))
    mb.box((0.2, 1.4, 0), (0.08, 0.6, 0.03), color=col, uv_rect=models.WHITE, rot=(0, 0, 8))
    return _ent(mb, position=(x, 0, z))


# ----------------------------------------------------------------------------------------------------
# the session
# ----------------------------------------------------------------------------------------------------
class SoloCore:
    """Co-op for one person on one computer: no network. You play both cows; X swaps which one you're
    in, and the other one stays put (still on its plate, still on the lever) or follows you (F)."""
    role = "host"
    server = "solo"
    sock = None

    def __init__(self):
        self.events = []
        self.game = None
        self.my_id = 0
        self.other_pid = 1
        self.other = {}

    def set_local(self, state):
        pass

    def set_game(self, d, at=None):
        self.game = d

    def set_text(self, d):
        self.text = d

    def set_herd(self, s, at=None):
        pass

    def peers(self):
        return {self.other_pid: self.other} if self.other else {}

    def poll(self):
        pass

    def close(self):
        pass


# the controls, as the Esc menu lists them on the same panel as single player's pause menu: (key as shown, what it
# does, the keys Coop.input takes for it; None for held keys and the mouse). tools/uicheck.py presses each one and
# checks it does something, and that every key Coop.input handles is listed.
COOP_CONTROLS = [
    ("WASD", "walk", None), ("Mouse", "look", None), ("Shift", "gallop", None), ("C", "crouch", ("c",)),
    ("Space", "hop", ("space",)), ("E", "use / pick up / talk", ("e",)), ("G", "put it down", ("g",)), ("Q", "throw", ("q", "r")),
    ("Left click", "headbutt", ("left mouse down",)), ("M", "moo", ("m",)), ("1-0 / wheel", "pick an item", ("1", "scroll down")), ("Tab", "map & plan", ("tab", "j")),
    ("H", "hint", ("h",)), ("Enter", "skip Moocrates' line", ("enter", "left mouse down")),
]
FRIEND_CONTROLS = [("T", "point at something", ("t",))]         # (with somebody there to see)
STEAM_CONTROLS = [("I", "invite friends", ("i",))]              # (with Steam to ask them through)
SOLO_CONTROLS = [("X", "swap cows", ("x",)), ("F", "other cow follows / stays", ("f",)),
                 ("N", "other cow moos", ("n",))]
# the standing reminder in the bottom-left corner, where single player has "[Tab] journal & map    [H] hint"
# (Ethan: "too many controls in the bar in bottom left. i.e. WASD is trivial and can be in the controls on escape". So: only
# what you wouldn't guess, and while you're doing something out of the ordinary, only the keys for that)
COOP_HINT = "[Tab] map & plan    [T] point    [H] hint"
SOLO_HINT = "[X] swap cows    [Tab] map & plan    [H] hint"
CARRY_HINT = "[G] put it down    "
FOLLOW_GAP = 2.2            # how far behind you the other cow walks, along the way you went
# a level's title card, as single player's day card: fade to black, the title on black, fade back in
CARD_FADE_OUT = 0.35
CARD_SECS = 3.2
CARD_FADE_IN = 0.8
INTRO_SECS = CARD_FADE_OUT + CARD_SECS + CARD_FADE_IN
CLEARED_DIM = 0.1           # how dark the farm goes behind "Level cleared!"
CLEAR_SECS = 6.4            # how long the host stays on it: the herd galloping off (_getaway), a fade to black, and a bit
AWAY_SPEED = 7.0            # how fast they go
AWAY_LATE = 7.0             # how far out he gets before he's out of puff
AWAY_CHUCK = {0, 1}         # where Chuck comes running up too late (on the others he doesn't know yet, or thinks they're Dale)
WAIT_ROOM = 4.0             # a cow who's out has a round patch this big across the middle to wait about in
COW_ROOM = 1.35             # cows nearer than this (middle to middle) are walking through each other...
COW_SHOVE = 3.0             # ...so the one walking is eased off again this fast. Slower than a walk: you can squeeze past


class Coop:
    def __init__(self, g, core):
        from .net import RemoteCow
        self.RemoteCow = RemoteCow
        self.g = g
        self.core = core
        self.host = core.role == "host"
        self.remotes = {}
        self.chuck = CoopChuck(g)
        self.chuck.arrive_cb = self._chuck_arrives
        self.ending = False          # the last cutscene is playing: Chuck and the other cows' avatars stay hidden
        self.end_ents = []
        self.moo_n = 0
        self.hb = None              # your last headbutt: [how many, x, z, facing, at a gallop]
        self.hb_seen = {}           # ... and the last of each other cow's we've dealt with
        self.solo_shove = [0.0, 0.0]
        self.level = -1
        self.away, self.away_ents = False, []       # the herd galloping off, once a level's cleared...
        self.away_light = None                      # ...and at night, a light on them
        self.opening = coopintro.Opening(self)      # what's shown of the farm as a level starts
        self.open_secs = 0.0                        # (host) how long this time: none of it on a restart
        self.walked_t, self.touching = 0.0, set()   # (_shoulder)
        self.start_lv = 0
        # noises this cow made (rocks, knocked-over cans, a hen hit) and things it knocked over, sent to the host
        self.nz_out, self.nz_seq, self.kn_out, self.kn_seq = [], 0, [], 0
        self.nz_seen, self.kn_seen = {}, {}
        self.target = None
        self.inv_saved = None
        self.solo_inv = [{}, {}]
        self.items = {}             # coopitem_i -> seconds until it's back (0: lying there)
        self.glass = []             # host: smashed bottles not swept up yet [[x, z]]
        self.share = coopshare.Share(self)      # pointing at things, and handing them over
        self.cl, self.cl_seq, self.last_cl = [], 0, 0
        self.glass_ents = {}
        self.last_card = ""
        self.owns = {}              # the levels with files of their own, once they've been played (_own)
        self.ents = []
        self.plates = []
        self.sack_ents = []
        self.plank_ent, self.plank_t = None, 0.0    # (and how long it's been up on their heads)
        self.plank_off = None       # where it is over you, while you're carrying it
        self.lever = None
        self.bale_ents = []
        self.bale_cols = []
        self.bale_fall = []
        self.bale_fp = None         # the one in your own mouth, as you see it
        self.climbs = {}            # who's on her way up on another cow's back: [the way up, how far along]
        self.climb_held = False     # ... and whether that's you, held still for it
        self.cutters_ent = None
        self.cutters_fp = None
        self.drop_bar = None
        self.breaker = None
        self.cams = []
        self.last_cam = []
        self.last_zaps = 0
        self.last_lost = 0
        self.last_rs = 0
        self.last_hens = 0
        self.hen_k = 0.0
        self.last_on = []
        self.danger = make_danger_edge()
        self.danger_a = 0.0
        self.cols = []              # colliders a level adds (taken out again when it's cleared)
        self.floors = []            # floors on top of the bales it stacks
        self.hidden = []            # world colliders a level switches off (switched back on)
        self.steps_laid = 0
        self.gap_open = False
        self.last_bales = None
        self.last_lift = 0
        self.last_snips = 0
        self.last_look = False
        self.carry_mul = 1.0
        self.bq = None              # the last E on a hay bale: [number, cow, x, z, yaw] (the host acts on each once)
        self.bq_n = 0
        self._last_players = {}
        self.last_pn = None
        self.quiet = False
        self.line_at = None
        self.rings_t = 0.0
        self.herd_on = []
        self.say_q = []                 # Moocrates' boxes still to show (or another philosopher's)
        self.crew = {}                  # the philosophers out on this level: story key -> cow (COOP_TALK)
        self.told = set()               # what they've already said this game
        self.box_t = 0.0
        self.trough = None
        self.moohole_saved = None
        self.esc_t = 0.0
        self.t = 0.0
        self.no_host_t = 0.0
        self.leaving = False
        self.gs = {}
        # host state
        self.phase = "wait"
        self.pn = 0
        self.phase_t = 0.0
        self.total_t = 0.0          # whole run's time, for the ending card (the score is gone; time is the measure)
        self.caught = {}
        self.resets = 0
        self.retry_note = ""
        self.invuln = {}
        self.moo_seen = {}
        self.gallop_t = {}
        self.run_t = {}             # host: seconds each cow has been running (her bell rings past RUN_RING)
        self.my_run = 0.0           # everyone: the same for the cows you can hear, for the jingle
        self.ring_snd = {}
        self.lt = 0.0
        self.st = {}
        self.address = local_address() if self.host and not isinstance(core, SoloCore) else ""
        # hosting: ask the router to let a friend in from outside, and make a join code for them to type
        self.opener = None
        if self.host and not isinstance(core, SoloCore):
            from . import netfind
            self.opener = netfind.PortOpener(core.sock.getsockname()[1])
            self.lan_code = netfind.make_code(self.address, core.sock.getsockname()[1], near=True)
            self.code_logged = False
        # solo test mode: you play both cows (see SoloCore)
        self.solo = isinstance(core, SoloCore)
        self.active = 0             # which of the two cows you're in
        self.follow = False
        self.trail = []             # where you've walked since the other cow started following: (x, y, z)
        self.solo_lv = None
        self.solo_rs = 0
        self.seen_caught = {}       # pid -> how many catches of that cow this copy has already acted on
        self.solo_lift = 0
        self.solo_boost = 0
        from .cooptally import Tally        # the co-op Moo-dals and best times (every copy keeps its own)
        self.tally = Tally(g.moodals, [L["key"] for L in LEVELS], self.my_id, self.solo)

    # ---------------------------------------------------------------- set-up and tear-down
    def start(self):
        g = self.g
        g.state = "coop"
        g.farmer.set_visible(False)
        for c in g.cows.values():
            c.set_visible(False)
        self.friend = g.cows.get(FRIEND)
        for h in g.herd:            # hidden till the level puts them where it wants them (_herd_place)
            h.model.enabled = False
            h.col.enabled = False
            h.path = []
        g.player.body.enabled = True
        g.player.frozen = False
        g.player.stay_put = False
        g.player.tether = None
        g.player.has_bell = False       # bells would give everyone away; co-op cows go without
        # co-op cows start with an empty mouth: rocks from the piles, nothing from the story
        self.inv_saved = g.inv.to_dict()
        g.inv.from_dict({})
        self._shop_start()          # ... and the things you bought from Epicowrus, in single player or co-op
        g.refresh_hotbar()
        self._reset_knockables()
        self._items_spawn()
        g.carry_slow = lambda: self.carry_mul      # carrying a bale (or the cutters) slows you down
        g.cam_attach()
        g.set_mouse(True)
        g.ui.show_hud(True)
        g.ui.set_health(0, 0, False)
        g.ui.clover_text.enabled = True       # your Golden Clovers, where single player shows them: co-op earns and spends them too
        g.ui.set_keys_hint(SOLO_HINT if self.solo else COOP_HINT)
        g.ambience("day")
        g.audio.music_play("music_polka", 0.5, fade=2.0)
        if self.host:
            # practising alone there's nobody to wait for: straight to the level
            self._host_level(self.start_lv, "intro" if self.solo else "wait")
        else:
            g.ui.set_day("Co-op", "Joining...")
            g.set_objectives([])
        # a first spot to stand in while the first level loads
        g.player.teleport(*self._spawn(0, 1 if self.host else 2))
        if self.solo:
            x, y, z, yaw = self._spawn(0, 2)
            self.core.other = {"x": x, "y": y, "z": z, "yaw": yaw, "spd": 0.0, "crouch": False, "gallop": False,
                               "bell": False, "disguise": False, "day": COOP_DAY, "moo": 0, "name": "Your other cow"}
            g.ui.toast("You're playing both cows. [X] switches cows, and [F] makes the other one follow you.")
        g.runner.start(g.fade_in(0.8), name="coop_fade")

    def hang_up(self):
        """Say goodbye to the other players, and take the port forward off the router again. Quitting the game
        comes here too (app._leave)."""
        try:
            self.core.close()
        except OSError:
            pass
        if self.opener is not None:
            self.opener.close()

    def leave(self, note=None):
        if self.leaving:
            return
        self.leaving = True
        g = self.g
        self.opening.end()
        self._shop_leave()
        self.hang_up()
        self._clear_level()
        for r in self.remotes.values():
            r.destroy()
        self.remotes = {}
        self.chuck.destroy()
        for e in self.end_ents:
            destroy(e)
        self.end_ents = []
        self.ending = False
        self._away_end()
        destroy(self.danger)
        g.player.stay_put = False
        g.player.tether = None
        self.share.clear()
        g._where_next([])
        if getattr(self, "stand_text", None) is not None:
            destroy(self.stand_text)
            destroy(self.stand_bg)
            self.stand_text = None
        g.env.flash = None
        g.ui.set_center_text("")
        g.ui.set_suspicion(0.0, "")
        g.ui.set_prompt(None)
        from .game import KEYS_HINT
        g.ui.set_keys_hint(KEYS_HINT)
        g.runner.stop("coop_card")
        g.runner.stop("coop_cleared")
        g.ui.title_card("", "", 0)
        if self.inv_saved is not None:
            g.inv.from_dict(self.inv_saved)
            g.refresh_hotbar()
        self._reset_knockables()
        self._items_clear()
        for h in g.herd:
            h.col.sight = True
            h.ia.enabled = True
            h.free = False
        self.herd_on = []
        self.say_q = []
        g.target = None
        g.ui.clover_text.enabled = True
        g.ui.set_lobby()
        g.world.chain.enabled = True
        g.__dict__.pop("carry_slow", None)
        g.coop = None
        g.state = "play"
        g.story.to_title()
        if note:
            g.ui.toast(note)

    def _own(self, lv=None):
        """The level, if it's one with a file of its own (cooplevel.OwnLevel); None for the four that live in here.
        lv: the one you're on, unless you say."""
        lv = self.level if lv is None else lv
        if lv not in OWN:
            return None
        if lv not in self.owns:
            self.owns[lv] = OWN[lv](self, lv)
        return self.owns[lv]

    def _clear_level(self):
        g = self.g
        w = g.world
        if self._own() is not None:
            self._own().clear()
        w.set_wire_patch(False)         # the south fence's wire patch, whole again for the next level (or the story)
        self.hooks = []
        self.cshed = None
        self._set_flood(False)
        self.flood = None
        if getattr(self, "plant_lit", False):
            self._plant_lights(False)
        self._crew_clear()
        if self.say_q or getattr(self, "box_t", 0.0) > 0:
            self.say_q = []             # whoever was talking doesn't go on over the next level's title
            self._next_box()
        self.chuck.lit = []
        self.cshed_open = False
        for e in self.ents:
            destroy(e)
        self.ents = []
        self.plates = []
        self.sack_ents = []
        self.bale_ents = []
        self.bale_cols = []
        self.bale_fall = []
        self.bale_fp = None
        self.climbs = {}
        g.player.frozen = False
        self.share.fresh()
        for e in getattr(self, "spot_ents", []):
            destroy(e)
        self.spot_ents = []
        self.spot_sig = None
        self.cutters_ent = None
        self.cutters_fp = None
        self.drop_bar = None
        self.plank_ent = None
        self.lever = None
        self.breaker = None
        self.cams = []
        self.last_cam = []
        self.last_zaps = 0
        self.last_lost = 0
        self.last_on = []
        for s in self.cols:
            g.phys.remove(s)
        self.cols = []
        for f in self.floors:
            if f in g.phys.floors:
                g.phys.floors.remove(f)
        self.floors = []
        for s in self.hidden:
            s.enabled = True
        self.hidden = []
        self.steps_laid = 0
        self.gap_open = False
        for name in ("pasture_gate", "shed_door", "barn_left", "barn_right", "barn_side", "main_left", "main_right", "plant_back"):
            w.doors[name].set_open(False, instant=True)
        w.colliders["cattle_grid"].enabled = True
        w.colliders["loft_rail"].enabled = True
        # level 2's trough took the moo-hole's bottom wire with it; level 3 kicked out the cowshed's back boards
        if getattr(self, "moohole_saved", None) is not None:
            w.colliders["moohole"].enabled = self.moohole_saved
            w.set_moohole_wire(None)
            self.moohole_saved = None
        self.trough = None
        w.colliders["cowshed_back"].enabled = True
        if getattr(self, "lamp_on", False):
            w.set_lamp("cowshed", False)
            self.lamp_on = False
        for b in getattr(w, "cowshed_boards", []):
            b.rotation = (0, 0, 0)
            b.enabled = True
        if getattr(w, "loft_rail", None) is not None:
            w.loft_rail.enabled = True
        self.chuck.tag.text = ""
        self.chuck.model.visible = True
        self._xray(False)
        self.last_look = False
        self._clovers_clear()

    def _perimeter(self, side):
        """The perimeter fence's long collider on one side ("east" or "south")."""
        for s in self.g.phys.shapes:
            if not hasattr(s, "x0"):
                continue
            if side == "east" and abs(s.x0 - 79.8) < 0.05 and abs(s.x1 - 80.2) < 0.05 and s.z1 - s.z0 > 100:
                return s
            if side == "south" and abs(s.z0 + 78.2) < 0.05 and abs(s.z1 + 77.8) < 0.05 and s.x1 - s.x0 > 100:
                return s
        return None

    def _open_gap(self, side, a, b, low):
        """Swap one perimeter collider for two that leave a gap from a to b (along it). low: the height of what
        stays in the gap (0 for a hole cut through; under the top step for stairs over)."""
        if self.gap_open:
            return
        brk = self.g.world.colliders.get("east_break")
        if side == "east" and brk is not None and brk.z0 <= a + 0.01 and b <= brk.z1 + 0.01:
            # the broken stretch: once the steps are up, nothing but the steps themselves stands in the way
            self.gap_open = True
            brk.enabled = False
            self.hidden.append(brk)
            if low > 0:
                self.cols.append(self.g.phys.add_box(brk.x0, brk.x1, brk.z0, brk.z1, 0.0, low))
            return
        s = self._perimeter(side)
        if s is None:
            return
        self.gap_open = True
        ph = self.g.phys
        s.enabled = False
        self.hidden.append(s)
        if side == "east":
            self.cols += [ph.add_box(s.x0, s.x1, s.z0, a, s.y0, s.y1), ph.add_box(s.x0, s.x1, b, s.z1, s.y0, s.y1)]
            if low > 0:
                self.cols.append(ph.add_box(s.x0, s.x1, a, b, 0.0, low))
        else:
            self.cols += [ph.add_box(s.x0, a, s.z0, s.z1, s.y0, s.y1), ph.add_box(b, s.x1, s.z0, s.z1, s.y0, s.y1)]
            if low > 0:
                self.cols.append(ph.add_box(a, b, s.z0, s.z1, 0.0, low))

    def _bale_block(self, x, z, top):
        """Bales stacked to height top at (x, z): solid at the sides, a floor on top you can hop up onto."""
        ph = self.g.phys
        self.cols.append(ph.add_box_c(x, z, 1.2, 2.2, 0.0, top, tag="climb"))
        self.floors.append(ph.add_floor(x - 0.6, x + 0.6, z - 1.1, z + 1.1, top, surface="hay"))

    def _lookout(self, spots):
        """A little stack of bales, two steps up, to keep watch from."""
        for (x, z, top) in spots:
            for y0 in ([0.0] if top < 1 else [0.0, 0.9]):
                b = make_bale()
                b.position = (x, y0, z)
                self.ents.append(b)
            self._bale_block(x, z, top)

    def _xray(self, on):
        """Chuck's name drawn through walls (a cow up on a lookout can see where he is behind the buildings).
        Only the name tag: his body stays hidden behind whatever's in the way."""
        m = self.chuck.tag
        if on == getattr(self, "xray_on", False):
            return
        self.xray_on = on
        if on:
            m.setDepthTest(False)
            m.setDepthWrite(False)
            m.setBin("fixed", 40)
        else:
            m.setDepthTest(True)
            m.setDepthWrite(True)
            m.clearBin()

    def _plant_lights(self, on):
        """The last level's inside: the sign over the back door, and the room's own lamps, turned down. With neither,
        all you could see in there was the rings on the floor."""
        env, w = self.g.env, self.g.world
        env.set_lamp("coop_exit", (75.0, 2.5, PLANT_BACK) if on else None, 9.0, (1.0, 0.72, 0.6), 0.9)
        for k in PLANT_LAMPS:
            L = w.lamps[k]
            if on:
                env.set_lamp(k, L["pos"], L["radius"], L["col"], L["intensity"] * PLANT_LAMP)
                L["ent"].set_shader_input("u_emissive", 0.8)
            else:
                w.set_lamp(k, L["on"])      # as the story has it
        self.plant_lit = on

    def _set_flood(self, on):
        if on == getattr(self, "flood_on", None):
            return
        self.flood_on = on
        if on:
            self.g.env.set_lamp("coop_flood", (L3_LIT[0], 6.0, L3_LIT[1]), L3_LIT[2] + 3.0, (1.0, 0.95, 0.82), 1.7)
        else:
            self.g.env.set_lamp("coop_flood", None)
        fl = getattr(self, "flood", None)
        if fl is not None and getattr(fl, "glass", None) is not None:
            fl.glass.color = color.white if on else color.rgba(0.25, 0.25, 0.25, 1)

    @staticmethod
    def _up_on(cx, cy, cz, x, z, top):
        """How high a cow at (cx, cy, cz) is once there's a bale at (x, z) with its top at this height."""
        in_it = abs(cx - x) < BALE_HX + 0.3 and abs(cz - z) < BALE_HZ + 0.3
        return top if in_it and top - 1.0 < cy < top else cy

    def _lay_step(self, k):
        """Bale k of the stairs by the east fence: a body to stand on, and the gap over the fence once all are down."""
        x, z, y0 = L2_STEPS[k]
        if y0 > 0:
            # the third bale sits on the second: make that one step two bales tall
            for s in self.cols:
                if getattr(s, "tag", "") == "climb" and abs((s.x0 + s.x1) / 2 - x) < 0.1 and s.y1 < 1.0:
                    s.y1 = y0 + 0.9
            for f in self.floors:
                if abs((f.x0 + f.x1) / 2 - x) < 0.1 and f.h0 < 1.0:
                    f.h0 = y0 + 0.9
        else:
            self._bale_block(x, z, 0.9)
        # (anyone standing where it goes is standing on it now. It used to shove her out by the nearest side, and up against the
        # fence that was the far side of the fence: Ethan, "I was able to glitch out to the exit in level 2")
        p = self.g.player
        self.g.player.y = self._up_on(p.x, p.y, p.z, x, z, y0 + 0.9)
        o = self.core.other if self.solo else None
        if o:
            o["y"] = self._up_on(o["x"], o["y"], o["z"], x, z, y0 + 0.9)
        if k == len(L2_STEPS) - 1:
            self._open_gap("east", z - 1.4, z + 1.4, 1.7)

    def _build_cams(self, lv):
        """The level's security cameras: a post, a head that turns, a red light, and the wedge it sees."""
        self.cams = []
        self.last_cam = []
        for c in CAMS.get(lv, []):
            pole = c.get("pole", True)
            root, head, led = make_camera(c["x"], c["z"], c["h"], pole)
            cone = make_view_cone(CAM_FOV, 0.7)
            cone.position = (c["x"], 0.08, c["z"])
            cone.scale = (CAM_RANGE, 1, CAM_RANGE)
            cone.enabled = True
            cone.rotation_y = head.rotation_y = c["yaw"]
            self.ents += [root, cone]
            if pole and c.get("solid", True):
                self.cols.append(self.g.phys.add_box_c(c["x"], c["z"], 0.3, 0.3, 0.0, c["h"]))
            self.cams.append({"head": head, "led": led, "cone": cone})
            self.last_cam.append(0)

    def _build_level(self, lv):
        """The props for level lv, on every machine."""
        g = self.g
        w = g.world
        self._clear_level()
        self.gate_toasted = False
        L = LEVELS[lv]
        g.env.set_preset(SKY[L["sky"]])
        w.chain.enabled = lv != 2       # level 3's gate runs off a lever: no chain and padlock to float in the air
        g.ambience("night" if L["sky"] == "night" else "day")
        if lv == 0:
            self.hooks = []
            # the cowshed's front doors, shut: you start inside
            self.cshed = make_cowshed_doors()
            self.ents += self.cshed["ents"]
            self.cshed_col = g.phys.add_box(-58.0, -46.0, -12.3, -11.9, 0.0, 3.4)
            self.cols.append(self.cshed_col)
            self.cshed_open = False
            self.last_cp = [0, 0]
            for (x, z), lab in ((CS_BAR, "Lift the bar"), (CS_BOLT, "Slide the bolt")):
                p = make_plate(x, z, 1.1, lab)
                self.plates.append(p)
                self.ents.append(p)
            for (x, z) in L1_LATCHES:
                p = make_plate(x, z, 1.5, "Gate hook")
                self.plates.append(p)
                h = make_hook_post(-18.6, z, -90)       # the bar reaches out over the patch
                self.hooks.append(h)
                self.ents += [p, h]
            p = make_plate(*L1_SHED_PLATE, 1.1, "Holds the shed door")
            self.plates.append(p)
            self.ents.append(p)
            self._shed_hay()
            self.cutters_ent = make_cutters()
            self.ents.append(self.cutters_ent)
            self.ents.append(make_pegboard(L1_CUTTERS_WALL[0] - 0.03, L1_CUTTERS_WALL[1], L1_CUTTERS_WALL[2]))
            self.cutters_had = -1
            self.cutters_fp = None
            self.ents.append(make_ribbon_post(L1_CUT[0] + 1.3, L1_CUT[1] - 0.2))
            p = make_plate(*L1_HENS, 1.0, "Hen house")
            self.plates.append(p)
            self.ents.append(p)
            p = make_plate(L1_BREAKER[0], L1_BREAKER[1] + 1.4, 1.1, "Breaker button")
            self.plates.append(p)
            self.breaker = make_breaker(*L1_BREAKER)
            self.ents += [p, self.breaker]
        elif lv == 1:
            # the start: shut in the pasture, the trough jammed in the gap under the sagging wire
            self.trough = make_trough(*L2_TROUGH)
            self.ents.append(self.trough)
            tx, tz = L2_TROUGH
            # (as tall as the fence till it's out: there's the rack on top of it, with the wires on)
            self.trough_col = g.phys.add_box(tx - 0.4, tx + 0.4, tz - 1.15, tz + 1.15, 0.0, 2.0)
            self.cols.append(self.trough_col)
            self.moohole_saved = w.colliders["moohole"].enabled
            w.colliders["moohole"].enabled = True
            w.set_moohole_wire("rack", at=tx)
            self.trough_out = self.wires_off = False
            self.last_tr = self.trough_at = self.trough_moving = 0.0
            self.scrape_t = 0.0
            p = make_plate(*L2_PUSH, 1.2, "Shove the trough")
            self.plates.append(p)
            self.ents.append(p)
            w.doors["barn_left"].set_open(True, instant=True)
            w.doors["barn_right"].set_open(True, instant=True)
            # the ramp's top is boarded up; the stretch of railing over the tractor is gone (you drop out there)
            self.ents.append(make_boards(29.5, 33.4, 3.9, 3.2))
            self.cols.append(g.phys.add_box(29.4, 33.5, 3.0, 4.6, 2.5, 5.2))
            w.colliders["loft_rail"].enabled = False
            if getattr(w, "loft_rail", None) is not None:
                w.loft_rail.enabled = False
            p = make_plate(*L2_BRACE, 1.0, "Brace")
            self.plates.append(p)
            self.ents.append(p)
            for _ in L2_BALES:
                b = make_bale()
                self.bale_ents.append(b)
                self.ents.append(b)
            self._lookout(L2_LOOK)
        elif lv == 2:
            # the start: chained in the cowshed for the night; the soft boards at the back of stall 5
            self.cshed = make_cowshed_doors()
            self.ents += self.cshed["ents"] + [make_door_chain()]
            self.cshed_col = g.phys.add_box(-58.0, -46.0, -12.3, -11.9, 0.0, 3.4)
            self.cols.append(self.cshed_col)
            # the pen: penned in the pasture, the gate barred on the yard side; the water butt by the east fence
            p = make_plate(*L3_BOOST, 1.0, "Brace here")
            self.plates.append(p)
            self.ents.append(p)
            self.ents.append(make_water_butt(L3_BOOST[0] + 0.5, L3_BOOST[1] + 1.4))
            self.cols.append(g.phys.add_box(L3_BOOST[0] + 0.08, L3_BOOST[0] + 0.92, L3_BOOST[1] + 0.98,
                                            L3_BOOST[1] + 1.82, 0.0, 0.95))
            self.drop_bar, brackets = make_drop_bar()
            self.ents += [self.drop_bar, brackets]
            self.bar_t = 0.0                # the bar's fall, once it's lifted
            self.bar_seen = 0
            self.last_boost = 0
            self.boost_anim = None
            w.doors["pasture_gate"].set_open(False)
            w.set_lamp("cowshed", True)     # he leaves the bulb on for them; you'd see nothing in there without it
            self.lamp_on = True
            # the lookout: a little stack of bales west of the cattle grid, two steps up
            self._lookout(L3_LOOK)
            # the yard light over the lever, and the farmhouse fuse box it runs off
            self.flood = make_floodlight(*L3_FLOOD)
            self.ents += [self.flood, self.flood.glass, make_fuse_box(43.95, L3_FUSE[1])]
            p = make_plate(*L3_FUSE, 1.0, "Fuse box")
            self.plates.append(p)
            self.ents.append(p)
            self.flood_on = None
            self._set_flood(True)
            self.lever = make_lever(*L3_LEVER)
            p = make_plate(L3_LEVER[0] - 1.6, L3_LEVER[1], 1.3, "Gate lever")
            self.plates.append(p)
            self.ents += [self.lever, p]
            self.plank_ent, self.plank_t, self.plank_off = make_plank(), 0.0, None
            self.plank_ent.position, self.plank_ent.rotation_y = (L3_PLANK[0], 0.06, L3_PLANK[1]), 90.0
            self.ents.append(self.plank_ent)
            self.ents.append(make_flag(-3.0, L3_OUT_Z + 3))
        else:
            w.doors["pasture_gate"].set_open(True, instant=True)       # (he's left it open on all of these)
            self._own(lv).build()
        self._build_cams(lv)
        self.level = lv
        self.last_bales = None
        self._place_friend(lv)
        self._crew_place(lv)
        self._shop_place(lv)
        self._clovers_build(lv)
        self._herd_place(lv)

    def _shed_hay(self):
        """Level 1: hay stacked two high beside the shed, on the side his round passes and across the north end,
        so the cow holding the shed door is out of his sight from most of his walk. It's open to the south: a
        cow on the button still has to watch for him coming up from the south fence."""
        g = self.g
        for x0, z0, rot in SHED_HAY:
            for y in (0.0, 0.9):
                b = make_bale()
                b.position = (x0, y, z0)
                b.rotation_y = rot
                self.ents.append(b)
            w, d = (1.2, 2.2) if rot % 180 == 0 else (2.2, 1.2)
            self.cols.append(g.phys.add_box_c(x0, z0, w, d, 0.0, 1.8, sight=True))

    def bale_boxes(self):
        """Every bale this level puts in the world, as (x0, x1, y0, y1, z0, z1), for tools/overlapcheck.py."""
        out = []

        def box(x, y, z, rot):
            w, d = (1.2, 2.2) if rot % 180 == 0 else (2.2, 1.2)
            out.append((x - w / 2, x + w / 2, y, y + 0.9, z - d / 2, z + d / 2))
        lv = self.level
        if lv == 0:
            for x0, z0, rot in SHED_HAY:
                for y in (0.0, 0.9):
                    box(x0, y, z0, rot)
        if lv in (1, 2):
            for x, z, top in (L2_LOOK if lv == 1 else L3_LOOK):
                for y0 in ([0.0] if top < 1 else [0.0, 0.9]):
                    box(x, y0, z, 0)
        if lv == 1:
            for x, z in L2_BALES:
                box(x, LOFT_Y, z, 0)
            for x, z, y0 in L2_STEPS:
                box(x, y0, z, 0)
        return out

    def _lobby_lines(self):
        """The host's waiting screen, once the router's answered: ((a join code, who it's for), ...) and a line under
        them."""
        res = self.opener.result if self.opener is not None else None
        if res is None:
            return ((self.lan_code, "on the same Wi-Fi"),), "Getting a code for friends farther off..."
        if not self.code_logged:
            self.code_logged = True
            print(f"[breakowt coop] join code {res['code']} = {res['address']} ({res['reach']}"
                  f"{', ' + res['how'] if res.get('how') else ''}). {res['note']}", flush=True)
        if res["reach"] == "internet":
            return ((res["lan_code"], "on the same Wi-Fi"), (res["code"], "from anywhere else")), ""
        # (on Steam they can, whatever the router says: the invite's just over this)
        return ((res["code"], "on the same Wi-Fi"),), ("" if self.g.steam.can_invite() else
                                                       "Friends farther off can't get in here. Try letting one of them host.")

    def join_code(self):
        """The code for a friend: the one from anywhere, if there is one."""
        res = self.opener.result if self.opener is not None else None
        return res["code"] if res else getattr(self, "lan_code", "")

    # ---------------------------------------------------------------- what a spot is doing while you stand on it
    def _stand_specs(self, lv):
        """Every place a cow has to stand, with what it's doing right now (a line under the crosshair while you're
        on it) and what stepping off undoes (a note, only if it really did undo it). The ring and its label say
        where; this says why you stay put. Each entry: (x, z, r, key, on_fn(gs) -> text or None, off_text,
        undone_fn(gs) -> True once the effect is gone)."""
        def plates(i):
            return lambda gs: bool((gs.get("pl") or [0, 0, 0, 0])[i:i + 1] and gs["pl"][i])
        if lv == 0:
            def cs_line(mine, other):
                def f(gs):
                    if gs.get("co"):
                        return None
                    cp = gs.get("cp") or [0, 0]
                    if cp[0] and cp[1]:
                        return "The doors are opening..."
                    return f"{mine}. The other cow has to {other} at the same time."
                return f
            def hook(gs):
                if gs.get("gt") or gs.get("g1"):      # the hooks are only the first way out
                    return None
                pl = gs.get("pl") or [0, 0]
                if pl[0] and pl[1]:
                    return "The gate's opening..."
                return "You're holding this hook up. The other cow has to lift the other one at the same time."
            def lift(gs):
                if gs.get("gt") or not gs.get("g1"):
                    return None
                return "Pushing the gate open. One cow's enough this time."
            def shed(gs):
                if gs.get("dr"):
                    return "The shed door stays open as long as you stand here."
                return None if gs.get("gt") else "This holds the shed door open, once you're out of the pasture."
            def breaker(gs):
                live = (gs.get("lv1") or [1, 0])[0]
                return None if live else ("The fence is off as long as you stand on this button. Stay here until the "
                                          "other cow's cut through.")
            def cut(gs):
                if gs.get("cd"):
                    return None
                if (gs.get("lv1") or [1, 0])[0]:
                    return "The fence is still on. Someone has to stand on the breaker button in the middle of the dirt yard."
                return "Cutting the fence. Stay here until you're through."
            specs = [(CS_BAR[0], CS_BAR[1], ACT_R["doors"], "bar", cs_line("You're holding the bar up", "slide the bolt"), None, None),
                     (CS_BOLT[0], CS_BOLT[1], ACT_R["doors"], "bolt", cs_line("You're holding the bolt back", "lift the bar"), None, None)]
            specs += [(x, z, ACT_R["hook"], f"hook{i}", hook, None, None) for i, (x, z) in enumerate(L1_LATCHES)]
            specs += [(GATE_PASTURE[0], (GATE_PASTURE[1] + GATE_PASTURE[2]) / 2, at_pasture_gate, "lift", lift, None, None)]
            def hens(gs):
                return "Kicking the hen house door. The hens will go mad, and Chuck will come and look."
            specs += [(L1_HENS[0], L1_HENS[1], ACT_R["hens"], "hens", hens, None, None)]
            specs += [(L1_SHED_PLATE[0], L1_SHED_PLATE[1], ACT_R["shed"], "shed", shed, "The shed door swung shut.",
                       lambda gs: not gs.get("dr")),
                      (L1_BREAKER[0], L1_BREAKER[1] + 1.4, ACT_R["breaker"], "breaker", breaker, "The fence is live again.",
                       lambda gs: bool((gs.get("lv1") or [1, 0])[0])),
                      (L1_CUT[0], L1_CUT[1], ACT_R["cut"], "cut", cut, None, None)]
            return specs
        if lv == 1:
            def push(gs):
                if (gs.get("tr") or 0.0) >= L2_TROUGH_OUT:
                    return None
                if self.trough_moving > 0:
                    return "It's moving! Keep pushing, both of you."
                return "It's too heavy for one cow. Both of you have to push."
            def at_trough(px, pz):
                return self._at_trough(px, pz, self.trough_at)
            def brace(gs):
                return "Stand still. If the other cow walks into you, she'll climb up to the loft."
            def steps(gs):
                laid = len(gs.get("bo") or [])
                if self._too_high(gs):
                    return "You can't reach the top. Someone has to stand on the first two bales and take this one from you."
                if laid >= L2_NEED:
                    return "The steps are finished. Hop up them (Space) and over the fence."
                me = self.my_id()
                if any(c == me for c in (gs.get("bl") or [])):
                    return None             # the E prompt says it
                return f"Stack {L2_NEED} bales here to make steps over the broken fence ({laid}/{L2_NEED})."
            return [(L2_PUSH[0], L2_PUSH[1], at_trough, "push", push, None, None),
                    (L2_BRACE[0], L2_BRACE[1], ACT_R["brace"], "brace", brace, None, None),
                    (L2_STAIR[0] - 1.5, L2_STAIR[1], 2.6, "steps", steps, None, None)]
        if lv == 2:
            def boost(gs):
                if (gs.get("bo3") or [0, 0])[0]:
                    return None
                return ("Stand still. If the other cow walks into you, she'll climb over the fence." if not self.solo else
                        "Now switch to the other cow [X] and walk her into this one. She'll climb over the fence.")
            def fuse(gs):
                return "Keep holding it until the fuse blows. Chuck will hear the bang." if gs.get("fl") \
                    else None
            def lever(gs):
                if gs.get("gt"):
                    return None             # the message and the list say it
                return "Keep holding the lever until the gate opens."
            def near_plank(px, pz):
                gs = (self.gs if self.host else self.core.game) or {}
                pk = gs.get("pk") or [L3_PLANK[0], L3_PLANK[1], 90.0, 0]
                return len(pk) > 3 and pk[3] != 2 and math.hypot(px - pk[0], pz - pk[1]) < 3.0
            def plank(gs):
                pk = gs.get("pk") or [0, 0, 0, 0]
                if pk[3] == 1:
                    return "You're both carrying the plank. Walk it to the cattle grid at the gate."
                return "The plank's too long for one cow. Both of you have to stand next to it."
            return [(0.0, 0.0, near_plank, "plank", plank, None, None),
                    (L3_BOOST[0], L3_BOOST[1], ACT_R["boost"], "boost", boost, None, None),
                    (L3_FUSE[0], L3_FUSE[1], ACT_R["fuse"], "fuse", fuse, None, None),
                    (L3_LEVER[0] - 1.6, L3_LEVER[1], ACT_R["lever"], "lever", lever, None, None)]
        return self._own().stands() if self._own() is not None else []

    def _stand_cue(self, dt, gs):
        """Show what the spot under you is doing, and say so when stepping off undid it."""
        from ursina import Quad
        from .ui import text_width, txt
        g = self.g
        ui = g.ui
        if getattr(self, "stand_text", None) is None:
            self.stand_bg = Entity(parent=ui.hud, model=Quad(radius=0.3), color=color.rgba(0.08, 0.07, 0.05, 0.72),
                                   y=-0.205, scale=(0.3, 0.045), z=0.0)
            self.stand_text = txt(ui.hud, "", 0, -0.205, 1.0, origin=(0, 0))
            self.stand_on = None
            self.stand_pending = []
            self.stand_lv = None
        if self.stand_lv != self.level:
            self.stand_lv = self.level
            self.stand_list = self._stand_specs(self.level) if 0 <= self.level < len(LEVELS) else []
            self.stand_on, self.stand_pending = None, []
        p = g.player
        line, on = None, None
        play = gs.get("ph") == "play" and not self.ending and g.controls_enabled()
        if play and self._own() is not None:
            line = self._own().cue(gs)
        if play:
            for x, z, r, key, fn, off, undone in self.stand_list:
                if (r(p.x, p.z) if callable(r) else math.hypot(p.x - x, p.z - z) < r) and p.y < 1.0:
                    on = (key, off, undone)
                    line = fn(gs)
                    break
        if self.stand_on is not None and (on is None or on[0] != self.stand_on[0]):
            key, off, undone = self.stand_on
            if off and undone is not None and getattr(self, "stand_active", False):
                self.stand_pending.append([0.0, off, undone])     # it was on while you stood there: did leaving undo it?
        self.stand_on = on
        self.stand_active = bool(on and on[2] is not None and not on[2](gs))
        for pend in list(self.stand_pending):
            pend[0] += dt
            if pend[2](gs):
                ui.toast(pend[1])
                self.stand_pending.remove(pend)
            elif pend[0] > 3.0:             # someone else is still holding it: nothing changed
                self.stand_pending.remove(pend)
        if line:
            if self.stand_text.text != line:
                self.stand_text.text = line
                self.stand_bg.scale = (text_width(line, 1.0) + 0.06, 0.045)
            self.stand_bg.enabled = self.stand_text.enabled = True
        else:
            self.stand_bg.enabled = self.stand_text.enabled = False

    # ---------------------------------------------------------------- the ways out of the pasture and the cowshed
    def _show_bales(self, dt, gs, bl, order):
        """Level 2's four bales, where the host says they are: up in the loft (solid, so you can lean on one),
        tumbling off the edge, lying on the ground (solid), carried on a cow's back, or laid as a step."""
        g = self.g
        bp = gs.get("bp") or [[x, z, LOFT_Y, 0.0] for x, z in L2_BALES]
        prev = self.last_bales or [-1] * len(bl)
        if len(self.bale_cols) != len(bl):
            self.bale_cols = [None] * len(bl)
            self.bale_fall = [None] * len(bl)
        for i, (e, c) in enumerate(zip(self.bale_ents, bl)):
            x, z, y, yaw = (bp[i] + [0.0, 0.0, 0.0, 0.0])[:4]
            solid = None
            e.scale = 1.0
            e.rotation_x = 0
            if c == -1:
                e.position = (x, LOFT_Y, z)
                e.rotation_y = 0
                solid = (x, z, LOFT_Y)
            elif c == -5:
                # tipping off the edge: it rolls forward over the lip and drops, turning over once on the way down
                if prev[i] != -5 or self.bale_fall[i] is None:
                    self.bale_fall[i] = 0.0
                    g.audio.play("headbutt", vol=0.8, pos=(x, LOFT_Y, L2_EDGE), rng=45)
                self.bale_fall[i] += dt
                t = min(1.0, self.bale_fall[i] / L2_FALL)
                cz = L2_EDGE + (z - L2_EDGE) * t
                cy = (LOFT_Y + 0.45) + (y + 0.45 - LOFT_Y - 0.45) * t * t
                a = 180.0 * min(1.0, t * 1.15)
                ra = math.radians(a)
                # the model's origin is the middle of its bottom: turn it about its middle instead
                e.rotation_x = -a
                e.rotation_y = 0
                e.position = (x, cy - 0.45 * math.cos(ra), cz - 0.45 * math.sin(ra))
            elif c == -2:
                if prev[i] == -5:
                    g.audio.play("bonk", vol=0.9, pos=(x, 0.5, z), rng=45)
                e.position = (x, y, z)
                e.rotation_y = yaw
                solid = (x, z, y)
            elif c == -4:
                e.position = (0, -50, 0)            # tidied away
            elif c == -3:
                k = order.index(i) if i in order else 0
                sx, sz, y0 = L2_STEPS[min(k, len(L2_STEPS) - 1)]
                e.position = (sx, y0, sz)
                e.rotation_y = 0
            else:
                # hanging crosswise from her teeth by its string (on her back it was more in her back than on it)
                pos = self._mouth_of(c)
                if pos is not None:
                    r = math.radians(pos[3])
                    e.scale = 0.6
                    e.rotation_y = pos[3] + 90
                    e.position = (pos[0] + math.sin(r) * 0.16, pos[1] - 0.6, pos[2] + math.cos(r) * 0.16)
            e.enabled = c < 0 or c != self.my_id() or g.cam_free
            self._bale_solid(i, solid, yaw if c == -2 else 0.0)
        # ... and your own, the way you see anything in your mouth: the top of it, low down
        mine = any(c == self.my_id() for c in bl) and not g.cam_free
        if mine and self.bale_fp is None:
            from .player import at_the_lips
            self.bale_fp = make_bale()
            at_the_lips(self.bale_fp, (6, 90, 0), 0.4, 0.12)
            self.ents.append(self.bale_fp)
        if self.bale_fp is not None:
            self.bale_fp.enabled = mine
        self.last_bales = list(bl)

    def _bale_solid(self, i, at, yaw):
        """A bale lying in the loft or on the ground is something you bump into (and lean on to push)."""
        g = self.g
        col = self.bale_cols[i]
        if at is None:
            if col is not None:
                g.phys.remove(col)
                if col in self.cols:
                    self.cols.remove(col)
                self.bale_cols[i] = None
            return
        x, z, y = at
        along_z = abs(math.sin(math.radians(yaw))) < 0.71
        hx, hz = (BALE_HX, BALE_HZ) if along_z else (BALE_HZ, BALE_HX)
        if col is not None and abs(col.x0 - (x - hx)) < 1e-3 and abs(col.z0 - (z - hz)) < 1e-3 and abs(col.y0 - y) < 1e-3:
            return
        if col is not None:
            g.phys.remove(col)
            if col in self.cols:
                self.cols.remove(col)
        col = g.phys.add_box(x - hx, x + hx, z - hz, z + hz, y, y + 0.9)
        self.cols.append(col)
        self.bale_cols[i] = col

    def _bale_action(self, gs):
        """What E would do right now with something the host decides, for the prompt and the key: a bale on
        level 2 (("down", x, z, yaw, onto_steps) or ("up",)), the wire cutters on level 1 (("cutters",)), whatever a
        level with its own file says (("own", code, prompt)), or None."""
        g = self.g
        p = g.player
        me = self.my_id()
        if self._own() is not None:
            act = self._own().action(gs)
            return None if act is None else ("own", *act)
        if self.level == 2:
            pen = PASTURE[0] < p.x < PASTURE[1] and PASTURE[2] < p.z < PASTURE[3]
            if not gs.get("br") and gs.get("ph") == "play" and not pen and \
                    math.hypot(p.x - L3_BAR[0], p.z - L3_BAR[1]) < ACT_R["bar"]:
                return ("bar",)
            return None
        if self.level == 0:
            ca = gs.get("ca") or list(L1_CUTTERS)
            if gs.get("cb", -1) == -1 and not gs.get("cd") and gs.get("ph") == "play" and \
                    math.hypot(p.x - ca[0], p.z - ca[1]) < ACT_R["cutters"]:
                return ("cutters",)
            return None
        if self.level != 1:
            return None
        bl = gs.get("bl") or []
        bp = gs.get("bp") or []
        if any(c == me for c in bl):
            order = gs.get("bo") or []
            if self._too_high(gs):
                return ("high",)
            if len(order) < L2_NEED and math.hypot(p.x - L2_STAIR[0], p.z - L2_STAIR[1]) < 2.6:
                return ("down", p.x, p.z, p.yaw, True)
            return ("down", *self.share.in_front(), p.yaw, False)
        if p.y > 1.0:
            return None
        for i, c in enumerate(bl):
            if c == -2 and i < len(bp) and bale_dist(bp[i], p.x, p.z) < BALE_REACH:
                return ("up",)
        return None

    @staticmethod
    def _at_trough(x, z, tr):
        """Whether a cow there is shoving it: she's up against it, or was till it moved off a bit."""
        return math.hypot(x - (L2_PUSH[0] + tr * 0.5), z - L2_PUSH[1]) < ACT_R["push"] + tr * 0.25

    def _too_high(self, gs):
        """Level 2: you've got the last bale at the steps, and there's nobody up there to hand it to."""
        me, p = self.my_id(), self.g.player
        return (len(gs.get("bo") or []) == L2_NEED - 1 and any(c == me for c in gs.get("bl") or []) and
                math.hypot(p.x - L2_STAIR[0], p.z - L2_STAIR[1]) < 2.6 and bool(self.remotes) and
                not any(self._up_top(r.x, r.y, r.z) for r in self.remotes.values()))

    @staticmethod
    def _up_top(x, y, z):
        """Whether a cow there is up on the first two bales, where she can take the last."""
        return y > 0.5 and math.hypot(x - L2_STAIR[0], z - L2_STAIR[1]) < 2.6

    def _show_trough(self, dt, gs):
        """Level 2's trough, where the host says it's got to: it scrapes while it moves, and once it's out the
        bottom wire's gone with it and the gap is open."""
        g = self.g
        said = float(gs.get("tr", 0.0) or 0.0)
        # whether it's moving, over the last half second: the host's word for where it is comes in centimetres, a few times a
        # second, so frame by frame it moves and it doesn't (the line under the crosshair flickered between the two)
        if said > self.last_tr + 1e-3:
            self.trough_moving = 0.5
        self.trough_moving -= dt
        self.trough_at += (said - self.trough_at) * min(1.0, dt * 12.0)
        if abs(said - self.trough_at) < 0.004 or said == 0.0:
            self.trough_at = said
        tr = self.trough_at
        tx, tz = L2_TROUGH
        self.trough.x = tx + tr
        self.trough.rotation_y = min(tr, L2_TROUGH_OUT) * 2.5       # it skews a little as it goes (its box doesn't)
        c = self.trough_col
        c.x0, c.x1 = tx + tr - 0.4, tx + tr + 0.4
        w = g.world
        if not self.wires_off:
            if tr >= L2_TROUGH_SNAP:
                self.wires_off = True
                w.colliders["moohole"].enabled = False
                w.set_moohole_wire("down")
                g.audio.play("metal_clang", vol=0.6, pitch=1.9, pos=(-18.0, 0.8, tz), rng=40)
                g.audio.play("boing", vol=0.4, pitch=1.7, pos=(-18.0, 0.8, tz), rng=30)
            elif abs(tr - getattr(self, "wire_tr", -1.0)) > 0.01:
                self.wire_tr = tr
                w.set_moohole_wire("rack", at=tx + tr)
        self.scrape_t -= dt
        if said > self.last_tr + 1e-3 and self.scrape_t <= 0:
            self.scrape_t = 0.45
            g.audio.play("metal_clang", vol=0.45, pitch=random.uniform(0.42, 0.5), pos=(tx + tr, 0.4, tz), rng=30)
            g.audio.play("door_creak", vol=0.3, pitch=0.55, pos=(tx + tr, 0.4, tz), rng=30)
        self.last_tr = said
        if tr >= L2_TROUGH_OUT - 0.01 and not self.trough_out:
            self.trough_out = True
            c.y1 = 1.35
            g.audio.play("metal_clang", vol=0.8, pitch=0.6, pos=(tx + tr, 0.4, tz), rng=40)

    def _show_pen3(self, dt, gs):
        """Level 3's pen: a cow going over the fence on the other's back (her own copy moves her, in an arc over the
        rails), and the drop bar lifted off the pasture gate, which then swings open."""
        g = self.g
        w = g.world
        p = g.player
        me = self.my_id()
        n, who = (gs.get("bo3") or [0, -1])[:2]
        if n != self.last_boost:
            if n > self.last_boost and who == me:
                self.boost_anim = [(p.x, p.y, p.z), 0.0]
                g.audio.play("boing", vol=0.6)
                g.audio.play("moo_cowleen_short_0", vol=0.5)
            self.last_boost = n
        if self.boost_anim is not None:
            (x0, y0, z0), t = self.boost_anim
            t = min(1.0, t + dt / 0.9)
            self.boost_anim[1] = t
            x1, z1 = L3_BOOST_OUT
            # up onto her back, over the top rail, down the far side
            x = x0 + (x1 - x0) * t
            z = z0 + (z1 - z0) * t
            y = 1.75 * math.sin(math.pi * t) + 0.35 * math.sin(math.pi * min(1.0, t * 2.0))
            p.teleport(x, y, z, 90.0)
            g.player.frozen = t < 1.0
            if t >= 1.0:
                self.boost_anim = None
                g.player.frozen = False
        br = bool(gs.get("br"))
        if br != bool(self.bar_seen):
            self.bar_seen = int(br)
            if br:
                g.audio.play("wood_crack", vol=0.5, pitch=1.4, pos=(-17.6, 1.0, -35.0), rng=40)
                g.audio.play("door_creak", vol=0.8, pos=(-18.0, 1.2, -35.0), rng=40)
                w.doors["pasture_gate"].set_open(True)
            else:
                w.doors["pasture_gate"].set_open(False)
                self.bar_t = 0.0
        b = self.drop_bar
        if br:
            # lifted up out of the brackets, then tipped off to lie in the grass by the gatepost
            self.bar_t = min(1.0, self.bar_t + dt / 0.8)
            t = self.bar_t
            b.position = (-17.62 + 0.9 * t, 1.0 + 0.5 * math.sin(math.pi * t) - 0.92 * t * t, -35.0 + 0.2 * t)
            b.rotation = (0, 10 * t, 90 * t * t)
        else:
            b.position = (-17.62, 1.0, -35.0)
            b.rotation = (0, 0, 0)

    # ---------------------------------------------------------------- the herd, in the background
    def _way_up(self, start):
        """Up into the loft off another cow's back: [(seconds, x, y, z, yaw, how much of a jump it is)], from where she is."""
        bx, bz = L2_BRACE
        for pid, r in self.remotes.items():         # (wherever the one she's climbing on really is)
            if pid != self.my_id() and math.hypot(r.x - bx, r.z - bz) < 2.0 and math.hypot(r.x - start[0], r.z - start[2]) > 0.4:
                bx, bz = r.x, r.z
        x, y, z = L2_LIFT_TO
        yaw = start[3] + ang_diff(0.0, start[3])    # (round to face the loft the short way)
        return [(0.0, *start[:3], start[3], 0.0), (0.5, bx, 1.42, bz, yaw, 0.55), (0.35, bx, 1.5, bz, yaw, -0.12),
                (0.75, x, y, z - 1.0, yaw, 0.95)]

    def _climbing(self, dt):
        """Anyone on her way up: a jump onto the other one's back, a moment to get her feet, and a scramble over the edge (she
        used to just turn up in the loft)."""
        g = self.g
        for pid in list(self.climbs):
            way, t, said = self.climbs[pid]
            was = t
            t += dt
            self.climbs[pid][1] = t
            a = 0.0
            for (_, x0, y0, z0, w0, _j), (secs, x1, y1, z1, w1, jump) in zip(way, way[1:]):
                if was <= a < t and jump > 0:
                    g.audio.play("boing", vol=0.5, pitch=1.0 if a == 0.0 else 0.85)
                if t < a + secs:
                    k = (t - a) / secs
                    e = k * k * (3 - 2 * k)
                    at = (x0 + (x1 - x0) * e, y0 + (y1 - y0) * e + jump * 4 * k * (1 - k), z0 + (z1 - z0) * e)
                    yaw = w0 + (w1 - w0) * e
                    break
                a += secs
            else:
                at, yaw = way[-1][1:4], way[-1][4]
                del self.climbs[pid]
                g.audio.play("thump", vol=0.5)
                g.ui.toast(said)
            if pid == self.my_id():
                pitch = g.player.pitch
                g.player.teleport(*at, yaw)
                g.player.pitch = pitch
            elif self.solo:
                self.core.other.update({"x": at[0], "y": at[1], "z": at[2], "yaw": yaw % 360})
        # (you can swap cows with one of them halfway up: it's whoever you are now that's held still, or isn't)
        up = self.my_id() in self.climbs
        if up or self.climb_held:
            g.player.frozen = self.climb_held = up

    def _herd_place(self, lv):
        """The story's herd, back as scenery: grazing in the pasture by day and lying in their stalls at night. They stand where no
        plan of yours needs the ground (clear of the plates, doors, gates, the trough and the ways between them),
        Chuck and the cameras only ever look for the players' cows, and they don't hide you (they don't block his
        view). Same spots on every machine, so nobody needs telling where they are."""
        g = self.g
        key = LEVELS[lv]["key"]
        spots = []
        own = self._own(lv)
        if key in ("cutters", "loft") or (own is not None and own.HERD == "graze"):
            rnd = random.Random(4700 + lv)
            x0, x1, z0, z1 = PASTURE
            keep = [(f[0], f[1], 6.0) for f in (CS_BAR, CS_BOLT, L1_RESPAWN[:2], LEVELS[lv]["friend"][:2],
                                                LEVELS[lv]["spawn"][:2])]
            keep += [(x, z, 7.0) for x, z in L1_LATCHES] + [(-18.0, -35.0, 9.0), (L2_PUSH[0], L2_PUSH[1], 9.0)]
            keep += [(x, z, 3.0) for x, z in COOP_CLOVERS.get(key, [])] + [SHOP_SPOT[key][:2] + (4.0,)]
            keep += [(c.x, c.z, 4.0) for c in self.crew.values()]
            lanes = [((-52.0, -13.0), L1_RESPAWN[:2]), ((-52.0, -13.0), (-21.5, -35.0)),
                     (LEVELS[1]["spawn"][:2], L2_PUSH)]
            lanes += [(LEVELS[lv]["spawn"][:2], LEVELS[lv]["friend"][:2])]     # (you start out looking at him)
            if own is not None:
                lanes += [(LEVELS[lv]["spawn"][:2], (-21.5, -35.0))]
            tries = 0
            while len(spots) < HERD_DAY and tries < 600:
                tries += 1
                x, z = rnd.uniform(x0 + 3, x1 - 4), rnd.uniform(z0 + 3, z1 - 4)
                if in_pond(x, z, 2.5) or (COWSHED[0] - 3 < x < COWSHED[1] + 3 and z > COWSHED[2] - 4):
                    continue
                if any(math.hypot(x - kx, z - kz) < r for kx, kz, r in keep):
                    continue
                if any(_seg_dist(x, z, a, b) < 5.0 for a, b in lanes):
                    continue
                if any(math.hypot(x - sx, z - sz) < 3.2 for sx, sz, _, _ in spots):
                    continue
                if g.phys.blocked_at(x, z, 1.3):
                    continue
                spots.append((x, z, rnd.uniform(0, 360), rnd.random() < 0.2))
        elif own is not None and own.HERD == "whole":
            spots = own.herd_spots()
        elif key == "dark" or (own is not None and own.HERD == "stalls"):
            spots = [(x, z, yaw, z > 0) for x, z, yaw in HERD_STALLS]
        self.herd_on = []
        for i, h in enumerate(g.herd):
            on = i < len(spots)
            h.model.enabled = on
            h.col.enabled = on
            h.col.sight = False             # scenery: they never hide a player's cow from Chuck
            h.ia.enabled = False
            h.path = []
            h.state = "graze"
            h.free = True                   # no wandering off onto a plate or into a doorway
            if on:
                h.x, h.z, h.yaw, lie = spots[i]
                h.lie = lie
                h.model.lying_target = h.model.lying = 1.0 if lie else 0.0
                h.timer = 999.0
                h._apply()
                self.herd_on.append(h)

    def _herd_update(self, dt):
        from ursina import camera
        own = self._own()
        if own is not None and own.HERD == "whole":
            own.herd_draw(dt)               # (they're not scenery there)
            return
        cam = camera.world_position
        for h in self.herd_on:
            h.update(dt, cam.x, cam.z)

    # ---------------------------------------------------------------- Moocrates
    def _place_friend(self, lv):
        f = self.friend
        if f is None:
            return
        x, z, yaw = LEVELS[lv]["friend"]
        f.set_visible(True)
        f.ia.enabled = False            # no story dialogue here; E near him repeats his line (see input)
        f.look = "player"
        f.graze = False
        f.teleport((x, 0.0, z), yaw)

    def _crew_place(self, lv):
        """The other philosophers for this level, each at her spot; the rest out of sight."""
        g = self.g
        self._crew_clear()
        for k, t in COOP_TALK.get(LEVELS[lv]["key"], {}).items():
            c = g.cows.get(k)
            if c is None:
                continue
            x, z, yaw = t["at"] or [g.story.FRIEND_SPOTS[k][i] for i in (0, 2, 3)]
            c.set_visible(True)
            c.ia.enabled = False            # no story dialogue here; E near her is co-op's (see input)
            c.col.sight = False             # like the herd: she never hides a player's cow from Chuck
            c.look = "player"
            c.graze = LEVELS[lv]["sky"] != "night" and k in ("moomaw", "sirloin")
            c.teleport((x, 0.0, z), yaw)
            self.crew[k] = c
            if k == LAMP_COW and LEVELS[lv]["sky"] == "night":
                r = math.radians(yaw)
                g.env.set_lamp("coop_lantern", (x + math.sin(r) * 1.3, 1.1, z + math.cos(r) * 1.3), 6.0,
                               (1.0, 0.78, 0.42), 1.0)

    def _crew_clear(self):
        for c in self.crew.values():
            c.set_visible(False)
            c.col.sight = True
        self.crew = {}
        self.g.env.set_lamp("coop_lantern", None)

    def _crew_line(self, k):
        """What she has left to say to the cow you're in: (what to remember it by, the lines), or None."""
        key = LEVELS[self.level]["key"]
        t = COOP_TALK[key][k]
        half = t.get("half")
        side = (self.my_id() or 0) % 2 if half else 0
        if (key, k, side) not in self.told:
            return (key, k, side), half[side] if half else t["say"]
        if (key, k, "more") not in self.told:
            return (key, k, "more"), t["more"]
        return None

    def _near_crew(self):
        """The philosopher you're standing with, if she's anything left to say."""
        p = self.g.player
        near = [(math.hypot(c.x - p.x, c.z - p.z), k) for k, c in self.crew.items() if c.visible]
        d, k = min(near, default=(99.0, None))
        return k if d < TALK_R and abs(p.y) < 1.2 and self._crew_line(k) is not None else None

    def _crew_talk(self, k):
        what, lines = self._crew_line(k)
        self.told.add(what)
        self._cow_says(self.crew[k], lines)

    def _ask_moocrates(self, gs):
        """E beside him: the step you're on, as H gives it. Ask again while he's just told you that, and he has a
        question of his own, once a level. After that it's the step again."""
        key = LEVELS[self.level]["key"]
        step = (key, gs.get("sg", 0), bool(gs.get("g1")))
        if step == getattr(self, "hint_told", None) and (key, FRIEND) not in self.told:
            self.told.add((key, FRIEND))
            self._cow_says(self.friend, LEVELS[self.level]["ask"])
            return
        self.hint_told = step
        self._friend_says(self._hint_lines(gs))
        self.rings_t = RINGS_SECS
        self.hint_sg = gs.get("sg", 0)

    def _nose_in(self, r, dt):
        """A cow's nose reaches further than the room she takes up, so one standing up against a wall, or a shut door, had
        hers out through it (from inside the tool shed: a cow's head, mounted on the door). She's drawn back from it by as
        much as would have gone through, or as far as there's room for behind her."""
        s, c = math.sin(math.radians(r.yaw)), math.cos(math.radians(r.yaw))
        y, wall = r.y + 1.1, self.g.phys.raycast
        t = wall((r.x, y, r.z), (r.x + s * NOSE, y, r.z + c * NOSE), walls=True)
        back = 0.0 if t is None else NOSE * (1.0 - t)
        if back > 0.0:
            far = RUMP + back
            t = wall((r.x, y, r.z), (r.x - s * far, y, r.z - c * far), walls=True)
            if t is not None:
                back = max(0.0, far * t - RUMP)
        r.back += (back - r.back) * min(1.0, dt * 12)
        r.model.setPos(r.x - s * r.back, r.y, r.z - c * r.back)

    def _in_the_swing(self, door, side):
        """Whether any cow's standing where this door swings: side 1 is the way it opens by itself, -1 the other. (For a
        door in an east or west wall: the tool shed's.)"""
        hx, hz = door.hinge
        cows = [(r.x, r.z, r.yaw) for r in self.remotes.values()] + [(self.g.player.x, self.g.player.z, self.g.player.yaw)]
        for x, z, yaw in cows:
            s, c = math.sin(math.radians(yaw)), math.cos(math.radians(yaw))
            for d in (-RUMP, -0.4, 0.4, 1.1, NOSE):
                px, pz = x + s * d - hx, z + c * d - hz
                if px * side > -0.25 and pz * door.sign > -0.5 and math.hypot(px, pz) < door.length + 0.25:
                    return True
        return False

    def _swing_clear(self, door, want):
        """Open or shut a door the level works, but never through a cow: it opens inwards if there's one waiting outside, and
        it doesn't shut on one. True if it's just gone."""
        if want == door.is_open:
            return False
        if want:
            door.set_open(True, direction=-1 if self._in_the_swing(door, 1) and not self._in_the_swing(door, -1) else 1)
        elif self._in_the_swing(door, 1 if door.target > 0 else -1):
            return False
        else:
            door.set_open(False)
        return True

    def _near_friend(self):
        f = self.friend
        p = self.g.player
        return f is not None and f.visible and math.hypot(f.x - p.x, f.z - p.z) < TALK_R

    def _jingles(self, dt):
        """Everyone: a running cow's bell, heard once she's run long enough for Chuck to hear it too (the host's
        run meter). The first time yours goes, a line says why."""
        g = self.g
        p = g.player
        cows = {"me": (p.galloping and p.speed > 5, (p.x, 0.9, p.z))}
        for pid, st in self.core.peers().items():
            if "x" in st:
                cows[pid] = (st.get("gallop") and st.get("spd", 0) > 5, (st["x"], 0.9, st["z"]))
        for k, (running, pos) in cows.items():
            t = self.ring_snd.get(k, (0.0, 0.0))
            run = t[0] + dt if running else max(0.0, t[0] - dt * 2.0)
            nxt = t[1] - dt
            if run >= RUN_RING and nxt <= 0:
                nxt = 0.32
                g.audio.play(f"cowbell_{random.randrange(4)}", vol=0.55 if k == "me" else 0.5,
                             pos=None if k == "me" else pos, rng=40, pitch=random.uniform(0.95, 1.05))
                if k == "me" and not getattr(self, "told_bell", False):
                    self.told_bell = True
                    g.ui.toast("Your bell's ringing: keep running and Chuck will hear it.")
            self.ring_snd[k] = (run, nxt)

    def _music(self, lv, su, gs):
        """The level's own tune (story mode's tracks, by time of day), and the stealth tune while Chuck is making
        you out or chasing anyone. Talk ducks it as it does in the story (the voice group's talk duck)."""
        if self.ending or not 0 <= lv < len(LEVELS):
            return
        ch = gs.get("ch", [])
        chase = len(ch) > 7 and ch[7] not in (None, -1)
        want = "music_stealth" if (chase or su > 0.3) else LEVEL_MUSIC.get(LEVELS[lv]["key"], "music_farm")
        if want != self.g.audio.music_name:
            self.g.audio.music_play(want, 0.8 if want == "music_stealth" else 0.6, fade=2.5)

    def _friend_says(self, text, far=False):
        """Moocrates talks in short boxes at the bottom of the screen, one after the other: each goes by itself
        after long enough to read it, or straight away with Enter or a click. Then nothing's left on screen.
        far: he's mooing it from across the farm (a hint asked for with H), not standing next to you."""
        if self.friend is not None:
            self._cow_says(self.friend, text, far)

    def _cow_says(self, f, text, far=False):
        g = self.g
        f.bubble("MOO.", life=2.5)
        if far:
            # as loud as if he were beside you, but from the side he's on (it was half that, and lost among the herd's own)
            p = g.player
            d = max(1.0, math.hypot(f.x - p.x, f.z - p.z))
            g.audio.play(f"moo_{f.voice}_long_{random.randrange(2)}", vol=1.0, group="voice", rng=40,
                         pos=(p.x + (f.x - p.x) / d * 3.0, p.y + 1.5, p.z + (f.z - p.z) / d * 3.0))
        else:
            g.audio.play(f"moo_{f.voice}_medium_{random.randrange(2)}", vol=0.8, pos=(f.x, 1.5, f.z), rng=60,
                         group="voice")
        who = f"{f.name}, from across the farm" if far else f.name
        self.say_q = [f"You: {t[1]}" if isinstance(t, tuple) else f"{who}: {t}"
                      for t in ([text] if isinstance(text, str) else list(text))]
        self._next_box()

    def _way_out(self):
        """The middle of this level's way out, and which way is away from the farm: (x, z, dx, dz)."""
        own = self._own()
        if own is not None:
            return own.way_out()
        if self.level == 1:
            return L2_OUT_X, L2_STAIR[1], 1.0, 0.0
        return (0.0, L3_OUT_Z, 0.0, 1.0) if self.level == 2 else (L1_CUT[0], L1_OUT_Z, 0.0, -1.0)

    def _shoulder(self, dt, gs):
        """Cows don't walk through each other: the one walking is eased off the one she's walked into. It's never a
        wall, though. Keep walking and you squeeze past, so nobody can shut the others in by standing in a doorway;
        and a cow who's standing still isn't moved off the latch she's leaning on."""
        g, p = self.g, self.g.player
        own, me = self._own(), self.my_id()
        self.walked_t = 0.6 if p.speed > 0.3 else max(0.0, self.walked_t - dt)
        if gs.get("ph") != "play" or p.frozen or p.stay_put or self.walked_t <= 0 or (own is not None and own.busy(me, gs)):
            return
        for pid, r in self.remotes.items():
            dx, dz = p.x - r.x, p.z - r.z
            d = math.hypot(dx, dz)
            if d >= COW_ROOM or abs(p.y - r.y) > 1.0 or not r.model.enabled or (own is not None and own.busy(pid, gs)):
                self.touching.discard(pid)
                continue
            if pid not in self.touching:
                self.touching.add(pid)
                if p.speed > 2.5:
                    g.audio.play("thump", vol=0.3, pitch=1.5)
            if d < 0.05:                    # right inside her: off to one side
                a = math.radians(p.yaw)
                dx, dz, d = math.cos(a), -math.sin(a), 1.0
            step = COW_SHOVE * dt * min(1.0, (COW_ROOM - d) / 0.35 + 0.1)
            p.x, p.z = g.phys.move(p.x, p.z, dx / d * step, dz / d * step, PLAYER_R, p.y, 1.5, ignore=p.col, climb=STEP_UP)
            p.col.x, p.col.z = p.x, p.z
            p._apply()

    @staticmethod
    def _past_exit(lv, x, z):
        """A cow well past the level's way out (a couple of metres beyond where the host counts her out, so she
        isn't stopped in the gap the others need)."""
        if lv == 0:
            return z < L1_OUT_Z - 2.5
        if lv == 1:
            return x > L2_OUT_X + 2.0
        if lv == 2:
            return z > L3_OUT_Z + 2.5
        return False

    def _friend_far(self):
        f = self.friend
        p = self.g.player
        return f is None or not f.visible or math.hypot(f.x - p.x, f.z - p.z) > 12.0

    def _hint_lines(self, gs):
        """What Moocrates says about the step you're on (a step you're back on, like the gate he shut, has its own)."""
        L = LEVELS[self.level]
        sg = gs.get("sg", 0)
        if self._own() is not None and self._own().hint_lines(gs):
            return self._own().hint_lines(gs)
        if self.level == 0 and sg == 1 and gs.get("g1"):
            return L["again"][1]
        hints = L["hints"]
        return hints[min(sg, len(hints) - 1)]

    def _spots(self, gs):
        """The current step's spots, for H's rings: (x, y, z, r, label), one ring per cow where the step takes two.
        Only this step's: nothing for one that's done or still to come."""
        lv, sg = self.level, gs.get("sg", 0)
        if self._own() is not None:
            return self._own().spots(gs)
        out = []
        if lv == 0:
            if sg == 0:
                out = [(CS_BAR[0], 0, CS_BAR[1], 1.1, "Lift the bar"), (CS_BOLT[0], 0, CS_BOLT[1], 1.1, "Slide the bolt")]
            elif sg == 1 and gs.get("g1"):
                out = [(GATE_LIFT[0][0], 0, GATE_LIFT[0][1], 1.2, "Lean on the gate")]
            elif sg == 1:
                out = [(x, 0, z, 1.5, "Gate hook") for x, z in L1_LATCHES]
            elif sg == 2:
                ca = gs.get("ca", list(L1_CUTTERS))
                hung = math.hypot(ca[0] - L1_CUTTERS[0], ca[1] - L1_CUTTERS[1]) < 0.01      # (or where a cow dropped them)
                out = [(L1_SHED_PLATE[0], 0, L1_SHED_PLATE[1], 1.1, "Hold the door"),
                       (*L1_SHED_WAY_IN, 0.9, "In here for the cutters") if hung else (ca[0], 0, ca[1], 0.9, "E: take the cutters")]
            elif sg == 3:
                out = [(L1_CUT[0], 0, L1_CUT[1], 1.4, "Cut here"),
                       (L1_BREAKER[0], 0, L1_BREAKER[1] + 1.4, 1.1, "Stand on the breaker button")]
            else:
                out = [(L1_CUT[0], 0, L1_CUT[1], 1.4, "Out through the hole")]
        elif lv == 1:
            if sg == 0:
                out = [(L2_PUSH[0], 0, L2_PUSH[1] - 0.85, 0.8, "Shove the trough"), (L2_PUSH[0], 0, L2_PUSH[1] + 0.85, 0.8, "Shove the trough")]
            elif sg == 1:
                out = [(L2_BRACE[0], 0, L2_BRACE[1], 1.0, "Brace"), (L2_BRACE[0] + 1.5, 0, L2_BRACE[1], 0.8, "Walk into her")]
            elif sg == 2:
                bl, bp = gs.get("bl") or [], gs.get("bp") or []
                for lx in L2_LANES:
                    row = [bp[i] for i, c in enumerate(bl) if c == -1 and i < len(bp) and abs(bp[i][0] - lx) < 0.3]
                    if row:
                        back = max(b[1] for b in row)
                        out.append((lx, LOFT_Y, back + BALE_HZ + 0.8, 0.8, "Push from here"))
                        out.append((lx - 1.2, 0, L2_LAND_Z, 0.8, "Catch it here"))
            elif sg == 3:
                bl, bp = gs.get("bl") or [], gs.get("bp") or []
                out = [(bp[i][0], bp[i][2] if bp[i][2] < 0.5 else 0, bp[i][1], 1.0, "E: pick it up")
                       for i, c in enumerate(bl) if c == -2 and i < len(bp) and bp[i][2] < 0.5]
                out.append((L2_STAIR[0], 0, L2_STAIR[1], 1.4, "Broken fence"))
            else:
                out = [(L2_STAIR[0], 0, L2_STAIR[1], 1.4, "Up and over")]
        elif lv == 2:
            if sg == 0:
                out = [(L3_BOOST[0], 0, L3_BOOST[1], 1.0, "Brace here"),
                       (L3_BOOST[0] - 1.4, 0, L3_BOOST[1], 0.9, "Walk into her")]
            elif sg == 1:
                out = [(L3_BAR[0], 0, L3_BAR[1], 1.0, "E: lift the bar")]
            elif sg == 2:
                pk = gs.get("pk") or [L3_PLANK[0], L3_PLANK[1], 90.0, 0]
                r = math.radians(pk[2])
                for s in ((-1, 1) if len(pk) < 4 or pk[3] == 0 else ()):     # (not once it's up and moving)
                    out.append((pk[0] + math.sin(r) * 1.9 * s, 0, pk[1] + math.cos(r) * 1.9 * s, 0.8, "Lift an end"))
                out.append((L3_GRID[0], 0, L3_GRID[1], 1.5, "Lay it here"))
            elif sg == 3:
                out = [(L3_FUSE[0], 0, L3_FUSE[1], 1.0, "Hold the fuse box")]
            elif sg == 4:
                out = [(L3_LEVER[0] - 1.6, 0, L3_LEVER[1], 1.3, "Hold the lever"), (0.0, 0, GATE_Z - 2.5, 1.5, "Then through here")]
            else:
                out = [(0.0, 0, GATE_Z - 2.5, 1.5, "Out through the gate")]
        return out

    def _goals(self, gs, sp):
        """Where the step you're on wants you, (x, y, z, name) each, for the marker (Game._where_next): its spots, but not one
        that somebody else is standing on already, if there's another."""
        if self.level == 1 and gs.get("sg") == 3 and any(c == self.my_id() for c in gs.get("bl") or []):
            return [(L2_STAIR[0], 0.0, L2_STAIR[1], "Broken fence")]
        free = [s for s in sp if not any(math.hypot(r.x - s[0], r.z - s[2]) < s[3] + 0.4 for r in self.remotes.values())]
        name = lambda s: s[4][3:4].upper() + s[4][4:] if s[4].startswith("E: ") else s[4]       # noqa: E731
        return [(s[0], s[1], s[2], name(s)) for s in free or sp]

    def _show_spots(self, dt, gs, quiet):
        """H's rings for the step you're on (they fade after a while; the one you're standing in is brighter), and
        no ring at all unless H was pressed. Then the marker over where the step happens (always: no arrows at the
        screen's edge, which Ethan found confusing)."""
        from ursina import Mesh, camera
        from ursina.shaders import unlit_shader
        g = self.g
        p = g.player
        play = gs.get("ph") == "play" and not self.ending
        sp = self._spots(gs) if play and 0 <= self.level < len(LEVELS) else []
        sig = tuple((round(s[0], 1), round(s[1], 1), round(s[2], 1), s[3], s[4]) for s in sp)
        if sig != getattr(self, "spot_sig", None):
            self.spot_sig = sig
            for e in getattr(self, "spot_ents", []):
                destroy(e)
            self.spot_ents = []
            for x, y, z, r, lab in sp:
                e = make_plate(x, z, r, lab)
                e.y = y + 0.06
                self.spot_ents.append(e)
        if gs.get("sg", 0) != getattr(self, "hint_sg", None) and self.rings_t > 0:
            # on to the next step: the hint was for the one just done. Its rings go and his line's done with; the
            # next step's rings wait for the next H (or a word with Moocrates), so one hint is one step, not the level
            self.hint_sg = gs.get("sg", 0)
            self.rings_t = 0.0
            if getattr(self, "say_q", None) is not None:
                self.say_q = []
        self.rings_t = max(0.0, self.rings_t - dt)
        show = min(1.0, self.rings_t / RINGS_FADE)
        for e in self.spot_ents:
            on = math.hypot(e.x - p.x, e.z - p.z) < e.r + 0.6 and abs(p.y - e.y) < 1.2
            a = show * (1.0 if on else 0.65 + 0.17 * math.sin(self.t * 3.0 + e.x))
            e.ring.enabled = a > 0.01 and not quiet
            e.ring.color = color.rgba(*PLATE_TINT, a)
            if e.label is not None:
                e.label.enabled = show > 0.05 and not quiet and 3.2 < math.hypot(e.x - p.x, e.z - p.z) < 14.0
        for pl in self.plates:      # the plates' own rings: H's rings stand in for them now
            if getattr(pl, "ring", None) is not None:
                pl.ring.enabled = False
            if getattr(pl, "label", None) is not None:
                pl.label.enabled = False
        # where to go next: the marker the story has, over the step's spots
        # (H's rings have words of their own over them, close to: not the same thing said twice)
        near = self.rings_t > 0 and any(math.hypot(s[0] - p.x, s[2] - p.z) < 14.0 for s in sp)
        g._where_next([] if quiet or near else self._goals(gs, sp), self.share.pips())

    def _next_box(self):
        g = self.g
        if not self.say_q:
            if g.ui.popup_t > 0:
                g.ui.popup_t = 0.01         # gone next frame
            self.box_t = 0.0
            return
        t = self.say_q.pop(0)
        g.ui.popup_sub(t, dur=max(3.5, 1.4 + len(t) * 0.05))
        self.box_t = g.ui.popup_t

    def _boxes_update(self, dt):
        """Next box once this one's had its time."""
        if getattr(self, "box_t", 0.0) > 0:
            self.box_t -= dt
            if self.box_t <= 0 and self.say_q:
                self._next_box()

    def _spawn(self, lv, pid):
        sx, sz, yaw = LEVELS[lv]["spawn"]
        if lv == 0 and getattr(self, "cshed_open", False):
            sx, sz, yaw = L1_RESPAWN       # caught once you're out: back to the corner of the pasture, not the shed
            face = _BY_OAK
        else:
            face = LEVELS[lv].get("face", _BY_OAK)
        k = (pid % 4) - 1.5
        r = math.radians(yaw + 90)          # (side by side, across yaw; and each of them looking at the same thing)
        x, z = sx + math.sin(r) * k * 2.2, sz + math.cos(r) * k * 2.2
        return (x, 0.0, z, math.degrees(math.atan2(face[0] - x, face[1] - z)) % 360.0)

    # ---------------------------------------------------------------- Epicowrus' shop, bought things, clovers
    # Everything here is this copy of the game's own business (its own save, its own mouth), except which cow got
    # which clover: the host decides that (_clovers_host) and sends it in the game block as "cv".
    def _shop_start(self):
        """Co-op starting: anything used in an unfinished level comes back, the bought things that work in co-op go
        in your mouth, and the Rock Pouch (yours for good) counts here too."""
        g = self.g
        g.moodals.refund_attempt()
        self.att_open = False           # bought things used since the level started can still come back
        self.stk_lv, self.stk_rs = None, None
        self.coffee_lv = None
        self.cl_taken = {}              # host: level -> {clover: cow that got it}, for the whole co-op game
        self.cl_seen, self.cl_seen_lv = set(), None
        self.cl_got = 0                 # clovers this copy's cow has picked up this co-op game
        self.shop_cow = g.cows.get(SHOP_COW)
        g.flags.pop("coffee", None)
        if "rock_pouch" in g.moodals.owned():
            g.flags["rock_pouch"] = True
        for k, n in g.moodals.stock().items():
            if k in COOP_BOUGHT:
                self._give_bought(k, n)

    def _give_bought(self, k, n):
        """Bought things are your own cow's: online that's the cow you play (your own save), and practising alone
        with both cows it's cow 1, whichever cow you're in when you buy or a restart hands them back.
        Returns whether they went in the mouth of the cow you're in now."""
        g = self.g
        if self.solo and self.active != 0:
            cur = g.inv.to_dict()
            g.inv.from_dict(self.solo_inv[0])
            g.inv.add(k, n, silent=True, bought=True)
            self.solo_inv[0] = g.inv.to_dict()
            g.inv.from_dict(cur)
            return False
        g.inv.add(k, n, silent=True, bought=True)
        return True

    def _shop_leave(self):
        g = self.g
        if getattr(self, "att_open", False):
            g.moodals.refund_attempt()  # left before the level was done: as good as restarting it
            self.att_open = False
        g.flags.pop("coffee", None)
        if g.ui.modal == "shop":
            g.ui.close_modal()
        if getattr(self, "shop_cow", None) is not None:
            self.shop_cow.set_visible(False)

    def _shop_place(self, lv):
        c = getattr(self, "shop_cow", None)
        spot = SHOP_SPOT.get(LEVELS[lv]["key"])
        if c is None or spot is None:
            return
        x, z, yaw = spot
        c.set_visible(True)
        c.ia.enabled = False            # no story dialogue here: E near him opens his shelf (see input)
        c.look = "player"
        c.graze = False
        c.teleport((x, 0.0, z), yaw)

    def _near_shop(self):
        """Close enough to Epicowrus to shop (and closer to him than to Moocrates, who stands near)."""
        c = getattr(self, "shop_cow", None)
        p = self.g.player
        if c is None or not c.visible or self.ending or not 0 <= self.level < len(LEVELS):
            return False
        d = math.hypot(c.x - p.x, c.z - p.z)
        if d >= 3.0:
            return False
        f = self.friend
        return not (f is not None and f.visible and math.hypot(f.x - p.x, f.z - p.z) < d)

    def _shop_owned(self, k):
        g = self.g
        if k == "coffee":
            return bool(g.flags.get("coffee"))
        if k == "rock_pouch":
            return "rock_pouch" in g.moodals.owned()
        return False

    def _open_shop(self):
        """Epicowrus' shelf, single player's shop screen: what he sells that does something in co-op. Bought with
        this player's own clovers, into this player's own stock (shared with single player)."""
        from .story import SHOP, shop_entries
        g = self.g
        c = self.shop_cow
        # the story's shelf, less what only works there; coffee lasts a co-op level rather than a day
        shelf = [(k, lab, price, COOP_SHOP_DESC.get(k, desc)) for k, lab, price, desc in SHOP if k in COOP_SHOP]
        g.audio.play(f"moo_{c.voice}_medium_{random.randrange(2)}", vol=0.7, pos=(c.x, 1.5, c.z), rng=40,
                     group="voice")

        def buy(key):
            k = "rock_pouch" if key == "rock" else key
            price = next(p for kk, _, p, _ in shelf if kk == k)
            if self._shop_owned(k):
                return
            if g.clovers() < price:
                g.audio.play("blip_lo", vol=0.5)
                g.ui.shop_say(f"That's {price} Golden Clovers and you have {g.clovers()}. Find them on the farm, or earn Moo-dals.")
                return
            if k in COOP_BOUGHT:
                n = g.moodals.buy_item(price, k)
                if not n:
                    return
                if self._give_bought(k, n):
                    g.inv.select_key(k)
                    g.ui.toast(ITEM_TIPS.get(k, ITEMS[k][0]), ITEMS[k][2])
                else:
                    g.ui.toast(f"{ITEMS[k][0]}: cow 1 has it. She carries whatever you buy.",
                               ITEMS[k][2])
            elif not g.moodals.spend(price, k, keep=k == "rock_pouch"):
                return
            elif k == "rock_pouch":
                g.flags["rock_pouch"] = True
                g.ui.toast("Rock Pouch: carry up to 6 rocks", "rock")
            elif k == "coffee":
                g.flags["coffee"] = True        # this level (and its restarts); gone at the next
                self.coffee_lv = self.level
                g.ui.toast("You drink the coffee. You can gallop for longer this level.", "coffee")
            g.audio.play("clover", vol=0.6)
            g.refresh_hotbar()
            reopen()

        def close():
            g.ui.close_modal()
            g.set_mouse(True)

        def reopen():
            g.ui.open_shop("THE GARDEN", shop_entries(shelf, g.moodals.stock(), self._shop_owned), g.clovers(),
                           buy, close)
        g.ui.set_prompt(None)       # (practising alone the game waits under the shop, prompt and all)
        reopen()

    def _shop_frame(self, dt, gs):
        """Every copy, every frame: Epicowrus, the bought things (restart: they come back; level cleared: used
        ones stay used), and the clovers the host says are gone."""
        g = self.g
        c = getattr(self, "shop_cow", None)
        if c is not None and c.visible:
            if self.ending:
                c.set_visible(False)        # the ending's dawn has only the herd walking off in it
                self._clovers_clear()
            else:
                c.update(dt)
        lv, rs, ph = gs.get("lv"), gs.get("rs", 0), gs.get("ph")
        if not isinstance(lv, int) or not 0 <= lv < len(LEVELS) or self.ending:
            if self.ending and getattr(self, "att_open", False):
                g.moodals.commit_attempt()
                self.att_open = False
            return
        if lv != self.stk_lv:
            if self.att_open:
                g.moodals.commit_attempt()  # on to another level: what was used there stays used
            self.stk_lv, self.stk_rs = lv, rs
            self.att_open = ph not in ("clear", "end")
            if self.coffee_lv is not None and self.coffee_lv != lv:
                g.flags.pop("coffee", None)
                self.coffee_lv = None
        elif rs != self.stk_rs:
            # the level's starting over (the host's Restart level, or the level put everyone back): bought things
            # used since it started come back, in the stock and in your mouth. (Being caught isn't a restart.)
            self.stk_rs = rs
            back = g.moodals.refund_attempt()
            for k, n in back.items():
                if k in COOP_BOUGHT:
                    self._give_bought(k, n)
            if back:
                g.refresh_hotbar()
            self.att_open = True
        if ph in ("clear", "end") and self.att_open:
            g.moodals.commit_attempt()      # level cleared: used is used
            self.att_open = False
        if ph == "play" and not g.moodals.data["counters"].get("coop_shop_told") and g.ui.card_alpha < 0.02:
            g.moodals.data["counters"]["coop_shop_told"] = 1    # once ever: where the shop is, and that clovers are about
            g.moodals.save()
            g.ui.toast("Epicowrus has a shop in his hay bales. It takes Golden Clovers: walk into one to pick "
                       "it up.", "clover")
        self._clovers_show(lv, gs)

    def _clover_spots(self, lv):
        return COOP_CLOVERS.get(LEVELS[lv]["key"], []) if 0 <= lv < len(LEVELS) else []

    def _clovers_build(self, lv):
        g = self.g
        self._clovers_clear()
        gone = {i for i, _ in self._clover_cv(self.gs if self.host else (self.core.game or {}))} \
            if self.cl_seen_lv == lv else set()
        for i, (x, z) in enumerate(self._clover_spots(lv)):
            if i in gone:
                continue
            gh, _ = g.phys.ground(x, z, 2.0)
            g.world.add_item(f"coopclover_{i}", "clover", (x, gh + 0.45, z), scale=2.2, bob=True, spin=True,
                             glow=0.6)

    def _clovers_clear(self):
        w = self.g.world
        for key in [k for k in w.items if k.startswith("coopclover_")]:
            w.remove_item(key)

    @staticmethod
    def _clover_cv(gs):
        out = []
        for e in gs.get("cv") or []:
            if isinstance(e, list) and len(e) == 2 and all(isinstance(v, int) and not isinstance(v, bool) for v in e):
                out.append((e[0], e[1]))
        return out

    def _clovers_host(self, peers):
        """Host: whoever walks into a clover first gets it (from where every cow is), once for the whole co-op
        game. Goes out as cv: [[clover, cow], ...] for this level."""
        lv = getattr(self, "gs_level", None)
        if lv is None or not 0 <= lv < len(LEVELS):
            return
        taken = self.cl_taken.setdefault(lv, {})
        if self.phase == "play":
            spots = self._clover_spots(lv)
            for pid, p in self._players(peers).items():
                for i, (x, z) in enumerate(spots):
                    if i not in taken and math.hypot(p["x"] - x, p["z"] - z) < CLOVER_R and p.get("y", 0.0) < 1.5:
                        taken[i] = pid
        self.gs["cv"] = [[i, pid] for i, pid in sorted(taken.items())]

    def _clovers_show(self, lv, gs):
        """Everyone: take away the clovers the host says are gone, and pay the ones our own cow got into our own
        save. Only ones taken since we've been watching this level count (a cow number can be someone else's
        from before we joined)."""
        g = self.g
        cv = self._clover_cv(gs)
        if self.cl_seen_lv != lv:
            self.cl_seen_lv = lv
            self.cl_seen = {i for i, _ in cv}
            for i in self.cl_seen:
                g.world.remove_item(f"coopclover_{i}")
            return
        me = self.my_id()
        for i, pid in cv:
            if i in self.cl_seen:
                continue
            self.cl_seen.add(i)
            g.world.remove_item(f"coopclover_{i}")
            if pid == me or (self.solo and pid in (0, 1)):
                g.moodals.add_found_clover(1)
                self.cl_got += 1
                g.audio.play("clover", vol=0.7)
                g.ui.toast("Found a Golden Clover", "clover")
                g.refresh_hotbar()

    # ---------------------------------------------------------------- the Esc menu
    def open_menu(self):
        """Single player's pause menu, co-op's way: the same layout and the same controls panel under it (with
        co-op's keys). Online the game carries on underneath (the others are still playing); practising alone, it
        waits for you. No Quit game (that's the title screen's) and no Moo-dals (they're on the title screen)."""
        from .game import control_rows
        g = self.g
        ui = g.ui
        L = LEVELS[self.level] if 0 <= self.level < len(LEVELS) else None
        sub = titled(self.level) if L else "Co-op"
        if not self.solo:
            sub += "\nCo-op doesn't pause."
        opts = [("Resume", self.close_menu),
                ("Settings", lambda: ui.open_settings(self._back_to_menu))]
        if self.host and 0 <= self.level < len(LEVELS) and not self.ending:
            opts.append(("Restart level", self._confirm_restart))      # the host restarts it for everyone
        opts.append(("Leave co-op", self.leave))
        rows = control_rows(COOP_CONTROLS + (SOLO_CONTROLS if self.solo else FRIEND_CONTROLS) +
                            (STEAM_CONTROLS if g.steam.can_invite() else []))
        if g.steam.can_invite():
            opts.insert(1, ("Invite friends", g.steam.open_invites))
        ui.open_menu("PAUSED" if self.solo else "MENU", opts, subtitle=sub, name="menu", controls=rows)
        ui._modal_state["back_cb"] = self.close_menu

    def _confirm_restart(self):
        g = self.g
        L = LEVELS[self.level]
        others = "" if self.solo else " for everyone"
        g.ui.close_modal()
        g.ui.open_menu("RESTART LEVEL?", [("Restart", self._restart_level), ("Cancel", self._back_to_menu)],
                       subtitle=f"{titled(self.level)}, from the start{others}", name="menu")
        g.ui._modal_state["back_cb"] = self._back_to_menu

    def _restart_level(self):
        """Back to the start of this level: cows, catches on it, its objectives, bales, gates, Chuck and the clock.
        On the host; the others rebuild it from the host's state like any retry."""
        self.close_menu()
        if not self.host:
            return
        self.caught = dict(getattr(self, "caught_at_level", {}) or {})
        self.retry_note = "Starting the level over."
        self._host_level(self.level, "intro")

    def _back_to_menu(self):
        self.g.ui.close_modal()
        self.open_menu()

    def close_menu(self):
        self.g.ui.close_modal()
        self.g.set_mouse(True)

    def plan(self):
        """What this level's about, start to finish (LEVELS)."""
        return LEVELS[self.level]["plan"] if 0 <= self.level < len(LEVELS) else ""

    def level_title(self):
        if not 0 <= self.level < len(LEVELS):
            return "Co-op"
        return titled(self.level).removeprefix("Level ")

    def times_caught(self):
        gs = (self.gs if self.host else self.core.game) or {}
        return (gs.get("cg") or {}).get(str(self.my_id()), 0)

    def map_markers(self):
        """The names on Tab's map: the places the plan talks about."""
        return list(LEVELS[self.level]["places"]) if 0 <= self.level < len(LEVELS) else []

    def on_the_map(self):
        """The other cows, for Tab's map: (name, x, z, yaw, colour)."""
        out = []
        for pid, r in self.remotes.items():
            name = "Other cow" if self.solo else (self.core.peers().get(pid) or {}).get("name") or f"Cow {pid}"
            out.append((name, r.x, r.z, r.yaw, color.rgba(*coopshare.COAT_COLORS[pid % len(coopshare.COAT_COLORS)], 1)))
        return out

    def carrying(self, pid):
        """Whether the level's given this cow something she could put down (wire cutters, a bale, a lantern)."""
        gs = (self.gs if self.host else self.core.game) or {}
        if pid is None or gs.get("ph") != "play":
            return False
        if self._own() is not None:
            return self._own().carries(pid, gs)
        return self.level == 0 and gs.get("cb", -1) == pid or self.level == 1 and any(c == pid for c in gs.get("bl") or [])

    def put_down_carried(self, pid, p, x, z):
        """Host: she's put it down there, for whoever wants it."""
        st = self.st
        if self.phase != "play":
            return
        if self._own(self.gs_level) is not None:
            self._own(self.gs_level).put_down(pid, x, z)
        elif self.gs_level == 0 and st["cut_by"] == pid:
            st["cut_by"], st["cut_at"] = -1, [x, z, 0.0]
        elif self.gs_level == 1 and pid in st["bales"]:
            self._bale_request(pid, p, x, z, p.get("yaw", 0.0), steps=False)

    def my_id(self):
        if self.solo:
            return self.active
        return 0 if self.host else self.core.my_id

    # ---------------------------------------------------------------- input and noise
    def input(self, key):
        g = self.g
        p = g.player
        if g.ui.modal is not None:
            g._modal_input(key)         # the Esc menu and Settings take their own keys (Esc backs out)
            return
        if self.opening.key(key):
            return
        if key == "escape":
            # not over a title card (the level's name, "Level cleared!") or the ending: those go by themselves
            if not self.ending and not self.quiet and g.ui.card_alpha < 0.02:
                self.open_menu()
            return
        if not g.controls_enabled():
            return
        if key == "enter" and getattr(self, "box_t", 0.0) > 0:
            self._next_box()            # skip on to Moocrates' next box (or clear the last one)
            return
        own = self._own()
        if own is not None and own.key(key, (self.gs if self.host else self.core.game) or {}):
            return
        if self.solo and key in ("x", "f", "n"):
            self._solo_key(key)
            return
        if key in ("tab", "j"):
            if 0 <= self.level < len(LEVELS):
                g.ui.open_journal(g)
        elif key == "i":
            g.steam.open_invites()
        elif key == "t":
            if not self.solo:
                self.share.point()
        elif key == "g":
            self.share.put_down()
        elif key == "m":
            p.moo()
        elif key == "left mouse down":
            # (with nothing there to butt, it's a click to get on with what Moocrates is saying)
            if not p.headbutt() and getattr(self, "box_t", 0.0) > 0:
                self._next_box()
        elif key == "space":
            p.hop()
        elif key == "c":
            p.crouch_toggle = not p.crouch_toggle
        elif key == "h":
            if 0 <= self.level < len(LEVELS):
                # Moocrates moos the step you're on across the farm, and that step's spots light up
                gs = (self.gs if self.host else self.core.game) or {}
                self._friend_says(self._hint_lines(gs), far=self._friend_far())
                self.rings_t = RINGS_SECS
                self.hint_sg = gs.get("sg", 0)
        elif key == "e":
            gs = (self.gs if self.host else self.core.game) or {}
            act = self._bale_action(gs)
            if act is not None and act[0] == "own":
                own.ask(act[1])
            elif act is not None and act[0] == "high":
                pass                        # (what's under the crosshair says why not)
            elif act is not None:
                self.bq_n += 1
                x, z, yaw = (act[1], act[2], act[3]) if act[0] == "down" else (p.x, p.z, p.yaw)
                self.bq = [self.bq_n, self.my_id(), round(x, 2), round(z, 2), round(yaw, 1)]
            elif self._near_shop():
                self._open_shop()
            elif self._near_friend() and 0 <= self.level < len(LEVELS):
                self._ask_moocrates(gs)
            elif self._near_crew():
                self._crew_talk(self._near_crew())
            elif self.target is not None:
                t = self.target
                if t.key.startswith("rockpile"):
                    g.take_rock()
                elif t.key.startswith("coopitem_"):
                    self._take_item(t.key)
                elif t.key.startswith("put_"):
                    self.share.take(t.key)
                else:
                    k = self._knockable(t.key[6:])
                    if k is not None:
                        self._knock(k)
        elif key in ("q", "r"):
            sel = g.inv.selected()
            if sel is None or sel not in THROWN:
                sel = "rock" if g.inv.has("rock") else next((k for k in g.inv.hotbar_keys() if k in THROWN), None)
            if sel is not None:
                if p.throw(sel) and g.inv.remove(sel):
                    p.projectiles[-1].bought = True     # a bought one's used up: it lands, but not to pick up
            else:
                g.ui.toast("Nothing to throw. Pick something up with E first.")
        elif len(key) == 1 and key in "1234567890":
            g.inv.press_slot("1234567890".index(key))
        elif key == "scroll up":
            g.inv.cycle(-1)
        elif key == "scroll down":
            g.inv.cycle(1)

    def headbutt(self, eye, fwd):
        """You've put your head down. (What it does to a gate or the herd's for the host to say, and another cow finds out
        for herself: they all go by hb.) True if there was something there."""
        g, p = self.g, self.g.player
        charge = p.galloping and p.speed > 5.5
        self.hb = [(self.hb[0] if self.hb else 0) + 1, round(p.x, 2), round(p.z, 2), round(p.yaw % 360.0, 1), int(charge)]
        at = self.hb[1:4]
        k = next((k for k in g.knockables if not k["down"] and coopherd.in_front(*at, k["x"], k["z"])), None)
        if k is not None:
            self._knock(k)
        for h in g.hens:
            if h.daze <= 0 and not h.led and coopherd.in_front(*at, h.x, h.z):
                h.bonk()
                self.on_noise((h.x, 0.0, h.z), HEN_REACH, "hen")
                k = k or h
        hit = k is not None or any(coopherd.in_front(*at, r.x, r.z) for r in self.remotes.values()) or \
            any(coopherd.in_front(*at, h.x, h.z) for h in self.herd_on if h.model.enabled)
        if self.solo:
            o = self.core.other
            if o and coopherd.in_front(*at, o["x"], o["z"]):
                a, v = math.radians(p.yaw), 9.0 if charge else 6.5
                self.solo_shove = [math.sin(a) * v, math.cos(a) * v]
        if self.host:
            hit = self._butted(self.my_id(), *self.hb[1:]) or hit
        return hit or g.phys.raycast(eye, tuple(e + f * 1.6 for e, f in zip(eye, fwd)), sight_only=False) is not None

    def _butted(self, pid, x, z, yaw, charge):
        """Host: that cow's butted whatever's in front of her."""
        own, ch = self._own(self.gs_level), self.chuck
        if self.phase != "play":
            return False
        rope = self.st.get("rope", -1)
        held = self._last_players.get(rope) if rope != pid else None        # (he's got a friend of hers: whoever's nearer)
        him = coopherd.in_front(x, z, yaw, ch.x, ch.z) and rope != pid and not (
            held is not None and coopherd.in_front(x, z, yaw, held["x"], held["z"]) and
            math.hypot(held["x"] - x, held["z"] - z) < math.hypot(ch.x - x, ch.z - z))
        if him and ch.knock_down(4.0 if charge else 2.8):
            self._chuck_line("butted", (ch.x, 0.0, ch.z))
            return True
        return own is not None and own.butted(pid, x, z, yaw, charge)

    def _butts(self, peers):
        """Everyone: the other cows' headbutts. Yours to feel, if you're what's in front of her."""
        p = self.g.player
        for pid, st in peers.items():
            hb, was = st.get("hb"), self.hb_seen.get(pid)
            self.hb_seen[pid] = hb[0] if hb else 0
            if not hb or was is None or hb[0] <= was:
                continue
            _, x, z, yaw, charge = hb
            if coopherd.in_front(x, z, yaw, p.x, p.z) and not p.frozen:
                a, v = math.radians(yaw), 9.0 if charge else 6.5
                p.vx, p.vz, p.shake = math.sin(a) * v, math.cos(a) * v, 0.5
                self.g.audio.play("headbutt", vol=0.8)
            if self.host and "x" in st and math.hypot(st["x"] - x, st["z"] - z) < 6.0:
                self._butted(pid, x, z, yaw, charge)

    def on_noise(self, pos, radius, source, item=None):
        if source == "moo":
            self.moo_n += 1
            if self.host:
                self.chuck.hear(pos, MOO_REACH, cow=True)
                self._cams_hear(pos)
        elif source == "steps":
            pass        # hooves: the run meter below decides when a running cow's bell gives her away
        elif source in NOISE_LINGER:
            if source == "thrown":
                radius = THROW_REACH.get(item, radius)
                source = ITEM_REACT.get(item, "thrown")
            if self.host:
                self._distract(pos, radius, source)
            else:
                # the host runs Chuck: tell it (the last few, each once, by number)
                self.nz_seq += 1
                self.nz_out = (self.nz_out + [[self.nz_seq, round(pos[0], 2), round(pos[2], 2), float(radius),
                                               source, self.t]])[-3:]

    def _distract(self, pos, radius, source):
        """A rock landing, a can going over, a smashed bottle, a hen squawking: Chuck goes to see, and stays as
        long as that takes (NOISE_LINGER); when he gets there he does what it calls for (_chuck_arrives)."""
        if source == "splat":
            self.chuck.splat()
            return
        own = self._own(self.gs_level) if self.host else None
        if own is not None:
            own.noise(pos[0], pos[2], source)
        if source == "glass" and self.host:
            self.glass = (self.glass + [[round(pos[0], 2), round(pos[2], 2)]])[-3:]
        if self.chuck.hear(pos, radius, linger=NOISE_LINGER[source], react=source, piercing=source in PIERCING):
            self._chuck_line(f"{source}_go", pos)
        self._cams_hear(pos)

    def _show_chuck_doings(self, dt, gs):
        """Everyone: what Chuck says, the glass on the ground till he's swept it, the broom while he sweeps, and his
        stuff vanishing from wherever it landed once he's picked it up."""
        g = self.g
        p = g.player
        cl = gs.get("cl") or []
        if len(cl) >= 4 and cl[0] != self.last_cl:
            self.last_cl = cl[0]
            if 0 <= cl[1] < len(CHUCK_LINE_KEYS):
                text = CHUCK_LINES[CHUCK_LINE_KEYS[cl[1]]]
                ch = self.chuck
                kind = "question" if text.endswith("?") else ("medium" if len(text) < 45 else "long")
                g.audio.play(f"farmer_{kind}_{random.randrange(2)}", vol=1.0, pos=(ch.x, 1.7, ch.z), rng=45,
                             group="voice")
                if math.hypot(p.x - ch.x, p.z - ch.z) < 40:
                    g.ui.bark_line(text, "Chuck")
        want = {(round(x, 1), round(z, 1)) for x, z in (gs.get("gl") or []) if isinstance(x, (int, float))}
        for k in [k for k in self.glass_ents if k not in want]:
            destroy(self.glass_ents.pop(k))
        for k in want:
            if k not in self.glass_ents:
                self.glass_ents[k] = make_glass_shards(g, k[0], k[1])
        ch = self.chuck
        if self.glass_ents and ch.model.enabled and any(math.hypot(x - ch.x, z - ch.z) < 3.5 for x, z in want):
            self.sweep_snd_t = getattr(self, "sweep_snd_t", 0.0) - dt
            if self.sweep_snd_t <= 0 and ch.pose == "look":
                self.sweep_snd_t = 2.1
                g.audio.play("sweep", vol=0.9, pos=(ch.x, 0.3, ch.z), rng=30)

    def _chuck_line(self, key, pos):
        """Chuck says something (host): everyone near enough hears it (gs "cl")."""
        if key not in CHUCK_LINES:
            return
        self.cl_seq += 1
        self.cl = [self.cl_seq, CHUCK_LINE_KEYS.index(key), round(pos[0], 1), round(pos[2], 1)]

    def _chuck_minds_gate(self, st, play):
        """Level 1 (host): Chuck sees the pasture gate standing open, walks over and shuts it. The cows have to be
        through and out of sight first; the latches open it again after. He only notices it in front of him, in
        sight range, with nothing in the way, and not while he's chasing someone or already busy at a noise."""
        ch = self.chuck
        if not play or not st["gate"] or st["shut"]:
            st["shutting"] = 0
            return
        if st["shutting"]:
            if ch.react is None or ch.react[0] != "shut_gate":
                if ch.mode not in ("investigate",):
                    st["shutting"] = 0      # something else called him away: he can notice it again later
            return
        if ch.mode not in ("patrol", "return", "guard", "look"):
            return
        gx, gz = GATE_OUTSIDE
        d = math.hypot(gx - ch.x, gz - ch.z)
        rng, fov = ch.sight()
        ang = abs(ang_diff(math.degrees(math.atan2(gx - ch.x, gz - ch.z)), ch.yaw))
        if d > min(rng, GATE_NOTICE) or ang > fov / 2:
            return
        if not self.g.phys.line_of_sight((ch.x, 1.65, ch.z), (gx, 1.2, gz), (ch.col,), include_dynamic=False):
            return
        if ch.hear((gx, 0.0, gz), 999.0, linger=2.5, react="shut_gate"):
            st["shutting"] = 1
            ch.marker = "!"
            self._chuck_line("gate_go", (gx, 0.0, gz))

    def _chuck_arrives(self, react):
        """Chuck got to where he heard something (host). Glass: he sweeps it up (the long look), then it's gone.
        His own stuff: he picks it up and takes it home. A bell: he hunts about for the loose cow. A hen: he
        crouches by her a while."""
        what, x, z = react
        ch = self.chuck
        if what == "shut_gate":
            st = self.st
            players = getattr(self, "_last_players", {}) or {}
            if any(abs(p["x"] + 18.0) < 1.3 and -38.5 < p["z"] < -31.5 for p in players.values()):
                st["shutting"] = 0      # a cow in the gateway: he can't swing it to on her; he'll be back for it
                return
            if st.get("gate") and not st.get("shut"):
                st["shut"], st["shutting"] = 1, 0
                self._chuck_line("gate_at", (x, 0.0, z))
            return
        if what in ("glass", "pickup", "bell", "hen", "kick", "squeak") or \
                (self._own() is not None and f"{what}_at" in self._own().LINES):
            self._chuck_line(f"{what}_at", (x, 0.0, z))
        if what == "glass":
            ch.sweep_t = NOISE_LINGER["glass"]
        elif what in ("pickup", "squeak"):
            self.share.host_near(x, z, 3.0)

    # ---------------------------------------------------------------- knock-overs and rocks
    def _knockable(self, key):
        for k in self.g.knockables:
            if k["key"] == key:
                return k
        return None

    def _knock(self, k):
        """This cow knocks it over: the crash and the noise here, and (as a guest) word to the host."""
        if k["down"]:
            return
        self.g.knock(k)
        if not self.host:
            self.kn_seq += 1
            self.kn_out = (self.kn_out + [[self.kn_seq, k["key"], self.t]])[-3:]

    def _set_knocked(self, k, down):
        """Someone else knocked it over (or the host stood it back up): show it, without a second noise."""
        if down == k["down"]:
            return
        if down:
            k["t"] = 45.0
            self.g.tip_over(k)
            self.g.audio.play("crash", vol=1.0, pos=(k["x"], 0.5, k["z"]), rng=60)
        else:
            self.g.stand_up(k)

    def _items_spawn(self):
        g = self.g
        self.items = {}
        for i, (kind, (x, z)) in enumerate(COOP_ITEMS):
            key = f"coopitem_{i}"
            gh, _ = g.phys.ground(x, z, 2.0)
            pos = (x, gh + 0.15, z)
            g.world.add_item(key, kind, pos, bob=True, spin=True, glow=0.25)
            ia = g.ia.get(key)
            if ia is None:
                ia = g.ia.add(Interactable(key, pos, 0.55, ITEMS[kind][0], None, "Pick up", 2.6))
            ia.pos, ia.enabled = pos, True
            self.items[key] = 0.0

    def _items_clear(self):
        g = self.g
        for e in self.glass_ents.values():
            destroy(e)
        self.glass_ents = {}
        for key in list(self.items):
            g.world.remove_item(key)
            ia = g.ia.get(key)
            if ia is not None:
                ia.enabled = False
        self.items = {}

    def _take_item(self, key):
        g = self.g
        kind = COOP_ITEMS[int(key.split("_")[1])][0]
        if g.inv.found(kind) >= (2 if kind in ("egg", "bottle") else 1):     # (bought ones don't count)
            g.ui.toast("Your mouth's full of those already.")
            return
        g.world.remove_item(key)
        g.ia.get(key).enabled = False
        self.items[key] = ITEM_RESPAWN
        g.inv.add(kind, 1, silent=True)
        g.inv.select_key(kind)
        g.audio.play("blip", vol=0.5)
        g.ui.toast(ITEM_TIPS[kind], ITEMS[kind][2])

    def _items_update(self, dt):
        g = self.g
        for key, t in self.items.items():
            if t > 0:
                t -= dt
                self.items[key] = t
                if t <= 0:
                    kind, (x, z) = COOP_ITEMS[int(key.split("_")[1])]
                    # one of each (but eggs): a can that's in someone's mouth or lying where it landed stays gone
                    if kind in ("egg", "bottle") or not (g.inv.found(kind) or self.share.has(kind)):
                        ia = g.ia.get(key)
                        g.world.add_item(key, kind, ia.pos, bob=True, spin=True, glow=0.25)
                        ia.enabled = True
                    else:
                        self.items[key] = 5.0

    def egg_hit(self):
        """Your egg hit Chuck: the host's Chuck gets egg in his eyes."""
        ch = self.chuck
        self.g.audio.play("splash", vol=1.0, pos=(ch.x, 1.6, ch.z), rng=40)
        if self.host:
            ch.splat()
        else:
            self.on_noise((ch.x, 0.0, ch.z), 1.0, "splat")

    def _reset_knockables(self):
        for k in self.g.knockables:
            self._set_knocked(k, False)

    def _knock_update(self, dt):
        g = self.g
        p = g.player
        for k in g.knockables:
            if not k["down"] and p.walking_into(k["x"], k["z"], 0.45):
                self._knock(k)          # walked into it: sneak past if you'd rather it stayed up
        if self.host:
            cows = [(p.x, p.z)] + [(r.x, r.z) for r in self.remotes.values()]
            for k in g.knockables:
                if k["down"]:
                    k["t"] -= dt
                    if k["t"] <= 0 and all(math.hypot(cx - k["x"], cz - k["z"]) > 12 for cx, cz in cows):
                        self._set_knocked(k, False)     # Chuck's stood it back up while nobody was looking
        # what's in front of you to press E on: a rock pile, or something to knock over
        self.target = None
        if g.controls_enabled() and not self.ending and not self.quiet:
            t = g.ia.find_target(p.eye_pos, p.forward())
            if t is not None and (t.key.startswith(("rockpile", "coopitem_", "put_")) or
                                  (t.key.startswith("knock_") and not (self._knockable(t.key[6:]) or {"down": 1})["down"])):
                self.target = t

    # ---------------------------------------------------------------- per frame
    def update(self, dt):
        g = self.g
        if self.solo and g.ui.modal is not None and not self.ending:
            return                      # practising alone, the menu waits for you
        self.t += dt
        self.esc_t = max(0.0, self.esc_t - dt)
        core = self.core
        p = g.player
        own = self._own()
        if own is not None:
            own.local(dt, (self.gs if self.host else core.game) or {})
        core.set_local({"x": p.x, "y": p.y, "z": p.z, "yaw": p.yaw, "spd": 0.0 if p.frozen else p.speed,
                        "crouch": p.crouching, "gallop": p.galloping, "bell": p.has_bell, "disguise": False,
                        "day": COOP_DAY, "moo": self.moo_n, "bq": self.bq, "at": netproto.ms(self.t),
                        "nz": [e[:5] for e in self.nz_out if self.t - e[5] < 3.0],
                        "kn": [e[:2] for e in self.kn_out if self.t - e[2] < 3.0],
                        **({"hb": self.hb} if self.hb else {}), **self.share.send(), **self.opening.send(),
                        **(own.send() if own is not None else {})})
        try:
            core.poll()
        except OSError:
            traceback.print_exc()
        for ev, pid in core.events:
            name = core.names.get(pid) or (f"Cow {pid}" if pid is not None else "")
            if ev == "joined" and pid == 0:
                continue                # (the host was here first: you joined them, and "Connected" has said so)
            if self.ending:
                continue                # everyone's watching the ending; the host leaving at its end is expected
            if ev in ("host_left", "host_lost"):
                self.leave("The host ended the co-op game." if ev == "host_left" else "Lost the connection to the host.")
                return
            msg = {"joined": f"{name} joined.", "left": f"{name} left.", "connected": "Connected."}.get(ev)
            if msg:
                g.ui.toast(msg)
            if ev == "full":
                self.leave("That co-op game is full.")
                return
        core.events.clear()
        if self.solo:
            self._solo_update(dt)
        self._knock_update(dt)
        self._items_update(dt)
        self._herd_update(dt)
        self._boxes_update(dt)
        peers = core.peers()
        for pid in [k for k in self.remotes if k not in peers]:
            self.remotes.pop(pid).destroy()
        for pid, st in peers.items():
            if "x" not in st:
                continue
            r = self.remotes.get(pid)
            if r is None:
                r = self.remotes[pid] = self.RemoteCow(pid, st)
            r.update(dt, st, visible=not (self.ending or self.away))
            if not (self.ending or self.away):
                self._nose_in(r, dt)
        if not self.solo:
            self._butts(peers)
        if own is not None:
            own.place_others(dt, (self.gs if self.host else core.game) or {})
        for r in self.remotes.values():
            r.see_past(dt, not (self.ending or self.away or g.cam_free))
        if self.host:
            self._host_update(dt, peers)
            self._clovers_host(peers)
            # the words (objectives, notes) go in a packet of their own: too long for the game block
            core.set_game({k: v for k, v in self.gs.items() if k not in netproto.TEXT_KEYS}, netproto.ms(self.t))
            core.set_text({k: self.gs[k] for k in netproto.TEXT_KEYS if k in self.gs})
            gs = self.gs
        else:
            gs = core.game or {}
            if not gs:
                self.no_host_t += dt
                g.ui.set_center_text("" if g.ui.modal is not None else "Joining the host..." if self.no_host_t < 12 else
                                     "Can't reach the host. Check the code, and that they're hosting.")
                if self.no_host_t > 20:
                    self.leave("Couldn't reach the co-op host.")
                return
            self.no_host_t = 0.0
        self.share.update(dt, peers, gs, hide=self.ending or self.away or self.quiet)
        self._climbing(dt)
        self._shoulder(dt, gs)
        self._show(dt, gs)
        self._shop_frame(dt, gs)
        if self.solo:
            self._solo_after(gs)

    # ---------------------------------------------------------------- solo test mode
    def _solo_key(self, key):
        g = self.g
        p = g.player
        o = self.core.other
        if not o:
            return
        if key == "x":
            # you go into the other cow; this one stays exactly where it is, doing what it was doing
            # ...crouched or standing, as you left her: a cow you crouched in the long grass stays down when you
            # swap out, and the one you swap into is however you left her
            here = {"x": p.x, "y": p.y, "z": p.z, "yaw": p.yaw, "crouch": bool(p.crouch_toggle)}
            p.teleport(o["x"], o["y"], o["z"], o.get("yaw", 0.0))
            p.crouch_toggle = bool(o.get("crouch", False))
            o.update(here)
            o["spd"] = 0.0
            self.solo_inv[self.active] = g.inv.to_dict()      # each cow keeps what's in her own mouth
            self.active = 1 - self.active
            self.core.other_pid = 1 - self.active
            g.inv.from_dict(self.solo_inv[self.active])
            g.refresh_hotbar()
            self.follow = False
            self.trail = []
            if self._own() is not None:
                self._own().swapped(o)
            g.ui.toast(f"You're cow {self.active + 1} now.")
        elif key == "f":
            own = self._own()
            if own is not None and own.busy(1 - self.active, self.gs):
                g.ui.toast("Your other cow's got her hooves full.")
            elif self.follow:
                self.follow = False
                g.ui.toast("Your other cow stays here.")
            elif math.hypot(o["x"] - p.x, o["z"] - p.z) > 8.0 or abs(o["y"] - p.y) > 1.0:
                g.ui.toast("Your other cow's too far away to follow you. Walk over to her first.")
            else:
                self.follow = True
                self.trail = [(o["x"], o["y"], o["z"]), (p.x, p.y, p.z)]
                g.ui.toast("Your other cow's following you. [F] again makes her stay.")
        elif key == "n":
            o["moo"] = o.get("moo", 0) + 1
            g.audio.play("moo", vol=0.7, pos=(o["x"], 1.4, o["z"]), rng=40)
            g.ui.toast("Your other cow moos.")

    def _solo_update(self, dt):
        """Walk the other cow along the way you went (never straight through a fence), a little behind you."""
        o = self.core.other
        p = self.g.player
        o["spd"] = 0.0
        sx, sz = self.solo_shove
        if o and abs(sx) + abs(sz) > 0.2:       # (you've just butted her)
            o["x"], o["z"] = self.g.phys.move(o["x"], o["z"], sx * dt, sz * dt, 0.55, o["y"], 1.5, include_dynamic=False)
            k = max(0.0, 1.0 - dt * 7.0)
            self.solo_shove = [sx * k, sz * k]
        if self._own() is not None and self._own().busy(1 - self.active, self.gs):
            self.follow = False
        if not (self.follow and o):
            return
        tr = self.trail
        if not tr or math.hypot(p.x - tr[-1][0], p.z - tr[-1][2]) > 0.3 or abs(p.y - tr[-1][1]) > 0.3:
            tr.append((p.x, p.y, p.z))

        def left():         # how far the other cow is behind you, along the trail
            pts = [(o["x"], o["z"])] + [(q[0], q[2]) for q in tr] + [(p.x, p.z)]
            return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:]))

        budget, moved = 7.4 * dt, 0.0
        while budget > 1e-6:
            go = min(budget, left() - FOLLOW_GAP)
            if go <= 1e-6:
                break
            tx, ty, tz = tr[0] if tr else (p.x, p.y, p.z)
            d = math.hypot(tx - o["x"], tz - o["z"])
            if d > 0.05:
                o["yaw"] = math.degrees(math.atan2(tx - o["x"], tz - o["z"]))
            if d <= go:
                o["x"], o["y"], o["z"] = tx, ty, tz
                budget -= d
                moved += d
                if tr:
                    tr.pop(0)
                    continue
                break
            o["x"] += (tx - o["x"]) / d * go
            o["z"] += (tz - o["z"]) / d * go
            o["y"] = ty
            moved += go
            budget = 0.0
        o["spd"] = moved / dt if dt > 0 else 0.0

    def _new_catches(self, gs, pid):
        """Has Chuck caught this cow since we last acted on it? Each cow's count is kept on its own, so which cow
        you're in (Tab) never changes the answer."""
        k = str(pid)
        n = (gs.get("cg") or {}).get(k, 0)
        if n > self.seen_caught.get(k, 0):
            self.seen_caught[k] = n
            return True
        self.seen_caught.setdefault(k, n)
        return False

    def _solo_after(self, gs):
        """The other cow goes where the rules send it: the start, a reset, a catch, a leg up into the loft."""
        o = self.core.other
        if not o:
            return
        lv = gs.get("lv", 0)
        if not 0 <= lv < len(LEVELS):
            return
        oid = 1 - self.active
        back = False
        if lv != self.solo_lv:
            self.solo_lv = lv
            self.solo_lift = 0
            self.solo_boost = 0
            back = True
        if gs.get("rs", 0) != self.solo_rs:
            self.solo_rs = gs.get("rs", 0)
            self.solo_lift = 0          # the level's starting over: its leg-up counts start again too
            self.solo_boost = 0
            back = True
        # Chuck caught the cow you're not in: she goes back to the start. Counted per cow (see _new_catches): this
        # used to add up "the catches of whichever cow you're not in", so swapping with Tab after a catch read as a
        # fresh catch and sent the cow you'd just left (on the shed switch, say) back to the start.
        if self._new_catches(gs, oid):
            roped = self._own(lv) is not None and self._own(lv).ROPE
            back = back or not roped
            self.g.ui.toast("Chuck's got your other cow on a rope! Headbutt him to free her." if roped else
                            "Chuck caught your other cow! She's back at the start.")
        if back:
            # slot 2: beside you, never on top of you (you're in slot 0 or 1, whichever cow you're in; slot oid + 1
            # put both cows in the same spot after an odd number of Tabs, and you started the next level inside her)
            x, y, z, yaw = self._spawn(lv, 2)
            o.update({"x": x, "y": y, "z": z, "yaw": yaw})
            self.follow = False
            self.trail = []
        if lv == 1:
            bu = gs.get("bu", [0, -1])
            if bu[0] > self.solo_lift and bu[1] == oid:
                self.climbs[oid] = [self._way_up((o["x"], o["y"], o["z"], o.get("yaw", 0.0))), 0.0,
                                    "Your other cow's up in the loft. [X] switches to her."]
                self.follow = False
                self.trail = []
            self.solo_lift = bu[0]
        if lv == 2:
            n3, who = (gs.get("bo3") or [0, -1])[:2]
            if n3 > getattr(self, "solo_boost", 0) and who == oid:
                x, z = L3_BOOST_OUT
                o.update({"x": x, "y": 0.0, "z": z, "yaw": 90.0})
                self.follow = False
                self.trail = []
                self.g.ui.toast("Your other cow's over the fence. Switch to her [X] and lift the bar off the gate.")
            self.solo_boost = n3
        if self._own(lv) is not None:
            self._own(lv).solo_after(gs)

    # ---------------------------------------------------------------- host: the rules
    def _run_noise(self, dt, players, lv):
        """Walking is quiet. Keep running and your bell starts to ring: after RUN_RING seconds of galloping each
        jangle is a noise Chuck hears, carrying further the longer you keep it up (to the level's RUN_REACH).
        He hears it like any other noise: curious, he walks over to look. Stop running and it dies down."""
        for pid, p in players.items():
            t = self.run_t.get(pid, 0.0)
            t = t + dt if (p.get("gallop") and p.get("spd", 0) > 5) else max(0.0, t - dt * 2.0)
            self.run_t[pid] = t
            if t < RUN_RING:
                self.gallop_t[pid] = 0.0
                continue
            self.gallop_t[pid] = self.gallop_t.get(pid, 0.0) - dt
            if self.gallop_t[pid] <= 0:
                self.gallop_t[pid] = 0.7
                reach = RUN_REACH[lv] * min(1.0, 0.45 + (t - RUN_RING) / 5.0)
                self.chuck.hear((p["x"], 0.0, p["z"]), reach, linger=6.0, cow=True)

    def _players(self, peers):
        g = self.g
        p = g.player
        out = {self.my_id(): {"x": p.x, "y": p.y, "z": p.z, "crouch": p.crouching, "gallop": p.galloping,
                              "spd": p.speed, "yaw": p.yaw, "bq": self.bq, "iq": self.share.send().get("iq")}}
        for pid, st in peers.items():
            if "x" in st:
                out[pid] = {"x": st["x"], "y": st.get("y", 0.0), "z": st["z"], "crouch": st.get("crouch", False),
                            "gallop": st.get("gallop", False), "spd": st.get("spd", 0.0), "yaw": st.get("yaw", 0.0),
                            "bq": st.get("bq"), "iq": st.get("iq")}
        return out

    def _set_phase(self, ph):
        self.phase = ph
        self.pn += 1
        self.phase_t = 0.0

    def _host_level(self, lv, phase="intro"):
        if lv == getattr(self, "gs_level", None) and phase == "intro" and getattr(self, "st", None):
            self.resets += 1                    # a retry of the same level: everyone rebuilds it
        else:
            self.caught_at_level = dict(self.caught)    # what a restart of this level puts the catches back to
        self.lt = 0.0
        self.open_secs = self.opening.due(lv) if phase == "intro" else 0.0
        self.st = {"gate": 0, "hold": 0.0, "plate": [], "stage": 0,
                   "cams": [{"y": c["yaw"], "seen": 0.0, "al": 0.0, "cd": 0.0, "tt": 0.0, "ty": 0.0, "trips": 0}
                            for c in CAMS.get(lv, [])],
                   # level 1
                   "door": 0, "got": 0, "shut": 0, "shutting": 0, "cut_by": -1, "cq_seen": dict(self._bq_now()), "cut_at": list(L1_CUTTERS) + [0.0], "cut": 0.0, "cut_done": 0,
                   "snip_t": 0.0, "snips": 0, "south": 0, "live": 1, "live_t": 0.0, "zaps": 0, "zap_t": 0.0,
                   "cs": 0, "cs_t": 0.0, "cp": [0, 0],
                   "tr": 0.0, "tr_on": 0, "tr_n": 0.0, "boost": 0, "boost_t": 0.0, "boost_pid": -1, "bar": 0,
                   "bq3_seen": dict(self._bq_now()),
                   "brk": 0, "hens_t": 0.0, "hens_cd": 0.0, "hens": 0, "hens_k": 0.0,
                   # level 2
                   "lift": 0, "lift_t": 0.0, "lift_pid": -1, "up": [],
                   "bales": [-1] * len(L2_BALES), "order": [], "lost": 0,
                   "bp": [[x, z, LOFT_Y, 0.0] for x, z in L2_BALES], "fall": [0.0] * len(L2_BALES),
                   "bq_seen": dict(self._bq_now()), "own_seen": dict(self._bq_now()),
                   # level 3
                   "look": 0, "lever_t": 0.0, "plank": [L3_PLANK[0], L3_PLANK[1], 90.0, 0], "carry": [], "laid": 0,
                   "open_t": 0.0, "opens": 0, "out": [], "flood": 1, "fuse_t": 0.0}
        self.invuln = {}
        self.gs_level = lv
        ch = self.chuck
        # where a cow is allowed to be, so he pays her no mind: the pasture (penned in it for the night too)
        ch.home = PASTURE
        if lv == 0:
            ch.start_patrol(L1_ROUTE_SHED, night=False)
        elif lv == 1:
            ch.start_patrol(L2_ROUTE, night=False)
        elif lv == 2:
            ch.start_patrol(L3_ROUTE, night=True, torch=False)
        else:
            self._own(lv).host_start()
        self._set_phase(phase)

    def _catch(self, pid):
        self.caught[pid] = self.caught.get(pid, 0) + 1
        self.invuln[pid] = 3.0
        st = self.st
        p = self._last_players.get(pid)
        if st.get("cut_by") == pid:             # the cutters drop where you were caught
            st["cut_by"] = -1
            if p is not None:
                st["cut_at"] = [p["x"], p["z"], 0.0]
        bl = st.get("bales", [])
        for i, c in enumerate(bl):
            if c == pid:
                bl[i] = -2                      # she drops it where she was caught
                if p is not None:
                    st["bp"][i] = [p["x"], p["z"], 0.0, st["bp"][i][3]]
        if pid in st.get("up", []):
            st["up"].remove(pid)
        if self._own(self.gs_level) is not None:
            self._own(self.gs_level).caught(pid, p)

    def _near(self, p, xz, r):
        return math.hypot(p["x"] - xz[0], p["z"] - xz[1]) < r

    def _bq_now(self):
        """Each cow's last E request as a new level starts: anything up to here was for the level before."""
        out = {pid: p["bq"][0] for pid, p in (getattr(self, "_last_players", None) or {}).items()
               if isinstance(p.get("bq"), list) and p["bq"]}
        if self.bq:
            out[self.my_id()] = self.bq[0]
        return out

    def _level1(self, dt, players, n, need):
        st = self.st
        play = self.phase == "play"
        # the cowshed's doors: one cow lifts the bar while the other slides the bolt
        cocc = [[pid for pid, p in players.items() if self._near(p, xz, ACT_R['doors'])] for xz in (CS_BAR, CS_BOLT)]
        st["cp"] = [int(bool(cocc[0])), int(bool(cocc[1]))]
        if not st["cs"] and play:
            both_cs = any(a != b for a in cocc[0] for b in cocc[1]) or (need < 2 and cocc[0] and cocc[1])
            st["cs_t"] = st["cs_t"] + dt if both_cs else 0.0
            if st["cs_t"] > 1.0:
                st["cs"] = 1
        # the hen house: kick the door and the hens squawk the yard down; Chuck goes over to sort them out
        st["hens_cd"] = max(0.0, st["hens_cd"] - dt)
        if play and st["hens_cd"] <= 0 and any(self._near(p, L1_HENS, ACT_R['hens']) for p in players.values()):
            st["hens"] += 1
            st["hens_t"], st["hens_cd"], st["hens_k"] = L1_HENS_SECS, L1_HENS_WAIT, 0.0
        if st["hens_t"] > 0:
            st["hens_t"] -= dt
            st["hens_k"] -= dt
            if st["hens_k"] <= 0:
                st["hens_k"] = 1.5
                self.chuck.hear((L1_HENS_3D[0] + 1.0, 0.0, L1_HENS_3D[2]), 80.0, linger=8.0)
        # the two latches open the pasture gate
        occ = [[pid for pid, p in players.items() if self._near(p, (x, z), ACT_R['hook'])] for x, z in L1_LATCHES]
        both = any(a != b for a in occ[0] for b in occ[1]) or (need < 2 and occ[0] and occ[1])
        # The two bars are the first way out. Once they're up, Chuck only swings the gate to when he finds it
        # open, so one cow at the gate itself, on either side, lifts it again. (Two bars every time could
        # leave one cow out in the yard and the other shut in the pasture with no way to open it.)
        if st["gate"] and st["shut"] and not both:
            both = any(at_pasture_gate(p["x"], p["z"]) for p in players.values())
        if (not st["gate"] or st["shut"]) and play:
            st["hold"] = st["hold"] + dt if both else 0.0
            if st["hold"] > 1.0:
                st["gate"], st["shut"], st["hold"] = 1, 0, 0.0
        self._chuck_minds_gate(st, play)
        # the shed door stays open while someone's on its plate
        holding = any(self._near(p, L1_SHED_PLATE, ACT_R['shed']) for p in players.values())
        st["door"] = int(holding and bool(st["gate"]))
        st["plate"] = [int(bool(occ[0])), int(bool(occ[1])), st["door"]]
        # the cutters: E takes them from wherever they are (the pegboard, or where a caught cow dropped them),
        # then they're carried in the mouth and used at the weak spot
        for pid, p in players.items():
            q = p.get("bq")
            if not q or len(q) < 5 or q[1] != pid or q[0] <= st["cq_seen"].get(pid, 0):
                continue
            st["cq_seen"][pid] = q[0]
            cx, cz, _ = st["cut_at"]
            if play and st["cut_by"] == -1 and pid not in self.invuln and \
                    self._near(p, (cx, cz), ACT_R['cutters'] + 0.4) and math.hypot(q[2] - cx, q[3] - cz) < ACT_R['cutters'] + 0.6:
                st["cut_by"] = pid
                st["got"] = 1
        if st["got"] and not st["south"] and st["cut_by"] in players:
            p = players[st["cut_by"]]
            if not (-12.0 < p["x"] < -4.0 and -26.0 < p["z"] < -18.0):
                st["south"] = 1                 # out of the shed with them: Chuck heads off to walk the south fence
                c = self.chuck      # round the shed's east side, never past the hiding cows in the west
                self.chuck.set_route(L1_ROUTE_SOUTH, via=[(3.0, -15.0), (14.0, -30.0)] if c.x < 2.0 else [(14.0, -30.0)])
        # the breaker: the fence is off only while somebody leans on it, and comes back on a moment after
        on_brk = any(self._near(p, (L1_BREAKER[0], L1_BREAKER[1] + 1.4), ACT_R['breaker']) for p in players.values())
        if on_brk:
            st["live"], st["live_t"], st["brk"] = 0, 0.0, 1
        elif not st["live"]:
            st["live_t"] += dt
            if st["live_t"] >= L1_LIVE_LAG:
                st["live"] = 1
        st["zap_t"] = max(0.0, st["zap_t"] - dt)
        if st["cut_by"] in players and not st["cut_done"] and play and st["zap_t"] <= 0:
            p = players[st["cut_by"]]
            if self._near(p, L1_CUT, ACT_R['cut']) and st["live"]:
                # live wire: a zap, a yelp Chuck can hear, and the cut you'd made springs back a bit
                st["zaps"] += 1
                st["zap_t"] = 2.5
                st["cut"] = max(0.0, st["cut"] - 3.0)
                self.chuck.hear((L1_CUT[0], 0.0, L1_CUT[1]), 32.0)
            elif self._near(p, L1_CUT, ACT_R['cut']):
                st["cut"] += dt
                st["snip_t"] -= dt
                if st["snip_t"] <= 0:
                    st["snip_t"] = 0.8
                    st["snips"] += 1
                    self.chuck.hear((L1_CUT[0], 0.0, L1_CUT[1]), 26.0)
                if st["cut"] >= L1_CUT_SECS:
                    st["cut_done"] = 1
                    st["cut_by"] = -1
                    st["cut_at"] = [L1_CUT[0] - 0.8, L1_CUT[1] + 0.6, 0.0]
        out = sum(1 for p in players.values() if p["z"] < L1_OUT_Z)
        got = st["got"]
        st["plate"] = st["plate"] + [int(on_brk)]
        # (before the colon, one short line for the corner of the screen, as the story's are; after it, exactly where and how,
        # for Tab's page: ui.in_short)
        steps = [("Open the cowshed doors: one of you lifts the bar while the other slides the bolt", bool(st["cs"])),
                 ("Open the pasture gate, east side: it's got a hook at each end, so one cow leans on each", bool(st["gate"])),
                 ("Get the wire cutters from the tool shed: the little one, just northeast of the gate. One of you holds its door "
                  "open and the other goes in", bool(got)),
                 (f"Cut the south fence at the red ribbon ({int(st['cut'])}/{int(L1_CUT_SECS)}s): one of you stands on "
                  "the breaker in the middle of the yard while the other cuts", bool(st["cut_done"])),
                 (f"Get everyone out through the hole ({out}/{n})", False)]
        notes, stage = {}, None
        if got and not st["cut_done"]:
            notes[3] = ["The power's off. Stay on the breaker" if not st["live"] else "The power's on"]
            if st["cut_by"] == -1:
                notes[3].append("Nobody's carrying the wire cutters")
        # Chuck shut the gate behind you and someone's still in the pasture: that's the step again, one cow's enough
        shut_in = st["gate"] and st["shut"] and any(PASTURE[0] < p["x"] < PASTURE[1] and PASTURE[2] < p["z"] < PASTURE[3]
                                                    for p in players.values())
        if shut_in and st["cs"]:
            steps.insert(2, ("Open the pasture gate again: Chuck's shut it. Lean on it, and one cow's enough now", False))
            notes = {k + 1 if k >= 2 else k: v for k, v in notes.items()}
            stage = 1
        ob = self._objective("Get out through the south fence", steps, notes, stage=stage)
        return ob, bool(st["cut_done"]) and out == n

    def _level2(self, dt, players, n, need):
        st = self.st
        play = self.phase == "play"
        # out of the pasture first: two cows shove the trough out of the gap under the sagging wire
        if st["tr"] < L2_TROUGH_OUT:
            on = [pid for pid, p in players.items() if self._at_trough(p["x"], p["z"], st["tr"]) and p.get("y", 0.0) < 1.0]
            st["tr_on"] = len(on)
            if play and (len(on) >= 2 or (need < 2 and on)):
                st["tr"] = min(L2_TROUGH_OUT, st["tr"] + L2_PUSH_SPEED * dt)
                st["tr_n"] += dt
                if st["tr_n"] > 0.9:
                    st["tr_n"] = 0.0
                    self.chuck.hear((L2_TROUGH[0] + st["tr"], 0.0, L2_TROUGH[1]), L2_SCRAPE, linger=5.0)
        up = st["up"]
        lx, lz, _ = L2_LOOK[-1]
        st["look"] = int(any(p.get("y", 0.0) > 1.4 and self._near(p, (lx, lz), 1.1) for p in players.values()))
        for pid in list(up):
            if pid not in players or players[pid].get("y", 0.0) < 2.0:
                up.remove(pid)                          # came down (or left)
        # a leg up: one cow on the brace plate, another right beside it
        on = [pid for pid, p in players.items() if self._near(p, L2_BRACE, ACT_R['brace']) and p.get("y", 0.0) < 1.0]
        # the brace is whoever's nearest the plate; the other cow walking into her is the one who goes up (with
        # the wider area both can be "on" it, and the wrong one used to get the leg up)
        on.sort(key=lambda pid: math.hypot(players[pid]["x"] - L2_BRACE[0], players[pid]["z"] - L2_BRACE[1]))
        st["plate"] = [int(bool(on))]
        cand = None
        if on and play:
            bx, bz = players[on[0]]["x"], players[on[0]]["z"]
            for pid, p in players.items():
                if pid != on[0] and p.get("y", 0.0) < 1.0 and math.hypot(p["x"] - bx, p["z"] - bz) < 1.9:
                    cand = pid
                    break
            if cand is None and need < 2:
                cand = on[0]
        if cand is not None and any(c == -1 for c in st["bales"]):
            if cand == st["lift_pid"]:
                st["lift_t"] += dt
            else:
                st["lift_pid"], st["lift_t"] = cand, 0.0
            if st["lift_t"] > 1.0:
                st["lift"] += 1
                st["lift_who"] = cand
                st["lift_pid"], st["lift_t"] = -1, 0.0
                up.append(cand)
        else:
            st["lift_pid"], st["lift_t"] = -1, 0.0
        # in the loft: walk into a bale from behind and it slides; past the edge it tips off
        self._loft_push(dt, players, play)
        bl, bp, fall = st["bales"], st["bp"], st["fall"]
        for i, c in enumerate(bl):
            if c == -5:
                fall[i] -= dt
                if fall[i] <= 0:
                    bl[i] = -2
                    self.chuck.hear((bp[i][0], 0.0, bp[i][1]), 60.0)    # the thump carries across the yard
        # Chuck tidies away a bale he finds lying about; lose more than the spare and it's over
        ch = self.chuck
        if play and ch.mode in ("investigate", "look", "return", "patrol"):
            for i, c in enumerate(bl):
                if c == -2 and math.hypot(ch.x - bp[i][0], ch.z - bp[i][1]) < 2.2:
                    bl[i] = -4
                    st["lost"] += 1
        # E picks a bale up off the ground, and puts it down again in front of you (on the steps, at the broken
        # bit of fence)
        for pid, p in players.items():
            q = p.get("bq")
            if not play or not q or len(q) < 5 or q[1] != pid or q[0] <= st["bq_seen"].get(pid, 0):
                continue
            st["bq_seen"][pid] = q[0]
            self._bale_request(pid, p, q[2], q[3], q[4])
        laid = len(st["order"])
        out = sum(1 for p in players.values() if p["x"] > L2_OUT_X)
        usable = sum(1 for c in bl if c not in (-1, -4))
        about = any(c >= 0 or c == -2 for c in bl)          # one being carried, or lying about to be picked up
        steps = [("Shove the trough out of the southeast gap: that's in the corner of the pasture, and it takes both of you",
                  st["tr"] >= L2_TROUGH_OUT),
                 ("Get up into the barn's loft, northeast: across the yard. One of you braces under it and the other goes "
                  "up on her back", bool(st["lift"])),
                 (f"Push the bales off the loft ({min(usable, L2_NEED)}/{L2_NEED}): walk into them from behind, where the railing's "
                  "missing. There are four, so there's one to spare", usable >= L2_NEED or laid >= L2_NEED),
                 (f"Carry the bales to the broken fence, east ({laid}/{L2_NEED}): straight on past the silo. " +
                  ("The last one goes on top, so one of you gets up there and the other hands it to her" if laid == L2_NEED - 1 and need > 1
                   else "Chuck takes away any he finds lying about"), laid >= L2_NEED),
                 (f"Get everyone over the broken fence ({out}/{n}): up the bales", False)]
        notes = {}
        if st["lost"] and laid < L2_NEED:          # (once the steps are built, the warning is old news)
            notes[3] = ["Chuck's taken one. If he gets another you'll have to start again"]
        stage = 3 if (about and laid < L2_NEED and st["lift"]) else None
        ob = self._objective("Get over the broken fence, east past the silo", steps, notes, stage=stage,
                             also={3} if usable or laid else set())
        if st["lost"] > len(L2_BALES) - L2_NEED and play:
            self.retry_note = "Chuck tidied away two bales. Back to the start of the level."
            self._host_level(1, "intro")
            return [], False
        return ob, laid >= L2_NEED and out == n

    def _objective(self, goal, steps, notes=None, stage=None, also=(), info=()):
        """The objective list: the level's goal as a header (a whole sentence: it's under the level's name, "Level 1: Get out
        through the south fence"), then its steps in order. A step shows once it's the
        one you're on (ticked off once done, and kept), plus any in also that can be done alongside it: all of it on Tab's
        page, the end of it in the corner of the screen (ui.in_short). st["stage"] is the step you're on: H's rings and
        Moocrates' line follow it."""
        cur = next((k for k, (_, d) in enumerate(steps) if not d), len(steps) - 1)
        # -1 marks the goal and the notes (no tick box): not None, which the network's packing drops
        ob = [[f"Goal: {goal}", -1]] + [["  " + t, -1] for t in info]
        for k, (t, d) in enumerate(steps):
            if k > cur and k not in also and not d:
                continue
            # a step that's done keeps just its name (the part before the colon): the how-to is behind you
            ob.append([t.split(":")[0] if d and ":" in t else t, bool(d)])
            for nt in (notes or {}).get(k, []):
                ob.append(["  " + nt, -1])
        self.st["stage"] = cur if stage is None else stage
        return ob

    def _loft_push(self, dt, players, play):
        """A cow up in the loft walking into a bale from one side slides it (and any bale it's butting up against)
        straight ahead. It can't go through the railing, the stacked bales or the hay piles; over the gap in the
        railing it tips off the edge once more than half of it is over, and falls to the floor."""
        st = self.st
        bl, bp = st["bales"], st["bp"]
        if not play:
            return
        hx, hz = BALE_HX, BALE_HZ
        for pid, p in players.items():
            if p.get("y", 0.0) < LOFT_Y - 0.4 or p.get("spd", 0.0) < 0.3:
                continue
            yaw = math.radians(p.get("yaw", 0.0))
            fx, fz = math.sin(yaw), math.cos(yaw)
            for i, c in enumerate(bl):
                if c != -1:
                    continue
                dx, dz = bp[i][0] - p["x"], bp[i][1] - p["z"]
                ax = None
                if abs(dx) < hx + 0.2 and hz < abs(dz) < hz + 0.8 and fz * math.copysign(1, dz) > 0.5:
                    ax, sgn = 1, math.copysign(1, dz)
                elif abs(dz) < hz + 0.2 and hx < abs(dx) < hx + 0.8 and fx * math.copysign(1, dx) > 0.5:
                    ax, sgn = 0, math.copysign(1, dx)
                if ax is None:
                    continue
                self._slide_bales(i, ax, sgn * L2_SLIDE * dt)
                break

    def _slide_bales(self, i, ax, step):
        """Slide loft bale i along axis ax (0 x, 1 z) by step, pushing the row ahead of it, stopping at anything
        solid. A bale whose middle goes past the edge over the gap starts to fall."""
        st = self.st
        bl, bp = st["bales"], st["bp"]
        hx, hz = BALE_HX, BALE_HZ
        half = (hx, hz)
        sgn = 1 if step > 0 else -1
        # the row: bales ahead of i on this axis, butting up against each other
        row = [i]
        while True:
            last = bp[row[-1]]
            nxt = None
            for j, c in enumerate(bl):
                if c != -1 or j in row:
                    continue
                o = bp[j]
                gap = (o[ax] - last[ax]) * sgn - 2 * half[ax]
                if -0.05 < gap < 0.25 and abs(o[1 - ax] - last[1 - ax]) < 2 * half[1 - ax] - 0.1:
                    nxt = j
                    break
            if nxt is None:
                break
            row.append(nxt)
        # how far the front of the row can go
        lead = bp[row[-1]]
        room = abs(step)
        lo = lead[ax] + sgn * half[ax]
        for (x0, x1, z0, z1) in L2_LOFT_SOLID + [(b[0] - hx, b[0] + hx, b[1] - hz, b[1] + hz)
                                                  for j, b in enumerate(bp) if bl[j] == -1 and j not in row]:
            if ax == 0:
                if not (z0 < lead[1] + hz - 0.05 and z1 > lead[1] - hz + 0.05):
                    continue
                face = x0 if sgn > 0 else x1
            else:
                if not (x0 < lead[0] + hx - 0.05 and x1 > lead[0] - hx + 0.05):
                    continue
                face = z0 if sgn > 0 else z1
            d = (face - lo) * sgn
            if d >= -0.05:
                room = min(room, max(0.0, d))
        # the loft's walls and the railing
        if ax == 0:
            room = min(room, max(0.0, ((BARN[1] - 0.35 - hx) - lead[0]) if sgn > 0 else (lead[0] - (BARN[0] + 0.35 + hx))))
        else:
            if sgn > 0:
                room = min(room, max(0.0, (BARN[3] - 0.35 - hz) - lead[1]))
            else:
                over_gap = L2_GAP[0] <= lead[0] - hx and lead[0] + hx <= L2_GAP[1]
                if not over_gap:
                    room = min(room, max(0.0, lead[1] - (L2_EDGE + 0.25 + hz)))
        if room <= 1e-4:
            return
        for j in row:
            bp[j][ax] += sgn * room
            if bp[j][1] < L2_EDGE:                  # more than half of it's over the edge: it tips off
                x = bp[j][0]
                y = 0.0
                for k, c in enumerate(bl):
                    if k != j and c in (-2, -5) and abs(bp[k][0] - x) < 0.8 and abs(bp[k][1] - L2_LAND_Z) < 1.2:
                        y = max(y, bp[k][2] + 0.9)
                bl[j] = -5
                st["fall"][j] = L2_FALL
                bp[j] = [x, L2_LAND_Z, y, 0.0]

    def _bale_request(self, pid, p, x, z, yaw, steps=True):
        """E from a cow: put down the bale she's carrying at (x, z) (her pick of the spot in front of her, on the
        steps if that's at the broken bit of fence), or pick up the nearest bale lying on the ground."""
        st = self.st
        bl, bp = st["bales"], st["bp"]
        mine = [i for i, c in enumerate(bl) if c == pid]
        if mine:
            i = mine[0]
            if math.hypot(x - p["x"], z - p["z"]) > 2.5:
                x, z = p["x"], p["z"]
            if steps and len(st["order"]) < L2_NEED and \
                    (self._near(p, L2_STAIR, 2.6) or math.hypot(x - L2_STAIR[0], z - L2_STAIR[1]) < 2.4):
                others = [q for k, q in self._last_players.items() if k != pid]
                if len(st["order"]) == L2_NEED - 1 and others and not any(self._up_top(q["x"], q.get("y", 0.0), q["z"]) for q in others):
                    return                      # the last one goes on top, and nobody's up there to take it
                bl[i] = -3
                st["order"].append(i)
                return
            y = 0.0
            for k, c in enumerate(bl):
                if c == -2 and math.hypot(bp[k][0] - x, bp[k][1] - z) < 1.0 and bp[k][2] < 0.5:
                    y = 0.9                         # on top of one already lying there
            bl[i] = -2
            bp[i] = [x, z, y, yaw]
            return
        if pid in self.invuln or p.get("y", 0.0) > 1.0:
            return
        best = None
        for i, c in enumerate(bl):
            if c != -2:
                continue
            d = bale_dist(bp[i], p["x"], p["z"])
            if d < BALE_REACH + 0.25:
                key = (-bp[i][2], d)                # the top of a stack first
                if best is None or key < best[0]:
                    best = (key, i)
        if best is not None:
            bl[best[1]] = pid

    def _level3(self, dt, players, n, need):
        st = self.st
        play = self.phase == "play"
        # out of the pen first. A leg up: one cow braces on the spot by the water butt, the other walks into her
        # and, after a moment against her, goes up and over the east fence (her own copy of the game moves her,
        # from "bo3": [how many have gone over, who went last]).
        inside = [pid for pid, p in players.items() if PASTURE[0] < p["x"] < PASTURE[1] and PASTURE[2] < p["z"] < PASTURE[3]]
        cand = None
        if play and not st["bar"]:
            on = sorted((pid for pid in inside if self._near(players[pid], L3_BOOST, ACT_R['boost'])),
                        key=lambda pid: math.hypot(players[pid]["x"] - L3_BOOST[0], players[pid]["z"] - L3_BOOST[1]))
            if on:
                bx, bz = players[on[0]]["x"], players[on[0]]["z"]
                for pid in inside:
                    if pid != on[0] and pid not in self.invuln and \
                            math.hypot(players[pid]["x"] - bx, players[pid]["z"] - bz) < 1.9:
                        cand = pid
                        break
        if cand is None and need < 2 and play and not st["bar"] and inside and \
                self._near(players[inside[0]], L3_BOOST, ACT_R['boost']):
            cand = inside[0]            # nobody to brace on: one cow alone scrambles over off the water butt
        if cand is not None:
            if cand == st["boost_pid"]:
                st["boost_t"] += dt
            else:
                st["boost_pid"], st["boost_t"] = cand, 0.0
            if st["boost_t"] > L3_BOOST_SECS:
                st["boost"] += 1
                st["boost_last"] = cand
                st["boost_pid"], st["boost_t"] = -1, 0.0
        else:
            st["boost_pid"], st["boost_t"] = -1, 0.0
        # then the cow outside lifts the drop bar off the pasture gate (E, yard side), and it swings open
        for pid, p in players.items():
            q = p.get("bq")
            if not q or len(q) < 5 or q[1] != pid or q[0] <= st["bq3_seen"].get(pid, 0):
                continue
            st["bq3_seen"][pid] = q[0]
            if play and not st["bar"] and pid not in inside and self._near(p, L3_BAR, ACT_R['bar'] + 0.4):
                st["bar"] = 1
        out_of_pen = st["bar"] or not inside
        lx, lz, _ = L3_LOOK[-1]
        st["look"] = int(any(p.get("y", 0.0) > 1.4 and self._near(p, (lx, lz), 1.1) for p in players.values()))
        lever_on = any(self._near(p, (L3_LEVER[0] - 1.6, L3_LEVER[1]), ACT_R['lever']) for p in players.values())
        st["plate"] = [int(lever_on)]
        # the fuse box: hold it till it pops and the yard light goes out; the bang brings Chuck over to look
        if st["flood"] and play:
            on_fuse = any(self._near(p, L3_FUSE, ACT_R['fuse']) for p in players.values())
            st["fuse_t"] = st["fuse_t"] + dt if on_fuse else 0.0
            if st["fuse_t"] > L3_FUSE_SECS:
                st["flood"] = 0
                self.chuck.hear((L3_FUSE[0], 0.0, L3_FUSE[1]), 70.0, linger=10.0)
        self.chuck.lit = [L3_LIT] if st["flood"] else []
        if not st["gate"] and play:
            st["lever_t"] = st["lever_t"] + dt if lever_on else max(0.0, st["lever_t"] - dt * 2)
            if st["lever_t"] > L3_LEVER_SECS:
                st["gate"] = 1
                st["open_t"] = L3_GATE_SECS
                st["opens"] += 1
        elif st["gate"] and play:
            st["open_t"] -= dt
            # the spring can't pull it shut on anyone standing in the gateway, Chuck included
            in_way = [(p["x"], p["z"]) for p in players.values()] + [(self.chuck.x, self.chuck.z)]
            if st["open_t"] <= 0 and not any(abs(x) < 4.8 and abs(z - GATE_Z) < 1.4 for x, z in in_way):
                st["gate"], st["lever_t"], st["open_t"] = 0, 0.0, 0.0      # the spring pulls it shut
        pk = st["plank"]
        if pk[3] != 2 and play:
            near = sorted((math.hypot(p["x"] - pk[0], p["z"] - pk[1]), pid) for pid, p in players.items()
                          if pid not in self.invuln and p.get("y", 0.0) < 1.0)
            near = [pid for d, pid in near if d < 3.0]
            if len(near) >= need and need >= 1:
                # whoever has it keeps it, and always the same end: going by who's nearest, two cows are as near as each
                # other all the way, so they swapped ends every other moment and it tried to spin
                had = [pid for pid in st["carry"] if pid in near]
                st["carry"] = sorted((had + [pid for pid in near if pid not in had])[:min(need, 2)])
                a, b = players[st["carry"][0]], players[st["carry"][-1]]
                mx, mz = (a["x"] + b["x"]) / 2, (a["z"] + b["z"]) / 2
                dx, dz = mx - pk[0], mz - pk[1]
                d = math.hypot(dx, dz)
                step = min(d, 5.5 * dt)
                if d > 1e-3:
                    pk[0] += dx / d * step
                    pk[1] += dz / d * step
                if need >= 2:
                    pk[2] = math.degrees(math.atan2(b["x"] - a["x"], b["z"] - a["z"]))
                pk[3] = 1
            else:
                pk[3], st["carry"] = 0, []
            if math.hypot(pk[0] - L3_GRID[0], pk[1] - L3_GRID[1]) < 3.5:
                pk[3] = 2
                st["laid"] = 1
        if st["look"] and not st.get("looked"):
            st["looked"] = 1
        if play:                        # (as it starts they're all still where the last level left them)
            for pid, p in players.items():
                if p["z"] > L3_OUT_Z and pid not in st["out"]:
                    st["out"].append(pid)
        outn = sum(1 for pid in players if pid in st["out"])
        gate_ok = bool(st["gate"]) or outn >= n
        lever = (f"Open the main gate with the lever ({min(int(st['lever_t']), int(L3_LEVER_SECS))}/{int(L3_LEVER_SECS)}s): "
                 "it's by the yard light, just east of the gate. Keep hold of it. It shuts itself again, so have somebody ready")
        over = len(players) - len(inside)
        steps = [("Get one of you over the east fence: the pasture's, by the water butt. The other braces against it and she "
                  "goes up on her back", bool(st["boost"]) or bool(st["bar"]) or over > 0),
                 ("Let the other out of the pasture gate: the bar lifts off it from the yard side (E)", bool(out_of_pen)),
                 ("Lay the plank over the cattle grid, north: that's at the main gate. The plank's by the hay stack, west of the "
                  "gate, and it takes two to carry", bool(st["laid"])),
                 ("Put the yard light out, at the fuse box: it's on the farmhouse's west wall, up in the northeast. Hold it down, "
                  "and he'll hear it go", not st["flood"]),
                 (lever, gate_ok),
                 (f"Get everyone out through the main gate ({outn}/{n})", False)]
        ob = self._objective("Get out the main gate, up north", steps, also={2, 3} if out_of_pen else set(),
                             info=[f"{math.ceil(st['open_t'])} seconds till the gate shuts"] if st["gate"] else ())
        return ob, bool(st["laid"]) and outn == n

    def _cam_sees(self, c, yaw, p):
        """Is this cow in the camera's wedge, with nothing in the way? 0 if not, else how clearly (crouched: half)."""
        dx, dz = p["x"] - c["x"], p["z"] - c["z"]
        d = math.hypot(dx, dz)
        if d > CAM_RANGE or d < 0.8 or abs(ang_diff(math.degrees(math.atan2(dx, dz)), yaw)) > CAM_FOV / 2:
            return 0.0
        if hidden_at(self.g, p):        # in a bush or the hay: a camera can't see in any more than Chuck can
            return 0.0
        eye = (c["x"] + math.sin(math.radians(yaw)) * 0.6, c["h"] - 0.2, c["z"] + math.cos(math.radians(yaw)) * 0.6)
        ignore = [self.chuck.col]
        if getattr(self.g.player, "col", None) is not None:
            ignore.append(self.g.player.col)
        if not self.g.phys.line_of_sight(eye, (p["x"], 0.9, p["z"]), tuple(ignore)):
            return 0.0
        return 0.5 if p.get("crouch") else 1.0

    def _host_cams(self, dt, players):
        st = self.st
        for c, s in zip(CAMS.get(self.gs_level, []), st["cams"]):
            s["off"] = int(bool(c.get("power")) and not st.get(c["power"], 1))
            if s["off"]:
                s["seen"] = s["al"] = s["tt"] = 0.0
                continue
            if s["tt"] > 0:
                s["tt"] -= dt
                aim = s["ty"]
            else:
                aim = c["yaw"] + c["sweep"] * math.sin(2 * math.pi * self.lt / c["period"] + c["phase"])
            d = ang_diff(aim, s["y"])
            s["y"] = (s["y"] + max(-70.0 * dt, min(70.0 * dt, d))) % 360
            s["al"] = max(0.0, s["al"] - dt)
            s["cd"] = max(0.0, s["cd"] - dt)
            best, who = 0.0, None
            for pid, p in players.items():
                if pid in self.invuln:
                    continue
                v = self._cam_sees(c, s["y"], p)
                if v > best:
                    best, who = v, p
            if best > 0 and s["cd"] <= 0:
                s["seen"] += dt * best
                if s["seen"] >= CAM_TRIP:
                    s["seen"] = 0.0
                    s["al"] = CAM_ALARM
                    s["cd"] = CAM_ALARM + CAM_COOL
                    s["trips"] += 1
                    self.chuck.hear((who["x"], 0.0, who["z"]), 400.0, linger=10.0)    # he comes to look
                    if c.get("shuts_gate") and st["gate"]:
                        st["gate"], st["lever_t"], st["open_t"] = 0, 0.0, 0.0      # the alarm slams it shut
            else:
                s["seen"] = max(0.0, s["seen"] - dt * 0.5)

    def _cams_hear(self, pos):
        """A moo near a camera: it stops sweeping and turns to look at it for a few seconds."""
        st = getattr(self, "st", None)
        if not st or self.phase != "play":
            return
        for c, s in zip(CAMS.get(self.gs_level, []), st.get("cams", [])):
            dx, dz = pos[0] - c["x"], pos[2] - c["z"]
            if math.hypot(dx, dz) < CAM_HEAR and s["al"] <= 0 and not s.get("off"):
                s["tt"] = CAM_TURNED
                s["ty"] = math.degrees(math.atan2(dx, dz)) % 360

    def _host_update(self, dt, peers):
        lv = self.gs_level
        players = self._players(peers)
        n = len(players)
        need = min(NEED, n)
        self.phase_t += dt
        for pid in list(self.invuln):
            self.invuln[pid] -= dt
            if self.invuln[pid] <= 0:
                del self.invuln[pid]
        # Chuck sweeping up a smashed bottle: when he's done, that glass is gone
        ch = self.chuck
        if getattr(ch, "sweep_t", 0.0) > 0:
            ch.sweep_t -= dt
            if ch.sweep_t <= 0 or ch.mode != "look":
                ch.sweep_t = 0.0
                self.glass = [gp for gp in self.glass if math.hypot(gp[0] - ch.x, gp[1] - ch.z) > 3.5]
        self.share.host(players)
        # the others' rocks, knock-overs and hens: Chuck hears them where they happened
        for pid, st in peers.items():
            seen = self.nz_seen.get(pid, 0)
            for seq, x, z, r, kind in st.get("nz", []):
                if seq > seen:
                    self.nz_seen[pid] = max(self.nz_seen.get(pid, 0), seq)
                    snd = {"thrown": ("rock_land", 45), "squeak": ("squawk", 90)}.get(kind)
                    if snd is not None:
                        self.g.audio.play(snd[0], vol=1.0, pos=(x, 0.3, z), rng=snd[1])
                    self._distract((x, 0.0, z), r, kind)
            seen = self.kn_seen.get(pid, 0)
            for seq, key in st.get("kn", []):
                if seq > seen:
                    self.kn_seen[pid] = max(self.kn_seen.get(pid, 0), seq)
                    k = self._knockable(key)
                    if k is not None:
                        self._set_knocked(k, True)
        # the others' moos and gallops are noises Chuck hears where they are
        for pid, st in peers.items():
            m = st.get("moo", 0)
            if pid in self.moo_seen and m > self.moo_seen[pid] and "x" in st:
                self.chuck.hear((st["x"], 0.0, st["z"]), MOO_REACH, cow=True)
                self._cams_hear((st["x"], 0.0, st["z"]))
            self.moo_seen[pid] = m
        self._run_noise(dt, players, lv)
        st = self.st
        ob = []
        if self.phase == "wait":
            if n >= 2 and self.phase_t > 1.0:
                self._host_level(self.start_lv)
        elif self.phase == "intro":
            # the black title card, the farm if they haven't seen it yet, and the fade back in (_intro_card)
            if self.phase_t > INTRO_SECS + self.open_secs or (self.open_secs and self.opening.skipped(self.pn, peers)):
                self._set_phase("play")
        elif self.phase == "clear":
            own = self._own(lv)
            if own is not None and own.AGAIN:
                if self.phase_t > own.AGAIN:            # (another night of it)
                    self._host_level(lv)
            elif self.phase_t > CLEAR_SECS:
                if lv in ORDER and level_no(lv) < len(ORDER):
                    self._host_level(ORDER[level_no(lv)])
                    lv = self.gs_level
                else:
                    self._set_phase("end")
        if self.phase in ("play", "intro", "wait"):
            if self.phase == "play":
                self.lt += dt
            self._last_players = players
            own = self._own(lv)
            if own is not None:
                if self.phase == "play":
                    for pid, p in players.items():
                        q = p.get("bq")         # an E on something the level decides: each one once
                        if q and len(q) > 4 and q[1] == pid and q[0] > st["own_seen"].get(pid, 0):
                            st["own_seen"][pid] = q[0]
                            own.asked(pid, int(q[4]), p)
                own.senses(players)
            # (he waits while they're being shown round)
            if not (self.open_secs and self.phase == "intro" and self.phase_t > CARD_FADE_OUT + CARD_SECS):
                self.chuck.host_update(dt, players, self.invuln, self._catch)
            rules = own.host if own is not None else (self._level1, self._level2, self._level3)[lv]
            ob, done = rules(dt, players, n, need)
            if self.phase == "play":
                self._host_cams(dt, players)
            if done and self.phase == "play":
                self.total_t += self.lt
                self.chuck.set_on(False)
                self._set_phase("clear")
        if self.phase == "wait":
            ob = []
        gs = {
            "lv": lv, "ph": self.phase, "pn": self.pn,
            "tm": int(self.lt), "tt": int(self.total_t), "n": n,
            "cg": {str(k): v for k, v in self.caught.items()},
            "ch": self.chuck.state_block(),
            "su": {str(k): round(v, 2) for k, v in self.chuck.susp.items() if v > 0.01},
            "pl": list(st.get("plate", [])),
            "gt": int(st["gate"] and not st.get("shut")), "g1": int(bool(st["gate"])), "sg": st["stage"],
            "ob": ob,
            "rs": self.resets, "rn": self.retry_note, "op": int(self.phase == "intro" and self.open_secs > 0),
            "kd": [k["key"] for k in self.g.knockables if k["down"]][:8],
            "gl": self.glass, "cl": self.cl, **self.share.host_block(),
            "cm": [[round(s["y"], 1), 4 if s.get("off") else (2 if s["al"] > 0 else
                                                           (1 if s["seen"] > 0.05 else (3 if s["tt"] > 0 else 0)))]
                   for s in st.get("cams", [])],
        }
        if lv == 0:
            gs.update({"dr": st["door"], "cb": st["cut_by"], "ca": [round(v, 2) for v in st["cut_at"][:2]],
                       "cd": st["cut_done"], "sn": st["snips"], "lv1": [st["live"], st["zaps"]],
                       "hc": [st["hens"], int(st["hens_t"] > 0)], "co": st["cs"], "cp": list(st["cp"])})
        elif lv == 1:
            gs.update({"tr": round(st["tr"], 2), "bu": [st["lift"], st.get("lift_who", -1)], "bl": list(st["bales"]),
                       "bp": [[round(v, 2) for v in b] for b in st["bp"]],
                       "bo": list(st["order"]), "bx": st["lost"], "lk": st["look"]})
        elif lv == 2:
            gs.update({"bo3": [st["boost"], st.get("boost_last", -1)], "br": st["bar"], "fl": st["flood"], "lk": st["look"], "ld": int(st["laid"]), "ot": round(st["open_t"], 1),
                       "pk": [round(v, 2) for v in st["plank"][:3]] + [st["plank"][3]], "pc": list(st["carry"])})
        else:
            gs.update(self._own(lv).block())
        self.gs = gs

    # ---------------------------------------------------------------- everyone: draw what the host says
    def _pos_of(self, pid):
        if pid == self.my_id():
            p = self.g.player
            return p.x, p.y, p.z, p.yaw
        r = self.remotes.get(pid)
        if r is None:
            return None
        return r.x, r.y, r.z, r.yaw

    def _mouth_of(self, pid):
        """Where that cow's mouth is, x, y, z, and the way she faces: what she carries hangs from there. It's the
        mouth on her model, so it goes up and down with her head."""
        at = self._pos_of(pid)
        if at is None:
            return None
        r = self.remotes.get(pid) if pid != self.my_id() else None
        head = r.model.head if r is not None else None
        if head is None:
            a = math.radians(at[3])
            return at[0] + math.sin(a) * 1.79, at[1] + 1.2, at[2] + math.cos(a) * 1.79, at[3]
        m = scene.getRelativePoint(head, (0, -0.185, 0.775))
        return m[0], m[1], m[2], at[3]

    def _draw_plank(self, dt, x, z, yaw, s, carry):
        """The plank: on the ground, on top of two cows' heads (over your eyes, not across them), or over the grid.
        Carried, it goes by where those two are drawn on this screen, you being one of them: where the host has it is
        a moment old, and it jerked about over your own head. It's long and heavy, so it takes a moment to come round
        when the other one cuts a corner close by you."""
        e = self.plank_ent
        y = 0.06
        if s == 2:
            x, y, z, yaw = 0.0, 0.12, 82.5, 0.0
        elif s == 1:
            y = PLANK_UP
            ends = [self._pos_of(pid) for pid in carry]
            if len(ends) == 2 and None not in ends:
                (ax, ay, az, _), (bx, by, bz, _) = ends
                mx, mz = (ax + bx) / 2, (az + bz) / 2
                # (gallop off with it and it gets left behind: then it's where the host says)
                slip = max(0.0, min(1.0, (math.hypot(mx - x, mz - z) - 1.5) / 1.5))
                x, z = mx + (x - mx) * slip, mz + (z - mz) * slip
                if math.hypot(bx - ax, bz - az) > 0.3:
                    yaw = math.degrees(math.atan2(bx - ax, bz - az))
                for pid in carry:           # (a cow who's sneaking is a little lower)
                    y -= 0.04 * (max(0.0, EYE - self.g.player.eye) / (EYE - EYE_SNEAK) if pid == self.my_id() else
                                 self.remotes[pid].model.crouch)
        self.plank_t = self.plank_t + dt if s == 1 else 0.0
        # up onto their heads, and down again, takes a moment; once it's up it's fixed to them
        k = max(min(1.0, dt * 12), min(1.0, max(0.0, self.plank_t - 0.3) / 0.3))
        cx, cy, cz = e.position
        nx, nz = cx + (x - cx) * k, cz + (z - cz) * k
        turn = ((yaw - e.rotation_y + 90.0) % 180.0 - 90.0) * k         # (either end will do for the front)
        me = self._pos_of(self.my_id()) if s == 1 and self.my_id() in carry else None
        if me is not None and self.plank_off is not None and self.plank_t > 0.6:
            ox, oz = self.plank_off                     # where it was over you a frame ago
            sx, sz = nx - me[0] - ox, nz - me[2] - oz
            d, most = math.hypot(sx, sz), PLANK_SLIDE * dt
            if most < d < 3.0:
                nx, nz = me[0] + ox + sx / d * most, me[2] + oz + sz / d * most
            turn = max(-PLANK_TURN * dt, min(PLANK_TURN * dt, turn))
        self.plank_off = None if me is None else (nx - me[0], nz - me[2])
        e.position = (nx, cy + (y - cy) * k, nz)
        e.rotation_y += turn

    def _show_cams(self, dt, cm):
        g = self.g
        for i, (cam, blk) in enumerate(zip(self.cams, cm)):
            yaw, state = blk[0], blk[1]
            cur = cam["head"].rotation_y
            cam["head"].rotation_y = cam["cone"].rotation_y = cur + ang_diff(yaw, cur) * min(1.0, dt * 12)
            cam["cone"].enabled = state != 4
            if state == 4:                      # no power
                cam["led"].enabled = False
                self.last_cam[i] = state
                continue
            if state == 2:
                flash = int(self.t * 6) % 2 == 0
                col, a = (1.0, 0.15, 0.12), (0.26 if flash else 0.12)
            elif state == 1:
                col, a = (1.0, 0.55, 0.15), 0.24
            else:
                col, a = (0.7, 0.85, 1.0), 0.2
            cam["cone"].color = color.rgba(col[0], col[1], col[2], a)
            cam["led"].enabled = state in (1, 2) or int(self.t * 1.25) % 2 == 0
            last = self.last_cam[i]
            if state == 2 and last != 2:
                g.audio.play("alert", vol=0.9)
                g.audio.play("zap", vol=0.35, pitch=1.6)
                shut = CAMS.get(self.level, [{}] * (i + 1))[i].get("shuts_gate")
                g.ui.toast("The gate camera saw you! The gate's shut and Chuck's coming." if shut else
                           "A camera saw you! Chuck's coming to look.")
            self.last_cam[i] = state

    def _moos(self):
        """How many times each cow has mooed: yours under "me" (see cooptally.Tally)."""
        out = {pid: st.get("moo", 0) for pid, st in self.core.peers().items()}
        if self.solo:
            out = {"other": self.core.other.get("moo", 0)}      # (yours to moo with G, whichever cow you're in)
        out["me"] = self.moo_n
        return out

    def _by_boost(self):
        """Whether you're standing about where this level's leg up is given."""
        spot = BOOST_SPOTS.get(LEVELS[self.level]["key"]) if 0 <= self.level < len(LEVELS) else None
        p = self.g.player
        return spot is not None and math.hypot(p.x - spot[0], p.z - spot[1]) < 3.0

    def _show(self, dt, gs):
        g = self.g
        lv = gs.get("lv", 0)
        me = self.my_id()
        self.tally.update(dt, self.t, gs, self._moos(), self._by_boost)
        if lv != self.level and 0 <= lv < len(LEVELS):
            if not self.host and self.level < 0 and self.start_lv not in (None, lv):
                # joined from a different level than the host's: everyone plays the host's
                self.join_note = f"The host picked {titled(lv)}, so that's what you're playing."
            self._build_level(lv)
            g.player.teleport(*self._spawn(lv, me or 0))
            self.seen_caught = {k: v for k, v in (gs.get("cg") or {}).items()}     # a new level: old catches are done
        rs = gs.get("rs", 0)
        if rs != self.last_rs and 0 <= lv < len(LEVELS):
            self.last_rs = rs
            self._build_level(lv)
            g.player.teleport(*self._spawn(lv, me or 0))
            if gs.get("rn"):
                g.audio.play("dun_dun", vol=0.6)
                g.ui.toast(gs["rn"])
        pn = gs.get("pn")
        ph = gs.get("ph")
        if pn != self.last_pn:
            self.last_pn = pn
            L = LEVELS[lv]
            if ph in ("intro", "clear", "end"):
                g.runner.stop("coop_card")
                g.runner.stop("coop_cleared")
                g.ui.title_card("", "", 0)
            elif self.away:
                self._away_end()            # (back to playing with no title in between: somebody's joined)
            if ph == "intro":
                self.last_card = titled(lv)
                g.runner.start(self._intro_card(self.last_card, L["sub"], lv if gs.get("op") else None), name="coop_card")
            elif ph == "play":
                if self.opening.on:             # somebody's seen enough
                    g.runner.stop("coop_card")
                    g.ui.set_fade(1.0)
                    g.runner.start(g.fade_in(CARD_FADE_IN), name="coop_fade")
                self.line_at = self.t + 0.7     # Moocrates speaks once the title's gone, not over it
                if getattr(self, "join_note", None):
                    g.ui.toast(self.join_note)
                    self.join_note = None
            elif ph == "clear" and self._own() is not None and self._own().AGAIN:
                g.runner.start(self._own().finale(gs), name="coop_card")
            elif ph == "clear":
                g.audio.play("fanfare", vol=0.7)
                g.audio.play(f"moo_herd_{random.randrange(10)}", vol=0.8)
                note = f"  \u00b7  {self.tally.note}" if self.tally.note else ""
                g.runner.start(self._getaway(f"in {_clock(gs.get('tm', 0))}{note}"), name="coop_card")
            elif ph == "end":
                g.runner.start(self._ending(gs.get("tt", 0), sum(gs.get("cg", {}).values())), name="coop_card")
        # once you're out you wait there for the others, with a bit of room to wander about in (Ethan's first cow out ran
        # off into the hills while the other was still getting out). Once it's cleared you stay put till the next level
        p_ = g.player
        own = self._own()
        past = own.past_exit(p_.x, p_.z) if own is not None else self._past_exit(lv, p_.x, p_.z)
        out_now = ph == "play" and not self.ending and past
        hold = ph in ("clear", "end") or (own is not None and own.holding(gs))
        if not out_now:
            p_.tether = None
        elif p_.tether is None or math.hypot(p_.x - p_.tether[0], p_.z - p_.tether[1]) > WAIT_ROOM + 1.0:
            # (from where she is now, outwards: she can't get back in the way of the others)
            _, _, dx, dz = self._way_out()
            p_.tether = (p_.x + dx * WAIT_ROOM, p_.z + dz * WAIT_ROOM, WAIT_ROOM)
        if out_now and not getattr(self, "out_note", False):
            self.out_note = True
            g.ui.toast("You're out! Wait here for the others.")
        elif not out_now and ph == "play":
            self.out_note = False
        p_.stay_put = hold
        f = self.friend
        for c in self.crew.values():
            c.update(dt)
        if f is not None and f.visible:
            f.update(dt)
            near = self._near_friend()
        else:
            near = False
        t = self.target
        bale = self._bale_action(gs) if not self.quiet else None
        if self.quiet or g.ui.modal is not None:
            g.ui.set_prompt(None)           # (nothing to press E on behind the shop or the menu)
        elif bale is not None and bale[0] != "high":
            g.ui.set_prompt(bale[2] if bale[0] == "own" else
                            "[E] Take the wire cutters" if bale[0] == "cutters" else
                            "[E] Lift the bar off the gate" if bale[0] == "bar" else
                            "[E] Pick up the hay bale" if bale[0] == "up" else
                            ("[E] Put the bale down" if not bale[4] else "[E] Hand the bale up to her"
                             if self.remotes and len(gs.get("bo") or []) == L2_NEED - 1 else "[E] Put the bale on the steps"))
        elif self._near_shop():
            g.ui.set_prompt(f"[E] Buy from {self.shop_cow.name}")
        elif near:
            g.ui.set_prompt(f"[E] Talk to {f.name}")
        elif self._near_crew():
            g.ui.set_prompt(f"[E] Talk to {self.crew[self._near_crew()].name}")
        elif t is not None:
            if t.key.startswith("rockpile"):
                g.ui.set_prompt("[E] Take a rock")
            elif t.key.startswith(("coopitem_", "put_")):
                g.ui.set_prompt(f"[E] Pick up {the(t.name)}")
            else:
                g.ui.set_prompt(f"[E] Knock over {the(t.name)}")
        else:
            g.ui.set_prompt(None)
        self._show_chuck_doings(dt, gs)
        if not self.host:
            kd = gs.get("kd")
            if isinstance(kd, list):
                for k in g.knockables:
                    self._set_knocked(k, k["key"] in kd)
        # caught: back to the start of the level
        if self._new_catches(gs, me):
            g.audio.play("dun_dun", vol=0.6)
            if own is not None and own.ROPE:
                g.ui.toast("Chuck's got you on a rope! " + ("Switch cows [X] and headbutt him." if self.solo else
                                                            "Another cow has to headbutt him."))
            else:
                g.player.teleport(*self._spawn(lv, me or 0))
                g.ui.toast("Chuck caught you! Back to the start.")
        # Chuck
        if self.ending:
            if getattr(self, "stand_text", None) is not None:
                self.stand_bg.enabled = self.stand_text.enabled = False
            return
        if self.opening.on and not self.opening.chuck_too:
            self.chuck.seen(False)          # (if he's in it, that's another of him)
        else:
            self.chuck.show(dt, gs.get("ch", []), self.host)
        if self.chuck.model.enabled and self.chuck.model.tool_name == "flashlight" and g.env.is_dark:
            f = math.radians(self.chuck.yaw)
            c = self.chuck
            g.env.flash = ((c.x + math.sin(f) * 0.4, 1.3, c.z + math.cos(f) * 0.4),
                           (math.sin(f) * 0.97, -0.24, math.cos(f) * 0.97), 0.9, 0.96, 24.0, 2.2)
        else:
            g.env.flash = self.away_light
        su = gs.get("su", {}).get(str(me), 0.0)
        chasing_me = len(gs.get("ch", [])) > 7 and gs["ch"][7] == me
        g.ui.set_suspicion(su, "!" if chasing_me else ("?" if su > 0 else ""))
        self._music(lv, su, gs)
        self._jingles(dt)
        self._stand_cue(dt, gs)
        # the screen's edges go red while Chuck's making you out, and throb while he's after you
        want = 0.8 + 0.2 * math.sin(self.t * 9) if chasing_me else min(0.55, max(0.0, su - 0.1) * 0.7)
        self.danger_a += (want - self.danger_a) * min(1.0, dt * 6)
        self.danger.color = color.rgba(0.85, 0.06, 0.03, self.danger_a)
        self.danger.enabled = self.danger_a > 0.01
        # the level's title card has the screen to itself: the HUD, notes and labels come in after it's gone
        quiet = ph == "intro" or (ph == "clear" and g.ui.card_alpha > 0.02)
        if quiet != self.quiet:
            self.quiet = quiet
            g.ui.show_hud(not quiet)
            if quiet:
                g.ui.set_prompt(None)
        if self.line_at is not None and not quiet and self.t >= self.line_at and ph == "play":
            self.line_at = None
            self._friend_says(self.opening.rest_of(lv), far=self._friend_far())
        # plates, doors, gates and things
        pl_ = g.player
        cows_at = [(pl_.x, pl_.z)] + [(r.x, r.z) for r in self.remotes.values()]
        self._show_spots(dt, gs, quiet)
        on_list = gs.get("pl", [])
        for i, h in enumerate(getattr(self, "hooks", []) if lv == 0 else []):
            on = bool(i < len(on_list) and on_list[i])
            was = bool(i < len(self.last_on) and self.last_on[i])
            if on != was and not gs.get("gt"):
                g.audio.play("door_creak" if on else "thump", vol=0.5, pitch=1.4 if on else 1.0,
                             pos=(h.x, 1.2, h.z), rng=25)
            want = -55.0 if (i < len(on_list) and on_list[i]) or gs.get("gt") else 0.0
            h.bar.rotation_x += (want - h.bar.rotation_x) * min(1.0, dt * 8)
        self.last_on = list(on_list)
        w = g.world
        carrying_me = False
        if lv == 0 and getattr(self, "cshed", None):
            cs = self.cshed
            cp, co = gs.get("cp") or [0, 0], bool(gs.get("co"))
            k = min(1.0, dt * 8)
            for i in (0, 1):
                if cp[i] != self.last_cp[i] and not co:
                    if i == 0:
                        g.audio.play("door_creak" if cp[i] else "thump", vol=0.5, pitch=1.5, pos=(-53.6, 1.5, -12), rng=25)
                    else:
                        g.audio.play("metal_clang", vol=0.35, pitch=1.6 if cp[i] else 1.3, pos=(-51.5, 1, -12), rng=25)
            self.last_cp = list(cp)
            # held up while a cow leans on it; once the doors go, it's dropped on the floor inside
            by = 0.12 if co else (2.15 if cp[0] else 1.5)
            cs["bar"].y += (by - cs["bar"].y) * k
            cs["bar"].z += ((-10.6 if co else -11.85) - cs["bar"].z) * k
            bx = BOLT_DRAWN if (cp[1] or co) else BOLT_SHUT
            cs["bolt"].x += (bx - cs["bolt"].x) * k
            if co and not self.cshed_open:
                self.cshed_open = True
                if self.cshed_col in self.cols:
                    self.cols.remove(self.cshed_col)
                g.phys.remove(self.cshed_col)
                self.cshed_leaves = [g.phys.add_leaf(hx, -12.1, 5.95, 0.0, 3.4) for hx in (-58.0, -46.0)]
                self.cols += self.cshed_leaves
                g.audio.play("wood_crack", vol=0.6, pos=(-52, 1.5, -12), rng=40)
                g.audio.play("door_creak", vol=0.8, pitch=0.7, pos=(-52, 1.5, -12), rng=50)
            if self.cshed_open:
                for i, (leaf, a) in enumerate(zip(cs["leaves"], (100.0, -100.0))):
                    leaf.rotation_y += (a - leaf.rotation_y) * min(1.0, dt * 3)
                    self.cshed_leaves[i].turn(leaf.rotation_y, 1 - 2 * i)
        if lv == 1 and getattr(self, "trough", None) is not None:
            self._show_trough(dt, gs)
        if lv == 2 and getattr(self, "drop_bar", None) is not None:
            self._show_pen3(dt, gs)
        if lv == 0:
            hens, loud = (gs.get("hc") or [0, 0])[:2]
            if hens != self.last_hens:
                if hens > self.last_hens:
                    g.audio.play("door_close", vol=0.8, pos=L1_HENS_3D, rng=50)
                    g.audio.play("squawk", vol=1.0, pos=L1_HENS_3D, rng=70)
                    g.ui.toast("The hens are going mad. Chuck's coming to look.")
                self.last_hens = hens
            if loud:
                self.hen_k -= dt
                if self.hen_k <= 0:
                    self.hen_k = 0.35 + random.random() * 0.4
                    g.audio.play(random.choice(["squawk", "cluck_0", "cluck_1", "cluck_2", "bird_flutter"]),
                                 vol=0.8, pitch=0.9 + random.random() * 0.3, pos=L1_HENS_3D, rng=70)
            if gs.get("gt") and not w.doors["pasture_gate"].is_open:
                w.doors["pasture_gate"].set_open(True)
                g.audio.play("metal_clang", vol=0.8, pos=(-19.0, 1.2, -35.0), rng=50)
                g.audio.play("door_creak", vol=0.7, pitch=0.8, pos=(-19.0, 1.2, -35.0), rng=40)
            elif not gs.get("gt") and w.doors["pasture_gate"].is_open:
                # Chuck shut it (or the level restarted): bars down, gate to
                w.doors["pasture_gate"].set_open(False)
                g.audio.play("metal_clang", vol=0.9, pitch=0.8, pos=(-19.0, 1.2, -35.0), rng=50)
                if gs.get("sg", 0) > 0:
                    g.ui.toast("Chuck shut the pasture gate. One cow can open it this time.")
            if self._swing_clear(w.doors["shed_door"], bool(gs.get("dr"))):
                g.audio.play("door_creak" if gs.get("dr") else "door_close", vol=0.7, pos=(-4.0, 1.2, -22.0), rng=30)
            cb = gs.get("cb", -1)
            # (the cutters are light: they don't slow you down)
            if self.cutters_ent is not None:
                pos = self._pos_of(cb) if cb is not None and cb >= 0 else None
                # the cow carrying them sees them low in her own view, the way single player shows what's in
                # your mouth; everyone else sees them crosswise in her mouth
                mine = pos is not None and cb == me and not g.cam_free
                if self.cutters_fp is None:
                    from .player import at_the_lips
                    self.cutters_fp = make_cutters()
                    at_the_lips(self.cutters_fp, (10, 16, 78), 0.62, 0.2)
                    self.ents.append(self.cutters_fp)
                self.cutters_fp.enabled = mine
                self.cutters_ent.enabled = not mine
                kick = getattr(self, "snip_kick", 0.0)
                self.snip_kick = max(0.0, kick - dt)
                bite = math.sin(kick / 0.18 * math.pi) * 14.0 if kick > 0 else 0.0
                self.cutters_fp.rotation = (10 + bite, 16, 78)
                if pos is not None:
                    x, y, z, yaw = self._mouth_of(cb)
                    self.cutters_ent.position = (x, y, z)
                    self.cutters_ent.rotation = (bite, yaw, 90)
                else:
                    ca = gs.get("ca", list(L1_CUTTERS))
                    if abs(ca[0] - L1_CUTTERS[0]) < 0.01 and abs(ca[1] - L1_CUTTERS[1]) < 0.01:
                        # on the pegboard's hook, jaws up, flat to the wall
                        self.cutters_ent.position = (L1_CUTTERS_WALL[0] + 0.02, L1_CUTTERS_WALL[1], L1_CUTTERS_WALL[2])
                        self.cutters_ent.rotation = (0, 90, 0)
                    else:       # dropped where a caught cow was: lying on the ground
                        self.cutters_ent.position = (ca[0], 0.04, ca[1])
                        self.cutters_ent.rotation = (90, 30, 0)
                if cb != self.cutters_had:
                    if cb == me:
                        g.audio.play("ding", vol=0.6)
                    elif cb is not None and cb >= 0:
                        g.ui.toast("The other cow's got the wire cutters.")
                    self.cutters_had = cb
            live, zaps = (gs.get("lv1") or [1, 0])[:2]
            if self.breaker is not None:
                self.breaker.lamps[0].enabled = bool(live)
                self.breaker.lamps[1].enabled = not live
            if zaps != self.last_zaps:
                if zaps > self.last_zaps:
                    g.audio.play("zap", vol=0.8, pos=(L1_CUT[0], 1.0, L1_CUT[1]), rng=40)
                    if gs.get("cb") == me:
                        g.player.shake = max(getattr(g.player, "shake", 0.0), 0.8)
                    g.ui.toast("ZAP! The fence is live.")
                self.last_zaps = zaps
            sn = gs.get("sn", 0)
            if sn != self.last_snips:
                if sn > self.last_snips:
                    self.snip_kick = 0.18       # the cutters bite: they jerk in the carrier's mouth
                    g.audio.play("chain", vol=0.55, pitch=1.6 + 0.2 * (sn % 3), pos=(L1_CUT[0], 1.0, L1_CUT[1]), rng=40)
                self.last_snips = sn
            if gs.get("cd") and not self.gap_open:
                self._open_gap("south", L1_CUT[0] - 1.1, L1_CUT[0] + 1.1, 0.0)
                w.set_wire_patch(True)          # the strands snipped through, ends sprung back off the posts
                g.audio.play("metal_clang", vol=0.8, pos=(L1_CUT[0], 1.0, L1_CUT[1]), rng=50)
        elif lv == 1:
            # the feed sacks by the silo: whoever's up there sees Chuck through the house and the barn, so does everyone
            look = bool(gs.get("lk"))
            self._xray(look)
            self.chuck.tag.text = "CHUCK" if look else ""
            if look != self.last_look:
                self.last_look = look
                if look:
                    g.ui.toast("You're the lookout. While you're up here, you can all see Chuck, even through walls.")
            bu = gs.get("bu", [0, -1])
            if bu[0] != self.last_lift:
                if bu[0] > self.last_lift and bu[1] == me:
                    p = g.player
                    self.climbs[me] = [self._way_up((p.x, p.y, p.z, p.yaw)), 0.0, "You're up. Walk into the bales to shove them off."]
                self.last_lift = bu[0]
            bl = gs.get("bl", [])
            order = gs.get("bo", [])
            for k in range(len(order)):
                if k >= self.steps_laid:
                    self._lay_step(k)
                    self.steps_laid = k + 1
                    g.audio.play("bonk", vol=0.7, pos=(L2_STAIR[0], 0.5, L2_STAIR[1]), rng=40)
            lost = gs.get("bx", 0)
            if lost != self.last_lost:
                if lost > self.last_lost:
                    g.ui.toast("Chuck found a bale lying about and took it back to the shed.")
                self.last_lost = lost
            self._show_bales(dt, gs, bl, order)
            carrying_me = any(c == me for c in bl)
            self.last_bales = list(bl)
        elif lv == 2:
            if gs.get("gt") and not w.doors["main_left"].is_open:
                w.doors["main_left"].set_open(True)
                w.doors["main_right"].set_open(True)
                g.audio.play("ding", vol=0.6)
                g.ui.toast("The main gate's open. Go!")
                g.audio.play("metal_clang", vol=0.9, pos=(0.0, 1.5, 86.0), rng=70)
                g.audio.play("chain", vol=0.6, pitch=0.8, pos=(0.0, 1.5, 86.0), rng=60)
                if self.lever is not None:
                    self.lever.arm.rotation_x = 35
            elif not gs.get("gt") and w.doors["main_left"].is_open:
                w.doors["main_left"].set_open(False)
                w.doors["main_right"].set_open(False)
                g.audio.play("door_close", vol=0.8, pos=(0.0, 1.5, 86.0), rng=60)
                g.ui.toast("The gate swung shut.")
                if self.lever is not None:
                    self.lever.arm.rotation_x = -35
            pk = gs.get("pk", [])
            if self.plank_ent is not None and len(pk) == 4:
                x, z, yaw, s = pk
                self._draw_plank(dt, x, z, yaw, s, gs.get("pc") or [])
                if s == 2:
                    if w.colliders["cattle_grid"].enabled:
                        w.colliders["cattle_grid"].enabled = False
                        g.audio.play("ding", vol=0.6)
            fl = bool(gs.get("fl", 1))
            if fl != self.flood_on:
                was = self.flood_on
                self._set_flood(fl)
                if was and not fl:
                    g.audio.play("zap", vol=0.9, pos=(43.5, 1.5, L3_FUSE[1]), rng=60)
                    g.audio.play("thump", vol=0.7, pos=(43.5, 1.5, L3_FUSE[1]), rng=60)
                    g.ui.toast("Pop! The yard light's out. Chuck heard that.")
            # Chuck's always there to see (he used to vanish in the dark beyond a few metres, which read as a
            # bug); somebody on the hay stack keeping watch lets everyone see him through the buildings too
            c = self.chuck
            if c.model.enabled:
                look = bool(gs.get("lk"))
                c.model.visible = True
                self._xray(look)
                c.tag.text = "CHUCK" if look else ""
                if look != self.last_look:
                    self.last_look = look
                    if look:
                        g.ui.toast("Somebody's keeping lookout. You can all see Chuck now.")
        if own is not None:
            own.show(dt, gs)
        self.carry_mul = 0.6 if carrying_me or (own is not None and own.slow(gs)) else 1.0
        self._show_cams(dt, gs.get("cm", []))
        # HUD
        L = LEVELS[lv]
        tm = gs.get("tm", 0)
        # (the title font has no middle dot on some systems: it drew as a box between "Co-op" and the name)
        lines = []
        for row in gs.get("ob", []) or []:
            if isinstance(row, (list, tuple)) and row and isinstance(row[0], str):
                d = row[1] if len(row) > 1 else -1
                lines.append((row[0], None if d is None or d == -1 else bool(d)))
        goal = next((t[6:] for t, d in lines if d is None and t.startswith("Goal: ")), "")
        g.ui.set_day(L["name"], f"Level {level_no(lv)}" + (f": {goal}" if goal else "") if lv in ORDER else goal)
        if (lv, lines) != getattr(self, "_lines", None):
            self._lines = (lv, lines)
            g.objectives = [{"key": f"c{i}", "text": t, "done": d} for i, (t, d) in enumerate(lines)]
            g.ui.set_objectives(lines, coop=True)
        if own is None:         # (the levels with a file of their own see to the corner themselves)
            hint = SOLO_HINT if self.solo else COOP_HINT
            g.ui.set_keys_hint(CARRY_HINT + hint if self.carrying(me) else hint)
        lobby = ph == "wait" and self.host and not self.solo and g.ui.modal is None     # (it's over the menu and the map otherwise)
        if lobby:
            g.ui.set_lobby("Waiting for another cow", *self._lobby_lines(),
                           ask="[I] Invite friends on Steam" if g.steam.can_invite() else "")
        else:
            g.ui.set_lobby()
        g.ui.set_center_text("Waiting for the host to start..." if ph == "wait" and not (self.host or self.solo) else "", 0.9)

    def _intro_card(self, big, small, opens=None):
        """A level's title, the way single player opens a day (Story._run_day): the screen goes black, the title
        sits on the black, then the farm fades in. The host's intro phase lasts as long (INTRO_SECS), so the level
        starts for everyone as the picture comes back; every copy runs this from the same phase change.
        opens: the level to show them round first (coopintro.py), which the host allows for."""
        g = self.g
        g.runner.stop("coop_fade")              # the fade-in from the title screen: this card takes over from it
        if g.ui.fade_alpha < 0.99:
            yield from g.fade_out(CARD_FADE_OUT)
        self._away_end()                        # (the last level's getaway, now nobody can see it stop)
        yield from g.card(big, small, CARD_SECS)
        if opens is not None:
            yield from self.opening.play(opens)
        yield from g.fade_in(CARD_FADE_IN)

    def _cast(self):
        """Everyone in the game: [(id, name)], you first."""
        cast = [(getattr(self.core, "my_id", 0) or 0, getattr(self.core, "name", None) or "You")]
        cast += [(pid, st.get("name") or f"Cow {pid}") for pid, st in sorted(self.core.peers().items()) if "x" in st]
        return cast[:4]

    def _cast_cow(self, pid, name):
        """One of them, in the coat the others see her in, with her name over her head: (the cow, the name)."""
        from .net import REMOTE_HIDES
        m = models.CowModel(hide=REMOTE_HIDES[pid % len(REMOTE_HIDES)], tag="tag_blank", bell=False, horns=pid % 2 == 1)
        lb = Text(name, parent=m, position=(0, 2.45, 0), origin=(0, 0), scale=9, billboard=True,
                  color=color.rgba(1, 0.92, 0.55, 1), use_tags=False)       # (a name's only ever a name)
        lb.hide(SHADOW_MASK)
        return m, lb

    def _getaway(self, small):
        """Level cleared: the herd gallops off, seen from in front with the farm behind them and the words over it, and
        fades out still going. Plays on every machine from the same moment; nothing in it is shared."""
        g = self.g
        from ursina import time
        yield from g.fade_out(0.2)
        self.away = True
        self.chuck.set_on(False)
        own = self._own()
        x0, z0, dx, dz = self._way_out()
        dx, dz = self._clear_of_trees(x0, z0, dx, dz)
        sx, sz = dz, -dx                        # to the right of the way they're going
        face = math.degrees(math.atan2(dx, dz))
        at = lambda out, side: (x0 + dx * out + sx * side, z0 + dz * out + sz * side)       # noqa: E731
        cows = []
        for i, (pid, name) in enumerate(self._cast()):
            m, lb = self._cast_cow(pid, "" if self.solo else name)
            if own is not None:
                own.dress_for_the_road(m, i)
            m.rotation_y = face
            # (cow, how far out, to which side, how fast, when she next jumps for joy)
            cows.append([m, 3.0 - i * 2.1, (-1.15 if i % 2 == 0 else 1.15) * (1.0 + 0.35 * (i // 2)),
                         AWAY_SPEED + 0.25 * (i % 2), 0.9 + 0.8 * i])
            self.away_ents.append(m)
        late = None
        if self.level in AWAY_CHUCK:
            late = models.FarmerModel()
            late.rotation_y = face
            self.away_ents.append(late)
        g.ui.show_hud(False)
        g.runner.start(g.card("Level cleared!", small, 5.3, sting=False), name="coop_cleared")
        t, T, hoof, dim = 0.0, 5.5, 0.0, 0.0 if g.env.is_dark else CLEARED_DIM
        while t < T:
            dt = min(0.05, time.dt)
            t += dt
            hoof -= dt
            if hoof <= 0:
                hoof = 0.11
                g.audio.play(f"step_grass_{random.randrange(4)}", vol=0.35 * max(0.2, 1 - t / T), pitch=random.uniform(0.8, 1.1))
            for i, c in enumerate(cows):
                m, _, side, spd, jump = c
                c[1] += spd * dt
                air = t - jump
                y = max(0.0, 4.2 * air - 9.0 * air * air) if air > 0 else 0.0
                x, z = at(c[1], side)
                h = terrain_y(x, z)
                m.position = (x, h + y, z)
                m.rotation_x = -math.degrees(math.atan(terrain_y(x + dx, z + dz) - h)) + \
                    ((-14.0 if air < 0.23 else 10.0) if y > 0 else 0.0)
                m.animate(dt, spd, None)
            if late is not None:
                # he gets as far as the fence, and that's as far as he gets
                run = -8.0 + 5.6 * t
                x, z = at(min(AWAY_LATE, run), -3.6)
                late.position = (x, terrain_y(x, z), z)
                late.animate(dt, 5.0 if run < AWAY_LATE else 0.0, "run" if run < AWAY_LATE else "ow")
            lead = cows[0][1]
            cx, cz = at(10.0 + lead * 0.85, 2.6)
            ax, az = at(lead - 2.0, -0.6)
            cy, ay = terrain_y(cx, cz) + 1.5, terrain_y(ax, az) + 3.3         # (the words over their heads, not their faces)
            g.cam_set((cx, cy, cz), (ax, ay, az))
            if g.env.is_dark:
                d = math.dist((cx, cy, cz), (ax, ay - 2.3, az))
                self.away_light = ((cx, cy + 1.0, cz), ((ax - cx) / d, (ay - 3.3 - cy) / d, (az - cz) / d), 0.6, 0.93, 34.0, 1.9)
            g.ui.set_fade(1.0 + (dim - 1.0) * min(1.0, t / 0.3) if t < T - 0.5 else
                          dim + (1.0 - dim) * min(1.0, (t - T + 0.5) / 0.45))
            yield None
        g.ui.set_fade(1.0)

    def _clear_of_trees(self, x0, z0, dx, dz):
        """The way out turned a little, if it has to be, so the herd and the view of them don't go through a tree."""
        best = None
        for deg in (0, 8, -8, 16, -16, 24, -24, 32, -32):
            a = math.radians(deg)
            ux, uz = dx * math.cos(a) - dz * math.sin(a), dx * math.sin(a) + dz * math.cos(a)
            room = 9.0
            for tx, tz in self.g.world.outer_trees:
                out = (tx - x0) * ux + (tz - z0) * uz
                if -2.0 < out < 56.0:
                    # (the middle of what has to be clear is between the cows and the camera, off to one side)
                    room = min(room, abs((tx - x0) * uz - (tz - z0) * ux - 0.8))
            if best is None or min(room, 4.5) > best[0] + 0.3:
                best = min(room, 4.5), ux, uz
        return best[1:]

    def _away_end(self):
        if not self.away:
            return
        self.away, self.away_light = False, None
        for e in self.away_ents:
            destroy(e)
        self.away_ents = []
        self.g.cam_attach()

    def _ending(self, total, caught):
        """Dawn after the last level: the truck rolls in for an empty farm, Chuck finds out, and the cows are
        already walking off up the road. Plays on every machine from the same moment; nothing in it is shared."""
        g = self.g
        from ursina import camera, time
        from .game import aim_camera
        g.audio.play("dun_dun", vol=0.9)
        yield from g.fade_out(0.8)
        self._away_end()
        self.ending = True
        g.cutscene_start(letterbox=True)
        g.ui.set_prompt(None)
        g.ui.set_suspicion(0.0, "")
        g.env.flash = None
        self.danger_a = 0.0
        self.danger.enabled = False
        self.chuck.set_on(False)
        self.chuck.tag.text = ""
        self._xray(False)
        for r in self.remotes.values():
            r.model.enabled = False
        if self.friend is not None:
            self.friend.visible = False
        self._crew_clear()
        g.player.teleport(-30.0, 0.0, -36.0, 90.0)     # out of every shot
        g.player.body.enabled = False
        g.env.set_preset("sunrise")
        w = g.world
        for k in ("main_left", "main_right"):
            if k in w.doors:
                w.doors[k].set_open(True, instant=True)
        ents = self.end_ents = []
        # the cows: everyone in the game, in the coats the others saw them in
        cows = []
        for i, (pid, nm) in enumerate(self._cast()):
            m, lb = self._cast_cow(pid, nm)
            lane = (-1.0 if i % 2 == 0 else 1.0) * (0.9 + 0.5 * (i // 2))
            m.enabled = False
            cows.append([m, lane, 81.0 - i * 1.6, 1.75 + 0.05 * i, lb])
            ents.append(m)
        truck = models.cattle_truck_model(position=(0, 0, 132), rotation_y=180)
        farmer = models.FarmerModel()
        farmer.position = (6.0, 0, 58.0)
        farmer.rotation_y = -25
        mark = _label(farmer, "", 2.6, scale=34)
        ents += [truck, farmer]
        g.audio.music_play("music_hoedown", 0.9, fade=0.5)
        g.audio.loop("coop_truck", "loop_truck", vol=1.0, pos=(0, 1, 132), rng=120, group="sfx")

        def place_cows(dt):
            cp = camera.world_position
            for c in cows:
                m, x, z, spd, lb = c
                c[2] = z = z + spd * dt
                m.enabled = True
                m.position = (x, 0, z)
                m.rotation_y = 0
                m.animate(dt, spd, None)
                lb.scale = max(5.0, min(16.0, math.hypot(cp[0] - x, cp[2] - z) * 1.1))

        # 1. the truck comes through the gate at dawn; Chuck walks down the drive to meet it
        g.cam_set((-8.5, 2.4, 52.0), (0, 1.8, 86))
        g.runner.start(g.fade_in(1.2), name="coop_end_fade")
        t, T = 0.0, 6.0
        while t < T:
            dt = min(0.05, time.dt)
            t += dt
            k = min(1.0, t / T)
            k = 1 - (1 - k) ** 2                       # brakes at the end
            z = 132 - (132 - 70) * k
            truck.roll(truck.z - z)
            truck.position = (0, 0, z)
            g.audio.set_loop("coop_truck", pos=(0, 1, truck.z))
            fz = 58.0 + min(t, 4.0) * 1.4
            farmer.position = (6.0 - min(t, 4.0) * 0.6, 0, fz)
            farmer.animate(dt, 1.4 if t < 4.0 else 0.0, "walk" if t < 4.0 else "idle")
            aim = (truck.x * 0.6 + farmer.x * 0.4, 1.8, truck.z * 0.6 + farmer.z * 0.4)
            camera.position = (-8.5, 2.4, 52.0 + t * 0.6)
            aim_camera(aim)
            yield None
        g.audio.stop_loop("coop_truck", 1.2)
        g.audio.play("door_creak", vol=0.7, pos=(0, 1.5, 67), rng=50)
        # 2. close on Chuck: he turns round, looks for the cows, and gets it
        fx, fz = farmer.x, farmer.z
        g.cam_set((fx + 3.2, 1.75, fz + 3.0), (fx, 1.55, fz))
        farmer.rotation_y = 150
        t = 0.0
        while t < 4.6:
            dt = min(0.05, time.dt)
            t += dt
            if t < 1.6:
                farmer.rotation_y = 150 + math.sin(t * 3.0) * 40
                pose, mk = "look", "?"
            elif t < 3.0:
                farmer.rotation_y = 150 + math.sin(t * 3.0) * 40
                pose, mk = "shrug", "?"
            else:
                farmer.rotation_y = 155
                pose, mk = "point", "!"
            if mk != mark.text:
                mark.text = mk
                if mk == "!":
                    g.audio.play(f"farmer_angry_{random.randrange(2)}", vol=0.9, pos=(farmer.x, 1.6, farmer.z), rng=60)
            farmer.animate(dt, 0.0, pose)
            yield None
        # 3. out on the road: the cows walk off north past the sign, the farm behind them
        yield from g.fade_out(0.35)
        mark.text = ""
        g.cam_set((2.6, 1.3, 99.0), (0, 1.2, 84.0))
        g.runner.start(g.fade_in(0.5), name="coop_end_fade")
        g.audio.play(f"moo_herd_{random.randrange(10)}", vol=0.7)
        mv = g.cam_move((6.5, 3.6, 110.0), (0, 1.2, 84.0), dur=10.0, look_to=(0, 1.0, 97.0))
        t = 0.0
        card = None
        for _ in mv:
            dt = min(0.05, time.dt)
            t += dt
            place_cows(dt)
            if card is None and t > 7.0:
                card = g.runner.start(g.card("You broke out!", f"{_clock(total)}, " + (f"caught {caught} time{'s' if caught != 1 else ''}"
                                                                                if caught else "never caught"), 6.0, sting=False),
                                      name="coop_end_card")
            yield None
        t = 0.0
        while t < 3.5:
            dt = min(0.05, time.dt)
            t += dt
            place_cows(dt)
            yield None
        yield from g.fade_out(1.5)
        g.ui.title_card("", "", 0)
        note = f"Co-op: you broke out in {_clock(total)}."
        if not self.host:
            yield from g.wait(0.5)
        g.cutscene = False
        g.player.frozen = False
        g.ui.letterbox(False)
        if not self.leaving:
            self.leave(note)


def _clock(secs):
    secs = int(secs)
    return f"{secs // 60}:{secs % 60:02d}"


def begin(g, role, addr=None, name=None, port=None, level=0, line=None):
    """Start a co-op session (from the title screen or the command line). Returns the NetCore or None. line: joining a
    friend on Steam, the way to them (steamlink.Line)."""
    steam = steamlink.here()
    if not name and steam is not None:
        from .steamplay import plain
        name = plain(steam.name)        # what your friends call you
    name = (name or default_name())[:24]
    try:
        if role == "solo":
            core = SoloCore()
        elif role == "host":
            from . import netfind
            core = netproto.NetCore("host", ("127.0.0.1" if netfind.this_computer_only() else "0.0.0.0",
                                             port or netproto.DEFAULT_PORT), name=name)
            if steam is not None:
                core.sock = steamlink.Both(core.sock, steam.host(v=netproto.PROTOCOL))
        elif line is not None:
            core = netproto.NetCore("join", line.host, name=name, sock=line)
        else:
            from . import netfind
            if addr and netfind.looks_like_code(addr):
                got = netfind.read_code(addr)
                if got is None:
                    g.ui.toast("That join code has a typo in it. Check it with the host.")
                    return None
                host, jport = got
            else:
                host, jport = netproto.parse_join(addr or "127.0.0.1")
            core = netproto.NetCore("join", (host, port or jport), name=name)
    except (OSError, ValueError) as e:
        print("[breakowt coop] couldn't start:", e, flush=True)
        g.ui.toast("That join code didn't work. Check it with the host." if role != "host" else
                   "Couldn't start co-op. Is there a game being hosted on this computer already?")
        return None
    print(f"[breakowt coop] {role} as {name!r}" + (f" on {local_address()}:{core.sock.getsockname()[1]}"
                                                     if role == "host" else f" -> {core.server}"), flush=True)
    st = g.story
    st.reset_run()

    def go():
        st.clear_day()
        g.runner.stop("story")
        c = Coop(g, core)
        # level select: where the host starts (None: you walked into a friend's game on Steam, and never picked one)
        c.start_lv = max(0, min(len(LEVELS) - 1, int(level or 0))) if line is None else None
        g.coop = c
        c.start()

    if g.state == "title":
        st._leave_title(go)
    else:
        g.runner.stop_all()
        go()
    return core
