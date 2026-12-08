# SPDX-License-Identifier: MIT
import FreeCAD as App
from PySide import QtCore, QtWidgets
App.ParamGet("User parameter:BaseApp/Preferences/General").SetString("Language","German")
QtCore.QTimer.singleShot(1500, QtWidgets.QApplication.instance().quit)
