# SPDX-License-Identifier: MIT
"""Timeline component: shows the history of the active PartDesign body.

Lives in a toolbar at the bottom of the main window, directly below the 3D
view, and is only visible while a PartDesign body is active. Updates are
driven by FreeCAD's document and selection observers; several notifications
in a row are collapsed into one refresh.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

from ...core import commands, mainwindow, palette, settings
from ...core.i18n import translate
from . import model
from .widget import TimelineBar

CONTAINER_NAME = "NyroUITimelineBar"
CONTEXT_COMMANDS = ("Std_Edit", "PartDesign_MoveTip", "Std_ToggleVisibility", "Std_ToggleSuppress", "Std_Delete")
RELEVANT_PROPERTIES = {"Group", "Tip", "Label", "Suppressed", "Visibility"}


class _Observer:
    """Forwards FreeCAD document, GUI document and selection events."""

    def __init__(self, timeline):
        self._timeline = timeline

    def _changed(self, *_args):
        self._timeline.schedule_refresh()

    slotCreatedObject = slotDeletedObject = slotRecomputedDocument = _changed  # noqa: N815
    slotActivateDocument = slotDeletedDocument = slotInEdit = slotResetEdit = _changed  # noqa: N815
    addSelection = removeSelection = setSelection = clearSelection = _changed  # noqa: N815

    def slotChangedObject(self, _obj, prop):  # noqa: N802 - FreeCAD API
        if prop in RELEVANT_PROPERTIES:
            self._timeline.schedule_refresh()


class Timeline:
    name = "timeline"

    def __init__(self):
        self._container = None
        self._bar = None
        self._observer = None
        self._items = []
        self._signature = None
        self._pending = False
        self._mdi_connection = None
        self._watcher = None

    def activate(self) -> None:
        if not settings.timeline_enabled():
            return
        mw = mainwindow.main_window()
        self._bar = TimelineBar(palette.current())
        strip = self._bar.strip
        strip.clicked.connect(self._select)
        strip.double_clicked.connect(self._edit)
        strip.context_requested.connect(self._context_menu)
        strip.tip_dropped.connect(self._move_tip)
        self._container = QtWidgets.QToolBar(translate("Timeline"), mw)
        self._container.setObjectName(CONTAINER_NAME)
        self._container.setMovable(False)
        self._container.setFloatable(False)
        self._container.toggleViewAction().setVisible(False)
        self._container.addWidget(self._bar)
        mw.addToolBar(QtCore.Qt.ToolBarArea.BottomToolBarArea, self._container)
        self._observer = _Observer(self)
        App.addDocumentObserver(self._observer)
        Gui.addDocumentObserver(self._observer)
        Gui.Selection.addObserver(self._observer)
        self._mdi_connection = mainwindow.connect_view_activated(self.schedule_refresh)
        self._watcher = palette.PaletteWatcher(self._restyle)
        self._signature = None
        self._refresh()

    def deactivate(self) -> None:
        if self._watcher is not None:
            self._watcher.stop()
            self._watcher = None
        if self._observer is not None:
            App.removeDocumentObserver(self._observer)
            Gui.removeDocumentObserver(self._observer)
            Gui.Selection.removeObserver(self._observer)
            self._observer = None
        mainwindow.disconnect(self._mdi_connection)
        self._mdi_connection = None
        if self._container is not None:
            mainwindow.main_window().removeToolBar(self._container)
            self._container.deleteLater()
        self._container = None
        self._bar = None

    def _restyle(self) -> None:
        self.deactivate()
        self.activate()

    # Refresh -----------------------------------------------------------------------

    def schedule_refresh(self, *_args) -> None:
        if not self._pending and self._bar is not None:
            self._pending = True
            QtCore.QTimer.singleShot(0, self._refresh)

    def _refresh(self) -> None:
        self._pending = False
        if self._bar is None:
            return
        body = _active_body()
        if body is None:
            self._container.hide()
            self._signature = None
            return
        items = model.entries(body)
        signature = (body.Document.Name, body.Name, tuple(items))
        if signature != self._signature:
            self._signature = signature
            self._items = items
            icons = {item.name: _icon(body.Document.getObject(item.name)) for item in items}
            tip = model.tip_index(items)
            self._bar.title.setText(body.Label)
            self._bar.strip.set_items(items, icons, tip)
            self._bar.update_scroll_height()
            self._bar.scroll_to_tip(tip)
        selected = _selected_names(body.Document)
        editing = _editing_name()
        self._bar.strip.set_state(selected, editing)
        focus = editing or next((n for n in selected if self._bar.strip.index_of(n) >= 0), "")
        index = self._bar.strip.index_of(focus) if focus else -1
        self._bar.set_selected_text(self._bar.strip.item_text(index) if index >= 0 else "")
        self._container.show()

    # Actions --------------------------------------------------------------------------

    def _select(self, name: str) -> None:
        body = _active_body()
        if body is None:
            return
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(body.Document.Name, name)

    def _edit(self, name: str) -> None:
        body = _active_body()
        if body is not None:
            Gui.getDocument(body.Document.Name).setEdit(name)

    def _context_menu(self, name: str, position: QtCore.QPoint) -> None:
        self._select(name)
        menu = QtWidgets.QMenu(self._bar)
        for command_id in CONTEXT_COMMANDS:
            actions = commands.actions(command_id)
            if actions:
                menu.addAction(actions[0])
        menu.exec(position)

    def _move_tip(self, boundary: int) -> None:
        name = model.tip_for_boundary(self._items, boundary)
        body = _active_body()
        if name is None or body is None:
            self.schedule_refresh()
            return
        # FreeCAD's own command also handles visibility and undo.
        self._select(name)
        Gui.runCommand("PartDesign_MoveTip")
        self.schedule_refresh()


def _active_body():
    doc = Gui.activeDocument()
    view = doc.activeView() if doc else None
    get_active = getattr(view, "getActiveObject", None)
    if get_active is None:
        return None
    try:
        return get_active("pdbody")
    except Exception:
        return None


def _icon(obj) -> QtGui.QIcon:
    try:
        icon = obj.ViewObject.Icon
        return icon if isinstance(icon, QtGui.QIcon) else QtGui.QIcon()
    except Exception:
        return QtGui.QIcon()


def _selected_names(doc) -> set:
    try:
        return {s.ObjectName for s in Gui.Selection.getSelectionEx(doc.Name, 1)}  # 1: resolved, i.e. the feature, not the body
    except Exception:
        return set()


def _editing_name() -> str:
    doc = Gui.activeDocument()
    in_edit = doc.getInEdit() if doc else None
    try:
        return in_edit.Object.Name if in_edit is not None else ""
    except Exception:
        return ""
