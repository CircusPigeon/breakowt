# Multiplayer (prototype)

What works now: up to four people on the same network see each other's cows on the farm.

    python main.py --host                         # you host
    python main.py --join 192.168.1.20            # a friend joins (your computer's local address)
    python main.py --join 192.168.1.20 --name Bessie

Port 47474 over UDP (`--port` to change it). The host's firewall must let it in; macOS will ask the
first time. Over the internet it needs port forwarding on the host's router, or a tool like Tailscale.

## What it is

- `breakowt/netproto.py`: the network layer. No engine imports, so it's tested on its own
  (`python -m unittest tools.test_net`, 8 tests over real UDP on localhost). Host-relayed star: each
  player sends position, facing, speed and a few flags 20 times a second; the host sends everyone the
  others' latest. Bad or spoofed packets are dropped, players time out after 5 s, the 5th is turned away.
- `breakowt/net.py`: draws each other player as a cow (its own hide colour, name over its head),
  gliding between updates, with the same walk, breathing and tail animation as the herd. You see
  another player only when you're both on the same day.
- `tools/netcheck.py`: the real game against a scripted cow in a second process, in both directions
  (`host` and `join`), with screenshots. Both pass.
- Nothing runs unless `--host` or `--join` is given, so single-player is untouched.

## What it is not (yet)

Each player still plays their own story: their own farmer, herd, dialogue, cutscenes and saves. The
other cows are ghosts: Chuck can't see them, they don't collide, and nothing one player does changes
the other's world. That's the honest first step, and it's already fun for wandering the farm together.

## What real co-op would take, roughly in order

1. **Host-authoritative farmer.** Only the host runs Chuck's AI and detection; clients get his
   position, state and suspicion meter. Detection must check every cow, not just `g.player`
   (`farmer.py` `_vision` and `hear` assume one player).
2. **Shared story progress.** Story steps advance on the host and are broadcast; clients run the same
   script step. Needs every random choice in scripts to come from a seeded RNG the host sends, since
   the game uses Python's global `random` today.
3. **Shared objects.** Doors, gates, pickups, thrown things: sent as events ("gate 3 opened").
4. **Cutscenes and dialogue.** Decide who drives them (probably whoever triggered them, others watch).
5. **Getting caught.** One catch restarts the day for everyone, or the caught cow sits out.

Steps 1 and 2 are most of the work. A smaller, very playable alternative is a separate mode built
for two from the start: one player is Chuck, the others are cows hiding from him on the farm.

## Not tested

Real separate machines on a LAN (tested as two processes on one machine), Windows firewall prompts,
and a Mac joining a Windows host (it's plain UDP and JSON, so it should work).
