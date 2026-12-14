# SPDX-License-Identifier: MIT
"""Measures of the current selection: length, diameter, area, distance,
angle, bounding box, for the live selection info.

Shapes are taken in global coordinates (`Part.getShape` from the top-level
selection object), so distances between elements of different bodies are
correct. Nothing is created in the document.
"""

import math

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from .i18n import translate

MAX_FACES = 2000  # above: no distance or volume (OCC can take seconds)
MAX_ITEMS = 3
# Origin planes and axes, datum planes, lines and points: their shape is a
# reference of (nearly) infinite size, its area or length means nothing.
DATUM_TYPES = ("App::DatumElement", "App::Origin", "Part::Datum")
MAX_SIZE = 1e9  # mm: a larger bounding box is no real part
PARALLEL = 1e-9  # |cross product| of unit vectors below: parallel


def _part():
    import Part  # loaded only when something is measured

    return Part


# Formatting ----------------------------------------------------------------------------

def _quantity(value: float, unit) -> str:
    text = App.Units.Quantity(value, unit).UserString
    return text.replace("^2", "²").replace("^3", "³")


def length(value: float) -> str:
    return _quantity(value, App.Units.Length)


def area(value: float) -> str:
    return _quantity(value, App.Units.Area)


def volume(value: float) -> str:
    return _quantity(value, App.Units.Volume)


def angle(degrees: float) -> str:
    return _quantity(degrees, App.Units.Angle)


def _decimals() -> int:
    return App.ParamGet("User parameter:BaseApp/Preferences/Units").GetInt("Decimals", 2)


def lengths(values) -> str:
    """Several lengths in one unit, e.g. "20,00 × 10,00 × 5,00 mm"."""
    _text, factor, unit = App.Units.Quantity(max(values), App.Units.Length).getUserPreferred()
    locale = QtCore.QLocale()
    numbers = [locale.toString(float(v) / factor, "f", _decimals()) for v in values]
    return "%s %s" % (" × ".join(numbers), unit)


# Selection -------------------------------------------------------------------------------

class Picked:
    """The selection as shapes: elements (vertex, edge, face) and whole objects."""

    def __init__(self):
        self.elements = []
        self.objects = []

    @classmethod
    def current(cls) -> "Picked":
        picked = cls()
        try:
            selection = Gui.Selection.getSelectionEx("", 0)
        except Exception:
            return picked
        if not selection:
            return picked
        part = _part()
        for entry in selection:
            if _is_datum(entry.Object):
                return cls()  # a plane picked to sketch on: nothing to measure
            if entry.SubElementNames:
                for sub in entry.SubElementNames:
                    if _is_datum(_sub_object(entry.Object, sub)):
                        return cls()
                    shape = _shape(part, entry.Object, sub, True)
                    if shape is None or shape.isNull():
                        continue  # e.g. a sketch constraint: no geometry
                    if shape.ShapeType in ("Vertex", "Edge", "Face"):
                        picked.elements.append(shape)
                    else:
                        picked.objects.append(shape)  # a sub-object, e.g. the Pad picked through its Body
            else:
                shape = _shape(part, entry.Object, "", False)
                if shape is not None and not shape.isNull():
                    picked.objects.append(shape)
        return picked


def _sub_object(obj, sub: str):
    """The object a sub name leads to, e.g. the XY plane for "Origin.XY_Plane." of a body."""
    try:
        return obj.getSubObject(sub, retType=1)
    except Exception:
        return None


def _is_datum(obj) -> bool:
    try:
        return any(obj.isDerivedFrom(t) for t in DATUM_TYPES)
    except Exception:
        return False


def _shape(part, obj, sub: str, element: bool):
    try:
        shape = part.getShape(obj, sub, needSubElement=element)
    except Exception:
        return None
    try:
        if not shape.isNull() and not shape.BoundBox.DiagonalLength < MAX_SIZE:
            return None  # infinite or nearly so (also catches NaN)
    except Exception:
        return None
    return shape


# Measures --------------------------------------------------------------------------------

def describe(picked: Picked) -> list:
    """[(label, value text)] for the selection, at most MAX_ITEMS; empty if
    there is nothing useful to show (mixed or unsupported selection)."""
    try:
        if picked.elements and picked.objects:
            return []
        if picked.objects:
            return _objects(picked.objects)[:MAX_ITEMS]
        elements = picked.elements
        if len(elements) == 1:
            return _single(elements[0])[:MAX_ITEMS]
        if len(elements) == 2:
            return _pair(*elements)[:MAX_ITEMS]
        return _many(elements)[:MAX_ITEMS]
    except Exception:
        return []


def _single(shape) -> list:
    kind = shape.ShapeType
    if kind == "Vertex":
        p = shape.Point
        return [("X", length(p.x)), ("Y", length(p.y)), ("Z", length(p.z))]
    if kind == "Edge":
        return _edge(shape)
    if kind == "Face":
        return _face(shape)
    return []


def _edge(edge) -> list:
    curve = type(edge.Curve).__name__
    if curve == "Circle":
        radius = edge.Curve.Radius
        if edge.isClosed():
            return [("Ø", length(2 * radius)), ("R", length(radius))]
        sweep = math.degrees(abs(edge.LastParameter - edge.FirstParameter))
        return [("R", length(radius)), (translate("Arc"), length(edge.Length)), (translate("Angle"), angle(sweep))]
    return [(translate("Length"), length(edge.Length))]


def _face(face) -> list:
    items = [(translate("Area"), area(face.Area))]
    surface = type(face.Surface).__name__
    if surface == "Cylinder":
        items.append(("Ø", length(2 * face.Surface.Radius)))
    elif surface == "Plane" and len(face.Edges) == 1 and type(face.Edges[0].Curve).__name__ == "Circle":
        items.append(("Ø", length(2 * face.Edges[0].Curve.Radius)))
    return items


def _pair(a, b) -> list:
    kinds = (a.ShapeType, b.ShapeType)
    if kinds == ("Vertex", "Vertex"):
        d = b.Point - a.Point
        return [(translate("Distance"), length(d.Length)),
                ("Δ", lengths([abs(d.x), abs(d.y), abs(d.z)]))]
    if kinds == ("Edge", "Edge") and _is_line(a) and _is_line(b):
        return _line_pair(a, b)
    if kinds == ("Face", "Face") and _is_plane(a) and _is_plane(b):
        return _plane_pair(a, b)
    if _too_big(a) or _too_big(b):
        return []
    return [(translate("Min. distance"), length(a.distToShape(b)[0]))]


def _is_line(edge) -> bool:
    return type(edge.Curve).__name__ == "Line"


def _is_plane(face) -> bool:
    return type(face.Surface).__name__ == "Plane"


def _direction(edge) -> App.Vector:
    d = edge.Vertexes[-1].Point - edge.Vertexes[0].Point
    return d.normalize() if d.Length else d


def _normal(face) -> App.Vector:
    u0, u1, v0, v1 = face.ParameterRange
    return face.normalAt((u0 + u1) / 2, (v0 + v1) / 2)


def _angle_between(u: App.Vector, v: App.Vector, undirected: bool) -> float:
    cos = max(-1.0, min(1.0, u.dot(v)))
    degrees = math.degrees(math.acos(cos))
    return min(degrees, 180 - degrees) if undirected else degrees


def _line_pair(a, b) -> list:
    u, v = _direction(a), _direction(b)
    if u.cross(v).Length < PARALLEL:
        offset = b.Vertexes[0].Point - a.Vertexes[0].Point
        return [(translate("Distance"), length(offset.cross(u).Length)), (translate("Angle"), angle(0))]
    items = [(translate("Angle"), angle(_angle_between(u, v, True)))]
    distance = a.distToShape(b)[0]
    if distance > 1e-7:
        items.append((translate("Min. distance"), length(distance)))
    return items


def _plane_pair(a, b) -> list:
    n, m = _normal(a), _normal(b)
    if n.cross(m).Length < PARALLEL:
        offset = b.Vertexes[0].Point - a.Vertexes[0].Point
        return [(translate("Distance"), length(abs(offset.dot(n)))), (translate("Angle"), angle(0))]
    return [(translate("Angle"), angle(_angle_between(n, m, False)))]


def _many(elements) -> list:
    kinds = {e.ShapeType for e in elements}
    count = len(elements)
    if kinds == {"Edge"}:
        return [(translate("Total length"), length(sum(e.Length for e in elements))),
                (translate("Edges"), str(count))]
    if kinds == {"Face"}:
        return [(translate("Total area"), area(sum(f.Area for f in elements))),
                (translate("Faces"), str(count))]
    return []


def _objects(shapes) -> list:
    box = App.BoundBox()
    for shape in shapes:
        box.add(shape.BoundBox)
    if not box.isValid():
        return []
    items = [(translate("Size"), lengths([box.XLength, box.YLength, box.ZLength]))]
    if all(s.Solids for s in shapes) and not any(_too_big(s) for s in shapes):
        items.append((translate("Volume"), volume(sum(s.Volume for s in shapes))))
    return items


def _too_big(shape) -> bool:
    return len(shape.Faces) > MAX_FACES
