# SPDX-License-Identifier: MIT
"""Ring menu component: opens the radial menu for the current context.

Triggers:
- the FreeCAD command NyroUI_RingMenu (keyboard shortcut, default Shift+Space);
  holding the key, pointing at an item and releasing it selects the item;
- optionally a side mouse button (back/forward). FreeCAD's navigation styles
  do not use these buttons, so the ring menu cannot collide with rotating,
  panning or the regular context menu.

A right click in the open ring changes it on the spot (see
prefs/ring_quick_edit): change or remove the command under the mouse, add one
on a free place, or open the ring editor.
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
        self._shown = None  # (ring, situation) of the open menu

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

    def open(self, from_shortcut: bool = False, at: QtCore.QPoint = None) -> None:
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
        for index, item in enumerate(ring.items):
            entry = self._entry(item, colors, (index, None))
            if entry is not None:
                entry.slot = item.slot if item.slot is not None else -1
                entries.append(entry)
        if not entries:
            return
        trigger_key = _shortcut_key() if from_shortcut else 0
        self._menu = RingMenu(translate(ring.title), entries, colors, trigger_key)
        self._menu.closed.connect(self._on_closed)
        self._menu.context_requested.connect(self._on_context)
        self._shown = (ring, now)
        self._menu.popup_at(at if at is not None else QtGui.QCursor.pos())

    def _on_closed(self) -> None:
        self._menu = None

    def _entry(self, item: model.RingItem, colors, path: tuple):
        """Entry of a ring item; path (index in the ring, index in its fan or
        None) is kept as the entry's ref for quick edits."""
        if item.is_submenu:
            children = [e for e in (self._entry(child, colors, (path[0], n)) for n, child in enumerate(item.items))
                        if e is not None]
            if not children:
                return None
            icon = icons.node_icon(item.icon, colors.text) if item.icon else QtGui.QIcon()
            return Entry(translate(item.title), children[0].icon if icon.isNull() else icon, children=children,
                         ref=path)
        actions = commands.actions(item.command)
        if not actions:
            return None
        if len(actions) == 1:
            action = actions[0]
            icon = icons.command_icon(item.command, action.icon(), colors.text)
            return Entry(commands.clean_text(action.text()), icon, action=action, ref=path)
        # Group command: its variants become a submenu.
        children = [Entry(commands.clean_text(a.text()), a.icon(), action=a, ref=path) for a in actions if a.text()]
        title = commands.clean_text(commands.info(item.command).get("menuText", "")) or children[0].text
        return Entry(title, children[0].icon, children=children, ref=path)

    # Quick edits ----------------------------------------------------------------------

    def _on_context(self, target, pos: QtCore.QPoint) -> None:
        """Right click in the open ring: what can be changed right there."""
        from ...prefs import ring_quick_edit as quick
        ring_menu = self._menu
        if ring_menu is None or self._shown is None:
            return
        ring, now = self._shown
        entry = ring_menu.entry(target)
        menu = QtWidgets.QMenu(ring_menu)
        heading = menu.addAction(translate("Ring: %s") % translate(ring.title))
        heading.setEnabled(False)
        menu.addSeparator()
        choices = {}
        if entry is not None:
            path = entry.ref
            item = quick.item_at(ring, path)
            name = translate(item.title) if item.is_submenu else commands.clean_text(
                commands.info(item.command).get("menuText", "")) or item.command
            if not item.is_submenu:
                action = menu.addAction(translate("Replace “%s”...") % name)
                choices[action] = lambda: self._pick(
                    target, translate("Replace “%s”") % name, lambda r, c: quick.replace(r, path, c))
            action = menu.addAction(translate("Remove “%s”") % name)
            choices[action] = lambda: self._change(lambda r: quick.remove(r, path))
        elif target is not None and target[0] == "free":
            slot = target[1]
            action = menu.addAction(translate("Add command here..."))
            choices[action] = lambda: self._pick(
                target, translate("Add to the ring"), lambda r, c: quick.add(r, slot, c))
        menu.addSeparator()
        choices[menu.addAction(translate("Edit ring menus..."))] = self._open_editor
        chosen = menu.exec(pos)
        if chosen in choices:
            choices[chosen]()
        elif self._menu is ring_menu:
            ring_menu.hold(None)

    def _pick(self, target, title: str, change) -> None:
        """Command popover next to the button; the chosen command goes into the ring."""
        from ...prefs import ring_quick_edit as quick
        from ...prefs.ring_popover import CommandPopover
        from .ring import BUTTON_RADIUS, RING_RADIUS
        ring, now = self._shown
        ring_menu = self._menu
        anchor = ring_menu.button_center(target)
        center = ring_menu.center_global()
        # The ring stays open behind the popover, its button highlighted.
        popover = CommandPopover(Gui.getMainWindow(), title, quick.catalog(ring, now.workbench), offer_group=False)
        popover.chosen.connect(lambda command_id: self._change(lambda r: change(r, command_id)))
        popover.destroyed.connect(lambda: self._menu is ring_menu and ring_menu.hold(None))
        # Beside the whole ring, on the side of the button.
        popover.show_beside(center, RING_RADIUS + BUTTON_RADIUS + 6, anchor.x() >= center.x())

    def _change(self, change, center: QtCore.QPoint = None) -> None:
        """Applies change(ring) to the ring that opened, saves, and opens the
        ring again where it was, so the result shows at once."""
        from ...prefs import ring_quick_edit as quick
        ring, now = self._shown
        if center is None and self._menu is not None:
            center = self._menu.center_global()
            self._menu.close()
        try:
            self._layout = quick.apply(ring.id, now, self._automatic.get(now.workbench, []), change)
        except (OSError, ValueError) as exc:
            QtWidgets.QMessageBox.warning(Gui.getMainWindow(), translate("Saving failed"), str(exc))
            return
        self._automatic.pop(now.workbench, None)  # the workbench may have own rings now
        if center is not None:
            QtCore.QTimer.singleShot(0, lambda: self.open(at=center))

    def _open_editor(self) -> None:
        from ...prefs.ring_editor import RingEditor
        if self._menu is not None:
            self._menu.close()
        editor = RingEditor(Gui.getMainWindow())
        if editor.exec():
            self._layout = model.parse(store().load())
            self._automatic = {}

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
