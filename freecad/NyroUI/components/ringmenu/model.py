# SPDX-License-Identifier: MIT
"""Ring menu configuration: parsing, validation, serialization. No Qt.

JSON structure (resources/layout/ringmenu.json):

    {"contexts": [ CONTEXT, ... ]}       # first matching context wins

    CONTEXT = {"id", "title", "load"?: [workbench, ...],
               "edit_types"?: [TypeId, ...],      # matches while such an object is edited
               "selection"?: "face"|"edge"|"vertex"|"object"|"none",
               "items": [ ITEM, ... ]}
    ITEM    = {"command": id}                      # a FreeCAD command
            | {"title", "items": [ {"command"}, ... ]}   # second level

A context without "edit_types" matches outside edit mode only; a context
without "selection" matches any selection. The last context should therefore
be a general fallback without conditions.
"""

from dataclasses import dataclass, field
from typing import Optional

from ...core.config import ConfigError, optional, require
from ...core.context import SELECTION_KINDS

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

    def matches(self, edit_type: str, selection: str) -> bool:
        if self.edit_types:
            if edit_type not in self.edit_types:
                return False
        elif edit_type:
            return False
        return self.selection is None or self.selection == selection


@dataclass
class RingLayout:
    contexts: list = field(default_factory=list)

    def context_for(self, edit_type: str, selection: str) -> Optional[RingContext]:
        for ring in self.contexts:
            if ring.matches(edit_type, selection):
                return ring
        return None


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
    return RingContext(
        id=cid,
        title=require(data, "title", str, where),
        items=[_parse_item(i, "%s/item %d" % (where, n), 0) for n, i in enumerate(items)],
        load=list(optional(data, "load", list, [], where)),
        edit_types=list(optional(data, "edit_types", list, [], where)),
        selection=selection,
    )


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
        if ring.selection is not None:
            data["selection"] = ring.selection
        data["items"] = [_item_dict(i) for i in ring.items]
        contexts.append(data)
    return {"contexts": contexts}
