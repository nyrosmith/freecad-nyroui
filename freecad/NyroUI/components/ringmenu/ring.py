# SPDX-License-Identifier: MIT
"""The radial menu widget.

Round icon buttons are arranged clockwise starting at the top, close to the
mouse. The center shows the name of the button under the mouse, or the
title of the ring. Only a click on a button (or releasing the trigger key
over one) runs it.

A button with a second level carries three small dots on its outer side. A
click on it opens its entries as a fan on an outer circle, centered on the
button's direction; the inner ring stays visible. A click on the center or on
empty space, Esc or Backspace close the fan, or the menu if no fan is open.
A click outside closes the whole menu. A right click reports what is under
the mouse (a button, a free place or the center) through context_requested;
the button stays highlighted until hold(None).
"""

import math
from dataclasses import dataclass, field
from typing import Optional

from PySide import QtCore, QtGui, QtWidgets

from ...core.palette import Colors, elevated, mix

RING_RADIUS = 68      # from the center to the middle of a button
FAN_RADIUS = 116      # the same for the buttons of an open fan
BUTTON_RADIUS = 20
BUTTON_GAP = 8        # between neighbouring buttons of a fan
FAN_MAX_SPREAD = 300  # degrees; larger fans move outwards instead
ICON_SIZE = 22
CENTER_RADIUS = 40    # disc behind the name in the center
HIT_SLACK = 3         # a click this close to a button still hits it
DOT_RADIUS = 2
DOT_DISTANCE = BUTTON_RADIUS + 6   # from the middle of the button
DOT_SPACING = 16      # degrees between the three dots, seen from the button
MARGIN = 4
LABEL_LINES = 3
DIMMED_OPACITY = 0.3  # icons of the other ring buttons while a fan is open
SLOTS = 8             # fixed places of the ring, clockwise from the top
PLACEHOLDER_RADIUS = 3  # marks a free place, so the places stay recognisable


@dataclass
class Entry:
    text: str
    icon: QtGui.QIcon
    action: Optional[QtGui.QAction] = None
    children: list = field(default_factory=list)
    slot: int = -1  # fixed place in the ring (0 = top); -1: spread evenly
    ref: object = None  # what the entry was made from (the ring item), for quick edits

    @property
    def enabled(self) -> bool:
        if self.action is not None:
            return self.action.isEnabled()
        return any(child.enabled for child in self.children)


class RingMenu(QtWidgets.QWidget):
    """context_requested(target, global position): target is ("ring", index),
    ("fan", index), ("free", slot) or None (the center or empty space)."""

    closed = QtCore.Signal()
    context_requested = QtCore.Signal(object, QtCore.QPoint)

    def __init__(self, title: str, entries: list, colors: Colors, trigger_key: int = 0):
        flags = (QtCore.Qt.WindowType.Popup | QtCore.Qt.WindowType.FramelessWindowHint
                 | QtCore.Qt.WindowType.NoDropShadowWindowHint)
        super().__init__(None, flags)
        self.setObjectName("NyroUIRingMenu")
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setMouseTracking(True)
        self._colors = colors
        self._surface = elevated(colors)
        self._trigger_key = trigger_key
        self._title = title
        self._entries = entries
        self._open = -1             # index of the ring button whose fan is open
        self._hover = None          # ("ring", index), ("fan", index) or None
        self._held = None           # target of an open context menu: stays highlighted
        # Room for the widest fan, so it never ends up off screen: near a
        # screen edge the whole menu moves inwards instead.
        reach = RING_RADIUS + BUTTON_RADIUS
        for entry in entries:
            if entry.children:
                reach = max(reach, _fan_layout(len(_fan_entries(entry)))[0] + BUTTON_RADIUS)
        half = reach + MARGIN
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
        self.show()
        self.activateWindow()
        self.setFocus()

    def _update_mask(self) -> None:
        """Restricts the window to what is drawn.

        Without a compositing window manager, translucent windows are drawn
        with a black background; the mask keeps everything else transparent.
        """
        region = _disc(self._center(), CENTER_RADIUS + 1)
        for index, entry in enumerate(self._entries):
            region = region.united(_disc(self._ring_center(index), BUTTON_RADIUS + 1))
            if entry.children and self._open < 0:
                for dot in self._dots(index):
                    region = region.united(_disc(dot, DOT_RADIUS + 1))
        for index in range(len(self._fan())):
            region = region.united(_disc(self._fan_center(index), BUTTON_RADIUS + 1))
        for point in self._free_places():
            region = region.united(_disc(point, PLACEHOLDER_RADIUS + 1))
        self.setMask(region)

    # Geometry ---------------------------------------------------------------

    def _center(self) -> QtCore.QPointF:
        return QtCore.QPointF(self.width() / 2, self.height() / 2)

    def _ring_angle(self, index: int) -> float:
        slot = self._entries[index].slot
        if slot >= 0:
            return _slot_angle(slot)
        return -math.pi / 2 + 2 * math.pi * index / max(1, len(self._entries))

    def _free_places(self) -> list:
        """Centers of the unused fixed places."""
        used = {e.slot for e in self._entries}
        if -1 in used:
            return []
        return [self._point(_slot_angle(s), RING_RADIUS) for s in range(SLOTS) if s not in used]

    def _point(self, angle: float, radius: float) -> QtCore.QPointF:
        center = self._center()
        return QtCore.QPointF(center.x() + radius * math.cos(angle), center.y() + radius * math.sin(angle))

    def _ring_center(self, index: int) -> QtCore.QPointF:
        return self._point(self._ring_angle(index), RING_RADIUS)

    def _fan(self) -> list:
        return _fan_entries(self._entries[self._open]) if self._open >= 0 else []

    def _fan_center(self, index: int) -> QtCore.QPointF:
        count = len(self._fan())
        radius, step = _fan_layout(count)
        angle = self._ring_angle(self._open) + (index - (count - 1) / 2) * step
        return self._point(angle, radius)

    def _dots(self, index: int) -> list:
        """Three dots on the outer side of a ring button with a second level."""
        button = self._ring_center(index)
        angle = self._ring_angle(index)
        dots = []
        for k in (-1, 0, 1):
            a = angle + math.radians(k * DOT_SPACING)
            dots.append(QtCore.QPointF(button.x() + DOT_DISTANCE * math.cos(a),
                                       button.y() + DOT_DISTANCE * math.sin(a)))
        return dots

    def _hit(self, pos: QtCore.QPointF):
        """("fan", index) or ("ring", index) of the button under pos, else None."""
        for index in range(len(self._fan())):
            if _distance(pos, self._fan_center(index)) <= BUTTON_RADIUS + HIT_SLACK:
                return ("fan", index)
        for index in range(len(self._entries)):
            if _distance(pos, self._ring_center(index)) <= BUTTON_RADIUS + HIT_SLACK:
                return ("ring", index)
        return None

    def free_at(self, pos: QtCore.QPointF):
        """Slot of the free place under pos, or None."""
        used = {e.slot for e in self._entries}
        if -1 in used:
            return None
        for slot in range(SLOTS):
            if slot not in used and _distance(pos, self._point(_slot_angle(slot), RING_RADIUS)) <= BUTTON_RADIUS:
                return slot
        return None

    def entry(self, target) -> Optional[Entry]:
        return self._entry(target)

    def button_center(self, target) -> QtCore.QPoint:
        """Global position of a target's button (of the center for None)."""
        if target is None:
            point = self._center()
        elif target[0] == "fan":
            point = self._fan_center(target[1])
        elif target[0] == "free":
            point = self._point(_slot_angle(target[1]), RING_RADIUS)
        else:
            point = self._ring_center(target[1])
        return self.mapToGlobal(point.toPoint())

    def center_global(self) -> QtCore.QPoint:
        return self.mapToGlobal(self._center().toPoint())

    def hold(self, target) -> None:
        self._held = target
        if target is not None and target[0] != "free":
            self._hover = target
        self.update()

    def _entry(self, target) -> Optional[Entry]:
        if target is None or target[0] == "free":
            return None
        kind, index = target
        return self._fan()[index] if kind == "fan" else self._entries[index]

    # Painting -----------------------------------------------------------------

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt API
        c = self._colors
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        center = self._center()

        painter.setPen(QtGui.QPen(c.border, 1))
        painter.setBrush(self._surface)
        painter.drawEllipse(center, CENTER_RADIUS, CENTER_RADIUS)
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(mix(c.muted_text, self._surface, 0.4))
        for point in self._free_places():
            painter.drawEllipse(point, PLACEHOLDER_RADIUS, PLACEHOLDER_RADIUS)
        for index, entry in enumerate(self._entries):
            hovered = self._hover == ("ring", index)
            # With a fan open, the other ring buttons step back (still clickable).
            dimmed = self._open >= 0 and index != self._open and not hovered
            self._paint_button(painter, self._ring_center(index), entry, hovered, index == self._open, dimmed)
            if entry.children and self._open < 0:
                painter.setPen(QtCore.Qt.PenStyle.NoPen)
                painter.setBrush(c.accent if hovered and entry.enabled else c.muted_text)
                for dot in self._dots(index):
                    painter.drawEllipse(dot, DOT_RADIUS, DOT_RADIUS)
        for index, entry in enumerate(self._fan()):
            self._paint_button(painter, self._fan_center(index), entry, self._hover == ("fan", index), False)
        self._paint_label(painter, center)

    def _paint_button(self, painter, center: QtCore.QPointF, entry: Entry, hovered: bool, is_open: bool,
                      dimmed: bool = False) -> None:
        c = self._colors
        active = (hovered or is_open) and entry.enabled
        border = mix(c.border, self._surface, 0.6) if dimmed else c.border
        painter.setPen(QtGui.QPen(c.accent if active else border, 1.5 if active else 1))
        painter.setBrush(mix(self._surface, c.accent, 0.22) if active else self._surface)
        painter.drawEllipse(center, BUTTON_RADIUS, BUTTON_RADIUS)
        mode = QtGui.QIcon.Mode.Normal if entry.enabled else QtGui.QIcon.Mode.Disabled
        icon_rect = QtCore.QRect(int(center.x() - ICON_SIZE / 2), int(center.y() - ICON_SIZE / 2),
                                 ICON_SIZE, ICON_SIZE)
        # Only the icon fades: a translucent button would show black on
        # desktops without compositing.
        painter.setOpacity(DIMMED_OPACITY if dimmed else 1.0)
        entry.icon.paint(painter, icon_rect, QtCore.Qt.AlignmentFlag.AlignCenter, mode)
        painter.setOpacity(1.0)

    def _paint_label(self, painter, center: QtCore.QPointF) -> None:
        c = self._colors
        entry = self._entry(self._hover)
        if entry is None and self._open >= 0:
            entry = self._entries[self._open]
        if entry is not None:
            text = entry.text
            painter.setPen(c.text if entry.enabled else c.muted_text)
        else:
            text = self._title
            painter.setPen(c.muted_text)
        font = QtGui.QFont(self.font())
        painter.setFont(font)
        side = CENTER_RADIUS * 2 * 0.78  # largest square-ish text box inside the disc
        rect = QtCore.QRectF(center.x() - side / 2, center.y() - side / 2, side, side)
        painter.drawText(rect, QtCore.Qt.AlignmentFlag.AlignCenter | QtCore.Qt.TextFlag.TextWordWrap,
                         _fit_lines(text, QtGui.QFontMetrics(font), int(side)))

    # Interaction ---------------------------------------------------------------------

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt API
        self._set_hover(self._hit(event.position()))

    def leaveEvent(self, _event) -> None:  # noqa: N802 - Qt API
        self._set_hover(None)

    def _set_hover(self, target) -> None:
        if self._held is not None:
            return  # a context menu is open for the held button
        if target != self._hover:
            self._hover = target
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt API
        if event.button() == QtCore.Qt.MouseButton.RightButton:
            pos = event.position()
            target = self._hit(pos)
            if target is None:
                slot = self.free_at(pos)
                target = ("free", slot) if slot is not None else None
            self.hold(target if target is not None else ("free", -1))
            global_pos = event.globalPosition().toPoint()
            # After the event: the context menu runs its own event loop.
            QtCore.QTimer.singleShot(0, lambda: self.context_requested.emit(target, global_pos))
            return
        if event.button() != QtCore.Qt.MouseButton.LeftButton:
            return
        if not self.rect().contains(event.position().toPoint()):
            self.close()  # click outside the popup
            return
        target = self._hit(event.position())
        if target is not None:
            self._choose(target)
        else:
            self._back()  # center or empty space

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt API
        # Esc and Backspace close an open fan first, then the menu.
        if event.key() in (QtCore.Qt.Key.Key_Escape, QtCore.Qt.Key.Key_Backspace):
            self._back()
        elif event.key() in (QtCore.Qt.Key.Key_Return, QtCore.Qt.Key.Key_Enter) and self._hover is not None:
            self._choose(self._hover)

    def keyReleaseEvent(self, event) -> None:  # noqa: N802 - Qt API
        # Hold the trigger key, point at a button, release: runs it (or opens
        # its fan). Released anywhere else, the ring stays open for a click.
        if event.isAutoRepeat() or event.key() != self._trigger_key:
            return
        if self._hover is not None:
            self._choose(self._hover)

    def _back(self) -> None:
        if self._open >= 0:
            self._set_open(-1)
        else:
            self.close()

    def _set_open(self, index: int) -> None:
        self._open = index
        self._hover = self._hit(QtCore.QPointF(self.mapFromGlobal(QtGui.QCursor.pos())))
        self._update_mask()
        self.update()

    def _choose(self, target) -> None:
        entry = self._entry(target)
        if entry is None or not entry.enabled:
            return
        kind, index = target
        if kind == "ring" and entry.children:
            self._set_open(-1 if index == self._open else index)
            return
        action = entry.action
        self.close()
        # Run after the popup is gone, so dialogs opened by the command get focus.
        QtCore.QTimer.singleShot(0, action.trigger)

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt API
        self.closed.emit()
        super().closeEvent(event)


def _slot_angle(slot: int) -> float:
    return -math.pi / 2 + 2 * math.pi * slot / SLOTS


def _fan_entries(entry: Entry) -> list:
    """Entries of a fan. A group command inside a submenu has variants of its
    own; only two levels are shown, so they take its place in the fan."""
    result = []
    for child in entry.children:
        result.extend(child.children or [child])
    return result


def _fan_layout(count: int):
    """(radius, angular step) of a fan with count buttons."""
    step = 2 * math.asin((BUTTON_RADIUS + BUTTON_GAP / 2) / FAN_RADIUS)
    max_step = math.radians(FAN_MAX_SPREAD) / max(1, count - 1)
    if step <= max_step:
        return FAN_RADIUS, step
    # Too many entries for the spread: a larger circle keeps the buttons apart.
    return (BUTTON_RADIUS + BUTTON_GAP / 2) / math.sin(max_step / 2), max_step


def _distance(a: QtCore.QPointF, b: QtCore.QPointF) -> float:
    return math.hypot(a.x() - b.x(), a.y() - b.y())


def _disc(center: QtCore.QPointF, radius: float) -> QtGui.QRegion:
    r = int(math.ceil(radius))
    return QtGui.QRegion(int(center.x()) - r, int(center.y()) - r, 2 * r, 2 * r,
                         QtGui.QRegion.RegionType.Ellipse)


def _fit_lines(text: str, metrics: QtGui.QFontMetrics, width: int) -> str:
    """Word-wraps text into at most LABEL_LINES lines of width; the last one is elided."""
    lines, current = [], ""
    for word in text.split():
        candidate = (current + " " + word).strip()
        if current and metrics.horizontalAdvance(candidate) > width:
            lines.append(current)
            current = word
        else:
            current = candidate
    lines.append(current)
    if len(lines) > LABEL_LINES:
        lines = lines[:LABEL_LINES - 1] + [" ".join(lines[LABEL_LINES - 1:])]
    lines = [metrics.elidedText(line, QtCore.Qt.TextElideMode.ElideRight, width) for line in lines]
    return "\n".join(lines)
