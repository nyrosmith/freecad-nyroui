# SPDX-License-Identifier: MIT
"""Diagnostics for bug reports: versions and Nyro UI settings as plain text.

Contains no paths, file names or document contents, so the text can be
pasted into a public issue as is.
"""

import os
import platform
import re

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from . import mode
from .core import config, mainwindow, paths, settings
from .core.i18n import translate

LAYOUT_SECTIONS = ("ribbon", "ringmenu")
STATUS_MESSAGE_MS = 4000
GENERAL = "User parameter:BaseApp/Preferences/General"


def nyroui_version() -> str:
    try:
        with open(os.path.join(paths.PACKAGE_DIR, "..", "..", "package.xml"), encoding="utf-8") as f:
            match = re.search(r"<version>([^<]+)</version>", f.read())
    except OSError:
        match = None
    return match.group(1).strip() if match else "unknown"


def _freecad_version() -> str:
    parts = App.Version()
    version = ".".join(p for p in parts[:3] if p)
    revision = parts[3] if len(parts) > 3 else ""
    return "%s (%s)" % (version, revision) if revision else version


def _settings() -> list:
    group = App.ParamGet(settings.PARAM_PATH)
    lines = []
    for _kind, name, value in sorted(group.GetContents() or [], key=lambda c: c[1]):
        lines.append("  %s = %s" % (name, value))
    return lines


def text() -> str:
    ui = mode.instance()
    lines = [
        "Nyro UI %s" % nyroui_version(),
        "FreeCAD %s" % _freecad_version(),
        "Python %s, Qt %s" % (platform.python_version(), QtCore.qVersion()),
        "OS: %s" % platform.platform(),
        "Language: %s" % (App.ParamGet(GENERAL).GetString("Language", "") or "system"),
        "Nyro UI active: %s" % ui.is_active,
        "Workbench: %s" % _active_workbench(),
        "Layout with user changes: %s" % (", ".join(
            s for s in LAYOUT_SECTIONS if config.Store(s, lambda d: d).has_user_changes()) or "none"),
        "Settings:",
    ]
    return "\n".join(lines + (_settings() or ["  (defaults)"])) + "\n"


def _active_workbench() -> str:
    try:
        return Gui.activeWorkbench().name()
    except Exception:
        return "none"


def copy_to_clipboard() -> None:
    QtWidgets.QApplication.clipboard().setText(text())
    message = translate("Diagnostics copied to the clipboard")
    App.Console.PrintMessage("Nyro UI: %s\n" % message)
    status_bar = mainwindow.main_window().statusBar()
    if status_bar is not None:
        status_bar.showMessage(message, STATUS_MESSAGE_MS)
