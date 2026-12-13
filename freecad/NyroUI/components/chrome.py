# SPDX-License-Identifier: MIT
"""Hides FreeCAD's classic toolbars and menu bar while Nyro UI is active.

FreeCAD shows toolbars again on every workbench switch, so an event filter
re-hides any native toolbar that becomes visible. The visibility each toolbar
had before is recorded the first time Nyro UI touches it and restored exactly
on deactivation.

On a workbench switch FreeCAD saves the visibility of the toolbars it leaves
(hidden by Nyro UI) to its parameters, and the next workbench is set up from
them. Those parameters are therefore put back on deactivation, and if the
workbench changed meanwhile its toolbars are shown as the parameters say.

Qt only fires shortcuts of actions placed in visible
widgets, so actions of the hidden menus and toolbars that have a shortcut are
added to the main window while Nyro UI is active.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from ..core import mainwindow
from ..core.params import GroupSnapshot

TOOLBAR_PARAMS = "User parameter:BaseApp/MainWindow/Toolbars"


def _workbench():
    try:
        return Gui.activeWorkbench()
    except Exception:
        return None


def _workbench_name() -> str:
    workbench = _workbench()
    return workbench.name() if workbench is not None else ""


class Chrome(QtCore.QObject):
    name = "chrome"

    def __init__(self):
        super().__init__()
        self._visible_before = {}
        self._shortcut_actions = []
        self._menu_bar_visible = True
        self._active = False
        self._toolbar_params = GroupSnapshot(TOOLBAR_PARAMS)
        self._workbench = ""

    def activate(self) -> None:
        mw = mainwindow.main_window()
        self._active = True
        self._toolbar_params.take()
        self._workbench = _workbench_name()
        self._menu_bar_visible = mainwindow.menu_bar().isVisible()
        mainwindow.menu_bar().hide()
        mw.installEventFilter(self)
        self._hide_native_toolbars()
        self._keep_shortcuts(_menu_actions(mainwindow.menu_bar()))

    def deactivate(self) -> None:
        if not self._active:
            return
        self._active = False
        mw = mainwindow.main_window()
        mw.removeEventFilter(self)
        for action in self._shortcut_actions:
            mw.removeAction(action)
        self._shortcut_actions.clear()
        self._toolbar_params.restore()
        visible = self._visible_before
        if _workbench_name() != self._workbench:
            visible = _workbench_toolbars()
        for toolbar in mainwindow.native_toolbars():
            toolbar.removeEventFilter(self)
            if toolbar.objectName() in visible:
                toolbar.setVisible(visible[toolbar.objectName()])
        self._visible_before.clear()
        mainwindow.menu_bar().setVisible(self._menu_bar_visible)

    def force_restore(self) -> None:
        """Shows the menu bar and every toolbar FreeCAD offers in its View menu."""
        mainwindow.menu_bar().show()
        for toolbar in mainwindow.native_toolbars():
            if toolbar.toggleViewAction().isVisible():
                toolbar.show()

    def _hide_native_toolbars(self) -> None:
        if not self._active:
            return  # a queued call may arrive after deactivation
        for toolbar in mainwindow.native_toolbars():
            name = toolbar.objectName()
            if name not in self._visible_before:
                self._visible_before[name] = toolbar.isVisible()
                toolbar.installEventFilter(self)
            self._keep_shortcuts(toolbar.actions())
            toolbar.hide()

    def _keep_shortcuts(self, actions) -> None:
        mw = mainwindow.main_window()
        for action in actions:
            if action.isSeparator() or action.shortcut().isEmpty() or action in self._shortcut_actions:
                continue
            mw.addAction(action)
            self._shortcut_actions.append(action)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 - Qt API
        if not self._active:
            return False
        kind = event.type()
        if kind == QtCore.QEvent.Type.Show and watched is not mainwindow.main_window():
            # Hide at once: hidden only later, the toolbar takes room in the layout
            # for a moment and the ribbon is laid out narrow (visible flicker).
            self._hide_native_toolbars()
        elif kind == QtCore.QEvent.Type.ChildAdded and watched is mainwindow.main_window():
            # Workbenches create toolbars lazily; watch new ones before FreeCAD
            # shows them. They get their name only later, so sweep again then.
            child = event.child()
            if isinstance(child, QtWidgets.QToolBar):
                child.installEventFilter(self)
            QtCore.QTimer.singleShot(0, self._hide_native_toolbars)
        return False


def _workbench_toolbars() -> dict:
    """Visibility of every native toolbar as FreeCAD sets it up for the active
    workbench: its own toolbars as saved in the parameters, all others hidden."""
    workbench = _workbench()
    try:
        own = set(workbench.listToolbars()) if workbench is not None else set()
    except Exception:
        own = set()
    params = App.ParamGet(TOOLBAR_PARAMS)
    return {toolbar.objectName(): toolbar.objectName() in own and params.GetBool(toolbar.objectName(), True)
            for toolbar in mainwindow.native_toolbars()}


def _menu_actions(menu) -> list:
    result = []
    for action in menu.actions():
        if action.menu() is not None:
            result.extend(_menu_actions(action.menu()))
        else:
            result.append(action)
    return result
