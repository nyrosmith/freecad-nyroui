# SPDX-License-Identifier: MIT
import os
import FreeCAD as App, FreeCADGui as Gui
from PySide import QtCore, QtWidgets
OUT=os.environ.get("NYROUI_TEST_OUT","/tmp/nyroui-tests")+"/"
mw=Gui.getMainWindow()
from freecad.NyroUI.core import mainwindow
os.makedirs(OUT, exist_ok=True)
def log(m): open(OUT+"t6_log.txt","a").write(m+"\n")
def st(tag): log("%s: %s" % (tag, [(d.objectName(), d.isVisible(), mainwindow.is_in_overlay(d)) for d in mw.findChildren(QtWidgets.QDockWidget) if d.objectName() in ("Model","Tasks","Tree view","Property view")]))
def s0():
    from freecad.NyroUI import mode
    st("restart active=%s" % mode.instance().is_active); mode.instance().deactivate()
def s1():
    st("after deactivate"); QtWidgets.QApplication.instance().quit()
_steps=[s0,s1]
def _run(i=0):
    if i < len(_steps):
        _steps[i](); QtCore.QTimer.singleShot(2000, lambda: _run(i+1))
QtCore.QTimer.singleShot(4000, _run)
