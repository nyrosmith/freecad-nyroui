# SPDX-License-Identifier: MIT
"""Ring menu component: opens the radial menu for the current context.

Triggers:
- the FreeCAD command NyroUI_RingMenu (keyboard shortcut, default Shift+Space);
  holding the key, pointing at an item and releasing it selects the item;
- optionally a side mouse button (back/forward). FreeCAD's navigation styles
  do not use these buttons, so the ring menu cannot collide with rotating,
  panning or the regular context menu.
"""

import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

from ...core import commands, config, context, icons, mainwindow, palette, settings
from ...core.i18n import translate
from . import model
from .ring import Entry, RingMenu

COMMAND = "NyroUI_RingMenu"
MOUSE_BUTTONS = {
    "back": QtCore.Qt.MouseButton.BackButton,
    "forward": QtCore.Qt.MouseButton.ForwardButton,
}


def store() -> config.Store:
    return config.Store("ringmenu", model.validate)


def automatic_contexts(workbench: str) -> list:
    """Automatic contexts of a loaded workbench (see model.automatic_contexts)."""
    if not workbench or workbench == "NoneWorkbench":
        return []
    handler = Gui.listWorkbenches().get(workbench)
    title = (getattr(handler, "MenuText", "") or workbench) if handler else workbench
    try:
        toolbars = Gui.getWorkbench(workbench).getToolbarItems()
    except Exception:
        return []
    return model.automatic_contexts(workbench, title, toolbars)


class RingMenuComponent(QtCore.QObject):
    name = "ringmenu"

    def __init__(self):
        super().__init__()
        self._layout = None
        self._menu = None
        self._mouse_button = None
        self._automatic = {}  # workbench -> its automatic contexts, built on first use

    def activate(self) -> None:
        self._automatic = {}
        self._layout = model.parse(store().load())
        self._mouse_button = MOUSE_BUTTONS.get(settings.ring_mouse_button())
        if self._mouse_button is not None:
            QtWidgets.QApplication.instance().installEventFilter(self)

    def deactivate(self) -> None:
        QtWidgets.QApplication.instance().removeEventFilter(self)
        if self._menu is not None:
            self._menu.close()
        self._menu = None
        self._layout = None

    def open(self, from_shortcut: bool = False) -> None:
        if self._layout is None or self._menu is not None:
            return
        if not mainwindow.is_3d_view_active():
            return  # start page, drawings, spreadsheets: the contexts are about the 3D model
        now = context.situation()
        if now.workbench not in self._automatic and not self._layout.names(now.workbench):
            # The active workbench is loaded, so its toolbars are known at no cost.
            self._automatic[now.workbench] = automatic_contexts(now.workbench)
        ring = self._layout.context_for(now, self._automatic.get(now.workbench, ()))
        if ring is None:
            return
        commands.ensure_loaded(ring.load)
        colors = palette.current()
        entries = []
        for item in ring.items:
            entry = self._entry(item, colors)
            if entry is not None:
                entry.slot = item.slot if item.slot is not None else -1
                entries.append(entry)
        if not entries:
            return
        trigger_key = _shortcut_key() if from_shortcut else 0
        self._menu = RingMenu(translate(ring.title), entries, colors, trigger_key)
        self._menu.closed.connect(self._on_closed)
        self._menu.popup_at(QtGui.QCursor.pos())

    def _on_closed(self) -> None:
        self._menu = None

    def _entry(self, item: model.RingItem, colors):
        if item.is_submenu:
            children = [e for e in (self._entry(child, colors) for child in item.items) if e is not None]
            if not children:
                return None
            icon = icons.node_icon(item.icon, colors.text) if item.icon else QtGui.QIcon()
            return Entry(translate(item.title), children[0].icon if icon.isNull() else icon, children=children)
        actions = commands.actions(item.command)
        if not actions:
            return None
        if len(actions) == 1:
            action = actions[0]
            icon = icons.command_icon(item.command, action.icon(), colors.text)
            return Entry(commands.clean_text(action.text()), icon, action=action)
        # Group command: its variants become a submenu.
        children = [Entry(commands.clean_text(a.text()), a.icon(), action=a) for a in actions if a.text()]
        title = commands.clean_text(commands.info(item.command).get("menuText", "")) or children[0].text
        return Entry(title, children[0].icon, children=children)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 - Qt API
        if (event.type() == QtCore.QEvent.Type.MouseButtonPress
                and event.button() == self._mouse_button
                and isinstance(watched, QtWidgets.QWidget)
                and watched.window() is Gui.getMainWindow()):
            self.open()
            return True
        return False


def _shortcut_key() -> int:
    command = Gui.Command.get(COMMAND)
    sequence = QtGui.QKeySequence(command.getShortcut() if command else "")
    if sequence.isEmpty():
        return 0
    return sequence[0].key()
