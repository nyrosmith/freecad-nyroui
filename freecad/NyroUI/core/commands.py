# SPDX-License-Identifier: MIT
"""Resolves FreeCAD command ids to QActions and loads workbenches on demand.

FreeCAD registers most commands only when their workbench is initialized
for the first time, and creates a command's QAction only when the command
is placed in a menu or toolbar. Components therefore never look up commands
themselves but always go through this module.
"""

import os
from contextlib import contextmanager

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui

from . import mainwindow, settings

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
        # Finish the main window layout while updates are still off, so it is
        # never painted with toolbars that were visible during the switch.
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.LayoutRequest)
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
    is not installed) or the user switched it off.
    """
    command = Gui.Command.get(command_id)
    if command is None or not settings.command_enabled(command_id):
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
        action.setWhatsThis(data.get("whatsThis", command_id))
        icon = pixmap_icon(data.get("pixmap", ""))
        if not icon.isNull():
            action.setIcon(icon)
        action.triggered.connect(lambda _checked=False, c=command_id: Gui.runCommand(c))
        _fallback_actions[command_id] = action
    action.setEnabled(Gui.isCommandActive(command_id))
    return action


def pixmap_icon(name: str) -> QtGui.QIcon:
    """Icon for a command's pixmap name, or a null icon if it does not exist.

    Gui.getIcon() logs "Cannot find icon" for unknown names (some FreeCAD
    commands, e.g. Part_PickCurveNet, name icons that do not exist), so the
    name is looked up silently first, the same way FreeCAD's BitmapFactory
    searches: absolute path, icon cache, Qt resources and icon search paths.
    """
    if not name or not _icon_exists(name):
        return QtGui.QIcon()
    icon = Gui.getIcon(name)
    return icon if isinstance(icon, QtGui.QIcon) else QtGui.QIcon()


def _icon_exists(name: str) -> bool:
    if os.path.isabs(name):
        return os.path.isfile(name)
    if Gui.isIconCached(name):
        return True
    return any(
        QtCore.QFile.exists(prefix + name + ext)
        for prefix in (":/icons/", "icons:")
        for ext in ("", ".svg", ".png", ".xpm")
    )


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
    # The "Nyro UI" submenu is a group command; FreeCAD reports it with the
    # shortcut of the entry it currently shows (Toggle), which is no conflict.
    from ..command_ids import MENU

    return [c for c in Gui.Command.listByShortcut(sequence) if c not in (ignore, MENU)]


def _menu_entry(command_id: str):
    """The action of a Nyro UI command in the "Nyro UI" submenu, or None.

    The Nyro UI commands have no action of their own, only an entry in this
    group command; FreeCAD binds their shortcuts to these entries, and
    Command.getShortcut() reports them only for commands with an own action."""
    from ..command_ids import MENU

    group = Gui.Command.get(MENU)
    for action in group.getAction() if group else []:
        name = action.property("CommandName")
        if name is not None and bytes(name) == command_id.encode():
            return action
    return None


def shortcut(command_id: str) -> str:
    """Key sequence of a command ("" for none), in FreeCAD's notation."""
    command = Gui.Command.get(command_id)
    if command is None:
        return ""
    text = command.getShortcut()
    if not text:
        entry = _menu_entry(command_id)
        if entry is not None:
            text = entry.shortcut().toString()
    return text


def set_shortcut(command_id: str, text: str) -> None:
    """Binds a command to a key sequence; takes effect at once."""
    command = Gui.Command.get(command_id)
    if command is None or text == shortcut(command_id):
        return
    command.setShortcut(text)  # saved by FreeCAD, used for the menu entry after a restart
    entry = _menu_entry(command_id)
    if entry is not None:
        entry.setShortcut(QtGui.QKeySequence(text))


def description(action) -> str:
    """Plain description of a command action.

    Since FreeCAD 26.3 an action's toolTip() is complete HTML (title,
    shortcut, description, command name), so it is neither embedded in a
    tooltip of our own nor searched. The status tip holds the description."""
    tip = action.statusTip()
    if tip:
        return tip
    tip = action.toolTip()
    if QtCore.Qt.mightBeRichText(tip):
        document = QtGui.QTextDocument()
        document.setHtml(tip)
        return document.toPlainText().strip()
    return tip


def clean_text(text: str) -> str:
    """Removes mnemonic markers and trailing ellipsis noise from action texts."""
    return text.replace("&&", "\0").replace("&", "").replace("\0", "&")
