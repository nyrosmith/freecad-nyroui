# SPDX-License-Identifier: MIT
"""Visual editor for the ring menus.

Left: a workbench picker ("All workbenches" or one of the installed ones), the
situations of that scope in priority order (drag to sort) and the conditions
of the selected situation. Center: the ring of that situation as an editable
preview (see ring_preview) and the properties of the selected button. Right:
the command library; drag commands onto the ring or double-click them.

Everything is edited on a copy of the layout; OK saves it.
"""

import copy

import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from ..components.ringmenu import component as ringmenu_component
from ..components.ringmenu import model
from ..core import commands, icons, palette
from ..core.context import SELECTION_KINDS
from ..core.i18n import QT_TRANSLATE_NOOP, translate
from .command_library import CommandLibrary, command_text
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
        self._context = None
        self._updating = False
        self._load_commands()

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
        self._fill_workbenches()
        self._show_scope()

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

    # Left: scope, situations, conditions ------------------------------------------------

    def _build_left(self) -> QtWidgets.QWidget:
        panel = QtWidgets.QWidget(self)
        panel.setFixedWidth(300)
        layout = QtWidgets.QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        self.workbench = QtWidgets.QComboBox(panel)
        self.workbench.currentIndexChanged.connect(self._show_scope)
        layout.addWidget(self.workbench)

        head = QtWidgets.QHBoxLayout()
        head.addWidget(_caption(translate("Situations"), panel), 1)
        self.add_situation = _tool_button("+", translate("New situation above the selected one"), panel)
        self.add_situation.clicked.connect(self._new_situation)
        self.copy_situation = _tool_button("⧉", translate("Duplicate"), panel)
        self.copy_situation.clicked.connect(self._duplicate_situation)
        self.remove_situation = _tool_button("−", translate("Delete"), panel)
        self.remove_situation.clicked.connect(self._delete_situation)
        for button in (self.add_situation, self.copy_situation, self.remove_situation):
            head.addWidget(button)
        layout.addLayout(head)

        self.situations = QtWidgets.QListWidget(panel)
        self.situations.setDragDropMode(QtWidgets.QAbstractItemView.DragDropMode.InternalMove)
        self.situations.setDefaultDropAction(QtCore.Qt.DropAction.MoveAction)
        self.situations.setWordWrap(True)
        self.situations.currentItemChanged.connect(self._show_context)
        self.situations.model().rowsMoved.connect(self._situations_moved)
        layout.addWidget(self.situations, 1)
        self.order_hint = QtWidgets.QLabel(translate("The first matching situation wins. Drag to sort."), panel)
        self.order_hint.setWordWrap(True)
        _muted(self.order_hint)
        layout.addWidget(self.order_hint)
        self.also = QtWidgets.QLabel(panel)
        self.also.setWordWrap(True)
        _muted(self.also)
        layout.addWidget(self.also)
        self.generate = QtWidgets.QPushButton(translate("Create ring from toolbars"), panel)
        self.generate.setToolTip(translate("A ring with the tools of this workbench, as a start for your own"))
        self.generate.clicked.connect(self._generate)
        layout.addWidget(self.generate)

        box = QtWidgets.QGroupBox(translate("When to show"), panel)
        form = QtWidgets.QFormLayout(box)
        self.name = QtWidgets.QLineEdit(box)
        self.name.textEdited.connect(self._name_edited)
        form.addRow(translate("Name:"), self.name)
        self.edit_mode = QtWidgets.QComboBox(box)
        self.edit_mode.currentIndexChanged.connect(self._conditions_edited)
        form.addRow(translate("Edit mode:"), self.edit_mode)
        self.selection = QtWidgets.QComboBox(box)
        for key in (None,) + SELECTION_KINDS:
            self.selection.addItem(translate(SELECTION_LABELS[key]), key)
        self.selection.currentIndexChanged.connect(self._conditions_edited)
        form.addRow(translate("Selection:"), self.selection)
        types_row = QtWidgets.QHBoxLayout()
        self.types = QtWidgets.QLineEdit(box)
        self.types.setPlaceholderText(translate("Any type"))
        self.types.setToolTip(translate("FreeCAD type names, separated by commas; subtypes count as well"))
        self.types.editingFinished.connect(self._conditions_edited)
        types_row.addWidget(self.types, 1)
        from_selection = _tool_button("⤓", translate("Take the types of the current selection"), box)
        from_selection.clicked.connect(self._types_from_selection)
        types_row.addWidget(from_selection)
        form.addRow(translate("Object type:"), types_row)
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
        self.conditions = box
        layout.addWidget(box)
        return panel

    def _fill_workbenches(self) -> None:
        self.workbench.blockSignals(True)
        current = self.workbench.currentData()
        self.workbench.clear()
        self.workbench.addItem(translate("All workbenches"), "")
        handlers = Gui.listWorkbenches()
        names = sorted((n for n in handlers if n not in SKIPPED_WORKBENCHES),
                       key=lambda n: _workbench_title(n).casefold())
        for name in names:
            own = any(name in ring.workbenches for ring in self._layout.contexts)
            self.workbench.addItem(("● " if own else "    ") + _workbench_title(name), name)
        index = self.workbench.findData(current) if current is not None else 0
        self.workbench.setCurrentIndex(max(0, index))
        self.workbench.blockSignals(False)

    def _scope(self) -> str:
        return self.workbench.currentData() or ""

    def _members(self) -> list:
        scope = self._scope()
        if scope:
            members = [r for r in self._layout.contexts if scope in r.workbenches]
        else:
            members = [r for r in self._layout.contexts if not r.workbenches]
        # Edit-mode situations always come first (see the matching tiers in model.py).
        return sorted(members, key=lambda r: 0 if r.edit_types else 1)

    def _show_scope(self, *_args) -> None:
        scope = self._scope()
        members = self._members()
        self.situations.blockSignals(True)
        self.situations.clear()
        for ring in members:
            item = QtWidgets.QListWidgetItem()
            item.setData(ROLE, ring)
            self._label_situation(item)
            self.situations.addItem(item)
        self.situations.blockSignals(False)
        if scope:
            fallback = [translate(r.title) for r in self._layout.contexts if not r.workbenches]
            self.also.setText(translate("Also applies, after these: the situations of “All workbenches” (%s).")
                              % ", ".join(dict.fromkeys(fallback)))
        self.also.setVisible(bool(scope))
        self.generate.setVisible(bool(scope) and not members)
        select = self._context if self._context in members else (members[0] if members else None)
        self._select_context(select)

    def _label_situation(self, item: QtWidgets.QListWidgetItem) -> None:
        ring = item.data(ROLE)
        item.setText("%s\n%s" % (translate(ring.title), _condition_text(ring, with_scope=False)))

    def _select_context(self, ring) -> None:
        for row in range(self.situations.count()):
            if self.situations.item(row).data(ROLE) is ring:
                self.situations.setCurrentRow(row)
                return
        self._show_context(None)

    def _show_context(self, item, _previous=None) -> None:
        ring = item.data(ROLE) if item is not None else None
        self._context = ring
        self.copy_situation.setEnabled(ring is not None)
        self.remove_situation.setEnabled(ring is not None)
        self.conditions.setEnabled(ring is not None)
        if ring is None:
            self.preview.set_ring([], "")
            self.ring_title.setText(translate("No situation selected"))
            self.ring_subtitle.setText("")
            return
        self._updating = True
        self.name.setText(translate(ring.title))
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
        self._update_ring_header()
        self.preview.set_ring(ring.items, translate(ring.title))

    def _name_edited(self, text: str) -> None:
        if self._context is None or not text.strip():
            return
        self._context.title = text.strip()
        self._refresh_situation()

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
            self.max_count.setValue(ring.max_count)
        ring.active_body = self.body.currentData()
        self._refresh_situation()

    def _types_from_selection(self) -> None:
        try:
            selection = Gui.Selection.getSelectionEx("", 1)
        except Exception:
            selection = []
        types = list(dict.fromkeys(entry.Object.TypeId for entry in selection))
        if not types:
            QtWidgets.QMessageBox.information(
                self, translate("Object type"),
                translate("Nothing is selected. Select an object in FreeCAD before opening the editor."))
            return
        self.types.setText(", ".join(types))
        self._conditions_edited()

    def _refresh_situation(self) -> None:
        item = self.situations.currentItem()
        if item is not None:
            self._label_situation(item)
        self._update_ring_header()

    def _update_ring_header(self) -> None:
        ring = self._context
        self.ring_title.setText(translate(ring.title))
        self.ring_subtitle.setText(_condition_text(ring))

    def _situations_moved(self, *_args) -> None:
        ordered = [self.situations.item(row).data(ROLE) for row in range(self.situations.count())]
        slots = sorted(self._layout.contexts.index(r) for r in ordered)
        for slot, ring in zip(slots, ordered):
            self._layout.contexts[slot] = ring
        # Edit-mode situations stay on top whatever was dragged.
        self._show_scope()

    def _new_situation(self) -> None:
        scope = self._scope()
        ring = model.RingContext(id=self._new_id(), title=translate("New situation"),
                                 workbenches=[scope] if scope else [], selection="none")
        if scope:
            ring.load = [scope]
        self._insert_context(ring, before=self._context)

    def _duplicate_situation(self) -> None:
        if self._context is None:
            return
        ring = copy.deepcopy(self._context)
        ring.id = self._new_id()
        ring.title = translate("%s (copy)") % translate(self._context.title)
        index = self._layout.contexts.index(self._context) + 1
        self._layout.contexts.insert(index, ring)
        self._context = ring
        self._fill_workbenches()
        self._show_scope()

    def _insert_context(self, ring, before=None) -> None:
        contexts = self._layout.contexts
        if before is not None and before in contexts:
            contexts.insert(contexts.index(before), ring)
        else:
            members = self._members()
            contexts.insert(contexts.index(members[-1]) + 1 if members else len(contexts), ring)
        self._context = ring
        self._fill_workbenches()
        self._show_scope()
        self.name.setFocus()
        self.name.selectAll()

    def _delete_situation(self) -> None:
        if self._context is None:
            return
        self._layout.contexts.remove(self._context)
        self._context = None
        self._fill_workbenches()
        self._show_scope()

    def _generate(self) -> None:
        scope = self._scope()
        if not scope:
            return
        commands.ensure_loaded([scope])
        try:
            toolbars = Gui.getWorkbench(scope).getToolbarItems()
        except Exception:
            toolbars = {}
        ring = model.automatic_context(self._new_id(), scope, translate("General"), toolbars)
        if not ring.items:
            QtWidgets.QMessageBox.information(self, translate("Create ring from toolbars"),
                                              translate("This workbench has no toolbars of its own."))
            return
        self._insert_context(ring)

    def _new_id(self) -> str:
        ids = {r.id for r in self._layout.contexts}
        n = 1
        while "custom_%d" % n in ids:
            n += 1
        return "custom_%d" % n

    # Center: ring preview and properties -----------------------------------------------------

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
        self.add_node = QtWidgets.QPushButton(translate("+ Custom node"), panel)
        self.add_node.setToolTip(translate("A button with a name and icon of your choice that opens a fan "
                                           "with your favourite commands"))
        self.add_node.clicked.connect(self._new_node)
        head.addWidget(self.add_node, 0, QtCore.Qt.AlignmentFlag.AlignTop)
        layout.addLayout(head)

        self.preview = RingPreview(panel)
        self.preview.selection_changed.connect(self._show_node)
        self.preview.changed.connect(self._ring_changed)
        layout.addWidget(self.preview, 1)

        self.properties = QtWidgets.QGroupBox(panel)
        props = QtWidgets.QGridLayout(self.properties)
        self.node_kind = _caption("", self.properties)
        props.addWidget(self.node_kind, 0, 0, 1, 3)
        self.node_hint = QtWidgets.QLabel(self.properties)
        self.node_hint.setWordWrap(True)
        _muted(self.node_hint)
        props.addWidget(self.node_hint, 1, 0, 1, 3)
        self.node_name = QtWidgets.QLineEdit(self.properties)
        self.node_name.setPlaceholderText(translate("Name"))
        self.node_name.textEdited.connect(self._node_renamed)
        props.addWidget(self.node_name, 2, 0)
        self.icon_row = QtWidgets.QWidget(self.properties)
        icon_layout = QtWidgets.QHBoxLayout(self.icon_row)
        icon_layout.setContentsMargins(0, 0, 0, 0)
        icon_layout.setSpacing(4)
        self.icon_group = QtWidgets.QButtonGroup(self)
        self.icon_group.setExclusive(True)
        colors = palette.current()
        auto = _icon_button(translate("Auto"), translate("Icon of the first command"), self.icon_row)
        auto.setProperty("icon_value", "")
        self.icon_group.addButton(auto)
        icon_layout.addWidget(auto)
        for name in icons.NODE_ICONS:
            button = _icon_button("", name, self.icon_row)
            button.setIcon(icons.node_icon(name, colors.text))
            button.setProperty("icon_value", name)
            self.icon_group.addButton(button)
            icon_layout.addWidget(button)
        self.svg_button = _icon_button(translate("SVG…"), translate("Choose an SVG file"), self.icon_row)
        self.svg_button.setProperty("icon_value", None)
        self.icon_group.addButton(self.svg_button)
        icon_layout.addWidget(self.svg_button)
        self.icon_group.buttonClicked.connect(self._icon_chosen)
        props.addWidget(self.icon_row, 2, 1)
        self.node_remove = QtWidgets.QPushButton(translate("Remove"), self.properties)
        self.node_remove.clicked.connect(self._remove_node)
        props.addWidget(self.node_remove, 2, 2, QtCore.Qt.AlignmentFlag.AlignRight)
        props.setColumnStretch(0, 1)
        # Hidden rows keep their room: otherwise the panel changes height with the
        # selection and the ring above it jumps.
        for widget in (self.node_name, self.icon_row, self.node_remove):
            policy = widget.sizePolicy()
            policy.setRetainSizeWhenHidden(True)
            widget.setSizePolicy(policy)
        self.node_hint.setMinimumHeight(2 * self.node_hint.fontMetrics().lineSpacing())
        layout.addWidget(self.properties)
        self._show_node()
        return panel

    def _new_node(self) -> None:
        if self._context is None:
            return
        if self.preview.is_full():
            QtWidgets.QMessageBox.information(self, translate("Custom node"),
                                              translate("A ring holds at most 8 items."))
            return
        self.preview.add_node(translate("Favorites"), "star")
        self.node_name.setFocus()
        self.node_name.selectAll()

    def _show_node(self) -> None:
        self._update_add_node()
        node = self.preview.selected()
        is_item = isinstance(node, model.RingItem)
        submenu = is_item and node.is_submenu
        self.node_name.setVisible(submenu)
        self.icon_row.setVisible(submenu)
        self.node_remove.setVisible(is_item)
        if node is None:
            self.node_kind.setText(translate("Ring"))
            self.node_hint.setText(translate("Click a button to edit it. Drag commands from the list onto a "
                                             "“+” or onto a button: on a command both become a fan."))
        elif not is_item:
            self.node_kind.setText(translate("Free place"))
            self.node_hint.setText(translate("Drag a command here, or double-click one in the list."))
        elif submenu:
            self.node_kind.setText(translate("Fan"))
            self.node_hint.setText(translate("%d commands. Drag commands onto its “+”; drag buttons to sort them.")
                                   % len(node.items))
            self.node_name.setText(translate(node.title))
            self._check_icon(node.icon)
        else:
            self.node_kind.setText(translate("Command"))
            self.node_hint.setText("%s  (%s)" % (command_text(node.command), node.command))

    def _check_icon(self, value: str) -> None:
        for button in self.icon_group.buttons():
            data = button.property("icon_value")
            button.setChecked(data == value if data is not None else bool(value) and value not in icons.NODE_ICONS)

    def _node_renamed(self, text: str) -> None:
        node = self.preview.selected()
        if isinstance(node, model.RingItem) and node.is_submenu and text.strip():
            node.title = text.strip()
            self.preview.refresh()

    def _icon_chosen(self, button) -> None:
        node = self.preview.selected()
        if not (isinstance(node, model.RingItem) and node.is_submenu):
            return
        value = button.property("icon_value")
        if value is None:
            path, _filter = QtWidgets.QFileDialog.getOpenFileName(
                self, translate("Choose an SVG file"), "", translate("SVG images (*.svg)"))
            if not path:
                self._check_icon(node.icon)
                return
            value = path
        node.icon = value
        self.preview.refresh()

    def _remove_node(self) -> None:
        node = self.preview.selected()
        if isinstance(node, model.RingItem):
            self.preview.remove(node)

    def _ring_changed(self) -> None:
        self._show_node()

    def _update_add_node(self) -> None:
        full = self.preview.is_full()
        self.add_node.setEnabled(self._context is not None and not full)
        self.add_node.setToolTip(translate("A ring holds at most 8 items.") if full else translate(
            "A button with a name and icon of your choice that opens a fan with your favourite commands"))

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
        hint = QtWidgets.QLabel(translate("Drag onto the ring, or double-click to add to the open fan or the ring."),
                                panel)
        hint.setWordWrap(True)
        _muted(hint)
        layout.addWidget(hint)
        return panel

    def _library_activated(self, command_id: str) -> None:
        if self._context is not None and not self.preview.add_command(command_id):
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

def _caption(text: str, parent) -> QtWidgets.QLabel:
    label = QtWidgets.QLabel(text, parent)
    font = label.font()
    font.setBold(True)
    label.setFont(font)
    return label


def _muted(label: QtWidgets.QLabel) -> None:
    colors = palette.current()
    label.setStyleSheet("color: %s" % colors.muted_text.name())


def _tool_button(text: str, tooltip: str, parent) -> QtWidgets.QToolButton:
    button = QtWidgets.QToolButton(parent)
    button.setText(text)
    button.setToolTip(tooltip)
    button.setAutoRaise(True)
    return button


def _icon_button(text: str, tooltip: str, parent) -> QtWidgets.QToolButton:
    button = QtWidgets.QToolButton(parent)
    button.setText(text)
    button.setToolTip(tooltip)
    button.setCheckable(True)
    button.setIconSize(QtCore.QSize(20, 20))
    button.setMinimumSize(32, 32)
    return button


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
    if ring.edit_types:
        parts.append(translate("Editing: %s") % ", ".join(t.rsplit("::", 1)[-1] for t in ring.edit_types))
    labels = {
        "face": translate("Face selected"),
        "edge": translate("Edge selected"),
        "vertex": translate("Vertex selected"),
        "object": translate("Object selected"),
        "none": translate("Nothing selected"),
    }
    # "Type: Body" already says that an object is selected.
    if ring.selection in labels and not (ring.object_types and ring.selection == "object"):
        parts.append(labels[ring.selection])
    if ring.object_types:
        parts.append(translate("Type: %s") % ", ".join(t.rsplit("::", 1)[-1] for t in ring.object_types))
    low, high = ring.min_count, ring.max_count
    if low is not None and low == high:
        parts.append(translate("Exactly %d selected") % low)
    elif low is not None and high is not None:
        parts.append(translate("%d to %d selected") % (low, high))
    elif low is not None:
        parts.append(translate("At least %d selected") % low)
    elif high is not None:
        parts.append(translate("At most %d selected") % high)
    if ring.active_body is not None:
        parts.append(translate("Body active") if ring.active_body else translate("No active body"))
    return ", ".join(parts) or translate("Otherwise")


def _workbench_title(name: str) -> str:
    handler = Gui.listWorkbenches().get(name)
    return (getattr(handler, "MenuText", "") or name) if handler else name
