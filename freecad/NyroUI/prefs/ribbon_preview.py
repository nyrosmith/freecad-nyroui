# SPDX-License-Identifier: MIT
"""Live preview of one ribbon tab for the layout editor.

Shows the tab with the real ribbon widgets, as it would look with the edited
layout. A transparent shield on top takes all mouse input, so clicks select
groups and commands instead of running them, and draws the selection frame.
Dragging a command moves it within or between groups; dragging a group (by its
title or free space) moves it between the other groups.
"""

from PySide import QtCore, QtGui, QtWidgets

from ..components.ribbon import widgets
from ..components.ribbon.buttons import CommandButton
from ..core import commands, palette, settings

FRAME_WIDTH = 2
FRAME_RADIUS = 5
DROP_LINE = 3


class _Shield(QtWidgets.QWidget):
    """Covers the preview page: hit-testing and the selection frame."""

    def __init__(self, preview):
        super().__init__(preview)
        self._preview = preview
        self.setMouseTracking(True)
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)

        self._press = None  # (position, group id, command id) while the button is down
        self._dragging = False
        self.drop = None  # (target, indicator rect) during a drag

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt API
        if event.button() != QtCore.Qt.MouseButton.LeftButton:
            return
        pos = event.position().toPoint()
        group_id, command_id = self._preview.target_at(pos)
        self._press = (pos, group_id, command_id) if group_id else None
        self._dragging = False
        if group_id:
            self._preview.picked.emit(group_id, command_id)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt API
        pos = event.position().toPoint()
        if self._press is None:
            group_id, command_id = self._preview.target_at(pos)
            self.setToolTip(self._preview.tooltip_for(group_id, command_id))
            return
        start, group_id, command_id = self._press
        if not self._dragging:
            if (pos - start).manhattanLength() < QtWidgets.QApplication.startDragDistance():
                return
            self._dragging = True
            self.setCursor(QtCore.Qt.CursorShape.ClosedHandCursor)
            QtWidgets.QToolTip.hideText()
        if command_id:
            self.drop = self._preview.command_drop_at(pos, command_id)
        else:
            self.drop = self._preview.group_drop_at(pos, group_id)
        self.update()

    def mouseReleaseEvent(self, _event) -> None:  # noqa: N802 - Qt API
        press, drop, dragging = self._press, self.drop, self._dragging
        self._press, self.drop, self._dragging = None, None, False
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.update()
        if not dragging or press is None or drop is None:
            return
        _start, group_id, command_id = press
        target = drop[0]
        if command_id:
            self._preview.command_moved.emit(group_id, command_id, *target)
        else:
            self._preview.group_moved.emit(group_id, target)

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt API
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        accent = palette.strong_accent(self._preview.colors)
        if self.drop is not None:
            painter.setPen(QtCore.Qt.PenStyle.NoPen)
            painter.setBrush(accent)
            painter.drawRoundedRect(QtCore.QRectF(self.drop[1]), DROP_LINE / 2, DROP_LINE / 2)
        rect = self._preview.selection_rect()
        if rect is None:
            return
        pen = QtGui.QPen(accent, FRAME_WIDTH)
        painter.setPen(pen)
        fill = QtGui.QColor(accent)
        fill.setAlphaF(0.12)
        painter.setBrush(fill)
        inset = FRAME_WIDTH / 2
        painter.drawRoundedRect(QtCore.QRectF(rect).adjusted(inset, inset, -inset, -inset),
                                FRAME_RADIUS, FRAME_RADIUS)


class RibbonPreview(QtWidgets.QFrame):
    """picked(group id, command id or "") when a group or command is clicked.
    command_moved(from group, command, to group, anchor command or "", after):
    insert next to the anchor, or at the end of the group without one.
    group_moved(group id, id of the group to insert before or "" for the end)."""

    picked = QtCore.Signal(str, str)
    command_moved = QtCore.Signal(str, str, str, str, bool)
    group_moved = QtCore.Signal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.colors = palette.current()
        # The ribbon stylesheet is scoped to #NyroUIRibbon.
        self.setObjectName("NyroUIRibbon")
        self.setStyleSheet(widgets.stylesheet(self.colors))
        self.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self._layout = QtWidgets.QVBoxLayout(self)
        self._layout.setContentsMargins(0, 4, 0, 0)
        self._page = None
        self._tab = None
        self._selection = ("", "")
        self._titles = {}
        self._shield = _Shield(self)

    def show_tab(self, tab) -> None:
        """Rebuild the preview for a tab of the edited layout (None: empty)."""
        self._dispose_page()
        self._tab = tab
        self._titles = {}
        if tab is None:
            return
        commands.ensure_loaded(tab.required_workbenches())
        groups = widgets.build_groups(tab, settings.button_size(), settings.show_labels(), self.colors)
        self._titles = {g.group_id: g.title for g in groups}
        self._page = widgets.RibbonPage(groups, self.colors, settings.show_unpinned(), self)
        self._layout.addWidget(self._page)
        self.setFixedHeight(self._page.sizeHint().height() + self._layout.contentsMargins().top())
        self._shield.raise_()
        self._refresh_shield()

    def select(self, group_id: str, command_id: str) -> None:
        self._selection = (group_id or "", command_id or "")
        self._shield.update()

    def dispose(self) -> None:
        self._dispose_page()

    def _dispose_page(self) -> None:
        if self._page is None:
            return
        for button in self._page.findChildren(CommandButton):
            button.disconnect_actions()
        self._layout.removeWidget(self._page)
        self._page.hide()
        self._page.deleteLater()
        self._page = None

    # Geometry ---------------------------------------------------------------------

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt API
        super().resizeEvent(event)
        self._refresh_shield()

    def _refresh_shield(self) -> None:
        self._shield.setGeometry(self.rect())
        # The page fits its groups on resize, which may create new buttons;
        # freeze and frame them after that.
        QtCore.QTimer.singleShot(0, self._freeze)

    def _freeze(self) -> None:
        """Show every command as available: the preview is about the layout,
        not about what can be run right now, and the shield blocks all input."""
        if self._page is not None:
            for button in self._page.findChildren(CommandButton):
                button.disconnect_actions()
                button.setEnabled(True)
        self._shield.update()

    def _groups(self) -> list:
        if self._page is None:
            return []
        return [g for g in self._page.findChildren(widgets.RibbonGroup) if g.isVisible()]

    def _rect_of(self, widget) -> QtCore.QRect:
        return QtCore.QRect(widget.mapTo(self, QtCore.QPoint(0, 0)), widget.size())

    def target_at(self, pos: QtCore.QPoint) -> tuple:
        for group in self._groups():
            if not self._rect_of(group).contains(pos):
                continue
            for button in group.findChildren(CommandButton):
                if button.isVisible() and self._rect_of(button).contains(pos):
                    return group.group_id, button.command_id
            return group.group_id, ""
        return "", ""

    def selection_rect(self):
        group_id, command_id = self._selection
        group = next((g for g in self._groups() if g.group_id == group_id), None)
        if group is None:
            return None
        if command_id:
            button = next((b for b in group.findChildren(CommandButton)
                           if b.isVisible() and b.command_id == command_id), None)
            if button is not None:
                return self._rect_of(button).adjusted(-1, -1, 1, 1)
        return self._rect_of(group).adjusted(-2, 0, 2, 0)

    # Drop targets -------------------------------------------------------------------

    def _ordered_groups(self) -> list:
        return sorted(self._groups(), key=lambda g: self._rect_of(g).left())

    def _line(self, x: int, top: int, height: int) -> QtCore.QRect:
        return QtCore.QRect(x - DROP_LINE // 2, top, DROP_LINE, height)

    def command_drop_at(self, pos: QtCore.QPoint, command_id: str):
        """((to group, anchor command, after), indicator rect) for a command dragged to pos."""
        groups = self._ordered_groups()
        if not groups:
            return None
        group = next((g for g in groups if pos.x() <= self._rect_of(g).right()), groups[-1])
        area = self._rect_of(group)
        buttons = [b for b in group.findChildren(CommandButton) if b.isVisible()]
        if not buttons:
            return (group.group_id, "", True), self._line(area.right() - 2, area.top() + 4, area.height() - 8)
        rects = {b: self._rect_of(b) for b in buttons}
        over = next((b for b in buttons if rects[b].contains(pos)), None)
        if over is None:  # nearest button of the group
            over = min(buttons, key=lambda b: (rects[b].center() - pos).manhattanLength())
        rect = rects[over]
        stacked = rect.height() < area.height() / 2  # small buttons in rows
        if stacked:
            after = pos.y() > rect.center().y()
            y = rect.bottom() + 1 if after else rect.top()
            line = QtCore.QRect(rect.left(), y - DROP_LINE // 2, rect.width(), DROP_LINE)
        else:
            after = pos.x() > rect.center().x()
            line = self._line(rect.right() + 1 if after else rect.left(), rect.top(), rect.height())
        if over.command_id == command_id:
            return None
        return (group.group_id, over.command_id, after), line

    def group_drop_at(self, pos: QtCore.QPoint, group_id: str):
        """(id of the group to insert before or "", indicator rect) for a dragged group."""
        groups = self._ordered_groups()
        if not groups:
            return None
        before = next((g for g in groups if pos.x() < self._rect_of(g).center().x()), None)
        ids = [g.group_id for g in groups]
        index = ids.index(group_id) if group_id in ids else -1
        target = before.group_id if before is not None else ""
        # Dropping right before or after itself changes nothing.
        if target == group_id or (index >= 0 and target == (ids[index + 1] if index + 1 < len(ids) else "")):
            return None
        last = self._rect_of(groups[-1])
        x = self._rect_of(before).left() - 2 if before is not None else last.right() + 2
        return target, self._line(x, last.top() + 2, last.height() - 4)

    def tooltip_for(self, group_id: str, command_id: str) -> str:
        if command_id:
            return commands.clean_text(commands.actions(command_id)[0].text()) if commands.actions(command_id) else ""
        return self._titles.get(group_id, "")
