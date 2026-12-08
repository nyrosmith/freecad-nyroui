# SPDX-License-Identifier: MIT
import os, FreeCAD as App, FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
OUT=os.environ.get("NYROUI_TEST_OUT","/tmp/nyroui-tests")+"/"
mw=Gui.getMainWindow()
os.makedirs(OUT, exist_ok=True)
def log(m): open(OUT+"t4_log.txt","a").write(m+"\n")
def s0():
    from freecad.NyroUI import mode
    from freecad.NyroUI.core import settings
    settings.set_auto_hide(True); mode.instance().reload()
def s0b():
    bar=mw.findChild(QtWidgets.QWidget,"NyroUIRibbon")
    [b for b in bar.findChildren(QtWidgets.QToolButton) if b.objectName()=="NyroUITab" and b.text()=="Primitives"][0].click()
    log("right after click visible=%s collapsed=%s" % (bar._popup.isVisible(), bar._collapsed))
    QtCore.QTimer.singleShot(300, lambda: log("300ms visible=%s" % bar._popup.isVisible()))
def s1():
    bar=mw.findChild(QtWidgets.QWidget,"NyroUIRibbon"); p=bar._popup if bar._popup.isVisible() else None
    log("popup %s geo %s body %s" % (p and p.objectName(), p and p.geometry(), p and [ (w.objectName(), w.geometry()) for w in p.findChildren(QtWidgets.QStackedWidget)]))
    if p: p.grab().save(OUT+"t4_popup.png")
    bar._hide_popup()
    # Hover: resting on the tab row opens the popup, leaving closes it again.
    ta=bar._tabs_area; c=ta.mapToGlobal(ta.rect().center()); QtGui.QCursor.setPos(c)
    QtWidgets.QApplication.sendEvent(ta, QtGui.QEnterEvent(QtCore.QPointF(5,5),QtCore.QPointF(c),QtCore.QPointF(c)))
    QtCore.QTimer.singleShot(80, lambda: log("hover 80ms visible=%s (expect False)" % bar._popup.isVisible()))
    QtCore.QTimer.singleShot(300, lambda: log("hover 300ms visible=%s (expect True)" % bar._popup.isVisible()))
    QtCore.QTimer.singleShot(400, lambda: (QtGui.QCursor.setPos(mw.mapToGlobal(QtCore.QPoint(600,600))),
                                           QtWidgets.QApplication.sendEvent(ta, QtCore.QEvent(QtCore.QEvent.Type.Leave))))
    QtCore.QTimer.singleShot(1000, lambda: log("left 600ms visible=%s (expect False)" % bar._popup.isVisible()))
    QtCore.QTimer.singleShot(1200, s2)
def s2():
    from freecad.NyroUI.core import settings
    settings.set_auto_hide(False)
    QtWidgets.QApplication.instance().quit()
_steps=[s0,s0b,s1]
def _run(i=0):
    if i < len(_steps):
        try: _steps[i]()
        except Exception:
            import traceback; log("ERR %d %s" % (i, traceback.format_exc()))
        QtCore.QTimer.singleShot(2000, lambda: _run(i+1))
QtCore.QTimer.singleShot(4000, _run)
