# SPDX-License-Identifier: MIT
"""The timeline strip: one icon per feature and a draggable Tip marker.

The widget only draws and reports user intent through signals; the timeline
component decides what happens in FreeCAD.
"""

from PySide import QtCore, QtGui, QtWidgets

from ...core.i18n import translate
from ...core.palette import Colors

SLOT = 34
ICON = 22
HEIGHT = 38
MARKER_GRAB = 8


class TimelineStrip(QtWidgets.QWidget):
    clicked = QtCore.Signal(str)
    double_clicked = QtCore.Signal(str)
    context_requested = QtCore.Signal(str, QtCore.QPoint)
    tip_dropped = QtCore.Signal(int)  # boundary index: marker after items[boundary - 1]
    hovered = QtCore.Signal(int)  # index of the item under the mouse, -1 for none

    def __init__(self, colors: Colors, parent=None):
        super().__init__(parent)
        self.setObjectName("NyroUITimelineStrip")
        self.setMouseTracking(True)
        self.setFixedHeight(HEIGHT)
        self._colors = colors
        self._items = []
        self._icons = {}
        self._tip = -1
        self._selected = set()
        self._editing = ""
        self._drag_x = None
        self._hover = -1

    def set_items(self, items: list, icons: dict, tip: int) -> None:
        self._items = items
        self._icons = icons
        self._tip = tip
        self.setFixedWidth(max(1, len(items)) * SLOT + 2 * MARKER_GRAB)
        self.update()

    def set_state(self, selected: set, editing: str) -> None:
        self._selected = selected
        self._editing = editing
        self.update()

    # Geometry ------------------------------------------------------------------

    def _slot_rect(self, index: int) -> QtCore.QRectF:
        return QtCore.QRectF(MARKER_GRAB + index * SLOT, 2, SLOT, HEIGHT - 4)

    def _marker_x(self, boundary: int) -> float:
        return MARKER_GRAB + boundary * SLOT

    def _index_at(self, x: float) -> int:
        index = int((x - MARKER_GRAB) // SLOT)
        return index if 0 <= index < len(self._items) else -1

    def _boundary_at(self, x: float) -> int:
        return max(0, min(len(self._items), round((x - MARKER_GRAB) / SLOT)))

    def tooltip_for(self, index: int) -> str:
        item = self._items[index]
        lines = ["<b>%s</b>" % item.label, item.type_id]
        if item.rolled_back:
            lines.append(translate("Rolled back"))
        if item.suppressed:
            lines.append(translate("Suppressed"))
        if item.invalid:
            lines.append(translate("Error"))
        return "<br>".join(lines)

    # Painting ---------------------------------------------------------------------

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt API
        c = self._colors
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), c.window)
        for index, item in enumerate(self._items):
            rect = self._slot_rect(index).adjusted(3, 3, -3, -3)
            if item.name == self._editing or item.name in self._selected:
                painter.setPen(QtGui.QPen(c.accent, 1.5))
                painter.setBrush(c.pressed)
                painter.drawRoundedRect(rect, 5, 5)
            elif index == self._hover:
                painter.setPen(QtCore.Qt.PenStyle.NoPen)
                painter.setBrush(c.hover)
                painter.drawRoundedRect(rect, 5, 5)
            if item.invalid:
                painter.setPen(QtGui.QPen(QtGui.QColor("#d9534f"), 2))
                painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
                painter.drawRoundedRect(rect, 5, 5)
            icon = self._icons.get(item.name, QtGui.QIcon())
            mode = QtGui.QIcon.Mode.Disabled if item.rolled_back or item.suppressed else QtGui.QIcon.Mode.Normal
            icon_rect = QtCore.QRect(int(rect.center().x() - ICON / 2), int(rect.center().y() - ICON / 2), ICON, ICON)
            icon.paint(painter, icon_rect, QtCore.Qt.AlignmentFlag.AlignCenter, mode)
        self._paint_marker(painter)

    def _paint_marker(self, painter) -> None:
        c = self._colors
        x = self._drag_x if self._drag_x is not None else self._marker_x(self._tip + 1)
        pen = QtGui.QPen(c.accent, 3)
        pen.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawLine(QtCore.QPointF(x, 6), QtCore.QPointF(x, HEIGHT - 6))
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(c.accent)
        handle = QtGui.QPolygonF([QtCore.QPointF(x - 5, 2), QtCore.QPointF(x + 5, 2), QtCore.QPointF(x, 8)])
        painter.drawPolygon(handle)

    # Interaction --------------------------------------------------------------------

    def _near_marker(self, x: float) -> bool:
        return abs(x - self._marker_x(self._tip + 1)) <= MARKER_GRAB

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt API
        x = event.position().x()
        if event.button() == QtCore.Qt.MouseButton.LeftButton and self._near_marker(x):
            self._drag_x = x
            self.setCursor(QtCore.Qt.CursorShape.SizeHorCursor)
            self.update()
            return
        index = self._index_at(x)
        if index < 0:
            return
        if event.button() == QtCore.Qt.MouseButton.LeftButton:
            self.clicked.emit(self._items[index].name)
        elif event.button() == QtCore.Qt.MouseButton.RightButton:
            self.context_requested.emit(self._items[index].name, event.globalPosition().toPoint())

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802 - Qt API
        index = self._index_at(event.position().x())
        if index >= 0 and event.button() == QtCore.Qt.MouseButton.LeftButton:
            self.double_clicked.emit(self._items[index].name)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt API
        x = event.position().x()
        if self._drag_x is not None:
            self._drag_x = max(MARKER_GRAB, min(x, self._marker_x(len(self._items))))
            self.update()
            return
        self.setCursor(QtCore.Qt.CursorShape.SizeHorCursor if self._near_marker(x)
                       else QtCore.Qt.CursorShape.ArrowCursor)
        index = self._index_at(x)
        if index != self._hover:
            self._hover = index
            self.setToolTip(self.tooltip_for(index) if index >= 0 else "")
            self.hovered.emit(index)
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt API
        if self._drag_x is None:
            return
        boundary = self._boundary_at(self._drag_x)
        self._drag_x = None
        self.setCursor(QtCore.Qt.CursorShape.ArrowCursor)
        self.update()
        if boundary != self._tip + 1:
            self.tip_dropped.emit(boundary)

    def leaveEvent(self, _event) -> None:  # noqa: N802 - Qt API
        self._hover = -1
        self.hovered.emit(-1)
        self.update()

    def item_text(self, index: int) -> str:
        """Label and state of an item, for the detail text next to the strip."""
        item = self._items[index]
        states = []
        if item.rolled_back:
            states.append(translate("rolled back"))
        if item.suppressed:
            states.append(translate("suppressed"))
        if item.invalid:
            states.append(translate("error"))
        return item.label + ("  (%s)" % ", ".join(states) if states else "")

    def index_of(self, name: str) -> int:
        return next((n for n, item in enumerate(self._items) if item.name == name), -1)


class TimelineBar(QtWidgets.QWidget):
    """Title and scrollable strip. Keeps the end of the history in view."""

    def __init__(self, colors: Colors, parent=None):
        super().__init__(parent)
        self.setObjectName("NyroUITimeline")
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(6, 0, 6, 0)
        layout.setSpacing(6)
        self.title = QtWidgets.QLabel(self)
        self.title.setObjectName("NyroUITimelineTitle")
        layout.addWidget(self.title)
        self.scroll = QtWidgets.QScrollArea(self)
        self.scroll.setObjectName("NyroUITimelineScroll")
        self.scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setWidgetResizable(False)
        self.strip = TimelineStrip(colors)
        self.scroll.setWidget(self.strip)
        self.scroll.setFixedHeight(HEIGHT)
        self.detail = QtWidgets.QLabel(self)
        self.detail.setObjectName("NyroUITimelineDetail")
        self.detail.setFixedWidth(220)
        layout.addWidget(self.scroll, 1)
        layout.addWidget(self.detail)
        layout.addStretch(1)
        self._selected_text = ""
        self.strip.hovered.connect(self._on_hover)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)
        self.setStyleSheet(
            "#NyroUITimeline, #NyroUITimelineScroll, #NyroUITimelineScroll > QWidget { background: %s; }"
            "#NyroUITimelineTitle { color: %s; font-weight: bold; }"
            "#NyroUITimelineDetail { color: %s; }"
            % (colors.window.name(), colors.muted_text.name(), colors.text.name())
        )

    def sizeHint(self) -> QtCore.QSize:  # noqa: N802 - Qt API
        return QtCore.QSize(200, super().sizeHint().height())

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt API
        super().resizeEvent(event)
        self.update_scroll_height()

    def update_scroll_height(self) -> None:
        """Reserves room for the scroll bar only when the strip does not fit."""
        self.scroll.setMaximumWidth(self.strip.width() + 2 * self.scroll.frameWidth())
        needs_bar = self.strip.width() > self.scroll.viewport().width() + 1
        bar = self.scroll.horizontalScrollBar().sizeHint().height() if needs_bar else 0
        self.scroll.setFixedHeight(HEIGHT + bar)

    def set_selected_text(self, text: str) -> None:
        self._selected_text = text
        self._show_detail(text)

    def _on_hover(self, index: int) -> None:
        self._show_detail(self.strip.item_text(index) if index >= 0 else self._selected_text)

    def _show_detail(self, text: str) -> None:
        metrics = self.detail.fontMetrics()
        self.detail.setText(metrics.elidedText(text, QtCore.Qt.TextElideMode.ElideRight, self.detail.width()))
        self.detail.setToolTip(text)

    def scroll_to_tip(self, tip: int) -> None:
        self.scroll.ensureVisible(int((tip + 1) * SLOT), HEIGHT // 2, SLOT * 2, 0)
