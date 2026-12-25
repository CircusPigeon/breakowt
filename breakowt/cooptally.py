"""What a co-op game counts towards: the co-op Moo-dals, and your best time on each level.

Every copy of the game keeps its own tally, from what the host sends everyone (the "game" block), so a guest earns
hers the same way the host does and each goes in her own profile (moodals.json). No engine in here:
tools/test_cooptally.py plays games through it by hand.
"""
from __future__ import annotations

UNISON = 0.6            # seconds apart two cows' moos can be and still count as together (the net takes a little)
CHASE = 15.0            # seconds Chuck has to chase you in one go for "Come and Get Me"
FAST = 120              # "Fast Food": a level cleared in under this many seconds
CHUCK_TARGET = 7        # where the chuck block says who he's chasing (CoopChuck.state_block)


class Tally:
    def __init__(self, moodals, keys, me, solo=False, extra=("herd",)):
        """keys: the levels' names, by the number the host sends. me: a function giving this cow's number. extra: the ones that
        aren't one of the numbered levels (the open farm: how many got out is the score, not how long it took)."""
        self.numbered = [k for k in keys if k not in extra]
        self.md, self.keys, self.me, self.solo = moodals, keys, me, solo
        self.lv = self.rs = self.pn = None
        self.cleared = set()        # this game, for playing it right through
        self.boosts = {}            # level -> leg-ups the host has counted so far
        self.moos = None            # everyone's moo counts when last looked at
        self.level_moos = 0
        self.last_moo = {}          # whose -> when
        self.paired = -9.0
        self.chase_t = 0.0
        self.caught0 = {}
        self.note = ""              # what the "Level cleared!" card says about your best time

    # ------------------------------------------------------------------
    def update(self, dt, t, gs, moos, near=None):
        """gs: the host's block. moos: {whose: how many times she's mooed}, with your own under "me".
        near(): whether you're at the spot where this level's leg up is given."""
        lv, ph = gs.get("lv", -1), gs.get("ph")
        if not 0 <= lv < len(self.keys):
            return
        if (lv, gs.get("rs", 0)) != (self.lv, self.rs):
            self.lv, self.rs = lv, gs.get("rs", 0)
            self.level_moos, self.chase_t, self.boosts[lv] = 0, 0.0, 0
            self.caught0 = dict(gs.get("cg") or {})
        playing = ph == "play"
        self._moos(t, moos, playing)
        if playing:
            self._chase(dt, gs)
            self._boost(lv, gs, near)
        if gs.get("pn") != self.pn:
            self.pn = gs.get("pn")
            if ph == "clear":
                self._clear(lv, gs)

    def _moos(self, t, moos, playing):
        was, self.moos = self.moos, dict(moos)
        if was is None:
            return
        for pid, n in moos.items():
            if pid in was and n > was[pid]:
                self.last_moo[pid] = t
                if playing:
                    self.level_moos += n - was[pid]
                mine = self.last_moo.get("me", -9.0)
                other = max((v for k, v in self.last_moo.items() if k != "me"), default=-9.0)
                if min(mine, other) > self.paired and abs(mine - other) <= UNISON:
                    self.paired = max(mine, other)      # (each moo is half of one pair, not of several)
                    self.md.count("unison")

    def _chase(self, dt, gs):
        ch = gs.get("ch") or []
        on_me = len(ch) > CHUCK_TARGET and ch[CHUCK_TARGET] == self.me()
        self.chase_t = self.chase_t + dt if on_me else 0.0
        if self.chase_t >= CHASE:
            self.md.unlock("coop_bait")

    def _boost(self, lv, gs, near):
        """A leg up: the host says how many there have been and who went up. You gave it if you're the one there."""
        n, who = 0, -1
        for k in ("bu", "bo3", "sk"):       # the loft's, the night fence's, and up into Chuck's coat
            b = gs.get(k)
            if isinstance(b, list) and len(b) >= 2:
                n, who = b[0], b[1]
        if n > self.boosts.get(lv, 0):
            if self.solo or (who != self.me() and (near is None or near())):
                self.md.count("boosts")
        self.boosts[lv] = n

    def _clear(self, lv, gs):
        md, key = self.md, self.keys[lv]
        if key not in self.numbered:
            return self._night(gs)
        self.cleared.add(key)
        secs = int(gs.get("tm", 0))
        caught = {k: v - self.caught0.get(k, 0) for k, v in (gs.get("cg") or {}).items()}
        self.note = md.level_time(key, secs, self.solo)
        md.unlock("coop_clear")
        if not any(v > 0 for v in caught.values()):
            md.unlock("coop_ghost")
        if caught.get(str(self.me()), 0) > 0 or (self.solo and any(v > 0 for v in caught.values())):
            md.unlock("coop_martyr")        # (alone, both cows are you)
        if self.level_moos == 0:
            md.unlock("coop_quiet")
        if 0 < secs < FAST:
            md.unlock("coop_fast")
        if gs.get("bd"):                    # a level's own feat (its "bd" says so): the Moo-dal is named after it
            md.unlock("coop_" + key)
        if self.cleared >= set(self.numbered):
            md.unlock("coop_run")
            md.level_time(f"run{len(self.numbered)}", int(gs.get("tt", 0)), self.solo)

    def _night(self, gs):
        """A night on the open farm's over: "ho" got out, of "hn"."""
        out, of = int(gs.get("ho", 0)), int(gs.get("hn", 0))
        self.note = self.md.night_over(out, self.solo)
        if of and out * 2 >= of:
            self.md.unlock("coop_half")
        if of and out >= of:
            self.md.unlock("coop_all")
