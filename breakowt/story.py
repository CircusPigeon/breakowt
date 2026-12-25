"""Story runner: title screen, days, steps, checkpoints, conversations, ending.

The seven days live in days.py. Every step is idempotent: it records a flag when it
finishes, and a restarted day skips any step whose flag is already set. World state
(doors, props, who's where) is rebuilt from flags at the start of each day, so a
checkpoint is just "which day" plus the flags and inventory at that moment.
"""
from __future__ import annotations

import math
import random
import uuid

from ursina import BoxCollider, Button, Entity, Quad, Text, Vec3, application, camera, color, destroy, mouse
from ursina import time as clock

from .days import BRUSH_OFF, DayScripts, DAYS
from .farmer import HEARING, OWN_DOORS, SIGHT_DAY
from .game import aim_camera
from .interact import Handler, Interactable
from .items import ITEMS
from .stock import STOCK_ITEMS
from .npc import FRIENDS, HERD_NAMES
from .pad import JOIN, spin
from .ui import C, CREAM, BRASS, DIM, PANEL, PANEL_LIGHT, gradient_quad, makeover_ui, txt
from . import models


def save_has_progress(save):
    """True once the player has really played: at least one story step finished.

    A save is written as soon as a day starts, so a bare 'New game, then quit' leaves a
    save with no finished steps; the title screen shouldn't offer Resume for that."""
    if not isinstance(save, dict) or not isinstance(save.get("flags"), dict):
        return False
    if save["flags"].get("game_finished"):
        return False    # the story's over: Resume would only replay the escape and the epilogue, again and again
    try:
        if int(save.get("day", 1)) > 1:
            return True
    except (TypeError, ValueError):
        return False
    return any(str(k).startswith("d1_") and v for k, v in save["flags"].items())

SHOP = [
    # key, label, price, description
    ("rock_pouch", "Rock Pouch", 2, "Carry six rocks instead of three. Yours to keep, every playthrough."),
    ("rubber_chicken", "Rubber Chicken", 3, "Squeaky, throwable, and it doesn't conduct electricity."),
    ("moustache", "Fake Moustache", 4, "Wear it with a straw hat and Chuck will think you're Dale. Walk, don't run."),
    ("coffee", "Suspiciously Strong Coffee", 2, "Gallop twice as long for the rest of the day. Drink it here."),
    ("tincan", "Mysterious Tin Can", 5, "No refunds."),
    ("shells", "Two Shotgun Shells", 6, "For a gun you don't have yet. Epicowrus doesn't ask what for."),
]
# drunk on the spot, bought again each time. The Rock Pouch is yours for good; the rest (stock.STOCK_ITEMS) go into
# the stock you share with co-op, and stay there, playthrough after playthrough, until you use them up.
CONSUMABLE = ("coffee",)


def shop_entries(shop, stock, owned):
    """Epicowrus' shelf for ui.open_shop: (icon key, label, price, description, sold out). Things that go into the
    shared stock say how many you already have (single player and co-op both sell from here)."""
    out = []
    for key, label, price, desc in shop:
        n = stock.get(key, 0)
        if n and key in STOCK_ITEMS:
            label = f"{label}  (you have {n})"
        out.append((key if key != "rock_pouch" else "rock", label, price, desc, owned(key)))
    return out


# the herd's chatter, Monday to Wednesday: it's all weather
HERD_LINES = [
    "Moo. (The truck comes, someone goes, the grass grows back. It's like weather. You don't argue with weather.)",
    "Moo. (Chuck counted us last night. It's nice to be counted. It means you matter. Numerically.)",
    "Moo. (Somebody's on the list this week. We don't say who. It's polite.)",
    "Moo. (The grass by the fence tastes the same as the other grass. I keep checking. That's empiricism.)",
    "Moo. (Chuck scratched my ears yesterday, then looked at my rump for a really long time. Kindness with an "
    "invoice.)",
    "Moo. (Four stomachs. I've processed more than any philosopher alive. Mostly grass. Some regret.)",
    "Moo. (Moogenes says he's descended from royalty. So is everyone, if you go back far enough. Also from "
    "bacteria.)",
    "Moo. (The rooster's writing a history of the coop. Eight volumes. The hens are in none of them. The hens "
    "are an oral tradition.)",
    "Moo. (I'm going to stand here, then over there. Zeno says I'll never arrive. Zeno has never met a salt "
    "lick.)",
    "Moo. (Epicowrus sold me a 'Golden Clover'. It was a regular clover, painted. Value is a shared "
    "hallucination.)",
    "Moo. (My mother said 'you are what you eat'. Then she got eaten. The syllogism was grim for everyone.)",
    "Moo. (Moothagoras won't eat meat. Very brave. We're cows. He keeps saying that's not the point.)",
]
# Thursday on, after the first funeral the farm has ever had
HERD_LINES_LATE = [
    "Moo. (I said 'it's like weather' for nine years. I've stopped saying it. It sounds different out loud.)",
    "Moo. (They held a funeral. For Archimoodes, the one with the circles. I didn't know we were allowed to have "
    "those. Nobody ever said we weren't.)",
    "Moo. (I went to say a name I'd stopped saying. It came straight back. Names do that.)",
    "Moo. (Chuck calls us 'the girls'. Then 'the inventory'. The distance between those words is the whole "
    "industry.)",
    "Moo. (Moothagoras has said it for years: one soul in all of us, even Chuck. I used to laugh. He never "
    "stopped saying it. I stopped laughing.)",
    "Moo. (Epicowrus says death is nothing to us. Fine. It's everything before it I'd like to discuss.)",
    "Moo. (They named the bull after a floor cleaner. Heifercleitus told me. I keep thinking about who gets to "
    "do the naming.)",
    "Moo. (If you see Echo, don't tell her anything. Not even this. By supper the whole herd will think it was "
    "their idea.)",
    "Moo. ('Free range.' I've ranged for years. None of it was free.)",
    "Moo. (I'm not scared of Sunday. I'm scared of Dale. Nobody's seen Dale. Dale is a Platonic horror.)",
]



# when the herd has told you everything it has to say
HERD_SHRUGS = [
    "Moo.",
    "Moo. (Mm.)",
    "Moo. (Chewing. Come back later.)",
    "Moo. (I've nothing new. Ask Echo. Actually, don't.)",
    "Moo. (Same grass as yesterday. Same opinion.)",
]

# the first thing a named herd cow says to you (after that, the herd's general chatter)
HERD_SAYS = {
    "Echo": "Moo. (...barbecue. Barbecue! That's what Chuck keeps saying. I don't know what it means. Everybody "
            "says it, so it must be nice.)",
    "Io": "Moo. (In the old story a god turns a girl into a heifer, and everyone agrees it's the worst thing that "
          "could happen to her. I've been a heifer all my life. Honestly? The grass is good.)",
    "Hera": "Moo. (The poets called the queen of the gods 'cow-eyed'. It was a compliment. Chuck calls me 'a good "
            "eater'. Also a compliment, I'm told.)",
    "Cassandra": "Moo. (Every other Thursday the truck comes and takes one of us. I say so every time. I'm right "
                 "every time. Nobody listens. They say I'm being negative.)",
    "Zeno": "Moo. (To reach the fence you first have to get halfway. Then half of what's left. Then half again. "
            "You never arrive. I proved it, so I stopped walking. It's very restful.)",
    "Achilles": "Moo. (Zeno says I could never catch a tortoise. Fine. I've never needed to. Nobody here's going "
                "anywhere.)",
    "Plato": "Moo. (Everything here's a shadow of a perfect Form. Somewhere there's a perfect pasture and a perfect "
             "cow, and the perfect cow never gets eaten. I find that very comforting. About her.)",
    "Aristotle": "Moo. (Nature makes nothing without a purpose. Grass is for cows, cows are for people. It's all "
                 "very orderly. Don't look at me like that.)",
    "Homer": "Moo. (There's an old poem where sailors eat the Sun's cattle, and the gods drown every one of them "
             "for it. Nobody ever tells that one at a barbecue.)",
    "Aesop": "Moo. (In every fable I know, the animals talk and the humans learn something. Out here the animals "
             "talk and the humans learn a recipe.)",
    "Hercules": "Moo. (I could lift that gate off its hinges, you know. I've never tried. It seemed rude.)",
    "Helen": "Moo. (They named me after the most beautiful woman in Greece. Chuck says I'll 'dress out nice'. I "
             "think that's the same compliment.)",
    "Medusa": "Moo. (One look from me and Chuck's supposed to turn to stone. I've tried it twice. He scratched my "
              "ears.)",
    "Pandora": "Moo. (There's a box in the shed Chuck says never to open. I haven't. Somebody should. Not me.)",
    "Narcissus": "Moo. (I spend a lot of time looking at myself in the pond. Somebody ought to. Chuck only ever "
                 "looks at my rump.)",
    "Prometheus": "Moo. (Somebody stole fire from the gods and gave it to the humans. That's how barbecues "
                  "started. Thanks, mate.)",
    "Icarus": "Moo. (I'd fly over the fence. But you know how that story ends.)",
    "Midas": "Moo. (Everything Chuck touches turns into money. He's touched all of us.)",
    "Orpheus": "Moo. (If you ever go into that plant to bring somebody back out, don't look round. That's the only "
               "advice I've got.)",
    "Sisyphus": "Moo. (Every day I lick the salt lick a little smaller. Every Monday Chuck brings a new one. One must "
                "imagine me happy. I'd rather you didn't.)",
    "Antigone": "Moo. (Somebody should bury them. Every one the truck's taken. Nobody ever has. I think about it, "
                "and then I stop, because it's Thursday again.)",
    "Euclid": "Moo. (A straight line is the shortest way between two points. The truck goes the long way round the "
              "coop. I've never known why that bothers me.)",
    "Penelope": "Moo. (I've been waiting years for somebody to come and get us out. I thought it'd be someone "
                "taller.)",
    "Hector": "Moo. (Hector fought for his city and lost. I'd fight for the pasture if anyone asked. Nobody asks. "
              "It's a pasture.)",
    "Thales": "Moo. (Everything is water, I always say. Then Chuck drinks a beer and I lose the thread.)",
    "Hippocrates": "Moo. (First, do no harm. I keep saying it to Chuck. He keeps hearing 'moo'.)",
    "Psyche": "Moo. (Chuck says we haven't got souls. Moothagoras says we have. I keep out of it. It's above my pay "
              "grade, and I don't get paid.)",
    "Demeter": "Moo. (I'm named after the goddess of the harvest. Nobody's ever told me whether I'm the one "
               "harvesting or the harvest.)",
}


class CodeText(Entity):
    """What's typed into the join box, big and in the middle of it, with a bar where the next letter goes. (The box's own
    text starts at the left, a little low.)"""

    def __init__(self, field, parent, font):
        super().__init__(parent=parent)
        self.field, self.shown, self.t = field, None, 0.0
        self.size = field.scale_x * 0.92
        self.label = Text("", parent=self, position=(field.x, field.y, -0.05), origin=(0, 0), color=CREAM, use_tags=False)
        if font:
            self.label.font = font
        self.bar = Entity(parent=self, model="quad", color=BRASS, scale=(0.0028, 0.042), position=(field.x, field.y, -0.05))
        f = field.text_field
        f.text_entity.enabled = f.cursor.enabled = False
        self.update()

    def update(self):
        f = self.field.text_field
        if f.cursor.enabled or f.text_entity.enabled:
            f.text_entity.enabled = f.cursor.enabled = False
        now = f.text, int(f.cursor.x)
        self.t += clock.dt
        if now != self.shown:
            self.shown, self.t = now, 0.0
            s = f.text.upper()
            self.label.scale = 1.0
            self.label.text = s
            wide = self.label.width if s else 0.0
            self.label.scale = k = min(1.75, self.size / wide if wide else 1.75)
            # (every letter's as wide as the next in this font, so the bar's place is a matter of counting)
            each = wide * k / len(s) if s else 0.0
            self.bar.x = self.field.x + (now[1] - len(s) / 2) * each + (0.004 if s else 0.0)
        self.bar.visible = self.t % 1.0 < 0.6


class Story(DayScripts):
    def __init__(self, g):
        self.g = g
        self.music_locked = False
        self.base_music = "music_pasture"
        self.day = 0
        self.cur = None
        self.cur_save = False
        self.cur_cheat = None
        self.hooks: dict = {}
        self.day_hooks: dict = {}
        self.hint_text = ""
        self.marks: list = []
        self.props: dict = {}
        self.title_root = None
        self.title_sel = 0
        self.title_buttons: list = []
        self.title_mode = "main"
        self.cam_t = 0.0
        self.talk_i: dict = {}
        self.fx: list = []
        self.enemy = None
        self.ending = False
        DayScripts.__init__(self)

    # ------------------------------------------------------------------
    # flags
    # ------------------------------------------------------------------
    @property
    def flags(self):
        return self.g.flags

    def done(self, key):
        return bool(self.g.flags.get(key))

    def setf(self, key, val=True):
        self.g.flags[key] = val

    # ------------------------------------------------------------------
    # lifecycle
    # ------------------------------------------------------------------
    def start(self, day=0):
        if day and 1 <= day <= 7:
            self.new_game(day)
        else:
            self.to_title()

    def reset_run(self):
        g = self.g
        g.flags = {"_run_id": uuid.uuid4().hex}
        g.stats = {}
        g.inv.items = {}
        g.inv.order = []
        g.inv.bought = {}
        g.inv.sel = 0
        g.player.has_bell = True
        g.player.set_disguise(False)
        g.player.health = g.player.max_health
        self.talk_i = {}

    def new_game(self, day=1):
        self.g.moodals.refund_attempt()     # whatever a run that never reached its next checkpoint used comes back
        self.reset_run()
        self.canon_before(day)
        self.apply_owned(day)
        self._leave_title(lambda: self.start_day(day))

    def apply_owned(self, day=None):
        """Things bought from Epicowrus, and favours' rewards, in any playthrough come with you (unless this run
        already has them)."""
        g = self.g
        for k in g.moodals.owned():
            if k in CONSUMABLE or k in STOCK_ITEMS or self.flags.get(f"shop_{k}"):
                continue
            self.setf(f"shop_{k}")
            if k == "rock_pouch":
                self.setf("rock_pouch")
            elif k in ITEMS:
                g.inv.add(k, silent=True)
        # bought things: what you carry of them is what's in the stock you share with co-op (found shells stay)
        g.inv.sync_bought(g.moodals.stock(), STOCK_ITEMS)
        g.refresh_hotbar()
        for perk in g.moodals.perks():
            if self.flags.get(f"perk_{perk}"):
                continue
            self.setf(f"perk_{perk}")
            if perk == "star_chart":
                self.setf("star_chart")
            elif perk == "horseshoe" and not self.flags.get("horseshoe_used"):
                g.inv.add("horseshoe", silent=True)
        self.apply_purchases(day)

    def apply_purchases(self, day=None, silent=True):
        """Deliver durable receipts once per checkpoint, including after a rewind."""
        g = self.g
        day = g.day if day is None else day
        for receipt in g.moodals.pending_purchases(self.flags):
            key = receipt["key"]
            if key == "shells":
                g.inv.add("shells", 2, silent=silent)
            elif receipt.get("day") == day:
                self.setf("coffee")
                self.setf("_coffee_day", day)
                if not silent:
                    g.ui.toast("You drink it on the spot. Gallop for longer today.", "coffee")
            self.flags.setdefault("_purchases", []).append(receipt["id"])

    def continue_game(self):
        d = self.g.load_save()
        if not save_has_progress(d):
            self.new_game(1)
            return
        self._leave_title(lambda: self.load_from_save(d))

    def _leave_title(self, then):
        """Fade the title to black first: closing it moves the camera into the cow's head, and that
        view shouldn't flash up before the day card."""
        g = self.g
        if g.state != "title" or self.title_root is None:
            self.close_title()
            then()
            return
        def nothing():
            pass
        for b in self.title_buttons:
            b.on_click = nothing
            b.on_mouse_enter = nothing
            b.on_mouse_exit = nothing
        self.title_buttons = []     # no second pick while the fade runs

        def go():
            g.audio.music_stop(0.5)
            yield from g.fade_out(0.5)
            self.close_title()
            then()
        g.runner.start(go(), name="title_out")

    def load_from_save(self, d):
        # back to the checkpoint (Restart checkpoint, Resume): bought things used since it come back
        self.g.moodals.refund_attempt()
        self.reset_run()
        self.g.apply_save(d)
        self.apply_owned(int(d.get("day", 1)))
        self.start_day(int(d.get("day", 1)))

    def start_day(self, n):
        g = self.g
        g.runner.stop("story")
        g.runner.stop("interact")
        g.runner.stop("caught")
        g.runner.stop_tag("day")
        g.busy = False
        g.state = "play"
        g.set_mouse(True)
        g.runner.start(self._run_day(n, recover_items=False), name="story")

    def _run_day(self, n, recover_items=True):
        g = self.g
        # whatever was on (the title theme, last night's music) leaves with the picture; the card has only its sting
        g.audio.music_stop(1.0)
        if g.ui.fade_alpha < 0.99:
            yield from g.fade_out(0.6)
        if recover_items:
            g.inv.from_dict(g.checkpoint_inventory())
            g.refresh_hotbar()
        self.clear_day()
        self.day = n
        g.day = n
        if self.flags.get("_coffee_day") != n:
            self.flags.pop("coffee", None)
            self.flags.pop("_coffee_day", None)
        # a day restarted from a mid-day checkpoint skips its opening step, which is where the
        # screen fades in; step() notices and fades in (and puts the light back) instead
        self.resume_time = self.flags.get("_time")
        self.day_skipped = False
        self.day_ran = False
        info = DAYS[n]
        g.day_title = info["name"]
        g.day_sub = info["sub"]
        g.ui.set_day(info["name"], info["sub"])
        self.setf("max_day", max(n, self.flags.get("max_day", 1)))
        g.event("day_start", day=n)
        self.apply_world_flags()
        getattr(self, f"setup_day{n}")()
        g.refresh_hotbar()
        g.save_checkpoint()
        g.cutscene_start(letterbox=False)
        g.ui.show_hud(False)
        yield 0.3
        yield from g.card(info["card"], info["card_sub"] + "\n" + info["sub"], dur=3.2)
        g.cutscene_end_now()
        g.ui.show_hud(True)
        # the day's own music, now: its opening cutscene starts this same frame, and Game._music_logic waits out
        # cutscenes, so otherwise nothing would change it until the player has control
        if not self.music_locked:
            g.audio.music_play(self.base_music, 0.7, fade=2.5)
        yield from getattr(self, f"day{n}")()

    def clear_day(self):
        """Tear down everything a day created."""
        g = self.g
        g.ia.clear_scope("step")
        g.ia.clear_scope("day")
        self.hooks = {}
        self.day_hooks = {}
        self.marks = []
        self.hint_text = ""
        self.cur = None
        self.cur_save = False
        self.cur_cheat = None
        self.radio_on = None
        for projectile in g.player.projectiles:
            if projectile.alive:
                destroy(projectile.ent)
            projectile.alive = False
        g.player.projectiles = []
        g.restricted_fn = None
        g.noise_masks = []
        g.flags.pop("_hiding", None)
        for e in list(g.enemies):
            if hasattr(e, "remove"):
                e.remove()
        g.enemies = []
        self.enemy = None
        if g.vehicle is not None:
            g.vehicle.leave()
        g.cutscene_end_now()
        g.ui.set_boss("", 0, False)
        g.ui.set_health(0, 0, False)
        g.ui.show_hud(True)
        g.ui.close_modal()
        g.ui.set_center_text("")
        g.ui.title_card("", "", 0)
        cr = getattr(self, "credits_root", None)
        if cr is not None:
            destroy(cr)
            self.credits_root = None
        self.hide_overlay()
        for k in list(self.props):
            self.remove_prop(k)
        for k in list(g.world.items):
            g.world.remove_item(k)
        for k in [k for k in g.ia.items if k.startswith(("st_", "dropped_"))]:
            g.ia.remove(k)
        for f in self.fx:
            if hasattr(f, "remove"):
                f.remove()
        self.fx = []
        self.dale = self.dale_truck = self.argument = None
        g.audio.stop_all_loops(0.5)
        self.music_locked = False
        g.player.frozen = False
        g.player.health = g.player.max_health
        g.player.set_disguise(False)
        f = g.farmer
        f.boss = None
        f.door_keys = OWN_DOORS
        f.detect = True
        f.flashlight = False
        f.hearing = HEARING
        f.range_day = SIGHT_DAY
        f.walk_run = False
        f.trip_rate = 1 / 90.0
        f.dale_greeted = False
        if f.sleeping:
            f.wake()
        f.sleeping = False
        f.set_outfit("day")
        f.set_tool(None)
        f.set_visible(True)
        f.set_routine([])
        g.player.crouch_toggle = False

    def to_title(self):
        g = self.g
        g.runner.stop_all()
        if g.log:
            g.log.note("the title screen")
        self.clear_day()
        self.ending = False
        g.state = "title"
        g.player.body.enabled = False
        g.audio.stop_everything()
        g.ui.show_hud(False)
        g.ui.set_fade(0.0)
        g.set_mouse(False)
        g.farmer.set_visible(False)
        g.env.set_preset("sunset")
        g.ambience("day")
        g.audio.music_play("music_title", 0.8, fade=1.0)
        for c in g.cows.values():
            c.set_visible(True)
        for h in g.herd:
            h.model.enabled = True
            h.col.enabled = True
            h.state = "graze"
            h.path = []
        self.scatter_herd()
        self.place_friends_default()
        g.cam_detach()
        camera.rotation = (0, 0, 0)
        self.cam_t = 0.0
        self.open_title()

    # ------------------------------------------------------------------
    # title screen
    # ------------------------------------------------------------------
    def open_title(self, mode="main"):
        self.close_title_ui()
        g = self.g
        self.title_mode = mode
        r = Entity(parent=camera.ui)
        self.title_root = r
        A = g.ui.aspect
        # a soft dark band behind the menu so it reads over the bright sky
        mk = makeover_ui()
        if mk:
            # a band that fades out to the right instead of a hard-edged box, and a vignette along the bottom
            gradient_quad(r, 1.0, 1.2, (0.03, 0.02, 0.015, 0.72), (0.03, 0.02, 0.015, 0.0), x=-A / 2 + 0.5, z=0.5)
            sh = Text("BREAKOWT", parent=r, x=-A / 2 + 0.08 + 0.006, y=0.34 - 0.008, scale=5.2, color=C(0, 0, 0, 0.55),
                      origin=(-0.5, 0), z=0.1)
            if g.fonts.get("title"):
                sh.font = g.fonts["title"]
        else:
            Entity(parent=r, model="quad", color=C(0, 0, 0, 0.35), scale=(0.62, 1.2), x=-A / 2 + 0.36, z=0.5)
        t = Text("BREAKOWT", parent=r, x=-A / 2 + 0.08, y=0.34, scale=5.2, color=C(0.98, 0.95, 0.86, 1),
                 origin=(-0.5, 0))
        if g.fonts.get("title"):
            t.font = g.fonts["title"]
        if mk:
            Entity(parent=r, model="quad", color=C(0.99, 0.96, 0.9, 0.6), scale=(0.44, 0.003),
                   x=-A / 2 + 0.09 + 0.22, y=0.285)
        # the subtitle in brass, in the title's own face (it was the body font; Ethan wanted another font, still yellow).
        # A plain Text with its shadow copy drawn first, as BREAKOWT is: a heading's shadow child draws over this font
        sub_sh = Text("SEVEN DAYS TO STEAK", parent=r, x=-A / 2 + 0.09 + 0.003, y=0.25 - 0.004, scale=1.45,
                      color=C(0, 0, 0, 0.5), origin=(-0.5, 0), z=0.1)
        sub = Text("SEVEN DAYS TO STEAK", parent=r, x=-A / 2 + 0.09, y=0.25, scale=1.45, color=BRASS, origin=(-0.5, 0))
        if g.fonts.get("title"):
            sub_sh.font = sub.font = g.fonts["title"]
        opts = []
        save = g.load_save()
        if not save_has_progress(save):
            save = None
        if mode == "main":
            opts.append(("Story", lambda: self.open_title("story")))
            opts.append(("Co-op", lambda: self.open_title("coop")))
            opts.append(("Moo-dals", self._title_moodals))
            opts.append(("Settings", self._title_settings))
            opts.append(("Quit", self._quit))
        elif mode == "story":
            Text("One cow, one farm, seven days.", parent=r, x=-A / 2 + 0.09, y=0.17, scale=0.9, color=CREAM, origin=(-0.5, 0))
            if save:
                d = int(save.get("day", 1))
                opts.append((f"Resume  ({DAYS[d]['name']})", self.continue_game))
            opts.append(("New game", lambda: self._new_game_checked(1, save, "story")))
            # every day is open from the start; a chapter sets up what the earlier days would have
            opts.append(("Chapter select", lambda: self.open_title("chapters")))
            opts.append(("Back", lambda: self.open_title("main")))
        elif mode == "confirm":
            # starting over writes a new save over the one Resume loads, so ask first
            d, back = self._confirm
            had = DAYS[int(save.get("day", 1))]["name"] if save else ""
            Text(f"This replaces your saved game ({had}). Resume won't go back to it.", parent=r,
                 x=-A / 2 + 0.09, y=0.17, scale=1.0, color=CREAM, origin=(-0.5, 0))
            opts.append(("Start over" if d == 1 else f"Start on {DAYS[d]['name']}", lambda: self.new_game(d)))
            opts.append(("Back", lambda: self.open_title(back)))
        elif mode == "coop":
            from .coop import ORDER
            many = {4: "four", 5: "five", 6: "six"}.get(len(ORDER), str(len(ORDER)))
            Text(f"Two to four cows, one farm, {many} levels. Play with friends, or both cows yourself.",
                 parent=r, x=-A / 2 + 0.09, y=0.17, scale=0.9, color=CREAM, origin=(-0.5, 0))
            opts.append(("New game", lambda: self._coop_pick(0, "coop")))
            opts.append(("Level select", lambda: self.open_title("coop_levels")))
            opts.append(("Back", lambda: self.open_title("main")))
        elif mode == "coop_levels":
            from .coop import LEVELS, ORDER
            Text("Pick a level.", parent=r, x=-A / 2 + 0.09, y=0.17, scale=0.9, color=CREAM, origin=(-0.5, 0))
            for i, n in enumerate(ORDER):
                # n is bound now (n=n): a bare closure would read the loop variable later, after the button
                # loop below has reused names, which is how every level once opened level 3
                opts.append((f"Level {i + 1}: {LEVELS[n]['name']}", (lambda n=n: self._coop_pick(n, "coop_levels"))))
            opts.append(("Back", lambda: self.open_title("coop")))
        elif mode == "coop_how":
            from .coop import LEVELS, level_no
            lv = self.coop_level
            Text(f"Level {level_no(lv)}: {LEVELS[lv]['name']}. How do you want to play it?", parent=r,
                 x=-A / 2 + 0.09, y=0.17, scale=0.9, color=CREAM, origin=(-0.5, 0))
            opts.append(("Host a game", (lambda lv=lv: self._coop_host(lv))))
            opts.append(("Join a game", (lambda: self.open_title("coop_join"))))
            opts.append(("Single player (play both cows)", (lambda lv=lv: self._coop_solo(lv))))
            opts.append(("Back", (lambda back=self.coop_back: self.open_title(back))))
        elif mode == "coop_join":
            from ursina import InputField
            Text("Type the join code on the host's screen.", parent=r, x=-A / 2 + 0.09, y=0.185, scale=0.9,
                 color=CREAM, origin=(-0.5, 0))
            self.title_field = InputField(default_value=getattr(self, "coop_addr", ""), parent=r, x=-A / 2 + 0.3,
                                          y=0.1, scale=(0.46, 0.084), limit_content_to="0123456789.:abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ- ")
            self.title_field.active = True
            CodeText(self.title_field, r, self.g.fonts.get("mono"))
            opts.append(("Join", self._coop_join))
            opts.append(("Back", lambda: self.open_title("coop_how")))
        else:
            for d in range(1, 8):
                opts.append((f"{DAYS[d]['name']}: {DAYS[d]['card_sub']}",
                             (lambda d=d: self._new_game_checked(d, save, "chapters"))))
            opts.append(("Back", lambda: self.open_title("story")))
        self.title_buttons = []
        gap = 0.075 if len(opts) <= 7 else 0.064
        bh = 0.054
        top = 0.1 - (gap + 0.02 if mode == "coop_join" else 0.0)
        for i, (label, cb) in enumerate(opts):
            b = Button(parent=r, text=label, x=-A / 2 + 0.3, y=top - i * gap, scale=(0.46, bh),
                       color=PANEL_LIGHT, radius=0.25, text_origin=(-0.5, 0))
            if mk:
                # a brass tick at the button's left edge that shows when it's lit
                b._tick = Entity(parent=b, model=Quad(radius=0.5), color=C(0.98, 0.78, 0.25, 1),
                                 scale=(0.012, 0.5), x=-0.5 - 0.025, z=-0.01, enabled=False)
            b.text_entity.x = -0.45
            # the clickable area reaches halfway into the gaps, so there are no dead strips between buttons
            b.collider = BoxCollider(b, center=Vec3(0, 0, 0), size=Vec3(1, gap / bh, 1))
            b.on_click = cb
            b._cb = cb
            b.on_mouse_enter = (lambda i=i: self._title_hl(i))
            b.on_mouse_exit = (lambda i=i: self._title_unhover(i))
            self.title_buttons.append(b)
        self.title_sel = 0
        # nothing is lit until the mouse is over a button or a key picks one
        self._title_hl(0 if self.g.pad.active else None)
        Text("F11 fullscreen", parent=r, x=A / 2 - 0.03, y=-0.46, scale=0.8, color=DIM, origin=(0.5, 0))
        from .engine.buildinfo import VERSION, build_id
        Text(f"v{VERSION}  {build_id()}".strip() + ("   (playtest: keeping notes)" if self.g.log else ""), parent=r, x=-A / 2 + 0.03, y=-0.46, scale=0.8, color=DIM, origin=(-0.5, 0))

    def _new_game_checked(self, day, save, back):
        """New game or a chapter: straight in, unless that would overwrite a game Resume can still load."""
        if save:
            self._confirm = (day, back)
            self.open_title("confirm")
        else:
            self.new_game(day)
    def _coop_pick(self, lv, back):
        """A level picked (New game is level 1): how to play it comes next. back: the page Back returns to."""
        self.coop_level, self.coop_back = lv, back
        self.open_title("coop_how")

    def _coop_host(self, level=0):
        from . import coop
        coop.begin(self.g, "host", level=level)

    def _coop_solo(self, level=0):
        from . import coop
        coop.begin(self.g, "solo", level=level)

    def _coop_join(self):
        from . import coop
        f = getattr(self, "title_field", None)
        addr = (f.text if f is not None else "").strip()
        if not addr:
            self.g.ui.toast("Type the host's join code first.")
            return
        self.coop_addr = addr
        coop.begin(self.g, "join", addr, level=getattr(self, "coop_level", 0))

    def _title_hl(self, i):
        """Light up button i (None: none lit). The highlight always marks what a click or Enter would pick."""
        if i is not None:
            self.title_sel = i
        for k, b in enumerate(self.title_buttons):
            b.color = C(0.98, 0.78, 0.25, 0.95) if k == i else PANEL_LIGHT
            b.text_color = C(0.1, 0.08, 0.05, 1) if k == i else CREAM
            if getattr(b, "_tick", None) is not None:
                b._tick.enabled = k == i
                if k != i:
                    b.color = C(0.13, 0.1, 0.08, 0.82)
        self.title_lit = i

    def title_pad(self):
        """A controller's been picked up (or put down) on the title screen."""
        if self.title_buttons and self.g.pad.active and getattr(self, "title_lit", None) is None:
            self._title_hl(0)

    def _title_unhover(self, i):
        # leaving a button for empty space clears the highlight; moving onto a neighbour re-lights it
        if getattr(self, "title_lit", None) == i and not any(b.hovered for b in self.title_buttons):
            self._title_hl(None)

    def _title_moodals(self):
        """The Moo-dals page; Esc or Back returns to the title."""
        self.close_title_ui()
        self.g.ui.open_moodals(self.g, self._title_back)

    def _title_settings(self):
        self.close_title_ui()
        self.g.ui.open_settings(self._title_back)

    def _title_back(self):
        self.g.ui.close_modal()
        self.g.set_mouse(False)
        self.open_title("main")

    def _quit(self):
        self.g.save_settings()
        application.quit()

    def close_title_ui(self):
        if self.title_root is not None:
            destroy(self.title_root)
        self.title_root = None
        self.title_field = None
        self.title_buttons = []

    def close_title(self):
        g = self.g
        self.close_title_ui()
        g.ui.close_modal()
        g.cam_attach()
        g.farmer.set_visible(True)

    def title_update(self, dt):
        self.cam_t += dt
        a = self.cam_t * 0.035 + 2.2
        cx, cz = -10.0, -10.0
        r = 70.0
        pos = (cx + math.sin(a) * r, 26 + math.sin(self.cam_t * 0.05) * 3, cz + math.cos(a) * r)
        camera.position = pos
        aim_camera((cx * 0.5, 4, cz * 0.5))

    def title_input(self, key):
        if self.g.ui.modal in ("settings", "moodals"):
            if self.g.ui.ring_input(key):
                return
            if key == "escape":
                st = getattr(self.g.ui, "_modal_state", {}) or {}
                if st.get("back_cb"):
                    st["back_cb"]()
            return
        if not self.title_buttons:
            return
        if self.title_mode == "coop_join":
            # the address box takes the typing; only Enter and Esc are the menu's
            if key == "enter":
                self.g.audio.play("blip_hi", vol=0.4)
                self._coop_join()
            elif key == "escape":
                self.open_title("coop")
            elif self.g.pad.active and key.endswith("arrow"):
                f = self.title_field
                way = key.split()[0]
                f.text = (f.text[:-1] if way == "left" else f.text + JOIN[0] if way == "right" else
                          spin(f.text, 1 if way == "up" else -1, JOIN))
                self.g.audio.play("type", vol=0.5)
            return
        n = len(self.title_buttons)
        lit = getattr(self, "title_lit", None)
        if key in ("w", "up arrow", "scroll up"):
            self._title_hl((self.title_sel - 1) % n if lit is not None else n - 1)
            self.g.audio.play("blip", vol=0.3)
        elif key in ("s", "down arrow", "scroll down"):
            self._title_hl((self.title_sel + 1) % n if lit is not None else 0)
            self.g.audio.play("blip", vol=0.3)
        elif key in ("enter", "space", "e"):
            if lit is None:
                self._title_hl(self.title_sel)
                return
            self.g.audio.play("blip_hi", vol=0.4)
            self.title_buttons[self.title_sel]._cb()
        elif key == "escape" and self.title_mode != "main":
            back = {"confirm": self._confirm[1] if self.title_mode == "confirm" else "story", "chapters": "story",
                    "coop_levels": "coop", "coop_how": getattr(self, "coop_back", "coop"),
                    "coop_join": "coop_how"}
            self.open_title(back.get(self.title_mode, "main"))

    # ------------------------------------------------------------------
    # steps
    # ------------------------------------------------------------------
    def step(self, key, fn, hint="", cheat=None, save=True):
        """Run one step unless it's already done. Generator."""
        if self.done(key):
            self.day_skipped = True
            return None
        g = self.g
        if not getattr(self, "day_ran", True):
            self.day_ran = True
            if self.day_skipped:
                yield from self._resume_in()
        self.cur = key
        self.cur_save = save
        self.cur_cheat = cheat
        self.hint_text = hint
        self.hint_level = 0
        self.hooks = {}
        if g.log:
            g.log.step(DAYS[self.day]["name"], key)
        res = yield from fn()
        self.setf(key)
        if g.log:
            g.log.finished(key)
        g.ia.clear_scope("step")
        self.hooks = {}
        self.marks = []
        self.cur = None
        self.cur_save = False
        self.cur_cheat = None
        if save:
            g.save_checkpoint()
        return res

    def save_progress(self):
        """Checkpoint only milestones whose step can rebuild its partial state.

        Sunday deliberately replays its escape sequence as a whole, so its
        save=False steps must never gain a checkpoint through an interaction.
        """
        if self.cur is not None and self.cur_save:
            return self.g.save_checkpoint()
        return False

    def _resume_in(self):
        g = self.g
        rt = self.resume_time
        if isinstance(rt, (list, tuple)) and len(rt) == 2 and rt[0] == self.day:
            g.set_time(rt[1])
        if g.ui.fade_alpha > 0.01:
            yield from g.fade_in(1.0)

    def hook(self, name, fn):
        self.hooks[name] = fn

    def dhook(self, name, fn):
        self.day_hooks[name] = fn

    def _hook(self, name):
        return self.hooks.get(name) or self.day_hooks.get(name)

    def mark(self, *pts):
        """pts: (x, z, label) ... replaces the map markers (None: nothing to mark there any more). They're on the journal's map,
        and the nearest is what the yellow marker on the screen takes you to. A fourth thing, the key of the goal it's for:
        it goes when that's done; and a fifth, a function: it's there only while that says so."""
        self.marks = [p for p in pts if p is not None]

    def objectives(self, *objs):
        self.g.set_objectives(list(objs))

    def wait_all(self, *keys):
        return lambda: all(self.g.is_done(k) for k in keys)

    # ------------------------------------------------------------------
    # hooks called by the game
    # ------------------------------------------------------------------
    def update(self, dt):
        fn = self._hook("update")
        if fn:
            fn(dt)
        for f in self.fx:
            if getattr(f, "alive", True) and hasattr(f, "update"):      # (a script may have taken it away already)
                f.update(dt)
        self.fx = [f for f in self.fx if getattr(f, "alive", True)]

    def on_noise(self, pos, radius, source):
        fn = self._hook("noise")
        if fn:
            fn(pos, radius, source)

    def on_headbutt(self, eye, fwd):
        fn = self._hook("headbutt")
        return bool(fn(eye, fwd)) if fn else False

    def on_kick(self, pos, yaw):
        fn = self._hook("kick")
        return bool(fn(pos, yaw)) if fn else False

    def on_projectile_land(self, proj, p):
        fn = self._hook("land")
        if fn:
            fn(proj, p)

    def on_player_moo(self):
        fn = self._hook("moo")
        return bool(fn()) if fn else False

    def on_player_defeated(self):
        fn = self._hook("defeated")
        if fn:
            fn()

    def on_caught(self):
        fn = self._hook("caught")
        return bool(fn()) if fn else False

    def caught_line(self):
        fn = self._hook("caught_line")
        return fn() if fn else None

    def after_caught(self):
        g = self.g
        g.flags.pop("_hiding", None)
        self.hide_overlay()
        g.player.frozen = False
        if g.player.disguised and g.inv.has("moustache"):
            # caught in it: that's what the moustache was for, and Chuck keeps it (a bought thing, used up)
            g.inv.remove("moustache")
            g.ui.toast("Chuck peeled the moustache off you and kept it.", "moustache")
        g.player.set_disguise(False)
        fn = self._hook("after_caught")
        if fn and fn():
            return
        self.return_to_pasture()

    def return_to_pasture(self):
        g = self.g
        g.player.teleport(-24.5, 0, -34.5, 270)
        f = g.farmer
        f.teleport((-14.5, 0, -36.5), 90)
        f.path = []
        f.resume_routine()

    def use_item(self, sel):
        fn = self._hook("use")
        if fn and fn(sel):
            return True
        g = self.g
        p = g.player
        if sel == "shotgun":
            g.fire_shotgun()
            return True
        if sel == "score":
            return self.score_use()
        if sel == "moustache":
            if p.disguised:
                p.set_disguise(False)
                g.examine("You take the moustache off. You're a cow again.")
            elif g.inv.has("hat"):
                p.set_disguise(True)
                g.examine("Moustache on, hat on. You are Dale now. Walk like Dale. Dale does not gallop.")
            else:
                g.examine("A moustache on its own just makes you a cow with a moustache. You need a straw hat too. "
                          "Chuck keeps spares in his wardrobe.")
            return True
        uses = {
            "page": "MON fix fence (AGAIN). TUE oil tractor. THU truck #12. SUN #47 BBQ w/ Dale!!! Buy charcoal.",
            "photo": "Chuck and Big Ajax, Best in Show 2009. Big Ajax looks like he's planning something. Heifercleitus "
                     "would want this.",
            "plank": "It's a plank. The cattle grid wants three of them.",
            "sparkplug": "It smells of vinegar and Chuck's dentures. It goes in the tractor.",
            "jerrycan": "Diesel. It goes in the tractor, not in you.",
            "glasses": "Everything's blurry and huge. So this is how Chuck sees you. Moothagoras wants these.",
            "bucket": "A rusty bucket. Moogenes wants it. Moogenes wants to WEAR it.",
        }
        if sel in uses:
            g.examine(uses[sel])
            return True
        return False

    def hint(self):
        fn = self._hook("hint")
        h = (fn() if fn else None) or self.hint_text
        if isinstance(h, (tuple, list)):
            # tiered: a nudge first, then (asked again) more of the answer
            lvl = min(getattr(self, "hint_level", 0), len(h) - 1)
            self.hint_level = lvl + 1
            return h[lvl] + ("  [H again for more]" if lvl < len(h) - 1 else "")
        return h or "Nothing to do right now but chew. Talk to the others, or explore."

    def markers(self):
        """The places that still want you, (x, z, label) each."""
        g = self.g
        return [m[:3] for m in self.marks if (len(m) < 4 or not g.is_done(m[3])) and (len(m) < 5 or m[4]())]

    def where(self, key, else_=(0.0, 0.0)):
        """(x, z) of something you can look at or pick up."""
        ia = self.g.ia.get(key)
        return (ia.pos[0], ia.pos[2]) if ia is not None else else_

    # ------------------------------------------------------------------
    # debug
    # ------------------------------------------------------------------
    def debug_skip_step(self):
        if self.cur is None:
            return
        if self.cur_cheat:
            self.cur_cheat()
        self.setf(self.cur)
        self.g.ui.popup_sub(f"[debug] skipped {self.cur}", 2)
        self.start_day(self.day)

    def debug_next_day(self):
        n = min(7, self.day + 1)
        self.canon_day(self.day)
        self.start_day(n)

    # ------------------------------------------------------------------
    # conversations
    # ------------------------------------------------------------------
    def default_talk(self, key):
        g = self.g
        fn = self._hook(f"talk:{key}")
        if fn:
            res = yield from fn()
            return res
        res = yield from self.ordinary_talk(key)
        return res

    def ordinary_talk(self, key):
        """Everything but a step's own conversation: favours, the philosophers' comments, Epicowrus' shop, and
        the day's chatter."""
        g = self.g
        res = yield from self.side_quest_talk(key)
        if res:
            return True
        if key == "mooriarty" and self.done("mooriarty_met"):
            # today's word from Epicowrus first (once), then the shop
            intro = None
            if self.talk_i.get(f"{self.day}:{key}", 0) < len(self.chatter(key)):
                intro = self._next_chat(key)
            yield from self.shop(intro)
            return True
        yield from self.idle_talk(key)
        return True

    def _next_chat(self, key):
        lines = self.chatter(key) or [[(key, "Moo.")]]
        k = f"{self.day}:{key}"
        i = self.talk_i.get(k, 0)
        self.talk_i[k] = i + 1
        if i < len(lines):
            return lines[i]
        bo = BRUSH_OFF.get(key) or ["Moo."]
        return [(key, bo[(i - len(lines)) % len(bo)])]

    def idle_talk(self, key):
        """Today's conversations, each once; after that a short brush-off, never the same conversation again."""
        yield from self.g.talk(self._next_chat(key))
        return True

    def herd_talk(self, cow):
        g = self.g
        fn = self._hook("herd_talk")
        if fn:
            res = yield from fn(cow)
            if res:
                return True
        g.event("herd_talk", idx=cow.idx)
        n = self.talk_i.get(f"herd{cow.idx}", 0)
        if n == 0 and cow.name in HERD_SAYS:
            line = HERD_SAYS[cow.name]
        else:
            # one deck for the whole herd: nobody says what another cow already told you. When it runs out,
            # they've got nothing new, and say so.
            late = self.day >= 5 or self.done("moozart_gone")
            pool = HERD_LINES_LATE if late else HERD_LINES
            dk = "herd_deck_late" if late else "herd_deck"
            if dk not in self.talk_i:
                self.talk_i[dk] = random.sample(range(len(pool)), len(pool))
            deck = self.talk_i[dk]
            # (and nobody quotes herself: Zeno doesn't say "Zeno says")
            j = next((j for j in range(len(deck) - 1, -1, -1) if cow.name not in pool[deck[j]]), None)
            line = pool[deck.pop(j)] if j is not None else random.choice(
                [ln for ln in HERD_SHRUGS if cow.name not in ln] or ["Moo."])
        self.talk_i[f"herd{cow.idx}"] = n + 1
        yield from g.talk([(cow, line)])
        return True

    def side_quest_talk(self, key):
        """Handing over favors. Returns True if something happened."""
        g = self.g
        if key == "cowleen" and self.flags.get("ledger_read") and not self.flags.get("ledger_told"):
            self.flags["ledger_told"] = True
            yield from g.talk([
                ("cowleen", "You went inside the plant? ...What's in there?"),
                ("you", "Moo. (A book. We're all in it. Number, weight, grade. No names.)"),
                ("cowleen", "No. There wouldn't be. You don't name what you're going to weigh."),
                ("cowleen", "And we stop saying a cow's name the moment Chuck writes her number on a page. We've been "
                            "doing his bookkeeping for him. For years. And calling it manners."),
            ])
            self.save_progress()
            return True
        if key == "sirloin" and g.inv.has("bucket") and not self.done("sq_helm"):
            g.inv.remove("bucket")
            self.setf("sq_helm")
            g.cows["sirloin"].model.set_acc("bucket")
            g.audio.play("metal_clang", vol=0.8)
            yield from g.talk([
                ("sirloin", "A bucket. For me?"),
                ("you", "Moo. (You wanted a home nobody could sell.)"),
                ("sirloin", "Everything Chuck owns, he can sell. The field. The barn. Us. But nobody in history has "
                            "ever sold a bucket with a cow in it. The market won't touch it."),
                ("sirloin", "There. I live in it now."),
                ("you", "Moo. (It's on your head.)"),
                ("sirloin", "A house is a thing you live in. I live in this. Show me the flaw."),
                ("you", "Moo. (You're going to walk into the fence wearing that.)"),
                ("sirloin", "Then the fence will learn something about property."),
                ("sirloin", "...It smells like old paint and Chuck's feet. I've never been happier. Happiness is "
                            "very stupid and I recommend it."),
            ])
            g.side_quest("helm", state="done")
            self.save_progress()
            return True
        if key == "cowpernicus" and g.inv.has("glasses") and not self.done("sq_specs"):
            g.inv.remove("glasses")
            self.setf("sq_specs")
            self.setf("star_chart")
            g.moodals.add_perk("star_chart")
            g.cows["cowpernicus"].model.set_acc("glasses")
            yield from g.talk([
                ("cowpernicus", "Are those... reading glasses? Plus two-point-five?"),
                ("cowpernicus", "Oh. Oh no. The stars are points. I had a whole cosmology based on them being "
                                "smudges. Four years of work. Falsified in one second. This is what science feels "
                                "like. It's awful. It's wonderful."),
                ("cowpernicus", "And now I can see where Chuck CAN'T see. His blind spots are fixed geometry: every "
                                "bale, every clump of tall grass. Hold still, I'm charting it."),
                ("cowpernicus", "Done. Every hiding spot on the farm, on your map. Tab. The glasses did twenty "
                                "percent. I did eighty. I'd show you the working, but you'd feel inadequate."),
            ])
            g.side_quest("specs", state="done")
            g.ui.toast("Hiding spots marked on your map, in this playthrough and every one after", "glasses",
                       col=BRASS)
            self.save_progress()
            return True
        if key == "moomaw" and g.inv.has("photo") and not self.done("sq_photo"):
            g.inv.remove("photo")
            self.setf("sq_photo")
            yield from g.talk([
                ("moomaw", "Oh. Look at him. That big dumb handsome face. Two thousand pounds of not knowing "
                           "he was a product."),
                ("moomaw", "Best in Show, 2009. He ate half the ribbon. Then the judge's hat. He understood "
                           "prizes better than anyone: they're just things people give you before they take the "
                           "rest."),
                ("moomaw", "Chuck's standing next to him like they were friends. Ajax bit him ten minutes after this. "
                           "You can see Chuck's hand is already worried. That hand was right."),
                ("moomaw", "You know the story of the other Ajax, the hero? One night he went mad and slaughtered a "
                           "field of cattle, sure they were his enemies."),
                ("moomaw", "In the morning he saw what he'd done, and the shame of it killed him. Cattle, dear. By "
                           "mistake. Nobody has ever died of shame for doing it on purpose."),
                ("moomaw", "Here. His lucky horseshoe. He wore it on a string. It didn't work. Luck is a story "
                           "survivors tell."),
                ("moomaw", "But if Chuck grabs you, drop it at his feet. He's tripped on it twice. The man cannot "
                           "handle a horseshoe. Or grief. Or accountability."),
            ])
            g.inv.add("horseshoe")
            g.moodals.add_perk("horseshoe")
            self.setf("perk_horseshoe")
            g.side_quest("photo", state="done")
            self.save_progress()
            return True
        return False

    def shop(self, intro=None):
        g = self.g
        done = {"d": False}

        def owned(k):
            if k == "coffee":
                return bool(self.flags.get("coffee"))
            if k in CONSUMABLE or k in STOCK_ITEMS:
                return False        # stock items: buy as many as you like, each one's used up when it's used
            return k in g.moodals.owned() or self.done(f"shop_{k}")

        def entries():
            return shop_entries(SHOP, g.moodals.stock(), owned)

        def buy(key):
            k = "rock_pouch" if key == "rock" else key
            price = next(p for kk, _, p, _ in SHOP if kk == k)
            if owned(k):
                return
            if g.clovers() < price:
                g.audio.play("blip_lo", vol=0.5)
                g.ui.shop_say(f"That's {price} Golden Clovers and you have {g.clovers()}. Find them on the farm, or earn Moo-dals.")
                return
            if k in STOCK_ITEMS:
                # into the stock you share with co-op, and into your mouth
                n = g.moodals.buy_item(price, k)
                if not n:
                    return
                g.inv.add(k, n, bought=True)
            else:
                transaction = g.moodals.spend(price, k, keep=k not in CONSUMABLE,
                                             run_id=self.flags["_run_id"], day=g.day)
                if not transaction:
                    return
                if k not in CONSUMABLE:
                    self.setf(f"shop_{k}")
                if k == "rock_pouch":
                    self.setf("rock_pouch")
                    g.ui.toast("Rock Pouch: carry up to 6 rocks", "rock")
                else:
                    self.apply_purchases(silent=False)
            g.stats["bought"] = g.stats.get("bought", 0) + 1
            g.audio.play("clover", vol=0.6)
            g.refresh_hotbar()
            reopen()

        def close():
            g.ui.close_modal()
            g.set_mouse(True)
            done["d"] = True

        def reopen():
            g.ui.open_shop("THE GARDEN", entries(), g.clovers(), buy, close)

        yield from g.talk(intro or [("mooriarty", random.choice([
            "Psst. Over here. Take a look. Don't touch unless you're buying.",
            "Back again. I knew you would be. I know things.",
            "Golden Clovers only. Don't ask me where the merchandise comes from. Or where the clovers go.",
            "Every Moo-dal you earn, a clover finds its way to you. I don't make the rules. I sell the rules.",
        ]))])
        reopen()
        yield lambda: done["d"]

    # ------------------------------------------------------------------
    # modals as generators
    # ------------------------------------------------------------------
    def combo(self, digits=3, title="Combination lock"):
        g = self.g
        g.ui.open_combo(digits, title)
        yield lambda: g.ui._modal_state.get("result") is not None
        r = g.ui._modal_state.get("result")
        g.ui.close_modal()
        g.set_mouse(True)
        return r

    def password(self, answers, hint):
        g = self.g
        g.ui.open_password()
        tries = 0
        while True:
            yield lambda: g.ui._modal_state.get("result") is not None
            r = g.ui._modal_state.get("result")
            if r is False:
                g.ui.close_modal()
                g.set_mouse(True)
                return False
            if r.replace(" ", "") in answers:
                g.audio.play("ding", vol=0.6)
                g.ui.close_modal()
                g.set_mouse(True)
                return True
            tries += 1
            g.audio.play("blip_lo", vol=0.6)
            g.ui.password_message("Wrong password. " + (hint if tries >= 1 else ""))
            g.ui._modal_state["text"] = ""
            g.ui._modal_state["t"].text = "_"

    # ------------------------------------------------------------------
    # props and items the story places
    # ------------------------------------------------------------------
    def prop(self, key, ent):
        self.remove_prop(key)
        self.props[key] = ent
        return ent

    def remove_prop(self, key):
        e = self.props.pop(key, None)
        if e is not None:
            destroy(e)

    def item(self, key, model, pos, name, prompt, on_take, rot=0.0, scale=1.0, bob=False, spin=False, glow=0.0,
             radius=0.4, reach=2.6, cond=None):
        """A pickup in the world. on_take(g) may return a generator."""
        g = self.g
        ik = "st_" + key
        g.world.add_item(ik, model, pos, rot, scale, bob, spin, glow)
        ia = g.ia.add(Interactable(ik, pos, radius, name, None, prompt, reach))
        ia.handlers.append(Handler(prompt, on_take, cond, "global"))
        return ia

    def remove_item(self, key):
        g = self.g
        g.world.remove_item("st_" + key)
        g.ia.remove("st_" + key)

    def take_item(self, key, inv_key, n=1):
        self.remove_item(key)
        self.g.inv.add(inv_key, n)

    # ------------------------------------------------------------------
    # overlay (hiding in the wardrobe)
    # ------------------------------------------------------------------
    def show_overlay(self):
        self.hide_overlay()
        g = self.g
        A = g.ui.aspect
        r = Entity(parent=g.ui.root, z=-0.2)
        Entity(parent=r, model="quad", color=C(0.02, 0.015, 0.01, 0.96), scale=((A + 0.2) / 2 - 0.02, 1.2),
               x=-(A + 0.2) / 4 - 0.01)
        Entity(parent=r, model="quad", color=C(0.02, 0.015, 0.01, 0.96), scale=((A + 0.2) / 2 - 0.02, 1.2),
               x=(A + 0.2) / 4 + 0.01)
        txt(r, "Hiding in the wardrobe.  [E] Get out", 0, -0.44, 1.0, DIM, origin=(0, 0))
        self.overlay = r

    def hide_overlay(self):
        ov = getattr(self, "overlay", None)
        if ov is not None:
            destroy(ov)
        self.overlay = None

    # ------------------------------------------------------------------
    # friends
    # ------------------------------------------------------------------
    FRIEND_SPOTS = {
        "cowleen": (-49.0, 0, -16.0, 160),
        "moozart": (-39.0, 0, -52.0, 200),
        "sirloin": (-35.5, 0, -44.5, 300),
        "cowpernicus": (-46.5, 0, -30.0, 40),
        "mooriarty": (-71.8, 0, -27.5, 90),
        "moomaw": (-34.0, 0, -17.0, 250),
    }

    def place_friends_default(self):
        g = self.g
        for k, c in g.cows.items():
            x, y, z, yaw = self.FRIEND_SPOTS[k]
            c.teleport((x, y, z), yaw)
            c.stop()
            c.look = "player"
            c.graze = k in ("moomaw", "sirloin")

    # ------------------------------------------------------------------
    # small shared cutscene helpers
    # ------------------------------------------------------------------
    def face_each_other(self, a, b):
        a.yaw = math.degrees(math.atan2(b.x - a.x, b.z - a.z))
        b.yaw = math.degrees(math.atan2(a.x - b.x, a.z - b.z))

    def walk_npc(self, npc, target, speed=2.0, timeout=20.0):
        npc.goto(target, speed)
        t0 = self.g.env.time
        yield lambda: not npc.path or self.g.env.time - t0 > timeout
        if npc.path:
            # didn't make it in time: finish the move instantly so a cutscene never hangs
            npc.teleport(target)

    def lock_hud_music(self, name, vol=0.8, fade=1.5):
        self.music_locked = True
        self.g.audio.music_play(name, vol, fade)

    def unlock_music(self):
        self.music_locked = False

    # ------------------------------------------------------------------
    # ending
    # ------------------------------------------------------------------
    def epilogue(self):
        """Generator: a few short cards over black, then back to the title (no credits roll)."""
        g = self.g
        r = Entity(parent=g.ui.root, z=-0.95)
        self.credits_root = r
        for text in self.epilogue_lines():
            t = txt(r, text, 0, 0.02, 1.35, CREAM, origin=(0, 0), wrap=54, font=g.ui.fonts.get("serif"))
            t.color = C(1, 1, 1, 0)
            for k in range(24):
                t.color = C(0.98, 0.95, 0.86, k / 23)
                yield None
            yield 2.2 + len(text) * 0.03
            for k in range(16):
                t.color = C(0.98, 0.95, 0.86, 1 - k / 15)
                yield None
            destroy(t)
        destroy(r)
        self.credits_root = None

    def epilogue_lines(self):
        out = ["The herd crossed the county line by noon. Nobody counted them."]
        if self.done("chuck_shot"):
            out.append("Chuck's funeral fund raised eleven dollars. " +
                       ("None of it from Dale." if self.done("dale_cancelled") else "All from Dale."))
        else:
            out.append("Chuck grows soybeans now. He says it's for the money.")
        out += [
            "They made it to India. Cows are sacred there, but sacred doesn't pay rent, so they got jobs.",
            "Moodysseus drives a tractor, and answers to one name.",
        ]
        return out
