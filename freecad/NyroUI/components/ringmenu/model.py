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
    ITEM    = {"command": id}                      # a FreeCAD command
            | {"title", "items": [ {"command"}, ... ]}   # second level

Which context is used: edit-mode contexts come first, then those of the
active workbench, then those without "workbenches" (global). Within each of
these tiers the first matching context in file order wins.

A context without "edit_types" matches outside edit mode only; every other
condition that is left out matches anything. All given conditions must hold.
Object types use isDerivedFrom, so base classes such as "PartDesign::Feature"
cover all their subtypes. The last context should be a general fallback
without conditions.
"""

from dataclasses import dataclass, field
from typing import Optional

from ...core.config import ConfigError, optional, require
from ...core.context import SELECTION_KINDS, Situation

MAX_ITEMS = 8


@dataclass
class RingItem:
    command: str = ""
    title: str = ""
    items: list = field(default_factory=list)

    @property
    def is_submenu(self) -> bool:
        return not self.command


@dataclass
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

    def context_for(self, now: Situation) -> Optional[RingContext]:
        for ring in sorted(self.contexts, key=_tier):  # stable: file order within a tier
            if ring.matches(now):
                return ring
        return None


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
    if "command" in data:
        return RingItem(command=require(data, "command", str, where))
    if depth > 0:
        raise ConfigError("%s: only two menu levels are supported" % where)
    children = require(data, "items", list, where)
    return RingItem(
        title=require(data, "title", str, where),
        items=[_parse_item(c, "%s/%d" % (where, n), depth + 1) for n, c in enumerate(children)],
    )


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
        items=[_parse_item(i, "%s/item %d" % (where, n), 0) for n, i in enumerate(items)],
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
    if not item.is_submenu:
        return {"command": item.command}
    return {"title": item.title, "items": [_item_dict(i) for i in item.items]}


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
        data["items"] = [_item_dict(i) for i in ring.items]
        contexts.append(data)
    return {"contexts": contexts}
