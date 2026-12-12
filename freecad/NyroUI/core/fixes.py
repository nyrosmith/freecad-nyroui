# SPDX-License-Identifier: MIT
"""Concrete fixes for recompute problems, beyond FreeCAD's message. No widgets.

- Fillet or chamfer too large: the largest size that still works, found by
  trying sizes on the base shape (off the document, no recompute).
- Sketch not closed: where its open ends are, and coincident constraints
  that close the gaps when the ends pair up.
- Formula (expression) naming something that does not exist: which property,
  the unknown name and the closest existing one, and the corrected formula.
- Pad, pocket, groove or revolution that changes nothing: try the other
  direction, keep it only if it helps.

Everything is computed on request for the problem shown, never in a loop.
"""

import difflib
import math
import re
import time

import FreeCAD as App

from .i18n import translate

ROUNDING_TYPES = ("PartDesign::Fillet", "PartDesign::Chamfer", "Part::Fillet", "Part::Chamfer")
SIMILAR = 0.75  # difflib ratio for "did you mean"
SEARCH_BUDGET = 0.6  # seconds for the search of the largest size
PRECISION = 0.005  # relative: stop when the bounds are this close
MIN_SIZE = 0.01  # mm; if even this fails, the edges cannot be rounded at all
POINT_TOLERANCE = 1e-6
MAX_GAP_SHARE = 0.1  # gaps up to this share of the sketch size are closed by a click


# Fillet and chamfer ------------------------------------------------------------------------

def _size_property(obj) -> str:
    if obj.TypeId == "PartDesign::Fillet":
        return "Radius"
    if obj.TypeId == "PartDesign::Chamfer" and obj.ChamferType == "Equal distance":
        return "Size"
    if obj.TypeId in ("Part::Fillet", "Part::Chamfer"):
        sizes = {size for edge in obj.Edges for size in edge[1:]}
        return "Edges" if len(sizes) == 1 else ""  # one size for all edges
    return ""  # two distances or distance and angle: no single size to search


def _current_size(obj, prop: str) -> float:
    if prop == "Edges":
        return float(obj.Edges[0][1])
    return float(getattr(obj, prop).Value)


def _rounding_input(obj):
    """make(size) -> shape, or None."""
    if obj.TypeId in ("Part::Fillet", "Part::Chamfer"):
        try:
            shape = obj.Base.Shape
            edges = [shape.Edges[edge[0] - 1] for edge in obj.Edges]
        except Exception:
            return None
        if obj.TypeId == "Part::Fillet":
            return lambda size: shape.makeFillet(size, edges)
        return lambda size: shape.makeChamfer(size, edges)
    base = obj.Base
    if not base or not base[0] or not base[1]:
        return None
    try:
        shape = base[0].Shape
        if getattr(obj, "UseAllEdges", False):
            edges = list(shape.Edges)
        else:
            edges = [shape.getElement(name) for name in base[1] if name.startswith("Edge")]
    except Exception:
        return None
    if not edges or shape.isNull():
        return None
    if obj.TypeId == "PartDesign::Fillet":
        return lambda size: shape.makeFillet(size, edges)
    return lambda size: shape.makeChamfer(size, edges)


def _works(make, size: float) -> bool:
    try:
        result = make(size)
        return not result.isNull() and result.isValid() and bool(result.Solids)
    except Exception:
        return False


def largest_rounding(obj):
    """The largest size of a failed fillet or chamfer that works, rounded down
    to a friendly value, or None if none fits or it cannot be said."""
    prop = _size_property(obj) if obj.TypeId in ROUNDING_TYPES else ""
    make = _rounding_input(obj) if prop else None
    if make is None:
        return None
    high = _current_size(obj, prop)
    if high <= MIN_SIZE or not _works(make, MIN_SIZE):
        return None
    low = MIN_SIZE
    end = time.monotonic() + SEARCH_BUDGET
    while high - low > max(MIN_SIZE, high * PRECISION) and time.monotonic() < end:
        middle = (low + high) / 2
        if _works(make, middle):
            low = middle
        else:
            high = middle
    return _round_down(low)


def _round_down(value: float) -> float:
    """Two significant digits, rounded down: 2.4731 -> 2.4, 0.0387 -> 0.038."""
    step = 10 ** (math.floor(math.log10(value)) - 1)
    return max(MIN_SIZE, math.floor(value / step + 1e-9) * step)


def set_rounding(obj, size: float) -> None:
    """Sets the size as one undo step and recomputes."""
    doc = obj.Document
    doc.openTransaction(translate("Use the largest size"))
    try:
        prop = _size_property(obj)
        if prop == "Edges":
            obj.Edges = [(edge[0], size, size) for edge in obj.Edges]
        else:
            setattr(obj, prop, size)
    finally:
        doc.commitTransaction()
    doc.recompute()


def length_text(value: float) -> str:
    return App.Units.Quantity(value, App.Units.Length).UserString


# Open sketch ------------------------------------------------------------------------------

def _open_ends(sketch) -> list:
    """[(geometry index, point position (1 start, 2 end), point)] of the open ends."""
    try:
        points = [App.Vector(*p) for p in sketch.OpenVertices]
    except Exception:
        return []
    ends = []
    for index, geometry in enumerate(sketch.Geometry):
        if sketch.getConstruction(index):
            continue
        for position, attr in ((1, "StartPoint"), (2, "EndPoint")):
            point = getattr(geometry, attr, None)
            if point is not None and any(point.distanceToPoint(p) < POINT_TOLERANCE for p in points):
                ends.append((index, position, point))
    return ends


def open_ends(sketch) -> list:
    """The open ends of a sketch, in global coordinates."""
    try:
        placement = sketch.getGlobalPlacement()
        return [placement.multVec(App.Vector(*p)) for p in sketch.OpenVertices]
    except Exception:
        return []


def gap_pairs(sketch) -> list:
    """Pairs of open ends to make coincident: [((index, position), (index, position), distance)],
    nearest first. Empty unless every open end has a partner close enough."""
    ends = _open_ends(sketch)
    if not ends or len(ends) % 2:
        return []
    try:
        box = sketch.Shape.BoundBox
        limit = max(box.DiagonalLength * MAX_GAP_SHARE, POINT_TOLERANCE)
    except Exception:
        return []
    candidates = sorted(
        ((a[2].distanceToPoint(b[2]), i, j) for i, a in enumerate(ends) for j, b in enumerate(ends)
         if i < j and a[0] != b[0]),
    )
    used, pairs = set(), []
    for distance, i, j in candidates:
        if i in used or j in used:
            continue
        if distance > limit:
            return []
        used.update((i, j))
        pairs.append(((ends[i][0], ends[i][1]), (ends[j][0], ends[j][1]), distance))
    return pairs if len(used) == len(ends) else []


def close_gaps(sketch, pairs: list) -> None:
    """Coincident constraints for the pairs, as one undo step, then recompute."""
    import Sketcher

    doc = sketch.Document
    doc.openTransaction(translate("Close the gaps"))
    try:
        for (a, pa), (b, pb), _distance in pairs:
            sketch.addConstraint(Sketcher.Constraint("Coincident", a, pa, b, pb))
    finally:
        doc.commitTransaction()
    doc.recompute()


# Formulas -----------------------------------------------------------------------------------

NOT_FOUND = re.compile(r"Property '([^']+)' not found in '([^']+)'")
BINDING = re.compile(r"in property binding '[^#']*#[^.']+\.([^']+)'")


def expression_fix(obj, message: str):
    """(property, unknown name, suggestion or "", corrected formula or "") for a
    formula that names something that does not exist, else None."""
    missing, binding = NOT_FOUND.search(message), BINDING.search(message)
    if missing is None or binding is None:
        return None
    unknown, owner_name = missing.groups()
    prop = binding.group(1)
    formula = next((e for p, e in obj.ExpressionEngine if p.lstrip(".") == prop), "")
    doc = obj.Document
    owner = doc.getObject(owner_name) or next(iter(doc.getObjectsByLabel(owner_name)), None)
    candidates = list(owner.PropertiesList) if owner is not None else []
    if owner is obj:  # the first name of the formula: an object of the document, or a property of obj
        candidates += [o.Name for o in doc.Objects]
    match = difflib.get_close_matches(unknown, candidates, n=1, cutoff=SIMILAR)
    suggestion = match[0] if match else ""
    pattern = r"(?<![\w])%s(?![\w])" % re.escape(unknown)
    corrected = re.sub(pattern, suggestion, formula, count=1) if suggestion and formula else ""
    return prop, unknown, suggestion, corrected


def set_expression(obj, prop: str, formula: str) -> None:
    doc = obj.Document
    doc.openTransaction(translate("Correct the formula"))
    try:
        obj.setExpression(prop, formula)
    finally:
        doc.commitTransaction()
    doc.recompute()


# Features that change nothing ---------------------------------------------------------------

DIRECTED_TYPES = ("PartDesign::Pad", "PartDesign::Pocket", "PartDesign::Revolution", "PartDesign::Groove")
SAME_VOLUME = 1e-7  # relative


def has_no_effect(obj) -> bool:
    """True for a pad, pocket, revolution or groove whose result is the same
    as its base: it probably points the wrong way."""
    if obj.TypeId not in DIRECTED_TYPES:
        return False
    base = getattr(obj, "BaseFeature", None)
    try:
        before, after = base.Shape.Volume, obj.Shape.Volume
    except Exception:
        return False
    return base is not None and before > 0 and abs(after - before) <= before * SAME_VOLUME


def try_reversed(obj) -> bool:
    """Reverses the direction as one undo step if that makes the feature do
    something; otherwise takes it back. True if it helped."""
    doc = obj.Document
    doc.openTransaction(translate("Reverse direction"))
    try:
        obj.Reversed = not obj.Reversed
    finally:
        doc.commitTransaction()
    doc.recompute()
    if "Invalid" in obj.State or has_no_effect(obj):
        doc.undo()
        doc.recompute()
        return False
    return True
