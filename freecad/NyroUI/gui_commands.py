# SPDX-License-Identifier: MIT
"""FreeCAD commands provided by Nyro UI (Tools menu)."""

import FreeCAD as App
import FreeCADGui as Gui

from . import mode
from .core import paths, settings
from .core.i18n import QT_TRANSLATE_NOOP

from .command_ids import (  # noqa: F401
    COPY_DIAGNOSTICS, CUSTOMIZE_RIBBON, DEFAULT_SHORTCUTS, MENU, PREFS_GROUP, PREFS_PAGE_GENERAL, RESTORE, RING_MENU,
    ISOLATE, PIN_IMAGE, SEARCH, SEND_TO_SLICER, SETTINGS, TOGGLE,
)

# Ring menu and search belong in the menu too: FreeCAD creates a command's
# action, and with it its shortcut, only when the command is in a menu or toolbar.
# FreeCAD's Python group commands know no separators: the placeholder becomes
# an empty entry, which mark_menu_separators() turns into a separator.
SEPARATOR = "NyroUI_Separator"
MENU_COMMANDS = (TOGGLE, RESTORE, SETTINGS, CUSTOMIZE_RIBBON, SEPARATOR, RING_MENU, SEARCH, ISOLATE, SEPARATOR,
                 COPY_DIAGNOSTICS)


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


class IsolateCommand:
    def GetResources(self):  # noqa: N802 - FreeCAD API
        return {
            "Pixmap": paths.resource("icons", "isolate.svg"),
            "MenuText": QT_TRANSLATE_NOOP("NyroUI", "Isolate"),
            "ToolTip": QT_TRANSLATE_NOOP(
                "NyroUI", "Shows only the selection; a face, feature or sketch with its body see-through. "
                "Again or Esc shows everything"
            ),
            "Accel": DEFAULT_SHORTCUTS[ISOLATE],
        }

    def IsActive(self):  # noqa: N802 - FreeCAD API
        isolate = mode.instance().active_component("isolate")
        return isolate is not None and isolate.can_toggle()

    def Activated(self):  # noqa: N802 - FreeCAD API
        isolate = mode.instance().active_component("isolate")
        if isolate is not None:
            isolate.toggle()


class PinImageCommand:
    def GetResources(self):  # noqa: N802 - FreeCAD API
        return {
            "Pixmap": paths.resource("icons", "pin_image.svg"),
            "MenuText": QT_TRANSLATE_NOOP("NyroUI", "Pin image"),
            "ToolTip": QT_TRANSLATE_NOOP(
                "NyroUI", "Pins the sketch's geometry to the image under it: constrain the sketch, "
                "and the image moves, turns and scales with it"
            ),
            # Used while the sketch is in edit.
            "CmdType": "ForEdit",
        }

    def IsActive(self):  # noqa: N802 - FreeCAD API
        image_pin = mode.instance().active_component("image_pin")
        return image_pin is not None and image_pin.can_pin()

    def Activated(self):  # noqa: N802 - FreeCAD API
        image_pin = mode.instance().active_component("image_pin")
        if image_pin is not None:
            image_pin.pin()


class CopyDiagnosticsCommand:
    def GetResources(self):  # noqa: N802 - FreeCAD API
        return {
            "MenuText": QT_TRANSLATE_NOOP("NyroUI", "Copy diagnostics"),
            "ToolTip": QT_TRANSLATE_NOOP(
                "NyroUI", "Copies versions and Nyro UI settings to the clipboard, for a bug report"
            ),
        }

    def IsActive(self):  # noqa: N802 - FreeCAD API
        return True

    def Activated(self):  # noqa: N802 - FreeCAD API
        from . import diagnostics

        diagnostics.copy_to_clipboard()


class SendToSlicerCommand:
    def GetResources(self):  # noqa: N802 - FreeCAD API
        return {
            "Pixmap": paths.resource("icons", "slicer.svg"),
            "MenuText": QT_TRANSLATE_NOOP("NyroUI", "Open in slicer"),
            "ToolTip": QT_TRANSLATE_NOOP(
                "NyroUI", "Opens the selected bodies, or all visible solids, in a 3D printing slicer"
            ),
        }

    def IsActive(self):  # noqa: N802 - FreeCAD API
        return App.ActiveDocument is not None and settings.command_enabled(SEND_TO_SLICER)

    def Activated(self):  # noqa: N802 - FreeCAD API
        from . import slicer_dialog

        slicer_dialog.send()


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


def mark_menu_separators(*_args) -> None:
    """Turns the separator placeholders of the Nyro UI submenu into separators.

    FreeCAD creates the submenu's actions when it first builds a menu bar with
    it; called again on workbench changes until they exist."""
    command = Gui.Command.get(MENU)
    for action in command.getAction() if command else []:
        name = action.property("CommandName")
        if name is not None and bytes(name) == SEPARATOR.encode() and not action.isSeparator():
            action.setSeparator(True)


def register() -> None:
    Gui.addCommand(TOGGLE, ToggleCommand())
    Gui.addCommand(RESTORE, RestoreCommand())
    Gui.addCommand(SETTINGS, SettingsCommand())
    Gui.addCommand(CUSTOMIZE_RIBBON, CustomizeRibbonCommand())
    Gui.addCommand(RING_MENU, RingMenuCommand())
    Gui.addCommand(SEARCH, SearchCommand())
    Gui.addCommand(ISOLATE, IsolateCommand())
    Gui.addCommand(COPY_DIAGNOSTICS, CopyDiagnosticsCommand())
    Gui.addCommand(SEND_TO_SLICER, SendToSlicerCommand())
    Gui.addCommand(PIN_IMAGE, PinImageCommand())
    Gui.addCommand(MENU, MenuCommand())
    Gui.addWorkbenchManipulator(MenuManipulator())
