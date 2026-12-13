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
- Sketch constraints that conflict or are redundant: which ones; redundant
  ones removed by a click.
- Lost references: which property points at which edge or face that no
  longer exists.
- Several solids in a body that does not allow them: allow them.
- Spreadsheet cells with errors: which cells and why; a misspelt name
  corrected to the closest existing one.
- Link to an object in a file that cannot be found: which object and file;
  linked again to the same object in a file the user picks.
- Missing input: which of the usual input properties is empty.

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


REFERENCE = re.compile(r"^\s*(?:<<([^>]+)>>|([A-Za-z_]\w*))\.([A-Za-z_]\w*)\s*$")


def rounding_target(obj):
    """Where the size of a fillet or chamfer is set: (object, property, cell).
    Its own property, or the parameter its formula names ("Parameters.Corner",
    a spreadsheet alias; cell is then the cell). None if a longer formula
    drives it: there is no single value to change."""
    prop = _size_property(obj)
    if not prop:
        return None
    formula = dict(getattr(obj, "ExpressionEngine", ())).get(prop)
    if not formula:
        return obj, prop, ""
    match = REFERENCE.match(formula)
    if match is None:
        return None
    label, name, target_prop = match.groups()
    doc = obj.Document
    target = doc.getObject(name) if name else None
    if target is None:
        target = next(iter(doc.getObjectsByLabel(label or name)), None)
    if target is None:
        return None
    if target.isDerivedFrom("Spreadsheet::Sheet"):
        cell = target.getCellFromAlias(target_prop)
        if not cell or str(target.getContents(cell)).startswith("="):
            return None  # no such alias, or the cell holds a formula itself
        return target, target_prop, cell
    if target_prop not in target.PropertiesList or dict(target.ExpressionEngine).get(target_prop):
        return None  # not there, or driven by a formula itself
    return target, target_prop, ""


def set_rounding(obj, size: float) -> None:
    """Sets the size, on the parameter that drives it if there is one, as one
    undo step and recomputes."""
    found = rounding_target(obj)
    if found is None:
        return
    target, prop, cell = found
    doc = obj.Document
    doc.openTransaction(translate("Use the largest size"))
    try:
        if cell:
            target.set(cell, "%s mm" % repr(size))
        elif prop == "Edges":
            target.Edges = [(edge[0], size, size) for edge in target.Edges]
        else:
            setattr(target, prop, size)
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
    return (prop, unknown) + _correct(obj, unknown, owner_name, formula)


def _correct(obj, unknown: str, owner_name: str, formula: str) -> tuple:
    """(closest existing name or "", formula with it or "") for `unknown`, which
    FreeCAD did not find in `owner_name`; `obj` holds the formula."""
    doc = obj.Document
    owner = doc.getObject(owner_name) or next(iter(doc.getObjectsByLabel(owner_name)), None)
    candidates = list(owner.PropertiesList) if owner is not None else []
    if owner is not None and owner.isDerivedFrom("Spreadsheet::Sheet"):
        candidates += _aliases(owner)
    if owner is obj:  # the first name of the formula: an object of the document, or a property of obj
        candidates += [o.Name for o in doc.Objects]
    match = difflib.get_close_matches(unknown, candidates, n=1, cutoff=SIMILAR)
    suggestion = match[0] if match else ""
    pattern = r"(?<![\w])%s(?![\w])" % re.escape(unknown)
    corrected = re.sub(pattern, suggestion, formula, count=1) if suggestion and formula else ""
    return suggestion, corrected


def _aliases(sheet) -> list:
    try:
        return [a for a in (sheet.getAlias(c) for c in sheet.getUsedCells()) if a]
    except Exception:
        return []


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
# What a feature that changes nothing probably got wrong.
DIRECTED, COPIES, DRESS_UP, CUT = "directed", "copies", "dress_up", "cut"
SAME_VOLUME = 1e-7  # relative
_volumes = {}  # shape hash -> volume; a recompute makes new shapes, so entries never go stale


def _volume(shape):
    """Volume of a shape, computed once per shape (the scan runs after every recompute)."""
    key = shape.hashCode()
    if key not in _volumes:
        if len(_volumes) > 5000:
            _volumes.clear()
        _volumes[key] = shape.Volume
    return _volumes[key]


def _same_volume(base, obj) -> bool:
    try:
        if base is None or base.Shape.isNull() or obj.Shape.isNull():
            return False
        before, after = _volume(base.Shape), _volume(obj.Shape)
    except Exception:
        return False
    return before > 0 and abs(after - before) <= before * SAME_VOLUME


def no_effect_kind(obj) -> str:
    """DIRECTED, COPIES, DRESS_UP or CUT if the feature's result is the same as
    its base, else "". Only for features that are meant to change the part."""
    if getattr(obj, "Suppressed", False):
        return ""
    try:
        if obj.TypeId in DIRECTED_TYPES:
            kind = DIRECTED
        elif obj.isDerivedFrom("PartDesign::Transformed") and getattr(obj, "Originals", None):
            kind = COPIES
        elif obj.isDerivedFrom("PartDesign::DressUp"):
            kind = DRESS_UP
        elif obj.TypeId == "Part::Cut" and obj.Tool is not None:
            return CUT if _same_volume(obj.Base, obj) else ""
        else:
            return ""
    except Exception:
        return ""
    return kind if _same_volume(getattr(obj, "BaseFeature", None), obj) else ""


def has_no_effect(obj) -> bool:
    """True for a pad, pocket, revolution or groove whose result is the same
    as its base: it probably points the wrong way."""
    return no_effect_kind(obj) == DIRECTED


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


# Sketch constraints --------------------------------------------------------------------------

def constraint_text(sketch, number: int) -> str:
    """'Distance 12 mm (#3)' for constraint number (1-based, as the solver reports)."""
    try:
        constraint = sketch.Constraints[number - 1]
    except Exception:
        return "#%d" % number
    words = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", constraint.Type)
    if constraint.Name:
        words = "%s “%s”" % (words, constraint.Name)
    elif constraint.Type in ("Distance", "DistanceX", "DistanceY", "Radius", "Diameter"):
        words = "%s %s" % (words, length_text(constraint.Value))
    elif constraint.Type == "Angle":
        words = "%s %s" % (words, App.Units.Quantity(math.degrees(constraint.Value), App.Units.Angle).UserString)
    return "%s (#%d)" % (words, number)


def bad_constraints(sketch) -> tuple:
    """(conflicting, redundant) constraint numbers, 1-based."""
    try:
        return list(sketch.ConflictingConstraints), list(sketch.RedundantConstraints)
    except Exception:
        return [], []


def remove_redundant(sketch) -> None:
    doc = sketch.Document
    doc.openTransaction(translate("Remove redundant constraints"))
    try:
        sketch.autoRemoveRedundants()
    finally:
        doc.commitTransaction()
    doc.recompute()


# Lost references -----------------------------------------------------------------------------

LINK_TYPES = ("App::PropertyLinkSub", "App::PropertyLinkSubList", "App::PropertyXLinkSub",
              "App::PropertyXLinkSubList", "App::PropertyXLinkSubHidden")


def _pairs(value) -> list:
    """(object, subname) pairs of a link-sub value."""
    if not value:
        return []
    if isinstance(value, tuple) and value and not isinstance(value[0], tuple):
        value = [value]
    pairs = []
    for linked, subs in value:
        for sub in (subs if isinstance(subs, (list, tuple)) else [subs]):
            pairs.append((linked, sub))
    return pairs


def _linked_elements(obj, prop: str) -> list:
    try:
        if obj.getTypeIdOfProperty(prop) not in LINK_TYPES:
            return []
        return _pairs(getattr(obj, prop))
    except Exception:
        return []  # a property that cannot be read links nothing we can check


def _owner(linked, path: str):
    """The object a sub path like "Part.Box." leads to (in an assembly: the box)."""
    if not path:
        return linked
    try:
        return linked.getSubObject(path, retType=1) or linked
    except Exception:
        return linked


def missing_references(obj) -> list:
    """[(property, object, element)] that no longer exist."""
    missing = []
    for prop in obj.PropertiesList:
        for linked, sub in _linked_elements(obj, prop):
            element = sub.split(".")[-1] if sub else ""
            if not element or element.startswith(";") or linked is None:
                continue
            owner = _owner(linked, sub[:-len(element)])
            try:
                owner.Shape.getElement(element)
            except Exception:
                missing.append((prop, owner, element))
    return missing


# Several solids in a body ----------------------------------------------------------------------

def body_of(obj):
    """The Part Design body `obj` belongs to, or None."""
    try:
        parent = obj.getParentGeoFeatureGroup()
    except Exception:
        return None
    return parent if parent is not None and parent.TypeId == "PartDesign::Body" else None


def allow_compound(body) -> None:
    doc = body.Document
    doc.openTransaction(translate("Allow several solids"))
    try:
        body.AllowCompound = True
    finally:
        doc.commitTransaction()
    doc.recompute()


# Spreadsheet cells ---------------------------------------------------------------------------

def cell_errors(sheet) -> list:
    """[(cell, message)] of the cells whose value is an error, in sheet order."""
    errors = []
    try:
        cells = sheet.getUsedCells()
    except Exception:
        return []
    for cell in cells:
        try:
            value = sheet.get(cell)
        except Exception as exc:
            value = "ERR: %s" % exc
        if isinstance(value, str) and value.startswith("ERR:"):
            errors.append((cell, value[4:].strip().splitlines()[0] if value[4:].strip() else ""))
    return sorted(errors, key=lambda e: _cell_order(e[0]))


def cell_fix(sheet, cell: str, reason: str) -> tuple:
    """(closest existing name, corrected cell content) for a cell naming
    something that does not exist, or ("", "")."""
    missing = NOT_FOUND.search(reason)
    if missing is None:
        return "", ""
    return _correct(sheet, missing.group(1), missing.group(2), sheet.getContents(cell))


def set_cell(sheet, cell: str, content: str) -> None:
    doc = sheet.Document
    doc.openTransaction(translate("Correct the formula"))
    try:
        sheet.set(cell, content)
    finally:
        doc.commitTransaction()
    doc.recompute()


def _cell_order(cell: str) -> tuple:
    match = re.match(r"([A-Z]+)(\d+)$", cell)
    return (int(match.group(2)), len(match.group(1)), match.group(1)) if match else (0, 0, cell)


# Links into missing files --------------------------------------------------------------------

MISSING_FILE = re.compile(r"Object: (.+)\s*\n\s*File: (.+)")


def missing_file(message: str):
    """(object name, file name) of a link into a file that cannot be found, else None."""
    match = MISSING_FILE.search(message)
    return (match.group(1).strip(), match.group(2).strip()) if match else None


def relink(obj, path: str, name: str) -> bool:
    """Links `obj` to the object `name` in the file at `path` (opened if needed),
    as one undo step. False if the file has no such object."""
    target_doc = next((d for d in App.listDocuments().values() if d.FileName == path), None)
    if target_doc is None:
        target_doc = App.openDocument(path, hidden=True)
    target = target_doc.getObject(name)
    if target is None:
        return False
    doc = obj.Document
    doc.openTransaction(translate("Link to the moved file"))
    try:
        obj.LinkedObject = target
    finally:
        doc.commitTransaction()
    doc.recompute()
    return True


# Missing input -------------------------------------------------------------------------------

# The properties features take their input from; empty ones are named.
INPUT_PROPERTIES = ("Base", "Tool", "Profile", "Source", "Spine", "PathObject", "Sections", "Shapes",
                    "Objects", "Originals", "LinkedObject")


def empty_inputs(obj) -> list:
    """Names of input properties of `obj` that are empty."""
    empty = []
    for prop in INPUT_PROPERTIES:
        if prop not in obj.PropertiesList:
            continue
        value = getattr(obj, prop, None)
        if value is None or value == [] or value == () or (isinstance(value, tuple) and value[0] is None):
            empty.append(prop)
    return empty
