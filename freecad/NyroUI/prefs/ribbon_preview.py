# SPDX-License-Identifier: MIT
"""Live preview of one ribbon tab for the layout editor.

Shows the tab with the real ribbon widgets, as it would look with the edited
layout. A transparent shield on top takes all mouse input, so clicks select
groups and commands instead of running them, and draws the selection frame.
"""

from PySide import QtCore, QtGui, QtWidgets

from ..components.ribbon import widgets
from ..components.ribbon.buttons import CommandButton
from ..core import commands, palette, settings

FRAME_WIDTH = 2
FRAME_RADIUS = 5


class _Shield(QtWidgets.QWidget):
    """Covers the preview page: hit-testing and the selection frame."""

    def __init__(self, preview):
        super().__init__(preview)
        self._preview = preview
        self.setMouseTracking(True)
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt API
        group_id, command_id = self._preview.target_at(event.position().toPoint())
        if group_id:
            self._preview.picked.emit(group_id, command_id)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt API
        group_id, command_id = self._preview.target_at(event.position().toPoint())
        self.setToolTip(self._preview.tooltip_for(group_id, command_id))

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt API
        rect = self._preview.selection_rect()
        if rect is None:
            return
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        accent = palette.strong_accent(self._preview.colors)
        pen = QtGui.QPen(accent, FRAME_WIDTH)
        painter.setPen(pen)
        fill = QtGui.QColor(accent)
        fill.setAlphaF(0.12)
        painter.setBrush(fill)
        inset = FRAME_WIDTH / 2
        painter.drawRoundedRect(QtCore.QRectF(rect).adjusted(inset, inset, -inset, -inset),
                                FRAME_RADIUS, FRAME_RADIUS)


class RibbonPreview(QtWidgets.QFrame):
    """picked(group id, command id or "") when a group or command is clicked."""

    picked = QtCore.Signal(str, str)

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

    def tooltip_for(self, group_id: str, command_id: str) -> str:
        if command_id:
            return commands.clean_text(commands.actions(command_id)[0].text()) if commands.actions(command_id) else ""
        return self._titles.get(group_id, "")
