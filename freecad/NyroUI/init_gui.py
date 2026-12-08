# SPDX-License-Identifier: MIT
"""Entry point executed by FreeCAD at GUI start-up."""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore


def _start():
    from . import mode

    mode.instance().start()


def _setup():
    from . import gui_commands
    from .core import paths
    from .prefs.page import PreferencesPage

    Gui.addLanguagePath(paths.resource("translations"))
    Gui.updateLocale()
    gui_commands.register()
    Gui.addPreferencePage(PreferencesPage, "Nyro UI")
    # The main window is fully set up only once the event loop runs.
    QtCore.QTimer.singleShot(0, _start)


try:
    _setup()
except Exception as exc:  # never break FreeCAD's start-up
    App.Console.PrintError("Nyro UI: initialization failed: %s\n" % exc)
