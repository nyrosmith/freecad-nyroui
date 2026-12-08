# SPDX-License-Identifier: MIT
import os, FreeCAD as App, FreeCADGui as Gui, Part, Sketcher
from PySide import QtCore, QtGui, QtWidgets
from PySide6.QtTest import QTest
TAG=os.environ.get("TAG","tl"); OUT=os.environ.get("NYROUI_TEST_OUT","/tmp/nyroui-tests")+"/"; os.makedirs(OUT, exist_ok=True)
mw=Gui.getMainWindow()
def log(m): open(OUT+TAG+"_log.txt","a").write(m+"\n")
def shot(n):
    QtWidgets.QApplication.processEvents(); QtGui.QGuiApplication.primaryScreen().grabWindow(0).save(OUT+TAG+"_"+n+".png")
def bar(): return mw.findChild(QtWidgets.QToolBar,"NyroUITimelineBar")
def strip(): return mw.findChild(QtWidgets.QWidget,"NyroUITimelineStrip")
def s0():
    from freecad.NyroUI import mode
    from freecad.NyroUI.core import settings
    settings.set_theme(os.environ.get("VARIANT","auto"))
    if mode.instance().is_active: mode.instance().reload()
    else: mode.instance().activate()
    g=QtGui.QGuiApplication.primaryScreen().geometry(); mw.setGeometry(0,0,g.width(),g.height())
    doc=App.newDocument("T"); log("no body: bar visible=%s" % (bar() is not None and bar().isVisible()))
    body=doc.addObject("PartDesign::Body","Body")
    Gui.activeDocument().activeView().setActiveObject("pdbody", body)
    sk=body.newObject("Sketcher::SketchObject","Sketch")
    for a,b in [((0,0),(20,0)),((20,0),(20,10)),((20,10),(0,10)),((0,10),(0,0))]:
        sk.addGeometry(Part.LineSegment(App.Vector(*a,0),App.Vector(*b,0)))
    pad=body.newObject("PartDesign::Pad","Pad"); pad.Profile=sk; pad.Length=5
    sk2=body.newObject("Sketcher::SketchObject","Sketch001"); sk2.AttachmentSupport=[(pad,"Face6")]; sk2.MapMode="FlatFace"
    sk2.addGeometry(Part.Circle(App.Vector(10,5,0),App.Vector(0,0,1),2))
    pocket=body.newObject("PartDesign::Pocket","Pocket"); pocket.Profile=sk2; pocket.Length=3
    fil=body.newObject("PartDesign::Fillet","Fillet"); fil.Base=(pocket,["Edge1"])
    doc.recompute(); Gui.SendMsgToActiveView("ViewFit"); Gui.activeDocument().activeView().viewIsometric()
def s1():
    log("body: bar visible=%s tip=%s" % (bar().isVisible(), App.ActiveDocument.Body.Tip.Name))
    log("items %s" % [i.label for i in strip()._items])
    shot("on")
    s=strip(); r=s._slot_rect(2); QTest.mouseClick(s, QtCore.Qt.LeftButton, pos=r.center().toPoint())
def s2():
    log("selected after click: %s" % [o.Name for o in Gui.Selection.getSelection()])
    s=strip(); x0=int(s._marker_x(s._tip+1)); x1=int(s._marker_x(2))
    QTest.mousePress(s, QtCore.Qt.LeftButton, pos=QtCore.QPoint(x0, 20))
    for x in range(x0, x1-1, -6): QTest.mouseMove(s, QtCore.QPoint(x,20))
    QTest.mouseMove(s, QtCore.QPoint(x1,20)); QTest.mouseRelease(s, QtCore.Qt.LeftButton, pos=QtCore.QPoint(x1,20))
def s3():
    log("tip after drag: %s" % App.ActiveDocument.Body.Tip.Name)
    shot("rolled_back")
    s=strip(); r=s._slot_rect(1); QTest.mouseDClick(s, QtCore.Qt.LeftButton, pos=r.center().toPoint())
def s4():
    e=Gui.ActiveDocument.getInEdit(); log("edit after dblclick: %s" % (e.Object.Name if e else None)); shot("editing")
    Gui.Control.closeDialog() if Gui.Control.activeDialog() else Gui.ActiveDocument.resetEdit()
def s5():
    from freecad.NyroUI import mode
    mode.instance().deactivate(); log("off: bar=%s" % (bar() is not None and bar().isVisible()))
    for d in list(App.listDocuments()): App.closeDocument(d)
    QtWidgets.QApplication.instance().quit()
_steps=[s0,s1,s2,s3,s4,s5]
def _run(i=0):
    if i < len(_steps):
        try: _steps[i]()
        except Exception:
            import traceback; log("ERR %d %s" % (i, traceback.format_exc()))
        QtCore.QTimer.singleShot(2500, lambda: _run(i+1))
QtCore.QTimer.singleShot(4000, _run)
