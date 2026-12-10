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
from PySide import QtCore, QtWidgets

from ..core import mainwindow, palette
from ..core.i18n import QT_TRANSLATE_NOOP, translate

HEADER_HEIGHT = 34
DATA, VIEW, TASKS = "data", "view", "tasks"
LABELS = (
    (DATA, QT_TRANSLATE_NOOP("NyroUI", "Data")),
    (VIEW, QT_TRANSLATE_NOOP("NyroUI", "View")),
    (TASKS, QT_TRANSLATE_NOOP("NyroUI", "Tasks")),
)
PROPERTY_TABS = {VIEW: 0, DATA: 1}  # tab order in FreeCAD's property view


class _Header(QtWidgets.QWidget):
    def __init__(self, parent, on_select):
        super().__init__(parent)
        self.setObjectName("NyroUIPanelCardHeader")
        # Plain QWidgets draw stylesheet backgrounds and borders only with this.
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_StyledBackground, True)
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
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
        self.setStyleSheet(
            "#NyroUIPanelCardHeader { background: %(card)s; border: 1px solid %(border)s;"
            " border-bottom: none; border-top-left-radius: 8px; border-top-right-radius: 8px; }"
            " QToolButton { border: none; border-radius: 6px; padding: 3px 8px; color: %(text)s;"
            " background: %(hover)s; }"
            " QToolButton:hover { background: %(pressed)s; }"
            " QToolButton:checked { background: %(accent)s; color: %(accent_text)s; font-weight: 600; }"
            % {
                "card": colors.window.name(), "text": colors.text.name(), "border": colors.border.name(),
                "hover": colors.hover.name(), "pressed": colors.pressed.name(),
                "accent": accent.name(), "accent_text": "#ffffff",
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
        if self._header is not None:
            try:
                self._header.deleteLater()
            except RuntimeError:
                pass
        self._tab = self._splitter = self._header = None
        self._keep_hidden = []

    def _restyle(self) -> None:
        """A solid card below the header, so properties and task fields stay
        readable over the model (FreeCAD's overlay style is see-through)."""
        self._header.restyle()
        colors = palette.current()
        self._splitter.setStyleSheet(
            "Gui--OverlaySplitter { background-color: %s; border: 1px solid %s; border-top: none;"
            " border-bottom-left-radius: 8px; border-bottom-right-radius: 8px; }"
            % (colors.window.name(), colors.border.name())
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
        """Header at the top of the card, splitter below it. FreeCAD lays out
        the splitter right below its (hidden) title bar; it is moved down."""
        if self._tab is None:
            return
        try:
            self._fixing = True
            width = self._tab.width()
            self._header.setGeometry(0, 0, width, HEADER_HEIGHT)
            self._header.raise_()
            geometry = self._splitter.geometry()
            if geometry.top() != HEADER_HEIGHT:
                bottom = geometry.bottom()
                geometry.setTop(HEADER_HEIGHT)
                geometry.setBottom(bottom)
                self._splitter.setGeometry(geometry)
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
