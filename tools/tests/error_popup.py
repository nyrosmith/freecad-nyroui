# SPDX-License-Identifier: MIT
# Error popup: errors FreeCAD shows in its notification popup go into the
# error pill instead. A pad of length zero applied in its task dialog shows
# the pill (plain text, no actions, task still open) and no popup; a fillet
# too large opened in its dialog says how large it can be, without button; an
# unknown error shows FreeCAD's text in the pill, a known warning its plain
# text; another warning keeps FreeCAD's popup, an error added to it while it
# is up goes into the pill; switched off, errors use FreeCAD's popup again.
# Expected log: lines without ERR. Needs a window manager-less Xvfb: the
# script activates the main window itself (FreeCAD hides popups otherwise).
import os, FreeCAD as App, FreeCADGui as Gui
import Part
from PySide import QtCore, QtWidgets
from PySide6.QtTest import QTest
TAG=os.environ.get("TAG","error_popup"); OUT=os.environ.get("NYROUI_TEST_OUT","/tmp/nyroui-tests")+"/"; os.makedirs(OUT, exist_ok=True)
mw=Gui.getMainWindow()
def log(m): open(OUT+TAG+"_log.txt","a").write(m+"\n")
def shot(n):
    QtWidgets.QApplication.processEvents(); QtWidgets.QApplication.primaryScreen().grabWindow(0).save(OUT+TAG+"_"+n+".png")
def expect(name, ok, detail=""):
    log("%s -> %s%s" % (name, detail, "" if ok else " ERR"))
def activate():
    mw.activateWindow(); QtWidgets.QApplication.setActiveWindow(mw)
def pill():
    """Texts and buttons of the visible error pill, or None."""
    for hud in mw.findChildren(QtWidgets.QFrame, "NyroUIHud"):
        if hud.isVisible():
            texts=[w.text() for w in hud.findChildren(QtWidgets.QLabel) if w.isVisible()]
            buttons=[b.text() for b in hud.findChildren(QtWidgets.QToolButton) if b.isVisible()]
            if any("⚠" in t for t in texts): return texts, buttons
    return None
def popup_visible():
    return any(w.isVisible() and w.objectName()=="NotificationBox_label" for w in QtWidgets.QApplication.topLevelWidgets())
seen=[]
class _Spy(QtCore.QObject):
    """Records every popup shown, even if hidden at once."""
    def eventFilter(self, w, e):
        if e.type()==QtCore.QEvent.Type.Show and isinstance(w, QtWidgets.QLabel) and w.objectName()=="NotificationBox_label":
            seen.append(w.text())
        return False
spy=_Spy()
def s0():
    from freecad.NyroUI import mode
    if mode.instance().is_active: mode.instance().reload()
    else: mode.instance().activate()
    mw.resize(1500, 950); activate()
    QtWidgets.QApplication.instance().installEventFilter(spy)
    doc=App.newDocument("T")
    body=doc.addObject("PartDesign::Body","Body")
    sk=body.newObject("Sketcher::SketchObject","Sketch")
    sk.AttachmentSupport=[(body.Origin.OriginFeatures[3],"")]; sk.MapMode="FlatFace"
    pts=[App.Vector(0,0,0),App.Vector(20,0,0),App.Vector(20,10,0),App.Vector(0,10,0)]
    for i in range(4): sk.addGeometry(Part.LineSegment(pts[i],pts[(i+1)%4]))
    pad=body.newObject("PartDesign::Pad","Pad"); pad.Profile=sk; pad.Length=5
    doc.recompute()
    Gui.ActiveDocument.setEdit(pad, 0)
def s1():
    activate()
    ln=next(w for w in mw.findChildren(QtWidgets.QAbstractSpinBox) if w.isVisible() and w.objectName()=="lengthEdit")
    ln.setFocus(); ln.selectAll(); QTest.keyClicks(ln, "0"); QTest.keyClick(ln, QtCore.Qt.Key_Tab)
def s1b():
    ok=next(b for b in mw.findChildren(QtWidgets.QAbstractButton) if b.isVisible() and b.text().replace("&","")=="OK")
    del seen[:]
    ok.click()
def s2():
    p=pill()
    expect("pad zero: pill", p is not None and any("zero" in t.lower() for t in p[0]), str(p))
    expect("pad zero: text only in edit", p is not None and p[1]==["×"], str(p[1]) if p else "")
    expect("pad zero: FreeCAD popup came and went", bool(seen) and not popup_visible(), "%d shown" % len(seen))
    expect("pad zero: task still open", Gui.Control.activeDialog())
    shot("pad_zero")
    Gui.Control.closeDialog(); Gui.ActiveDocument.resetEdit()
    App.ActiveDocument.Pad.Length=5; App.ActiveDocument.recompute()
def s2f():
    doc=App.ActiveDocument
    fillet=doc.Body.newObject("PartDesign::Fillet","Fillet")
    fillet.Base=(doc.Pad, ["Edge1"]); fillet.Radius=30
    doc.recompute()
    Gui.ActiveDocument.setEdit(fillet, 0)
def s2g():
    p=pill()
    expect("fillet too large in edit: largest size", p is not None and any("works up to" in t for t in p[0]), str(p))
    expect("fillet too large in edit: no buttons", p is not None and p[1]==["×"], str(p[1]) if p else "")
    Gui.Control.closeDialog(); Gui.ActiveDocument.resetEdit()
    App.ActiveDocument.removeObject("Fillet"); App.ActiveDocument.recompute()
def s3():
    activate(); del seen[:]
    App.Console.PrintUserError("", "Something odd happened\n")
def s4():
    p=pill()
    expect("unknown error raw in pill", p is not None and any("Something odd happened" in t for t in p[0]), str(p))
    expect("unknown error: popup hidden", bool(seen) and not popup_visible())
    shot("unknown")
    App.Console.PrintUserWarning("Preview", "Failure while computing removed volume preview: Resulting shape is empty.\n")
def s4k():
    p=pill()
    expect("known warning in pill", p is not None and any("Removes nothing here" in t for t in p[0]), str(p))
    expect("known warning: popup hidden", not popup_visible())
    del seen[:]
    App.Console.PrintUserWarning("", "Only a warning\n")
def s5():
    expect("warning keeps FreeCAD popup", popup_visible())
    App.Console.PrintUserError("", "Error while the warning is up\n")  # FreeCAD adds it to the visible popup
def s5b():
    p=pill()
    expect("error added to a visible popup: in pill", p is not None and any("warning is up" in t for t in p[0]), str(p))
    expect("error added to a visible popup: popup hidden", not popup_visible())
    from freecad.NyroUI import mode
    mode.instance().deactivate()
def s6():
    activate(); del seen[:]
    App.Console.PrintUserError("", "Error while switched off\n")
def s7():
    expect("off: FreeCAD popup again", popup_visible())
    QtWidgets.QApplication.instance().removeEventFilter(spy)
    for d in list(App.listDocuments()): App.closeDocument(d)
    QtWidgets.QApplication.instance().quit()
_steps=[s0,s1,s1b,s2,s2f,s2g,s3,s4,s4k,s5,s5b,s6,s7]
def _run(i=0):
    if i < len(_steps):
        try: _steps[i]()
        except Exception:
            import traceback; log("ERR %d %s" % (i, traceback.format_exc()))
        QtCore.QTimer.singleShot(2500, lambda: _run(i+1))
QtCore.QTimer.singleShot(4000, _run)
