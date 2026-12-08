# SPDX-License-Identifier: MIT
import FreeCAD as App
from PySide import QtCore, QtWidgets
App.ParamGet("User parameter:BaseApp/Preferences/Mod/NyroUI").SetBool("Enabled", True)
App.ParamGet("User parameter:BaseApp/Preferences/Mod/Start").SetBool("ShowOnStartup", False)
QtCore.QTimer.singleShot(1500, QtWidgets.QApplication.instance().quit)
