# SPDX-License-Identifier: MIT
"""Editing one ribbon group in place (right click on a command → Edit group…).

The real ribbon stays where it is. The group is lifted out of the window:
a shade dims everything else, a frame in the accent color with a shadow
surrounds the group, and right below it the group menu is shown open as a
panel. Commands are dragged within the group, within the menu and between
both; a click opens their options. Undo, Cancel and Done are at the bottom of
the panel; nothing is saved before Done.

Changes go to a working copy of the layout. After each change the ribbon
page is rebuilt from it, so the group always shows the real result.
"""

from PySide import QtCore, QtGui, QtWidgets

from ...core import commands, palette
from ...core.i18n import translate
from . import model
from .buttons import BODY_HEIGHT
from .edit_mode import MIME, _Library, _Popover, collapse_combo, command_text

SHADE_ALPHA = 0.6
MARGIN = 6  # space between the group and its frame
FRAME = 3
RADIUS = 9
SHADOW = 22
LIFT = 4  # the shadow falls a little downwards: the group stands out
POP_MS = 220
ROW_HEIGHT = 28
ICON = 18
PANEL_MIN_WIDTH = 260
DROP_LINE = 3
DROP_REACH = 40  # drops this close to the group still land in it


def _rounded(rect: QtCore.QRectF, radius: float = RADIUS) -> QtGui.QPainterPath:
    path = QtGui.QPainterPath()
    path.addRoundedRect(rect, radius, radius)
    return path


def _command_icon(command_id: str) -> QtGui.QIcon:
    actions = commands.actions(command_id)
    if actions and not actions[0].icon().isNull():
        return actions[0].icon()
    pixmap = commands.info(command_id).get("pixmap", "")
    return commands.pixmap_icon(pixmap) if pixmap else QtGui.QIcon()


def _start_drag(source: QtWidgets.QWidget, command_id: str, pixmap: QtGui.QPixmap) -> None:
    data = QtCore.QMimeData()
    data.setData(MIME, command_id.encode())
    drag = QtGui.QDrag(source)
    drag.setMimeData(data)
    drag.setPixmap(pixmap)
    drag.setHotSpot(QtCore.QPoint(pixmap.width() // 2, pixmap.height() // 2))
    drag.exec(QtCore.Qt.DropAction.MoveAction)


# Shade over the window ------------------------------------------------------------------------

class _Shade(QtWidgets.QWidget):
    """Covers the main window: dims it except for the group and the panel,
    draws frame and shadow, and turns clicks and drags on the group into
    edits. Everything else under it cannot be reached while editing."""

    def __init__(self, editor, parent):
        super().__init__(parent)
        self._editor = editor
        self._group_rect = QtCore.QRect()
        self._panel_rect = QtCore.QRect()
        self._progress = 0.0
        self._press = None  # (position, command id, button)
        self._drop = None  # ((anchor, after), indicator rect)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.setGeometry(parent.rect())
        parent.installEventFilter(self)
        self._animation = QtCore.QVariantAnimation(self)
        self._animation.setStartValue(0.0)
        self._animation.setEndValue(1.0)
        self._animation.setDuration(POP_MS)
        self._animation.setEasingCurve(QtCore.QEasingCurve.Type.OutBack)
        self._animation.valueChanged.connect(self._animate)

    def pop(self) -> None:
        self._animation.start()

    def _animate(self, value) -> None:
        self._progress = float(value)
        self.update()

    def set_rects(self, group: QtCore.QRect, panel: QtCore.QRect) -> None:
        self._group_rect, self._panel_rect = group, panel
        self.update()

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 - Qt API
        if watched is self.parentWidget() and event.type() == QtCore.QEvent.Type.Resize:
            self.setGeometry(watched.rect())
            QtCore.QTimer.singleShot(0, self._editor.place)
        return False

    def dispose(self) -> None:
        self.parentWidget().removeEventFilter(self)
        self.hide()
        self.deleteLater()

    # Painting
    def _hole(self) -> QtGui.QPainterPath:
        if self._group_rect.isNull():
            return QtGui.QPainterPath()
        # Grows a little beyond its size and settles: the group pops out.
        grow = (1.0 - self._progress) * 6
        group = QtCore.QRectF(self._group_rect).adjusted(-MARGIN - grow, -MARGIN - grow, MARGIN + grow, MARGIN)
        panel = QtCore.QRectF(self._panel_rect).adjusted(-MARGIN - grow, -2, MARGIN + grow, MARGIN + grow)
        return _rounded(group).united(_rounded(panel)).simplified()

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt API
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        progress = max(0.0, min(1.0, self._progress))
        hole = self._hole()
        outside = QtGui.QPainterPath()
        outside.addRect(QtCore.QRectF(self.rect()))
        outside = outside.subtracted(hole)
        painter.fillPath(outside, QtGui.QColor(0, 0, 0, round(255 * SHADE_ALPHA * progress)))
        if hole.isEmpty():
            return
        # Soft shadow: rings of falling opacity around the hole, outside only.
        painter.save()
        painter.setClipPath(outside)
        painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        depth = SHADOW * self._progress
        lifted = hole.translated(0, LIFT * progress)
        for n in range(1, 9):
            width = depth * n / 8
            pen = QtGui.QPen(QtGui.QColor(0, 0, 0, round(70 * progress * (1 - n / 9))), width * 2)
            pen.setJoinStyle(QtCore.Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.drawPath(lifted)
        painter.restore()
        # The panel's surroundings in the window color, so group and menu read as one piece.
        group_only = QtGui.QPainterPath()
        group_only.addRect(QtCore.QRectF(self._group_rect))
        painter.fillPath(hole.subtracted(group_only), self._editor.colors.window)
        accent = palette.strong_accent(self._editor.colors)
        glow = QtGui.QColor(accent)
        glow.setAlphaF(0.35 * progress)
        painter.setPen(QtGui.QPen(glow, FRAME + 6))
        painter.drawPath(hole)
        painter.setPen(QtGui.QPen(accent, FRAME))
        painter.drawPath(hole)
        if self._drop is not None:
            painter.setPen(QtCore.Qt.PenStyle.NoPen)
            painter.setBrush(accent)
            painter.drawRoundedRect(QtCore.QRectF(self._drop[1]), DROP_LINE / 2, DROP_LINE / 2)
        selected = self._editor.selected_button()
        if selected is not None:
            rect = QtCore.QRectF(self._button_rect(selected)).adjusted(0.5, 0.5, -0.5, -0.5)
            painter.setPen(QtGui.QPen(accent, 2))
            fill = QtGui.QColor(accent)
            fill.setAlphaF(0.12)
            painter.setBrush(fill)
            painter.drawRoundedRect(rect, 5, 5)

    # Geometry of the group's buttons
    def _button_rect(self, button) -> QtCore.QRect:
        return QtCore.QRect(button.mapTo(self.parentWidget(), QtCore.QPoint(0, 0)), button.size())

    def _button_at(self, pos):
        group = self._editor.group_widget()
        if group is None:
            return None
        return next((b for b in group.command_buttons if b.isVisible() and self._button_rect(b).contains(pos)), None)

    def _drop_at(self, pos, dragged: str):
        """((anchor command, after), indicator) for a command dropped in the group."""
        reach = self._group_rect.adjusted(-DROP_REACH, -DROP_REACH, DROP_REACH, DROP_REACH // 2)
        if self._group_rect.isNull() or not reach.contains(pos):
            return None
        group = self._editor.group_widget()
        buttons = [b for b in group.command_buttons if b.isVisible()] if group is not None else []
        if not buttons:
            r = self._group_rect
            return ("", True), QtCore.QRect(r.left() + 8, r.top() + 4, DROP_LINE, BODY_HEIGHT - 8)
        rects = [(b, self._button_rect(b)) for b in buttons]
        over = next(((b, r) for b, r in rects if r.contains(pos)), None)
        if over is None:
            over = min(rects, key=lambda e: (e[1].center() - pos).manhattanLength())
        button, rect = over
        if button.command_id == dragged:
            return None
        if rect.height() < BODY_HEIGHT / 2:  # small buttons stacked in rows
            after = pos.y() > rect.center().y()
            y = rect.bottom() + 1 if after else rect.top()
            line = QtCore.QRect(rect.left(), y - DROP_LINE // 2, rect.width(), DROP_LINE)
        else:
            after = pos.x() > rect.center().x()
            x = rect.right() + 1 if after else rect.left()
            line = QtCore.QRect(x - DROP_LINE // 2, rect.top(), DROP_LINE, rect.height())
        return (button.command_id, after), line

    # Mouse
    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt API
        if event.button() != QtCore.Qt.MouseButton.LeftButton:
            return
        pos = event.position().toPoint()
        button = self._button_at(pos)
        self._press = (pos, button) if button is not None else None

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt API
        pos = event.position().toPoint()
        if self._press is None:
            button = self._button_at(pos)
            if button is not None:
                self.setCursor(QtCore.Qt.CursorShape.OpenHandCursor)
                self.setToolTip(translate("%s · click for options, drag to move") % command_text(button.command_id))
            else:
                self.unsetCursor()
                self.setToolTip("")
            return
        start, button = self._press
        if (pos - start).manhattanLength() < QtWidgets.QApplication.startDragDistance():
            return
        self._press = None
        QtWidgets.QToolTip.hideText()
        _start_drag(self, button.command_id, button.grab())

    def mouseReleaseEvent(self, _event) -> None:  # noqa: N802 - Qt API
        press, self._press = self._press, None
        if press is not None:
            self._editor.clicked(press[1].command_id, self._button_rect(press[1]))

    def wheelEvent(self, event) -> None:  # noqa: N802 - Qt API
        event.accept()  # the 3D view below must not zoom while editing

    # Drops
    def dragEnterEvent(self, event) -> None:  # noqa: N802 - Qt API
        if event.mimeData().hasFormat(MIME):
            event.acceptProposedAction()

    def dragMoveEvent(self, event) -> None:  # noqa: N802 - Qt API
        dragged = bytes(event.mimeData().data(MIME)).decode()
        self._drop = self._drop_at(event.position().toPoint(), dragged)
        self.update()
        if self._drop is not None:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, _event) -> None:  # noqa: N802 - Qt API
        self._drop = None
        self.update()

    def dropEvent(self, event) -> None:  # noqa: N802 - Qt API
        drop, self._drop = self._drop, None
        self.update()
        command_id = bytes(event.mimeData().data(MIME)).decode()
        if drop is not None and command_id:
            event.acceptProposedAction()
            # After the drag: the change rebuilds the page.
            QtCore.QTimer.singleShot(0, lambda: self._editor.move(command_id, True, *drop[0]))


# The open group menu ---------------------------------------------------------------------------

class _MenuList(QtWidgets.QWidget):
    """The commands of the group menu as menu rows; drag source and drop target."""

    def __init__(self, editor, parent):
        super().__init__(parent)
        self._editor = editor
        self.rows = []
        self._hover = -1
        self._press = None  # (position, row)
        self._drop = None  # (index, y)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)

    def set_rows(self, rows: list) -> None:
        self.rows = rows
        self._hover = -1
        self.updateGeometry()
        self.update()

    def sizeHint(self) -> QtCore.QSize:  # noqa: N802 - Qt API
        width = max([self.fontMetrics().horizontalAdvance(command_text(c)) for c in self.rows] + [0])
        return QtCore.QSize(width + ICON + 40, max(1, len(self.rows)) * ROW_HEIGHT + 4)

    def minimumSizeHint(self) -> QtCore.QSize:  # noqa: N802 - Qt API
        return self.sizeHint()

    def _row_rect(self, index: int) -> QtCore.QRect:
        return QtCore.QRect(2, 2 + index * ROW_HEIGHT, self.width() - 4, ROW_HEIGHT)

    def _row_at(self, pos) -> int:
        index = (pos.y() - 2) // ROW_HEIGHT
        return index if 0 <= index < len(self.rows) and 0 <= pos.x() < self.width() else -1

    def row_rect_global(self, command_id: str) -> QtCore.QRect:
        rect = self._row_rect(self.rows.index(command_id))
        return QtCore.QRect(self.mapToGlobal(rect.topLeft()), rect.size())

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt API
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        colors = self._editor.colors
        accent = palette.strong_accent(colors)
        if not self.rows:
            painter.setPen(colors.muted_text)
            painter.drawText(self.rect(), QtCore.Qt.AlignmentFlag.AlignCenter,
                             translate("Drop commands here to put them in the menu"))
        for index, command_id in enumerate(self.rows):
            rect = self._row_rect(index)
            selected = command_id == self._editor.selected
            if selected or index == self._hover:
                fill = QtGui.QColor(accent if selected else colors.text)
                fill.setAlphaF(0.18 if selected else 0.08)
                painter.setPen(QtGui.QPen(accent, 2) if selected else QtCore.Qt.PenStyle.NoPen)
                painter.setBrush(fill)
                painter.drawRoundedRect(QtCore.QRectF(rect).adjusted(1, 1, -1, -1), 5, 5)
            icon_rect = QtCore.QRect(rect.left() + 8, rect.center().y() - ICON // 2, ICON, ICON)
            _command_icon(command_id).paint(painter, icon_rect)
            painter.setPen(colors.text)
            text_rect = rect.adjusted(ICON + 18, 0, -8, 0)
            painter.drawText(text_rect, QtCore.Qt.AlignmentFlag.AlignVCenter | QtCore.Qt.AlignmentFlag.AlignLeft,
                             command_text(command_id))
        if self._drop is not None:
            painter.setPen(QtCore.Qt.PenStyle.NoPen)
            painter.setBrush(accent)
            y = self._drop[1]
            painter.drawRoundedRect(QtCore.QRectF(4, y - DROP_LINE / 2, self.width() - 8, DROP_LINE),
                                    DROP_LINE / 2, DROP_LINE / 2)

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt API
        if event.button() == QtCore.Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            row = self._row_at(pos)
            self._press = (pos, row) if row >= 0 else None

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt API
        pos = event.position().toPoint()
        if self._press is None:
            row = self._row_at(pos)
            if row != self._hover:
                self._hover = row
                self.setCursor(QtCore.Qt.CursorShape.OpenHandCursor if row >= 0 else QtCore.Qt.CursorShape.ArrowCursor)
                self.update()
            return
        start, row = self._press
        if (pos - start).manhattanLength() < QtWidgets.QApplication.startDragDistance():
            return
        self._press = None
        _start_drag(self, self.rows[row], self.grab(self._row_rect(row)))

    def mouseReleaseEvent(self, _event) -> None:  # noqa: N802 - Qt API
        press, self._press = self._press, None
        if press is not None:
            command_id = self.rows[press[1]]
            self._editor.clicked(command_id, None)

    def leaveEvent(self, _event) -> None:  # noqa: N802 - Qt API
        self._hover = -1
        self.update()

    def dragEnterEvent(self, event) -> None:  # noqa: N802 - Qt API
        if event.mimeData().hasFormat(MIME):
            event.acceptProposedAction()

    def dragMoveEvent(self, event) -> None:  # noqa: N802 - Qt API
        y = event.position().toPoint().y()
        index = max(0, min(len(self.rows), round((y - 2) / ROW_HEIGHT)))
        self._drop = (index, 2 + index * ROW_HEIGHT)
        self.update()
        event.acceptProposedAction()

    def dragLeaveEvent(self, _event) -> None:  # noqa: N802 - Qt API
        self._drop = None
        self.update()

    def dropEvent(self, event) -> None:  # noqa: N802 - Qt API
        drop, self._drop = self._drop, None
        self.update()
        command_id = bytes(event.mimeData().data(MIME)).decode()
        if drop is None or not command_id:
            return
        event.acceptProposedAction()
        index = drop[0]
        if index < len(self.rows):
            anchor, after = self.rows[index], False
        else:
            anchor, after = (self.rows[-1] if self.rows else ""), True
        QtCore.QTimer.singleShot(0, lambda: self._editor.move(command_id, False, anchor, after))


class _Panel(QtWidgets.QFrame):
    """The group menu, open below the group, with the edit buttons."""

    def __init__(self, editor, title: str, parent):
        super().__init__(parent)
        self.setObjectName("NyroUIGroupEditPanel")
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.StrongFocus)
        self._editor = editor
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 6)
        layout.setSpacing(4)
        heading = QtWidgets.QLabel(translate("Editing group “%s”") % title, self)
        font = heading.font()
        font.setBold(True)
        heading.setFont(font)
        layout.addWidget(heading)
        hint = QtWidgets.QLabel(translate("Drag commands to reorder them or to move them between the ribbon "
                                          "and this menu. Click a command for its options."), self)
        hint.setObjectName("NyroUIGroupEditHint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        collapse_row = QtWidgets.QHBoxLayout()
        collapse_row.setSpacing(6)
        collapse_row.addWidget(QtWidgets.QLabel(translate("Collapse when space is short:"), self))
        self.collapse = collapse_combo("auto", editor.set_collapse, self)
        collapse_row.addWidget(self.collapse)
        collapse_row.addStretch(1)
        layout.addLayout(collapse_row)
        caption = QtWidgets.QLabel(translate("In the group menu"), self)
        caption.setObjectName("NyroUIGroupEditHint")
        layout.addWidget(caption)
        self.list = _MenuList(editor, self)
        layout.addWidget(self.list)
        buttons = QtWidgets.QHBoxLayout()
        buttons.setSpacing(6)

        def button(text, slot, tip=""):
            b = QtWidgets.QPushButton(text, self)
            b.setAutoDefault(False)
            b.setToolTip(tip)
            b.clicked.connect(slot)
            buttons.addWidget(b)
            return b
        button(translate("+ Command"), editor.open_library, translate("Add commands to this group"))
        buttons.addStretch(1)
        self.undo = button(translate("Undo"), editor.undo)
        button(translate("Cancel"), lambda: editor.finish(False), translate("Discard all changes"))
        done = button(translate("Done"), lambda: editor.finish(True), translate("Save the changes"))
        done.setObjectName("NyroUIGroupEditDone")
        layout.addLayout(buttons)
        colors = editor.colors
        accent = palette.strong_accent(colors)
        muted = colors.muted_text.name()
        self.setStyleSheet(
            "#NyroUIGroupEditPanel { background: %s; color: %s; }"
            "#NyroUIGroupEditPanel QLabel { background: transparent; color: %s; }"
            "#NyroUIGroupEditHint { color: %s; }"
            "#NyroUIGroupEditDone { background: %s; color: %s; font-weight: bold; border: none;"
            " border-radius: 4px; padding: 4px 14px; }"
            % (colors.window.name(), colors.text.name(), colors.text.name(), muted, accent.name(),
               colors.accent_text.name())
        )

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt API
        key = event.key()
        if key == QtCore.Qt.Key.Key_Escape:
            self._editor.finish(False)
        elif key in (QtCore.Qt.Key.Key_Return, QtCore.Qt.Key.Key_Enter):
            self._editor.finish(True)
        elif event.matches(QtGui.QKeySequence.StandardKey.Undo):
            self._editor.undo()
        else:
            super().keyPressEvent(event)


# Editor -----------------------------------------------------------------------------------------

class GroupEditor:
    """One in-place edit of a group. render(tab, group id) rebuilds the ribbon
    page from the working copy; on_finish(data or None) gets the edited layout
    after Done, None after Cancel. Offers the interface the ribbon expects of
    an edit (tab_clicked, dispose) and the one the command library uses
    (bar, add_to_target)."""

    def __init__(self, bar, colors, data: dict, tab_id: str, group_id: str, render, on_finish):
        self.bar = bar
        self.colors = colors
        self.layout = model.parse(data)
        self.tab = next(t for t in self.layout.tabs + self.layout.context_tabs if t.id == tab_id)
        self.group_id = group_id
        self.selected = ""
        self._render = render
        self._on_finish = on_finish
        self._undo = []
        self._popover = None
        self._library = None
        group = self._group()
        self.title = group.title if group.custom else translate(group.title)
        mw = bar.window()
        self._collapsed = bar._collapsed
        bar.set_collapsed(False)  # auto-hide would take the page away
        self.shade = _Shade(self, mw)
        self.panel = _Panel(self, self.title, mw)
        self._rebuild()
        self.shade.show()
        self.shade.raise_()
        self.panel.show()
        self.panel.raise_()
        self.panel.setFocus()
        self.shade.pop()

    # Ribbon interface
    def tab_clicked(self, _tab_id: str) -> None:
        pass  # the shade covers the tabs; nothing to switch to while editing

    def dispose(self) -> None:
        if self._popover is not None:
            self._popover.close()
            self._popover = None
        if self._library is not None:
            self._library.hide()
            self._library.deleteLater()
            self._library = None
        self.shade.dispose()
        self.shade = None  # delayed place() calls find the edit over
        self.panel.hide()
        self.panel.deleteLater()
        self.bar.set_collapsed(self._collapsed)

    def finish(self, save: bool) -> None:
        data = model.to_dict(self.layout) if save else None
        self.dispose()
        self._on_finish(data)

    # Model
    def _group(self):
        return next((g for g in self.tab.groups if g.id == self.group_id), None)

    def _item(self, command_id: str):
        return next((i for i in self._group().items if i.command == command_id), None)

    def group_widget(self):
        page = self.bar.body.currentWidget()
        return page.group(self.group_id) if hasattr(page, "group") else None

    def selected_button(self):
        group = self.group_widget()
        if group is None or not self.selected:
            return None
        return next((b for b in group.command_buttons if b.command_id == self.selected and b.isVisible()), None)

    # Building
    def _rebuild(self) -> None:
        self._render(self.tab, self.group_id)
        group = self._group()
        self.panel.list.set_rows([i.command for i in group.items if not i.pinned])
        self.panel.collapse.setCurrentIndex(max(0, self.panel.collapse.findData(group.collapse)))
        self.panel.undo.setEnabled(bool(self._undo))
        self.place()
        # The page fits its groups once it is laid out.
        QtCore.QTimer.singleShot(0, self.place)
        QtCore.QTimer.singleShot(50, self.place)

    def place(self) -> None:
        widget = self.group_widget()
        mw = self.bar.window()
        if widget is None or self.shade is None:
            return
        group = QtCore.QRect(widget.mapTo(mw, QtCore.QPoint(0, 0)), widget.size())
        self.panel.adjustSize()
        width = max(PANEL_MIN_WIDTH, group.width(), self.panel.sizeHint().width())
        height = self.panel.heightForWidth(width) if self.panel.hasHeightForWidth() else self.panel.sizeHint().height()
        height = max(height, self.panel.sizeHint().height())
        x = max(MARGIN * 2, min(group.left(), mw.width() - width - MARGIN * 2))
        panel = QtCore.QRect(x, group.bottom() + 1 + MARGIN, width, height)
        self.panel.setGeometry(panel)
        self.shade.set_rects(group, panel)
        # FreeCAD raises its overlay panels now and then; stay above them.
        self.shade.raise_()
        self.panel.raise_()

    def change(self, apply) -> None:
        """Applies one change to the working copy, undoable."""
        self._undo.append(model.to_dict(self.layout))
        apply()
        self._rebuild()

    def set_collapse(self, mode: str) -> None:
        self.change(lambda: setattr(self._group(), "collapse", mode))

    def undo(self) -> None:
        if not self._undo:
            return
        self.layout = model.parse(self._undo.pop())
        self.tab = next(t for t in self.layout.tabs + self.layout.context_tabs if t.id == self.tab.id)
        self._rebuild()

    # Changes
    def move(self, command_id: str, pinned: bool, anchor: str = "", after: bool = True) -> None:
        """Puts the command into the ribbon part (pinned) or the menu, next to
        anchor; a command not yet in the group is added."""
        item = self._item(command_id)
        if anchor == command_id and item is not None and item.pinned == pinned:
            return

        def apply():
            group = self._group()
            moved = self._item(command_id)
            if moved is None:
                moved = model.Item(command=command_id, pinned=pinned)
            else:
                group.items.remove(moved)
            if pinned and not moved.pinned and not moved.size:
                # Same size as the commands already in the ribbon.
                moved.size = next((i.size for i in group.items if i.pinned and i.size), None)
            moved.pinned = pinned
            near = next((i for i in group.items if i.command == anchor and i.pinned == pinned), None)
            if near is not None:
                index = group.items.index(near) + (1 if after else 0)
            elif pinned:
                index = max([n + 1 for n, i in enumerate(group.items) if i.pinned] + [0])
            else:
                index = len(group.items)
            group.items.insert(index, moved)
        self.change(apply)
        self.selected = command_id
        self.shade.update()

    def _remove(self, command_id: str) -> None:
        self.change(lambda: self._group().items.remove(self._item(command_id)))
        self.selected = ""

    def add_to_target(self, command_id: str) -> None:
        if self._item(command_id) is None:
            self.move(command_id, False)
        else:
            self.selected = command_id
            self.panel.list.update()

    # Clicks
    def select(self, command_id: str) -> None:
        """Marks the command (the one right-clicked to start the edit)."""
        self.selected = command_id
        self.shade.update()
        self.panel.list.update()

    def clicked(self, command_id: str, rect) -> None:
        item = self._item(command_id)
        if item is None:
            return
        self.select(command_id)
        if rect is None:
            global_rect = self.panel.list.row_rect_global(command_id)
        else:
            mw = self.bar.window()
            global_rect = QtCore.QRect(mw.mapToGlobal(rect.topLeft()), rect.size())
        pop = _Popover(command_text(command_id), self.bar)
        if item.pinned:
            pop.size_combo(item.size, lambda size: self.change(lambda: setattr(self._item(command_id), "size", size)))
        pop.check(translate("Show in the ribbon"), item.pinned, lambda on: self.move(command_id, on),
                  translate("Otherwise the command is only in the group menu"))
        pop.button(translate("Remove from group"), lambda: self._remove(command_id))
        if self._popover is not None:
            self._popover.close()
        self._popover = pop
        pop.show_below(global_rect)

    def open_library(self) -> None:
        if self._library is None:
            self._library = _Library(self, self.bar.window())
            self._library.setStyleSheet(self.bar.styleSheet())
        self._library.open_for(self.title)
        self._library.raise_()
