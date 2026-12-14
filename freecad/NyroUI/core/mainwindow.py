# SPDX-License-Identifier: MIT
"""The only place that touches FreeCAD-internal widgets and signals.

FreeCAD's main window exposes some state only through Qt object names or
C++ signals. Keeping these lookups here means a change in FreeCAD has to be
fixed in one module only.
"""

from typing import Callable

import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

NYROUI_OBJECT_PREFIX = "NyroUI"
OVERLAY_TAB_NAMES = ("OverlayLeft", "OverlayRight", "OverlayTop", "OverlayBottom")


def main_window() -> QtWidgets.QMainWindow:
    return Gui.getMainWindow()


def menu_bar() -> QtWidgets.QMenuBar:
    return main_window().menuBar()


def is_nyroui_widget(widget: QtWidgets.QWidget) -> bool:
    return widget.objectName().startswith(NYROUI_OBJECT_PREFIX)


def native_toolbars() -> list:
    """FreeCAD toolbars docked in the main window's toolbar areas.

    Toolbars placed in the status bar or menu bar corners by the user are
    left alone; they are not part of the classic toolbar strip.
    """
    mw = main_window()
    result = []
    for toolbar in mw.findChildren(QtWidgets.QToolBar):
        if is_nyroui_widget(toolbar) or not toolbar.objectName():
            continue
        if toolbar.parentWidget() is not mw:
            continue
        if mw.toolBarArea(toolbar) == QtCore.Qt.ToolBarArea.NoToolBarArea:
            continue
        result.append(toolbar)
    return result


def model_trees() -> list:
    """FreeCAD's model tree views (Gui::TreeWidget), usually one."""
    return [
        w for w in main_window().findChildren(QtWidgets.QTreeWidget)
        if w.metaObject().className() == "Gui::TreeWidget"
    ]


def tree_panel_layout(tree: QtWidgets.QTreeWidget):
    """The layout of FreeCAD's tree panel (Gui::TreePanel) holding `tree`,
    or None if the tree is not in one."""
    panel = tree.parentWidget()
    if panel is None or panel.metaObject().className() != "Gui::TreePanel":
        return None
    return panel.layout()


def view3d_mouse_widgets() -> list:
    """The widgets of FreeCAD's 3D views that receive the mouse (the OpenGL
    widget inside each Gui::View3DInventorViewer)."""
    return [
        w for w in main_window().findChildren(QtWidgets.QWidget)
        if w.parentWidget() is not None
        and w.parentWidget().metaObject().className() == "Gui::View3DInventorViewer"
        and w.metaObject().className() == "QOpenGLWidget"
    ]


def is_3d_view_active() -> bool:
    """True if the active tab of the main area is a 3D view (Gui::View3DInventor).

    Gui.activeView() is no help here: it keeps returning the 3D view of the
    active document while the start page or another view is in front.
    """
    return active_3d_view() is not None


def active_3d_view():
    """The widget of the active 3D view tab (Gui::View3DInventor), or None if
    another view (start page, spreadsheet, drawing) is in front."""
    area = main_window().findChild(QtWidgets.QMdiArea)
    window = area.activeSubWindow() if area is not None else None
    widget = window.widget() if window is not None else None
    if widget is not None and widget.metaObject().className() == "Gui::View3DInventor":
        return widget
    return None


def overlay_tab_widgets() -> list:
    mw = main_window()
    widgets = []
    for name in OVERLAY_TAB_NAMES:
        widget = mw.findChild(QtWidgets.QTabWidget, name)
        if widget is not None:
            widgets.append(widget)
    return widgets


def is_in_overlay(dock: QtWidgets.QDockWidget) -> bool:
    """True if FreeCAD's overlay system currently hosts the dock panel."""
    overlays = overlay_tab_widgets()
    parent = dock.parentWidget()
    while parent is not None:
        if parent in overlays:
            return True
        parent = parent.parentWidget()
    return False


def connect_workbench_activated(slot: Callable[[str], None]):
    return QtCore.QObject.connect(
        main_window(), QtCore.SIGNAL("workbenchActivated(QString)"), slot
    )


def connect_main_window_closed(slot: Callable[[], None]):
    """Emitted by FreeCAD right before it saves the window state on exit."""
    return QtCore.QObject.connect(main_window(), QtCore.SIGNAL("mainWindowClosed()"), slot)


def connect_view_activated(slot: Callable[..., None]):
    """Called when another document window becomes active."""
    mdi = main_window().findChild(QtWidgets.QMdiArea)
    return mdi.subWindowActivated.connect(slot) if mdi is not None else None


def connect_task_view_updated(slot: Callable[[], None]):
    """FreeCAD's task panel changed (a task dialog opened or closed)."""
    views = [w for w in main_window().findChildren(QtWidgets.QWidget)
             if w.metaObject().className() == "Gui::TaskView::TaskView"]
    if not views:
        return None
    return QtCore.QObject.connect(views[0], QtCore.SIGNAL("taskUpdate()"), slot)


def overlay_title_bars() -> list:
    """The title bars (panel name and buttons) of FreeCAD's overlay areas."""
    bars = []
    for tab in overlay_tab_widgets():
        bars.extend(tab.findChildren(QtWidgets.QWidget, "OverlayTitle"))
    return [b for b in bars if b.metaObject().className() == "Gui::OverlayTitleBar"]


def reset_overlay_slide(overlay_name: str) -> None:
    """Shows an overlay area fully again. When its last panel leaves (Nyro UI
    switched off), FreeCAD slides the area out (property "animation" = 1) and
    does not slide it back in when panels return, so the tree would stay
    outside the window after switching on again."""
    tab = main_window().findChild(QtWidgets.QTabWidget, overlay_name)
    if tab is not None and tab.property("animation"):
        tab.setProperty("animation", 0.0)


def take_embedded_property_view(dock_name: str, target: QtWidgets.QDockWidget):
    """Moves the property view out of FreeCAD's combined panel (tree above,
    properties below in a splitter) into `target`. Returns a function that
    puts it back at its place, or None if the panel has no property view."""
    dock = main_window().findChild(QtWidgets.QDockWidget, dock_name)
    if dock is None:
        return None
    view = next((w for w in dock.findChildren(QtWidgets.QWidget)
                 if w.metaObject().className() == "Gui::PropertyView"
                 and isinstance(w.parentWidget(), QtWidgets.QSplitter)), None)
    if view is None:
        return None
    splitter = view.parentWidget()
    index = splitter.indexOf(view)
    sizes = splitter.sizes()
    target.setWidget(view)

    def put_back() -> None:
        try:
            splitter.insertWidget(index, view)
            view.show()
            splitter.setSizes(sizes)
        except RuntimeError:
            pass  # FreeCAD rebuilt the panel meanwhile
    return put_back


def overlay_splitter(overlay_name: str):
    """The splitter that stacks the panels of one overlay area, or None."""
    tab = main_window().findChild(QtWidgets.QTabWidget, overlay_name)
    if tab is None:
        return None
    return next((s for s in tab.findChildren(QtWidgets.QSplitter)
                 if s.metaObject().className() == "Gui::OverlaySplitter"), None)


def disconnect(connection) -> None:
    if connection is not None:
        QtCore.QObject.disconnect(connection)


def document_modified() -> bool:
    """True if the active document has unsaved changes. FreeCAD mirrors that
    state in the main window's windowModified flag (the "*" in the title)."""
    return main_window().isWindowModified()


class ModifiedWatcher(QtCore.QObject):
    """Calls back when the active document's unsaved state may have changed:
    FreeCAD sets the main window's windowModified flag on every change, save
    and switch to another document."""

    def __init__(self, callback):
        super().__init__()
        self._callback = callback
        self._window = main_window()
        self._window.installEventFilter(self)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 - Qt API
        if event.type() == QtCore.QEvent.Type.ModifiedChange and self._callback is not None:
            self._callback()
        return False

    def stop(self) -> None:
        self._callback = None
        self._window.removeEventFilter(self)


NOTIFICATION_POPUP = "NotificationBox_label"
ERROR_ICON = "edit_Cancel"  # FreeCAD's icon of an error row in the popup


class ErrorPopupWatcher(QtCore.QObject):
    """Offers the rows of FreeCAD's notification popup (the bubble above the
    status bar) to `take(rows)`, rows as [(is_error, notifier, message)],
    newest first. If it returns True the popup is hidden; the notification
    area keeps them.

    The popup is a top-level QLabel with an HTML table (type icon | notifier |
    message), one row per message of one event loop pass. Hidden at once, the
    next message shows it again with only the new rows. While FreeCAD's popup
    stays up (not taken, or not readable), FreeCAD adds rows to the visible
    label without a new Show; that is noticed at its next paint."""

    def __init__(self, take):
        super().__init__()
        self._take = take
        self._text = ""  # popup text last looked at
        self._rows = set()  # its error rows
        QtWidgets.QApplication.instance().installEventFilter(self)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 - Qt API
        kind = event.type()
        if (kind in (QtCore.QEvent.Type.Show, QtCore.QEvent.Type.Paint) and self._take is not None
                and isinstance(watched, QtWidgets.QLabel) and watched.objectName() == NOTIFICATION_POPUP):
            self._look(watched, kind == QtCore.QEvent.Type.Show)
        return False

    def _look(self, label, shown: bool) -> None:
        text = label.text()
        if text == self._text and not shown:
            return
        rows = _popup_rows(text)
        new = rows if shown else [r for r in rows if r not in self._rows]
        self._text, self._rows = text, set(rows)
        if new and self._take(new):
            QtCore.QTimer.singleShot(0, label.hide)  # hiding during its own Show is undone by Qt

    def stop(self) -> None:
        self._take = None
        QtWidgets.QApplication.instance().removeEventFilter(self)


def _popup_rows(html: str) -> list:
    """[(is_error, notifier, message)] of the popup."""
    doc = QtGui.QTextDocument()
    doc.setHtml(html)
    table = next((f for f in doc.rootFrame().childFrames() if isinstance(f, QtGui.QTextTable)), None)
    if table is None or table.columns() < 3:
        return []
    rows = []
    for row in range(1, table.rows()):  # row 0 is the header
        message = _cell_text(table.cellAt(row, 2))
        if message:
            is_error = ERROR_ICON in _cell_image(table.cellAt(row, 0))
            rows.append((is_error, _cell_text(table.cellAt(row, 1)), message))
    return rows


def _cell_text(cell) -> str:
    cursor = cell.firstCursorPosition()
    cursor.setPosition(cell.lastCursorPosition().position(), QtGui.QTextCursor.MoveMode.KeepAnchor)
    # QTextCursor marks paragraph and line breaks with U+2029 and U+2028.
    return cursor.selectedText().replace("\u2029", "\n").replace("\u2028", "\n").strip()


def _cell_image(cell) -> str:
    """Name of the first image in a table cell, or ""."""
    block = cell.firstCursorPosition().block()
    end = cell.lastCursorPosition().position()
    while block.isValid() and block.position() <= end:
        it = block.begin()
        while not it.atEnd():
            fmt = it.fragment().charFormat()
            if fmt.isImageFormat():
                return fmt.toImageFormat().name()
            it += 1
        block = block.next()
    return ""


class PanelWatcher(QtCore.QObject):
    """Calls back (once per event loop pass) when FreeCAD adds widgets to the
    main window, e.g. panels it rebuilds after the tree mode changed."""

    def __init__(self, callback):
        super().__init__()
        self._callback = callback
        self._pending = False
        self._window = main_window()
        self._window.installEventFilter(self)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 - Qt API
        if event.type() == QtCore.QEvent.Type.ChildAdded and not self._pending:
            self._pending = True
            QtCore.QTimer.singleShot(0, self._run)
        return False

    def _run(self) -> None:
        self._pending = False
        if self._callback is not None:
            self._callback()

    def stop(self) -> None:
        self._callback = None
        self._window.removeEventFilter(self)
