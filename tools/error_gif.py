# SPDX-License-Identifier: MIT
"""Records the GIFs of the error hints for the docs:

- docs/images/fillet_fix.gif: a corner radius and a chamfer set too large in
  the parameter card; Nyro UI names the largest size that works, one click
  uses it.
- docs/images/error_fixes.gif: a sketch with a gap (Close gap), a typo in a
  formula (Use Thickness), a pocket into the air (Reverse direction).

Run inside FreeCAD under a virtual X server, Nyro UI switched on, overlay on:

    tools/tests/reset_profile.sh
    tools/tests/run.sh tools/tests/setup_no_notifications.py
    tools/tests/run.sh tools/tests/setup_enable_nyroui.py
    NYROUI_GIF=fillet tools/tests/run.sh tools/error_gif.py 1600x900
    NYROUI_GIF=fixes tools/tests/run.sh tools/error_gif.py 1600x900

Environment: NYROUI_GIF = fillet | fixes, NYROUI_GIF_OUT = output folder,
NYROUI_SHOT_THEME = dark | light.
"""

import importlib.util
import os

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtGui, QtWidgets
from PySide6.QtTest import QTest

_spec = importlib.util.spec_from_file_location(
    "gif_tools", os.path.join(os.path.dirname(os.path.abspath(__file__)), "gif_tools.py"))
gif = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gif)

WHICH = os.environ.get("NYROUI_GIF", "fillet")
OUT = os.environ.get("NYROUI_GIF_OUT", os.path.join(os.getcwd(), "docs", "images"))
THEME = os.environ.get("NYROUI_SHOT_THEME", "dark")
mw = Gui.getMainWindow()
rec = None


def log(text):
    path = os.environ.get("NYROUI_GIF_LOG")
    if path:
        with open(path, "a") as stream:
            stream.write(text + "\n")


# --- model --------------------------------------------------------------------------------------

def build_plate(shift=170):
    """A mounting plate driven by parameters: Corner (fillet of the vertical
    edges), Countersink (chamfer of the two holes), Thickness."""
    doc = App.newDocument("Plate")
    params = doc.addObject("App::VarSet", "Parameters")
    for name, tip, value in (("Thickness", "Plate thickness", 14), ("Corner", "Corner radius", 8),
                             ("Countersink", "Chamfer of the holes", 1.5)):
        params.addProperty("App::PropertyLength", name, "Base", tip)
        setattr(params, name, value)
    body = doc.addObject("PartDesign::Body", "Body")
    Gui.activeDocument().activeView().setActiveObject("pdbody", body)
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width = 80, 50
    box.setExpression("Height", "Parameters.Thickness")
    doc.recompute()
    vertical = ["Edge%d" % (n + 1) for n, e in enumerate(box.Shape.Edges)
                if abs(e.Vertexes[0].Point.z - e.Vertexes[1].Point.z) > 1]
    fillet = body.newObject("PartDesign::Fillet", "Fillet")
    fillet.Base = (box, vertical)
    fillet.setExpression("Radius", "Parameters.Corner")
    doc.recompute()
    face = max(range(len(fillet.Shape.Faces)), key=lambda i: fillet.Shape.Faces[i].CenterOfMass.z)
    sketch = body.newObject("Sketcher::SketchObject", "Holes")
    sketch.AttachmentSupport = [(fillet, "Face%d" % (face + 1))]
    sketch.MapMode = "FlatFace"
    for x in (15, 65):
        sketch.addGeometry(Part.Circle(App.Vector(x, 25, 0), App.Vector(0, 0, 1), 5))
    pocket = body.newObject("PartDesign::Pocket", "Pocket")
    pocket.Profile = sketch
    pocket.Type = "ThroughAll"
    doc.recompute()
    sketch.Visibility = False
    rims = ["Edge%d" % (n + 1) for n, e in enumerate(pocket.Shape.Edges)
            if hasattr(e.Curve, "Radius") and abs(e.Curve.Radius - 5) < 1e-6 and abs(e.Curve.Center.z - 14) < 1e-6]
    chamfer = body.newObject("PartDesign::Chamfer", "Countersink")
    chamfer.Base = (pocket, rims)
    chamfer.setExpression("Size", "Parameters.Countersink")
    doc.recompute()
    log("rims %s, chamfer %s" % (rims, chamfer.State))
    view = Gui.activeDocument().activeView()
    view.viewIsometric()
    view.fitAll()
    frame_model(view, shift=shift, zoom=1.45 if shift else 1.8)
    return doc


def frame_model(view, shift, zoom):
    """Zooms out and moves the model `shift` px to the right of the view's
    center, so both recorded areas (pill and card) show all of it."""
    from pivy import coin
    cam = view.getCameraNode()
    if not hasattr(cam, "height"):
        return
    cam.height.setValue(cam.height.getValue() * zoom)
    pixels = view.getSize()[1]
    world = shift * cam.height.getValue() / pixels
    right = cam.orientation.getValue().multVec(coin.SbVec3f(1, 0, 0))
    cam.position.setValue(cam.position.getValue() - right * world)


# --- helpers ------------------------------------------------------------------------------------

def setup():
    from freecad.NyroUI import mode
    from freecad.NyroUI.core import settings
    settings.set_shortcut_help_shown(True)
    if mode.instance().is_active:
        mode.instance().deactivate()
    App.ParamGet("User parameter:BaseApp/Preferences/Mod/NyroUI").SetString("Theme", THEME)
    mode.instance().activate()
    mw.setGeometry(QtGui.QGuiApplication.primaryScreen().geometry())
    for window in mw.findChildren(QtWidgets.QMdiSubWindow):
        if window.windowTitle().startswith("Start"):
            window.close()
    yield 1500
    for widget in QtWidgets.QApplication.topLevelWidgets():  # the shortcut overview of the first start
        if isinstance(widget, QtWidgets.QDialog) and widget.isVisible():
            widget.close()
    yield 300


CAMERA_WIDTH = 980  # recorded area; the GIF is 960 wide, 16:9


PILL_WIDTH = 760  # closer for the pill, so its text is readable in the GIF


def camera(left, width=CAMERA_WIDTH):
    """The recorded area from `left` (window x), below the ribbon."""
    ribbon = mw.findChild(QtWidgets.QWidget, "NyroUIRibbon")
    top = ribbon.mapToGlobal(QtCore.QPoint(0, ribbon.height())).y() if ribbon is not None else 120
    origin = mw.mapToGlobal(QtCore.QPoint(left, 0))
    return QtCore.QRect(origin.x(), top, width, width * 9 // 16)


def card_camera():
    """The card at the right edge and the model left of it."""
    return camera(mw.width() - CAMERA_WIDTH)


def pill_camera():
    """Centered on the error pill (the middle of the 3D view), right of the
    model tree (on a 1600 px screen the tree stays out of the picture)."""
    from freecad.NyroUI.core import mainwindow
    trees = mainwindow.model_trees()
    tree_right = mw.mapFromGlobal(trees[0].mapToGlobal(QtCore.QPoint(trees[0].width(), 0))).x() if trees else 0
    pill = next((w for w in mw.findChildren(QtWidgets.QFrame, "NyroUIHud") if w.isVisible() and w.y() < 200), None)
    if pill is not None:  # zoomed in on the pill, as close as its width allows
        width = max(PILL_WIDTH, min(pill.width() + 40, CAMERA_WIDTH))
        center = mw.mapFromGlobal(pill.mapToGlobal(pill.rect().center())).x()
        return camera(max(tree_right + 12, min(mw.width() - width, center - width // 2)), width)
    return camera(min(mw.width() - CAMERA_WIDTH, max(tree_right + 12, mw.width() // 2 - CAMERA_WIDTH // 2)))


def card_tree():
    return mw.findChild(QtWidgets.QTreeWidget, "NyroUIParameterTree")


def open_parameters():
    button = mw.findChild(QtWidgets.QToolButton, "NyroUIPanelCardParams")
    yield from gif.click(rec, button, button.rect().center())
    yield 900


def set_parameter(name, text):
    """Clicks the value in the card, types the text and presses Enter, as a user does."""
    tree = card_tree()
    heading = tree.topLevelItem(0)
    item = next(heading.child(i) for i in range(heading.childCount()) if heading.child(i).text(0) == name)
    rect = tree.visualItemRect(item)
    point = QtCore.QPoint(tree.header().sectionPosition(1) + 30, rect.center().y())
    yield from gif.click(rec, tree.viewport(), point)
    yield 500
    editors = [e for e in tree.findChildren(QtWidgets.QLineEdit) if e.isVisible()]
    if not editors:
        log("no editor for %s" % name)
        return
    editor = editors[-1]
    editor.selectAll()
    for char in text:
        QTest.keyClick(editor, char)
        yield 110
    yield 300
    QTest.keyClick(editor, QtCore.Qt.Key.Key_Return)
    yield 300


def pill_button(prefix):
    pill = next((w for w in mw.findChildren(QtWidgets.QFrame, "NyroUIHud") if w.isVisible() and w.y() < 200), None)
    if pill is None:
        return None
    return next((b for b in pill.findChildren(QtWidgets.QToolButton)
                 if b.isVisible() and b.text().startswith(prefix)), None)


def wait_for(prefix, ms=4000):
    """Waits until the pill offers a button starting with `prefix`."""
    waited = 0
    while pill_button(prefix) is None and waited < ms:
        yield 100
        waited += 100
    log("button %r: %s" % (prefix, pill_button(prefix) is not None))


def press(prefix):
    button = pill_button(prefix)
    if button is None:
        log("missing button %r" % prefix)
        return
    yield from gif.click(rec, button, button.rect().center())


# --- the GIFs -----------------------------------------------------------------------------------

def too_large(name, value, caption_set, caption_found, caption_fixed):
    """One scene: a size set too large in the card, the pill, Use."""
    rec.caption = caption_set
    yield from set_parameter(name, value)
    failed = next((o for o in App.ActiveDocument.Objects if "Invalid" in o.State and o.TypeId in (
        "PartDesign::Fillet", "PartDesign::Chamfer")), None)
    status = failed.getStatusString() if failed is not None else ""
    log("FreeCAD status: %r" % status)
    rec.caption = "FreeCAD only says: “%s”" % status if status and len(status) < 50 else "FreeCAD: failed"
    yield from wait_for("Use")
    yield 1600
    yield from gif.pan(rec, pill_camera())
    yield 600
    rec.caption = caption_found
    button = pill_button("Use")
    if button is not None:
        yield from gif.glide(button.mapToGlobal(button.rect().center()), 900)
    yield 1600
    yield from press("Use")
    rec.caption = caption_fixed
    yield 2400
    yield from gif.pan(rec, card_camera())


def fillet_gif():
    global rec
    yield from setup()
    build_plate()
    QtGui.QCursor.setPos(mw.mapToGlobal(QtCore.QPoint(mw.width() // 2, mw.height() // 2)))
    rec = gif.Recorder(width=960, crop=card_camera())
    yield from open_parameters()
    yield 1000
    rec.start()
    rec.caption = "A plate driven by parameters"
    yield 2200
    yield from too_large("Corner", "30", "Corner radius: 30 mm",
                         "Nyro UI finds the largest radius that works", "One click: fixed")
    yield from too_large("Countersink", "12", "Chamfer of the holes (countersink): 12 mm",
                         "The same for chamfers", "Fixed in the parameter, your formulas intact")
    rec.caption = "Nyro UI for FreeCAD"
    yield 1800
    rec.stop()
    rec.write_gif(os.path.join(OUT, "fillet_fix.gif"))


def slot_sketch(doc, support, corners):
    body = doc.Body
    sketch = body.newObject("Sketcher::SketchObject", "SlotSketch")
    sketch.AttachmentSupport = support
    sketch.MapMode = "FlatFace"
    for a, b in zip(corners, corners[1:]):
        sketch.addGeometry(Part.LineSegment(App.Vector(*a, 0), App.Vector(*b, 0)))
    return sketch


def remove_slot(doc):
    for name in ("Slot", "SlotSketch"):
        doc.removeObject(name)
    doc.Body.Tip = doc.Countersink
    doc.recompute()
    doc.Countersink.Visibility = True


def fix(prefix, caption_found, caption_fixed):
    """The pill offers a fix: the pointer moves there, a click, fixed."""
    yield from wait_for(prefix)
    yield 1400
    rec.caption = caption_found
    button = pill_button(prefix)
    if button is not None:
        yield from gif.glide(button.mapToGlobal(button.rect().center()), 900)
    yield 1400
    yield from press(prefix)
    rec.caption = caption_fixed
    yield 2200


def fixes_gif():
    global rec
    yield from setup()
    doc = build_plate(shift=0)
    QtGui.QCursor.setPos(mw.mapToGlobal(QtCore.QPoint(mw.width() // 2 - 300, 300)))  # off the model
    rec = gif.Recorder(width=960, crop=pill_camera())
    yield 1000
    rec.start()

    # A slot whose outline stops 2.5 mm short.
    rec.caption = "A slot, its outline 2.5 mm short of closed"
    yield 1200
    sketch = slot_sketch(doc, doc.Holes.AttachmentSupport, [(30, 15), (50, 15), (50, 35), (30, 35), (30, 17.5)])
    pocket = doc.Body.newObject("PartDesign::Pocket", "Slot")
    pocket.Profile = sketch
    pocket.Length = 4
    doc.recompute()
    doc.Countersink.Visibility = True
    sketch.Visibility = True
    yield from fix("Close", "Nyro UI marks the open ends and closes the gap",
                   "Gap closed: the outline is a face again")
    sketch.Visibility = False
    remove_slot(doc)
    yield 800

    # A typo in a formula.
    rec.caption = "A typo in a formula: “Thicknes”"
    yield 1200
    doc.Box.setExpression("Height", "Parameters.Thicknes")
    doc.recompute()
    yield from fix("Use ", "Nyro UI knows the name you meant", "Formula corrected")

    # A pocket that cuts into the air.
    rec.caption = "A pocket that cuts into the air"
    yield 1200
    rec.stop()  # not recorded: the plate disappears for a moment while the pocket is made
    plane = next(o for o in doc.Body.Origin.OriginFeatures if o.Role == "XY_Plane")
    sketch = slot_sketch(doc, [(plane, "")], [(30, 15), (50, 15), (50, 35), (30, 35), (30, 15)])
    pocket = doc.Body.newObject("PartDesign::Pocket", "Slot")
    pocket.Profile = sketch
    pocket.Length = 30
    doc.recompute()
    sketch.Visibility = False
    yield 800
    rec.start()
    yield from fix("Reverse", "FreeCAD says nothing, Nyro UI notices", "Reversed: it cuts")
    rec.caption = "Nyro UI for FreeCAD"
    yield 1800
    rec.stop()
    rec.write_gif(os.path.join(OUT, "error_fixes.gif"))


QtCore.QTimer.singleShot(4000, lambda: gif.run({"fillet": fillet_gif, "fixes": fixes_gif}[WHICH]()))
