# SPDX-License-Identifier: MIT
"""The right overlay as one card: Data | View | Tasks.

FreeCAD stacks the panels of an overlay area in a splitter. With the property
view and the tasks in the right area, Nyro UI puts a row of three buttons on
top and shows one of them at a time, by collapsing the other in the
splitter:
- Data / View: the property view with that tab (its own tab bar is hidden),
- Tasks: the task panel.
When a task dialog opens (e.g. Pad), the card switches to Tasks; when it
closes, back to where it was (FreeCAD's task panel signals both).

Only FreeCAD's widgets are arranged, none are replaced. The button row takes
the place of the overlay's title bar (hidden by the overlay component); the
splitter is moved down by the extra height after each layout by FreeCAD.
"""

import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

from ..core import mainwindow, palette
from ..core.i18n import QT_TRANSLATE_NOOP, translate

HEADER_HEIGHT = 40
MARGIN = 12  # free space around the card inside the overlay area (shadow, gap to the edges)
RADIUS = 12
SHADOW_STEPS = 8  # rings of the soft shadow, drawn in MARGIN
DATA, VIEW, TASKS = "data", "view", "tasks"
LABELS = (
    (DATA, QT_TRANSLATE_NOOP("NyroUI", "Data")),
    (VIEW, QT_TRANSLATE_NOOP("NyroUI", "View")),
    (TASKS, QT_TRANSLATE_NOOP("NyroUI", "Tasks")),
)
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

    def set_colors(self, surface, border, shadow) -> None:
        self._surface, self._border, self._shadow = surface, border, shadow
        self.update()

    def card_rect(self) -> QtCore.QRectF:
        return QtCore.QRectF(self.rect()).adjusted(MARGIN, MARGIN // 2, -MARGIN, -MARGIN)

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt API
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        card = self.card_rect()
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        # Shadow: rings growing outwards, fading out, slightly lower than the card.
        for step in range(SHADOW_STEPS, 0, -1):
            color = QtGui.QColor(self._shadow)
            color.setAlphaF(self._shadow.alphaF() * (1 - step / (SHADOW_STEPS + 1)) / 3)
            painter.setBrush(color)
            grow = step * (MARGIN - 2) / SHADOW_STEPS
            painter.drawRoundedRect(card.adjusted(-grow, -grow + 2, grow, grow + 2), RADIUS + grow, RADIUS + grow)
        painter.setBrush(self._surface)
        painter.setPen(QtGui.QPen(self._border, 1))
        painter.drawRoundedRect(card.adjusted(0.5, 0.5, -0.5, -0.5), RADIUS, RADIUS)


class _Header(QtWidgets.QWidget):
    def __init__(self, parent, on_select):
        super().__init__(parent)
        self.setObjectName("NyroUIPanelCardHeader")
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 4)
        layout.setSpacing(4)
        self._buttons = {}
        group = QtWidgets.QButtonGroup(self)
        group.setExclusive(True)
        for key, label in LABELS:
            button = QtWidgets.QToolButton(self)
            button.setText(translate(label))
            button.setCheckable(True)
            button.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)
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
            " QToolButton { border: none; border-radius: 7px; padding: 5px 8px; color: %(text)s;"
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


class PanelCard(QtCore.QObject):
    """Created by the overlay component; install() is called again whenever
    FreeCAD rebuilt panels, remove() on deactivation."""

    def __init__(self):
        super().__init__()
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

    # Setup ---------------------------------------------------------------------------

    def install(self) -> None:
        splitter = mainwindow.overlay_splitter("OverlayRight")
        tab = splitter.parentWidget() if splitter is not None else None
        if splitter is None or self._index(splitter, "Property view") < 0 or self._index(splitter, "Tasks") < 0:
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
        except RuntimeError:
            pass  # FreeCAD deleted the widgets meanwhile
        for widget in (self._header, self._frame):
            if widget is not None:
                try:
                    widget.deleteLater()
                except RuntimeError:
                    pass
        self._tab = self._splitter = self._header = self._frame = None
        self._keep_hidden = []

    def _restyle(self) -> None:
        """A solid card, so properties and task fields stay readable over the
        model (FreeCAD's overlay style is see-through). The frame draws it;
        the splitter on top of it stays transparent."""
        self._header.restyle()
        colors = palette.current()
        shadow = QtGui.QColor(0, 0, 0, 150 if colors.is_dark else 70)
        self._frame.set_colors(palette.elevated(colors), colors.border, shadow)
        # Lists inside (property editor) take the card's surface instead of
        # their own row background, so the card reads as one surface.
        self._splitter.setStyleSheet(
            "Gui--OverlaySplitter { background: transparent; border: none; }"
            " QAbstractItemView { background: transparent; alternate-background-color: transparent; }"
            " Gui--PropertyEditor--PropertyEditor { qproperty-itemBackground: transparent; }"
        )

    # Switching -----------------------------------------------------------------------

    def select(self, key: str, by_user: bool = False) -> None:
        if self._splitter is None:
            return
        self._current = key
        if by_user and self._in_task and key != TASKS:
            self._before_task = key
        self._header.set_current(key)
        self._apply_sizes()
        if key in PROPERTY_TABS:
            property_tab = self._property_tab()
            if property_tab is not None:
                property_tab.setCurrentIndex(PROPERTY_TABS[key])

    def _apply_sizes(self) -> None:
        """Only the selected panel gets space. FreeCAD restores its own sizes
        on some changes; this runs again after each layout."""
        shown = self._index(self._splitter, "Tasks" if self._current == TASKS else "Property view")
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
            self._frame.setGeometry(self._tab.rect())
            self._frame.lower()
            card = self._frame.card_rect().toRect()
            self._header.setGeometry(card.left(), card.top(), card.width(), HEADER_HEIGHT)
            self._header.raise_()
            # Panels inside the card, below the header, clear of the rounded corners.
            inner = QtCore.QRect(card.left() + 4, card.top() + HEADER_HEIGHT,
                                 card.width() - 8, card.height() - HEADER_HEIGHT - RADIUS // 2)
            if self._splitter.geometry() != inner:
                self._splitter.setGeometry(inner)
            self._apply_sizes()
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
