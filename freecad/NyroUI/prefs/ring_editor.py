# SPDX-License-Identifier: MIT
"""Visual editor for the ring menus.

Left, a tree whose position IS the condition of a ring:
  workbench ("Every workbench" first) › situation (Nothing selected, Face, Edge,
  Vertex, Object, and the edit and catch-all situations that exist) › special
  cases (e.g. Object › Sketch selected (1)).
A situation without a ring of its own is muted and says which ring opens there
instead ("→ Every workbench", "→ automatic"); that answer comes from the ring
menu's own matching (ring_tree), so it is always right.

Right, only the ring of the selected row: a heading that repeats the path, and
the ring. Its buttons are edited there; its conditions never are. A muted row
shows the ring that opens instead, read-only, with "Own ring for …".

New rings are made only on the left: an own ring for a muted situation, or
"+ Special case" with the few conditions the position does not give. Every
change can be undone; nothing asks for confirmation. OK saves.
Everything is edited on a copy of the layout.
"""

import copy

import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

from ..command_ids import STANDARD_TOOLBARS
from ..components.ringmenu import component as ringmenu_component
from ..components.ringmenu import model
from ..core import commands, context, palette
from ..core.i18n import translate
from . import ring_conditions as rc
from . import ring_tree as rt
from .ring_popover import SpecialCasePopover, command_text
from .ring_preview import RingPreview

ROLE = QtCore.Qt.ItemDataRole.UserRole
LIST_WIDTH = 300
PART_DESIGN = "PartDesignWorkbench"
NOT_INSTALLED = "\0missing"  # scope of the group with rings of missing workbenches


class RingEditor(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(translate("Edit ring menus"))
        self.resize(1120, 780)
        self._store = ringmenu_component.store()
        self._layout = copy.deepcopy(model.parse(self._store.load()))
        self._context = None    # the ring being edited (None: a muted row is shown)
        self._row = ("", "none", None)  # (scope, situation, special case or None) selected
        self._toolbars = {}     # workbench -> its toolbars {title: [command ids]}
        self._automatic = {}    # workbench -> its automatic rings
        self._active = context.active_workbench()
        self._added = []        # workbenches added with "+ Workbench…"
        self._source = None     # the ring a muted row or a ring that never opens points to
        self._load_commands()
        self._standard = self._standard_commands()
        self._history = [copy.deepcopy(self._layout)]
        self._position = 0

        root = QtWidgets.QVBoxLayout(self)
        body = QtWidgets.QHBoxLayout()
        body.setSpacing(16)
        body.addWidget(self._build_list(), 0)
        separator = QtWidgets.QFrame(self)
        separator.setFrameShape(QtWidgets.QFrame.Shape.VLine)
        separator.setFrameShadow(QtWidgets.QFrame.Shadow.Plain)
        separator.setStyleSheet("color: %s" % palette.current().border.name())
        body.addWidget(separator)
        body.addLayout(self._build_ring_side(), 1)
        root.addLayout(body, 1)
        root.addLayout(self._build_footer())
        self._open(*self._row_now())

    def _load_commands(self) -> None:
        """Commands are only known once their workbench was loaded."""
        needed = set()
        for ring in self._layout.contexts:
            needed.update(ring.load)
            needed.update(ring.workbenches)
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            commands.ensure_loaded(sorted(needed))
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()

    # Which commands fit a ring ----------------------------------------------------------

    def _standard_commands(self) -> list:
        """Commands of the classic toolbars every workbench shows (view, measure, ...), in toolbar order."""
        found = []
        for name in self._layout_workbenches():
            for title, items in self._workbench_toolbars(name).items():
                if title in STANDARD_TOOLBARS:
                    found += [c for c in items if c not in found and c != "Separator"]
        return found

    def _workbench_toolbars(self, workbench: str) -> dict:
        if workbench not in self._toolbars:
            commands.ensure_loaded([workbench])
            try:
                self._toolbars[workbench] = Gui.getWorkbench(workbench).getToolbarItems()
            except Exception:
                self._toolbars[workbench] = {}
        return self._toolbars[workbench]

    def _layout_workbenches(self) -> list:
        names = set()
        for ring in self._layout.contexts:
            names.update(ring.workbenches)
        return sorted(names)

    def _workbench_modules(self, workbench: str) -> set:
        """Command prefixes ("PartDesign", "Sketcher", ...) of the workbench's own toolbars."""
        return {
            c.split("_", 1)[0] for title, items in self._workbench_toolbars(workbench).items()
            if title not in STANDARD_TOOLBARS for c in items if "_" in c
        } - {"Separator"}

    def _workbench_commands(self, workbench: str) -> set:
        """Commands of the workbench's own toolbars; addons do not always use a prefix."""
        return {c for title, items in self._workbench_toolbars(workbench).items()
                if title not in STANDARD_TOOLBARS for c in items} - {"Separator"}

    def _allowed(self, ring):
        """Predicate for the commands that fit ring: standard commands, those of its
        workbenches and, while editing, those of the edited object's workbench."""
        if ring is None:
            return lambda _command_id: False
        modules = {"Std"}
        listed = set(self._standard)
        workbenches = list(ring.workbenches)
        if rc.SKETCH in ring.edit_types:
            workbenches.append("SketcherWorkbench")
        for workbench in workbenches:
            modules |= self._workbench_modules(workbench)
            listed |= self._workbench_commands(workbench)
        for edit_type in ring.edit_types:
            if edit_type != rc.SKETCH:
                modules.add(edit_type.split("::", 1)[0])

        def allowed(command_id: str) -> bool:
            if rc.is_unsuitable(command_id):
                return False
            return command_id in listed or command_id.split("_", 1)[0] in modules
        return allowed

    def _catalog(self, ring, allowed) -> list:
        """What the popover offers, as (group title, [command ids]): the toolbars of the
        ring's workbenches (of the Sketcher while editing a sketch), the standard
        toolbars, then the remaining fitting commands by module."""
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
            for title, items in self._workbench_toolbars(workbench).items():
                if title not in STANDARD_TOOLBARS:
                    add(QtCore.QCoreApplication.translate("Workbench", title), items)
        add(translate("Standard"), self._standard)
        rest = {}
        for command_id in Gui.listCommands():
            if command_id not in seen and allowed(command_id):
                rest.setdefault(command_id.split("_", 1)[0], []).append(command_id)
        for module in sorted(rest, key=lambda m: (m != "Std", m)):
            label = translate("Standard") if module == "Std" else module
            add(translate("More: %s") % label, sorted(rest[module], key=lambda c: command_text(c).casefold()))
        return groups

    def _apply_allowed(self) -> None:
        allowed = self._allowed(self._context)
        self.preview.set_allowed(allowed)
        self.preview.set_catalog(self._catalog(self._context, allowed))

    # Scopes -------------------------------------------------------------------------------

    def _installed(self) -> set:
        return {n for n in Gui.listWorkbenches() if n not in rc.SKIPPED_WORKBENCHES}

    def _scopes(self) -> list:
        """Every workbench, the workbenches with rings, the active one, the added ones."""
        installed = self._installed()
        named = {w for r in self._layout.contexts for w in r.workbenches}
        shown = (named & installed) | set(self._added)
        if self._active in installed:
            shown.add(self._active)
        return [""] + sorted(shown, key=lambda n: rc.workbench_title(n).casefold())

    def _missing_rings(self) -> list:
        installed = self._installed()
        return [r for r in self._layout.contexts if r.workbenches and not set(r.workbenches) & installed]

    def _scope_title(self, scope: str) -> str:
        if scope == NOT_INSTALLED:
            return translate("Not installed")
        return rc.workbench_title(scope) if scope else translate("Every workbench")

    def _automatic_of(self, scope: str) -> list:
        """Automatic rings of a workbench no ring names (as the ring menu builds them)."""
        if not scope or self._layout.names(scope):
            return []
        if scope not in self._automatic:
            commands.ensure_loaded([scope])
            self._automatic[scope] = ringmenu_component.automatic_contexts(scope)
        return self._automatic[scope]

    def _is_automatic(self, ring) -> bool:
        return ring is not None and ring.id.startswith("auto:")

    # Left: the tree ------------------------------------------------------------------------

    def _build_list(self) -> QtWidgets.QWidget:
        side = QtWidgets.QWidget(self)
        side.setFixedWidth(LIST_WIDTH)
        layout = QtWidgets.QVBoxLayout(side)
        layout.setContentsMargins(0, 0, 0, 0)
        self.tree = QtWidgets.QTreeWidget(side)
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(14)
        self.tree.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._tree_menu)
        self.tree.currentItemChanged.connect(self._tree_selected)
        layout.addWidget(self.tree, 1)
        delete = QtGui.QShortcut(QtGui.QKeySequence(QtGui.QKeySequence.StandardKey.Delete), self.tree)
        delete.setContext(QtCore.Qt.ShortcutContext.WidgetShortcut)
        delete.activated.connect(self._remove)
        row = QtWidgets.QHBoxLayout()
        self.add_special = QtWidgets.QPushButton(translate("+ Special case"), side)
        self.add_special.setToolTip(translate("A ring for a narrower case of the selected situation, "
                                              "e.g. only when a sketch is selected"))
        self.add_special.clicked.connect(self._show_special)
        row.addWidget(self.add_special)
        self.remove_button = QtWidgets.QPushButton("✕ " + translate("Remove"), side)
        self.remove_button.setToolTip(translate("Removes the selected ring (Undo brings it back)"))
        self.remove_button.clicked.connect(self._remove)
        row.addWidget(self.remove_button)
        layout.addLayout(row)
        self.add_workbench = QtWidgets.QPushButton(translate("+ Workbench…"), side)
        self.add_workbench.setToolTip(translate("Show a workbench that has no rings of its own yet "
                                                "(loads it, which can take a moment)"))
        self.add_workbench.setMenu(QtWidgets.QMenu(self.add_workbench))
        self.add_workbench.menu().aboutToShow.connect(self._fill_workbench_menu)
        layout.addWidget(self.add_workbench)
        for button in (self.add_special, self.remove_button, self.add_workbench):
            button.setAutoDefault(False)
        return side

    def _row_now(self) -> tuple:
        """The row of what the user is doing right now."""
        now = context.situation()
        installed = self._installed()
        scope = self._active if self._active in installed else ""
        if now.edit_type:
            key = rt.EDIT + now.edit_type
            if key not in rt.keys(self._layout, scope):
                scope = ""
            return scope, key, None
        ring = self._layout.context_for(now, self._automatic_of(scope))
        key = now.selection
        if ring is not None and not self._is_automatic(ring) and scope in rt.scopes_of(ring):
            own = rt.own_ring(self._layout, scope, rt.situation(ring))
            return scope, rt.situation(ring), (None if ring is own else ring)
        return scope, key, None

    def _fill_list(self) -> None:
        self.tree.blockSignals(True)
        self.tree.clear()
        colors = palette.current()
        bold = self.tree.font()
        bold.setBold(True)
        current = None
        now = self._row_now()
        for scope in self._scopes():
            top = QtWidgets.QTreeWidgetItem([self._scope_title(scope)])
            top.setFont(0, bold)
            top.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled)  # a heading, not selectable
            self.tree.addTopLevelItem(top)
            for key in rt.keys(self._layout, scope):
                item = self._row_item(scope, key, colors)
                top.addChild(item)
                if (scope, key, None) == self._row:
                    current = item
                if (scope, key, None) == now:
                    item.setText(0, item.text(0) + "  •")
                for special in rt.special_cases(self._layout, scope, key):
                    child = self._special_item(scope, key, special, colors)
                    item.addChild(child)
                    if (scope, key, special) == self._row:
                        current = child
                    if (scope, key, special) == now:
                        child.setText(0, child.text(0) + "  •")
                item.setExpanded(True)
            top.setExpanded(scope == self._row[0] or scope == now[0])
        missing = self._missing_rings()
        if missing:
            top = QtWidgets.QTreeWidgetItem([self._scope_title(NOT_INSTALLED)])
            top.setFont(0, bold)
            top.setForeground(0, colors.muted_text)
            top.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled)
            self.tree.addTopLevelItem(top)
            for ring in missing:
                child = QtWidgets.QTreeWidgetItem(["%s › %s" % (
                    ", ".join(ring.workbenches), rc.condition_text(ring, with_scope=False))])
                child.setForeground(0, colors.muted_text)
                child.setToolTip(0, translate("The workbench of this ring is not installed"))
                child.setData(0, ROLE, (NOT_INSTALLED, rt.situation(ring), ring))
                top.addChild(child)
                if self._row[2] is ring:
                    current = child
            top.setExpanded(self._row[0] == NOT_INSTALLED)
        self.tree.blockSignals(False)
        if current is not None:
            self.tree.setCurrentItem(current)
            self.tree.scrollToItem(current)
        self._update_buttons()

    def _row_item(self, scope: str, key: str, colors) -> QtWidgets.QTreeWidgetItem:
        item = QtWidgets.QTreeWidgetItem()
        item.setData(0, ROLE, (scope, key, None))
        own = rt.own_ring(self._layout, scope, key)
        opened = rt.opens(self._layout, scope, key, self._automatic_of(scope))
        text = rt.label(key)
        if own is None:
            text += "  → " + self._source_text(scope, key, opened)
            item.setForeground(0, colors.muted_text)
            item.setToolTip(0, translate("No ring of its own: the ring named after the arrow opens here"))
        elif rt.winner(self._layout, own, scope) is not own:
            text = "⚠ " + text
            item.setToolTip(0, self._never_text(own, scope))
        item.setText(0, text)
        return item

    def _special_item(self, scope: str, key: str, ring, colors) -> QtWidgets.QTreeWidgetItem:
        item = QtWidgets.QTreeWidgetItem([self._special_text(ring, key)])
        item.setData(0, ROLE, (scope, key, ring))
        if rt.winner(self._layout, ring, scope) is not ring:
            item.setText(0, "⚠ " + item.text(0))
            item.setToolTip(0, self._never_text(ring, scope))
        return item

    def _source_text(self, scope: str, key: str, ring) -> str:
        """Where the ring that opens for a muted row comes from; the situation only if it differs."""
        if ring is None:
            return translate("nothing")
        if self._is_automatic(ring):
            return translate("automatic")
        where = scope if scope in rt.scopes_of(ring) else rt.scopes_of(ring)[0]
        other = rt.situation(ring)
        if where == scope:
            return rt.label(other)
        if other == key:
            return self._scope_title(where)
        return "%s › %s" % (self._scope_title(where), rt.label(other))

    def _special_text(self, ring, key: str) -> str:
        """A special case's conditions without its situation ("Body active", not "Nothing selected, Body active")."""
        text = rc.condition_text(ring, with_scope=False)
        prefix = rt.label(key) + ", "
        return text[len(prefix):] if text.startswith(prefix) else text

    def _never_text(self, ring, scope: str) -> str:
        other = rt.winner(self._layout, ring, scope)
        if other is None:
            return translate("This ring never opens.")
        return translate("This ring never opens: “%s” is checked first and wins.") % self._path(other, scope)

    def _path(self, ring, scope: str) -> str:
        where = scope if scope in rt.scopes_of(ring) else rt.scopes_of(ring)[0]
        key = rt.situation(ring)
        parts = [self._scope_title(where), rt.label(key)]
        if ring is not rt.own_ring(self._layout, where, key):
            parts.append(self._special_text(ring, key))
        return " › ".join(parts)

    def _tree_selected(self, item, _previous) -> None:
        data = item.data(0, ROLE) if item is not None else None
        if data is not None and data != self._row:
            self._open(*data, refill=False)

    def _tree_menu(self, pos) -> None:
        item = self.tree.itemAt(pos)
        if item is None or item.data(0, ROLE) is None:
            return
        self.tree.setCurrentItem(item)
        menu = QtWidgets.QMenu(self)
        if self._context is None and self._row[0] != NOT_INSTALLED:
            own = menu.addMenu(translate("Own ring for this situation"))
            self._fill_own_menu(own)
        if self.add_special.isEnabled():
            menu.addAction(translate("+ Special case"), self._show_special)
        if self.remove_button.isEnabled():
            menu.addAction("✕  " + translate("Remove"), self._remove)
        if not menu.isEmpty():
            menu.exec(self.tree.viewport().mapToGlobal(pos))

    def _update_buttons(self) -> None:
        scope, key, _special = self._row
        self.add_special.setEnabled(scope != NOT_INSTALLED and key in rt.FIXED)
        self.remove_button.setEnabled(self._context is not None)

    def _fill_workbench_menu(self) -> None:
        menu = self.add_workbench.menu()
        menu.clear()
        shown = set(self._scopes())
        for name in rc.own_workbenches():
            if name not in shown:
                menu.addAction(rc.workbench_title(name), lambda n=name: self._add_workbench(n))
        if menu.isEmpty():
            menu.addAction(translate("All workbenches are shown")).setEnabled(False)

    def _add_workbench(self, name: str) -> None:
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            commands.ensure_loaded([name])
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self._added.append(name)
        self._open(name, "none", None)

    # Right: the ring -----------------------------------------------------------------------

    def _build_ring_side(self) -> QtWidgets.QVBoxLayout:
        layout = QtWidgets.QVBoxLayout()
        self.ring_title = QtWidgets.QLabel(self)
        font = self.ring_title.font()
        font.setPointSizeF(font.pointSizeF() * 1.3)
        font.setBold(True)
        self.ring_title.setFont(font)
        layout.addWidget(self.ring_title)
        self.note = QtWidgets.QLabel(self)
        self.note.setWordWrap(True)
        _muted(self.note)
        layout.addWidget(self.note)

        # A situation without its own ring, or a ring that never opens.
        self.banner = QtWidgets.QFrame(self)
        self.banner.setObjectName("NyroUIRingBanner")
        self.banner.setStyleSheet("#NyroUIRingBanner { border: 1px solid %s; border-radius: 6px; }"
                                  % palette.current().border.name())
        banner = QtWidgets.QHBoxLayout(self.banner)
        banner.setContentsMargins(12, 8, 8, 8)
        self.banner_text = QtWidgets.QLabel(self.banner)
        self.banner_text.setWordWrap(True)
        banner.addWidget(self.banner_text, 1)
        self.own_button = QtWidgets.QPushButton(translate("Own ring for this situation"), self.banner)
        self.own_button.setMenu(QtWidgets.QMenu(self.own_button))
        self.own_button.menu().aboutToShow.connect(lambda: self._fill_own_menu(self.own_button.menu()))
        banner.addWidget(self.own_button)
        self.goto_button = QtWidgets.QPushButton(translate("Go to that ring"), self.banner)
        self.goto_button.clicked.connect(self._goto_source)
        banner.addWidget(self.goto_button)
        for button in (self.own_button, self.goto_button):
            button.setAutoDefault(False)
        layout.addWidget(self.banner)

        self.preview = RingPreview(self)
        self.preview.changed.connect(self._record)
        layout.addWidget(self.preview, 1)
        self.hint = QtWidgets.QLabel(self)
        self.hint.setWordWrap(True)
        self.hint.setAlignment(QtCore.Qt.AlignmentFlag.AlignHCenter)
        _muted(self.hint)
        layout.addWidget(self.hint)
        return layout

    def _open(self, scope: str, key: str, special, refill: bool = True) -> None:
        """Shows the row: its own ring or special case to edit, else what opens there, read-only."""
        self._row = (scope, key, special)
        ring = special if special is not None else (
            None if scope == NOT_INSTALLED else rt.own_ring(self._layout, scope, key))
        self._context = ring
        path = [self._scope_title(scope), rt.label(key)]
        if special is not None:
            path.append(self._special_text(special, key))
        self.ring_title.setText("  ›  ".join(path))
        self._source = None
        if ring is not None:
            self.preview.set_read_only(False)
            self.preview.set_ring(ring.items, rc.condition_text(ring, with_scope=False))
            self._apply_allowed()
            self.hint.setText(translate(
                "Click a button to select it, then ✎ edits and ✕ removes it. "
                "“+” adds a command or a group. Drag buttons to move them."))
            shown_scope = scope if scope != NOT_INSTALLED else ring.workbenches[0]
            other = rt.winner(self._layout, ring, shown_scope)
            self.banner.setVisible(other is not ring)
            if other is not ring:
                self.banner_text.setText(self._never_text(ring, shown_scope))
                self.own_button.hide()
                self._source = other
                self.goto_button.setVisible(other is not None)
        else:
            opened = rt.opens(self._layout, scope, key, self._automatic_of(scope))
            self._source = None if self._is_automatic(opened) else opened
            self.preview.set_read_only(True)
            self.preview.set_allowed(lambda _command_id: True)  # nothing to warn about: it is not edited here
            if opened is None:
                self.preview.set_message(translate("No ring opens in this situation."))
            else:
                self.preview.set_ring(opened.items, rc.condition_text(opened, with_scope=False))
            self.hint.setText(translate("Only shown here. Click a group to see its commands."))
            self.banner.show()
            self.banner_text.setText(self._muted_text(scope, key, opened))
            self.own_button.show()
            self.goto_button.setVisible(self._source is not None)
        self.note.setText(self._note_text(scope, key, ring))
        self.note.setVisible(bool(self.note.text()))
        if refill:
            self._fill_list()
        else:
            self._update_buttons()

    def _muted_text(self, scope: str, key: str, opened) -> str:
        title = self._scope_title(scope)
        if opened is None:
            return translate("No ring opens here yet.")
        if self._is_automatic(opened):
            text = translate("%s has no rings of its own: this ring is made from its toolbars "
                             "and follows them.") % title
            if model.automatic_shortened(self._workbench_toolbars(scope)):
                text += " " + translate("Not everything fits: some toolbars or commands are left out.")
            return text
        return translate("%s has no ring of its own for this situation; “%s” opens here.") % (
            title, self._path(opened, scope))

    def _note_text(self, scope: str, key: str, ring) -> str:
        if ring is not None and len(ring.workbenches) > 1:
            others = [rc.workbench_title(w) for w in ring.workbenches if w != scope]
            return translate("Also used in %s: changes apply there too.") % ", ".join(others)
        if scope == "" and key in ("none", "object", rt.ALWAYS):
            return translate("Workbenches without rings of their own use automatic rings "
                             "made from their toolbars instead.")
        return ""

    def _goto_source(self) -> None:
        ring = self._source
        if ring is None:
            return
        scope = self._row[0] if self._row[0] in rt.scopes_of(ring) else rt.scopes_of(ring)[0]
        key = rt.situation(ring)
        own = rt.own_ring(self._layout, scope, key)
        if scope not in self._scopes():
            self._added.append(scope)
        self._open(scope, key, None if ring is own else ring)

    def _fill_own_menu(self, menu: QtWidgets.QMenu) -> None:
        menu.clear()
        scope, key, _special = self._row
        opened = rt.opens(self._layout, scope, key, self._automatic_of(scope))
        if opened is not None and opened.items:
            menu.addAction(translate("Start with a copy of the ring shown"), lambda: self._make_own("copy"))
        if scope:
            menu.addAction(translate("Start with the tools of the workbench"), lambda: self._make_own("tools"))
        menu.addAction(translate("Start empty"), lambda: self._make_own("empty"))

    # Creating and removing rings -------------------------------------------------------------

    def _materialize(self, scope: str) -> None:
        """A workbench that gets its first ring keeps its automatic rings, as own rings:
        otherwise adding one ring would silently change the others."""
        for auto in self._automatic_of(scope):
            ring = copy.deepcopy(auto)
            ring.id = self._new_id()
            ring.title = rc.condition_text(ring, with_scope=False)
            self._layout.contexts.insert(rt.insert_position(self._layout, ring, scope), ring)
        self._automatic.pop(scope, None)

    def _make_own(self, start: str) -> None:
        scope, key, _special = self._row
        opened = rt.opens(self._layout, scope, key, self._automatic_of(scope))
        was_automatic = self._is_automatic(opened)
        self._materialize(scope)
        if was_automatic and start == "copy" and rt.own_ring(self._layout, scope, key) is not None:
            self._record()
            self._open(scope, key, None)
            return
        items = []
        if start == "copy" and opened is not None:
            items = copy.deepcopy(opened.items)
        elif start == "tools":
            items = model.automatic_items(self._workbench_toolbars(scope))
        own = rt.own_ring(self._layout, scope, key)
        if own is not None:  # made by _materialize
            own.items = items
        else:
            load = list(opened.load) if start == "copy" and opened is not None else ([scope] if scope else [])
            if scope and scope not in load:
                load.insert(0, scope)
            ring = model.RingContext(id=self._new_id(), title="", items=items, load=load,
                                     workbenches=[scope] if scope else [], selection=key)
            ring.title = rc.condition_text(ring, with_scope=False)
            self._layout.contexts.insert(rt.insert_position(self._layout, ring, scope), ring)
        self._record()
        self._open(scope, key, None)

    def _show_special(self) -> None:
        scope, key, _special = self._row
        popover = SpecialCasePopover(self, key, rt.label(key), scope == PART_DESIGN)
        popover.create.connect(self._create_special)
        popover.show_below(self.add_special)

    def _create_special(self, conditions: dict, copy_ring: bool) -> None:
        scope, key, _special = self._row
        probe = model.RingContext(id="", title="", workbenches=[scope] if scope else [], **conditions)
        for ring in rt.rings(self._layout, scope, key):
            if rc.conditions(ring) == rc.conditions(probe):
                self._open(scope, key, ring if ring is not rt.own_ring(self._layout, scope, key) else None)
                return  # exists already
        opened = rt.opens(self._layout, scope, key, self._automatic_of(scope))
        self._materialize(scope)
        probe.id = self._new_id()
        probe.load = list(opened.load) if copy_ring and opened is not None else ([scope] if scope else [])
        if scope and scope not in probe.load:
            probe.load.insert(0, scope)
        probe.items = copy.deepcopy(opened.items) if copy_ring and opened is not None else []
        probe.title = rc.condition_text(probe, with_scope=False)
        self._layout.contexts.insert(rt.insert_position(self._layout, probe, scope), probe)
        self._record()
        self._open(scope, key, probe)

    def _remove(self) -> None:
        ring = self._context
        if ring is None:
            return
        scope, key, _special = self._row
        if scope in ring.workbenches and len(ring.workbenches) > 1:
            ring.workbenches.remove(scope)  # still used by the others
        else:
            self._layout.contexts.remove(ring)  # an empty list would make it global
        self._record()
        if scope == NOT_INSTALLED:
            self._open(*self._row_now())
        else:
            self._open(scope, key, None)

    def _new_id(self) -> str:
        ids = {r.id for r in self._layout.contexts}
        n = 1
        while "custom_%d" % n in ids:
            n += 1
        return "custom_%d" % n

    # Undo ---------------------------------------------------------------------------------

    def _build_footer(self) -> QtWidgets.QHBoxLayout:
        row = QtWidgets.QHBoxLayout()
        self.undo = QtWidgets.QPushButton("↶ " + translate("Undo"), self)
        self.undo.setShortcut(QtGui.QKeySequence.StandardKey.Undo)
        self.undo.clicked.connect(lambda: self._step(-1))
        self.redo = QtWidgets.QPushButton("↷ " + translate("Redo"), self)
        self.redo.setShortcut(QtGui.QKeySequence.StandardKey.Redo)
        self.redo.clicked.connect(lambda: self._step(1))
        for button in (self.undo, self.redo):
            button.setAutoDefault(False)
            row.addWidget(button)
        row.addStretch(1)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.StandardButton.Ok | QtWidgets.QDialogButtonBox.StandardButton.Cancel, self
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        row.addWidget(buttons)
        self._update_undo()
        return row

    def _record(self) -> None:
        """Called after every change: a new step that Undo goes back from."""
        del self._history[self._position + 1:]
        self._history.append(copy.deepcopy(self._layout))
        self._position += 1
        self._update_undo()
        self._fill_list()

    def _step(self, direction: int) -> None:
        target = self._position + direction
        if not 0 <= target < len(self._history):
            return
        scope, key, special = self._row
        special_id = special.id if special is not None else None
        self._position = target
        self._layout = copy.deepcopy(self._history[target])
        self._automatic = {}  # whether a workbench is named may have changed
        special = next((r for r in self._layout.contexts if r.id == special_id), None)
        self._update_undo()
        if special_id is not None and special is None:
            self._open(scope if scope != NOT_INSTALLED else "", key if key in rt.FIXED else "none", None)
        else:
            self._open(scope, key, special)

    def _update_undo(self) -> None:
        self.undo.setEnabled(self._position > 0)
        self.redo.setEnabled(self._position < len(self._history) - 1)

    # Saving -----------------------------------------------------------------------------------

    def _save(self) -> None:
        for ring in self._layout.contexts:
            ring.items = [i for i in ring.items if not (i.is_submenu and not i.items)]
        try:
            data = model.to_dict(self._layout)
            model.validate(data)
            self._store.save(data)
        except (OSError, ValueError) as exc:
            QtWidgets.QMessageBox.warning(self, translate("Saving failed"), str(exc))
            return
        self.accept()


def _muted(label: QtWidgets.QLabel) -> None:
    label.setStyleSheet("color: %s" % palette.current().muted_text.name())
