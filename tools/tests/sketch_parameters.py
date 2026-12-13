# SPDX-License-Identifier: MIT
# Parameter card, sketch dimensions: named dimensions of a sketch are listed
# under the sketch (reference dimensions read only), with users in the
# tooltip. Editing one changes the sketch and the pad (one undo step), a bare
# number keeps the unit, "=..." sets an expression, Up steps by one, a value the
# sketch rejects shows a message and keeps the old one.
# Expected log: lines without ERR. Needs the overlay (default).
import os, FreeCAD as App, FreeCADGui as Gui, Part, Sketcher
from PySide import QtCore, QtWidgets
from PySide6.QtTest import QTest
TAG=os.environ.get("TAG","sketchparams"); OUT=os.environ.get("NYROUI_TEST_OUT","/tmp/nyroui-tests")+"/"; os.makedirs(OUT, exist_ok=True)
mw=Gui.getMainWindow()
def log(m): open(OUT+TAG+"_log.txt","a").write(m+"\n")
def shot(n):
    QtWidgets.QApplication.processEvents(); mw.grab().save(OUT+TAG+"_"+n+".png")
def expect(name, ok, detail=""):
    log("%s -> %s%s" % (name, detail, "" if ok else " ERR"))
def header_button(text):
    h=mw.findChild(QtWidgets.QWidget,"NyroUIPanelCardHeader")
    return next((b for b in h.findChildren(QtWidgets.QToolButton) if b.text()==text), None) if h else None
def view(): return mw.findChild(QtWidgets.QWidget,"NyroUIParameterView")
def tree(): return mw.findChild(QtWidgets.QTreeWidget,"NyroUIParameterTree")
def rows():
    t=tree(); out=[]
    for i in range(t.topLevelItemCount()):
        h=t.topLevelItem(i)
        for j in range(h.childCount()): out.append((h.text(0), h.child(j).text(0), h.child(j).text(1), h.child(j)))
    return out
def row(name): return next(r for r in rows() if r[1]==name)
def editor():
    eds=[e for e in tree().findChildren(QtWidgets.QLineEdit) if e.isVisible()]
    return eds[-1] if eds else None
def edit(name, text, key=QtCore.Qt.Key_Return):
    item=row(name)[3]; t=tree(); t.setCurrentItem(item); t.editItem(item,1)
    QtWidgets.QApplication.processEvents()
    ed=editor()
    ed.setText(text) if text is not None else None
    QTest.keyClick(ed, key)
    QtWidgets.QApplication.processEvents()
def datum(name): return App.ActiveDocument.Sketch.getDatum(name).Value
def line(sk, a, b): sk.addGeometry(Part.LineSegment(App.Vector(a[0],a[1],0),App.Vector(b[0],b[1],0)))
def s0():
    from freecad.NyroUI import mode
    if mode.instance().is_active: mode.instance().reload()
    else: mode.instance().activate()
    mw.resize(1366, 768)
    doc=App.newDocument("T"); body=doc.addObject("PartDesign::Body","Body")
    xy=next(f for f in body.Origin.OriginFeatures if f.Role=="XY_Plane")
    sk=body.newObject("Sketcher::SketchObject","Sketch"); sk.AttachmentSupport=(xy,[""]); sk.MapMode="FlatFace"
    pts=[(0,0),(40,0),(40,20),(0,20)]
    for i in range(4): line(sk, pts[i], pts[(i+1)%4])
    for i in range(4): sk.addConstraint(Sketcher.Constraint("Coincident",i,2,(i+1)%4,1))
    for c in (("Horizontal",0),("Horizontal",2),("Vertical",1),("Vertical",3)): sk.addConstraint(Sketcher.Constraint(*c))
    sk.addConstraint(Sketcher.Constraint("DistanceX",0,1,0,2,40)); sk.renameConstraint(len(sk.Constraints)-1,"width")
    sk.addConstraint(Sketcher.Constraint("DistanceY",1,1,1,2,20)); sk.renameConstraint(len(sk.Constraints)-1,"height")
    sk.addGeometry(Part.Circle(App.Vector(20,10,0),App.Vector(0,0,1),4))
    sk.addConstraint(Sketcher.Constraint("Radius",4,4)); sk.renameConstraint(len(sk.Constraints)-1,"hole")
    sk.addConstraint(Sketcher.Constraint("Distance",2,30)); sk.renameConstraint(len(sk.Constraints)-1,"top")
    sk.setDriving(len(sk.Constraints)-1, False)
    sk.addConstraint(Sketcher.Constraint("DistanceX",0,1,0,2,40))  # unnamed: not listed
    sk.delConstraint(len(sk.Constraints)-1)
    pad=body.newObject("PartDesign::Pad","Pad"); pad.Profile=sk; pad.setExpression("Length","Sketch.Constraints.height / 2")
    doc.recompute(); sk.Visibility=False
    Gui.activeDocument().activeView().viewIsometric(); Gui.SendMsgToActiveView("ViewFit")
def s1():
    b=header_button("ƒx"); expect("header button", b is not None)
    b.click()
def s2():
    r=[(a,b,c) for a,b,c,_i in rows()]
    expect("rows", ("Sketch","width","40,00 mm") in r and ("Sketch","height","20,00 mm") in r and ("Sketch","hole","4,00 mm") in r
           and any(x[1]=="top" for x in r), str(r))
    tip=row("height")[3].toolTip(0); expect("users tooltip", "Pad.Length" in tip, tip.replace("\n"," | "))
    top=row("top")[3]; expect("reference read only", not (top.flags() & QtCore.Qt.ItemFlag.ItemIsEditable), top.toolTip(0).replace("\n"," | "))
    shot("list")
    edit("width","50")
def s3():
    pad=App.ActiveDocument.Pad
    expect("bare number keeps mm", abs(datum("width")-50)<1e-6 and abs(pad.Shape.BoundBox.XLength-50)<1e-6, str(pad.Shape.BoundBox.XLength))
    App.ActiveDocument.undo(); App.ActiveDocument.recompute()
    expect("one undo step", abs(datum("width")-40)<1e-6, str(datum("width")))
    edit("height","=Sketch.Constraints.width / 4")
def s4():
    r=row("height"); expect("expression", r[2].startswith("ƒ") and "10,00" in r[2], r[2])
    expect("pad follows", abs(App.ActiveDocument.Pad.Length.Value-5)<1e-6, str(App.ActiveDocument.Pad.Length))
    edit("hole", None, QtCore.Qt.Key_Up)  # 4 mm -> 5 mm
def s5():
    ed=editor()
    if ed is not None: QTest.keyClick(ed, QtCore.Qt.Key_Escape)
    expect("up steps", abs(datum("hole")-5)<1e-6, str(datum("hole")))
    edit("hole","-3")
def s6():
    st=[l for l in view().findChildren(QtWidgets.QLabel) if l.isVisible() and "hole:" in l.text()]
    expect("rejected value: message", bool(st), st[0].text() if st else "")
    expect("rejected value: kept", abs(datum("hole")-5)<1e-6 and "Invalid" not in App.ActiveDocument.Sketch.State,
           "%s %s" % (datum("hole"), App.ActiveDocument.Sketch.State))
    shot("edited")
def s_end():
    from freecad.NyroUI import mode
    mode.instance().deactivate()
    QtCore.QTimer.singleShot(500, s_quit)
def s_quit():
    for d in list(App.listDocuments()): App.closeDocument(d)
    QtWidgets.QApplication.instance().quit()
_steps=[s0,s1,s2,s3,s4,s5,s6,s_end]
def _run(i=0):
    if i < len(_steps):
        try: _steps[i]()
        except Exception:
            import traceback; log("ERR %d %s" % (i, traceback.format_exc()))
        QtCore.QTimer.singleShot(2000, lambda: _run(i+1))
QtCore.QTimer.singleShot(4000, _run)
