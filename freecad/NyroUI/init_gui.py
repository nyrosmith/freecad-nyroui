# SPDX-License-Identifier: MIT
"""Entry point executed by FreeCAD at GUI start-up."""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore


def _start():
    from . import gui_commands, mode
    from .core import mainwindow

    gui_commands.mark_menu_separators()
    mainwindow.connect_workbench_activated(gui_commands.mark_menu_separators)
    mode.instance().start()


def _setup():
    from . import gui_commands
    from .core import paths
    from .command_ids import PREFS_GROUP
    from .prefs.page import PAGES

    Gui.addLanguagePath(paths.resource("translations"))
    Gui.updateLocale()
    gui_commands.register()
    # FreeCAD looks up the group icon as "preferences-<group>"; only this folder
    # is added so Nyro UI's other icon names never shadow FreeCAD's.
    Gui.addIconPath(paths.resource("icons", "preferences"))
    # FreeCAD identifies pages by class name, so it must be unique across addons.
    for page in PAGES:
        Gui.addPreferencePage(page, PREFS_GROUP)
    # The main window is fully set up only once the event loop runs.
    QtCore.QTimer.singleShot(0, _start)


try:
    _setup()
except Exception as exc:  # never break FreeCAD's start-up
    App.Console.PrintError("Nyro UI: initialization failed: %s\n" % exc)
