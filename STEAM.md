# BREAKOWT on Steam

The co-op half is built: from a Steam copy you can ask friends in from a list, walk into a friend's game from the Co-op
page, or say yes in Steam itself, whatever you're doing. Packets go by way of Valve's servers, so nobody needs a join code or
a router that agrees. Join codes go on working beside it, so a Steam copy and a downloaded one can still play together.

A copy without Valve's library in it is the same game as ever: nothing about Steam shows.

## How it's put together

- `breakowt/steamlink.py` talks to Valve's library, and makes the way to a friend look like the UDP socket co-op already uses.
- `breakowt/steamplay.py` is what the player sees: the invite list, "Join Alice's game", getting in from the story.
- `python tools/build_app.py --steam PATH_TO_SDK` puts the library in a build. It's Valve's, and this repository is public, so
  it's never committed (.gitignore has it).

## Before it can go out

1. A Steamworks account (partner.steamgames.com) and the fee for a game. Steam then gives the game its number.
2. That number in `APP_ID`, at the top of `breakowt/steamlink.py`.
3. The Steamworks SDK, from the same site.
4. On the game's Steam page, tick online co-op.

## Trying it with the real Steam

It's only ever talked to a pretend one so far (`tools/fakesteam.py`). The real one needs two computers, two Steam accounts that are
friends, and Steam running on both. Until the game has a number of its own, Valve lends everybody 480, their
example game Spacewar (friends will see you playing that):

1. Put a file called `steam_appid.txt` with just `480` in it in the folder the game's run from. Don't ship it.
2. Set `BREAKOWT_STEAM_LIB` to the SDK's `redistributable_bin/win64/steam_api64.dll` (on a Mac, `redistributable_bin/osx/libsteam_api.dylib`).
3. `python main.py --windowed`. The log says `[breakowt steam] ready, app 480`.
4. One hosts and presses I. The other says yes: off the Co-op page, then in Steam's chat, then with the game shut (only with a
   number of our own: Steam would start Spacewar).

Two things to look at while it's up, which a pretend Steam can't show: whether Steam's overlay comes up over the game (Shift+Tab), and whether that
gets in the way, since Shift gallops and Tab's the map. Nothing here needs the overlay: the lists are the game's own.

## Checking it without Steam

    python -m unittest tools.test_steam          # who's let in, who's heard, what happens when Steam says no
    python tools/steamcheck.py --shots DIR       # two copies of the game, invited three ways

The sizes and places of everything the library hands over were checked against Valve's own headers with a C compiler,
for Windows and for Mac.
