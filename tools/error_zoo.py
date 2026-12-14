# SPDX-License-Identifier: MIT
"""Error zoo: documents full of recompute errors, to try the error hints by hand.

Run inside FreeCAD (Macro > Macros… > pick this file, or `freecad tools/error_zoo.py`).
It opens one unsaved document per area, each with several independent causes;
the pill at the top of the 3D view steps through them (‹ ›):

- Zoo_PartDesign: fillet too large, sketch with a gap, formula typo, lost
  edge, redundant and conflicting constraints, revolution axis through the
  sketch, hole without centers, "up to face" without a face, pad of length
  zero, loft with an open section, a pocket into the air (changes nothing),
  a fillet broken by an undoable change ("after …"), a second solid in a
  body that does not allow several, a fillet too large through its
  parameter (Parameters.Corner), a taper angle too steep, a sketch attached
  to an edge, a loft whose sections do not match, a draft angle too large, a
  mirror without plane, a boolean without bodies, a pocket into the air
  with a pad after it, a pattern whose copies miss the part and a thickness
  without faces (these three change nothing), a revolution of zero angle,
  a revolution about an axis across the sketch, a pad whose direction lies
  in the sketch plane, a fillet of radius zero, a counterbore deeper than
  its hole.
- Zoo_Part: box of length zero, cut without tool, offset too large, loft of a
  circle and a line, loft with one section, sweep without path, revolution
  through the axis, fillet too large, fillet without edges, sketch attached to
  a face that does not exist, an open sketch extruded as a solid, a fusion of
  one shape, a cut whose tool misses the base (changes nothing).
- Zoo_Spreadsheet: a formula with a misspelt alias, cells with errors (a
  misspelt alias first, then a division by zero).
- Zoo_Draft: an array whose base was deleted.
- Zoo_Assembly: a joint on a face that does not exist.
- Zoo_Links: a link into a file that was moved (saved in a temporary folder;
  "Find file…" wants Lib_moved.FCStd from there).

Close the documents without saving.
"""

import os
import shutil
import tempfile

import FreeCAD as App
import Part
import Sketcher

try:
    import FreeCADGui as Gui
    from PySide import QtCore
except ImportError:  # FreeCADCmd: no GUI, no delayed step
    Gui = QtCore = None

V = App.Vector
SPACING = 60  # mm between the cases of one document


def _line(sketch, a, b):
    sketch.addGeometry(Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)))


def _rectangle(sketch, x, y, w, h, gap=0.0):
    _line(sketch, (x, y), (x + w, y))
    _line(sketch, (x + w, y), (x + w, y + h))
    _line(sketch, (x + w, y + h), (x, y + h))
    _line(sketch, (x, y + h), (x, y + gap))


def _circle(sketch, x, y, r):
    sketch.addGeometry(Part.Circle(V(x, y, 0), V(0, 0, 1), r))


def _body(doc, name, index):
    body = doc.addObject("PartDesign::Body", name)
    body.Placement.Base = V(index * SPACING, 0, 0)
    return body


def _sketch(body, name, z=0.0):
    xy = next(f for f in body.Origin.OriginFeatures if f.Role == "XY_Plane")
    sketch = body.newObject("Sketcher::SketchObject", name)
    sketch.AttachmentSupport = (xy, [""])
    sketch.MapMode = "FlatFace"
    sketch.AttachmentOffset.Base = V(0, 0, z)
    sketch.Visibility = False
    return sketch


def _pad(body, name, sketch, length=10):
    pad = body.newObject("PartDesign::Pad", name)
    pad.Profile = sketch
    pad.Length = length
    return pad


def _box_pad(body, prefix):
    sketch = _sketch(body, prefix + "Sketch")
    _rectangle(sketch, 0, 0, 40, 20)
    return sketch, _pad(body, prefix + "Pad", sketch)


def part_design():
    doc = App.newDocument("Zoo_PartDesign")
    params = doc.addObject("App::VarSet", "Parameters")
    params.addProperty("App::PropertyLength", "Thickness", "Base")
    params.Thickness = 12

    _sketch_, pad = _box_pad(_body(doc, "FilletTooLarge", 0), "A")
    fillet = doc.FilletTooLarge.newObject("PartDesign::Fillet", "Fillet")
    fillet.Base = (pad, ["Edge1", "Edge3"])
    fillet.Radius = 30

    body = _body(doc, "OpenSketch", 1)
    sketch = _sketch(body, "GapSketch")
    _rectangle(sketch, 0, 0, 40, 20, gap=0.5)
    _pad(body, "GapPad", sketch)

    _sketch_, pad = _box_pad(_body(doc, "FormulaTypo", 2), "C")
    pad.setExpression("Length", "Parameters.Thicknes")

    _sketch_, pad = _box_pad(_body(doc, "LostEdge", 3), "D")
    lost = doc.LostEdge.newObject("PartDesign::Chamfer", "Chamfer")
    lost.Base = (pad, ["Edge99"])
    lost.Size = 1

    body = _body(doc, "Redundant", 4)
    sketch, _pad_ = _box_pad(body, "E")
    sketch.addConstraint(Sketcher.Constraint("Horizontal", 0))
    sketch.addConstraint(Sketcher.Constraint("Horizontal", 0))

    body = _body(doc, "Conflicting", 5)
    sketch, _pad_ = _box_pad(body, "F")
    sketch.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 40))
    sketch.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 30))

    body = _body(doc, "AxisThroughSketch", 6)
    sketch = _sketch(body, "GSketch")
    _circle(sketch, 0, 0, 5)
    revolution = body.newObject("PartDesign::Revolution", "Revolution")
    revolution.Profile = sketch
    revolution.ReferenceAxis = (sketch, ["V_Axis"])

    body = _body(doc, "HoleWithoutCenters", 7)
    _box_pad(body, "H")
    sketch = _sketch(body, "HoleSketch", z=10)
    _line(sketch, (5, 5), (15, 5))
    hole = body.newObject("PartDesign::Hole", "Hole")
    hole.Profile = sketch

    body = _body(doc, "UpToNoFace", 8)
    sketch = _sketch(body, "ISketch")
    _circle(sketch, 10, 10, 5)
    _pad(body, "UpToFacePad", sketch).Type = "UpToFace"

    body = _body(doc, "ZeroLength", 9)
    sketch = _sketch(body, "JSketch")
    _circle(sketch, 10, 10, 5)
    _pad(body, "ZeroPad", sketch, length=0)

    body = _body(doc, "OpenLoftSection", 10)
    bottom = _sketch(body, "LoftBottom")
    _circle(bottom, 10, 10, 5)
    top = _sketch(body, "LoftTop", z=10)
    _line(top, (5, 10), (15, 10))
    loft = body.newObject("PartDesign::AdditiveLoft", "Loft")
    loft.Profile = bottom
    loft.Sections = [top]

    body = _body(doc, "PocketIntoAir", 11)
    _box_pad(body, "L")
    sketch = _sketch(body, "AirSketch", z=10)
    _circle(sketch, 20, 10, 4)
    pocket = body.newObject("PartDesign::Pocket", "AirPocket")
    pocket.Profile = sketch
    pocket.Length = 3
    pocket.Reversed = True

    _sketch_, pad = _box_pad(_body(doc, "BrokenByChange", 12), "M")
    changed = doc.BrokenByChange.newObject("PartDesign::Fillet", "ChangedFillet")
    changed.Base = (pad, ["Edge1"])
    changed.Radius = 2

    body = _body(doc, "SeveralSolids", 13)
    body.AllowCompound = False  # as in files from before FreeCAD 1.0
    _box_pad(body, "N")
    sketch = _sketch(body, "ApartSketch")
    _circle(sketch, 20, 40, 5)
    _pad(body, "ApartPad", sketch)

    params.addProperty("App::PropertyLength", "Corner", "Base")
    params.Corner = 30
    _sketch_, pad = _box_pad(_body(doc, "FilletByParameter", 14), "P")
    driven = doc.FilletByParameter.newObject("PartDesign::Fillet", "ParamFillet")
    driven.Base = (pad, ["Edge1", "Edge3"])
    driven.setExpression("Radius", "Parameters.Corner")

    body = _body(doc, "TaperTooSteep", 15)
    sketch = _sketch(body, "TaperSketch")
    _rectangle(sketch, 0, 0, 10, 10)
    tapered = _pad(body, "TaperPad", sketch, length=50)
    tapered.TaperAngle = -40

    _sketch_, pad = _box_pad(_body(doc, "SketchOnEdge", 16), "Q")
    on_edge = doc.SketchOnEdge.newObject("Sketcher::SketchObject", "EdgeSketch")
    on_edge.AttachmentSupport = [(pad, "Edge1")]
    on_edge.MapMode = "FlatFace"

    body = _body(doc, "LoftMismatch", 17)
    bottom = _sketch(body, "MismatchBottom")
    _rectangle(bottom, 0, 0, 10, 10)
    top = _sketch(body, "MismatchTop", z=10)
    _rectangle(top, 0, 0, 10, 10)
    _rectangle(top, 20, 0, 5, 5)
    mismatch = body.newObject("PartDesign::AdditiveLoft", "MismatchLoft")
    mismatch.Profile = bottom
    mismatch.Sections = [top]

    _sketch_, pad = _box_pad(_body(doc, "DraftTooSteep", 18), "R")
    draft_ = doc.DraftTooSteep.newObject("PartDesign::Draft", "SteepDraft")
    draft_.Base = (pad, ["Face1", "Face2", "Face3", "Face4"])
    draft_.NeutralPlane = (pad, ["Face5"])
    draft_.Angle = 80

    _sketch_, pad = _box_pad(_body(doc, "MirrorWithoutPlane", 19), "S")
    doc.MirrorWithoutPlane.newObject("PartDesign::Mirrored", "PlanelessMirror").Originals = [pad]

    body = _body(doc, "EmptyBoolean", 20)
    _box_pad(body, "T")
    body.newObject("PartDesign::Boolean", "BooleanWithoutBodies")

    body = _body(doc, "EarlierAirPocket", 21)
    _box_pad(body, "U")
    sketch = _sketch(body, "EarlierAirSketch", z=10)
    _circle(sketch, 10, 10, 3)
    earlier = body.newObject("PartDesign::Pocket", "AirPocketBeforePad")
    earlier.Profile = sketch
    earlier.Length = 3
    earlier.Reversed = True
    later = _sketch(body, "LaterSketch", z=10)
    _circle(later, 30, 10, 3)
    _pad(body, "LaterPad", later, length=3)

    body = _body(doc, "PatternBeside", 22)
    _box_pad(body, "W")
    sketch = _sketch(body, "BesideSketch", z=10)
    _circle(sketch, 5, 10, 3)
    hole = body.newObject("PartDesign::Pocket", "PatternedPocket")
    hole.Profile = sketch
    hole.Length = 5
    pattern = body.newObject("PartDesign::LinearPattern", "PatternBesidePart")
    pattern.Originals = [hole]
    pattern.Direction = (sketch, ["H_Axis"])
    pattern.Length = 200
    pattern.Occurrences = 3

    _sketch_, pad = _box_pad(_body(doc, "ThicknessWithoutFaces", 23), "X")
    doc.ThicknessWithoutFaces.newObject("PartDesign::Thickness", "FacelessThickness").Base = (pad, [])

    body = _body(doc, "ZeroAngle", 24)
    sketch = _sketch(body, "ZeroAngleSketch")
    _rectangle(sketch, 5, 0, 10, 10)
    zero_angle = body.newObject("PartDesign::Revolution", "ZeroRevolution")
    zero_angle.Profile = sketch
    zero_angle.ReferenceAxis = (sketch, ["V_Axis"])
    zero_angle.Angle = 0

    body = _body(doc, "AxisAcross", 25)
    sketch = _sketch(body, "AxisAcrossSketch")
    _rectangle(sketch, 5, 0, 10, 10)
    across = body.newObject("PartDesign::Revolution", "AxisAcrossRevolution")
    across.Profile = sketch
    across.ReferenceAxis = (next(f for f in body.Origin.OriginFeatures if f.Role == "Z_Axis"), [""])

    body = _body(doc, "DirectionInPlane", 26)
    sketch = _sketch(body, "InPlaneSketch")
    _rectangle(sketch, 0, 0, 10, 10)
    in_plane = _pad(body, "InPlanePad", sketch)
    in_plane.UseCustomVector = True
    in_plane.Direction = V(1, 0, 0)

    _sketch_, pad = _box_pad(_body(doc, "FilletOfZero", 27), "Z")
    zero_fillet = doc.FilletOfZero.newObject("PartDesign::Fillet", "ZeroFillet")
    zero_fillet.Base = (pad, ["Edge1"])
    zero_fillet.Radius = 0

    body = _body(doc, "DeepCounterbore", 28)
    _box_pad(body, "AB")
    sketch = _sketch(body, "CounterboreSketch", z=10)
    _circle(sketch, 20, 10, 3)
    doc.recompute()  # the hole reads its base while its sizes are set
    deep = body.newObject("PartDesign::Hole", "DeepHole")
    deep.Profile = sketch
    deep.Depth = 5
    deep.HoleCutType = "Counterbore"
    deep.HoleCutDiameter = 10
    deep.HoleCutDepth = 8

    doc.recompute()
    return doc


def break_by_change(doc):
    """A separate undo step after the first scan, so the pill says "after …"."""
    doc.openTransaction("Change Radius")
    doc.ChangedFillet.Radius = 40
    doc.commitTransaction()
    doc.recompute()


def part():
    doc = App.newDocument("Zoo_Part")
    at = lambda obj, i: setattr(obj, "Placement", App.Placement(V(i * SPACING, 0, 0), App.Rotation()))  # noqa: E731

    box = doc.addObject("Part::Box", "ZeroBox")
    box.Length = 0

    base = doc.addObject("Part::Box", "CutBase")
    at(base, 1)
    cut = doc.addObject("Part::Cut", "CutWithoutTool")
    cut.Base = base

    source = doc.addObject("Part::Box", "OffsetSource")
    at(source, 2)
    source.Visibility = False
    offset = doc.addObject("Part::Offset", "OffsetTooLarge")
    offset.Source = source
    offset.Value = -20

    circle = doc.addObject("Part::Circle", "LoftCircle")
    circle.Radius = 5
    at(circle, 3)
    line = doc.addObject("Part::Line", "LoftLine")
    line.Placement = App.Placement(V(3 * SPACING, 0, 10), App.Rotation())
    loft = doc.addObject("Part::Loft", "LoftCircleToLine")
    loft.Sections = [circle, line]
    loft.Solid = True

    single = doc.addObject("Part::Circle", "SingleSection")
    at(single, 4)
    one = doc.addObject("Part::Loft", "LoftOneSection")
    one.Sections = [single]

    profile = doc.addObject("Part::Circle", "SweepProfile")
    at(profile, 5)
    sweep = doc.addObject("Part::Sweep", "SweepWithoutPath")
    sweep.Sections = [profile]

    disc = doc.addObject("Part::Circle", "RevolveProfile")
    disc.Radius = 5
    revolve = doc.addObject("Part::Revolution", "RevolveThroughAxis")
    revolve.Source = disc
    revolve.Axis = V(0, 1, 0)
    revolve.Base = V(6 * SPACING, 0, 0)
    disc.Placement = App.Placement(V(6 * SPACING, 0, 0), App.Rotation())
    revolve.Solid = True

    rounded = doc.addObject("Part::Box", "FilletBase")
    at(rounded, 7)
    rounded.Visibility = False
    fillet = doc.addObject("Part::Fillet", "FilletTooLarge")
    fillet.Base = rounded
    fillet.Edges = [(1, 30.0, 30.0), (3, 30.0, 30.0)]

    plain = doc.addObject("Part::Box", "PlainBox")
    at(plain, 8)
    plain.Visibility = False
    empty = doc.addObject("Part::Fillet", "FilletWithoutEdges")
    empty.Base = plain

    support = doc.addObject("Part::Box", "Support")
    at(support, 9)
    doc.recompute()
    sketch = doc.addObject("Sketcher::SketchObject", "SketchOnLostFace")
    sketch.AttachmentSupport = (support, ["Face99"])
    sketch.MapMode = "FlatFace"

    corner = doc.addObject("Sketcher::SketchObject", "OpenCorner")
    corner.Placement = App.Placement(V(10 * SPACING, 0, 0), App.Rotation())
    corner.addGeometry(Part.LineSegment(V(0, 0, 0), V(10, 0, 0)))
    corner.addGeometry(Part.LineSegment(V(10, 0, 0), V(10, 10, 0)))
    corner.Visibility = False
    extrusion = doc.addObject("Part::Extrusion", "ExtrudeOpenAsSolid")
    extrusion.Base = corner
    extrusion.Solid = True
    extrusion.LengthFwd = 0

    single = doc.addObject("Part::Box", "OnlyShape")
    at(single, 11)
    single.Visibility = False
    doc.addObject("Part::MultiFuse", "FuseOfOne").Shapes = [single]

    block = doc.addObject("Part::Box", "CutBase")
    at(block, 12)
    block.Visibility = False
    beside = doc.addObject("Part::Cylinder", "CutToolBeside")
    beside.Placement = App.Placement(V(12 * SPACING + 30, 0, 0), App.Rotation())
    beside.Visibility = False
    cut = doc.addObject("Part::Cut", "CutBesideBase")
    cut.Base = block
    cut.Tool = beside
    doc.recompute()
    return doc


def spreadsheet():
    doc = App.newDocument("Zoo_Spreadsheet")
    values = doc.addObject("Spreadsheet::Sheet", "Values")
    values.set("A1", "Width")
    values.set("B1", "40")
    values.setAlias("B1", "width")
    box = doc.addObject("Part::Box", "Box")
    doc.recompute()
    box.setExpression("Length", "Values.widht")
    broken = doc.addObject("Spreadsheet::Sheet", "Broken")
    broken.set("A1", "Double width")
    broken.set("B1", "=Values.widht * 2")
    broken.set("A2", "Ratio")
    broken.set("B2", "=1/0")
    doc.recompute()
    return doc


def draft():
    import Draft

    doc = App.newDocument("Zoo_Draft")
    base = doc.addObject("Part::Box", "ArrayBase")
    Draft.make_ortho_array(base, n_x=3, n_y=1, n_z=1)
    doc.recompute()
    doc.removeObject(base.Name)
    doc.recompute()
    return doc


def assembly():
    Gui.activateWorkbench("AssemblyWorkbench")  # its Python modules need the workbench loaded
    import JointObject

    doc = App.newDocument("Zoo_Assembly")
    asm = doc.addObject("Assembly::AssemblyObject", "Assembly")
    joints = asm.newObject("Assembly::JointGroup", "Joints")
    first = doc.addObject("Part::Box", "First")
    second = doc.addObject("Part::Box", "Second")
    second.Placement.Base = V(30, 0, 0)
    asm.addObject(first)
    asm.addObject(second)
    doc.recompute()
    ground = joints.newObject("App::FeaturePython", "GroundedFirst")
    JointObject.GroundedJoint(ground, first)
    joint = joints.newObject("App::FeaturePython", "JointOnLostFace")
    JointObject.Joint(joint, 0)
    joint.Reference1 = [asm, ["First.Face2", "First.Vertex6"]]
    joint.Reference2 = [asm, ["Second.Face99", "Second.Vertex99"]]
    doc.recompute()
    return doc


def links():
    folder = tempfile.mkdtemp(prefix="nyroui-zoo-")
    lib = App.newDocument("Lib")
    box = lib.addObject("Part::Box", "Box")
    lib.recompute()
    lib.saveAs(os.path.join(folder, "Lib.FCStd"))
    main = App.newDocument("Zoo_Links")
    main.saveAs(os.path.join(folder, "Zoo_Links.FCStd"))
    link = main.addObject("App::Link", "LinkToLib")
    link.LinkedObject = box
    main.recompute()
    main.save()
    App.closeDocument(main.Name)
    App.closeDocument(lib.Name)
    shutil.move(os.path.join(folder, "Lib.FCStd"), os.path.join(folder, "Lib_moved.FCStd"))
    main = App.openDocument(os.path.join(folder, "Zoo_Links.FCStd"))
    main.recompute()
    App.Console.PrintMessage("Error zoo: Lib_moved.FCStd is in %s\n" % folder)
    return main


def main():
    if Gui is None:
        links(), draft(), spreadsheet(), part(), part_design()
        return
    docs = [links(), assembly(), draft(), spreadsheet(), part(), part_design()]
    Gui.activateWorkbench("PartDesignWorkbench")
    for doc in docs:
        Gui.getDocument(doc.Name).ActiveView.viewIsometric()
        Gui.getDocument(doc.Name).ActiveView.fitAll()
    pd = docs[-1]
    QtCore.QTimer.singleShot(500, lambda: break_by_change(pd))


main()
