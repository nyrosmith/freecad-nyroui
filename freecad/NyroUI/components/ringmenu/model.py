# SPDX-License-Identifier: MIT
"""Ring menu configuration: parsing, validation, serialization. No Qt.

JSON structure (resources/layout/ringmenu.json):

    {"contexts": [ CONTEXT, ... ]}

    CONTEXT = {"id", "title", "load"?: [workbench, ...],
               "edit_types"?: [TypeId, ...],      # matches while such an object is edited
               "workbenches"?: [name, ...],       # only while one of them is active
               "selection"?: "face"|"edge"|"vertex"|"object"|"none",
               "object_types"?: [TypeId, ...],    # every selected object derives from one
               "min_count"?: int, "max_count"?: int,  # number of selected elements
               "active_body"?: true|false,        # a PartDesign body is active
               "items": [ ITEM, ... ]}
    ITEM    = {"command": id, "slot"?}             # a FreeCAD command
            | {"title", "icon"?, "slot"?, "items": [ {"command"}, ... ]}   # second level (a fan)

"slot" (0-7) is the fixed place of an item in the ring, clockwise from the
top (0 top, 2 right, 4 bottom, 6 left), so items keep their place when others
are removed. Items without one take free places: spread evenly if no item of
the ring has a slot, else the free places in order. Items of a fan have no
slot; a fan opens towards its button.

"icon" of a submenu is the name of a bundled node icon (resources/icons/ring)
or the path of an SVG file; without it the submenu shows its first command's
icon.

Which context is used: edit-mode contexts come first, then those of the
active workbench, then those without "workbenches" (global). Within each of
these tiers the first matching context in file order wins.

A workbench that no context names gets automatic contexts (see
automatic_contexts) for "nothing selected" and "object selected", built from
its own toolbars. They are not stored; they rank after the contexts of the
workbench tier, so they never hide a stored context.

A context without "edit_types" matches outside edit mode only; every other
condition that is left out matches anything. All given conditions must hold.
Object types use isDerivedFrom, so base classes such as "PartDesign::Feature"
cover all their subtypes. The last context should be a general fallback
without conditions.
"""

from dataclasses import dataclass, field
from typing import Optional

from ...command_ids import STANDARD_TOOLBARS
from ...core.config import ConfigError, optional, require
from ...core.context import SELECTION_KINDS, Situation
from ...core.i18n import translate

MAX_ITEMS = 8
MAX_FAN = 12  # commands of one toolbar in an automatic ring
SNAP_PREFIX = "Draft_Snap"  # snap toggles are no actions; Draft and BIM show them as a toolbar


@dataclass(eq=False)  # editors find items by identity, two equal commands are still two items
class RingItem:
    command: str = ""
    title: str = ""
    items: list = field(default_factory=list)
    icon: str = ""
    slot: Optional[int] = None  # place in the ring, items of a fan have none

    @property
    def is_submenu(self) -> bool:
        return not self.command


@dataclass(eq=False)
class RingContext:
    id: str
    title: str
    items: list = field(default_factory=list)
    load: list = field(default_factory=list)
    edit_types: list = field(default_factory=list)
    selection: Optional[str] = None
    workbenches: list = field(default_factory=list)
    object_types: list = field(default_factory=list)
    min_count: Optional[int] = None
    max_count: Optional[int] = None
    active_body: Optional[bool] = None

    def matches(self, now: Situation) -> bool:
        if self.edit_types:
            if now.edit_type not in self.edit_types:
                return False
        elif now.edit_type:
            return False
        if self.workbenches and now.workbench not in self.workbenches:
            return False
        if self.selection is not None and self.selection != now.selection:
            return False
        if self.object_types and not now.objects_derive_from(self.object_types):
            return False
        if self.min_count is not None and now.count < self.min_count:
            return False
        if self.max_count is not None and now.count > self.max_count:
            return False
        return self.active_body is None or self.active_body == now.active_body


@dataclass
class RingLayout:
    contexts: list = field(default_factory=list)

    def context_for(self, now: Situation, automatic=()) -> Optional[RingContext]:
        """automatic: the automatic contexts of now.workbench, used only if no context names it."""
        rings = list(self.contexts)
        if automatic and not self.names(now.workbench):
            rings += list(automatic)  # after the stored ones of the same tier
        for ring in sorted(rings, key=_tier):  # stable: file order within a tier
            if ring.matches(now):
                return ring
        return None

    def names(self, workbench: str) -> bool:
        """True if a context is limited to workbench."""
        return any(workbench in ring.workbenches for ring in self.contexts)


def _tier(ring: RingContext) -> int:
    if ring.edit_types:
        return 0
    return 1 if ring.workbenches else 2


def _strings(data, key: str, where: str) -> list:
    values = list(optional(data, key, list, [], where))
    if not all(isinstance(v, str) and v for v in values):
        raise ConfigError("%s: '%s' must hold non-empty strings" % (where, key))
    return values


def _parse_item(data, where: str, depth: int) -> RingItem:
    if not isinstance(data, dict):
        raise ConfigError("%s: item must be an object" % where)
    slot = _slot(data, where, depth)
    if "command" in data:
        return RingItem(command=require(data, "command", str, where), slot=slot)
    if depth > 0:
        raise ConfigError("%s: only two menu levels are supported" % where)
    children = require(data, "items", list, where)
    return RingItem(
        title=require(data, "title", str, where),
        items=[_parse_item(c, "%s/%d" % (where, n), depth + 1) for n, c in enumerate(children)],
        icon=optional(data, "icon", str, "", where),
        slot=slot,
    )


def _slot(data, where: str, depth: int) -> Optional[int]:
    value = data.get("slot")
    if value is None:
        return None
    if depth > 0:
        raise ConfigError("%s: items of a submenu have no slot" % where)
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value < MAX_ITEMS:
        raise ConfigError("%s: 'slot' must be 0 to %d" % (where, MAX_ITEMS - 1))
    return value


def assign_slots(items: list) -> None:
    """Gives every item of a ring a slot (see the module docstring)."""
    taken = [i.slot for i in items if i.slot is not None]
    if not taken:
        for n, item in enumerate(items):
            item.slot = round(n * MAX_ITEMS / len(items)) % MAX_ITEMS
        return
    free = [s for s in range(MAX_ITEMS) if s not in taken]
    for item in items:
        if item.slot is None:
            item.slot = free.pop(0)
    items.sort(key=lambda i: i.slot)


def _ring_items(data: list, where: str) -> list:
    items = [_parse_item(i, "%s/item %d" % (where, n), 0) for n, i in enumerate(data)]
    slots = [i.slot for i in items if i.slot is not None]
    if len(slots) != len(set(slots)):
        raise ConfigError("%s: two items share a slot" % where)
    assign_slots(items)
    return items


def _parse_context(data, where: str) -> RingContext:
    cid = require(data, "id", str, where)
    where = "%s/%s" % (where, cid)
    items = require(data, "items", list, where)
    if len(items) > MAX_ITEMS:
        raise ConfigError("%s: at most %d items per ring" % (where, MAX_ITEMS))
    selection = optional(data, "selection", str, None, where)
    if selection is not None and selection not in SELECTION_KINDS:
        raise ConfigError("%s: invalid selection '%s'" % (where, selection))
    object_types = _strings(data, "object_types", where)
    min_count = _count(data, "min_count", where)
    max_count = _count(data, "max_count", where)
    if min_count is not None and max_count is not None and min_count > max_count:
        raise ConfigError("%s: min_count is greater than max_count" % where)
    return RingContext(
        id=cid,
        title=require(data, "title", str, where),
        items=_ring_items(items, where),
        load=list(optional(data, "load", list, [], where)),
        edit_types=_strings(data, "edit_types", where),
        selection=selection,
        workbenches=_strings(data, "workbenches", where),
        object_types=object_types,
        min_count=min_count,
        max_count=max_count,
        active_body=optional(data, "active_body", bool, None, where),
    )


def _count(data, key: str, where: str) -> Optional[int]:
    value = data.get(key)
    if value is None:
        return None
    # bool is a subclass of int, but true/false is no count.
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ConfigError("%s: '%s' must be a non-negative integer" % (where, key))
    return value


def parse(data) -> RingLayout:
    if not isinstance(data, dict):
        raise ConfigError("ringmenu: root must be an object")
    contexts = [_parse_context(c, "contexts") for c in require(data, "contexts", list, "ringmenu")]
    ids = [c.id for c in contexts]
    if len(ids) != len(set(ids)):
        raise ConfigError("ringmenu: context ids must be unique")
    return RingLayout(contexts=contexts)


def validate(data) -> dict:
    parse(data)
    return data


def _item_dict(item: RingItem) -> dict:
    data = {"command": item.command} if not item.is_submenu else {"title": item.title}
    if item.slot is not None:
        data["slot"] = item.slot
    if item.is_submenu:
        if item.icon:
            data["icon"] = item.icon
        data["items"] = [_item_dict(i) for i in item.items]
    return data


def to_dict(layout: RingLayout) -> dict:
    contexts = []
    for ring in layout.contexts:
        data = {"id": ring.id, "title": ring.title}
        if ring.load:
            data["load"] = list(ring.load)
        if ring.edit_types:
            data["edit_types"] = list(ring.edit_types)
        if ring.workbenches:
            data["workbenches"] = list(ring.workbenches)
        if ring.selection is not None:
            data["selection"] = ring.selection
        if ring.object_types:
            data["object_types"] = list(ring.object_types)
        if ring.min_count is not None:
            data["min_count"] = ring.min_count
        if ring.max_count is not None:
            data["max_count"] = ring.max_count
        if ring.active_body is not None:
            data["active_body"] = ring.active_body
        data["items"] = [_item_dict(i) for i in sorted(ring.items, key=lambda i: i.slot if i.slot is not None else 0)]
        contexts.append(data)
    return {"contexts": contexts}


def _automatic(toolbar_items: dict) -> tuple:
    """Ring items from a workbench's own toolbars and whether some were left out.

    One fan per toolbar, or the commands themselves if there is a single
    toolbar. Standard and snap toolbars are left out. If the ring is full, its
    last place becomes a "More" fan: with the remaining commands of a single
    toolbar, or with the first command of each remaining toolbar. What still
    does not fit (12 commands a fan) is dropped."""
    toolbars = []
    for toolbar, commands in toolbar_items.items():
        if toolbar in STANDARD_TOOLBARS:
            continue
        commands = [c for c in commands if c != "Separator"]
        if commands and not all(c.startswith(SNAP_PREFIX) for c in commands):
            toolbars.append((toolbar, commands))
    shortened = False
    if len(toolbars) == 1:
        commands = toolbars[0][1]
        if len(commands) <= MAX_ITEMS:
            items = [RingItem(command=c) for c in commands]
        else:
            items = [RingItem(command=c) for c in commands[:MAX_ITEMS - 1]]
            rest = commands[MAX_ITEMS - 1:]
            items.append(_more(rest[:MAX_FAN]))
            shortened = len(rest) > MAX_FAN
    else:
        fans = toolbars if len(toolbars) <= MAX_ITEMS else toolbars[:MAX_ITEMS - 1]
        items = [RingItem(title=name, items=[RingItem(command=c) for c in commands[:MAX_FAN]])
                 for name, commands in fans]
        shortened = any(len(commands) > MAX_FAN for _name, commands in fans)
        if len(toolbars) > MAX_ITEMS:
            rest = toolbars[MAX_ITEMS - 1:]
            items.append(_more([commands[0] for _name, commands in rest[:MAX_FAN]]))
            shortened = True
    assign_slots(items)
    return items, shortened


def _more(commands: list) -> RingItem:
    return RingItem(title=translate("More"), icon="more", items=[RingItem(command=c) for c in commands])


def automatic_items(toolbar_items: dict) -> list:
    """Ring items from a workbench's own toolbars (see _automatic)."""
    return _automatic(toolbar_items)[0]


def automatic_shortened(toolbar_items: dict) -> bool:
    """True if automatic_items had to leave out commands."""
    return _automatic(toolbar_items)[1]


def automatic_contexts(workbench: str, title: str, toolbar_items: dict) -> list:
    """The automatic contexts of a workbench that no context names: "nothing
    selected" and "object selected", both with the tools of its toolbars (many
    tools of e.g. Mesh or FEM need a selected object). Empty if it has no tools."""
    items = automatic_items(toolbar_items)
    if not items:
        return []
    return [RingContext(id="auto:%s:%s" % (workbench, kind), title=title, items=items, load=[workbench],
                        workbenches=[workbench], selection=kind)
            for kind in ("none", "object")]
