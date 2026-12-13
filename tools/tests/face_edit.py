# SPDX-License-Identifier: MIT
# Double-click on a face in the 3D view edits the feature that created it:
# pad top -> Pad, pocket floor -> Pocket, fillet face -> Fillet.
# Expected log: "<target> -> edit=<feature>" with the feature named in TARGETS.
import os, FreeCAD as App, FreeCADGui as Gui, Part
from PySide import QtCore, QtWidgets
from PySide6.QtTest import QTest
TAG=os.environ.get("TAG","face"); OUT=os.environ.get("NYROUI_TEST_OUT","/tmp/nyroui-tests")+"/"; os.makedirs(OUT, exist_ok=True)
mw=Gui.getMainWindow()
def log(m): open(OUT+TAG+"_log.txt","a").write(m+"\n")
def shot(n):
    QtWidgets.QApplication.processEvents(); mw.grab().save(OUT+TAG+"_"+n+".png")
def gl():
    from freecad.NyroUI.core import mainwindow
    return mainwindow.view3d_mouse_widgets()[0]
def fillet_face():
    f=App.ActiveDocument.Fillet.Shape.Faces[2]; u0,u1,v0,v1=f.ParameterRange
    return f.valueAt((u0+u1)/2,(v0+v1)/2), f.normalAt((u0+u1)/2,(v0+v1)/2)
def fillet_point(): return fillet_face()[0]
# (name, expected feature, point on the face or None for the fillet, view)
TARGETS=[("pad top","Pad",App.Vector(4,8,5),"top"), ("pocket floor","Pocket",App.Vector(10,5,2),"top"), ("fillet","Fillet",None,"face")]
def s0():
    from freecad.NyroUI import mode
    if mode.instance().is_active: mode.instance().reload()
    else: mode.instance().activate()
    mw.resize(1366, 768)
    doc=App.newDocument("T"); body=doc.addObject("PartDesign::Body","Body")
    sk=body.newObject("Sketcher::SketchObject","Sketch")
    for a,b in [((0,0),(20,0)),((20,0),(20,10)),((20,10),(0,10)),((0,10),(0,0))]:
        sk.addGeometry(Part.LineSegment(App.Vector(*a,0),App.Vector(*b,0)))
    pad=body.newObject("PartDesign::Pad","Pad"); pad.Profile=sk; pad.Length=5
    sk2=body.newObject("Sketcher::SketchObject","Sketch001"); sk2.AttachmentSupport=[(body.Origin.OriginFeatures[3],"")]; sk2.MapMode="FlatFace"
    sk2.AttachmentOffset=App.Placement(App.Vector(0,0,5),App.Rotation())
    sk2.addGeometry(Part.Circle(App.Vector(10,5,0),App.Vector(0,0,1),2))
    pocket=body.newObject("PartDesign::Pocket","Pocket"); pocket.Profile=sk2; pocket.Length=3
    body.newObject("PartDesign::Fillet","Fillet").Base=(pocket,["Edge1"])
    doc.recompute(); sk.Visibility=False; sk2.Visibility=False
def make_step(i):
    def step():
        name, expected, p, view = TARGETS[i]
        v=Gui.activeDocument().activeView()
        if view=="top": v.viewTop()
        else:  # look straight at the narrow fillet face, seen edge-on from the iso view
            n=fillet_face()[1]; v.setViewDirection((-n.x,-n.y,-n.z))
        Gui.SendMsgToActiveView("ViewFit")
        QtCore.QTimer.singleShot(1500, lambda: click(i, p or fillet_point()))  # after the view animation
    return step
def click(i, p):
    w=gl(); x,y=Gui.activeDocument().activeView().getPointOnViewport(p)
    pos=QtCore.QPoint(int(x/w.devicePixelRatioF()), int(w.height()-y/w.devicePixelRatioF()-1))
    QTest.mouseDClick(w, QtCore.Qt.LeftButton, pos=pos)
    QtCore.QTimer.singleShot(1500, lambda: check(i))
def check(i):
    name, expected = TARGETS[i][:2]
    e=Gui.ActiveDocument.getInEdit(); got=e.Object.Name if e else None
    log("%s -> edit=%s%s" % (name, got, "" if got==expected else " ERR expected %s" % expected))
    shot(name.replace(" ","_"))
    if Gui.Control.activeDialog(): Gui.Control.closeDialog()
    if Gui.ActiveDocument.getInEdit(): Gui.ActiveDocument.resetEdit()
def s_end():
    from freecad.NyroUI import mode
    mode.instance().deactivate()
    for d in list(App.listDocuments()): App.closeDocument(d)
    log("off ok")
    QtWidgets.QApplication.instance().quit()
_steps=[s0]+[make_step(i) for i in range(len(TARGETS))]+[s_end]
def _run(i=0):
    if i < len(_steps):
        try: _steps[i]()
        except Exception:
            import traceback; log("ERR %d %s" % (i, traceback.format_exc()))
        QtCore.QTimer.singleShot(5000, lambda: _run(i+1))
QtCore.QTimer.singleShot(4000, _run)
