# SPDX-License-Identifier: MIT
"""Visual editor for the ring menus.

Left: the rings as a tree, "Everywhere" and one group per installed
workbench; each ring is named after when it appears ("Edge selected").
"+ Ring" asks for that; the detailed conditions sit under "More conditions".
Center: the selected ring as an editable preview (see ring_preview).
Right: the command library; drag commands onto the ring or double-click them.

Which ring wins is not shown: a new or changed ring is placed before the less
specific rings of its group, so "Body selected" comes before "Object selected".

Everything is edited on a copy of the layout; OK saves it.
"""

import copy

import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

from ..components.ringmenu import component as ringmenu_component
from ..command_ids import STANDARD_TOOLBARS
from ..components.ringmenu import model
from ..core import commands, context, palette
from ..core.context import SELECTION_KINDS
from ..core.i18n import QT_TRANSLATE_NOOP, translate
from .command_library import CommandLibrary
from .ring_preview import RingPreview

ROLE = QtCore.Qt.ItemDataRole.UserRole
SKIPPED_WORKBENCHES = {"NoneWorkbench", "TestWorkbench"}
SKETCH = "Sketcher::SketchObject"

SELECTION_LABELS = {
    None: QT_TRANSLATE_NOOP("NyroUI", "Any"),
    "none": QT_TRANSLATE_NOOP("NyroUI", "Nothing selected"),
    "face": QT_TRANSLATE_NOOP("NyroUI", "Face"),
    "edge": QT_TRANSLATE_NOOP("NyroUI", "Edge"),
    "vertex": QT_TRANSLATE_NOOP("NyroUI", "Vertex"),
    "object": QT_TRANSLATE_NOOP("NyroUI", "Object"),
}
NEW_RING_CHOICES = (
    ("none", QT_TRANSLATE_NOOP("NyroUI", "Nothing selected")),
    ("face", QT_TRANSLATE_NOOP("NyroUI", "Face selected")),
    ("edge", QT_TRANSLATE_NOOP("NyroUI", "Edge selected")),
    ("vertex", QT_TRANSLATE_NOOP("NyroUI", "Vertex selected")),
    ("object", QT_TRANSLATE_NOOP("NyroUI", "Object selected")),
)
TYPE_LABELS = {
    "Sketcher::SketchObject": QT_TRANSLATE_NOOP("NyroUI", "Sketch"),
    "Part::Part2DObject": QT_TRANSLATE_NOOP("NyroUI", "2D profile"),
    "PartDesign::Body": QT_TRANSLATE_NOOP("NyroUI", "Body"),
    "PartDesign::Feature": QT_TRANSLATE_NOOP("NyroUI", "Feature"),
}
# Standard commands that make no sense in a ring menu (offered nowhere in the editor).
# Std_DockOverlay* are excluded by prefix, see _allowed().
UNSUITABLE = {
    # Help and info
    "Std_About", "Std_AboutQt", "Std_WhatsThis", "Std_HelpGroup", "Std_OnlineHelp", "Std_OnlineHelpWebsite",
    "Std_PythonHelp", "Std_DevHandbook", "Std_ReportBug", "Std_FreeCADDonation", "Std_FreeCADForum",
    "Std_FreeCADUserHub", "Std_FreeCADWebsite",
    # Tests and debugging
    "Std_Test1", "Std_Test2", "Std_Test3", "Std_Test4", "Std_Test5", "Std_Test6", "Std_TestCmdFuncs",
    "Std_TestConsoleOutput", "Std_TestProgress1", "Std_TestProgress2", "Std_TestProgress3", "Std_TestProgress4",
    "Std_TestProgress5", "Std_TestQM", "Std_TestReloadQM", "Std_MDITest1", "Std_MDITest2", "Std_MDITest3",
    "Std_ViewExample1", "Std_ViewExample2", "Std_ViewExample3", "Std_MacroAttachDebugger", "Std_ViewIvIssueCamPos",
    "Std_ReloadStyleSheet",
    # Application and windows
    "Std_Quit", "Std_RestartInSafeMode", "Std_DlgCustomize", "Std_DlgParameter", "Std_DlgPreferences",
    "Std_AddonMgr", "Std_AddonMgrPip", "Std_ActivateNextWindow", "Std_ActivatePrevWindow", "Std_CascadeWindows",
    "Std_TileWindows", "Std_CloseActiveWindow", "Std_CloseAllWindows", "Std_Windows", "Std_WindowsMenu",
    "Std_ViewStatusBar", "Std_ToolBarMenu", "Std_DockViewMenu", "Std_UserInterface", "Std_ToggleToolBarLock",
    "Std_ViewDock", "Std_ViewUndock", "Std_ViewDockUndockFullscreen", "Std_TreeSingleDocument",
    "Std_TreeMultiDocument",
    # Files and document
    "Std_New", "Std_Open", "Std_OpenGroup", "Std_RecentFiles", "Std_RecentMacros", "Std_SaveAs", "Std_SaveAll",
    "Std_SaveCopy", "Std_SaveGroup", "Std_Revert", "Std_MergeProjects", "Std_Import", "Std_Export", "Std_Print",
    "Std_PrintPreview", "Std_PrintPdf", "Std_ProjectInfo", "Std_OpenMacrosFolder", "Std_Workbench",
    # Tree view internals
    "Std_TreeDrag", "Std_TreePreSelection", "Std_TreeRecordSelection", "Std_TreeSyncPlacement",
    "Std_TreeSyncSelection", "Std_TreeSyncView", "Std_TreeViewActions", "Std_TreeCollapseDocument",
}
BODY_LABELS = (
    (None, QT_TRANSLATE_NOOP("NyroUI", "Any")),
    (True, QT_TRANSLATE_NOOP("NyroUI", "Yes")),
    (False, QT_TRANSLATE_NOOP("NyroUI", "No")),
)


class RingEditor(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(translate("Edit ring menus"))
        self.resize(1240, 780)
        self._store = ringmenu_component.store()
        self._layout = copy.deepcopy(model.parse(self._store.load()))
        self._context = None    # the ring shown, or None
        self._scope = ""        # its group: "" for everywhere, else a workbench
        self._updating = False
        self._modules = {}      # workbench -> command prefixes of its own toolbars
        self._load_commands()
        self._standard = self._standard_commands()
        self._command_count = len(Gui.listCommands())

        root = QtWidgets.QVBoxLayout(self)
        columns = QtWidgets.QHBoxLayout()
        columns.addWidget(self._build_left(), 0)
        columns.addWidget(self._build_center(), 1)
        columns.addWidget(self._build_right(), 0)
        root.addLayout(columns, 1)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.StandardButton.Ok | QtWidgets.QDialogButtonBox.StandardButton.Cancel, self
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)
        self._fill_tree()
        self._show_current()

    def _show_current(self) -> None:
        """Starts with the ring that would open right now, else the active workbench's group."""
        now = context.situation()
        ring = self._layout.context_for(now)
        if ring is not None:
            scope = now.workbench if now.workbench in ring.workbenches else (ring.workbenches or [""])[0]
            self._show(ring, scope)
        elif now.workbench in Gui.listWorkbenches():
            self._show(None, now.workbench)
        else:
            self._show(None, "")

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

    def _standard_commands(self) -> set:
        """Commands of the classic toolbars every workbench shows (view, measure, ...)."""
        found = set()
        for name in self._layout_workbenches():
            try:
                toolbars = Gui.getWorkbench(name).getToolbarItems()
            except Exception:
                continue
            found.update(c for title, items in toolbars.items() if title in STANDARD_TOOLBARS for c in items)
        return found

    def _layout_workbenches(self) -> list:
        names = set()
        for ring in self._layout.contexts:
            names.update(ring.workbenches)
        return sorted(names)

    def _workbench_modules(self, workbench: str) -> set:
        """Command prefixes ("PartDesign", "Sketcher", ...) of the workbench's own toolbars."""
        if workbench not in self._modules:
            commands.ensure_loaded([workbench])
            try:
                toolbars = Gui.getWorkbench(workbench).getToolbarItems()
            except Exception:
                toolbars = {}
            self._modules[workbench] = {
                c.split("_", 1)[0] for title, items in toolbars.items() if title not in STANDARD_TOOLBARS
                for c in items if "_" in c
            } - {"Separator"}
        return self._modules[workbench]

    def _allowed(self, ring):
        """Predicate for the commands that fit ring: standard commands, those of its
        workbenches and, while editing, those of the edited object's workbench."""
        if ring is None:
            return lambda _command_id: False
        modules = {"Std"}
        for workbench in ring.workbenches:
            modules |= self._workbench_modules(workbench)
        for edit_type in ring.edit_types:
            modules.add("Sketcher" if edit_type == SKETCH else edit_type.split("::", 1)[0])
        standard = self._standard

        def allowed(command_id: str) -> bool:
            if command_id in UNSUITABLE or command_id.startswith("Std_DockOverlay"):
                return False
            return command_id.split("_", 1)[0] in modules or command_id in standard
        return allowed

    def _apply_allowed(self) -> None:
        allowed = self._allowed(self._context)
        count = len(Gui.listCommands())
        if count != self._command_count:  # a workbench was loaded just now
            self._command_count = count
            self.library.refresh()
        self.library.set_allowed(allowed)
        self.preview.set_allowed(allowed)

    # Left: the rings -------------------------------------------------------------------

    def _build_left(self) -> QtWidgets.QWidget:
        panel = QtWidgets.QWidget(self)
        panel.setFixedWidth(300)
        layout = QtWidgets.QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(_caption(translate("Rings"), panel))

        self.tree = QtWidgets.QTreeWidget(panel)
        self.tree.setHeaderHidden(True)
        self.tree.currentItemChanged.connect(self._tree_selected)
        self.tree.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._tree_menu)
        layout.addWidget(self.tree, 1)
        delete = QtGui.QShortcut(QtGui.QKeySequence(QtGui.QKeySequence.StandardKey.Delete), self.tree)
        delete.setContext(QtCore.Qt.ShortcutContext.WidgetShortcut)
        delete.activated.connect(self._delete_ring)

        row = QtWidgets.QHBoxLayout()
        self.add_ring = QtWidgets.QPushButton(translate("+ Ring"), panel)
        self.add_ring.setToolTip(translate("A new ring for the selected group"))
        self.add_ring_menu = QtWidgets.QMenu(self.add_ring)
        self.add_ring_menu.aboutToShow.connect(self._fill_add_menu)
        self.add_ring.setMenu(self.add_ring_menu)
        row.addWidget(self.add_ring, 1)
        self.delete_ring = QtWidgets.QPushButton(translate("Delete"), panel)
        self.delete_ring.clicked.connect(self._delete_ring)
        row.addWidget(self.delete_ring)
        layout.addLayout(row)

        self.more = QtWidgets.QToolButton(panel)
        self.more.setText(translate("More conditions"))
        self.more.setCheckable(True)
        self.more.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.more.setArrowType(QtCore.Qt.ArrowType.RightArrow)
        self.more.setAutoRaise(True)
        self.more.toggled.connect(self._toggle_more)
        layout.addWidget(self.more)

        box = QtWidgets.QWidget(panel)
        form = QtWidgets.QFormLayout(box)
        form.setContentsMargins(0, 0, 0, 0)
        self.edit_mode = QtWidgets.QComboBox(box)
        self.edit_mode.currentIndexChanged.connect(self._conditions_edited)
        form.addRow(translate("Edit mode:"), self.edit_mode)
        self.selection = QtWidgets.QComboBox(box)
        for key in (None,) + SELECTION_KINDS:
            self.selection.addItem(translate(SELECTION_LABELS[key]), key)
        self.selection.currentIndexChanged.connect(self._conditions_edited)
        form.addRow(translate("Selection:"), self.selection)
        self.types = QtWidgets.QLineEdit(box)
        self.types.setPlaceholderText(translate("Any type"))
        self.types.setToolTip(translate("FreeCAD type names, separated by commas; subtypes count as well"))
        self.types.editingFinished.connect(self._conditions_edited)
        form.addRow(translate("Object type:"), self.types)
        count_row = QtWidgets.QHBoxLayout()
        self.min_count = _count_box(box)
        self.max_count = _count_box(box)
        self.min_count.valueChanged.connect(self._conditions_edited)
        self.max_count.valueChanged.connect(self._conditions_edited)
        count_row.addWidget(self.min_count)
        count_row.addWidget(QtWidgets.QLabel("–", box))
        count_row.addWidget(self.max_count)
        form.addRow(translate("Selected:"), count_row)
        self.body = QtWidgets.QComboBox(box)
        for key, label in BODY_LABELS:
            self.body.addItem(translate(label), key)
        self.body.currentIndexChanged.connect(self._conditions_edited)
        form.addRow(translate("Body active:"), self.body)
        box.setVisible(False)
        self.conditions = box
        layout.addWidget(box)
        return panel

    def _toggle_more(self, shown: bool) -> None:
        self.more.setArrowType(QtCore.Qt.ArrowType.DownArrow if shown else QtCore.Qt.ArrowType.RightArrow)
        self.conditions.setVisible(shown)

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
        groups = [("", translate("Everywhere"))]
        names = [n for n in Gui.listWorkbenches() if n not in SKIPPED_WORKBENCHES]
        groups += sorted(((n, _workbench_title(n)) for n in names), key=lambda g: g[1].casefold())
        muted = QtGui.QBrush(palette.current().muted_text)
        for scope, title in groups:
            group = QtWidgets.QTreeWidgetItem([title])
            group.setData(0, ROLE, scope)
            rings = self._rings_of(scope)
            if not rings:
                group.setForeground(0, muted)
            for ring in rings:
                child = QtWidgets.QTreeWidgetItem([_condition_text(ring, with_scope=False)])
                child.setData(0, ROLE, ring)
                group.addChild(child)
            self.tree.addTopLevelItem(group)
            group.setExpanded(bool(rings))
        self.tree.blockSignals(False)

    def _tree_item(self, ring, scope: str):
        for row in range(self.tree.topLevelItemCount()):
            group = self.tree.topLevelItem(row)
            if group.data(0, ROLE) != scope:
                continue
            for n in range(group.childCount()):
                if group.child(n).data(0, ROLE) is ring:
                    return group.child(n)
            return group
        return None

    def _show(self, ring, scope: str) -> None:
        """Selects ring (or the group scope) in the tree and shows it."""
        item = self._tree_item(ring, scope)
        self.tree.blockSignals(True)
        if item is not None:
            if item.parent() is not None:
                item.parent().setExpanded(True)
            self.tree.setCurrentItem(item)
            self.tree.scrollToItem(item)
        self.tree.blockSignals(False)
        self._show_context(ring, scope)

    def _tree_selected(self, item, _previous=None) -> None:
        if item is None:
            self._show_context(None, "")
            return
        data = item.data(0, ROLE)
        if isinstance(data, model.RingContext):
            self._show_context(data, item.parent().data(0, ROLE))
        else:
            self._show_context(None, data)

    def _show_context(self, ring, scope: str) -> None:
        self._context = ring
        self._scope = scope
        self.delete_ring.setEnabled(ring is not None)
        # A group has no conditions: hide them instead of showing the last ring's.
        self.more.setVisible(ring is not None)
        self.conditions.setVisible(ring is not None and self.more.isChecked())
        group = translate("Everywhere") if not scope else _workbench_title(scope)
        if ring is None:
            self.ring_title.setText(group)
            self.ring_subtitle.setText("")
            if self._rings_of(scope):
                self.preview.set_message(translate("Choose a ring on the left."))
            else:
                self.preview.set_message(translate("No ring here yet. Add one with “+ Ring”."))
            self._apply_allowed()
            return
        self._updating = True
        self.edit_mode.clear()
        self.edit_mode.addItem(translate("Not editing"), "")
        self.edit_mode.addItem(translate("Editing a sketch"), SKETCH)
        for edit_type in ring.edit_types:
            if edit_type != SKETCH:
                self.edit_mode.addItem(translate("Editing: %s") % edit_type, edit_type)
        self.edit_mode.setCurrentIndex(max(0, self.edit_mode.findData(ring.edit_types[0] if ring.edit_types else "")))
        self.selection.setCurrentIndex(max(0, self.selection.findData(ring.selection)))
        self.types.setText(", ".join(ring.object_types))
        self.min_count.setValue(-1 if ring.min_count is None else ring.min_count)
        self.max_count.setValue(-1 if ring.max_count is None else ring.max_count)
        self.body.setCurrentIndex(max(0, self.body.findData(ring.active_body)))
        self._updating = False
        self.ring_title.setText(_condition_text(ring, with_scope=False))
        self.ring_subtitle.setText(group)
        self.preview.set_ring(ring.items, _condition_text(ring, with_scope=False))
        self._apply_allowed()

    def _tree_menu(self, pos) -> None:
        item = self.tree.itemAt(pos)
        if item is None or not isinstance(item.data(0, ROLE), model.RingContext):
            return
        menu = QtWidgets.QMenu(self.tree)
        menu.addAction(translate("Delete"), self._delete_ring)
        menu.exec(self.tree.viewport().mapToGlobal(pos))

    # New, changed and deleted rings ------------------------------------------------------

    def _fill_add_menu(self) -> None:
        menu = self.add_ring_menu
        menu.clear()
        scope = self._scope
        group = translate("Everywhere") if not scope else _workbench_title(scope)
        menu.addSection(translate("When should the ring appear? (%s)") % group)
        for key, label in NEW_RING_CHOICES:
            menu.addAction(translate(label), lambda k=key: self._add_ring(selection=k))
        current = menu.addAction(translate("Like the current selection"), self._add_from_selection)
        now = context.situation()
        current.setEnabled(now.selection != "none")
        if now.selection != "none":
            current.setText("%s: %s" % (translate("Like the current selection"),
                                        _condition_text(self._from_situation(now), with_scope=False)))
        menu.addAction(translate("Editing a sketch"), lambda: self._add_ring(edit_types=[SKETCH]))
        if scope:
            menu.addSeparator()
            menu.addAction(translate("All tools of this workbench (from its toolbars)"), self._generate)

    def _from_situation(self, now) -> model.RingContext:
        ring = model.RingContext(id="", title="", selection=now.selection)
        if now.selection == "object":
            ring.object_types = list(dict.fromkeys(o.TypeId for o in now.objects))
        return ring

    def _add_from_selection(self) -> None:
        template = self._from_situation(context.situation())
        self._add_ring(selection=template.selection, object_types=template.object_types)

    def _add_ring(self, **conditions) -> None:
        scope = self._scope
        ring = model.RingContext(id=self._new_id(), title="", workbenches=[scope] if scope else [],
                                 load=[scope] if scope else [], **conditions)
        same = [r for r in self._rings_of(scope) if _conditions(r) == _conditions(ring)]
        if same:
            self._show(same[0], scope)  # that ring exists already
            return
        ring.title = _condition_text(ring, with_scope=False)
        self._insert(ring)
        self._fill_tree()
        self._show(ring, scope)

    def _generate(self) -> None:
        scope = self._scope
        commands.ensure_loaded([scope])
        try:
            toolbars = Gui.getWorkbench(scope).getToolbarItems()
        except Exception:
            toolbars = {}
        ring = model.automatic_context(self._new_id(), scope, translate("Nothing selected"), toolbars)
        if not ring.items:
            QtWidgets.QMessageBox.information(self, translate("Edit ring menus"),
                                              translate("This workbench has no toolbars of its own."))
            return
        same = [r for r in self._rings_of(scope) if _conditions(r) == _conditions(ring)]
        if same and not self._confirm_replace():
            return
        for old in same:
            self._layout.contexts.remove(old)
        self._insert(ring)
        self._fill_tree()
        self._show(ring, scope)

    def _confirm_replace(self) -> bool:
        answer = QtWidgets.QMessageBox.question(
            self, translate("Edit ring menus"),
            translate("This group already has a ring for “Nothing selected”. Replace it?"))
        return answer == QtWidgets.QMessageBox.StandardButton.Yes

    def _insert(self, ring) -> None:
        """Places ring before the rings of its group that are not more specific, else after them.

        Equal ones count too: "Pad selected" must come before "Feature selected"."""
        contexts = self._layout.contexts
        if ring in contexts:
            contexts.remove(ring)
        members = [r for r in self._rings_of(self._scope) if r is not ring]
        weaker = [r for r in members if _specificity(r) <= _specificity(ring)]
        if weaker:
            contexts.insert(contexts.index(weaker[0]), ring)
        elif members:
            contexts.insert(contexts.index(members[-1]) + 1, ring)
        else:
            contexts.append(ring)

    def _conditions_edited(self, *_args) -> None:
        ring = self._context
        if ring is None or self._updating:
            return
        edit_type = self.edit_mode.currentData()
        ring.edit_types = [edit_type] if edit_type else []
        ring.selection = self.selection.currentData()
        ring.object_types = [t.strip() for t in self.types.text().split(",") if t.strip()]
        low, high = self.min_count.value(), self.max_count.value()
        ring.min_count = None if low < 0 else low
        ring.max_count = None if high < 0 else high
        if ring.min_count is not None and ring.max_count is not None and ring.max_count < ring.min_count:
            ring.max_count = ring.min_count
            self._updating = True
            self.max_count.setValue(ring.max_count)
            self._updating = False
        ring.active_body = self.body.currentData()
        ring.title = _condition_text(ring, with_scope=False)
        self._insert(ring)
        self._fill_tree()
        item = self._tree_item(ring, self._scope)
        self.tree.blockSignals(True)
        self.tree.setCurrentItem(item)
        self.tree.blockSignals(False)
        self.ring_title.setText(ring.title)
        self.preview.set_ring(ring.items, ring.title)
        self._apply_allowed()

    def _delete_ring(self) -> None:
        if self._context is None:
            return
        self._layout.contexts.remove(self._context)
        scope = self._scope
        self._fill_tree()
        self._show(None, scope)

    def _new_id(self) -> str:
        ids = {r.id for r in self._layout.contexts}
        n = 1
        while "custom_%d" % n in ids:
            n += 1
        return "custom_%d" % n

    # Center: the ring -------------------------------------------------------------------------

    def _build_center(self) -> QtWidgets.QWidget:
        panel = QtWidgets.QWidget(self)
        layout = QtWidgets.QVBoxLayout(panel)
        layout.setContentsMargins(8, 0, 8, 0)
        head = QtWidgets.QHBoxLayout()
        titles = QtWidgets.QVBoxLayout()
        self.ring_title = QtWidgets.QLabel(panel)
        font = self.ring_title.font()
        font.setPointSizeF(font.pointSizeF() * 1.2)
        font.setBold(True)
        self.ring_title.setFont(font)
        titles.addWidget(self.ring_title)
        self.ring_subtitle = QtWidgets.QLabel(panel)
        _muted(self.ring_subtitle)
        titles.addWidget(self.ring_subtitle)
        head.addLayout(titles, 1)
        layout.addLayout(head)

        self.preview = RingPreview(panel)
        layout.addWidget(self.preview, 1)
        hint = QtWidgets.QLabel(translate(
            "Click a “+” to add a command or a fan with your own commands, or drag commands from the list onto it. "
            "Drag buttons to move them. Delete removes the selected button; right-click a fan to rename it."),
            panel)
        hint.setWordWrap(True)
        _muted(hint)
        layout.addWidget(hint)
        return panel

    # Right: library --------------------------------------------------------------------------

    def _build_right(self) -> QtWidgets.QWidget:
        panel = QtWidgets.QWidget(self)
        panel.setFixedWidth(300)
        layout = QtWidgets.QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(_caption(translate("Commands"), panel))
        self.library = CommandLibrary(panel)
        self.library.activated.connect(self._library_activated)
        layout.addWidget(self.library, 1)
        hint = QtWidgets.QLabel(translate("Only the commands that fit this ring. Drag them onto the ring, or "
                                          "double-click to add to the open fan or the ring."), panel)
        hint.setWordWrap(True)
        _muted(hint)
        layout.addWidget(hint)
        return panel

    def _library_activated(self, command_id: str) -> None:
        if self._context is None or not self.preview.add_command(command_id):
            QtWidgets.QApplication.beep()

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


# Helpers ---------------------------------------------------------------------------------------

def _conditions(ring: model.RingContext) -> tuple:
    return (tuple(ring.edit_types), ring.selection, tuple(sorted(ring.object_types)),
            ring.min_count, ring.max_count, ring.active_body)


def _specificity(ring: model.RingContext) -> int:
    """How narrow the conditions are; narrower rings must be checked first."""
    return (2 * bool(ring.edit_types) + bool(ring.object_types) + (ring.selection is not None)
            + (ring.min_count is not None) + (ring.max_count is not None) + (ring.active_body is not None))


def _caption(text: str, parent) -> QtWidgets.QLabel:
    label = QtWidgets.QLabel(text, parent)
    font = label.font()
    font.setBold(True)
    label.setFont(font)
    return label


def _muted(label: QtWidgets.QLabel) -> None:
    colors = palette.current()
    label.setStyleSheet("color: %s" % colors.muted_text.name())


def _count_box(parent) -> QtWidgets.QSpinBox:
    box = QtWidgets.QSpinBox(parent)
    box.setRange(-1, 99)
    box.setSpecialValueText(translate("any"))
    box.setValue(-1)
    return box


def _condition_text(ring: model.RingContext, with_scope: bool = True) -> str:
    parts = []
    if ring.workbenches and with_scope:
        parts.append(", ".join(_workbench_title(w) for w in ring.workbenches))
    if ring.edit_types == [SKETCH]:
        parts.append(translate("Editing a sketch"))
    elif ring.edit_types:
        parts.append(translate("Editing: %s") % ", ".join(t.rsplit("::", 1)[-1] for t in ring.edit_types))
    labels = {
        "face": translate("Face selected"),
        "edge": translate("Edge selected"),
        "vertex": translate("Vertex selected"),
        "object": translate("Object selected"),
        "none": translate("Nothing selected"),
    }
    types = ", ".join(_type_title(t) for t in ring.object_types)
    if ring.object_types and ring.selection in (None, "object"):
        # "Body selected" instead of "Object selected, Type: Body".
        parts.append(translate("%s selected") % types)
    elif ring.selection in labels:
        parts.append(labels[ring.selection])
        if ring.object_types:
            parts.append(translate("Type: %s") % types)
    elif ring.min_count is not None and ring.min_count > 0:
        parts.append(translate("Something selected"))
    low, high = ring.min_count, ring.max_count
    count = ""
    if low is not None and low == high:
        count = "%d" % low
    elif low is not None and high is not None:
        count = "%d\u2013%d" % (low, high)
    elif low is not None and low > 1:
        count = "%d+" % low
    elif high is not None and high > 1:
        count = "\u2264%d" % high
    elif high is not None:
        count = "1"
    if count and parts:
        parts[-1] += " (%s)" % count
    elif count:
        parts.append(count)
    if ring.active_body is not None:
        parts.append(translate("Body active") if ring.active_body else translate("No active body"))
    return ", ".join(parts) or translate("Always")


def _type_title(type_id: str) -> str:
    if type_id in TYPE_LABELS:
        return translate(TYPE_LABELS[type_id])
    return type_id.rsplit("::", 1)[-1]


def _workbench_title(name: str) -> str:
    handler = Gui.listWorkbenches().get(name)
    return (getattr(handler, "MenuText", "") or name) if handler else name
