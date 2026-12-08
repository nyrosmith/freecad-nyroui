# SPDX-License-Identifier: MIT
"""Dialog for choosing a FreeCAD command, shared by all layout editors."""

import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from ..core import commands
from ..core.i18n import translate

ROLE = QtCore.Qt.ItemDataRole.UserRole


def command_label(command_id: str) -> str:
    text = commands.clean_text(commands.info(command_id).get("menuText", ""))
    return "%s  (%s)" % (text, command_id) if text else command_id


class CommandPicker(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(translate("Add command"))
        self.resize(460, 520)
        layout = QtWidgets.QVBoxLayout(self)
        self.filter = QtWidgets.QLineEdit(self)
        self.filter.setPlaceholderText(translate("Search"))
        self.filter.textChanged.connect(self._apply_filter)
        layout.addWidget(self.filter)
        self.list = QtWidgets.QListWidget(self)
        self.list.itemDoubleClicked.connect(self.accept)
        layout.addWidget(self.list)
        load = QtWidgets.QPushButton(translate("Load commands of all workbenches"), self)
        load.clicked.connect(self._load_all)
        layout.addWidget(load)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.StandardButton.Ok | QtWidgets.QDialogButtonBox.StandardButton.Cancel, self
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._fill()

    def _fill(self) -> None:
        self.list.clear()
        for command_id in sorted(Gui.listCommands(), key=str.casefold):
            item = QtWidgets.QListWidgetItem(command_label(command_id))
            item.setData(ROLE, command_id)
            self.list.addItem(item)
        self._apply_filter(self.filter.text())

    def _apply_filter(self, text: str) -> None:
        needle = text.casefold()
        for row in range(self.list.count()):
            item = self.list.item(row)
            item.setHidden(bool(needle) and needle not in item.text().casefold())

    def _load_all(self) -> None:
        commands.ensure_loaded(sorted(Gui.listWorkbenches()))
        self._fill()

    def selected(self) -> str:
        item = self.list.currentItem()
        return item.data(ROLE) if item else ""
