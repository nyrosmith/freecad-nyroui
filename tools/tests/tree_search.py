# SPDX-License-Identifier: MIT
# Search field above the model tree: shown above the tree, highlights matches,
# expands their collapsed parents and collapses them again, scrolls to the
# first match, Enter selects it, "No match", a real mouse click focuses the
# field (also over the 3D view in the overlay), removed on deactivation.
# Needs xdotool. Env: TAG (default "ts"), OVERLAY (1 default, 0: docked tree),
# NYROUI_TEST_OUT.
import os, subprocess, FreeCAD as App, FreeCADGui as Gui, Part
from PySide import QtCore, QtGui, QtWidgets
OVERLAY=os.environ.get("OVERLAY","1")!="0"; TAG=os.environ.get("TAG","ts"); OUT=os.environ.get("NYROUI_TEST_OUT","/tmp/nyroui-tests")+"/"; os.makedirs(OUT, exist_ok=True)
mw=Gui.getMainWindow(); app=QtWidgets.QApplication.instance()
def shot(n, rect=(0,120,480,420)):
    app.processEvents(); QtGui.QGuiApplication.primaryScreen().grabWindow(0).copy(*rect).save(OUT+TAG+"_"+n+".png")
def log(m): open(OUT+TAG+"_log.txt","a").write(m+"\n")
def check(ok, m): log(("ok  " if ok else "ERR ")+m)
def ui(): from freecad.NyroUI import mode; return mode.instance()
def tree(): return [t for t in mw.findChildren(QtWidgets.QTreeWidget) if t.metaObject().className()=="Gui::TreeWidget"][0]
def field(): return mw.findChild(QtWidgets.QLineEdit, "NyroUITreeSearch")
def count(): l=mw.findChild(QtWidgets.QLabel, "NyroUITreeSearchCount"); return l.text() if l and l.isVisible() else ""
def find(label):
    m=tree().model()
    def walk(p):
        for r in range(m.rowCount(p)):
            i=m.index(r,0,p)
            if i.data()==label: return i
            f=walk(i)
            if f is not None: return f
    return walk(QtCore.QModelIndex())
def key(k, mod=QtCore.Qt.KeyboardModifier.NoModifier):
    for t in (QtCore.QEvent.Type.KeyPress, QtCore.QEvent.Type.KeyRelease):
        app.sendEvent(field(), QtGui.QKeyEvent(t, k, mod))
def build_model():
    doc = App.newDocument("Bracket")
    body = doc.addObject("PartDesign::Body", "Body")
    Gui.activeDocument().activeView().setActiveObject("pdbody", body)
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 80, 50, 14
    doc.recompute()
    vertical = ["Edge%d" % (n + 1) for n, e in enumerate(box.Shape.Edges)
                if abs(e.Vertexes[0].Point.z - e.Vertexes[1].Point.z) > 1]
    fillet = body.newObject("PartDesign::Fillet", "Fillet")
    fillet.Base = (box, vertical)
    fillet.Radius = 8
    doc.recompute()
    top = max(range(len(fillet.Shape.Faces)), key=lambda i: fillet.Shape.Faces[i].CenterOfMass.z)
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.AttachmentSupport = [(fillet, "Face%d" % (top + 1))]
    sketch.MapMode = "FlatFace"
    for x in (15, 65):
        sketch.addGeometry(Part.Circle(App.Vector(x, 25, 0), App.Vector(0, 0, 1), 6))
    doc.recompute()
    pocket = body.newObject("PartDesign::Pocket", "Pocket")
    pocket.Profile = sketch
    pocket.Type = "ThroughAll"
    doc.recompute()
    Gui.activeDocument().activeView().viewIsometric()
    Gui.SendMsgToActiveView("ViewFit")
    return doc



s=[]
def s0():
    App.ParamGet("User parameter:BaseApp/Preferences/Mod/NyroUI").SetBool("Overlay", OVERLAY)
    App.ParamGet("User parameter:BaseApp/Preferences/Mod/NyroUI").SetBool("TreeSearch", True)
    g=QtGui.QGuiApplication.primaryScreen().geometry(); mw.setGeometry(0,0,g.width(),g.height())
    if ui().is_active: ui().reload()
    else: ui().activate()
    build_model()
s.append(s0)
def a1():
    f=field()
    check(f is not None and f.isVisible(), "field shown")
    t=tree()
    check(f.mapTo(mw, QtCore.QPoint(0, f.height())).y() <= t.mapTo(mw, QtCore.QPoint(0,0)).y(), "field above the tree")
    t.collapse(find("Pocket")); app.processEvents()
    shot("1_idle")
s.append(a1)
def a2():
    field().setFocus(); field().setText("sketch"); app.processEvents()
    sk=find("Sketch"); t=tree()
    check(t.isExpanded(find("Pocket")), "parent of the match expanded")
    check(t.visualRect(sk).intersects(t.viewport().rect()), "match visible")
    check(count()=="1/1", "count %r" % count())
    shot("2_match")
s.append(a2)
def a3():
    key(QtCore.Qt.Key.Key_Return); app.processEvents()
    sel=[o.Label for o in Gui.Selection.getSelection()]
    check(sel==["Sketch"], "Enter selects the match %s" % sel)
    field().setText("e"); app.processEvents()
    log("matches for 'e': %s" % count())
    shot("3_many")
s.append(a3)
def a4():
    field().setText("xyz"); app.processEvents()
    check(count()=="No match", "no match label %r" % count())
    check(not tree().isExpanded(find("Pocket")), "parent collapsed again when no match needs it")
    shot("4_nomatch")
    key(QtCore.Qt.Key.Key_Escape); app.processEvents()
    check(field().text()=="", "Esc clears")
s.append(a4)
def a5():
    Gui.Selection.clearSelection(); tree().setFocus(); app.processEvents()
    f=field(); c=f.mapToGlobal(f.rect().center())
    subprocess.run(["xdotool","mousemove",str(c.x()),str(c.y()),"click","1"], check=False)
s.append(a5)
def a6():
    check(field().hasFocus(), "real mouse click focuses the field (focus: %s)" % (app.focusWidget().metaObject().className() if app.focusWidget() else None))
    field().setText("pock"); app.processEvents()
s.append(a6)
def a7():
    ui().deactivate()
s.append(a7)
def a8():
    check(field() is None, "field removed on deactivation")
    ui().activate()
s.append(a8)
def a9():
    check(field() is not None and field().text()=="", "field back, empty, after activation")
s.append(a9)
def end():
    App.ParamGet("User parameter:BaseApp/Preferences/Mod/NyroUI").RemBool("Overlay")
    for d in list(App.listDocuments()): App.closeDocument(d)
    app.quit()
s.append(end)
def _run(i=0):
    if i < len(s):
        try: s[i]()
        except Exception:
            import traceback; log("ERR step %d: %s" % (i, traceback.format_exc()))
        QtCore.QTimer.singleShot(2500, lambda: _run(i+1))
QtCore.QTimer.singleShot(3000, _run)
