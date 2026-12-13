# SPDX-License-Identifier: MIT
"""The right overlay as one card: Data | View | Tasks.

FreeCAD stacks the panels of an overlay area in a splitter. With the property
view and the tasks in the right area, Nyro UI puts a row of three buttons on
top and shows one of them at a time, by collapsing the other in the
splitter:
- Data / View: the property view with that tab (its own tab bar is hidden),
- Parameters: the named parameters of the document (parameter_view.py, a
  page of Nyro UI's own laid out over the card while the splitter gets no
  height; setting ParameterCard),
- Tasks: the task panel.
When a task dialog opens (e.g. Pad), the card switches to Tasks; when it
closes, back to where it was (FreeCAD's task panel signals both).
With nothing to show (Data or View, nothing selected, no task) the card
shrinks to its button row and a hint; a mask lets the mouse reach the 3D view
in the area the card no longer covers.

The overlay area is always CARD_WIDTH_MAX wide (set by the overlay
component); the card is drawn right-aligned in the width the user chose and a
mask cuts the rest away, so the mouse reaches the 3D view there. Changing
FreeCAD's width parameter instead would make FreeCAD hide, restyle and show
all overlay areas (the tree flickers). The card's left edge is a grip:
dragging it resizes the card live; the width is kept in the settings.

Only FreeCAD's widgets are arranged, none are replaced. The button row takes
the place of the overlay's title bar (hidden by the overlay component); the
splitter is moved down by the extra height after each layout by FreeCAD.
"""

import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

from ..core import mainwindow, palette, settings
from ..core.i18n import QT_TRANSLATE_NOOP, translate
from .parameter_view import ParameterView

HEADER_HEIGHT = 32
HINT_HEIGHT = 28  # hint line of the compact card
MARGIN = 10  # free space around the card inside the overlay area (shadow, gap to the edges)
RADIUS = 8
SHADOW_STEPS = 6  # rings of the soft shadow, drawn in MARGIN
SURFACE_OPACITY = 0.9  # the model shows faintly through the card
GRIP_WIDTH = 8  # grab area on the card's left edge
FONT_SCALE = 0.92  # as the model tree
DATA, VIEW, PARAMS, TASKS = "data", "view", "params", "tasks"
LABELS = (
    (DATA, QT_TRANSLATE_NOOP("NyroUI", "Data")),
    (VIEW, QT_TRANSLATE_NOOP("NyroUI", "View")),
    (PARAMS, QT_TRANSLATE_NOOP("NyroUI", "Parameters")),
    (TASKS, QT_TRANSLATE_NOOP("NyroUI", "Tasks")),
)
PARAMS_SYMBOL = "ƒx"
PROPERTY_TABS = {VIEW: 0, DATA: 1}  # tab order in FreeCAD's property view


class _CardFrame(QtWidgets.QWidget):
    """Draws the card: a rounded surface with a soft shadow, behind header and
    panels (FreeCAD's overlay already puts its own effect on the splitter, so
    the shadow cannot be a graphics effect there)."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._surface = QtGui.QColor()
        self._border = QtGui.QColor()
        self._shadow = QtGui.QColor()
        self.compact_height = 0  # card height while compact, 0 = full height
        self.width = settings.CARD_WIDTH_DEFAULT  # card incl. MARGIN on both sides

    def set_colors(self, surface, border, shadow) -> None:
        self._surface, self._border, self._shadow = surface, border, shadow
        self.update()

    def card_rect(self) -> QtCore.QRectF:
        area = QtCore.QRectF(self.rect())
        area.setLeft(max(area.left(), area.right() - self.width))
        card = area.adjusted(MARGIN, MARGIN // 2, -MARGIN, -MARGIN)
        if self.compact_height:
            card.setHeight(min(card.height(), self.compact_height))
        return card

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt API
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        card = self.card_rect()
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        # Shadow: rings growing outwards, fading out, slightly lower than the card.
        for step in range(SHADOW_STEPS, 0, -1):
            color = QtGui.QColor(self._shadow)
            color.setAlphaF(self._shadow.alphaF() * (1 - step / (SHADOW_STEPS + 1)) / 4)
            painter.setBrush(color)
            grow = step * (MARGIN - 2) / SHADOW_STEPS
            painter.drawRoundedRect(card.adjusted(-grow, -grow + 2, grow, grow + 2), RADIUS + grow, RADIUS + grow)
        painter.setBrush(self._surface)
        painter.setPen(QtGui.QPen(self._border, 1))
        painter.drawRoundedRect(card.adjusted(0.5, 0.5, -0.5, -0.5), RADIUS, RADIUS)


class _Grip(QtWidgets.QWidget):
    """The card's left edge: drag to change the width. Shows a thin accent
    line while the mouse is over it or while dragging."""

    def __init__(self, parent, on_drag, on_done):
        super().__init__(parent)
        self.setObjectName("NyroUIPanelCardGrip")
        self.setCursor(QtCore.Qt.CursorShape.SizeHorCursor)
        self.setMouseTracking(True)
        self._on_drag = on_drag
        self._on_done = on_done
        self._hover = False
        self._dragging = False
        self._line = QtGui.QColor()

    def set_color(self, color: QtGui.QColor) -> None:
        self._line = color
        self.update()

    def _width_at(self, global_x: int) -> int:
        tab = self.parentWidget()
        right = tab.mapToGlobal(tab.rect().topRight()).x()
        width = right - global_x + MARGIN
        return max(settings.CARD_WIDTH_MIN, min(settings.CARD_WIDTH_MAX, width))

    def enterEvent(self, _event) -> None:  # noqa: N802 - Qt API
        self._hover = True
        self.update()

    def leaveEvent(self, _event) -> None:  # noqa: N802 - Qt API
        self._hover = False
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt API
        if event.button() == QtCore.Qt.MouseButton.LeftButton:
            self._dragging = True
            self.update()
            event.accept()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt API
        if self._dragging:
            self._on_drag(self._width_at(event.globalPosition().toPoint().x()))

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt API
        if self._dragging and event.button() == QtCore.Qt.MouseButton.LeftButton:
            self._dragging = False
            self._on_drag(self._width_at(event.globalPosition().toPoint().x()))
            self._on_done()
            self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt API
        if not (self._hover or self._dragging):
            return
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(self._line)
        x = self.width() / 2 - 1
        painter.drawRoundedRect(QtCore.QRectF(x, RADIUS, 2, self.height() - 2 * RADIUS), 1, 1)


class _Header(QtWidgets.QWidget):
    def __init__(self, parent, on_select):
        super().__init__(parent)
        self.setObjectName("NyroUIPanelCardHeader")
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 2)
        layout.setSpacing(3)
        self._buttons = {}
        group = QtWidgets.QButtonGroup(self)
        group.setExclusive(True)
        for key, label in LABELS:
            if key == PARAMS and not settings.parameter_card_enabled():
                continue
            button = QtWidgets.QToolButton(self)
            button.setCheckable(True)
            font = QtGui.QFont(button.font())
            font.setPointSizeF(font.pointSizeF() * FONT_SCALE)
            if key == PARAMS:  # a symbol, not a word: leaves room for the others
                button.setObjectName("NyroUIPanelCardParams")
                button.setText(PARAMS_SYMBOL)
                button.setToolTip(translate(label))
                font.setItalic(True)
                width = QtWidgets.QSizePolicy.Policy.Fixed
            else:
                button.setText(translate(label))
                width = QtWidgets.QSizePolicy.Policy.Expanding
            button.setFont(font)
            button.setSizePolicy(width, QtWidgets.QSizePolicy.Policy.Fixed)
            button.clicked.connect(lambda _checked=False, k=key: on_select(k, True))
            group.addButton(button)
            layout.addWidget(button)
            self._buttons[key] = button
        self.restyle()

    def set_current(self, key: str) -> None:
        self._buttons[key].setChecked(True)

    def restyle(self) -> None:
        colors = palette.current()
        accent = palette.strong_accent(colors)
        surface = palette.elevated(colors)
        self.setStyleSheet(
            "#NyroUIPanelCardHeader { background: transparent; }"
            " QToolButton { border: none; border-radius: 4px; padding: 3px 8px; color: %(text)s;"
            " background: %(button)s; }"
            " QToolButton:hover { background: %(hover)s; }"
            " QToolButton:checked { background: %(accent)s; color: #ffffff; font-weight: 600; }"
            % {
                "text": colors.text.name(),
                "button": palette.mix(surface, colors.text, 0.07).name(),
                "hover": palette.mix(surface, colors.text, 0.14).name(),
                "accent": accent.name(),
            }
        )


def _has_selection() -> bool:
    return bool(Gui.Selection.getSelectionEx("*", 0))


class _SelectionObserver:
    """FreeCAD selection observer: any change may empty or fill the card."""

    def __init__(self, on_change):
        self._on_change = on_change

    def addSelection(self, *_args):  # noqa: N802 - FreeCAD API
        self._on_change()

    def removeSelection(self, *_args):  # noqa: N802 - FreeCAD API
        self._on_change()

    def setSelection(self, *_args):  # noqa: N802 - FreeCAD API
        self._on_change()

    def clearSelection(self, *_args):  # noqa: N802 - FreeCAD API
        self._on_change()


class PanelCard(QtCore.QObject):
    """Created by the overlay component; install() is called again whenever
    FreeCAD rebuilt panels, remove() on deactivation."""

    def __init__(self):
        super().__init__()
        self._width = settings.card_width()
        self._grip = None
        self._tab = None
        self._splitter = None
        self._header = None
        self._frame = None
        self._current = DATA
        self._before_task = DATA
        self._in_task = False
        self._task_connection = None
        self._palette = None
        self._fixing = False
        self._keep_hidden = []  # splitter handles and the property view's tab bar
        self._splitter_sheet = ""
        self._hint = None
        self._params = None
        self._selection = None
        self.properties_dock = "Property view"  # set by the overlay: the dock holding the property view

    # Setup ---------------------------------------------------------------------------

    def install(self) -> None:
        splitter = mainwindow.overlay_splitter("OverlayRight")
        tab = splitter.parentWidget() if splitter is not None else None
        if splitter is None or self._index(splitter, self.properties_dock) < 0 or self._index(splitter, "Tasks") < 0:
            return
        if splitter is self._splitter and self._header is not None:
            return
        self.remove()
        self._tab, self._splitter = tab, splitter
        self._frame = _CardFrame(tab)
        self._frame.show()
        self._frame.lower()
        self._header = _Header(tab, self.select)
        self._header.show()
        self._grip = _Grip(tab, self._drag_width, self._save_width)
        self._grip.show()
        self._hint = QtWidgets.QLabel(translate("Select an object to see its properties."), tab)
        self._hint.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self._hint.setWordWrap(True)  # longer in other languages than the card is wide
        self._hint.setAttribute(QtCore.Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        if settings.parameter_card_enabled():
            self._params = ParameterView(tab)
            self._params.hide()
        self._selection = _SelectionObserver(self._schedule_layout)
        Gui.Selection.addObserver(self._selection)
        tab.installEventFilter(self)
        splitter.installEventFilter(self)
        self._keep_hidden = [splitter.handle(i) for i in range(splitter.count())]
        property_tab = self._property_tab()
        if property_tab is not None:
            self._keep_hidden.append(property_tab.tabBar())
        for widget in self._keep_hidden:
            widget.installEventFilter(self)
            widget.hide()
        for i in range(splitter.count()):
            splitter.setCollapsible(i, True)
        self._splitter_sheet = splitter.styleSheet()
        self._restyle()
        self._palette = palette.PaletteWatcher(self._restyle)
        self._in_task = self._task_open()
        self.select(TASKS if self._in_task else self._current)
        self._layout()
        self._task_connection = mainwindow.connect_task_view_updated(self._check_task)

    def remove(self) -> None:
        mainwindow.disconnect(self._task_connection)
        self._task_connection = None
        if self._selection is not None:
            Gui.Selection.removeObserver(self._selection)
            self._selection = None
        if self._palette is not None:
            self._palette.stop()
            self._palette = None
        try:
            if self._tab is not None:
                self._tab.removeEventFilter(self)
            if self._splitter is not None:
                self._splitter.removeEventFilter(self)
            for widget in self._keep_hidden:
                widget.removeEventFilter(self)
                widget.show()
            if self._splitter is not None:
                self._splitter.setStyleSheet(self._splitter_sheet)
            if self._tab is not None:
                self._tab.clearMask()
        except RuntimeError:
            pass  # FreeCAD deleted the widgets meanwhile
        if self._params is not None:
            self._params.stop()
        for widget in (self._header, self._frame, self._hint, self._grip, self._params):
            if widget is not None:
                try:
                    widget.deleteLater()
                except RuntimeError:
                    pass
        self._tab = self._splitter = self._header = self._frame = self._hint = self._grip = None
        self._params = None
        self._width = settings.card_width()
        self._keep_hidden = []

    def _restyle(self) -> None:
        """A nearly opaque card, so properties and task fields stay readable over the
        model (FreeCAD's overlay style is see-through). The frame draws it;
        the splitter on top of it stays transparent."""
        self._header.restyle()
        if self._params is not None:
            self._params.restyle()
        colors = palette.current()
        self._hint.setStyleSheet("background: transparent; color: %s;" % colors.muted_text.name())
        shadow = QtGui.QColor(0, 0, 0, 150 if colors.is_dark else 70)
        surface = QtGui.QColor(palette.elevated(colors))
        surface.setAlphaF(SURFACE_OPACITY)
        self._frame.set_colors(surface, colors.border, shadow)
        self._grip.set_color(palette.strong_accent(colors))
        # Lists inside (property editor) take the card's surface instead of
        # their own row background, so the card reads as one surface.
        self._splitter.setStyleSheet(
            "Gui--OverlaySplitter { background: transparent; border: none; }"
            " QAbstractItemView { background: transparent; alternate-background-color: transparent; }"
            " Gui--PropertyEditor--PropertyEditor { qproperty-itemBackground: transparent; }"
        )

    def _drag_width(self, width: int) -> None:
        if width != self._width:
            self._width = width
            self._layout()

    def _save_width(self) -> None:
        settings.set_card_width(self._width)

    # Switching -----------------------------------------------------------------------

    def select(self, key: str, by_user: bool = False) -> None:
        if self._splitter is None:
            return
        self._current = key
        if by_user and self._in_task and key != TASKS:
            self._before_task = key
        self._header.set_current(key)
        if self._params is not None:
            if key == PARAMS:
                self._params.start()
            else:
                self._params.stop()
        self._apply_sizes()
        self._schedule_layout()
        if key in PROPERTY_TABS:
            property_tab = self._property_tab()
            if property_tab is not None:
                property_tab.setCurrentIndex(PROPERTY_TABS[key])

    def _apply_sizes(self) -> None:
        """Only the selected panel gets space. FreeCAD restores its own sizes
        on some changes; this runs again after each layout."""
        shown = self._index(self._splitter, "Tasks" if self._current == TASKS else self.properties_dock)
        total = max(1, sum(self._splitter.sizes()))
        sizes = [0] * self._splitter.count()
        sizes[shown] = total
        if self._splitter.sizes() != sizes:
            self._splitter.setSizes(sizes)

    def _check_task(self) -> None:
        try:
            open_now = self._task_open()
            if open_now and not self._in_task:
                self._in_task = True
                self._before_task = self._current
                self.select(TASKS)
            elif not open_now and self._in_task:
                self._in_task = False
                self.select(self._before_task)
        except RuntimeError:
            self.remove()

    @staticmethod
    def _task_open() -> bool:
        return Gui.Control.activeDialog()

    # Layout --------------------------------------------------------------------------

    def _schedule_layout(self) -> None:
        if self._tab is not None and not self._fixing:
            QtCore.QTimer.singleShot(0, self._layout)

    def _nothing_to_show(self) -> bool:
        """Data or View with nothing selected: the property view is empty."""
        return self._current in PROPERTY_TABS and not self._in_task and not _has_selection()

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 - Qt API
        kind = event.type()
        if kind == QtCore.QEvent.Type.Show and watched in self._keep_hidden:
            watched.hide()
            return False
        if kind in (QtCore.QEvent.Type.Resize, QtCore.QEvent.Type.Move, QtCore.QEvent.Type.Show,
                    QtCore.QEvent.Type.LayoutRequest):
            if not self._fixing:
                QtCore.QTimer.singleShot(0, self._layout)
        return False

    def _layout(self) -> None:
        """Card frame over the whole overlay area, header and splitter inside
        the card. FreeCAD lays out the splitter below its (hidden) title bar
        and across the full width; it is moved into the card after each layout."""
        if self._tab is None:
            return
        try:
            self._fixing = True
            compact = self._nothing_to_show()
            hint_height = max(HINT_HEIGHT, self._hint.heightForWidth(self._width - 2 * MARGIN - 16) + 10)
            self._frame.compact_height = HEADER_HEIGHT + hint_height + RADIUS // 2 if compact else 0
            self._frame.width = self._width
            self._frame.setGeometry(self._tab.rect())
            self._frame.lower()
            self._frame.update()
            card = self._frame.card_rect().toRect()
            self._header.setGeometry(card.left(), card.top(), card.width(), HEADER_HEIGHT)
            self._header.raise_()
            self._hint.setGeometry(card.left() + 8, card.top() + HEADER_HEIGHT, card.width() - 16, hint_height)
            self._hint.setVisible(compact)
            self._hint.raise_()
            self._grip.setGeometry(card.left() - GRIP_WIDTH // 2, card.top(), GRIP_WIDTH, card.height())
            self._grip.raise_()
            # Panels inside the card, below the header, clear of the rounded corners.
            inner = QtCore.QRect(card.left() + 4, card.top() + HEADER_HEIGHT,
                                 card.width() - 8, card.height() - HEADER_HEIGHT - RADIUS // 2)
            params = self._params is not None and self._current == PARAMS
            if params:
                self._params.setGeometry(inner)
                self._params.raise_()
            if self._params is not None:
                self._params.setVisible(params)
            if compact or params:
                inner.setHeight(0)  # the empty property view (or the splitter below our page) takes no room
            if self._splitter.geometry() != inner:
                self._splitter.setGeometry(inner)
            self._apply_sizes()
            # Beside (and below the compact) card the mouse reaches the 3D view.
            self._tab.setMask(QtGui.QRegion(card.adjusted(-MARGIN, -MARGIN // 2, MARGIN, MARGIN)))
        except RuntimeError:
            self.remove()
        finally:
            self._fixing = False

    # FreeCAD widgets -----------------------------------------------------------------

    @staticmethod
    def _index(splitter, dock_name: str) -> int:
        for i in range(splitter.count()):
            if splitter.widget(i).objectName() == dock_name:
                return i
        return -1

    def _property_tab(self):
        if self._splitter is None:
            return None
        return self._splitter.findChild(QtWidgets.QTabWidget, "propertyTab")
