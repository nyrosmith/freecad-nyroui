# SPDX-License-Identifier: MIT
# More error fixes: a fillet broken by an undo step says "after …" and Undo
# fixes it; redundant constraints are named and removed by a click;
# conflicting ones are named and selected when the sketch opens; a lost edge
# and a lost attachment face are named and "Choose new reference" opens the
# feature or the attachment editor. Expected log: lines without ERR.
import os, FreeCAD as App, FreeCADGui as Gui, Part, Sketcher
from PySide import QtCore, QtGui, QtWidgets
TAG=os.environ.get("TAG","more"); OUT=os.environ.get("NYROUI_TEST_OUT","/tmp/nyroui-tests")+"/"; os.makedirs(OUT, exist_ok=True)
mw=Gui.getMainWindow(); app=QtWidgets.QApplication.instance()
def log(m): open(OUT+TAG+"_log.txt","a").write(m+"\n")
def shot(n):
    app.processEvents(); QtGui.QGuiApplication.primaryScreen().grabWindow(0).save(OUT+TAG+"_"+n+".png")
def error_pill():
    return next((w for w in mw.findChildren(QtWidgets.QFrame,"NyroUIHud") if w.isVisible() and w.y() < 100), None)
def pill_text():
    w=error_pill()
    return " ".join(c.text() for c in w.findChildren(QtWidgets.QWidget) if hasattr(c,"text") and c.isVisible()) if w else None
def button(prefix):
    w=error_pill()
    return next((b for b in w.findChildren(QtWidgets.QToolButton) if b.text().startswith(prefix) and b.isVisible()), None) if w else None
def expect(name, ok, detail=""):
    log("%s -> %s%s" % (name, detail, "" if ok else " ERR"))
def line(sk, a, b): sk.addGeometry(Part.LineSegment(App.Vector(*a,0),App.Vector(*b,0)))
st={}
s=[]
def s0():
    from freecad.NyroUI import mode
    if not mode.instance().is_active: mode.instance().activate()
    g=QtGui.QGuiApplication.primaryScreen().geometry(); mw.setGeometry(0,0,g.width(),g.height())
    doc=App.newDocument("T"); body=doc.addObject("PartDesign::Body","Body")
    sk=body.newObject("Sketcher::SketchObject","Sketch")
    for a,b in [((0,0),(40,0)),((40,0),(40,20)),((40,20),(0,20)),((0,20),(0,0))]: line(sk,a,b)
    pad=body.newObject("PartDesign::Pad","Pad"); pad.Profile=sk; pad.Length=10
    f=body.newObject("PartDesign::Fillet","Fillet"); f.Base=(pad,["Edge1"]); f.Radius=2
    doc.recompute(); sk.Visibility=False
    for w in app.topLevelWidgets():
        if isinstance(w, QtWidgets.QDialog) and w.isVisible(): w.close()
s.append(s0)
def s1():
    doc=App.ActiveDocument
    doc.openTransaction("Change Radius"); doc.Fillet.Radius=40; doc.commitTransaction(); doc.recompute()
s.append(s1)
def s2():
    t=pill_text(); undo=button("Undo")
    expect("since + undo", t is not None and "after “Change Radius”" in t and undo is not None, t)
    shot("1_since")
    if undo is not None: undo.click()
s.append(s2)
def s3():
    f=App.ActiveDocument.Fillet
    expect("undone", "Invalid" not in f.State and abs(f.Radius.Value-2)<1e-6 and error_pill() is None, "%s %s" % (f.State, f.Radius))
    sk=App.ActiveDocument.Sketch
    sk.addConstraint(Sketcher.Constraint("Horizontal",0)); sk.addConstraint(Sketcher.Constraint("Horizontal",0))
    App.ActiveDocument.recompute()
s.append(s3)
def s4():
    t=pill_text(); rem=button("Remove redundant")
    expect("redundant named", t is not None and "redundant: Horizontal" in t and rem is not None and "after" not in t, t)
    if rem is not None: rem.click()
s.append(s4)
def s5():
    sk=App.ActiveDocument.Sketch
    expect("redundant removed", "Invalid" not in sk.State and error_pill() is None, "%s n=%d" % (sk.State, len(sk.Constraints)))
    st["n"]=len(sk.Constraints)
    sk.addConstraint(Sketcher.Constraint("DistanceX",0,1,0,2,40)); sk.addConstraint(Sketcher.Constraint("DistanceX",0,1,0,2,30))
    App.ActiveDocument.recompute()
s.append(s5)
def s6():
    t=pill_text(); ed=button("Edit sketch")
    expect("conflict named", t is not None and "in conflict: Distance X 40" in t and ed is not None, t)
    shot("2_conflict")
    if ed is not None: ed.click()
s.append(s6)
def s7():
    sel=[n for o in Gui.Selection.getSelectionEx() for n in o.SubElementNames]
    expect("conflicting selected in the sketch", Gui.ActiveDocument.getInEdit() is not None and any(n.startswith("Constraint") for n in sel), str(sel))
    Gui.ActiveDocument.resetEdit()
    sk=App.ActiveDocument.Sketch
    while len(sk.Constraints) > st["n"]: sk.delConstraint(len(sk.Constraints)-1)
    App.ActiveDocument.recompute()
    body=App.ActiveDocument.Body
    f2=body.newObject("PartDesign::Fillet","Fillet2"); f2.Base=(App.ActiveDocument.Fillet,["Edge99"]); f2.Radius=1
    App.ActiveDocument.recompute()
s.append(s7)
def s8():
    t=pill_text(); ch=button("Choose new reference")
    expect("lost edge named", t is not None and "Edge 99 of Fillet no longer exists" in t and ch is not None and "after" not in t, t)
    shot("3_lost")
    if ch is not None: ch.click()
s.append(s8)
def s9():
    e=Gui.ActiveDocument.getInEdit()
    expect("feature opened", e is not None and e.Object.Name=="Fillet2", e.Object.Name if e else None)
    Gui.Control.closeDialog() if Gui.Control.activeDialog() else Gui.ActiveDocument.resetEdit()
    doc=App.ActiveDocument; doc.Body.removeObject(doc.Fillet2); doc.removeObject("Fillet2"); doc.recompute()
    s2=doc.Body.newObject("Sketcher::SketchObject","Attached"); s2.AttachmentSupport=[(doc.Fillet,"Face99")]; s2.MapMode="FlatFace"
    doc.recompute()
s.append(s9)
def s10():
    t=pill_text(); ch=button("Choose new reference")
    expect("lost face named", t is not None and "Face 99 of Fillet" in t and ch is not None, t)
    if ch is not None: ch.click()
s.append(s10)
def s11():
    expect("attachment editor open", Gui.Control.activeDialog(), str(Gui.Control.activeDialog()))
    if Gui.Control.activeDialog(): Gui.Control.closeDialog()
    for d in list(App.listDocuments()): App.closeDocument(d)
    app.quit()
s.append(s11)
def _run(i=0):
    if i < len(s):
        try: s[i]()
        except Exception:
            import traceback; log("ERR step %d: %s" % (i, traceback.format_exc()))
        QtCore.QTimer.singleShot(2500, lambda: _run(i+1))
QtCore.QTimer.singleShot(3000, _run)
