# SPDX-License-Identifier: MIT
import FreeCAD as App
from PySide import QtCore, QtWidgets
g=App.ParamGet("User parameter:BaseApp/Preferences/MainWindow")
g.SetString("Theme","FreeCAD Dark"); g.SetString("StyleSheet","FreeCAD.qss"); g.SetString("QtStyle","FreeCAD")
App.ParamGet("User parameter:BaseApp/Preferences/Mod/Start").SetBool("ShowOnStartup", False)
QtCore.QTimer.singleShot(2000, QtWidgets.QApplication.instance().quit)
