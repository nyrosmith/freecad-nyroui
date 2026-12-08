# SPDX-License-Identifier: MIT
# Generic visual test: env TAG names the screenshot set.
import os, FreeCAD as App, FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
TAG=os.environ.get("TAG","x"); OUT=os.environ.get("NYROUI_TEST_OUT","/tmp/nyroui-tests")+"/"; os.makedirs(OUT, exist_ok=True)
mw=Gui.getMainWindow()
def shot(n):
    QtWidgets.QApplication.processEvents(); QtGui.QGuiApplication.primaryScreen().grabWindow(0).save(OUT+TAG+"_"+n+".png")
def log(m): open(OUT+TAG+"_log.txt","a").write(m+"\n")
def tabbtn(n):
    bar=mw.findChild(QtWidgets.QWidget,"NyroUIRibbon")
    return [b for b in bar.findChildren(QtWidgets.QToolButton) if b.objectName()=="NyroUITab" and b.text()==n][0]
def s0():
    from freecad.NyroUI import mode
    if not mode.instance().is_active: mode.instance().activate()
    App.newDocument("T"); g=QtGui.QGuiApplication.primaryScreen().geometry(); mw.setGeometry(0,0,g.width(),g.height())
def s1():
    p="User parameter:BaseApp/MainWindow/DockWindows/"
    log("overlay params %s" % [App.ParamGet(p+n).GetString("Widgets") for n in ("OverlayLeft","OverlayRight","OverlayBottom")])
    from freecad.NyroUI.core import mainwindow
    log("docks %s" % [(d.objectName(), d.isVisible(), mainwindow.is_in_overlay(d)) for d in mw.findChildren(QtWidgets.QDockWidget)])
    shot("solid")
def s2(): tabbtn("Primitives").click(); shot("part")
def s3(): tabbtn("Drawing").click(); shot("drawing")
def s4():
    tabbtn("Solid").click()
    body=App.ActiveDocument.addObject("PartDesign::Body","Body"); sk=body.newObject("Sketcher::SketchObject","Sketch"); App.ActiveDocument.recompute()
    Gui.ActiveDocument.setEdit(sk)
def s5(): shot("sketch")
def s6():
    Gui.ActiveDocument.resetEdit()
    for d in list(App.listDocuments()): App.closeDocument(d)
    QtWidgets.QApplication.instance().quit()
_steps=[s0,s1,s2,s3,s4,s5,s6]
def _run(i=0):
    if i < len(_steps):
        try: _steps[i]()
        except Exception as e:
            import traceback; log("ERR step %d: %s" % (i, traceback.format_exc()))
        QtCore.QTimer.singleShot(2500, lambda: _run(i+1))
QtCore.QTimer.singleShot(3000, _run)
