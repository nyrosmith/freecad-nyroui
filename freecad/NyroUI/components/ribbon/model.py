# SPDX-License-Identifier: MIT
"""Ribbon layout model: parsing, validation and serialization.

Pure data, no Qt. The JSON structure (resources/layout/ribbon.json):

    {
      "quick_access": ["Std_New", ...],
      "tabs": [ TAB, ... ],          # always present tabs
      "context_tabs": [ TAB, ... ]   # shown while an object type is edited
    }

    TAB   = {"id", "title", "description"?, "workbench"?, "load"?: [workbench, ...],
             "size"?, "hidden"?, "edit_types"?: [TypeId, ...] (context tabs only),
             "groups": [ GROUP, ... ]}
    GROUP = {"id", "title", "size"?, "hidden"?, "custom"?, "priority"?, "collapse"?,
             "items": [ ITEM, ... ]}
    ITEM  = {"command", "size"?, "pinned"?}

"size" is "large", "medium" or "small" and inherits item <- group <- tab <-
global setting. Pinned items are always visible in their group; the others
are reachable through the menu behind the group's title (and, if the setting
"show unpinned" is on, also shown when there is room). A group without
pinned items is shown as a single button with a menu of all its items.

When space is short, a group is never drawn smaller than configured: it
collapses into one button. "collapse" says when: "auto" (default, absent),
"last" (only after all "auto" groups) or "never". Among equals, groups with
lower "priority" (default 0) collapse first.
"""

from dataclasses import dataclass, field
from typing import Optional

from ...command_ids import STANDARD_TOOLBARS
from ...core.config import ConfigError, optional, require

SIZES = ("large", "medium", "small")
COLLAPSE = ("auto", "last", "never")



@dataclass
class Item:
    command: str
    size: Optional[str] = None
    pinned: bool = True


@dataclass
class Group:
    id: str
    title: str
    items: list = field(default_factory=list)
    size: Optional[str] = None
    hidden: bool = False
    custom: bool = False
    priority: int = 0
    collapse: str = "auto"


@dataclass
class Tab:
    id: str
    title: str
    groups: list = field(default_factory=list)
    description: str = ""
    workbench: str = ""
    load: list = field(default_factory=list)
    size: Optional[str] = None
    hidden: bool = False
    edit_types: list = field(default_factory=list)
    automatic: bool = False

    def required_workbenches(self) -> list:
        wbs = list(self.load)
        if self.workbench and self.workbench not in wbs:
            wbs.insert(0, self.workbench)
        return wbs


@dataclass
class RibbonLayout:
    tabs: list = field(default_factory=list)
    context_tabs: list = field(default_factory=list)
    quick_access: list = field(default_factory=list)

    def context_tab_for(self, type_id: str) -> Optional[Tab]:
        for tab in self.context_tabs:
            if type_id in tab.edit_types and not tab.hidden:
                return tab
        return None

    def tab_for_workbench(self, workbench: str) -> Optional[Tab]:
        for tab in self.tabs:
            if tab.workbench == workbench and not tab.hidden:
                return tab
        return None


def effective_size(item: Item, group: Group, tab: Tab, default: str) -> str:
    return item.size or group.size or tab.size or default


# Parsing -------------------------------------------------------------------

def _size(data: dict, where: str) -> Optional[str]:
    size = optional(data, "size", str, None, where)
    if size is not None and size not in SIZES:
        raise ConfigError("%s: invalid size '%s'" % (where, size))
    return size


def _collapse(data: dict, where: str) -> str:
    collapse = optional(data, "collapse", str, "auto", where)
    if collapse not in COLLAPSE:
        raise ConfigError("%s: invalid collapse '%s'" % (where, collapse))
    return collapse


def _parse_item(data, where: str) -> Item:
    return Item(
        command=require(data, "command", str, where),
        size=_size(data, where),
        pinned=optional(data, "pinned", bool, True, where),
    )


def _parse_group(data, where: str) -> Group:
    gid = require(data, "id", str, where)
    where = "%s/%s" % (where, gid)
    items = require(data, "items", list, where)
    return Group(
        id=gid,
        title=require(data, "title", str, where),
        items=[_parse_item(i, "%s/item %d" % (where, n)) for n, i in enumerate(items)],
        size=_size(data, where),
        hidden=optional(data, "hidden", bool, False, where),
        custom=optional(data, "custom", bool, False, where),
        priority=optional(data, "priority", int, 0, where),
        collapse=_collapse(data, where),
    )


def _parse_tab(data, where: str) -> Tab:
    tid = require(data, "id", str, where)
    where = "%s/%s" % (where, tid)
    groups = require(data, "groups", list, where)
    return Tab(
        id=tid,
        title=require(data, "title", str, where),
        description=optional(data, "description", str, "", where),
        groups=[_parse_group(g, where) for g in groups],
        workbench=optional(data, "workbench", str, "", where),
        load=list(optional(data, "load", list, [], where)),
        size=_size(data, where),
        hidden=optional(data, "hidden", bool, False, where),
        edit_types=list(optional(data, "edit_types", list, [], where)),
    )


def parse(data) -> RibbonLayout:
    if not isinstance(data, dict):
        raise ConfigError("ribbon: root must be an object")
    tabs = [_parse_tab(t, "tabs") for t in require(data, "tabs", list, "ribbon")]
    context = [_parse_tab(t, "context_tabs") for t in optional(data, "context_tabs", list, [], "ribbon")]
    quick = optional(data, "quick_access", list, [], "ribbon")
    if not all(isinstance(c, str) for c in quick):
        raise ConfigError("ribbon: quick_access must contain command ids")
    ids = [t.id for t in tabs + context]
    if len(ids) != len(set(ids)):
        raise ConfigError("ribbon: tab ids must be unique")
    return RibbonLayout(tabs=tabs, context_tabs=context, quick_access=list(quick))


# Serialization -------------------------------------------------------------

def _item_dict(item: Item) -> dict:
    data = {"command": item.command}
    if item.size:
        data["size"] = item.size
    if not item.pinned:
        data["pinned"] = False
    return data


def _group_dict(group: Group) -> dict:
    data = {"id": group.id, "title": group.title, "items": [_item_dict(i) for i in group.items]}
    if group.size:
        data["size"] = group.size
    if group.hidden:
        data["hidden"] = True
    if group.custom:
        data["custom"] = True
    if group.priority:
        data["priority"] = group.priority
    if group.collapse != "auto":
        data["collapse"] = group.collapse
    return data


def _tab_dict(tab: Tab) -> dict:
    data = {"id": tab.id, "title": tab.title}
    if tab.description:
        data["description"] = tab.description
    if tab.workbench:
        data["workbench"] = tab.workbench
    if tab.load:
        data["load"] = list(tab.load)
    if tab.size:
        data["size"] = tab.size
    if tab.hidden:
        data["hidden"] = True
    if tab.edit_types:
        data["edit_types"] = list(tab.edit_types)
    data["groups"] = [_group_dict(g) for g in tab.groups]
    return data


def to_dict(layout: RibbonLayout) -> dict:
    return {
        "quick_access": list(layout.quick_access),
        "tabs": [_tab_dict(t) for t in layout.tabs],
        "context_tabs": [_tab_dict(t) for t in layout.context_tabs],
    }


def validate(data) -> dict:
    """Validator for core.config.Store: checks structure, returns the raw data."""
    parse(data)
    return data


# Automatic tabs --------------------------------------------------------------

def automatic_tab(workbench: str, title: str, toolbar_items: dict, pinned_per_group: int = 2) -> Tab:
    """Tab built from a workbench's own toolbars, for workbenches the layout
    does not cover (e.g. add-on workbenches)."""
    groups = []
    for toolbar, commands in toolbar_items.items():
        if toolbar in STANDARD_TOOLBARS:
            continue
        commands = [c for c in commands if c != "Separator"]
        if not commands:
            continue
        items = [Item(command=c, pinned=n < pinned_per_group) for n, c in enumerate(commands)]
        groups.append(Group(id=toolbar, title=toolbar, items=items))
    return Tab(id="auto:" + workbench, title=title, groups=groups, workbench=workbench, automatic=True)
