# SPDX-License-Identifier: MIT
"""Creates the screenshots of the README (docs/images).

Run inside FreeCAD under a virtual X server, once per theme:

    xvfb-run -a -s "-screen 0 1600x1000x24" "$FREECAD" tools/screenshots.py

Environment: NYROUI_SHOT_THEME = dark | light, NYROUI_SHOT_OUT = output folder.
Uses the active FreeCAD profile; use a separate test profile (FREECAD_USER_HOME).
"""

import os

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtGui, QtWidgets

THEME = os.environ.get("NYROUI_SHOT_THEME", "dark")
OUT = os.environ.get("NYROUI_SHOT_OUT", os.path.join(os.getcwd(), "docs", "images"))
os.makedirs(OUT, exist_ok=True)
mw = Gui.getMainWindow()


def shot(name, rect=None):
    QtWidgets.QApplication.processEvents()
    image = QtGui.QGuiApplication.primaryScreen().grabWindow(0)
    (image.copy(*rect) if rect else image).save(os.path.join(OUT, "%s_%s.png" % (THEME, name)))


def view_center():
    view = mw.centralWidget()
    return view.mapToGlobal(view.rect().center())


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


def s_setup():
    from freecad.NyroUI import mode
    from freecad.NyroUI.core import settings
    settings.set_shortcut_help_shown(True)
    if mode.instance().is_active:
        mode.instance().deactivate()
    App.ParamGet("User parameter:BaseApp/Preferences/Mod/NyroUI").SetString("Theme", THEME)
    geometry = QtGui.QGuiApplication.primaryScreen().geometry()
    mw.setGeometry(0, 0, geometry.width(), geometry.height())
    mode.instance().activate()


def s_model():
    build_model()


def s_select():
    # One face only: shows the properties without coloring the whole part.
    shape = App.ActiveDocument.Pocket.Shape
    top = max(range(len(shape.Faces)), key=lambda i: shape.Faces[i].CenterOfMass.z)
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection("Bracket", "Body", "Pocket.Face%d" % (top + 1))


def s_overview():
    shot("overview")


def s_ring():
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection("Bracket", "Body", "Pocket.Face3")
    QtGui.QCursor.setPos(view_center())
    Gui.runCommand("NyroUI_RingMenu")


def s_ring_shot():
    shot("ring")
    popup = QtWidgets.QApplication.activePopupWidget()
    if popup is not None:
        popup.close()
    Gui.Selection.clearSelection()


def s_search():
    Gui.runCommand("NyroUI_Search")


def s_search_type():
    from PySide6.QtTest import QTest
    QTest.keyClicks(mw.findChild(QtWidgets.QLineEdit, "NyroUISearch"), "pattern")


def s_search_shot():
    shot("search")
    field = mw.findChild(QtWidgets.QLineEdit, "NyroUISearch")
    field.clear()
    field.clearFocus()
    Gui.activeDocument().setEdit(App.ActiveDocument.Sketch)


def s_sketch_fit():
    Gui.SendMsgToActiveView("ViewFit")


def s_sketch():
    shot("sketch")
    Gui.activeDocument().resetEdit()


def s_quit():
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    QtWidgets.QApplication.instance().quit()


STEPS = [s_setup, s_model, s_select, s_overview, s_ring, s_ring_shot, s_search, s_search_type, s_search_shot,
         s_sketch_fit, s_sketch, s_quit]


def run(index=0):
    if index < len(STEPS):
        try:
            STEPS[index]()
        except Exception:  # keep going, a missing picture is visible anyway
            import traceback
            traceback.print_exc()
        QtCore.QTimer.singleShot(3000, lambda: run(index + 1))


QtCore.QTimer.singleShot(4000, run)
