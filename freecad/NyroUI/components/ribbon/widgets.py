# SPDX-License-Identifier: MIT
"""Qt widgets of the ribbon: groups, pages (one per tab) and the bar itself.

Widgets only draw what they are given. Which tabs exist, which one is
selected and which commands are available is decided by the ribbon
component (component.py).
"""

from dataclasses import dataclass

from PySide import QtCore, QtGui, QtWidgets

from ...core import commands, palette
from ...core.i18n import translate
from ...core.palette import Colors
from . import fit
from .buttons import BODY_HEIGHT, ICON_LARGE, ROWS, CommandButton, add_actions_to_menu, large_height
from .model import Tab, effective_size

GROUP_SPACING = 2
# Auto-hide: the mouse must rest this long on the tab row before the ribbon
# opens (passing over it does not count), and may be outside this long
# before it closes again.
HOVER_OPEN_MS = 150
HOVER_CLOSE_MS = 400


@dataclass
class ResolvedItem:
    command_id: str
    actions: list
    size: str
    pinned: bool


EDIT_MIN_WIDTH = 72  # an edited group without pinned commands stays a drop target

class _MenuContextFilter(QtCore.QObject):
    """Right click on a command in a group menu: reports the command, with the
    menu kept open and the entry highlighted, so the context menu shows next
    to what was clicked. Without it, QMenu would run the command on a right
    click. The ribbon closes the menus once something is chosen."""

    def __init__(self, on_request, parent=None):
        super().__init__(parent)
        self._on_request = on_request
        self._commands = {}  # menu entry (QAction) -> command id
        self._held = None  # menu whose right-clicked entry stays highlighted

    def watch(self, menu: QtWidgets.QMenu, items: list) -> None:
        for item in items:
            sub = add_actions_to_menu(menu, item.command_id, item.actions)
            entries = sub.actions() + [sub.menuAction()] if sub is not None else item.actions
            for entry in entries:
                self._commands[entry] = item.command_id
            if sub is not None:
                sub.installEventFilter(self)
        menu.installEventFilter(self)

    def watch_variants(self, menu: QtWidgets.QMenu, command_id: str) -> None:
        """Dropdown of a group command: all its variants belong to one command."""
        for entry in menu.actions():
            self._commands[entry] = command_id
        menu.installEventFilter(self)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 - Qt API
        kind = event.type()
        if watched is self._held:
            # QMenu drops the highlight when the mouse moves on into the
            # context menu; keep it until the mouse is back in this menu.
            if kind == QtCore.QEvent.Type.Leave:
                return True
            if kind in (QtCore.QEvent.Type.MouseMove, QtCore.QEvent.Type.Enter):
                self._held = None
        types = (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.MouseButtonRelease)
        if kind not in types or event.button() != QtCore.Qt.MouseButton.RightButton:
            return False
        action = watched.actionAt(event.position().toPoint())
        command_id = self._commands.get(action)
        if command_id:
            watched.setActiveAction(action)
            if kind == QtCore.QEvent.Type.MouseButtonRelease:
                self._held = watched
                # Beside the entry, like a submenu, so the entry stays readable.
                pos = watched.mapToGlobal(watched.actionGeometry(action).topRight())
                # After the event: the context menu runs its own event loop.
                QtCore.QTimer.singleShot(0, lambda: self._on_request(command_id, pos))
        return True


class _ElidedTitle(QtWidgets.QLabel):
    """Group title that is elided in the middle, like the collapsed group button
    above it, when the ribbon squeezes the group below its size hint (a tab
    whose groups do not fit even fully collapsed). The size hint stays that of
    the full title."""

    def __init__(self, title: str, parent=None):
        super().__init__(title, parent)
        self._full = title

    def sizeHint(self) -> QtCore.QSize:  # noqa: N802 - Qt API
        hint = super().sizeHint()
        metrics = self.fontMetrics()
        hint.setWidth(hint.width() + metrics.horizontalAdvance(self._full) - metrics.horizontalAdvance(self.text()))
        return hint

    def minimumSizeHint(self) -> QtCore.QSize:  # noqa: N802 - Qt API
        return self.sizeHint()

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt API
        super().resizeEvent(event)
        text = self.fontMetrics().elidedText(self._full, QtCore.Qt.TextElideMode.ElideMiddle,
                                             self.contentsRect().width())
        if text != self.text():
            self.setText(text)
            self.setToolTip(self._full if text != self._full else "")


class RibbonGroup(QtWidgets.QWidget):
    """One labeled group. Draws itself as configured or collapsed (levels of fit.py).

    Right clicks on the group, its buttons and its menu entries are reported
    through context_requested(group id, command id or "", global position).
    """

    context_requested = QtCore.Signal(str, str, QtCore.QPoint)

    def __init__(self, group_id: str, title: str, items: list, show_labels: bool, colors: Colors,
                 priority: int = 0, collapse: str = "auto", parent=None):
        super().__init__(parent)
        self.group_id = group_id
        self.title = title
        self.priority = priority
        self.collapse = collapse
        self._items = items
        # A group without pinned commands is always shown as one button with
        # a menu of all its commands (the most reduced level of fit.py).
        self._always_collapsed = not any(i.pinned for i in items)
        self._show_labels = show_labels
        self._colors = colors
        self._editing = False
        self._level = None  # (level, extras); None until built
        self._width_cache = {}
        self._buttons = []
        self._menu_filter = _MenuContextFilter(self._request_context, self)
        self.setObjectName("NyroUIRibbonGroup")
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(4, 2, 4, 0)
        outer.setSpacing(0)
        self._body = QtWidgets.QWidget(self)
        self._body.setFixedHeight(BODY_HEIGHT)
        self._body_layout = QtWidgets.QHBoxLayout(self._body)
        self._body_layout.setContentsMargins(0, 0, 0, 0)
        self._body_layout.setSpacing(1)
        outer.addWidget(self._body)
        # Title row: a plain label, or a menu button "Title ▾" while some
        # commands of the group are not shown (see set_level).
        title_row = QtWidgets.QHBoxLayout()
        title_row.setContentsMargins(0, 0, 0, 0)
        title_row.setSpacing(0)
        title_row.addStretch(1)
        self._label = _ElidedTitle(title, self)
        self._label.setObjectName("NyroUIGroupTitle")
        self._label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        title_row.addWidget(self._label)
        unpinned = [i for i in items if not i.pinned]
        has_title_menu = unpinned and not self._always_collapsed
        self._menu_title = self._title_menu_button(unpinned) if has_title_menu else None
        if self._menu_title is not None:
            title_row.addWidget(self._menu_title)
        title_row.addStretch(1)
        outer.addLayout(title_row)

    @property
    def level(self) -> int:
        return self._level[0] if self._level else None

    def set_editing(self) -> None:
        """Shown while the group is edited in place: its pinned commands at full
        size, never collapsed, without the title menu (the editor shows it)."""
        self._editing = True
        self._always_collapsed = False
        self._body.setMinimumWidth(EDIT_MIN_WIDTH)
        self._width_cache.clear()
        self._level = None

    @property
    def command_buttons(self) -> list:
        return [b for b in self._buttons if isinstance(b, CommandButton)]

    @property
    def has_extras(self) -> bool:
        """True if some commands are not pinned (in the menu behind the title)."""
        return self._menu_title is not None

    def width_at(self, level: int, extras: bool = False) -> int:
        key = (level, extras)
        if key not in self._width_cache:
            current = self._level
            self.set_level(level, extras)
            self._width_cache[key] = self.sizeHint().width()
            if current is not None:
                self.set_level(*current)
        return self._width_cache[key]

    def set_level(self, level: int, extras: bool = False) -> None:
        if self._always_collapsed:
            level, extras = fit.MAX_LEVEL, False
        if (level, extras) == self._level:
            return
        self._level = (level, extras)
        self._clear()
        if level >= fit.MAX_LEVEL:
            self._build_collapsed()
        else:
            self._build(extras)
        has_menu = self._menu_title is not None and not extras and level < fit.MAX_LEVEL and not self._editing
        if self._menu_title is not None:
            self._menu_title.setVisible(has_menu)
        self._label.setVisible(not has_menu)
        self._body_layout.activate()
        self.layout().activate()

    def _clear(self) -> None:
        for button in self._buttons:
            if isinstance(button, CommandButton):
                button.disconnect_actions()
        self._buttons.clear()
        while self._body_layout.count():
            item = self._body_layout.takeAt(0)
            if item.widget() is not None:
                _discard(item.widget())
            elif item.layout() is not None:
                _delete_layout(item.layout())

    def _request_context(self, command_id: str, pos: QtCore.QPoint) -> None:
        self.context_requested.emit(self.group_id, command_id, pos)

    def contextMenuEvent(self, event) -> None:  # noqa: N802 - Qt API
        # Disabled buttons get no context menu events of their own; find the
        # command under the mouse so it can be pinned or unpinned anyway.
        widget = self.childAt(event.pos())
        while widget is not None and widget is not self and not isinstance(widget, CommandButton):
            widget = widget.parentWidget()
        command_id = widget.command_id if isinstance(widget, CommandButton) else ""
        self._request_context(command_id, event.globalPos())

    def _new_button(self, item: ResolvedItem, size: str) -> CommandButton:
        button = CommandButton(item.command_id, item.actions, size, self._show_labels, self._colors, self._body)
        button.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.CustomContextMenu)
        button.customContextMenuRequested.connect(
            lambda pos, b=button: self._request_context(b.command_id, b.mapToGlobal(pos))
        )
        if button.menu() is not None:
            self._menu_filter.watch_variants(button.menu(), button.command_id)
        self._buttons.append(button)
        return button

    def _build(self, extras: bool) -> None:
        column = None
        for item in (i for i in self._items if i.pinned or extras):
            size = item.size
            if not self._show_labels and size == "medium":
                size = "small"
            if size == "large":
                column = None
                # Top-aligned, so icons line up whether the label has one or two lines.
                self._body_layout.addWidget(self._new_button(item, size), 0, QtCore.Qt.AlignmentFlag.AlignTop)
                continue
            if column is None or column.count() >= ROWS:
                column = QtWidgets.QVBoxLayout()
                column.setSpacing(0)
                column.setContentsMargins(0, 0, 0, 0)
                column.setAlignment(QtCore.Qt.AlignmentFlag.AlignTop)
                self._body_layout.addLayout(column)
            column.addWidget(self._new_button(item, size), 0, QtCore.Qt.AlignmentFlag.AlignLeft)

    def _title_menu_button(self, items: list) -> QtWidgets.QToolButton:
        button = QtWidgets.QToolButton(self)
        button.setObjectName("NyroUIGroupMenu")
        button.setAutoRaise(True)
        button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        button.setText("%s \u25be" % self.title)
        button.setToolTip(translate("More commands: %s") % self.title)
        button.hide()
        button.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QtWidgets.QMenu(button)
        self._menu_filter.watch(menu, items)
        button.setMenu(menu)
        return button

    def _build_collapsed(self) -> None:
        """The whole group as one large button with a menu of all its commands."""
        button = QtWidgets.QToolButton(self._body)
        button.setObjectName("NyroUICollapsedGroup")
        button.setAutoRaise(True)
        button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        button.setText(self.title)
        button.setToolTip(self.title)
        first = self._items[0].actions[0] if self._items else None
        if first is not None:
            button.setIcon(first.icon())
        button.setIconSize(QtCore.QSize(ICON_LARGE, ICON_LARGE))
        style = QtCore.Qt.ToolButtonStyle
        button.setToolButtonStyle(style.ToolButtonTextUnderIcon if self._show_labels else style.ToolButtonIconOnly)
        button.setFixedHeight(large_height(button, button.text()))
        button.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QtWidgets.QMenu(button)
        self._menu_filter.watch(menu, self._items)
        button.setMenu(menu)
        self._buttons.append(button)
        self._body_layout.addWidget(button, 0, QtCore.Qt.AlignmentFlag.AlignTop)


def _discard(widget) -> None:
    # Hide right away: deleteLater() only runs on the next event loop pass.
    widget.hide()
    widget.setParent(None)
    widget.deleteLater()


def _delete_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        if item.widget() is not None:
            _discard(item.widget())
        elif item.layout() is not None:
            _delete_layout(item.layout())
    layout.deleteLater()


class RibbonPage(QtWidgets.QWidget):
    """Content of one tab: its groups, fitted to the available width.
    Forwards right clicks as context_requested(group id, command id, position)."""

    context_requested = QtCore.Signal(str, str, QtCore.QPoint)

    def __init__(self, groups: list, colors: Colors, show_unpinned: bool = False, parent=None,
                 editing: str = ""):
        super().__init__(parent)
        self._groups = groups
        self._editing = editing  # id of the group edited in place: always at full size
        for group in groups:
            if group.group_id == editing:
                group.set_editing()
        for group in groups:
            group.context_requested.connect(self.context_requested)
        self._show_unpinned = show_unpinned
        self.setObjectName("NyroUIRibbonPage")
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(4, 0, 4, 2)
        layout.setSpacing(GROUP_SPACING)
        for n, group in enumerate(groups):
            if n:
                line = QtWidgets.QFrame(self)
                line.setObjectName("NyroUIGroupSeparator")
                line.setFrameShape(QtWidgets.QFrame.Shape.VLine)
                line.setFixedWidth(1)
                layout.addWidget(line)
            layout.addWidget(group)
        layout.addStretch(1)
        if not groups:
            empty = QtWidgets.QLabel(translate("No commands available for this tab."), self)
            empty.setObjectName("NyroUIGroupTitle")
            layout.insertWidget(0, empty)

    def contextMenuEvent(self, event) -> None:  # noqa: N802 - Qt API
        self.context_requested.emit("", "", event.globalPos())

    def group(self, group_id: str):
        return next((g for g in self._groups if g.group_id == group_id), None)

    def sizeHint(self) -> QtCore.QSize:  # noqa: N802 - Qt API
        # The page takes the width it is given and fits its groups into it.
        return QtCore.QSize(200, super().sizeHint().height())

    def minimumSizeHint(self) -> QtCore.QSize:  # noqa: N802 - Qt API
        return QtCore.QSize(0, super().minimumSizeHint().height())

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt API
        super().resizeEvent(event)
        self.refit()

    def refit(self) -> None:
        if not self._groups:
            return
        margins = self.layout().contentsMargins()
        separators = (len(self._groups) - 1) * (1 + 2 * GROUP_SPACING)
        available = self.width() - margins.left() - margins.right() - separators - GROUP_SPACING * len(self._groups)
        widths = [{level: g.width_at(0 if g.group_id == self._editing else level) for level in fit.LEVELS}
                  for g in self._groups]
        extra_widths = [
            {level: g.width_at(level, True) for level in fit.LEVELS if level < fit.MAX_LEVEL}
            if g.has_extras and self._show_unpinned else None
            for g in self._groups
        ]
        priorities = [g.priority for g in self._groups]
        collapse = ["never" if g.group_id == self._editing else g.collapse for g in self._groups]
        levels = fit.fit_levels(widths, available, priorities, collapse)
        extras = fit.fit_extras(levels, widths, extra_widths, available, priorities)
        for group, level, shown in zip(self._groups, levels, extras):
            if group.group_id == self._editing:
                level, shown = 0, False
            group.set_level(level, shown)


def build_groups(tab: Tab, default_size: str, show_labels: bool, colors: Colors) -> list:
    """Resolves a tab's items to actions. Unknown commands are skipped."""
    groups = []
    for group in tab.groups:
        if group.hidden:
            continue
        items = []
        for item in group.items:
            actions = commands.actions(item.command)
            if actions:
                size = effective_size(item, group, tab, default_size)
                items.append(ResolvedItem(item.command, actions, size, item.pinned))
        if items:
            title = group.title if tab.automatic else translate(group.title)
            groups.append(RibbonGroup(group.id, title, items, show_labels, colors, group.priority,
                                      group.collapse))
    return groups


def _rgba(color: QtGui.QColor, opacity: float) -> str:
    return "rgba(%d, %d, %d, %d)" % (color.red(), color.green(), color.blue(), round(opacity * 255))


def stylesheet(colors: Colors) -> str:
    """Same language as the model tree: quiet translucent pills, the theme
    accent for what is checked or current, slightly smaller text."""
    base = QtWidgets.QApplication.font().pointSizeF()
    accent = palette.strong_accent(colors)
    c = {
        "small_font": "%.1fpt" % max(7.0, base * 0.85),
        "button_font": "%.1fpt" % max(7.5, base * 0.9),
        "pill_hover": _rgba(colors.text, 0.08),
        "pill_hover_edge": _rgba(colors.text, 0.18),
        "pill_on": _rgba(accent, 0.22),
        "pill_on_edge": _rgba(accent, 0.7),
        "faint": _rgba(colors.text, 0.13),
        "strong_accent": accent.name(),
        "window": colors.window.name(),
        "text": colors.text.name(),
        "muted": colors.muted_text.name(),
        "border": colors.border.name(),
        "hover": colors.hover.name(),
        "pressed": colors.pressed.name(),
        "accent": colors.accent.name(),
        "accent_text": colors.accent_text.name(),
    }
    return """
#NyroUIRibbon, #NyroUIRibbonBody, #NyroUIRibbonPage, #NyroUIRibbonGroup { background: %(window)s; color: %(text)s; }
#NyroUIRibbon QToolButton, #NyroUIRibbonPopup QToolButton {
    color: %(text)s; background: transparent; border: 1px solid transparent; border-radius: 5px; padding: 1px 3px; }
#NyroUIRibbonBody QToolButton, #NyroUIRibbonPopup QToolButton { font-size: %(button_font)s; }
#NyroUIRibbon QToolButton:hover, #NyroUIRibbonPopup QToolButton:hover {
    background: %(pill_hover)s; border-color: %(pill_hover_edge)s; }
#NyroUIRibbon QToolButton:pressed, #NyroUIRibbon QToolButton:checked,
#NyroUIRibbonPopup QToolButton:pressed, #NyroUIRibbonPopup QToolButton:checked {
    background: %(pill_on)s; border-color: %(pill_on_edge)s; }
#NyroUIRibbon QToolButton:disabled, #NyroUIRibbonPopup QToolButton:disabled { color: %(muted)s; }
#NyroUIRibbon QToolButton::menu-button, #NyroUIRibbonPopup QToolButton::menu-button { border: none; width: 12px; }
#NyroUIGroupTitle { color: %(muted)s; font-size: %(small_font)s; padding: 1px 10px 1px 10px; background: transparent;
    border-top: 1px solid %(faint)s; }
#NyroUIRibbon QToolButton[nyroSplit="true"]::menu-indicator,
#NyroUIRibbonPopup QToolButton[nyroSplit="true"]::menu-indicator { image: none; width: 0; }
#NyroUIRibbon QToolButton#NyroUIGroupMenu, #NyroUIRibbonPopup QToolButton#NyroUIGroupMenu {
    color: %(text)s; font-size: %(small_font)s; padding: 1px 10px 1px 10px; border: none;
    border-top: 1px solid %(faint)s; border-radius: 0; }
#NyroUIRibbon QToolButton#NyroUIGroupMenu:hover, #NyroUIRibbonPopup QToolButton#NyroUIGroupMenu:hover {
    background: %(pill_hover)s; }
#NyroUIRibbon QToolButton#NyroUIGroupMenu::menu-indicator,
#NyroUIRibbonPopup QToolButton#NyroUIGroupMenu::menu-indicator { image: none; width: 0; }
#NyroUITopRow QToolButton#NyroUITab:disabled { color: %(muted)s; }
QLineEdit#NyroUISearch { border: 1px solid %(border)s; border-radius: 4px; padding: 2px 6px; margin: 2px 4px;
    background: %(window)s; color: %(text)s; }
QLineEdit#NyroUISearch:focus { border-color: %(accent)s; }
#NyroUIGroupSeparator { color: %(faint)s; background: %(faint)s; border: none; margin: 10px 0 10px 0; }
#NyroUITopRow { background: %(window)s; border-bottom: 1px solid %(border)s; }
#NyroUITopRow QToolButton#NyroUITab { border: none; border-radius: 0; padding: 3px 10px;
    border-bottom: 2px solid transparent; }
#NyroUITopRow QToolButton#NyroUITab:hover { background: %(pill_hover)s; }
#NyroUITopRow QToolButton#NyroUITab:checked { background: transparent; border-bottom: 2px solid %(strong_accent)s; font-weight: bold; }
#NyroUITopRow QToolButton#NyroUIContextTab { border: none; border-radius: 0; padding: 3px 10px; font-weight: bold;
    color: %(strong_accent)s; background: %(pill_on)s; border-bottom: 2px solid %(strong_accent)s; }
#NyroUITopRow QToolButton#NyroUIContextTab:hover { background: %(pill_on)s; }
#NyroUITopSeparator { background: %(faint)s; border: none; margin: 6px 4px; }
#NyroUIRibbonPopup { background: %(window)s; border: 1px solid %(border)s; }
#NyroUIRibbon[editing="true"] #NyroUIRibbonBody { border: 2px solid %(strong_accent)s; border-radius: 6px; }
#NyroUIEditBanner { background: %(pill_on)s; border-bottom: 1px solid %(pill_on_edge)s; }
#NyroUIEditBannerTitle { font-weight: bold; color: %(text)s; background: transparent; }
#NyroUIEditBannerHint { color: %(muted)s; background: transparent; }
#NyroUIRibbon QToolButton#NyroUIEditAdd { color: %(muted)s; border: 1px dashed %(faint)s; border-radius: 5px;
    padding: 2px 6px; }
#NyroUIEditMenuDivider { border: none; border-left: 1px dashed %(faint)s; margin: 4px 0 4px 3px; background: transparent; }
#NyroUIEditPopover, #NyroUIEditLibrary { background: %(window)s; color: %(text)s; border: 1px solid %(border)s;
    border-radius: 6px; }
""" % c


class RibbonBar(QtWidgets.QWidget):
    """Top row (menu, quick access, tabs, tools) above the active tab's page.

    In auto-hide mode the page area lives in a popup. It opens when the mouse
    rests on the tab row or a tab is clicked. It closes when the mouse has
    left tab row and popup for a moment, after a command was used, on an
    outside click, on Esc and when the application loses focus. Hovering
    never switches tabs: that can load a workbench.
    """

    tab_clicked = QtCore.Signal(str)
    collapse_toggled = QtCore.Signal(bool)
    # Right click anywhere in the ribbon: tab id, group id, command id (each
    # "" if not applicable) and global position.
    context_requested = QtCore.Signal(str, str, str, QtCore.QPoint)

    def __init__(self, colors: Colors, parent=None):
        super().__init__(parent)
        self.setObjectName("NyroUIRibbon")
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)
        self._colors = colors
        self._tab_buttons = {}
        self._expandable = []
        self._tools_expanded = False
        self._context_id = ""
        self._pages = {}
        self._collapsed = False
        self._watching = False
        self.setStyleSheet(stylesheet(colors))

        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.top_row = QtWidgets.QWidget(self)
        self.top_row.setObjectName("NyroUITopRow")
        self._top = QtWidgets.QHBoxLayout(self.top_row)
        self._top.setContentsMargins(2, 0, 2, 0)
        self._top.setSpacing(1)
        self.left_tools = QtWidgets.QHBoxLayout()
        self.left_tools.setSpacing(1)
        self._top.addLayout(self.left_tools)
        self._top.addWidget(self._top_separator())
        # Tabs that do not fit into the row move into an overflow menu.
        self._tabs_area = QtWidgets.QWidget(self.top_row)
        self._tabs_area.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred)
        self._tabs_layout = QtWidgets.QHBoxLayout(self._tabs_area)
        self._tabs_layout.setContentsMargins(0, 0, 0, 0)
        self._tabs_layout.setSpacing(0)
        self._tabs_layout.addStretch(1)
        self._top.addWidget(self._tabs_area, 1)
        self._overflow = QtWidgets.QToolButton(self.top_row)
        self._overflow.setObjectName("NyroUITab")
        self._overflow.setText("\u00bb")
        self._overflow.setToolTip(translate("More tabs"))
        self._overflow.setAutoRaise(True)
        self._overflow.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self._overflow.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        self._overflow.setMenu(QtWidgets.QMenu(self._overflow))
        self._overflow.hide()
        self._top.addWidget(self._overflow)
        self.right_tools = QtWidgets.QHBoxLayout()
        self.right_tools.setSpacing(1)
        self._top.addLayout(self.right_tools)
        outer.addWidget(self.top_row)

        self._tab_group = QtWidgets.QButtonGroup(self)
        self._tab_group.setExclusive(True)

        self.body = QtWidgets.QStackedWidget(self)
        self.body.setObjectName("NyroUIRibbonBody")
        outer.addWidget(self.body)

        # Not a Qt.Popup: that grabs the mouse, so hovering the tabs and
        # closing on leave would not work. Outside clicks are handled in
        # eventFilter while the popup is open.
        flags = (QtCore.Qt.WindowType.Tool | QtCore.Qt.WindowType.FramelessWindowHint
                 | QtCore.Qt.WindowType.WindowDoesNotAcceptFocus)
        self._popup = QtWidgets.QFrame(self, flags)
        self._popup.setObjectName("NyroUIRibbonPopup")
        self._popup.setStyleSheet(stylesheet(colors))
        popup_layout = QtWidgets.QVBoxLayout(self._popup)
        popup_layout.setContentsMargins(0, 0, 0, 0)
        self._popup.installEventFilter(self)
        self._tabs_area.installEventFilter(self)
        self._open_timer = self._single_shot(HOVER_OPEN_MS, self._open_on_hover)
        self._close_timer = self._single_shot(HOVER_CLOSE_MS, self._close_on_leave)

    def _single_shot(self, ms: int, slot) -> QtCore.QTimer:
        timer = QtCore.QTimer(self)
        timer.setSingleShot(True)
        timer.setInterval(ms)
        timer.timeout.connect(slot)
        return timer

    def _top_separator(self) -> QtWidgets.QFrame:
        line = QtWidgets.QFrame(self.top_row)
        line.setObjectName("NyroUITopSeparator")
        line.setFixedWidth(1)
        return line

    # Tabs -------------------------------------------------------------------

    def set_tabs(self, tabs: list, context_tab=None) -> None:
        """tabs: list of (tab_id, title, tooltip). context_tab: same tuple or None.

        While a context tab is shown (an object is being edited), the other
        tabs are disabled: they would switch the workbench in the middle of
        the edit.
        """
        for button in self._tab_buttons.values():
            self._tab_group.removeButton(button)
            self._tabs_layout.removeWidget(button)
            button.hide()
            button.deleteLater()
        self._tab_buttons.clear()
        entries = list(tabs) + ([context_tab] if context_tab else [])
        for tab_id, title, tooltip in entries:
            is_context = bool(context_tab) and tab_id == context_tab[0]
            button = QtWidgets.QToolButton(self.top_row)
            button.setObjectName("NyroUIContextTab" if is_context else "NyroUITab")
            button.setText(title)
            if context_tab and not is_context:
                button.setEnabled(False)
                tooltip = translate("Finish the current edit to use this tab.")
            button.setToolTip(tooltip)
            button.setCheckable(True)
            button.setAutoRaise(True)
            button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
            button.clicked.connect(lambda _checked=False, t=tab_id: self._on_tab_button(t))
            self._tab_group.addButton(button)
            self._tabs_layout.insertWidget(self._tabs_layout.count() - 1, button)
            self._tab_buttons[tab_id] = button
        self._context_id = context_tab[0] if context_tab else ""
        QtCore.QTimer.singleShot(0, self._fit_tabs)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt API
        super().resizeEvent(event)
        self._fit_tabs()

    def add_expandable_tool(self, button: QtWidgets.QToolButton) -> None:
        """A top-row tool that shows its text next to the icon when there is room."""
        button.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly)
        self._expandable.append(button)

    def _expansion_width(self) -> int:
        extra = 0
        style = QtCore.Qt.ToolButtonStyle
        for button in self._expandable:
            current = button.toolButtonStyle()
            button.setToolButtonStyle(style.ToolButtonTextBesideIcon)
            wide = button.sizeHint().width()
            button.setToolButtonStyle(style.ToolButtonIconOnly)
            extra += wide - button.sizeHint().width()
            button.setToolButtonStyle(current)
        return extra

    def _set_tools_expanded(self, expanded: bool) -> None:
        if expanded == self._tools_expanded:
            return
        self._tools_expanded = expanded
        style = QtCore.Qt.ToolButtonStyle
        for button in self._expandable:
            button.setToolButtonStyle(style.ToolButtonTextBesideIcon if expanded else style.ToolButtonIconOnly)

    def _fit_tabs(self) -> None:
        """Shows as many tabs as fit; the context tab and the selected tab first.

        Spare room goes to the labels of the tools on the right; tabs always
        take precedence over those labels.
        """
        buttons = list(self._tab_buttons.items())
        if not buttons:
            self._overflow.hide()
            return
        extra = self._expansion_width()
        compact_space = self._tabs_area.width() + (extra if self._tools_expanded else 0)
        tabs_total = sum(b.sizeHint().width() for _t, b in buttons)
        expand = bool(self._expandable) and tabs_total + extra + 24 <= compact_space
        self._set_tools_expanded(expand)
        available = compact_space - (extra if expand else 0)
        priority = [t for t, b in buttons if t == self._context_id or b.isChecked()]
        order = priority + [t for t, _ in buttons if t not in priority]
        used, overflow_width = 0, self._overflow.sizeHint().width()
        visible = set()
        for n, tab_id in enumerate(order):
            width = self._tab_buttons[tab_id].sizeHint().width()
            reserve = overflow_width if n < len(order) - 1 else 0
            if used + width + reserve <= available or not visible:
                visible.add(tab_id)
                used += width
        menu = self._overflow.menu()
        menu.clear()
        for tab_id, button in buttons:
            button.setVisible(tab_id in visible)
            if tab_id not in visible:
                action = menu.addAction(button.text())
                action.triggered.connect(lambda _checked=False, t=tab_id: self._on_tab_button(t))
        self._overflow.setVisible(len(visible) < len(buttons))

    def _on_tab_button(self, tab_id: str) -> None:
        self.tab_clicked.emit(tab_id)
        if self._collapsed:
            self._show_popup()

    def contextMenuEvent(self, event) -> None:  # noqa: N802 - Qt API
        self.context_requested.emit("", "", "", event.globalPos())

    def tab_button(self, tab_id: str):
        return self._tab_buttons.get(tab_id)

    def set_banner(self, banner) -> None:
        """Widget above the top row (the edit mode banner), or None to remove it."""
        old = getattr(self, "_banner", None)
        if old is not None:
            self.layout().removeWidget(old)
            old.hide()
            old.deleteLater()
        self._banner = banner
        if banner is not None:
            self.layout().insertWidget(0, banner)
            banner.show()

    def set_editing(self, editing: bool) -> None:
        """Edit mode: accent frame around the page, never auto-hidden."""
        if editing:
            self._collapsed_before_edit = self._collapsed
            self.set_collapsed(False)
        else:
            self.set_collapsed(getattr(self, "_collapsed_before_edit", self._collapsed))
        self.setProperty("editing", editing)
        self.style().unpolish(self.body)
        self.style().polish(self.body)

    def has_page(self, tab_id: str) -> bool:
        return tab_id in self._pages

    def set_page(self, tab_id: str, page: QtWidgets.QWidget) -> None:
        old = self._pages.pop(tab_id, None)
        if old is not None:
            self.body.removeWidget(old)
            old.deleteLater()
        self._pages[tab_id] = page
        self.body.addWidget(page)
        page.context_requested.connect(
            lambda group_id, command_id, pos, t=tab_id: self.context_requested.emit(t, group_id, command_id, pos)
        )
        for button in page.findChildren(QtWidgets.QToolButton):
            button.clicked.connect(self._close_popup_after_command)

    def clear_pages(self) -> None:
        for page in self._pages.values():
            self.body.removeWidget(page)
            page.deleteLater()
        self._pages.clear()

    def show_tab(self, tab_id: str) -> None:
        button = self._tab_buttons.get(tab_id)
        if button is not None:
            button.setChecked(True)
            if not button.isVisible():
                self._fit_tabs()
        page = self._pages.get(tab_id)
        if page is not None:
            self.body.setCurrentWidget(page)
            QtCore.QTimer.singleShot(0, page.refit)

    # Auto-hide --------------------------------------------------------------

    def set_collapsed(self, collapsed: bool) -> None:
        if collapsed == self._collapsed:
            return
        self._collapsed = collapsed
        if collapsed:
            self.layout().removeWidget(self.body)
            self._popup.layout().addWidget(self.body)
        else:
            self._hide_popup()
            self._popup.layout().removeWidget(self.body)
            self.layout().addWidget(self.body)
        self.body.show()

    def _show_popup(self) -> None:
        self._close_timer.stop()
        origin = self.mapToGlobal(QtCore.QPoint(0, self.top_row.height()))
        self._popup.setFixedWidth(self.width())
        self._popup.move(origin)
        self._watch_application(True)
        self._popup.show()
        self._popup.raise_()
        page = self.body.currentWidget()
        if page is not None:
            QtCore.QTimer.singleShot(0, page.refit)

    def _hide_popup(self) -> None:
        self._open_timer.stop()
        self._close_timer.stop()
        self._popup.hide()
        self._watch_application(False)

    def _watch_application(self, on: bool) -> None:
        """Outside clicks, Esc and focus loss matter only while the popup is open."""
        if on == self._watching:
            return
        self._watching = on
        app = QtWidgets.QApplication.instance()
        if on:
            app.installEventFilter(self)
            app.applicationStateChanged.connect(self._on_application_state)
        else:
            app.removeEventFilter(self)
            app.applicationStateChanged.disconnect(self._on_application_state)

    def _on_application_state(self, state) -> None:
        if state != QtCore.Qt.ApplicationState.ApplicationActive:
            self._hide_popup()

    def _open_on_hover(self) -> None:
        if self._collapsed and self._under_mouse(self._tabs_area):
            self._show_popup()

    def _close_on_leave(self) -> None:
        if not self._popup.isVisible():
            return
        if QtWidgets.QApplication.activePopupWidget() is not None:
            # A menu from the ribbon is open; check again once it is gone.
            self._close_timer.start()
        elif not (self._under_mouse(self._popup) or self._under_mouse(self._tabs_area)):
            self._hide_popup()

    @staticmethod
    def _under_mouse(widget: QtWidgets.QWidget) -> bool:
        return widget.isVisible() and widget.rect().contains(widget.mapFromGlobal(QtGui.QCursor.pos()))

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 - Qt API
        kind = event.type()
        if watched is self._tabs_area or watched is self._popup:
            if kind == QtCore.QEvent.Type.Enter:
                self._close_timer.stop()
                if watched is self._tabs_area and self._collapsed and not self._popup.isVisible():
                    self._open_timer.start()
            elif kind == QtCore.QEvent.Type.Leave:
                self._open_timer.stop()
                if self._popup.isVisible():
                    self._close_timer.start()
        if self._popup.isVisible():
            if kind == QtCore.QEvent.Type.MouseButtonPress and isinstance(watched, QtWidgets.QWidget):
                inside = watched.window() is self._popup or self.top_row.isAncestorOf(watched) \
                    or watched is self.top_row
                if not inside and QtWidgets.QApplication.activePopupWidget() is None:
                    self._hide_popup()
            elif kind == QtCore.QEvent.Type.KeyPress and event.key() == QtCore.Qt.Key.Key_Escape \
                    and QtWidgets.QApplication.activePopupWidget() is None:
                self._hide_popup()
                return True
        return super().eventFilter(watched, event)

    def _close_popup_after_command(self) -> None:
        button = self.sender()
        if self._collapsed and button is not None and button.menu() is None:
            self._hide_popup()

    def refresh_tools(self) -> None:
        """Re-evaluates the room for tool labels, e.g. after a label changed."""
        QtCore.QTimer.singleShot(0, self._fit_tabs)

    def dispose(self) -> None:
        self._hide_popup()
        self._tabs_area.removeEventFilter(self)
        self._popup.removeEventFilter(self)
        self._popup.deleteLater()
