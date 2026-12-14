# SPDX-License-Identifier: MIT
"""IDs and default shortcuts of Nyro UI's FreeCAD commands (no dependencies)."""

TOGGLE = "NyroUI_Toggle"
RESTORE = "NyroUI_RestoreOriginal"
SETTINGS = "NyroUI_Settings"
RING_MENU = "NyroUI_RingMenu"
SEARCH = "NyroUI_Search"
CUSTOMIZE_RIBBON = "NyroUI_CustomizeRibbon"
COPY_DIAGNOSTICS = "NyroUI_CopyDiagnostics"
ISOLATE = "NyroUI_Isolate"
SEND_TO_SLICER = "NyroUI_SendToSlicer"
PIN_IMAGE = "NyroUI_PinImage"
MENU = "NyroUI_Menu"  # the "Nyro UI" submenu in the Tools menu
SEPARATOR = "NyroUI_Separator"  # placeholder in the submenu, turned into a separator
# Commands the command search never lists: the submenu itself and the search.
NOT_SEARCHABLE = {MENU, SEPARATOR, SEARCH}
# Preferences: group name and page indices (order of prefs.page.PAGES).
PREFS_GROUP = "Nyro UI"
PREFS_PAGE_GENERAL = 0
PREFS_PAGE_RIBBON = 1
PREFS_PAGE_RING_MENU = 2
PREFS_PAGE_SLICER = 3
# Commands the user can switch off: command id -> setting (on by default).
# Ribbon, ring menu and search leave a switched-off command out.
OPTIONAL_COMMANDS = {SEND_TO_SLICER: "SendToSlicer", PIN_IMAGE: "PinImage"}
DEFAULT_SHORTCUTS = {TOGGLE: "Ctrl+Shift+U", RING_MENU: "Shift+Space", SEARCH: "Ctrl+F", ISOLATE: "Shift+I"}

# Classic toolbars every workbench shows (file, edit, view, ...). Automatic
# ribbon tabs and automatic rings skip them: they hold the workbench's own tools.
STANDARD_TOOLBARS = {
    "File", "Edit", "Clipboard", "Workbench", "Macro", "View",
    "Individual Views", "Structure", "Help",
}
