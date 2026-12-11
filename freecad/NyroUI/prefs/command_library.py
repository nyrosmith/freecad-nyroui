# SPDX-License-Identifier: MIT
"""Searchable list of all FreeCAD commands whose entries can be dragged into an editor."""

import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from ..core import commands
from ..core.i18n import translate

MIME = "application/x-nyroui-command"
ROLE = QtCore.Qt.ItemDataRole.UserRole


def command_text(command_id: str) -> str:
    text = commands.clean_text(commands.info(command_id).get("menuText", "")) or command_id
    return text.replace("%1", "FreeCAD")  # e.g. "About %1"


def command_icon(command_id: str):
    pixmap = commands.info(command_id).get("pixmap", "")
    return commands.pixmap_icon(pixmap) if pixmap else None


class _List(QtWidgets.QListWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setDragEnabled(True)
        self.setDragDropMode(QtWidgets.QAbstractItemView.DragDropMode.DragOnly)
        self.setIconSize(QtCore.QSize(18, 18))
        self.setUniformItemSizes(True)

    def mimeData(self, items):  # noqa: N802 - Qt API
        data = QtCore.QMimeData()
        if items:
            data.setData(MIME, items[0].data(ROLE).encode())
        return data


class CommandLibrary(QtWidgets.QWidget):
    """Emits activated(command_id) on double-click; entries drag as MIME."""

    activated = QtCore.Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.search = QtWidgets.QLineEdit(self)
        self.search.setPlaceholderText(translate("Search command"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        layout.addWidget(self.search)
        self.list = _List(self)
        self.list.itemDoubleClicked.connect(lambda item: self.activated.emit(item.data(ROLE)))
        layout.addWidget(self.list, 1)
        load = QtWidgets.QPushButton(translate("Load commands of all workbenches"), self)
        load.setAutoDefault(False)
        load.clicked.connect(self._load_all)
        layout.addWidget(load)
        self._fill()

    def _fill(self) -> None:
        self.list.clear()
        entries = sorted(((command_text(c), c) for c in Gui.listCommands()), key=lambda e: e[0].casefold())
        for text, command_id in entries:
            # The module prefix tells same-named commands apart (Fillet of PartDesign/Part/Sketcher).
            module = command_id.split("_", 1)[0] if "_" in command_id else ""
            item = QtWidgets.QListWidgetItem("%s  ·  %s" % (text, module) if module else text)
            item.setData(ROLE, command_id)
            item.setToolTip(command_id)
            icon = command_icon(command_id)
            if icon is not None:
                item.setIcon(icon)
            self.list.addItem(item)
        self._filter(self.search.text())

    def _filter(self, text: str) -> None:
        needle = text.casefold()
        for row in range(self.list.count()):
            item = self.list.item(row)
            hay = (item.text() + " " + item.toolTip()).casefold()
            item.setHidden(bool(needle) and needle not in hay)

    def _load_all(self) -> None:
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            commands.ensure_loaded(sorted(Gui.listWorkbenches()))
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self._fill()
