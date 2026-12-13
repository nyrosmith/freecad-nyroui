# SPDX-License-Identifier: MIT
# Rollback line in the model tree: shown below the Tip without an active body,
# dragging it moves the Tip, features after the Tip are rolled back.
import os, FreeCAD as App, FreeCADGui as Gui, Part
from PySide import QtCore, QtWidgets
from PySide6.QtTest import QTest
TAG=os.environ.get("TAG","rb"); OUT=os.environ.get("NYROUI_TEST_OUT","/tmp/nyroui-tests")+"/"; os.makedirs(OUT, exist_ok=True)
mw=Gui.getMainWindow()
def log(m): open(OUT+TAG+"_log.txt","a").write(m+"\n")
def shot(n):
    QtWidgets.QApplication.processEvents(); mw.grab().save(OUT+TAG+"_"+n+".png")
def tree():
    from freecad.NyroUI.core import mainwindow
    return mainwindow.model_trees()[0]
def item(label):
    found=tree().findItems(label, QtCore.Qt.MatchExactly | QtCore.Qt.MatchRecursive)
    return found[0] if found else None
def line_point():
    t=tree(); line=t.findChild(QtWidgets.QWidget, "NyroUIRollbackLine")
    for body, y, handle, right in line._lines():
        p=line._delegate.markers[body]
        return QtCore.QPoint(handle, y), p.model().index(p.row(), p.column(), p.parent()).data()
    return None, None
def s0():
    from freecad.NyroUI import mode
    from freecad.NyroUI.core import settings
    settings.set_theme(os.environ.get("VARIANT","auto"))
    if mode.instance().is_active: mode.instance().reload()
    else: mode.instance().activate()
    mw.resize(1366, 768)
    doc=App.newDocument("T")
    body=doc.addObject("PartDesign::Body","Body")
    sk=body.newObject("Sketcher::SketchObject","Sketch")
    for a,b in [((0,0),(20,0)),((20,0),(20,10)),((20,10),(0,10)),((0,10),(0,0))]:
        sk.addGeometry(Part.LineSegment(App.Vector(*a,0),App.Vector(*b,0)))
    pad=body.newObject("PartDesign::Pad","Pad"); pad.Profile=sk; pad.Length=5
    sk2=body.newObject("Sketcher::SketchObject","Sketch001"); sk2.AttachmentSupport=[(pad,"Face6")]; sk2.MapMode="FlatFace"
    sk2.addGeometry(Part.Circle(App.Vector(10,5,0),App.Vector(0,0,1),2))
    pocket=body.newObject("PartDesign::Pocket","Pocket"); pocket.Profile=sk2; pocket.Length=3
    body.newObject("PartDesign::Fillet","Fillet").Base=(pocket,["Edge1"])
    doc.recompute()
    Gui.activeDocument().activeView().setActiveObject("pdbody", None)
    for it in (item("T"), item("Body")):
        if it: it.setExpanded(True)
def s1():
    # Expanded only now: the tree is rebuilt after the document was created.
    for it in (item("T"), item("Body")):
        if it: it.setExpanded(True)
    QtWidgets.QApplication.processEvents()
    center, label = line_point()
    log("tip=%s line below %s at %s" % (App.ActiveDocument.Body.Tip.Name, label, center))
    shot("before")
    target=item("Pocket"); t=tree()
    y=t.visualItemRect(target).center().y()+4
    vp=t.viewport()
    QTest.mousePress(vp, QtCore.Qt.LeftButton, pos=center)
    for yy in range(center.y(), y-1, -4): QTest.mouseMove(vp, QtCore.QPoint(center.x(), yy))
    QTest.mouseMove(vp, QtCore.QPoint(center.x(), y))
    shot("dragging")
    QTest.mouseRelease(vp, QtCore.Qt.LeftButton, pos=QtCore.QPoint(center.x(), y))
def s2():
    center, label = line_point()
    log("tip after drag=%s line below %s" % (App.ActiveDocument.Body.Tip.Name, label))
    log("undo: %s" % App.ActiveDocument.UndoNames[:2])
    sel=[o.Name for o in Gui.Selection.getSelection()]
    log("selection after drag=%s%s" % (sel, " ERR expected the previous (empty) selection" if sel else ""))
    shot("after")
def s3():
    from freecad.NyroUI import mode
    mode.instance().deactivate()
    for d in list(App.listDocuments()): App.closeDocument(d)
    log("off ok")
    QtWidgets.QApplication.instance().quit()
_steps=[s0,s1,s2,s3]
def _run(i=0):
    if i < len(_steps):
        try: _steps[i]()
        except Exception:
            import traceback; log("ERR %d %s" % (i, traceback.format_exc()))
        QtCore.QTimer.singleShot(2000, lambda: _run(i+1))
QtCore.QTimer.singleShot(4000, _run)
