# SPDX-License-Identifier: MIT
"""Search field above the model tree; part of the tree style.

Items whose label contains the text are highlighted by the tree style's
delegate (it asks is_match/is_current), nothing is hidden or filtered: the
rows stay FreeCAD's. The parents of all matches are expanded and collapsed
again when the search changes or ends; the view scrolls to the current match.
Enter or Down selects the current match and moves on, Shift+Enter or Up goes
back, Esc clears the field.
"""

from PySide import QtCore, QtGui, QtWidgets

from ..core import icons, mainwindow, palette
from ..core.i18n import translate

FIELD_NAME = "NyroUITreeSearch"
MARGINS = (4, 4, 6, 4)  # around the field: left, top, right, bottom


def _labels(model, parent=QtCore.QModelIndex()):
    """All column-0 indexes of the model in tree order."""
    for row in range(model.rowCount(parent)):
        index = model.index(row, 0, parent)
        yield index
        yield from _labels(model, index)


class TreeSearch(QtCore.QObject):
    """The search field of one model tree."""

    def __init__(self, tree: QtWidgets.QTreeView, colors: palette.Colors, floating: bool):
        super().__init__(tree)
        self._tree = tree
        self._matches = []  # persistent indexes in tree order
        self._ids = set()  # internalId() of the matches, for the delegate
        self._current = -1
        self._current_selected = False
        self._opened = []  # parents expanded by the search, collapsed again later
        self._pending = False
        self._layout = mainwindow.tree_panel_layout(tree)

        self.box = QtWidgets.QWidget()
        self.box.setObjectName(FIELD_NAME + "Box")
        row = QtWidgets.QHBoxLayout(self.box)
        row.setContentsMargins(*MARGINS)
        self.field = QtWidgets.QLineEdit(self.box)
        self.field.setObjectName(FIELD_NAME)
        self.field.setPlaceholderText(translate("Search model tree"))
        self.field.setClearButtonEnabled(True)
        self._icon_action = self.field.addAction(QtGui.QIcon(), QtWidgets.QLineEdit.ActionPosition.LeadingPosition)
        self.count = QtWidgets.QLabel(self.field)
        self.count.setObjectName(FIELD_NAME + "Count")
        self.count.hide()
        row.addWidget(self.field)
        self.set_colors(colors, floating)

        self.field.textChanged.connect(self._on_text_changed)
        self.field.installEventFilter(self)
        model = tree.model()
        self._connections = [
            model.rowsInserted.connect(self._schedule_refresh),
            model.rowsRemoved.connect(self._schedule_refresh),
            model.dataChanged.connect(self._schedule_refresh),
            model.modelReset.connect(self._schedule_refresh),
            model.layoutChanged.connect(self._schedule_refresh),
        ]
        if self._layout is not None:
            self._layout.insertWidget(0, self.box)

    @property
    def installed(self) -> bool:
        return self._layout is not None

    # Delegate interface -----------------------------------------------------------

    def is_match(self, index) -> bool:
        return bool(self._ids) and index.internalId() in self._ids

    def is_current(self, index) -> bool:
        if not 0 <= self._current < len(self._matches):
            return False
        current = self._matches[self._current]
        return current.isValid() and current.internalId() == index.internalId()

    # Appearance ---------------------------------------------------------------------

    def set_colors(self, colors: palette.Colors, floating: bool) -> None:
        self.floating = floating

        def rgba(color, alpha):
            return "rgba(%d, %d, %d, %d)" % (color.red(), color.green(), color.blue(), round(alpha * 255))

        # Same language as the tree pills: text color at low opacity for the
        # frame, the accent when focused; floating over the model it gets the
        # pills' raised surface, a little more opaque so the text reads.
        surface = rgba(palette.elevated(colors), 0.92) if floating else colors.window.name()
        self.box.setStyleSheet(
            "#%(name)sBox { background: transparent; }"
            "QLineEdit#%(name)s { background: %(surface)s; color: %(text)s; border: 1px solid %(frame)s;"
            " border-radius: 4px; padding: 2px 4px; }"
            "QLineEdit#%(name)s:focus { border-color: %(accent)s; }"
            "QLabel#%(name)sCount { color: %(muted)s; background: transparent; padding: 0 2px; }"
            % {"name": FIELD_NAME, "surface": surface, "text": colors.text.name(),
               "frame": rgba(colors.text, 0.16), "accent": palette.strong_accent(colors).name(),
               "muted": rgba(colors.text, 0.55)}
        )
        self._icon_action.setIcon(icons.bundled_icon("search.svg", QtGui.QColor(colors.text)))

    def _show_count(self) -> None:
        text = self.field.text()
        if not text:
            self.count.hide()
            self.field.setTextMargins(0, 0, 0, 0)
            return
        if self._matches:
            self.count.setText("%d/%d" % (self._current + 1, len(self._matches)))
        else:
            self.count.setText(translate("No match"))
        self.count.adjustSize()
        # Left of the clear button (about one line high).
        clear = self.field.height()
        self.count.move(self.field.width() - clear - self.count.width(), (self.field.height() - self.count.height()) // 2)
        self.field.setTextMargins(0, 0, self.count.width() + 2, 0)
        self.count.show()

    # Searching ------------------------------------------------------------------

    def _on_text_changed(self, _text: str) -> None:
        self._search(keep_current=False)

    def _schedule_refresh(self, *_args) -> None:
        # The tree changed (recompute, new object, renamed): search again once.
        if self.field.text() and not self._pending:
            self._pending = True
            QtCore.QTimer.singleShot(0, self, self._refresh)

    def _refresh(self) -> None:
        self._pending = False
        self._search(keep_current=True)

    def _search(self, keep_current: bool) -> None:
        needle = self.field.text().strip().casefold()
        previous = self._matches[self._current] if keep_current and 0 <= self._current < len(self._matches) else None
        previous_id = previous.internalId() if previous is not None and previous.isValid() else None
        model = self._tree.model()
        matches = []
        if needle:
            for index in _labels(model):
                label = index.data(QtCore.Qt.ItemDataRole.DisplayRole)
                if label and needle in str(label).casefold():
                    matches.append(QtCore.QPersistentModelIndex(index))
        self._matches = matches
        self._ids = {m.internalId() for m in matches}
        self._current = 0 if matches else -1
        if previous_id is not None:
            self._current = next((i for i, m in enumerate(matches) if m.internalId() == previous_id), self._current)
        if not keep_current:
            self._current_selected = False
        self._expand_parents()
        if matches and not keep_current:
            self._tree.scrollTo(QtCore.QModelIndex(matches[self._current]),
                                QtWidgets.QAbstractItemView.ScrollHint.EnsureVisible)
        self._show_count()
        self._tree.viewport().update()

    def _expand_parents(self) -> None:
        """Expands the parents of all matches; collapses the ones it opened
        earlier that no match needs any more (deepest first)."""
        needed = []
        for match in self._matches:
            parent = match.parent()
            chain = []
            while parent.isValid():
                chain.append(parent)
                parent = parent.parent()
            needed.extend(reversed(chain))  # outermost first
        needed_ids = {p.internalId() for p in needed}
        for parent in reversed(self._opened):
            if parent.isValid() and parent.internalId() not in needed_ids:
                self._tree.collapse(QtCore.QModelIndex(parent))
        opened = [p for p in self._opened if p.isValid() and p.internalId() in needed_ids]
        opened_ids = {p.internalId() for p in opened}
        for parent in needed:
            if not self._tree.isExpanded(parent):
                self._tree.expand(parent)
                if parent.internalId() not in opened_ids:
                    opened.append(QtCore.QPersistentModelIndex(parent))
                    opened_ids.add(parent.internalId())
        self._opened = opened

    def _step(self, forward: bool) -> None:
        """Selects the current match; when it already is, the next/previous one."""
        if not self._matches:
            return
        if self._current_selected:
            self._current = (self._current + (1 if forward else -1)) % len(self._matches)
        index = QtCore.QModelIndex(self._matches[self._current])
        if not index.isValid():
            return
        # FreeCAD follows the tree's selection (property view, 3D view).
        self._tree.setCurrentIndex(index)
        self._tree.scrollTo(index, QtWidgets.QAbstractItemView.ScrollHint.EnsureVisible)
        self._current_selected = True
        self._show_count()
        self._tree.viewport().update()

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 - Qt API
        if watched is self.field:
            kind = event.type()
            if kind == QtCore.QEvent.Type.KeyPress:
                key = event.key()
                shift = bool(event.modifiers() & QtCore.Qt.KeyboardModifier.ShiftModifier)
                if key in (QtCore.Qt.Key.Key_Return, QtCore.Qt.Key.Key_Enter):
                    self._step(not shift)
                    return True
                if key in (QtCore.Qt.Key.Key_Down, QtCore.Qt.Key.Key_Up):
                    self._step(key == QtCore.Qt.Key.Key_Down)
                    return True
                if key == QtCore.Qt.Key.Key_Escape:
                    if self.field.text():
                        self.field.clear()
                    else:
                        self._tree.setFocus()
                    return True
            elif kind == QtCore.QEvent.Type.Resize:
                self._show_count()
        return False

    # Removal ----------------------------------------------------------------------

    def stop(self) -> None:
        try:
            for connection in self._connections:
                QtCore.QObject.disconnect(connection)
            self.field.removeEventFilter(self)
            if self.field.text():
                self.field.clear()  # collapses what the search expanded
            if self._layout is not None:
                self._layout.removeWidget(self.box)
            self.box.hide()
            self.box.deleteLater()
        except RuntimeError:
            pass  # FreeCAD deleted the tree (and the field with its panel) meanwhile
        self._connections = []
