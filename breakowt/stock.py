"""Things bought from Epicowrus: one stock, in the profile, shared by single player and co-op.

No engine imports, so it can be tested on its own (tools/test_persistence.py). Every function works on the
profile's data dict (moodals.json: data["purse"]); the caller saves it.

The rules (Ethan: "once they're used, they go away ... Maybe restart, it'll keep the items, but like if you
use it and go to the next level, that item will go away"):

- A bought item sits in purse["stock"] until it's used: thrown, fired, propped under a wire, confiscated.
  Rocks and things found lying about are never in the stock.
- Using one takes it out of the stock straight away and writes it down in purse["attempt"]["used"].
- Starting the same stretch again (co-op: the level restarts; story: back to the last checkpoint, or the game
  was quit before getting there) gives back everything written down there: refund().
- Getting past it (co-op: the level's cleared; story: the next checkpoint is saved) makes it for good: commit().
"""
from __future__ import annotations

# bought things that are items you carry and use up (the Rock Pouch is an upgrade you keep; coffee is drunk on the
# spot in the shop and lasts the day, or the co-op level)
STOCK_ITEMS = ("rubber_chicken", "moustache", "tincan", "shells")
# how many of each one purchase gives
PER_BUY = {"shells": 2}
# before the shared stock, a bought chicken, moustache or can was simply "owned" for ever: those become one each
LEGACY_OWNED = ("rubber_chicken", "moustache", "tincan")
STOCK_VERSION = 1


def _purse(data):
    p = data.setdefault("purse", {})
    if not isinstance(p.get("stock"), dict):
        p["stock"] = {}
    att = p.get("attempt")
    if not isinstance(att, dict) or not isinstance(att.get("used"), dict):
        p["attempt"] = {"used": {}}
    return p


def _n(v):
    try:
        return max(0, int(v))
    except (TypeError, ValueError):
        return 0


def migrate(data):
    """Once: things the old profile owned for good become one each in the stock. Returns True if it changed."""
    p = _purse(data)
    if p.get("stock_v") == STOCK_VERSION:
        return False
    owned = p.get("owned", [])
    owned = owned if isinstance(owned, list) else []
    for k in LEGACY_OWNED:
        if k in owned:
            p["stock"][k] = max(_n(p["stock"].get(k)), 1)
    p["owned"] = [k for k in owned if k not in LEGACY_OWNED]
    p["stock_v"] = STOCK_VERSION
    return True


def stock(data):
    """{key: how many} of the bought things you have, nothing at zero."""
    p = _purse(data)
    return {k: _n(p["stock"].get(k)) for k in STOCK_ITEMS if _n(p["stock"].get(k))}


def count(data, key):
    return stock(data).get(key, 0)


def buy(data, price, key, n=None):
    """Charge price and put n of key in the stock (one write for the caller to save)."""
    p = _purse(data)
    n = PER_BUY.get(key, 1) if n is None else n
    p["spent"] = _n(p.get("spent")) + price
    p["stock"][key] = _n(p["stock"].get(key)) + n
    return n


def use(data, key, n=1):
    """n of key used up: out of the stock, and written down in case this stretch is played again. Returns how many
    actually came out (never more than the stock holds)."""
    p = _purse(data)
    have = _n(p["stock"].get(key))
    n = min(have, _n(n))
    if n <= 0:
        return 0
    p["stock"][key] = have - n
    used = p["attempt"]["used"]
    used[key] = _n(used.get(key)) + n
    return n


def unuse(data, key, n):
    """Give back up to n of key used in this stretch (a fight that starts over). Returns how many came back."""
    p = _purse(data)
    used = p["attempt"]["used"]
    n = min(_n(used.get(key)), _n(n))
    if n <= 0:
        return 0
    used[key] = _n(used.get(key)) - n
    if not used[key]:
        used.pop(key)
    p["stock"][key] = _n(p["stock"].get(key)) + n
    return n


def used(data):
    p = _purse(data)
    return {k: _n(v) for k, v in p["attempt"]["used"].items() if k in STOCK_ITEMS and _n(v)}


def refund(data):
    """This stretch is being played again: everything used in it goes back in the stock. Returns {key: n}."""
    back = used(data)
    p = _purse(data)
    for k, n in back.items():
        p["stock"][k] = _n(p["stock"].get(k)) + n
    p["attempt"]["used"] = {}
    return back


def commit(data):
    """Got past it: what was used stays used. Returns True if anything was written down."""
    p = _purse(data)
    had = bool(p["attempt"]["used"])
    p["attempt"]["used"] = {}
    return had


def add_found(data, n=1):
    """A Golden Clover picked up (co-op's are found again each co-op game; the story's patch keeps its own ids)."""
    p = _purse(data)
    p["found"] = _n(p.get("found")) + n
    p["coop_found"] = _n(p.get("coop_found")) + n
