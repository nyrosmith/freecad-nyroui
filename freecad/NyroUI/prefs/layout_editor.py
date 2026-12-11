# SPDX-License-Identifier: MIT
"""Dialog for editing the ribbon layout without touching JSON.

Tabs contain groups, groups contain commands. Supported here: order of tabs,
groups and commands; hiding tabs and groups; button size per tab, group and
command; pinned commands; custom groups with any commands.
"""

import copy

from PySide import QtCore, QtWidgets

from ..components.ribbon import component as ribbon_component
from ..components.ribbon import model
from ..core.i18n import QT_TRANSLATE_NOOP, translate
from .command_picker import CommandPicker, command_label
from .ribbon_preview import RibbonPreview

ROLE = QtCore.Qt.ItemDataRole.UserRole
SIZE_CHOICES = (
    ("", QT_TRANSLATE_NOOP("NyroUI", "Inherit")),
    ("large", QT_TRANSLATE_NOOP("NyroUI", "Large")),
    ("medium", QT_TRANSLATE_NOOP("NyroUI", "Medium")),
    ("small", QT_TRANSLATE_NOOP("NyroUI", "Small")),
)


class LayoutEditor(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(translate("Edit ribbon layout"))
        self.resize(1200, 720)
        self._store = ribbon_component.store()
        self._layout = copy.deepcopy(model.parse(self._store.load()))

        outer = QtWidgets.QVBoxLayout(self)
        hint = QtWidgets.QLabel(translate("Preview of the selected tab. Click a group or command to edit it, drag it to move it."), self)
        hint.setEnabled(False)
        outer.addWidget(hint)
        self.preview = RibbonPreview(self)
        self.preview.picked.connect(self._on_preview_picked)
        self.preview.command_moved.connect(self._on_command_moved)
        self.preview.group_moved.connect(self._on_group_moved)
        outer.addWidget(self.preview)
        self._preview_tab = None
        root = QtWidgets.QHBoxLayout()
        outer.addLayout(root, 1)
        self.tree = QtWidgets.QTreeWidget(self)
        self.tree.setHeaderLabels([translate("Element"), translate("Size"), translate("State")])
        self.tree.header().setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        self.tree.currentItemChanged.connect(self._update_controls)
        root.addWidget(self.tree, 1)

        side = QtWidgets.QVBoxLayout()
        self.up = self._button(side, "Move up", lambda: self._move(-1))
        self.down = self._button(side, "Move down", lambda: self._move(1))
        side.addSpacing(8)
        side.addWidget(QtWidgets.QLabel(translate("Button size:"), self))
        self.size = QtWidgets.QComboBox(self)
        for key, label in SIZE_CHOICES:
            self.size.addItem(translate(label), key)
        self.size.activated.connect(self._set_size)
        side.addWidget(self.size)
        self.flag = QtWidgets.QCheckBox(self)
        self.flag.clicked.connect(self._set_flag)
        side.addWidget(self.flag)
        side.addSpacing(8)
        self.add_group = self._button(side, "New group...", self._new_group)
        self.rename = self._button(side, "Rename group...", self._rename_group)
        self.delete_group = self._button(side, "Delete group", self._delete_group)
        side.addSpacing(8)
        self.add_command = self._button(side, "Add command...", self._add_command)
        self.remove_command = self._button(side, "Remove command", self._remove_command)
        side.addStretch(1)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.StandardButton.Ok | QtWidgets.QDialogButtonBox.StandardButton.Cancel, self
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        side.addWidget(buttons)
        root.addLayout(side)
        focus = self._focus_object(ribbon_component.customize_focus())
        self._rebuild(focus or next(iter(self._layout.tabs), None))

    def _button(self, layout, text, slot) -> QtWidgets.QPushButton:
        button = QtWidgets.QPushButton(translate(text), self)
        button.clicked.connect(slot)
        layout.addWidget(button)
        return button

    # Tree -------------------------------------------------------------------------

    def _rebuild(self, select=None) -> None:
        self.tree.clear()
        for tab in self._layout.tabs + self._layout.context_tabs:
            title = translate(tab.title)
            if tab in self._layout.context_tabs:
                title = "%s  [%s]" % (title, translate("context tab"))
            tab_item = self._add(None, tab, title)
            for group in tab.groups:
                group_item = self._add(tab_item, group, translate(group.title))
                for entry in group.items:
                    self._add(group_item, entry, command_label(entry.command))
        self.tree.expandToDepth(0)
        self._preview_tab = None  # layout changed: rebuild the preview
        if select is not None:
            self._select(select)
        self._update_controls()

    def _add(self, parent, obj, text) -> QtWidgets.QTreeWidgetItem:
        item = QtWidgets.QTreeWidgetItem([text, self._size_text(obj), self._state_text(obj)])
        item.setData(0, ROLE, obj)
        if parent is None:
            self.tree.addTopLevelItem(item)
        else:
            parent.addChild(item)
        return item

    def _size_text(self, obj) -> str:
        return translate(dict(SIZE_CHOICES)[obj.size or ""])

    def _state_text(self, obj) -> str:
        if isinstance(obj, model.Item):
            return translate("pinned") if obj.pinned else translate("in menu")
        return translate("hidden") if obj.hidden else ""

    def _select(self, obj) -> None:
        iterator = QtWidgets.QTreeWidgetItemIterator(self.tree)
        while iterator.value():
            item = iterator.value()
            if item.data(0, ROLE) is obj:
                parent = item.parent()
                while parent is not None:
                    parent.setExpanded(True)
                    parent = parent.parent()
                item.setExpanded(True)
                self.tree.setCurrentItem(item)
                self.tree.scrollToItem(item, QtWidgets.QAbstractItemView.ScrollHint.PositionAtCenter)
                return
            iterator += 1

    def _focus_object(self, focus):
        """Layout object for a (tab, group, command) from the ribbon's context
        menu: the command if found, else its group, else its tab."""
        if not focus:
            return None
        tab_id, group_id, command_id = focus
        tab = next((t for t in self._layout.tabs + self._layout.context_tabs if t.id == tab_id), None)
        group = next((g for g in tab.groups if g.id == group_id), None) if tab else None
        item = next((i for i in group.items if i.command == command_id), None) if group else None
        return item or group or tab

    def _current(self):
        item = self.tree.currentItem()
        return item.data(0, ROLE) if item else None

    def _parent_obj(self):
        item = self.tree.currentItem()
        parent = item.parent() if item else None
        return parent.data(0, ROLE) if parent else None

    def _siblings(self):
        obj = self._current()
        parent = self._parent_obj()
        if isinstance(obj, model.Tab):
            return self._layout.context_tabs if obj in self._layout.context_tabs else self._layout.tabs
        if isinstance(obj, model.Group):
            return parent.groups
        if isinstance(obj, model.Item):
            return parent.items
        return None

    def _current_tab(self):
        item = self.tree.currentItem()
        while item is not None and not isinstance(item.data(0, ROLE), model.Tab):
            item = item.parent()
        return item.data(0, ROLE) if item else None

    def _current_group(self):
        obj = self._current()
        if isinstance(obj, model.Group):
            return obj
        if isinstance(obj, model.Item):
            return self._parent_obj()
        return None

    # Controls -------------------------------------------------------------------------

    def _sync_preview(self) -> None:
        tab = self._current_tab()
        if tab is not self._preview_tab:
            self._preview_tab = tab
            self.preview.show_tab(tab)
        group = self._current_group()
        obj = self._current()
        command = obj.command if isinstance(obj, model.Item) else ""
        self.preview.select(group.id if group is not None else "", command)

    def _on_preview_picked(self, group_id: str, command_id: str) -> None:
        tab = self._preview_tab
        group = next((g for g in tab.groups if g.id == group_id), None) if tab else None
        item = next((i for i in group.items if i.command == command_id), None) if group and command_id else None
        if item or group:
            self._select(item or group)

    def _preview_group(self, group_id: str):
        tab = self._preview_tab
        return next((g for g in tab.groups if g.id == group_id), None) if tab else None

    def _on_command_moved(self, from_id: str, command: str, to_id: str, anchor: str, after: bool) -> None:
        source, target = self._preview_group(from_id), self._preview_group(to_id)
        entry = next((i for i in source.items if i.command == command), None) if source else None
        if entry is None or target is None:
            return
        source.items.remove(entry)
        anchor_item = next((i for i in target.items if i.command == anchor), None)
        if anchor_item is None:
            target.items.append(entry)
        else:
            target.items.insert(target.items.index(anchor_item) + (1 if after else 0), entry)
        self._rebuild(select=entry)

    def _on_group_moved(self, group_id: str, before_id: str) -> None:
        tab = self._preview_tab
        group = self._preview_group(group_id)
        if tab is None or group is None:
            return
        tab.groups.remove(group)
        before = self._preview_group(before_id)
        tab.groups.insert(tab.groups.index(before) if before is not None else len(tab.groups), group)
        self._rebuild(select=group)

    def done(self, result) -> None:  # noqa: N802 - Qt API
        self.preview.dispose()
        super().done(result)

    def _update_controls(self, *_args) -> None:
        self._sync_preview()
        obj = self._current()
        has = obj is not None
        for widget in (self.up, self.down, self.size, self.flag):
            widget.setEnabled(has)
        group = self._current_group()
        self.add_group.setEnabled(self._current_tab() is not None)
        self.rename.setEnabled(isinstance(obj, model.Group))
        self.delete_group.setEnabled(isinstance(obj, model.Group) and obj.custom)
        self.add_command.setEnabled(group is not None)
        self.remove_command.setEnabled(isinstance(obj, model.Item))
        if not has:
            self.flag.setText(translate("Hidden"))
            return
        self.size.setCurrentIndex(max(0, self.size.findData(obj.size or "")))
        if isinstance(obj, model.Item):
            self.flag.setText(translate("Always visible (pinned)"))
            self.flag.setChecked(obj.pinned)
        else:
            self.flag.setText(translate("Hidden"))
            self.flag.setChecked(obj.hidden)

    def _move(self, delta: int) -> None:
        obj, siblings = self._current(), self._siblings()
        if siblings is None:
            return
        index = siblings.index(obj)
        target = index + delta
        if 0 <= target < len(siblings):
            siblings[index], siblings[target] = siblings[target], siblings[index]
            self._rebuild(select=obj)

    def _set_size(self) -> None:
        obj = self._current()
        if obj is not None:
            obj.size = self.size.currentData() or None
            self._rebuild(select=obj)

    def _set_flag(self, checked: bool) -> None:
        obj = self._current()
        if isinstance(obj, model.Item):
            obj.pinned = checked
        elif obj is not None:
            obj.hidden = checked
        self._rebuild(select=obj)

    def _new_group(self) -> None:
        tab = self._current_tab()
        title, ok = QtWidgets.QInputDialog.getText(self, translate("New group"), translate("Group name:"))
        if tab is None or not ok or not title.strip():
            return
        existing = {g.id for g in tab.groups}
        gid, n = "custom", 1
        while gid in existing:
            n += 1
            gid = "custom%d" % n
        group = model.Group(id=gid, title=title.strip(), custom=True)
        tab.groups.append(group)
        self._rebuild(select=group)

    def _rename_group(self) -> None:
        group = self._current()
        if not isinstance(group, model.Group):
            return
        title, ok = QtWidgets.QInputDialog.getText(
            self, translate("Rename group"), translate("Group name:"), text=translate(group.title)
        )
        if ok and title.strip():
            group.title = title.strip()
            self._rebuild(select=group)

    def _delete_group(self) -> None:
        group = self._current()
        tab = self._current_tab()
        if isinstance(group, model.Group) and group.custom and tab is not None:
            tab.groups.remove(group)
            self._rebuild(select=tab)

    def _add_command(self) -> None:
        group = self._current_group()
        if group is None:
            return
        picker = CommandPicker(self)
        if picker.exec() and picker.selected():
            entry = model.Item(command=picker.selected())
            group.items.append(entry)
            self._rebuild(select=entry)

    def _remove_command(self) -> None:
        entry = self._current()
        group = self._parent_obj()
        if isinstance(entry, model.Item) and group is not None:
            group.items.remove(entry)
            self._rebuild(select=group)

    def _save(self) -> None:
        try:
            self._store.save(model.to_dict(self._layout))
        except (OSError, ValueError) as exc:
            QtWidgets.QMessageBox.warning(self, translate("Saving failed"), str(exc))
            return
        self.accept()
