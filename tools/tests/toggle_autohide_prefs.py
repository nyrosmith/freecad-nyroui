# SPDX-License-Identifier: MIT
import os, FreeCAD as App, FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
OUT=os.environ.get("NYROUI_TEST_OUT","/tmp/nyroui-tests")+"/"; os.makedirs(OUT, exist_ok=True)
mw=Gui.getMainWindow()
def log(m): open(OUT+"t3_log.txt","a").write(m+"\n")
def shot(n):
    QtWidgets.QApplication.processEvents(); QtGui.QGuiApplication.primaryScreen().grabWindow(0).save(OUT+"t3_"+n+".png")
def ribbon(): return mw.findChild(QtWidgets.QToolBar,"NyroUIRibbonBar")
def natives(): return [t.objectName() for t in mw.findChildren(QtWidgets.QToolBar) if t.isVisible() and not t.objectName().startswith("NyroUI")]
def s0():
    from freecad.NyroUI import mode
    log("startup active=%s ribbon=%s natives=%s menubar=%s" % (mode.instance().is_active, ribbon() is not None, natives(), mw.menuBar().isVisible()))
    mw.activateWindow(); mw.raise_(); QtWidgets.QApplication.processEvents()
    from PySide6.QtTest import QTest
    QTest.mouseClick(mw.centralWidget(), QtCore.Qt.LeftButton); QtWidgets.QApplication.processEvents()
    QTest.keyClick(mw, QtCore.Qt.Key_U, QtCore.Qt.ControlModifier|QtCore.Qt.ShiftModifier)
def s1():
    from freecad.NyroUI import mode
    log("after shortcut active=%s natives=%s menubar=%s" % (mode.instance().is_active, natives(), mw.menuBar().isVisible()))
    from PySide6.QtTest import QTest
    QTest.keyClick(mw, QtCore.Qt.Key_U, QtCore.Qt.ControlModifier|QtCore.Qt.ShiftModifier)
def s2():
    from freecad.NyroUI import mode
    log("after 2nd shortcut active=%s" % mode.instance().is_active)
    # auto-hide
    from freecad.NyroUI.core import settings
    settings.set_auto_hide(True)
    if mode.instance().is_active: mode.instance().reload()
    else: mode.instance().activate()
    shot("collapsed")
    bar=mw.findChild(QtWidgets.QWidget,"NyroUIRibbon")
    [b for b in bar.findChildren(QtWidgets.QToolButton) if b.objectName()=="NyroUITab" and b.text()=="Primitives"][0].click()
def s3():
    shot("collapsed_popup")
    from freecad.NyroUI.core import settings
    from freecad.NyroUI import mode
    settings.set_auto_hide(False)
    QtWidgets.QApplication.activePopupWidget() and QtWidgets.QApplication.activePopupWidget().hide()
    mode.instance().reload()
    from freecad.NyroUI.prefs.page import PAGES
    for n, page in enumerate(PAGES):
        p=page(); p.loadSettings(); p.form.resize(600,500); p.form.show(); shot("prefs%d" % n); p.form.grab().save(OUT+"t3_prefs_form%d.png" % n); p.form.hide()
    from freecad.NyroUI.prefs.layout_editor import LayoutEditor
    e=LayoutEditor(); e.show(); e.tree.expandAll(); e.grab().save(OUT+"t3_editor.png"); e.reject()
    log("prefs+editor ok")
def s4():
    QtWidgets.QApplication.instance().quit()
_steps=[s0,s1,s2,s3,s4]
def _run(i=0):
    if i < len(_steps):
        try: _steps[i]()
        except Exception:
            import traceback; log("ERR %d %s" % (i, traceback.format_exc()))
        QtCore.QTimer.singleShot(2500, lambda: _run(i+1))
QtCore.QTimer.singleShot(4000, _run)
