# SPDX-License-Identifier: MIT
# Search, shortcut help on first activation, disabled tabs while editing,
# group priorities at a small width, timeline detail text, preferences layout.
import os, FreeCAD as App, FreeCADGui as Gui, Part
from PySide import QtCore, QtGui, QtWidgets
from PySide6.QtTest import QTest
TAG = os.environ.get("TAG", "ux"); OUT = os.environ.get("NYROUI_TEST_OUT", "/tmp/nyroui-tests") + "/"
os.makedirs(OUT, exist_ok=True)
mw = Gui.getMainWindow()
def log(m): open(OUT + TAG + "_log.txt", "a").write(m + "\n")
def shot(n, rect=None):
    QtWidgets.QApplication.processEvents()
    img = QtGui.QGuiApplication.primaryScreen().grabWindow(0)
    (img.copy(*rect) if rect else img).save(OUT + TAG + "_" + n + ".png")
def s0():
    from freecad.NyroUI import mode
    from freecad.NyroUI.core import settings
    settings.set_shortcut_help_shown(False)
    if mode.instance().is_active: mode.instance().deactivate()
    g = QtGui.QGuiApplication.primaryScreen().geometry(); mw.setGeometry(0, 0, g.width(), g.height())
    mode.instance().activate()
def s1():
    panel = mw.findChild(QtWidgets.QFrame, "NyroUIShortcutHelp")
    log("help panel shown: %s" % (panel is not None and panel.isVisible()))
    shot("help")
    doc = App.newDocument("T"); body = doc.addObject("PartDesign::Body", "Body")
    Gui.activeDocument().activeView().setActiveObject("pdbody", body)
    sk = body.newObject("Sketcher::SketchObject", "Sketch")
    for a, b in [((0,0),(20,0)),((20,0),(20,10)),((20,10),(0,10)),((0,10),(0,0))]:
        sk.addGeometry(Part.LineSegment(App.Vector(*a,0), App.Vector(*b,0)))
    pad = body.newObject("PartDesign::Pad", "Pad"); pad.Profile = sk; pad.Length = 5; doc.recompute()
    Gui.SendMsgToActiveView("ViewFit")
    Gui.runCommand("NyroUI_Search"); QtWidgets.QApplication.processEvents()
def s2():
    field = mw.findChild(QtWidgets.QLineEdit, "NyroUISearch")
    log("search focused: %s" % field.hasFocus())
    QTest.keyClicks(field, os.environ.get("QUERY", "fill"))
def s3():
    popup = [w for w in QtWidgets.QApplication.topLevelWidgets() if w.objectName() == "NyroUISearchResults" and w.isVisible()]
    rows = [popup[0].item(i).text() for i in range(popup[0].count())] if popup else []
    log("search results: %s" % rows[:6])
    shot("search")
    field = mw.findChild(QtWidgets.QLineEdit, "NyroUISearch")
    QTest.keyClick(field, QtCore.Qt.Key_Escape)
    Gui.Selection.addSelection("T", "Pad")
def s4():
    tl = mw.findChild(QtWidgets.QWidget, "NyroUITimeline")
    tl.grab().save(OUT + TAG + "_timeline.png")
    detail = mw.findChild(QtWidgets.QLabel, "NyroUITimelineDetail")
    log("selection: %s" % [o.Name for o in Gui.Selection.getSelection()])
    log("timeline detail: %r visible=%s geo=%s" % (detail.text(), detail.isVisible(), detail.geometry()) if detail else "no detail")
    strip = mw.findChild(QtWidgets.QWidget, "NyroUITimelineStrip")
    if strip is not None:
        c = strip.rect().center(); QTest.mouseMove(strip, QtCore.QPoint(30, c.y())); QtWidgets.QApplication.processEvents()
        log("hover detail: %r" % detail.text())
    Gui.activeDocument().setEdit(App.ActiveDocument.Sketch)
def s5():
    bar = mw.findChild(QtWidgets.QWidget, "NyroUIRibbon")
    tabs = [(b.text(), b.isEnabled()) for b in bar.findChildren(QtWidgets.QToolButton)
            if b.objectName() in ("NyroUITab", "NyroUIContextTab") and b.isVisible()]
    log("tabs while editing: %s" % tabs)
    shot("sketch_edit", (0, 0, mw.width(), 130))
    Gui.activeDocument().resetEdit()
    from freecad.NyroUI import mode
    mode.instance().active_component("ribbon").select_tab("sketch")
    QtWidgets.QApplication.processEvents()
    shot("sketch_tab", (0, 0, mw.width(), 130))
    from freecad.NyroUI.prefs.page import PAGES
    for n, page in enumerate(PAGES):
        p = page(); p.loadSettings(); p.form.resize(640, 700); p.form.grab().save(OUT + TAG + "_prefs%d.png" % n)
def s6():
    for d in list(App.listDocuments()): App.closeDocument(d)
    QtWidgets.QApplication.instance().quit()
_steps = [s0, s1, s2, s3, s4, s5, s6]
def _run(i=0):
    if i < len(_steps):
        try: _steps[i]()
        except Exception:
            import traceback; log("ERR %d %s" % (i, traceback.format_exc()))
        QtCore.QTimer.singleShot(2500, lambda: _run(i + 1))
QtCore.QTimer.singleShot(4000, _run)
