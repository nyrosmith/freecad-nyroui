# SPDX-License-Identifier: MIT
# Understandable recompute errors: a pocket on an open sketch fails, the
# chamfer after it fails as a follow-up. The pill at the top of the 3D view
# names the cause in plain words with "Edit sketch", counts the follow-up,
# steps through two causes, hides on ×, opens the sketch, and disappears
# once the sketch is closed and the model recomputes cleanly.
# Expected log: lines without ERR.
import os, FreeCAD as App, FreeCADGui as Gui, Part
from PySide import QtCore, QtWidgets
TAG=os.environ.get("TAG","errors"); OUT=os.environ.get("NYROUI_TEST_OUT","/tmp/nyroui-tests")+"/"; os.makedirs(OUT, exist_ok=True)
mw=Gui.getMainWindow()
def log(m): open(OUT+TAG+"_log.txt","a").write(m+"\n")
def shot(n):
    QtWidgets.QApplication.processEvents(); mw.grab().save(OUT+TAG+"_"+n+".png")
def huds():
    return [w for w in mw.findChildren(QtWidgets.QFrame,"NyroUIHud") if w.isVisible()]
def error_pill():
    for w in huds():
        if w.y() < 100: return w
    return None
def pill_text():
    w=error_pill()
    if w is None: return None
    return " ".join(c.text() for c in w.findChildren(QtWidgets.QWidget) if hasattr(c,"text") and c.isVisible())
def button(text):
    w=error_pill()
    return next((b for b in w.findChildren(QtWidgets.QToolButton) if b.text()==text and b.isVisible()), None) if w else None
def expect(name, ok, detail=""):
    log("%s -> %s%s" % (name, detail, "" if ok else " ERR"))
def line(sk, a, b): sk.addGeometry(Part.LineSegment(App.Vector(*a,0),App.Vector(*b,0)))
def s0():
    from freecad.NyroUI import mode
    if mode.instance().is_active: mode.instance().reload()
    else: mode.instance().activate()
    mw.resize(1366, 768)
    doc=App.newDocument("T"); body=doc.addObject("PartDesign::Body","Body")
    sk=body.newObject("Sketcher::SketchObject","Sketch")
    for a,b in [((0,0),(20,0)),((20,0),(20,10)),((20,10),(0,10)),((0,10),(0,0))]: line(sk,a,b)
    pad=body.newObject("PartDesign::Pad","Pad"); pad.Profile=sk; pad.Length=5
    doc.recompute()
    op=body.newObject("Sketcher::SketchObject","OpenSketch")
    op.AttachmentSupport=[(doc.getObject("XY_Plane"),"")]; op.MapMode="FlatFace"
    op.AttachmentOffset=App.Placement(App.Vector(0,0,5),App.Rotation())
    for a,b in [((2,2),(6,2)),((6,2),(6,6)),((6,6),(2,6))]: line(op,a,b)
    pk=body.newObject("PartDesign::Pocket","Pocket"); pk.Profile=op; pk.Length=2
    ch=body.newObject("PartDesign::Chamfer","Chamfer"); ch.Base=(pk,["Edge1"]); ch.Size=0.5
    doc.recompute(); sk.Visibility=False; op.Visibility=False
    Gui.activeDocument().activeView().viewIsometric(); Gui.SendMsgToActiveView("ViewFit")
def s1():
    t=pill_text()
    expect("cause", t is not None and "Pocket" in t and "not closed" in t and "1 follow-up" in t and button("Edit sketch") is not None, t)
    from freecad.NyroUI.core import problems
    expect("tree states", problems.state(("T","Pocket"))==problems.CAUSE and problems.state(("T","Chamfer"))==problems.FOLLOW_UP,
           "%s %s" % (problems.state(("T","Pocket")), problems.state(("T","Chamfer"))))
    shot("cause")
def s2():
    # A second cause in another body: a fillet larger than the part.
    doc=App.ActiveDocument; b2=doc.addObject("PartDesign::Body","Body2")
    s=b2.newObject("Sketcher::SketchObject","Sketch2")
    for a,b in [((30,0),(40,0)),((40,0),(40,5)),((40,5),(30,5)),((30,5),(30,0))]: line(s,a,b)
    p=b2.newObject("PartDesign::Pad","Pad2"); p.Profile=s; p.Length=3
    doc.recompute()
    f=b2.newObject("PartDesign::Fillet","Fillet"); f.Base=(p,["Edge1"]); f.Radius=50
    doc.recompute(); s.Visibility=False
def s3():
    t=pill_text(); expect("two causes", t is not None and "1/2" in t, t)
    button("›").click(); QtWidgets.QApplication.processEvents()
    t=pill_text(); expect("next", t is not None and "Fillet" in t and "2/2" in t and "too large" in t.lower(), t)
    shot("fillet")
    button("×").click(); QtWidgets.QApplication.processEvents()
    expect("dismissed", error_pill() is None)
def s4():
    App.ActiveDocument.Fillet.Radius=0.5; App.ActiveDocument.recompute()
def s4b():
    t=pill_text(); expect("other problem set shows again", t is not None and "Pocket" in t, t)
    button("Edit sketch").click()
def s5():
    e=Gui.ActiveDocument.getInEdit()
    expect("edit sketch", e is not None and e.Object.Name=="OpenSketch", e.Object.Name if e else None)
    expect("hidden in edit", error_pill() is None)
    Gui.ActiveDocument.resetEdit()
def s6():
    op=App.ActiveDocument.OpenSketch; line(op,(2,6),(2,2)); App.ActiveDocument.recompute()
def s7():
    expect("clean recompute hides", error_pill() is None, str(pill_text()))
    from freecad.NyroUI.core import problems
    expect("tree clean", problems.state(("T","Pocket"))=="", problems.state(("T","Pocket")))
    shot("clean")
def s_end():
    from freecad.NyroUI import mode
    mode.instance().deactivate()
    expect("off", not huds())
    for d in list(App.listDocuments()): App.closeDocument(d)
    QtWidgets.QApplication.instance().quit()
_steps=[s0,s1,s2,s3,s4,s4b,s5,s6,s7,s_end]
def _run(i=0):
    if i < len(_steps):
        try: _steps[i]()
        except Exception:
            import traceback; log("ERR %d %s" % (i, traceback.format_exc()))
        QtCore.QTimer.singleShot(2500, lambda: _run(i+1))
QtCore.QTimer.singleShot(4000, _run)
