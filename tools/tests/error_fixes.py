# SPDX-License-Identifier: MIT
# Fixes in the error pill: a fillet too large shows the largest size that works
# and "Use …" makes the model recompute cleanly; a pocket on a sketch with a
# small gap marks the open ends in the 3D view and "Close gap" fixes it; a
# Part workbench fillet gets "Use …" too; a formula with a typo gets "Use
# <closest name>"; a pocket into the air gets "Reverse direction".
# Frames <TAG>_*.png show before and after. Expected log: lines without ERR.
import os, FreeCAD as App, FreeCADGui as Gui, Part
from PySide import QtCore, QtGui, QtWidgets
TAG=os.environ.get("TAG","fixes"); OUT=os.environ.get("NYROUI_TEST_OUT","/tmp/nyroui-tests")+"/"; os.makedirs(OUT, exist_ok=True)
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
def markers():
    from freecad.NyroUI import mode
    return mode.instance().active_component("error_hints")._markers._root is not None
def line(sk, a, b): sk.addGeometry(Part.LineSegment(App.Vector(*a,0),App.Vector(*b,0)))
s=[]
def s0():
    from freecad.NyroUI import mode
    if not mode.instance().is_active: mode.instance().activate()
    g=QtGui.QGuiApplication.primaryScreen().geometry(); mw.setGeometry(0,0,g.width(),g.height())
    doc=App.newDocument("T"); body=doc.addObject("PartDesign::Body","Body")
    sk=body.newObject("Sketcher::SketchObject","Sketch")
    for a,b in [((0,0),(40,0)),((40,0),(40,20)),((40,20),(0,20)),((0,20),(0,0))]: line(sk,a,b)
    pad=body.newObject("PartDesign::Pad","Pad"); pad.Profile=sk; pad.Length=10
    doc.recompute()
    f=body.newObject("PartDesign::Fillet","Fillet"); f.Base=(pad,["Edge1","Edge3","Edge5","Edge7"]); f.Radius=8
    doc.recompute(); sk.Visibility=False
    Gui.activeDocument().activeView().viewIsometric(); Gui.SendMsgToActiveView("ViewFit")
    for w in app.topLevelWidgets():
        if isinstance(w, QtWidgets.QDialog) and w.isVisible(): w.close()
s.append(s0)
def s1():
    t=pill_text(); use=button("Use ")
    expect("largest size offered", t is not None and "works up to" in t and use is not None, t)
    shot("1_fillet")
    if use is not None: use.click()
s.append(s1)
def s2():
    f=App.ActiveDocument.Fillet
    expect("fillet fixed", "Invalid" not in f.State and error_pill() is None, "%s radius %s" % (f.State, f.Radius))
    shot("2_fillet_fixed")
    doc=App.ActiveDocument; body=doc.Body
    op=body.newObject("Sketcher::SketchObject","PocketSketch")
    op.AttachmentSupport=[(f,"Face6")]; op.MapMode="FlatFace"
    # a rectangle whose last line stops 0.4 mm short
    for a,b in [((10,5),(30,5)),((30,5),(30,15)),((30,15),(10,15)),((10,15),(10,5.4))]: line(op,a,b)
    pk=body.newObject("PartDesign::Pocket","Pocket"); pk.Profile=op; pk.Length=4
    doc.recompute()
s.append(s2)
def s3():
    t=pill_text(); close=button("Close")
    expect("open ends shown", t is not None and "2 open ends" in t and close is not None and markers(), t)
    shot("3_open")
    if close is not None: close.click()
s.append(s3)
def s4():
    pk=App.ActiveDocument.Pocket
    expect("gap closed", "Invalid" not in pk.State and error_pill() is None and not markers(), str(pk.State))
    shot("4_closed")
    App.ActiveDocument.undo(); App.ActiveDocument.recompute()
s.append(s4)
def s5():
    expect("undo brings the problem back", pill_text() is not None and markers(), pill_text())
    doc=App.ActiveDocument; doc.removeObject("Pocket"); doc.removeObject("PocketSketch"); doc.Body.Tip=doc.Fillet; doc.recompute()
s.append(s5)
def s5b():
    doc=App.ActiveDocument
    expect("deleting the cause removes the pill", error_pill() is None, "%s | %s" % (pill_text(), [o.Name for o in doc.Objects]))
    # Part workbench fillet, too large
    b=doc.addObject("Part::Box","PBox"); b.Placement.Base=App.Vector(60,0,0); doc.recompute()
    f=doc.addObject("Part::Fillet","PFillet"); f.Base=b; f.Edges=[(1,30.0,30.0),(3,30.0,30.0)]; b.Visibility=False; doc.recompute()
s.append(s5b)
def s6():
    t=pill_text(); use=button("Use ")
    expect("part fillet: largest size", t is not None and "PFillet" in t and "works up to" in t and use is not None, t)
    if use is not None: use.click()
s.append(s6)
def s7():
    f=App.ActiveDocument.PFillet
    expect("part fillet fixed", "Invalid" not in f.State, "%s %s" % (f.State, f.Edges))
    doc=App.ActiveDocument
    v=doc.addObject("App::VarSet","Parameters"); v.addProperty("App::PropertyLength","Thickness","Base"); v.Thickness=12
    doc.Pad.setExpression("Length","Parameters.Thicknes"); doc.recompute()
s.append(s7)
def s8():
    t=pill_text(); use=button("Use Thickness")
    expect("formula: unknown name and suggestion", t is not None and "Thicknes" in t and use is not None, t)
    shot("5_formula")
    if use is not None: use.click()
s.append(s8)
def s9():
    pad=App.ActiveDocument.Pad
    expect("formula fixed", "Invalid" not in pad.State and abs(pad.Length.Value-12)<1e-6, "%s %s %s" % (pad.State, pad.Length, pad.ExpressionEngine))
    doc=App.ActiveDocument; body=doc.Body
    xy=[o for o in body.Origin.OriginFeatures if o.Role=="XY_Plane"][0]
    sk=body.newObject("Sketcher::SketchObject","AirSketch"); sk.AttachmentSupport=[(xy,"")]; sk.MapMode="FlatFace"
    for a,b in [((15,5),(25,5)),((25,5),(25,15)),((25,15),(15,15)),((15,15),(15,5))]: line(sk,a,b)
    pk=body.newObject("PartDesign::Pocket","AirPocket"); pk.Profile=sk; pk.Length=3; doc.recompute(); sk.Visibility=False
s.append(s9)
def s10():
    t=pill_text(); rev=button("Reverse")
    expect("no effect: reverse offered", t is not None and "AirPocket" in t and rev is not None, t)
    shot("6_no_effect")
    if rev is not None: rev.click()
s.append(s10)
def s11():
    pk=App.ActiveDocument.AirPocket
    expect("reversed pocket cuts", pk.Reversed and error_pill() is None, "%s %s" % (pk.Reversed, pill_text()))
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
