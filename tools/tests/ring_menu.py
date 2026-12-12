# SPDX-License-Identifier: MIT
import os, FreeCAD as App, FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from PySide6.QtTest import QTest
TAG=os.environ.get("TAG","ring"); OUT=os.environ.get("NYROUI_TEST_OUT","/tmp/nyroui-tests")+"/"; os.makedirs(OUT, exist_ok=True)
mw=Gui.getMainWindow()
def log(m): open(OUT+TAG+"_log.txt","a").write(m+"\n")
def shot(n):
    QtWidgets.QApplication.processEvents(); QtGui.QGuiApplication.primaryScreen().grabWindow(0).save(OUT+TAG+"_"+n+".png")
def ring(): return QtWidgets.QApplication.activePopupWidget()
def center_view():
    v=mw.centralWidget(); return v.mapToGlobal(v.rect().center())
def s0():
    from freecad.NyroUI import mode
    if not mode.instance().is_active: mode.instance().activate()
    doc=App.newDocument("T")
    g=QtGui.QGuiApplication.primaryScreen().geometry(); mw.setGeometry(0,0,g.width(),g.height())
    body=doc.addObject("PartDesign::Body","Body"); box=body.newObject("PartDesign::AdditiveBox","Box"); doc.recompute()
    Gui.SendMsgToActiveView("ViewFit")
def s1():
    QtGui.QCursor.setPos(center_view()); mw.activateWindow()
    QTest.mouseClick(mw.centralWidget(), QtCore.Qt.LeftButton); QtWidgets.QApplication.processEvents()
    Gui.Selection.clearSelection()
    Gui.runCommand("NyroUI_RingMenu"); QtWidgets.QApplication.processEvents()
    log("general ring: %s" % (ring() and ring().objectName()))
    shot("general")
def s2():
    r=ring()
    if r:
        # click the "Views" submenu (5th item, index 4)
        p=r._ring_center(4).toPoint(); QTest.mouseMove(r, p); QTest.mouseClick(r, QtCore.Qt.LeftButton, pos=p)
        shot("submenu"); log("fan of %s: %s" % (r._entries[r._open].text if r._open >= 0 else None, [e.text for e in r._fan()]))
        QTest.keyClick(r, QtCore.Qt.Key_Escape)
        log("esc closes fan first: fan closed=%s ring open=%s" % (r._open < 0, ring() is r))
        QTest.keyClick(r, QtCore.Qt.Key_Escape)
    log("closed %s" % (ring() is None))
def s3():
    Gui.Selection.addSelection("T","Body","Box.Face6")
    log("selection kind %s" % __import__("freecad.NyroUI.core.context",fromlist=["x"]).selection_kind())
    Gui.runCommand("NyroUI_RingMenu"); shot("face")
    r=ring(); log("face entries %s" % ([(e.text, e.enabled) for e in r._entries] if r else None))
    if r: QTest.keyClick(r, QtCore.Qt.Key_Escape)
def s4():
    Gui.Selection.clearSelection(); Gui.Selection.addSelection("T","Body","Box.Edge1")
    Gui.runCommand("NyroUI_RingMenu"); shot("edge")
    r=ring()
    if r:
        # marking: move toward item 0 (Fillet) and release trigger key Space
        QTest.mouseMove(r, r._ring_center(0).toPoint())
        ev=QtGui.QKeyEvent(QtCore.QEvent.KeyRelease, QtCore.Qt.Key_Space, QtCore.Qt.ShiftModifier)
        r._trigger_key=QtCore.Qt.Key_Space
        QtWidgets.QApplication.sendEvent(r, ev)
def s5():
    log("after marking: in edit=%s dialog=%s" % (Gui.ActiveDocument.getInEdit() is not None, Gui.Control.activeDialog()))
    shot("after_fillet")
    Gui.Control.closeDialog() if Gui.Control.activeDialog() else None
    App.ActiveDocument.recompute()
def s6():
    body=App.ActiveDocument.Body; sk=body.newObject("Sketcher::SketchObject","Sketch"); App.ActiveDocument.recompute(); Gui.ActiveDocument.setEdit(sk)
def s7():
    QtGui.QCursor.setPos(center_view()); Gui.runCommand("NyroUI_RingMenu"); shot("sketch")
    r=ring(); log("sketch entries %s" % ([e.text for e in r._entries] if r else None))
    if r: QTest.keyClick(r, QtCore.Qt.Key_Escape)
    # side button test
    from freecad.NyroUI.core import settings
    from freecad.NyroUI import mode
    settings.set_ring_mouse_button("back"); mode.instance().reload()
def s8():
    w=QtWidgets.QApplication.widgetAt(center_view()) or mw
    QTest.mouseClick(w, QtCore.Qt.BackButton, pos=w.mapFromGlobal(center_view()))
    log("side button opened: %s" % (ring() is not None))
    if ring(): QTest.keyClick(ring(), QtCore.Qt.Key_Escape)
    from freecad.NyroUI.core import settings
    settings.set_ring_mouse_button("none")
    Gui.ActiveDocument.resetEdit()
    from freecad.NyroUI.prefs.page import NyroUIPrefsRingMenu
    p=NyroUIPrefsRingMenu(); p.loadSettings(); p.form.resize(620,720); p.form.grab().save(OUT+TAG+"_prefs.png")
    from freecad.NyroUI.prefs.ring_editor import RingEditor
    e=RingEditor(); e.show(); e.grab().save(OUT+TAG+"_editor.png"); e.reject()
def s9():
    for d in list(App.listDocuments()): App.closeDocument(d)
    QtWidgets.QApplication.instance().quit()
_steps=[s0,s1,s2,s3,s4,s5,s6,s7,s8,s9]
def _run(i=0):
    if i < len(_steps):
        try: _steps[i]()
        except Exception:
            import traceback; log("ERR %d %s" % (i, traceback.format_exc()))
        QtCore.QTimer.singleShot(2000, lambda: _run(i+1))
QtCore.QTimer.singleShot(4000, _run)
