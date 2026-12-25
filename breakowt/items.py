"""Item catalog and inventory."""
from __future__ import annotations

import re


def the(name):
    """A thing's name in the middle of a sentence: "the rubber chicken", but "Chuck's rubber boot"."""
    if name.startswith("Your "):
        return name.lower()
    m = re.match(r"(.*?\w(?:'s|s'))\s+(.+)", name)
    return f"{m[1]} {m[2].lower()}" if m else f"the {name.lower()}"


# key: (label, description, icon, stackable, throwable, holdable)
# Every item earns its keep, and every one is on the hotbar. Q uses the one in your mouth: throws it, fires it,
# sets it down, puts it on. Keys and the like work by themselves (walk up to the lock); "holdable" only decides
# whether a new one goes straight into your mouth when you pick it up.
ITEMS = {
    "page": ("Soggy Planner Page", "A page out of Chuck's planner. Your number's down for Sunday, and so is "
                                   "charcoal.",
             "page", False, False, True),
    "pencil": ("Chuck's Pencil", "Chuck's, chewed at both ends. He can't keep count without it, and Archimoodes "
                                 "wants it for the plan.", "pencil", False, False, False),
    "rock": ("Rock", "[Q] throws it, and it makes a noise where it lands.", "rock", True, True, True),
    "pliers": ("Pliers", "They got your bell off. The handles are rubber, so you can get hold of a live wire with "
                         "them.", "pliers", False, False, False),
    "cowbell": ("Your Old Cowbell", "[Q] throws it, and anyone who hears it goes to look where it landed. You can "
                                    "pick it up again.", "cowbell", False, True, True),
    "radio": ("Chuck's Radio", "It only gets one station, and it's country songs about trucks. [Q] puts it down "
                               "playing, and Chuck comes over to switch it off. You can pick it up again after.", "radio", False, False, True),
    "glasses": ("Spare Reading Glasses", "Chuck's spare pair, +2.5. Moothagoras has been squinting at things for "
                                         "years.", "glasses",
                False, False, True),
    "bucket": ("Rusty Bucket", "Rusty, with a handle. Moogenes is looking for a home nobody can sell, and he "
                               "isn't fussy about the size.",
               "bucket", False, False, True),
    "boot": ("Chuck's Rubber Boot", "Size 13, and rubber, so it won't carry a current. [Q] throws it.", "boot", False, True, True),
    "rubber_chicken": ("Rubber Chicken", "It squeaks, and rubber won't carry a current. [Q] throws it.", "rubber_chicken", False,
                       True, True),
    "tractor_key": ("Tractor Key", "The key to the JOHN STEER, on a 'World's Okayest Farmer' key ring. You needn't "
                                   "hold it: just climb onto the tractor.", "tractor_key", False, False, False),
    "jerrycan": ("Jerry Can (Diesel)", "Full of diesel. It goes in the tractor.", "jerrycan", False, False,
                 True),
    "egg": ("Egg", "One of the hens'. [Q] throws it.", "egg", True, True, True),
    "sparkplug": ("Spark Plug", "For the tractor. It was soaking in vinegar in Chuck's kitchen, next to his teeth.",
                  "sparkplug", False, False, True),
    "house_key": ("Spare House Key", "It was inside Gary, who was a garden gnome. It opens the front door.",
                  "house_key", False, False, False),
    "score": ("Archimoodes' Plan", "The plan, in pencil on the back of Chuck's planner page: fence, signal, "
                                   "tractor, gate, road. There's a small circle in the margin. [Q] reads it out to "
                                   "the herd, and they argue about it so loudly that Chuck comes over to shut them "
                                   "up.", "score", False, False, True),
    "photo": ("Photo of Big Ajax", "'Me & Big Ajax, Best in Show 2009.' Heifercleitus would like to have it.", "photo", False,
              False, True),
    "horseshoe": ("Big Ajax's Lucky Horseshoe", "If Chuck catches you he trips over it, and you get away. It "
                                                "works once.",
                  "horseshoe", False, False, False),
    "moustache": ("Fake Moustache", "[Q] puts it on. With a straw hat as well, Chuck takes you for Dale, as long "
                                    "as you don't gallop.", "moustache", False, False, True),
    "hat": ("Chuck's Spare Straw Hat", "Out of his wardrobe. With a moustache as well, Chuck takes you for Dale.", "hat", False,
            False, False),
    "coffee": ("Suspiciously Strong Coffee", "You can gallop twice as long today.",
               "coffee", False, False, False),
    "tincan": ("Mysterious Tin Can", "There's nothing in it, and it rattles anyway. [Q] throws it, and nothing "
                                     "else on the farm is as loud.", "tincan", False, True, True),
    "shoes": ("Chuck's Bowling Shoes", "Red and blue, and damp inside. [Q] throws them, and Chuck goes after them.", "shoes", False, True, True),
    "cabinet_key": ("Gun Cabinet Key", "A small brass one. It opens the gun cabinet in Chuck's office.",
                    "cabinet_key", False, False, False),
    "shotgun": ("Shotgun ('Ol' Bessie')", "Chuck's. [Q] fires it, if you've found any shells.", "shotgun", False, False, True),
    "shells": ("Shotgun Shells", "For Ol' Bessie, one a shot. Chuck hid them from himself.",
               "shells", True, False, False),
    "plank": ("Plank", "It's long enough to go across the cattle grid. Three of them would do it.", "plank", True, False, True),
    "chimes": ("Wind Chimes", "Seashells on strings.", "chimes", False, False, True),
    "bottle": ("Glass Bottle", "[Q] throws it. It smashes, and Chuck stops to sweep up every bit.",
               "bottle", False, True, True),
}

# things only Epicowrus sells (so an old save's count of them was all bought)
LEGACY_BOUGHT = ("rubber_chicken", "moustache", "tincan")

# number keys for hotbar slots: 1-9, then 0 for the tenth; past that, the scroll wheel
SLOT_KEYS = "1234567890"


class Inventory:
    def __init__(self, g):
        self.g = g
        self.items: dict[str, int] = {}
        self.order: list[str] = []
        self.sel = 0        # hotbar slot in hand; -1 = nothing (press the selected number again)
        # how many of each count were bought from Epicowrus (the profile's shared stock, see stock.py); the rest
        # were found in this run or this level. Found ones are used first, so the bought ones last.
        self.bought: dict[str, int] = {}

    def add(self, key, n=1, silent=False, bought=False):
        new = key not in self.items
        self.items[key] = self.items.get(key, 0) + n
        if bought:
            self.bought[key] = self.bought.get(key, 0) + n
        if new:
            self.order.append(key)
        if not silent:
            label = ITEMS.get(key, (key,))[0]
            self.g.ui.toast(f"Got: {label}" + (f" x{n}" if n > 1 else ""), ITEMS.get(key, (0, 0, key))[2])
            self.g.audio.play("fanfare", vol=0.55)
        if new and ITEMS.get(key, (0, 0, 0, 0, 0, False))[5]:
            self.select_key(key)
        self.g.refresh_hotbar()

    def remove(self, key, n=1):
        """Use up n of key: found ones first, then bought ones, which leave the profile's stock for good (unless
        this level or day is started again). Returns how many bought ones that took."""
        if key not in self.items:
            return 0
        held = self.selected()
        n = min(n, self.items[key])
        from_bought = max(0, n - self.found(key))
        if from_bought:
            self.bought[key] -= from_bought
            if self.bought[key] <= 0:
                del self.bought[key]
            hook = getattr(self.g, "on_bought_used", None)
            if hook is not None:
                hook(key, from_bought)
        self.items[key] -= n
        if self.items[key] <= 0:
            del self.items[key]
            self.order.remove(key)
            # keep holding the same item (its slot may have moved); used up the one in your mouth: mouth's empty
            keys = self.hotbar_keys()
            self.sel = keys.index(held) if held in keys else -1
        self.g.refresh_hotbar()
        return from_bought

    def found(self, key):
        """How many of key weren't bought: picked up in this run or this level."""
        return max(0, self.items.get(key, 0) - self.bought.get(key, 0))

    def sync_bought(self, stock, keys):
        """Make the bought part of each of keys what the profile's stock says (the found part stays)."""
        for k in keys:
            want = int(stock.get(k, 0))
            total = self.found(k) + want
            if want:
                self.bought[k] = want
            else:
                self.bought.pop(k, None)
            if total > 0:
                if k not in self.items:
                    self.order.append(k)
                self.items[k] = total
            elif k in self.items:
                del self.items[k]
                self.order.remove(k)

    def has(self, key, n=1):
        return self.items.get(key, 0) >= n

    def count(self, key):
        return self.items.get(key, 0)

    def hotbar_keys(self):
        # everything you carry is on the bar (it used to be only the things you could hold, which hid the keys)
        return [k for k in self.order if k in ITEMS]

    def selected(self):
        keys = self.hotbar_keys()
        if not keys or self.sel < 0:
            return None
        self.sel = min(self.sel, len(keys) - 1)
        return keys[self.sel]

    def select_key(self, key):
        keys = self.hotbar_keys()
        if key in keys:
            self.sel = keys.index(key)
            self.g.refresh_hotbar()

    def cycle(self, d):
        keys = self.hotbar_keys()
        if keys:
            if self.sel < 0:
                self.sel = 0 if d > 0 else len(keys) - 1
            else:
                self.sel = (self.sel + d) % len(keys)
            self.g.refresh_hotbar()

    def press_slot(self, i):
        """Number key i (0-based): select that slot, or put the item away if it's already in hand."""
        keys = self.hotbar_keys()
        if i >= len(keys):
            return
        self.sel = -1 if self.sel == i else i
        self.g.refresh_hotbar()

    def to_dict(self):
        return {"items": dict(self.items), "order": list(self.order), "sel": self.sel, "bought": dict(self.bought)}

    def from_dict(self, d):
        self.items = dict(d.get("items", {}))
        self.order = [k for k in d.get("order", []) if k in self.items]
        for k in self.items:
            if k not in self.order:
                self.order.append(k)
        self.sel = d.get("sel", 0)
        if isinstance(d.get("bought"), dict):
            got = d["bought"]
        else:
            # a save from before the shared stock: the chicken, the moustache and the can only ever came from the
            # shop, so whatever of them it holds was bought (shells could be found too: those count as found)
            got = {k: self.items.get(k, 0) for k in LEGACY_BOUGHT}
        self.bought = {}
        for k, v in got.items():
            v = min(int(v) if isinstance(v, int) else 0, self.items.get(k, 0))
            if v > 0:
                self.bought[k] = v
