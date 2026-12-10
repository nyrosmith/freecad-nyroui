# SPDX-License-Identifier: MIT
import os
import FreeCAD as App, FreeCADGui as Gui
from PySide import QtCore, QtWidgets
OUT=os.environ.get("NYROUI_TEST_OUT","/tmp/nyroui-tests")+"/"
mw=Gui.getMainWindow()
from freecad.NyroUI.core import mainwindow
os.makedirs(OUT, exist_ok=True)
def log(m): open(OUT+"t5_log.txt","a").write(m+"\n")
def st(tag): log("%s: %s" % (tag, [(d.objectName(), d.isVisible(), mainwindow.is_in_overlay(d)) for d in mw.findChildren(QtWidgets.QDockWidget) if d.objectName() in ("Model","Tasks","Tree view","Property view")]))
def s0():
    from freecad.NyroUI import mode
    st("start active=%s" % mode.instance().is_active)
    if mode.instance().is_active: mode.instance().deactivate()
def s1():
    st("off")
    from freecad.NyroUI import mode; mode.instance().activate()
def s2():
    st("on")
    from freecad.NyroUI import mode; mode.instance().deactivate()
def s3():
    st("off again")
    App.ParamGet("User parameter:BaseApp/Preferences/General").SetString("Language","English")
    QtWidgets.QApplication.instance().quit()
_steps=[s0,s1,s2,s3]
def _run(i=0):
    if i < len(_steps):
        _steps[i](); QtCore.QTimer.singleShot(2000, lambda: _run(i+1))
QtCore.QTimer.singleShot(4000, _run)
