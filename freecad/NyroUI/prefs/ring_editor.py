# SPDX-License-Identifier: MIT
"""Visual editor for the ring menus.

The same rules on every level: a click selects, nothing else; actions are
buttons that mean the same everywhere: "+" adds, "✎" opens the panel of the
selected object, "✕" removes it at once. Every change can be undone with the
Undo button, so nothing asks for confirmation.

- The ring page shows one ring: the one that would open right now. Above it
  a sentence says where and when it appears, its ✎ opens "When". If the active
  workbench has no ring of its own (e.g. an addon), the page says so and offers
  to create one, empty or with the workbench's tools.
- One level deeper, "All rings" lists the rings by workbench; a selected ring
  gets ✎ (open it) and ✕; "+ New ring" asks where and when.

Which ring wins is not shown: a new or changed ring is placed before the less
specific rings of its workbench, so "Body selected" comes before "Object selected".
Everything is edited on a copy of the layout; OK saves it.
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
from .ring_popover import NewRingPopover, WhenPopover, command_text
from .ring_preview import RingPreview

ROLE = QtCore.Qt.ItemDataRole.UserRole
RING_PAGE, LIST_PAGE = 0, 1


class RingEditor(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(translate("Edit ring menus"))
        self.resize(900, 760)
        self._store = ringmenu_component.store()
        self._layout = copy.deepcopy(model.parse(self._store.load()))
        self._context = None    # the ring shown
        self._toolbars = {}     # workbench -> its toolbars {title: [command ids]}
        self._active = context.active_workbench()
        self._load_commands()
        self._standard = self._standard_commands()
        self._history = [copy.deepcopy(self._layout)]
        self._position = 0

        root = QtWidgets.QVBoxLayout(self)
        self.pages = QtWidgets.QStackedWidget(self)
        self.pages.addWidget(self._build_ring_page())
        self.pages.addWidget(self._build_list_page())
        root.addWidget(self.pages, 1)
        root.addLayout(self._build_footer())
        self._show_current()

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

    # Ring page ---------------------------------------------------------------------------

    def _build_ring_page(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget(self)
        layout = QtWidgets.QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        top = QtWidgets.QHBoxLayout()
        all_rings = QtWidgets.QPushButton(translate("All rings…"), page)
        all_rings.setToolTip(translate("The rings of every workbench; create and delete rings"))
        all_rings.clicked.connect(self._show_list)
        top.addStretch(1)
        top.addWidget(all_rings)
        layout.addLayout(top)

        self.ring_title = QtWidgets.QLabel(page)
        font = self.ring_title.font()
        font.setPointSizeF(font.pointSizeF() * 1.3)
        font.setBold(True)
        self.ring_title.setFont(font)
        self.ring_title.setAlignment(QtCore.Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(self.ring_title)
        sentence = QtWidgets.QHBoxLayout()
        sentence.addStretch(1)
        self.ring_where = QtWidgets.QLabel(page)
        _muted(self.ring_where)
        sentence.addWidget(self.ring_where)
        self.edit_when = QtWidgets.QToolButton(page)
        self.edit_when.setText("✎ " + translate("When…"))
        self.edit_when.setToolTip(translate("When does this ring appear?"))
        self.edit_when.setAutoRaise(True)
        self.edit_when.clicked.connect(self._show_when)
        sentence.addWidget(self.edit_when)
        sentence.addStretch(1)
        layout.addLayout(sentence)

        # Workbench without a ring of its own, e.g. an addon.
        self.notice = QtWidgets.QFrame(page)
        self.notice.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)
        notice = QtWidgets.QHBoxLayout(self.notice)
        self.notice_text = QtWidgets.QLabel(self.notice)
        self.notice_text.setWordWrap(True)
        notice.addWidget(self.notice_text, 1)
        self.own_ring = QtWidgets.QPushButton(self.notice)
        own_menu = QtWidgets.QMenu(self.own_ring)
        own_menu.addAction(translate("With the tools of the workbench"), lambda: self._create_own(True))
        own_menu.addAction(translate("Empty"), lambda: self._create_own(False))
        self.own_ring.setMenu(own_menu)
        notice.addWidget(self.own_ring)
        layout.addWidget(self.notice)

        self.preview = RingPreview(page)
        self.preview.changed.connect(self._record)
        layout.addWidget(self.preview, 1)
        hint = QtWidgets.QLabel(translate(
            "Click a button to select it, then ✎ edits and ✕ removes it. "
            "“+” adds a command or a group. Drag buttons to move them."), page)
        hint.setWordWrap(True)
        hint.setAlignment(QtCore.Qt.AlignmentFlag.AlignHCenter)
        _muted(hint)
        layout.addWidget(hint)
        return page

    def _show_current(self) -> None:
        """Starts with the ring that would open right now."""
        ring = self._layout.context_for(context.situation())
        if ring is None:
            general = [r for r in self._layout.contexts if not r.workbenches and not r.edit_types]
            ring = general[-1] if general else None
        self._open_ring(ring)

    def _open_ring(self, ring) -> None:
        self._context = ring
        self.pages.setCurrentIndex(RING_PAGE)
        self.edit_when.setVisible(ring is not None)
        if ring is None:
            self.ring_title.setText(translate("No ring"))
            self.ring_where.setText("")
            self.preview.set_message(translate("Create a ring under “All rings”."))
        else:
            self._update_heading()
            self.preview.set_ring(ring.items, rc.condition_text(ring, with_scope=False))
            self._apply_allowed()
        self._update_notice()

    def _update_heading(self) -> None:
        ring = self._context
        self.ring_title.setText(rc.condition_text(ring, with_scope=False))
        self.ring_where.setText(rc.where_text(ring))

    def _update_notice(self) -> None:
        """Offers a ring for the active workbench if it has none and a general ring is shown."""
        name = self._active
        wanted = (name in Gui.listWorkbenches() and name not in rc.SKIPPED_WORKBENCHES
                  and not any(name in r.workbenches for r in self._layout.contexts)
                  and (self._context is None or not self._context.workbenches))
        self.notice.setVisible(wanted)
        if wanted:
            title = rc.workbench_title(name)
            self.notice_text.setText(translate("%s has no ring of its own yet; this general ring appears there.")
                                     % title)
            self.own_ring.setText(translate("+ Ring for %s") % title)

    def _create_own(self, with_tools: bool) -> None:
        self._create_ring(self._active, {"selection": "none"}, with_tools)

    def _show_when(self) -> None:
        if self._context is None:
            return
        popover = WhenPopover(self, self._context)
        popover.changed.connect(self._when_changed)
        popover.show_below(self.edit_when)

    def _when_changed(self) -> None:
        ring = self._context
        ring.title = rc.condition_text(ring, with_scope=False)
        self._insert(ring)
        self._update_heading()
        self._apply_allowed()
        self._record()

    # List page ("All rings") -------------------------------------------------------------

    def _build_list_page(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget(self)
        layout = QtWidgets.QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        top = QtWidgets.QHBoxLayout()
        back = QtWidgets.QPushButton("‹ " + translate("Back to the ring"), page)
        back.clicked.connect(lambda: self._open_ring(self._context) if self._context else self._show_current())
        top.addWidget(back)
        top.addStretch(1)
        layout.addLayout(top)
        layout.addWidget(_caption(translate("All rings"), page))
        hint = QtWidgets.QLabel(translate("In each workbench the matching ring appears; the rings under "
                                          "“Every workbench” apply where none matches."), page)
        hint.setWordWrap(True)
        _muted(hint)
        layout.addWidget(hint)
        self.tree = QtWidgets.QTreeWidget(page)
        self.tree.setHeaderHidden(True)
        self.tree.setColumnCount(2)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        self.tree.header().setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        self.tree.currentItemChanged.connect(self._list_selected)
        self.tree.itemDoubleClicked.connect(lambda item, _column: self._open_item(item))
        layout.addWidget(self.tree, 1)
        delete = QtGui.QShortcut(QtGui.QKeySequence(QtGui.QKeySequence.StandardKey.Delete), self.tree)
        delete.setContext(QtCore.Qt.ShortcutContext.WidgetShortcut)
        delete.activated.connect(lambda: self._delete_item(self.tree.currentItem()))
        row = QtWidgets.QHBoxLayout()
        self.new_ring = QtWidgets.QPushButton(translate("+ New ring"), page)
        self.new_ring.clicked.connect(self._show_new_ring)
        row.addWidget(self.new_ring)
        row.addStretch(1)
        layout.addLayout(row)
        return page

    def _show_list(self) -> None:
        self._fill_tree()
        self.pages.setCurrentIndex(LIST_PAGE)

    def _rings_of(self, scope: str) -> list:
        if scope:
            members = [r for r in self._layout.contexts if scope in r.workbenches]
        else:
            members = [r for r in self._layout.contexts if not r.workbenches]
        # Edit-mode rings always come first (see the matching tiers in model.py).
        return sorted(members, key=lambda r: 0 if r.edit_types else 1)

    def _fill_tree(self) -> None:
        self.tree.blockSignals(True)
        self.tree.clear()
        muted = QtGui.QBrush(palette.current().muted_text)
        current = None
        groups = [("", translate("Every workbench"))]
        groups += [(n, rc.workbench_title(n)) for n in rc.own_workbenches()]
        for scope, title in groups:
            group = QtWidgets.QTreeWidgetItem([title])
            group.setData(0, ROLE, scope)
            rings = self._rings_of(scope)
            if not rings:
                group.setForeground(0, muted)
            for ring in rings:
                child = QtWidgets.QTreeWidgetItem([rc.condition_text(ring, with_scope=False)])
                child.setData(0, ROLE, ring)
                group.addChild(child)
                if ring is self._context and current is None:
                    current = child
            self.tree.addTopLevelItem(group)
            group.setExpanded(bool(rings))
        self.tree.blockSignals(False)
        if current is not None:
            self.tree.setCurrentItem(current)
            self.tree.scrollToItem(current)

    def _list_selected(self, item, previous) -> None:
        """The selected ring gets its ✎ and ✕ beside it."""
        if previous is not None:
            self.tree.removeItemWidget(previous, 1)
        if item is None or not isinstance(item.data(0, ROLE), model.RingContext):
            return
        actions = QtWidgets.QWidget(self.tree)
        row = QtWidgets.QHBoxLayout(actions)
        row.setContentsMargins(0, 0, 4, 0)
        row.setSpacing(2)
        for text, tooltip, slot in (("✎", translate("Edit"), lambda: self._open_item(item)),
                                    ("✕", translate("Remove"), lambda: self._delete_item(item))):
            button = QtWidgets.QToolButton(actions)
            button.setText(text)
            button.setToolTip(tooltip)
            button.setAutoRaise(True)
            button.clicked.connect(slot)
            row.addWidget(button)
        self.tree.setItemWidget(item, 1, actions)

    def _open_item(self, item) -> None:
        if item is not None and isinstance(item.data(0, ROLE), model.RingContext):
            self._open_ring(item.data(0, ROLE))

    def _delete_item(self, item) -> None:
        if item is None or not isinstance(item.data(0, ROLE), model.RingContext):
            return
        ring = item.data(0, ROLE)
        self._layout.contexts.remove(ring)
        if ring is self._context:
            self._context = None
        self._record()
        self._fill_tree()

    def _selected_scope(self) -> str:
        item = self.tree.currentItem()
        if item is None:
            return ""
        if item.parent() is not None:
            item = item.parent()
        return item.data(0, ROLE) or ""

    def _show_new_ring(self) -> None:
        popover = NewRingPopover(self, self._selected_scope())
        popover.create.connect(self._create_ring)
        popover.show_below(self.new_ring)

    # Creating and ordering rings ------------------------------------------------------------

    def _create_ring(self, scope: str, conditions: dict, with_tools: bool) -> None:
        existing = [r for r in self._rings_of(scope)
                    if rc.conditions(r) == rc.conditions(model.RingContext(id="", title="", **conditions))]
        if existing:
            self._open_ring(existing[0])  # that ring exists already
            return
        ring = None
        if with_tools and scope:
            commands.ensure_loaded([scope])
            try:
                toolbars = Gui.getWorkbench(scope).getToolbarItems()
            except Exception:
                toolbars = {}
            ring = model.automatic_context(self._new_id(), scope, "", toolbars)
            if not ring.items:
                ring = None
            else:
                for key, value in conditions.items():
                    setattr(ring, key, value)
        if ring is None:
            ring = model.RingContext(id=self._new_id(), title="", workbenches=[scope] if scope else [],
                                     load=[scope] if scope else [], **conditions)
        ring.title = rc.condition_text(ring, with_scope=False)
        self._insert(ring)
        self._record()
        self._open_ring(ring)

    def _insert(self, ring) -> None:
        """Places ring before the rings of its workbench that are not more specific, else after them.

        Equal ones count too: "Pad selected" must come before "Feature selected"."""
        contexts = self._layout.contexts
        if ring in contexts:
            contexts.remove(ring)
        scope = ring.workbenches[0] if ring.workbenches else ""
        members = [r for r in self._rings_of(scope) if r is not ring]
        weaker = [r for r in members if rc.specificity(r) <= rc.specificity(ring)]
        if weaker:
            contexts.insert(contexts.index(weaker[0]), ring)
        elif members:
            contexts.insert(contexts.index(members[-1]) + 1, ring)
        else:
            contexts.append(ring)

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
        self._update_notice()

    def _step(self, direction: int) -> None:
        target = self._position + direction
        if not 0 <= target < len(self._history):
            return
        current_id = self._context.id if self._context is not None else None
        self._position = target
        self._layout = copy.deepcopy(self._history[target])
        ring = next((r for r in self._layout.contexts if r.id == current_id), None)
        self._update_undo()
        if self.pages.currentIndex() == LIST_PAGE:
            self._context = ring
            self._fill_tree()
        elif ring is not None:
            self._open_ring(ring)
        else:
            self._show_current()  # the ring shown was created by the step undone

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


def _caption(text: str, parent) -> QtWidgets.QLabel:
    label = QtWidgets.QLabel(text, parent)
    font = label.font()
    font.setBold(True)
    label.setFont(font)
    return label


def _muted(label: QtWidgets.QLabel) -> None:
    label.setStyleSheet("color: %s" % palette.current().muted_text.name())
