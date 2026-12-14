# SPDX-License-Identifier: MIT
# Live selection info: the pill at the bottom of the 3D view shows the measures
# of the selection (edge length, circle diameter, face area, distance of two
# vertices, angle and distance of two faces, size of an object); hidden with
# nothing selected, for an origin plane and while a sketch is in edit.
# Expected log: "<case> -> <pill text>" without ERR.
import os, FreeCAD as App, FreeCADGui as Gui, Part
from PySide import QtCore, QtWidgets
TAG=os.environ.get("TAG","selinfo"); OUT=os.environ.get("NYROUI_TEST_OUT","/tmp/nyroui-tests")+"/"; os.makedirs(OUT, exist_ok=True)
mw=Gui.getMainWindow()
def log(m): open(OUT+TAG+"_log.txt","a").write(m+"\n")
def shot(n):
    QtWidgets.QApplication.processEvents(); mw.grab().save(OUT+TAG+"_"+n+".png")
def pill():
    w=mw.findChild(QtWidgets.QFrame,"NyroUIHud")
    if w is None or not w.isVisible(): return None
    return " ".join(c.text() for c in w.findChildren(QtWidgets.QWidget) if hasattr(c,"text") and c.isVisible())
def face_of(shape, test):
    return next("Face%d" % (i+1) for i,f in enumerate(shape.Faces) if test(f))
# (case, [(object, sub)], words expected in the pill, or None = hidden)
def cases():
    pad=App.ActiveDocument.Pad; s=pad.Shape
    top=face_of(s, lambda f: abs(f.CenterOfMass.z-5)<1e-6 and f.Area>100)
    bottom=face_of(s, lambda f: abs(f.CenterOfMass.z)<1e-6)
    side=face_of(s, lambda f: abs(f.CenterOfMass.x)<1e-6)
    hole=face_of(s, lambda f: type(f.Surface).__name__=="Cylinder")
    line=next("Edge%d"%(i+1) for i,e in enumerate(s.Edges) if type(e.Curve).__name__=="Line" and abs(e.Length-20)<1e-6)
    circ=next("Edge%d"%(i+1) for i,e in enumerate(s.Edges) if type(e.Curve).__name__=="Circle")
    return [
        ("edge", [("Pad",line)], ["20"]),
        ("circle", [("Pad",circ)], ["Ø","4"]),
        ("hole face", [("Pad",hole)], ["Ø"]),
        ("top face", [("Pad",top)], ["cm"]),
        ("two vertices", [("Pad","Vertex1"),("Pad","Vertex2")], ["Δ"]),
        ("parallel faces", [("Pad",top),("Pad",bottom)], ["5"]),
        ("perpendicular faces", [("Pad",top),("Pad",side)], ["90"]),
        ("object", [("Body","")], ["×","Volum"]),
        ("origin plane", [("Origin","XY_Plane.")], None),  # nearly infinite: nothing to measure
        ("nothing", [], None),
    ]
def select(items):
    Gui.Selection.clearSelection()
    for obj, sub in items:
        body=App.ActiveDocument.Body
        if obj=="Body": Gui.Selection.addSelection(App.ActiveDocument.Name, "Body")
        else: Gui.Selection.addSelection(App.ActiveDocument.Name, body.Name, obj+"."+sub)
def s0():
    from freecad.NyroUI import mode
    if mode.instance().is_active: mode.instance().reload()
    else: mode.instance().activate()
    mw.resize(1366, 768)
    doc=App.newDocument("T"); body=doc.addObject("PartDesign::Body","Body")
    sk=body.newObject("Sketcher::SketchObject","Sketch")
    for a,b in [((0,0),(20,0)),((20,0),(20,10)),((20,10),(0,10)),((0,10),(0,0))]:
        sk.addGeometry(Part.LineSegment(App.Vector(*a,0),App.Vector(*b,0)))
    sk.addGeometry(Part.Circle(App.Vector(10,5,0),App.Vector(0,0,1),2))
    pad=body.newObject("PartDesign::Pad","Pad"); pad.Profile=sk; pad.Length=5
    doc.recompute(); sk.Visibility=False
    Gui.activeDocument().activeView().viewIsometric(); Gui.SendMsgToActiveView("ViewFit")
    App.ParamGet("User parameter:BaseApp/Preferences/Mod/NyroUI").SetBool("SelectionInfo", True)
STATE={"cases":None}
def make_step(i):
    def step():
        if STATE["cases"] is None: STATE["cases"]=cases()
        case, items, words = STATE["cases"][i]
        select(items)
        QtCore.QTimer.singleShot(800, lambda: check(case, words))
    return step
def check(case, words):
    text=pill()
    if words is None: ok = text is None
    else: ok = text is not None and all(w in text for w in words)
    log("%s -> %s%s" % (case, text, "" if ok else " ERR expected %s" % words))
    shot(case.replace(" ","_"))
def s_sketch():
    Gui.Selection.clearSelection(); Gui.ActiveDocument.setEdit("Sketch")
    QtCore.QTimer.singleShot(1500, lambda: (Gui.Selection.addSelection(App.ActiveDocument.Name,"Sketch","Edge1"),
        QtCore.QTimer.singleShot(800, lambda: (log("sketch edit -> %s%s" % (pill(), "" if pill() is None else " ERR expected hidden")),
            Gui.ActiveDocument.resetEdit()))))
def s_end():
    from freecad.NyroUI import mode
    mode.instance().deactivate()
    log("off -> hud gone: %s" % (mw.findChild(QtWidgets.QFrame,"NyroUIHud") is None or "ERR"))
    for d in list(App.listDocuments()): App.closeDocument(d)
    QtWidgets.QApplication.instance().quit()
_steps=[s0]+[make_step(i) for i in range(10)]+[s_sketch, s_end]
def _run(i=0):
    if i < len(_steps):
        try: _steps[i]()
        except Exception:
            import traceback; log("ERR %d %s" % (i, traceback.format_exc()))
        QtCore.QTimer.singleShot(2500, lambda: _run(i+1))
QtCore.QTimer.singleShot(4000, _run)
