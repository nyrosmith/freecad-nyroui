# SPDX-License-Identifier: MIT
import os
import FreeCAD as App, FreeCADGui as Gui
from PySide import QtCore, QtWidgets
OUT=os.environ.get("NYROUI_TEST_OUT","/tmp/nyroui-tests")+"/"
import os; os.makedirs(OUT, exist_ok=True)
mw=Gui.getMainWindow()
steps=[]
from PySide import QtGui
def shot(name):
    QtWidgets.QApplication.processEvents()
    QtGui.QGuiApplication.primaryScreen().grabWindow(0).save(OUT+name+".png")
def log(msg): open(OUT+"log.txt","a").write(msg+"\n")
def s0():
    App.ParamGet("User parameter:BaseApp/Preferences/Mod/Start").SetBool("ShowOnStartup", False)
    mw.resize(W,H) if False else None
    from freecad.NyroUI import mode
    log("active at start %s" % mode.instance().is_active)
    if not mode.instance().is_active: mode.instance().activate()
    doc=App.newDocument("T")
    shot("01_on")
def s1():
    from freecad.NyroUI import mode
    mode.instance().deactivate(); shot("02_off")
    log("native visible after off: %s" % [t.objectName() for t in mw.findChildren(QtWidgets.QToolBar) if t.isVisible()])
    mode.instance().activate(); shot("03_on_again")
def s2():
    bar=mw.findChild(QtWidgets.QWidget,"NyroUIRibbon")
    # skip the overflow button "»": its menu would block the event loop
    names=[b.text() for b in bar.findChildren(QtWidgets.QToolButton) if b.objectName()=="NyroUITab" and b.text()!="\u00bb"]
    log("tabs %s" % names)
    for n in names:
        b=[b for b in bar.findChildren(QtWidgets.QToolButton) if b.objectName()=="NyroUITab" and b.text()==n][0]
        b.click(); QtWidgets.QApplication.processEvents(); shot("10_tab_"+n)
        log("after %s: wb=%s tabs=%s" % (n, Gui.activeWorkbench().name(), [x.text() for x in bar.findChildren(QtWidgets.QToolButton) if x.objectName()=="NyroUITab"]))
    log("wb now %s" % Gui.activeWorkbench().name())
def s3():
    Gui.activateWorkbench("PartDesignWorkbench")
    body=App.ActiveDocument.addObject("PartDesign::Body","Body")
    sk=body.newObject("Sketcher::SketchObject","Sketch"); App.ActiveDocument.recompute()
    Gui.ActiveDocument.setEdit(sk)
def s4():
    shot("20_sketch_edit")
    Gui.ActiveDocument.resetEdit()
def s5():
    shot("21_after_edit"); log("wb after edit %s" % Gui.activeWorkbench().name())
    for d in list(App.listDocuments()): App.closeDocument(d)
    QtWidgets.QApplication.instance().quit()
W,H=1600,1000
_steps=[s0,s1,s2,s3,s4,s5]
def _run(i=0):
    if i < len(_steps):
        _steps[i](); QtCore.QTimer.singleShot(2500, lambda: _run(i+1))
QtCore.QTimer.singleShot(3000, _run)
