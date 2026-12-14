# SPDX-License-Identifier: MIT
"""Ribbon component: owns the ribbon while Nyro UI is active.

Decides which tabs exist and which one is shown:
- Clicking a tab loads the workbenches its commands need and activates the
  tab's workbench, so FreeCAD's menus and context menus match the tab.
- When FreeCAD switches the workbench itself (e.g. via the workbench menu),
  the tab for that workbench is shown; workbenches without a tab get an
  automatic tab built from their own toolbars.
- While an object is in edit mode (e.g. a sketch), the matching context tab
  is shown and selected.
- "Customize ribbon..." starts the edit mode (edit_mode.py); meanwhile tab
  clicks, workbench and edit changes only concern the edit session.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

from ...core import commands, config, context, icons, mainwindow, palette, settings
from ...command_ids import NOT_SEARCHABLE, PREFS_GROUP, PREFS_PAGE_GENERAL, PREFS_PAGE_RIBBON
from ...core.i18n import translate
from . import model
from .buttons import SAVE, CommandButton
from .edit_mode import EditSession
from .group_edit import GroupEditor
from .. import shortcut_help
from .search import SearchEntry, SearchField
from .widgets import RibbonBar, RibbonPage, build_groups

CONTAINER_NAME = "NyroUIRibbonBar"


def store() -> config.Store:
    return config.Store("ribbon", model.validate)


class _EditObserver:
    """FreeCAD document observer forwarding edit-mode changes."""

    def __init__(self, ribbon):
        self._ribbon = ribbon

    def slotInEdit(self, view_provider):  # noqa: N802 - FreeCAD API
        self._ribbon.on_edit_changed()

    def slotResetEdit(self, view_provider):  # noqa: N802 - FreeCAD API
        self._ribbon.on_edit_changed()


class _SelectionObserver:
    def __init__(self, ribbon):
        self._ribbon = ribbon

    def addSelection(self, *args):  # noqa: N802 - FreeCAD API
        commands.refresh_fallback_states()

    def removeSelection(self, *args):  # noqa: N802 - FreeCAD API
        commands.refresh_fallback_states()

    def clearSelection(self, *args):  # noqa: N802 - FreeCAD API
        commands.refresh_fallback_states()


class Ribbon:
    name = "ribbon"

    def __init__(self):
        self._container = None
        self._bar = None
        self._layout = None
        self._colors = None
        self._current_tab = ""
        self._known_workbench = ""
        self._auto_tab = None
        self._context_tab = None
        self._wb_connection = None
        self._edit_observer = None
        self._selection_observer = None
        self._tool_buttons = []
        self._watcher = None
        self._search = None
        self._wb_button = None
        self._search_loaded = False
        self._edit = None
        self._modified_watcher = None

    # Lifecycle ----------------------------------------------------------------

    def activate(self) -> None:
        self._layout = model.parse(store().load())
        self._colors = palette.current()
        mw = mainwindow.main_window()

        self._bar = RibbonBar(self._colors)
        self._bar.tab_clicked.connect(self.select_tab)
        self._bar.context_requested.connect(self._show_context_menu)
        self._build_tools()

        self._container = QtWidgets.QToolBar(translate("Ribbon"), mw)
        self._container.setObjectName(CONTAINER_NAME)
        self._container.setMovable(False)
        self._container.setFloatable(False)
        self._container.toggleViewAction().setVisible(False)
        self._container.setContentsMargins(0, 0, 0, 0)
        self._container.layout().setContentsMargins(0, 0, 0, 0)
        self._container.layout().setSpacing(0)
        self._container.setStyleSheet("QToolBar#%s { border: none; padding: 0; spacing: 0; }" % CONTAINER_NAME)
        self._container.addWidget(self._bar)
        mw.addToolBar(QtCore.Qt.ToolBarArea.TopToolBarArea, self._container)
        self._container.show()

        self._wb_connection = mainwindow.connect_workbench_activated(self._on_workbench_activated)
        self._edit_observer = _EditObserver(self)
        Gui.addDocumentObserver(self._edit_observer)
        self._selection_observer = _SelectionObserver(self)
        Gui.Selection.addObserver(self._selection_observer)

        self._refresh_tab_buttons()
        self._bar.set_collapsed(settings.auto_hide())
        self._show_initial_tab()
        self._watcher = palette.PaletteWatcher(self._restyle)
        self._modified_watcher = mainwindow.ModifiedWatcher(self._on_modified_changed)

    def deactivate(self) -> None:
        if self._edit is not None:
            self._edit.dispose()  # an unfinished edit is discarded
            self._edit = None
        if self._watcher is not None:
            self._watcher.stop()
            self._watcher = None
        if self._modified_watcher is not None:
            self._modified_watcher.stop()
            self._modified_watcher = None
        mainwindow.disconnect(self._wb_connection)
        self._wb_connection = None
        if self._edit_observer is not None:
            Gui.removeDocumentObserver(self._edit_observer)
            self._edit_observer = None
        if self._selection_observer is not None:
            Gui.Selection.removeObserver(self._selection_observer)
            self._selection_observer = None
        for button in self._tool_buttons:
            if isinstance(button, CommandButton):
                button.disconnect_actions()
        self._tool_buttons.clear()
        if self._search is not None:
            self._search.dispose()
            self._search = None
        self._wb_button = None
        if self._bar is not None:
            for button in self._bar.findChildren(CommandButton):
                button.disconnect_actions()
            self._bar.dispose()
        if self._container is not None:
            mainwindow.main_window().removeToolBar(self._container)
            self._container.deleteLater()
        self._container = None
        self._bar = None
        self._auto_tab = None
        self._context_tab = None
        self._current_tab = ""
        icons.clear_cache()

    def _on_modified_changed(self) -> None:
        """Repaints the Save buttons, which mark unsaved changes."""
        if self._container is None:
            return
        for button in self._container.findChildren(CommandButton):
            if button.command_id == SAVE:
                button.update()

    # Theme changes ----------------------------------------------------------------

    def _restyle(self) -> None:
        """Rebuilds the ribbon with the new theme colors."""
        if self._bar is None:
            return
        current = self._current_tab
        self.deactivate()
        self.activate()
        if current and self._tab_by_id(current) is not None:
            self.select_tab(current)

    # Tabs -----------------------------------------------------------------------

    def _visible_tabs(self) -> list:
        tabs = []
        for tab in self._layout.tabs:
            if tab.hidden:
                continue
            if tab.workbench and not commands.is_available(tab.workbench):
                continue
            tabs.append(tab)
        if self._auto_tab is not None:
            tabs.append(self._auto_tab)
        return tabs

    def _tab_by_id(self, tab_id: str):
        for tab in self._visible_tabs():
            if tab.id == tab_id:
                return tab
        if self._context_tab is not None and self._context_tab.id == tab_id:
            return self._context_tab
        return None

    def _refresh_tab_buttons(self) -> None:
        entries = [_tab_entry(t) for t in self._visible_tabs()]
        context = _tab_entry(self._context_tab) if self._context_tab is not None else None
        self._bar.set_tabs(entries, context)
        if self._current_tab:
            self._bar.show_tab(self._current_tab)

    def select_tab(self, tab_id: str) -> None:
        if self._edit is not None:
            self._edit.tab_clicked(tab_id)
            return
        tab = self._tab_by_id(tab_id)
        if tab is None:
            return
        commands.ensure_loaded(tab.required_workbenches())
        if tab.workbench and tab is not self._context_tab and commands.active_workbench() != tab.workbench:
            with commands.suppress_workbench_events():
                Gui.activateWorkbench(tab.workbench)
        self._known_workbench = commands.active_workbench()
        self._show(tab)

    def _update_workbench_button(self) -> None:
        if self._wb_button is None:
            return
        name = commands.active_workbench()
        for action in commands.actions("Std_Workbench"):
            if action.objectName() == name:
                self._wb_button.setText(commands.clean_text(action.text()))
                if not action.icon().isNull():
                    self._wb_button.setIcon(action.icon())
                break
        self._wb_button.setToolTip(translate("Workbench") + ": " + self._wb_button.text())
        self._bar.refresh_tools()

    def _show(self, tab) -> None:
        self._update_workbench_button()
        if not self._bar.has_page(tab.id):
            groups = build_groups(tab, settings.button_size(), settings.show_labels(), self._colors)
            self._bar.set_page(tab.id, RibbonPage(groups, self._colors, settings.show_unpinned()))
        self._current_tab = tab.id
        self._bar.show_tab(tab.id)

    def _show_initial_tab(self) -> None:
        self._known_workbench = commands.active_workbench()
        if context.edit_type():
            self.on_edit_changed()
            return
        self._show_tab_for_workbench(commands.active_workbench())

    def _show_tab_for_workbench(self, workbench: str) -> None:
        tab = self._layout.tab_for_workbench(workbench)
        if tab is None:
            tab = self._make_auto_tab(workbench)
        if tab is not None:
            commands.ensure_loaded(tab.required_workbenches())
            self._show(tab)

    def _make_auto_tab(self, workbench: str):
        if not workbench or workbench == "NoneWorkbench":
            return None
        if self._auto_tab is not None and self._auto_tab.workbench == workbench:
            return self._auto_tab
        handler = Gui.listWorkbenches().get(workbench)
        title = getattr(handler, "MenuText", workbench) if handler else workbench
        try:
            items = Gui.activeWorkbench().getToolbarItems()
        except Exception:
            items = {}
        self._auto_tab = model.automatic_tab(workbench, title, items)
        self._refresh_tab_buttons()
        return self._auto_tab

    # FreeCAD events ---------------------------------------------------------------

    def _on_workbench_activated(self, _workbench: str) -> None:
        if commands.is_loading_workbenches():
            return
        # The signal can arrive before FreeCAD has finished switching, and
        # background loads emit it for workbenches that are not kept active.
        # Act on the workbench that is active once the switch is complete.
        QtCore.QTimer.singleShot(0, self._sync_with_active_workbench)

    def _sync_with_active_workbench(self) -> None:
        if self._bar is None or self._context_tab is not None or commands.is_loading_workbenches():
            return
        if self._edit is not None:
            return
        workbench = commands.active_workbench()
        if workbench == self._known_workbench:
            return  # e.g. a background load that ended on the same workbench
        self._known_workbench = workbench
        self._show_tab_for_workbench(workbench)

    def on_edit_changed(self) -> None:
        # Deferred: FreeCAD finishes its own workbench switch first.
        QtCore.QTimer.singleShot(0, self._apply_edit_state)

    def _apply_edit_state(self) -> None:
        if self._bar is None or self._edit is not None:
            return
        edit_type = context.edit_type()
        tab = self._layout.context_tab_for(edit_type) if edit_type else None
        if tab is self._context_tab:
            return
        self._context_tab = tab
        self._refresh_tab_buttons()
        if tab is not None:
            commands.ensure_loaded(tab.required_workbenches())
            self._show(tab)
        else:
            self._show_tab_for_workbench(commands.active_workbench())
        commands.refresh_fallback_states()

    # Context menu ----------------------------------------------------------------

    def _show_context_menu(self, tab_id: str, group_id: str, command_id: str, pos) -> None:
        """Right click in the ribbon: pin or unpin the command under the mouse,
        open the layout editor or the settings."""
        if self._edit is not None:
            return
        menu = QtWidgets.QMenu(self._bar)
        choices = {}
        group = self._layout_group(tab_id, group_id)
        if group is not None:
            title = group.title if group.custom else translate(group.title)
            action = menu.addAction(translate("Edit group “%s”...") % title)
            action.setToolTip(translate("Arrange this group's commands: in the ribbon or in the group menu"))
            choices[action] = lambda: self.start_edit(tab_id, group_id, command_id, scoped=True)
            menu.addSeparator()
        choices[menu.addAction(translate("Customize ribbon..."))] = lambda: self.start_edit(tab_id, group_id, command_id)
        choices[menu.addAction(translate("Ribbon settings..."))] = lambda: Gui.showPreferences(
            PREFS_GROUP, PREFS_PAGE_RIBBON)
        # A right click in a group menu leaves that menu open behind this one,
        # so it is clear which command is meant. Once something is chosen, the
        # menus close first: pinning rebuilds the group together with its menu.
        chosen = menu.exec(pos)
        if chosen in choices:
            while isinstance(QtWidgets.QApplication.activePopupWidget(), QtWidgets.QMenu):
                QtWidgets.QApplication.activePopupWidget().close()
            QtCore.QTimer.singleShot(0, choices[chosen])

    # Edit mode -------------------------------------------------------------------

    def start_edit(self, tab_id: str = "", group_id: str = "", command_id: str = "", scoped: bool = False) -> None:
        """Edit the layout in the ribbon itself, starting at the given element
        (default: the current tab, if it is part of the layout). scoped: only
        the given group can be changed."""
        if self._bar is None or self._edit is not None:
            return
        layout_store = store()
        if scoped:
            self._edit = GroupEditor(self._bar, self._colors, layout_store.load(), tab_id, group_id,
                                     self._render_group_edit, self._finish_edit)
            self._edit.select(command_id)
            return
        self._edit = EditSession(self._bar, self._colors, layout_store.load(), layout_store.load_default(),
                                 self._finish_edit)
        self._edit.start(tab_id or self._current_tab, group_id, command_id)

    def _render_group_edit(self, tab, group_id: str) -> None:
        """The page of a group being edited in place, built from the working copy."""
        self._bar.clear_pages()
        groups = build_groups(tab, settings.button_size(), settings.show_labels(), self._colors)
        self._bar.set_page(tab.id, RibbonPage(groups, self._colors, settings.show_unpinned(), editing=group_id))
        self._bar.show_tab(tab.id)

    @property
    def is_editing(self) -> bool:
        return self._edit is not None

    def _finish_edit(self, data) -> None:
        self._edit = None
        if data is not None:
            layout_store = store()
            try:
                if data == layout_store.load_default():
                    layout_store.reset()  # keeps following updates of the default
                else:
                    layout_store.save(data)
            except (OSError, ValueError) as exc:
                App.Console.PrintError("Nyro UI: saving the ribbon layout failed: %s\n" % exc)
        self._layout = model.parse(store().load())
        self._bar.clear_pages()
        self._context_tab = None
        self._auto_tab = None
        self._refresh_tab_buttons()
        self._show_initial_tab()

    def _layout_group(self, tab_id: str, group_id: str):
        """Group of the layout; None for automatic tabs, which are built from
        toolbars and not stored in the layout."""
        tab = self._tab_by_id(tab_id) if group_id else None
        if tab is None or tab.automatic:
            return None
        return next((g for g in tab.groups if g.id == group_id), None)

    # Top row tools -------------------------------------------------------------------

    def _tool_button(self, icon, tooltip: str, menu=None) -> QtWidgets.QToolButton:
        button = QtWidgets.QToolButton(self._bar.top_row)
        button.setAutoRaise(True)
        button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        button.setIcon(icon)
        button.setIconSize(QtCore.QSize(16, 16))
        button.setToolTip(tooltip)
        if menu is not None:
            button.setMenu(menu)
            button.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        self._tool_buttons.append(button)
        return button

    def _command_tool(self, command_id: str):
        actions = commands.actions(command_id)
        if not actions:
            return None
        button = CommandButton(command_id, actions, "small", False, self._colors, self._bar.top_row)
        self._tool_buttons.append(button)
        return button

    def _build_tools(self) -> None:
        main_menu = QtWidgets.QMenu(self._bar)
        main_menu.aboutToShow.connect(lambda m=main_menu: _fill_main_menu(m))
        menu_button = self._tool_button(icons.bundled_icon("menu.svg", self._colors.text), translate("Main menu"), main_menu)
        menu_button.setObjectName("NyroUIMainMenu")
        self._bar.left_tools.addWidget(menu_button)
        for command_id in self._layout.quick_access:
            button = self._command_tool(command_id)
            if button is not None:
                self._bar.left_tools.addWidget(button)

        self._search = SearchField(
            self._search_entries, lambda: self._current_tab, self.select_tab, self._bar.top_row
        )
        self._bar.right_tools.addWidget(self._search)

        selection = self._command_tool("Part_SelectFilter")
        if selection is not None:
            # Icon only: the label shows the last chosen filter even when none is active.
            self._bar.right_tools.addWidget(selection)

        wb_menu = QtWidgets.QMenu(self._bar)
        wb_menu.aboutToShow.connect(lambda m=wb_menu: _fill_workbench_menu(m))
        self._wb_button = self._tool_button(icons.bundled_icon("workbench.svg", self._colors.text),
                                            translate("Workbench"), wb_menu)
        self._bar.right_tools.addWidget(self._wb_button)
        self._bar.add_expandable_tool(self._wb_button)

        help_button = self._tool_button(icons.bundled_icon("help.svg", self._colors.text),
                                        translate("Keyboard shortcuts"))
        help_button.clicked.connect(shortcut_help.show)
        self._bar.right_tools.addWidget(help_button)

        settings_button = self._tool_button(icons.bundled_icon("settings.svg", self._colors.text),
                                            translate("Nyro UI settings"))
        settings_button.clicked.connect(lambda: Gui.showPreferences(PREFS_GROUP, PREFS_PAGE_GENERAL))
        self._bar.right_tools.addWidget(settings_button)

        collapse = self._tool_button(icons.bundled_icon("collapse.svg", self._colors.text), translate("Auto-hide ribbon"))
        collapse.setCheckable(True)
        collapse.setChecked(settings.auto_hide())
        collapse.toggled.connect(self._on_auto_hide_toggled)
        self._bar.right_tools.addWidget(collapse)

    # Search -------------------------------------------------------------------------------

    def focus_search(self) -> None:
        if self._search is not None:
            self._search.focus_and_select()

    def _search_entries(self) -> list:
        """All commands: those of the layout with their place in the ribbon, then the rest."""
        tabs = [t for t in self._layout.tabs if not t.hidden] + list(self._layout.context_tabs)
        if not self._search_loaded:
            # Commands are only known once their workbench was loaded (once per session).
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
            try:
                commands.ensure_loaded(sorted({w for t in tabs for w in t.required_workbenches()}))
            finally:
                QtWidgets.QApplication.restoreOverrideCursor()
            self._search_loaded = True
        entries, seen = [], set()
        context_ids = {t.id for t in self._layout.context_tabs}
        for tab in tabs:
            for group in tab.groups:
                location = "%s \u203a %s" % (translate(tab.title), translate(group.title))
                for item in group.items:
                    if item.command not in seen:
                        entry = _search_entry(item.command, location, tab.id, tab.id in context_ids)
                        if entry is not None:
                            entries.append(entry)
                            seen.add(item.command)
        other = translate("Not in the ribbon")
        for command_id in Gui.listCommands():
            if command_id not in seen and command_id not in NOT_SEARCHABLE:
                entry = _search_entry(command_id, "%s (%s)" % (other, command_id.split("_")[0]))
                if entry is not None:
                    entries.append(entry)
        return entries

    def _on_auto_hide_toggled(self, checked: bool) -> None:
        settings.set_auto_hide(checked)
        self._bar.set_collapsed(checked)


def _fill_main_menu(menu: QtWidgets.QMenu) -> None:
    """Shows FreeCAD's own menus (not copies) so they stay up to date."""
    menu.clear()
    for action in mainwindow.menu_bar().actions():
        if action.isSeparator() or not action.isVisible():
            continue
        if action.menu() is not None:
            menu.addMenu(action.menu())
        else:
            menu.addAction(action)


def _fill_workbench_menu(menu: QtWidgets.QMenu) -> None:
    """Uses FreeCAD's workbench actions, so enabled/ordered workbenches match the preferences."""
    menu.clear()
    for action in commands.actions("Std_Workbench"):
        if action.isVisible():
            menu.addAction(action)


def _tab_entry(tab) -> tuple:
    title = tab.title if tab.automatic else translate(tab.title)
    tooltip = translate(tab.description) if tab.description else title
    return (tab.id, title, tooltip)


def _search_entry(command_id: str, location: str, tab_id: str = "", context_only: bool = False):
    """Search entry built only from FreeCAD's own actions.

    No fallback actions here: their enabled state would require
    Gui.isCommandActive for every registered command, which crashes for
    some third-party commands.
    """
    command = Gui.Command.get(command_id)
    if command is None or not settings.command_enabled(command_id):
        return None
    data = command.getInfo()
    actions = [a for a in command.getAction() if isinstance(a, QtGui.QAction)]
    # getInfo() is untranslated; the action carries the translated text.
    source = actions[0].text() if len(actions) == 1 else data.get("menuText", "")
    text = commands.clean_text(source)
    if not text:
        return None
    icon = actions[0].icon() if actions else QtGui.QIcon()
    if icon.isNull():
        icon = commands.pixmap_icon(data.get("pixmap", ""))
    return SearchEntry(
        command_id=command_id,
        text=text,
        tooltip=commands.description(actions[0]) if len(actions) == 1 else data.get("toolTip", ""),
        location=location,
        icon=icon,
        action=actions[0] if len(actions) == 1 else None,
        run=lambda c=command_id: Gui.runCommand(c),
        tab_id=tab_id,
        context_only=context_only,
        group_actions=actions if len(actions) > 1 else [],
    )
