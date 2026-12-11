# SPDX-License-Identifier: MIT
"""Dialog for editing the ring menus without touching JSON.

Each context (sketch editing, selected face, ...) has up to eight items:
commands or submenus with commands. The matching rules of the contexts are
defined in the JSON file and are shown here read-only.
"""

import copy

import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from ..components.ringmenu import component as ringmenu_component
from ..components.ringmenu import model
from ..core.i18n import translate
from .command_picker import CommandPicker, command_label

ROLE = QtCore.Qt.ItemDataRole.UserRole


class RingEditor(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(translate("Edit ring menus"))
        self.resize(820, 560)
        self._store = ringmenu_component.store()
        self._layout = copy.deepcopy(model.parse(self._store.load()))

        root = QtWidgets.QHBoxLayout(self)
        self.tree = QtWidgets.QTreeWidget(self)
        self.tree.setHeaderLabels([translate("Element"), translate("Shown when")])
        self.tree.header().setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        self.tree.currentItemChanged.connect(self._update_controls)
        root.addWidget(self.tree, 1)

        side = QtWidgets.QVBoxLayout()
        self.up = self._button(side, "Move up", lambda: self._move(-1))
        self.down = self._button(side, "Move down", lambda: self._move(1))
        side.addSpacing(8)
        self.add_command = self._button(side, "Add command...", self._add_command)
        self.add_submenu = self._button(side, "New submenu...", self._add_submenu)
        self.rename = self._button(side, "Rename submenu...", self._rename_submenu)
        self.remove = self._button(side, "Remove", self._remove)
        side.addSpacing(8)
        self.hint = QtWidgets.QLabel(self)
        self.hint.setWordWrap(True)
        side.addWidget(self.hint)
        side.addStretch(1)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.StandardButton.Ok | QtWidgets.QDialogButtonBox.StandardButton.Cancel, self
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        side.addWidget(buttons)
        root.addLayout(side)
        self._rebuild()

    def _button(self, layout, text, slot) -> QtWidgets.QPushButton:
        button = QtWidgets.QPushButton(translate(text), self)
        button.clicked.connect(slot)
        layout.addWidget(button)
        return button

    # Tree ------------------------------------------------------------------------

    def _rebuild(self, select=None) -> None:
        self.tree.clear()
        for ring in self._layout.contexts:
            ring_item = self._add(None, ring, translate(ring.title), _condition_text(ring))
            for entry in ring.items:
                self._add_entry(ring_item, entry)
        self.tree.expandAll()
        if select is not None:
            iterator = QtWidgets.QTreeWidgetItemIterator(self.tree)
            while iterator.value():
                if iterator.value().data(0, ROLE) is select:
                    self.tree.setCurrentItem(iterator.value())
                    break
                iterator += 1
        self._update_controls()

    def _add_entry(self, parent, entry: model.RingItem) -> None:
        if entry.is_submenu:
            item = self._add(parent, entry, translate(entry.title) + "  ›")
            for child in entry.items:
                self._add_entry(item, child)
        else:
            self._add(parent, entry, command_label(entry.command))

    def _add(self, parent, obj, text, condition="") -> QtWidgets.QTreeWidgetItem:
        item = QtWidgets.QTreeWidgetItem([text, condition])
        item.setData(0, ROLE, obj)
        if parent is None:
            self.tree.addTopLevelItem(item)
        else:
            parent.addChild(item)
        return item

    def _current(self):
        item = self.tree.currentItem()
        return item.data(0, ROLE) if item else None

    def _parent(self):
        item = self.tree.currentItem()
        parent = item.parent() if item else None
        return parent.data(0, ROLE) if parent else None

    def _container(self):
        """The context or submenu new commands are added to."""
        obj = self._current()
        if isinstance(obj, model.RingContext) or (isinstance(obj, model.RingItem) and obj.is_submenu):
            return obj
        return self._parent()

    # Controls ---------------------------------------------------------------------

    def _update_controls(self, *_args) -> None:
        obj = self._current()
        container = self._container()
        full = container is not None and len(container.items) >= model.MAX_ITEMS
        is_entry = isinstance(obj, model.RingItem)
        self.up.setEnabled(obj is not None)
        self.down.setEnabled(obj is not None)
        self.add_command.setEnabled(container is not None and not full)
        self.add_submenu.setEnabled(isinstance(container, model.RingContext) and not full)
        self.rename.setEnabled(is_entry and obj.is_submenu)
        self.remove.setEnabled(is_entry)
        self.hint.setText(translate("A ring holds at most 8 items.") if full else "")

    def _siblings(self):
        obj = self._current()
        if isinstance(obj, model.RingContext):
            return self._layout.contexts
        parent = self._parent()
        return parent.items if parent is not None else None

    def _move(self, delta: int) -> None:
        obj, siblings = self._current(), self._siblings()
        if siblings is None:
            return
        index = siblings.index(obj)
        target = index + delta
        if 0 <= target < len(siblings):
            siblings[index], siblings[target] = siblings[target], siblings[index]
            self._rebuild(select=obj)

    def _add_command(self) -> None:
        container = self._container()
        if container is None:
            return
        picker = CommandPicker(self)
        if picker.exec() and picker.selected():
            entry = model.RingItem(command=picker.selected())
            container.items.append(entry)
            self._rebuild(select=entry)

    def _add_submenu(self) -> None:
        container = self._container()
        title, ok = QtWidgets.QInputDialog.getText(self, translate("New submenu"), translate("Name:"))
        if isinstance(container, model.RingContext) and ok and title.strip():
            entry = model.RingItem(title=title.strip())
            container.items.append(entry)
            self._rebuild(select=entry)

    def _rename_submenu(self) -> None:
        entry = self._current()
        if not (isinstance(entry, model.RingItem) and entry.is_submenu):
            return
        title, ok = QtWidgets.QInputDialog.getText(
            self, translate("Rename submenu"), translate("Name:"), text=translate(entry.title)
        )
        if ok and title.strip():
            entry.title = title.strip()
            self._rebuild(select=entry)

    def _remove(self) -> None:
        entry, parent = self._current(), self._parent()
        if isinstance(entry, model.RingItem) and parent is not None:
            parent.items.remove(entry)
            self._rebuild(select=parent)

    def _save(self) -> None:
        for ring in self._layout.contexts:
            ring.items = [i for i in ring.items if not (i.is_submenu and not i.items)]
        try:
            self._store.save(model.to_dict(self._layout))
        except (OSError, ValueError) as exc:
            QtWidgets.QMessageBox.warning(self, translate("Saving failed"), str(exc))
            return
        self.accept()


def _condition_text(ring: model.RingContext) -> str:
    parts = []
    if ring.workbenches:
        parts.append(", ".join(_workbench_title(w) for w in ring.workbenches))
    if ring.edit_types:
        parts.append(translate("Editing: %s") % ", ".join(ring.edit_types))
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
