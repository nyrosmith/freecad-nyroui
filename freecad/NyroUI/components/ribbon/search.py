# SPDX-License-Identifier: MIT
"""Command search in the ribbon's top row.

Typing filters all known commands by name, command id and tooltip. Each hit
shows where the command lives in the ribbon, so the search also teaches the
layout. Enter or a click runs the command.

Only commands that can run now are offered as results, those of the current
tab first. Inactive ribbon commands follow in a short separate block; a click
there opens their tab. Inactive commands outside the ribbon and commands of a
context tab (e.g. Edit Sketch) outside their context are left out.
"""

from dataclasses import dataclass, field
from typing import Callable, Optional

from PySide import QtCore, QtGui, QtWidgets

from ...core.i18n import translate

MAX_RESULTS = 12
MAX_ELSEWHERE = 3


@dataclass
class SearchEntry:
    command_id: str
    text: str
    tooltip: str
    location: str
    icon: QtGui.QIcon
    action: Optional[QtGui.QAction]
    run: Callable[[], None]
    tab_id: str = ""  # ribbon tab the command is placed in, "" if not in the ribbon
    context_only: bool = False  # placed only in a context tab (e.g. Edit Sketch)
    group_actions: list = field(default_factory=list)  # commands with several actions

    @property
    def enabled(self) -> bool:
        if self.action is not None:
            return self.action.isEnabled()
        if self.group_actions:
            return any(a.isEnabled() for a in self.group_actions)
        return True  # no action: FreeCAD gives no cheap way to know


def rank(entry: SearchEntry, needle: str) -> int:
    """Lower is better; -1 means no match."""
    text = entry.text.casefold()
    if text.startswith(needle):
        return 0
    if any(word.startswith(needle) for word in text.split()):
        return 1
    if needle in text:
        return 2
    # Only the name part of the id: "as" should not match every "Assembly_..." command.
    if needle in entry.command_id.split("_", 1)[-1].casefold():
        return 3
    if len(needle) >= 3 and needle in entry.tooltip.casefold():
        return 4
    return -1


class SearchField(QtWidgets.QLineEdit):
    """Line edit with a result popup. Entries are provided on demand."""

    def __init__(
        self,
        provide_entries: Callable[[], list],
        current_tab: Callable[[], str],
        open_tab: Callable[[str], None],
        parent=None,
    ):
        super().__init__(parent)
        self.setObjectName("NyroUISearch")
        self.setPlaceholderText(translate("Search command"))
        self.setClearButtonEnabled(True)
        self.setFixedWidth(200)
        self._provide = provide_entries
        self._current_tab = current_tab
        self._open_tab = open_tab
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
            row = self._popup.currentRow() + step
            # skip the header rows
            while 0 <= row < self._popup.count() and self._popup.item(row).data(QtCore.Qt.ItemDataRole.UserRole) is None:
                row += step
            if 0 <= row < self._popup.count():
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
        hits, elsewhere = self._split(needle)
        for entry in hits:
            item = QtWidgets.QListWidgetItem(entry.icon, "%s   —   %s" % (entry.text, entry.location))
            item.setData(QtCore.Qt.ItemDataRole.UserRole, entry)
            item.setToolTip(entry.tooltip)
            self._popup.addItem(item)
        if elsewhere:
            self._add_header(translate("Not available right now"))
            muted = self.palette().brush(QtGui.QPalette.ColorGroup.Disabled, QtGui.QPalette.ColorRole.Text)
            for entry in elsewhere:
                item = QtWidgets.QListWidgetItem(entry.icon, "%s   —   %s" % (entry.text, entry.location))
                item.setData(QtCore.Qt.ItemDataRole.UserRole, entry)
                item.setForeground(muted)
                item.setToolTip(translate("Opens the tab where this command is placed."))
                self._popup.addItem(item)
        if not hits and not elsewhere:
            self._add_header(translate("No matching command"))
        else:
            self._popup.setCurrentRow(0 if hits else 1)
        self._show_popup()

    def _split(self, needle: str) -> tuple:
        """Matching commands that can run now, and inactive ones from other ribbon places."""
        current = self._current_tab()
        matches = [(rank(e, needle), e) for e in self._entries]
        matches = [(score, e) for score, e in matches if score >= 0]

        def place(entry) -> int:
            return 0 if entry.tab_id == current else 1 if entry.tab_id else 2

        def key(match) -> tuple:
            # Name starts with the needle: best; within the weaker matches the place counts first.
            score, entry = match
            return (min(score, 2), place(entry), score, entry.text.casefold())

        available, elsewhere = [], []
        for match in sorted(matches, key=key):
            entry = match[1]
            if entry.context_only and entry.tab_id != current:
                continue
            if entry.enabled:
                available.append(entry)
            elif entry.tab_id and entry.tab_id != current:
                elsewhere.append(entry)
        return available[:MAX_RESULTS], elsewhere[:MAX_ELSEWHERE]

    def _add_header(self, text: str) -> None:
        item = QtWidgets.QListWidgetItem(text)
        item.setFlags(QtCore.Qt.ItemFlag.NoItemFlags)
        font = item.font()
        font.setPointSizeF(font.pointSizeF() * 0.85)
        item.setFont(font)
        self._popup.addItem(item)

    def _show_popup(self) -> None:
        rows = self._popup.count()
        height = sum(self._popup.sizeHintForRow(r) for r in range(rows)) + 2 * self._popup.frameWidth() + 2
        width = max(self.width() + 220, self._popup.sizeHintForColumn(0) + 40)
        self._popup.setFixedSize(width, height)
        origin = self.mapToGlobal(QtCore.QPoint(self.width() - width, self.height() + 2))
        self._popup.move(origin)
        self._popup.show()
        self._popup.move(origin)  # X11: the first move before show can be lost
        self._popup.raise_()

    def _run(self, row: int) -> None:
        item = self._popup.item(row) if row >= 0 else None
        entry = item.data(QtCore.Qt.ItemDataRole.UserRole) if item is not None else None
        if entry is None:
            return
        self._finish()
        if entry.enabled:
            QtCore.QTimer.singleShot(0, entry.run)
        else:
            QtCore.QTimer.singleShot(0, lambda t=entry.tab_id: self._open_tab(t))

    def _finish(self) -> None:
        self._popup.hide()
        self.clear()
        self.clearFocus()
