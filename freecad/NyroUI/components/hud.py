# SPDX-License-Identifier: MIT
"""A pill floating over the active 3D view (heads-up display).

Shared by components that show short, live information over the model
(selection measures, recompute problems). The pill is a child of the active
3D view tab and follows it when another tab becomes active; it is centred
at the top or bottom edge. It holds a row of parts: muted labels, values
(click copies them), buttons and a close button.
"""

from PySide import QtCore, QtGui, QtWidgets

from ..core import palette
from ..core.i18n import translate

BOTTOM, TOP = "bottom", "top"
EDGE_GAP = 14  # distance to the view's edge
HEIGHT = 30
ROW_GAP = 8  # between two pills at the same edge
FONT_SCALE = 0.92  # as the model tree and the card
COPIED_MS = 900


def error_color(colors: palette.Colors) -> QtGui.QColor:
    """Red of problem marks, readable on both themes."""
    return QtGui.QColor("#e5484d") if colors.is_dark else QtGui.QColor("#d93036")


class _Value(QtWidgets.QToolButton):
    """A value: click copies it, the pill shows a short confirmation."""

    def __init__(self, parent, text: str):
        super().__init__(parent)
        self._text = text
        self.setText(text)
        self.setObjectName("NyroUIHudValue")
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.setToolTip(translate("Click to copy"))
        self.clicked.connect(self._copy)

    def _copy(self) -> None:
        QtWidgets.QApplication.clipboard().setText(self._text)
        self.setText(translate("Copied"))
        QtCore.QTimer.singleShot(COPIED_MS, self._restore)

    def _restore(self) -> None:
        try:
            self.setText(self._text)
        except RuntimeError:
            pass  # the pill was rebuilt meanwhile


def alive(hud) -> bool:
    """False once Qt deleted the pill: it is a child of the 3D view it was
    shown over and goes with it when that document is closed."""
    try:
        hud.isVisible()
    except RuntimeError:
        return False
    return True


class Hud(QtWidgets.QFrame):
    """One pill. Build its content with clear() and add_*(), then show_over()
    the active 3D view; hide() removes it from sight."""

    def __init__(self, edge: str = BOTTOM, tone: str = "normal", row: int = 0):
        """row: 1 places the pill one pill further from the edge, so it can sit
        next to the pill of row 0 at the same edge."""
        super().__init__(None)
        self.setObjectName("NyroUIHud")
        self._edge = edge
        self._row = row
        self._tone = tone
        self._view = None
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(12, 0, 6, 0)
        layout.setSpacing(6)
        self.setFixedHeight(HEIGHT)
        self._palette = palette.PaletteWatcher(self.restyle)
        self.restyle()

    # Content ---------------------------------------------------------------------------

    def clear(self) -> None:
        layout = self.layout()
        while layout.count():
            widget = layout.takeAt(0).widget()
            if widget is not None:
                widget.hide()
                widget.deleteLater()

    def add_separator(self) -> None:
        if self.layout().count():
            self._label("·", "NyroUIHudLabel")

    def add_label(self, text: str) -> None:
        self._label(text, "NyroUIHudLabel")

    def add_text(self, text: str, tooltip: str = "") -> QtWidgets.QLabel:
        label = self._label(text, "NyroUIHudText")
        label.setToolTip(tooltip)
        return label

    def add_value(self, text: str) -> None:
        self._add(_Value(self, text))

    def add_icon(self, text: str) -> None:
        """A sign in the pill's tone, e.g. a warning sign in red."""
        self._label(text, "NyroUIHudIcon")

    def add_button(self, text: str, on_click, tooltip: str = "", primary: bool = False) -> QtWidgets.QToolButton:
        button = QtWidgets.QToolButton(self)
        button.setObjectName("NyroUIHudPrimary" if primary else "NyroUIHudButton")
        button.setText(text)
        button.setToolTip(tooltip)
        button.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(lambda _checked=False: on_click())
        self._add(button)
        return button

    def add_close(self, on_click) -> None:
        button = self.add_button("×", on_click, translate("Hide"))
        button.setObjectName("NyroUIHudClose")

    def _label(self, text: str, name: str) -> QtWidgets.QLabel:
        label = QtWidgets.QLabel(text, self)
        label.setObjectName(name)
        label.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.NoTextInteraction)
        self._add(label)
        return label

    def _add(self, widget) -> None:
        font = QtGui.QFont(widget.font())
        font.setPointSizeF(font.pointSizeF() * FONT_SCALE)
        widget.setFont(font)
        self.layout().addWidget(widget)
        # Qt shows widgets added to a visible parent only later, and the size
        # of the pill is computed right away.
        widget.show()

    # Placement -------------------------------------------------------------------------

    def show_over(self, view) -> None:
        """Shows the pill over `view` (a 3D view widget from mainwindow.active_3d_view())."""
        if view is None:
            self.hide()
            return
        if view is not self._view:
            if self._view is not None:
                try:
                    self._view.removeEventFilter(self)
                except RuntimeError:
                    pass  # the view was closed
            self._view = view
            self.setParent(view)
            view.installEventFilter(self)
        self.adjustSize()
        self._place()
        self.show()
        self.raise_()

    def stop(self) -> None:
        self._palette.stop()
        if self._view is not None:
            try:
                self._view.removeEventFilter(self)
            except RuntimeError:
                pass
        self._view = None
        self.hide()
        self.setParent(None)
        self.deleteLater()

    def _place(self) -> None:
        view = self._view
        if view is None:
            return
        width = min(self.sizeHint().width(), max(80, view.width() - 2 * EDGE_GAP))
        x = (view.width() - width) // 2
        offset = EDGE_GAP + self._row * (HEIGHT + ROW_GAP)
        y = offset if self._edge == TOP else view.height() - HEIGHT - offset
        self.setGeometry(x, y, width, HEIGHT)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 - Qt API
        if watched is self._view and event.type() == QtCore.QEvent.Type.Resize:
            self._place()
        return False

    # Look ------------------------------------------------------------------------------

    def restyle(self) -> None:
        colors = palette.current()
        surface = palette.elevated(colors)
        accent = palette.strong_accent(colors)
        tone = error_color(colors) if self._tone == "error" else accent
        border = tone if self._tone == "error" else colors.border
        self.setStyleSheet(
            "#NyroUIHud { background: %(surface)s; border: 1px solid %(border)s; border-radius: %(radius)dpx; }"
            " #NyroUIHudLabel { color: %(muted)s; background: transparent; }"
            " #NyroUIHudText { color: %(text)s; background: transparent; }"
            " #NyroUIHudValue { color: %(text)s; font-weight: 600; border: none; border-radius: 4px;"
            " padding: 2px 4px; background: transparent; }"
            " #NyroUIHudValue:hover { background: %(hover)s; }"
            " #NyroUIHudButton { color: %(text)s; border: none; border-radius: 4px; padding: 3px 8px;"
            " background: %(button)s; }"
            " #NyroUIHudButton:hover { background: %(hover)s; }"
            " #NyroUIHudPrimary { color: #ffffff; font-weight: 600; border: none; border-radius: 4px;"
            " padding: 3px 8px; background: %(accent)s; }"
            " #NyroUIHudPrimary:hover { background: %(accent_hover)s; }"
            " #NyroUIHudIcon { color: %(tone)s; background: transparent; font-weight: 600; }"
            " #NyroUIHudClose { color: %(muted)s; border: none; border-radius: 4px; padding: 2px 6px;"
            " background: transparent; }"
            " #NyroUIHudClose:hover { background: %(hover)s; color: %(text)s; }"
            % {
                "surface": surface.name(),
                "border": border.name(),
                "radius": HEIGHT // 2,
                "muted": colors.muted_text.name(),
                "text": colors.text.name(),
                "hover": palette.mix(surface, colors.text, 0.12).name(),
                "button": palette.mix(surface, colors.text, 0.08).name(),
                "accent": accent.name(),
                "accent_hover": accent.lighter(115).name(),
                "tone": tone.name(),
            }
        )
