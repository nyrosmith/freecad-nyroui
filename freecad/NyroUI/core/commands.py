# SPDX-License-Identifier: MIT
"""Resolves FreeCAD command ids to QActions and loads workbenches on demand.

FreeCAD registers most commands only when their workbench is initialized
for the first time, and creates a command's QAction only when the command
is placed in a menu or toolbar. Components therefore never look up commands
themselves but always go through this module.
"""

from contextlib import contextmanager

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtGui

from . import mainwindow

_loading = False
_fallback_actions = {}


def is_loading_workbenches() -> bool:
    """True while workbenches are activated in the background to register commands."""
    return _loading


def is_loaded(workbench: str) -> bool:
    try:
        return hasattr(Gui.getWorkbench(workbench), "__Workbench__")
    except Exception:
        return False


def is_available(workbench: str) -> bool:
    return workbench in Gui.listWorkbenches()


def active_workbench() -> str:
    try:
        return Gui.activeWorkbench().name()
    except Exception:
        return ""


def ensure_loaded(workbenches) -> None:
    """Initializes the given workbenches without leaving them active.

    FreeCAD has no API to initialize a workbench without activating it, so
    each one is activated briefly (as FreeCAD's own background autoload does)
    and the previously active workbench is restored afterwards.
    """
    missing = [w for w in workbenches if is_available(w) and not is_loaded(w)]
    if not missing:
        return
    global _loading
    previous = active_workbench()
    mw = mainwindow.main_window()
    mw.setUpdatesEnabled(False)
    _loading = True
    try:
        for workbench in missing:
            try:
                Gui.activateWorkbench(workbench)
            except Exception as exc:
                App.Console.PrintWarning("Nyro UI: could not load %s: %s\n" % (workbench, exc))
        if previous:
            Gui.activateWorkbench(previous)
    finally:
        _loading = False
        mw.setUpdatesEnabled(True)


@contextmanager
def suppress_workbench_events():
    global _loading
    old, _loading = _loading, True
    try:
        yield
    finally:
        _loading = old


def exists(command_id: str) -> bool:
    return Gui.Command.get(command_id) is not None


def info(command_id: str) -> dict:
    command = Gui.Command.get(command_id)
    return command.getInfo() if command else {}


def actions(command_id: str) -> list:
    """QActions for a command: one for plain commands, several for group commands.

    Returns an empty list if the command does not exist (e.g. its workbench
    is not installed).
    """
    command = Gui.Command.get(command_id)
    if command is None:
        return []
    found = [a for a in command.getAction() if isinstance(a, QtGui.QAction)]
    if found:
        return found
    return [_fallback_action(command_id, command)]


def _fallback_action(command_id: str, command) -> QtGui.QAction:
    """Action for commands that FreeCAD has not placed in any menu or toolbar.

    Its enabled state is refreshed by refresh_fallback_states(), which
    components call on selection, document and edit-mode changes.
    """
    action = _fallback_actions.get(command_id)
    if action is None:
        data = command.getInfo()
        action = QtGui.QAction(mainwindow.main_window())
        action.setObjectName(command_id)
        action.setText(data.get("menuText", command_id))
        action.setToolTip(data.get("toolTip", ""))
        action.setStatusTip(data.get("statusTip", ""))
        pixmap = data.get("pixmap", "")
        if pixmap:
            icon = Gui.getIcon(pixmap)
            if isinstance(icon, QtGui.QIcon):
                action.setIcon(icon)
        action.triggered.connect(lambda _checked=False, c=command_id: Gui.runCommand(c))
        _fallback_actions[command_id] = action
    action.setEnabled(Gui.isCommandActive(command_id))
    return action


def refresh_fallback_states() -> None:
    for command_id, action in _fallback_actions.items():
        try:
            action.setEnabled(Gui.isCommandActive(command_id))
        except Exception:
            action.setEnabled(False)


def shortcut_conflicts(sequence: str, ignore: str = "") -> list:
    """Command ids already bound to the given key sequence."""
    if not sequence:
        return []
    return [c for c in Gui.Command.listByShortcut(sequence) if c != ignore]


def clean_text(text: str) -> str:
    """Removes mnemonic markers and trailing ellipsis noise from action texts."""
    return text.replace("&&", "\0").replace("&", "").replace("\0", "&")
