# SPDX-License-Identifier: MIT
"""Live selection info: measures of the selected geometry in a pill at the
bottom of the 3D view (length, diameter, area, distance, angle, size).

Updated by a selection observer, shortly after the selection settled (a box
selection sends many single changes). Hidden while something is in edit
(sketch, feature task), where the selection means something else, and while
the active tab is not a 3D view.
"""

import FreeCADGui as Gui
from PySide import QtCore

from ..core import context, mainwindow, measure
from .hud import BOTTOM, Hud, alive

SETTLE_MS = 120


class _Observer:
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


class SelectionInfo:
    name = "selection_info"

    def __init__(self):
        self._hud = None
        self._observer = None
        self._timer = None
        self._view_connection = None

    def activate(self) -> None:
        from ..core import settings

        if not settings.selection_info_enabled():
            return
        self._hud = Hud(BOTTOM)
        self._timer = QtCore.QTimer()
        self._timer.setSingleShot(True)
        self._timer.setInterval(SETTLE_MS)
        self._timer.timeout.connect(self._update)
        self._observer = _Observer(self._timer.start)
        Gui.Selection.addObserver(self._observer)
        self._view_connection = mainwindow.connect_view_activated(lambda *_a: self._timer.start())
        self._update()

    def deactivate(self) -> None:
        if self._observer is not None:
            Gui.Selection.removeObserver(self._observer)
            self._observer = None
        mainwindow.disconnect(self._view_connection)
        self._view_connection = None
        if self._timer is not None:
            self._timer.stop()
            self._timer = None
        if self._hud is not None:
            if alive(self._hud):
                self._hud.stop()
            self._hud = None

    def _update(self) -> None:
        if self._hud is None:
            return
        if not alive(self._hud):
            self._hud = Hud(BOTTOM)
        view = mainwindow.active_3d_view()
        items = []
        if view is not None and context.edit_object() is None:
            items = measure.describe(measure.Picked.current())
        if not items:
            self._hud.hide()
            return
        self._hud.clear()
        for label, value in items:
            self._hud.add_separator()
            self._hud.add_label(label)
            self._hud.add_value(value)
        self._hud.show_over(view)
