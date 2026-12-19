"""Ursina's per-frame update task, visiting only the entities that run code.

Ursina's own task walks every entity in the scene each frame (about 2,700 on the farm) to find the few dozen with
an update(): for each one it reads `enabled` (a Python property) before it even looks at `ignore`. Game.prune_
entity_updates already flags the static meshes `ignore`, but the walk over them stayed, and it was a third of
the game's Python time per frame (about 2.5 ms here; more on a laptop running x64 Python under emulation).

This task does exactly what Ursina's does, in the same order, but keeps its own list of the entities that aren't
`ignore`, topped up as entities are added (scene.entities only ever grows by appending, and is replaced by a new
list when entities are removed). Nothing ever clears `ignore` once set, so an entity that turns `ignore` is simply
dropped from the list.
"""
from __future__ import annotations

import time

import __main__

_live: list = []
_src = None         # the scene.entities list _live was built from
_seen = 0           # how many of its entries have been looked at
_stale = 0          # entries of _live that have turned `ignore` since it was last tidied


def _top_up(ents):
    """Add the entities appended to `ents` since we last looked (only if _live was built from that list)."""
    global _seen
    n = len(ents)
    if ents is _src and n > _seen:
        _live.extend(e for e in ents[_seen:n] if not e.ignore)
        _seen = n


def live_entities():
    """The entities the update task visits: scene.entities without the ones flagged `ignore`."""
    global _src, _seen, _live, _stale
    from ursina import scene
    ents = scene.entities
    if ents is not _src or len(ents) < _seen:
        _src, _seen, _live, _stale = ents, 0, [], 0
    elif _stale > 16:
        _live = [e for e in _live if not e.ignore]
        _stale = 0
    _top_up(ents)
    return _live


def _update(task=None):
    """ursina.main.Ursina._update (8.3), walking live_entities() instead of scene.entities."""
    global _stale
    from direct.task.Task import Task
    from panda3d.core import ClockObject
    from ursina import application, mouse, scene
    from ursina.audio import _audio_manager
    if application.calculate_dt:
        time.dt_unscaled = ClockObject.getGlobalClock().getDt()
        time.dt = time.dt_unscaled * application.time_scale
    mouse.update()

    if hasattr(__main__, "update") and __main__.update and not application.paused:
        __main__.update()

    for seq in application.sequences:
        seq.update()

    if scene._entities_marked_for_removal:
        scene.entities = [e for e in scene.entities if e not in scene._entities_marked_for_removal]
        scene._entities_marked_for_removal.clear()

    removed = scene._entities_marked_for_removal
    lst = live_entities()
    ents = scene.entities
    i = 0
    while True:
        if i >= len(lst):
            _top_up(ents)       # entities made by an update this frame get theirs this frame, as in Ursina
            if i >= len(lst):
                break
        e = lst[i]
        i += 1
        if e.ignore:
            _stale += 1
            continue
        if removed and e in removed:
            continue
        if not e.enabled:
            continue
        if application.paused and e.ignore_paused is False:
            continue
        if e.has_disabled_ancestor():
            continue

        if hasattr(e, "update") and callable(e.update):
            e.update()
        if not e:
            continue

        if hasattr(e, "scripts"):
            for script in e.scripts:
                if script.enabled and hasattr(script, "update") and callable(script.update):
                    script.update()
        if not e:
            continue

        if e.shader and hasattr(e.shader, "continuous_input"):
            for key, value in e.shader.continuous_input.items():
                e.set_shader_input(key, value())

    _audio_manager.update()
    return Task.cont


def install(app):
    """Swap Ursina's update task for this one (same name, same place in the frame)."""
    old = getattr(app, "_update_task", None)
    if old is None or getattr(app, "_fastloop", False):
        return False
    sort = old.getSort()
    app.taskMgr.remove(old)
    app._update_task = app.taskMgr.add(_update, "update", sort=sort)
    app._fastloop = True
    return True


# ---------------------------------------------------------------------------------------------- enabled
def _in_place(np, enabled):
    """Is the node already where `enabled` puts it: a normal child of its parent (enabled) or stashed under it?"""
    parent = np.getParent()
    if parent.isEmpty():
        return False
    node, pnode = np.node(), parent.node()
    return (pnode.findChild(node) >= 0) if enabled else (pnode.findStashed(node) >= 0)


def install_enabled():
    """Make `entity.enabled = x` free when nothing changes.

    The game sets most of its markers, rings, labels and HUD pieces' `enabled` every frame (about 25 a frame in
    co-op), nearly always to what it already was. Ursina's setter stashes or unstashes the node every time, and
    Panda does that by taking the node off its parent and putting it back, which marks the bounds of everything
    above it stale for the next cull. Here an assignment that changes nothing (same truth value, the node already
    stashed or not to match, no loose children to pass it to) only records the value; anything else goes through
    Ursina's own setter as before."""
    from ursina import Entity
    prop = Entity.__dict__.get("enabled")
    if prop is None or getattr(prop.fset, "_breakowt", False):
        return False
    ursina_set = prop.fset

    def enabled_setter(self, value):
        if bool(value) == bool(getattr(self, "_enabled", True)) and not self.loose_children \
                and not self.is_empty() and _in_place(self, bool(value)):
            self._enabled = value
            return
        ursina_set(self, value)
    enabled_setter._breakowt = True
    Entity.enabled = property(prop.fget, enabled_setter, prop.fdel)
    return True
