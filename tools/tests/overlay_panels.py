# SPDX-License-Identifier: MIT
# Overlay layout: tree alone on the left, property view and tasks on the right
# as one card (Data | View | Tasks). Checks the card follows a task dialog,
# that the tree keeps showing the open document across every switch (FreeCAD
# does not fill a rebuilt tree), that switching to the original interface
# brings back FreeCAD's combined "Model" panel with all overlay parameters, that the card shrinks to its
# buttons (and lets the mouse through below) while nothing is selected, that
# the tree overlay is at most 300 px wide, the card is cut to its own width, that switching back works, and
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
        "leftGeometry": [c for c in App.ParamGet(BASE+"OverlayLeft").GetContents() or [] if c[1] in ("Width","Offset1","Offset3")],
        "combo": [c for c in App.ParamGet(PREFS+"ComboView").GetContents() or [] if c[1]=="Enabled"],
        "tree": [c for c in App.ParamGet(PREFS+"TreeView").GetContents() or [] if c[1]=="Enabled"],
        "props": [c for c in App.ParamGet(PREFS+"PropertyView").GetContents() or [] if c[1]=="Enabled"],
    }
def docks(): return sorted(d.objectName() for d in mw.findChildren(QtWidgets.QDockWidget) if d.isVisible())
def header(): return mw.findChild(QtWidgets.QWidget,"NyroUIPanelCardHeader")
def current():
    h=header()
    return [b.text() for b in h.findChildren(QtWidgets.QToolButton) if b.isChecked()] if h else None
def tree_items():
    trees=[t for t in mw.findChildren(QtWidgets.QTreeWidget) if t.metaObject().className()=="Gui::TreeWidget" and t.isVisible()]
    return [t.topLevelItemCount() for t in trees]
def embedded_props():
    model=mw.findChild(QtWidgets.QDockWidget,"Model")
    return [w.isVisible() for w in model.findChildren(QtWidgets.QWidget) if w.metaObject().className()=="Gui::PropertyView"] if model else None
def title_buttons():
    d=mw.findChild(QtWidgets.QDockWidget,"NyroUIPropertyView")
    return [b.objectName() for b in d.findChildren(QtWidgets.QAbstractButton) if b.objectName().startswith("qt_dockwidget") and b.isVisible()] if d else []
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
def compact():
    tab=mw.findChild(QtWidgets.QTabWidget,"OverlayRight")
    hint=[l for l in tab.findChildren(QtWidgets.QLabel) if l.isVisible() and "Select an object" in l.text()] if tab else []
    # The mask always cuts the card out (the area is wider); compact, it is also short.
    return bool(hint), (tab.mask().boundingRect().height() < tab.height() // 2) if tab else None
def s1b():
    Gui.Selection.clearSelection()
    QtWidgets.QApplication.processEvents()
def s1c():
    c=compact(); left=mw.findChild(QtWidgets.QTabWidget,"OverlayLeft")
    log("nothing selected: compact %s tree overlay width %s" % (c, left.width() if left else None))
    check(c==(True, True), "card not compact without selection: %s" % (c,))
    check(left is not None and left.width() <= 300, "tree overlay too wide: %s" % (left.width() if left else None))
    right=mw.findChild(QtWidgets.QTabWidget,"OverlayRight")
    check(right is not None and 0 < right.mask().boundingRect().width() <= 330, "card not cut to its width: %s" % (right.mask().boundingRect() if right else None))
    Gui.Selection.addSelection(App.ActiveDocument.getObject("Body"))
def s2():
    c=compact(); log("selected: compact %s" % (c,))
    check(c==(False, False), "card still compact with a selection: %s" % (c,))
    log("active docks %s params %s header %s" % (docks(), params(), current()))
    check("Model" in docks() and "NyroUIPropertyView" in docks(), "tree and properties not separate: %s" % docks())
    check(embedded_props()==[], "property view not moved out of the Model panel: %s" % embedded_props())
    check(not title_buttons(), "title bar of the property panel visible: %s" % title_buttons())
    check(tree_items()==[1], "tree does not show the document: %s" % tree_items())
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
    check(embedded_props()==[True], "property view in the Model panel not back: %s" % embedded_props())
    check(tree_items()==[1], "tree lost the document after switching off: %s" % tree_items())
    check(header() is None, "card header left over")
    S["mode"].activate()
def card_state():
    h=header(); sp=[s for s in mw.findChildren(QtWidgets.QSplitter) if s.metaObject().className()=="Gui::OverlaySplitter" and s.count() and s.widget(0).objectName() in ("Tasks","Property view","NyroUIPropertyView")]
    return {"header": bool(h and h.isVisible()), "splitter": [(s.isVisible(), s.sizes(), [s.widget(i).objectName() for i in range(s.count())]) for s in sp]}
def s6():
    log("reactivated docks %s header %s card %s" % (docks(), current(), card_state()))
    check(current()==["Data"], "card missing after reactivation")
    check(tree_items()==[1], "tree lost the document after switching on again: %s" % tree_items())
    Gui.Selection.addSelection(App.ActiveDocument.getObject("Body"))
    S["mode"].reload()
def s7():
    st=card_state(); log("after reload docks %s params %s card %s" % (docks(), params(), st))
    check(st["header"] and st["splitter"] and st["splitter"][0][0] and max(st["splitter"][0][1]) > 100, "card broken after reload")
    check("Model" in docks() and "NyroUIPropertyView" in docks(), "panels missing after reload: %s" % docks())
    check(tree_items()==[1], "tree lost the document after reload: %s" % tree_items())
    for d in list(App.listDocuments()): App.closeDocument(d)
    app.quit()
steps=[s0,s1,s1b,s1c,s2,s3,s4,s5,s6,s7]
def run(i=0):
    if i<len(steps):
        try: steps[i]()
        except Exception:
            import traceback; log("ERR step %d %s" % (i, traceback.format_exc()))
        QtCore.QTimer.singleShot(2500, lambda: run(i+1))
QtCore.QTimer.singleShot(3000, run)
