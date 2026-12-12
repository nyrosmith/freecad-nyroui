# SPDX-License-Identifier: MIT
"""Editable preview of one ring for the ring editor.

Shows the ring as the ring menu draws it: eight fixed places, free ones as a
dashed "+". The same rules everywhere:

- a click on a command or group selects it, nothing else; a selected group
  shows its fan. The center then shows its name with "✎ Edit" and "✕ Remove";
- "+" is a button: on a free place of the ring it adds a command or a new
  group, at the end of a fan a command;
- ✎ opens the panel of the object: which command, or name and icon of a group;
- shortcuts only: double-click = ✎, Delete = ✕, Esc = deselect, drag = move.

The preview edits the given list of RingItems in place and emits changed()
after each edit (the editor records it for undo).
"""

import math

from PySide import QtCore, QtGui, QtWidgets

from ..components.ringmenu import model
from ..core import commands, icons, palette
from ..core.i18n import translate
from .ring_popover import CommandPopover, GroupPopover, command_icon, command_text

NODE_MIME = "application/x-nyroui-ring-node"
SCALE = 1.4
RING_RADIUS = 68 * SCALE
FAN_RADIUS = 116 * SCALE
BUTTON_RADIUS = 20 * SCALE
BUTTON_GAP = 8 * SCALE
CENTER_RADIUS = 44 * SCALE  # larger than in the menu: holds name, ✎ and ✕
ICON_SIZE = int(22 * SCALE)
FAN_MAX_SPREAD = 300
DIMMED_OPACITY = 0.3
SLOTS = model.MAX_ITEMS
WARNING = "#d9822b"
ADD = "add"  # the "+" of a fan is ("fan", ADD); a free ring place is ("ring", slot)


class RingPreview(QtWidgets.QWidget):
    selection_changed = QtCore.Signal()
    changed = QtCore.Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.StrongFocus)  # Delete removes the selected button
        self.setMinimumSize(560, 470)
        self._colors = palette.current()
        self._surface = palette.elevated(self._colors)
        self._items = []
        self._title = ""
        self._open = None       # the submenu RingItem whose fan is shown
        self._selected = None   # a RingItem, ("ring", slot), ("fan", ADD) or None
        self._hover = None
        self._drop = None
        self._press = None
        self._icon_cache = {}
        self._message = ""      # shown instead of a ring, e.g. when no ring is selected
        self._read_only = False  # shows a ring that opens elsewhere: fans open, nothing changes
        self._allowed = lambda _command_id: True
        self._catalog = []      # (group title, [command ids]) offered in the popover
        self._edit_button = self._action_button("\u270e", translate("Edit"), self._edit_selected)
        self._remove_button = self._action_button("\u2715", translate("Remove"), self._remove_selected)

    # API ---------------------------------------------------------------------

    def set_message(self, text: str) -> None:
        self._items = []
        self._message = text
        self._open = None
        self._select(None)

    def set_ring(self, items: list, title: str) -> None:
        self._message = ""
        self._items = items
        self._title = title
        self._open = None
        self._select(None)

    def set_read_only(self, read_only: bool) -> None:
        self._read_only = read_only
        self.setAcceptDrops(not read_only)
        self._select(None)
        self.update()

    def selected(self):
        return self._selected

    def set_allowed(self, allowed) -> None:
        """Only commands for which allowed(command_id) is true can be added; others are marked."""
        self._allowed = allowed
        self.update()

    def set_catalog(self, catalog: list) -> None:
        self._catalog = catalog

    def _fits(self, item: model.RingItem) -> bool:
        if item.is_submenu:
            return all(self._allowed(c.command) for c in item.items)
        return self._allowed(item.command)

    def is_full(self) -> bool:
        return len(self._items) >= model.MAX_ITEMS

    def remove(self, item: model.RingItem) -> None:
        container = self._container_of(item)
        if container is None:
            return
        container.remove(item)
        if item is self._open:
            self._open = None
        self._select(None)
        self._changed()

    def refresh(self) -> None:
        self._icon_cache.clear()
        self.update()

    # Geometry -------------------------------------------------------------------

    def _center(self) -> QtCore.QPointF:
        return QtCore.QPointF(self.width() / 2, self.height() / 2)

    def _free_slots(self) -> list:
        used = {i.slot for i in self._items}
        return [s for s in range(SLOTS) if s not in used]

    def _place(self, item: model.RingItem, slot: int) -> None:
        item.slot = slot
        if item not in self._items:
            self._items.append(item)
        self._items.sort(key=lambda i: i.slot)

    def _nodes(self) -> list:
        """(item or add marker, center point, "ring"/"fan") of every button."""
        center = self._center()
        by_slot = {i.slot: i for i in self._items}
        nodes = []
        open_angle = None
        for index in range(SLOTS):
            angle = -math.pi / 2 + 2 * math.pi * index / SLOTS
            slot = by_slot.get(index, ("ring", index))
            if self._read_only and isinstance(slot, tuple):
                continue  # nothing can be added
            nodes.append((slot, _point(center, angle, RING_RADIUS), "ring"))
            if slot is self._open:
                open_angle = angle
        if self._open is not None and open_angle is not None:
            fan = list(self._open.items) + ([] if self._read_only else [("fan", ADD)])
            radius, step = _fan_layout(len(fan))
            for index, slot in enumerate(fan):
                angle = open_angle + (index - (len(fan) - 1) / 2) * step
                nodes.append((slot, _point(center, angle, radius), "fan"))
        return nodes

    def _node_at(self, pos: QtCore.QPointF):
        for node in reversed(self._nodes()):  # fan first: it is drawn on top
            if _distance(pos, node[1]) <= BUTTON_RADIUS + 3:
                return node
        return None

    def _container_of(self, item):
        if item in self._items:
            return self._items
        if self._open is not None and item in self._open.items:
            return self._open.items
        for entry in self._items:
            if entry.is_submenu and item in entry.items:
                return entry.items
        return None

    # Icons and text ------------------------------------------------------------------

    def _icon(self, item: model.RingItem) -> QtGui.QIcon:
        key = id(item), item.command, item.icon, tuple(c.command for c in item.items)
        if key not in self._icon_cache:
            self._icon_cache[key] = self._make_icon(item)
        return self._icon_cache[key]

    def _make_icon(self, item: model.RingItem) -> QtGui.QIcon:
        if item.is_submenu:
            if item.icon:
                icon = icons.node_icon(item.icon, self._colors.text)
                if not icon.isNull():
                    return icon
            return self._icon(item.items[0]) if item.items else QtGui.QIcon()
        actions = commands.actions(item.command)
        if actions and not actions[0].icon().isNull():
            return icons.command_icon(item.command, actions[0].icon(), self._colors.text)
        return command_icon(item.command) or QtGui.QIcon()

    def _text(self, slot) -> str:
        if isinstance(slot, tuple):
            return translate("Add")
        text = translate(slot.title) if slot.is_submenu else command_text(slot.command)
        if not self._fits(slot):
            text += "\n" + translate("(does not fit this ring)")
        return text

    # Painting ---------------------------------------------------------------------

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt API
        c = self._colors
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        if self._message:
            painter.setPen(c.muted_text)
            painter.drawText(self.rect().adjusted(40, 0, -40, 0),
                             QtCore.Qt.AlignmentFlag.AlignCenter | QtCore.Qt.TextFlag.TextWordWrap, self._message)
            return
        center = self._center()
        painter.setPen(QtGui.QPen(c.border, 1))
        painter.setBrush(self._surface)
        painter.drawEllipse(center, CENTER_RADIUS, CENTER_RADIUS)
        for slot, point, where in self._nodes():
            dimmed = (self._open is not None and where == "ring" and slot is not self._open
                      and slot is not self._hover and slot is not self._selected)
            self._paint_node(painter, slot, point, dimmed)
        self._paint_label(painter, center)
        if not self._items:
            painter.setPen(c.muted_text)
            top = center.y() + FAN_RADIUS + BUTTON_RADIUS
            painter.drawText(QtCore.QRectF(0, top, self.width(), self.height() - top),
                             QtCore.Qt.AlignmentFlag.AlignHCenter | QtCore.Qt.AlignmentFlag.AlignTop,
                             translate("Click a “+” to add a command or a group."))

    def _paint_node(self, painter, slot, point: QtCore.QPointF, dimmed: bool) -> None:
        c = self._colors
        is_add = isinstance(slot, tuple)
        selected = slot is self._selected or (is_add and slot == self._selected)
        target = slot is self._drop or (is_add and slot == self._drop)
        hovered = slot is self._hover or (is_add and slot == self._hover)
        if is_add:
            idle = palette.mix(c.muted_text, self._surface, 0.6) if dimmed else c.muted_text
            pen = QtGui.QPen(c.accent if (target or selected or hovered) else idle, 2 if target else 1.2)
            pen.setStyle(QtCore.Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.setBrush(QtCore.Qt.BrushStyle.NoBrush if not target else palette.mix(self._surface, c.accent, 0.2))
            painter.drawEllipse(point, BUTTON_RADIUS - 1, BUTTON_RADIUS - 1)
            painter.setPen(QtGui.QPen(c.accent if (target or selected) else idle, 1.6))
            arm = BUTTON_RADIUS * 0.35
            painter.drawLine(QtCore.QPointF(point.x() - arm, point.y()), QtCore.QPointF(point.x() + arm, point.y()))
            painter.drawLine(QtCore.QPointF(point.x(), point.y() - arm), QtCore.QPointF(point.x(), point.y() + arm))
            return
        active = selected or target or slot is self._open or hovered
        border = palette.mix(c.border, self._surface, 0.6) if dimmed else c.border
        painter.setPen(QtGui.QPen(c.accent if active else border, 2 if (selected or target) else 1))
        painter.setBrush(palette.mix(self._surface, c.accent, 0.22) if active else self._surface)
        painter.drawEllipse(point, BUTTON_RADIUS, BUTTON_RADIUS)
        rect = QtCore.QRect(int(point.x() - ICON_SIZE / 2), int(point.y() - ICON_SIZE / 2), ICON_SIZE, ICON_SIZE)
        painter.setOpacity(DIMMED_OPACITY if dimmed else 1.0)
        self._icon(slot).paint(painter, rect)
        painter.setOpacity(1.0)
        if not self._fits(slot):
            # A command of another workbench, e.g. from an older layout: mark it, removing is up to the user.
            badge = QtCore.QPointF(point.x() + BUTTON_RADIUS * 0.7, point.y() - BUTTON_RADIUS * 0.7)
            painter.setPen(QtGui.QPen(self._surface, 1.5))
            painter.setBrush(QtGui.QColor(WARNING))
            painter.drawEllipse(badge, 6, 6)
            painter.setPen(QtGui.QPen(QtGui.QColor("white"), 1.6))
            painter.drawLine(QtCore.QPointF(badge.x(), badge.y() - 3), QtCore.QPointF(badge.x(), badge.y() + 0.5))
            painter.drawPoint(QtCore.QPointF(badge.x(), badge.y() + 3))
        if slot.is_submenu and slot is not self._open and self._open is None:
            painter.setPen(QtCore.Qt.PenStyle.NoPen)
            painter.setBrush(c.muted_text)
            angle = math.atan2(point.y() - self._center().y(), point.x() - self._center().x())
            for k in (-1, 0, 1):
                a = angle + math.radians(16 * k)
                distance = BUTTON_RADIUS + 6
                painter.drawEllipse(QtCore.QPointF(point.x() + distance * math.cos(a),
                                                   point.y() + distance * math.sin(a)), 2, 2)

    def _paint_label(self, painter, center: QtCore.QPointF) -> None:
        """The selected object's name above its ✎ and ✕; without selection the hovered one or the ring."""
        c = self._colors
        selected = self._selected if isinstance(self._selected, model.RingItem) else None
        slot = selected or self._hover or self._open
        text = self._text(slot) if slot is not None else self._title
        painter.setPen(c.text if slot is not None else c.muted_text)
        width = CENTER_RADIUS * 1.5
        if selected is not None:
            rect = QtCore.QRectF(center.x() - width / 2, center.y() - CENTER_RADIUS * 0.75, width, CENTER_RADIUS * 0.8)
            flags = QtCore.Qt.AlignmentFlag.AlignHCenter | QtCore.Qt.AlignmentFlag.AlignBottom
        else:
            rect = QtCore.QRectF(center.x() - width / 2, center.y() - width / 2, width, width)
            flags = QtCore.Qt.AlignmentFlag.AlignCenter
        painter.drawText(rect, flags | QtCore.Qt.TextFlag.TextWordWrap, text)

    # Mouse -----------------------------------------------------------------------------

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt API
        if event.button() == QtCore.Qt.MouseButton.LeftButton:
            self._press = (event.position(), self._node_at(event.position()))

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt API
        if self._press is not None and event.buttons() & QtCore.Qt.MouseButton.LeftButton:
            start, node = self._press
            moved = (event.position() - start).manhattanLength() >= QtWidgets.QApplication.startDragDistance()
            if moved and node is not None and not isinstance(node[0], tuple) and not self._read_only:
                self._press = None
                self._start_drag(node[0])
                return
        node = self._node_at(event.position())
        slot = node[0] if node else None
        if slot is not self._hover:
            self._hover = slot
            self.update()

    def leaveEvent(self, _event) -> None:  # noqa: N802 - Qt API
        self._hover = None
        self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt API
        if self._press is None or event.button() != QtCore.Qt.MouseButton.LeftButton:
            return
        _start, node = self._press
        self._press = None
        if self._read_only:
            # Only look: a click opens or closes a fan.
            item = node[0] if node is not None else None
            if isinstance(item, model.RingItem) and item.is_submenu and item in self._items:
                self._open = None if self._open is item else item
                self.update()
            return
        self._clicked(node)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802 - Qt API
        if self._read_only:
            return
        node = self._node_at(event.position())
        if node is not None and isinstance(node[0], model.RingItem):
            self._edit_selected()  # the first click selected it

    def contextMenuEvent(self, event) -> None:  # noqa: N802 - Qt API
        if self._read_only:
            return
        node = self._node_at(QtCore.QPointF(event.pos()))
        if node is None or not isinstance(node[0], model.RingItem):
            return
        self._clicked(node)
        menu = QtWidgets.QMenu(self)
        menu.addAction("\u270e  " + translate("Edit\u2026"), self._edit_selected)
        menu.addAction("\u2715  " + translate("Remove"), self._remove_selected)
        menu.exec(event.globalPos())

    def _clicked(self, node) -> None:
        """Selects; only a "+" acts right away, because it is a button."""
        if node is None:
            self._open = None
            self._select(None)
            return
        slot, _point_, where = node
        if where == "ring":
            self._open = slot if isinstance(slot, model.RingItem) and slot.is_submenu else None
        self._select(slot)
        if isinstance(slot, tuple):
            self._show_add(slot)

    # Actions ------------------------------------------------------------------------

    def _action_button(self, text: str, tooltip: str, slot) -> QtWidgets.QToolButton:
        button = QtWidgets.QToolButton(self)
        button.setText(text)
        button.setToolTip(tooltip)
        button.setAutoRaise(True)
        button.setFixedSize(28, 28)
        button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        button.clicked.connect(slot)
        button.hide()
        return button

    def _place_actions(self) -> None:
        show = isinstance(self._selected, model.RingItem) and not self._message
        for button in (self._edit_button, self._remove_button):
            button.setVisible(show)
        if show:
            center = self._center()
            y = int(center.y() + 4)
            self._edit_button.move(int(center.x()) - 30, y)
            self._remove_button.move(int(center.x()) + 2, y)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt API
        super().resizeEvent(event)
        self._place_actions()

    def _edit_selected(self) -> None:
        item = self._selected
        if not isinstance(item, model.RingItem):
            return
        if item.is_submenu:
            self._show_group(item)
            return
        popover = CommandPopover(self, translate("Replace “%s” with") % command_text(item.command),
                                 self._catalog, offer_group=False)
        popover.chosen.connect(lambda command_id: self._replace(item, command_id))
        popover.show_beside(*self._beside(item))

    def _remove_selected(self) -> None:
        if isinstance(self._selected, model.RingItem):
            self.remove(self._selected)

    def _show_add(self, slot) -> None:
        if slot[0] == "fan":
            title = translate("Add to “%s”") % translate(self._open.title)
        else:
            title = translate("Add here")
        popover = CommandPopover(self, title, self._catalog, offer_group=slot[0] == "ring")
        popover.chosen.connect(lambda command_id: self._add(slot, command_id))
        popover.new_group.connect(lambda: self._new_group(slot))
        popover.show_beside(*self._beside(slot))

    def _show_group(self, group: model.RingItem, focus_name: bool = False) -> None:
        popover = GroupPopover(self, translate(group.title), group.icon, focus_name)
        popover.renamed.connect(lambda text: self._rename(group, text))
        popover.icon_chosen.connect(lambda value: self._set_icon(group, value))
        popover.show_beside(*self._beside(group))

    def _beside(self, slot):
        """(global point, offset, right side) for a panel beside the ring (or the open fan),
        at the height of slot's button, so that no button is covered."""
        center = self._center()
        reach = RING_RADIUS + BUTTON_RADIUS
        if self._open is not None:
            reach = max(reach, _fan_layout(len(self._open.items) + 1)[0] + BUTTON_RADIUS)
        for entry, point, _where in self._nodes():
            if entry is slot or (isinstance(slot, tuple) and entry == slot):
                right = point.x() >= center.x()
                return self.mapToGlobal(QtCore.QPoint(int(center.x()), int(point.y()))), reach, right
        return self.mapToGlobal(center.toPoint()), reach, True

    # Edits -----------------------------------------------------------------------------

    def _add(self, slot, command_id: str) -> None:
        entry = model.RingItem(command=command_id)
        if slot[0] == "fan":
            self._open.items.append(entry)
        else:
            self._place(entry, slot[1])
        self._select(entry)
        self._changed()

    def _replace(self, item: model.RingItem, command_id: str) -> None:
        item.command = command_id
        self._changed()

    def _new_group(self, slot) -> None:
        group = model.RingItem(title=translate("Favorites"), icon="star")
        self._place(group, slot[1])
        self._open = group
        self._select(group)
        self._changed()
        self._show_group(group, focus_name=True)

    def _rename(self, item: model.RingItem, text: str) -> None:
        item.title = text
        self._changed()

    def _set_icon(self, item: model.RingItem, value) -> None:
        if value is None:
            value, _filter = QtWidgets.QFileDialog.getOpenFileName(
                self, translate("Choose an SVG file"), "", translate("SVG images (*.svg)"))
            if not value:
                return
        item.icon = value
        self._changed()

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt API
        if self._read_only:
            super().keyPressEvent(event)
            return
        if event.key() in (QtCore.Qt.Key.Key_Delete, QtCore.Qt.Key.Key_Backspace):
            self._remove_selected()
            return
        if event.key() == QtCore.Qt.Key.Key_Escape and (self._open is not None or self._selected is not None):
            self._open = None
            self._select(None)
            return
        super().keyPressEvent(event)

    def _select(self, slot) -> None:
        self._selected = slot
        self._place_actions()
        self.selection_changed.emit()
        self.update()

    def _changed(self) -> None:
        self._icon_cache.clear()
        self.changed.emit()
        self.update()

    # Drag and drop -------------------------------------------------------------------------

    def _start_drag(self, item: model.RingItem) -> None:
        self._dragged = item
        data = QtCore.QMimeData()
        data.setData(NODE_MIME, b"node")
        drag = QtGui.QDrag(self)
        drag.setMimeData(data)
        pixmap = self._icon(item).pixmap(ICON_SIZE, ICON_SIZE)
        if not pixmap.isNull():
            drag.setPixmap(pixmap)
        drag.exec(QtCore.Qt.DropAction.MoveAction)
        self._dragged = None

    def _accepts(self, event) -> bool:
        return event.mimeData().hasFormat(NODE_MIME) and getattr(self, "_dragged", None) is not None

    def dragEnterEvent(self, event) -> None:  # noqa: N802 - Qt API
        if self._accepts(event):
            event.acceptProposedAction()

    def dragMoveEvent(self, event) -> None:  # noqa: N802 - Qt API
        if not self._accepts(event):
            return
        node = self._node_at(event.position())
        target = node[0] if node and self._drop_allowed(event, node) else None
        if target is not self._drop:
            self._drop = target
            self.update()
        if target is not None:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, _event) -> None:  # noqa: N802 - Qt API
        self._drop = None
        self.update()

    def _drop_allowed(self, _event, node) -> bool:
        slot, _point_, where = node
        dragged = self._dragged
        if slot is dragged:
            return False
        if dragged.is_submenu and where == "fan":
            return False  # only two levels
        if where == "ring" and dragged not in self._items and not isinstance(slot, tuple) \
                and not slot.is_submenu and dragged.is_submenu:
            return False
        return True

    def dropEvent(self, event) -> None:  # noqa: N802 - Qt API
        node = self._node_at(event.position())
        self._drop = None
        if node is None or not self._drop_allowed(event, node):
            self.update()
            return
        self._drop_node(self._dragged, node)
        event.acceptProposedAction()
        self._changed()

    def _drop_node(self, item: model.RingItem, node) -> None:
        slot, _point_, where = node
        source = self._container_of(item)
        from_ring = source is self._items
        if where == "fan":
            fan = self._open.items
            index = len(fan) if isinstance(slot, tuple) else fan.index(slot)
            if source is fan and fan.index(item) < index:
                index -= 1
            source.remove(item)
            item.slot = None
            fan.insert(index, item)
        elif isinstance(slot, tuple):
            # A free place: the button moves there, the others stay where they are.
            if not from_ring:
                source.remove(item)
            self._place(item, slot[1])
        elif slot.is_submenu and not item.is_submenu and not from_ring:
            source.remove(item)
            slot.items.append(item)
            self._open = slot
        elif from_ring:
            # Another button of the ring: the two swap places.
            item.slot, slot.slot = slot.slot, item.slot
            self._items.sort(key=lambda i: i.slot)
        else:
            # A command of a fan onto a ring button: they swap, the ring button goes into the fan.
            source[source.index(item)] = slot
            self._items[self._items.index(slot)] = item
            item.slot, slot.slot = slot.slot, None
        self._select(item)


def _point(center: QtCore.QPointF, angle: float, radius: float) -> QtCore.QPointF:
    return QtCore.QPointF(center.x() + radius * math.cos(angle), center.y() + radius * math.sin(angle))


def _distance(a: QtCore.QPointF, b: QtCore.QPointF) -> float:
    return math.hypot(a.x() - b.x(), a.y() - b.y())


def _fan_layout(count: int):
    """(radius, angular step) of a fan with count buttons; as in the ring menu."""
    step = 2 * math.asin((BUTTON_RADIUS + BUTTON_GAP / 2) / FAN_RADIUS)
    max_step = math.radians(FAN_MAX_SPREAD) / max(1, count - 1)
    if step <= max_step:
        return FAN_RADIUS, step
    return (BUTTON_RADIUS + BUTTON_GAP / 2) / math.sin(max_step / 2), max_step
