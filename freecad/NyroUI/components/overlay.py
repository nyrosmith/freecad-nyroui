# SPDX-License-Identifier: MIT
"""Shows the docked panels as overlays on top of the 3D view.

Uses FreeCAD's built-in overlay system. FreeCAD stores which panels are in
which overlay area in its parameters (BaseApp/MainWindow/DockWindows/Overlay*,
key "Widgets") and applies changes to these parameters immediately. Nyro UI
adds the currently docked, visible panels to the overlay of their dock area
and restores the original parameter values on deactivation.

FreeCAD hides the model tree's scroll bar in the overlay by default
(TreeView/HideScrollBar), so a long tree looks cut off. Nyro UI shows it
while active.
"""

import FreeCAD as App
from PySide import QtCore, QtWidgets

from ..core import mainwindow, settings
from ..core.params import ParamChanges

PARAM_BASE = "User parameter:BaseApp/MainWindow/DockWindows/"
TREE_VIEW = "User parameter:BaseApp/Preferences/TreeView"
# FreeCAD's default; restored as a value so FreeCAD's observer notices it.
ABSENT_DEFAULTS = {(TREE_VIEW, "Boolean", "HideScrollBar"): True}
AREA_TO_OVERLAY = {
    QtCore.Qt.DockWidgetArea.LeftDockWidgetArea: "OverlayLeft",
    QtCore.Qt.DockWidgetArea.RightDockWidgetArea: "OverlayRight",
    QtCore.Qt.DockWidgetArea.TopDockWidgetArea: "OverlayTop",
    QtCore.Qt.DockWidgetArea.BottomDockWidgetArea: "OverlayBottom",
}


def _widgets(overlay: str) -> str:
    return App.ParamGet(PARAM_BASE + overlay).GetString("Widgets", "")


def _set_widgets(overlay: str, value: str) -> None:
    App.ParamGet(PARAM_BASE + overlay).SetString("Widgets", value)


# The overlay stylesheet sets Qt properties on some widgets (e.g. the property
# editor's row background). Qt keeps such values after the widget leaves the
# overlay, so they are recorded before and restored afterwards.
STYLED_PROPERTIES = {"Gui::PropertyEditor::PropertyEditor": ("itemBackground",)}


def _styled_widgets(docks: list) -> list:
    found = []
    for dock in docks:
        for widget in dock.findChildren(QtWidgets.QWidget):
            names = STYLED_PROPERTIES.get(widget.metaObject().className())
            if names:
                found.append((widget, names))
    return found


class Overlay:
    name = "overlay"

    def __init__(self):
        self._saved = None
        self._properties = []
        self._changes = ParamChanges(ABSENT_DEFAULTS)

    def activate(self) -> None:
        self._saved = None
        if not settings.overlay_enabled():
            return
        self._changes.set(TREE_VIEW, "Boolean", "HideScrollBar", False)
        additions = {}
        moved = []
        mw = mainwindow.main_window()
        for dock in mw.findChildren(QtWidgets.QDockWidget):
            if not dock.isVisible() or dock.isFloating() or not dock.objectName():
                continue
            if mainwindow.is_in_overlay(dock):
                continue
            overlay = AREA_TO_OVERLAY.get(mw.dockWidgetArea(dock))
            if overlay:
                additions.setdefault(overlay, []).append(dock.objectName())
                moved.append(dock)
        if not additions:
            return
        self._saved = {name: _widgets(name) for name in AREA_TO_OVERLAY.values()}
        self._properties = [
            (widget, {name: widget.property(name) for name in names})
            for widget, names in _styled_widgets(moved)
        ]
        for overlay, names in additions.items():
            current = [w for w in self._saved[overlay].split(",") if w]
            _set_widgets(overlay, ",".join(current + names) + ",")

    def deactivate(self) -> None:
        self._changes.restore()
        if self._saved is None:
            return
        for overlay, value in self._saved.items():
            if _widgets(overlay) != value:
                _set_widgets(overlay, value)
        self._saved = None
        properties, self._properties = self._properties, []
        # FreeCAD may apply the overlay style once more while the panel leaves
        # the overlay; restore after that has happened.
        QtCore.QTimer.singleShot(0, lambda: _restore_properties(properties))


def _restore_properties(properties: list) -> None:
    for widget, values in properties:
        try:
            for name, value in values.items():
                widget.setProperty(name, value)
            widget.viewport().update() if hasattr(widget, "viewport") else widget.update()
        except RuntimeError:
            pass  # widget was deleted meanwhile
