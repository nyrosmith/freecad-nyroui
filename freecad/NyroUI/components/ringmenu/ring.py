# SPDX-License-Identifier: MIT
"""The radial menu widget.

Items are arranged clockwise starting at the top. The item in the direction
of the mouse is highlighted, so a quick flick plus click (or releasing the
trigger key) selects it. The center closes the menu or, in a submenu, goes
back one level.
"""

import math
from dataclasses import dataclass, field
from typing import Optional

from PySide import QtCore, QtGui, QtWidgets

from ...core.palette import Colors

ITEM_RADIUS = 108
CENTER_RADIUS = 28
CHIP_HEIGHT = 30
CHIP_MAX_WIDTH = 180
ICON_SIZE = 20
MARGIN = 12
FLICK_DISTANCE = 12
CHIP_PAD_LEFT = 10
CHIP_GAP = 6
CHIP_PAD_RIGHT = 12


@dataclass
class Entry:
    text: str
    icon: QtGui.QIcon
    action: Optional[QtGui.QAction] = None
    children: list = field(default_factory=list)

    @property
    def enabled(self) -> bool:
        if self.action is not None:
            return self.action.isEnabled()
        return any(child.enabled for child in self.children)


class RingMenu(QtWidgets.QWidget):
    closed = QtCore.Signal()

    def __init__(self, title: str, entries: list, colors: Colors, trigger_key: int = 0):
        flags = (QtCore.Qt.WindowType.Popup | QtCore.Qt.WindowType.FramelessWindowHint
                 | QtCore.Qt.WindowType.NoDropShadowWindowHint)
        super().__init__(None, flags)
        self.setObjectName("NyroUIRingMenu")
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setMouseTracking(True)
        self._colors = colors
        self._trigger_key = trigger_key
        self._stack = [(title, entries)]
        self._hover = -1
        self._origin = QtCore.QPoint()
        self._moved = False
        self._font = QtGui.QFont(self.font())
        half = ITEM_RADIUS + CHIP_MAX_WIDTH + MARGIN
        self.setFixedSize(2 * half, 2 * half)

    # Showing --------------------------------------------------------------

    def popup_at(self, global_pos: QtCore.QPoint) -> None:
        screen = QtGui.QGuiApplication.screenAt(global_pos) or QtGui.QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        top_left = global_pos - QtCore.QPoint(self.width() // 2, self.height() // 2)
        top_left.setX(max(area.left(), min(top_left.x(), area.right() - self.width())))
        top_left.setY(max(area.top(), min(top_left.y(), area.bottom() - self.height())))
        self.move(top_left)
        self._update_mask()
        self._origin = global_pos - top_left
        self.show()
        self.activateWindow()
        self.setFocus()

    def _update_mask(self) -> None:
        """Restricts the window to the ring and the chips.

        Without a compositing window manager, translucent windows are drawn
        with a black background; the mask keeps the corners transparent there.
        """
        center = self._center()
        radius = ITEM_RADIUS + 9
        region = QtGui.QRegion(int(center.x() - radius), int(center.y() - radius),
                               2 * radius, 2 * radius, QtGui.QRegion.RegionType.Ellipse)
        for index in range(len(self._entries)):
            path = QtGui.QPainterPath()
            path.addRoundedRect(self._chip_rect(index).adjusted(-1, -1, 1, 1), CHIP_HEIGHT / 2 + 1, CHIP_HEIGHT / 2 + 1)
            region = region.united(QtGui.QRegion(path.toFillPolygon().toPolygon()))
        self.setMask(region)

    # Geometry ---------------------------------------------------------------

    @property
    def _entries(self) -> list:
        return self._stack[-1][1]

    @property
    def _title(self) -> str:
        return self._stack[-1][0]

    def _center(self) -> QtCore.QPointF:
        return QtCore.QPointF(self.width() / 2, self.height() / 2)

    def _angle(self, index: int) -> float:
        return -math.pi / 2 + 2 * math.pi * index / max(1, len(self._entries))

    def _chip_rect(self, index: int) -> QtCore.QRectF:
        entry = self._entries[index]
        metrics = QtGui.QFontMetrics(self._font)
        suffix = " \u203a" if entry.children else ""
        padding = CHIP_PAD_LEFT + ICON_SIZE + CHIP_GAP + CHIP_PAD_RIGHT
        text_width = min(metrics.horizontalAdvance(entry.text + suffix) + 2, CHIP_MAX_WIDTH - padding)
        width = padding + text_width
        center = self._center()
        angle = self._angle(index)
        ax = center.x() + ITEM_RADIUS * math.cos(angle)
        ay = center.y() + ITEM_RADIUS * math.sin(angle)
        # Chips on the sides grow outwards from the ring, so they never overlap.
        if math.cos(angle) > 0.35:
            left = ax - CHIP_HEIGHT / 2
        elif math.cos(angle) < -0.35:
            left = ax + CHIP_HEIGHT / 2 - width
        else:
            left = ax - width / 2
        return QtCore.QRectF(left, ay - CHIP_HEIGHT / 2, width, CHIP_HEIGHT)

    def _index_at(self, pos: QtCore.QPointF) -> int:
        """Item in the direction of pos; -1 inside the center circle."""
        center = self._center()
        dx, dy = pos.x() - center.x(), pos.y() - center.y()
        if math.hypot(dx, dy) <= CENTER_RADIUS or not self._entries:
            return -1
        count = len(self._entries)
        angle = (math.atan2(dy, dx) + math.pi / 2) % (2 * math.pi)
        return int(round(angle / (2 * math.pi / count))) % count

    # Painting -----------------------------------------------------------------

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt API
        c = self._colors
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.setFont(self._font)
        center = self._center()

        ring = QtGui.QColor(c.window)
        ring.setAlpha(215)
        painter.setPen(QtGui.QPen(c.border, 1))
        painter.setBrush(ring)
        painter.drawEllipse(center, ITEM_RADIUS + 8, ITEM_RADIUS + 8)

        if self._hover >= 0:
            pen = QtGui.QPen(c.accent, 3)
            pen.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            target = self._chip_rect(self._hover).center()
            direction = target - center
            length = math.hypot(direction.x(), direction.y()) or 1
            start = center + direction * (CENTER_RADIUS / length)
            painter.drawLine(start, center + direction * ((length - CHIP_HEIGHT / 2) / length))

        for index, entry in enumerate(self._entries):
            self._paint_chip(painter, index, entry)

        painter.setPen(QtGui.QPen(c.border, 1))
        painter.setBrush(c.window)
        painter.drawEllipse(center, CENTER_RADIUS, CENTER_RADIUS)
        painter.setPen(c.muted_text)
        label = "←" if len(self._stack) > 1 else "✕"
        painter.drawText(QtCore.QRectF(center.x() - CENTER_RADIUS, center.y() - CENTER_RADIUS,
                                       2 * CENTER_RADIUS, 2 * CENTER_RADIUS),
                         QtCore.Qt.AlignmentFlag.AlignCenter, label)
        title_rect = QtCore.QRectF(0, center.y() + CENTER_RADIUS + 2, self.width(), 18)
        painter.drawText(title_rect, QtCore.Qt.AlignmentFlag.AlignHCenter, self._title)

    def _paint_chip(self, painter, index: int, entry: Entry) -> None:
        c = self._colors
        rect = self._chip_rect(index)
        hovered = index == self._hover and entry.enabled
        painter.setPen(QtGui.QPen(c.accent if hovered else c.border, 1.5 if hovered else 1))
        painter.setBrush(c.hover if hovered else c.window)
        painter.drawRoundedRect(rect, CHIP_HEIGHT / 2, CHIP_HEIGHT / 2)
        mode = QtGui.QIcon.Mode.Normal if entry.enabled else QtGui.QIcon.Mode.Disabled
        icon_rect = QtCore.QRect(int(rect.left() + CHIP_PAD_LEFT), int(rect.center().y() - ICON_SIZE / 2),
                                 ICON_SIZE, ICON_SIZE)
        entry.icon.paint(painter, icon_rect, QtCore.Qt.AlignmentFlag.AlignCenter, mode)
        text_rect = rect.adjusted(ICON_SIZE + 16, 0, -10, 0)
        metrics = QtGui.QFontMetrics(self._font)
        text = metrics.elidedText(entry.text, QtCore.Qt.TextElideMode.ElideRight, int(text_rect.width()))
        if entry.children:
            text += " ›"
        painter.setPen(c.text if entry.enabled else c.muted_text)
        painter.drawText(text_rect, QtCore.Qt.AlignmentFlag.AlignVCenter | QtCore.Qt.AlignmentFlag.AlignLeft, text)

    # Interaction ---------------------------------------------------------------------

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt API
        pos = event.position()
        if (pos - QtCore.QPointF(self._origin)).manhattanLength() > FLICK_DISTANCE:
            self._moved = True
        index = self._index_at(pos)
        if index != self._hover:
            self._hover = index
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt API
        if event.button() == QtCore.Qt.MouseButton.RightButton:
            self.close()
            return
        if event.button() != QtCore.Qt.MouseButton.LeftButton:
            return
        if not self.rect().contains(event.position().toPoint()):
            self.close()
            return
        self._choose(self._index_at(event.position()))

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt API
        if event.key() == QtCore.Qt.Key.Key_Escape:
            self.close()
        elif event.key() in (QtCore.Qt.Key.Key_Return, QtCore.Qt.Key.Key_Enter):
            self._choose(self._hover)

    def keyReleaseEvent(self, event) -> None:  # noqa: N802 - Qt API
        # Marking-menu behaviour: hold the trigger key, point, release.
        if event.isAutoRepeat() or event.key() != self._trigger_key:
            return
        if self._moved and self._hover >= 0:
            self._choose(self._hover)

    def _choose(self, index: int) -> None:
        if index < 0:
            if len(self._stack) > 1:
                self._stack.pop()
                self._hover = -1
                self._update_mask()
                self.update()
            else:
                self.close()
            return
        entry = self._entries[index]
        if not entry.enabled:
            return
        if entry.children:
            self._stack.append((entry.text, entry.children))
            self._hover = -1
            self._moved = False
            self._update_mask()
            self.update()
            return
        action = entry.action
        self.close()
        # Run after the popup is gone, so dialogs opened by the command get focus.
        QtCore.QTimer.singleShot(0, action.trigger)

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt API
        self.closed.emit()
        super().closeEvent(event)
