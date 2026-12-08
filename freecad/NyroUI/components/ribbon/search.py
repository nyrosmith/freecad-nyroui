# SPDX-License-Identifier: MIT
"""Command search in the ribbon's top row.

Typing filters all known commands by name, command id and tooltip. Each hit
shows where the command lives in the ribbon, so the search also teaches the
layout. Enter or a click runs the command.
"""

from dataclasses import dataclass
from typing import Callable, Optional

from PySide import QtCore, QtGui, QtWidgets

from ...core.i18n import translate

MAX_RESULTS = 12


@dataclass
class SearchEntry:
    command_id: str
    text: str
    tooltip: str
    location: str
    icon: QtGui.QIcon
    action: Optional[QtGui.QAction]
    run: Callable[[], None]

    @property
    def enabled(self) -> bool:
        return self.action is None or self.action.isEnabled()


def rank(entry: SearchEntry, needle: str) -> int:
    """Lower is better; -1 means no match."""
    text = entry.text.casefold()
    if text.startswith(needle):
        return 0
    if any(word.startswith(needle) for word in text.split()):
        return 1
    if needle in text:
        return 2
    if needle in entry.command_id.casefold():
        return 3
    if needle in entry.tooltip.casefold():
        return 4
    return -1


class SearchField(QtWidgets.QLineEdit):
    """Line edit with a result popup. Entries are provided on demand."""

    def __init__(self, provide_entries: Callable[[], list], parent=None):
        super().__init__(parent)
        self.setObjectName("NyroUISearch")
        self.setPlaceholderText(translate("Search command"))
        self.setClearButtonEnabled(True)
        self.setFixedWidth(200)
        self._provide = provide_entries
        self._entries = None
        self._popup = QtWidgets.QListWidget()
        self._popup.setObjectName("NyroUISearchResults")
        self._popup.setWindowFlags(QtCore.Qt.WindowType.ToolTip)
        self._popup.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self._popup.setMouseTracking(True)
        self._popup.setIconSize(QtCore.QSize(20, 20))
        self._popup.itemClicked.connect(lambda item: self._run(self._popup.row(item)))
        self.textEdited.connect(self._update)

    def focus_and_select(self) -> None:
        self.setFocus(QtCore.Qt.FocusReason.ShortcutFocusReason)
        self.selectAll()

    def dispose(self) -> None:
        self._popup.hide()
        self._popup.deleteLater()

    def focusInEvent(self, event) -> None:  # noqa: N802 - Qt API
        self._entries = None  # rebuild, commands may have been added
        super().focusInEvent(event)
        # Built outside the event handler: the first build loads workbenches.
        QtCore.QTimer.singleShot(0, self._load_entries)

    def _load_entries(self) -> None:
        if self._entries is None and self.hasFocus():
            self._entries = self._provide()

    def focusOutEvent(self, event) -> None:  # noqa: N802 - Qt API
        QtCore.QTimer.singleShot(150, self._popup.hide)
        super().focusOutEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt API
        key = event.key()
        if key in (QtCore.Qt.Key.Key_Down, QtCore.Qt.Key.Key_Up) and self._popup.isVisible():
            step = 1 if key == QtCore.Qt.Key.Key_Down else -1
            row = max(0, min(self._popup.count() - 1, self._popup.currentRow() + step))
            self._popup.setCurrentRow(row)
            return
        if key in (QtCore.Qt.Key.Key_Return, QtCore.Qt.Key.Key_Enter):
            self._run(self._popup.currentRow())
            return
        if key == QtCore.Qt.Key.Key_Escape:
            self._finish()
            return
        super().keyPressEvent(event)

    def _update(self, text: str) -> None:
        needle = text.strip().casefold()
        self._popup.clear()
        if not needle:
            self._popup.hide()
            return
        if self._entries is None:
            self._entries = self._provide()
        ranked = sorted(
            ((rank(e, needle), e.text.casefold(), e) for e in self._entries),
            key=lambda r: (r[0], r[1]),
        )
        hits = [e for score, _t, e in ranked if score >= 0][:MAX_RESULTS]
        for entry in hits:
            item = QtWidgets.QListWidgetItem(entry.icon, "%s   —   %s" % (entry.text, entry.location))
            item.setData(QtCore.Qt.ItemDataRole.UserRole, entry)
            item.setToolTip(entry.tooltip)
            if not entry.enabled:
                item.setFlags(item.flags() & ~QtCore.Qt.ItemFlag.ItemIsEnabled)
            self._popup.addItem(item)
        if not hits:
            item = QtWidgets.QListWidgetItem(translate("No matching command"))
            item.setFlags(QtCore.Qt.ItemFlag.NoItemFlags)
            self._popup.addItem(item)
        else:
            first = next((n for n, e in enumerate(hits) if e.enabled), 0)
            self._popup.setCurrentRow(first)
        self._show_popup()

    def _show_popup(self) -> None:
        rows = self._popup.count()
        height = sum(self._popup.sizeHintForRow(r) for r in range(rows)) + 2 * self._popup.frameWidth() + 2
        width = max(self.width() + 220, self._popup.sizeHintForColumn(0) + 40)
        self._popup.setFixedSize(width, height)
        origin = self.mapToGlobal(QtCore.QPoint(self.width() - width, self.height() + 2))
        self._popup.move(origin)
        self._popup.show()
        self._popup.raise_()

    def _run(self, row: int) -> None:
        item = self._popup.item(row) if row >= 0 else None
        entry = item.data(QtCore.Qt.ItemDataRole.UserRole) if item is not None else None
        if entry is None or not entry.enabled:
            return
        self._finish()
        QtCore.QTimer.singleShot(0, entry.run)

    def _finish(self) -> None:
        self._popup.hide()
        self.clear()
        self.clearFocus()
