# SPDX-License-Identifier: MIT
"""FreeCAD commands provided by Nyro UI (Tools menu)."""

import FreeCADGui as Gui

from . import mode
from .core import paths
from .core.i18n import QT_TRANSLATE_NOOP

from .command_ids import (  # noqa: F401
    CUSTOMIZE_RIBBON, DEFAULT_SHORTCUTS, MENU, PREFS_GROUP, PREFS_PAGE_GENERAL, RESTORE, RING_MENU, SEARCH, SETTINGS,
    TOGGLE,
)

# Ring menu and search are commands too (for their shortcuts), but opening them from a menu makes no sense.
MENU_COMMANDS = (TOGGLE, RESTORE, SETTINGS, CUSTOMIZE_RIBBON)


class ToggleCommand:
    def GetResources(self):  # noqa: N802 - FreeCAD API
        return {
            "Pixmap": paths.resource("icons", "toggle.svg"),
            "MenuText": QT_TRANSLATE_NOOP("NyroUI", "Toggle Nyro UI"),
            "ToolTip": QT_TRANSLATE_NOOP(
                "NyroUI", "Switches between Nyro UI and the original FreeCAD interface"
            ),
            "Accel": DEFAULT_SHORTCUTS[TOGGLE],
        }

    def IsActive(self):  # noqa: N802 - FreeCAD API
        return True

    def Activated(self):  # noqa: N802 - FreeCAD API
        mode.instance().toggle()


class RestoreCommand:
    def GetResources(self):  # noqa: N802 - FreeCAD API
        return {
            "MenuText": QT_TRANSLATE_NOOP("NyroUI", "Restore original interface"),
            "ToolTip": QT_TRANSLATE_NOOP(
                "NyroUI", "Turns Nyro UI off and shows the menu bar and all standard toolbars again"
            ),
        }

    def IsActive(self):  # noqa: N802 - FreeCAD API
        return True

    def Activated(self):  # noqa: N802 - FreeCAD API
        mode.instance().restore_original()


class RingMenuCommand:
    def GetResources(self):  # noqa: N802 - FreeCAD API
        return {
            "MenuText": QT_TRANSLATE_NOOP("NyroUI", "Ring menu"),
            "ToolTip": QT_TRANSLATE_NOOP(
                "NyroUI", "Opens the ring menu with commands for the current selection"
            ),
            "Accel": DEFAULT_SHORTCUTS[RING_MENU],
            # FreeCAD disables other commands while an object is edited (e.g. a sketch).
            "CmdType": "ForEdit",
        }

    def IsActive(self):  # noqa: N802 - FreeCAD API
        return mode.instance().active_component("ringmenu") is not None

    def Activated(self):  # noqa: N802 - FreeCAD API
        ring = mode.instance().active_component("ringmenu")
        if ring is not None:
            ring.open(from_shortcut=True)


class SearchCommand:
    def GetResources(self):  # noqa: N802 - FreeCAD API
        return {
            "MenuText": QT_TRANSLATE_NOOP("NyroUI", "Search command"),
            "ToolTip": QT_TRANSLATE_NOOP("NyroUI", "Finds and runs any FreeCAD command"),
            "Accel": DEFAULT_SHORTCUTS[SEARCH],
            # FreeCAD disables other commands while an object is edited (e.g. a sketch).
            "CmdType": "ForEdit",
        }

    def IsActive(self):  # noqa: N802 - FreeCAD API
        return mode.instance().active_component("ribbon") is not None

    def Activated(self):  # noqa: N802 - FreeCAD API
        ribbon = mode.instance().active_component("ribbon")
        if ribbon is not None:
            ribbon.focus_search()


class SettingsCommand:
    def GetResources(self):  # noqa: N802 - FreeCAD API
        return {
            "MenuText": QT_TRANSLATE_NOOP("NyroUI", "Nyro UI settings..."),
            "ToolTip": QT_TRANSLATE_NOOP("NyroUI", "Opens the Nyro UI preferences"),
        }

    def IsActive(self):  # noqa: N802 - FreeCAD API
        return True

    def Activated(self):  # noqa: N802 - FreeCAD API
        Gui.showPreferences(PREFS_GROUP, PREFS_PAGE_GENERAL)


class CustomizeRibbonCommand:
    def GetResources(self):  # noqa: N802 - FreeCAD API
        return {
            "MenuText": QT_TRANSLATE_NOOP("NyroUI", "Customize ribbon..."),
            "ToolTip": QT_TRANSLATE_NOOP("NyroUI", "Edit the tabs, groups and commands directly in the ribbon"),
        }

    def IsActive(self):  # noqa: N802 - FreeCAD API
        return mode.instance().active_component("ribbon") is not None

    def Activated(self):  # noqa: N802 - FreeCAD API
        ribbon = mode.instance().active_component("ribbon")
        if ribbon is not None:
            ribbon.start_edit()


class MenuCommand:
    """Group command: FreeCAD shows it as the "Nyro UI" submenu."""

    def GetCommands(self):  # noqa: N802 - FreeCAD API
        return MENU_COMMANDS

    def GetResources(self):  # noqa: N802 - FreeCAD API
        return {
            "Pixmap": paths.resource("icons", "toggle.svg"),
            "MenuText": QT_TRANSLATE_NOOP("NyroUI", "Nyro UI"),
            "ToolTip": QT_TRANSLATE_NOOP("NyroUI", "Nyro UI commands"),
        }

    def IsActive(self):  # noqa: N802 - FreeCAD API
        return True


class MenuManipulator:
    """Places the Nyro UI submenu in FreeCAD's Tools menu for every workbench."""

    def modifyMenuBar(self):  # noqa: N802 - FreeCAD API
        return [{"insert": MENU, "menuItem": "Std_DlgCustomize"}]


def register() -> None:
    Gui.addCommand(TOGGLE, ToggleCommand())
    Gui.addCommand(RESTORE, RestoreCommand())
    Gui.addCommand(SETTINGS, SettingsCommand())
    Gui.addCommand(CUSTOMIZE_RIBBON, CustomizeRibbonCommand())
    Gui.addCommand(RING_MENU, RingMenuCommand())
    Gui.addCommand(SEARCH, SearchCommand())
    Gui.addCommand(MENU, MenuCommand())
    Gui.addWorkbenchManipulator(MenuManipulator())
