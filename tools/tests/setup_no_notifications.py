# SPDX-License-Identifier: MIT
# Helper: turns off FreeCAD's notification area (keeps screenshots free of unrelated messages).
import FreeCAD as App
from PySide import QtCore, QtWidgets
App.ParamGet("User parameter:BaseApp/Preferences/NotificationArea").SetBool("NotificationAreaEnabled", False)
App.ParamGet("User parameter:BaseApp/Preferences/NotificationArea").SetBool("NonIntrusiveNotificationsEnabled", False)
QtCore.QTimer.singleShot(2000, QtWidgets.QApplication.instance().quit)
