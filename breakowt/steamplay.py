"""Playing with friends on Steam, the half you see: the list of who to invite, whose game there is to join on the Co-op
page, and getting you out of whatever you're doing and into it when you've said yes. steamlink.py does the talking to
Steam; on a copy without it (or with Steam shut) everything here does nothing and shows nothing."""
from __future__ import annotations

import unicodedata

from . import steamlink
from .netproto import PROTOCOL

PER_PAGE = 7
LOOK_EVERY = 1.0        # seconds between looks at whose games there are, with the Co-op page open
OFFERED = 3             # ... and how many of them go on it


def plain(name, most=22):
    """Somebody's Steam name as the game can write it. People put anything in theirs: letters no font of ours has, ones
    dressed up as other alphabets, a line of hearts. What can't be drawn goes, and nothing left means "A friend"."""
    from .ui import can_write
    s = "".join(c for c in unicodedata.normalize("NFKC", name) if c.isprintable() and c not in "<>" and can_write(c))
    s = " ".join(s.split())
    return (s if len(s) <= most else s[:most - 3].rstrip() + "...") or "A friend"


class SteamPlay:
    def __init__(self, g):
        self.g = g
        self.going = None       # a lobby you've said yes to
        self.line = None        # ... and got into: co-op starts as soon as there's nothing in the way
        self.asked = set()      # who's been invited into this one
        self.told = False
        self.shown, self.look_t = [], 0.0

    # ---------------------------------------------------------------- every frame, wherever you are
    def update(self, dt):
        steamlink.update()
        s = steamlink.here()
        if s is None or self.g.state == "loading":
            return
        toast = self.g.ui.toast
        for what, *rest in s.take():
            if what == "asked":
                toast(f"{plain(s.name_of(rest[0]))} wants you in their co-op game. It's on the Co-op page.")
            elif what == "accept":
                self.going = rest[0]
            elif what == "in":
                self.line, self.told, self.asked = rest[0], False, set()
            elif what == "no":
                toast(rest[0])
            elif what == "open":
                self.asked = set()
            elif what == "closed":
                print("[breakowt steam] no invites:", rest[0], flush=True)
                toast("Steam can't send invites just now. The join code still works.")
        if self.going is not None:
            self._go(s)
        elif self.line is not None:
            self._in()
        elif self.g.state == "title":
            self._look(s, dt)

    def _busy(self):
        """Something's in the middle of happening that shouldn't be cut off (Game.open_pause waits for the same)."""
        g = self.g
        return g.runner.running("title_out") or (g.state == "play" and (g.cutscene or g.runner.running("caught")))

    def _go(self, s):
        g = self.g
        if g.coop is not None:
            if s.line is not None and s.line.lobby == self.going:
                self.going = None       # (we're in it already)
            else:
                g.coop.leave()
            return
        if g.runner.running("title_out"):
            return
        lobby, self.going = self.going, None
        s.join(lobby, PROTOCOL)
        whose = dict(s.games()).get(lobby)
        g.ui.toast(f"Joining {plain(s.name_of(whose))}..." if whose else "Joining...")

    def _in(self):
        g = self.g
        if self.line.shut:
            self.line = None
        elif self._busy():
            if not self.told:
                self.told = True
                g.ui.toast("You'll join their game as soon as this scene's over.")
        elif g.state != "title":
            g.cancel_modal()
            if g.state == "paused":
                g.close_pause()
            g.story.to_title()
        else:
            from . import coop
            g.ui.close_modal()          # (Settings or the Moo-dals, over the title)
            line, self.line = self.line, None
            coop.begin(g, "join", line=line)

    # ---------------------------------------------------------------- the Co-op page
    def games(self):
        """[(lobby, whose)] to offer on the Co-op page."""
        s = steamlink.here()
        self.shown = [(lobby, plain(s.name_of(who), 16)) for lobby, who in s.games()[:OFFERED]] if s is not None else []
        self.look_t = LOOK_EVERY
        return self.shown

    def _look(self, s, dt):
        st = self.g.story
        self.look_t -= dt
        if self.look_t > 0 or st.title_mode != "coop" or not st.title_buttons or self.g.ui.modal is not None:
            return
        had = self.shown
        if self.games() != had:
            lit = st.title_buttons[st.title_lit].text if st.title_lit is not None else None
            st.open_title("coop")
            st._title_hl(next((i for i, b in enumerate(st.title_buttons) if b.text == lit), None))

    def accept(self, lobby):
        self.going = lobby

    # ---------------------------------------------------------------- inviting
    def can_invite(self):
        """Whether the co-op game you're in is one friends can be asked into."""
        s, c = steamlink.here(), self.g.coop
        if s is None or c is None or s.line is None or not s.line.lobby:
            return False
        return s.line in (c.core.sock, getattr(c.core.sock, "line", None))

    def open_invites(self, page=0, lit=None):
        g, ui, s = self.g, self.g.ui, steamlink.here()
        if not self.can_invite():
            return
        here = s.line.people(fresh=True)
        room = steamlink.SEATS - 1 - len(here)
        friends = [f for f in s.friends() if f[0] not in here] if room > 0 else []
        pages = max(1, -(-len(friends) // PER_PAGE))
        page %= pages
        opts = []
        for i, (who, name, mood, playing) in enumerate(friends[page * PER_PAGE:(page + 1) * PER_PAGE]):
            note = "invited" if who in self.asked else "playing this" if playing else "" if mood == "online" else mood
            opts.append((plain(name) + (f"  ({note})" if note else ""), lambda who=who, i=i: self._ask(who, page, i)))
        if pages > 1:
            opts.append(("More friends", lambda: self.open_invites(page + 1)))
        opts.append(("Back", self._close))
        by_key = (getattr(ui, "_modal_state", None) or {}).get("sel") is not None
        ui.close_modal()
        ui.open_menu("INVITE FRIENDS", opts, name="menu",
                     subtitle="The game's full." if room <= 0 else "None of your Steam friends are online." if not friends else
                     f"Room for {('one', 'two', 'three')[room - 1]} more.")
        ui._modal_state["back_cb"] = self._close
        if lit is not None and by_key:
            ui._menu_hl(lit)

    def _ask(self, who, page, i):
        s = steamlink.here()
        name = plain(s.name_of(who)) if s is not None else ""
        if s is not None and s.invite(who):
            self.asked.add(who)
            self.g.ui.toast(f"Invited {name}.")
        else:
            self.g.ui.toast("Steam couldn't send that invite.")
        self.open_invites(page, i)

    def _close(self):
        c = self.g.coop
        if c is not None:
            c.close_menu()
