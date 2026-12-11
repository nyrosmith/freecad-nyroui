# SPDX-License-Identifier: MIT
"""Searchable list of all FreeCAD commands whose entries can be dragged into an editor."""

import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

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
        self.search.returnPressed.connect(self._activate_first)
        layout.addWidget(self.search)
        self.list = _List(self)
        self.list.itemDoubleClicked.connect(lambda item: self.activated.emit(item.data(ROLE)))
        layout.addWidget(self.list, 1)
        self._allowed = None    # predicate(command_id) -> bool, None: all commands
        self._fill()

    def _activate_first(self) -> None:
        """Enter in the search field takes the best command shown: one whose name starts
        with the text ("fil" -> Fillet, not Compound Filter), else the first."""
        needle = self.search.text().casefold()
        shown = [self.list.item(r) for r in range(self.list.count()) if not self.list.item(r).isHidden()]
        best = [i for i in shown if i.text().casefold().startswith(needle)] or shown
        if best:
            self.activated.emit(best[0].data(ROLE))

    def set_allowed(self, allowed) -> None:
        """Shows only the commands for which allowed(command_id) is true."""
        self._allowed = allowed
        self._filter(self.search.text())

    def refresh(self) -> None:
        """Rereads the commands, e.g. after a workbench was loaded."""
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
            fits = self._allowed is None or self._allowed(item.data(ROLE))
            item.setHidden(not fits or (bool(needle) and needle not in hay))


class CommandPopup(QtWidgets.QFrame):
    """The library as a popup, opened by clicking a "+" of the ring.
    Emits chosen(command_id) and closes on double-click or Enter."""

    chosen = QtCore.Signal(str)

    def __init__(self, allowed, parent=None):
        super().__init__(parent, QtCore.Qt.WindowType.Popup)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)
        self.resize(320, 380)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        self.library = CommandLibrary(self)
        self.library.set_allowed(allowed)
        self.library.activated.connect(self._chosen)
        layout.addWidget(self.library)

    def popup(self, pos: QtCore.QPoint) -> None:
        screen = QtGui.QGuiApplication.screenAt(pos) or QtGui.QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        x = max(area.left(), min(pos.x(), area.right() - self.width()))
        y = max(area.top(), min(pos.y(), area.bottom() - self.height()))
        self.move(x, y)
        self.show()
        self.library.search.setFocus()

    def _chosen(self, command_id: str) -> None:
        self.chosen.emit(command_id)
        self.close()
