# SPDX-License-Identifier: MIT
# Overlay layout: tree alone on the left, property view and tasks on the right
# as one card (Data | View | Tasks). Checks the card follows a task dialog,
# that switching to the original interface brings back FreeCAD's combined
# "Model" panel with all overlay parameters, that switching back works, and
# that a reload (e.g. after the preferences changed) keeps the card intact.
# Env: TAG (default "panels"), NYROUI_TEST_OUT.
import os, FreeCAD as App, FreeCADGui as Gui
from PySide import QtCore, QtWidgets
TAG=os.environ.get("TAG","panels"); OUT=os.environ.get("NYROUI_TEST_OUT","/tmp/nyroui-tests")+"/"; os.makedirs(OUT, exist_ok=True)
mw=Gui.getMainWindow(); app=QtWidgets.QApplication.instance(); S={}
BASE="User parameter:BaseApp/MainWindow/DockWindows/"; PREFS="User parameter:BaseApp/Preferences/DockWindows/"
def log(m): open(OUT+TAG+"_log.txt","a").write(m+"\n")
def params():
    return {
        "left": App.ParamGet(BASE+"OverlayLeft").GetString("Widgets",""),
        "right": App.ParamGet(BASE+"OverlayRight").GetString("Widgets",""),
        "leftTransparent": [c for c in App.ParamGet(BASE+"OverlayLeft").GetContents() or [] if c[1]=="Transparent"],
        "combo": [c for c in App.ParamGet(PREFS+"ComboView").GetContents() or [] if c[1]=="Enabled"],
        "tree": [c for c in App.ParamGet(PREFS+"TreeView").GetContents() or [] if c[1]=="Enabled"],
        "props": [c for c in App.ParamGet(PREFS+"PropertyView").GetContents() or [] if c[1]=="Enabled"],
    }
def docks(): return sorted(d.objectName() for d in mw.findChildren(QtWidgets.QDockWidget) if d.isVisible())
def header(): return mw.findChild(QtWidgets.QWidget,"NyroUIPanelCardHeader")
def current():
    h=header()
    return [b.text() for b in h.findChildren(QtWidgets.QToolButton) if b.isChecked()] if h else None
def check(cond, msg):
    if not cond: log("ERR " + msg)
def s0():
    from freecad.NyroUI import mode
    S["mode"]=mode.instance()
    if S["mode"].is_active: S["mode"].deactivate()
def s1():
    S["original"]=params(); S["original_docks"]=docks(); log("original %s %s" % (S["original"], S["original_docks"]))
    S["mode"].activate()
    App.newDocument("T"); import Part
    b=App.ActiveDocument.addObject("PartDesign::Body","Body"); sk=b.newObject("Sketcher::SketchObject","Sketch")
    sk.addGeometry(Part.Circle(App.Vector(0,0,0),App.Vector(0,0,1),10)); p=b.newObject("PartDesign::Pad","Pad"); p.Profile=sk
    App.ActiveDocument.recompute()
def s2():
    log("active docks %s params %s header %s" % (docks(), params(), current()))
    check("Tree view" in docks() and "Property view" in docks() and "Model" not in docks(), "tree and properties not separate")
    check(current()==["Data"], "card not on Data")
    Gui.ActiveDocument.setEdit(App.ActiveDocument.getObject("Pad"))
def s3():
    log("in task: %s" % current()); check(current()==["Tasks"], "card did not switch to Tasks")
    Gui.Control.closeDialog(); Gui.ActiveDocument.resetEdit()
def s4():
    log("after task: %s" % current()); check(current()==["Data"], "card did not switch back")
    S["mode"].deactivate()
def s5():
    p=params(); d=docks(); log("deactivated docks %s params %s header %s" % (d, p, header()))
    check(p==S["original"], "parameters not restored: %s" % p)
    check("Model" in d and "Tree view" not in d and "Property view" not in d, "combined Model panel not back: %s" % d)
    check(header() is None, "card header left over")
    S["mode"].activate()
def card_state():
    h=header(); sp=[s for s in mw.findChildren(QtWidgets.QSplitter) if s.metaObject().className()=="Gui::OverlaySplitter" and s.count() and s.widget(0).objectName() in ("Tasks","Property view")]
    return {"header": bool(h and h.isVisible()), "splitter": [(s.isVisible(), s.sizes(), [s.widget(i).objectName() for i in range(s.count())]) for s in sp]}
def s6():
    log("reactivated docks %s header %s card %s" % (docks(), current(), card_state()))
    check(current()==["Data"], "card missing after reactivation")
    Gui.Selection.addSelection(App.ActiveDocument.getObject("Body"))
    S["mode"].reload()
def s7():
    st=card_state(); log("after reload docks %s params %s card %s" % (docks(), params(), st))
    check(st["header"] and st["splitter"] and st["splitter"][0][0] and max(st["splitter"][0][1]) > 100, "card broken after reload")
    check("Tree view" in docks() and "Property view" in docks(), "panels missing after reload")
    for d in list(App.listDocuments()): App.closeDocument(d)
    app.quit()
steps=[s0,s1,s2,s3,s4,s5,s6,s7]
def run(i=0):
    if i<len(steps):
        try: steps[i]()
        except Exception:
            import traceback; log("ERR step %d %s" % (i, traceback.format_exc()))
        QtCore.QTimer.singleShot(2500, lambda: run(i+1))
QtCore.QTimer.singleShot(3000, run)
