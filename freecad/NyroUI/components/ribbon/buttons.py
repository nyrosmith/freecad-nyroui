# SPDX-License-Identifier: MIT
"""Ribbon buttons bound to FreeCAD command actions.

Buttons do not use QToolButton.setDefaultAction, because that would always
show the action's own icon and prevent icon overrides. Instead each button
mirrors the action state (enabled, checked, tooltip, What's This) via
action.changed.
"""

import FreeCAD as App
from PySide import QtCore, QtGui, QtWidgets

from ...core import commands, icons, mainwindow
from ...core.i18n import translate
from ...core.palette import Colors

ICON_LARGE = 24
ICON_SMALL = 16
ROW_HEIGHT = 22
ROWS = 3
BODY_HEIGHT = ROW_HEIGHT * ROWS + 1
LARGE_MAX_TEXT = 12
LARGE_ICON_AREA = ICON_LARGE + 4  # icon plus the gap to its label
SPLIT_MARK = " \u25be"  # ▾ after the label of large buttons with a menu
SAVE = "Std_Save"
# Commands whose tooltip names the step they would undo or redo.
UNDO_REDO = {"Std_Undo": "UndoNames", "Std_Redo": "RedoNames"}
BADGE_SIZE = 6
FREECAD_COMMAND_CONTEXT = "Command"  # translation context of FreeCAD's command texts


def tooltip_html(action, detail: str = "", note: str = "") -> str:
    """Tooltip of a command: title (with `detail`, e.g. the undo step),
    shortcut, description and an optional `note` line."""
    title = commands.clean_text(action.text())
    tip = commands.description(action)
    if commands.clean_text(tip) == title:
        tip = ""
    shortcut = action.shortcut().toString(QtGui.QKeySequence.SequenceFormat.NativeText)
    head = "<b>%s</b>" % (title + (": " + detail.replace("<", "&lt;") if detail else ""))
    if shortcut:
        head += " &nbsp;<span style='opacity:0.7'>(%s)</span>" % shortcut
    if note:
        head += "<br><i>%s</i>" % note
    return head + ("<br>" + tip.replace("<", "&lt;") if tip else "")


def _undo_step(command_id: str) -> str:
    """Name of the step Undo or Redo would apply in the active document."""
    doc = App.ActiveDocument
    names = getattr(doc, UNDO_REDO[command_id], None) if doc is not None else None
    # FreeCAD stores the untranslated transaction name of most commands.
    return App.Qt.translate(FREECAD_COMMAND_CONTEXT, names[0]) if names else ""


def large_height(button: QtWidgets.QToolButton, text: str) -> int:
    """Height of a large button: icon, label lines and a little padding, no more.

    Qt centers the label in whatever height is left under the icon, so a
    taller button only adds a gap between icon and label.
    """
    if button.toolButtonStyle() == QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly:
        return ICON_LARGE + 10
    lines = text.count("\n") + 1 if text else 0
    return min(BODY_HEIGHT, LARGE_ICON_AREA + lines * button.fontMetrics().height() + 6)


def _wrap_large_text(text: str) -> str:
    """Splits long labels of large buttons into two lines at the middle space."""
    if len(text) <= LARGE_MAX_TEXT or " " not in text:
        return text
    middle = len(text) // 2
    spaces = [i for i, c in enumerate(text) if c == " "]
    split = min(spaces, key=lambda i: abs(i - middle))
    return text[:split] + "\n" + text[split + 1:]


class CommandButton(QtWidgets.QToolButton):
    """Button for one command. Group commands (several actions) get a dropdown."""

    def __init__(self, command_id: str, actions: list, size: str, show_label: bool,
                 colors: Colors, parent=None):
        super().__init__(parent)
        self.command_id = command_id
        self._actions = actions
        self._colors = colors
        self._current = next((a for a in actions if a.text()), actions[0])
        self.setAutoRaise(True)
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self._apply_size(size, show_label)
        if len(actions) > 1:
            menu = QtWidgets.QMenu(self)
            for action in actions:
                menu.addAction(action)
            menu.triggered.connect(self._on_menu_triggered)
            self.setMenu(menu)
            if self._size == "large":
                # Like a ribbon split button: the icon runs the command, the
                # label below ("New Sketch ▾") opens the menu. No side arrow.
                self.setProperty("nyroSplit", True)
                self.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.DelayedPopup)
            else:
                self.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.MenuButtonPopup)
            labeled = [a for a in actions if a.text()] or actions
            self._current = next((a for a in labeled if a.isEnabled()), labeled[0])
        self.clicked.connect(self._on_clicked)
        self._connections = [action.changed.connect(self._sync) for action in actions]
        self._sync()

    def _apply_size(self, size: str, show_label: bool) -> None:
        style = QtCore.Qt.ToolButtonStyle
        if size == "large":
            self.setIconSize(QtCore.QSize(ICON_LARGE, ICON_LARGE))
            self.setToolButtonStyle(style.ToolButtonTextUnderIcon if show_label else style.ToolButtonIconOnly)
            self.setMinimumWidth(ICON_LARGE + 22)
        else:
            self.setIconSize(QtCore.QSize(ICON_SMALL, ICON_SMALL))
            with_text = size == "medium" and show_label
            self.setToolButtonStyle(style.ToolButtonTextBesideIcon if with_text else style.ToolButtonIconOnly)
            self.setFixedHeight(ROW_HEIGHT)
        self._size = size

    def event(self, event) -> bool:
        # Built when shown: the undo step and the modified state change with
        # every edit, so a tooltip set beforehand would be out of date.
        if event.type() == QtCore.QEvent.Type.ToolTip:
            if self.command_id in UNDO_REDO:
                self.setToolTip(tooltip_html(self._current, _undo_step(self.command_id)))
            elif self.command_id == SAVE:
                note = translate("Unsaved changes") if mainwindow.document_modified() else ""
                self.setToolTip(tooltip_html(self._current, note=note))
        return super().event(event)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt API
        super().paintEvent(event)
        if self.command_id == SAVE and mainwindow.document_modified():
            # A dot at the icon's top right marks unsaved changes.
            icon = self.iconSize()
            x = (self.width() + icon.width()) // 2 if self._size == "large" else 3 + icon.width()
            painter = QtGui.QPainter(self)
            painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            painter.setPen(QtCore.Qt.PenStyle.NoPen)
            painter.setBrush(self._colors.accent)
            painter.drawEllipse(QtCore.QRectF(x - BADGE_SIZE / 2 - 1, 2, BADGE_SIZE, BADGE_SIZE))
            painter.end()

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt API
        below_icon = event.position().y() > LARGE_ICON_AREA
        if self.property("nyroSplit") and below_icon and self.isEnabled():
            self.showMenu()
            return
        super().mousePressEvent(event)

    def _on_clicked(self) -> None:
        if self._current.isEnabled():
            self._current.trigger()

    def _on_menu_triggered(self, action) -> None:
        self._current = action
        self._sync()

    def _sync(self) -> None:
        try:
            action = self._current
            fallback = action.icon()
            self.setIcon(icons.command_icon(self.command_id, fallback, self._colors.text))
            text = commands.clean_text(action.text())
            if self._size == "large":
                text = _wrap_large_text(text)
                if self.property("nyroSplit"):
                    text += SPLIT_MARK
                self.setFixedHeight(large_height(self, text))
            self.setText(text)
            self.setToolTip(tooltip_html(action))
            self.setStatusTip(action.statusTip())
            # FreeCAD's What's This mode (Shift+F1) opens the help page named
            # here. Some group entries have none; the group's page is next best.
            self.setWhatsThis(action.whatsThis() or self.command_id)
            self.setEnabled(any(a.isEnabled() for a in self._actions))
            self.setCheckable(action.isCheckable())
            if action.isCheckable():
                self.setChecked(action.isChecked())
        except RuntimeError:
            pass  # action or button already deleted

    def disconnect_actions(self) -> None:
        for connection in self._connections:
            QtCore.QObject.disconnect(connection)
        self._connections.clear()


def add_actions_to_menu(menu: QtWidgets.QMenu, command_id: str, actions: list):
    """Adds a command to a menu; group commands become a submenu.
    Returns the submenu, or None for a single action."""
    if len(actions) == 1:
        menu.addAction(actions[0])
        return None
    info = commands.info(command_id)
    sub = menu.addMenu(actions[0].icon(), commands.clean_text(info.get("menuText") or actions[0].text()))
    for action in actions:
        sub.addAction(action)
    return sub
