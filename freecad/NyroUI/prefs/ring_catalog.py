# SPDX-License-Identifier: MIT
"""Which commands fit a ring, and the layout changes shared by the ring
editor and the quick edit in the open ring menu."""

import copy

import FreeCADGui as Gui
from PySide import QtCore

from ..command_ids import STANDARD_TOOLBARS
from ..core import commands
from ..core.i18n import translate
from . import ring_conditions as rc
from . import ring_tree as rt
from .ring_popover import command_text


class Catalog:
    """Commands for rings. standard_from: workbenches whose standard toolbars
    (view, measure, ...) give the standard commands; they are the same in every
    workbench, so one loaded workbench is enough for a quick look."""

    def __init__(self, standard_from: list):
        self._toolbars = {}  # workbench -> its toolbars {title: [command ids]}
        self.standard = []
        for name in standard_from:
            for title, items in self.toolbars(name).items():
                if title in STANDARD_TOOLBARS:
                    self.standard += [c for c in items if c not in self.standard and c != "Separator"]

    def toolbars(self, workbench: str) -> dict:
        if workbench not in self._toolbars:
            commands.ensure_loaded([workbench])
            try:
                self._toolbars[workbench] = Gui.getWorkbench(workbench).getToolbarItems()
            except Exception:
                self._toolbars[workbench] = {}
        return self._toolbars[workbench]

    def _modules(self, workbench: str) -> set:
        """Command prefixes ("PartDesign", "Sketcher", ...) of the workbench's own toolbars."""
        return {
            c.split("_", 1)[0] for title, items in self.toolbars(workbench).items()
            if title not in STANDARD_TOOLBARS for c in items if "_" in c
        } - {"Separator"}

    def _commands(self, workbench: str) -> set:
        """Commands of the workbench's own toolbars; addons do not always use a prefix."""
        return {c for title, items in self.toolbars(workbench).items()
                if title not in STANDARD_TOOLBARS for c in items} - {"Separator"}

    def allowed(self, ring):
        """Predicate for the commands that fit ring: standard commands, those of its
        workbenches and, while editing, those of the edited object's workbench."""
        if ring is None:
            return lambda _command_id: False
        modules = {"Std"}
        listed = set(self.standard)
        workbenches = list(ring.workbenches)
        if rc.SKETCH in ring.edit_types:
            workbenches.append("SketcherWorkbench")
        for workbench in workbenches:
            modules |= self._modules(workbench)
            listed |= self._commands(workbench)
        for edit_type in ring.edit_types:
            if edit_type != rc.SKETCH:
                modules.add(edit_type.split("::", 1)[0])

        def allowed(command_id: str) -> bool:
            if rc.is_unsuitable(command_id):
                return False
            return command_id in listed or command_id.split("_", 1)[0] in modules
        return allowed

    def groups(self, ring, allowed) -> list:
        """What the command popover offers, as (group title, [command ids]): the
        toolbars of the ring's workbenches (of the Sketcher while editing a sketch),
        the standard toolbars, then the remaining fitting commands by module."""
        if ring is None:
            return []
        groups = []
        seen = set()

        def add(title, ids):
            ids = [c for c in dict.fromkeys(ids) if c not in seen and allowed(c) and commands.exists(c)]
            if ids:
                groups.append((title, ids))
                seen.update(ids)

        workbenches = list(ring.workbenches)
        if rc.SKETCH in ring.edit_types:
            workbenches.insert(0, "SketcherWorkbench")
        for workbench in workbenches:
            for title, items in self.toolbars(workbench).items():
                if title not in STANDARD_TOOLBARS:
                    add(QtCore.QCoreApplication.translate("Workbench", title), items)
        add(translate("Standard"), self.standard)
        rest = {}
        for command_id in Gui.listCommands():
            if command_id not in seen and allowed(command_id):
                rest.setdefault(command_id.split("_", 1)[0], []).append(command_id)
        for module in sorted(rest, key=lambda m: (m != "Std", m)):
            label = translate("Standard") if module == "Std" else module
            add(translate("More: %s") % label, sorted(rest[module], key=lambda c: command_text(c).casefold()))
        return groups


def new_id(layout) -> str:
    ids = {r.id for r in layout.contexts}
    n = 1
    while "custom_%d" % n in ids:
        n += 1
    return "custom_%d" % n


def materialize(layout, scope: str, automatic: list) -> None:
    """A workbench that gets its first ring keeps its automatic rings, as own rings:
    otherwise adding one ring would silently change the others."""
    for auto in automatic:
        ring = copy.deepcopy(auto)
        ring.id = new_id(layout)
        ring.title = rc.condition_text(ring, with_scope=False)
        layout.contexts.insert(rt.insert_position(layout, ring, scope), ring)
