# SPDX-License-Identifier: MIT
"""The only place that touches FreeCAD-internal widgets and signals.

FreeCAD's main window exposes some state only through Qt object names or
C++ signals. Keeping these lookups here means a change in FreeCAD has to be
fixed in one module only.
"""

from typing import Callable

import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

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


def disconnect(connection) -> None:
    if connection is not None:
        QtCore.QObject.disconnect(connection)
